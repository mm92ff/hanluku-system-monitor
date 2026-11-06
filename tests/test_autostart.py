from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hanluku_system_monitor.utils.autostart import (
    AUTOSTART_FILENAME,
    WINDOWS_SHORTCUT_FILENAME,
    AutostartError,
    AutostartManager,
    LaunchCommand,
    resolve_launch_command,
)


pytestmark = pytest.mark.unit


def _write_file(path: Path, content: str = "launcher") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_resolve_project_launchers_for_linux_and_windows(tmp_path):
    root = tmp_path / "Hanluku Project"
    _write_file(root / "pyproject.toml", "[project]\nname='test'\n")
    linux_launcher = _write_file(root / "scripts" / "run-dev-linux.sh")
    windows_launcher = _write_file(root / "start-hanluku-system-monitor.bat")

    linux = resolve_launch_command(
        "linux", project_root=root, detect_project=False
    )
    windows = resolve_launch_command(
        "win32", project_root=root, detect_project=False
    )

    assert linux == LaunchCommand(
        linux_launcher.resolve(), ("--desktop",), root.resolve(), "project"
    )
    assert windows == LaunchCommand(
        windows_launcher.resolve(), (), root.resolve(), "project"
    )


def test_resolve_packaged_installed_and_python_module_commands(tmp_path):
    executable = _write_file(tmp_path / "bundle" / "hanluku-monitor")
    installed = _write_file(tmp_path / "bin" / "hanluku-system-monitor")

    packaged = resolve_launch_command(
        "linux",
        detect_project=False,
        executable=executable,
        frozen=True,
        command_lookup=lambda _name: None,
    )
    installed_command = resolve_launch_command(
        "linux",
        detect_project=False,
        executable=executable,
        frozen=False,
        command_lookup=lambda name: str(installed) if name == "hanluku-system-monitor" else None,
    )
    module = resolve_launch_command(
        "linux",
        detect_project=False,
        executable=executable,
        frozen=False,
        command_lookup=lambda _name: None,
    )

    assert packaged.source == "frozen"
    assert packaged.target == executable.resolve()
    assert packaged.arguments == ()
    assert installed_command.source == "installed"
    assert installed_command.target == installed.resolve()
    assert module == LaunchCommand(
        executable.resolve(),
        ("-m", "hanluku_system_monitor"),
        executable.resolve().parent,
        "python-module",
    )


def test_windows_python_module_prefers_pythonw(tmp_path):
    python = _write_file(tmp_path / "Python" / "python.exe")
    pythonw = _write_file(python.with_name("pythonw.exe"))

    command = resolve_launch_command(
        "windows",
        detect_project=False,
        executable=python,
        frozen=False,
        command_lookup=lambda _name: None,
    )

    assert command.target == pythonw.resolve()
    assert command.arguments == ("-m", "hanluku_system_monitor")


