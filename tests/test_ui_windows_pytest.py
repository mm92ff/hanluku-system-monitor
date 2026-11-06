from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMainWindow, QMenu, QMessageBox, QWidget

from hanluku_system_monitor.config import default_values
from hanluku_system_monitor.config.constants import DisplayMode, SettingsKey
from hanluku_system_monitor.core.main_window import SystemMonitor
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.detachable.group_manager import GroupType
from hanluku_system_monitor.detachable.detachable_widget import DetachableWidget
from tests.helpers import (
    FakeHardwareManager,
    FakeHistoryManager,
    FakeMainWindow,
    FakeUIManager,
    MutableTranslator,
)
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.ui.widgets.custom_sensor_management_window import CustomSensorManagementWindow
from hanluku_system_monitor.ui.widgets.help_window import HelpWindow
from hanluku_system_monitor.ui.widgets.health_status_window import HealthStatusWindow
from hanluku_system_monitor.ui.widgets.monitoring_window import MonitoringWindow
from hanluku_system_monitor.ui.widgets.performance_settings_window import PerformanceSettingsWindow
from hanluku_system_monitor.ui.widgets.reorder_window import ReorderWindow
from hanluku_system_monitor.ui.widgets.sensor_diagnosis_window import SensorDiagnosisWindow
from hanluku_system_monitor.ui.widgets.widget_settings_window import WidgetSettingsWindow


def _build_stack_manager(qtbot, monkeypatch, positions, widths):
    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_manager.load_layout", lambda *_args, **_kwargs: {})
    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_manager.QTimer.singleShot", lambda _delay, func: func())

    main_window = FakeMainWindow(translator=MutableTranslator())
    qtbot.addWidget(main_window)

    manager = DetachableManager(main_window)
    main_window.detachable_manager = manager

    widgets = {}
    for metric_key, pos in positions.items():
        widget = DetachableWidget(metric_key, {"label_text": metric_key, "has_bar": False}, manager)
        widget.resize(widths[metric_key], 40)
        widget.move(*pos)
        widget.show()
        qtbot.addWidget(widget)
        widgets[metric_key] = widget

    manager.active_widgets = widgets
    manager.group_manager.create_stack_group(list(widgets))
    manager._synchronize_group_layout()
    return manager, widgets


def _find_action(menu: QMenu, text: str):
    for action in menu.actions():
        if action.text() == text:
            return action
    raise AssertionError(f"Action '{text}' not found")


def _find_submenu(menu: QMenu, text: str) -> QMenu:
    action = _find_action(menu, text)
    submenu = action.menu()
    if submenu is None:
        raise AssertionError(f"Submenu '{text}' not found")
    return submenu


def _snapshot_menu(menu: QMenu):
    snapshot = []
    for action in menu.actions():
        entry = {
            "text": action.text(),
            "checked": action.isChecked(),
            "submenu": None,
        }
        submenu = action.menu()
        if submenu is not None:
            entry["submenu"] = _snapshot_menu(submenu)
        snapshot.append(entry)
    return snapshot


def _make_hardware(name: str, hardware_type: str):
    return SimpleNamespace(
        Name=name,
        HardwareType=hardware_type,
        Sensors=[],
        SubHardware=[],
        Identifier=f"{name}-id",
        Update=lambda: None,
    )


def test_sensor_diagnosis_window_filters_hardware_per_selected_sensor(qtbot, monkeypatch):
    hardware = [
        _make_hardware("Board", "Motherboard"),
        _make_hardware("CPU", "Cpu"),
        _make_hardware("GPU", "GpuNvidia"),
    ]
    main_window = FakeMainWindow(
        translator=MutableTranslator(),
        hw_manager=FakeHardwareManager(hardware=hardware),
    )
    qtbot.addWidget(main_window)

    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.sensor_diagnosis_window.QTimer.singleShot", lambda delay, func: None)

    window = SensorDiagnosisWindow(main_window)
    qtbot.addWidget(window)

    assert window.hardware_combo.count() == 1
    assert window.hardware_combo.itemData(0) == "CPU-id"

    gpu_index = window.sensor_combo.findData("GPU_POWER")
    window.sensor_combo.setCurrentIndex(gpu_index)

    assert window.hardware_combo.count() == 1
    assert window.hardware_combo.itemData(0) == "GPU-id"


def test_sensor_diagnosis_run_all_updates_progress_and_result(qtbot, monkeypatch):
    hardware = [
        _make_hardware("CPU", "Cpu"),
        _make_hardware("GPU", "GpuNvidia"),
    ]
    resume_events = []
    main_window = FakeMainWindow(
        translator=MutableTranslator(),
        hw_manager=FakeHardwareManager(hardware=hardware),
    )
    main_window.resume_worker = lambda was_running: resume_events.append(was_running)
    qtbot.addWidget(main_window)

    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.sensor_diagnosis_window.QTimer.singleShot", lambda delay, func: None)

    window = SensorDiagnosisWindow(main_window)
    qtbot.addWidget(window)

    captured = {}

    def fake_start_diagnosis_thread(thread, result_slot):
        captured["type"] = thread.diagnosis_type
        window.diagnosis_thread = SimpleNamespace(
            cache_reset_succeeded=False,
            isRunning=lambda: False,
        )
        window.progress_bar.setVisible(True)
        window.progress_bar.setValue(0)
        window.update_progress(77)
        window.update_status("diag_status_testing_sensors", "")
        result_slot("all specific tests report")
        window._on_diagnosis_thread_finished()
        return True

    monkeypatch.setattr(window, "_start_diagnosis_thread", fake_start_diagnosis_thread)

    qtbot.mouseClick(window.run_all_tests_btn, Qt.MouseButton.LeftButton)

    assert captured["type"] == "all_specific"
    assert window.specific_test_text.toPlainText() == "all specific tests report"
    assert window.progress_bar.isHidden()
    assert resume_events == [False]


