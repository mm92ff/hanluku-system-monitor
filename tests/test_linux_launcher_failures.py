from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).parents[1]
LAUNCHER = ROOT / "scripts" / "run-dev-linux.sh"


pytestmark = [pytest.mark.integration]


def _isolated_launcher(tmp_path: Path) -> Path:
    launcher = tmp_path / "project" / "scripts" / "run-dev-linux.sh"
    launcher.parent.mkdir(parents=True)
    shutil.copy2(LAUNCHER, launcher)
    launcher.chmod(0o755)
    return launcher


def _executable(path: Path, contents: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_rejects_explicit_missing_python(tmp_path):
    environment = os.environ.copy()
    environment["HANLUKU_PYTHON"] = str(tmp_path / "missing-python")

    completed = subprocess.run(
        [str(LAUNCHER), "--setup-only"],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 1
    assert "HANLUKU_PYTHON" in completed.stderr
    assert "nicht gefunden" in completed.stderr


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_desktop_launcher_writes_failure_to_isolated_xdg_cache(tmp_path):
    environment = os.environ.copy()
    notification_log = tmp_path / "notification.txt"
    command_directory = tmp_path / "commands"
    _executable(
        command_directory / "notify-send",
        "#!/bin/sh\n"
        "printf '%s\\n' \"$@\" >\"${HANLUKU_TEST_NOTIFICATION}\"\n",
    )
    environment.update({
        "HANLUKU_PYTHON": str(tmp_path / "missing-python"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "HANLUKU_TEST_NOTIFICATION": str(notification_log),
        "PATH": f"{command_directory}{os.pathsep}{environment.get('PATH', '')}",
    })

    completed = subprocess.run(
        [str(LAUNCHER), "--desktop", "--setup-only"],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    log_path = tmp_path / "cache" / "Hanluku-system-monitor" / "launcher.log"
    assert completed.returncode == 1
    assert log_path.is_file()
    assert "launcher.log" in completed.stderr
    assert notification_log.is_file()
    notification = notification_log.read_text(encoding="utf-8")
    assert "--urgency=critical" in notification
    assert "Hanluku System Monitor" in notification
    assert "missing-python" in notification


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_reports_when_no_supported_python_is_on_path(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    command_dir = tmp_path / "commands"
    command_dir.mkdir()
    (command_dir / "dirname").symlink_to(shutil.which("dirname"))
    environment = os.environ.copy()
    environment["PATH"] = str(command_dir)
    environment.pop("HANLUKU_BOOTSTRAP_PYTHON", None)
    environment.pop("HANLUKU_PYTHON", None)

    completed = subprocess.run(
        ["/bin/bash", str(launcher), "--setup-only"],
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 1
    assert "Python 3.11 oder neuer wurde nicht gefunden" in completed.stderr
    assert not (launcher.parents[1] / ".venv").exists()


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_rejects_existing_venv_with_old_python(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    venv_python = _executable(
        launcher.parents[1] / ".venv" / "bin" / "python",
        "#!/bin/sh\nexit 1\n",
    )

    completed = subprocess.run(
        ["/bin/bash", str(launcher), "--setup-only"],
        text=True,
        capture_output=True,
        check=False,
    )

    assert venv_python.exists()
    assert completed.returncode == 1
    assert "nicht unterstützte Python-Version" in completed.stderr


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_reports_venv_module_failure_without_partial_success(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    bootstrap = _executable(
        tmp_path / "fake-python",
        "#!/bin/sh\n"
        "if [ \"${1-}\" = '-c' ]; then exit 0; fi\n"
        "if [ \"${1-}\" = '-m' ] && [ \"${2-}\" = 'venv' ]; then exit 7; fi\n"
        "exit 1\n",
    )
    environment = os.environ.copy()
    environment["HANLUKU_BOOTSTRAP_PYTHON"] = str(bootstrap)

    completed = subprocess.run(
        ["/bin/bash", str(launcher), "--setup-only"],
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 1
    assert "virtuelle Python-Umgebung .venv konnte nicht erstellt" in completed.stderr


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_reports_pip_failure_for_incomplete_venv(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    _executable(
        launcher.parents[1] / ".venv" / "bin" / "python",
        "#!/bin/sh\n"
        "if [ \"${1-}\" = '-c' ]; then\n"
        "  case \"${2-}\" in *'import sys'*) exit 0;; *) exit 1;; esac\n"
        "fi\n"
        "if [ \"${1-}\" = '-m' ] && [ \"${2-}\" = 'pip' ]; then exit 9; fi\n"
        "exit 1\n",
    )

    completed = subprocess.run(
        ["/bin/bash", str(launcher), "--setup-only"],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 1
    assert "pip konnte in .venv nicht aktualisiert werden" in completed.stderr


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_installs_missing_pytest_only_once(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    marker = tmp_path / "pytest-installed"
    pip_log = tmp_path / "pip-arguments.txt"
    _executable(
        launcher.parents[1] / ".venv" / "bin" / "python",
        "#!/bin/sh\n"
        "if [ \"${1-}\" = '-c' ]; then\n"
        "  case \"${2-}\" in\n"
        "    *'import sys'*|*'import hanluku_system_monitor, PySide6, psutil'*) exit 0;;\n"
        "    *'import pytest, pytestqt'*) test -f \"${HANLUKU_TEST_MARKER}\"; exit $?;;\n"
        "  esac\n"
        "fi\n"
        "if [ \"${1-}\" = '-m' ] && [ \"${2-}\" = 'pip' ]; then\n"
        "  printf '%s\\n' \"$@\" >>\"${HANLUKU_TEST_PIP_LOG}\"\n"
        "  touch \"${HANLUKU_TEST_MARKER}\"\n"
        "  exit 0\n"
        "fi\n"
        "exit 1\n",
    )
    environment = os.environ.copy()
    environment["HANLUKU_TEST_MARKER"] = str(marker)
    environment["HANLUKU_TEST_PIP_LOG"] = str(pip_log)

    command = ["/bin/bash", str(launcher), "--with-pytest", "--setup-only"]
    first = subprocess.run(command, env=environment, text=True, capture_output=True)
    assert first.returncode == 0, first.stderr
    assert marker.is_file()
    pip_arguments = pip_log.read_text(encoding="utf-8")
    assert "pytest>=8,<10" in pip_arguments
    assert "pytest-qt>=4.4,<5" in pip_arguments

    second = subprocess.run(command, env=environment, text=True, capture_output=True)
    assert second.returncode == 0, second.stderr
    assert pip_log.read_text(encoding="utf-8") == pip_arguments


@pytest.mark.skipif(os.name == "nt", reason="Linux launcher test")
def test_launcher_removes_ld_library_path_from_the_gui_process(tmp_path):
    launcher = _isolated_launcher(tmp_path)
    result_path = tmp_path / "gui-environment.txt"
    _executable(
        launcher.parents[1] / ".venv" / "bin" / "python",
        "#!/bin/sh\n"
        "if [ \"${1-}\" = '-c' ]; then exit 0; fi\n"
        "if [ \"${1-}\" = '-m' ] && [ \"${2-}\" = 'hanluku_system_monitor' ]; then\n"
        "  printf '%s\\n' \"${LD_LIBRARY_PATH-unset}\" >\"${HANLUKU_TEST_RESULT}\"\n"
        "  exit 0\n"
        "fi\n"
        "exit 1\n",
    )
    environment = os.environ.copy()
    environment.update({
        "HANLUKU_TEST_RESULT": str(result_path),
        "LD_LIBRARY_PATH": "/intentionally/incompatible/qt/path",
    })

    completed = subprocess.run(
        ["/bin/bash", str(launcher)],
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert result_path.read_text(encoding="utf-8").strip() == "unset"


@pytest.mark.skipif(os.name == "nt", reason="Linux backup test")
def test_linux_backup_self_test_runs_successfully():
    completed = subprocess.run(
        [str(ROOT / "create-project-backup.sh"), "--self-test"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "Self-test passed" in completed.stdout
    assert not (ROOT / "Hanluku-system-monitor_backup_self-test.tar.gz").exists()
