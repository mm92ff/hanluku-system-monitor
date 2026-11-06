from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from hanluku_system_monitor.config import config
from hanluku_system_monitor.core import sensor_cache
from hanluku_system_monitor.hardware.providers.fake import FakeHardwareProvider
from hanluku_system_monitor.hardware.factory import create_hardware_provider
from hanluku_system_monitor.hardware.providers.windows_lhm import WindowsLhmProvider
from hanluku_system_monitor.hardware.models import CapabilitySet, SensorReadError, SensorSnapshot
from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.monitoring.sensor_manager import SensorManager
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.utils.desktop_session import detect_desktop_session
from hanluku_system_monitor.utils.resources import asset_path, resource_path, windows_native_path
from hanluku_system_monitor.utils.settings_manager import SettingsManager


def test_linux_config_dir_honors_xdg_config_home(tmp_path, monkeypatch):
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    result = config.get_config_dir()

    assert result.parent == tmp_path
    assert result.is_dir()


def test_provider_factory_supports_explicit_null_and_fake_smoke_modes(monkeypatch):
    monkeypatch.setenv("HANLUKU_HARDWARE_PROVIDER", "null")
    assert create_hardware_provider().provider_name == "none"
    monkeypatch.setenv("HANLUKU_HARDWARE_PROVIDER", "fake")
    assert create_hardware_provider().provider_name == "fake"


def test_central_resource_access_finds_packaged_assets_and_native_directory():
    assert asset_path("fonts", "FiraCode-Regular.ttf").is_file()
    assert asset_path("icons", "phoenix_outline_on_dark.png").is_file()
    assert asset_path("splash.png").is_file()
    assert windows_native_path().is_dir()
    assert resource_path("assets").is_dir()


def test_legacy_custom_sensor_settings_are_migrated(tmp_path):
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(json.dumps({
        "custom_sensors": {
            "legacy": {
                "identifier": "/cpu/package",
                "display_name": "Package",
            },
        },
    }), encoding="utf-8")

    manager = SettingsManager(settings_path, {
        "settings_schema_version": 2,
        "custom_sensors": {},
    })

    migrated = manager.get_setting("custom_sensors")["legacy"]
    assert manager.get_setting("settings_schema_version") == 2
    assert migrated["sensor_id"] == "/cpu/package"
    assert migrated["native_id"] == "/cpu/package"
    assert migrated["provider"] == "windows_lhm"
    assert migrated["schema_version"] == 2
    assert list(tmp_path.glob("settings_pre_migration_*.json"))

    reloaded = SettingsManager(settings_path, {
        "settings_schema_version": 2,
        "custom_sensors": {},
    })
    assert reloaded.get_all_settings() == manager.get_all_settings()


def test_sensor_manager_consumes_normalized_snapshot():
    snapshot = SensorSnapshot(
        values={"cpu": 45.0},
        errors={"fan": SensorReadError("fan", "not readable")},
    )
    hardware_manager = SimpleNamespace(
        provider_name="fake",
        hardware_available=True,
        collect_monitor_data=lambda custom, **kwargs: ({"cpu_temp": 45.0}, snapshot),
    )
    manager = SensorManager(hardware_manager, {"custom_sensors": {}})

    assert manager.read_all_sensors() == {"cpu_temp": 45.0}
    report = manager.get_sensor_health_report()
    assert report["successful_reads"] == 1
    assert report["failed_reads"] == 1
    assert report["provider_read_last_ms"] >= 0
    assert report["last_partial_errors"] == {"fan": "not readable"}


def test_sensor_manager_backoff_excludes_repeatedly_failing_sensor(monkeypatch):
    requested = []

    def collect(custom, excluded_sensor_ids=None):
        excluded = set(excluded_sensor_ids or ())
        requested.append(excluded)
        return {}, SensorSnapshot(
            errors={} if "fan" in excluded else {"fan": SensorReadError("fan", "blocked")},
        )

    hardware_manager = SimpleNamespace(
        provider_name="fake",
        hardware_available=True,
        collect_monitor_data=collect,
    )
    manager = SensorManager(hardware_manager, {"custom_sensors": {}})
    for _ in range(4):
        manager.read_all_sensors()

    assert requested[-1] == {"fan"}
    assert manager.get_sensor_health_report()["temporarily_disabled_sensors"] == ["fan"]


def test_custom_sensor_compatibility_keeps_foreign_entry_but_disables_runtime_use(tmp_path):
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(json.dumps({
        "settings_schema_version": 2,
        "custom_sensors": {
            "foreign": {
                "schema_version": 2,
                "sensor_id": "windows:id",
                "identifier": "windows:id",
                "provider": "windows_lhm",
                "enabled": True,
            },
            "local": {
                "schema_version": 2,
                "sensor_id": "fake:cpu:0:package",
                "identifier": "cpu0/package",
                "provider": "fake",
                "enabled": True,
            },
        },
    }), encoding="utf-8")
    manager = SettingsManager(settings_path, {"settings_schema_version": 2, "custom_sensors": {}})

    manager.reconcile_custom_sensor_compatibility(FakeHardwareProvider().start())

    sensors = manager.get_setting("custom_sensors")
    assert sensors["foreign"]["enabled"] is True
    assert sensors["foreign"]["compatible"] is False
    assert "windows_lhm" in sensors["foreign"]["incompatibility_reason"]
    assert sensors["local"]["compatible"] is True


