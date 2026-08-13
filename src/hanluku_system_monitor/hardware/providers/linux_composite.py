from __future__ import annotations

import logging
import re
import shutil
import time
from collections.abc import Callable, Iterable
from dataclasses import replace

from hanluku_system_monitor.hardware.models import (
    DiagnosticReport,
    HardwareCatalog,
    SensorReadError,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider
from hanluku_system_monitor.hardware.providers.amd_gpu import AmdGpuProvider
from hanluku_system_monitor.hardware.providers.linux_hwmon import LinuxHwmonProvider
from hanluku_system_monitor.hardware.providers.nvidia_nvml import NvidiaNvmlProvider


class LinuxCompositeProvider(HardwareProvider):
    provider_name = "linux"

    def __init__(
        self,
        providers: Iterable[HardwareProvider] | None = None,
        status_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.status_callback = status_callback
        self.providers = tuple(providers or (
            LinuxHwmonProvider(
                excluded_names=("amdgpu", "nouveau", "nvidia"),
                status_callback=status_callback,
            ),
            NvidiaNvmlProvider(),
            AmdGpuProvider(),
        ))
        self._catalog = HardwareCatalog()
        self._sensor_provider: dict[str, HardwareProvider] = {}
        self._provider_errors: dict[str, str] = {}
        self._deduplicated_sensor_count = 0
        self._provider_retry_after: dict[HardwareProvider, float] = {}
        self._closed = False

    @staticmethod
    def _provider_priority(provider_name: str) -> int:
        return {
            "linux_hwmon": 100,
            "nvidia_nvml": 300,
            "amd_amdgpu": 300,
        }.get(provider_name, 200)

    @staticmethod
    def _physical_device_key(device) -> str | None:
        if device.kind.value != "gpu":
            return None
        candidates = [
            device.metadata.get("pci_bus_id", ""),
            device.metadata.get("device_path", ""),
            device.native_id,
        ]
        for candidate in candidates:
            match = re.search(
                r"(?:(?P<domain>[0-9a-fA-F]{4}):)?(?P<bus>[0-9a-fA-F]{2}):"
                r"(?P<slot>[0-9a-fA-F]{2})\.(?P<function>[0-7])",
                str(candidate),
            )
            if match:
                return (
                    f"pci:{match.group('domain') or '0000'}:{match.group('bus')}:"
                    f"{match.group('slot')}.{match.group('function')}"
                ).lower()
        return None

    def _report(self, message: str) -> None:
        if self.status_callback:
            try:
                self.status_callback(message)
            except Exception:
                logging.debug("Linux provider status callback failed", exc_info=True)

    def _merge_catalogs(self, catalogs: Iterable[tuple[HardwareProvider, HardwareCatalog]]) -> HardwareCatalog:
        catalog_list = list(catalogs)
        all_devices = [device for _, catalog in catalog_list for device in catalog.devices]
        device_groups: dict[str, list] = {}
        for device in all_devices:
            physical_key = self._physical_device_key(device)
            if physical_key:
                device_groups.setdefault(physical_key, []).append(device)

        canonical_device: dict[str, str] = {}
        duplicate_device_ids: set[str] = set()
        for grouped_devices in device_groups.values():
            winner = max(
                grouped_devices,
                key=lambda item: self._provider_priority(item.provider),
            )
            for device in grouped_devices:
                canonical_device[device.id] = winner.id
                if device.id != winner.id:
                    duplicate_device_ids.add(device.id)

        devices = []
        for device in all_devices:
            if device.id in duplicate_device_ids:
                continue
            parent_id = canonical_device.get(device.parent_id, device.parent_id)
            devices.append(replace(device, parent_id=parent_id))

        chosen_by_role: dict[tuple[str, object], tuple[object, HardwareProvider]] = {}
        passthrough: list[tuple[object, HardwareProvider]] = []
        for provider, catalog in catalog_list:
            for sensor in catalog.sensors:
                remapped_device_id = canonical_device.get(sensor.device_id, sensor.device_id)
                remapped = replace(sensor, device_id=remapped_device_id)
                device = next(item for item in devices if item.id == remapped_device_id)
                if sensor.role is None or device.kind.value != "gpu":
                    passthrough.append((remapped, provider))
                    continue
                key = (remapped_device_id, sensor.role)
                current = chosen_by_role.get(key)
                if current is None or self._provider_priority(provider.provider_name) > self._provider_priority(current[1].provider_name):
                    chosen_by_role[key] = (remapped, provider)

        selected_sensors = passthrough + list(chosen_by_role.values())
        sensors = [sensor for sensor, _ in selected_sensors]
        original_count = sum(len(catalog.sensors) for _, catalog in catalog_list)
        self._deduplicated_sensor_count = original_count - len(sensors)
        self._sensor_provider = {}
        for sensor, provider in selected_sensors:
            self._sensor_provider[sensor.id] = provider
        self._catalog = HardwareCatalog.from_iterables(devices, sensors)
        return self._catalog

    def start(self) -> HardwareCatalog:
        self._closed = False
        catalogs: list[tuple[HardwareProvider, HardwareCatalog]] = []
        self._provider_errors = {}
        for provider in self.providers:
            self._report(f"{provider.provider_name} wird initialisiert...")
            try:
                catalogs.append((provider, provider.start()))
            except Exception as exc:
                logging.exception("Linux source %s failed during startup", provider.provider_name)
                self._provider_errors[provider.provider_name] = str(exc)
                catalogs.append((provider, HardwareCatalog()))
        return self._merge_catalogs(catalogs)

    def discover(self) -> HardwareCatalog:
        return self._catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        selected = set(sensor_ids) if sensor_ids is not None else set(self._sensor_provider)
        by_provider: dict[HardwareProvider, set[str]] = {}
        for sensor_id in selected:
            provider = self._sensor_provider.get(sensor_id)
            if provider is not None:
                by_provider.setdefault(provider, set()).add(sensor_id)

        values: dict[str, float] = {}
        errors: dict[str, SensorReadError] = {}
        for provider, provider_sensor_ids in by_provider.items():
            retry_after = self._provider_retry_after.get(provider, 0)
            if retry_after > time.monotonic():
                for sensor_id in provider_sensor_ids:
                    errors[sensor_id] = SensorReadError(
                        sensor_id,
                        f"Provider '{provider.provider_name}' is temporarily disabled after a read failure",
                    )
                continue
            try:
                snapshot = provider.read(provider_sensor_ids)
                values.update(snapshot.values)
                errors.update(snapshot.errors)
                self._provider_retry_after.pop(provider, None)
            except Exception as exc:
                logging.exception("Linux source %s failed while reading", provider.provider_name)
                self._provider_retry_after[provider] = time.monotonic() + 15
                self._provider_errors[provider.provider_name] = str(exc)
                for sensor_id in provider_sensor_ids:
                    errors[sensor_id] = SensorReadError(sensor_id, str(exc))
        return SensorSnapshot(values=values, errors=errors)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        catalogs: list[tuple[HardwareProvider, HardwareCatalog]] = []
        for provider in self.providers:
            try:
                catalogs.append((provider, provider.refresh(reset_cache=reset_cache)))
                self._provider_errors.pop(provider.provider_name, None)
                self._provider_retry_after.pop(provider, None)
            except Exception as exc:
                self._provider_errors[provider.provider_name] = str(exc)
                catalogs.append((provider, provider.discover()))
        return self._merge_catalogs(catalogs)

    def diagnostics(self) -> DiagnosticReport:
        lines: list[str] = []
        errors = dict(self._provider_errors)
        for provider in self.providers:
            try:
                report = provider.diagnostics()
                lines.append(report.summary)
                lines.extend(f"  {line}" for line in report.lines)
                for error in report.errors:
                    errors.setdefault(provider.provider_name, error)
            except Exception as exc:
                errors[provider.provider_name] = str(exc)
        return DiagnosticReport(
            provider=self.provider_name,
            summary=(
                f"Linux hardware: {len(self._catalog.devices)} devices, "
                f"{len(self._catalog.sensors)} sensors"
            ),
            lines=tuple([
                *lines,
                f"Deduplicated sensors: {self._deduplicated_sensor_count}",
                f"Optional tool sensors: {shutil.which('sensors') or 'not installed (not required)'}",
                f"Optional tool nvidia-smi: {shutil.which('nvidia-smi') or 'not installed (not required)'}",
            ]),
            errors=tuple(f"{name}: {error}" for name, error in errors.items()),
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for provider in reversed(self.providers):
            try:
                provider.close()
            except Exception:
                logging.exception("Failed to close Linux source %s", provider.provider_name)
