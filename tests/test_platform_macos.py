from __future__ import annotations

import hashlib

from universal_wallpaper_installer.core.manifest import empty_manifest
from universal_wallpaper_installer.core.models import InstalledWallpaper
from universal_wallpaper_installer.platforms.macos import MacOSBackend


def _backend(tmp_path):
    return MacOSBackend(prefix=tmp_path)


def _manifest(backend, tmp_path, relpath="cars/neon.png", content=b"mac-image"):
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
            width=2560,
            height=1440,
            format="PNG",
            installed_at=manifest.created_at,
            display_name="Neon",
        )
    )
    return manifest, destination


def test_macos_paths_with_prefix(tmp_path):
    backend = _backend(tmp_path)
    assert backend.platform_name == "macos"
    assert backend.backend_id == "macos"
    assert backend.install_root == (
        tmp_path / "Library" / "Desktop Pictures" / "Universal Wallpaper Installer"
    )
    assert backend.manifest_path == (
        tmp_path
        / "Library"
        / "Application Support"
        / "UniversalWallpaperInstaller"
        / "manifest.json"
    )
    assert backend.supports_registration is False
    assert backend.limitations


def test_macos_registration_has_no_system_writes(tmp_path):
    backend = _backend(tmp_path)
    manifest, destination = _manifest(backend, tmp_path)
    assert backend.register(manifest) == []
    assert destination.exists()
    assert not (tmp_path / "System").exists()


def test_macos_unregister_is_safe_noop(tmp_path):
    backend = _backend(tmp_path)
    manifest, destination = _manifest(backend, tmp_path)
    manifest.artifacts = backend.register(manifest)
    outcome = backend.unregister(manifest)
    assert outcome.removed == []
    assert outcome.failed == []
    assert destination.exists()