def test_settings_import_preserves_local_hardware_bindings(tmp_path):
    settings_path = tmp_path / "settings.json"
    defaults = {
        "settings_schema_version": 2,
        "custom_sensors": {},
        "selected_cpu_identifier": "auto",
        "selected_gpu_identifier": "auto",
    }
    settings_path.write_text(json.dumps({
        **defaults,
        "selected_cpu_identifier": "local-cpu",
        "selected_gpu_identifier": "local-gpu",
    }), encoding="utf-8")
    import_path = tmp_path / "portable.json"
    import_path.write_text(json.dumps({
        **defaults,
        "selected_cpu_identifier": "foreign-cpu",
        "selected_gpu_identifier": "foreign-gpu",
    }), encoding="utf-8")
    manager = SettingsManager(settings_path, defaults)

    assert manager.import_settings(import_path)
    assert manager.get_setting("selected_cpu_identifier") == "local-cpu"
    assert manager.get_setting("selected_gpu_identifier") == "local-gpu"


def test_sensor_cache_migrates_to_provider_and_fingerprint_scoped_metadata(tmp_path, monkeypatch):
    cache_path = tmp_path / "sensor_cache.json"
    cache_path.write_text(json.dumps({
        "_cache_version": "2.0",
        "_created_timestamp": 1.0,
        "_last_updated": 1.0,
        "_sensor_count": 1,
        "CPU_PACKAGE_TEMP": "/cpu/package",
        "_hardware_fingerprint": "cpu|gpu",
    }), encoding="utf-8")
    monkeypatch.setattr(sensor_cache, "CACHE_FILE", cache_path)
    monkeypatch.setattr(sensor_cache, "CONFIG_DIR", tmp_path)

    migrated = sensor_cache.load_sensor_cache("windows_lhm")
    assert migrated["_cache_version"] == "3.0"
    assert migrated["_provider"] == "windows_lhm"
    assert migrated["_hardware_fingerprint"] == "cpu|gpu"
    assert migrated["CPU_PACKAGE_TEMP"] == "/cpu/package"
    assert sensor_cache.save_sensor_cache(migrated, "windows_lhm")

    other_provider = sensor_cache.load_sensor_cache("another_provider")
    assert other_provider["_provider"] == "another_provider"
    assert "CPU_PACKAGE_TEMP" not in other_provider


def test_corrupt_sensor_cache_is_backed_up_and_recreated_in_memory(tmp_path, monkeypatch):
    cache_path = tmp_path / "sensor_cache.json"
    cache_path.write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(sensor_cache, "CACHE_FILE", cache_path)
    monkeypatch.setattr(sensor_cache, "CONFIG_DIR", tmp_path)

    recovered = sensor_cache.load_sensor_cache("windows_lhm")

    assert recovered["_provider"] == "windows_lhm"
    assert recovered["_sensor_count"] == 0
    assert list(tmp_path.glob("sensor_cache_corrupted_*.json.bak"))


def test_native_lhm_object_model_is_isolated_to_windows_provider():
    package_root = Path(__file__).parents[1] / "src" / "hanluku_system_monitor"
    forbidden = (
        ".computer",
        ".Hardware",
        ".SubHardware",
        ".Sensors",
        ".SensorType",
        ".HardwareType",
        ".Value",
        "import clr",
        "from clr",
    )
    violations = []
    for path in package_root.rglob("*.py"):
        relative = path.relative_to(package_root).as_posix()
        if relative in {
            "hardware/providers/windows_lhm.py",
            "hardware/providers/lhm_sensor_mapping.py",
        }:
            continue
        source = path.read_text(encoding="utf-8-sig")
        if any(token in source for token in forbidden):
            violations.append(relative)

    assert violations == []


def test_native_wayland_reports_positioning_limit():
    session = detect_desktop_session({
        "XDG_SESSION_TYPE": "wayland",
        "WAYLAND_DISPLAY": "wayland-0",
        "XDG_CURRENT_DESKTOP": "GNOME",
    })

    assert session.mode == "wayland"
    assert session.positioning_supported is False


def test_xwayland_mode_is_explicit_when_qt_uses_xcb():
    session = detect_desktop_session({
        "XDG_SESSION_TYPE": "wayland",
        "WAYLAND_DISPLAY": "wayland-0",
        "DISPLAY": ":0",
        "QT_QPA_PLATFORM": "xcb",
    })

    assert session.mode == "xwayland"
    assert session.positioning_supported is True


def _static_ui_keys(provider):
    manager = UIManager.__new__(UIManager)
    manager.main_win = SimpleNamespace(
        hw_manager=SimpleNamespace(
            capabilities=CapabilitySet.from_catalog(provider.start()),
        ),
    )
    manager.translator = SimpleNamespace(translate=lambda key: key)
    return set(dict(UIManager._get_static_metric_definitions(manager)))


