from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from hanluku_system_monitor import __version__


@pytest.mark.smoke
def test_built_exe_starts_without_immediate_crash(tmp_path):
    if os.name != "nt":
        pytest.skip("EXE smoke test is only relevant on Windows.")
    if os.environ.get("RUN_EXE_SMOKE") != "1":
        pytest.skip("Set RUN_EXE_SMOKE=1 to run the EXE smoke test.")

    exe_path = Path(os.environ.get("SMOKE_EXE_PATH", "SystemMonitorOverlay.exe"))
    if not exe_path.is_absolute():
        exe_path = Path.cwd() / exe_path
    assert exe_path.is_file(), f"Executable not found: {exe_path}"

    environment = os.environ.copy()
    environment.update({
        "APPDATA": str(tmp_path),
        "HANLUKU_SMOKE_TEST_MS": "1500",
        "QT_QPA_PLATFORM": environment.get("QT_QPA_PLATFORM", "windows"),
    })
    completed = subprocess.run(
        [str(exe_path)],
        cwd=str(exe_path.parent),
        env=environment,
        timeout=45,
        check=False,
    )
    assert completed.returncode == 0

    logs = list(tmp_path.rglob("monitor.log"))
    assert len(logs) == 1, "The EXE must create its own fresh startup log."
    log = logs[0].read_text(encoding="utf-8")
    assert any(
        line.endswith(f"Starting Hanluku-system-monitor {__version__}")
        for line in log.splitlines()
    )
    assert "SystemMonitor ist bereit" in log
    assert "CRITICAL" not in log
