import logging
import sys
import sqlite3
import tempfile
import threading
import time
import unittest
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMessageBox

from hanluku_system_monitor.config import config as config_module
from hanluku_system_monitor.config.constants import SettingsKey, DisplayMode, ValueFormat
from hanluku_system_monitor.core.app_context import AppContext, StartupAction
from hanluku_system_monitor.core.background_widget import BackgroundWidget
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.core.hardware_manager import HardwareManager, HardwareSelectionState
from hanluku_system_monitor.core.main_window import SystemMonitor
from hanluku_system_monitor.hardware.models import CapabilitySet, DeviceKind, MetricRole
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.detachable.detachable_widget import DetachableWidget
from hanluku_system_monitor.tray.tray_icon_manager import TrayIconManager
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from hanluku_system_monitor.core.sensor_mapping import (
    diagnose_sensor_matching,
    get_available_sensors_for_hardware,
    is_hardware_compatible,
)
from hanluku_system_monitor.monitoring.history_manager import HistoryManager
from hanluku_system_monitor.monitoring.hardware_monitor import HardwareMonitorWorker
from hanluku_system_monitor.monitoring.performance_tracker import PerformanceTracker
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.ui.widgets.alarm_settings_window import AlarmSettingsWindow
from hanluku_system_monitor.ui.widgets.color_management_window import ColorManagementWindow
from hanluku_system_monitor.ui.widgets.custom_sensor_management_window import CustomSensorManagementWindow
from hanluku_system_monitor.ui.widgets.health_status_window import HealthStatusWindow
from hanluku_system_monitor.ui.widgets.reorder_window import ReorderWindow
from hanluku_system_monitor.ui.widgets.sensor_diagnosis_window import (
    DiagnosisWorkerThread,
    SPECIFIC_SENSOR_OPTIONS,
    SensorDiagnosisWindow,
)
from hanluku_system_monitor.utils.settings_manager import SettingsManager


