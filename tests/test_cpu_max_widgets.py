from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu

from hanluku_system_monitor.config.default_values import DEFAULT_SETTINGS_BASE
from hanluku_system_monitor.core.translations import LANG_DE
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.monitoring.system_data_collector import SystemDataCollector
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.utils.settings_manager import SettingsManager
from tests.helpers import FakeMainWindow
from tests.test_cpu_frequency import handler, COLLECTOR


@pytest.mark.parametrize('readings, average, maximum', [
    ([2000, 4000], 3000, 4000), ([3100], 3100, 3100),
    ([None, -1, 0, float('nan'), float('inf'), 2500], 2500, 2500),
    ([], None, None),
])
def test_maximum_and_mean_use_one_current_sample(monkeypatch, readings, average, maximum):
    monkeypatch.setattr(f'{COLLECTOR}.sys', SimpleNamespace(platform='linux'))
    calls = []
    def frequency(*, percpu):
        assert percpu is True
        calls.append(True)
        # The advertised maximum must never be used as the current maximum.
        return [SimpleNamespace(current=value, max=9000) for value in readings]
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_freq', frequency)
    data = SystemDataCollector({}).collect_cpu_frequency_data()
    assert data == {'cpu_freq_mhz': average, 'cpu_freq_max_mhz': maximum}
    assert len(calls) == 1


def test_current_maximum_can_fall_between_samples(monkeypatch):
    monkeypatch.setattr(f'{COLLECTOR}.sys', SimpleNamespace(platform='linux'))
    values = iter([4800, 1800])
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_freq', lambda **kwargs: [SimpleNamespace(current=next(values))])
    instance = SystemDataCollector({})
    assert instance.collect_cpu_frequency_data()['cpu_freq_max_mhz'] == 4800
    assert instance.collect_cpu_frequency_data()['cpu_freq_max_mhz'] == 1800


@pytest.mark.parametrize('samples, expected', [
    ([5, 100, 8, 0], 100), ([0, 0], 0), ([None, -1, float('nan'), float('inf'), 101, 76], 76),
    ([], None), ([None, -1, 150, float('nan')], None),
])
def test_maximum_core_load_warmup_and_independence_from_total(monkeypatch, samples, expected):
    calls = []
    def percent(*, interval, percpu=False):
        assert interval is None
        calls.append(percpu)
        return samples if percpu else 7
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_percent', percent)
    instance = SystemDataCollector({})
    assert instance.collect_cpu_data() == {'cpu_percent': 7, 'cpu_load_max_percent': None}
    assert instance.collect_cpu_data() == {'cpu_percent': 7, 'cpu_load_max_percent': expected}
    assert calls.count(True) == 2


def test_core_load_is_primed_again_when_collection_moves_to_worker_thread(monkeypatch):
    current = [1]
    monkeypatch.setattr(f'{COLLECTOR}.threading', SimpleNamespace(get_ident=lambda: current[0]))
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_percent', lambda **kwargs: [98] if kwargs.get('percpu') else 7)
    instance = SystemDataCollector({})
    assert instance.collect_cpu_data()['cpu_load_max_percent'] is None
    assert instance.collect_cpu_data()['cpu_load_max_percent'] == 98
    current[0] = 2
    assert instance.collect_cpu_data()['cpu_load_max_percent'] is None
    assert instance.collect_cpu_data()['cpu_load_max_percent'] == 98


def test_per_core_failure_does_not_reuse_old_value_or_break_total(monkeypatch):
    fail = [False]
    def percent(**kwargs):
        if kwargs.get('percpu'):
            if fail[0]:
                raise OSError('not available')
            return [90]
        return 8
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_percent', percent)
    instance = SystemDataCollector({})
    instance.collect_cpu_data()
    assert instance.collect_cpu_data()['cpu_load_max_percent'] == 90
    fail[0] = True
    assert instance.collect_cpu_data() == {'cpu_percent': 8, 'cpu_load_max_percent': None}


