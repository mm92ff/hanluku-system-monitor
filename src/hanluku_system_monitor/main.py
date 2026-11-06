from __future__ import annotations

import ctypes
import logging
import os
import sys
from pathlib import Path

from hanluku_system_monitor.config.config import get_config_dir
from hanluku_system_monitor.config.constants import AppInfo
from hanluku_system_monitor.startup_feedback import close_boot_splash as _close_boot_splash
from hanluku_system_monitor.startup_feedback import close_splash as _close_splash
from hanluku_system_monitor.startup_feedback import splash as _splash
from hanluku_system_monitor.utils.desktop_session import detect_desktop_session
from hanluku_system_monitor.utils.resources import asset_path


def setup_failsafe_logging(config_dir: Path):
    """Richtet ein einfaches Standard-Logging ein, das immer funktioniert."""
    log_file = config_dir / 'monitor.log'
    handlers = [logging.StreamHandler()]
    file_logging_available = False
    file_logging_error = None

    try:
        handlers.insert(0, logging.FileHandler(log_file, encoding='utf-8'))
        file_logging_available = True
    except Exception as exc:
        file_logging_error = exc

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=handlers,
        force=True,
    )
    if not file_logging_available:
        logging.warning(
            "Failsafe-Logging nutzt nur StreamHandler, da '%s' nicht geoeffnet werden konnte: %s",
            log_file,
            file_logging_error,
        )


def is_admin() -> bool:
    """Prüft, ob die Anwendung mit Administratorrechten läuft (nur Windows)."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except (AttributeError, OSError):
        return False


def show_admin_warning() -> None:
    """Zeigt eine Warnung an, wenn keine Admin-Rechte vorhanden sind."""
    from PySide6.QtCore import QLocale
    from PySide6.QtWidgets import QMessageBox

    from hanluku_system_monitor.core.translation_manager import TranslationManager

    pre_translator = TranslationManager()
    lang = QLocale.system().name().split('_')[0]
    pre_translator.set_language("english" if lang != "de" else "german")

    msg_box = QMessageBox()
    msg_box.setIcon(QMessageBox.Icon.Warning)
    msg_box.setWindowTitle(pre_translator.translate("admin_needed_title"))
    msg_box.setText(pre_translator.translate("admin_needed_text"))
    msg_box.setInformativeText(pre_translator.translate("admin_needed_info"))
    msg_box.setStandardButtons(QMessageBox.StandardButton.Ok)
    msg_box.exec()


def setup_dark_theme(app) -> None:
    """Konfiguriert ein dunkles Theme für die Anwendung."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QStyleFactory

    app.setStyle(QStyleFactory.create("Fusion"))
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(30, 30, 30))
    palette.setColor(QPalette.WindowText, Qt.white)
    palette.setColor(QPalette.Base, QColor(25, 25, 25))
    palette.setColor(QPalette.AlternateBase, QColor(53, 53, 53))
    palette.setColor(QPalette.ToolTipBase, Qt.white)
    palette.setColor(QPalette.ToolTipText, Qt.black)
    palette.setColor(QPalette.Text, Qt.white)
    palette.setColor(QPalette.Button, QColor(53, 53, 53))
    palette.setColor(QPalette.ButtonText, Qt.white)
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
    palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(palette)


def load_fonts() -> None:
    """Lädt die Anwendungs-Schriftarten aus dem assets-Ordner."""
    from PySide6.QtGui import QFontDatabase

    font_dir = asset_path("fonts")
    fonts_to_load = ["FiraCode-Regular.ttf", "FiraCode-Bold.ttf"]
    loaded_count = 0

    for font_file in fonts_to_load:
        font_path = font_dir / font_file
        if not font_path.exists():
            logging.warning("Schriftart-Datei nicht gefunden: %s", font_path)
            continue

        font_id = QFontDatabase.addApplicationFont(str(font_path))
        if font_id == -1:
            logging.warning("Schriftart konnte nicht geladen werden: %s", font_file)
        else:
            loaded_count += 1

    if loaded_count > 0:
        font_families = QFontDatabase.applicationFontFamilies(0)
        if font_families:
            logging.info(
                "%s Schriftarten erfolgreich geladen. Familie: '%s'",
                loaded_count,
                font_families[0],
            )


def _set_windows_app_user_model_id() -> None:
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(AppInfo.APP_USER_MODEL_ID)


def main() -> int:
    """Hauptfunktion der Anwendung."""
    try:
        _splash("PySide6 wird geladen...")
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        _splash("Anwendung wird initialisiert...")
        config_dir = get_config_dir()
        setup_failsafe_logging(config_dir)
        logging.info("Starting %s %s", AppInfo.DISPLAY_NAME, AppInfo.VERSION)
        _set_windows_app_user_model_id()
        if sys.platform.startswith("linux"):
            session_info = detect_desktop_session()
            log_method = logging.warning if session_info.mode == "wayland" else logging.info
            log_method(session_info.render())

        app = QApplication(sys.argv)
        app.setApplicationName(AppInfo.DISPLAY_NAME)
        app.aboutToQuit.connect(_close_splash)

        splash_close_scheduled = False

        def on_startup_visual_ready() -> None:
            nonlocal splash_close_scheduled
            if splash_close_scheduled:
                return
            splash_close_scheduled = True
            _splash("Widgets werden angezeigt...")
            app.processEvents()
            QTimer.singleShot(250, _close_boot_splash)

        _splash("Schriftarten werden geladen...")
        load_fonts()
        app.processEvents()

        if sys.platform == "win32" and not is_admin():
            _splash("Administrator-Hinweis wird angezeigt...")
            show_admin_warning()
            app.processEvents()

        _splash("Design wird angewendet...")
        setup_dark_theme(app)
        app.processEvents()

        _splash("Kernmodule werden geladen...")
        from hanluku_system_monitor.core.app_context import AppContext
        from hanluku_system_monitor.core.main_window import SystemMonitor

        _splash("Hardware wird erkannt...")
        app_context = AppContext(config_dir, status_callback=_splash)

        _splash("Tray und Widgets werden vorbereitet...")
        monitor = SystemMonitor(app_context)
        monitor.startup_visual_ready.connect(on_startup_visual_ready)

        smoke_test_ms = os.environ.get("HANLUKU_SMOKE_TEST_MS")
        if smoke_test_ms:
            try:
                QTimer.singleShot(max(1, int(smoke_test_ms)), monitor.quit_app)
            except ValueError:
                logging.warning(
                    "Ignoring invalid HANLUKU_SMOKE_TEST_MS=%r",
                    smoke_test_ms,
                )

        app.processEvents()
        return app.exec()

    except Exception:
        _close_splash()
        logging.critical(
            "Ein unerwarteter kritischer Fehler ist aufgetreten. Die Anwendung wird beendet.",
            exc_info=True,
        )
        return 1


if __name__ == '__main__':
    sys.exit(main())
