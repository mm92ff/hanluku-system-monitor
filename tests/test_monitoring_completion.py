import csv
import sqlite3
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from hanluku_system_monitor.config.default_values import DEFAULT_SETTINGS_BASE
from hanluku_system_monitor.core.app_context import AppContext
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.core.translations import LANG_DE
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.hardware.fans import fan_metric_key
from hanluku_system_monitor.hardware.models import MetricRole, SensorSnapshot
from hanluku_system_monitor.hardware.providers.fake import FakeHardwareProvider
from hanluku_system_monitor.hardware.service import HardwareService
from hanluku_system_monitor.monitoring.history_manager import HistoryManager
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.ui.widgets.graph_widget import GraphWidget
from hanluku_system_monitor.ui.widgets.monitoring_window import MonitoringWindow
from hanluku_system_monitor.utils.settings_manager import SettingsManager
from tests.helpers import FakeMainWindow


@pytest.fixture
def history(qapp, tmp_path, monkeypatch):
    settings = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    settings.set_setting('monitoring_enabled', True)
    settings.set_setting('fan_widgets', {'sensor-1': {'name': 'Front', 'group': 'chassis', 'color': '#12ab34'}})
    translator = SimpleNamespace(translate=lambda key, **kwargs: LANG_DE.get(key, key).format(**kwargs))
    context = SimpleNamespace(set_latest_monitor_data=lambda data: None, translator=translator)
    manager = HistoryManager(settings, tmp_path, context)
    context.history_manager = manager
    clock = [time.time()]
    monkeypatch.setattr('hanluku_system_monitor.monitoring.history_manager.time', SimpleNamespace(time=lambda: clock[0]))
    yield manager, settings, context, clock
    manager.shutdown()


def test_observed_peaks_all_new_metrics_gaps_and_no_stale_duplication(history):
    manager, _, context, clock = history
    first = {'cpu_freq_mhz': 2500, 'cpu_freq_max_mhz': 4900, 'cpu_load_max_percent': 100,
             'ram_temp': 43, 'gpu_load_percent': 0, 'fan_rpms': {'sensor-1': 0},
             'cpu_power_w': 40, 'cpu_throttle_event': 1}
    AppContext.set_latest_monitor_data(context, first)
    AppContext.set_latest_monitor_data(context, {**first, 'cpu_freq_max_mhz': 2000, 'cpu_load_max_percent': 10, 'cpu_throttle_event': 0})
    manager._collect_data_point()
    key = fan_metric_key('sensor-1')
    all_keys = ['cpu_freq', 'cpu_freq_max', 'cpu_load_max', 'ram_temp', 'gpu_load', key, 'cpu_power', 'cpu_throttle']
    points = manager.get_data_for_metrics(all_keys, hours_ago=None)
    assert {key: points[key][0][1] for key in all_keys} == dict(zip(all_keys, [2500, 4900, 100, 43, 0, 0, 40, 1]))
    clock[0] += 60
    manager._collect_data_point()
    assert manager.get_data_for_metrics([key], None)[key][-1][1] is None
    clock[0] += 60
    manager._collect_data_point()
    assert len(manager.get_data_for_metrics([key], None)[key]) == 2
    AppContext.set_latest_monitor_data(context, {'fan_rpms': {'sensor-1': 900}, 'cpu_freq_max_mhz': 1800, 'cpu_load_max_percent': 0})
    manager._collect_data_point()
    assert manager.get_data_for_metrics(['cpu_freq_max'], None)['cpu_freq_max'][-1][1] == 1800
    assert manager.get_session_stats(key) == {'min': 0, 'max': 900, 'avg': 450}


def test_invalid_readings_are_gaps_and_renaming_keeps_identity(history):
    manager, settings, _, clock = history
    key = fan_metric_key('sensor-1')
    manager.observe_snapshot({'fan_rpms': {'sensor-1': 800}})
    manager._collect_data_point()
    settings.set_setting('fan_widgets', {'sensor-1': {'name': 'Case front'}})
    clock[0] += 1
    manager.observe_snapshot({'fan_rpms': {'sensor-1': 850}})
    manager._collect_data_point()
    assert manager.get_metric_catalog()[key] == {'name': 'Case front', 'unit': 'RPM'}
    clock[0] += 1
    manager.observe_snapshot({'fan_rpms': {'sensor-1': float('nan')}, 'cpu_freq_mhz': float('inf')})
    manager._collect_data_point()
    assert manager.get_data_for_metrics([key], None)[key][-1][1] is None
    assert manager.get_session_stats(key) == {'min': 800, 'max': 850, 'avg': 825}


