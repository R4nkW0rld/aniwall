from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from universal_wallpaper_installer.core.installer import (
    install_wallpapers,
    uninstall_wallpapers,
    verify_installation,
)
from universal_wallpaper_installer.core.manifest import ManifestStore
from universal_wallpaper_installer.core.models import InstallOptions, Manifest
from universal_wallpaper_installer.errors import ManifestError
from universal_wallpaper_installer.platforms.base import PlatformBackend, PlatformPaths


def _image(path: Path, color=(20, 40, 80), size=(640, 360), mode="RGB"):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new(mode, size, color)
    if mode == "RGBA":
        image.putalpha(180)
    image.save(path)
    return path


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class FakeBackend(PlatformBackend):
    platform_name = "linux"
    backend_id = "fake-gnome"
    display_name = "Fake GNOME"
    supported_desktops = ("gnome",)

    def __init__(self, root: Path, *, desktops=("gnome",), fail_register=False):
        paths = PlatformPaths(
            install_root=root / "usr/share/backgrounds/universal-wallpaper-installer",
            manifest_path=root / "var/lib/universal-wallpaper-installer/manifest.json",
            data_dir=root / "var/lib/universal-wallpaper-installer",
        )
        super().__init__(paths, desktops=desktops)
        self.reg_dir = root / "usr/share/gnome-background-properties"
        self.fail_register = fail_register
        self.register_calls = 0

    def registration_roots(self):
        return (self.reg_dir,)

    def register(self, manifest: Manifest):
        self.register_calls += 1
        if self.fail_register:
            raise PermissionError("simulated registration failure")
        from universal_wallpaper_installer.core.models import Artifact
        from universal_wallpaper_installer.core.paths import atomic_write_text, sha256_bytes

        self.reg_dir.mkdir(parents=True, exist_ok=True)
        path = self.reg_dir / "uwi-registered.txt"
        text = "\n".join(item.installed_relpath for item in manifest.wallpapers) + "\n"
        atomic_write_text(path, text)
        return [Artifact(path=path, kind="file", sha256=sha256_bytes(text.encode()))]


def _source(tmp_path):
    root = tmp_path / "source"
    _image(root / "a.png", color=(10, 20, 30))
    _image(root / "cars" / "b.jpg", color=(40, 50, 60))
    _image(root / "cars" / "sub" / "c.png", color=(70, 80, 90), mode="RGBA")
    return root


def _backend(tmp_path, **kwargs):
    return FakeBackend(tmp_path / "root", **kwargs)


def _install(backend, source, tmp_path, **kwargs):
    options = InstallOptions(
        source_root=source,
        manifest_path=backend.manifest_path,
        install_root=backend.install_root,
        **kwargs,
    )
    return install_wallpapers(options, backend)


def test_first_install_copies_preserves_names_and_source(tmp_path):
    source = _source(tmp_path)
    before = _hashes(source)
    backend = _backend(tmp_path)

    result = _install(backend, source, tmp_path)

    assert result.success is True
    assert result.installed_count == 3
    assert backend.install_root.joinpath("a.png").read_bytes() == (source / "a.png").read_bytes()
    assert backend.install_root.joinpath("cars/b.jpg").exists()
    assert backend.install_root.joinpath("cars/sub/c.png").exists()
    assert _hashes(source) == before
    manifest = ManifestStore(backend.manifest_path).load()
    assert manifest is not None and len(manifest.wallpapers) == 3
    assert len(manifest.artifacts) == 1
    assert manifest.backend == "fake-gnome"
    assert manifest.source_root == source.resolve()
    assert backend.reg_dir.joinpath("uwi-registered.txt").exists()
    assert result.registered_desktops == ["gnome"]


