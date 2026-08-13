"""Compatibility imports for the legacy Windows LHM matching helpers.

New application code must use normalized provider roles from
``hanluku_system_monitor.hardware.models``.
"""

from hanluku_system_monitor.hardware.providers.lhm_sensor_mapping import (
    SENSOR_MAP,
    diagnose_sensor_matching,
    find_sensor,
    get_available_sensors_for_hardware,
    is_hardware_compatible,
    similarity_score,
)

__all__ = [
    "SENSOR_MAP",
    "diagnose_sensor_matching",
    "find_sensor",
    "get_available_sensors_for_hardware",
    "is_hardware_compatible",
    "similarity_score",
]
