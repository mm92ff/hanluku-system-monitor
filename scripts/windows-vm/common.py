"""Shared, dependency-free Windows VM job format and integrity checks."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import tomllib
import zipfile

SCHEMA = 1
SENSITIVE = re.compile(r'(client_secret|credentials|password|private.key)', re.I)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.part')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')
    temporary.replace(path)


def project_version(root):
    root = Path(root)
    version = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    tree = ast.parse((root / 'src/hanluku_system_monitor/__init__.py').read_text(encoding='utf-8'))
    internal = next(ast.literal_eval(node.value) for node in tree.body
                    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__version__' for t in node.targets))
    if internal != version or not re.fullmatch(r'[0-9][A-Za-z0-9.!+_-]*', version):
        raise ValueError('Package and project versions must match and be filename-safe')
    return version


def check_job(job):
    if job.get('schema') != SCHEMA or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', job.get('run_id', '')):
        raise ValueError('Invalid job schema/run ID')
    for field, size in [('nonce', 32), ('source_sha256', 64)]:
        if not re.fullmatch('[0-9a-f]{%d}' % size, job.get(field, '')):
            raise ValueError('Invalid ' + field)
    for field in ('guest_root', 'guest_share', 'guest_python', 'wheelhouse'):
        value = job[field]
        if any(c in value for c in '\r\n\0"%') or not PureWindowsPath(value).is_absolute():
            raise ValueError('Use an absolute, literal Windows path: ' + field)
    if not job['guest_python'].lower().endswith('python.exe'):
        raise ValueError('guest_python must identify the intended Python executable')
    if job['guest_root'].rstrip('\\/').split('\\')[-1] != job['run_id']:
        raise ValueError('Guest work directory must be scoped to this run ID')


def identity(job, kind):
    return {key: job[key] for key in ('schema', 'run_id', 'nonce', 'version', 'source_sha256')} | {'kind': kind}


def marker(job, kind):
    return 'HVM:' + job['run_id'] + ':' + job['nonce'] + ':' + kind + ':'


def check_report(job, report, kind):
    if any(report.get(key) != value for key, value in identity(job, kind).items()):
        raise ValueError('Stale or mismatched ' + kind + ' report')
    if report.get('passed') is not True:
        raise ValueError(kind + ' failed: ' + str(report.get('error', report.get('checks', 'no successful report'))))
    if not report.get('stages') or any(value != 0 for value in report['stages'].values()):
        raise ValueError('Missing/failed stages in ' + kind)


def extract_sources(archive_path, destination, expected_hash):
    if digest(archive_path) != expected_hash:
        raise ValueError('Source archive hash mismatch')
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    seen = set()
    with zipfile.ZipFile(archive_path) as archive:
        for entry in archive.infolist():
            name = entry.filename
            path = PurePosixPath(name)
            mode = entry.external_attr >> 16
            if (not name or '\\' in name or path.is_absolute() or '..' in path.parts
                    or PureWindowsPath(name).drive or stat.S_ISLNK(mode)
                    or any(':' in part for part in path.parts) or name.casefold() in seen):
                raise ValueError('Unsafe/duplicate archive member: ' + name)
            seen.add(name.casefold())
        archive.extractall(destination)


def isolated_env(work, name):
    work = Path(work)
    profile = work / 'profiles' / name
    temp = work / 'pytest-temp' / name
    profile.mkdir(parents=True, exist_ok=False)
    temp.mkdir(parents=True, exist_ok=False)
    environment = os.environ.copy()
    for key in ('PYTHONPATH', 'HANLUKU_SMOKE_TEST_MS', 'HANLUKU_HARDWARE_PROVIDER',
                'HANLUKU_DLL_DIR', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'LD_LIBRARY_PATH'):
        environment.pop(key, None)
    environment.update(APPDATA=str(profile), XDG_CONFIG_HOME=str(profile),
                       PYTEST_DEBUG_TEMPROOT=str(temp), QT_QPA_PLATFORM='windows',
                       PYTHONUTF8='1', PYTHONIOENCODING='utf-8',
                       RUN_EXE_SMOKE='0', RUN_LINUX_ARTIFACT_SMOKE='0')
    return environment
