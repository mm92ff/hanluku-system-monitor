#!/usr/bin/env python3
"""Strictly verify a SHA256SUMS file without platform-specific tools."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re


LINE_PATTERN = re.compile(r"^(?P<digest>[0-9a-fA-F]{64})  (?P<name>[^/\\]+)$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(manifest: Path) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    try:
        lines = manifest.read_text(encoding="ascii").splitlines()
    except OSError as exc:
        return [f"Cannot read checksum manifest {manifest}: {exc}"]
    if not lines:
        return [f"Checksum manifest is empty: {manifest}"]

    for line_number, line in enumerate(lines, start=1):
        match = LINE_PATTERN.fullmatch(line)
        if match is None:
            errors.append(f"Line {line_number} has an invalid checksum format")
            continue
        name = match.group("name")
        if name in seen:
            errors.append(f"Line {line_number} repeats artifact {name}")
            continue
        seen.add(name)
        artifact = manifest.parent / name
        if not artifact.is_file():
            errors.append(f"Artifact is missing: {artifact}")
            continue
        actual = sha256(artifact)
        expected = match.group("digest").lower()
        if actual != expected:
            errors.append(
                f"Checksum mismatch for {name}: expected {expected}, got {actual}"
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=Path("dist/SHA256SUMS.txt"))
    args = parser.parse_args()
    errors = verify(args.manifest)
    if errors:
        print("\n".join(errors))
        return 1
    count = len(args.manifest.read_text(encoding="ascii").splitlines())
    print(f"Verified {count} checksums from {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
