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


class DetachableManagerRegressionTests(unittest.TestCase):
    class _FakePoint:
        def __init__(self, x, y):
            self._x = x
            self._y = y

        def x(self):
            return self._x

        def y(self):
            return self._y

    class _FakeWidget:
        def __init__(self, x=10, y=20, width=200):
            self._point = DetachableManagerRegressionTests._FakePoint(x, y)
            self._width = width

        def pos(self):
            return self._point

        def width(self):
            return self._width

    def _make_manager(self):
        manager = DetachableManager.__new__(DetachableManager)
        manager.layouts = {}
        manager.active_layout_name = None
        manager.active_widgets = {"cpu": self._FakeWidget()}
        manager.monitor_manager = None
        manager.group_manager = SimpleNamespace(
            get_group_type=lambda key: None,
            get_group_id=lambda key: None,
        )
        manager.main_win = SimpleNamespace(
            settings_manager=SimpleNamespace(get_complete_layout_settings=lambda: {}),
            ui_manager=SimpleNamespace(refresh_metric_definitions=lambda: None),
            tray_icon_manager=SimpleNamespace(
                rebuild_menu=lambda: None,
                update_tray_icon=lambda: None,
            ),
        )
        manager._deactivate_view = lambda: None
        manager._activate_view_with_data = lambda data: setattr(manager, "_activated_data", data)
        manager.update_all_window_flags = lambda: None
        return manager

    def test_save_layout_as_rolls_back_when_persist_fails(self):
        manager = self._make_manager()

        with patch("hanluku_system_monitor.detachable.detachable_manager.save_layout", return_value=False):
            result = DetachableManager.save_layout_as(manager, "layout-a")

        self.assertFalse(result)
        self.assertEqual(manager.layouts, {})
        self.assertIsNone(manager.active_layout_name)

    def test_save_layout_as_rejects_reserved_name(self):
        manager = self._make_manager()

        result = DetachableManager.save_layout_as(manager, "_last_session")

        self.assertFalse(result)
        self.assertEqual(manager.layouts, {})

    def test_delete_layout_rolls_back_when_persist_fails(self):
        manager = self._make_manager()
        manager.layouts = {"layout-a": {"widgets": {}}}
        manager.active_layout_name = "layout-a"

        with patch("hanluku_system_monitor.detachable.detachable_manager.save_layout", return_value=False):
            result = DetachableManager.delete_layout(manager, "layout-a")

        self.assertFalse(result)
        self.assertIn("layout-a", manager.layouts)
        self.assertEqual(manager.active_layout_name, "layout-a")

    def test_load_layout_with_invalid_top_level_data_falls_back_to_default(self):
        manager = self._make_manager()
        manager.layouts = {"broken": ["not-a-dict"]}

        DetachableManager.load_layout(manager, "broken")

        self.assertIsNone(manager.active_layout_name)
        self.assertEqual(manager._activated_data, {})



