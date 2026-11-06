from __future__ import annotations

import gc
import sys
from pathlib import Path
import tracemalloc
from types import SimpleNamespace

import pytest

from hanluku_system_monitor.hardware.models import (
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
from hanluku_system_monitor.hardware.providers.amd_gpu import AmdGpuProvider
from hanluku_system_monitor.hardware.providers import linux_composite
from hanluku_system_monitor.hardware.providers.linux_composite import LinuxCompositeProvider
from hanluku_system_monitor.hardware.providers.linux_hwmon import LinuxHwmonProvider
from hanluku_system_monitor.hardware.providers.nvidia_nvml import NvidiaNvmlProvider


def _write(path: Path, value: str | int | float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(value), encoding="ascii")


def _create_hwmon(root: Path, slot: str, device: Path) -> Path:
    directory = root / slot
    directory.mkdir(parents=True)
    (directory / "device").symlink_to(device, target_is_directory=True)
    return directory


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_parses_units_roles_and_stable_ids(tmp_path):
    root = tmp_path / "hwmon"
    device = tmp_path / "devices" / "pci0000:00" / "cpu"
    device.mkdir(parents=True)
    hwmon = _create_hwmon(root, "hwmon0", device)
    _write(hwmon / "name", "k10temp")
    _write(hwmon / "temp1_label", "Tctl")
    _write(hwmon / "temp1_input", 58750)
    _write(hwmon / "fan1_label", "CPU Fan")
    _write(hwmon / "fan1_input", 1250)
    _write(hwmon / "power1_average", 65000000)

    provider = LinuxHwmonProvider((root,))
    catalog = provider.start()
    assert catalog.devices[0].kind == DeviceKind.CPU
    package = catalog.sensors_by_role(MetricRole.CPU_PACKAGE_TEMP)[0]
    snapshot = provider.read()
    assert snapshot.values[package.id] == pytest.approx(58.75)
    fan = next(sensor for sensor in catalog.sensors if sensor.name == "CPU Fan")
    assert snapshot.values[fan.id] == 1250
    power = next(sensor for sensor in catalog.sensors if sensor.kind.value == "power")
    assert snapshot.values[power.id] == pytest.approx(65.0)

    old_ids = {sensor.id for sensor in catalog.sensors}
    hwmon.rename(root / "hwmon7")
    refreshed = provider.refresh()
    assert {sensor.id for sensor in refreshed.sensors} == old_ids


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_storage_and_gpu_role_inference(tmp_path):
    root = tmp_path / "hwmon"
    nvme_device = tmp_path / "devices" / "pci" / "nvme0"
    nvme_device.mkdir(parents=True)
    nvme = _create_hwmon(root, "hwmon1", nvme_device)
    _write(nvme / "name", "nvme")
    _write(nvme / "temp1_label", "Composite")
    _write(nvme / "temp1_input", 42000)

    gpu_device = tmp_path / "devices" / "pci" / "gpu0"
    gpu_device.mkdir(parents=True)
    gpu = _create_hwmon(root, "hwmon2", gpu_device)
    _write(gpu / "name", "amdgpu")
    _write(gpu / "temp1_label", "edge")
    _write(gpu / "temp1_input", 50000)
    _write(gpu / "temp2_label", "junction")
    _write(gpu / "temp2_input", 68000)
    _write(gpu / "temp3_label", "mem")
    _write(gpu / "temp3_input", 62000)

    provider = LinuxHwmonProvider((root,))
    catalog = provider.start()
    assert catalog.sensors_by_role(MetricRole.STORAGE_TEMP)
    assert catalog.sensors_by_role(MetricRole.GPU_CORE_TEMP)
    assert catalog.sensors_by_role(MetricRole.GPU_HOTSPOT_TEMP)
    assert catalog.sensors_by_role(MetricRole.GPU_MEMORY_TEMP)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_read_failure_is_isolated(tmp_path):
    root = tmp_path / "hwmon"
    device = tmp_path / "devices" / "cpu"
    device.mkdir(parents=True)
    hwmon = _create_hwmon(root, "hwmon0", device)
    _write(hwmon / "name", "coretemp")
    _write(hwmon / "temp1_label", "Package id 0")
    _write(hwmon / "temp1_input", "not-a-number")
    provider = LinuxHwmonProvider((root,))
    sensor = provider.start().sensors[0]
    snapshot = provider.read()
    assert sensor.id not in snapshot.values
    assert sensor.id in snapshot.errors


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_refresh_tracks_hotplug_and_removed_sensor_files(tmp_path):
    root = tmp_path / "hwmon"
    first_device = tmp_path / "devices" / "cpu0"
    first_device.mkdir(parents=True)
    first = _create_hwmon(root, "hwmon0", first_device)
    _write(first / "name", "k10temp")
    _write(first / "temp1_label", "Tctl")
    _write(first / "temp1_input", 51000)

    provider = LinuxHwmonProvider((root,))
    first_catalog = provider.start()
    removed_sensor = first_catalog.sensors[0]
    (first / "temp1_input").unlink()

    failed_snapshot = provider.read()
    assert removed_sensor.id in failed_snapshot.errors
    assert removed_sensor.id not in failed_snapshot.values

    second_device = tmp_path / "devices" / "nvme0"
    second_device.mkdir(parents=True)
    second = _create_hwmon(root, "hwmon1", second_device)
    _write(second / "name", "nvme")
    _write(second / "temp1_label", "Composite")
    _write(second / "temp1_input", 43000)

    refreshed = provider.refresh()
    assert removed_sensor.id not in {sensor.id for sensor in refreshed.sensors}
    assert refreshed.sensors_by_role(MetricRole.STORAGE_TEMP)
    assert len(provider.read().values) == 1


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_empty_and_extreme_values_do_not_block_healthy_sensor(tmp_path):
    root = tmp_path / "hwmon"
    device = tmp_path / "devices" / "cpu"
    device.mkdir(parents=True)
    hwmon = _create_hwmon(root, "hwmon0", device)
    _write(hwmon / "name", "coretemp")
    _write(hwmon / "temp1_input", "")
    _write(hwmon / "fan1_input", 999999)

    provider = LinuxHwmonProvider((root,))
    catalog = provider.start()
    snapshot = provider.read()
    temperature = next(sensor for sensor in catalog.sensors if sensor.kind == SensorKind.TEMPERATURE)
    fan = next(sensor for sensor in catalog.sensors if sensor.kind == SensorKind.FAN)

    assert temperature.id in snapshot.errors
    assert snapshot.values[fan.id] == 999999


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_hwmon_permission_denial_is_reported_without_blocking_healthy_sensor(
    tmp_path,
    monkeypatch,
):
    root = tmp_path / "hwmon"
    device = tmp_path / "devices" / "cpu"
    device.mkdir(parents=True)
    hwmon = _create_hwmon(root, "hwmon0", device)
    _write(hwmon / "name", "coretemp")
    denied_path = hwmon / "temp1_input"
    healthy_path = hwmon / "fan1_input"
    _write(denied_path, 50000)
    _write(healthy_path, 1200)
    provider = LinuxHwmonProvider((root,))
    catalog = provider.start()
    denied_sensor = next(
        sensor for sensor in catalog.sensors if sensor.kind == SensorKind.TEMPERATURE
    )
    healthy_sensor = next(
        sensor for sensor in catalog.sensors if sensor.kind == SensorKind.FAN
    )
    original_read_text = Path.read_text

    def permission_aware_read(path, *args, **kwargs):
        if path == denied_path:
            raise PermissionError("simulated permission denial")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", permission_aware_read)
    snapshot = provider.read()

    assert denied_sensor.id in snapshot.errors
    assert "permission" in snapshot.errors[denied_sensor.id].message.lower()
    assert snapshot.values[healthy_sensor.id] == 1200
    assert any("permission" in error.lower() for error in provider.diagnostics().errors)


class FakeNvml:
    NVML_TEMPERATURE_GPU = 0
    NVML_CLOCK_GRAPHICS = 1
    NVML_CLOCK_MEM = 2

    def __init__(self):
        self.started = 0
        self.stopped = 0

    def nvmlInit(self):
        self.started += 1

    def nvmlShutdown(self):
        self.stopped += 1

    def nvmlDeviceGetCount(self):
        return 1

    def nvmlDeviceGetHandleByIndex(self, index):
        return f"handle-{index}"

    def nvmlDeviceGetUUID(self, handle):
        return b"GPU-test-uuid"

    def nvmlDeviceGetName(self, handle):
        return b"Fake NVIDIA"

    def nvmlDeviceGetPciInfo(self, handle):
        return SimpleNamespace(busId=b"0000:01:00.0")

    def nvmlDeviceGetTemperature(self, handle, sensor):
        return 44

    def nvmlDeviceGetUtilizationRates(self, handle):
        return SimpleNamespace(gpu=35)

    def nvmlDeviceGetMemoryInfo(self, handle):
        return SimpleNamespace(used=2 * 1024**3, total=24 * 1024**3)

    def nvmlDeviceGetClockInfo(self, handle, clock):
        return 1500 if clock == self.NVML_CLOCK_GRAPHICS else 9500

    def nvmlDeviceGetPowerUsage(self, handle):
        return 123000

    def nvmlSystemGetDriverVersion(self):
        return b"999.1"


def test_nvml_provider_discovers_and_reads_supported_metrics():
    nvml = FakeNvml()
    provider = NvidiaNvmlProvider(nvml)
    catalog = provider.start()
    assert catalog.devices[0].native_id == "GPU-test-uuid"
    assert set(sensor.role for sensor in catalog.sensors) >= {
        MetricRole.GPU_CORE_TEMP,
        MetricRole.GPU_LOAD,
        MetricRole.GPU_VRAM_USED,
        MetricRole.GPU_VRAM_TOTAL,
        MetricRole.GPU_CORE_CLOCK,
        MetricRole.GPU_MEMORY_CLOCK,
        MetricRole.GPU_POWER,
    }
    snapshot = provider.read()
    power = catalog.sensors_by_role(MetricRole.GPU_POWER)[0]
    assert snapshot.values[power.id] == 123.0
    provider.close()
    provider.close()
    assert nvml.stopped == 1


def test_nvml_repeated_start_close_balances_native_resources():
    nvml = FakeNvml()
    provider = NvidiaNvmlProvider(nvml)

    for _ in range(100):
        assert provider.start().sensors
        provider.close()
        provider.close()

    assert nvml.started == 100
    assert nvml.stopped == 100


def test_nvml_omits_individually_unsupported_sensor():
    class PartialNvml(FakeNvml):
        def nvmlDeviceGetPowerUsage(self, handle):
            raise RuntimeError("not supported")

    provider = NvidiaNvmlProvider(PartialNvml())
    catalog = provider.start()
    assert not catalog.sensors_by_role(MetricRole.GPU_POWER)
    assert catalog.sensors_by_role(MetricRole.GPU_CORE_TEMP)


def test_nvml_initialization_failure_is_diagnostic_and_close_is_safe():
    class UnavailableNvml(FakeNvml):
        def nvmlInit(self):
            raise RuntimeError("driver/library mismatch")

    nvml = UnavailableNvml()
    provider = NvidiaNvmlProvider(nvml)

    assert provider.start() == HardwareCatalog()
    assert "driver/library mismatch" in provider.diagnostics().errors[0]
    provider.close()
    assert nvml.stopped == 0


def test_nvml_lost_device_isolated_per_read_and_refreshes_to_empty_catalog():
    class RemovableNvml(FakeNvml):
        def __init__(self):
            super().__init__()
            self.available = True

        def nvmlDeviceGetCount(self):
            return 1 if self.available else 0

        def nvmlDeviceGetTemperature(self, handle, sensor):
            if not self.available:
                raise RuntimeError("GPU was removed")
            return super().nvmlDeviceGetTemperature(handle, sensor)

    nvml = RemovableNvml()
    provider = NvidiaNvmlProvider(nvml)
    temperature = provider.start().sensors_by_role(MetricRole.GPU_CORE_TEMP)[0]
    nvml.available = False

    snapshot = provider.read([temperature.id])
    assert temperature.id in snapshot.errors
    assert "removed" in snapshot.errors[temperature.id].message
    assert provider.refresh() == HardwareCatalog()
    assert provider.read().values == {}


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_amd_provider_reads_drm_and_hwmon_metrics(tmp_path):
    drm = tmp_path / "drm"
    card = drm / "card0"
    device = card / "device"
    device.mkdir(parents=True)
    driver = tmp_path / "drivers" / "amdgpu"
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver, target_is_directory=True)
    _write(device / "product_name", "Fake Radeon")
    _write(device / "gpu_busy_percent", 47)
    _write(device / "mem_info_vram_used", 1024**3)
    _write(device / "mem_info_vram_total", 8 * 1024**3)
    hwmon = device / "hwmon" / "hwmon4"
    _write(hwmon / "temp1_label", "edge")
    _write(hwmon / "temp1_input", 51000)
    _write(hwmon / "temp2_label", "junction")
    _write(hwmon / "temp2_input", 67000)
    _write(hwmon / "power1_average", 89000000)
    _write(hwmon / "freq1_input", 1800000000)
    _write(hwmon / "freq2_input", 900000000)

    provider = AmdGpuProvider(drm)
    catalog = provider.start()
    assert catalog.devices[0].name == "Fake Radeon"
    assert catalog.sensors_by_role(MetricRole.GPU_LOAD)
    assert catalog.sensors_by_role(MetricRole.GPU_VRAM_TOTAL)
    assert catalog.sensors_by_role(MetricRole.GPU_HOTSPOT_TEMP)
    snapshot = provider.read()
    core_temp = catalog.sensors_by_role(MetricRole.GPU_CORE_TEMP)[0]
    core_clock = catalog.sensors_by_role(MetricRole.GPU_CORE_CLOCK)[0]
    assert snapshot.values[core_temp.id] == pytest.approx(51.0)
    assert snapshot.values[core_clock.id] == pytest.approx(1800.0)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_amd_apu_partial_sysfs_uses_dpm_clock_files(tmp_path):
    drm = tmp_path / "drm"
    device = drm / "card0" / "device"
    device.mkdir(parents=True)
    driver = tmp_path / "drivers" / "amdgpu"
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver, target_is_directory=True)
    _write(device / "product_name", "Fake APU")
    _write(device / "gpu_busy_percent", 11)
    _write(device / "pp_dpm_sclk", "0: 400Mhz\n1: 2200Mhz *\n")
    _write(device / "pp_dpm_mclk", "0: 800Mhz *\n")
    _write(device / "hwmon" / "hwmon0" / "temp1_label", "edge")
    _write(device / "hwmon" / "hwmon0" / "temp1_input", 49000)

    provider = AmdGpuProvider(drm)
    catalog = provider.start()
    snapshot = provider.read()

    assert not catalog.sensors_by_role(MetricRole.GPU_VRAM_TOTAL)
    core_clock = catalog.sensors_by_role(MetricRole.GPU_CORE_CLOCK)[0]
    memory_clock = catalog.sensors_by_role(MetricRole.GPU_MEMORY_CLOCK)[0]
    assert snapshot.values[core_clock.id] == pytest.approx(2200.0)
    assert snapshot.values[memory_clock.id] == pytest.approx(800.0)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_amd_invalid_dpm_channel_is_omitted_and_runtime_loss_is_isolated(tmp_path):
    drm = tmp_path / "drm"
    device = drm / "card0" / "device"
    device.mkdir(parents=True)
    driver = tmp_path / "drivers" / "amdgpu"
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver, target_is_directory=True)
    _write(device / "pp_dpm_sclk", "0: unavailable\n")
    _write(device / "pp_dpm_mclk", "0: 900Mhz *\n")
    _write(device / "gpu_busy_percent", 17)

    provider = AmdGpuProvider(drm)
    catalog = provider.start()
    assert not catalog.sensors_by_role(MetricRole.GPU_CORE_CLOCK)
    memory_clock = catalog.sensors_by_role(MetricRole.GPU_MEMORY_CLOCK)[0]

    _write(device / "pp_dpm_mclk", "temporarily unavailable")
    snapshot = provider.read()
    load = catalog.sensors_by_role(MetricRole.GPU_LOAD)[0]
    assert snapshot.values[load.id] == 17
    assert memory_clock.id in snapshot.errors


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_amd_refresh_tracks_multiple_cards_and_hot_unplug(tmp_path):
    drm = tmp_path / "drm"
    driver = tmp_path / "drivers" / "amdgpu"
    driver.mkdir(parents=True)
    for index in range(2):
        device = drm / f"card{index}" / "device"
        device.mkdir(parents=True)
        (device / "driver").symlink_to(driver, target_is_directory=True)
        _write(device / "unique_id", f"gpu-{index}")
        _write(device / "gpu_busy_percent", index + 10)

    provider = AmdGpuProvider(drm)
    catalog = provider.start()
    assert {device.native_id for device in catalog.devices} == {"gpu-0", "gpu-1"}

    unplugged = drm / "card1"
    (unplugged / "device" / "gpu_busy_percent").unlink()
    (unplugged / "device" / "unique_id").unlink()
    (unplugged / "device" / "driver").unlink()
    (unplugged / "device").rmdir()
    unplugged.rmdir()

    refreshed = provider.refresh()
    assert [device.native_id for device in refreshed.devices] == ["gpu-0"]


