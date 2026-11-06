from __future__ import annotations

import hashlib
import logging
import os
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


HWMON_INPUT_PATTERN = re.compile(
    r"^(temp|fan|in|curr|power|energy|humidity|freq)(\d+)_(input|average)$"
)

HWMON_SENSOR_SPECS: dict[str, tuple[SensorKind, str, float]] = {
    "temp": (SensorKind.TEMPERATURE, "°C", 1 / 1000),
    "fan": (SensorKind.FAN, "RPM", 1.0),
    "in": (SensorKind.VOLTAGE, "V", 1 / 1000),
    "curr": (SensorKind.CURRENT, "A", 1 / 1000),
    "power": (SensorKind.POWER, "W", 1 / 1_000_000),
    "energy": (SensorKind.ENERGY, "J", 1 / 1_000_000),
    "humidity": (SensorKind.FACTOR, "%", 1 / 1000),
    "freq": (SensorKind.CLOCK, "MHz", 1 / 1_000_000),
}


def stable_hash(value: str, length: int = 20) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:length]


def read_text(path: Path, default: str = "") -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except (OSError, PermissionError):
        return default


def infer_device_kind(name: str, device_path: str) -> DeviceKind:
    # JEDEC memory-module temperature sensors, including DDR5 SPD hubs.
    if name.lower() in {'jc42', 'spd5118'}:
        return DeviceKind.MEMORY
    value = f"{name} {device_path}".lower()
    if any(token in value for token in ("amdgpu", "nouveau", "i915", "xe-gpu")):
        return DeviceKind.GPU
    if any(token in value for token in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")):
        return DeviceKind.CPU
    if any(token in value for token in ("nvme", "drivetemp", "/ata", "/scsi")):
        return DeviceKind.STORAGE
    if any(token in value for token in ("nct", "it87", "asus", "gigabyte", "dell_smm", "wmi")):
        return DeviceKind.MOTHERBOARD
    return DeviceKind.OTHER


def infer_role(
    device_kind: DeviceKind,
    sensor_kind: SensorKind,
    label: str,
    prefix: str,
    index: int,
) -> MetricRole | None:
    normalized = label.lower().replace("_", " ").replace("-", " ")
    if sensor_kind == SensorKind.TEMPERATURE:
        if device_kind == DeviceKind.MEMORY:
            return MetricRole.RAM_TEMP
        if device_kind in (DeviceKind.MOTHERBOARD, DeviceKind.CONTROLLER):
            if re.search(r'\b(dimm\w*|dram)\b', normalized):
                return MetricRole.RAM_TEMP
    if device_kind == DeviceKind.STORAGE and sensor_kind == SensorKind.TEMPERATURE:
        return MetricRole.STORAGE_TEMP

    if device_kind == DeviceKind.CPU and sensor_kind == SensorKind.POWER:
        if 'package' in normalized or normalized.strip() == 'ppt':
            return MetricRole.CPU_PACKAGE_POWER
    if device_kind == DeviceKind.CPU and sensor_kind == SensorKind.TEMPERATURE:
        if any(token in normalized for token in ("package", "physical id", "tctl", "tdie", "cpu")):
            return MetricRole.CPU_PACKAGE_TEMP

    if device_kind != DeviceKind.GPU:
        return None
    if sensor_kind == SensorKind.TEMPERATURE:
        if any(token in normalized for token in ("junction", "hotspot", "hot spot")):
            return MetricRole.GPU_HOTSPOT_TEMP
        if any(token in normalized for token in ("memory", "mem", "vram")):
            return MetricRole.GPU_MEMORY_TEMP
        if any(token in normalized for token in ("edge", "core", "gpu")) or index == 1:
            return MetricRole.GPU_CORE_TEMP
    if sensor_kind == SensorKind.POWER and index == 1:
        return MetricRole.GPU_POWER
    if sensor_kind == SensorKind.CLOCK:
        return MetricRole.GPU_MEMORY_CLOCK if index == 2 else MetricRole.GPU_CORE_CLOCK
    return None


class LinuxHwmonProvider(HardwareProvider):
    provider_name = "linux_hwmon"

    def __init__(
        self,
        roots: Iterable[Path] | None = None,
        *,
        excluded_names: Iterable[str] = (),
        status_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.roots = tuple(roots or (Path("/sys/class/hwmon"),))
        self.excluded_names = {name.lower() for name in excluded_names}
        self.status_callback = status_callback
        self._catalog = HardwareCatalog()
        self._readers: dict[str, tuple[Path, float]] = {}
        self._discovery_errors: list[str] = []

    def _report(self, message: str) -> None:
        if self.status_callback:
            try:
                self.status_callback(message)
            except Exception:
                logging.debug("Linux hwmon status callback failed", exc_info=True)

    def start(self) -> HardwareCatalog:
        self._report("Linux-hwmon-Sensoren werden erkannt...")
        return self._scan()

    def _iter_hwmon_directories(self) -> Iterable[Path]:
        seen: set[str] = set()
        for root in self.roots:
            candidates = root.glob("hwmon*") if root.is_dir() else ()
            for candidate in sorted(candidates):
                key = str(candidate.resolve(strict=False))
                if key in seen:
                    continue
                seen.add(key)
                yield candidate

    def _scan(self) -> HardwareCatalog:
        devices: list[DeviceInfo] = []
        sensors: list[SensorInfo] = []
        self._readers = {}
        self._discovery_errors = []

        for hwmon_dir in self._iter_hwmon_directories():
            name = read_text(hwmon_dir / "name", hwmon_dir.name)
            if name.lower() in self.excluded_names:
                continue
            device_path = (hwmon_dir / "device").resolve(strict=False)
            stable_device_source = f"{name}|{device_path}"
            device_id = f"{self.provider_name}:device:{stable_hash(stable_device_source)}"
            device_kind = infer_device_kind(name, str(device_path))
            device = DeviceInfo(
                id=device_id,
                provider=self.provider_name,
                native_id=str(device_path),
                name=name,
                kind=device_kind,
                metadata={
                    "hwmon_path": str(hwmon_dir),
                    "device_path": str(device_path),
                },
            )
            device_sensors: list[SensorInfo] = []

            try:
                input_files = sorted(hwmon_dir.iterdir())
            except (OSError, PermissionError) as exc:
                self._discovery_errors.append(f"{hwmon_dir}: {exc}")
                continue

            for input_path in input_files:
                match = HWMON_INPUT_PATTERN.match(input_path.name)
                if not match or not input_path.is_file():
                    continue
                prefix, index_text, measurement = match.groups()
                sensor_kind, unit, scale = HWMON_SENSOR_SPECS[prefix]
                index = int(index_text)
                label = read_text(
                    hwmon_dir / f"{prefix}{index}_label",
                    f"{name} {prefix}{index}",
                )
                native_id = f"{device_path}::{input_path.name}"
                sensor_id = (
                    f"{self.provider_name}:sensor:{stable_hash(native_id)}:"
                    f"{prefix}{index}:{measurement}"
                )
                sensor = SensorInfo(
                    id=sensor_id,
                    provider=self.provider_name,
                    native_id=native_id,
                    device_id=device_id,
                    name=label,
                    kind=sensor_kind,
                    unit=unit,
                    role=infer_role(device_kind, sensor_kind, label, prefix, index),
                    metadata={
                        "path": str(input_path),
                        "channel": f"{prefix}{index}",
                        "measurement": measurement,
                    },
                )
                device_sensors.append(sensor)
                self._readers[sensor_id] = (input_path, scale)

            if device_sensors:
                devices.append(device)
                sensors.extend(device_sensors)

        self._catalog = HardwareCatalog.from_iterables(devices, sensors)
        return self._catalog

    def discover(self) -> HardwareCatalog:
        return self._catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        selected = set(sensor_ids) if sensor_ids is not None else set(self._readers)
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
        return SensorSnapshot(values=values, errors=errors)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        return self._scan()

    def diagnostics(self) -> DiagnosticReport:
        snapshot = self.read()
        root_lines = []
        permission_errors = []
        for root in self.roots:
            if not root.exists():
                root_lines.append(f"Root {root}: not present")
            elif not os.access(root, os.R_OK | os.X_OK):
                permission_errors.append(f"Root {root}: insufficient read/search permissions")
            else:
                root_lines.append(f"Root {root}: accessible")
        return DiagnosticReport(
            provider=self.provider_name,
            summary=(
                f"Linux hwmon: {len(self._catalog.devices)} devices, "
                f"{len(self._catalog.sensors)} sensors"
            ),
            lines=tuple([
                *root_lines,
                *(f"{device.name}: {device.native_id}" for device in self._catalog.devices),
            ]),
            errors=tuple([
                *self._discovery_errors,
                *permission_errors,
                *(f"{sensor_id}: {error.message}" for sensor_id, error in snapshot.errors.items()),
            ]),
        )

    def close(self) -> None:
        return None
