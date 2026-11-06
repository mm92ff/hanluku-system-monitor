"""Windows-only source/build phase and elevated-runtime supervisor."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET

from common import (check_job, check_report, digest, extract_sources, identity,
                    isolated_env, marker, project_version, read_json, write_json)


def clipboard(value):
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    kernel.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    user.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user.SetClipboardData.restype = wintypes.HANDLE
    payload = (value + '\0').encode('utf-16-le')
    for _ in range(30):
        if user.OpenClipboard(None): break
        time.sleep(.1)
    else: return
    try:
        user.EmptyClipboard()
        handle = kernel.GlobalAlloc(0x0002, len(payload))
        address = kernel.GlobalLock(handle)
        ctypes.memmove(address, payload, len(payload))
        kernel.GlobalUnlock(handle)
        user.SetClipboardData(13, handle)
    finally:
        user.CloseClipboard()


def publish(job, kind, report):
    write_json(Path(job['guest_share']) / (kind + '.json'), report)
    clipboard(marker(job, kind) + json.dumps(report))


def progress(job, stage, **details):
    status = identity(job, 'progress') | {'stage': stage, **details}
    write_json(Path(job['guest_share']) / 'progress.json', status)
    clipboard(marker(job, 'progress') + json.dumps(status))


def stop_owned(process):
    if process.poll() is None:
        subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=True)
        process.wait(timeout=20)


def run(job, name, arguments, env, cwd, timeout=900):
    progress(job, name)
    log_path = Path(job['guest_share']) / (name + '.log')
    with log_path.open('w', encoding='utf-8') as log:
        process = subprocess.Popen([str(a) for a in arguments], cwd=cwd, env=env,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=0x08000000)
        try: code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_owned(process)
            raise RuntimeError('Timed out: ' + name)
    if code: raise RuntimeError(name + ' failed, exit ' + str(code) + '; inspect ' + str(log_path))
    return code


def junit(path):
    suites = ET.parse(path).getroot()
    results = [suites] if suites.tag == 'testsuite' else list(suites.iter('testsuite'))
    summary = {key: sum(int(s.attrib.get(key, 0)) for s in results) for key in ('tests', 'failures', 'errors', 'skipped')}
    summary['passed'] = summary['tests'] - summary['failures'] - summary['errors'] - summary['skipped']
    if summary['passed'] <= 0 or summary['errors'] or summary['failures']:
        raise ValueError('No successful test result: ' + str(summary))
    return summary


def source_phase(job):
    work, share = Path(job['guest_root']), Path(job['guest_share'])
    report = identity(job, 'source') | {'passed': False, 'stages': {}}
    try:
        work.mkdir(parents=True, exist_ok=False)
        write_json(work / 'job.json', job)
        project = work / 'p'
        extract_sources(share / 'source.zip', project, job['source_sha256'])
        if project_version(project) != job['version']:
            raise ValueError('Prepared source version mismatch')
        env = isolated_env(work, 'source')
        report['environment'] = {'windows': platform.version(), 'bits': platform.architecture()[0],
                                 'python': platform.python_version(), 'qt_platform': 'windows'}
        python = work / 'v/Scripts/python.exe'
        stage = lambda name, args, cwd=project, timeout=900: run(job, name, args, env, cwd, timeout)
        report['stages']['venv'] = stage('venv', [sys.executable, '-m', 'venv', work / 'v'])
        if job['build_exe']:
            report['stages']['tcltk'] = stage('tcltk', [python, '-c', 'import tkinter; print(tkinter.TkVersion)'])
        offline = ['--no-index', '--find-links', job['wheelhouse']]
        report['stages']['backend'] = stage('backend', [python, '-m', 'pip', 'install', *offline, '--upgrade', 'setuptools>=77', 'wheel'])
        report['stages']['install'] = stage('install', [python, '-m', 'pip', 'install', *offline, '--no-build-isolation', '-e', str(project) + '[dev]'])
        report['stages']['pip_check'] = stage('pip-check', [python, '-m', 'pip', 'check'])
        report['stages']['version'] = stage('version', [python, project / 'scripts/verify-release-version.py', 'v' + job['version']])
        if job['build_exe'] and '## [' + job['version'] + ']' not in (project / 'CHANGELOG.md').read_text(encoding='utf-8'):
            raise ValueError('Versioned changelog section required before EXE build')
        xml = share / 'pytest.xml'
        report['stages']['pytest'] = stage('pytest', [python, '-m', 'pytest', '-q', '--junitxml=' + str(xml)])
        report['tests'] = junit(xml)
        report['stages']['wheel_build'] = stage('wheel-build', [python, '-m', 'build', '--no-isolation', '--wheel', '--outdir', work / 'wheels'])
        wheels = list((work / 'wheels').glob('*.whl'))
        if len(wheels) != 1: raise ValueError('Expected exactly one freshly built wheel')
        wheel = wheels[0]
        report['stages']['wheel_env'] = stage('wheel-env', [sys.executable, '-m', 'venv', work / 'w'])
        wheel_python = work / 'w/Scripts/python.exe'
        report['stages']['wheel_install'] = stage('wheel-install', [wheel_python, '-m', 'pip', 'install', *offline, wheel])
        outside = work / 'outside'; outside.mkdir()
        code = "from pathlib import Path; import hanluku_system_monitor as p; assert p.__version__ == " + repr(job['version']) + "; root=Path(p.__file__).parent; assert not root.is_relative_to(Path(" + repr(str(project)) + ")); assert (root/'native/windows/LibreHardwareMonitorLib.dll').is_file(); import hanluku_system_monitor.core.help_translations; print(p.__version__)"
        report['stages']['wheel_import'] = stage('wheel-import', [wheel_python, '-c', code], outside)
        report['stages']['gui'] = stage('native-gui', [python, share / 'gui.py', '--job', work / 'job.json'], outside, 60)
        gui = read_json(share / 'gui.json')
        check_report(job, gui, 'gui')
        report['gui'] = gui['checks']
        if job['build_exe']:
            # Version comes from the prepared project; unique filename avoids replacing earlier builds.
            filename = 'Hanluku-' + job['version'] + '-Windows-' + job['run_id'] + '.exe'
            env['APP_NAME_OVERRIDE'] = filename[:-4]
            report['stages']['exe_build'] = stage('exe-build', [python, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', work / 'exe', '--workpath', work / 'build', project / 'packaging/windows.spec'], timeout=1800)
            executable = work / 'exe' / filename
        elif job.get('existing_exe'):
            executable = Path(job['existing_exe'])
            filename = 'Hanluku-' + job['version'] + '-Windows-' + job['run_id'] + '.exe'
        else:
            executable = None
        if executable:
            shutil.copy2(executable, share / filename)
            report['artifact'] = {'filename': filename, 'guest_path': str(executable),
                                  'sha256': digest(executable), 'bytes': executable.stat().st_size}
            if digest(share / filename) != report['artifact']['sha256']:
                raise ValueError('EXE transfer hash mismatch')
        report['passed'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    publish(job, 'source', report)
    return report['passed']


def runtime_phase(job):
    share, work = Path(job['guest_share']), Path(job['guest_root'])
    failure = identity(job, 'runtime') | {'passed': False, 'stages': {}}
    try:
        check_report(job, read_json(share / 'source.json'), 'source')
        runtime = work / 'runtime'
        runtime.mkdir(exist_ok=False)
        for name in ('common.py', 'guest.py', 'runtime.py'):
            shutil.copy2(share / name, work / name)
        python = work / 'v/Scripts/pythonw.exe'
        parameters = subprocess.list2cmdline([str(work / 'runtime.py'), '--job', str(work / 'job.json')])
        result = ctypes.windll.shell32.ShellExecuteW(None, 'runas', str(python), parameters, str(work), 1)
        if result <= 32: raise RuntimeError('UAC launch failed: ' + str(result))
        deadline, previous = time.monotonic() + 1000, None
        while time.monotonic() < deadline:
            if (runtime / 'result.json').exists():
                report = read_json(runtime / 'result.json')
                publish(job, 'runtime', report)
                return report.get('passed') is True
            if (runtime / 'status.json').exists():
                try:
                    state = read_json(runtime / 'status.json')
                    if state != previous:
                        progress(job, 'runtime', details=state); previous = state
                except (OSError, ValueError): pass
            time.sleep(1)
        raise RuntimeError('Runtime timeout; inspect the owned guest controller before any retry')
    except Exception:
        failure['error'] = traceback.format_exc()
        publish(job, 'runtime', failure)
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--phase', choices=('source', 'runtime'), required=True)
    args = parser.parse_args()
    if os.name != 'nt': parser.error('Run this phase inside Windows')
    job = read_json(args.job); check_job(job)
    return 0 if (source_phase(job) if args.phase == 'source' else runtime_phase(job)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