def test_monitoring_window_shows_mixed_units_note_and_preserves_selection_on_language_refresh(qtbot, monkeypatch):
    translator = MutableTranslator()
    history_manager = FakeHistoryManager(
        data={"cpu": [(1.0, 40.0)]},
        stats={"cpu": {"min": 40.0, "max": 40.0, "avg": 40.0}},
    )
    ui_manager = FakeUIManager(
        metric_widgets={
            "cpu": {"full_text": "CPU:"},
            "net": {"full_text": "Network:"},
        }
    )
    main_window = FakeMainWindow(
        translator=translator,
        ui_manager=ui_manager,
        history_manager=history_manager,
    )
    qtbot.addWidget(main_window)
    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.graph_widget.GraphWidget.paintEvent", lambda self, event: None)

    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    action_handler._show_single_instance_window("monitoring_window", MonitoringWindow)
    window = action_handler.monitoring_window
    qtbot.addWidget(window)

    selected_keys = {"cpu", "net_upload"}
    for i in range(window.sensor_list_widget.count()):
        item = window.sensor_list_widget.item(i)
        if item.data(Qt.ItemDataRole.UserRole) in selected_keys:
            item.setCheckState(Qt.CheckState.Checked)

    window._update_graph_and_stats()
    assert "win_mon_stats_mixed_units_note" in window.stats_label.text()

    translator.suffix = "_de"
    previous_window = window
    action_handler._refresh_window_for_language_change("monitoring_window", MonitoringWindow)

    refreshed_window = action_handler.monitoring_window
    qtbot.addWidget(refreshed_window)

    assert refreshed_window is not previous_window
    assert refreshed_window.windowTitle().endswith("_de")
    assert set(refreshed_window._get_selected_metrics()) == selected_keys


def test_monitoring_window_exports_selected_metric_to_csv(qtbot, monkeypatch, tmp_path):
    translator = MutableTranslator()
    history_manager = FakeHistoryManager(
        data={"cpu": [(1700000000.0, 40.0), (1700000060.0, 42.0)]},
        stats={"cpu": {"min": 40.0, "max": 42.0, "avg": 41.0}},
    )
    ui_manager = FakeUIManager(metric_widgets={"cpu": {"full_text": "CPU:"}})
    main_window = FakeMainWindow(
        translator=translator,
        ui_manager=ui_manager,
        history_manager=history_manager,
    )
    qtbot.addWidget(main_window)
    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.graph_widget.GraphWidget.paintEvent", lambda self, event: None)

    window = MonitoringWindow(main_window)
    qtbot.addWidget(window)

    for i in range(window.sensor_list_widget.count()):
        item = window.sensor_list_widget.item(i)
        if item.data(Qt.ItemDataRole.UserRole) == "cpu":
            item.setCheckState(Qt.CheckState.Checked)
            break

    export_path = tmp_path / "history_export.csv"
    info_messages = []
    monkeypatch.setattr(
        "hanluku_system_monitor.ui.widgets.monitoring_window.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(export_path), "csv"),
    )
    monkeypatch.setattr(
        "hanluku_system_monitor.ui.widgets.monitoring_window.QMessageBox.information",
        lambda *args, **kwargs: info_messages.append((args, kwargs)),
    )

    window._on_export_clicked()

    content = export_path.read_text(encoding="utf-8")
    assert "timestamp,sensor_name,value" in content
    assert "CPU" in content
    assert "40.0" in content
    assert info_messages


