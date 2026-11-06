"""Read-only CPU package energy and thermal-throttle counters.

A missing source or denied permission is unknown, never a zero measurement.
"""
from __future__ import annotations

import math
from pathlib import Path
import re
import time


class CpuDiagnostics:
    def __init__(self, power_root=Path('/sys/class/powercap'), cpu_root=Path('/sys/devices/system/cpu'), clock=time.monotonic):
        self.power_root = Path(power_root)
        self.cpu_root = Path(cpu_root)
        self.clock = clock
        self._energy = {}
        self._throttle = {}

    def _package_power(self):
        now = self.clock()
        powers = []
        current = {}
        try:
            zones = sorted(self.power_root.iterdir())
        except OSError:
            self._energy = {}
            return None
        for zone in zones:
            if not re.fullmatch(r'(intel|amd)-rapl:\d+', zone.name):
                continue
            try:
                if not (zone / 'name').read_text().strip().startswith('package'):
                    continue
                energy = int((zone / 'energy_uj').read_text())
                limit = int((zone / 'max_energy_range_uj').read_text())
                if limit <= 0 or not 0 <= energy < limit:
                    raise ValueError('invalid energy counter')
                key = str(zone.resolve())
                current[key] = (energy, now, limit)
                previous = self._energy.get(key)
                if previous is None or previous[2] != limit:
                    powers.append(None)
                    continue
                delta = energy - previous[0]
                elapsed = now - previous[1]
                if delta < 0:
                    # Only accept an unambiguous boundary rollover. A reset
                    # elsewhere re-establishes the baseline instead.
                    if previous[0] >= limit * .9 and energy <= limit * .1:
                        delta += limit
                    else:
                        powers.append(None)
                        continue
                watts = delta / 1_000_000 / elapsed if elapsed > 0 else None
                powers.append(watts if watts is not None and math.isfinite(watts) and watts >= 0 else None)
            except (OSError, ValueError):
                powers.append(None)
        self._energy = current
        if not powers or any(value is None for value in powers):
            return None
        return sum(powers)

    def _thermal_throttle_event(self):
        try:
            paths = sorted(self.cpu_root.glob('cpu[0-9]*/thermal_throttle/*_throttle_count'))
            current = {str(path): int(path.read_text()) for path in paths}
        except (OSError, ValueError):
            self._throttle = {}
            return None
        previous, self._throttle = self._throttle, current
        if not current or current.keys() != previous.keys():
            return None
        if any(value < previous[key] or value < 0 for key, value in current.items()):
            return None
        return int(any(value > previous[key] for key, value in current.items()))

    def collect(self):
        return {'cpu_power_w': self._package_power(), 'cpu_throttle_event': self._thermal_throttle_event()}
