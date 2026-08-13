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


class HistoryManagerRegressionTests(unittest.TestCase):
    def _make_settings_manager(self, config_dir):
        settings_path = Path(config_dir) / "settings.json"
        defaults = {
            SettingsKey.MONITORING_ENABLED.value: False,
            SettingsKey.MONITORING_INTERVAL_SEC.value: 60,
            SettingsKey.MONITORING_MAX_DURATION_HOURS.value: 24,
            SettingsKey.MONITORING_MAX_FILE_SIZE_MB.value: 100,
            SettingsKey.CUSTOM_SENSORS.value: {},
        }
        return SettingsManager(settings_path, defaults)

    def test_get_data_for_metrics_does_not_mutate_metric_keys(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute(
            "CREATE TABLE history (timestamp REAL, metric_key TEXT, value REAL, PRIMARY KEY (timestamp, metric_key))"
        )
        conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (time.time(), "cpu", 42.0),
        )
        conn.commit()

        dummy = SimpleNamespace(conn=conn)
        metric_keys = ["cpu"]

        data = HistoryManager.get_data_for_metrics(dummy, metric_keys, hours_ago=1)

        self.assertEqual(metric_keys, ["cpu"])
        self.assertEqual(len(data["cpu"]), 1)

    def test_corrupt_database_sets_pending_recovery_and_recreate_database_recovers(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_dir = Path(temp_dir.name)
        db_path = config_dir / HistoryManager.DB_NAME
        with open(db_path, "wb") as corrupt_db:
            corrupt_db.write(b"not a sqlite database")

        history_manager = HistoryManager(
            self._make_settings_manager(config_dir),
            config_dir=config_dir,
            context=SimpleNamespace(),
        )
        self.addCleanup(history_manager.shutdown)

        self.assertTrue(history_manager.pending_database_recovery)
        self.assertIsNone(history_manager.conn)
        self.assertTrue(history_manager.consume_database_recovery_request())
        self.assertFalse(history_manager.consume_database_recovery_request())
        self.assertTrue(history_manager.recreate_database())
        self.assertFalse(history_manager.pending_database_recovery)
        self.assertIsNotNone(history_manager.conn)

        cursor = history_manager.conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'history'"
        )
        self.assertEqual(cursor.fetchone()[0], "history")

    def test_collect_data_point_skips_invalid_values_and_persists_valid_ones(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_dir = Path(temp_dir.name)
        settings_manager = self._make_settings_manager(config_dir)
        settings_manager.set_setting(
            SettingsKey.CUSTOM_SENSORS.value,
            {
                "sensor0": {"enabled": True, "identifier": "valid-custom"},
                "sensor1": {"enabled": True},
            },
        )
        payload = {
            "cpu_percent": 42.0,
            "cpu_temp": "bad-temp",
            "storage_temps": [
                {"key": "disk0", "temp": "bad-storage"},
                {"key": "disk1", "temp": 33.5},
                {"temp": 50},
                "bad-item",
            ],
            "custom_sensors": {
                "valid-custom": "bad-custom",
                "other-custom": 99,
            },
        }
        history_manager = HistoryManager(
            settings_manager,
            config_dir=config_dir,
            context=SimpleNamespace(get_latest_monitor_data=lambda: payload),
        )
        self.addCleanup(history_manager.shutdown)

        history_manager._collect_data_point()

        data = history_manager.get_data_for_metrics(
            ["cpu", "storage_temp_disk1", "custom_sensor0"],
            hours_ago=None,
        )

        self.assertEqual(len(data["cpu"]), 1)
        self.assertEqual(data["cpu"][0][1], 42.0)
        self.assertEqual(len(data["storage_temp_disk1"]), 1)
        self.assertEqual(data["storage_temp_disk1"][0][1], 33.5)
        self.assertEqual(data["custom_sensor0"], [])

    def test_get_session_stats_can_filter_by_hours(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.execute(
            "CREATE TABLE history (timestamp REAL, metric_key TEXT, value REAL, PRIMARY KEY (timestamp, metric_key))"
        )
        now = time.time()
        conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 7200, "cpu", 10.0),
        )
        conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 600, "cpu", 20.0),
        )
        conn.commit()

        dummy = SimpleNamespace(conn=conn)

        recent_stats = HistoryManager.get_session_stats(dummy, "cpu", hours_ago=1)
        all_stats = HistoryManager.get_session_stats(dummy, "cpu", hours_ago=None)

        self.assertEqual(recent_stats, {"min": 20.0, "max": 20.0, "avg": 20.0})
        self.assertEqual(all_stats, {"min": 10.0, "max": 20.0, "avg": 15.0})

    def test_request_prune_runs_asynchronously_and_removes_expired_rows(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_dir = Path(temp_dir.name)
        history_manager = HistoryManager(
            self._make_settings_manager(config_dir),
            config_dir=config_dir,
            context=SimpleNamespace(),
        )
        self.addCleanup(history_manager.shutdown)

        now = time.time()
        history_manager.conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 7200, "cpu", 10.0),
        )
        history_manager.conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 60, "cpu", 20.0),
        )
        history_manager.conn.commit()
        history_manager.max_duration_hours = 1

        history_manager._request_prune(now=now, force=True)

        deadline = time.time() + 2.0
        while time.time() < deadline:
            rows = history_manager.get_data_for_metrics(["cpu"], hours_ago=None)["cpu"]
            if len(rows) == 1:
                break
            time.sleep(0.05)

        rows = history_manager.get_data_for_metrics(["cpu"], hours_ago=None)["cpu"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 20.0)

    def test_shutdown_releases_database_file_after_queued_prune(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_dir = Path(temp_dir.name)
        history_manager = HistoryManager(
            self._make_settings_manager(config_dir),
            config_dir=config_dir,
            context=SimpleNamespace(),
        )

        now = time.time()
        history_manager.conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 7200, "cpu", 10.0),
        )
        history_manager.conn.commit()
        db_path = config_dir / HistoryManager.DB_NAME

        history_manager._request_prune(now=now, force=True)
        history_manager.shutdown(wait=True)

        db_path.unlink()
        self.assertFalse(db_path.exists())

    def test_recreate_database_waits_for_pending_prune(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        config_dir = Path(temp_dir.name)
        history_manager = HistoryManager(
            self._make_settings_manager(config_dir),
            config_dir=config_dir,
            context=SimpleNamespace(),
        )
        self.addCleanup(history_manager.shutdown)

        now = time.time()
        history_manager.conn.execute(
            "INSERT INTO history (timestamp, metric_key, value) VALUES (?, ?, ?)",
            (now - 7200, "cpu", 10.0),
        )
        history_manager.conn.commit()

        history_manager._request_prune(now=now, force=True)

        self.assertTrue(history_manager.recreate_database())

        cursor = history_manager.conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'history'"
        )
        self.assertEqual(cursor.fetchone()[0], "history")



