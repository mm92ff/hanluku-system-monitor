"""Platform-neutral sensor collection and health tracking."""

from __future__ import annotations

import logging
import time
from typing import Any, TYPE_CHECKING

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.hardware.models import SensorSnapshot

if TYPE_CHECKING:
    from hanluku_system_monitor.core.hardware_manager import HardwareManager


class SensorManager:
    """Collect normalized provider data without accessing native sensor objects."""

    def __init__(self, hw_manager: "HardwareManager", settings: dict[str, Any]):
        self.hw_manager = hw_manager
        self.settings = settings
        self._sensor_health: dict[str, dict[str, Any]] = {}
        self._max_consecutive_failures = 3
        self.initial_backoff_sec = 15
        self.max_backoff_sec = 300
        self._sensor_read_count = 0
        self._successful_reads = 0
        self._failed_reads = 0
        self._provider_read_count = 0
        self._provider_read_total_ms = 0.0
        self._provider_read_last_ms = 0.0
        self._provider_read_max_ms = 0.0
        self._last_partial_errors: dict[str, str] = {}
        self.custom_sensors_config = self.settings.get(
            SettingsKey.CUSTOM_SENSORS.value,
            {},
        )

        logging.debug(
            "SensorManager initialized with provider '%s'.",
            self.hw_manager.provider_name,
        )

    def update_settings(self, key: str, value: Any) -> None:
        self.settings[key] = value
        if key == SettingsKey.CUSTOM_SENSORS.value:
            self.custom_sensors_config = value

    def _is_temporarily_disabled(self, sensor_key: str) -> bool:
        health = self._sensor_health.get(sensor_key, {})
        return health.get("disabled_until", 0) > time.time()

    def _track_sensor_health(
        self,
        sensor_key: str,
        success: bool,
        error_msg: str | None = None,
    ) -> None:
        health = self._sensor_health.setdefault(
            sensor_key,
            {"consecutive_failures": 0, "backoff_level": 0},
        )

        if success:
            if health["consecutive_failures"] > 0 or "disabled_until" in health:
                logging.info("Sensor '%s' recovered.", sensor_key)
            health["consecutive_failures"] = 0
            health["backoff_level"] = 0
            health.pop("disabled_until", None)
            return

        health["consecutive_failures"] += 1
        if health["consecutive_failures"] < self._max_consecutive_failures:
            return

        health["consecutive_failures"] = 0
        backoff_level = health.get("backoff_level", 0)
        delay = min(
            self.max_backoff_sec,
            self.initial_backoff_sec * (2**backoff_level),
        )
        health["disabled_until"] = time.time() + delay
        health["backoff_level"] = backoff_level + 1
        logging.warning(
            "Sensor '%s' temporarily disabled for %.0f seconds: %s",
            sensor_key,
            delay,
            error_msg,
        )

    def _record_snapshot_health(self, snapshot: SensorSnapshot) -> None:
        for sensor_id in snapshot.values:
            if self._is_temporarily_disabled(sensor_id):
                continue
            self._sensor_read_count += 1
            self._successful_reads += 1
            self._track_sensor_health(sensor_id, True)

        for sensor_id, error in snapshot.errors.items():
            if self._is_temporarily_disabled(sensor_id):
                continue
            self._sensor_read_count += 1
            self._failed_reads += 1
            self._track_sensor_health(sensor_id, False, error.message)

    def read_all_sensors(self) -> dict[str, Any]:
        """Read one coherent provider snapshot and format it for the existing UI."""
        started_at = time.perf_counter()
        try:
            disabled_ids = {
                sensor_id
                for sensor_id in self._sensor_health
                if sensor_id != "provider" and self._is_temporarily_disabled(sensor_id)
            }
            data, snapshot = self.hw_manager.collect_monitor_data(
                self.custom_sensors_config,
                excluded_sensor_ids=disabled_ids,
            )
        except Exception:
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            self._record_provider_latency(elapsed_ms)
            self._last_partial_errors = {"provider": "Provider read failed"}
            logging.exception("Hardware provider read failed.")
            self._sensor_read_count += 1
            self._failed_reads += 1
            self._track_sensor_health("provider", False, "Provider read failed")
            return {}

        elapsed_ms = (time.perf_counter() - started_at) * 1000
        self._record_provider_latency(elapsed_ms)
        self._last_partial_errors = {
            sensor_id: error.message for sensor_id, error in snapshot.errors.items()
        }

        self._record_snapshot_health(snapshot)
        return data

    def _record_provider_latency(self, elapsed_ms: float) -> None:
        self._provider_read_count += 1
        self._provider_read_total_ms += elapsed_ms
        self._provider_read_last_ms = elapsed_ms
        self._provider_read_max_ms = max(self._provider_read_max_ms, elapsed_ms)

    def get_sensor_health_report(self) -> dict[str, Any]:
        success_rate = (
            self._successful_reads / self._sensor_read_count * 100
            if self._sensor_read_count > 0
            else 100
        )
        disabled_sensors = [
            key
            for key, health in self._sensor_health.items()
            if health.get("disabled_until", 0) > time.time()
        ]
        return {
            "provider": self.hw_manager.provider_name,
            "hardware_available": self.hw_manager.hardware_available,
            "total_sensors_tracked": len(self._sensor_health),
            "temporarily_disabled_sensors": disabled_sensors,
            "sensor_read_attempts": self._sensor_read_count,
            "successful_reads": self._successful_reads,
            "failed_reads": self._failed_reads,
            "success_rate_percent": success_rate,
            "provider_read_last_ms": self._provider_read_last_ms,
            "provider_read_average_ms": (
                self._provider_read_total_ms / self._provider_read_count
                if self._provider_read_count else 0.0
            ),
            "provider_read_max_ms": self._provider_read_max_ms,
            "last_partial_errors": dict(self._last_partial_errors),
        }

    def _reset_sensor_health(self) -> None:
        self._sensor_health.clear()
        self._sensor_read_count = 0
        self._successful_reads = 0
        self._failed_reads = 0
        self._provider_read_count = 0
        self._provider_read_total_ms = 0.0
        self._provider_read_last_ms = 0.0
        self._provider_read_max_ms = 0.0
        self._last_partial_errors = {}