def test_reinstall_is_idempotent_and_skips_existing(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    calls = backend.register_calls

    second = _install(backend, source, tmp_path)

    assert second.success is True
    assert second.installed_count == 0
    assert len(second.skipped) == 3
    assert all(item.code == "already_installed" for item in second.skipped)
    manifest = ManifestStore(backend.manifest_path).load()
    assert len(manifest.wallpapers) == 3
    assert backend.register_calls == calls + 1


def test_reinstall_updates_changed_source(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    _image(source / "a.png", color=(200, 100, 50))
    new_hash = hashlib.sha256((source / "a.png").read_bytes()).hexdigest()

    result = _install(backend, source, tmp_path)

    assert result.success is True
    assert backend.install_root.joinpath("a.png").read_bytes() == (source / "a.png").read_bytes()
    manifest = ManifestStore(backend.manifest_path).load()
    assert manifest.has_hash(new_hash) is not None
    assert next(item for item in result.installed if item.installed_relpath == "a.png")


def test_install_selected_subset_only(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    result = _install(backend, source, tmp_path, selected_relpaths=("cars/b.jpg",))
    assert result.success is True
    assert result.installed_count == 1
    assert backend.install_root.joinpath("cars/b.jpg").exists()
    assert not backend.install_root.joinpath("a.png").exists()
    manifest = ManifestStore(backend.manifest_path).load()
    assert [item.installed_relpath for item in manifest.wallpapers] == ["cars/b.jpg"]


def test_install_rejects_unknown_selection(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    result = _install(backend, source, tmp_path, selected_relpaths=("../escape.png", "missing.png"))
    assert result.success is False
    assert result.installed == []
    assert len(result.failed) == 2


def test_install_never_overwrites_unowned_destination(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    conflict = backend.install_root / "a.png"
    conflict.parent.mkdir(parents=True, exist_ok=True)
    conflict.write_bytes(b"distro wallpaper")
    result = _install(backend, source, tmp_path, force=True)
    assert conflict.read_bytes() == b"distro wallpaper"
    assert any(item.code == "conflict" and "a.png" in item.relative_path for item in result.skipped)
    assert result.success is False
    assert backend.install_root.joinpath("cars/b.jpg").exists()


def test_install_dry_run_makes_no_changes(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    before = _hashes(tmp_path)
    result = _install(backend, source, tmp_path, dry_run=True)
    assert result.success is True
    assert result.dry_run is True
    assert result.installed_count == 3
    assert _hashes(tmp_path) == before
    assert not backend.manifest_path.exists()
    assert backend.register_calls == 0


def test_registration_failure_rolls_back_new_files(tmp_path):
    source = _source(tmp_path)
    before = _hashes(source)
    backend = _backend(tmp_path)
    backend.fail_register = True
    result = _install(backend, source, tmp_path)
    assert result.success is False
    assert result.needs_elevation is True
    assert "registration" in result.message.lower()
    assert not backend.install_root.exists()
    assert not backend.manifest_path.exists()
    assert _hashes(source) == before


def test_install_skips_duplicate_source_hash_within_manifest(tmp_path):
    source = _source(tmp_path)
    duplicate = source / "copy-of-a.png"
    duplicate.write_bytes((source / "a.png").read_bytes())
    backend = _backend(tmp_path)
    result = _install(backend, source, tmp_path)
    assert any(item.code == "duplicate" for item in result.skipped)
    assert not backend.install_root.joinpath("copy-of-a.png").exists()
    manifest = ManifestStore(backend.manifest_path).load()
    assert len(manifest.wallpapers) == 3


def test_uninstall_removes_only_owned_files_and_preserves_sources(tmp_path):
    source = _source(tmp_path)
    source_before = _hashes(source)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    distro_file = backend.install_root / "keep-unrelated.png"
    distro_file.write_bytes(b"foreign")
    unrelated = backend.reg_dir / "distro.xml"
    unrelated.write_text("distro")

    outcome = uninstall_wallpapers(backend)

    assert outcome.success is True
    assert backend.install_root.joinpath("a.png").exists() is False
    assert backend.install_root.joinpath("cars/b.jpg").exists() is False
    assert distro_file.exists()
    assert unrelated.read_text() == "distro"
    assert backend.reg_dir.joinpath("uwi-registered.txt").exists() is False
    assert not backend.manifest_path.exists()
    assert _hashes(source) == source_before


def test_uninstall_missing_source_still_removes_installed_copy(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    (source / "a.png").unlink()
    outcome = uninstall_wallpapers(backend)
    assert outcome.success is True
    assert not backend.install_root.joinpath("a.png").exists()


def test_uninstall_modified_owned_file_requires_force(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    installed = backend.install_root / "a.png"
    installed.write_bytes(b"user changed this")

    blocked = uninstall_wallpapers(backend)
    assert blocked.success is False
    assert installed.read_bytes() == b"user changed this"
    assert any(item.code == "modified" for item in blocked.skipped)
    assert backend.manifest_path.exists()

    forced = uninstall_wallpapers(backend, force=True)
    assert forced.success is True
    assert not installed.exists()
    assert not backend.manifest_path.exists()


def test_uninstall_dry_run_changes_nothing(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    before = _hashes(tmp_path)
    outcome = uninstall_wallpapers(backend, dry_run=True)
    assert outcome.success is True
    assert outcome.dry_run is True
    assert _hashes(tmp_path) == before


def test_uninstall_nothing_installed(tmp_path):
    backend = _backend(tmp_path)
    outcome = uninstall_wallpapers(backend)
    assert outcome.success is True
    assert "nothing" in outcome.message.lower()


def test_tampered_manifest_path_is_refused(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    data = json.loads(backend.manifest_path.read_text())
    data["wallpapers"][0]["installed_relpath"] = "../../outside.png"
    backend.manifest_path.write_text(json.dumps(data))
    with pytest.raises(ManifestError):
        uninstall_wallpapers(backend)
    with pytest.raises(ManifestError):
        verify_installation(backend)


def test_verify_reports_ok_then_missing_and_modified(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    _install(backend, source, tmp_path)
    ok = verify_installation(backend)
    assert ok.ok is True
    assert ok.checked_files == 3
    backend.install_root.joinpath("a.png").unlink()
    backend.install_root.joinpath("cars/b.jpg").write_bytes(b"changed")
    bad = verify_installation(backend)
    assert bad.ok is False
    assert "a.png" in bad.missing
    assert "cars/b.jpg" in bad.modified


def test_progress_events_reported(tmp_path):
    source = _source(tmp_path)
    backend = _backend(tmp_path)
    events = []
    result = install_wallpapers(
        InstallOptions(
            source_root=source,
            manifest_path=backend.manifest_path,
            install_root=backend.install_root,
        ),
        backend,
        progress=events.append,
    )
    assert result.success is True
    assert any(event.phase == "copy" for event in events)
    assert any(event.phase == "register" for event in events)
    assert events[-1].phase == "complete"
