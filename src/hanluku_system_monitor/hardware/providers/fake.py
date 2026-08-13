"""Deterministic provider used by UI, service and contract tests."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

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


class FakeHardwareProvider(HardwareProvider):
    """A complete, configurable provider with stable IDs and no native runtime."""

    provider_name = "fake"

    def __init__(
        self,
        *,
        gpu_count: int = 1,
        failed_sensor_ids: Iterable[str] = (),
        value_overrides: Mapping[str, float] | None = None,
    ) -> None:
        self.gpu_count = max(0, gpu_count)
        self.failed_sensor_ids = set(failed_sensor_ids)
        self.closed = False
        self.close_count = 0
        self._catalog, self._values = self._build_catalog()
        self._values.update(value_overrides or {})

    def _build_catalog(self) -> tuple[HardwareCatalog, dict[str, float]]:
        cpu = DeviceInfo("fake:cpu:0", self.provider_name, "cpu0", "Fake CPU", DeviceKind.CPU)
        storage = DeviceInfo(
            "fake:storage:0",
            self.provider_name,
            "storage0",
            "Fake NVMe",
            DeviceKind.STORAGE,
        )
        devices = [cpu, storage]
        sensors = [
            SensorInfo(
                "fake:cpu:0:package",
                self.provider_name,
                "cpu0/package",
                cpu.id,
                "CPU Package",
                SensorKind.TEMPERATURE,
                "°C",
                MetricRole.CPU_PACKAGE_TEMP,
            ),
            SensorInfo(
                "fake:cpu:0:fan",
                self.provider_name,
                "cpu0/fan",
                cpu.id,
                "CPU Fan",
                SensorKind.FAN,
                "RPM",
            ),
            SensorInfo(
                "fake:storage:0:temperature",
                self.provider_name,
                "storage0/temperature",
                storage.id,
                "Composite",
                SensorKind.TEMPERATURE,
                "°C",
                MetricRole.STORAGE_TEMP,
            ),
        ]
        values = {
            "fake:cpu:0:package": 52.5,
            "fake:cpu:0:fan": 1200.0,
            "fake:storage:0:temperature": 39.0,
        }
        for index in range(self.gpu_count):
            gpu = DeviceInfo(
                f"fake:gpu:{index}",
                self.provider_name,
                f"gpu{index}",
                f"Fake GPU {index}",
                DeviceKind.GPU,
                metadata={"pci_bus_id": f"0000:{index + 1:02x}:00.0"},
            )
            devices.append(gpu)
            gpu_sensors = (
                ("temperature", "Core", SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP, 61.0 + index),
                ("load", "GPU Load", SensorKind.LOAD, "%", MetricRole.GPU_LOAD, 35.0),
                ("vram-used", "VRAM Used", SensorKind.DATA, "B", MetricRole.GPU_VRAM_USED, 2 * 1024**3),
                ("vram-total", "VRAM Total", SensorKind.DATA, "B", MetricRole.GPU_VRAM_TOTAL, 8 * 1024**3),
                ("clock-core", "Core Clock", SensorKind.CLOCK, "MHz", MetricRole.GPU_CORE_CLOCK, 1800.0),
                ("power", "GPU Power", SensorKind.POWER, "W", MetricRole.GPU_POWER, 125.0),
            )
            for suffix, name, kind, unit, role, value in gpu_sensors:
                sensor_id = f"{gpu.id}:{suffix}"
                sensors.append(SensorInfo(
                    sensor_id,
                    self.provider_name,
                    f"gpu{index}/{suffix}",
                    gpu.id,
                    name,
                    kind,
                    unit,
                    role,
                ))
                values[sensor_id] = value
        return HardwareCatalog.from_iterables(devices, sensors), values

    def start(self) -> HardwareCatalog:
        self.closed = False
        return self._catalog

    def discover(self) -> HardwareCatalog:
        return self._catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        selected = set(sensor_ids) if sensor_ids is not None else set(self._values)
        known = selected & set(self._values)
        errors = {
            sensor_id: SensorReadError(sensor_id, "Simulated read failure")
            for sensor_id in known & self.failed_sensor_ids
        }
        values = {
            sensor_id: self._values[sensor_id]
            for sensor_id in known - set(errors)
        }
        return SensorSnapshot(values=values, errors=errors)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        return self._catalog

    def diagnostics(self) -> DiagnosticReport:
        return DiagnosticReport(
            self.provider_name,
            f"Fake hardware: {len(self._catalog.devices)} devices, {len(self._catalog.sensors)} sensors",
            errors=tuple(f"{sensor_id}: simulated failure" for sensor_id in sorted(self.failed_sensor_ids)),
        )

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.close_count += 1
