# -*- mode: python ; coding: utf-8 -*-
import os
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct, VSVersionInfo
from packaging.version import Version

project_root = Path(SPECPATH).parent
source_root = project_root / "src" / "hanluku_system_monitor"
project_version = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
parsed_version = Version(project_version)
numeric_version = (parsed_version.release + (0, 0, 0, 0))[:4]
default_app_name = f"Hanluku-{project_version}-Windows"
app_name = (os.environ.get("APP_NAME_OVERRIDE") or default_app_name).strip() or default_app_name

icon_file = source_root / "assets" / "icons" / "phoenix_outline_on_dark.ico"
splash_image = source_root / "assets" / "splash.png"

datas = [
    (str(project_root / "LICENSE"), "."),
    (str(project_root / "THIRD_PARTY_NOTICES.md"), "."),
    (
        str(source_root / "native" / "windows" / "LibreHardwareMonitorLib.dll"),
        "hanluku_system_monitor/native/windows",
    ),
    (
        str(source_root / "native" / "windows" / "HidSharp.dll"),
        "hanluku_system_monitor/native/windows",
    ),
    (str(source_root / "assets"), "hanluku_system_monitor/assets"),
]
binaries = []
hiddenimports = ["clr", "pythonnet", "clr_loader", "psutil"]

# Qt Core/Gui/Widgets and their plugins are collected by their PyInstaller hooks.
# Collecting every Qt module would also bundle unused QML/WebEngine/3D runtimes.
for package_name in ("pythonnet",):
    pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(package_name)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hiddenimports

a = Analysis(
    [str(source_root / '__main__.py')],
    pathex=[str(project_root / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

splash = Splash(
    str(splash_image),
    binaries=a.binaries,
    datas=a.datas,
    text_pos=(24, 248),
    text_size=11,
    text_color='#cfd5e6',
    text_default='Starte Anwendung ...',
    always_on_top=True,
)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=numeric_version,
        prodvers=numeric_version,
        mask=0x3f,
        flags=0x2 if parsed_version.is_prerelease else 0,
        OS=0x40004,
        fileType=0x1,
        subtype=0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo([StringTable("040904b0", [
            StringStruct("FileDescription", "Hanluku System Monitor"),
            StringStruct("FileVersion", project_version),
            StringStruct("InternalName", app_name),
            StringStruct("OriginalFilename", app_name + ".exe"),
            StringStruct("ProductName", "Hanluku System Monitor"),
            StringStruct("ProductVersion", project_version),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

exe = EXE(
    pyz,
    a.scripts,
    splash,
    splash.binaries,
    a.binaries,
    a.datas,
    [],
    name=app_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon_file) if icon_file.exists() else None,
    uac_admin=True,
    version=version_info,
)