class ActionHandlerRegressionTests(unittest.TestCase):
    def test_refresh_hardware_configuration_pauses_and_resumes_worker(self):
        calls = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            run_with_paused_worker=lambda operation, should_pause=True: (
                calls.append(("run", should_pause)) or operation()
            ),
            hw_manager=SimpleNamespace(
                redetect_hardware=lambda reset_cache=False: (
                    calls.append(("refresh", reset_cache)) or
                    SimpleNamespace(success=True, message="ok")
                )
            ),
        )
        handler.sync_after_hardware_change = lambda: calls.append("sync")

        result = ActionHandler.refresh_hardware_configuration(handler)

        self.assertTrue(result)
        self.assertEqual(calls, [("run", True), ("refresh", False), "sync"])

    def test_select_hardware_pauses_worker_for_gpu_selection(self):
        calls = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            run_with_paused_worker=lambda operation, should_pause=True: (
                calls.append(("run", should_pause)) or operation()
            ),
            hw_manager=SimpleNamespace(
                update_selected_gpu_sensors=lambda value: f"{value}-resolved",
                update_selected_cpu_sensors=lambda value: value,
            ),
        )
        handler.settings_manager = SimpleNamespace(
            set_setting=lambda key, value: calls.append(("set", key, value))
        )

        ActionHandler.select_hardware(
            handler,
            "selected_gpu_identifier",
            "gpu0",
            is_gpu=True,
            is_cpu=False,
        )

        self.assertEqual(
            calls,
            [("run", True), ("set", "selected_gpu_identifier", "gpu0-resolved")],
        )

    def test_select_hardware_pauses_worker_for_network_selection(self):
        calls = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            run_with_paused_worker=lambda operation, should_pause=True: (
                calls.append(("run", should_pause)) or operation()
            ),
            hw_manager=SimpleNamespace(
                update_selected_gpu_sensors=lambda value: value,
                update_selected_cpu_sensors=lambda value: value,
            ),
        )
        handler.settings_manager = SimpleNamespace(
            set_setting=lambda key, value: calls.append(("set", key, value))
        )

        ActionHandler.select_hardware(
            handler,
            SettingsKey.SELECTED_NETWORK_INTERFACE.value,
            "Ethernet",
            is_gpu=False,
            is_cpu=False,
        )

        self.assertEqual(
            calls,
            [("run", True), ("set", SettingsKey.SELECTED_NETWORK_INTERFACE.value, "Ethernet")],
        )

    def test_show_update_interval_dialog_updates_setting_without_direct_restart(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            restart_worker_thread=lambda: events.append("restart"),
        )
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: 2000,
            set_setting=lambda key, value: events.append(("set", key, value)),
        )

        with patch("hanluku_system_monitor.tray.action_handler.QInputDialog.getInt", return_value=(2500, True)), \
             patch("hanluku_system_monitor.tray.action_handler.QTimer.singleShot") as mock_single_shot:
            ActionHandler.show_update_interval_dialog(handler)

        mock_single_shot.assert_not_called()
        self.assertEqual(
            events,
            [("set", SettingsKey.UPDATE_INTERVAL_MS.value, 2500)],
        )

    def test_prompt_and_save_layout_shows_error_when_persisting_fails(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            detachable_manager=SimpleNamespace(
                _synchronize_group_layout=lambda: events.append("sync"),
                save_layout_as=lambda name: False,
            ),
            tray_icon_manager=SimpleNamespace(rebuild_menu=lambda: events.append("menu")),
        )
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)

        with patch("hanluku_system_monitor.tray.action_handler.QInputDialog") as mock_input, \
             patch.object(handler, "_exec_layout_dialog", return_value=1), \
             patch.object(handler, "_layout_message") as mock_critical:
            mock_input.return_value.textValue.return_value = " Test "
            ActionHandler.prompt_and_save_layout(handler)

        self.assertEqual(events, ["sync"])
        mock_critical.assert_called_once()

    def test_manage_layouts_shows_error_when_delete_fails(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            detachable_manager=SimpleNamespace(
                get_available_layout_names=lambda: ["layout-a"],
                delete_layout=lambda name: False,
            ),
            tray_icon_manager=SimpleNamespace(rebuild_menu=lambda: events.append("menu")),
        )
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)

        with patch.object(handler, "_select_layout_to_delete", return_value=("layout-a", True)), \
             patch.object(handler, "_layout_message", return_value=QMessageBox.StandardButton.Yes) as mock_message:
            ActionHandler.manage_layouts(handler)

        self.assertEqual(events, [])
        self.assertEqual(mock_message.call_count, 2)
        self.assertEqual(mock_message.call_args.args[0], QMessageBox.Icon.Critical)

    def test_export_settings_shows_error_dialog_on_export_failure(self):
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace()
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(export_settings=lambda path: False)

        with patch("hanluku_system_monitor.tray.action_handler.QFileDialog.getSaveFileName", return_value=("settings.json", "")), \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.information") as mock_info, \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.critical") as mock_critical:
            ActionHandler.export_settings(handler)

        mock_info.assert_not_called()
        mock_critical.assert_called_once()

    def test_import_settings_restarts_immediately_after_success(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(restart_app=lambda: events.append("restart"))
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(import_settings=lambda path: True)

        with patch(
            "hanluku_system_monitor.tray.action_handler.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ), \
             patch("hanluku_system_monitor.tray.action_handler.QFileDialog.getOpenFileName", return_value=("settings.json", "")), \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.information") as mock_info, \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.critical") as mock_critical:
            ActionHandler.import_settings(handler)

        mock_info.assert_called_once()
        mock_critical.assert_not_called()
        self.assertEqual(events, ["restart"])

    def test_reset_settings_to_default_shows_error_and_does_not_restart_on_failure(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(restart_app=lambda: events.append("restart"))
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(reset_to_defaults=lambda: False)

        with patch(
            "hanluku_system_monitor.tray.action_handler.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ), \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.information") as mock_info, \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.critical") as mock_critical:
            ActionHandler.reset_settings_to_default(handler)

        mock_info.assert_not_called()
        mock_critical.assert_called_once()
        self.assertEqual(events, [])

    def test_reset_all_settings_stops_on_reset_failure(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(reset_to_defaults=lambda: False)
        handler.main_win = SimpleNamespace(
            detachable_manager=SimpleNamespace(_deactivate_view=lambda: events.append("deactivate")),
        )

        with patch(
            "hanluku_system_monitor.tray.action_handler.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ), \
             patch("hanluku_system_monitor.tray.action_handler.QMessageBox.critical") as mock_critical, \
             patch("hanluku_system_monitor.tray.action_handler.QTimer.singleShot") as mock_single_shot:
            ActionHandler.reset_all_settings(handler)

        self.assertEqual(events, [])
        mock_critical.assert_called_once()
        mock_single_shot.assert_not_called()

    def test_reset_all_settings_clears_saved_layouts_and_schedules_ui_refresh(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(
            reset_to_defaults=lambda: True,
            get_setting=lambda key, default=None: "german",
        )
        handler.main_win = SimpleNamespace(
            context=SimpleNamespace(
                translator=SimpleNamespace(set_language=lambda value: events.append(("language", value))),
                data_handler=SimpleNamespace(refresh_custom_sensors=lambda: None),
            ),
            detachable_manager=SimpleNamespace(
                _deactivate_view=lambda: events.append("deactivate"),
                layouts={"layout1": {"widgets": {}}},
                active_layout_name="layout1",
            ),
            ui_manager=SimpleNamespace(update_dynamic_metric_order=lambda: events.append("metrics")),
            hw_manager=SimpleNamespace(
                update_selected_cpu_sensors=lambda value: events.append(("cpu", value)),
                update_selected_gpu_sensors=lambda value: events.append(("gpu", value)),
            ),
            last_data={},
        )

        with patch(
            "hanluku_system_monitor.tray.action_handler.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ), \
             patch("hanluku_system_monitor.tray.action_handler.save_layout") as mock_save_layout, \
             patch("hanluku_system_monitor.tray.action_handler.QTimer.singleShot") as mock_single_shot:
            ActionHandler.reset_all_settings(handler)

        self.assertEqual(
            events,
            [("language", "german"), "deactivate", "metrics", ("cpu", "auto"), ("gpu", "auto")],
        )
        self.assertEqual(handler.main_win.detachable_manager.layouts, {})
        self.assertIsNone(handler.main_win.detachable_manager.active_layout_name)
        mock_save_layout.assert_called_once_with({}, config_module.CONFIG_DIR)
        mock_single_shot.assert_called_once_with(0, handler._execute_post_reset_ui_setup)

    def test_set_logging_level_updates_setting_without_direct_reconfigure(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.settings_manager = SimpleNamespace(
            set_setting=lambda key, value: events.append(("set", key, value))
        )
        handler.main_win = SimpleNamespace(
            tray_icon_manager=SimpleNamespace(rebuild_menu=lambda: events.append("menu"))
        )

        ActionHandler.set_logging_level(handler, SettingsKey.LOG_LEVEL.value, "DEBUG")

        self.assertEqual(
            events,
            [("set", SettingsKey.LOG_LEVEL.value, "DEBUG"), "menu"],
        )

    def test_show_log_size_dialog_updates_setting_without_direct_reconfigure(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace()
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: 20,
            set_setting=lambda key, value: events.append(("set", key, value)),
        )

        with patch("hanluku_system_monitor.tray.action_handler.QInputDialog.getInt", return_value=(25, True)):
            ActionHandler.show_log_size_dialog(handler)

        self.assertEqual(
            events,
            [("set", SettingsKey.LOG_MAX_SIZE_MB.value, 25)],
        )

    def test_show_log_backup_dialog_updates_setting_without_direct_reconfigure(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace()
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: 5,
            set_setting=lambda key, value: events.append(("set", key, value)),
        )

        with patch("hanluku_system_monitor.tray.action_handler.QInputDialog.getInt", return_value=(7, True)):
            ActionHandler.show_log_backup_dialog(handler)

        self.assertEqual(
            events,
            [("set", SettingsKey.LOG_BACKUP_COUNT.value, 7)],
        )

    def test_show_blink_rate_dialog_updates_tray_icon_immediately(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            tray_icon_manager=SimpleNamespace(update_tray_icon=lambda: events.append("icon"))
        )
        handler.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        handler.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: 1.0,
            set_setting=lambda key, value: events.append(("set", key, value)),
        )

        with patch("hanluku_system_monitor.tray.action_handler.QInputDialog.getDouble", return_value=(2.5, True)):
            ActionHandler.show_blink_rate_dialog(handler)

        self.assertEqual(
            events,
            [("set", SettingsKey.TRAY_BLINK_RATE_SEC.value, 2.5), "icon"],
        )

    def test_show_sensor_diagnosis_reuses_existing_hidden_window(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.sensor_diagnosis_window = SimpleNamespace(
            show=lambda: events.append("show"),
            activateWindow=lambda: events.append("activate"),
            raise_=lambda: events.append("raise"),
        )
        handler._show_single_instance_window = lambda *args, **kwargs: events.append("create")

        ActionHandler.show_sensor_diagnosis(handler)

        self.assertEqual(events, ["show", "activate", "raise"])

    def test_refresh_window_for_language_change_recreates_window_and_restores_state(self):
        events = []

        class FakeWindow:
            def __init__(self, _main_win):
                self.applied_state = None
                self.restored_geometry = None

            def isHidden(self):
                return False

            def saveGeometry(self):
                return b"geometry"

            def isMaximized(self):
                return False

            def close(self):
                events.append("close")

            def show(self):
                events.append("show")

            def activateWindow(self):
                events.append("activate")

            def raise_(self):
                events.append("raise")

            def export_language_refresh_state(self):
                return {"draft": "value"}

            def apply_language_refresh_state(self, state):
                self.applied_state = state

            def restoreGeometry(self, geometry):
                self.restored_geometry = geometry

        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace()
        original_window = FakeWindow(None)
        handler.dummy_window = original_window

        ActionHandler._refresh_window_for_language_change(handler, "dummy_window", FakeWindow)

        self.assertIsNot(handler.dummy_window, original_window)
        self.assertEqual(handler.dummy_window.applied_state, {"draft": "value"})
        self.assertEqual(handler.dummy_window.restored_geometry, b"geometry")
        self.assertEqual(events, ["close", "show", "activate", "raise"])


class LanguageSwitchRegressionTests(unittest.TestCase):
    def test_ui_manager_static_metric_definitions_use_translation_keys(self):
        dummy_main_win = SimpleNamespace(
            translator=SimpleNamespace(translate=lambda key, **kwargs: f"T[{key}]"),
            settings_manager=SimpleNamespace(),
            hw_manager=SimpleNamespace(
                capabilities=CapabilitySet(roles=frozenset(MetricRole)),
            ),
        )
        manager = UIManager.__new__(UIManager)
        manager.main_win = dummy_main_win
        manager.settings_manager = dummy_main_win.settings_manager
        manager.translator = dummy_main_win.translator

        definitions = dict(UIManager._get_static_metric_definitions(manager))

        self.assertEqual(definitions["cpu"], "T[widget_metric_cpu]:")
        self.assertEqual(definitions["disk"], "T[widget_metric_disk]:")
        self.assertEqual(definitions["gpu_power"], "T[widget_metric_gpu_power]:")

    def test_tray_icon_manager_refresh_language_updates_tooltip_and_menu(self):
        events = []
        manager = TrayIconManager.__new__(TrayIconManager)
        manager.translator = SimpleNamespace(
            translate=lambda key, **kwargs: "Translated Tooltip" if key == "tray_tooltip" else key
        )
        manager.tray_icon = SimpleNamespace(setToolTip=lambda text: events.append(("tooltip", text)))
        manager.rebuild_menu = lambda: events.append("menu")

        TrayIconManager.refresh_language(manager)

        self.assertEqual(events, [("tooltip", "Translated Tooltip"), "menu"])

    def test_handle_alarm_state_updates_existing_blink_interval(self):
        events = []

        class FakeBlinkTimer:
            def __init__(self):
                self._interval = 1000

            def isActive(self):
                return True

            def interval(self):
                return self._interval

            def setInterval(self, value):
                self._interval = value
                events.append(("interval", value))

            def start(self):
                events.append("start")

            def stop(self):
                events.append("stop")

        manager = TrayIconManager.__new__(TrayIconManager)
        manager.is_alarm_active = True
        manager.blink_timer = FakeBlinkTimer()
        manager.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: {
                SettingsKey.TRAY_BLINKING_ENABLED.value: True,
                SettingsKey.TRAY_BLINK_RATE_SEC.value: 2.0,
            }.get(key, default)
        )

        TrayIconManager._handle_alarm_state(manager)

        self.assertEqual(events, [("interval", 2000)])

    def test_tray_icon_manager_clamps_invalid_blink_settings(self):
        manager = TrayIconManager.__new__(TrayIconManager)
        manager.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: {
                SettingsKey.TRAY_BLINK_RATE_SEC.value: -5,
                SettingsKey.TRAY_BLINK_DURATION_MS.value: 99999,
            }.get(key, default)
        )

        interval_ms = TrayIconManager._get_blink_interval_ms(manager)
        duration_ms = TrayIconManager._get_blink_duration_ms(manager, interval_ms)

        self.assertEqual(interval_ms, 500)
        self.assertEqual(duration_ms, 400)

    def test_tray_icon_manager_falls_back_for_invalid_shape_and_color(self):
        manager = TrayIconManager.__new__(TrayIconManager)
        manager.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: {
                SettingsKey.TRAY_SHAPE.value: "bad-shape",
                SettingsKey.TRAY_ICON_COLOR.value: "not-a-color",
            }.get(key, default)
        )

        self.assertEqual(TrayIconManager._get_valid_shape_value(manager), "rund")
        self.assertEqual(
            TrayIconManager._get_valid_color(manager, SettingsKey.TRAY_ICON_COLOR.value, "#FFA500"),
            "#FFA500",
        )

    def test_tray_icon_manager_init_skips_show_when_system_tray_unavailable(self):
        events = []

        class FakeTrayIcon:
            class MessageIcon:
                Critical = "critical"

            def __init__(self, parent):
                self.parent = parent

            @staticmethod
            def isSystemTrayAvailable():
                return False

            def setToolTip(self, text):
                events.append(("tooltip", text))

            def setContextMenu(self, menu):
                events.append(("menu_obj", menu))

            def show(self):
                events.append("show")

            def showMessage(self, title, message, icon, timeout):
                events.append(("message", title, message, icon, timeout))

        main_window = SimpleNamespace(
            settings_manager=SimpleNamespace(get_setting=lambda key, default=None: default),
            translator=SimpleNamespace(translate=lambda key, **kwargs: key),
            hw_manager=SimpleNamespace(hardware_error=None),
        )

        with patch("hanluku_system_monitor.tray.tray_icon_manager.QSystemTrayIcon", FakeTrayIcon), \
             patch.object(TrayIconManager, "rebuild_menu", lambda self: events.append("menu")), \
             patch.object(TrayIconManager, "update_tray_icon", lambda self: events.append("icon")):
            manager = TrayIconManager(main_window)

        self.assertFalse(manager.system_tray_available)
        self.assertEqual(events, [("tooltip", "tray_tooltip"), "menu", "icon"])



class AlarmSettingsWindowRegressionTests(unittest.TestCase):
    class _DummyLineEdit:
        def __init__(self, value):
            self._value = value
            self.focused = False
            self.selected = False

        def text(self):
            return self._value

        def setFocus(self):
            self.focused = True

        def selectAll(self):
            self.selected = True

    @staticmethod
    def _make_window(settings):
        def translate(key, **kwargs):
            if key == "shared_error_title":
                return "Error"
            if key == "dlg_invalid_alarm_threshold_specific":
                return "The threshold for '{metric}' is invalid or empty.".format(**kwargs)
            raise KeyError(key)

        dummy = SimpleNamespace(
            translator=SimpleNamespace(translate=translate),
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: settings.get(key, default),
                update_settings=lambda updates: settings.update(updates),
            ),
            threshold_widgets={},
            threshold_display_names={},
            close_safely=lambda: None,
            TEMPERATURE_THRESHOLD_KEYS=AlarmSettingsWindow.TEMPERATURE_THRESHOLD_KEYS,
            DISK_IO_THRESHOLD_KEYS=AlarmSettingsWindow.DISK_IO_THRESHOLD_KEYS,
            NETWORK_THRESHOLD_KEYS=AlarmSettingsWindow.NETWORK_THRESHOLD_KEYS,
            PERCENT_THRESHOLD_KEYS=AlarmSettingsWindow.PERCENT_THRESHOLD_KEYS,
            CLOCK_THRESHOLD_KEYS=AlarmSettingsWindow.CLOCK_THRESHOLD_KEYS,
        )
        dummy._parse_threshold_input = lambda value_text: AlarmSettingsWindow._parse_threshold_input(dummy, value_text)
        dummy._show_invalid_threshold_error = lambda key, line_edit: AlarmSettingsWindow._show_invalid_threshold_error(
            dummy,
            key,
            line_edit,
        )
        dummy._to_storage_threshold_value = lambda key_enum, value: AlarmSettingsWindow._to_storage_threshold_value(
            dummy,
            key_enum,
            value,
        )
        return dummy

    def test_temperature_threshold_round_trips_through_kelvin_dialog_values(self):
        settings = {
            SettingsKey.TEMPERATURE_UNIT.value: "K",
        }
        dummy = self._make_window(settings)

        display_value = AlarmSettingsWindow._to_display_threshold_value(
            dummy,
            SettingsKey.CPU_TEMP_THRESHOLD,
            95.0,
        )
        storage_value = AlarmSettingsWindow._to_storage_threshold_value(
            dummy,
            SettingsKey.CPU_TEMP_THRESHOLD,
            display_value,
        )

        self.assertAlmostEqual(display_value, 368.15, places=2)
        self.assertAlmostEqual(storage_value, 95.0, places=2)

    def test_bandwidth_thresholds_round_trip_through_display_units(self):
        settings = {
            SettingsKey.DISK_IO_UNIT.value: "GB/s",
            SettingsKey.NETWORK_UNIT.value: "GBit/s",
        }
        dummy = self._make_window(settings)

        disk_display = AlarmSettingsWindow._to_display_threshold_value(
            dummy,
            SettingsKey.DISK_READ_THRESHOLD,
            2048.0,
        )
        disk_storage = AlarmSettingsWindow._to_storage_threshold_value(
            dummy,
            SettingsKey.DISK_READ_THRESHOLD,
            disk_display,
        )
        net_display = AlarmSettingsWindow._to_display_threshold_value(
            dummy,
            SettingsKey.NET_UP_THRESHOLD,
            2500.0,
        )
        net_storage = AlarmSettingsWindow._to_storage_threshold_value(
            dummy,
            SettingsKey.NET_UP_THRESHOLD,
            net_display,
        )

        self.assertAlmostEqual(disk_display, 2.0, places=2)
        self.assertAlmostEqual(disk_storage, 2048.0, places=2)
        self.assertAlmostEqual(net_display, 2.5, places=2)
        self.assertAlmostEqual(net_storage, 2500.0, places=2)

    def test_build_threshold_label_replaces_existing_unit_suffix(self):
        settings = {
            SettingsKey.TEMPERATURE_UNIT.value: "C",
        }
        dummy = self._make_window(settings)
        dummy._get_threshold_unit_suffix = lambda key_enum: AlarmSettingsWindow._get_threshold_unit_suffix(
            dummy,
            key_enum,
        )

        label = AlarmSettingsWindow._build_threshold_label(
            dummy,
            "CPU Temp (°C)",
            SettingsKey.CPU_TEMP_THRESHOLD,
        )

        self.assertEqual(label, "CPU Temp (°C)")

    def test_save_and_apply_aborts_on_invalid_threshold_and_keeps_dialog_open(self):
        settings = {
            SettingsKey.TEMPERATURE_UNIT.value: "C",
            SettingsKey.CPU_THRESHOLD.value: 90.0,
        }
        dummy = self._make_window(settings)
        invalid_input = self._DummyLineEdit("")
        dummy.threshold_widgets = {
            SettingsKey.CPU_THRESHOLD.value: invalid_input,
        }
        dummy.threshold_display_names = {
            SettingsKey.CPU_THRESHOLD.value: "CPU Load (%)",
        }
        dummy._show_invalid_threshold_error = lambda key, line_edit: AlarmSettingsWindow._show_invalid_threshold_error(
            dummy,
            key,
            line_edit,
        )
        dummy._to_storage_threshold_value = lambda key_enum, value: AlarmSettingsWindow._to_storage_threshold_value(
            dummy,
            key_enum,
            value,
        )

        with patch("hanluku_system_monitor.ui.widgets.alarm_settings_window.QMessageBox.warning") as mock_warning:
            AlarmSettingsWindow.save_and_apply(dummy)

        mock_warning.assert_called_once()
        self.assertEqual(settings[SettingsKey.CPU_THRESHOLD.value], 90.0)
        self.assertTrue(invalid_input.focused)
        self.assertTrue(invalid_input.selected)


class ColorManagementWindowRegressionTests(unittest.TestCase):
    class _DummyLineEdit:
        def __init__(self, value):
            self._value = value
            self.focused = False
            self.selected = False

        def text(self):
            return self._value

        def setFocus(self):
            self.focused = True

        def selectAll(self):
            self.selected = True

    def test_save_and_close_aborts_on_invalid_hex_without_partial_save(self):
        updates = []
        events = []
        custom_sensors = {"sensor0": {"enabled": True, "color": "#FFFFFF"}}
        invalid_input = self._DummyLineEdit("not-a-color")
        valid_alarm = self._DummyLineEdit("#FF0000")

        def translate(key, **kwargs):
            if key == "shared_error_title":
                return "Error"
            if key == "dlg_invalid_hex_color":
                return "Please enter a valid hex color."
            if key == "dlg_invalid_hex_color_specific":
                return "'{color}' is not a valid hex color.".format(**kwargs)
            raise KeyError(key)

        dummy = SimpleNamespace(
            translator=SimpleNamespace(translate=translate),
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: custom_sensors if key == SettingsKey.CUSTOM_SENSORS.value else default,
                update_settings=lambda payload: updates.append(payload),
            ),
            color_widgets={
                SettingsKey.CPU_COLOR.value: {
                    "new_color": invalid_input,
                    "alarm_color": valid_alarm,
                }
            },
            color_display_names={
                SettingsKey.CPU_COLOR.value: "CPU",
                SettingsKey.CPU_ALARM_COLOR.value: "CPU Alarm",
            },
            main_app=SimpleNamespace(
                ui_manager=SimpleNamespace(apply_styles=lambda: events.append("apply_styles")),
                tray_icon_manager=SimpleNamespace(update_tray_icon=lambda: events.append("update_tray_icon")),
            ),
            close_safely=lambda: events.append("close"),
        )
        dummy._validate_hex_input = lambda field_name, line_edit: ColorManagementWindow._validate_hex_input(
            dummy,
            field_name,
            line_edit,
        )

        with patch("hanluku_system_monitor.ui.widgets.color_management_window.QMessageBox.warning") as mock_warning:
            ColorManagementWindow._save_and_close(dummy)

        mock_warning.assert_called_once()
        self.assertEqual(updates, [])
        self.assertEqual(events, [])
        self.assertTrue(invalid_input.focused)
        self.assertTrue(invalid_input.selected)


class ReorderWindowRegressionTests(unittest.TestCase):
    def test_get_reorderable_original_keys_only_returns_active_widgets(self):
        dummy = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: ["ram", "cpu", "disk"]
                if key == SettingsKey.METRIC_ORDER.value else default
            ),
            main_app=SimpleNamespace(
                detachable_manager=SimpleNamespace(
                    active_widgets={"cpu": object(), "ram": object()},
                )
            ),
        )

        keys = ReorderWindow._get_reorderable_original_keys(dummy)

        self.assertEqual(keys, ["ram", "cpu"])

    def test_build_complete_metric_order_reorders_visible_widgets_and_preserves_hidden(self):
        dummy = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: ["cpu", "gpu", "ram", "disk"]
                if key == SettingsKey.METRIC_ORDER.value else default
            ),
            clean_to_original_key={"cpu": "cpu", "ram": "ram"},
            main_app=SimpleNamespace(
                ui_manager=SimpleNamespace(
                    metric_widgets={
                        "cpu": {},
                        "gpu": {},
                        "ram": {},
                        "disk": {},
                    }
                )
            ),
        )

        merged_order = ReorderWindow._build_complete_metric_order(dummy, ["ram", "cpu"])

        self.assertEqual(merged_order, ["ram", "gpu", "cpu", "disk"])



