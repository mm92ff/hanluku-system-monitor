#!/usr/bin/env python3
"""Build the current Linux source and package it as an executable AppImage."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from importlib.metadata import version
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop-copy', action='store_true')
    parser.add_argument('--appimagetool', default=shutil.which('appimagetool'))
    parser.add_argument('--runtime-file', type=Path, help='Use a local AppImage runtime')
    parser.add_argument('--reuse-bundle', action='store_true', help='Package the existing Linux bundle')
    args = parser.parse_args()
    if platform.system() != 'Linux' or not args.appimagetool:
        parser.error('Linux and appimagetool are required.')
    root = Path(__file__).resolve().parent.parent
    environment = os.environ.copy()
    environment.pop('LD_LIBRARY_PATH', None)
    environment['HANLUKU_PYTHON'] = sys.executable
    bundle = root / 'dist/hanluku-system-monitor'
    if not args.reuse_bundle:
        subprocess.run(['bash', str(root / 'scripts/build-linux.sh')], cwd=root, env=environment, check=True)
    executable = bundle / 'hanluku-system-monitor'
    if not executable.is_file() or not os.access(executable, os.X_OK):
        parser.error(f'Linux bundle executable is missing or not executable: {bundle}')
    build_time = datetime.now().strftime('%Y%m%d-%H%M%S')
    app_version = version('hanluku-system-monitor')
    architecture = platform.machine()
    output = root / 'dist' / f'Hanluku-System-Monitor-{app_version}-{build_time}-{architecture}.AppImage'
    with tempfile.TemporaryDirectory(prefix='hanluku-appdir-') as temporary:
        appdir = Path(temporary) / 'Hanluku.AppDir'
        shutil.copytree(bundle, appdir / 'usr/lib/hanluku-system-monitor')
        shutil.copy2(root / 'packaging/hanluku-system-monitor.desktop', appdir / 'hanluku-system-monitor.desktop')
        shutil.copy2(root / 'src/hanluku_system_monitor/assets/icons/phoenix_outline_on_dark.png', appdir / 'hanluku-system-monitor.png')
        (appdir / '.DirIcon').symlink_to('hanluku-system-monitor.png')
        launcher = appdir / 'AppRun'
        launcher.write_text('#!/bin/sh\napp_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\nexec "$app_dir/usr/lib/hanluku-system-monitor/hanluku-system-monitor" "$@"\n', encoding='utf-8')
        launcher.chmod(0o755)
        environment.update(ARCH=architecture, VERSION=app_version, APPIMAGE_EXTRACT_AND_RUN='1')
        command = [args.appimagetool, '--no-appstream']
        if args.runtime_file is not None:
            command.extend(['--runtime-file', str(args.runtime_file.resolve())])
        subprocess.run([*command, str(appdir), str(output)], cwd=root, env=environment, check=True)
    output.chmod(0o755)
    with output.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    output.with_name(output.name + '.sha256').write_text(f'{digest}  {output.name}\n')
    print(f'AppImage: {output}', flush=True)
    if args.desktop_copy:
        desktop = Path(subprocess.check_output(['xdg-user-dir', 'DESKTOP'], text=True).strip())
        destination = desktop / output.name
        shutil.copy2(output, destination)
        with destination.open('rb') as stream:
            assert hashlib.file_digest(stream, 'sha256').hexdigest() == digest
        print(f'Desktop: {destination}', flush=True)


if __name__ == '__main__':
    main()
