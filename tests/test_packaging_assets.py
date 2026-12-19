from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path
import os
from pathlib import PureWindowsPath

from tests._shell import bash_executable

ROOT = Path(__file__).resolve().parents[1]


def _bash_path(path: Path) -> str:
    if os.name != "nt":
        return str(path)
    absolute = str(path.resolve()).replace("\\", "/")
    drive = PureWindowsPath(absolute).drive
    if drive:
        return "/" + drive.rstrip(":").lower() + absolute[len(drive):]
    return absolute


def test_pyproject_version_matches_config():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from universal_wallpaper_installer.config import VERSION

    assert data["project"]["version"] == VERSION
    assert data["project"]["name"] == "universal-wallpaper-installer"


def test_required_packaging_assets_exist():
    expected = [
        "packaging/universal-wallpaper-installer.spec",
        "packaging/entrypoint.py",
        "packaging/common/icon.png",
        "packaging/common/icon.ico",
        "packaging/common/icon.svg",
        "packaging/linux/universal-wallpaper-installer.desktop",
        "packaging/linux/build_appimage.sh",
        "packaging/linux/build_deb.sh",
        "packaging/linux/build_rpm.sh",
        "packaging/linux/rpm/universal-wallpaper-installer.spec",
        "packaging/windows/build_windows.ps1",
        "packaging/windows/installer.iss",
        "packaging/macos/build_macos.sh",
        ".github/workflows/build.yml",
        "README.md",
        "LICENSE",
        "scripts/generate_icons.py",
        "scripts/source_digest.py",
        "scripts/install-wallpapers.sh",
        "scripts/install-wallpapers.ps1",
    ]
    for relative in expected:
        assert (ROOT / relative).is_file(), relative


def test_desktop_entry_is_valid():
    text = (ROOT / "packaging/linux/universal-wallpaper-installer.desktop").read_text()
    assert "[Desktop Entry]" in text
    assert "Type=Application" in text
    assert "Exec=universal-wallpaper-installer gui" in text
    assert "Terminal=false" in text


def test_shell_scripts_parse():
    scripts = [
        "packaging/linux/build_appimage.sh",
        "packaging/linux/build_deb.sh",
        "packaging/linux/build_rpm.sh",
        "packaging/macos/build_macos.sh",
    ]
    for script in scripts:
        completed = subprocess.run(
            [bash_executable(), "-n", _bash_path(ROOT / script)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, f"{script}: {completed.stderr}"


def test_pyinstaller_spec_references_source_and_macos_bundle():
    spec = (ROOT / "packaging/universal-wallpaper-installer.spec").read_text()
    assert "packaging" in spec and "entrypoint.py" in spec
    assert 'sys.platform == "darwin"' in spec
    assert "Universal Wallpaper Installer.app" in spec
