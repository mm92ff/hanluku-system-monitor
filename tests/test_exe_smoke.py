from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pytest


@pytest.mark.smoke
def test_built_exe_starts_without_immediate_crash():
    if os.name != "nt":
        pytest.skip("EXE smoke test is only relevant on Windows.")
    if os.environ.get("RUN_EXE_SMOKE") != "1":
        pytest.skip("Set RUN_EXE_SMOKE=1 to run the EXE smoke test.")

    exe_path = Path(os.environ.get("SMOKE_EXE_PATH", "SystemMonitorOverlay.exe"))
    if not exe_path.is_absolute():
        exe_path = Path.cwd() / exe_path
    if not exe_path.exists():
        pytest.skip(f"Executable not found: {exe_path}")

    process = subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent))
    try:
        time.sleep(3.0)
        assert process.poll() is None, f"EXE exited early with code {process.poll()}"
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5.0)
