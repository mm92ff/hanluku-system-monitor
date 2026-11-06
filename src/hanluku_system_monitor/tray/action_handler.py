# tray/action_handler.py
from __future__ import annotations
import os
import platform
import subprocess
import logging
import shutil
import json
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Callable
from functools import partial

from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QInputDialog, QLabel,
    QMessageBox, QSlider, QVBoxLayout
)
from PySide6.QtCore import Qt, QTimer

from hanluku_system_monitor.config.config import CONFIG_DIR
from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.detachable.position_persistence import save_layout
from hanluku_system_monitor.ui.widgets.reorder_window import ReorderWindow
from hanluku_system_monitor.ui.widgets.color_management_window import ColorManagementWindow
from hanluku_system_monitor.ui.widgets.alarm_settings_window import AlarmSettingsWindow
from hanluku_system_monitor.ui.widgets.sensor_diagnosis_window import SensorDiagnosisWindow
from hanluku_system_monitor.ui.widgets.health_status_window import HealthStatusWindow
from hanluku_system_monitor.ui.widgets.label_editor_window import LabelEditorWindow
from hanluku_system_monitor.ui.widgets.performance_settings_window import PerformanceSettingsWindow
from hanluku_system_monitor.ui.widgets.misc_settings_window import MiscSettingsWindow
from hanluku_system_monitor.ui.widgets.widget_settings_window import WidgetSettingsWindow
from hanluku_system_monitor.ui.widgets.custom_sensor_management_window import CustomSensorManagementWindow
from hanluku_system_monitor.ui.widgets.help_window import HelpWindow
from hanluku_system_monitor.ui.widgets.monitoring_window import MonitoringWindow
from hanluku_system_monitor.utils.autostart import AutostartError, AutostartManager


if TYPE_CHECKING:
    from hanluku_system_monitor.core.main_window import SystemMonitor


