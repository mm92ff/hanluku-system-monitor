from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tarfile

import pytest


ROOT = Path(__file__).parents[1]
BACKUP_SCRIPT = ROOT / "create-project-backup.sh"


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.name == "nt", reason="Linux backup test"),
]


def _project_fixture(tmp_path: Path) -> Path:
    project = tmp_path / "Hanluku Sicherung ü"
    project.mkdir()
    shutil.copy2(BACKUP_SCRIPT, project / BACKUP_SCRIPT.name)
    (project / BACKUP_SCRIPT.name).chmod(0o755)
    (project / ".git").mkdir()
    (project / ".git" / "HEAD").write_text("ref: refs/heads/test\n", encoding="utf-8")
    (project / "uncommitted change.txt").write_text("keep me\n", encoding="utf-8")
    for excluded in (".venv", "build", "dist", "test-results", "__pycache__"):
        directory = project / excluded
        directory.mkdir()
        (directory / "excluded.txt").write_text("exclude me\n", encoding="utf-8")
    return project


def _fixed_date_command(tmp_path: Path) -> Path:
    command_dir = tmp_path / "commands"
    command_dir.mkdir(exist_ok=True)
    date_command = command_dir / "date"
    date_command.write_text("#!/bin/sh\nprintf '%s\\n' '2026-08-13_20-00-00'\n", encoding="utf-8")
    date_command.chmod(0o755)
    return command_dir


def test_normal_backup_keeps_git_and_changes_but_excludes_outputs_and_itself(tmp_path):
    project = _project_fixture(tmp_path)
    command_dir = _fixed_date_command(tmp_path)
    environment = os.environ.copy()
    environment["PATH"] = f"{command_dir}{os.pathsep}{environment['PATH']}"

    first = subprocess.run(
        [str(project / BACKUP_SCRIPT.name)],
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    second = subprocess.run(
        [str(project / BACKUP_SCRIPT.name)],
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    archives = sorted(project.glob("Hanluku-system-monitor_backup_*.tar.gz"))
    assert [path.name for path in archives] == [
        "Hanluku-system-monitor_backup_2026-08-13_20-00-00.tar.gz",
        "Hanluku-system-monitor_backup_2026-08-13_20-00-00_2.tar.gz",
    ]
    with tarfile.open(archives[-1], "r:gz") as archive:
        names = set(archive.getnames())
    assert "./.git/HEAD" in names
    assert "./uncommitted change.txt" in names
    assert not any("excluded.txt" in name for name in names)
    assert not any(name.endswith(".tar.gz") for name in names)


@pytest.mark.parametrize("failure_mode", ["create", "verify"])
def test_backup_failure_never_publishes_or_leaves_temporary_archive(tmp_path, failure_mode):
    project = _project_fixture(tmp_path)
    command_dir = _fixed_date_command(tmp_path)
    temporary_dir = tmp_path / "temporary"
    temporary_dir.mkdir()
    fake_tar = command_dir / "tar"
    if failure_mode == "create":
        body = "exit 8"
        expected_message = "tar could not create"
    else:
        body = "case \" $* \" in *' --create '*) exit 0;; *) exit 9;; esac"
        expected_message = "Archive verification failed"
    fake_tar.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    fake_tar.chmod(0o755)
    environment = os.environ.copy()
    environment.update({
        "PATH": f"{command_dir}{os.pathsep}{environment['PATH']}",
        "TMPDIR": str(temporary_dir),
    })

    completed = subprocess.run(
        [str(project / BACKUP_SCRIPT.name)],
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )

    assert completed.returncode == 1
    assert expected_message in completed.stderr
    assert not list(project.glob("Hanluku-system-monitor_backup_*.tar.gz"))
    assert not list(temporary_dir.iterdir())