def test_ui_capabilities_cover_no_gpu_one_gpu_multi_gpu_and_partial_metrics():
    no_gpu_keys = _static_ui_keys(FakeHardwareProvider(gpu_count=0))
    one_gpu_keys = _static_ui_keys(FakeHardwareProvider(gpu_count=1))
    multi_gpu_keys = _static_ui_keys(FakeHardwareProvider(gpu_count=2))

    assert {"cpu", "ram", "disk", "disk_io", "net", "cpu_temp"} <= no_gpu_keys
    assert not any(key.startswith("gpu") for key in no_gpu_keys)
    assert "gpu" in one_gpu_keys
    assert "gpu_power" in one_gpu_keys
    assert "gpu_hotspot" not in one_gpu_keys
    assert multi_gpu_keys == one_gpu_keys


def test_multi_gpu_selection_remains_stable_after_refresh():
    service = HardwareService(provider=FakeHardwareProvider(gpu_count=2))
    selected = service.apply_hardware_selection("auto", "fake:gpu:1")
    assert selected.gpu_identifier == "fake:gpu:1"

    assert service.redetect_hardware().success
    assert service.selected_gpu_id == "fake:gpu:1"


def test_windows_lhm_hardware_types_classify_all_gpu_vendors_before_cpu():
    for hardware_type in ("GpuAmd", "GpuIntel", "GpuNvidia"):
        assert WindowsLhmProvider._device_kind(hardware_type).value == "gpu"
    assert WindowsLhmProvider._device_kind("Cpu").value == "cpu"


def test_windows_lhm_reference_snapshot_is_normalized_without_native_objects_leaking():
    cpu_temp = SimpleNamespace(
        Identifier="/cpu/0/temperature/0",
        Name="CPU Package",
        SensorType="Temperature",
        Value=54.0,
    )
    gpu_temp = SimpleNamespace(
        Identifier="/gpu/0/temperature/0",
        Name="GPU Core",
        SensorType="Temperature",
        Value=63.0,
    )
    cpu = SimpleNamespace(
        Identifier="/cpu/0",
        Name="Reference CPU",
        HardwareType="Cpu",
        Sensors=[cpu_temp],
        SubHardware=[],
        Update=lambda: None,
    )
    gpu = SimpleNamespace(
        Identifier="/gpu/0",
        Name="Reference GPU",
        HardwareType="GpuNvidia",
        Sensors=[gpu_temp],
        SubHardware=[],
        Update=lambda: None,
    )
    provider = WindowsLhmProvider.__new__(WindowsLhmProvider)
    provider.computer = SimpleNamespace(Hardware=[cpu, gpu])
    provider.cpu_sensor = cpu_temp
    provider.gpu_sensors = {"gpu_core_temp": gpu_temp}
    provider.storage_sensors = {}

    catalog = provider._rebuild_catalog()
    snapshot = provider.read()

    assert [(device.name, device.kind.value) for device in catalog.devices] == [
        ("Reference CPU", "cpu"),
        ("Reference GPU", "gpu"),
    ]
    assert {
        sensor.role.value: (sensor.unit, snapshot.values[sensor.id])
        for sensor in catalog.sensors
    } == {
        "cpu_package_temp": ("°C", 54.0),
        "gpu_core_temp": ("°C", 63.0),
    }


def test_windows_core_clock_roles_and_selected_cpu_aggregation():
    from hanluku_system_monitor.hardware.models import DeviceInfo, DeviceKind, HardwareCatalog, MetricRole, SensorInfo, SensorKind, SensorSnapshot
    native = WindowsLhmProvider()
    native.cpu_sensor = None
    native.gpu_sensors = {}
    native.storage_sensors = {}
    assert native._role_for_sensor(SimpleNamespace(SensorType='Clock', Name='CPU Core #1'), DeviceKind.CPU) == MetricRole.CPU_CORE_CLOCK
    assert native._role_for_sensor(SimpleNamespace(SensorType='Clock', Name='Bus Speed'), DeviceKind.CPU) is None
    assert native._role_for_sensor(SimpleNamespace(SensorType='Clock', Name='GPU Core #1'), DeviceKind.GPU) is None
    devices = [DeviceInfo(f'cpu{i}', 'test', str(i), f'CPU {i}', DeviceKind.CPU) for i in (1, 2)]
    sensors = [SensorInfo(f'core{i}', 'test', str(i), 'cpu1' if i < 3 else 'cpu2', f'CPU Core #{i}', SensorKind.CLOCK, 'MHz', MetricRole.CPU_CORE_CLOCK) for i in (1, 2, 3)]
    catalog = HardwareCatalog.from_iterables(devices, sensors)
    service = HardwareService(provider=SimpleNamespace(provider_name='test', start=lambda: catalog))
    data = service.format_monitor_data(SensorSnapshot(values={'core1': 2200, 'core2': 4800, 'core3': 5900}))
    assert data['cpu_freq_mhz'] == 3500
    assert data['cpu_freq_max_mhz'] == 4800
