from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).parents[1]
TOOL = ROOT / "scripts" / "hardware-validation.py"


pytestmark = [pytest.mark.integration]


def _run(tmp_path, provider: str, *arguments: str):
    output = tmp_path / f"{provider}.json"
    environment = os.environ.copy()
    environment.update({
        "HANLUKU_HARDWARE_PROVIDER": provider,
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
    })
    completed = subprocess.run(
        [
            sys.executable,
            str(TOOL),
            "--iterations",
            "25",
            "--interval-seconds",
            "0",
            "--output",
            str(output),
            *arguments,
        ],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    return completed, output


def test_fake_hardware_validation_produces_passing_privacy_preserving_report(tmp_path):
    completed, output = _run(tmp_path, "fake", "--require-role", "cpu_package_temp")

    assert completed.returncode == 0, completed.stdout + completed.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert report["metrics"]["reads"] == 25
    assert report["hardware_profile"] == "unclassified"
    assert report["metrics"]["success_rate"] == 1.0
    assert report["metrics"]["cpu_total_seconds"] >= 0
    assert "open_handle_growth" in report["metrics"]
    assert len(report["resource_samples"]) >= 2
    assert "driver_versions" in report
    assert report["missing_roles"] == []
    assert report["devices"]
    assert all(len(device["identity_hash"]) == 12 for device in report["devices"])
    assert "native_id" not in json.dumps(report)


def test_empty_hardware_validation_fails_unless_explicitly_allowed(tmp_path):
    rejected, rejected_output = _run(tmp_path, "null")
    assert rejected.returncode == 1
    assert json.loads(rejected_output.read_text(encoding="utf-8"))["passed"] is False

    accepted, accepted_output = _run(tmp_path, "null", "--allow-empty")
    assert accepted.returncode == 0
    assert json.loads(accepted_output.read_text(encoding="utf-8"))["passed"] is True
