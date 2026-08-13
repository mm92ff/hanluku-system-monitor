from __future__ import annotations

from collections.abc import Iterable

from hanluku_system_monitor.hardware.models import (
    DiagnosticReport,
    HardwareCatalog,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider


class NullHardwareProvider(HardwareProvider):
    provider_name = "none"

    def __init__(self, reason: str = "No advanced hardware provider is available") -> None:
        self.reason = reason
        self._catalog = HardwareCatalog()

    def start(self) -> HardwareCatalog:
        return self._catalog

    def discover(self) -> HardwareCatalog:
        return self._catalog

    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        return SensorSnapshot()

    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        return self._catalog

    def diagnostics(self) -> DiagnosticReport:
        return DiagnosticReport(self.provider_name, self.reason)

    def close(self) -> None:
        return None
