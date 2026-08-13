# monitoring/hardware_monitor.py
import time
import logging
import threading
from typing import Dict, Any, TYPE_CHECKING

from PySide6.QtCore import QObject, Signal, Slot

from hanluku_system_monitor.monitoring.io_calculator import IOCalculator
from hanluku_system_monitor.monitoring.system_data_collector import SystemDataCollector
from hanluku_system_monitor.monitoring.sensor_manager import SensorManager
from hanluku_system_monitor.monitoring.performance_tracker import PerformanceTracker

if TYPE_CHECKING:
    from hanluku_system_monitor.core.app_context import AppContext


class HardwareMonitorWorker(QObject):
    """
    Worker-Klasse, die in einem separaten Thread läuft, um Hardware-Daten
    zu sammeln, ohne die UI zu blockieren.
    """
    data_updated = Signal(dict)
    health_report_updated = Signal(dict)
    sensor_error = Signal(str, str)
    memory_warning = Signal(dict, float)

    def __init__(self, context: "AppContext", interval_ms: int):
        super().__init__()
        self.context = context
        self.settings = context.get_settings()
        
        self._is_running = True
        self._stop_event = threading.Event()
        self._pending_settings_lock = threading.Lock()
        self._pending_settings: dict[str, Any] = {}
        self.sleep_duration_sec = interval_ms / 1000.0
        
        # Manager-Instanzen aus dem Kontext holen
        self.hardware_available = context.hardware_manager.hardware_available
        self.sensor_manager = SensorManager(context.hardware_manager, self.settings)
        self.system_collector = SystemDataCollector(self.settings)
        self.io_calculator = IOCalculator(self.settings)
        # KORREKTUR: Übergibt den SettingsManager, damit der Tracker speichern kann
        self.performance_tracker = PerformanceTracker(context.settings_manager)
        
        self.consecutive_errors = 0
        self.max_consecutive_errors = 5
        self.performance_log_interval = 100
        
        logging.info(
            "HardwareMonitorWorker initialisiert - Provider: %s, Sensoren: %s, Intervall: %ss",
            context.hardware_manager.provider_name,
            self.hardware_available,
            self.sleep_duration_sec,
        )

    def queue_setting_update(self, key: str, value: Any):
        """Merkt Änderungen thread-sicher vor, damit der Worker sie selbst anwenden kann."""
        with self._pending_settings_lock:
            self._pending_settings[key] = value

    def _consume_pending_setting_updates(self):
        """Wendet vorgemerkte Settings gesammelt im Worker-Thread an."""
        with self._pending_settings_lock:
            if not self._pending_settings:
                return
            pending = dict(self._pending_settings)
            self._pending_settings.clear()

        for key, value in pending.items():
            self.update_setting(key, value)

    @Slot(str, object)
    def update_setting(self, key: str, value: Any):
        """Aktualisiert Einstellungen in allen relevanten Managern."""
        self.settings[key] = value
        
        # Propagiere die Einstellung an alle Manager
        self.sensor_manager.update_settings(key, value)
        self.system_collector.update_settings(key, value)
        self.io_calculator.update_settings(key, value)
        self.performance_tracker.update_settings(key, value)
        
        if key == 'update_interval_ms':
            self.sleep_duration_sec = value / 1000.0

    def run(self):
        """Die Hauptschleife des Worker-Threads."""
        logging.info("Hardware Monitor Worker startet...")
        
        prev_time = time.time()

        while not self._stop_event.is_set():
            start_time = time.time()
            try:
                self._consume_pending_setting_updates()
                current_time = time.time()
                elapsed = max(0.1, current_time - prev_time)
                prev_time = current_time

                all_data = {}

                all_data.update(self.system_collector.collect_all())
                all_data.update(self.io_calculator.calculate_all(elapsed))
                
                if self.hardware_available:
                    all_data.update(self.sensor_manager.read_all_sensors())
                
                self.data_updated.emit(all_data)
                self.consecutive_errors = 0
                
                # Performance und Speicher überwachen
                self.performance_tracker.track_update_performance(time.time() - start_time)
                if memory_mb := self.performance_tracker.check_memory_usage():
                    for warning in self.performance_tracker.consume_pending_memory_warnings():
                        self.memory_warning.emit(warning, memory_mb)

                self.health_report_updated.emit(self.get_health_report())
                
                stats = self.performance_tracker.get_performance_stats()
                if stats['update_count'] > 0 and stats['update_count'] % self.performance_log_interval == 0:
                    logging.info(f"Performance: Avg={stats['avg_update_time_ms']:.1f}ms, Max={stats['max_update_time_ms']:.1f}ms")
                    
                remaining_sleep = max(0, self.sleep_duration_sec - (time.time() - start_time))
                if self._stop_event.wait(remaining_sleep):
                    break

            except Exception:
                self.consecutive_errors += 1
                logging.exception(f"Fehler in Worker-Schleife (Fehler #{self.consecutive_errors})")
                if self.consecutive_errors >= self.max_consecutive_errors:
                    logging.critical("Maximale Anzahl aufeinanderfolgender Fehler erreicht. Worker wird gestoppt.")
                    self.sensor_error.emit("Kritisch", "Worker wegen wiederholter Fehler gestoppt.")
                    self._stop_event.set()
                    break
                if self._stop_event.wait(2.0):
                    break
        
        self._is_running = False
        logging.info("Hardware Monitor Worker beendet.")

    def stop(self):
        """Stoppt den Worker sicher."""
        self._is_running = False
        self._stop_event.set()

    def get_health_report(self) -> Dict[str, Any]:
        """Sammelt Gesundheitsberichte von allen Managern."""
        return {
            'worker_status': {
                'is_running': self._is_running,
                'consecutive_errors': self.consecutive_errors,
            },
            'performance_tracker': self.performance_tracker.get_health_report(),
            'sensor_manager': self.sensor_manager.get_sensor_health_report(),
        }
