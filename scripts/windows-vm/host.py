#!/usr/bin/env python3
"""Prepare/submit/verify authorized Hanluku jobs; never start or stop a VM."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

from common import (SCHEMA, SENSITIVE, check_job, check_report, digest, marker,
                    project_version, read_json, write_json)

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def virsh(config, *arguments):
    return subprocess.check_output(['virsh', '-c', config['connection'], *arguments],
                                   text=True, timeout=20, env=os.environ | {'LC_ALL': 'C'}).strip()


def inspect(config):
    required = {'vm', 'connection', 'host_share', 'guest_share', 'guest_workspace', 'guest_python', 'wheelhouse'}
    if set(config) != required or not all(isinstance(v, str) and v for v in config.values()):
        raise ValueError('Use only the documented non-secret configuration fields')
    state = virsh(config, 'domstate', config['vm'])
    if state != 'running':
        raise ValueError('VM must already be running; this tool will not start it: ' + state)
    uri = virsh(config, 'domdisplay', config['vm'])
    if not uri.startswith('spice://'):
        raise ValueError('An available SPICE display is required')
    return {'vm': config['vm'], 'state': state, 'spice': uri}


def command(job, phase):
    share = PureWindowsPath(job['guest_share'])
    result = subprocess.list2cmdline([job['guest_python'], str(share / 'guest.py'),
                                     '--job', str(share / 'job.json'), '--phase', phase])
    if len(result) > 240:
        raise ValueError('Run command exceeds 240 characters; shorten the share/work paths')
    return result


def prepare(args):
    config = read_json(args.config)
    current = inspect(config)
    version = project_version(ROOT)
    run_id = datetime.now(timezone.utc).strftime('w%m%d%H%M%S-') + uuid.uuid4().hex[:6]
    directory = Path(config['host_share']).expanduser().resolve() / run_id
    directory.mkdir(parents=True, exist_ok=False)
    job = {'schema': SCHEMA, 'run_id': run_id, 'nonce': uuid.uuid4().hex, 'version': version,
           'guest_root': str(PureWindowsPath(config['guest_workspace']) / run_id),
           'guest_share': str(PureWindowsPath(config['guest_share']) / run_id),
           'guest_python': config['guest_python'], 'wheelhouse': config['wheelhouse'],
           'build_exe': args.build_exe, 'existing_exe': args.existing_exe,
           'source_sha256': '0' * 64}
    if args.build_exe and args.existing_exe:
        raise ValueError('Choose building or an existing guest EXE')
    if args.existing_exe and not PureWindowsPath(args.existing_exe).is_absolute():
        raise ValueError('existing-exe must be an absolute Windows path')
    archive = directory / 'source.zip'
    files = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT).decode().split('\0')
    allowed_dirs = {'src', 'tests', 'scripts', 'packaging', 'docs', 'plans', '.github', '__bat_scripts'}
    allowed_root = {'AGENTS.md', 'pyproject.toml', 'README.md', 'CHANGELOG.md', 'LICENSE',
                    'THIRD_PARTY_NOTICES.md', 'pytest.ini', 'MANIFEST.in', '.gitignore',
                    'create-project-backup.sh', 'create-project-backup.bat', 'start-hanluku-system-monitor.bat',
                    'main.py', 'requirements.txt', 'requirements-dev.txt'}
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
        for name in sorted(set(files)):
            path = ROOT / name
            if not name or not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                continue
            parts = Path(name).parts
            if not (parts[0] in allowed_dirs or name in allowed_root or (len(parts) == 1 and path.suffix == '.desktop')):
                continue
            if (any(p in {'.venv', '__pycache__', '.git'} or p.endswith('.egg-info') for p in parts)
                    or path.suffix in {'.pyc', '.pem', '.key', '.pfx'} or path.name.startswith('.env') or SENSITIVE.search(path.name)):
                continue
            output.write(path, name)
    job['source_sha256'] = digest(archive)
    check_job(job)
    for phase in ('source', 'runtime'):
        (directory / (phase + '-command.txt')).write_text(command(job, phase), encoding='utf-8')
    for name in ('common.py', 'guest.py', 'runtime.py', 'gui.py'):
        shutil.copy2(HERE / name, directory / name)
    write_json(directory / 'job.json', job)
    write_json(directory / 'host.json', {'config': config, 'inspection': current})
    print(directory)


def load(directory):
    directory = directory.resolve()
    job = read_json(directory / 'job.json')
    check_job(job)
    if directory.name != job['run_id']:
        raise ValueError('Run directory does not match job')
    if digest(directory / 'source.zip') != job['source_sha256']:
        raise ValueError('Prepared sources changed')
    return directory, job, read_json(directory / 'host.json')['config']


def submit(args):
    import fcntl
    directory, job, config = load(args.run_dir)
    current = inspect(config)
    target = directory / (args.phase + '-transport.json')
    if target.exists():
        raise ValueError('Transport result already exists; inspect it or prepare a new run')
    if args.phase == 'runtime':
        source = read_json(directory / 'source.json')
        check_report(job, source, 'source')
        if not source.get('artifact'):
            raise ValueError('No EXE requested/prepared for this run')
    lock_path = Path(tempfile.gettempdir()) / ('hanluku-vm-spice-' + str(os.getuid()) + '.lock')
    with lock_path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another own SPICE command session is active')
        subprocess.run(['/usr/bin/python3', str(HERE / 'spice_run.py'), '--vm', config['vm'],
                        '--connection', config['connection'], '--uri', current['spice'],
                        '--command-file', str(directory / (args.phase + '-command.txt')),
                        '--marker', marker(job, args.phase), '--progress-marker', marker(job, 'progress'),
                        '--result', str(target), '--timeout', str(args.timeout)], check=True)
    report = read_json(target)
    check_report(job, report, args.phase)
    print(args.phase + ': passed (guest result and identity checked)')


def record(args):
    directory, job, _ = load(args.run_dir)
    source = read_json(directory / 'source.json')
    check_report(job, source, 'source')
    if args.evidence.is_symlink():
        raise ValueError('Evidence must not be a symlink')
    evidence = args.evidence.resolve()
    if not evidence.is_file() or not evidence.is_relative_to(directory):
        raise ValueError('Evidence must be an existing regular file inside this run')
    if not args.note.strip():
        raise ValueError('Describe the observed result')
    report = read_json(directory / 'manual.json') if (directory / 'manual.json').exists() else {'run_id': job['run_id'], 'nonce': job['nonce'], 'version': job['version'], 'artifact_sha256': source['artifact']['sha256'], 'checks': {}}
    if report['run_id'] != job['run_id'] or report['nonce'] != job['nonce']:
        raise ValueError('Wrong manual report')
    report['checks'][args.check] = {'passed': args.result == 'passed', 'note': args.note,
                                    'evidence': str(evidence.relative_to(directory)), 'sha256': digest(evidence)}
    write_json(directory / 'manual.json', report)


def finish(args):
    directory, job, _ = load(args.run_dir)
    source = read_json(directory / 'source.json')
    check_report(job, source, 'source')
    if source.get('artifact'):
        runtime = read_json(directory / 'runtime.json')
        check_report(job, runtime, 'runtime')
        artifact = source['artifact']
        filename = artifact['filename']
        if not isinstance(filename, str) or Path(filename).name != filename or PureWindowsPath(filename).name != filename or ':' in filename or not filename.lower().endswith('.exe'):
            raise ValueError('Unsafe artifact filename')
        if (directory / filename).is_symlink():
            raise ValueError('Artifact must not be a symlink')
        if runtime['artifact']['sha256'] != artifact['sha256'] or digest(directory / artifact['filename']) != artifact['sha256']:
            raise ValueError('Artifact changed or wrong EXE was tested')
        manual = read_json(directory / 'manual.json')
        if any(manual.get(k) != v for k, v in {'run_id': job['run_id'], 'nonce': job['nonce'], 'version': job['version'], 'artifact_sha256': artifact['sha256']}.items()):
            raise ValueError('Manual evidence belongs to a different artifact/run')
        for key in ('normal_start', 'help_version', 'quit_menu'):
            if key not in manual.get('checks', {}):
                raise ValueError('Missing manual evidence: ' + key)
            check = manual['checks'][key]
            evidence = (directory / check['evidence']).resolve()
            if not check['passed'] or not evidence.is_relative_to(directory) or digest(evidence) != check['sha256']:
                raise ValueError('Missing/changed manual evidence: ' + key)
        if args.copy_desktop:
            desktop = Path(subprocess.check_output(['xdg-user-dir', 'DESKTOP'], text=True).strip())
            target = desktop / artifact['filename']
            if target.exists() and digest(target) != artifact['sha256']:
                raise ValueError('Refusing to overwrite a different Desktop file')
            shutil.copy2(directory / artifact['filename'], target)
            if digest(target) != artifact['sha256']:
                raise ValueError('Desktop copy hash mismatch')
    elif args.copy_desktop:
        raise ValueError('Source-only job has no Desktop artifact')
    summary = {'schema': SCHEMA, 'run_id': job['run_id'], 'version': job['version'], 'passed': True,
               'scope': 'source+wheel+native-gui+exe+manual' if source.get('artifact') else 'source+wheel+native-gui',
               'source_sha256': job['source_sha256'], 'tests': source['tests'], 'artifact': source.get('artifact'),
               'desktop_copy': args.copy_desktop}
    write_json(directory / 'summary.json', summary)
    print(directory / 'summary.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('inspect'); p.add_argument('--config', type=Path, required=True)
    p = sub.add_parser('prepare'); p.add_argument('--config', type=Path, required=True)
    p.add_argument('--build-exe', action='store_true', help='Only with an authorized EXE build')
    p.add_argument('--existing-exe', help='Absolute guest path; test an existing EXE instead of building')
    for name in ('submit', 'record', 'finish', 'screenshot'):
        p = sub.add_parser(name); p.add_argument('run_dir', type=Path)
        if name == 'submit':
            p.add_argument('--phase', choices=('source', 'runtime'), required=True); p.add_argument('--timeout', type=int, default=1800)
        elif name == 'record':
            p.add_argument('--check', choices=('normal_start', 'help_version', 'quit_menu'), required=True)
            p.add_argument('--result', choices=('passed', 'failed'), required=True)
            p.add_argument('--evidence', type=Path, required=True); p.add_argument('--note', required=True)
        elif name == 'finish': p.add_argument('--copy-desktop', action='store_true')
        else: p.add_argument('--name', required=True)
    args = parser.parse_args()
    try:
        if args.action == 'inspect': print(inspect(read_json(args.config)))
        elif args.action == 'prepare': prepare(args)
        elif args.action == 'submit': submit(args)
        elif args.action == 'record': record(args)
        elif args.action == 'finish': finish(args)
        else:
            directory, _, config = load(args.run_dir)
            if Path(args.name).name != args.name or not args.name.endswith('.png'):
                raise ValueError('Use one PNG filename')
            target = directory / args.name
            if target.exists(): raise ValueError('Screenshot already exists; use a new evidence name')
            print(virsh(config, 'screenshot', config['vm'], str(target)))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
