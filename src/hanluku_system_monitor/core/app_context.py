# core/app_context.py
import logging
from copy import deepcopy
from enum import Enum
from typing import Callable, Optional
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from hanluku_system_monitor.utils.settings_manager import SettingsManager
from hanluku_system_monitor.config import default_values
from hanluku_system_monitor.config.config import reconfigure_logging
from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.core.translation_manager import TranslationManager
from hanluku_system_monitor.core.hardware_manager import HardwareManager
from hanluku_system_monitor.core.monitor_manager import MonitorManager
from hanluku_system_monitor.core.data_handler import DataHandler
from hanluku_system_monitor.monitoring.history_manager import HistoryManager


class StartupAction(Enum):
    DATABASE_RECOVERY = "database_recovery"


class AppContext(QObject):
    """
    Ein zentraler Kontext, der als Service-Container für die Hauptkomponenten
    der Anwendung dient. Er initialisiert und verwaltet die Lebenszyklen
    der Manager, um eine lose Kopplung zu gewährleisten.
    """

    language_changed = Signal(str)

    def __init__(
        self,
        config_dir: Path,
        status_callback: Optional[Callable[[str], None]] = None,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.config_dir = config_dir
        self._status_callback = status_callback
        self._latest_monitor_data: dict = {}

        self._report_status("Einstellungen werden geladen...")
        settings_file = self.config_dir / 'settings.json'
        self.settings_manager = SettingsManager(settings_file, default_values.DEFAULT_SETTINGS_BASE)
        logging.info("SettingsManager für '%s' initialisiert.", settings_file)

        self._report_status("Logging wird konfiguriert...")
        reconfigure_logging(self.settings_manager.get_all_settings())

        self._report_status("Sprache wird vorbereitet...")
        self.translator = TranslationManager()

        self._report_status("Hardwarebibliotheken werden vorbereitet...")
        self.hardware_manager = HardwareManager(status_callback=self._report_status)

        self._report_status("Hardware-Auswahl wird übernommen...")
        self._initialize_selected_hardware()

        self._report_status("Gespeicherte Sensoren werden abgeglichen...")
        self.settings_manager.reconcile_custom_sensor_compatibility(
            self.hardware_manager.catalog,
        )

        self._report_status("Monitor-Konfiguration wird geladen...")
        self.monitor_manager = MonitorManager()

        self._report_status("Monitoring-Verlauf wird initialisiert...")
        self.history_manager = HistoryManager(self.settings_manager, self.config_dir, self)

        self._report_status("Spracheinstellungen werden angewendet...")
        current_lang = self.settings_manager.get_setting(SettingsKey.LANGUAGE.value, "german")
        self.translator.set_language(current_lang)

        self._report_status("Datenverarbeitung wird vorbereitet...")
        self.data_handler = DataHandler(self)

        self._connect_signals()
        self._report_status("Anwendungskomponenten sind bereit...")
        logging.info("AppContext vollständig initialisiert.")

    def _report_status(self, text: str) -> None:
        if not self._status_callback:
            return
        try:
            self._status_callback(text)
        except Exception:
            logging.debug("Startup-Status konnte nicht aktualisiert werden.", exc_info=True)

    def _connect_signals(self):
        """Verbindet Signale zwischen den Managern, um die Entkopplung zu fördern."""
        self.settings_manager.setting_changed.connect(self._on_setting_changed)
        self.settings_manager.setting_changed.connect(self.data_handler.on_setting_changed)
        logging.debug("Signale im AppContext verbunden.")

    def _initialize_selected_hardware(self):
        """Aktiviert die in den Einstellungen gespeicherten CPU- und GPU-Sensoren beim Start."""
        selected_cpu = self.settings_manager.get_setting(SettingsKey.SELECTED_CPU_IDENTIFIER.value, "auto")
        selected_gpu = self.settings_manager.get_setting(SettingsKey.SELECTED_GPU_IDENTIFIER.value, "auto")
        resolved_selection = self.hardware_manager.apply_hardware_selection(selected_cpu, selected_gpu)

        if resolved_selection.cpu_identifier != selected_cpu:
            self.settings_manager.set_setting(
                SettingsKey.SELECTED_CPU_IDENTIFIER.value,
                resolved_selection.cpu_identifier,
            )
        if resolved_selection.gpu_identifier != selected_gpu:
            self.settings_manager.set_setting(
                SettingsKey.SELECTED_GPU_IDENTIFIER.value,
                resolved_selection.gpu_identifier,
            )

    def _on_setting_changed(self, key: str, value):
        """Reagiert auf spezifische Einstellungsänderungen."""
        if key == SettingsKey.LANGUAGE.value:
            self.translator.set_language(value)
            self.language_changed.emit(value)
            logging.info("Sprache über Signal auf '%s' geändert.", value)
        elif key in [
            SettingsKey.LOG_MAX_SIZE_MB.value,
            SettingsKey.LOG_BACKUP_COUNT.value,
            SettingsKey.LOG_LEVEL.value,
        ]:
            reconfigure_logging(self.settings_manager.get_all_settings())
        elif key == SettingsKey.CUSTOM_SENSORS.value:
            self.settings_manager.reconcile_custom_sensor_compatibility(
                self.hardware_manager.catalog,
            )

    def get_settings(self) -> dict:
        """Gibt eine Kopie der aktuellen Einstellungen zurück."""
        return self.settings_manager.get_all_settings()

    def set_latest_monitor_data(self, data: dict):
        """Speichert den zuletzt empfangenen Snapshot aus dem Monitoring-Worker."""
        self._latest_monitor_data = data or {}
        if history := getattr(self, 'history_manager', None):
            history.observe_snapshot(self._latest_monitor_data)

    def get_latest_monitor_data(self) -> dict:
        """Gibt einen Snapshot der zuletzt empfangenen Monitoring-Daten zurück."""
        return deepcopy(self._latest_monitor_data)

    def get_pending_startup_actions(self) -> list[StartupAction]:
        """Ermittelt UI-relevante Startup-Aktionen aus dem aktuellen Manager-Zustand."""
        actions: list[StartupAction] = []
        if self.history_manager.has_pending_database_recovery():
            actions.append(StartupAction.DATABASE_RECOVERY)
        return actions
