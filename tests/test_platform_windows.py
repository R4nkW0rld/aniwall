from __future__ import annotations

import hashlib

from universal_wallpaper_installer.core.manifest import empty_manifest
from universal_wallpaper_installer.core.models import InstalledWallpaper
from universal_wallpaper_installer.platforms.windows import WindowsBackend


def _backend(tmp_path):
    return WindowsBackend(prefix=tmp_path, env={})


def _manifest(backend, tmp_path, relpath="cars/cyberpunk.png", content=b"win-image"):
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
            display_name="Cyberpunk & Night",
        )
    )
    return manifest, destination


def test_windows_paths_with_prefix(tmp_path):
    backend = _backend(tmp_path)
    assert backend.platform_name == "windows"
    assert backend.backend_id == "windows"
    assert backend.install_root == (
        tmp_path / "Windows" / "Web" / "Wallpaper" / "Universal Wallpaper Installer"
    )
    assert backend.manifest_path == (
        tmp_path / "ProgramData" / "UniversalWallpaperInstaller" / "manifest.json"
    )


def test_windows_registration_writes_owned_theme(tmp_path):
    backend = _backend(tmp_path)
    manifest, destination = _manifest(backend, tmp_path)
    artifacts = backend.register(manifest)
    assert artifacts
    theme = artifacts[0].path
    assert theme.parent == tmp_path / "Windows" / "Resources" / "Themes"
    assert theme.suffix == ".theme"
    assert theme.exists()
    text = theme.read_text(encoding="utf-8")
    assert "[Slideshow]" in text
    assert str(backend.install_root) in text
    assert str(destination) in text or "Cyberpunk & Night" in text
    assert artifacts[0].sha256 == hashlib.sha256(theme.read_bytes()).hexdigest()
    assert backend.supports_registration is True


def test_windows_register_refuses_unowned_theme(tmp_path):
    backend = _backend(tmp_path)
    manifest, _ = _manifest(backend, tmp_path)
    theme = (
        tmp_path
        / "Windows"
        / "Resources"
        / "Themes"
        / "universal-wallpaper-installer.theme"
    )
    theme.parent.mkdir(parents=True)
    theme.write_text("[Theme]\nDisplayName=Distro theme\n", encoding="utf-8")
    try:
        backend.register(manifest)
    except Exception as exc:  # noqa: BLE001
        assert "unowned" in str(exc).lower() or "overwrite" in str(exc).lower()
    else:
        raise AssertionError("register should refuse to overwrite an unowned theme")
    assert theme.read_text(encoding="utf-8") == "[Theme]\nDisplayName=Distro theme\n"


def test_windows_unregister_removes_only_theme(tmp_path):
    backend = _backend(tmp_path)
    manifest, destination = _manifest(backend, tmp_path)
    manifest.artifacts = backend.register(manifest)
    themes = tmp_path / "Windows" / "Resources" / "Themes"
    other = themes / "distro.theme"
    other.write_text("[Theme]\nDisplayName=Keep\n", encoding="utf-8")
    outcome = backend.unregister(manifest)
    assert outcome.removed == [str(manifest.artifacts[0].path)]
    assert other.exists()
    assert destination.exists()


def test_windows_backend_never_writes_system_sources(tmp_path):
    backend = _backend(tmp_path)
    manifest, _ = _manifest(backend, tmp_path)
    backend.register(manifest)
    assert (tmp_path / "source").exists() is False
