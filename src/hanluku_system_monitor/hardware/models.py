from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from time import time
from types import MappingProxyType
from typing import Any, Iterable, Mapping


class DeviceKind(str, Enum):
    CPU = "cpu"
    MEMORY = "memory"
    GPU = "gpu"
    STORAGE = "storage"
    MOTHERBOARD = "motherboard"
    CONTROLLER = "controller"
    NETWORK = "network"
    PSU = "psu"
    OTHER = "other"


class SensorKind(str, Enum):
    TEMPERATURE = "temperature"
    FAN = "fan"
    VOLTAGE = "voltage"
    CURRENT = "current"
    CLOCK = "clock"
    LOAD = "load"
    POWER = "power"
    DATA = "data"
    SMALL_DATA = "small_data"
    FACTOR = "factor"
    FLOW = "flow"
    CONTROL = "control"
    LEVEL = "level"
    THROUGHPUT = "throughput"
    ENERGY = "energy"
    OTHER = "other"


class MetricRole(str, Enum):
    CPU_PACKAGE_TEMP = "cpu_package_temp"
    CPU_PACKAGE_POWER = "cpu_package_power"
    CPU_CORE_CLOCK = "cpu_core_clock"
    RAM_TEMP = "ram_temp"
    GPU_CORE_TEMP = "gpu_core_temp"
    GPU_HOTSPOT_TEMP = "gpu_hotspot_temp"
    GPU_MEMORY_TEMP = "gpu_memory_temp"
    GPU_CORE_CLOCK = "gpu_core_clock"
    GPU_MEMORY_CLOCK = "gpu_memory_clock"
    GPU_POWER = "gpu_power"
    GPU_LOAD = "gpu_load"
    GPU_VRAM_USED = "gpu_vram_used"
    GPU_VRAM_TOTAL = "gpu_vram_total"
    STORAGE_TEMP = "storage_temp"


def _immutable_metadata(metadata: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return MappingProxyType(dict(metadata or {}))


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    id: str
    provider: str
    native_id: str
    name: str
    kind: DeviceKind
    parent_id: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.provider or not self.native_id:
            raise ValueError("Device ids and provider must not be empty")
        object.__setattr__(self, "metadata", _immutable_metadata(self.metadata))


@dataclass(frozen=True, slots=True)
class SensorInfo:
    id: str
    provider: str
    native_id: str
    device_id: str
    name: str
    kind: SensorKind
    unit: str
    role: MetricRole | None = None
    readable: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.provider or not self.native_id or not self.device_id:
            raise ValueError("Sensor ids, device id and provider must not be empty")
        object.__setattr__(self, "metadata", _immutable_metadata(self.metadata))


@dataclass(frozen=True, slots=True)
class HardwareCatalog:
    devices: tuple[DeviceInfo, ...] = ()
    sensors: tuple[SensorInfo, ...] = ()

    def __post_init__(self) -> None:
        device_ids = [device.id for device in self.devices]
        sensor_ids = [sensor.id for sensor in self.sensors]
        if len(device_ids) != len(set(device_ids)):
            raise ValueError("Hardware catalog contains duplicate device ids")
        if len(sensor_ids) != len(set(sensor_ids)):
            raise ValueError("Hardware catalog contains duplicate sensor ids")
        known_devices = set(device_ids)
        missing = {sensor.device_id for sensor in self.sensors} - known_devices
        if missing:
            raise ValueError(f"Sensors reference unknown devices: {sorted(missing)}")

    @classmethod
    def from_iterables(
        cls,
        devices: Iterable[DeviceInfo],
        sensors: Iterable[SensorInfo],
    ) -> "HardwareCatalog":
        return cls(tuple(devices), tuple(sensors))

    def get_device(self, device_id: str) -> DeviceInfo | None:
        return next((device for device in self.devices if device.id == device_id), None)

    def get_sensor(self, sensor_id: str) -> SensorInfo | None:
        return next((sensor for sensor in self.sensors if sensor.id == sensor_id), None)

    def devices_by_kind(self, kind: DeviceKind) -> tuple[DeviceInfo, ...]:
        return tuple(device for device in self.devices if device.kind == kind)

    def sensors_for_device(
        self,
        device_id: str,
        *,
        include_descendants: bool = False,
    ) -> tuple[SensorInfo, ...]:
        device_ids = {device_id}
        if include_descendants:
            changed = True
            while changed:
                changed = False
                for device in self.devices:
                    if device.parent_id in device_ids and device.id not in device_ids:
                        device_ids.add(device.id)
                        changed = True
        return tuple(sensor for sensor in self.sensors if sensor.device_id in device_ids)

    def sensors_by_role(
        self,
        role: MetricRole,
        *,
        device_id: str | None = None,
    ) -> tuple[SensorInfo, ...]:
        return tuple(
            sensor
            for sensor in self.sensors
            if sensor.role == role and (device_id is None or sensor.device_id == device_id)
        )


@dataclass(frozen=True, slots=True)
class SensorReadError:
    sensor_id: str
    message: str
    recoverable: bool = True


@dataclass(frozen=True, slots=True)
class SensorSnapshot:
    values: Mapping[str, float] = field(default_factory=dict)
    errors: Mapping[str, SensorReadError] = field(default_factory=dict)
    timestamp: float = field(default_factory=time)

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))
        object.__setattr__(self, "errors", MappingProxyType(dict(self.errors)))


@dataclass(frozen=True, slots=True)
class CapabilitySet:
    provider_names: frozenset[str] = frozenset()
    roles: frozenset[MetricRole] = frozenset()
    sensor_kinds: frozenset[SensorKind] = frozenset()

    @classmethod
    def from_catalog(cls, catalog: HardwareCatalog) -> "CapabilitySet":
        return cls(
            provider_names=frozenset(sensor.provider for sensor in catalog.sensors),
            roles=frozenset(sensor.role for sensor in catalog.sensors if sensor.role is not None),
            sensor_kinds=frozenset(sensor.kind for sensor in catalog.sensors),
        )

    def supports(self, role: MetricRole) -> bool:
        return role in self.roles


@dataclass(frozen=True, slots=True)
class DiagnosticReport:
    provider: str
    summary: str
    lines: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    def render_text(self) -> str:
        parts = [self.summary]
        parts.extend(self.lines)
        if self.errors:
            parts.append("")
            parts.append("Errors:")
            parts.extend(f"- {error}" for error in self.errors)
        return "\n".join(parts)
