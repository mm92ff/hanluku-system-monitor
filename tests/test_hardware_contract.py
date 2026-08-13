from __future__ import annotations

from collections.abc import Iterable

import pytest

from hanluku_system_monitor.hardware.models import (
    CapabilitySet,
    DeviceInfo,
    DeviceKind,
    DiagnosticReport,
    HardwareCatalog,
    MetricRole,
    SensorInfo,
    SensorKind,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider
from hanluku_system_monitor.hardware.providers.fake import FakeHardwareProvider
from hanluku_system_monitor.hardware.providers.null import NullHardwareProvider


class ContractFakeProvider(HardwareProvider):
    provider_name = "fake"

    def __init__(self) -> None:
        self.closed = False
        self.device = DeviceInfo(
            id="fake:cpu:0",
            provider=self.provider_name,
            native_id="cpu0",
            name="Fake CPU",
            kind=DeviceKind.CPU,
        )
        self.sensor = SensorInfo(
            id="fake:cpu:0:temperature:package",
            provider=self.provider_name,
            native_id="/cpu/0/temp/package",
            device_id=self.device.id,
            name="CPU Package",
            kind=SensorKind.TEMPERATURE,
            unit="°C",
            role=MetricRole.CPU_PACKAGE_TEMP,
        )
        self.catalog = HardwareCatalog((self.device,), (self.sensor,))

    def start(self) -> HardwareCatalog:
        self.closed = False
        return self.catalog

    def discover(self) -> HardwareCatalog:
        return self.catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        selected = set(sensor_ids) if sensor_ids is not None else {self.sensor.id}
        values = {self.sensor.id: 52.5} if self.sensor.id in selected else {}
        return SensorSnapshot(values=values)

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        return self.catalog

    def diagnostics(self) -> DiagnosticReport:
        return DiagnosticReport(self.provider_name, "Fake provider is healthy")

    def close(self) -> None:
        self.closed = True


@pytest.fixture(params=[FakeHardwareProvider, NullHardwareProvider])
def provider(request):
    return request.param()


def test_provider_contract_lifecycle_is_repeatable(provider):
    first = provider.start()
    second = provider.start()
    assert first == second
    assert provider.discover() == first
    provider.close()
    provider.close()


def test_provider_contract_snapshot_only_contains_known_requested_ids(provider):
    catalog = provider.start()
    known_ids = {sensor.id for sensor in catalog.sensors}
    snapshot = provider.read(known_ids)
    assert set(snapshot.values) <= known_ids
    assert set(snapshot.errors) <= known_ids


def test_provider_contract_refresh_preserves_ids(provider):
    before = provider.start()
    after = provider.refresh()
    assert {device.id for device in before.devices} == {device.id for device in after.devices}
    assert {sensor.id for sensor in before.sensors} == {sensor.id for sensor in after.sensors}


def test_catalog_rejects_duplicate_and_orphan_ids():
    device = DeviceInfo("provider:cpu", "provider", "cpu", "CPU", DeviceKind.CPU)
    sensor = SensorInfo(
        "provider:temp",
        "provider",
        "temp",
        "missing-device",
        "Temperature",
        SensorKind.TEMPERATURE,
        "°C",
    )
    with pytest.raises(ValueError, match="unknown devices"):
        HardwareCatalog((device,), (sensor,))
    with pytest.raises(ValueError, match="duplicate device"):
        HardwareCatalog((device, device), ())


def test_catalog_descendants_roles_and_capabilities():
    provider = ContractFakeProvider()
    child = DeviceInfo(
        "fake:cpu:0:child",
        "fake",
        "child",
        "Child",
        DeviceKind.CONTROLLER,
        parent_id=provider.device.id,
    )
    child_sensor = SensorInfo(
        "fake:child:fan",
        "fake",
        "fan1",
        child.id,
        "CPU Fan",
        SensorKind.FAN,
        "RPM",
    )
    catalog = HardwareCatalog(
        (provider.device, child),
        (provider.sensor, child_sensor),
    )
    assert catalog.sensors_for_device(provider.device.id) == (provider.sensor,)
    assert catalog.sensors_for_device(
        provider.device.id,
        include_descendants=True,
    ) == (provider.sensor, child_sensor)
    assert catalog.sensors_by_role(MetricRole.CPU_PACKAGE_TEMP) == (provider.sensor,)
    capabilities = CapabilitySet.from_catalog(catalog)
    assert capabilities.supports(MetricRole.CPU_PACKAGE_TEMP)
    assert SensorKind.FAN in capabilities.sensor_kinds


def test_fake_provider_covers_cpu_gpu_storage_custom_and_structured_errors():
    failed_id = "fake:cpu:0:fan"
    provider = FakeHardwareProvider(gpu_count=2, failed_sensor_ids={failed_id})
    catalog = provider.start()

    assert len(catalog.devices_by_kind(DeviceKind.CPU)) == 1
    assert len(catalog.devices_by_kind(DeviceKind.GPU)) == 2
    assert len(catalog.devices_by_kind(DeviceKind.STORAGE)) == 1
    assert any(sensor.role is None for sensor in catalog.sensors)
    snapshot = provider.read()
    assert failed_id in snapshot.errors
    assert failed_id not in snapshot.values
    assert snapshot.errors[failed_id].recoverable is True