class ActionHandler:
    """Behandelt alle Aktionen aus dem Tray-Menü und anderen UI-Elementen."""

    def __init__(self, main_window: SystemMonitor):
        self.main_win = main_window
        self.translator = main_window.translator
        self.settings_manager = main_window.settings_manager
        self.autostart_manager = AutostartManager()
        self._last_hidden_widget = None
        self._hide_notice = None

        # Instanzvariablen für Fenster, um sie wiederverwenden zu können
        self.reorder_window: Optional[ReorderWindow] = None
        self.color_management_window: Optional[ColorManagementWindow] = None
        self.alarm_settings_window: Optional[AlarmSettingsWindow] = None
        self.sensor_diagnosis_window: Optional[SensorDiagnosisWindow] = None
        self.health_status_window: Optional[HealthStatusWindow] = None
        self.label_editor_window: Optional[LabelEditorWindow] = None
        self.performance_settings_window: Optional[PerformanceSettingsWindow] = None
        self.misc_settings_window: Optional[MiscSettingsWindow] = None
        self.widget_settings_window: Optional[WidgetSettingsWindow] = None
        self.custom_sensor_management_window: Optional[CustomSensorManagementWindow] = None
        self.help_window: Optional[HelpWindow] = None
        self.monitoring_window: Optional[MonitoringWindow] = None
        self._active_layout_dialog: Optional[QDialog] = None
        self._window_registry = (
            ("reorder_window", ReorderWindow),
            ("color_management_window", ColorManagementWindow),
            ("alarm_settings_window", AlarmSettingsWindow),
            ("sensor_diagnosis_window", SensorDiagnosisWindow),
            ("health_status_window", HealthStatusWindow),
            ("label_editor_window", LabelEditorWindow),
            ("performance_settings_window", PerformanceSettingsWindow),
            ("misc_settings_window", MiscSettingsWindow),
            ("widget_settings_window", WidgetSettingsWindow),
            ("custom_sensor_management_window", CustomSensorManagementWindow),
            ("help_window", HelpWindow),
            ("monitoring_window", MonitoringWindow),
        )

    def set_autostart_enabled(self, enabled: bool) -> None:
        """Update the real per-user OS autostart entry."""
        try:
            actual_state = self.autostart_manager.set_enabled(enabled)
            if actual_state != enabled:
                raise AutostartError("The operating-system entry did not retain the requested state")
        except AutostartError as exc:
            logging.error("Autostart could not be changed: %s", exc)
            QMessageBox.critical(
                self.main_win,
                self.translator.translate("autostart_error_title"),
                self.translator.translate("autostart_error_text", error=str(exc)),
            )
            tray_manager = getattr(self.main_win, "tray_icon_manager", None)
            if tray_manager is not None:
                QTimer.singleShot(0, tray_manager.rebuild_menu)

    def show_set_width_dialog(self, metric_key: str):
        """Öffnet einen Dialog, um die Breite eines Widgets manuell einzustellen."""
        manager = self.main_win.detachable_manager
        manager.show_widget_width_adjuster(metric_key)

    def show_set_stack_width_dialog(self, metric_key: str):
        """Öffnet einen Dialog, um die Breite eines Stack-Clusters anzupassen."""
        manager = self.main_win.detachable_manager
        if not hasattr(manager, "is_horizontal_stack_group") or not manager.is_horizontal_stack_group(metric_key):
            return

        current_width = manager.get_stack_reference_width(metric_key)
        if current_width is None:
            return
        original_widths = manager.get_group_widths(metric_key)
        if not original_widths:
            return

        min_width = int(
            self.settings_manager.get_setting(SettingsKey.WIDGET_MIN_WIDTH.value, 50)
        )
        max_width = int(
            self.settings_manager.get_setting(SettingsKey.WIDGET_MAX_WIDTH.value, 2000)
        )
        if min_width > max_width:
            min_width, max_width = max_width, min_width
        max_width = max(max_width, current_width)

        new_width = self._show_stack_width_slider_dialog(
            self.translator.translate("dlg_title_set_stack_width"),
            self.translator.translate("dlg_label_set_stack_width"),
            int(current_width),
            int(min_width),
            int(max_width),
            on_value_changed=lambda value: manager.preview_stack_width(metric_key, value),
            on_cancel=lambda: manager.preview_widget_widths(original_widths),
        )
        if new_width is None:
            return

        manager.set_stack_width(metric_key, int(new_width))

    def _show_stack_width_slider_dialog(
        self,
        title: str,
        label_text: str,
        current_width: int,
        min_width: int,
        max_width: int,
        on_value_changed: Optional[Callable[[int], None]] = None,
        on_cancel: Optional[Callable[[], None]] = None,
    ) -> Optional[int]:
        dialog = QDialog(self.main_win)
        dialog.setWindowTitle(title)

        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(label_text, dialog))

        value_label = QLabel(f"{int(current_width)} px", dialog)
        layout.addWidget(value_label)

        slider = QSlider(Qt.Orientation.Horizontal, dialog)
        slider.setRange(int(min_width), int(max_width))
        slider.setValue(int(current_width))

        def _on_slider_value_changed(value: int):
            value_label.setText(f"{int(value)} px")
            if callable(on_value_changed):
                on_value_changed(int(value))

        slider.valueChanged.connect(_on_slider_value_changed)
        layout.addWidget(slider)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog,
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            if callable(on_cancel):
                on_cancel()
            return None
        return int(slider.value())


    def _show_single_instance_window(self, attr_name: str, window_class):
        """Öffnet ein Fenster und stellt sicher, dass nur eine Instanz existiert."""
        win = getattr(self, attr_name, None)
        try:
            if win and not win.isHidden():
                win.activateWindow()
                win.raise_()
                return
        except RuntimeError:
            logging.debug(f"Fenster {attr_name} C++ Objekt wurde gelöscht, erstelle neue Instanz")

        new_win = window_class(self.main_win)
        setattr(self, attr_name, new_win)
        new_win.show()
        new_win.activateWindow()
        new_win.raise_()

    def set_language(self, language_name: str):
        """Setzt die Anwendungssprache und aktualisiert die UI dynamisch ohne Neustart."""
        self.settings_manager.set_setting(SettingsKey.LANGUAGE.value, language_name)
        logging.info(f"Sprache dynamisch zu '{language_name}' gewechselt.")

    def refresh_open_windows_for_language_change(self):
        """Aktualisiert offene Fenster nach einem Sprachwechsel."""
        for attr_name, window_class in self._window_registry:
            self._refresh_window_for_language_change(attr_name, window_class)

    def _refresh_window_for_language_change(self, attr_name: str, window_class):
        win = getattr(self, attr_name, None)
        if win is None:
            return

        try:
            if win.isHidden():
                setattr(self, attr_name, None)
                return
        except RuntimeError:
            setattr(self, attr_name, None)
            return

        if hasattr(win, "retranslate_ui"):
            try:
                win.retranslate_ui()
            except Exception:
                logging.exception("Fehler beim Aktualisieren von %s nach Sprachwechsel.", attr_name)
            return

        state = None
        try:
            if hasattr(win, "export_language_refresh_state"):
                state = win.export_language_refresh_state()
            geometry = win.saveGeometry()
            was_maximized = win.isMaximized()
        except RuntimeError:
            setattr(self, attr_name, None)
            return

        try:
            win.close()
        except Exception:
            logging.exception("Fehler beim Schliessen von %s waehrend Sprachwechsel.", attr_name)

        new_win = window_class(self.main_win)
        setattr(self, attr_name, new_win)

        if state is not None and hasattr(new_win, "apply_language_refresh_state"):
            try:
                new_win.apply_language_refresh_state(state)
            except Exception:
                logging.exception("Fehler beim Wiederherstellen von %s nach Sprachwechsel.", attr_name)

        new_win.restoreGeometry(geometry)
        if was_maximized:
            new_win.showMaximized()
        else:
            new_win.show()
        new_win.activateWindow()
        new_win.raise_()

    # Layout-Management
    def prompt_and_save_layout(self):
        dialog = QInputDialog(self.main_win)
        dialog.setWindowTitle(self.translator.translate("dlg_title_save_layout"))
        dialog.setLabelText(self.translator.translate("dlg_label_save_layout"))
        accepted = self._exec_layout_dialog(dialog) == QDialog.DialogCode.Accepted
        text = dialog.textValue()
        if accepted and text:
            self.main_win.detachable_manager._synchronize_group_layout()
            if not self.main_win.detachable_manager.save_layout_as(text):
                self._layout_message(
                    QMessageBox.Icon.Critical,
                    self.translator.translate("shared_error_title"),
                    self.translator.translate("dlg_layout_save_failed_text"),
                )
                return
            QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    def load_named_layout(self, name: str):
        self.main_win.detachable_manager.load_layout(name)

    def _exec_layout_dialog(self, dialog: QDialog) -> int:
        """Center layout dialogs on the system's primary monitor."""
        screen = QApplication.primaryScreen()
        self._active_layout_dialog = dialog
        try:
            dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
            dialog.show()
            if screen is not None:
                frame = dialog.frameGeometry()
                frame.moveCenter(screen.availableGeometry().center())
                dialog.move(frame.topLeft())
            dialog.raise_()
            dialog.activateWindow()
            return dialog.exec()
        finally:
            self._active_layout_dialog = None
            dialog.deleteLater()

    def _select_layout_to_delete(self, user_layouts):
        dialog = QInputDialog(self.main_win)
        dialog.setWindowTitle(self.translator.translate("dlg_title_manage_layout"))
        dialog.setLabelText(self.translator.translate("dlg_label_delete_layout"))
        dialog.setComboBoxItems(user_layouts)
        dialog.setComboBoxEditable(False)
        accepted = self._exec_layout_dialog(dialog) == QDialog.DialogCode.Accepted
        return dialog.textValue(), accepted

    def _layout_message(self, icon, title, text, buttons=QMessageBox.StandardButton.Ok,
                        default_button=QMessageBox.StandardButton.NoButton):
        dialog = QMessageBox(icon, title, text, buttons, self.main_win)
        if default_button != QMessageBox.StandardButton.NoButton:
            dialog.setDefaultButton(default_button)
        return self._exec_layout_dialog(dialog)

    def manage_layouts(self):
        active_dialog = getattr(self, "_active_layout_dialog", None)
        if active_dialog is not None:
            active_dialog.raise_()
            active_dialog.activateWindow()
            return
        user_layouts = [name for name in self.main_win.detachable_manager.get_available_layout_names() if not name.startswith('_')]
        if not user_layouts:
            self._layout_message(QMessageBox.Icon.Information, self.translator.translate("dlg_title_manage_layout"), self.translator.translate("dlg_info_no_layouts"))
            return
        item, ok = self._select_layout_to_delete(user_layouts)
        if ok and item:
            reply = self._layout_message(QMessageBox.Icon.Question, self.translator.translate("dlg_confirm_delete_layout_title"), self.translator.translate("dlg_confirm_delete_layout_text", layout_name=item), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if reply == QMessageBox.StandardButton.Yes:
                if not self.main_win.detachable_manager.delete_layout(item):
                    self._layout_message(
                        QMessageBox.Icon.Critical,
                        self.translator.translate("shared_error_title"),
                        self.translator.translate("dlg_layout_delete_failed_text"),
                    )
                    return
                QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    def reset_all_settings(self):
        """
        Setzt ALLE Einstellungen und Widget-Positionen auf Standardwerte zurück.
        Alle Widgets werden wieder sichtbar und in der Standardanordnung angezeigt.
        """
        reply = QMessageBox.question(
            self.main_win,
            self.translator.translate("dlg_confirm_reset_all_runtime_title"),
            self.translator.translate("dlg_confirm_reset_all_runtime_text"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        if not self.settings_manager.reset_to_defaults():
            QMessageBox.critical(
                self.main_win,
                self.translator.translate("shared_error_title"),
                self.translator.translate("dlg_reset_failed_text"),
            )
            return

        default_language = self.settings_manager.get_setting(SettingsKey.LANGUAGE.value, "german")
        self.main_win.context.translator.set_language(default_language)

        # 1. Alle aktuell angezeigten Widgets schließen
        self.main_win.detachable_manager._deactivate_view()

        # 2. Persistierte Layouts vollständig zurücksetzen
        self.main_win.detachable_manager.layouts.clear()
        self.main_win.detachable_manager.active_layout_name = None
        save_layout(self.main_win.detachable_manager.layouts, CONFIG_DIR)

        # 3. Dynamische Sensoren (Storage, Custom) erneut zur Konfiguration hinzufügen
        self.main_win.ui_manager.update_dynamic_metric_order()

        # 4. CPU- und GPU-Sensoren sofort neu auswählen, BEVOR die UI neu aufgebaut wird
        if hasattr(self.main_win, 'hw_manager'):
            self.main_win.hw_manager.update_selected_cpu_sensors("auto")
            self.main_win.hw_manager.update_selected_gpu_sensors("auto")

        # 5. UI-Komponenten über die Änderungen informieren und Neuaufbau anstoßen
        QTimer.singleShot(0, self._execute_post_reset_ui_setup)
        
        logging.info("Vollständiger Reset durchgeführt: Einstellungen, Positionen und gespeicherte Layouts wurden zurückgesetzt.")

    def _execute_post_reset_ui_setup(self):
        """Führt die UI-Neuerstellung nach einem Reset in der korrekten Reihenfolge aus."""
        # Schritt 5a: Aktiviere die neue Ansicht mit leeren Daten (erzeugt den Standard-Stack)
        self.main_win.detachable_manager._activate_view_with_data({})
        
        # Schritt 5b: Aktualisiere alle restlichen UI-Komponenten (Stile, Menü etc.)
        self._refresh_ui_after_complete_reset()

    def reset_positions_only(self):
        """
        Setzt NUR die Widget-Positionen auf Standard-Stapel zurück.
        Alle anderen Einstellungen bleiben unverändert.
        """
        # Nur Widget-Positionen zurücksetzen
        self.main_win.detachable_manager.reset_to_default_stack()
        
        logging.info("Widget-Positionen auf Standard-Stapel zurückgesetzt (Einstellungen bleiben unverändert)")

    def _refresh_ui_after_complete_reset(self):
        """Aktualisiert alle UI-Komponenten nach dem vollständigen Reset."""
        try:
            # UI-Manager über Sprachänderung informieren (falls Sprache zurückgesetzt wurde)
            self.main_win.ui_manager.refresh_metric_definitions()
            self.main_win.context.data_handler.refresh_custom_sensors()
            
            # Stile auf alle Widgets anwenden
            self.main_win.ui_manager.apply_styles()
            
            # Tray-Icon aktualisieren
            self.main_win.tray_icon_manager.update_tray_icon()
            
            # Menü neu aufbauen für aktualisierte Einstellungen
            self.main_win.tray_icon_manager.rebuild_menu()
            self.refresh_open_windows_for_language_change()
            
            # Worker-Thread neu starten (falls Update-Intervall geändert wurde)
            self.main_win.restart_worker_thread()

            if self.main_win.last_data:
                self.main_win.context.data_handler.process_new_data(self.main_win.last_data)
            
        except Exception as e:
            logging.error(f"Fehler beim UI-Update nach vollständigem Reset: {e}", exc_info=True)

    def unstack_all_widgets(self):
        manager = self.main_win.detachable_manager
        manager.group_manager.groups.clear()
        manager.group_manager.widget_to_group.clear()
        for widget in manager.active_widgets.values():
            widget.remove_group_border()
        manager.active_layout_name = None
        manager.layout_modified.emit()

    # Widget-Sichtbarkeit
    def is_metric_visible(self, metric_key: str) -> bool:
        widget = self.main_win.detachable_manager.active_widgets.get(metric_key)
        return widget is not None and widget.isVisible()

    def toggle_metric_visibility(self, metric_key: str, visible: bool):
        manager = self.main_win.detachable_manager
        self.settings_manager.set_setting(f"show_{metric_key}", visible)
        if visible:
            if metric_key not in manager.active_widgets:
                manager.detach_metric(metric_key)
            elif widget := manager.active_widgets.get(metric_key):
                widget.show()
            if getattr(self, "_last_hidden_widget", None) == metric_key:
                self._clear_hide_undo()
        else:
            was_present = metric_key in manager.active_widgets
            manager.attach_metric(metric_key)
            if was_present:
                self._last_hidden_widget = metric_key
                self._show_hide_notice(metric_key)
        QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    def can_undo_widget_hide(self) -> bool:
        key = getattr(self, "_last_hidden_widget", None)
        return bool(key and key in self.main_win.ui_manager.metric_widgets
                    and key not in self.main_win.detachable_manager.active_widgets)

    def _clear_hide_undo(self):
        self._last_hidden_widget = None
        if notice := getattr(self, "_hide_notice", None):
            notice.close()
            notice.deleteLater()
            self._hide_notice = None

    def _show_hide_notice(self, metric_key: str):
        from hanluku_system_monitor.ui.widgets.widget_hide_notice import WidgetHideNotice

        if notice := getattr(self, "_hide_notice", None):
            notice.close()
            notice.deleteLater()
        label = self.main_win.ui_manager.metric_widgets.get(metric_key, {}).get("full_text", metric_key).rstrip(":")
        self._hide_notice = WidgetHideNotice(self.main_win, label, self.undo_last_widget_hide)
        self._hide_notice.show_on_primary()

    def undo_last_widget_hide(self):
        if self.can_undo_widget_hide():
            self.toggle_metric_visibility(self._last_hidden_widget, True)
        else:
            self._clear_hide_undo()

    def show_all_widgets(self):
        manager = self.main_win.detachable_manager
        for key in self.main_win.ui_manager.metric_widgets:
            self.settings_manager.set_setting(f"show_{key}", True)
            if key not in manager.active_widgets:
                manager.detach_metric(key)
            if widget := manager.active_widgets.get(key):
                widget.show()
        self._clear_hide_undo()
        QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    def recover_widgets_on_primary(self):
        self.main_win.detachable_manager.move_widgets_to_primary()
        QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    # Custom Sensor Management
    def show_fan_settings(self):
        from hanluku_system_monitor.ui.widgets.fan_settings_dialog import FanSettingsDialog

        if getattr(self, '_active_layout_dialog', None) is not None:
            self._active_layout_dialog.raise_()
            self._active_layout_dialog.activateWindow()
            return
        dialog = FanSettingsDialog(self.main_win)
        if self._exec_layout_dialog(dialog) == QDialog.DialogCode.Accepted:
            self.main_win.ui_manager.refresh_metric_definitions()
            if data := self.main_win.context.get_latest_monitor_data():
                self.main_win.context.data_handler.process_new_data(data)
            self.main_win.detachable_manager.layout_modified.emit()
            QTimer.singleShot(0, self.main_win.tray_icon_manager.rebuild_menu)

    def show_custom_sensor_management(self):
        """Öffnet das Custom Sensor Management Fenster."""
        self._show_single_instance_window('custom_sensor_management_window', CustomSensorManagementWindow)

    def sync_after_hardware_change(self):
        """Synchronisiert UI und MenÃ¼s nach einer Hardware-Neuerkennung."""
        reconcile = getattr(
            self.main_win.settings_manager,
            "reconcile_custom_sensor_compatibility",
            None,
        )
        if callable(reconcile):
            reconcile(self.main_win.hw_manager.catalog)
        self.main_win.ui_manager.refresh_metric_definitions()
        self.main_win.tray_icon_manager.rebuild_menu()

        if win := getattr(self, 'monitoring_window', None):
            try:
                if not win.isHidden():
                    win._populate_sensor_list()
                    win._update_graph_and_stats()
            except RuntimeError:
                self.monitoring_window = None

        if win := getattr(self, 'sensor_diagnosis_window', None):
            try:
                if not win.isHidden():
                    win.update_hardware_list()
                    win._populate_sensor_tree()
                    win.load_cache_info()
            except RuntimeError:
                self.sensor_diagnosis_window = None

    def refresh_hardware_configuration(self) -> bool:
        """FÃ¼hrt eine Hardware-Neuerkennung mit pausiertem Worker und UI-Sync aus."""
        try:
            result = self.main_win.run_with_paused_worker(
                lambda: self.main_win.hw_manager.redetect_hardware(reset_cache=False)
            )
            if result.success:
                self.sync_after_hardware_change()
                logging.info(result.message)
                return True
            logging.error(result.message)
            return False
        except Exception:
            logging.exception("Fehler beim Aktualisieren der Hardware-Konfiguration.")
            return False

    def refresh_custom_sensors(self):
        """Aktualisiert Custom Sensors nach Änderungen und zeigt neue Widgets sofort an."""
        active_before = set(self.main_win.detachable_manager.active_widgets.keys())

        self.main_win.ui_manager.refresh_metric_definitions()
        self.main_win.tray_icon_manager.rebuild_menu()

        if win := getattr(self, 'custom_sensor_management_window', None):
            try:
                if not win.isHidden():
                    win.refresh_sensor_table()
            except RuntimeError:
                self.custom_sensor_management_window = None

        if win := getattr(self, 'monitoring_window', None):
            try:
                if not win.isHidden():
                    win._populate_sensor_list()
                    win._update_graph_and_stats()
            except RuntimeError:
                self.monitoring_window = None

        custom_sensors = self.settings_manager.get_setting(SettingsKey.CUSTOM_SENSORS.value, {})
        for sensor_id in custom_sensors.keys():
            metric_key = f"custom_{sensor_id}"
            
            if (custom_sensors[sensor_id].get('enabled', True) and
                    metric_key in self.main_win.ui_manager.metric_widgets and
                    metric_key not in active_before):
                
                logging.info(f"Neuer Custom Sensor '{metric_key}' wird automatisch angezeigt.")
                self.main_win.detachable_manager.detach_metric(metric_key)
        
        logging.info("Custom Sensors wurden aktualisiert.")

    # Fenster-Einstellungen
    def toggle_position_lock(self, checked: bool):
        self.settings_manager.set_setting(SettingsKey.POSITION_FIXED.value, checked)

    def toggle_always_on_top(self, checked: bool):
        self.settings_manager.set_setting(SettingsKey.ALWAYS_ON_TOP.value, checked)
        self.main_win.detachable_manager.update_all_window_flags()

    def toggle_overlay_visibility(self):
        manager = self.main_win.detachable_manager
        if not manager.active_widgets: return
        is_visible = any(w.isVisible() for w in manager.active_widgets.values())
        for widget in manager.active_widgets.values(): widget.setVisible(not is_visible)

    def toggle_all_widgets(self):
        """Compatibility name used by the visible no-tray control window."""
        self.toggle_overlay_visibility()

    # Anzeige-Einstellungen
    def toggle_bar_graphs(self, checked: bool):
        self.settings_manager.set_setting(SettingsKey.SHOW_BAR_GRAPHS.value, checked)
        self.main_win.ui_manager.apply_styles()

    def show_opacity_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.BACKGROUND_ALPHA.value, 200)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("dlg_title_opacity"),
            self.translator.translate("dlg_label_opacity"),
            current_value, 0, 255
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.BACKGROUND_ALPHA.value, new_value)
            self.main_win.ui_manager.apply_styles()

    # Hardware-Auswahl
    def select_hardware(self, key: str, value: str, is_gpu: bool = False, is_cpu: bool = False):
        def apply_selection():
            resolved_value = value
            if is_gpu:
                resolved_value = self.main_win.hw_manager.update_selected_gpu_sensors(resolved_value)
            if is_cpu:
                resolved_value = self.main_win.hw_manager.update_selected_cpu_sensors(resolved_value)
            self.settings_manager.set_setting(key, resolved_value)
            return resolved_value

        return self.main_win.run_with_paused_worker(
            apply_selection,
            should_pause=True,
        )

    def set_unit(self, key: str, value: str):
        self.settings_manager.set_setting(key, value)

    # Tray-Icon-Einstellungen
    def set_tray_setting(self, key: str, value):
        self.settings_manager.set_setting(key, value)
        self.main_win.tray_icon_manager.update_tray_icon()

    def show_tray_text_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.TRAY_CUSTOM_TEXT.value, "")
        new_value, ok = QInputDialog.getText(
            self.main_win,
            self.translator.translate("menu_tray_text_change"),
            self.translator.translate("dlg_label_tray_text"),
            text=current_value
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.TRAY_CUSTOM_TEXT.value, new_value)
            self.main_win.tray_icon_manager.update_tray_icon()

    def show_tray_font_size_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.TRAY_TEXT_FONT_SIZE.value, 12)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("menu_tray_font_size"),
            self.translator.translate("dlg_label_tray_font_size"),
            current_value, 6, 20
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.TRAY_TEXT_FONT_SIZE.value, new_value)
            self.main_win.tray_icon_manager.update_tray_icon()

    def show_tray_border_width_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.TRAY_BORDER_THICKNESS.value, 1)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("menu_tray_border_width"),
            self.translator.translate("dlg_label_tray_border_width"),
            current_value, 0, 10
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.TRAY_BORDER_THICKNESS.value, new_value)
            self.main_win.tray_icon_manager.update_tray_icon()

    def show_blink_rate_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.TRAY_BLINK_RATE_SEC.value, 1.0)
        new_value, ok = QInputDialog.getDouble(
            self.main_win,
            self.translator.translate("menu_tray_blink_rate"),
            self.translator.translate("dlg_label_tray_blink_rate"),
            current_value, 0.5, 60.0, 1
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.TRAY_BLINK_RATE_SEC.value, new_value)
            self.main_win.tray_icon_manager.update_tray_icon()

    def show_blink_duration_dialog(self):
        blink_rate_sec = self.settings_manager.get_setting(SettingsKey.TRAY_BLINK_RATE_SEC.value, 1.0)
        max_duration = max(100, int(blink_rate_sec * 1000) - 100)
        current_value = self.settings_manager.get_setting(SettingsKey.TRAY_BLINK_DURATION_MS.value, 500)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("menu_tray_blink_duration"),
            self.translator.translate("dlg_label_tray_blink_duration"),
            current_value, 100, max_duration
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.TRAY_BLINK_DURATION_MS.value, new_value)
            self.main_win.tray_icon_manager.update_tray_icon()

    # System-Einstellungen
    def show_update_interval_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.UPDATE_INTERVAL_MS.value, 2000)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("dlg_title_update_interval"),
            self.translator.translate("dlg_label_update_interval"),
            current_value, 500, 60000
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.UPDATE_INTERVAL_MS.value, new_value)

    def set_logging_level(self, key: str, level: str):
        self.settings_manager.set_setting(key, level)
        self.main_win.tray_icon_manager.rebuild_menu()

    def show_log_size_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.LOG_MAX_SIZE_MB.value, 20)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("menu_config_log_size"),
            self.translator.translate("dlg_label_log_size"),
            current_value, 1, 100
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.LOG_MAX_SIZE_MB.value, new_value)

    def show_log_backup_dialog(self):
        current_value = self.settings_manager.get_setting(SettingsKey.LOG_BACKUP_COUNT.value, 5)
        new_value, ok = QInputDialog.getInt(
            self.main_win,
            self.translator.translate("menu_config_log_backups"),
            self.translator.translate("dlg_label_log_backups"),
            current_value, 1, 20
        )
        if ok:
            self.settings_manager.set_setting(SettingsKey.LOG_BACKUP_COUNT.value, new_value)

    # Fenster-Dialoge
    def show_font_dialog(self): self.show_widget_settings_window()
    def show_reorder_window(self):
        if not self.main_win.detachable_manager.are_all_widgets_in_single_stack():
            QMessageBox.warning(
                self.main_win,
                self.translator.translate("dlg_title_reorder_impossible"),
                self.translator.translate("dlg_text_reorder_impossible")
            )
            return
        self._show_single_instance_window('reorder_window', ReorderWindow)
    def show_label_editor_window(self): self._show_single_instance_window('label_editor_window', LabelEditorWindow)
    def show_color_management(self): self._show_single_instance_window('color_management_window', ColorManagementWindow)
    def show_alarm_settings_window(self): self._show_single_instance_window('alarm_settings_window', AlarmSettingsWindow)
    def show_performance_settings_window(self): self._show_single_instance_window('performance_settings_window', PerformanceSettingsWindow)
    def show_misc_settings_window(self): self._show_single_instance_window('misc_settings_window', MiscSettingsWindow)
    def show_widget_settings_window(self):
        self._show_single_instance_window('widget_settings_window', WidgetSettingsWindow)

    def show_health_status_window(self):
        self._show_single_instance_window('health_status_window', HealthStatusWindow)
        if win := getattr(self, 'health_status_window', None): win.update_report()

    def show_help_window(self):
        self._show_single_instance_window('help_window', HelpWindow)

    def show_monitoring_window(self):
        """Öffnet das Fenster für den Monitoring-Verlauf."""
        self._show_single_instance_window('monitoring_window', MonitoringWindow)

    def show_sensor_diagnosis(self):
        win = getattr(self, 'sensor_diagnosis_window', None)
        try:
            if win:
                win.show()
                win.activateWindow()
                win.raise_()
                return
        except RuntimeError:
            logging.debug("SensorDiagnosisWindow C++ Objekt wurde gelöscht, erstelle neue Instanz")
            self.sensor_diagnosis_window = None

        self._show_single_instance_window('sensor_diagnosis_window', SensorDiagnosisWindow)

    # Import/Export
    def export_settings(self):
        file_path, _ = QFileDialog.getSaveFileName(self.main_win, self.translator.translate("dlg_title_export"), "settings_export.json", self.translator.translate("shared_file_filter_json"))
        if not file_path: return
        if self.settings_manager.export_settings(file_path):
            QMessageBox.information(self.main_win, self.translator.translate("dlg_export_success_title"), self.translator.translate("dlg_export_success_text", file_path=file_path))
        else:
            QMessageBox.critical(self.main_win, self.translator.translate("dlg_export_failed_title"), self.translator.translate("dlg_export_failed_text"))

    def import_settings(self):
        if QMessageBox.question(self.main_win, self.translator.translate("dlg_title_import"), self.translator.translate("dlg_confirm_import_text"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return
        file_path, _ = QFileDialog.getOpenFileName(self.main_win, self.translator.translate("dlg_title_import"), "", self.translator.translate("shared_file_filter_json"))
        if not file_path: return
        if self.settings_manager.import_settings(file_path):
            QMessageBox.information(self.main_win, self.translator.translate("dlg_import_success_title"), self.translator.translate("dlg_import_success_text"))
            self.main_win.restart_app()
        else:
            QMessageBox.critical(self.main_win, self.translator.translate("dlg_import_failed_title"), self.translator.translate("dlg_import_failed_text"))

    def reset_settings_to_default(self):
        if QMessageBox.question(self.main_win, self.translator.translate("dlg_title_reset"), self.translator.translate("dlg_confirm_reset_text"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return
        if self.settings_manager.reset_to_defaults():
            QMessageBox.information(self.main_win, self.translator.translate("dlg_reset_success_title"), self.translator.translate("dlg_reset_success_text"))
            self.main_win.restart_app()
        else:
            QMessageBox.critical(self.main_win, self.translator.translate("shared_error_title"), self.translator.translate("dlg_reset_failed_text"))

    def open_config_folder(self):
        try:
            config_path = str(CONFIG_DIR)
            if platform.system() == "Windows": os.startfile(config_path)
            elif platform.system() == "Darwin": subprocess.run(["open", config_path], check=True)
            else: subprocess.run(["xdg-open", config_path], check=True)
        except Exception as e:
            logging.exception("Konfigurationsordner konnte nicht geoeffnet werden.")
            QMessageBox.warning(self.main_win, self.translator.translate("shared_error_title"), self.translator.translate("dlg_open_folder_failed_text", e=e))
