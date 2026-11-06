"""Stable fan-widget identities and presentation shared by data and UI code."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re

from hanluku_system_monitor.hardware.models import DeviceKind, HardwareCatalog, SensorKind

FAN_GROUPS = ('cpu', 'gpu', 'chassis', 'other')


def fan_metric_key(sensor_id: str) -> str:
    return 'fan_' + hashlib.sha256(sensor_id.encode('utf-8')).hexdigest()[:20]


def valid_rpm(value) -> float | None:
    try:
        rpm = float(value)
        return rpm if math.isfinite(rpm) and rpm >= 0 else None
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class FanWidget:
    sensor_id: str
    name: str
    source: str
    group: str
    color: str
    present: bool

    @property
    def key(self) -> str:
        return fan_metric_key(self.sensor_id)


def fan_widgets(hardware, settings) -> list[FanWidget]:
    catalog = getattr(hardware, 'catalog', HardwareCatalog())
    configured = settings.get_setting('fan_widgets', {})
    configured = configured if isinstance(configured, dict) else {}
    devices = {device.id: device for device in catalog.devices}
    found = {}
    for sensor in catalog.sensors:
        if sensor.kind != SensorKind.FAN or sensor.unit.upper() != 'RPM':
            continue
        device = devices.get(sensor.device_id)
        kind = device.kind if device else DeviceKind.OTHER
        visited = set()
        while device and device.id not in visited:
            visited.add(device.id)
            if device.kind in (DeviceKind.GPU, DeviceKind.CPU):
                kind = device.kind
                break
            device = devices.get(device.parent_id)
        label = sensor.name.lower()
        group = ('gpu' if kind == DeviceKind.GPU else
                 'cpu' if kind == DeviceKind.CPU or re.search(r'\bcpu\b', label) else
                 'chassis' if re.search(r'\b(chassis|case|sys|system)\b', label) else 'other')
        source_device = devices.get(sensor.device_id)
        source = f'{source_device.name} · {sensor.name}' if source_device else sensor.name
        found[sensor.id] = (source, group)

    result = []
    # Saved mappings remain identifiable when a sensor temporarily disappears.
    for sensor_id in dict.fromkeys([*found, *configured]):
        config = configured.get(sensor_id, {})
        config = config if isinstance(config, dict) else {}
        source, default_group = found.get(sensor_id, (str(config.get('source', sensor_id)), 'other'))
        group = config.get('group', default_group)
        result.append(FanWidget(
            sensor_id=sensor_id,
            name=str(config.get('name') or source),
            source=source,
            group=group if group in FAN_GROUPS else 'other',
            color=str(config.get('color') or '#00AAFF'),
            present=sensor_id in found,
        ))
    return result