class DisplayRegressionTests(unittest.TestCase):
    class _DummySignal:
        def __init__(self):
            self.connections = []

        def connect(self, callback):
            self.connections.append(callback)

    class _DummyDetachableWidget:
        def __init__(self, metric_key, initial_data, manager):
            self.metric_key = metric_key
            self.initial_data = initial_data
            self.manager = manager
            self.wants_to_group = DisplayRegressionTests._DummySignal()
            self.wants_to_ungroup = DisplayRegressionTests._DummySignal()
            self.wants_to_hide = DisplayRegressionTests._DummySignal()
            self.wants_to_set_width = DisplayRegressionTests._DummySignal()
            self.drag_started = DisplayRegressionTests._DummySignal()
            self.drag_in_progress = DisplayRegressionTests._DummySignal()
            self.drag_finished = DisplayRegressionTests._DummySignal()
            self.moved_to = None
            self.fixed_width = None
            self.shown = False

        def move(self, pos):
            self.moved_to = pos

        def setFixedWidth(self, width):
            self.fixed_width = width

        def show(self):
            self.shown = True

    class _DummyActionSignal:
        def __init__(self):
            self.connections = []

        def connect(self, callback):
            self.connections.append(callback)

    class _DummyAction:
        def __init__(self, text, parent=None):
            self.text = text
            self.parent = parent
            self.checkable = False
            self.checked = False
            self.triggered = DisplayRegressionTests._DummyActionSignal()

        def setCheckable(self, value):
            self.checkable = value

        def setChecked(self, value):
            self.checked = value

        def setEnabled(self, value):
            self.enabled = value

    class _DummyMenu:
        def __init__(self, title=None):
            self.title = title
            self.submenus = []
            self.actions = []
            self.aboutToShow = DisplayRegressionTests._DummySignal()

        def addMenu(self, title):
            submenu = DisplayRegressionTests._DummyMenu(title)
            self.submenus.append(submenu)
            return submenu

        def addAction(self, action, callback=None):
            if isinstance(action, str):
                action = DisplayRegressionTests._DummyAction(action)
            self.actions.append(action)
            return action

        def addSeparator(self):
            pass

    def test_toggle_metric_visibility_shows_widget_without_forcing_new_position(self):
        events = []
        handler = ActionHandler.__new__(ActionHandler)
        handler.settings_manager = SimpleNamespace(
            set_setting=lambda key, value: events.append(("set", key, value))
        )
        handler.main_win = SimpleNamespace(
            detachable_manager=SimpleNamespace(
                active_widgets={},
                detach_metric=lambda metric_key: events.append(("detach", metric_key)),
                attach_metric=lambda metric_key: events.append(("attach", metric_key)),
            ),
            tray_icon_manager=SimpleNamespace(rebuild_menu=lambda: events.append("menu")),
        )

        with patch("hanluku_system_monitor.tray.action_handler.QTimer.singleShot", side_effect=lambda delay, callback: callback()):
            ActionHandler.toggle_metric_visibility(handler, "cpu", True)

        self.assertEqual(
            events,
            [("set", "show_cpu", True), ("detach", "cpu"), "menu"],
        )

    def test_detach_metric_restores_hidden_widget_position_and_width(self):
        events = []
        manager = DetachableManager.__new__(DetachableManager)
        manager.active_widgets = {}
        manager.ui_manager = SimpleNamespace(
            metric_widgets={"cpu": {"full_text": "CPU:", "has_bar": False}}
        )
        manager.validate_widget_position = lambda pos, size: pos
        manager.get_safe_position_for_new_widget = lambda: QPoint(1, 2)
        manager.apply_styles_to_widget = lambda widget: events.append(("style", widget.metric_key))
        manager.main_win = SimpleNamespace(
            action_handler=SimpleNamespace(show_set_width_dialog=lambda *args: None)
        )
        manager.handle_group_request = lambda *args: None
        manager.handle_ungroup_request = lambda *args: None
        manager._handle_widget_hide_request = lambda *args: None
        manager.on_drag_started = lambda *args: None
        manager.on_drag_in_progress = lambda *args: None
        manager.on_drag_finished = lambda *args: None
        manager._restore_hidden_widget_group_membership = lambda metric_key, state: events.append(
            ("restore", metric_key, state)
        )
        manager.hidden_widget_states = {"cpu": {"pos": [50, 60], "width": 333}}

        with patch(
            "hanluku_system_monitor.detachable.detachable_manager.DetachableWidget",
            self._DummyDetachableWidget,
        ):
            DetachableManager.detach_metric(manager, "cpu")

        widget = manager.active_widgets["cpu"]
        self.assertEqual((widget.moved_to.x(), widget.moved_to.y()), (50, 60))
        self.assertEqual(widget.fixed_width, 333)
        self.assertTrue(widget.shown)
        self.assertEqual(events[0], ("style", "cpu"))
        self.assertEqual(events[1][0], "restore")
        self.assertEqual(manager.hidden_widget_states, {})

    def test_display_menu_includes_custom_sensor_entries(self):
        settings = {
            SettingsKey.METRIC_ORDER.value: ["cpu", "custom_manual_cpu"],
            "show_cpu": True,
            "show_custom_manual_cpu": True,
        }
        builder = TrayMenuBuilder.__new__(TrayMenuBuilder)
        builder.translator = SimpleNamespace(translate=lambda key, **kwargs: key)
        builder.settings_manager = SimpleNamespace(
            get_setting=lambda key, default=None: settings.get(key, default)
        )
        builder.ui_manager = SimpleNamespace(
            metric_widgets={
                "cpu": {"full_text": "CPU:"},
                "custom_manual_cpu": {"full_text": "Manual CPU:"},
            }
        )
        builder.action_handler = SimpleNamespace(
            toggle_metric_visibility=lambda *args: None,
            show_all_widgets=lambda: None,
            recover_widgets_on_primary=lambda: None,
            undo_last_widget_hide=lambda: None,
            can_undo_widget_hide=lambda: False,
            is_metric_visible=lambda key: True,
        )
        menu = self._DummyMenu()

        with patch("hanluku_system_monitor.tray.tray_menu_builder.QAction", self._DummyAction):
            TrayMenuBuilder._create_visibility_menu(builder, menu)

        self.assertEqual(len(menu.submenus), 1)
        self.assertEqual(
            [action.text for group in menu.submenus[0].submenus if group.title != "menu_fans" for action in group.actions],
            ["CPU", "Manual CPU"],
        )


