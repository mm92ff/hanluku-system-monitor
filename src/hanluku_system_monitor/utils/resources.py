"""Canonical access to files bundled inside the application package."""

from __future__ import annotations

from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def resource_path(*parts: str) -> Path:
    """Return an absolute path below the installed/frozen package root."""
    package_root = PACKAGE_ROOT.resolve(strict=False)
    candidate = package_root.joinpath(*parts).resolve(strict=False)
    if not candidate.is_relative_to(package_root):
        raise ValueError("Resource path must stay inside the application package")
    return candidate


def asset_path(*parts: str) -> Path:
    return resource_path("assets", *parts)


def windows_native_path() -> Path:
    return resource_path("native", "windows")
