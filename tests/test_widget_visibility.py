from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QApplication, QMenu

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.detachable.detachable_manager import DetachableManager
from hanluku_system_monitor.tray.action_handler import ActionHandler
from hanluku_system_monitor.tray.tray_menu_builder import TrayMenuBuilder
from tests.helpers import FakeMainWindow, FakeUIManager


@pytest.fixture
def visibility_app(qtbot, monkeypatch):
    monkeypatch.setattr(
        "hanluku_system_monitor.detachable.detachable_manager.load_layout", lambda *_: {}
    )
    monkeypatch.setattr(
        "hanluku_system_monitor.detachable.detachable_manager.save_layout", lambda *_: None
    )
    main = FakeMainWindow(
        settings_overrides={SettingsKey.METRIC_ORDER.value: ["cpu"]},
        ui_manager=FakeUIManager({
            "cpu": {"full_text": "CPU:", "has_bar": False},
            "ram": {"full_text": "RAM:", "has_bar": False},
            "custom_fan": {"full_text": "Case fan:", "has_bar": False},
        }),
    )
    qtbot.addWidget(main)
    main.action_handler = ActionHandler(main)
    main.detachable_manager = DetachableManager(main)
    main.tray_icon_manager.rebuild_menu = lambda: None
    yield main
    main.detachable_manager.save_timer.stop()
    main.action_handler._clear_hide_undo()
    for widget in list(main.detachable_manager.active_widgets.values()):
        widget.close()
        widget.deleteLater()


def display_menu(main, qtbot):
    root = QMenu(main)
    qtbot.addWidget(root)
    TrayMenuBuilder(main)._create_visibility_menu(root)
    return root.actions()[0].menu()


def action_for(menu, text):
    for action in menu.actions():
        if action.text() == text:
            return action
        if action.menu():
            try:
                return action_for(action.menu(), text)
            except LookupError:
                pass
    raise LookupError(text)


def test_context_hide_undo_notice_restores_geometry_and_checkbox(visibility_app, qtbot, monkeypatch):
    main = visibility_app
    area = QRect(-1920, 200, 1920, 1040)
    monkeypatch.setattr(QApplication, "primaryScreen", lambda: SimpleNamespace(availableGeometry=lambda: area))
    manager = main.detachable_manager
    manager.detach_metric("cpu", QPoint(-1500, 300))
    original = manager.active_widgets["cpu"]
    original.setFixedWidth(333)
    original.wants_to_hide.emit("cpu")
    assert "cpu" not in manager.active_widgets
    assert main.settings_manager.get_setting("show_cpu") is False
    notice = main.action_handler._hide_notice
    assert notice.isVisible()
    assert area.contains(notice.frameGeometry())
    menu = display_menu(main, qtbot)
    assert not action_for(menu, "CPU").isChecked()
    assert action_for(menu, "menu_widgets_undo_hide").isEnabled()
    qtbot.mouseClick(notice.undo_button, Qt.MouseButton.LeftButton)
    restored = manager.active_widgets["cpu"]
    assert restored.isVisible()
    assert restored.pos() == QPoint(-1500, 300)
    assert restored.width() == 333
    assert main.settings_manager.get_setting("show_cpu") is True
    menu.aboutToShow.emit()
    assert action_for(menu, "CPU").isChecked()
    assert not action_for(menu, "menu_widgets_undo_hide").isEnabled()


def test_notice_timeout_keeps_menu_undo_for_latest_hide(visibility_app, qtbot):
    main = visibility_app
    handler = main.action_handler
    handler.show_all_widgets()
    handler.toggle_metric_visibility("cpu", False)
    first_notice = handler._hide_notice
    handler.toggle_metric_visibility("ram", False)
    assert not first_notice.isVisible()
    handler._hide_notice.timer.timeout.emit()
    assert not handler._hide_notice.isVisible()
    menu = display_menu(main, qtbot)
    action_for(menu, "menu_widgets_undo_hide").trigger()
    assert "ram" in main.detachable_manager.active_widgets
    assert "cpu" not in main.detachable_manager.active_widgets
    assert not handler.can_undo_widget_hide()


