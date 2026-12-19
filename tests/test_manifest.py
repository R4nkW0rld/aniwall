from __future__ import annotations

import json

import pytest

from universal_wallpaper_installer.core.manifest import (
    ManifestStore,
    empty_manifest,
    validate_manifest,
)
from universal_wallpaper_installer.core.models import Artifact, InstalledWallpaper
from universal_wallpaper_installer.errors import ManifestError


def _manifest(tmp_path):
    return empty_manifest(
        platform="linux",
        backend="linux-gnome",
        install_root=tmp_path / "install",
        source_root=tmp_path / "source",
    )


def test_empty_manifest_defaults(tmp_path):
    manifest = _manifest(tmp_path)
    assert manifest.schema_version == 1
    assert manifest.install_id
    assert manifest.wallpapers == []
    assert manifest.artifacts == []
    assert manifest.created_at == manifest.updated_at


def test_store_round_trip(tmp_path):
    store = ManifestStore(tmp_path / "state" / "manifest.json")
    manifest = _manifest(tmp_path)
    manifest.wallpapers.append(
        InstalledWallpaper(
            source_relpath="a.png",
            installed_relpath="a.png",
            sha256="a" * 64,
            size=12,
            width=10,
            height=10,
            format="PNG",
            installed_at=manifest.created_at,
        )
    )
    manifest.artifacts.append(
        Artifact(path=tmp_path / "reg.xml", kind="file", sha256="b" * 64, description="test")
    )
    store.save(manifest)
    loaded = store.load()
    assert loaded == manifest
    assert not list(store.path.parent.glob("*.tmp"))


def test_store_missing_returns_none(tmp_path):
    assert ManifestStore(tmp_path / "missing.json").load() is None


def test_store_corrupt_json_raises(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text("{not json")
    with pytest.raises(ManifestError):
        ManifestStore(path).load()


def test_store_wrong_schema_raises(tmp_path):
    path = tmp_path / "manifest.json"
    data = _manifest(tmp_path).to_dict()
    data["schema_version"] = 99
    path.write_text(json.dumps(data))
    with pytest.raises(ManifestError, match="schema"):
        ManifestStore(path).load()


def test_validate_rejects_traversal_and_duplicate_wallpapers(tmp_path):
    manifest = _manifest(tmp_path)
    first = InstalledWallpaper(
        source_relpath="a.png",
        installed_relpath="../escape.png",
        sha256="a" * 64,
        size=1,
        width=1,
        height=1,
        format="PNG",
        installed_at=manifest.created_at,
    )
    manifest.wallpapers.append(first)
    with pytest.raises(ManifestError):
        validate_manifest(manifest)

    manifest.wallpapers[0] = InstalledWallpaper(
        source_relpath="a.png",
        installed_relpath="a.png",
        sha256="a" * 64,
        size=1,
        width=1,
        height=1,
        format="PNG",
        installed_at=manifest.created_at,
    )
    manifest.wallpapers.append(manifest.wallpapers[0])
    with pytest.raises(ManifestError):
        validate_manifest(manifest)


def test_validate_rejects_relative_install_root(tmp_path):
    manifest = _manifest(tmp_path)
    manifest.install_root = __import__("pathlib").Path("relative/root")
    with pytest.raises(ManifestError):
        validate_manifest(manifest)


def test_save_refuses_invalid_manifest(tmp_path):
    store = ManifestStore(tmp_path / "manifest.json")
    manifest = _manifest(tmp_path)
    manifest.schema_version = 2
    with pytest.raises(ManifestError):
        store.save(manifest)
    assert not store.path.exists()
