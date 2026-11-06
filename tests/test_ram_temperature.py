from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QMenu

from hanluku_system_monitor.config.default_values import DEFAULT_SETTINGS_BASE
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.core.translations import LANG_DE
from hanluku_system_monitor.hardware.models import DeviceInfo, DeviceKind, HardwareCatalog, MetricRole, SensorInfo, SensorKind, SensorSnapshot
from hanluku_system_monitor.hardware.providers.linux_hwmon import LinuxHwmonProvider, infer_device_kind, infer_role
from hanluku_system_monitor.hardware.providers.windows_lhm import WindowsLhmProvider
from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.utils.settings_manager import SettingsManager
from tests.helpers import FakeMainWindow, FakeSettingsManager


@pytest.mark.parametrize('driver', ['jc42', 'spd5118'])
def test_known_memory_sensor_detection_scale_and_missing_reading(tmp_path, driver):
    hwmon = tmp_path / 'hwmon0'
    hwmon.mkdir()
    (hwmon / 'name').write_text(driver)
    reading = hwmon / 'temp1_input'
    reading.write_text('41750')
    provider = LinuxHwmonProvider((tmp_path,))
    catalog = provider.start()
    assert catalog.devices[0].kind == DeviceKind.MEMORY
    sensor, = catalog.sensors_by_role(MetricRole.RAM_TEMP)
    assert provider.read().values[sensor.id] == 41.75
    reading.unlink()
    assert sensor.id in provider.read().errors


@pytest.mark.parametrize('kind, label, expected', [
    (DeviceKind.MOTHERBOARD, 'DIMM A1', MetricRole.RAM_TEMP),
    (DeviceKind.CONTROLLER, 'DRAM', MetricRole.RAM_TEMP),
    (DeviceKind.MOTHERBOARD, 'DIMM_A2', MetricRole.RAM_TEMP),
    (DeviceKind.MOTHERBOARD, 'System', None),
    (DeviceKind.OTHER, 'temp1', None),
    (DeviceKind.GPU, 'Memory', MetricRole.GPU_MEMORY_TEMP),
    (DeviceKind.GPU, 'VRAM', MetricRole.GPU_MEMORY_TEMP),
])
def test_ram_role_is_not_inferred_from_unrelated_temperatures(kind, label, expected):
    assert infer_role(kind, SensorKind.TEMPERATURE, label, 'temp', 1) == expected
    if kind == DeviceKind.OTHER:
        assert infer_device_kind('lm75', '/generic') == DeviceKind.OTHER


def ram_service():
    sensors = [SensorInfo(f'ram{i}', 'test', f'ram{i}', 'memory', f'DIMM {i}', SensorKind.TEMPERATURE,
                          '°C', MetricRole.RAM_TEMP) for i in (1, 2)]
    device = DeviceInfo("memory", "test", "memory", "RAM", DeviceKind.MEMORY)
    catalog = HardwareCatalog(devices=(device,), sensors=tuple(sensors))
    return HardwareService(provider=SimpleNamespace(provider_name='test', start=lambda: catalog))


@pytest.mark.parametrize('values, expected', [
    ({'ram1': 40, 'ram2': 51.5}, 51.5),
    ({'ram1': 0}, 0), ({'ram1': -5}, -5),
    ({'ram1': float('nan'), 'ram2': 42}, 42),
    ({'ram1': float('inf')}, None), ({}, None),
])
def test_ram_temperature_uses_hottest_valid_current_reading(values, expected):
    data = ram_service().format_monitor_data(SensorSnapshot(values=values))
    assert data.get('ram_temp') == expected


@pytest.mark.parametrize('unit, expected', [('C', '41.8°C'), ('K', '314.9 K')])
def test_display_temperature_units_and_missing_reading(qapp, unit, expected):
    settings = FakeSettingsManager({'temperature_unit': unit})
    handler = DataHandler(SimpleNamespace(hardware_manager=ram_service(), settings_manager=settings,
        translator=SimpleNamespace(translate=lambda key: LANG_DE.get(key, key))))
    outputs = {}
    handler.metric_updated.connect(lambda key, data: outputs.update({key: data}))
    handler.process_new_data({'ram_temp': 41.75})
    assert outputs['ram_temp']['value_text'] == expected
    assert outputs['ram_temp']['percent_value'] is None
    assert not outputs['ram_temp']['is_alarm']
    handler.process_new_data({})
    assert outputs['ram_temp']['value_text'] == 'Nicht verfügbar'


