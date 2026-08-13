# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

project_root = Path(SPECPATH).parent
source_root = project_root / "src" / "hanluku_system_monitor"
default_app_name = "Hanluku_"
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
    (
        str(source_root / "assets" / "fonts" / "FiraCode-Regular.ttf"),
        "hanluku_system_monitor/assets/fonts",
    ),
    (
        str(source_root / "assets" / "fonts" / "FiraCode-Bold.ttf"),
        "hanluku_system_monitor/assets/fonts",
    ),
]
binaries = []
hiddenimports = ["clr", "pythonnet", "clr_loader", "psutil"]

for package_name in ("pythonnet", "PySide6"):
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
)
