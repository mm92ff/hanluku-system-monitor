#!/usr/bin/env python3
"""Load every desktop entry through GLib/GIO, not only a text parser."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import shutil
import tempfile


def _load_gio():
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError) as exc:
        raise SystemExit(
            "PyGObject/GIO is required for desktop validation "
            "(Ubuntu/Debian package: python3-gi)."
        ) from exc
    return Gio, GLib


def executable_name(path: Path, glib) -> str:
    keyfile = glib.KeyFile()
    keyfile.load_from_file(str(path.resolve()), glib.KeyFileFlags.NONE)
    commandline = keyfile.get_string("Desktop Entry", "Exec")
    arguments = shlex.split(commandline)
    if not arguments:
        raise ValueError("Exec is empty")
    return arguments[0]


def validate(path: Path, gio) -> list[str]:
    errors: list[str] = []
    absolute = path.resolve()
    try:
        entry = gio.DesktopAppInfo.new_from_filename(str(absolute))
    except Exception as exc:
        return [f"{path}: GLib could not parse the file: {exc}"]
    if entry is None:
        return [f"{path}: GIO did not create a DesktopAppInfo"]
    if not entry.get_name().strip():
        errors.append(f"{path}: Name is empty")
    if not (entry.get_executable() or "").strip():
        errors.append(f"{path}: Exec does not resolve to an executable")
    if not (entry.get_commandline() or "").strip():
        errors.append(f"{path}: Exec does not resolve to a command line")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("desktop_files", nargs="+", type=Path)
    args = parser.parse_args()
    gio, glib = _load_gio()
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="desktop-validator-") as directory:
        stub_directory = Path(directory)
        for desktop_file in args.desktop_files:
            try:
                executable = executable_name(desktop_file, glib)
            except Exception as exc:
                errors.append(f"{desktop_file}: cannot read Exec through GLib: {exc}")
                continue
            if shutil.which(executable) is None and "/" not in executable:
                stub = stub_directory / executable
                stub.touch()
                stub.chmod(0o700)
        os.environ["PATH"] = f"{stub_directory}{os.pathsep}{os.environ.get('PATH', '')}"
        errors.extend(
            error
            for desktop_file in args.desktop_files
            for error in validate(desktop_file, gio)
        )
    if errors:
        print("\n".join(errors))
        return 1
    print(f"GLib/GIO accepted {len(args.desktop_files)} desktop entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