def test_no_tray_fallback_window_buttons_trigger_actions(qtbot):
    events = []

    class NoTrayHarness(QMainWindow):
        def __init__(self):
            super().__init__()
            self.translator = MutableTranslator()
            self.no_tray_fallback_active = False
            self._is_shutting_down = False
            self._no_tray_info_label = None
            self._no_tray_toggle_button = None
            self._no_tray_help_button = None
            self._no_tray_exit_button = None
            self.action_handler = SimpleNamespace(
                toggle_all_widgets=lambda: events.append("toggle"),
                show_help_window=lambda: events.append("help"),
            )

        def quit_app(self, is_restarting: bool = False):
            events.append("quit")

    harness = NoTrayHarness()
    harness._refresh_no_tray_fallback_texts = lambda: SystemMonitor._refresh_no_tray_fallback_texts(harness)
    qtbot.addWidget(harness)

    SystemMonitor._setup_no_tray_fallback_window(harness)

    qtbot.mouseClick(harness._no_tray_toggle_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(harness._no_tray_help_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(harness._no_tray_exit_button, Qt.MouseButton.LeftButton)

    assert harness.no_tray_fallback_active is True
    assert events == ["toggle", "help", "quit"]


def test_custom_sensor_management_window_add_opens_sensor_explorer(qtbot):
    tab_events = []

    class _ExplorerWindow:
        def __init__(self):
            self.tab_widget = SimpleNamespace(
                setCurrentIndex=lambda index: tab_events.append(("tab", index))
            )

        def show(self):
            tab_events.append("show")

        def activateWindow(self):
            tab_events.append("activate")

        def raise_(self):
            tab_events.append("raise")

    explorer_window = _ExplorerWindow()
    main_window = FakeMainWindow(
        action_handler=SimpleNamespace(
            sensor_diagnosis_window=explorer_window,
            show_sensor_diagnosis=lambda: tab_events.append("new-window"),
        )
    )
    qtbot.addWidget(main_window)

    window = CustomSensorManagementWindow(main_window)
    qtbot.addWidget(window)

    window._add_custom_sensor()

    assert main_window.settings_manager.get_setting(SettingsKey.CUSTOM_SENSORS.value, {}) == {}
    assert tab_events == ["show", "activate", "raise", ("tab", 2)]


def test_custom_sensor_management_window_edit_delete(qtbot, monkeypatch):
    refresh_events = []
    main_window = FakeMainWindow(
        settings_overrides={
            SettingsKey.CUSTOM_SENSORS.value: {
                "sensor-1": {
                    "display_name": "CPU Package",
                    "identifier": "/cpu/package",
                    "unit": "C",
                    "sensor_type": "Temperature",
                    "hardware_name": "CPU",
                    "sensor_name": "Package",
                    "enabled": True,
                    "color": "#FFFFFF",
                }
            }
        },
        action_handler=SimpleNamespace(
            refresh_custom_sensors=lambda: refresh_events.append("refresh"),
            sensor_diagnosis_window=None,
            show_sensor_diagnosis=lambda: None,
        )
    )
    qtbot.addWidget(main_window)

    dialog_payloads = iter(
        [
            {
                "display_name": "CPU Package Avg",
                "identifier": "/cpu/package/avg",
                "unit": "C",
                "sensor_data": {
                    "sensor_type": "Temperature",
                    "hardware_name": "CPU",
                    "sensor_name": "Package Avg",
                },
            },
        ]
    )

    class FakeDialog:
        def __init__(self, parent, sensor_data=None):
            payload = next(dialog_payloads)
            self.sensor_data = payload["sensor_data"]
            self._display_name = payload["display_name"]
            self._identifier = payload["identifier"]
            self._unit = payload["unit"]

        def exec(self):
            return QDialog.DialogCode.Accepted

        def get_display_name(self):
            return self._display_name

        def get_identifier(self):
            return self._identifier

        def get_unit(self):
            return self._unit

    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.custom_sensor_management_window.CustomSensorDialog", FakeDialog)
    monkeypatch.setattr(
        "hanluku_system_monitor.ui.widgets.custom_sensor_management_window.QMessageBox.question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )

    window = CustomSensorManagementWindow(main_window)
    qtbot.addWidget(window)

    assert window.sensors_table.rowCount() == 1
    assert "CPU Package" in window.sensors_table.item(0, 0).text()
    assert refresh_events == []

    window.sensors_table.selectRow(0)
    window._edit_custom_sensor()
    assert window.sensors_table.item(0, 0).text() == "CPU Package Avg"
    assert refresh_events == ["refresh"]

    sensor_store = main_window.settings_manager.get_setting(SettingsKey.CUSTOM_SENSORS.value, {})
    assert len(sensor_store) == 1
    assert next(iter(sensor_store.values()))["identifier"] == "/cpu/package/avg"

    window._delete_custom_sensor()
    assert window.sensors_table.rowCount() == 0
    assert main_window.settings_manager.get_setting(SettingsKey.CUSTOM_SENSORS.value, {}) == {}
    assert refresh_events == ["refresh", "refresh"]


def test_health_status_window_toggles_details_and_shows_fetch_error(qtbot):
    report = {
        "worker_status": {"is_running": True, "consecutive_errors": 1},
        "performance_tracker": {
            "performance_stats": {"avg_update_time_ms": 12.5, "error_rate_percent": 0.5},
            "memory_stats": {"current_memory_mb": 123.0, "memory_increase_mb": 2.0},
        },
        "sensor_manager": {"temporarily_disabled_sensors": ["a"], "success_rate_percent": 98.0},
    }
    main_window = FakeMainWindow()
    main_window.worker = object()
    main_window.get_latest_health_report = lambda: report
    qtbot.addWidget(main_window)

    window = HealthStatusWindow(main_window)
    qtbot.addWidget(window)

    window.update_report()
    assert "win_health_report_header" in window.text_area.toPlainText()

    qtbot.mouseClick(window.detail_toggle_btn, Qt.MouseButton.LeftButton)
    assert window.stacked_widget.currentWidget() is window.tree_widget
    assert window.tree_widget.topLevelItemCount() > 0

    def raise_error():
        raise RuntimeError("boom")

    main_window.get_latest_health_report = raise_error
    window.update_report()

    assert window.stacked_widget.currentWidget() is window.text_area
    assert window.text_area.toPlainText() == "win_health_error_fetching"


def test_help_window_refreshes_open_window_on_language_change(qtbot):
    translator = MutableTranslator()
    main_window = FakeMainWindow(translator=translator)
    qtbot.addWidget(main_window)

    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    action_handler._show_single_instance_window("help_window", HelpWindow)
    original_window = action_handler.help_window
    qtbot.addWidget(original_window)

    assert "help_heading" in original_window.text_edit.toPlainText()

    translator.suffix = "_de"
    action_handler._refresh_window_for_language_change("help_window", HelpWindow)

    refreshed_window = action_handler.help_window
    qtbot.addWidget(refreshed_window)

    assert refreshed_window is not original_window
    assert refreshed_window.windowTitle().endswith("_de")
    assert "help_heading_de" in refreshed_window.text_edit.toPlainText()


def test_reorder_window_save_updates_order(qtbot):
    class DummyWidget:
        def __init__(self, x=10, y=10, width=100, height=20):
            self._x = x
            self._y = y
            self._width = width
            self._height = height

        def x(self):
            return self._x

        def y(self):
            return self._y

        def width(self):
            return self._width

        def height(self):
            return self._height

        def move(self, x, y):
            self._x = x
            self._y = y

    ui_manager = FakeUIManager(
        metric_widgets={
            "cpu": {"full_text": "CPU:"},
            "ram": {"full_text": "RAM:"},
            "net_upload": {"full_text": "Network Upload:"},
        }
    )
    main_window = FakeMainWindow(
        settings_overrides={SettingsKey.METRIC_ORDER.value: ["cpu", "ram", "net_upload"]},
        ui_manager=ui_manager,
    )
    qtbot.addWidget(main_window)

    rebuild_calls = []
    refresh_calls = []
    sync_calls = []
    main_window.tray_icon_manager.rebuild_menu = lambda: rebuild_calls.append(True)
    main_window.ui_manager.refresh_metric_definitions = lambda: refresh_calls.append(True)
    main_window.detachable_manager.active_widgets = {
        "cpu": DummyWidget(),
        "ram": DummyWidget(y=40),
    }
    main_window.detachable_manager.are_all_widgets_in_single_stack = lambda: True
    main_window.detachable_manager._is_vertical_arrangement = lambda widgets: True
    main_window.detachable_manager.sync_widgets_with_definitions = lambda: sync_calls.append("sync")
    main_window.detachable_manager._synchronize_group_layout = lambda: sync_calls.append("layout")
    main_window.detachable_manager.docker = SimpleNamespace(gap=5)

    window = ReorderWindow(main_window)
    qtbot.addWidget(window)

    first_item = window.list_widget.takeItem(0)
    window.list_widget.addItem(first_item)
    window.save_order_and_close()

    saved_order = main_window.settings_manager.get_setting(SettingsKey.METRIC_ORDER.value, [])
    assert saved_order[:3] == ["ram", "cpu", "net_upload"]
    assert rebuild_calls
    assert refresh_calls
    assert sync_calls


def test_reorder_window_cancel_keeps_original_order(qtbot):
    ui_manager = FakeUIManager(
        metric_widgets={
            "cpu": {"full_text": "CPU:"},
            "ram": {"full_text": "RAM:"},
        }
    )
    main_window = FakeMainWindow(
        settings_overrides={SettingsKey.METRIC_ORDER.value: ["cpu", "ram"]},
        ui_manager=ui_manager,
    )
    qtbot.addWidget(main_window)
    main_window.detachable_manager.active_widgets = {"cpu": object(), "ram": object()}

    window = ReorderWindow(main_window)
    qtbot.addWidget(window)

    first_item = window.list_widget.takeItem(0)
    window.list_widget.addItem(first_item)
    window.close_safely()

    assert main_window.settings_manager.get_setting(SettingsKey.METRIC_ORDER.value, []) == ["cpu", "ram"]


def test_performance_settings_window_reset_and_save(qtbot, monkeypatch):
    monkeypatch.setattr(PerformanceSettingsWindow, "get_current_memory_usage", lambda self: 123.0)

    main_window = FakeMainWindow(
        settings_overrides={
            SettingsKey.PERF_MEM_THRESHOLD_MB.value: 77,
            SettingsKey.PERF_SHOW_WARNINGS.value: False,
        }
    )
    main_window.worker = None
    qtbot.addWidget(main_window)

    window = PerformanceSettingsWindow(main_window)
    qtbot.addWidget(window)

    window.reset_settings()
    assert (
        window.input_widgets[SettingsKey.PERF_MEM_THRESHOLD_MB.value].value()
        == default_values.DEFAULT_SETTINGS_BASE[SettingsKey.PERF_MEM_THRESHOLD_MB.value]
    )
    assert window.show_warnings_checkbox.isChecked() is True

    window.input_widgets[SettingsKey.PERF_MEM_THRESHOLD_MB.value].setValue(88)
    window.show_warnings_checkbox.setChecked(False)
    window.save_and_close()

    saved_updates = main_window.settings_manager.update_calls[-1]
    assert saved_updates[SettingsKey.PERF_MEM_THRESHOLD_MB.value] == 88
    assert saved_updates[SettingsKey.PERF_SHOW_WARNINGS.value] is False


def test_detachable_widget_respects_lock_position_and_width_adjust_flow(qtbot):
    class _Settings:
        def __init__(self):
            self.position_fixed = False

        def get_setting(self, key, default=None):
            if key == SettingsKey.POSITION_FIXED.value:
                return self.position_fixed
            return default

    class _Manager:
        def __init__(self):
            self.main_win = SimpleNamespace(
                translator=MutableTranslator(),
                settings_manager=_Settings(),
            )
            self.group_manager = SimpleNamespace(is_in_group=lambda key: False)
            self.preview_width_calls = []
            self.set_width_calls = []

        def preview_widget_width(self, metric_key, width):
            self.preview_width_calls.append((metric_key, width))

        def set_widget_width(self, metric_key, width):
            self.set_width_calls.append((metric_key, width))

    manager = _Manager()
    widget = DetachableWidget("cpu", {"label_text": "CPU:", "has_bar": False}, manager)
    widget.resize(220, 40)
    widget.show()
    qtbot.addWidget(widget)

    drag_starts = []
    widget.drag_started.connect(lambda key, pos: drag_starts.append((key, pos)))

    qtbot.mousePress(widget, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qtbot.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert drag_starts and drag_starts[-1][0] == "cpu"

    manager.main_win.settings_manager.position_fixed = True
    qtbot.mousePress(widget, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    qtbot.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert len(drag_starts) == 1

    widget.show_width_adjust_handle()
    widget.begin_width_adjustment(QPoint(0, 0))
    widget.update_width_adjustment(QPoint(35, 0))
    widget.finish_width_adjustment(QPoint(40, 0))

    assert manager.preview_width_calls[-1] == ("cpu", 255)
    assert manager.set_width_calls[-1] == ("cpu", 260)


def test_detachable_widget_context_menu_has_widget_appearance_action(qtbot, monkeypatch):
    appearance_calls = []

    class _Settings:
        def get_setting(self, _key, default=None):
            return default

    class _Manager:
        def __init__(self):
            self.main_win = SimpleNamespace(
                translator=MutableTranslator(),
                settings_manager=_Settings(),
                action_handler=SimpleNamespace(
                    show_widget_settings_window=lambda: appearance_calls.append("opened")
                ),
            )
            self.group_manager = SimpleNamespace(
                is_in_group=lambda key: False,
                is_stack_group=lambda key: False,
            )
            self.is_horizontal_stack_group = lambda key: False

    class _FakeMenu:
        last_instance = None

        def __init__(self, *_args, **_kwargs):
            self._actions = []
            _FakeMenu.last_instance = self

        def addAction(self, action):
            self._actions.append(action)
            return action

        def addSeparator(self):
            return None

        def actions(self):
            return list(self._actions)

        def exec(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_widget.QMenu", _FakeMenu)

    manager = _Manager()
    widget = DetachableWidget("cpu", {"label_text": "CPU:", "has_bar": False}, manager)
    qtbot.addWidget(widget)

    event = SimpleNamespace(globalPos=lambda: QPoint(20, 20))
    widget.contextMenuEvent(event)

    menu = _FakeMenu.last_instance
    assert menu is not None
    appearance_action = _find_action(menu, "menu_config_widget_appearance")
    appearance_action.trigger()

    assert appearance_calls == ["opened"]


def test_detachable_widget_context_menu_has_stack_width_action_for_stack(qtbot, monkeypatch):
    stack_width_calls = []

    class _Settings:
        def get_setting(self, _key, default=None):
            return default

    class _Manager:
        def __init__(self):
            self.main_win = SimpleNamespace(
                translator=MutableTranslator(),
                settings_manager=_Settings(),
                action_handler=SimpleNamespace(
                    show_widget_settings_window=lambda: None,
                    show_set_stack_width_dialog=lambda key: stack_width_calls.append(key),
                ),
            )
            self.group_manager = SimpleNamespace(
                is_in_group=lambda key: True,
                is_stack_group=lambda key: True,
            )
            self.is_horizontal_stack_group = lambda key: True

    class _FakeMenu:
        last_instance = None

        def __init__(self, *_args, **_kwargs):
            self._actions = []
            _FakeMenu.last_instance = self

        def addAction(self, action):
            self._actions.append(action)
            return action

        def addSeparator(self):
            return None

        def actions(self):
            return list(self._actions)

        def exec(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_widget.QMenu", _FakeMenu)

    manager = _Manager()
    widget = DetachableWidget("cpu", {"label_text": "CPU:", "has_bar": False}, manager)
    qtbot.addWidget(widget)

    event = SimpleNamespace(globalPos=lambda: QPoint(20, 20))
    widget.contextMenuEvent(event)

    menu = _FakeMenu.last_instance
    assert menu is not None
    stack_action = _find_action(menu, "widget_ctx_menu_set_stack_width")
    stack_action.trigger()

    assert stack_width_calls == ["cpu"]


def test_detachable_widget_context_menu_has_stack_width_action_for_horizontal_normal_group(qtbot, monkeypatch):
    stack_width_calls = []

    class _Settings:
        def get_setting(self, _key, default=None):
            return default

    class _Manager:
        def __init__(self):
            self.main_win = SimpleNamespace(
                translator=MutableTranslator(),
                settings_manager=_Settings(),
                action_handler=SimpleNamespace(
                    show_widget_settings_window=lambda: None,
                    show_set_stack_width_dialog=lambda key: stack_width_calls.append(key),
                ),
            )
            self.group_manager = SimpleNamespace(
                is_in_group=lambda key: True,
                is_stack_group=lambda key: False,
            )
            self.is_horizontal_stack_group = lambda key: True

    class _FakeMenu:
        last_instance = None

        def __init__(self, *_args, **_kwargs):
            self._actions = []
            _FakeMenu.last_instance = self

        def addAction(self, action):
            self._actions.append(action)
            return action

        def addSeparator(self):
            return None

        def actions(self):
            return list(self._actions)

        def exec(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_widget.QMenu", _FakeMenu)

    manager = _Manager()
    widget = DetachableWidget("cpu", {"label_text": "CPU:", "has_bar": False}, manager)
    qtbot.addWidget(widget)

    event = SimpleNamespace(globalPos=lambda: QPoint(20, 20))
    widget.contextMenuEvent(event)

    menu = _FakeMenu.last_instance
    assert menu is not None
    stack_action = _find_action(menu, "widget_ctx_menu_set_stack_width")
    stack_action.trigger()

    assert stack_width_calls == ["cpu"]


def test_detachable_widget_context_menu_hides_stack_width_for_vertical_stack(qtbot, monkeypatch):
    class _Settings:
        def get_setting(self, _key, default=None):
            return default

    class _Manager:
        def __init__(self):
            self.main_win = SimpleNamespace(
                translator=MutableTranslator(),
                settings_manager=_Settings(),
                action_handler=SimpleNamespace(
                    show_widget_settings_window=lambda: None,
                    show_set_stack_width_dialog=lambda key: None,
                ),
            )
            self.group_manager = SimpleNamespace(
                is_in_group=lambda key: True,
                is_stack_group=lambda key: True,
            )
            self.is_horizontal_stack_group = lambda key: False

    class _FakeMenu:
        last_instance = None

        def __init__(self, *_args, **_kwargs):
            self._actions = []
            _FakeMenu.last_instance = self

        def addAction(self, action):
            self._actions.append(action)
            return action

        def addSeparator(self):
            return None

        def actions(self):
            return list(self._actions)

        def exec(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr("hanluku_system_monitor.detachable.detachable_widget.QMenu", _FakeMenu)

    manager = _Manager()
    widget = DetachableWidget("cpu", {"label_text": "CPU:", "has_bar": False}, manager)
    qtbot.addWidget(widget)

    event = SimpleNamespace(globalPos=lambda: QPoint(20, 20))
    widget.contextMenuEvent(event)

    menu = _FakeMenu.last_instance
    assert menu is not None
    assert all(
        action.text() != "widget_ctx_menu_set_stack_width"
        for action in menu.actions()
    )


def test_horizontal_stack_width_adjustment_stays_individual(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )

    manager.preview_widget_width("cpu", 160)
    assert widgets["cpu"].width() == 160
    assert widgets["ram"].width() == 180

    manager.set_widget_width("cpu", 150)
    assert widgets["cpu"].width() == 150
    assert widgets["ram"].width() == 180
    assert widgets["ram"].x() == widgets["cpu"].x() + widgets["cpu"].width() + manager.docker.gap


def test_set_stack_width_horizontal_applies_equal_delta(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )

    manager.set_stack_width("cpu", 230)

    assert widgets["cpu"].width() == 250
    assert widgets["ram"].width() == 210


def test_set_stack_width_vertical_applies_shared_width(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (10, 51)},
        widths={"cpu": 220, "ram": 180},
    )

    manager.set_stack_width("cpu", 210)

    assert widgets["cpu"].width() == 210
    assert widgets["ram"].width() == 210


def test_action_handler_show_set_stack_width_dialog_uses_input_and_applies(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )
    main_window = manager.main_win
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    monkeypatch.setattr(
        action_handler,
        "_show_stack_width_slider_dialog",
        lambda *args, **kwargs: 230,
    )

    action_handler.show_set_stack_width_dialog("cpu")

    assert widgets["cpu"].width() == 250
    assert widgets["ram"].width() == 210


def test_action_handler_show_set_stack_width_dialog_supports_horizontal_normal_group(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )
    group_id = manager.group_manager.get_group_id("cpu")
    assert group_id is not None
    manager.group_manager.convert_group_type(group_id, GroupType.NORMAL)
    manager._synchronize_group_layout()

    main_window = manager.main_win
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    monkeypatch.setattr(
        action_handler,
        "_show_stack_width_slider_dialog",
        lambda *args, **kwargs: 230,
    )

    action_handler.show_set_stack_width_dialog("cpu")

    assert widgets["cpu"].width() == 250
    assert widgets["ram"].width() == 210


def test_action_handler_show_set_stack_width_dialog_preview_and_cancel_restore(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )
    main_window = manager.main_win
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    monkeypatch.setattr(
        action_handler,
        "_show_stack_width_slider_dialog",
        lambda *args, **kwargs: (
            kwargs["on_value_changed"](230),
            kwargs["on_cancel"](),
            None,
        )[-1],
    )

    action_handler.show_set_stack_width_dialog("cpu")

    assert widgets["cpu"].width() == 220
    assert widgets["ram"].width() == 180


def test_action_handler_show_set_stack_width_dialog_ignores_vertical_stack(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (10, 51)},
        widths={"cpu": 220, "ram": 180},
    )
    main_window = manager.main_win
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    width_before_cpu = widgets["cpu"].width()
    width_before_ram = widgets["ram"].width()

    calls = []
    monkeypatch.setattr(
        action_handler,
        "_show_stack_width_slider_dialog",
        lambda *args, **kwargs: calls.append((args, kwargs)) or 230,
    )

    action_handler.show_set_stack_width_dialog("cpu")

    assert calls == []
    assert widgets["cpu"].width() == width_before_cpu
    assert widgets["ram"].width() == width_before_ram


def test_widget_settings_window_horizontal_stack_width_slider_applies_equal_delta(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )
    main_window = manager.main_win

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    assert window.widget_width_slider.value() == 200
    window.widget_width_slider.setValue(230)

    assert widgets["cpu"].width() == 250
    assert widgets["ram"].width() == 210


def test_widget_settings_window_width_slider_respects_content_minimum(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (231, 10)},
        widths={"cpu": 220, "ram": 180},
    )
    widgets["cpu"].update_label("GPU Temperature Sensor Core:")
    widgets["cpu"].update_data("999.9 / 999.9 GB")
    widgets["ram"].update_label("RAM:")
    widgets["ram"].update_data("1.0 GB")
    main_window = manager.main_win

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)
    window.widget_width_slider.setValue(window.widget_width_slider.minimum())

    assert widgets["cpu"].width() >= widgets["cpu"].get_content_minimum_width()
    assert widgets["ram"].width() >= widgets["ram"].get_content_minimum_width()


def test_net_content_minimum_width_respects_hidden_values_mode(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"net": (10, 10)},
        widths={"net": 260},
    )
    widget = widgets["net"]
    settings = manager.main_win.settings_manager

    widget.update_label("Network:")
    settings.set_setting(SettingsKey.NETWORK_DISPLAY_MODE.value, DisplayMode.BOTH.value)
    widget.update_data("\u25B20.0 \u25BC0.0 MBit/s")
    min_both = widget.get_content_minimum_width()

    settings.set_setting(SettingsKey.NETWORK_DISPLAY_MODE.value, DisplayMode.DOWN.value)
    widget.update_data("\u25BC0.0 MBit/s")
    min_down = widget.get_content_minimum_width()

    assert min_down < min_both

    manager.set_widget_width("net", min_both - 30)
    assert widget.width() < min_both
    assert widget.width() >= min_down


def test_disk_io_content_minimum_width_respects_hidden_values_mode(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"disk_io": (10, 10)},
        widths={"disk_io": 280},
    )
    widget = widgets["disk_io"]
    settings = manager.main_win.settings_manager

    widget.update_label("Disk I/O:")
    settings.set_setting(SettingsKey.DISK_IO_DISPLAY_MODE.value, DisplayMode.BOTH.value)
    widget.update_data("R:0.0 W:0.0 MB/s")
    min_both = widget.get_content_minimum_width()

    settings.set_setting(SettingsKey.DISK_IO_DISPLAY_MODE.value, DisplayMode.READ.value)
    widget.update_data("R:0.0 MB/s")
    min_read = widget.get_content_minimum_width()

    assert min_read < min_both

    manager.set_widget_width("disk_io", min_both - 30)
    assert widget.width() < min_both
    assert widget.width() >= min_read


def test_vertical_stack_width_adjustment_stays_synchronized(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10), "ram": (10, 51)},
        widths={"cpu": 220, "ram": 180},
    )

    manager.preview_widget_width("cpu", 170)
    assert widgets["cpu"].width() == 170
    assert widgets["ram"].width() == 170

    manager.set_widget_width("cpu", 160)
    assert widgets["cpu"].width() == 160
    assert widgets["ram"].width() == 160
    assert widgets["ram"].x() == widgets["cpu"].x()


def test_widget_width_clamped_to_content_minimum(qtbot, monkeypatch):
    manager, widgets = _build_stack_manager(
        qtbot,
        monkeypatch,
        positions={"cpu": (10, 10)},
        widths={"cpu": 220},
    )
    widget = widgets["cpu"]
    widget.update_label("GPU Temperature Sensor Core:")
    widget.update_data("999.9 / 999.9 GB")

    required_width = widget.get_content_minimum_width()
    manager.set_widget_width("cpu", 10)

    assert widget.width() >= required_width


def test_layout_dialog_flows_save_and_manage_delete(qtbot, monkeypatch):
    layout_events = []
    main_window = FakeMainWindow()
    main_window.detachable_manager = SimpleNamespace(
        _synchronize_group_layout=lambda: layout_events.append("sync"),
        save_layout_as=lambda name, allow_reserved=False: layout_events.append(("save", name)) or True,
        get_available_layout_names=lambda: ["layout-a"],
        delete_layout=lambda name: layout_events.append(("delete", name)) or True,
    )
    main_window.tray_icon_manager.rebuild_menu = lambda: layout_events.append("rebuild")
    qtbot.addWidget(main_window)

    action_handler = ActionHandler(main_window)
    def accept_save_dialog():
        dialog = action_handler._active_layout_dialog
        dialog.setTextValue("layout-a")
        dialog.accept()
    QTimer.singleShot(0, accept_save_dialog)
    action_handler.prompt_and_save_layout()
    qtbot.waitUntil(lambda: layout_events.count("rebuild") == 1)

    monkeypatch.setattr(
        action_handler, "_select_layout_to_delete",
        lambda *args, **kwargs: ("layout-a", True),
    )
    monkeypatch.setattr(
        action_handler, "_layout_message",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    action_handler.manage_layouts()

    qtbot.waitUntil(lambda: layout_events.count("rebuild") == 2)
    assert layout_events == ["sync", ("save", "layout-a"), "rebuild", ("delete", "layout-a"), "rebuild"]


@pytest.mark.parametrize("available", [QRect(0, 1080, 1920, 1040), QRect(-1920, 0, 1920, 1080)])
@pytest.mark.parametrize("has_layouts", [True, False])
def test_manage_layouts_opens_real_dialogs_on_primary_monitor(qtbot, monkeypatch, available, has_layouts):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)
    deleted = []
    main_window.detachable_manager = SimpleNamespace(
        get_available_layout_names=lambda: ["_last_session", "test"] if has_layouts else ["_last_session"],
        delete_layout=lambda name: deleted.append(name) or True,
    )
    handler = ActionHandler(main_window)
    main_window.action_handler = handler
    screen = SimpleNamespace(availableGeometry=lambda: available)
    other_screen = SimpleNamespace(availableGeometry=lambda: QRect(1920, 0, 1920, 1080))
    monkeypatch.setattr(QApplication, "primaryScreen", lambda: screen)
    monkeypatch.setattr(QApplication, "screenAt", lambda _position: other_screen)
    menu = QMenu()
    qtbot.addWidget(menu)
    TrayMenuBuilder(main_window)._create_window_menu(menu)
    layouts = next(action.menu() for action in menu.actions() if action.text() == "menu_layouts")
    manage = next(action for action in layouts.actions() if action.text() == "menu_layout_manage")
    observed = []

    def inspect_dialog():
        dialog = handler._active_layout_dialog
        observed.append((
            dialog.isVisible(),
            QRect(dialog.frameGeometry()),
            bool(dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint),
        ))
        handler.manage_layouts()
        assert handler._active_layout_dialog is dialog
        if isinstance(dialog, QInputDialog):
            assert dialog.textValue() == "test"
            dialog.accept()
            QTimer.singleShot(0, inspect_dialog)
        else:
            button = QMessageBox.StandardButton.No if has_layouts else QMessageBox.StandardButton.Ok
            dialog.button(button).click()

    # An assertion failure must not leave a modal dialog blocking the test run.
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: handler._active_layout_dialog.reject() if handler._active_layout_dialog else None)
    watchdog.start(3000)
    QTimer.singleShot(0, inspect_dialog)
    manage.trigger()
    watchdog.stop()

    assert len(observed) == (2 if has_layouts else 1)
    for visible, geometry, on_top in observed:
        assert visible and on_top
        assert available.contains(geometry)
        assert (geometry.center() - available.center()).manhattanLength() <= 2
    assert handler._active_layout_dialog is None
    assert not main_window.isVisible()
    assert deleted == []


