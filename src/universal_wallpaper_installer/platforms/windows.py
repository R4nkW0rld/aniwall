"""Windows shared wallpaper folder and app-owned theme registration."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from ..config import APP_NAME, COLLECTION_DIR_NAME, COLLECTION_DIR_SLUG
from ..core.manifest import validate_manifest
from ..core.models import Artifact, Manifest
from ..core.paths import atomic_write_text, sha256_bytes
from ..errors import RegistrationError
from .base import PlatformBackend, PlatformPaths

THEME_FILENAME = "universal-wallpaper-installer.theme"
PUBLIC_FOLDER_NAME = "Universal Wallpaper Collection"


def _windows_path(var: str, default: str) -> Path:
    value = os.environ.get(var) or default
    return Path(value)


class WindowsBackend(PlatformBackend):
    """Install under the shared Windows Web\\Wallpaper folder.

    Windows has no supported API for adding third-party images to the built-in
    desktop background picker.  The backend therefore creates an app-owned
    ``.theme`` file that exposes the collection as a slideshow theme in
    Personalization, and (on a real Windows host) attempts a directory junction
    under the Public Pictures folder for easy browsing.
    """

    platform_name = "windows"
    backend_id = "windows"
    display_name = "Windows"
    supported_desktops = ("windows",)
    limitations = (
        "Windows has no public API for adding third-party images to the built-in background picker; the installer creates an app-owned slideshow .theme and a shared folder instead.",
        "The theme is visible in Settings > Personalization > Themes. A directory junction in Public Pictures is attempted for browsing.",
        "Windows support is unit-tested with injected paths and must be verified on a real Windows 10/11 host.",
    )

    def __init__(
        self,
        *,
        prefix: Path | str | None = None,
        env: dict[str, str] | None = None,
        manifest_path: Path | str | None = None,
        install_root: Path | str | None = None,
    ) -> None:
        if prefix is not None:
            base = Path(prefix).expanduser()
            system_root = base / "Windows"
            program_data = base / "ProgramData"
            public_dir = base / "Users" / "Public"
        else:
            system_root = _windows_path("SystemRoot", r"C:\Windows")
            program_data = _windows_path("ProgramData", r"C:\ProgramData")
            public_dir = _windows_path("PUBLIC", str(Path.home().parent / "Public"))
        root = (
            Path(install_root).expanduser()
            if install_root is not None
            else system_root / "Web" / "Wallpaper" / COLLECTION_DIR_NAME
        )
        manifest = (
            Path(manifest_path).expanduser()
            if manifest_path is not None
            else program_data / "UniversalWallpaperInstaller" / "manifest.json"
        )
        super().__init__(
            PlatformPaths(install_root=root, manifest_path=manifest, data_dir=manifest.parent),
            desktops=("windows",),
        )
        self.system_root = system_root
        self.program_data = program_data
        self.public_dir = public_dir
        self.prefix_root = Path(prefix).expanduser() if prefix is not None else None
        self.themes_dir = system_root / "Resources" / "Themes"
        self.theme_path = self.themes_dir / THEME_FILENAME
        self.junction_path = public_dir / "Pictures" / PUBLIC_FOLDER_NAME

    def registration_roots(self) -> tuple[Path, ...]:
        return (
            self.themes_dir,
            self.public_dir / "Pictures",
        )

    def _theme_text(self, manifest: Manifest) -> str:
        lines = [
            "[Theme]",
            f"DisplayName={APP_NAME} Collection",
            "",
            "[Slideshow]",
            f"ImagesRootPath={manifest.install_root}",
            "Interval=1800000",
            "Shuffle=1",
        ]
        for index, wallpaper in enumerate(manifest.wallpapers):
            target = manifest.install_root / Path(*wallpaper.installed_relpath.split("/"))
            lines.append(f"Item{index}Path={target}")
        return "\r\n".join(lines) + "\r\n"

    def _create_junction(self) -> Artifact | None:
        # Only attempt real Windows junctions on a Windows host.  In test
        # prefixes we never fabricate a Windows-only filesystem object.
        if self.prefix_root is not None:
            return None
        if os.name != "nt":
            return None
        if self.junction_path.exists() or self.junction_path.is_symlink():
            return None
        try:
            self.junction_path.parent.mkdir(parents=True, exist_ok=True)
            completed = subprocess.run(
                [
                    "cmd",
                    "/c",
                    "mklink",
                    "/J",
                    str(self.junction_path),
                    str(self.install_root),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None
        if completed.returncode != 0:
            return None
        return Artifact(
            path=self.junction_path,
            kind="junction",
            description="Public Pictures junction for browsing the collection",
        )

    def register(self, manifest: Manifest) -> list[Artifact]:
        validate_manifest(manifest)
        self.ensure_owned_or_absent(
            self.theme_path, manifest, kind="file", description="theme file"
        )
        text = self._theme_text(manifest)
        self.themes_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self.theme_path, text, mode=0o644)
        artifacts = [
            Artifact(
                path=self.theme_path,
                kind="file",
                sha256=sha256_bytes(text.encode("utf-8")),
                description="Windows slideshow theme",
            )
        ]
        junction = self._create_junction()
        if junction is not None:
            artifacts.append(junction)
        return artifacts

    def open_settings_command(self) -> list[str] | None:
        if os.name == "nt":
            return ["cmd", "/c", "start", "", "ms-settings:personalization-background"]
        return None
