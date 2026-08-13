from __future__ import annotations

import pytest
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QMessageBox

from hanluku_system_monitor.config.constants import SettingsKey, TemperatureUnit
from tests.helpers import FakeMainWindow
from hanluku_system_monitor.ui.widgets.alarm_settings_window import AlarmSettingsWindow
from hanluku_system_monitor.ui.widgets.color_management_window import ColorManagementWindow
from hanluku_system_monitor.ui.widgets.widget_settings_window import WidgetSettingsWindow


def test_widget_settings_window_live_preview_and_cancel_restore(qtbot):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    main_window.detachable_manager.preview_appearance_calls.clear()
    main_window.detachable_manager.preview_width_calls.clear()

    window.font_size_slider.setValue(window.font_size_slider.value() + 2)
    assert main_window.detachable_manager.preview_appearance_calls
    assert (
        main_window.detachable_manager.preview_appearance_calls[-1][SettingsKey.FONT_SIZE.value]
        == window.font_size_slider.value()
    )

    base_widths = dict(main_window.detachable_manager.preview_width_calls[-1])
    base_avg = int(round(sum(base_widths.values()) / len(base_widths)))
    delta = 310 - base_avg
    expected_widths = {
        key: int(width + delta)
        for key, width in base_widths.items()
    }
    window.widget_width_slider.setValue(310)
    assert main_window.detachable_manager.preview_width_calls[-1] == expected_widths

    window.reject()

    assert main_window.detachable_manager.preview_appearance_calls[-1] == window._original_settings
    assert main_window.detachable_manager.preview_width_calls[-1] == window._original_widths


def test_widget_settings_window_apply_keeps_individual_width_deltas(qtbot):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    window.widget_width_slider.setValue(310)
    window._apply_settings()

    assert main_window.detachable_manager.set_widths_calls[-1] == {"cpu": 330, "ram": 290}
    assert main_window.detachable_manager.set_uniform_width_calls == []


def test_widget_settings_window_font_size_scales_widget_width(qtbot):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    initial_font_size = window.font_size_slider.value()
    font_family = window.font_family_combo.currentText()
    is_bold = window.font_bold_checkbox.isChecked()
    initial_widths = main_window.detachable_manager.get_active_widget_widths()
    next_font_size = initial_font_size + 2
    reference_text = "CPU: 100.0% R:999.9 W:999.9 MB/s UP999.9 DOWN999.9 MBit/s"
    old_font = QFont(font_family, initial_font_size)
    old_font.setBold(is_bold)
    next_font = QFont(font_family, next_font_size)
    next_font.setBold(is_bold)
    old_width = max(1, QFontMetrics(old_font).horizontalAdvance(reference_text))
    next_width = max(1, QFontMetrics(next_font).horizontalAdvance(reference_text))
    ratio = next_width / old_width
    expected_widths = {
        key: int(round(width * ratio))
        for key, width in initial_widths.items()
    }
    expected_slider_width = int(round(sum(expected_widths.values()) / len(expected_widths)))

    window.font_size_slider.setValue(next_font_size)

    assert window.widget_width_slider.value() == expected_slider_width
    assert main_window.detachable_manager.preview_width_calls[-1] == expected_widths


def test_widget_settings_window_font_weight_scales_widget_width(qtbot):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    font_family = window.font_family_combo.currentText()
    font_size = window.font_size_slider.value()
    initial_is_bold = window.font_bold_checkbox.isChecked()
    next_is_bold = not initial_is_bold
    initial_widths = main_window.detachable_manager.get_active_widget_widths()

    reference_text = "CPU: 100.0% R:999.9 W:999.9 MB/s UP999.9 DOWN999.9 MBit/s"
    old_font = QFont(font_family, font_size)
    old_font.setBold(initial_is_bold)
    next_font = QFont(font_family, font_size)
    next_font.setBold(next_is_bold)
    old_width = max(1, QFontMetrics(old_font).horizontalAdvance(reference_text))
    next_width = max(1, QFontMetrics(next_font).horizontalAdvance(reference_text))
    ratio = next_width / old_width

    expected_widths = {
        key: int(round(width * ratio))
        for key, width in initial_widths.items()
    }

    window.font_bold_checkbox.setChecked(next_is_bold)

    assert main_window.detachable_manager.preview_width_calls[-1] == expected_widths
    assert (
        main_window.detachable_manager.preview_appearance_calls[-1][SettingsKey.FONT_WEIGHT.value]
        == ("bold" if next_is_bold else "normal")
    )


def test_widget_settings_window_fira_code_variant_dropdown(qtbot):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = WidgetSettingsWindow(main_window)
    qtbot.addWidget(window)

    assert window.font_family_combo.findText("Fira Code") >= 0

    index_consolas = window.font_family_combo.findText("Consolas")
    if index_consolas >= 0:
        window.font_family_combo.setCurrentIndex(index_consolas)
        assert window.font_family_combo.currentText() == "Consolas"

    variant_index = window.fira_code_variant_combo.findData("Fira Code")
    assert variant_index >= 0
    window.fira_code_variant_combo.setCurrentIndex(variant_index)
    assert window.font_family_combo.currentText() == "Fira Code"
    assert (
        main_window.detachable_manager.preview_appearance_calls[-1][SettingsKey.FONT_FAMILY.value]
        == "Fira Code"
    )


def test_color_management_window_invalid_hex_blocks_save(qtbot, monkeypatch):
    main_window = FakeMainWindow()
    qtbot.addWidget(main_window)

    window = ColorManagementWindow(main_window)
    qtbot.addWidget(window)

    warnings = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda *args, **kwargs: warnings.append((args, kwargs))),
    )

    window.color_widgets[SettingsKey.CPU_COLOR.value]["new_color"].setText("NOT-A-COLOR")
    window._save_and_close()

    assert warnings
    assert main_window.settings_manager.update_calls == []
    assert main_window.ui_manager.apply_styles_calls == 0
    assert main_window.tray_icon_manager.update_tray_icon_calls == 0


def test_alarm_settings_window_saves_temperature_threshold_in_canonical_units(qtbot):
    main_window = FakeMainWindow(
        {
            SettingsKey.TEMPERATURE_UNIT.value: TemperatureUnit.KELVIN.value,
        }
    )
    qtbot.addWidget(main_window)

    window = AlarmSettingsWindow(main_window)
    qtbot.addWidget(window)

    window.threshold_widgets[SettingsKey.CPU_TEMP_THRESHOLD.value].setText("300")
    window.save_and_apply()

    assert main_window.settings_manager.update_calls
    saved_updates = main_window.settings_manager.update_calls[-1]
    assert saved_updates[SettingsKey.CPU_TEMP_THRESHOLD.value] == pytest.approx(26.85, abs=0.01)
