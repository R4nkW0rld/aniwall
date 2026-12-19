# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder build spec for Linux, Windows, and macOS."""

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
SOURCE = ROOT / "src"
ENTRY = ROOT / "packaging" / "entrypoint.py"

datas = []
binaries = []
hiddenimports = []

if sys.platform == "win32":
    icon_candidate = ROOT / "packaging" / "common" / "icon.ico"
    icon = str(icon_candidate) if icon_candidate.exists() else None
elif sys.platform == "darwin":
    icon_candidate = ROOT / "packaging" / "common" / "icon.png"
    icon = str(icon_candidate) if icon_candidate.exists() else None
else:
    icon = None

a = Analysis(
    [str(ENTRY)],
    pathex=[str(SOURCE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="universal-wallpaper-installer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="universal-wallpaper-installer",
)

if sys.platform == "darwin":
    macOS_icon = ROOT / "packaging" / "macos" / "universal-wallpaper-installer.icns"
    app = BUNDLE(
        coll,
        name="Universal Wallpaper Installer.app",
        icon=str(macOS_icon) if macOS_icon.exists() else None,
        bundle_identifier="io.github.universalwallpaperinstaller.app",
        info_plist={
            "CFBundleDisplayName": "Universal Wallpaper Installer",
            "CFBundleShortVersionString": "1.0.0",
            "CFBundleVersion": "1.0.0",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            "NSHumanReadableCopyright": "MIT License",
        },
    )