class HardwareMonitorWorkerRegressionTests(unittest.TestCase):
    class DummySettingsManager:
        def get_all_settings(self):
            return {}

        def get_setting(self, key, default=None):
            return default

    class DummyManager:
        def __init__(self):
            self.updates = []

        def update_settings(self, key, value):
            self.updates.append((key, value))

    class DummySensorManager(DummyManager):
        def read_all_sensors(self):
            return {}

        def get_sensor_health_report(self):
            return {}

    class DummyCollector(DummyManager):
        def collect_all(self):
            return {}

    class DummyIOCalculator(DummyManager):
        def calculate_all(self, elapsed):
            return {}

    class DummyPerformanceTracker(DummyManager):
        def track_update_performance(self, duration):
            return None

        def check_memory_usage(self):
            return None

        def consume_pending_memory_warnings(self):
            return []

        def get_health_report(self):
            return {}

        def get_performance_stats(self):
            return {"update_count": 0, "avg_update_time_ms": 0.0, "max_update_time_ms": 0.0}

    def _make_worker(self, interval_ms=1000):
        sensor_manager = self.DummySensorManager()
        collector = self.DummyCollector()
        io_calculator = self.DummyIOCalculator()
        performance_tracker = self.DummyPerformanceTracker()
        context = SimpleNamespace(
            get_settings=lambda: {},
            hardware_manager=SimpleNamespace(
                hardware_available=False,
                provider_name="fake",
            ),
            settings_manager=self.DummySettingsManager(),
        )

        with patch("hanluku_system_monitor.monitoring.hardware_monitor.SensorManager", return_value=sensor_manager), \
             patch("hanluku_system_monitor.monitoring.hardware_monitor.SystemDataCollector", return_value=collector), \
             patch("hanluku_system_monitor.monitoring.hardware_monitor.IOCalculator", return_value=io_calculator), \
             patch("hanluku_system_monitor.monitoring.hardware_monitor.PerformanceTracker", return_value=performance_tracker):
            worker = HardwareMonitorWorker(context, interval_ms)

        return worker, sensor_manager, collector, io_calculator, performance_tracker

    def test_queued_setting_updates_are_applied_inside_worker(self):
        worker, sensor_manager, collector, io_calculator, performance_tracker = self._make_worker()

        worker.queue_setting_update("disk_usage_drive", "Disk0")
        worker._consume_pending_setting_updates()

        self.assertEqual(worker.settings["disk_usage_drive"], "Disk0")
        self.assertEqual(sensor_manager.updates, [("disk_usage_drive", "Disk0")])
        self.assertEqual(collector.updates, [("disk_usage_drive", "Disk0")])
        self.assertEqual(io_calculator.updates, [("disk_usage_drive", "Disk0")])
        self.assertEqual(performance_tracker.updates, [("disk_usage_drive", "Disk0")])

    def test_stop_interrupts_long_wait_promptly(self):
        worker, *_ = self._make_worker(interval_ms=10000)

        thread = threading.Thread(target=worker.run)
        thread.start()
        self.addCleanup(lambda: thread.join(1.0) if thread.is_alive() else None)

        time.sleep(0.05)
        worker.stop()
        thread.join(1.0)

        self.assertFalse(thread.is_alive())



