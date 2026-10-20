from pathlib import Path
import shutil
import subprocess
import tomllib

import hanluku_system_monitor
import pytest
from hanluku_system_monitor.config.constants import AppInfo


ROOT = Path(__file__).parents[1]


def test_linux_spec_excludes_windows_sensor_runtime():
    source = (ROOT / "packaging" / "linux.spec").read_text(encoding="utf-8")
    assert '"clr"' in source
    assert '"pythonnet"' in source
    assert '"LibreHardwareMonitor"' in source
    assert "native/windows" not in source
    assert "THIRD_PARTY_NOTICES.md" in source
    assert '"LICENSE"' in source
    assert "packaging\" / \"hooks" in source


def test_desktop_entry_uses_installed_command_and_png_icon():
    source = (
        ROOT / "packaging" / "hanluku-system-monitor.desktop"
    ).read_text(encoding="utf-8")
    assert "Exec=hanluku-system-monitor" in source
    assert "Icon=hanluku-system-monitor" in source
    assert "Terminal=false" in source


def test_root_desktop_launchers_resolve_the_checkout_from_desktop_file_location():
    gui_launcher = (ROOT / "start-hanluku-system-monitor.desktop").read_text(
        encoding="utf-8"
    )
    backup_launcher = (ROOT / "create-project-backup.desktop").read_text(
        encoding="utf-8"
    )

    assert "GIO_LAUNCHED_DESKTOP_FILE" in gui_launcher
    assert "os.path.join(os.getcwd(),name)" in gui_launcher
    assert "'scripts','run-dev-linux.sh'" in gui_launcher
    assert "'--desktop'" in gui_launcher
    assert "'--with-pytest'" in gui_launcher
    assert '" %k' in gui_launcher
    assert "Terminal=false" in gui_launcher
    assert "GIO_LAUNCHED_DESKTOP_FILE" in backup_launcher
    assert "os.path.join(os.getcwd(),name)" in backup_launcher
    assert "create-project-backup.sh" in backup_launcher
    assert "'--pause'" in backup_launcher
    assert '" %k' in backup_launcher
    assert "Terminal=true" in backup_launcher


def test_linux_desktop_launcher_bootstraps_missing_virtual_environment():
    launcher = (ROOT / "scripts" / "run-dev-linux.sh").read_text(encoding="utf-8")

    assert "python3.12 python3.11 python3" in launcher
    assert '-m venv "${project_root}/.venv"' in launcher
    assert '-m pip install --editable "${project_root}"' in launcher
    assert "--desktop" in launcher
    assert "notify-send" in launcher
    assert "launcher.log" in launcher


def test_desktop_file_validator_rejects_invalid_entry(tmp_path):
    validator = shutil.which("desktop-file-validate")
    if validator is None:
        pytest.skip("desktop-file-validate is not installed")
    invalid_entry = tmp_path / "invalid.desktop"
    invalid_entry.write_text(
        "[Desktop Entry]\nType=Application\nName=Broken\nExec=\"unterminated\n",
        encoding="utf-8",
    )

    completed = subprocess.run(
        [validator, str(invalid_entry)],
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "error" in (completed.stdout + completed.stderr).lower()


def test_linux_and_windows_backup_launchers_cover_cross_platform_project_files():
    linux_backup = (ROOT / "create-project-backup.sh").read_text(encoding="utf-8")
    windows_backup = (ROOT / "create-project-backup.bat").read_text(encoding="utf-8")

    for required_name in (
        "start-hanluku-system-monitor.desktop",
        "create-project-backup.desktop",
        "create-project-backup.sh",
    ):
        assert required_name in linux_backup
        assert required_name in windows_backup

    for archive_suffix in ("*.tar.gz", "*.tgz", "*.partial"):
        assert archive_suffix in linux_backup
        assert archive_suffix in windows_backup


def test_package_versions_are_synchronized():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert metadata["project"]["version"] == hanluku_system_monitor.__version__
    assert AppInfo.VERSION == hanluku_system_monitor.__version__
    dependencies = metadata["project"]["dependencies"]
    pythonnet = next(item for item in dependencies if item.startswith("pythonnet"))
    nvml = next(item for item in dependencies if item.startswith("nvidia-ml-py"))
    assert "sys_platform == 'win32'" in pythonnet
    assert "sys_platform == 'linux'" in nvml


def test_release_tag_verifier_accepts_current_version():
    import subprocess
    import sys

    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "verify-release-version.py"),
            f"v{hanluku_system_monitor.__version__}",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_release_pipeline_covers_debian_lifecycle_and_atomic_dual_platform_release():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "scripts/test-debian-lifecycle.sh" in workflow
    assert "linux-runtime-ubuntu" in workflow
    assert "linux-runtime-debian" in workflow
    assert "scripts/verify-checksums.py" in workflow
    assert "SHA256SUMS-linux.txt" in workflow
    assert "SHA256SUMS-windows.txt" in workflow
    assert "needs: [linux-artifact, linux-runtime-ubuntu, linux-runtime-debian, windows-artifact]" in workflow
    assert "softprops/action-gh-release@v2" in workflow
    assert "scripts/verify-release-gates.py" in workflow


def test_debian_package_installs_license_notices_and_changelog():
    script = (ROOT / "scripts" / "build-deb.sh").read_text(encoding="utf-8")
    assert "THIRD_PARTY_NOTICES.md" in script
    assert '"${project_root}/LICENSE"' in script
    assert "changelog.gz" in script
    control = (ROOT / "packaging" / "debian-control.in").read_text(encoding="utf-8")
    assert "libxcb-cursor0" in control
    lifecycle = (ROOT / "scripts" / "test-debian-lifecycle.sh").read_text(
        encoding="utf-8"
    )
    assert "xvfb-run -a hanluku-system-monitor" in lifecycle


def test_release_scripts_cover_relocation_real_fixture_upgrade_and_checksum_verification():
    artifact_test = (ROOT / "scripts" / "test-linux-artifacts.sh").read_text(
        encoding="utf-8"
    )
    lifecycle_test = (ROOT / "scripts" / "test-debian-lifecycle.sh").read_text(
        encoding="utf-8"
    )

    assert "relocated bundle ü" in artifact_test
    assert "for provider in auto null fake" in artifact_test
    assert "verify-checksums.py" in artifact_test
    assert "legacy-settings-v1.json" in lifecycle_test
    assert "build-legacy-test-deb.sh" in lifecycle_test
    assert "settings_pre_migration_" in lifecycle_test
    assert "dpkg --purge" in lifecycle_test


def test_release_and_hardware_contract_documentation_exists():
    for relative_path in (
        "docs/release.md",
        "docs/hardware-model.md",
        "docs/architecture/0003-src-package-layout.md",
        "docs/architecture/0004-hardware-provider-contract.md",
        "docs/release-tests/README.md",
        "docs/release-tests/linux-desktop-template.md",
        "docs/release-tests/hardware-summary-template.json",
        "docs/release-tests/soak-summary-template.json",
        "docs/release-tests/release-candidate-runs-template.md",
        "THIRD_PARTY_NOTICES.md",
    ):
        assert (ROOT / relative_path).is_file()
