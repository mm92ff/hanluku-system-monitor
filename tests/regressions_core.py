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
from hanluku_system_monitor.hardware.providers.windows_lhm import (
    HardwareSelectionState,
    WindowsLhmProvider as HardwareManager,
)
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


class HardwareManagerRegressionTests(unittest.TestCase):
    def test_dll_search_includes_packaged_native_directory(self):
        expected = (
            Path(__file__).parents[1]
            / "src"
            / "hanluku_system_monitor"
            / "native"
            / "windows"
        ).resolve()

        candidates = {
            path.resolve(strict=False)
            for path in HardwareManager._get_dll_search_directories()
        }

        self.assertIn(expected, candidates)

    def _make_manager(self):
        manager = HardwareManager.__new__(HardwareManager)
        manager.pythonnet_available = True
        manager.lhm_support = False
        manager.cpus = []
        manager.cpu_sensor = None
        manager.gpus = []
        manager.gpu_sensors = {}
        manager.storage_sensors = {}
        manager.storage_display_names = {}
        manager.selected_cpu_id = "auto"
        manager.selected_gpu_id = "auto"
        manager.sensor_cache = {}
        manager.cache_updated = False
        manager.hardware_fingerprint = ""
        manager.initialization_log = []
        manager.failed_sensors = {}
        manager.hardware_detected = {}
        manager.computer = object()
        manager.lhm_error = None
        manager._dll_directory_handle = None
        return manager

    def test_update_selected_cpu_sensors_falls_back_to_auto(self):
        manager = self._make_manager()
        manager.cpus = [
            SimpleNamespace(Identifier="cpu0", Name="CPU 0"),
        ]
        manager._find_or_discover_sensor = lambda *args, **kwargs: SimpleNamespace(Name="CPU Sensor")

        result = manager.update_selected_cpu_sensors("missing-id")

        self.assertEqual(result, "cpu0")
        self.assertEqual(manager.selected_cpu_id, "auto")
        self.assertEqual(manager.cpu_sensor.Name, "CPU Sensor")

    def test_update_selected_gpu_sensors_falls_back_to_auto(self):
        manager = self._make_manager()
        manager.gpus = [
            SimpleNamespace(Identifier="gpu0", Name="GPU 0"),
        ]
        manager._process_gpu_with_diagnostics = lambda gpu: manager.gpu_sensors.update({"core": gpu.Name})

        result = manager.update_selected_gpu_sensors("missing-id")

        self.assertEqual(result, "gpu0")
        self.assertEqual(manager.selected_gpu_id, "auto")
        self.assertEqual(manager.gpu_sensors, {"core": "GPU 0"})

    def test_refresh_hardware_detection_clears_state_before_redetect(self):
        manager = self._make_manager()
        manager.cpus = [SimpleNamespace(Identifier="stale-cpu", Name="Stale CPU")]
        manager.gpus = [SimpleNamespace(Identifier="stale-gpu", Name="Stale GPU")]
        manager.gpu_sensors = {"stale": "sensor"}
        manager.storage_sensors = {"disk0": object()}
        manager.storage_display_names = {"disk0": "Disk 0"}
        manager.initialization_log = ["old"]
        manager.failed_sensors = {"old": "error"}
        manager.hardware_detected = {"GPU": 99}
        manager.selected_cpu_id = "auto"
        manager.selected_gpu_id = "auto"
        manager.cache_updated = False

        def detect():
            manager.cpus.append(SimpleNamespace(Identifier="cpu0", Name="CPU 0"))
            manager.gpus.append(SimpleNamespace(Identifier="gpu0", Name="GPU 0"))
            manager.hardware_detected = {"CPU": 1, "GPU": 1}

        manager._detect_hardware_with_diagnostics = detect
        manager._restore_selected_sensors = lambda: None
        manager._log_final_status = lambda: None

        manager.refresh_hardware_detection()

        self.assertEqual([cpu.Identifier for cpu in manager.cpus], ["cpu0"])
        self.assertEqual([gpu.Identifier for gpu in manager.gpus], ["gpu0"])
        self.assertEqual(manager.gpu_sensors, {})
        self.assertEqual(manager.storage_sensors, {})
        self.assertEqual(manager.storage_display_names, {})
        self.assertEqual(manager.initialization_log, [])
        self.assertEqual(manager.failed_sensors, {})
        self.assertEqual(manager.hardware_detected, {"CPU": 1, "GPU": 1})

    def test_redetect_hardware_returns_structured_failure_without_computer(self):
        manager = self._make_manager()
        manager.computer = None

        result = manager.redetect_hardware(reset_cache=False)

        self.assertFalse(result.success)
        self.assertIn("nicht initialisiert", result.message)
        self.assertEqual(manager.last_operation_result, result)

    def test_resolve_required_dll_paths_requires_lhm_and_hidsharp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        dll_dir = Path(temp_dir.name)
        (dll_dir / "LibreHardwareMonitorLib.dll").write_text("lhm", encoding="utf-8")

        dll_paths, _ = HardwareManager._resolve_required_dll_paths([dll_dir])
        self.assertIsNone(dll_paths)

        (dll_dir / "HidSharp.dll").write_text("hid", encoding="utf-8")
        dll_paths, _ = HardwareManager._resolve_required_dll_paths([dll_dir])

        self.assertIsNotNone(dll_paths)
        self.assertEqual(set(dll_paths.keys()), {"LibreHardwareMonitorLib.dll", "HidSharp.dll"})

    def test_init_keeps_lhm_disabled_until_initialize_succeeds(self):
        with patch("hanluku_system_monitor.hardware.providers.windows_lhm.LHM_SUPPORT", True), \
             patch("hanluku_system_monitor.hardware.providers.windows_lhm.load_sensor_cache", return_value={}), \
             patch.object(HardwareManager, "_initialize_lhm", autospec=True):
            manager = HardwareManager()

        self.assertTrue(manager.pythonnet_available)
        self.assertFalse(manager.lhm_support)

    def test_initialize_lhm_sets_support_true_after_successful_load(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        dll_dir = Path(temp_dir.name)
        hid_path = dll_dir / "HidSharp.dll"
        lhm_path = dll_dir / "LibreHardwareMonitorLib.dll"
        hid_path.write_text("hid", encoding="utf-8")
        lhm_path.write_text("lhm", encoding="utf-8")

        add_reference_calls = []

        class FakeComputer:
            def __init__(self):
                self.Hardware = []
                self.IsCpuEnabled = False
                self.IsGpuEnabled = False
                self.IsStorageEnabled = False
                self.IsMotherboardEnabled = False
                self.IsControllerEnabled = False
                self.IsNetworkEnabled = False
                self.IsPsuEnabled = False

            def Open(self):
                return None

        hardware_module = ModuleType("LibreHardwareMonitor.Hardware")
        hardware_module.Computer = FakeComputer
        root_module = ModuleType("LibreHardwareMonitor")
        root_module.Hardware = hardware_module

        manager = self._make_manager()
        manager.computer = None
        manager.sensor_cache = {}
        manager.cache_updated = False

        with patch("hanluku_system_monitor.hardware.providers.windows_lhm.clr", SimpleNamespace(AddReference=lambda path: add_reference_calls.append(path)), create=True), \
             patch.object(HardwareManager, "_resolve_required_dll_paths", return_value=(
                 {
                     "HidSharp.dll": hid_path,
                     "LibreHardwareMonitorLib.dll": lhm_path,
                 },
                 [dll_dir],
             )), \
             patch.object(HardwareManager, "_add_windows_dll_directory", return_value=None), \
             patch.dict(sys.modules, {
                 "LibreHardwareMonitor": root_module,
                 "LibreHardwareMonitor.Hardware": hardware_module,
             }):
            manager._initialize_lhm()

        self.assertTrue(manager.lhm_support)
        self.assertIsInstance(manager.computer, FakeComputer)
        self.assertEqual(add_reference_calls, [str(hid_path), str(lhm_path)])


class LoggingRegressionTests(unittest.TestCase):
    def _snapshot_root_logger(self):
        root_logger = logging.getLogger()
        old_handlers = root_logger.handlers[:]
        old_level = root_logger.level
        self.addCleanup(self._restore_root_logger, old_handlers, old_level)
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        return root_logger

    def _restore_root_logger(self, old_handlers, old_level):
        root_logger = logging.getLogger()
        current_handlers = root_logger.handlers[:]
        for handler in current_handlers:
            root_logger.removeHandler(handler)
            if handler not in old_handlers:
                try:
                    handler.close()
                except Exception:
                    pass
        for handler in old_handlers:
            if handler not in root_logger.handlers:
                root_logger.addHandler(handler)
        root_logger.setLevel(old_level)

    def test_reconfigure_logging_replaces_old_file_handler_after_successful_create(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root_logger = self._snapshot_root_logger()
        old_log = Path(temp_dir.name) / "old.log"
        new_log = Path(temp_dir.name) / "new.log"
        old_handler = logging.FileHandler(old_log, encoding="utf-8")
        stream_handler = logging.StreamHandler()
        root_logger.addHandler(old_handler)
        root_logger.addHandler(stream_handler)

        with patch.object(config_module, "LOG_FILE", new_log):
            result = config_module.reconfigure_logging(
                {
                    SettingsKey.LOG_MAX_SIZE_MB.value: 3,
                    SettingsKey.LOG_BACKUP_COUNT.value: 4,
                    SettingsKey.LOG_LEVEL.value: "DEBUG",
                }
            )

        self.assertTrue(result)
        file_handlers = [
            handler for handler in root_logger.handlers
            if isinstance(handler, logging.FileHandler)
        ]
        self.assertEqual(len(file_handlers), 1)
        self.assertIsInstance(file_handlers[0], RotatingFileHandler)
        self.assertIn(stream_handler, root_logger.handlers)
        self.assertNotIn(old_handler, root_logger.handlers)
        self.assertIsNone(old_handler.stream)
        self.assertEqual(root_logger.level, logging.DEBUG)

    def test_reconfigure_logging_keeps_existing_handler_on_create_failure(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root_logger = self._snapshot_root_logger()
        existing_log = Path(temp_dir.name) / "existing.log"
        existing_handler = logging.FileHandler(existing_log, encoding="utf-8")
        root_logger.addHandler(existing_handler)

        with patch.object(
            config_module,
            "_create_rotating_log_handler",
            side_effect=OSError("locked"),
        ):
            result = config_module.reconfigure_logging(
                {
                    SettingsKey.LOG_MAX_SIZE_MB.value: 2,
                    SettingsKey.LOG_BACKUP_COUNT.value: 1,
                    SettingsKey.LOG_LEVEL.value: "DEBUG",
                }
            )

        self.assertFalse(result)
        self.assertIn(existing_handler, root_logger.handlers)
        self.assertIsNotNone(existing_handler.stream)
        self.assertEqual(root_logger.level, logging.DEBUG)


class SettingsManagerImportExportRegressionTests(unittest.TestCase):
    def _make_manager(self, temp_dir):
        settings_path = Path(temp_dir) / "settings.json"
        defaults = {
            SettingsKey.LANGUAGE.value: "german",
            SettingsKey.UPDATE_INTERVAL_MS.value: 2000,
            SettingsKey.CUSTOM_LABELS.value: {},
        }
        return SettingsManager(settings_path, defaults)

    def test_import_settings_restores_old_state_when_save_fails(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        manager = self._make_manager(temp_dir.name)
        import_path = Path(temp_dir.name) / "import.json"
        import_path.write_text('{"language": "english"}', encoding="utf-8")
        old_settings = manager.get_all_settings()

        with patch.object(manager, "save_settings", return_value=False):
            result = manager.import_settings(import_path)

        self.assertFalse(result)
        self.assertEqual(manager.get_all_settings(), old_settings)

    def test_import_settings_filters_unknown_and_incompatible_values(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        manager = self._make_manager(temp_dir.name)
        import_path = Path(temp_dir.name) / "import.json"
        import_path.write_text(
            '{"language": "english", "update_interval_ms": "fast", "evil": 1, "show_storage_temp_disk0": true}',
            encoding="utf-8",
        )

        result = manager.import_settings(import_path)

        self.assertTrue(result)
        self.assertEqual(manager.get_setting(SettingsKey.LANGUAGE.value), "english")
        self.assertEqual(manager.get_setting(SettingsKey.UPDATE_INTERVAL_MS.value), 2000)
        self.assertIsNone(manager.get_setting("evil"))
        self.assertTrue(manager.get_setting("show_storage_temp_disk0"))

    def test_export_settings_returns_false_when_atomic_write_fails(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        manager = self._make_manager(temp_dir.name)

        with patch("hanluku_system_monitor.utils.settings_manager.save_atomic", return_value=False):
            result = manager.export_settings(Path(temp_dir.name) / "export.json")

        self.assertFalse(result)

    def test_reset_to_defaults_restores_old_state_when_save_fails(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        manager = self._make_manager(temp_dir.name)
        manager.set_setting(SettingsKey.LANGUAGE.value, "english")
        old_settings = manager.get_all_settings()

        with patch.object(manager, "save_settings", return_value=False):
            result = manager.reset_to_defaults()

        self.assertFalse(result)
        self.assertEqual(manager.get_all_settings(), old_settings)



class AppContextRegressionTests(unittest.TestCase):
    def test_initialize_selected_hardware_applies_saved_identifiers(self):
        calls = []
        context = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: {
                    SettingsKey.SELECTED_CPU_IDENTIFIER.value: "cpu-id",
                    SettingsKey.SELECTED_GPU_IDENTIFIER.value: "gpu-id",
                }.get(key, default)
            ),
            hardware_manager=SimpleNamespace(
                apply_hardware_selection=lambda cpu_id, gpu_id: (
                    calls.append((cpu_id, gpu_id))
                    or HardwareSelectionState(cpu_identifier=cpu_id, gpu_identifier=gpu_id)
                ),
            ),
        )

        AppContext._initialize_selected_hardware(context)

        self.assertEqual(calls, [("cpu-id", "gpu-id")])

    def test_initialize_selected_hardware_persists_resolved_fallback_identifiers(self):
        events = []
        context = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: {
                    SettingsKey.SELECTED_CPU_IDENTIFIER.value: "missing-cpu",
                    SettingsKey.SELECTED_GPU_IDENTIFIER.value: "missing-gpu",
                }.get(key, default),
                set_setting=lambda key, value: events.append((key, value)),
            ),
            hardware_manager=SimpleNamespace(
                apply_hardware_selection=lambda cpu_id, gpu_id: HardwareSelectionState(
                    cpu_identifier="cpu0",
                    gpu_identifier="gpu0",
                )
            ),
        )

        AppContext._initialize_selected_hardware(context)

        self.assertEqual(
            events,
            [
                (SettingsKey.SELECTED_CPU_IDENTIFIER.value, "cpu0"),
                (SettingsKey.SELECTED_GPU_IDENTIFIER.value, "gpu0"),
            ],
        )

    def test_get_pending_startup_actions_exposes_database_recovery(self):
        context = SimpleNamespace(
            history_manager=SimpleNamespace(
                has_pending_database_recovery=lambda: True,
            )
        )

        actions = AppContext.get_pending_startup_actions(context)

        self.assertEqual(actions, [StartupAction.DATABASE_RECOVERY])



class MainWindowRegressionTests(unittest.TestCase):
    def test_handle_corrupt_database_recreates_database_after_confirmation(self):
        events = []

        class FakeMessageBox:
            class Icon:
                Warning = "warning"

            class StandardButton:
                Yes = 1
                No = 2

            def __init__(self, parent=None):
                self.parent = parent

            def setIcon(self, icon):
                events.append(("icon", icon))

            def setWindowTitle(self, title):
                events.append(("title", title))

            def setText(self, text):
                events.append(("text", text))

            def setInformativeText(self, text):
                events.append(("info", text))

            def setStandardButtons(self, buttons):
                events.append(("buttons", buttons))

            def setDefaultButton(self, button):
                events.append(("default", button))

            def exec(self):
                return self.StandardButton.Yes

            @staticmethod
            def information(parent, title, text):
                events.append(("information", title, text))

            @staticmethod
            def critical(parent, title, text):
                events.append(("critical", title, text))

        monitor = SimpleNamespace(
            history_manager=SimpleNamespace(
                consume_database_recovery_request=lambda: True,
                recreate_database=lambda: events.append("recreate") or True,
            ),
            translator=SimpleNamespace(translate=lambda key, **kwargs: key),
        )

        with patch("hanluku_system_monitor.core.main_window.QMessageBox", FakeMessageBox):
            SystemMonitor.handle_corrupt_database(monitor)

        self.assertIn("recreate", events)
        self.assertIn(("information", "dlg_db_recreated_title", "dlg_db_recreated_text"), events)

    def test_on_setting_changed_queues_non_interval_updates(self):
        queued_updates = []
        dummy = SimpleNamespace(
            worker=SimpleNamespace(queue_setting_update=lambda key, value: queued_updates.append((key, value))),
            restart_worker_thread=lambda: queued_updates.append("restart"),
        )

        SystemMonitor.on_setting_changed(dummy, "show_cpu", False)

        self.assertEqual(queued_updates, [("show_cpu", False)])

    def test_on_setting_changed_restarts_interval_without_queueing(self):
        queued_updates = []
        restarts = []
        dummy = SimpleNamespace(
            worker=SimpleNamespace(queue_setting_update=lambda key, value: queued_updates.append((key, value))),
            restart_worker_thread=lambda: restarts.append(True),
        )

        SystemMonitor.on_setting_changed(dummy, SettingsKey.UPDATE_INTERVAL_MS.value, 5000)

        self.assertEqual(queued_updates, [])
        self.assertEqual(restarts, [True])

    def test_refresh_no_tray_fallback_texts_updates_control_window_labels(self):
        title_updates = []
        info_updates = []
        button_updates = []
        translations = {
            "no_tray_window_title": "Fallback Window",
            "no_tray_window_info": "No tray available",
            "no_tray_button_toggle_widgets": "Toggle Widgets",
            "menu_help": "Help",
            "menu_quit": "Quit",
        }
        dummy = SimpleNamespace(
            no_tray_fallback_active=True,
            translator=SimpleNamespace(translate=lambda key, **kwargs: translations[key]),
            setWindowTitle=lambda title: title_updates.append(title),
            _no_tray_info_label=SimpleNamespace(setText=lambda text: info_updates.append(text)),
            _no_tray_toggle_button=SimpleNamespace(setText=lambda text: button_updates.append(("toggle", text))),
            _no_tray_help_button=SimpleNamespace(setText=lambda text: button_updates.append(("help", text))),
            _no_tray_exit_button=SimpleNamespace(setText=lambda text: button_updates.append(("quit", text))),
        )

        SystemMonitor._refresh_no_tray_fallback_texts(dummy)

        self.assertEqual(title_updates, ["Fallback Window"])
        self.assertEqual(info_updates, ["No tray available"])
        self.assertEqual(
            button_updates,
            [("toggle", "Toggle Widgets"), ("help", "Help"), ("quit", "Quit")],
        )

    def test_close_event_without_tray_schedules_clean_shutdown(self):
        calls = []

        class DummyEvent:
            def __init__(self):
                self.ignored = False
                self.accepted = False

            def ignore(self):
                self.ignored = True

            def accept(self):
                self.accepted = True

        dummy = SimpleNamespace(
            _is_shutting_down=False,
            no_tray_fallback_active=True,
            quit_app=lambda: calls.append("quit"),
            hide=lambda: calls.append("hide"),
        )
        event = DummyEvent()

        with patch("hanluku_system_monitor.core.main_window.QTimer.singleShot", lambda delay, func: func()):
            SystemMonitor.closeEvent(dummy, event)

        self.assertTrue(event.ignored)
        self.assertFalse(event.accepted)
        self.assertEqual(calls, ["quit"])



class SettingsManagerRegressionTests(unittest.TestCase):
    def _make_manager(self, default_settings=None):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        settings_path = f"{temp_dir.name}/settings.json"
        defaults = default_settings or {
            SettingsKey.METRIC_ORDER.value: ["cpu"],
            SettingsKey.CUSTOM_SENSORS.value: {
                "sensor0": {"enabled": True, "color": "#fff"}
            },
        }
        return SettingsManager(settings_path, defaults)

    def test_get_all_settings_returns_deep_copy(self):
        manager = self._make_manager()

        settings = manager.get_all_settings()
        settings[SettingsKey.METRIC_ORDER.value].append("gpu")
        settings[SettingsKey.CUSTOM_SENSORS.value]["sensor0"]["enabled"] = False

        self.assertEqual(
            manager.get_setting(SettingsKey.METRIC_ORDER.value),
            ["cpu"],
        )
        self.assertTrue(
            manager.get_setting(SettingsKey.CUSTOM_SENSORS.value)["sensor0"]["enabled"]
        )

    def test_set_setting_stores_deep_copy_of_mutable_values(self):
        manager = self._make_manager()
        custom_sensors = {"sensor0": {"enabled": True, "color": "#fff"}}

        manager.set_setting(SettingsKey.CUSTOM_SENSORS.value, custom_sensors, save_immediately=False)
        custom_sensors["sensor0"]["enabled"] = False

        self.assertTrue(
            manager.get_setting(SettingsKey.CUSTOM_SENSORS.value)["sensor0"]["enabled"]
        )

    def test_get_settings_by_keys_returns_detached_values(self):
        manager = self._make_manager()

        grouped = manager.get_settings_by_keys(
            [SettingsKey.METRIC_ORDER.value, SettingsKey.CUSTOM_SENSORS.value]
        )
        grouped[SettingsKey.METRIC_ORDER.value].append("gpu")
        grouped[SettingsKey.CUSTOM_SENSORS.value]["sensor0"]["color"] = "#000"

        self.assertEqual(
            manager.get_setting(SettingsKey.METRIC_ORDER.value),
            ["cpu"],
        )
        self.assertEqual(
            manager.get_setting(SettingsKey.CUSTOM_SENSORS.value)["sensor0"]["color"],
            "#fff",
        )