class DataHandlerRegressionTests(unittest.TestCase):
    class DummySettingsManager:
        def __init__(self, settings):
            self.settings = dict(settings)

        def get_setting(self, key, default=None):
            return self.settings.get(key, default)

    def _make_handler(self, settings=None):
        settings = settings or {
            SettingsKey.CUSTOM_SENSORS.value: {},
            SettingsKey.TEMPERATURE_UNIT.value: "C",
            SettingsKey.VALUE_FORMAT.value: ValueFormat.DECIMAL.value,
            SettingsKey.NETWORK_UNIT.value: "MBit/s",
            SettingsKey.NETWORK_DISPLAY_MODE.value: DisplayMode.BOTH.value,
        }
        context = SimpleNamespace(
            translator=SimpleNamespace(translate=lambda key, **kwargs: key),
            settings_manager=self.DummySettingsManager(settings),
            hardware_manager=SimpleNamespace(storage_sensors=[]),
        )
        return DataHandler(context)

    def test_temperature_format_uses_clean_degree_symbol(self):
        handler = self._make_handler()

        value = handler._format_value(
            {"format": "{value:.0f}{unit}", "unit_setting": SettingsKey.TEMPERATURE_UNIT},
            42.0,
        )

        self.assertEqual(value, "42°C")

    def test_network_format_uses_clean_arrow_symbols(self):
        handler = self._make_handler()

        text, _ = handler._format_network({"net_up_mbps": 10.0, "net_down_mbps": 20.0})

        self.assertIn("▲", text)
        self.assertIn("▼", text)
        self.assertNotIn("â", text)