def test_recording_toggle_does_not_include_disabled_interval(history):
    manager, _, _, clock = history
    manager.observe_snapshot({'cpu_freq_max_mhz': 4500})
    manager.stop_monitoring()
    manager.observe_snapshot({'cpu_freq_max_mhz': 5900})
    manager.start_monitoring()
    clock[0] += 60
    manager.observe_snapshot({'cpu_freq_max_mhz': 1800})
    manager._collect_data_point()
    values = [v for _, v in manager.get_data_for_metrics(['cpu_freq_max'], None)['cpu_freq_max']]
    assert values == [4500, 1800]


def test_old_database_remains_readable_and_metadata_survives_restart(qapp, tmp_path):
    db = tmp_path / HistoryManager.DB_NAME
    timestamp = time.time()
    with sqlite3.connect(db) as connection:
        connection.execute('CREATE TABLE history(timestamp REAL, metric_key TEXT, value REAL, PRIMARY KEY(timestamp, metric_key))')
        connection.execute('INSERT INTO history VALUES (?, ?, ?)', (timestamp, 'cpu', 42))
    settings = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    context = SimpleNamespace(set_latest_monitor_data=lambda data: None)
    manager = HistoryManager(settings, tmp_path, context)
    try:
        assert manager.get_data_for_metrics(['cpu'], None)['cpu'] == [(timestamp, 42)]
        assert 'cpu' in manager.get_metric_catalog()
    finally:
        manager.shutdown()
    reloaded = HistoryManager(settings, tmp_path, context)
    try:
        assert reloaded.get_session_stats('cpu')['max'] == 42
    finally:
        reloaded.shutdown()


@pytest.mark.parametrize('percent', [0, 35, 100, -1, 101, float('nan')])
def test_gpu_load_uses_selected_gpu_and_validates_range(percent):
    hardware = HardwareService(provider=FakeHardwareProvider(gpu_count=2))
    try:
        hardware.apply_hardware_selection('auto', hardware.gpus[1].id)
        sensors = hardware.catalog.sensors_by_role(MetricRole.GPU_LOAD)
        snapshot = SensorSnapshot(values={sensors[0].id: 99, sensors[1].id: percent})
        data = hardware.format_monitor_data(snapshot)
        if percent != percent or not 0 <= percent <= 100:
            assert 'gpu_load_percent' not in data
        else:
            assert data['gpu_load_percent'] == percent
    finally:
        hardware.close()


