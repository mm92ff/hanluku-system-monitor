from __future__ import annotations

import logging
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from hanluku_system_monitor.hardware.factory import create_hardware_provider
from hanluku_system_monitor.hardware.models import (
    CapabilitySet,
    DeviceInfo,
    DeviceKind,
    HardwareCatalog,
    MetricRole,
    SensorInfo,
    SensorKind,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider
from hanluku_system_monitor.utils.system_utils import PSUTIL_AVAILABLE, psutil


@dataclass(frozen=True)
class HardwareOperationResult:
    success: bool
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HardwareSelectionState:
    cpu_identifier: str
    gpu_identifier: str


CANONICAL_ROLE_MAP = {
    "CPU_PACKAGE_TEMP": MetricRole.CPU_PACKAGE_TEMP,
    "RAM_TEMP": MetricRole.RAM_TEMP,
    "GPU_CORE_TEMP": MetricRole.GPU_CORE_TEMP,
    "GPU_HOTSPOT_TEMP": MetricRole.GPU_HOTSPOT_TEMP,
    "GPU_MEMORY_TEMP": MetricRole.GPU_MEMORY_TEMP,
    "GPU_CORE_CLOCK": MetricRole.GPU_CORE_CLOCK,
    "GPU_MEMORY_CLOCK": MetricRole.GPU_MEMORY_CLOCK,
    "GPU_POWER": MetricRole.GPU_POWER,
    "VRAM_USED": MetricRole.GPU_VRAM_USED,
    "VRAM_TOTAL": MetricRole.GPU_VRAM_TOTAL,
}


class HardwareService:
    """Application-facing, platform-neutral facade around a provider."""

    def __init__(
        self,
        status_callback: Callable[[str], None] | None = None,
        provider: HardwareProvider | None = None,
    ) -> None:
        self._status_callback = status_callback
        self.provider = provider or create_hardware_provider(status_callback)
        self.catalog = HardwareCatalog()
        self.hardware_error: str | None = None
        self.selected_cpu_id = "auto"
        self.selected_gpu_id = "auto"
        self._closed = False
        self.last_operation_result = HardwareOperationResult(True, "Hardware service ready")

        try:
            self.catalog = self.provider.start()
            if self.provider_name == "windows_lhm":
                self.hardware_error = getattr(self.provider, "lhm_error", None)
            elif self.provider_name == "none":
                self.hardware_error = getattr(self.provider, "reason", None)
        except Exception as exc:
            self.hardware_error = str(exc)
            logging.exception("Hardware provider failed during startup")

    @property
    def provider_name(self) -> str:
        return self.provider.provider_name

    @property
    def capabilities(self) -> CapabilitySet:
        return CapabilitySet.from_catalog(self.catalog)

    @property
    def hardware_available(self) -> bool:
        return bool(self.catalog.sensors)

    @property
    def sensor_cache(self) -> dict[str, Any]:
        return getattr(self.provider, "sensor_cache", {})

    @property
    def cpus(self) -> list[DeviceInfo]:
        return list(self.catalog.devices_by_kind(DeviceKind.CPU))

    @property
    def gpus(self) -> list[DeviceInfo]:
        return list(self.catalog.devices_by_kind(DeviceKind.GPU))

    @property
    def gpu_supported(self) -> bool:
        return bool(self.gpus and any(
            role in self.capabilities.roles
            for role in (
                MetricRole.GPU_CORE_TEMP,
                MetricRole.GPU_LOAD,
                MetricRole.GPU_VRAM_USED,
            )
        ))

    @property
    def storage_sensors(self) -> dict[str, SensorInfo]:
        return {
            sensor.id: sensor
            for sensor in self.catalog.sensors
            if sensor.role == MetricRole.STORAGE_TEMP
        }

    @property
    def storage_display_names(self) -> dict[str, str]:
        devices = {device.id: device for device in self.catalog.devices}
        return {
            sensor.id: f"{devices[sensor.device_id].name} ({sensor.name})"
            for sensor in self.storage_sensors.values()
            if sensor.device_id in devices
        }

    def get_devices(self, kind: DeviceKind | None = None) -> tuple[DeviceInfo, ...]:
        if kind is None:
            return self.catalog.devices
        return self.catalog.devices_by_kind(kind)

    def get_sensors(self, device_id: str | None = None) -> tuple[SensorInfo, ...]:
        if device_id is None:
            return self.catalog.sensors
        return self.catalog.sensors_for_device(device_id, include_descendants=True)

    def _resolve_device(self, kind: DeviceKind, selected_id: str) -> DeviceInfo | None:
        devices = self.catalog.devices_by_kind(kind)
        if not devices:
            return None
        if selected_id == "auto":
            return devices[0]
        return next(
            (
                device
                for device in devices
                if selected_id in (device.id, device.native_id)
            ),
            devices[0],
        )

    def apply_hardware_selection(
        self,
        selected_cpu_id: str,
        selected_gpu_id: str,
    ) -> HardwareSelectionState:
        cpu = self._resolve_device(DeviceKind.CPU, selected_cpu_id)
        gpu = self._resolve_device(DeviceKind.GPU, selected_gpu_id)

        native_selection = getattr(self.provider, "apply_hardware_selection", None)
        if callable(native_selection):
            native_selection(
                cpu.native_id if cpu else "auto",
                gpu.native_id if gpu else "auto",
            )
            self.catalog = self.provider.discover()
            cpu = self._resolve_device(DeviceKind.CPU, cpu.id if cpu else "auto")
            gpu = self._resolve_device(DeviceKind.GPU, gpu.id if gpu else "auto")

        self.selected_cpu_id = cpu.id if cpu else "auto"
        self.selected_gpu_id = gpu.id if gpu else "auto"
        return HardwareSelectionState(self.selected_cpu_id, self.selected_gpu_id)

    def update_selected_cpu_sensors(self, selected_cpu_id: str) -> str:
        return self.apply_hardware_selection(
            selected_cpu_id,
            self.selected_gpu_id,
        ).cpu_identifier

    def update_selected_gpu_sensors(self, selected_gpu_id: str) -> str:
        return self.apply_hardware_selection(
            self.selected_cpu_id,
            selected_gpu_id,
        ).gpu_identifier

    def read_snapshot(self) -> SensorSnapshot:
        return self.provider.read()

    def _selected_device_id(self, kind: DeviceKind) -> str | None:
        selected = self.selected_cpu_id if kind == DeviceKind.CPU else self.selected_gpu_id
        device = self._resolve_device(kind, selected)
        return device.id if device else None

    def _sensor_for_role(
        self,
        role: MetricRole,
        *,
        device_id: str | None = None,
    ) -> SensorInfo | None:
        candidates = self.catalog.sensors_by_role(role)
        if device_id:
            permitted = {
                sensor.id
                for sensor in self.catalog.sensors_for_device(
                    device_id,
                    include_descendants=True,
                )
            }
            candidates = tuple(sensor for sensor in candidates if sensor.id in permitted)
        return candidates[0] if candidates else None

    @staticmethod
    def _value_as_gb(sensor: SensorInfo, value: float) -> float:
        unit = sensor.unit.lower()
        if unit in {"b", "byte", "bytes"}:
            return value / (1024 ** 3)
        if unit in {"kib", "kb"}:
            return value / (1024 ** 2)
        if unit in {"mib", "mb"}:
            return value / 1024
        if unit in {"gib", "gb"}:
            return value
        return value

    def format_monitor_data(
        self,
        snapshot: SensorSnapshot,
        custom_sensors: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        data: dict[str, Any] = {}
        cpu_device_id = self._selected_device_id(DeviceKind.CPU)
        gpu_device_id = self._selected_device_id(DeviceKind.GPU)

        role_to_key = {
            MetricRole.CPU_PACKAGE_TEMP: ("cpu_temp", cpu_device_id),
            MetricRole.GPU_CORE_TEMP: ("gpu_core_temp", gpu_device_id),
            MetricRole.GPU_LOAD: ("gpu_load_percent", gpu_device_id),
            MetricRole.CPU_PACKAGE_POWER: ("cpu_power_w", cpu_device_id),
            MetricRole.GPU_HOTSPOT_TEMP: ("gpu_hotspot_temp", gpu_device_id),
            MetricRole.GPU_MEMORY_TEMP: ("gpu_memory_temp", gpu_device_id),
            MetricRole.GPU_CORE_CLOCK: ("gpu_core_clock", gpu_device_id),
            MetricRole.GPU_MEMORY_CLOCK: ("gpu_memory_clock", gpu_device_id),
            MetricRole.GPU_POWER: ("gpu_power", gpu_device_id),
        }
        for role, (data_key, device_id) in role_to_key.items():
            sensor = self._sensor_for_role(role, device_id=device_id)
            if sensor and sensor.id in snapshot.values:
                try:
                    value = float(snapshot.values[sensor.id])
                except (TypeError, ValueError):
                    continue
                if math.isfinite(value):
                    if role == MetricRole.GPU_LOAD and not 0 <= value <= 100:
                        continue
                    if role == MetricRole.CPU_PACKAGE_POWER and value < 0:
                        continue
                    data[data_key] = value

        core_clocks = []
        for sensor in self.catalog.sensors_by_role(MetricRole.CPU_CORE_CLOCK):
            if cpu_device_id and sensor.device_id != cpu_device_id:
                continue
            try:
                value = float(snapshot.values[sensor.id])
                if math.isfinite(value) and value > 0:
                    core_clocks.append(value)
            except (KeyError, TypeError, ValueError):
                continue
        if core_clocks:
            data['cpu_freq_mhz'] = sum(core_clocks) / len(core_clocks)
            data['cpu_freq_max_mhz'] = max(core_clocks)

        # Show the hottest currently readable memory module; never substitute
        # motherboard, CPU or GPU-memory temperatures for missing RAM readings.
        ram_temperatures = []
        for sensor in self.catalog.sensors_by_role(MetricRole.RAM_TEMP):
            try:
                value = float(snapshot.values[sensor.id])
                if math.isfinite(value):
                    ram_temperatures.append(value)
            except (KeyError, TypeError, ValueError):
                continue
        if ram_temperatures:
            data['ram_temp'] = max(ram_temperatures)

        used_sensor = self._sensor_for_role(MetricRole.GPU_VRAM_USED, device_id=gpu_device_id)
        total_sensor = self._sensor_for_role(MetricRole.GPU_VRAM_TOTAL, device_id=gpu_device_id)
        if used_sensor and total_sensor:
            used = snapshot.values.get(used_sensor.id)
            total = snapshot.values.get(total_sensor.id)
            if used is not None and total is not None and total > 0:
                used_gb = self._value_as_gb(used_sensor, used)
                total_gb = self._value_as_gb(total_sensor, total)
                data.update({
                    "vram_used_gb": used_gb,
                    "vram_total_gb": total_gb,
                    "vram_percent": min(100.0, (used / total) * 100),
                })

        storage_values = []
        for sensor_id, sensor in self.storage_sensors.items():
            value = snapshot.values.get(sensor_id)
            if value is not None:
                storage_values.append({
                    "key": sensor.id,
                    "name": self.storage_display_names.get(sensor.id, sensor.name),
                    "temp": value,
                })
        if storage_values:
            data["storage_temps"] = storage_values

        from hanluku_system_monitor.hardware.fans import valid_rpm

        data['fan_rpms'] = {
            sensor.id: valid_rpm(snapshot.values.get(sensor.id))
            for sensor in self.catalog.sensors
            if sensor.kind == SensorKind.FAN and sensor.unit.upper() == 'RPM'
        }

        custom_values: dict[str, float] = {}
        for config in (custom_sensors or {}).values():
            if not config.get("enabled", True) or not config.get("compatible", True):
                continue
            lookup_id = str(
                config.get("sensor_id")
                or config.get("identifier")
                or config.get("native_id")
                or ""
            ).strip()
            if not lookup_id:
                continue
            configured_provider = str(config.get("provider") or "").strip()
            sensor = self.catalog.get_sensor(lookup_id) or next(
                (
                    item
                    for item in self.catalog.sensors
                    if item.native_id == lookup_id
                ),
                None,
            )
            if sensor and configured_provider and sensor.provider != configured_provider:
                continue
            if sensor and sensor.id in snapshot.values:
                output_id = str(
                    config.get("identifier")
                    or config.get("native_id")
                    or sensor.native_id
                )
                custom_values[output_id] = snapshot.values[sensor.id]
        if custom_values:
            data["custom_sensors"] = custom_values
        return data

    def collect_monitor_data(
        self,
        custom_sensors: dict[str, dict[str, Any]] | None = None,
        excluded_sensor_ids: set[str] | None = None,
    ) -> tuple[dict[str, Any], SensorSnapshot]:
        excluded = excluded_sensor_ids or set()
        requested_ids = [
            sensor.id for sensor in self.catalog.sensors if sensor.id not in excluded
        ]
        snapshot = self.provider.read(requested_ids)
        return self.format_monitor_data(snapshot, custom_sensors), snapshot

    def _set_operation_result(
        self,
        success: bool,
        message: str,
        **details: Any,
    ) -> HardwareOperationResult:
        self.last_operation_result = HardwareOperationResult(success, message, details)
        return self.last_operation_result

    def redetect_hardware(self, reset_cache: bool = False) -> HardwareOperationResult:
        try:
            self.catalog = self.provider.refresh(reset_cache=reset_cache)
            self.apply_hardware_selection(self.selected_cpu_id, self.selected_gpu_id)
            return self._set_operation_result(
                True,
                "Hardware configuration refreshed",
                reset_cache=reset_cache,
                device_count=len(self.catalog.devices),
                sensor_count=len(self.catalog.sensors),
            )
        except Exception as exc:
            logging.exception("Hardware refresh failed")
            return self._set_operation_result(False, str(exc), reset_cache=reset_cache)

    def reset_sensor_cache(self) -> bool:
        return self.redetect_hardware(reset_cache=True).success

    def refresh_hardware_detection(self) -> bool:
        return self.redetect_hardware(reset_cache=False).success

    def run_sensor_diagnosis(self) -> str:
        report = self.provider.diagnostics().render_text()
        if sys.platform.startswith("linux"):
            from hanluku_system_monitor.utils.desktop_session import detect_desktop_session

            report = f"{report}\n\n{detect_desktop_session().render()}"
        return report

    def get_detailed_sensor_info(self, hardware_name: str) -> dict[str, Any]:
        device = next(
            (
                item
                for item in self.catalog.devices
                if hardware_name in (item.id, item.native_id, item.name)
            ),
            None,
        )
        if not device:
            return {}
        sensors = self.catalog.sensors_for_device(device.id, include_descendants=True)
        return {
            "hardware_name": device.name,
            "hardware_type": device.kind.value,
            "identifier": device.id,
            "sensors": [
                {
                    "name": sensor.name,
                    "type": sensor.kind.value,
                    "identifier": sensor.id,
                    "native_id": sensor.native_id,
                    "provider": sensor.provider,
                    "unit": sensor.unit,
                    "role": sensor.role.value if sensor.role else None,
                }
                for sensor in sensors
            ],
            "sensor_count": len(sensors),
        }

    def test_sensor_recognition(self, canonical_name: str, hardware_name: str) -> str:
        role = CANONICAL_ROLE_MAP.get(canonical_name)
        device = next(
            (
                item
                for item in self.catalog.devices
                if hardware_name in (item.id, item.native_id, item.name)
            ),
            None,
        )
        if role is None:
            return f"Unknown canonical sensor role: {canonical_name}"
        if device is None:
            return f"Hardware '{hardware_name}' not found"
        matches = [
            sensor
            for sensor in self.catalog.sensors_for_device(device.id, include_descendants=True)
            if sensor.role == role
        ]
        if not matches:
            return f"No sensor mapped to {canonical_name} on {device.name}"
        return "\n".join(
            f"{canonical_name}: {sensor.name} ({sensor.id})"
            for sensor in matches
        )

    def test_custom_sensor(self, identifier: str) -> float | None:
        sensor = self.catalog.get_sensor(identifier) or next(
            (item for item in self.catalog.sensors if item.native_id == identifier),
            None,
        )
        if not sensor:
            return None
        return self.provider.read([sensor.id]).values.get(sensor.id)

    def get_available_disks(self) -> list[str]:
        if not PSUTIL_AVAILABLE:
            return []
        try:
            return sorted((psutil.disk_io_counters(perdisk=True) or {}).keys())
        except Exception:
            logging.exception("Failed to enumerate disks")
            return []

    def get_available_network_interfaces(self) -> list[str]:
        if not PSUTIL_AVAILABLE:
            return ["all"]
        try:
            return ["all", *sorted((psutil.net_io_counters(pernic=True) or {}).keys())]
        except Exception:
            logging.exception("Failed to enumerate network interfaces")
            return ["all"]

    def get_available_disk_partitions(self) -> list[str]:
        if not PSUTIL_AVAILABLE:
            return []
        partitions: list[str] = []
        try:
            for partition in psutil.disk_partitions(all=False):
                try:
                    psutil.disk_usage(partition.mountpoint)
                except (PermissionError, OSError):
                    continue
                partitions.append(partition.mountpoint)
        except Exception:
            logging.exception("Failed to enumerate disk partitions")
        return sorted(set(partitions))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.provider.close()
