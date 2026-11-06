from pathlib import Path
import sys

import pytest

from hanluku_system_monitor.monitoring.cpu_diagnostics import CpuDiagnostics


def zone(tmp_path, name='intel-rapl:0', energy=1000000, limit=1000000000):
    path = tmp_path / 'power' / name
    path.mkdir(parents=True, exist_ok=True)
    (path / 'name').write_text('package-' + name.split(':')[-1])
    (path / 'energy_uj').write_text(str(energy))
    (path / 'max_energy_range_uj').write_text(str(limit))
    return path


def collector(tmp_path, now):
    return CpuDiagnostics(tmp_path / 'power', tmp_path / 'cpu', clock=lambda: now[0])


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux powercap sysfs zone names are not Windows paths')
def test_package_power_baseline_zero_elapsed_and_watts(tmp_path):
    path = zone(tmp_path)
    now = [1.0]
    instance = collector(tmp_path, now)
    assert instance.collect()['cpu_power_w'] is None
    assert instance.collect()['cpu_power_w'] is None
    now[0] = 3
    (path / 'energy_uj').write_text('101000000')
    assert instance.collect()['cpu_power_w'] == 50
    now[0] = 4
    assert instance.collect()['cpu_power_w'] == 0


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux powercap sysfs zone names are not Windows paths')
def test_rollover_and_counter_reset_are_distinguished(tmp_path):
    path = zone(tmp_path, energy=990000000)
    now = [1]
    instance = collector(tmp_path, now)
    instance.collect()
    now[0] = 2
    (path / 'energy_uj').write_text('10000000')
    assert instance.collect()['cpu_power_w'] == 20
    now[0] = 3
    (path / 'energy_uj').write_text('100')
    assert instance.collect()['cpu_power_w'] is None
    now[0] = 4
    (path / 'energy_uj').write_text('1000100')
    assert instance.collect()['cpu_power_w'] == 1


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux powercap sysfs zone names are not Windows paths')
def test_permission_denied_never_becomes_zero_and_recovery_primes_again(tmp_path, monkeypatch):
    path = zone(tmp_path)
    now = [1]
    instance = collector(tmp_path, now)
    instance.collect()
    original = Path.read_text
    def denied(self, *args, **kwargs):
        if self == path / 'energy_uj':
            raise PermissionError('denied')
        return original(self, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'read_text', denied)
        now[0] = 2
        assert instance.collect()['cpu_power_w'] is None
    now[0] = 3
    assert instance.collect()['cpu_power_w'] is None


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux powercap sysfs zone names are not Windows paths')
def test_all_packages_required_and_subzones_excluded(tmp_path):
    first = zone(tmp_path)
    second = zone(tmp_path, 'intel-rapl:1')
    sub = zone(tmp_path, 'intel-rapl:0:0')
    now = [1]
    instance = collector(tmp_path, now)
    instance.collect()
    for path in (first, second, sub):
        (path / 'energy_uj').write_text('11000000')
    now[0] = 2
    assert instance.collect()['cpu_power_w'] == 20
    (second / 'energy_uj').unlink()
    now[0] = 3
    assert instance.collect()['cpu_power_w'] is None


def test_throttle_status_means_events_in_sample_interval(tmp_path):
    path = tmp_path / 'cpu/cpu0/thermal_throttle/core_throttle_count'
    path.parent.mkdir(parents=True)
    path.write_text('10')
    instance = collector(tmp_path, [1])
    assert instance.collect()['cpu_throttle_event'] is None
    assert instance.collect()['cpu_throttle_event'] == 0
    path.write_text('11')
    assert instance.collect()['cpu_throttle_event'] == 1
    assert instance.collect()['cpu_throttle_event'] == 0
    path.write_text('0')
    assert instance.collect()['cpu_throttle_event'] is None
    path.unlink()
    assert instance.collect()['cpu_throttle_event'] is None


def test_missing_sources_are_unknown(tmp_path):
    assert collector(tmp_path, [1]).collect() == {'cpu_power_w': None, 'cpu_throttle_event': None}
