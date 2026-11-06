from ctypes import Structure, c_uint, cast, POINTER
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QRect, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMenu

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.config.default_values import DEFAULT_SETTINGS_BASE
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.core.translations import LANG_DE
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.hardware.fans import fan_metric_key, fan_widgets
from hanluku_system_monitor.hardware.models import DeviceInfo, DeviceKind, HardwareCatalog, SensorInfo, SensorKind, SensorSnapshot
from hanluku_system_monitor.hardware.providers.amd_gpu import AmdGpuProvider
from hanluku_system_monitor.hardware.providers.nvidia_nvml import NvidiaNvmlProvider
from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.ui.widgets.fan_settings_dialog import FanSettingsDialog
from hanluku_system_monitor.utils.settings_manager import SettingsManager
from tests.helpers import FakeMainWindow, FakeSettingsManager
from tests.test_linux_providers import FakeNvml


def catalog():
    devices = [DeviceInfo(kind.value, 'test', kind.value, name, kind) for kind, name in (
        (DeviceKind.CPU, 'CPU'), (DeviceKind.GPU, 'GPU'), (DeviceKind.MOTHERBOARD, 'Board'),
    )]
    sensors = [SensorInfo(id, 'test', id, dev, name, SensorKind.FAN, unit) for id, dev, name, unit in (
        ('cpu-fan', 'cpu', 'CPU Fan', 'RPM'), ('gpu-fan', 'gpu', 'GPU Fan 1', 'RPM'),
        ('board-1', 'motherboard', 'fan1', 'RPM'), ('board-2', 'motherboard', 'Chassis Fan', 'RPM'),
        ('percent', 'gpu', 'Fan speed', '%'),
    )]
    return HardwareCatalog.from_iterables(devices, sensors)


def service():
    return HardwareService(provider=SimpleNamespace(provider_name='test', start=catalog, close=lambda: None))


def test_fan_identities_and_conservative_assignment_survive_reordering_and_absence():
    hardware = service()
    settings = FakeSettingsManager()
    first = fan_widgets(hardware, settings)
    assert [fan.group for fan in first] == ['cpu', 'gpu', 'other', 'chassis']
    assert len({fan.key for fan in first}) == 4
    assert all(fan.sensor_id != 'percent' for fan in first)
    hardware.catalog = HardwareCatalog.from_iterables(hardware.catalog.devices, reversed(hardware.catalog.sensors))
    assert {f.sensor_id: f.key for f in fan_widgets(hardware, settings)} == {f.sensor_id: f.key for f in first}
    settings.set_setting('fan_widgets', {'board-1': {'name': 'CPU cooler', 'group': 'cpu', 'color': '#123456'}})
    hardware.catalog = HardwareCatalog()
    saved = fan_widgets(hardware, settings)[0]
    assert saved.key == fan_metric_key('board-1') and not saved.present
    assert saved.name == 'CPU cooler' and saved.group == 'cpu'


@pytest.mark.parametrize('rpm, expected', [(800, 800), (0, 0), (-1, None), (None, None), (float('nan'), None), (float('inf'), None)])
def test_service_preserves_stop_and_filters_invalid_rpm(rpm, expected):
    data = service().format_monitor_data(SensorSnapshot(values={} if rpm is None else {'cpu-fan': rpm}))
    assert data['fan_rpms']['cpu-fan'] == expected
    assert data['fan_rpms']['board-1'] is None
    assert 'percent' not in data['fan_rpms']


class FanNvml(FakeNvml):
    fail = False
    def nvmlDeviceGetNumFans(self, handle):
        return 2
    def nvmlDeviceGetFanSpeedRPM(self, handle):
        if self.fail:
            raise RuntimeError('sensor disappeared')
        return 800
    class c_nvmlFanSpeedInfo_t(Structure):
        _fields_ = [('version', c_uint), ('fan', c_uint), ('speed', c_uint)]
    nvmlFanSpeedInfo_v1 = 0x100000C
    def _nvmlGetFunctionPointer(self, name):
        assert name == 'nvmlDeviceGetFanSpeedRPM'
        def read(handle, ptr):
            info = cast(ptr, POINTER(self.c_nvmlFanSpeedInfo_t)).contents
            assert info.version == self.nvmlFanSpeedInfo_v1
            info.speed = 900 + info.fan
            return 0
        return read
    def _nvmlCheckReturn(self, result):
        assert result == 0


