from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QLineEdit,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.hardware.fans import FAN_GROUPS, fan_widgets, valid_rpm
from hanluku_system_monitor.ui.widgets.base_window import configure_dialog_layout


class FanSettingsDialog(QDialog):
    """Assign display names, categories and colors without changing fan controls."""

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_win = main_window
        self.translator = main_window.translator
        t = self.translator.translate
        self.setWindowTitle(t('menu_fans_manage'))
        self.resize(900, 460)
        self.setMinimumSize(640, 320)
        layout = QVBoxLayout(self)
        configure_dialog_layout(layout)
        explanation = QLabel(t('fan_mapping_info'))
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        self.fans = fan_widgets(main_window.hw_manager, main_window.settings_manager)
        self.table = QTableWidget(len(self.fans), 5)
        self.table.setHorizontalHeaderLabels([t(k) for k in (
            'fan_source', 'fan_rpm', 'fan_assignment', 'fan_name', 'fan_color',
        )])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.rows = {}
        for row, fan in enumerate(self.fans):
            source = QTableWidgetItem(fan.source)
            source.setFlags(source.flags() & ~Qt.ItemFlag.ItemIsEditable)
            source.setToolTip(fan.source)
            self.table.setItem(row, 0, source)
            rpm = QTableWidgetItem()
            rpm.setFlags(rpm.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, rpm)
            group = QComboBox()
            for category in FAN_GROUPS:
                group.addItem(t(f'fan_group_{category}'), category)
            group.setCurrentIndex(group.findData(fan.group))
            self.table.setCellWidget(row, 2, group)
            name = QLineEdit(fan.name)
            self.table.setCellWidget(row, 3, name)
            color = QLineEdit(fan.color)
            color.setMaximumWidth(95)
            self.table.setCellWidget(row, 4, color)
            self.rows[fan.sensor_id] = (group, name, color, rpm)
        layout.addWidget(self.table)
        self.error = QLabel(t('fan_none') if not self.fans else '')
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(t('fan_save'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t('fan_cancel'))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_values)
        self.timer.start(1000)
        self.refresh_values()

    def refresh_values(self):
        # Only consume the worker's latest snapshot; no concurrent native reads.
        data = self.main_win.context.get_latest_monitor_data() or {}
        readings = data.get('fan_rpms', {})
        for sensor_id, (_, _, _, cell) in self.rows.items():
            value = valid_rpm(readings.get(sensor_id))
            cell.setText(f'{value:.0f} RPM' if value is not None else self.translator.translate('fan_unavailable'))

    def accept(self):
        mappings = self.main_win.settings_manager.get_setting(SettingsKey.FAN_WIDGETS.value, {}) or {}
        mappings = dict(mappings)
        for fan in self.fans:
            group, name, color, _ = self.rows[fan.sensor_id]
            if not QColor(color.text().strip()).isValid():
                self.error.setText(self.translator.translate('fan_invalid_color'))
                color.setFocus()
                return
            mappings[fan.sensor_id] = {
                'name': name.text().strip() or fan.source,
                'source': fan.source, 'group': group.currentData(),
                'color': QColor(color.text().strip()).name(),
            }
        self.main_win.settings_manager.set_setting(SettingsKey.FAN_WIDGETS.value, mappings)
        super().accept()

    def done(self, result):
        self.timer.stop()
        super().done(result)
