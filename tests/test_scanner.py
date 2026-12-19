from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
from PIL import Image

from universal_wallpaper_installer.core.scanner import scan_collection
from universal_wallpaper_installer.core.thumbnails import ThumbnailCache
from universal_wallpaper_installer.errors import ScanError


def _make_image(path: Path, size=(320, 180), color=(30, 80, 160), mode="RGB", fmt=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new(mode, size, color)
    if mode == "RGBA":
        image.putalpha(128)
    image.save(path, format=fmt)
    return path


def _tree_digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_scan_recursive_and_supported_formats(tmp_path):
    _make_image(tmp_path / "root.jpg", (640, 360))
    _make_image(tmp_path / "nested" / "alpha.png", (800, 450), mode="RGBA")
    _make_image(tmp_path / "nested" / "deep" / "beta.webp", (1280, 720), fmt="WEBP")
    _make_image(tmp_path / "nested" / "deep" / "gamma.bmp", (1024, 768))
    _make_image(tmp_path / "nested" / "deep" / "delta.tiff", (1600, 900))
    _make_image(tmp_path / "static.gif", (100, 100), color=(200, 20, 20))

    result = scan_collection(tmp_path, perceptual=False)

    assert result.total == 6
    assert result.format_counts() == {
        "BMP": 1,
        "GIF": 1,
        "JPEG": 1,
        "PNG": 1,
        "TIFF": 1,
        "WEBP": 1,
    }
    by_name = {item.name: item for item in result.wallpapers}
    assert by_name["root.jpg"].relative_path == "root.jpg"
    assert by_name["alpha.png"].relative_path == "nested/alpha.png"
    assert by_name["alpha.png"].resolution == "800×450"
    assert by_name["alpha.png"].has_alpha is True
    assert by_name["root.jpg"].width == 640 and by_name["root.jpg"].height == 360
    assert by_name["root.jpg"].aspect_ratio == "16:9"
    assert len(by_name["root.jpg"].sha256) == 64
    assert by_name["root.jpg"].dhash is None
    assert result.issues == []


def test_scan_does_not_modify_source(tmp_path):
    _make_image(tmp_path / "one.png", (64, 64))
    _make_image(tmp_path / "sub" / "two.jpg", (64, 64))
    before = _tree_digest(tmp_path)
    scan_collection(tmp_path)
    assert _tree_digest(tmp_path) == before


def test_scan_reports_corrupt_and_unsupported_but_continues(tmp_path):
    _make_image(tmp_path / "good.png", (64, 64))
    (tmp_path / "broken.png").write_bytes(b"not an image at all")
    (tmp_path / "vector.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    (tmp_path / "notes.txt").write_text("ignored")

    result = scan_collection(tmp_path, perceptual=False)

    assert [item.name for item in result.wallpapers] == ["good.png"]
    assert any(issue.relative_path == "broken.png" for issue in result.issues)
    assert any(issue.relative_path == "vector.svg" for issue in result.skipped)
    assert not any(issue.relative_path == "notes.txt" for issue in result.issues)


def test_scan_detects_exact_duplicates(tmp_path):
    first = _make_image(tmp_path / "a.png", (100, 100), color=(10, 20, 30))
    second = tmp_path / "z-copy.png"
    second.write_bytes(first.read_bytes())

    result = scan_collection(tmp_path, perceptual=False)

    assert result.total == 2
    assert result.duplicate_count == 1
    by_name = {item.name: item for item in result.wallpapers}
    assert by_name["a.png"].duplicate_of is None
    assert by_name["z-copy.png"].duplicate_of == "a.png"


def test_scan_detects_perceptual_near_duplicates(tmp_path):
    base = Image.new("RGB", (320, 180))
    pixels = base.load()
    for y in range(180):
        for x in range(320):
            pixels[x, y] = (x % 256, y % 256, (x + y) % 256)
    base.save(tmp_path / "base.png")
    altered = base.copy()
    altered.putpixel((10, 10), (1, 2, 3))
    altered.save(tmp_path / "altered.png")

    result = scan_collection(tmp_path, perceptual=True)

    by_name = {item.name: item for item in result.wallpapers}
    assert by_name["base.png"].sha256 != by_name["altered.png"].sha256
    assert by_name["base.png"].dhash is not None
    assert "altered.png" in by_name["base.png"].near_duplicates
    assert "base.png" in by_name["altered.png"].near_duplicates


def test_scan_display_names_are_unique_for_same_stem(tmp_path):
    _make_image(tmp_path / "same.jpg", (64, 64))
    _make_image(tmp_path / "same.png", (64, 64), color=(90, 90, 90))

    result = scan_collection(tmp_path, perceptual=False)
    names = [item.display_name for item in result.wallpapers]
    assert len(set(names)) == 2


def test_scan_excludes_project_directories(tmp_path):
    _make_image(tmp_path / "keep.png", (64, 64))
    _make_image(tmp_path / ".git" / "ignored.png", (64, 64))
    _make_image(tmp_path / "tests" / "ignored.png", (64, 64))

    result = scan_collection(tmp_path, perceptual=False)

    assert [item.relative_path for item in result.wallpapers] == ["keep.png"]


def test_scan_skips_symlinks(tmp_path):
    real = _make_image(tmp_path / "real.png", (64, 64))
    link = tmp_path / "link.png"
    try:
        link.symlink_to(real)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    result = scan_collection(tmp_path, perceptual=False)
    assert [item.name for item in result.wallpapers] == ["real.png"]
    assert any(issue.relative_path == "link.png" for issue in result.issues)


def test_scan_missing_root_raises(tmp_path):
    with pytest.raises(ScanError):
        scan_collection(tmp_path / "missing")


def test_thumbnail_cache_creates_jpeg_once(tmp_path):
    source = _make_image(tmp_path / "source.png", (1920, 1080), mode="RGBA")
    scan = scan_collection(tmp_path, perceptual=False)
    wallpaper = scan.wallpapers[0]
    cache = ThumbnailCache(tmp_path / "cache")

    first = cache.get(wallpaper)
    assert first.exists() and first.suffix == ".jpg"
    with Image.open(first) as im:
        assert im.size == (320, 180)
    mtime = first.stat().st_mtime_ns
    second = cache.get(wallpaper)
    assert second == first
    assert second.stat().st_mtime_ns == mtime
    assert source.exists()


def test_scan_progress_callback(tmp_path):
    _make_image(tmp_path / "one.png", (64, 64))
    _make_image(tmp_path / "two.png", (64, 64), color=(1, 2, 3))
    events = []
    result = scan_collection(tmp_path, perceptual=False, progress=events.append)
    assert result.total == 2
    assert events
    assert any(event.phase == "scan" for event in events)
