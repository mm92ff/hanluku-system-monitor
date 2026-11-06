"""Elevated artifact tests; isolated profiles precede all application imports."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from common import check_job, check_report, digest, identity, isolated_env, read_json, write_json
from guest import run, stop_owned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt': parser.error('Run inside Windows')
    job = read_json(args.job); check_job(job)
    work, share = Path(job['guest_root']), Path(job['guest_share'])
    output = work / 'runtime'
    report = identity(job, 'runtime') | {'passed': False, 'stages': {}}
    process = None
    def state(name, **kw): write_json(output / 'status.json', {'stage': name, **kw})
    try:
        if not ctypes.windll.shell32.IsUserAnAdmin(): raise RuntimeError('Known runtime controller requires elevation')
        env = isolated_env(work, 'controller')
        # Also protect direct imports, not only child processes.
        os.environ['APPDATA'] = env['APPDATA']
        source = read_json(share / 'source.json'); check_report(job, source, 'source')
        artifact = source['artifact']
        fresh = output / 'fresh'; fresh.mkdir()
        exe = fresh / artifact['filename']
        shutil.copy2(share / artifact['filename'], exe)
        if list(fresh.iterdir()) != [exe] or digest(exe) != artifact['sha256']:
            raise ValueError('Fresh-folder EXE identity mismatch')
        report['artifact'] = artifact
        from PyInstaller.archive.readers import CArchiveReader
        archive = CArchiveReader(str(exe))
        names = {name.replace('\\', '/') for name in archive.toc}
        for suffix in ('native/windows/LibreHardwareMonitorLib.dll', 'native/windows/HidSharp.dll',
                       'assets/splash.png', 'assets/fonts/FiraCode-Regular.ttf'):
            if 'hanluku_system_monitor/' + suffix not in names: raise ValueError('Missing EXE resource: ' + suffix)
        namespace = {}
        exec(archive.open_embedded_archive('PYZ.pyz').extract('hanluku_system_monitor'), namespace)
        if namespace['__version__'] != job['version']: raise ValueError('Frozen package version mismatch')
        command = "$v=[Diagnostics.FileVersionInfo]::GetVersionInfo($args[0]); @{file=$v.FileVersion;product=$v.ProductVersion}|ConvertTo-Json -Compress"
        # Pass the trusted, locally generated path as a PowerShell literal, never encoded script input.
        command = command.replace('$args[0]', "'" + str(exe).replace("'", "''") + "'")
        metadata = json.loads(subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', command], text=True, timeout=30))
        if metadata != {'file': job['version'], 'product': job['version']}:
            raise ValueError('Windows file/product version mismatch: ' + str(metadata))
        report['versions'] = {'package': namespace['__version__'], **metadata}
        report['stages']['versions_resources'] = 0
        report['runs'] = []
        for provider in ('fake', 'auto'):
            state('smoke-' + provider)
            env = isolated_env(work, 'smoke-' + provider)
            env.update(HANLUKU_HARDWARE_PROVIDER=provider, HANLUKU_SMOKE_TEST_MS='3500')
            temporary = Path(env['TEMP']); before = {p.name for p in temporary.glob('_MEI*')}
            seen = set()
            process = subprocess.Popen([exe], cwd=fresh, env=env)
            deadline = time.monotonic() + 60
            while process.poll() is None and time.monotonic() < deadline:
                seen.update(p.name for p in temporary.glob('_MEI*') if p.name not in before)
                time.sleep(.2)
            if process.poll() is None: raise RuntimeError('EXE smoke timeout: ' + provider)
            time.sleep(.5)
            logs = list(Path(env['APPDATA']).rglob('monitor.log'))
            if len(logs) != 1: raise ValueError('Expected a fresh startup log')
            text = logs[0].read_text(encoding='utf-8')
            shutil.copy2(logs[0], share / ('exe-' + provider + '.log'))
            remaining = [p for p in seen if (temporary / p).exists()]
            if (process.returncode or not seen or remaining or 'SystemMonitor ist bereit' not in text
                    or 'Starting Hanluku-system-monitor ' + job['version'] not in text
                    or 'SystemMonitor erfolgreich beendet' not in text or 'CRITICAL' in text):
                raise ValueError('EXE smoke/log/extraction failed: ' + provider)
            if provider == 'auto' and ('Provider: windows_lhm' not in text or any(message in text for message in
                    ('Fehler bei LHM-Initialisierung', 'pythonnet/clr konnte nicht importiert', 'Erforderliche LHM-DLLs nicht gefunden'))):
                raise ValueError('Windows sensor library failed to load')
            report['runs'].append({'provider': provider, 'exitcode': process.returncode, 'extraction_cleaned': True})
        report['stages']['smokes'] = 0
        env = isolated_env(work, 'elevated-pytest')
        env.update(HANLUKU_HARDWARE_PROVIDER='auto', RUN_EXE_SMOKE='1', SMOKE_EXE_PATH=str(exe))
        report['stages']['pytest_exe'] = run(job, 'pytest-exe', [sys.executable, '-m', 'pytest', '-q', work / 'p/tests/test_exe_smoke.py', '--junitxml=' + str(share / 'exe-pytest.xml')], env, work / 'outside', 120)
        env = isolated_env(work, 'normal')
        env['HANLUKU_HARDWARE_PROVIDER'] = 'auto'
        env.pop('HANLUKU_SMOKE_TEST_MS', None)
        process = subprocess.Popen([exe], cwd=fresh, env=env)
        state('awaiting-manual-ui', pid=process.pid, version=job['version'], sha256=artifact['sha256'])
        try: code = process.wait(timeout=600)
        except subprocess.TimeoutExpired: raise RuntimeError('Normal EXE was not closed through its menu within 10 minutes')
        text = next(Path(env['APPDATA']).rglob('monitor.log')).read_text(encoding='utf-8')
        shutil.copy2(next(Path(env['APPDATA']).rglob('monitor.log')), share / 'exe-normal.log')
        if code or 'Starting Hanluku-system-monitor ' + job['version'] not in text or 'SystemMonitor erfolgreich beendet' not in text or 'CRITICAL' in text:
            raise ValueError('Normal EXE did not start/exit cleanly')
        report['stages']['normal_start_exit'] = 0
        report['manual_evidence_required'] = True
        report['passed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        if process is not None and process.poll() is None:
            stop_owned(process)
        write_json(output / 'result.json', report)
        state('complete', passed=report['passed'])
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
