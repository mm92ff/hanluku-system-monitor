import unittest
from types import SimpleNamespace

from hanluku_system_monitor.config.constants import SettingsKey
from hanluku_system_monitor.core.sensor_mapping import (
    diagnose_sensor_matching,
    get_available_sensors_for_hardware,
    is_hardware_compatible,
)
from hanluku_system_monitor.hardware.models import CapabilitySet
from hanluku_system_monitor.ui.ui_manager import UIManager
from hanluku_system_monitor.ui.widgets.custom_sensor_management_window import CustomSensorManagementWindow


class CustomSensorManagementRegressionTests(unittest.TestCase):
    def test_save_custom_sensor_does_nothing_without_identifier(self):
        events = []
        window = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: {},
                set_setting=lambda key, value: events.append(("set", key, value)),
            ),
            _load_custom_sensors=lambda: events.append("reload"),
            _notify_changes=lambda: events.append("notify"),
        )
        dialog = SimpleNamespace(
            get_display_name=lambda: "Manual CPU Temp",
            get_identifier=lambda: "",
            get_unit=lambda: "°C",
            sensor_data={},
        )

        CustomSensorManagementWindow._save_custom_sensor(window, dialog)

        self.assertEqual(events, [])

    def test_save_custom_sensor_persists_and_notifies(self):
        custom_sensors = {}
        events = []

        window = SimpleNamespace(
            settings_manager=SimpleNamespace(
                get_setting=lambda key, default=None: custom_sensors,
                set_setting=lambda key, value: events.append(("set", key, dict(value))),
            ),
            _load_custom_sensors=lambda: events.append("reload"),
            _notify_changes=lambda: events.append("notify"),
        )
        dialog = SimpleNamespace(
            get_display_name=lambda: "Manual CPU Temp",
            get_identifier=lambda: "/cpu/temp",
            get_unit=lambda: "°C",
            sensor_data={
                "sensor_type": "Temperature",
                "hardware_name": "CPU",
                "sensor_name": "Package",
            },
        )

        CustomSensorManagementWindow._save_custom_sensor(window, dialog)

        self.assertEqual(events[1:], ["reload", "notify"])
        saved_payload = events[0][2]
        self.assertEqual(len(saved_payload), 1)
        saved_sensor = next(iter(saved_payload.values()))
        self.assertEqual(saved_sensor["display_name"], "Manual CPU Temp")
        self.assertEqual(saved_sensor["identifier"], "/cpu/temp")
        self.assertEqual(saved_sensor["unit"], "°C")
        self.assertTrue(saved_sensor["enabled"])


class UIManagerCustomSensorRegressionTests(unittest.TestCase):
    def test_update_dynamic_metric_order_removes_stale_custom_sensor_keys(self):
        settings = {
            SettingsKey.METRIC_ORDER.value: ["cpu", "custom_old", "custom_live", "disk"],
            SettingsKey.CUSTOM_SENSORS.value: {
                "live": {"enabled": True},
                "disabled": {"enabled": False},
                "foreign": {"enabled": True, "compatible": False},
            },
        }
        events = []

        def get_setting(key, default=None):
            return settings.get(key, default)

        def set_setting(key, value):
            settings[key] = value
            events.append((key, value))

        manager = UIManager.__new__(UIManager)
        manager.settings_manager = SimpleNamespace(
            get_setting=get_setting,
            set_setting=set_setting,
        )
        manager.main_win = SimpleNamespace(
            hw_manager=SimpleNamespace(
                storage_sensors={},
                capabilities=CapabilitySet(),
            ),
        )

        UIManager.update_dynamic_metric_order(manager)

        self.assertEqual(settings[SettingsKey.METRIC_ORDER.value], ["cpu", "cpu_freq", "cpu_freq_max", "cpu_load_max", "cpu_power", "cpu_throttle", "custom_live", "disk"])
        self.assertEqual(events, [(SettingsKey.METRIC_ORDER.value, ["cpu", "cpu_freq", "cpu_freq_max", "cpu_load_max", "cpu_power", "cpu_throttle", "custom_live", "disk"])])


class SensorMappingRegressionTests(unittest.TestCase):
    @staticmethod
    def _make_sensor(name, sensor_type, identifier, value):
        return SimpleNamespace(
            Name=name,
            SensorType=sensor_type,
            Identifier=identifier,
            Value=value,
        )

    @classmethod
    def _make_hardware(cls, name, hardware_type, sensors=None, sub_hardware=None):
        return SimpleNamespace(
            Name=name,
            HardwareType=hardware_type,
            Sensors=sensors or [],
            SubHardware=sub_hardware or [],
            Update=lambda: None,
        )

    def test_is_hardware_compatible_rejects_motherboard_for_cpu_package_temp(self):
        cpu_hw = self._make_hardware("CPU", "Cpu")
        motherboard_hw = self._make_hardware("Board", "Motherboard")

        self.assertTrue(is_hardware_compatible("CPU_PACKAGE_TEMP", cpu_hw))
        self.assertFalse(is_hardware_compatible("CPU_PACKAGE_TEMP", motherboard_hw))

    def test_get_available_sensors_for_hardware_recursive_includes_subhardware(self):
        cpu_sensor = self._make_sensor("Tctl/Tdie", "Temperature", "cpu-temp", 55.0)
        cpu_hw = self._make_hardware("CPU CCD", "Cpu", sensors=[cpu_sensor])
        motherboard_hw = self._make_hardware("Board", "Motherboard", sub_hardware=[cpu_hw])

        sensors = get_available_sensors_for_hardware(motherboard_hw, recursive=True)

        self.assertEqual(len(sensors), 1)
        self.assertEqual(sensors[0]["hardware_name"], "CPU CCD")
        self.assertEqual(sensors[0]["name"], "Tctl/Tdie")

    def test_diagnose_sensor_matching_reports_recursive_tree_sensors(self):
        cpu_sensor = self._make_sensor("Tctl/Tdie", "Temperature", "cpu-temp", 55.0)
        cpu_hw = self._make_hardware("CPU CCD", "Cpu", sensors=[cpu_sensor])
        motherboard_hw = self._make_hardware("Board", "Motherboard", sub_hardware=[cpu_hw])

        report = diagnose_sensor_matching("CPU_PACKAGE_TEMP", motherboard_hw)

        self.assertIn("Hinweis: Hardware-Typ 'Motherboard' passt nicht", report)
        self.assertIn("Verfuegbare Sensoren im Baum von 'Board' (1):", report)
        self.assertIn("[CPU CCD] Tctl/Tdie", report)