class CatalogProvider(HardwareProvider):
    def __init__(self, name, device, sensors, values, *, fail=False):
        self.provider_name = name
        self.catalog = HardwareCatalog((device,), tuple(sensors))
        self.values = values
        self.fail = fail
        self.read_count = 0

    def start(self):
        return self.catalog

    def discover(self):
        return self.catalog

    def read(self, sensor_ids=None):
        self.read_count += 1
        if self.fail:
            raise RuntimeError("provider offline")
        selected = set(sensor_ids) if sensor_ids is not None else set(self.values)
        return SensorSnapshot({key: value for key, value in self.values.items() if key in selected})

    def refresh(self, *, reset_cache=False):
        return self.catalog

    def diagnostics(self):
        return DiagnosticReport(self.provider_name, "test")

    def close(self):
        return None


def test_composite_deduplicates_gpu_roles_by_pci_identity_and_provider_priority():
    generic_device = DeviceInfo(
        "hwmon:gpu", "linux_hwmon", "/sys/devices/0000:01:00.0", "GPU hwmon",
        DeviceKind.GPU, metadata={"device_path": "/sys/devices/0000:01:00.0"},
    )
    generic_temp = SensorInfo(
        "hwmon:gpu:temp", "linux_hwmon", "temp1", generic_device.id, "edge",
        SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP,
    )
    generic_fan = SensorInfo(
        "hwmon:gpu:fan", "linux_hwmon", "fan1", generic_device.id, "Fan",
        SensorKind.FAN, "RPM",
    )
    nvml_device = DeviceInfo(
        "nvml:gpu", "nvidia_nvml", "GPU-uuid", "NVIDIA GPU", DeviceKind.GPU,
        metadata={"pci_bus_id": "0000:01:00.0"},
    )
    nvml_temp = SensorInfo(
        "nvml:gpu:temp", "nvidia_nvml", "temperature", nvml_device.id, "Core",
        SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP,
    )
    hwmon = CatalogProvider(
        "linux_hwmon", generic_device, (generic_temp, generic_fan),
        {generic_temp.id: 70.0, generic_fan.id: 1400.0},
    )
    nvml = CatalogProvider(
        "nvidia_nvml", nvml_device, (nvml_temp,), {nvml_temp.id: 55.0},
    )

    composite = LinuxCompositeProvider((hwmon, nvml))
    catalog = composite.start()
    snapshot = composite.read()

    assert len(catalog.devices_by_kind(DeviceKind.GPU)) == 1
    assert catalog.sensors_by_role(MetricRole.GPU_CORE_TEMP) == (nvml_temp,)
    remapped_fan = next(sensor for sensor in catalog.sensors if sensor.id == generic_fan.id)
    assert remapped_fan.device_id == nvml_device.id
    assert snapshot.values[nvml_temp.id] == 55.0
    assert snapshot.values[generic_fan.id] == 1400.0