def test_windows_memory_temperature_mapping_keeps_vram_separate():
    provider = WindowsLhmProvider()
    provider.cpu_sensor = None
    provider.gpu_sensors = {}
    provider.storage_sensors = {}
    sensor = SimpleNamespace(SensorType='Temperature', Name='DIMM A1')
    assert provider._device_kind('Memory') == DeviceKind.MEMORY
    assert provider._role_for_sensor(sensor, DeviceKind.MEMORY) == MetricRole.RAM_TEMP
    assert provider._role_for_sensor(sensor, DeviceKind.MOTHERBOARD) == MetricRole.RAM_TEMP
    assert provider._role_for_sensor(sensor, DeviceKind.GPU) is None
    sensor.SensorType = 'Voltage'
    assert provider._role_for_sensor(sensor, DeviceKind.MEMORY) is None


def test_menu_under_ram_capabilities_and_persisted_visibility(qtbot, tmp_path):
    translator = SimpleNamespace(translate=lambda key: LANG_DE.get(key, key))
    main = FakeMainWindow(translator=translator)
    qtbot.addWidget(main)
    main.settings_manager = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    main.hw_manager = ram_service()
    del main.detachable_manager
    main.ui_manager = UIManager(main)
    assert 'ram_temp' in main.ui_manager.metric_widgets
    assert 'ram_temp' in main.settings_manager.get_setting('metric_order')
    assert main.ui_manager.metric_widgets['ram_temp']['has_bar'] is False
    main.action_handler = ActionHandler(main)
    active = {}
    main.detachable_manager = SimpleNamespace(active_widgets=active, detach_metric=lambda key: active.update({key: SimpleNamespace(isVisible=lambda: True)}))
    main.tray_icon_manager.rebuild_menu = lambda: None
    menu = QMenu(main)
    qtbot.addWidget(menu)
    TrayMenuBuilder(main)._create_visibility_menu(menu)
    display = menu.actions()[0].menu()
    ram = next(a.menu() for a in display.actions() if a.text() == 'RAM')
    action = next(a for a in ram.actions() if a.text() == 'RAM Temp')
    assert not action.isChecked()
    action.trigger()
    assert 'ram_temp' in active
    assert main.settings_manager.get_setting('show_ram_temp') is True
    layout = main.settings_manager.get_complete_layout_settings()
    assert layout['visibility_settings']['show_ram_temp'] is True
    assert layout['color_settings']['ram_temp_color'] == '#00A8FC'
    reloaded = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    assert reloaded.get_setting('show_ram_temp') is True
    main.hw_manager.catalog = HardwareCatalog()
    del main.detachable_manager
    main.ui_manager.update_dynamic_metric_order()
    main.ui_manager._create_metric_rows()
    assert 'ram_temp' not in main.ui_manager.metric_widgets


def test_windows_initialization_enables_memory_discovery_before_open(tmp_path, monkeypatch):
    import sys
    from hanluku_system_monitor.hardware.providers import windows_lhm

    computer = SimpleNamespace()
    def open_computer():
        assert computer.IsMemoryEnabled is True
        assert computer.IsCpuEnabled is True
    computer.Open = open_computer
    native = SimpleNamespace(Computer=lambda: computer)
    monkeypatch.setitem(sys.modules, 'LibreHardwareMonitor', SimpleNamespace(Hardware=native))
    monkeypatch.setitem(sys.modules, 'LibreHardwareMonitor.Hardware', native)
    monkeypatch.setattr(windows_lhm, 'clr', SimpleNamespace(AddReference=lambda _: None), raising=False)
    provider = WindowsLhmProvider.__new__(WindowsLhmProvider)
    provider.sensor_cache = {}
    provider.hardware_fingerprint = ''
    provider.cache_updated = False
    provider.initialization_log = []
    monkeypatch.setattr(provider, '_resolve_required_dll_paths', lambda: ({name: tmp_path / name for name in provider.REQUIRED_DLLS}, []))
    monkeypatch.setattr(provider, '_add_windows_dll_directory', lambda _: None)
    for name in ('_create_hardware_fingerprint', '_detect_hardware_with_diagnostics', '_log_final_status'):
        monkeypatch.setattr(provider, name, lambda: None)
    provider._initialize_lhm()
    assert provider.lhm_support is True
    assert provider.computer is computer
