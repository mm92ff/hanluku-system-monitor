from __future__ import annotations

import logging
from ctypes import byref
from collections.abc import Callable, Iterable
from typing import Any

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


class NvidiaNvmlProvider(HardwareProvider):
    provider_name = "nvidia_nvml"

    def __init__(self, nvml_module: Any | None = None) -> None:
        self._nvml = nvml_module
        self._catalog = HardwareCatalog()
        self._readers: dict[str, Callable[[], float]] = {}
        self._started = False
        self._error: str | None = None

    @staticmethod
    def _text(value: Any) -> str:
        return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value)

    def _load_module(self) -> Any:
        if self._nvml is None:
            import pynvml

            self._nvml = pynvml
        return self._nvml

    def start(self) -> HardwareCatalog:
        if self._started:
            return self._catalog
        try:
            nvml = self._load_module()
            nvml.nvmlInit()
            self._started = True
            self._error = None
            return self._scan()
        except Exception as exc:
            self._error = str(exc)
            logging.info("NVIDIA NVML is unavailable: %s", exc)
            self._catalog = HardwareCatalog()
            return self._catalog

    def _add_sensor(
        self,
        sensors: list[SensorInfo],
        *,
        device: DeviceInfo,
        suffix: str,
        name: str,
        kind: SensorKind,
        unit: str,
        role: MetricRole | None,
        reader: Callable[[], float],
    ) -> None:
        sensor_id = f"{device.id}:{suffix}"
        try:
            float(reader())
        except Exception:
            return
        sensors.append(SensorInfo(
            id=sensor_id,
            provider=self.provider_name,
            native_id=suffix,
            device_id=device.id,
            name=name,
            kind=kind,
            unit=unit,
            role=role,
        ))
        self._readers[sensor_id] = reader

    def _read_fan_rpm(self, handle, index: int) -> float:
        nvml = self._load_module()
        if index == 0:
            return nvml.nvmlDeviceGetFanSpeedRPM(handle)
        # The installed Python wrapper exposes only fan 0. Use its native ABI
        # for further indices, with the same versioned structure/error check.
        info = nvml.c_nvmlFanSpeedInfo_t()
        info.version = nvml.nvmlFanSpeedInfo_v1
        info.fan = index
        function = nvml._nvmlGetFunctionPointer('nvmlDeviceGetFanSpeedRPM')
        nvml._nvmlCheckReturn(function(handle, byref(info)))
        return info.speed

    def _scan(self) -> HardwareCatalog:
        nvml = self._load_module()
        devices: list[DeviceInfo] = []
        sensors: list[SensorInfo] = []
        self._readers = {}

        for index in range(nvml.nvmlDeviceGetCount()):
            handle = nvml.nvmlDeviceGetHandleByIndex(index)
            uuid = self._text(nvml.nvmlDeviceGetUUID(handle))
            name = self._text(nvml.nvmlDeviceGetName(handle))
            pci_bus_id = ""
            try:
                pci_info = nvml.nvmlDeviceGetPciInfo(handle)
                pci_bus_id = self._text(
                    getattr(pci_info, "busId", None)
                    or getattr(pci_info, "busIdLegacy", "")
                )
            except Exception:
                pass
            device = DeviceInfo(
                id=f"{self.provider_name}:gpu:{uuid}",
                provider=self.provider_name,
                native_id=uuid,
                name=name,
                kind=DeviceKind.GPU,
                metadata={"index": index, "uuid": uuid, "pci_bus_id": pci_bus_id},
            )
            devices.append(device)

            self._add_sensor(
                sensors,
                device=device,
                suffix="temperature:core",
                name="GPU Core",
                kind=SensorKind.TEMPERATURE,
                unit="°C",
                role=MetricRole.GPU_CORE_TEMP,
                reader=lambda h=handle: nvml.nvmlDeviceGetTemperature(h, nvml.NVML_TEMPERATURE_GPU),
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="load:gpu",
                name="GPU Load",
                kind=SensorKind.LOAD,
                unit="%",
                role=MetricRole.GPU_LOAD,
                reader=lambda h=handle: nvml.nvmlDeviceGetUtilizationRates(h).gpu,
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="memory:used",
                name="VRAM Used",
                kind=SensorKind.DATA,
                unit="B",
                role=MetricRole.GPU_VRAM_USED,
                reader=lambda h=handle: nvml.nvmlDeviceGetMemoryInfo(h).used,
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="memory:total",
                name="VRAM Total",
                kind=SensorKind.DATA,
                unit="B",
                role=MetricRole.GPU_VRAM_TOTAL,
                reader=lambda h=handle: nvml.nvmlDeviceGetMemoryInfo(h).total,
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="clock:graphics",
                name="GPU Core Clock",
                kind=SensorKind.CLOCK,
                unit="MHz",
                role=MetricRole.GPU_CORE_CLOCK,
                reader=lambda h=handle: nvml.nvmlDeviceGetClockInfo(h, nvml.NVML_CLOCK_GRAPHICS),
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="clock:memory",
                name="GPU Memory Clock",
                kind=SensorKind.CLOCK,
                unit="MHz",
                role=MetricRole.GPU_MEMORY_CLOCK,
                reader=lambda h=handle: nvml.nvmlDeviceGetClockInfo(h, nvml.NVML_CLOCK_MEM),
            )
            self._add_sensor(
                sensors,
                device=device,
                suffix="power:draw",
                name="GPU Power",
                kind=SensorKind.POWER,
                unit="W",
                role=MetricRole.GPU_POWER,
                reader=lambda h=handle: nvml.nvmlDeviceGetPowerUsage(h) / 1000,
            )

            if hasattr(nvml, 'nvmlDeviceGetFanSpeedRPM'):
                try:
                    fan_count = nvml.nvmlDeviceGetNumFans(handle)
                except Exception:
                    fan_count = 1
                for fan_index in range(fan_count):
                    self._add_sensor(
                        sensors, device=device, suffix=f'fan:{fan_index}',
                        name=f'GPU Fan {fan_index + 1}', kind=SensorKind.FAN,
                        unit='RPM', role=None,
                        reader=lambda h=handle, i=fan_index: self._read_fan_rpm(h, i),
                    )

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
            try:
                values[sensor_id] = float(reader())
            except Exception as exc:
                errors[sensor_id] = SensorReadError(sensor_id, str(exc))
        return SensorSnapshot(values=values, errors=errors)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        if not self._started:
            return self.start()
        try:
            return self._scan()
        except Exception as exc:
            self._error = str(exc)
            return self._catalog

    def diagnostics(self) -> DiagnosticReport:
        lines: tuple[str, ...] = ()
        if self._started:
            try:
                lines = (f"Driver: {self._text(self._load_module().nvmlSystemGetDriverVersion())}",)
            except Exception:
                pass
        return DiagnosticReport(
            provider=self.provider_name,
            summary=(
                f"NVIDIA NVML: {len(self._catalog.devices)} devices, "
                f"{len(self._catalog.sensors)} sensors"
            ),
            lines=lines,
            errors=(self._error,) if self._error else (),
        )

    def close(self) -> None:
        if not self._started:
            return
        try:
            self._load_module().nvmlShutdown()
        except Exception:
            logging.debug("NVML shutdown failed", exc_info=True)
        finally:
            self._started = False