def test_composite_isolates_and_temporarily_backs_off_failed_source():
    bad_device = DeviceInfo("bad:gpu", "nvidia_nvml", "bad", "Bad", DeviceKind.GPU)
    bad_sensor = SensorInfo(
        "bad:temp", "nvidia_nvml", "bad-temp", bad_device.id, "Core",
        SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP,
    )
    good_device = DeviceInfo("good:cpu", "linux_hwmon", "good", "Good", DeviceKind.CPU)
    good_sensor = SensorInfo(
        "good:temp", "linux_hwmon", "good-temp", good_device.id, "Package",
        SensorKind.TEMPERATURE, "°C", MetricRole.CPU_PACKAGE_TEMP,
    )
    bad = CatalogProvider("nvidia_nvml", bad_device, (bad_sensor,), {}, fail=True)
    good = CatalogProvider("linux_hwmon", good_device, (good_sensor,), {good_sensor.id: 42.0})
    composite = LinuxCompositeProvider((bad, good))
    composite.start()

    first = composite.read()
    second = composite.read()

    assert first.values[good_sensor.id] == 42.0
    assert bad_sensor.id in first.errors
    assert second.values[good_sensor.id] == 42.0
    assert "temporarily disabled" in second.errors[bad_sensor.id].message
    assert bad.read_count == 1


