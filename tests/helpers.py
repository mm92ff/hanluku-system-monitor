from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget

from hanluku_system_monitor.config import default_values
from hanluku_system_monitor.hardware.models import (
    CapabilitySet,
    DeviceInfo,
    DeviceKind,
    HardwareCatalog,
    SensorInfo,
    SensorKind,
    SensorSnapshot,
)
class FakeTranslator:
    def translate(self, key: str, **kwargs):
        if kwargs:
            try:
                return key.format(**kwargs)
            except Exception:
                return key
        return key


class MutableTranslator(FakeTranslator):
    def __init__(self, suffix: str = ""):
        self.suffix = suffix
        self.translations = {}

    def translate(self, key: str, **kwargs):
        base = super().translate(key, **kwargs)
        return f"{base}{self.suffix}"


class FakeSettingsManager:
    def __init__(self, overrides: dict | None = None):
        self.store = deepcopy(default_values.DEFAULT_SETTINGS_BASE)
        if overrides:
            self.store.update(deepcopy(overrides))
        self.update_calls: list[dict] = []

    def get_setting(self, key, default=None):
        return deepcopy(self.store.get(key, default))

    def update_settings(self, updates, save_immediately=True):
        self.update_calls.append(deepcopy(updates))
        self.store.update(deepcopy(updates))

    def set_setting(self, key, value, save_immediately=True):
        self.store[key] = deepcopy(value)


class FakeDetachableManager:
    def __init__(self):
        self.preview_appearance_calls: list[dict] = []
        self.preview_width_calls: list[dict] = []
        self.apply_styles_calls = 0
        self.set_uniform_width_calls: list[int] = []
        self.set_widths_calls: list[dict] = []
        self._widths = {"cpu": 220, "ram": 180}

    def preview_widget_appearance(self, settings):
        self.preview_appearance_calls.append(deepcopy(settings))

    def preview_widget_widths(self, widths):
        self.preview_width_calls.append(deepcopy(widths))

    def get_active_widget_widths(self):
        return deepcopy(self._widths)

    def apply_styles_to_all_active_widgets(self):
        self.apply_styles_calls += 1

    def set_uniform_widget_width(self, width: int):
        self.set_uniform_width_calls.append(width)
        self._widths = {key: width for key in self._widths}

    def set_widget_widths(self, widths: dict):
        self.set_widths_calls.append(deepcopy(widths))
        for key, width in widths.items():
            if key in self._widths:
                self._widths[key] = int(width)


class FakeUIManager:
    def __init__(self, metric_widgets: dict | None = None):
        self.apply_styles_calls = 0
        self.metric_widgets = metric_widgets or {}

    def apply_styles(self):
        self.apply_styles_calls += 1


class FakeTrayIcon:
    def icon(self):
        return QIcon()


class FakeTrayIconManager:
    def __init__(self):
        self.tray_icon = FakeTrayIcon()
        self.update_tray_icon_calls = 0

    def update_tray_icon(self):
        self.update_tray_icon_calls += 1


class FakeMainWindow(QWidget):
    def __init__(
        self,
        settings_overrides: dict | None = None,
        translator=None,
        ui_manager: FakeUIManager | None = None,
        history_manager=None,
        hw_manager=None,
        context=None,
        action_handler=None,
    ):
        super().__init__()
        self.translator = translator or FakeTranslator()
        self.settings_manager = FakeSettingsManager(settings_overrides)
        self.detachable_manager = FakeDetachableManager()
        self.ui_manager = ui_manager or FakeUIManager()
        self.tray_icon_manager = FakeTrayIconManager()
        self.history_manager = history_manager
        self.hw_manager = hw_manager
        self.context = context or SimpleNamespace(data_handler=SimpleNamespace(custom_sensors={}))
        self.action_handler = action_handler or SimpleNamespace(
            refresh_custom_sensors=lambda: None,
            sync_after_hardware_change=lambda: None,
            show_help_window=lambda: None,
            toggle_all_widgets=lambda: None,
        )

    def pause_worker(self):
        return False

    def resume_worker(self, was_running: bool):
        return None


class FakeHistoryManager:
    def __init__(self, data=None, stats=None):
        self.data = data or {}
        self.stats = stats or {}
        self.start_calls = 0
        self.stop_calls = 0
        self.interval_updates: list[int] = []
        self.duration_updates: list[int] = []
        self.file_size_updates: list[int] = []

    def get_data_for_metrics(self, metric_keys, hours_ago=None):
        return {key: deepcopy(self.data.get(key, [])) for key in metric_keys}

    def get_session_stats(self, metric_key, hours_ago=None):
        return deepcopy(self.stats.get(metric_key, {"min": None, "max": None, "avg": None}))

    def start_monitoring(self):
        self.start_calls += 1

    def stop_monitoring(self):
        self.stop_calls += 1

    def set_interval(self, value):
        self.interval_updates.append(value)

    def set_max_duration(self, value):
        self.duration_updates.append(value)

    def set_max_file_size(self, value):
        self.file_size_updates.append(value)


class FakeHardwareManager:
    def __init__(self, hardware=None, sensor_cache=None):
        hardware = hardware or []
        self.sensor_cache = sensor_cache or {}
        self.cache_updated = False
        self.hardware_error = None
        self.provider_name = "fake"

        devices = []
        sensors = []
        values = {}
        kind_map = {
            "cpu": DeviceKind.CPU,
            "gpunvidia": DeviceKind.GPU,
            "gpuamd": DeviceKind.GPU,
            "motherboard": DeviceKind.MOTHERBOARD,
            "storage": DeviceKind.STORAGE,
        }
        sensor_kind_map = {
            "temperature": SensorKind.TEMPERATURE,
            "clock": SensorKind.CLOCK,
            "load": SensorKind.LOAD,
            "power": SensorKind.POWER,
        }
        for hardware_item in hardware:
            device_id = str(hardware_item.Identifier)
            devices.append(DeviceInfo(
                id=device_id,
                provider="fake",
                native_id=device_id,
                name=hardware_item.Name,
                kind=kind_map.get(
                    str(hardware_item.HardwareType).lower(),
                    DeviceKind.OTHER,
                ),
            ))
            for sensor_item in hardware_item.Sensors:
                sensor_id = str(sensor_item.Identifier)
                sensor_type = str(sensor_item.SensorType).lower()
                sensors.append(SensorInfo(
                    id=sensor_id,
                    provider="fake",
                    native_id=sensor_id,
                    device_id=device_id,
                    name=sensor_item.Name,
                    kind=sensor_kind_map.get(sensor_type, SensorKind.OTHER),
                    unit="",
                ))
                if sensor_item.Value is not None:
                    values[sensor_id] = float(sensor_item.Value)

        self.catalog = HardwareCatalog.from_iterables(devices, sensors)
        self._snapshot = SensorSnapshot(values=values)

    @property
    def capabilities(self):
        return CapabilitySet.from_catalog(self.catalog)

    @property
    def hardware_available(self):
        return bool(self.catalog.sensors)

    def read_snapshot(self):
        return self._snapshot

    def run_sensor_diagnosis(self):
        return "diagnosis"

    def test_sensor_recognition(self, sensor_name, hardware_name):
        return f"{sensor_name}@{hardware_name}"

    def redetect_hardware(self, reset_cache=False):
        return SimpleNamespace(success=True, message="ok")


def make_simple_namespace(**kwargs):
    return SimpleNamespace(**kwargs)
