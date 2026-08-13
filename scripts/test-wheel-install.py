"""Install the built wheel and prove imports do not depend on the checkout."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    wheels = sorted((project_root / "dist").glob("hanluku_system_monitor-*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"Expected exactly one project wheel, found: {wheels}")
    with zipfile.ZipFile(wheels[0]) as wheel_archive:
        if not any(
            name.endswith("/licenses/THIRD_PARTY_NOTICES.md")
            for name in wheel_archive.namelist()
        ):
            raise SystemExit("Wheel does not contain THIRD_PARTY_NOTICES.md")
    with tempfile.TemporaryDirectory() as temporary_directory:
        environment_root = Path(temporary_directory) / "wheel-environment"
        venv.EnvBuilder(with_pip=True, system_site_packages=True).create(environment_root)
        environment_python = (
            environment_root / "Scripts" / "python.exe"
            if sys.platform == "win32"
            else environment_root / "bin" / "python"
        )
        subprocess.run(
            [str(environment_python), "-m", "pip", "install", "--no-deps", str(wheels[0])],
            check=True,
        )
        import_directory = Path(temporary_directory) / "outside-checkout"
        import_directory.mkdir()
        subprocess.run(
            [
                str(environment_python),
                "-c",
                "import pathlib, hanluku_system_monitor as p; "
                "path=pathlib.Path(p.__file__).resolve(); "
                f"assert not path.is_relative_to(pathlib.Path({str(project_root)!r})), path; "
                "print(path)",
            ],
            cwd=import_directory,
            check=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