def test_sensor_explorer_add_as_custom_sensor_updates_management_window(qtbot, monkeypatch):
    sensor = SimpleNamespace(
        Name="Package",
        SensorType="Temperature",
        Value=42.5,
        Identifier="/cpu/package",
    )
    hardware = _make_hardware("CPU", "Cpu")
    hardware.Sensors = [sensor]

    main_window = FakeMainWindow(
        hw_manager=FakeHardwareManager(hardware=[hardware]),
    )
    qtbot.addWidget(main_window)
    main_window.ui_manager.refresh_metric_definitions = lambda: None
    main_window.tray_icon_manager.rebuild_menu = lambda: None
    main_window.detachable_manager.active_widgets = {}
    main_window.detachable_manager.detach_metric = lambda metric_key: None

    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    class FakeDialog:
        def __init__(self, parent, sensor_data=None):
            self.sensor_data = sensor_data or {}

        def exec(self):
            return QDialog.DialogCode.Accepted

        def get_display_name(self):
            return "CPU Package Temp"

        def get_unit(self):
            return "C"

    info_messages = []
    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.sensor_diagnosis_window.CustomSensorDialog", FakeDialog)
    monkeypatch.setattr(
        "hanluku_system_monitor.ui.widgets.sensor_diagnosis_window.QMessageBox.information",
        lambda *args, **kwargs: info_messages.append((args, kwargs)),
    )
    monkeypatch.setattr("hanluku_system_monitor.ui.widgets.sensor_diagnosis_window.QTimer.singleShot", lambda delay, func: None)

    management_window = CustomSensorManagementWindow(main_window)
    action_handler.custom_sensor_management_window = management_window
    qtbot.addWidget(management_window)
    management_window.show()

    diagnosis_window = SensorDiagnosisWindow(main_window)
    qtbot.addWidget(diagnosis_window)
    diagnosis_window._add_as_custom_sensor(
        {
            "sensor_id": "/cpu/package",
            "identifier": "/cpu/package",
            "device_id": "CPU-id",
            "provider": "fake",
            "unit": "C",
            "hardware_name": "CPU",
            "sensor_name": "Package",
            "display_name": "Package",
            "sensor_type": "Temperature",
        }
    )

    assert info_messages
    assert management_window.sensors_table.rowCount() == 1
    assert management_window.sensors_table.item(0, 0).text() == "CPU Package Temp"


