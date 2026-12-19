"""Disk-backed thumbnail cache used by the GUI and tests."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from ..config import APP_SLUG, THUMBNAIL_QUALITY, THUMBNAIL_SIZE
from ..errors import ScanError
from .models import Wallpaper


def default_cache_dir() -> Path:
    override = os.environ.get("UWI_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / APP_SLUG / "thumbnails"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / APP_SLUG / "thumbnails"
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / APP_SLUG / "thumbnails"


class ThumbnailCache:
    """Generate and cache cropped JPEG thumbnails keyed by source SHA-256."""

    def __init__(self, cache_dir: Path | str | None = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else default_cache_dir()

    def path_for(self, sha256: str) -> Path:
        return self.cache_dir / f"{sha256}.jpg"

    def get(self, wallpaper: Wallpaper) -> Path:
        destination = self.path_for(wallpaper.sha256)
        if destination.is_file() and destination.stat().st_size > 0:
            return destination
        if not wallpaper.path.is_file():
            raise ScanError(f"Source image no longer exists: {wallpaper.path}")

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            dir=self.cache_dir, prefix=f".{wallpaper.sha256}.", suffix=".tmp"
        )
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            with Image.open(wallpaper.path) as image:
                image = ImageOps.exif_transpose(image)
                if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
                    rgba = image.convert("RGBA")
                    background = Image.new("RGBA", rgba.size, (13, 16, 27, 255))
                    image = Image.alpha_composite(background, rgba)
                else:
                    image = image.convert("RGB")
                thumbnail = ImageOps.fit(
                    image,
                    THUMBNAIL_SIZE,
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                ).convert("RGB")
                thumbnail.save(
                    temporary,
                    format="JPEG",
                    quality=THUMBNAIL_QUALITY,
                    optimize=True,
                    progressive=True,
                )
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink(missing_ok=True)
        return destination
