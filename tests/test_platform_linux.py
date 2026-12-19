from __future__ import annotations

import hashlib
import json
import os
import stat
import xml.etree.ElementTree as ET

import pytest

from universal_wallpaper_installer.core.manifest import empty_manifest
from universal_wallpaper_installer.core.models import InstalledWallpaper
from universal_wallpaper_installer.errors import RegistrationError
from universal_wallpaper_installer.platforms.linux import LinuxBackend, detect_linux_desktops


def _backend(tmp_path, desktops=("gnome",)):
    return LinuxBackend(prefix=tmp_path, desktops=desktops, env={})


def _manifest_with_file(backend, tmp_path, relpath=None, content=b"image-bytes"):
    if relpath is None:
        relpath = (
            r"cars/cyber & night.png"
            if os.name == "nt"
            else "cars/cyber & <night>.png"
        )
    destination = backend.install_root / relpath
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    manifest = empty_manifest(
        platform=backend.platform_name,
        backend=backend.backend_id,
        install_root=backend.install_root,
        source_root=tmp_path / "source",
    )
    manifest.wallpapers.append(
        InstalledWallpaper(
            source_relpath=relpath,
            installed_relpath=relpath,
            sha256=hashlib.sha256(content).hexdigest(),
            size=len(content),
            width=3840,
            height=2160,
            format="PNG",
            installed_at=manifest.created_at,
            display_name="Cyber & <Night>",
        )
    )
    return manifest, destination


@pytest.mark.parametrize(
    "env, expected",
    [
        ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, ("gnome",)),
        ({"DESKTOP_SESSION": "plasma"}, ("kde",)),
        ({"XDG_CURRENT_DESKTOP": "KDE"}, ("kde",)),
        ({"XDG_CURRENT_DESKTOP": "X-Cinnamon"}, ("cinnamon",)),
        ({"XDG_CURRENT_DESKTOP": "XFCE"}, ("xfce",)),
        ({"XDG_CURRENT_DESKTOP": "MATE"}, ("mate",)),
        ({"XDG_CURRENT_DESKTOP": "KDE;GNOME"}, ("gnome", "kde")),
        ({}, ()),
    ],
)
def test_detect_linux_desktops(env, expected):
    assert detect_linux_desktops(env) == expected


def test_linux_paths_are_prefixed(tmp_path):
    backend = _backend(tmp_path)
    assert backend.install_root == tmp_path / "usr/share/backgrounds/universal-wallpaper-installer"
    assert backend.manifest_path == tmp_path / "var/lib/universal-wallpaper-installer/manifest.json"
    assert backend.supports_registration is True
    assert backend.desktops == ("gnome",)


def test_gnome_xml_registration(tmp_path):
    backend = _backend(tmp_path, ("gnome",))
    manifest, destination = _manifest_with_file(backend, tmp_path)
    artifacts = backend.register(manifest)
    assert len(artifacts) == 1
    xml_path = tmp_path / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml"
    assert artifacts[0].path == xml_path
    assert artifacts[0].kind == "file"
    text = xml_path.read_text()
    assert "gnome-wp-list.dtd" in text
    root = ET.fromstring(text.split("\n", 2)[2])
    assert root.tag == "wallpapers"
    wallpaper = root.find("wallpaper")
    assert wallpaper is not None
    assert wallpaper.findtext("name") == "Cyber & <Night>"
    assert wallpaper.findtext("filename") == str(destination)
    assert wallpaper.findtext("options") == "zoom"
    assert artifacts[0].sha256 == hashlib.sha256(xml_path.read_bytes()).hexdigest()


def test_cinnamon_and_mate_xml_registration(tmp_path):
    backend = _backend(tmp_path, ("cinnamon", "mate"))
    manifest, _ = _manifest_with_file(backend, tmp_path)
    artifacts = backend.register(manifest)
    paths = {artifact.path for artifact in artifacts}
    cinnamon = tmp_path / "usr/share/cinnamon-background-properties/universal-wallpaper-installer.xml"
    mate = tmp_path / "usr/share/mate-background-properties/universal-wallpaper-installer.xml"
    assert paths == {cinnamon, mate}
    assert "cinnamon-wp-list.dtd" in cinnamon.read_text()
    assert "mate-wp-list.dtd" in mate.read_text()
    assert "<artist>Universal Wallpaper Installer</artist>" in cinnamon.read_text()