def test_nvml_individual_fans_rpm_and_partial_read_failure():
    nvml = FanNvml()
    provider = NvidiaNvmlProvider(nvml)
    fans = [s for s in provider.start().sensors if s.kind == SensorKind.FAN]
    assert len(fans) == 2
    values = provider.read().values
    assert [values[s.id] for s in fans] == [800, 901]
    assert all(s.unit == 'RPM' for s in fans)
    nvml.fail = True
    snapshot = provider.read()
    assert fans[0].id in snapshot.errors
    assert snapshot.values[fans[1].id] == 901
    provider.close()


def test_nvml_missing_or_unsupported_rpm_has_no_percentage_fallback():
    class Unsupported(FakeNvml):
        def nvmlDeviceGetFanSpeedRPM(self, handle):
            raise RuntimeError('Not supported')
        def nvmlDeviceGetFanSpeed(self, handle):
            return 40
    for module in (FakeNvml(), Unsupported()):
        provider = NvidiaNvmlProvider(module)
        try:
            assert not any(s.kind == SensorKind.FAN for s in provider.start().sensors)
            assert provider.read().values
        finally:
            provider.close()


def test_amd_gpu_discovers_multiple_fans_and_reports_missing_file(tmp_path):
    device = tmp_path / 'drm/card0/device'
    hwmon = device / 'hwmon/hwmon1'
    hwmon.mkdir(parents=True)
    (device / 'uevent').write_text('DRIVER=amdgpu')
    for i, rpm in ((1, 0), (2, 1300)):
        (hwmon / f'fan{i}_input').write_text(str(rpm))
    provider = AmdGpuProvider(tmp_path / 'drm')
    fans = [s for s in provider.start().sensors if s.kind == SensorKind.FAN]
    assert len(fans) == 2
    assert sorted(provider.read().values[s.id] for s in fans) == [0, 1300]
    (hwmon / 'fan1_input').unlink()
    assert fans[0].id in provider.read().errors
    provider.close()