def test_language_refresh_recreates_multiple_open_windows(qtbot):
    translator = MutableTranslator()
    report = {
        "worker_status": {"is_running": True, "consecutive_errors": 0},
        "sensor_manager": {"temporarily_disabled_sensors": [], "success_rate_percent": 100.0},
    }
    main_window = FakeMainWindow(translator=translator)
    main_window.worker = object()
    main_window.get_latest_health_report = lambda: report
    qtbot.addWidget(main_window)

    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    action_handler._show_single_instance_window("help_window", HelpWindow)
    action_handler._show_single_instance_window("health_status_window", HealthStatusWindow)
    help_before = action_handler.help_window
    health_before = action_handler.health_status_window
    qtbot.addWidget(help_before)
    qtbot.addWidget(health_before)
    health_before.update_report()

    translator.suffix = "_de"
    action_handler.refresh_open_windows_for_language_change()

    help_after = action_handler.help_window
    health_after = action_handler.health_status_window
    qtbot.addWidget(help_after)
    qtbot.addWidget(health_after)

    assert help_after is not help_before
    assert health_after is not health_before
    assert help_after.windowTitle().endswith("_de")
    assert health_after.windowTitle().endswith("_de")
    assert "help_heading_de" in help_after.text_edit.toPlainText()


def test_tray_menu_builder_reflects_checked_states_and_includes_custom_metrics(qtbot):
    class Translator(MutableTranslator):
        def get_available_languages(self):
            return ["german", "english"]

    hw_manager = SimpleNamespace(
            cpus=[SimpleNamespace(id="cpu-1", name="CPU 1")],
            gpus=[SimpleNamespace(id="gpu-1", name="GPU 1")],
        gpu_supported=True,
        get_available_network_interfaces=lambda: ["Ethernet"],
        get_available_disk_partitions=lambda: ["C:"],
        get_available_disks=lambda: ["Disk0"],
    )
    ui_manager = FakeUIManager(
        metric_widgets={
            "cpu": {"full_text": "CPU:"},
            "ram": {"full_text": "RAM:"},
            "custom_sensor1": {"full_text": "Custom Sensor:"},
        }
    )
    settings = {
        SettingsKey.ALWAYS_ON_TOP.value: False,
        SettingsKey.POSITION_FIXED.value: True,
        SettingsKey.METRIC_ORDER.value: ["cpu", "custom_sensor1", "ram"],
        "show_cpu": True,
        "show_ram": False,
        f"show_custom_sensor1": True,
        SettingsKey.SELECTED_CPU_IDENTIFIER.value: "auto",
        SettingsKey.SELECTED_GPU_IDENTIFIER.value: "gpu-1",
        SettingsKey.SELECTED_NETWORK_INTERFACE.value: "Ethernet",
        SettingsKey.SELECTED_DISK_PARTITION.value: "C:",
        SettingsKey.SELECTED_DISK_IO_DEVICE.value: "Disk0",
    }
    main_window = FakeMainWindow(
        settings_overrides=settings,
        translator=Translator(),
        ui_manager=ui_manager,
        hw_manager=hw_manager,
    )
    main_window.detachable_manager.get_available_layout_names = lambda: []
    main_window.quit_app = lambda: None
    main_window.context = SimpleNamespace(translator=main_window.translator)
    qtbot.addWidget(main_window)

    main_window.detachable_manager.active_widgets = {
        "cpu": SimpleNamespace(isVisible=lambda: True),
        "custom_sensor1": SimpleNamespace(isVisible=lambda: True),
    }
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler
    autostart_changes = []
    action_handler.autostart_manager = SimpleNamespace(
        is_supported=True,
        is_enabled=lambda: False,
        set_enabled=lambda enabled: autostart_changes.append(enabled) or enabled,
    )
    builder = TrayMenuBuilder(main_window)
    menu = builder.build()
    qtbot.addWidget(menu)

    always_on_top_action = _find_action(menu, "menu_always_on_top")
    lock_action = _find_action(menu, "menu_position_fixed")
    config_menu_action = _find_action(menu, "menu_config")
    config_menu = config_menu_action.menu()
    assert config_menu is not None
    autostart_action = _find_action(config_menu, "menu_config_autostart")
    snapshot = _snapshot_menu(menu)

    def find_snapshot_entry(entries, text):
        for entry in entries:
            if entry["text"] == text:
                return entry
        raise AssertionError(f"Snapshot entry '{text}' not found")

    assert always_on_top_action.isChecked() is False
    assert lock_action.isChecked() is True

    display_snapshot = find_snapshot_entry(snapshot, "menu_show_widgets")["submenu"]
    cpu_entry = find_snapshot_entry(display_snapshot, "win_color_category_cpu")["submenu"][0]
    ram_entry = find_snapshot_entry(display_snapshot, "win_color_category_ram")["submenu"][0]
    custom_entry = find_snapshot_entry(display_snapshot, "menu_custom_sensors")["submenu"][0]
    assert cpu_entry["text"] == "CPU" and cpu_entry["checked"] is True
    assert ram_entry["text"] == "RAM" and ram_entry["checked"] is False
    assert custom_entry["text"] == "Custom Sensor" and custom_entry["checked"] is True

    config_snapshot = find_snapshot_entry(snapshot, "menu_config")["submenu"]
    autostart_entry = find_snapshot_entry(
        config_snapshot, "menu_config_autostart"
    )
    assert autostart_entry["checked"] is False
    autostart_action.setChecked(True)
    assert autostart_changes == [True]

    display_settings_snapshot = find_snapshot_entry(
        config_snapshot, "menu_config_display"
    )["submenu"]
    assert all(entry["text"] != "menu_config_font" for entry in display_settings_snapshot)

    hardware_snapshot = find_snapshot_entry(snapshot, "menu_hardware_select")["submenu"]
    cpu_snapshot = find_snapshot_entry(hardware_snapshot, "win_color_category_cpu")["submenu"]
    cpu_auto_entry = find_snapshot_entry(cpu_snapshot, "shared_auto")
    assert cpu_auto_entry["checked"] is True