class PerformanceTrackerRegressionTests(unittest.TestCase):
    class DummySettingsManager:
        def __init__(self, settings):
            self.settings = dict(settings)

        def get_all_settings(self):
            return dict(self.settings)

        def get_setting(self, key, default=None):
            return self.settings.get(key, default)

        def set_setting(self, key, value, save_immediately=True):
            self.settings[key] = value

        def update_settings(self, updates, save_immediately=True):
            self.settings.update(updates)

    @staticmethod
    def _base_perf_settings():
        return {
            SettingsKey.PERF_MEM_THRESHOLD_MB.value: 50,
            SettingsKey.PERF_MEM_CHECK_INTERVAL_SEC.value: 60,
            SettingsKey.PERF_MEM_TREND_THRESHOLD_MB.value: 10,
            SettingsKey.PERF_SLOW_UPDATE_THRESHOLD_SEC.value: 5,
            SettingsKey.PERF_GC_THRESHOLD_UPDATES.value: 50,
            SettingsKey.PERF_MEM_BASELINE_MB.value: 0.0,
            SettingsKey.PERF_MEM_BASELINE_PROCESS_PID.value: None,
            SettingsKey.PERF_MEM_BASELINE_PROCESS_START_TIME.value: None,
        }

    def test_initialize_baseline_discards_stale_process_baseline(self):
        settings = self._base_perf_settings()
        settings[SettingsKey.PERF_MEM_BASELINE_MB.value] = 123.4
        settings[SettingsKey.PERF_MEM_BASELINE_PROCESS_PID.value] = 99999
        settings[SettingsKey.PERF_MEM_BASELINE_PROCESS_START_TIME.value] = 111.0
        settings_manager = self.DummySettingsManager(settings)

        fake_process = SimpleNamespace(
            pid=4242,
            create_time=lambda: 222.0,
            memory_info=lambda: SimpleNamespace(rss=150 * 1024 * 1024),
        )

        with patch("hanluku_system_monitor.monitoring.performance_tracker.psutil.Process", return_value=fake_process):
            tracker = PerformanceTracker(settings_manager)

        self.assertEqual(tracker._baseline_memory, 150.0)
        self.assertEqual(tracker._memory_samples[-1]["memory_mb"], 150.0)
        self.assertEqual(
            settings_manager.get_setting(SettingsKey.PERF_MEM_BASELINE_PROCESS_PID.value),
            4242,
        )
        self.assertEqual(
            settings_manager.get_setting(SettingsKey.PERF_MEM_BASELINE_PROCESS_START_TIME.value),
            222.0,
        )

    def test_memory_warnings_are_deduplicated_until_condition_clears(self):
        settings_manager = self.DummySettingsManager(self._base_perf_settings())

        with patch("hanluku_system_monitor.monitoring.performance_tracker.psutil.Process") as mock_process:
            mock_process.return_value = SimpleNamespace(
                pid=4242,
                create_time=lambda: 222.0,
                memory_info=lambda: SimpleNamespace(rss=100 * 1024 * 1024),
            )
            tracker = PerformanceTracker(settings_manager)

        tracker._baseline_memory = 100.0
        tracker._memory_samples = [{"timestamp": i, "memory_mb": 100.0} for i in range(10)]
        tracker._memory_warnings.clear()
        tracker._pending_memory_warnings.clear()
        tracker._active_memory_warning_keys.clear()

        tracker._check_for_memory_leaks(160.0)
        tracker._check_for_memory_leaks(160.0)
        tracker._check_for_memory_leaks(160.0)

        self.assertEqual(len(tracker._memory_warnings), 1)
        self.assertEqual(
            [warning["key"] for warning in tracker.consume_pending_memory_warnings()],
            ["perf_warning_mem_increase"],
        )
        self.assertEqual(tracker.consume_pending_memory_warnings(), [])

        tracker._check_for_memory_leaks(120.0)
        tracker._check_for_memory_leaks(170.0)

        self.assertEqual(len(tracker._memory_warnings), 2)
        self.assertEqual(
            [warning["key"] for warning in tracker.consume_pending_memory_warnings()],
            ["perf_warning_mem_increase"],
        )

    def test_reset_memory_baseline_succeeds_when_old_baseline_is_missing(self):
        settings_manager = self.DummySettingsManager(self._base_perf_settings())

        with patch("hanluku_system_monitor.monitoring.performance_tracker.psutil.Process") as mock_process:
            mock_process.return_value = SimpleNamespace(
                pid=4242,
                create_time=lambda: 222.0,
                memory_info=lambda: SimpleNamespace(rss=100 * 1024 * 1024),
            )
            tracker = PerformanceTracker(settings_manager)

        tracker._baseline_memory = None

        self.assertTrue(tracker.reset_memory_baseline(150.0))
        self.assertEqual(tracker._baseline_memory, 150.0)
        self.assertEqual(len(tracker._memory_samples), 1)
        self.assertEqual(tracker._memory_samples[0]["memory_mb"], 150.0)
        self.assertEqual(
            settings_manager.get_setting(SettingsKey.PERF_MEM_BASELINE_MB.value),
            150.0,
        )

