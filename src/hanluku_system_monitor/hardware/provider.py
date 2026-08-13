from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from hanluku_system_monitor.hardware.models import (
    CapabilitySet,
    DiagnosticReport,
    HardwareCatalog,
    SensorSnapshot,
)


class HardwareProvider(ABC):
    """Qt-free contract implemented by every native hardware source."""

    provider_name = "unknown"

    @abstractmethod
    def start(self) -> HardwareCatalog:
        """Initialize native resources and return the first catalog."""

    @abstractmethod
    def discover(self) -> HardwareCatalog:
        """Return the current device and sensor catalog."""

    @abstractmethod
    def read(self, sensor_ids: Iterable[str] | None = None) -> SensorSnapshot:
        """Read all or the selected normalized sensor ids."""

    @abstractmethod
    def refresh(self, *, reset_cache: bool = False) -> HardwareCatalog:
        """Redetect hardware and return the resulting catalog."""

    @abstractmethod
    def diagnostics(self) -> DiagnosticReport:
        """Return structured provider diagnostics."""

    @abstractmethod
    def close(self) -> None:
        """Release native resources. Repeated calls must be safe."""

    def capabilities(self) -> CapabilitySet:
        return CapabilitySet.from_catalog(self.discover())
