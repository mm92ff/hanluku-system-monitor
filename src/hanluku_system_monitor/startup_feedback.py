from __future__ import annotations

import os


if os.environ.get("_PYI_SPLASH_IPC"):
    try:
        import pyi_splash as _pyi_splash
    except ImportError:
        _pyi_splash = None
else:
    _pyi_splash = None


class StartupFeedback:
    """Kapselt den optionalen PyInstaller-Boot-Splash robust und no-op-fähig."""

    @staticmethod
    def _is_available() -> bool:
        if _pyi_splash is None:
            return False
        try:
            is_alive = getattr(_pyi_splash, "is_alive", None)
            return bool(is_alive()) if callable(is_alive) else True
        except Exception:
            return False

    def show_message(self, text: str) -> None:
        if not text or not self._is_available():
            return
        try:
            _pyi_splash.update_text(str(text))
        except Exception:
            pass

    def close_boot_splash(self) -> None:
        if not self._is_available():
            return
        try:
            _pyi_splash.close()
        except Exception:
            pass

    def close_all(self) -> None:
        self.close_boot_splash()


STARTUP_FEEDBACK = StartupFeedback()


def splash(text: str) -> None:
    STARTUP_FEEDBACK.show_message(text)


def close_boot_splash() -> None:
    STARTUP_FEEDBACK.close_boot_splash()


def close_splash() -> None:
    STARTUP_FEEDBACK.close_all()