def test_gpu_widget_menu_hide_restore_layout_and_diagnostic_unknown(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.load_layout', lambda *_: {})
    monkeypatch.setattr('hanluku_system_monitor.detachable.detachable_manager.save_layout', lambda *_: True)
    main = FakeMainWindow(translator=SimpleNamespace(translate=lambda key: LANG_DE.get(key, key)))
    qtbot.addWidget(main)
    main.settings_manager = SettingsManager(tmp_path / 'settings.json', DEFAULT_SETTINGS_BASE)
    main.hw_manager = HardwareService(provider=FakeHardwareProvider())
    handler = DataHandler(SimpleNamespace(hardware_manager=main.hw_manager, settings_manager=main.settings_manager, translator=main.translator))
    del main.detachable_manager
    main.ui_manager = UIManager(main)
    main.action_handler = ActionHandler(main)
    main.detachable_manager = DetachableManager(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    monkeypatch.setattr(main.action_handler, '_show_hide_notice', lambda _: None)
    handler.metric_updated.connect(main.detachable_manager.update_widget_display)
    root = QMenu(main)
    qtbot.addWidget(root)
    TrayMenuBuilder(main)._create_visibility_menu(root)
    gpu_menu = next(a.menu() for a in root.actions()[0].menu().actions() if a.text() == 'GPU')
    action = next(a for a in gpu_menu.actions() if a.text() == 'GPU Last')
    try:
        assert not action.isChecked()
        action.trigger()
        handler.process_new_data({'gpu_load_percent': 35})
        assert main.detachable_manager.active_widgets['gpu_load'].value.text() == '35.0%'
        action.trigger()
        assert 'gpu_load' not in main.detachable_manager.active_widgets
        action.trigger()
        assert main.detachable_manager.save_layout_as('gpu-test')
        assert main.detachable_manager.layouts['gpu-test']['visibility_settings']['show_gpu_load'] is True
        for key in ('cpu_power', 'cpu_throttle'):
            main.action_handler.toggle_metric_visibility(key, True)
        handler.process_new_data({})
        assert all(main.detachable_manager.active_widgets[key].value.text() == 'Nicht verfügbar' for key in ('cpu_power', 'cpu_throttle'))
        handler.process_new_data({'cpu_throttle_event': 1})
        assert main.detachable_manager.active_widgets['cpu_throttle'].value.text() == 'Erkannt'
    finally:
        main.detachable_manager.save_timer.stop()
        for widget in main.detachable_manager.active_widgets.values():
            qtbot.addWidget(widget)
        main.hw_manager.close()


def test_monitoring_units_legend_export_gaps_ranges_and_archived_fan(history, qtbot, monkeypatch, tmp_path):
    manager, settings, context, clock = history
    manager.observe_snapshot({'cpu_freq_mhz': 2500, 'cpu_freq_max_mhz': 4900, 'ram_temp': 42,
        'fan_rpms': {'sensor-1': 800}, 'gpu_load_percent': 70})
    manager._collect_data_point()
    clock[0] += 60
    manager.observe_snapshot({'cpu_freq_mhz': 3000, 'cpu_freq_max_mhz': 4000})
    manager._collect_data_point()
    main = FakeMainWindow(translator=context.translator, history_manager=manager)
    qtbot.addWidget(main)
    main.settings_manager = settings
    window = MonitoringWindow(main)
    qtbot.addWidget(window)
    key = fan_metric_key('sensor-1')
    assert window._resolve_metric_unit('cpu_freq_max') == 'GHz'
    assert window._resolve_metric_unit('gpu_load') == '%'
    assert window._resolve_metric_unit(key) == 'RPM'
    for index in range(window.sensor_list_widget.count()):
        item = window.sensor_list_widget.item(index)
        if item.data(Qt.ItemDataRole.UserRole) in ('cpu_freq', 'cpu_freq_max'):
            item.setCheckState(Qt.CheckState.Checked)
        if item.data(Qt.ItemDataRole.UserRole) == key:
            assert item.text() == 'Front'
    assert window.graph_widget.data['cpu_freq_max'][0][1] == 4.9
    assert 'CPU Max' in window.legend_label.text()
    assert list(GraphWidget._segments(manager.get_data_for_metrics([key], None)[key])) == [[(clock[0] - 60, 800)]]
    settings.set_setting('temperature_unit', 'K')
    assert window._convert_history_value('ram_temp', 42) == pytest.approx(315.15)
    export = tmp_path / 'export.csv'
    monkeypatch.setattr('hanluku_system_monitor.ui.widgets.monitoring_window.QFileDialog.getSaveFileName', lambda *args: (str(export), 'csv'))
    monkeypatch.setattr('hanluku_system_monitor.ui.widgets.monitoring_window.QMessageBox.information', lambda *args: None)
    window._on_export_clicked()
    rows = list(csv.DictReader(export.open()))
    assert any(row['value'] == '4.9' and row['unit'] == 'GHz' and row['aggregation'] == 'interval_max' for row in rows)
    window.time_range_combo.setCurrentIndex(window.time_range_combo.findData(None))
    assert window.HISTORY_WINDOW_HOURS is None
    state = window.export_language_refresh_state()
    assert state['range_hours'] is None
    window.resize(800, 640)
    window.show()
    qtbot.wait(10)
    assert window.graph_widget.geometry().bottom() < window.legend_label.geometry().top()
    assert window.legend_label.geometry().bottom() < window.stats_label.geometry().top()
    assert window.stats_label.geometry().bottom() < window.stats_label.parentWidget().height()



def test_graph_segments_do_not_bridge_missing_or_invalid_points(qtbot):
    points = [(1, 0), (2, 1), (3, None), (4, 2), (5, float('nan')), (6, 0)]
    assert list(GraphWidget._segments(points)) == [[(1, 0), (2, 1)], [(4, 2)], [(6, 0)]]
    widget = GraphWidget()
    qtbot.addWidget(widget)
    widget.set_data({'test': points}, current_unit='GHz')
    widget.resize(600, 300)
    assert not widget.grab().isNull()
    widget.set_data({'negative': [(1, -5), (2, -4.9)]})
    lower, upper, _, _ = widget._get_data_bounds()
    assert lower < upper
    widget.set_data({'missing': [(1, None)]})
    assert not widget.grab().isNull()
