from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True, slots=True)
class DesktopSessionInfo:
    mode: str
    session_type: str
    desktop: str
    positioning_supported: bool
    note: str

    def render(self) -> str:
        return (
            f"Desktop session: mode={self.mode}, session={self.session_type or 'unknown'}, "
            f"desktop={self.desktop or 'unknown'}, positioning_supported="
            f"{self.positioning_supported}. {self.note}"
        )


def detect_desktop_session(
    environment: Mapping[str, str] | None = None,
) -> DesktopSessionInfo:
    env = environment if environment is not None else os.environ
    session_type = env.get("XDG_SESSION_TYPE", "").lower()
    qt_platform = env.get("QT_QPA_PLATFORM", "").lower()
    desktop = env.get("XDG_CURRENT_DESKTOP", "")
    has_x11 = bool(env.get("DISPLAY"))
    has_wayland = bool(env.get("WAYLAND_DISPLAY"))

    if session_type == "wayland" or has_wayland:
        if qt_platform == "xcb":
            return DesktopSessionInfo(
                "xwayland",
                session_type or "wayland",
                desktop,
                True,
                "Qt uses XWayland compatibility mode for full overlay positioning.",
            )
        return DesktopSessionInfo(
            "wayland",
            session_type or "wayland",
            desktop,
            False,
            "Native Wayland does not guarantee global widget positioning; XWayland is recommended.",
        )
    if session_type == "x11" or has_x11:
        return DesktopSessionInfo(
            "x11",
            session_type or "x11",
            desktop,
            True,
            "X11 overlay positioning is supported.",
        )
    return DesktopSessionInfo(
        "headless",
        session_type,
        desktop,
        False,
        "No graphical display server was detected.",
    )