@pytest.fixture
def app(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.load_layout', lambda *_: {})
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.save_layout', lambda *_: True)
    translator = SimpleNamespace(translate=lambda key, **kwargs: LANG_DE.get(key, key).format(**kwargs))
    hardware = service()
    data = hardware.format_monitor_data(SensorSnapshot(values={'cpu-fan': 800, 'gpu-fan': 900, 'board-1': 0}))
    main = FakeMainWindow(translator=translator)
    qtbot.addWidget(main)
    main.settings_manager = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    main.hw_manager = hardware
    main.context = SimpleNamespace(hardware_manager=hardware, settings_manager=main.settings_manager,
        translator=translator, get_latest_monitor_data=lambda: data)
    main.context.data_handler = DataHandler(main.context)
    main.settings_manager.setting_changed.connect(main.context.data_handler.on_setting_changed)
    del main.detachable_manager
    main.ui_manager = UIManager(main)
    main.action_handler = ActionHandler(main)
    main.detachable_manager = DetachableManager(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    monkeypatch.setattr(main.action_handler, '_show_hide_notice', lambda key: None)
    main.context.data_handler.metric_updated.connect(main.detachable_manager.update_widget_display)
    yield main
    main.detachable_manager.save_timer.stop()
    for widget in main.detachable_manager.active_widgets.values():
        qtbot.addWidget(widget)


def find(menu, text):
    return next(a for a in menu.actions() if a.text() == text)


def fan_menu(main, qtbot):
    root = QMenu(main)
    qtbot.addWidget(root)
    TrayMenuBuilder(main)._create_visibility_menu(root)
    return find(root.actions()[0].menu(), 'Lüfter').menu()


def test_fan_menu_enable_stop_missing_hide_restore_and_monitor_recovery(app, qtbot, monkeypatch):
    main = app
    menu = fan_menu(main, qtbot)
    cpu_menu = find(menu, 'CPU-Lüfter').menu()
    action = cpu_menu.actions()[0]
    assert not action.isChecked()
    key = fan_metric_key('cpu-fan')
    action.trigger()
    widget = main.detachable_manager.active_widgets[key]
    assert widget.isVisible() and widget.bar is None
    main.context.data_handler.process_new_data(main.context.get_latest_monitor_data())
    assert widget.value.text() == '800 RPM'
    main.context.data_handler.process_new_data({'fan_rpms': {'cpu-fan': 0}})
    assert widget.value.text() == '0 RPM'
    main.context.data_handler.process_new_data({})
    assert widget.value.text() == 'Nicht verfügbar'
    widget.move(100, 150)
    widget.setFixedWidth(340)
    action.trigger()
    assert key not in main.detachable_manager.active_widgets
    action.trigger()
    restored = main.detachable_manager.active_widgets[key]
    assert restored.pos() == QPoint(100, 150) and restored.width() == 340
    area = QRect(-1920, 0, 1920, 1080)
    monkeypatch.setattr(QApplication, 'primaryScreen', lambda: SimpleNamespace(availableGeometry=lambda: area))
    main.action_handler.recover_widgets_on_primary()
    assert area.contains(restored.geometry())


def test_mapping_dialog_save_cancel_color_validation_and_snapshot(app, qtbot):
    main = app
    dialog = FanSettingsDialog(main)
    qtbot.addWidget(dialog)
    group, name, color, rpm = dialog.rows['board-1']
    assert rpm.text() == '0 RPM'
    assert dialog.rows['board-2'][3].text() == 'Nicht verfügbar'
    name.setText('Front')
    group.setCurrentIndex(group.findData('chassis'))
    color.setText('invalid color')
    before = main.settings_manager.get_setting('fan_widgets')
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert main.settings_manager.get_setting('fan_widgets') == before
    color.setText('#12ab34')
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert main.settings_manager.get_setting('fan_widgets')['board-1']['name'] == 'Front'
    main.ui_manager.refresh_metric_definitions()
    menu = fan_menu(main, qtbot)
    front = find(find(menu, 'Gehäuselüfter').menu(), 'Front')
    front.trigger()
    key = fan_metric_key('board-1')
    main.context.data_handler.process_new_data(main.context.get_latest_monitor_data())
    assert main.detachable_manager.active_widgets[key].value.text() == '0 RPM'
    assert main.ui_manager.get_metric_color(key) == '#12ab34'
    canceled = FanSettingsDialog(main)
    qtbot.addWidget(canceled)
    canceled.rows['board-1'][1].setText('Discard')
    canceled.reject()
    assert main.settings_manager.get_setting('fan_widgets')['board-1']['name'] == 'Front'


def test_saved_layout_reload_and_disappearing_sensor_keep_mapping_and_geometry(app):
    main = app
    key = fan_metric_key('cpu-fan')
    main.action_handler.toggle_metric_visibility(key, True)
    widget = main.detachable_manager.active_widgets[key]
    widget.move(120, 160)
    widget.setFixedWidth(350)
    assert main.detachable_manager.save_layout_as('fan-test')
    saved = main.detachable_manager.layouts['fan-test']
    assert saved['visibility_settings'][f'show_{key}'] is True
    assert saved['system_settings']['fan_widgets']['cpu-fan']['group'] == 'cpu'
    reloaded = SettingsManager(main.settings_manager.settings_file_path, DEFAULT_SETTINGS_BASE)
    assert reloaded.get_setting(f'show_{key}') is True
    assert reloaded.get_setting('fan_widgets')['cpu-fan']['group'] == 'cpu'
    main.hw_manager.catalog = HardwareCatalog()
    main.ui_manager.refresh_metric_definitions()
    main.context.data_handler.process_new_data({})
    assert widget.value.text() == 'Nicht verfügbar'
    main.detachable_manager.load_layout('fan-test')
    restored = main.detachable_manager.active_widgets[key]
    assert restored.pos() == QPoint(120, 160) and restored.width() == 350
    assert key in main.ui_manager.metric_widgets
    main.hw_manager.catalog = catalog()
    main.ui_manager.refresh_metric_definitions()
    main.context.data_handler.process_new_data(main.context.get_latest_monitor_data())
    assert restored.value.text() == '800 RPM'


def test_manage_action_dialog_on_primary_then_refreshes_menu(app, qtbot, monkeypatch):
    main = app
    calls = []
    main.tray_icon_manager.rebuild_menu = lambda: calls.append(True)
    area = QRect(0, 1080, 1920, 1040)
    monkeypatch.setattr(QApplication, 'primaryScreen', lambda: SimpleNamespace(availableGeometry=lambda: area))
    menu = fan_menu(main, qtbot)
    checked = []
    def accept_dialog():
        dialog = main.action_handler._active_layout_dialog
        assert isinstance(dialog, FanSettingsDialog)
        checked.append(area.contains(dialog.frameGeometry()))
        dialog.rows['cpu-fan'][1].setText('CPU cooler')
        dialog.accept()
    QTimer.singleShot(10, accept_dialog)
    find(menu, 'Lüfter zuordnen und benennen…').trigger()
    qtbot.waitUntil(lambda: bool(calls))
    assert checked == [True]
    assert main.settings_manager.get_setting('fan_widgets')['cpu-fan']['name'] == 'CPU cooler'
