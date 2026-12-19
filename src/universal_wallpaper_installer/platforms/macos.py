"""macOS shared wallpaper folder backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..config import COLLECTION_DIR_NAME
from ..core.models import Artifact, Manifest
from ..core.manifest import validate_manifest
from .base import PlatformBackend, PlatformPaths


class MacOSBackend(PlatformBackend):
    """Install into ``/Library/Desktop Pictures`` without touching protected paths."""

    platform_name = "macos"
    backend_id = "macos"
    display_name = "macOS"
    supported_desktops = ()
    limitations = (
        "Modern macOS has no public API for third-party apps to add images to the built-in wallpaper picker.",
        "Images are installed under /Library/Desktop Pictures/Universal Wallpaper Installer; add that folder in System Settings > Wallpaper via Add Photo > Choose Folder.",
        "The installer never writes to /System/Library/Desktop Pictures or other SIP-protected locations.",
        "macOS support is unit-tested with injected paths and must be verified on a real modern macOS host.",
    )

    def __init__(
        self,
        *,
        prefix: Path | str | None = None,
        manifest_path: Path | str | None = None,
        install_root: Path | str | None = None,
    ) -> None:
        base = Path(prefix).expanduser() if prefix is not None else Path("/")
        root = (
            Path(install_root).expanduser()
            if install_root is not None
            else base / "Library" / "Desktop Pictures" / COLLECTION_DIR_NAME
        )
        manifest = (
            Path(manifest_path).expanduser()
            if manifest_path is not None
            else base
            / "Library"
            / "Application Support"
            / "UniversalWallpaperInstaller"
            / "manifest.json"
        )
        super().__init__(
            PlatformPaths(install_root=root, manifest_path=manifest, data_dir=manifest.parent),
            desktops=(),
        )
        self.prefix_root = base if prefix is not None else None

    newline = "\n"

    @property
    def supports_registration(self) -> bool:
        # No picker-registration mechanism exists; a folder install is the
        # documented and safe behavior.
        return False

    def registration_roots(self) -> tuple[Path, ...]:
        return ()

    def register(self, manifest: Manifest) -> list[Artifact]:
        validate_manifest(manifest)
        return []

    def open_settings_command(self) -> list[str] | None:
        if sys.platform == "darwin":
            return [
                "open",
                "x-apple.systempreferences:com.apple.Wallpaper-Settings.extension",
            ]
        return None
