"""Per-user autostart integration for Linux desktop sessions and Windows."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Callable, Mapping, Sequence


AUTOSTART_FILENAME = "hanluku-system-monitor.desktop"
WINDOWS_SHORTCUT_FILENAME = "Hanluku System Monitor.lnk"


class AutostartError(RuntimeError):
    """Raised when the operating-system autostart entry cannot be changed."""


@dataclass(frozen=True, slots=True)
class LaunchCommand:
    target: Path
    arguments: tuple[str, ...] = ()
    working_directory: Path | None = None
    source: str = "runtime"


def _normalized_platform(value: str | None = None) -> str:
    current = (value or sys.platform).lower()
    if current.startswith("linux"):
        return "linux"
    if current.startswith(("win", "cygwin")):
        return "windows"
    return current


def _find_project_root(start: Path | None = None) -> Path | None:
    source = (start or Path(__file__)).resolve()
    for candidate in (source.parent, *source.parents):
        if not (candidate / "pyproject.toml").is_file():
            continue
        if (candidate / "scripts" / "run-dev-linux.sh").is_file() or (
            candidate / "start-hanluku-system-monitor.bat"
        ).is_file():
            return candidate
    return None


def resolve_launch_command(
    platform_name: str | None = None,
    *,
    project_root: Path | None = None,
    detect_project: bool = True,
    executable: Path | None = None,
    frozen: bool | None = None,
    command_lookup: Callable[[str], str | None] = shutil.which,
) -> LaunchCommand:
    """Resolve the most stable command for the current installation form."""

    system = _normalized_platform(platform_name)
    python_executable = Path(executable or sys.executable).resolve()
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    appimage, appdir = os.environ.get('APPIMAGE'), os.environ.get('APPDIR')
    if system == 'linux' and is_frozen and appimage and appdir:
        # A bundled process must belong to this AppImage mount; a parent app
        # may itself export APPIMAGE, which must not redirect this launcher.
        if python_executable.is_relative_to(Path(appdir).resolve()):
            target = Path(appimage).resolve()
            return LaunchCommand(target, (), target.parent, 'appimage')
    root = project_root
    if root is None and detect_project:
        root = _find_project_root()
    if root is not None:
        root = root.resolve()
        if system == "linux":
            launcher = root / "scripts" / "run-dev-linux.sh"
            if launcher.is_file():
                return LaunchCommand(launcher, ("--desktop",), root, "project")
        if system == "windows":
            launcher = root / "start-hanluku-system-monitor.bat"
            if launcher.is_file():
                return LaunchCommand(launcher, (), root, "project")

    if is_frozen:
        return LaunchCommand(
            python_executable,
            (),
            python_executable.parent,
            "frozen",
        )

    installed_command = command_lookup("hanluku-system-monitor")
    if installed_command:
        target = Path(installed_command).resolve()
        return LaunchCommand(target, (), target.parent, "installed")

    if system == "windows" and python_executable.name.lower() == "python.exe":
        pythonw = python_executable.with_name("pythonw.exe")
        if pythonw.is_file():
            python_executable = pythonw
    return LaunchCommand(
        python_executable,
        ("-m", "hanluku_system_monitor"),
        python_executable.parent,
        "python-module",
    )


def _desktop_quote(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
        .replace("%", "%%")
    )
    return f'"{escaped}"'


def _desktop_exec(command: LaunchCommand) -> str:
    return " ".join(
        _desktop_quote(value)
        for value in (str(command.target), *command.arguments)
    )


def _windows_arguments(arguments: Sequence[str]) -> str:
    return subprocess.list2cmdline(list(arguments)) if arguments else ""


def _remove_temporary_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


class AutostartManager:
    """Create and remove only Hanluku's current-user autostart entry."""

    def __init__(
        self,
        *,
        platform_name: str | None = None,
        environment: Mapping[str, str] | None = None,
        command: LaunchCommand | None = None,
        autostart_directory: Path | None = None,
        process_runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        command_lookup: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self.platform_name = _normalized_platform(platform_name)
        self.environment = dict(os.environ if environment is None else environment)
        self.command = command or resolve_launch_command(self.platform_name)
        self._autostart_directory = autostart_directory
        self._process_runner = process_runner
        self._command_lookup = command_lookup

    @property
    def is_supported(self) -> bool:
        return self.platform_name in {"linux", "windows"}

    @property
    def entry_path(self) -> Path:
        if self._autostart_directory is not None:
            directory = self._autostart_directory
        elif self.platform_name == "linux":
            config_home = self.environment.get("XDG_CONFIG_HOME")
            directory = (
                Path(config_home).expanduser()
                if config_home
                else Path(
                    self.environment.get("HOME", str(Path.home()))
                ).expanduser()
                / ".config"
            ) / "autostart"
        elif self.platform_name == "windows":
            appdata = self.environment.get("APPDATA")
            if not appdata:
                raise AutostartError("APPDATA is not available for this user")
            directory = (
                Path(appdata)
                / "Microsoft"
                / "Windows"
                / "Start Menu"
                / "Programs"
                / "Startup"
            )
        else:
            raise AutostartError(
                f"Autostart is not supported on {self.platform_name!r}"
            )
        filename = (
            AUTOSTART_FILENAME
            if self.platform_name == "linux"
            else WINDOWS_SHORTCUT_FILENAME
        )
        return directory / filename

    def is_enabled(self) -> bool:
        if not self.is_supported:
            return False
        try:
            return self.entry_path.is_file()
        except OSError:
            return False

    def set_enabled(self, enabled: bool) -> bool:
        if enabled:
            self.enable()
        else:
            self.disable()
        return self.is_enabled()

    def enable(self) -> None:
        if not self.is_supported:
            raise AutostartError(
                f"Autostart is not supported on {self.platform_name!r}"
            )
        if not self.command.target.is_file():
            raise AutostartError(
                f"Autostart target does not exist: {self.command.target}"
            )
        if self.platform_name == "linux":
            self._enable_linux()
        else:
            self._enable_windows()

    def disable(self) -> None:
        try:
            self.entry_path.unlink(missing_ok=True)
        except OSError as exc:
            raise AutostartError(f"Cannot remove {self.entry_path}: {exc}") from exc

    def _enable_linux(self) -> None:
        try:
            path = self.entry_path
            path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join((
                "[Desktop Entry]",
                "Type=Application",
                "Version=1.0",
                "Name=Hanluku System Monitor",
                "Comment=Start Hanluku System Monitor when the user logs in",
                f"Exec={_desktop_exec(self.command)}",
                f"TryExec={self.command.target}",
                "Terminal=false",
                "StartupNotify=false",
                "X-GNOME-Autostart-enabled=true",
                "Hidden=false",
                "",
            ))
            temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            temporary.write_text(content, encoding="utf-8")
            temporary.chmod(0o644)
            os.replace(temporary, path)
        except OSError as exc:
            if "temporary" in locals():
                _remove_temporary_file(temporary)
            raise AutostartError(f"Cannot create {path}: {exc}") from exc

    def _enable_windows(self) -> None:
        try:
            path = self.entry_path
            path.parent.mkdir(parents=True, exist_ok=True)
            powershell = self._command_lookup(
                "powershell.exe"
            ) or self._command_lookup("powershell")
            if not powershell:
                raise AutostartError("Windows PowerShell was not found")
            temporary = path.with_name(f".{path.stem}.{os.getpid()}.tmp.lnk")
            script = (
                "$shell=New-Object -ComObject WScript.Shell;"
                "$shortcut=$shell.CreateShortcut("
                "$env:HANLUKU_AUTOSTART_SHORTCUT_PATH);"
                "$shortcut.TargetPath=$env:HANLUKU_AUTOSTART_TARGET;"
                "$shortcut.Arguments=$env:HANLUKU_AUTOSTART_ARGUMENTS;"
                "$shortcut.WorkingDirectory="
                "$env:HANLUKU_AUTOSTART_WORKING_DIRECTORY;"
                "$shortcut.Description='Hanluku System Monitor';"
                "$shortcut.IconLocation=$env:HANLUKU_AUTOSTART_ICON;"
                "$shortcut.Save()"
            )
            working_directory = (
                self.command.working_directory or self.command.target.parent
            )
            process_environment = dict(self.environment)
            process_environment.update({
                "HANLUKU_AUTOSTART_SHORTCUT_PATH": str(temporary),
                "HANLUKU_AUTOSTART_TARGET": str(self.command.target),
                "HANLUKU_AUTOSTART_ARGUMENTS": _windows_arguments(
                    self.command.arguments
                ),
                "HANLUKU_AUTOSTART_WORKING_DIRECTORY": str(working_directory),
                "HANLUKU_AUTOSTART_ICON": str(self.command.target),
            })
            completed = self._process_runner(
                [
                    powershell,
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    script,
                ],
                text=True,
                capture_output=True,
                check=False,
                timeout=30,
                env=process_environment,
            )
            if completed.returncode != 0 or not temporary.is_file():
                details = (completed.stderr or completed.stdout or "unknown error").strip()
                raise AutostartError(f"Cannot create Windows shortcut: {details}")
            os.replace(temporary, path)
        except AutostartError:
            raise
        except (OSError, subprocess.SubprocessError) as exc:
            raise AutostartError(f"Cannot create {path}: {exc}") from exc
        finally:
            if "temporary" in locals():
                _remove_temporary_file(temporary)
