from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).parents[1]
VERIFIER = ROOT / "scripts" / "verify-release-gates.py"


def _verify(tag: str, evidence_root: Path, commit: str | None = None):
    command = [
        sys.executable,
        str(VERIFIER),
        tag,
        "--evidence-root",
        str(evidence_root),
    ]
    if commit:
        command.extend(["--commit", commit])
    return subprocess.run(
        command,
        text=True,
        capture_output=True,
        check=False,
    )


def test_early_prerelease_does_not_claim_or_require_release_evidence(tmp_path):
    completed = _verify("v1.1.1a1", tmp_path)
    assert completed.returncode == 0
    assert "not required" in completed.stdout


def test_beta_rejects_missing_hardware_evidence(tmp_path):
    completed = _verify("v1.1.1b0", tmp_path)
    assert completed.returncode == 1
    assert "Beta release evidence is incomplete" in completed.stdout


@pytest.mark.parametrize(
    ("version", "profiles", "missing_profile"),
    [
        ("1.2.0b1", ["nvidia"], None),
        ("1.2.0b1", ["amd-dgpu"], None),
        ("1.2.0b1", ["cpu-no-discrete-gpu"], "NVIDIA or AMD dGPU"),
        ("1.2.0rc1", ["nvidia"], "CPU/no-discrete-GPU"),
        ("1.2.0rc1", ["cpu-no-discrete-gpu", "nvidia"], None),
    ],
)
def test_prerelease_requires_stage_specific_hardware_evidence(
    tmp_path, version, profiles, missing_profile
):
    evidence = tmp_path / version
    evidence.mkdir()
    (evidence / "hardware-summary.json").write_text(json.dumps({
        "passed": True,
        "version": version,
        "passed_profiles": profiles,
        "artifact_references": ["hardware-run-123"],
        "profile_evidence": {profile: f"hardware-run-{profile}" for profile in profiles},
    }), encoding="utf-8")

    completed = _verify(f"v{version}", tmp_path)
    if missing_profile is None:
        assert completed.returncode == 0, completed.stdout
    else:
        assert completed.returncode == 1, completed.stdout
        assert missing_profile in completed.stdout


def test_stable_release_rejects_missing_evidence(tmp_path):
    completed = _verify("v1.2.0", tmp_path)
    assert completed.returncode == 1
    assert "incomplete" in completed.stdout


def test_stable_release_accepts_complete_evidence(tmp_path):
    commit = "abcdef1234567890abcdef1234567890abcdef12"
    evidence = tmp_path / "1.2.0"
    evidence.mkdir()
    (evidence / "hardware-summary.json").write_text(json.dumps({
        "passed": True,
        "version": "1.2.0",
        "passed_profiles": [
            "cpu-no-discrete-gpu",
            "nvidia",
            "amd-dgpu",
            "amd-apu",
            "intel-gpu",
            "multi-gpu",
        ],
        "artifact_references": ["hardware-validation-run-123"],
        "profile_evidence": {
            "cpu-no-discrete-gpu": "run-cpu",
            "nvidia": "run-nvidia",
            "amd-dgpu": "run-amd-dgpu",
            "amd-apu": "run-amd-apu",
            "intel-gpu": "run-intel",
            "multi-gpu": "run-multi",
        },
    }), encoding="utf-8")
    (evidence / "soak-summary.json").write_text(json.dumps({
        "passed": True,
        "version": "1.2.0",
        "duration_seconds": 8 * 60 * 60,
        "hardware_report": "hardware-validation-run-124",
        "crash_count": 0,
        "rss_growth_mb": 12.5,
        "open_handle_growth": 1,
        "success_rate": 0.999,
        "resource_growth_assessment": "bounded",
    }), encoding="utf-8")
    desktop_rows = "".join(
        f"| LIN-DESK-{index:03d} | scenario | BESTANDEN | evidence |\n"
        for index in range(1, 9)
    )
    (evidence / "desktop-validation.md").write_text(
        "Version/Commit: v1.2.0 / abcdef1234567890abcdef1234567890abcdef12\n"
        "Tester und Datum: Test Engineer, 2026-08-13\n"
        "Distribution, Kernel, Qt/PySide6: Ubuntu 24.04, 6.x, 6.11\n"
        "Desktop und Sitzung: GNOME/KDE, X11/Wayland\n"
        "GPU/Treiber: test matrix\n"
        "Artefakt und SHA256: artifact / digest\n"
        + desktop_rows
        + "SUSPEND_RESUME: BESTANDEN\n"
        + "MONITOR_HOTPLUG: BESTANDEN\n"
        + "HARDWARE_REDETECTION: BESTANDEN\n"
        + "UPGRADE_LAYOUT: BESTANDEN\n"
        + "UNINSTALL_DATA: BESTANDEN\n"
        + "OFFENE_P0_P1: 0\n"
        + "ERGEBNIS: BESTANDEN\n",
        encoding="utf-8",
    )
    (evidence / "release-candidate-runs.md").write_text(
        "RUN 1: BESTANDEN\n"
        f"RUN 1 COMMIT: {commit}\n"
        "RUN 1 NACHWEIS: workflow/run/1\n"
        "RUN 2: BESTANDEN\n"
        f"RUN 2 COMMIT: {commit}\n"
        "RUN 2 NACHWEIS: workflow/run/2\n"
        "RUN 3: BESTANDEN\n"
        f"RUN 3 COMMIT: {commit}\n"
        "RUN 3 NACHWEIS: workflow/run/3\n"
        "FREIGABE_DURCH: Test Engineer, 2026-08-13\n",
        encoding="utf-8",
    )

    completed = _verify("v1.2.0", tmp_path, commit)
    assert completed.returncode == 0, completed.stdout