class HardwareSelectionMenuRegressionTests(unittest.TestCase):
    def test_hardware_selection_menu_includes_auto_for_cpu_and_gpu(self):
        captured_options = []
        builder = TrayMenuBuilder.__new__(TrayMenuBuilder)
        builder.translator = SimpleNamespace(translate=lambda key, **kwargs: {"shared_auto": "Auto"}.get(key, key))
        builder.main_win = SimpleNamespace(
            hw_manager=SimpleNamespace(
                cpus=[SimpleNamespace(id="cpu0", name="CPU 0")],
                gpu_supported=True,
                gpus=[SimpleNamespace(id="gpu0", name="GPU 0")],
                get_available_network_interfaces=lambda: [],
                get_available_disk_partitions=lambda: [],
                get_available_disks=lambda: [],
            )
        )
        builder.action_handler = SimpleNamespace(select_hardware=lambda *args, **kwargs: None)

        def capture(parent_menu, title, settings_key, options, callback, current_value=None):
            captured_options.append((title, settings_key, options))

        builder._create_exclusive_action_group_menu = capture
        menu = SimpleNamespace(addMenu=lambda title: SimpleNamespace())

        TrayMenuBuilder._create_hardware_selection_menu(builder, menu)

        cpu_options = next(options for _, key, options in captured_options if key == SettingsKey.SELECTED_CPU_IDENTIFIER.value)
        gpu_options = next(options for _, key, options in captured_options if key == SettingsKey.SELECTED_GPU_IDENTIFIER.value)
        self.assertEqual(cpu_options["auto"], "Auto")
        self.assertEqual(gpu_options["auto"], "Auto")
        self.assertIn("cpu0", cpu_options)
        self.assertIn("gpu0", gpu_options)


