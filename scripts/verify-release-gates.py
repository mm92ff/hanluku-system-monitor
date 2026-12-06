#!/usr/bin/env python3
"""Require external evidence before beta, RC, or stable tags are published."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re


VERSION_PATTERN = re.compile(r"^v?(?P<version>\d+\.\d+\.\d+(?P<suffix>.*))$")
EARLY_PRERELEASE_PATTERN = re.compile(r"^(?:a|dev)\d*$", re.IGNORECASE)
BETA_RC_PATTERN = re.compile(r"^(?:b|rc)\d*$", re.IGNORECASE)
REQUIRED_HARDWARE_PROFILES = {
    "cpu-no-discrete-gpu",
    "nvidia",
    "amd-dgpu",
    "amd-apu",
    "intel-gpu",
    "multi-gpu",
}


def load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def verify_prerelease_evidence(
    root: Path, version: str, *, release_candidate: bool
) -> list[str]:
    hardware_path = root / version / "hardware-summary.json"
    errors: list[str] = []
    try:
        hardware = load_json(hardware_path)
        profiles = set(hardware.get("passed_profiles", []))
        if release_candidate and "cpu-no-discrete-gpu" not in profiles:
            errors.append("A release candidate requires a CPU/no-discrete-GPU hardware profile")
        if not ({"nvidia", "amd-dgpu"} & profiles):
            errors.append("Beta/RC requires at least one NVIDIA or AMD dGPU profile")
        if hardware.get("passed") is not True:
            errors.append("Hardware summary is not marked as passed")
        if hardware.get("version") != version:
            errors.append("Hardware summary version does not match the release")
        if not hardware.get("artifact_references"):
            errors.append("Hardware summary has no artifact references")
        profile_evidence = hardware.get("profile_evidence", {})
        for profile in profiles & {"cpu-no-discrete-gpu", "nvidia", "amd-dgpu"}:
            if not isinstance(profile_evidence, dict) or not profile_evidence.get(profile):
                errors.append(f"Hardware profile has no evidence reference: {profile}")
    except ValueError as exc:
        errors.append(str(exc))
    return errors


def verify_stable_evidence(
    root: Path,
    version: str,
    expected_commit: str | None = None,
) -> list[str]:
    evidence_root = root / version
    errors: list[str] = []
    hardware_path = evidence_root / "hardware-summary.json"
    soak_path = evidence_root / "soak-summary.json"
    desktop_path = evidence_root / "desktop-validation.md"
    runs_path = evidence_root / "release-candidate-runs.md"

    try:
        hardware = load_json(hardware_path)
        if hardware.get("version") != version:
            errors.append("Hardware summary version does not match the release")
        profiles = set(hardware.get("passed_profiles", []))
        missing = sorted(REQUIRED_HARDWARE_PROFILES - profiles)
        if missing:
            errors.append(f"Missing hardware profiles: {', '.join(missing)}")
        if hardware.get("passed") is not True:
            errors.append("Hardware summary is not marked as passed")
        if not hardware.get("artifact_references"):
            errors.append("Hardware summary has no artifact references")
        profile_evidence = hardware.get("profile_evidence", {})
        for profile in REQUIRED_HARDWARE_PROFILES:
            if not isinstance(profile_evidence, dict) or not profile_evidence.get(profile):
                errors.append(f"Hardware profile has no evidence reference: {profile}")
    except ValueError as exc:
        errors.append(str(exc))

    try:
        soak = load_json(soak_path)
        if soak.get("version") != version:
            errors.append("Soak summary version does not match the release")
        if soak.get("passed") is not True:
            errors.append("Soak summary is not marked as passed")
        if float(soak.get("duration_seconds", 0)) < 8 * 60 * 60:
            errors.append("Soak duration is shorter than eight hours")
        if not soak.get("hardware_report"):
            errors.append("Soak summary has no hardware report reference")
        if int(soak.get("crash_count", -1)) != 0:
            errors.append("Soak summary reports a crash or lacks crash_count=0")
        if float(soak.get("success_rate", 0)) < 0.98:
            errors.append("Soak success rate is below 0.98")
        if float(soak.get("rss_growth_mb", float("inf"))) > 128:
            errors.append("Soak RSS growth exceeds 128 MB")
        if int(soak.get("open_handle_growth", 10**9)) > 32:
            errors.append("Soak open-handle growth exceeds 32")
        if soak.get("resource_growth_assessment") != "bounded":
            errors.append("Soak resource growth is not assessed as bounded")
    except (ValueError, TypeError) as exc:
        errors.append(str(exc))

    try:
        desktop_text = desktop_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"Cannot read {desktop_path}: {exc}")
    else:
        for index in range(1, 9):
            test_id = f"LIN-DESK-{index:03d}"
            pattern = (
                rf"^\|\s*{re.escape(test_id)}\s*\|[^|]+\|\s*BESTANDEN\s*"
                rf"\|\s*\S[^|]*\|\s*$"
            )
            if re.search(pattern, desktop_text, re.MULTILINE) is None:
                errors.append(
                    f"{desktop_path} does not mark {test_id} as BESTANDEN with evidence"
                )
        for label in (
            "Version/Commit",
            "Tester und Datum",
            "Distribution, Kernel, Qt/PySide6",
            "Desktop und Sitzung",
            "GPU/Treiber",
            "Artefakt und SHA256",
        ):
            if re.search(rf"^{re.escape(label)}:\s*\S.+$", desktop_text, re.MULTILINE) is None:
                errors.append(f"{desktop_path} has no value for {label}")
        if re.search(r"^ERGEBNIS: BESTANDEN\s*$", desktop_text, re.MULTILINE) is None:
            errors.append(f"{desktop_path} is missing the final passed marker")
        for marker in (
            "SUSPEND_RESUME: BESTANDEN",
            "MONITOR_HOTPLUG: BESTANDEN",
            "HARDWARE_REDETECTION: BESTANDEN",
            "UPGRADE_LAYOUT: BESTANDEN",
            "UNINSTALL_DATA: BESTANDEN",
            "OFFENE_P0_P1: 0",
        ):
            if re.search(rf"^{re.escape(marker)}\s*$", desktop_text, re.MULTILINE) is None:
                errors.append(f"{desktop_path} is missing required marker: {marker}")

    try:
        runs_text = runs_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"Cannot read {runs_path}: {exc}")
    else:
        commit_ids: set[str] = set()
        for index in range(1, 4):
            marker = f"RUN {index}: BESTANDEN"
            if re.search(rf"^{re.escape(marker)}\s*$", runs_text, re.MULTILINE) is None:
                errors.append(f"{runs_path} is missing required marker: {marker}")
            commit_match = re.search(
                rf"^RUN {index} COMMIT:\s*([0-9a-f]{{40}})\s*$",
                runs_text,
                re.MULTILINE | re.IGNORECASE,
            )
            if commit_match is None:
                errors.append(f"{runs_path} is missing commit for run {index}")
            else:
                commit_ids.add(commit_match.group(1).lower())
            if re.search(
                rf"^RUN {index} NACHWEIS:\s*(\S.+)\s*$",
                runs_text,
                re.MULTILINE,
            ) is None:
                errors.append(f"{runs_path} is missing evidence reference for run {index}")
        if len(commit_ids) > 1:
            errors.append("Release-candidate runs do not use the same commit")
        if expected_commit and commit_ids != {expected_commit.lower()}:
            errors.append("Release-candidate commit does not match the release tag")
        if re.search(r"^FREIGABE_DURCH:\s*\S.+$", runs_text, re.MULTILINE) is None:
            errors.append(f"{runs_path} is missing release sign-off")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--evidence-root", type=Path, default=Path("release-evidence"))
    parser.add_argument("--commit", help="Expected 40-character release commit SHA")
    args = parser.parse_args()
    match = VERSION_PATTERN.fullmatch(args.tag)
    if match is None:
        parser.error("tag must use vMAJOR.MINOR.PATCH with an optional PEP 440 suffix")
    version = match.group("version")
    suffix = match.group("suffix")
    if args.commit and re.fullmatch(r"[0-9a-fA-F]{40}", args.commit) is None:
        parser.error("--commit must be a 40-character hexadecimal SHA")
    if EARLY_PRERELEASE_PATTERN.fullmatch(suffix):
        print(f"Early prerelease {version}: external release evidence is not required.")
        return 0
    if BETA_RC_PATTERN.fullmatch(suffix):
        release_candidate = suffix.lower().startswith("rc")
        stage = "RC" if release_candidate else "Beta"
        errors = verify_prerelease_evidence(
            args.evidence_root, version, release_candidate=release_candidate
        )
        if errors:
            print(f"{stage} release evidence is incomplete:")
            print("\n".join(f"- {error}" for error in errors))
            return 1
        print(f"{stage} release evidence accepted for {version}.")
        return 0
    if suffix:
        print(f"Unsupported stable version suffix: {suffix}")
        return 1
    errors = verify_stable_evidence(args.evidence_root, version, args.commit)
    if errors:
        print("Stable release evidence is incomplete:")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print(f"Stable release evidence accepted for {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