def test_kde_wallpaper_package_structure(tmp_path):
    backend = _backend(tmp_path, ("kde",))
    manifest, destination = _manifest_with_file(backend, tmp_path, "cars/cyber.png", b"png")
    artifacts = backend.register(manifest)
    package_dirs = list((tmp_path / "usr/share/wallpapers").glob("UniversalWallpaperInstaller-*"))
    assert len(package_dirs) == 1
    package = package_dirs[0]
    assert artifacts[0].kind == "dir" and artifacts[0].path == package
    metadata = json.loads((package / "metadata.json").read_text())
    assert metadata["KPackageStructure"] == "Plasma/Wallpaper"
    assert metadata["KPlugin"]["Name"] == "Cyber & <Night>"
    assert metadata["KPlugin"]["Id"] == package.name
    assert "Plasma/Wallpaper" in (package / "metadata.desktop").read_text()
    image_link = package / "contents/images/3840x2160.png"
    assert image_link.is_symlink()
    assert image_link.resolve() == destination.resolve()
    screenshot = package / "contents/screenshot.png"
    assert screenshot.is_symlink()
    assert screenshot.resolve() == destination.resolve()


def test_xfce_registration_creates_symlinks(tmp_path):
    backend = _backend(tmp_path, ("xfce",))
    manifest, destination = _manifest_with_file(backend, tmp_path)
    artifacts = backend.register(manifest)
    assert len(artifacts) == 1
    link = artifacts[0].path
    assert link.parent == tmp_path / "usr/share/xfce4/backdrops"
    assert link.is_symlink()
    assert link.resolve() == destination.resolve()
    assert artifacts[0].kind == "symlink"


def test_unknown_desktop_skips_registration(tmp_path):
    backend = _backend(tmp_path, ())
    manifest, _ = _manifest_with_file(backend, tmp_path)
    assert backend.register(manifest) == []
    assert backend.supports_registration is False


def test_register_refuses_to_overwrite_unowned_xml(tmp_path):
    backend = _backend(tmp_path, ("gnome",))
    manifest, _ = _manifest_with_file(backend, tmp_path)
    xml_path = tmp_path / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml"
    xml_path.parent.mkdir(parents=True)
    xml_path.write_text("unrelated distro wallpaper list")
    with pytest.raises(RegistrationError):
        backend.register(manifest)
    assert xml_path.read_text() == "unrelated distro wallpaper list"


def test_unregister_removes_only_owned_artifacts(tmp_path):
    backend = _backend(tmp_path, ("gnome", "kde", "xfce"))
    manifest, destination = _manifest_with_file(backend, tmp_path)
    manifest.artifacts = backend.register(manifest)
    gnome_dir = tmp_path / "usr/share/gnome-background-properties"
    unrelated_xml = gnome_dir / "distro.xml"
    unrelated_xml.write_text("keep me")
    xfce_file = tmp_path / "usr/share/xfce4/backdrops/other.png"
    xfce_file.write_bytes(b"keep")
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"outside")
    foreign_link = tmp_path / "usr/share/xfce4/backdrops/foreign.png"
    foreign_link.symlink_to(outside)
    manifest.artifacts.append(
        type(manifest.artifacts[0])(path=foreign_link, kind="symlink", description="foreign")
    )

    outcome = backend.unregister(manifest)

    assert unrelated_xml.read_text() == "keep me"
    assert xfce_file.exists()
    assert foreign_link.is_symlink()
    assert destination.exists()
    removed_paths = {path for path in outcome.removed}
    assert str(gnome_dir / "universal-wallpaper-installer.xml") in removed_paths
    assert any(item.reason for item in outcome.skipped if "foreign.png" in item.relative_path)


def test_kde_register_replaces_owned_package_on_reinstall(tmp_path):
    backend = _backend(tmp_path, ("kde",))
    manifest, _ = _manifest_with_file(backend, tmp_path)
    manifest.artifacts = backend.register(manifest)
    stale = manifest.artifacts[0].path / "contents/images/stale.bin"
    stale.write_bytes(b"stale")
    new_artifacts = backend.register(manifest)
    assert len(new_artifacts) == 1
    assert not stale.exists()
    assert (new_artifacts[0].path / "contents/images/3840x2160.png").is_symlink()