class WindowMenuRegressionTests(unittest.TestCase):
    class _VisibilityWidget:
        def __init__(self, visible):
            self.visible = visible
            self.calls = []

        def isVisible(self):
            return self.visible

        def setVisible(self, value):
            self.visible = value
            self.calls.append(value)

    class _FlagWidget(_VisibilityWidget):
        def __init__(self, visible):
            super().__init__(visible)
            self.flags = None

        def setWindowFlags(self, flags):
            self.flags = flags

    def test_toggle_overlay_visibility_hides_all_when_any_widget_is_visible(self):
        visible_widget = self._VisibilityWidget(True)
        hidden_widget = self._VisibilityWidget(False)
        handler = ActionHandler.__new__(ActionHandler)
        handler.main_win = SimpleNamespace(
            detachable_manager=SimpleNamespace(
                active_widgets={
                    "cpu": visible_widget,
                    "gpu": hidden_widget,
                }
            )
        )

        ActionHandler.toggle_overlay_visibility(handler)

        self.assertEqual(visible_widget.calls, [False])
        self.assertEqual(hidden_widget.calls, [False])

    def test_update_all_window_flags_preserves_hidden_widgets(self):
        visible_widget = self._FlagWidget(True)
        hidden_widget = self._FlagWidget(False)
        manager = DetachableManager.__new__(DetachableManager)
        manager.active_widgets = {
            "cpu": visible_widget,
            "gpu": hidden_widget,
        }
        manager.main_win = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: True
            )
        )

        DetachableManager.update_all_window_flags(manager)

        self.assertTrue(visible_widget.calls[-1])
        self.assertFalse(hidden_widget.calls[-1])
        self.assertTrue(
            bool(visible_widget.flags & Qt.WindowType.WindowStaysOnTopHint)
        )


class OpacityRegressionTests(unittest.TestCase):
    class _BackgroundDouble:
        def __init__(self):
            self.background_color = QColor(40, 40, 40, 200)
            self.updated = False

        def update(self):
            self.updated = True

    def test_background_widget_clamps_alpha_above_maximum(self):
        widget = self._BackgroundDouble()

        BackgroundWidget.set_background_alpha(widget, 999)

        self.assertEqual(widget.background_color.alpha(), 255)
        self.assertTrue(widget.updated)

    def test_background_widget_clamps_alpha_below_minimum(self):
        widget = self._BackgroundDouble()

        BackgroundWidget.set_background_alpha(widget, -5)

        self.assertEqual(widget.background_color.alpha(), 0)
        self.assertTrue(widget.updated)

    def test_background_widget_falls_back_for_invalid_alpha_type(self):
        widget = self._BackgroundDouble()

        BackgroundWidget.set_background_alpha(widget, "invalid")

        self.assertEqual(widget.background_color.alpha(), 200)
        self.assertTrue(widget.updated)


class LockPositionRegressionTests(unittest.TestCase):
    class _DummyEvent:
        def __init__(self, *, button=None, buttons=None):
            self._button = button
            self._buttons = buttons
            self.accepted = False

        def button(self):
            return self._button

        def buttons(self):
            return self._buttons

        def accept(self):
            self.accepted = True

    def _make_locked_widget_double(self):
        emitted = []
        widget = SimpleNamespace(
            manager=SimpleNamespace(
                main_win=SimpleNamespace(
                    settings_manager=SimpleNamespace(
                        get_setting=lambda key, default=None: True
                    )
                )
            ),
            drag_position=None,
            is_dragging_for_grouping=False,
            _width_adjust_mode=False,
            _is_adjusting_width=False,
            drag_started=SimpleNamespace(emit=lambda *args: emitted.append(("start", args))),
            drag_in_progress=SimpleNamespace(emit=lambda *args: emitted.append(("move", args))),
        )
        return widget, emitted

    def test_lock_position_blocks_drag_start(self):
        widget, emitted = self._make_locked_widget_double()
        event = self._DummyEvent(button=Qt.MouseButton.LeftButton)

        DetachableWidget.mousePressEvent(widget, event)

        self.assertEqual(emitted, [])
        self.assertIsNone(widget.drag_position)
        self.assertFalse(event.accepted)

    def test_lock_position_blocks_drag_move(self):
        widget, emitted = self._make_locked_widget_double()
        widget.drag_position = object()
        event = self._DummyEvent(buttons=Qt.MouseButton.LeftButton)

        DetachableWidget.mouseMoveEvent(widget, event)

        self.assertEqual(emitted, [])
        self.assertFalse(event.accepted)



