from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.config.default_values import DEFAULT_SETTINGS_BASE
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.core.translations import LANG_DE
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.monitoring.system_data_collector import SystemDataCollector
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.utils.settings_manager import SettingsManager
from tests.helpers import FakeMainWindow, FakeSettingsManager


COLLECTOR = 'hanluku_system_monitor.monitoring.system_data_collector'


def collector(monkeypatch, readings):
    monkeypatch.setattr(f'{COLLECTOR}.sys', SimpleNamespace(platform='linux'))
    monkeypatch.setattr(f'{COLLECTOR}.PSUTIL_AVAILABLE', True)
    def cpu_freq(*, percpu):
        assert percpu is True
        return [SimpleNamespace(current=v) for v in readings]
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_freq', cpu_freq)
    return SystemDataCollector({})


@pytest.mark.parametrize('readings, expected', [
    ([2000, 4000], 3000), ([2912.21], 2912.21),
    ([0, -1, None, float('nan'), float('inf'), 3500], 3500),
    ([], None), ([0, -1, None, float('nan')], None),
])
def test_average_of_valid_reported_frequencies(monkeypatch, readings, expected):
    data = collector(monkeypatch, readings).collect_cpu_frequency_data()
    assert data["cpu_freq_mhz"] == expected


@pytest.mark.parametrize('error', [OSError('denied'), NotImplementedError(), RuntimeError('unavailable')])
def test_frequency_failure_does_not_interrupt_other_metrics(monkeypatch, error):
    instance = collector(monkeypatch, [])
    def fail(**kwargs):
        raise error
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_freq', fail)
    monkeypatch.setattr(instance, 'collect_ram_data', lambda: {'ram_percent': 25})
    monkeypatch.setattr(instance, 'collect_disk_data', lambda: {'disk_percent': -1})
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_percent', lambda **kwargs: 42)
    monkeypatch.setattr(instance.cpu_diagnostics, 'collect', lambda: {'cpu_power_w': None, 'cpu_throttle_event': None})
    data = instance.collect_all()
    assert data == {'cpu_percent': 42, 'cpu_load_max_percent': None, 'cpu_freq_mhz': None, 'cpu_freq_max_mhz': None, 'ram_percent': 25, 'disk_percent': -1, 'cpu_power_w': None, 'cpu_throttle_event': None}


def test_frequency_without_psutil(monkeypatch):
    monkeypatch.setattr(f'{COLLECTOR}.PSUTIL_AVAILABLE', False)
    assert SystemDataCollector({}).collect_cpu_frequency_data() == {'cpu_freq_mhz': None, 'cpu_freq_max_mhz': None}


def handler():
    translator = SimpleNamespace(translate=lambda key: LANG_DE.get(key, key))
    return DataHandler(SimpleNamespace(
        translator=translator,
        settings_manager=FakeSettingsManager(),
        hardware_manager=SimpleNamespace(storage_sensors={}),
    ))


@pytest.mark.parametrize('value, expected', [
    (2912.21, '2.91 GHz'), (800, '0.80 GHz'), (5000, '5.00 GHz'),
    (None, 'Nicht verfügbar'), (0, 'Nicht verfügbar'), (-1, 'Nicht verfügbar'),
    (float('nan'), 'Nicht verfügbar'), (float('inf'), 'Nicht verfügbar'),
    ('bad', 'Nicht verfügbar'),
])
def test_frequency_payload_units_missing_readings_and_no_alarm(qapp, value, expected):
    instance = handler()
    updates = []
    instance.metric_updated.connect(lambda key, payload: updates.append((key, payload)))
    data = {} if value is None else {'cpu_freq_mhz': value}
    assert instance._process_single_metric('cpu_freq', instance.METRIC_CONFIG['cpu_freq'], data) is False
    key, payload = updates[0]
    assert key == 'cpu_freq'
    assert payload['value_text'] == expected
    assert payload['percent_value'] is None
    assert payload['is_alarm'] is False
    assert payload['normal_color'] == DEFAULT_SETTINGS_BASE['cpu_freq_color']


