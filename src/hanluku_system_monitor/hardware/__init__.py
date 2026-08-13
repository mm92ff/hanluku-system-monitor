"""Platform-neutral hardware discovery and sensor access."""

from hanluku_system_monitor.hardware.models import (
    CapabilitySet,
    DeviceInfo,
    DeviceKind,
    DiagnosticReport,
    HardwareCatalog,
    MetricRole,
    SensorInfo,
    SensorKind,
    SensorReadError,
    SensorSnapshot,
)
from hanluku_system_monitor.hardware.provider import HardwareProvider

__all__ = [
    "CapabilitySet",
    "DeviceInfo",
    "DeviceKind",
    "DiagnosticReport",
    "HardwareCatalog",
    "HardwareProvider",
    "MetricRole",
    "SensorInfo",
    "SensorKind",
    "SensorReadError",
    "SensorSnapshot",
]