class HealthStatusWindowRegressionTests(unittest.TestCase):
    def test_create_simplified_report_counts_temporarily_disabled_sensors(self):
        dummy = SimpleNamespace(
            translator=SimpleNamespace(translate=lambda key, **kwargs: {
                "win_health_report_header": "HEADER",
                "win_health_worker_status": "Worker",
                "win_health_running": "RUNNING",
                "win_health_stopped": "STOPPED",
                "win_health_consecutive_errors": "Errors:",
                "win_health_performance": "Performance",
                "win_health_per_update": "per update",
                "win_health_error_rate": "Error rate:",
                "win_health_memory_usage": "Memory",
                "win_health_change": "Change:",
                "win_health_sensor_status": "Sensors",
                "win_health_disabled_sensors": "disabled sensors",
                "win_health_success_rate": "Success:",
                "win_health_no_data": "No data",
            }[key])
        )
        data = {
            "worker_status": {"is_running": True, "consecutive_errors": 0},
            "performance_tracker": {
                "performance_stats": {"avg_update_time_ms": 12.0, "error_rate_percent": 1.0},
                "memory_stats": {"current_memory_mb": 100.0, "memory_increase_mb": 5.0},
            },
            "sensor_manager": {
                "temporarily_disabled_sensors": ["cpu_temp", "gpu_temp"],
                "success_rate_percent": 97.5,
            },
        }

        report = HealthStatusWindow._create_simplified_report(dummy, data)

        self.assertIn("2 disabled sensors", report)
        self.assertIn("97.5%", report)

    def test_update_report_uses_cached_health_snapshot_instead_of_worker_method(self):
        events = []
        dummy = SimpleNamespace(
            main_app=SimpleNamespace(
                worker=object(),
                get_latest_health_report=lambda: {"worker_status": {"is_running": True}},
            ),
            last_data={},
            _update_view=lambda: events.append("update_view"),
            _show_status_message=lambda message: events.append(("status", message)),
        )

        HealthStatusWindow.update_report(dummy)

        self.assertEqual(dummy.last_data, {"worker_status": {"is_running": True}})
        self.assertEqual(events, ["update_view"])