def test_action_handler_reports_autostart_failure_and_rebuilds_menu(
    qtbot, monkeypatch
):
    main_window = FakeMainWindow(translator=MutableTranslator())
    rebuild_calls = []
    main_window.tray_icon_manager = SimpleNamespace(
        rebuild_menu=lambda: rebuild_calls.append(True)
    )
    qtbot.addWidget(main_window)
    action_handler = ActionHandler(main_window)
    main_window.action_handler = action_handler

    def fail_to_enable(_enabled):
        from hanluku_system_monitor.utils.autostart import AutostartError

        raise AutostartError("permission denied")

    action_handler.autostart_manager = SimpleNamespace(
        set_enabled=fail_to_enable
    )
    dialog_calls = []
    monkeypatch.setattr(
        QMessageBox,
        "critical",
        lambda parent, title, text: dialog_calls.append((parent, title, text)),
    )
    monkeypatch.setattr(
        "hanluku_system_monitor.tray.action_handler.QTimer.singleShot",
        lambda _delay, callback: callback(),
    )

    action_handler.set_autostart_enabled(True)

    assert dialog_calls == [
        (
            main_window,
            "autostart_error_title",
            "autostart_error_text",
        )
    ]
    assert rebuild_calls == [True]



@pytest.mark.parametrize("available", [QRect(0, 1080, 1920, 1040), QRect(-1920, 0, 1920, 1080)])
def test_new_layout_dialog_is_above_widgets_on_primary_monitor(qtbot, monkeypatch, available):
    main = FakeMainWindow()
    qtbot.addWidget(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    saved = []
    main.detachable_manager = SimpleNamespace(
        _synchronize_group_layout=lambda: None,
        save_layout_as=lambda name: saved.append(name) or True,
    )
    handler = ActionHandler(main)
    monkeypatch.setattr(QApplication, 'primaryScreen', lambda: SimpleNamespace(availableGeometry=lambda: available))
    observed = []
    def inspect_and_save():
        dialog = handler._active_layout_dialog
        observed.append((dialog.isVisible(), QRect(dialog.frameGeometry()), bool(dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)))
        dialog.setTextValue('windows-vm-test')
        dialog.accept()
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: handler._active_layout_dialog.reject() if handler._active_layout_dialog else None)
    watchdog.start(3000)
    QTimer.singleShot(0, inspect_and_save)
    handler.prompt_and_save_layout()
    watchdog.stop()
    assert saved == ['windows-vm-test']
    visible, geometry, on_top = observed[0]
    assert visible and on_top
    assert available.contains(geometry)
    assert (geometry.center() - available.center()).manhattanLength() <= 2
    assert handler._active_layout_dialog is None
