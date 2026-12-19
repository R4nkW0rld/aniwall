from pathlib import Path

from universal_wallpaper_installer.config import (
    APP_NAME,
    MANIFEST_SCHEMA_VERSION,
    SUPPORTED_EXTENSIONS,
    VERSION,
)
from universal_wallpaper_installer.core.models import (
    Artifact,
    InstalledWallpaper,
    Manifest,
    ProgressEvent,
    Wallpaper,
)


def test_config_constants_are_stable():
    assert APP_NAME == "Universal Wallpaper Installer"
    assert VERSION
    assert MANIFEST_SCHEMA_VERSION == 1
    assert ".jpg" in SUPPORTED_EXTENSIONS
    assert ".png" in SUPPORTED_EXTENSIONS
    assert ".webp" in SUPPORTED_EXTENSIONS
    assert ".bmp" in SUPPORTED_EXTENSIONS
    assert ".tiff" in SUPPORTED_EXTENSIONS


def test_wallpaper_display_properties():
    wallpaper = Wallpaper(
        path=Path("/source/cars/cyberpunk.png"),
        relative_path="cars/cyberpunk.png",
        name="cyberpunk.png",
        display_name="cyberpunk",
        width=3840,
        height=2160,
        format="PNG",
        mode="RGBA",
        size=1234,
        sha256="a" * 64,
        dhash=123,
    )
    assert wallpaper.resolution == "3840×2160"
    assert wallpaper.extension == ".png"
    assert wallpaper.aspect_ratio == "16:9"


def test_manifest_round_trip_shape():
    installed = InstalledWallpaper(
        source_relpath="cars/cyberpunk.png",
        installed_relpath="cars/cyberpunk.png",
        sha256="b" * 64,
        size=10,
        width=1920,
        height=1080,
        format="PNG",
        installed_at="2026-12-19T00:00:00+00:00",
    )
    artifact = Artifact(
        path=Path("/usr/share/gnome-background-properties/uwi.xml"),
        kind="file",
        sha256="c" * 64,
        description="GNOME wallpaper list",
    )
    manifest = Manifest(
        schema_version=MANIFEST_SCHEMA_VERSION,
        app_version=VERSION,
        install_id="id-1",
        platform="linux",
        backend="linux-gnome",
        install_root=Path("/usr/share/backgrounds/universal-wallpaper-installer"),
        source_root=Path("/source"),
        created_at="2026-12-19T00:00:00+00:00",
        updated_at="2026-12-19T00:00:00+00:00",
        wallpapers=[installed],
        artifacts=[artifact],
    )
    data = manifest.to_dict()
    assert data["schema_version"] == 1
    assert data["wallpapers"][0]["installed_relpath"] == "cars/cyberpunk.png"
    assert data["artifacts"][0]["path"].endswith("uwi.xml")
    assert Manifest.from_dict(data) == manifest


def test_progress_event_serialization():
    event = ProgressEvent(phase="copy", current=1, total=3, message="Copying", item="a.png")
    assert event.to_dict() == {
        "phase": "copy",
        "current": 1,
        "total": 3,
        "message": "Copying",
        "item": "a.png",
        "level": "info",
        "data": {},
    }