def test_linux_autostart_enable_validate_and_disable(tmp_path):
    launcher = _write_file(
        tmp_path / "Hanluku Project 100%" / "scripts" / "run-dev-linux.sh",
        "#!/usr/bin/env bash\nexit 0\n",
    )
    launcher.chmod(0o755)
    command = LaunchCommand(
        launcher.resolve(),
        ("--desktop", "argument with spaces"),
        launcher.parent.parent.resolve(),
        "project",
    )
    autostart_directory = tmp_path / "config" / "autostart"
    manager = AutostartManager(
        platform_name="linux",
        command=command,
        autostart_directory=autostart_directory,
    )

    assert manager.entry_path == autostart_directory / AUTOSTART_FILENAME
    assert manager.is_enabled() is False
    assert manager.set_enabled(True) is True

    content = manager.entry_path.read_text(encoding="utf-8")
    assert 'Exec="' in content
    assert "Hanluku Project 100%%" in content
    assert '"--desktop" "argument with spaces"' in content
    assert f"TryExec={launcher.resolve()}" in content
    if os.name != "nt":
        assert manager.entry_path.stat().st_mode & 0o777 == 0o644
    assert not list(autostart_directory.glob("*.tmp"))

    validator = shutil.which("desktop-file-validate")
    if validator:
        completed = subprocess.run(
            [validator, str(manager.entry_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr or completed.stdout

    assert manager.set_enabled(False) is False
    assert not manager.entry_path.exists()


def test_linux_autostart_honors_xdg_config_home_and_home_fallback(tmp_path):
    launcher = _write_file(tmp_path / "launcher")
    command = LaunchCommand(launcher)
    xdg_manager = AutostartManager(
        platform_name="linux",
        environment={"XDG_CONFIG_HOME": str(tmp_path / "xdg")},
        command=command,
    )
    home_manager = AutostartManager(
        platform_name="linux",
        environment={"HOME": str(tmp_path / "home")},
        command=command,
    )

    assert xdg_manager.entry_path == (
        tmp_path / "xdg" / "autostart" / AUTOSTART_FILENAME
    )
    assert home_manager.entry_path == (
        tmp_path / "home" / ".config" / "autostart" / AUTOSTART_FILENAME
    )


def test_windows_autostart_uses_current_user_startup_folder(tmp_path):
    target = _write_file(tmp_path / "Hanluku Monitor.exe")
    manager = AutostartManager(
        platform_name="windows",
        environment={"APPDATA": str(tmp_path / "AppData" / "Roaming")},
        command=LaunchCommand(target),
    )
    missing_appdata = AutostartManager(
        platform_name="windows",
        environment={},
        command=LaunchCommand(target),
    )

    assert manager.entry_path == (
        tmp_path
        / "AppData"
        / "Roaming"
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / WINDOWS_SHORTCUT_FILENAME
    )
    with pytest.raises(AutostartError, match="APPDATA"):
        _ = missing_appdata.entry_path


@pytest.mark.integration
@pytest.mark.desktop
@pytest.mark.skipif(os.name == "nt", reason="requires Linux GLib/GIO")
def test_current_linux_project_entry_is_accepted_by_glib_gio(tmp_path):
    system_python = Path("/usr/bin/python3")
    if not system_python.is_file():
        pytest.skip("system Python is not available")
    gi_probe = subprocess.run(
        [str(system_python), "-c", "import gi"],
        text=True,
        capture_output=True,
        check=False,
    )
    if gi_probe.returncode != 0:
        pytest.skip("PyGObject/GIO is not installed for system Python")

    root = Path(__file__).resolve().parents[1]
    detected_command = resolve_launch_command("linux")
    assert detected_command == resolve_launch_command(
        "linux", project_root=root, detect_project=False
    )
    manager = AutostartManager(
        platform_name="linux",
        command=detected_command,
        autostart_directory=tmp_path / "autostart",
    )
    manager.enable()

    completed = subprocess.run(
        [
            str(system_python),
            str(root / "scripts" / "validate-desktop-files.py"),
            str(manager.entry_path),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert "GLib/GIO accepted 1 desktop entries." in completed.stdout

    manager.disable()
    assert not manager.entry_path.exists()


def test_windows_autostart_creates_shortcut_atomically_with_expected_fields(tmp_path):
    target = _write_file(tmp_path / "Hanluku Project" / "Hanluku Monitor.exe")
    working_directory = target.parent
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        Path(kwargs["env"]["HANLUKU_AUTOSTART_SHORTCUT_PATH"]).write_bytes(
            b"mock shortcut"
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    startup_directory = tmp_path / "Startup"
    manager = AutostartManager(
        platform_name="windows",
        command=LaunchCommand(
            target.resolve(),
            ("--profile", "name with spaces"),
            working_directory.resolve(),
            "frozen",
        ),
        autostart_directory=startup_directory,
        process_runner=fake_runner,
        command_lookup=lambda name: "powershell.exe" if name == "powershell.exe" else None,
    )

    manager.enable()

    assert manager.entry_path == startup_directory / WINDOWS_SHORTCUT_FILENAME
    assert manager.entry_path.read_bytes() == b"mock shortcut"
    assert manager.is_enabled() is True
    command, kwargs = calls[0]
    assert command[0] == "powershell.exe"
    process_environment = kwargs["env"]
    temporary = Path(process_environment["HANLUKU_AUTOSTART_SHORTCUT_PATH"])
    assert temporary.name.startswith(".Hanluku System Monitor.")
    assert process_environment["HANLUKU_AUTOSTART_TARGET"] == str(
        target.resolve()
    )
    assert (
        process_environment["HANLUKU_AUTOSTART_ARGUMENTS"]
        == '--profile "name with spaces"'
    )
    assert process_environment["HANLUKU_AUTOSTART_WORKING_DIRECTORY"] == str(
        working_directory.resolve()
    )
    assert process_environment["HANLUKU_AUTOSTART_ICON"] == str(
        target.resolve()
    )
    assert kwargs["timeout"] == 30
    assert not temporary.exists()

    manager.disable()
    assert manager.is_enabled() is False


def test_windows_autostart_reports_missing_powershell_and_failed_creation(tmp_path):
    target = _write_file(tmp_path / "Hanluku Monitor.exe")
    command = LaunchCommand(target)
    missing_shell = AutostartManager(
        platform_name="windows",
        command=command,
        autostart_directory=tmp_path / "missing-shell",
        command_lookup=lambda _name: None,
    )

    with pytest.raises(AutostartError, match="PowerShell"):
        missing_shell.enable()

    def failed_runner(command_line, **_kwargs):
        return subprocess.CompletedProcess(command_line, 1, "", "access denied")

    failed = AutostartManager(
        platform_name="windows",
        command=command,
        autostart_directory=tmp_path / "failed",
        command_lookup=lambda _name: "powershell.exe",
        process_runner=failed_runner,
    )
    with pytest.raises(AutostartError, match="access denied"):
        failed.enable()
    assert not failed.entry_path.exists()

    def timeout_runner(command_line, **_kwargs):
        raise subprocess.TimeoutExpired(command_line, 30)

    timed_out = AutostartManager(
        platform_name="windows",
        command=command,
        autostart_directory=tmp_path / "timed-out",
        command_lookup=lambda _name: "powershell.exe",
        process_runner=timeout_runner,
    )
    with pytest.raises(AutostartError, match="Cannot create"):
        timed_out.enable()


def test_linux_autostart_wraps_filesystem_failures(tmp_path):
    target = _write_file(tmp_path / "launcher")
    blocking_file = _write_file(tmp_path / "not-a-directory")
    manager = AutostartManager(
        platform_name="linux",
        command=LaunchCommand(target),
        autostart_directory=blocking_file / "autostart",
    )

    with pytest.raises(AutostartError, match="Cannot create"):
        manager.enable()


def test_autostart_rejects_missing_target_and_unsupported_platform(tmp_path):
    missing_target = AutostartManager(
        platform_name="linux",
        command=LaunchCommand(tmp_path / "missing"),
        autostart_directory=tmp_path / "autostart",
    )
    unsupported = AutostartManager(
        platform_name="darwin",
        command=LaunchCommand(tmp_path / "missing"),
    )

    with pytest.raises(AutostartError, match="does not exist"):
        missing_target.enable()
    assert unsupported.is_supported is False
    assert unsupported.is_enabled() is False
    with pytest.raises(AutostartError, match="not supported"):
        unsupported.enable()


@pytest.mark.integration
@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows COM support")
def test_real_windows_shortcut_round_trip_in_isolated_directory(tmp_path):
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        pytest.skip("Windows PowerShell is not installed")
    root = Path(__file__).resolve().parents[1]
    project_command = resolve_launch_command(
        "windows", project_root=root, detect_project=False
    )
    assert project_command.source == "project"
    manager = AutostartManager(
        platform_name="windows",
        command=project_command,
        autostart_directory=tmp_path / "Startup",
    )

    manager.enable()
    inspect_script = (
        "$shell=New-Object -ComObject WScript.Shell;"
        "$shortcut=$shell.CreateShortcut($env:HANLUKU_TEST_SHORTCUT_PATH);"
        "Write-Output ('TARGET=' + $shortcut.TargetPath);"
        "Write-Output ('ARGS=' + $shortcut.Arguments)"
    )
    inspect_environment = dict(os.environ)
    inspect_environment["HANLUKU_TEST_SHORTCUT_PATH"] = str(manager.entry_path)
    inspected = subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            inspect_script,
        ],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
        env=inspect_environment,
    )
    output_lines = [line.strip() for line in inspected.stdout.splitlines() if line.strip()]
    assert os.path.normcase(output_lines[0]) == os.path.normcase(
        f"TARGET={project_command.target}"
    )
    assert output_lines[1] == "ARGS="

    manager.disable()
    assert not manager.entry_path.exists()


def test_appimage_autostart_targets_persistent_file_not_temporary_mount(tmp_path, monkeypatch):
    image = _write_file(tmp_path / 'Desktop' / 'Hanluku.AppImage')
    mount = tmp_path / 'mount.AppDir'
    executable = _write_file(mount / 'usr/lib/hanluku-system-monitor/hanluku-system-monitor')
    monkeypatch.setenv('APPIMAGE', str(image))
    monkeypatch.setenv('APPDIR', str(mount))
    command = resolve_launch_command('linux', frozen=True, detect_project=False, executable=executable)
    assert command == LaunchCommand(image.resolve(), (), image.parent.resolve(), 'appimage')
    unrelated = _write_file(tmp_path / 'other' / 'hanluku-system-monitor')
    assert resolve_launch_command('linux', frozen=True, detect_project=False, executable=unrelated).target == unrelated.resolve()