def test_frequency_menu_live_data_hide_restore_and_legacy_order(qtbot, monkeypatch):
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.load_layout', lambda *_: {})
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.save_layout', lambda *_: None)
    main = FakeMainWindow(settings_overrides={
        'metric_order': ['cpu', 'ram'], 'label_truncate_enabled': False,
    }, translator=SimpleNamespace(translate=lambda key: LANG_DE.get(key, key)))
    qtbot.addWidget(main)
    main.hw_manager = SimpleNamespace(
        capabilities=SimpleNamespace(supports=lambda role: False),
        storage_sensors={}, storage_display_names={},
    )
    # Build definitions from a pre-frequency installation, without a sensor provider.
    del main.detachable_manager
    main.ui_manager = UIManager(main)
    assert main.settings_manager.get_setting('metric_order') == ['cpu', 'cpu_freq', 'cpu_freq_max', 'cpu_load_max', 'cpu_power', 'cpu_throttle', 'ram']
    main.ui_manager.update_dynamic_metric_order()
    assert main.settings_manager.get_setting('metric_order').count('cpu_freq') == 1
    main.action_handler = ActionHandler(main)
    main.detachable_manager = DetachableManager(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    # Avoid desktop notifications in this GUI test.
    monkeypatch.setattr(main.action_handler, '_show_hide_notice', lambda key: None)
    root = QMenu(main)
    qtbot.addWidget(root)
    TrayMenuBuilder(main)._create_visibility_menu(root)
    display = root.actions()[0].menu()
    cpu = next(a.menu() for a in display.actions() if a.text() == 'CPU')
    action = next(a for a in cpu.actions() if a.text() == 'CPU Ø')
    assert not action.isChecked()
    instance = handler()
    instance.metric_updated.connect(main.detachable_manager.update_widget_display)
    try:
        action.trigger()
        widget = main.detachable_manager.active_widgets['cpu_freq']
        assert widget.isVisible()
        assert widget.bar is None
        widget.move(QPoint(100, 150))
        widget.setFixedWidth(320)
        instance.process_new_data({'cpu_freq_mhz': 2912.21})
        assert widget.value.text() == '2.91 GHz'
        instance.process_new_data({})
        assert widget.value.text() == 'Nicht verfügbar'
        action.trigger()
        assert 'cpu_freq' not in main.detachable_manager.active_widgets
        assert main.settings_manager.get_setting('show_cpu_freq') is False
        action.trigger()
        restored = main.detachable_manager.active_widgets['cpu_freq']
        assert restored.pos() == QPoint(100, 150)
        assert restored.width() == 320
        assert main.settings_manager.get_setting('show_cpu_freq') is True
    finally:
        main.detachable_manager.save_timer.stop()
        for widget in main.detachable_manager.active_widgets.values():
            qtbot.addWidget(widget)


def test_frequency_settings_survive_reload_and_belong_to_layout(qapp, tmp_path):
    path = tmp_path / 'settings.json'
    instance = SettingsManager(path, DEFAULT_SETTINGS_BASE)
    assert instance.get_setting('show_cpu_freq') is False
    instance.set_setting(SettingsKey.SHOW_CPU_FREQ.value, True)
    instance.set_setting(SettingsKey.CPU_FREQ_COLOR.value, '#123456')
    reloaded = SettingsManager(path, DEFAULT_SETTINGS_BASE)
    assert reloaded.get_setting('show_cpu_freq') is True
    assert reloaded.get_setting('cpu_freq_color') == '#123456'
    layout = reloaded.get_complete_layout_settings()
    assert any(section.get("show_cpu_freq") is True for section in layout.values())
    assert any(section.get("cpu_freq_color") == "#123456" for section in layout.values())
