"""Compatibility location for the platform-neutral hardware facade."""

from hanluku_system_monitor.hardware.service import (
    HardwareOperationResult,
    HardwareSelectionState,
    HardwareService,
)


class HardwareManager(HardwareService):
    """Backward-compatible application name for :class:`HardwareService`."""


__all__ = [
    "HardwareManager",
    "HardwareOperationResult",
    "HardwareSelectionState",
]