@pytest.mark.parametrize('metric, data, expected, percent', [
    ('cpu_freq_max', {'cpu_freq_max_mhz': 4780}, '4.78 GHz', None),
    ('cpu_freq_max', {'cpu_freq_max_mhz': 0}, 'Nicht verfügbar', None),
    ('cpu_freq_max', {}, 'Nicht verfügbar', None),
    ('cpu_load_max', {'cpu_load_max_percent': 100}, '100.0%', 100),
    ('cpu_load_max', {'cpu_load_max_percent': 0}, '0.0%', 0),
    ('cpu_load_max', {'cpu_load_max_percent': float('nan')}, 'Nicht verfügbar', None),
    ('cpu_load_max', {'cpu_load_max_percent': -1}, 'Nicht verfügbar', None),
    ('cpu_load_max', {'cpu_load_max_percent': 200}, 'Nicht verfügbar', None),
    ('cpu_load_max', {}, 'Nicht verfügbar', None),
])
def test_display_and_missing_values(qapp, metric, data, expected, percent):
    instance = handler()
    outputs = {}
    instance.metric_updated.connect(lambda key, payload: outputs.update({key: payload}))
    instance.process_new_data(data)
    assert outputs[metric]['value_text'] == expected
    assert outputs[metric]['percent_value'] == percent
    assert not outputs[metric]['is_alarm']


@pytest.mark.parametrize('key, label, data, expected', [
    ('cpu_freq_max', 'CPU Max', {'cpu_freq_max_mhz': 4780}, '4.78 GHz'),
    ('cpu_load_max', 'CPU Last Max', {'cpu_load_max_percent': 100}, '100.0%'),
])
def test_cpu_menu_real_widgets_restore_and_layout_settings(qtbot, monkeypatch, tmp_path, key, label, data, expected):
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.load_layout', lambda *_: {})
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.save_layout', lambda *_: True)
    main = FakeMainWindow(translator=SimpleNamespace(translate=lambda k: LANG_DE.get(k, k)))
    qtbot.addWidget(main)
    main.settings_manager = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    main.settings_manager.set_setting('metric_order', ['cpu', 'ram'])
    main.hw_manager = SimpleNamespace(capabilities=SimpleNamespace(supports=lambda _: False),storage_sensors={},storage_display_names={})
    del main.detachable_manager
    main.ui_manager = UIManager(main)
    main.ui_manager.update_dynamic_metric_order()
    order = main.settings_manager.get_setting('metric_order')
    assert order == ['cpu', 'cpu_freq', 'cpu_freq_max', 'cpu_load_max', 'cpu_power', 'cpu_throttle', 'ram']
    main.action_handler = ActionHandler(main)
    main.detachable_manager = DetachableManager(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    monkeypatch.setattr(main.action_handler, '_show_hide_notice', lambda _: None)
    instance = handler()
    instance.metric_updated.connect(main.detachable_manager.update_widget_display)
    menu = QMenu(main)
    qtbot.addWidget(menu)
    TrayMenuBuilder(main)._create_visibility_menu(menu)
    cpu = next(a.menu() for a in menu.actions()[0].menu().actions() if a.text() == 'CPU')
    action = next(a for a in cpu.actions() if a.text() == label)
    assert not action.isChecked()
    try:
        action.trigger()
        widget = main.detachable_manager.active_widgets[key]
        assert widget.isVisible()
        instance.process_new_data(data)
        assert widget.value.text() == expected
        widget.move(100, 150)
        widget.setFixedWidth(360)
        action.trigger()
        assert key not in main.detachable_manager.active_widgets
        action.trigger()
        restored = main.detachable_manager.active_widgets[key]
        assert restored.pos() == QPoint(100, 150) and restored.width() == 360
        main.settings_manager.set_setting(f'{key}_color', '#123456')
        assert main.detachable_manager.save_layout_as('cpu-max')
        saved = main.detachable_manager.layouts['cpu-max']
        assert saved['visibility_settings'][f'show_{key}'] is True
        assert saved['color_settings'][f'{key}_color'] == '#123456'
        reloaded = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
        assert reloaded.get_setting(f'show_{key}') is True
    finally:
        main.detachable_manager.save_timer.stop()
        for widget in main.detachable_manager.active_widgets.values():
            qtbot.addWidget(widget)


def test_windows_nominal_clock_is_not_used_as_a_measured_core_max(monkeypatch):
    monkeypatch.setattr(f'{COLLECTOR}.sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(f'{COLLECTOR}.psutil.cpu_freq', lambda **kwargs: [SimpleNamespace(current=3200, max=5000)])
    assert SystemDataCollector({}).collect_cpu_frequency_data() == {'cpu_freq_mhz': None, 'cpu_freq_max_mhz': None}
