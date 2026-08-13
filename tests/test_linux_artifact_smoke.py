from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.smoke
def test_linux_artifact_starts_and_contains_no_windows_runtime(tmp_path):
    if not os.sys.platform.startswith("linux"):
        pytest.skip("Linux artifact smoke test only runs on Linux.")
    if os.environ.get("RUN_LINUX_ARTIFACT_SMOKE") != "1":
        pytest.skip("Set RUN_LINUX_ARTIFACT_SMOKE=1 to test the built bundle.")

    executable = Path(os.environ.get(
        "SMOKE_LINUX_PATH",
        "dist/hanluku-system-monitor/hanluku-system-monitor",
    )).resolve()
    assert executable.is_file()

    bundle_root = executable.parent
    bundled_names = [path.name.lower() for path in bundle_root.rglob("*")]
    assert "librehardwaremonitorlib.dll" not in bundled_names
    assert "hidsharp.dll" not in bundled_names
    assert not any("pythonnet" in name for name in bundled_names)
    assert "libqtiff.so" not in bundled_names
    assert list(bundle_root.rglob("FiraCode-Regular.ttf"))
    assert list(bundle_root.rglob("phoenix_outline_on_dark.png"))
    assert list(bundle_root.rglob("THIRD_PARTY_NOTICES.md"))
    assert list(bundle_root.rglob("LICENSE"))

    outside_cwd = tmp_path / "outside bundle cwd"
    outside_cwd.mkdir()
    for provider_name in ("auto", "null", "fake"):
        config_home = tmp_path / provider_name
        config_home.mkdir()
        environment = os.environ.copy()
        environment.update({
            "QT_QPA_PLATFORM": "offscreen",
            "XDG_CONFIG_HOME": str(config_home),
            "HANLUKU_SMOKE_TEST_MS": "1500",
            "HANLUKU_HARDWARE_PROVIDER": provider_name,
            "LD_LIBRARY_PATH": "/intentionally/incompatible/qt/path",
        })
        completed = subprocess.run(
            [str(executable)],
            cwd=outside_cwd,
            env=environment,
            timeout=10,
            check=False,
        )
        assert completed.returncode == 0
