"""Fail a release when its tag does not match the project version."""

from __future__ import annotations

import argparse
import re
import tomllib
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("tag", help="Release tag, expected as v<PEP-440-version>")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    project_version = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]
    init_source = (
        root / "src" / "hanluku_system_monitor" / "__init__.py"
    ).read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', init_source, re.MULTILINE)
    if not match or match.group(1) != project_version:
        raise SystemExit("pyproject.toml and package __version__ are not synchronized")
    expected_tag = f"v{project_version}"
    if args.tag != expected_tag:
        raise SystemExit(f"Release tag must be {expected_tag}, got {args.tag}")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    if not re.search(rf"^## \[{re.escape(project_version)}\](?:[ \t]|$)", changelog, re.MULTILINE):
        raise SystemExit(f"CHANGELOG.md is missing the {project_version} section")
    print(f"Release version verified: {project_version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
