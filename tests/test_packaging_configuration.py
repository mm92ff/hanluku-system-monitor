from pathlib import Path
import tomllib

import hanluku_system_monitor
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
    assert "Test Debian install, upgrade, launch and uninstall" in workflow
    assert "sudo apt-get remove -y hanluku-system-monitor" in workflow
    assert "needs: [linux-artifact, windows-artifact]" in workflow
    assert "softprops/action-gh-release@v2" in workflow


def test_debian_package_installs_license_notices_and_changelog():
    script = (ROOT / "scripts" / "build-deb.sh").read_text(encoding="utf-8")
    assert "THIRD_PARTY_NOTICES.md" in script
    assert '"${project_root}/LICENSE"' in script
    assert "changelog.gz" in script
    control = (ROOT / "packaging" / "debian-control.in").read_text(encoding="utf-8")
    assert "libxcb-cursor0" in control
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "xvfb-run -a hanluku-system-monitor" in workflow


def test_release_and_hardware_contract_documentation_exists():
    for relative_path in (
        "docs/release.md",
        "docs/hardware-model.md",
        "docs/architecture/0003-src-package-layout.md",
        "docs/architecture/0004-hardware-provider-contract.md",
        "THIRD_PARTY_NOTICES.md",
    ):
        assert (ROOT / relative_path).is_file()
