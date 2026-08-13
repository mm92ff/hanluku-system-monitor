from __future__ import annotations

from collections.abc import Iterable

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
from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.ui.widgets.sensor_diagnosis_window import build_sensor_export_rows


class ServiceFakeProvider(HardwareProvider):
    provider_name = "service_fake"

    def __init__(self) -> None:
        self.closed = 0
        self.cpu = DeviceInfo("fake:cpu", self.provider_name, "cpu", "CPU", DeviceKind.CPU)
        self.gpu = DeviceInfo("fake:gpu", self.provider_name, "gpu", "GPU", DeviceKind.GPU)
        self.disk = DeviceInfo("fake:disk", self.provider_name, "disk", "Disk", DeviceKind.STORAGE)
        self.sensors = (
            SensorInfo("fake:cpu:temp", self.provider_name, "cpu-temp", self.cpu.id, "Package", SensorKind.TEMPERATURE, "°C", MetricRole.CPU_PACKAGE_TEMP),
            SensorInfo("fake:gpu:temp", self.provider_name, "gpu-temp", self.gpu.id, "Core", SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP),
            SensorInfo("fake:gpu:used", self.provider_name, "gpu-used", self.gpu.id, "Used", SensorKind.DATA, "B", MetricRole.GPU_VRAM_USED),
            SensorInfo("fake:gpu:total", self.provider_name, "gpu-total", self.gpu.id, "Total", SensorKind.DATA, "B", MetricRole.GPU_VRAM_TOTAL),
            SensorInfo("fake:disk:temp", self.provider_name, "disk-temp", self.disk.id, "Composite", SensorKind.TEMPERATURE, "°C", MetricRole.STORAGE_TEMP),
            SensorInfo("fake:fan", self.provider_name, "fan-native", self.cpu.id, "Fan", SensorKind.FAN, "RPM"),
        )
        self.catalog = HardwareCatalog((self.cpu, self.gpu, self.disk), self.sensors)
        self.values = {
            "fake:cpu:temp": 55.0,
            "fake:gpu:temp": 60.0,
            "fake:gpu:used": 2 * 1024**3,
            "fake:gpu:total": 8 * 1024**3,
            "fake:disk:temp": 41.0,
            "fake:fan": 1200.0,
        }

    def start(self):
        return self.catalog

    def discover(self):
        return self.catalog

    def read(self, sensor_ids: Iterable[str] | None = None):
        ids = set(sensor_ids) if sensor_ids is not None else set(self.values)
        return SensorSnapshot({key: value for key, value in self.values.items() if key in ids})

    def refresh(self, *, reset_cache=False):
        return self.catalog

    def diagnostics(self):
        return DiagnosticReport(self.provider_name, "ok")

    def close(self):
        self.closed += 1


def test_service_formats_selected_roles_storage_and_custom_sensor():
    service = HardwareService(provider=ServiceFakeProvider())
    selection = service.apply_hardware_selection("auto", "auto")
    assert selection.cpu_identifier == "fake:cpu"
    assert selection.gpu_identifier == "fake:gpu"

    data, snapshot = service.collect_monitor_data({
        "fan": {"identifier": "fan-native", "enabled": True},
    })
    assert data["cpu_temp"] == 55.0
    assert data["gpu_core_temp"] == 60.0
    assert data["vram_used_gb"] == 2.0
    assert data["vram_total_gb"] == 8.0
    assert data["vram_percent"] == 25.0
    assert data["storage_temps"][0]["key"] == "fake:disk:temp"
    assert data["custom_sensors"] == {"fan-native": 1200.0}
    assert snapshot.errors == {}


def test_service_accepts_native_device_ids_and_stable_sensor_ids():
    service = HardwareService(provider=ServiceFakeProvider())
    selection = service.apply_hardware_selection("cpu", "gpu")
    assert selection.cpu_identifier == "fake:cpu"
    assert service.test_custom_sensor("fan-native") == 1200.0
    assert service.test_custom_sensor("fake:fan") == 1200.0


def test_service_rejects_custom_sensor_from_different_provider():
    provider = ServiceFakeProvider()
    service = HardwareService(provider=provider)

    data = service.format_monitor_data(
        provider.read(),
        {
            "fan": {
                "identifier": "fan-native",
                "provider": "windows_lhm",
            },
        },
    )

    assert "custom_sensors" not in data


def test_service_refresh_and_close_delegate_to_provider():
    provider = ServiceFakeProvider()
    service = HardwareService(provider=provider)
    result = service.redetect_hardware(reset_cache=True)
    assert result.success
    assert result.details["device_count"] == 3
    service.close()
    service.close()
    assert provider.closed == 1


def test_diagnosis_export_contains_normalized_identity_and_read_status():
    provider = ServiceFakeProvider()
    service = HardwareService(provider=provider)
    failed_id = "fake:fan"
    snapshot = SensorSnapshot(
        values={key: value for key, value in provider.values.items() if key != failed_id},
        errors={failed_id: SensorReadError(failed_id, "permission denied")},
    )

    header, rows = build_sensor_export_rows(service, snapshot)

    assert header == [
        "Hardware", "Hardware Type", "Sensor Name", "Sensor Type", "Value",
        "Unit", "Stable ID", "Native ID", "Provider", "Role", "Read Status", "Error",
    ]
    fan_row = next(row for row in rows if row[6] == failed_id)
    assert fan_row[7] == "fan-native"
    assert fan_row[8] == "service_fake"
    assert fan_row[10:] == ["error", "permission denied"]