class SensorDiagnosisWindowRegressionTests(unittest.TestCase):
    def test_all_specific_test_targets_only_include_compatible_hardware(self):
        cpu_hw = SimpleNamespace(id="cpu", name="CPU", kind=DeviceKind.CPU)
        gpu_hw = SimpleNamespace(id="gpu", name="GPU", kind=DeviceKind.GPU)
        motherboard_hw = SimpleNamespace(id="board", name="Board", kind=DeviceKind.MOTHERBOARD)
        worker = DiagnosisWorkerThread(
            SimpleNamespace(
                hw_manager=SimpleNamespace(
                    catalog=SimpleNamespace(devices=[motherboard_hw, cpu_hw, gpu_hw])
                ),
                translator=SimpleNamespace(translate=lambda key, **kwargs: key),
            ),
            "all_specific",
        )

        targets = worker._get_all_specific_test_targets()
        flattened = [
            (canonical_name, [hw.name for hw in hardware_list])
            for canonical_name, _display_name_key, hardware_list in targets
        ]

        self.assertEqual(len(targets), len(SPECIFIC_SENSOR_OPTIONS))
        self.assertEqual(flattened[0], ("CPU_PACKAGE_TEMP", ["CPU"]))
        for canonical_name, names in flattened[1:]:
            self.assertEqual(names, ["GPU"], canonical_name)

    def test_get_compatible_hardware_items_filters_out_mismatched_hardware(self):
        cpu_hw = SimpleNamespace(id="cpu", name="CPU", kind=DeviceKind.CPU)
        motherboard_hw = SimpleNamespace(id="board", name="Board", kind=DeviceKind.MOTHERBOARD)
        dummy = SimpleNamespace(
            sensor_combo=SimpleNamespace(currentData=lambda: "CPU_PACKAGE_TEMP"),
            main_app=SimpleNamespace(
                hw_manager=SimpleNamespace(
                    catalog=SimpleNamespace(devices=[motherboard_hw, cpu_hw]),
                )
            ),
        )

        compatible = SensorDiagnosisWindow._get_compatible_hardware_items(dummy)

        self.assertEqual([hw.name for hw in compatible], ["CPU"])

    def test_build_cache_info_text_counts_only_runtime_entries_and_keeps_prefix(self):
        dummy = SimpleNamespace(
            translator=SimpleNamespace(translate=lambda key, **kwargs: {
                "win_diag_cache_info_header": "CACHE",
                "win_diag_cache_info_entries": "Entries",
                "win_diag_cache_info_fingerprint": "Fingerprint",
                "win_diag_cache_info_cached_entries": "Cached",
            }[key]),
            main_app=SimpleNamespace(
                hw_manager=SimpleNamespace(
                    sensor_cache={
                        "_hardware_fingerprint": "fingerprint-value",
                        "cpu_temp": "CPU Package",
                    }
                )
            ),
        )

        report = SensorDiagnosisWindow._build_cache_info_text(dummy, "RESET RESULT")

        self.assertIn("RESET RESULT", report)
        self.assertIn("Entries: 1", report)
        self.assertIn("cpu_temp: CPU Package", report)
        self.assertIn("Fingerprint: fingerprint-value", report)

    def test_set_diagnosis_info_always_updates_full_report(self):
        events = []
        dummy = SimpleNamespace(
            full_diagnosis_text=SimpleNamespace(
                setPlainText=lambda text: events.append(("full", text))
            ),
            status_label=SimpleNamespace(setText=lambda text: events.append(("status", text))),
        )

        SensorDiagnosisWindow.set_diagnosis_info(dummy, "Done")

        self.assertEqual(events, [("full", "Done"), ("status", "Done")])

    def test_on_diagnosis_thread_finished_refreshes_ui_and_resumes_worker(self):
        events = []
        dummy = SimpleNamespace(
            diagnosis_thread=SimpleNamespace(cache_reset_succeeded=True),
            progress_bar=SimpleNamespace(setVisible=lambda value: events.append(("progress", value))),
            _set_diagnosis_controls_enabled=lambda enabled: events.append(("controls", enabled)),
            update_hardware_list=lambda: events.append("hardware"),
            _populate_sensor_tree=lambda: events.append("tree"),
            load_cache_info=lambda: events.append("cache"),
            main_app=SimpleNamespace(
                resume_worker=lambda was_running: events.append(("resume", was_running)),
                action_handler=SimpleNamespace(
                    sync_after_hardware_change=lambda: events.append("sync")
                ),
            ),
            _worker_was_paused_for_diagnosis=True,
        )

        SensorDiagnosisWindow._on_diagnosis_thread_finished(dummy)

        self.assertEqual(
            events,
            [
                ("progress", False),
                ("controls", True),
                "hardware",
                "tree",
                "cache",
                "sync",
                ("resume", True),
            ],
        )
        self.assertFalse(dummy._worker_was_paused_for_diagnosis)
        self.assertIsNone(dummy.diagnosis_thread)