def test_composite_retries_source_after_backoff(monkeypatch):
    device = DeviceInfo("gpu", "nvidia_nvml", "gpu", "GPU", DeviceKind.GPU)
    sensor = SensorInfo(
        "gpu:temp", "nvidia_nvml", "temp", device.id, "Core",
        SensorKind.TEMPERATURE, "°C", MetricRole.GPU_CORE_TEMP,
    )
    provider = CatalogProvider(
        "nvidia_nvml", device, (sensor,), {sensor.id: 48.0}, fail=True,
    )
    now = [100.0]
    monkeypatch.setattr(linux_composite.time, "monotonic", lambda: now[0])
    composite = LinuxCompositeProvider((provider,))
    composite.start()

    assert sensor.id in composite.read().errors
    provider.fail = False
    now[0] += 16.0
    recovered = composite.read()

    assert recovered.values[sensor.id] == 48.0
    assert recovered.errors == {}


def test_composite_ten_thousand_reads_remain_bounded():
    device = DeviceInfo("cpu", "linux_hwmon", "cpu", "CPU", DeviceKind.CPU)
    sensor = SensorInfo(
        "cpu:temp", "linux_hwmon", "temp", device.id, "Package",
        SensorKind.TEMPERATURE, "°C", MetricRole.CPU_PACKAGE_TEMP,
    )
    provider = CatalogProvider("linux_hwmon", device, (sensor,), {sensor.id: 42.0})
    composite = LinuxCompositeProvider((provider,))
    composite.start()
    for _ in range(100):
        composite.read()

    gc.collect()
    tracemalloc.start()
    before, _ = tracemalloc.get_traced_memory()
    for _ in range(10_000):
        snapshot = composite.read()
        assert snapshot.values[sensor.id] == 42.0
    gc.collect()
    after, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert after - before < 256 * 1024
    assert peak - before < 1024 * 1024


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux sysfs fixture requires Linux device paths and symlinks')
def test_composite_merges_sources_and_routes_reads(tmp_path):
    root = tmp_path / "hwmon"
    device = tmp_path / "devices" / "cpu"
    device.mkdir(parents=True)
    hwmon = _create_hwmon(root, "hwmon0", device)
    _write(hwmon / "name", "k10temp")
    _write(hwmon / "temp1_label", "Tctl")
    _write(hwmon / "temp1_input", 55000)

    hwmon_provider = LinuxHwmonProvider((root,))
    nvml_provider = NvidiaNvmlProvider(FakeNvml())
    composite = LinuxCompositeProvider((hwmon_provider, nvml_provider))
    catalog = composite.start()
    assert len(catalog.devices) == 2
    snapshot = composite.read()
    assert len(snapshot.values) == len(catalog.sensors)
    composite.close()
    composite.close()
