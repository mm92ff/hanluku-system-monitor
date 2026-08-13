from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).parents[1]


pytestmark = [pytest.mark.unit]


def test_checksum_manifest_round_trip_and_corruption_detection(tmp_path):
    first = tmp_path / "first artifact.deb"
    second = tmp_path / "portable.tar.gz"
    first.write_bytes(b"debian fixture")
    second.write_bytes(b"portable fixture")
    manifest = tmp_path / "SHA256SUMS.txt"

    generated = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "generate-checksums.py"),
            str(first),
            str(second),
            "--output",
            str(manifest),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert generated.returncode == 0, generated.stderr

    verified = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify-checksums.py"), str(manifest)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert verified.returncode == 0, verified.stdout
    assert "Verified 2 checksums" in verified.stdout

    first.write_bytes(b"tampered")
    rejected = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify-checksums.py"), str(manifest)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert rejected.returncode == 1
    assert "Checksum mismatch" in rejected.stdout


@pytest.mark.parametrize(
    "line",
    [
        "not-a-digest  artifact.deb\n",
        f"{'0' * 64}  ../artifact.deb\n",
        f"{'0' * 64}  nested/artifact.deb\n",
        f"{'0' * 64} *artifact.deb\n",
    ],
)
def test_checksum_verifier_rejects_unsafe_or_malformed_manifest(tmp_path, line):
    manifest = tmp_path / "SHA256SUMS.txt"
    manifest.write_text(line, encoding="ascii")

    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify-checksums.py"), str(manifest)],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 1
    assert "invalid checksum format" in completed.stdout
