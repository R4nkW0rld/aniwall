from __future__ import annotations

import platform

import pytest

from universal_wallpaper_installer.errors import UnsupportedPlatformError
from universal_wallpaper_installer.platforms.factory import create_backend, detect_platform_name


def test_detect_platform_names(monkeypatch):
    for system, expected in [("Linux", "linux"), ("Windows", "windows"), ("Darwin", "macos")]:
        monkeypatch.setattr(platform, "system", lambda value=system: value)
        assert detect_platform_name() == expected


def test_detect_unknown_platform(monkeypatch):
    monkeypatch.setattr(platform, "system", lambda: "Plan9")
    with pytest.raises(UnsupportedPlatformError):
        detect_platform_name()


def test_create_linux_backend_with_prefix(tmp_path):
    backend = create_backend(
        prefix=tmp_path,
        desktops=("gnome",),
        system_name="Linux",
        env={"XDG_CURRENT_DESKTOP": "GNOME"},
    )
    assert backend.platform_name == "linux"
    assert backend.backend_id == "linux-gnome"
    assert backend.install_root == tmp_path / "usr/share/backgrounds/universal-wallpaper-installer"
    assert backend.manifest_path == tmp_path / "var/lib/universal-wallpaper-installer/manifest.json"


def test_create_windows_backend_with_prefix(tmp_path):
    backend = create_backend(prefix=tmp_path, system_name="Windows")
    assert backend.platform_name == "windows"
    assert backend.backend_id == "windows"
    assert "Web" in backend.install_root.parts
    assert "Wallpaper" in backend.install_root.parts


def test_create_linux_backend_for_explicit_desktop_on_windows_host(tmp_path):
    backend = create_backend(
        prefix=tmp_path,
        desktops=("gnome",),
        system_name="Windows",
    )
    assert backend.platform_name == "linux"
    assert backend.backend_id == "linux-gnome"
    assert backend.install_root == tmp_path / "usr/share/backgrounds/universal-wallpaper-installer"


def test_create_macos_backend_with_prefix(tmp_path):
    backend = create_backend(prefix=tmp_path, system_name="Darwin")
    assert backend.platform_name == "macos"
    assert backend.install_root == tmp_path / "Library/Desktop Pictures/Universal Wallpaper Installer"
    assert backend.manifest_path == (
        tmp_path / "Library/Application Support/UniversalWallpaperInstaller/manifest.json"
    )


def test_explicit_manifest_and_install_overrides(tmp_path):
    backend = create_backend(
        prefix=tmp_path,
        desktops=("gnome",),
        system_name="Linux",
        manifest_path=tmp_path / "custom/manifest.json",
        install_root=tmp_path / "custom/wallpapers",
    )
    assert backend.manifest_path == tmp_path / "custom/manifest.json"
    assert backend.install_root == tmp_path / "custom/wallpapers"
