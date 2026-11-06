from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from pathlib import Path

from hanluku_system_monitor.hardware.models import (
    DeviceInfo,
    DeviceKind,
    DiagnosticReport,
    HardwareCatalog,
    MetricRole,
    SensorInfo,
    SensorKind,
    SensorReadError,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider
from hanluku_system_monitor.hardware.providers.linux_hwmon import (
    HWMON_INPUT_PATTERN,
    HWMON_SENSOR_SPECS,
    infer_role,
    read_text,
    stable_hash,
)


class AmdGpuProvider(HardwareProvider):
    provider_name = "amd_amdgpu"

    def __init__(self, drm_root: Path = Path("/sys/class/drm")) -> None:
        self.drm_root = drm_root
        self._catalog = HardwareCatalog()
        self._readers: dict[str, tuple[Path, float]] = {}
        self._callable_readers: dict[str, Callable[[], float]] = {}
        self._errors: list[str] = []

    @staticmethod
    def _is_card(path: Path) -> bool:
        return re.fullmatch(r"card\d+", path.name) is not None

    @staticmethod
    def _uses_amdgpu(device_path: Path) -> bool:
        driver_link = device_path / "driver"
        try:
            return driver_link.resolve(strict=True).name == "amdgpu"
        except (OSError, FileNotFoundError):
            return read_text(device_path / "uevent").find("DRIVER=amdgpu") >= 0

    def start(self) -> HardwareCatalog:
        return self._scan()

    def _add_path_sensor(
        self,
        sensors: list[SensorInfo],
        device: DeviceInfo,
        *,
        path: Path,
        suffix: str,
        name: str,
        kind: SensorKind,
        unit: str,
        role: MetricRole | None,
        scale: float,
    ) -> None:
        if not path.is_file():
            return
        sensor_id = f"{device.id}:{suffix}"
        sensors.append(SensorInfo(
            id=sensor_id,
            provider=self.provider_name,
            native_id=str(path.resolve(strict=False)),
            device_id=device.id,
            name=name,
            kind=kind,
            unit=unit,
            role=role,
            metadata={"path": str(path)},
        ))
        self._readers[sensor_id] = (path, scale)

    def _add_callable_sensor(
        self,
        sensors: list[SensorInfo],
        device: DeviceInfo,
        *,
        path: Path,
        suffix: str,
        name: str,
        role: MetricRole,
        reader: Callable[[], float],
    ) -> None:
        try:
            reader()
        except (OSError, PermissionError, ValueError):
            return
        sensor_id = f"{device.id}:{suffix}"
        sensors.append(SensorInfo(
            id=sensor_id,
            provider=self.provider_name,
            native_id=str(path.resolve(strict=False)),
            device_id=device.id,
            name=name,
            kind=SensorKind.CLOCK,
            unit="MHz",
            role=role,
            metadata={"path": str(path), "format": "amdgpu_dpm"},
        ))
        self._callable_readers[sensor_id] = reader

    @staticmethod
    def _read_active_dpm_clock(path: Path) -> float:
        lines = path.read_text(encoding="ascii", errors="replace").splitlines()
        active = next((line for line in lines if "*" in line), "")
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([GMK]?Hz)", active, re.IGNORECASE)
        if not match:
            raise ValueError(f"No active DPM clock in {path}")
        value = float(match.group(1))
        unit = match.group(2).lower()
        return value * {"ghz": 1000.0, "mhz": 1.0, "khz": 0.001, "hz": 0.000001}[unit]

    def _scan(self) -> HardwareCatalog:
        devices: list[DeviceInfo] = []
        sensors: list[SensorInfo] = []
        self._readers = {}
        self._callable_readers = {}
        self._errors = []

        if not self.drm_root.is_dir():
            self._catalog = HardwareCatalog()
            return self._catalog

        for card in sorted(self.drm_root.iterdir()):
            if not self._is_card(card):
                continue
            device_path = card / "device"
            if not device_path.exists() or not self._uses_amdgpu(device_path):
                continue
            real_device_path = device_path.resolve(strict=False)
            unique_id = read_text(device_path / "unique_id")
            native_id = unique_id or str(real_device_path)
            product_name = read_text(device_path / "product_name")
            device = DeviceInfo(
                id=f"{self.provider_name}:gpu:{stable_hash(native_id)}",
                provider=self.provider_name,
                native_id=native_id,
                name=product_name or f"AMD GPU ({card.name})",
                kind=DeviceKind.GPU,
                metadata={
                    "card": card.name,
                    "device_path": str(real_device_path),
                    "unique_id": unique_id,
                },
            )
            devices.append(device)

            self._add_path_sensor(
                sensors,
                device,
                path=device_path / "gpu_busy_percent",
                suffix="load:gpu",
                name="GPU Load",
                kind=SensorKind.LOAD,
                unit="%",
                role=MetricRole.GPU_LOAD,
                scale=1.0,
            )
            self._add_path_sensor(
                sensors,
                device,
                path=device_path / "mem_info_vram_used",
                suffix="memory:used",
                name="VRAM Used",
                kind=SensorKind.DATA,
                unit="B",
                role=MetricRole.GPU_VRAM_USED,
                scale=1.0,
            )
            self._add_path_sensor(
                sensors,
                device,
                path=device_path / "mem_info_vram_total",
                suffix="memory:total",
                name="VRAM Total",
                kind=SensorKind.DATA,
                unit="B",
                role=MetricRole.GPU_VRAM_TOTAL,
                scale=1.0,
            )

            hwmon_root = device_path / "hwmon"
            for hwmon_dir in sorted(hwmon_root.glob("hwmon*")):
                try:
                    files = sorted(hwmon_dir.iterdir())
                except (OSError, PermissionError) as exc:
                    self._errors.append(f"{hwmon_dir}: {exc}")
                    continue
                seen_roles: set[MetricRole] = set()
                for input_path in files:
                    match = HWMON_INPUT_PATTERN.match(input_path.name)
                    if not match or not input_path.is_file():
                        continue
                    prefix, index_text, measurement = match.groups()
                    index = int(index_text)
                    sensor_kind, unit, scale = HWMON_SENSOR_SPECS[prefix]
                    label = read_text(
                        hwmon_dir / f"{prefix}{index}_label",
                        f"{prefix}{index}",
                    )
                    role = infer_role(DeviceKind.GPU, sensor_kind, label, prefix, index)
                    if sensor_kind == SensorKind.FAN:
                        self._add_path_sensor(
                            sensors, device, path=input_path, suffix=f'hwmon:fan{index}',
                            name=label, kind=sensor_kind, unit=unit, role=None, scale=scale,
                        )
                        continue
                    if role is None or role in seen_roles:
                        continue
                    # Prefer average power if both average and input exist; all
                    # other roles use the first stable channel.
                    if role == MetricRole.GPU_POWER and measurement == "input" and (
                        hwmon_dir / f"{prefix}{index}_average"
                    ).is_file():
                        continue
                    seen_roles.add(role)
                    self._add_path_sensor(
                        sensors,
                        device,
                        path=input_path,
                        suffix=f"hwmon:{role.value}",
                        name=label,
                        kind=sensor_kind,
                        unit=unit,
                        role=role,
                        scale=scale,
                    )

            existing_roles = {
                sensor.role for sensor in sensors if sensor.device_id == device.id
            }
            for filename, suffix, name, role in (
                ("pp_dpm_sclk", "dpm:clock:core", "GPU Core Clock", MetricRole.GPU_CORE_CLOCK),
                ("pp_dpm_mclk", "dpm:clock:memory", "GPU Memory Clock", MetricRole.GPU_MEMORY_CLOCK),
            ):
                if role in existing_roles:
                    continue
                dpm_path = device_path / filename
                self._add_callable_sensor(
                    sensors,
                    device,
                    path=dpm_path,
                    suffix=suffix,
                    name=name,
                    role=role,
                    reader=lambda p=dpm_path: self._read_active_dpm_clock(p),
                )

        self._catalog = HardwareCatalog.from_iterables(devices, sensors)
        return self._catalog

    def discover(self) -> HardwareCatalog:
        return self._catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        selected = (
            set(sensor_ids)
            if sensor_ids is not None
            else set(self._readers) | set(self._callable_readers)
        )
        values: dict[str, float] = {}
        errors: dict[str, SensorReadError] = {}
        for sensor_id in selected:
            reader = self._readers.get(sensor_id)
            if reader is None:
                continue
            path, scale = reader
            try:
                values[sensor_id] = float(path.read_text(encoding="ascii").strip()) * scale
            except (OSError, PermissionError, ValueError) as exc:
                errors[sensor_id] = SensorReadError(sensor_id, str(exc))
        for sensor_id in selected:
            reader = self._callable_readers.get(sensor_id)
            if reader is None:
                continue
            try:
                values[sensor_id] = float(reader())
            except (OSError, PermissionError, ValueError) as exc:
                errors[sensor_id] = SensorReadError(sensor_id, str(exc))
        return SensorSnapshot(values=values, errors=errors)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        return self._scan()

    def diagnostics(self) -> DiagnosticReport:
        return DiagnosticReport(
            provider=self.provider_name,
            summary=(
                f"AMD amdgpu: {len(self._catalog.devices)} devices, "
                f"{len(self._catalog.sensors)} sensors"
            ),
            errors=tuple(self._errors),
        )

    def close(self) -> None:
        return None