def test_menu_resync_and_restore_after_global_hide(visibility_app, qtbot):
    main = visibility_app
    handler = main.action_handler
    handler.show_all_widgets()
    menu = display_menu(main, qtbot)
    assert action_for(menu, "Case fan").isChecked()
    handler.toggle_overlay_visibility()
    menu.aboutToShow.emit()
    assert not action_for(menu, "CPU").isChecked()
    assert not action_for(menu, "Case fan").isChecked()
    original = main.detachable_manager.active_widgets["cpu"]
    action_for(menu, "CPU").trigger()
    assert original.isVisible()
    assert main.detachable_manager.active_widgets["cpu"] is original
    assert not main.detachable_manager.active_widgets["custom_fan"].isVisible()
    # Reopening after a state change must also refresh nested category actions.
    handler.toggle_overlay_visibility()
    action_for(menu, "win_color_category_cpu").menu().aboutToShow.emit()
    assert not action_for(menu, "CPU").isChecked()


def test_show_all_includes_custom_and_metrics_missing_from_saved_order(visibility_app, qtbot):
    main = visibility_app
    handler = main.action_handler
    handler.show_all_widgets()
    handler.toggle_metric_visibility("custom_fan", False)
    handler.toggle_overlay_visibility()
    menu = display_menu(main, qtbot)
    action_for(menu, "menu_widgets_show_all").trigger()
    assert set(main.detachable_manager.active_widgets) == {"cpu", "ram", "custom_fan"}
    for key, widget in main.detachable_manager.active_widgets.items():
        assert widget.isVisible()
        assert main.settings_manager.get_setting(f"show_{key}") is True
    menu.aboutToShow.emit()
    assert action_for(menu, "Case fan").isChecked()
    assert action_for(menu, "RAM").isChecked()
    assert not handler.can_undo_widget_hide()


@pytest.mark.parametrize("area", [QRect(0, 1080, 1920, 1040), QRect(-1920, 0, 1920, 1080)])
def test_primary_recovery_preserves_group_and_hidden_selection(visibility_app, qtbot, monkeypatch, area):
    main = visibility_app
    handler = main.action_handler
    manager = main.detachable_manager
    handler.show_all_widgets()
    handler.toggle_metric_visibility("custom_fan", False)
    manager.group_manager.create_stack_group(["cpu", "ram"])
    manager.active_widgets["cpu"].move(4000, -1500)
    manager.active_widgets["ram"].move(4000, -1450)
    group = manager.group_manager.get_group_id("cpu")
    delta = manager.active_widgets["ram"].pos() - manager.active_widgets["cpu"].pos()
    handler.toggle_overlay_visibility()
    monkeypatch.setattr(QApplication, "primaryScreen", lambda: SimpleNamespace(availableGeometry=lambda: area))
    with qtbot.waitSignal(manager.layout_modified):
        handler.recover_widgets_on_primary()
    for widget in manager.active_widgets.values():
        assert widget.isVisible()
        assert area.contains(widget.geometry())
    assert manager.group_manager.get_group_id("cpu") == group
    assert manager.group_manager.get_group_id("ram") == group
    assert manager.active_widgets["ram"].pos() - manager.active_widgets["cpu"].pos() == delta
    assert "custom_fan" not in manager.active_widgets
    assert not main.settings_manager.get_setting("show_custom_fan")


def test_recovery_separates_oversized_group_and_handles_missing_screen(visibility_app, monkeypatch):
    main = visibility_app
    manager = main.detachable_manager
    main.action_handler.show_all_widgets()
    manager.group_manager.create_stack_group(["cpu", "ram"])
    manager.active_widgets["cpu"].move(4000, 0)
    manager.active_widgets["ram"].move(4000, 5000)
    manager.active_widgets["custom_fan"].setFixedWidth(3000)
    before = {key: w.pos() for key, w in manager.active_widgets.items()}
    monkeypatch.setattr(QApplication, "primaryScreen", lambda: None)
    manager.move_widgets_to_primary()
    assert before == {key: w.pos() for key, w in manager.active_widgets.items()}
    area = QRect(0, 1080, 800, 600)
    monkeypatch.setattr(QApplication, "primaryScreen", lambda: SimpleNamespace(availableGeometry=lambda: area))
    manager.move_widgets_to_primary()
    assert not manager.group_manager.groups
    for widget in manager.active_widgets.values():
        assert area.contains(widget.geometry())


def test_undo_ignores_sensor_removed_since_hiding(visibility_app):
    main = visibility_app
    handler = main.action_handler
    handler.show_all_widgets()
    handler.toggle_metric_visibility("custom_fan", False)
    del main.ui_manager.metric_widgets["custom_fan"]
    assert not handler.can_undo_widget_hide()
    handler.undo_last_widget_hide()
    assert "custom_fan" not in main.detachable_manager.active_widgets


def test_detachable_manager_lifetime_is_owned_by_main_window(visibility_app):
    main = visibility_app
    assert main.detachable_manager.parent() is main
    assert main.detachable_manager.save_timer.parent() is main.detachable_manager
