"""Linux desktop detection and wallpaper registration."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from ..config import APP_NAME, COLLECTION_DIR_SLUG, VERSION
from ..core.manifest import validate_manifest
from ..core.models import Artifact, Manifest
from ..core.paths import atomic_write_text, sha256_bytes
from ..errors import RegistrationError
from .base import PlatformBackend, PlatformPaths

_DESKTOP_ORDER = ("gnome", "cinnamon", "mate", "kde", "xfce")
_DESKTOP_ALIASES = {
    "gnome": "gnome",
    "ubuntu": "gnome",
    "unity": "gnome",
    "cinnamon": "cinnamon",
    "x-cinnamon": "cinnamon",
    "mate": "mate",
    "kde": "kde",
    "plasma": "kde",
    "kde-plasma": "kde",
    "xfce": "xfce",
    "xfce4": "xfce",
}
_DESKTOP_LABELS = {
    "gnome": "GNOME",
    "cinnamon": "Cinnamon",
    "mate": "MATE",
    "kde": "KDE Plasma",
    "xfce": "XFCE",
}

_XML_FILENAME = f"{COLLECTION_DIR_SLUG}.xml"
_KDE_PACKAGE_PREFIX = "UniversalWallpaperInstaller-"


def detect_linux_desktops(env: dict[str, str] | os._Environ[str] | None = None) -> tuple[str, ...]:
    """Detect supported desktop environments from XDG/session variables."""

    source = os.environ if env is None else env
    raw = " ".join(
        str(source.get(key, ""))
        for key in (
            "XDG_CURRENT_DESKTOP",
            "XDG_SESSION_DESKTOP",
            "DESKTOP_SESSION",
            "GDMSESSION",
        )
    ).lower()
    tokens = [token for token in re.split(r"[^a-z0-9]+", raw) if token]
    found: set[str] = set()
    for token in tokens:
        canonical = _DESKTOP_ALIASES.get(token)
        if canonical:
            found.add(canonical)
    return tuple(desktop for desktop in _DESKTOP_ORDER if desktop in found)


def _normalize_desktops(desktops: tuple[str, ...] | list[str] | set[str]) -> tuple[str, ...]:
    normalized: set[str] = set()
    for desktop in desktops:
        key = str(desktop).strip().lower()
        if key in ("auto", ""):
            continue
        canonical = _DESKTOP_ALIASES.get(key, key if key in _DESKTOP_ORDER else None)
        if canonical:
            normalized.add(canonical)
    return tuple(desktop for desktop in _DESKTOP_ORDER if desktop in normalized)


def _xml_entries(manifest: Manifest, include_artist: bool, doctype: str) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!DOCTYPE wallpapers SYSTEM "{doctype}">',
        "<wallpapers>",
    ]
    for wallpaper in sorted(manifest.wallpapers, key=lambda item: item.installed_relpath.casefold()):
        name = wallpaper.display_name or Path(wallpaper.installed_relpath).stem or wallpaper.installed_relpath
        target = manifest.install_root / Path(*wallpaper.installed_relpath.split("/"))
        lines.extend(
            [
                '  <wallpaper deleted="false">',
                f"    <name>{xml_escape(name)}</name>",
                f"    <filename>{xml_escape(str(target))}</filename>",
                "    <options>zoom</options>",
                "    <shade_type>solid</shade_type>",
                "    <pcolor>#000000</pcolor>",
                "    <scolor>#000000</scolor>",
            ]
        )
        if include_artist:
            lines.append(f"    <artist>{xml_escape(APP_NAME)}</artist>")
        lines.append("  </wallpaper>")
    lines.append("</wallpapers>")
    return "\n".join(lines) + "\n"


def _kde_metadata(package_name: str, display_name: str) -> dict:
    return {
        "KPackageStructure": "Plasma/Wallpaper",
        "KPlugin": {
            "Authors": [
                {
                    "Email": "",
                    "Name": APP_NAME,
                }
            ],
            "Description": "Installed by Universal Wallpaper Installer",
            "Id": package_name,
            "License": "Unknown",
            "Name": display_name,
        },
        "X-KDE-CrossFade": False,
        "X-Plasma-API-Minimum-Version": "5.0",
    }


def _kde_desktop_file(package_name: str, display_name: str) -> str:
    return "\n".join(
        [
            "[Desktop Entry]",
            f"Name={display_name}",
            "Type=Service",
            "X-KDE-ServiceTypes=Plasma/Wallpaper",
            f"X-KDE-PluginInfo-Name={package_name}",
            f"X-KDE-PluginInfo-Author={APP_NAME}",
            "X-KDE-PluginInfo-Email=",
            f"X-KDE-PluginInfo-Version={VERSION}",
            "X-KDE-PluginInfo-License=Unknown",
            "",
        ]
    )


class LinuxBackend(PlatformBackend):
    """Install wallpapers under ``/usr/share`` and register with common DEs."""

    platform_name = "linux"
    display_name = "Linux"
    supported_desktops = _DESKTOP_ORDER
    limitations = (
        "Desktop picker registration is implemented for GNOME, KDE Plasma, XFCE, Cinnamon, and MATE.",
        "Some desktop sessions cache their background list; logging out and back in may be required.",
        "Other desktop environments receive the generic shared copy under /usr/share/backgrounds but no picker registration.",
        "KDE packages use the Plasma image wallpaper package layout; Plasma 5 and 6 compatibility depends on the installed Plasma version.",
    )

    def __init__(
        self,
        *,
        prefix: Path | str | None = None,
        desktops: tuple[str, ...] | list[str] | set[str] | None = None,
        env: dict[str, str] | None = None,
        manifest_path: Path | str | None = None,
        install_root: Path | str | None = None,
    ) -> None:
        if prefix is not None:
            base = Path(prefix).expanduser()
            share = base / "usr" / "share"
            var = base / "var" / "lib"
        else:
            share = Path("/usr/share")
            var = Path("/var/lib")
        root = (
            Path(install_root).expanduser()
            if install_root is not None
            else share / "backgrounds" / COLLECTION_DIR_SLUG
        )
        manifest = (
            Path(manifest_path).expanduser()
            if manifest_path is not None
            else var / COLLECTION_DIR_SLUG / "manifest.json"
        )
        resolved_desktops = (
            _normalize_desktops(desktops)
            if desktops is not None
            else detect_linux_desktops(env)
        )
        super().__init__(
            PlatformPaths(install_root=root, manifest_path=manifest, data_dir=manifest.parent),
            desktops=resolved_desktops,
        )
        self.share_dir = share
        self.var_dir = var
        self.prefix_root = Path(prefix).expanduser() if prefix is not None else None
        self.gnome_dir = share / "gnome-background-properties"
        self.cinnamon_dir = share / "cinnamon-background-properties"
        self.mate_dir = share / "mate-background-properties"
        self.xfce_dir = share / "xfce4" / "backdrops"
        self.kde_dir = share / "wallpapers"

    @property
    def backend_id(self) -> str:  # type: ignore[override]
        if self.desktops:
            return "linux-" + "-".join(self.desktops)
        return "linux-generic"

    @property
    def display_name(self) -> str:  # type: ignore[override]
        if self.desktops:
            labels = ", ".join(_DESKTOP_LABELS[desktop] for desktop in self.desktops)
            return f"Linux · {labels}"
        return "Linux · generic"

    @property
    def supports_registration(self) -> bool:
        return bool(set(self.desktops) & set(self.supported_desktops))

    def registration_roots(self) -> tuple[Path, ...]:
        # Keep all supported registration roots so uninstall can clean up an
        # artifact even if the active desktop session changed since install.
        return (
            self.gnome_dir,
            self.cinnamon_dir,
            self.mate_dir,
            self.xfce_dir,
            self.kde_dir,
        )

    def _register_xml(
        self,
        directory: Path,
        doctype: str,
        manifest: Manifest,
        *,
        include_artist: bool,
        description: str,
    ) -> Artifact:
        path = directory / _XML_FILENAME
        self.ensure_owned_or_absent(path, manifest, kind="file", description=description)
        text = _xml_entries(manifest, include_artist=include_artist, doctype=doctype)
        data = text.encode("utf-8")
        directory.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, text, mode=0o644)
        return Artifact(
            path=path,
            kind="file",
            sha256=sha256_bytes(data),
            description=description,
        )

    def _register_kde(self, manifest: Manifest) -> list[Artifact]:
        artifacts: list[Artifact] = []
        if not manifest.wallpapers:
            return artifacts
        self.kde_dir.mkdir(parents=True, exist_ok=True)
        for wallpaper in sorted(manifest.wallpapers, key=lambda item: item.installed_relpath.casefold()):
            package_name = f"{_KDE_PACKAGE_PREFIX}{wallpaper.sha256[:12]}"
            package_dir = self.kde_dir / package_name
            self.ensure_owned_or_absent(
                package_dir, manifest, kind="dir", description="KDE wallpaper package"
            )
            display_name = (
                wallpaper.display_name
                or Path(wallpaper.installed_relpath).stem
                or wallpaper.installed_relpath
            )
            target = self.install_root / Path(*wallpaper.installed_relpath.split("/"))
            if not target.is_file():
                raise RegistrationError(f"Installed wallpaper is missing: {target}")
            suffix = Path(wallpaper.installed_relpath).suffix.lower()
            resolution_name = f"{wallpaper.width}x{wallpaper.height}{suffix}"

            temporary = Path(
                tempfile.mkdtemp(prefix=f".{package_name}.", dir=str(self.kde_dir))
            )
            try:
                images_dir = temporary / "contents" / "images"
                images_dir.mkdir(parents=True, exist_ok=True)
                metadata = _kde_metadata(package_name, display_name)
                (temporary / "metadata.json").write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                (temporary / "metadata.desktop").write_text(
                    _kde_desktop_file(package_name, display_name),
                    encoding="utf-8",
                )
                os.symlink(str(target), images_dir / resolution_name)
                os.symlink(
                    str(target),
                    temporary / "contents" / f"screenshot{suffix}",
                )
                if package_dir.exists() or package_dir.is_symlink():
                    if package_dir.is_symlink() or not package_dir.is_dir():
                        raise RegistrationError(
                            f"Owned KDE package path is not a directory: {package_dir}"
                        )
                    shutil.rmtree(package_dir)
                os.replace(temporary, package_dir)
            except OSError as exc:
                raise RegistrationError(
                    f"Could not create KDE wallpaper package {package_name}: {exc}"
                ) from exc
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary, ignore_errors=True)

            artifacts.append(
                Artifact(
                    path=package_dir,
                    kind="dir",
                    description=f"KDE Plasma wallpaper package for {display_name}",
                )
            )
        return artifacts

    def _register_xfce(self, manifest: Manifest) -> list[Artifact]:
        artifacts: list[Artifact] = []
        if not manifest.wallpapers:
            return artifacts
        self.xfce_dir.mkdir(parents=True, exist_ok=True)
        basenames = Counter(
            Path(item.installed_relpath).name for item in manifest.wallpapers
        )
        for wallpaper in sorted(manifest.wallpapers, key=lambda item: item.installed_relpath.casefold()):
            basename = Path(wallpaper.installed_relpath).name
            if basenames[basename] > 1:
                basename = f"{wallpaper.sha256[:8]}-{basename}"
            link = self.xfce_dir / basename
            self.ensure_owned_or_absent(link, manifest, kind="symlink", description="XFCE backdrop link")
            target = (self.install_root / Path(*wallpaper.installed_relpath.split("/"))).resolve(
                strict=False
            )
            if not target.is_file():
                raise RegistrationError(f"Installed wallpaper is missing: {target}")
            try:
                if link.is_symlink():
                    if link.resolve(strict=False) == target:
                        artifacts.append(
                            Artifact(
                                path=link,
                                kind="symlink",
                                description=f"XFCE backdrop link for {basename}",
                            )
                        )
                        continue
                    link.unlink()
                elif link.exists():
                    link.unlink()
                os.symlink(str(target), link)
            except OSError as exc:
                raise RegistrationError(f"Could not create XFCE backdrop link {link}: {exc}") from exc
            artifacts.append(
                Artifact(
                    path=link,
                    kind="symlink",
                    description=f"XFCE backdrop link for {basename}",
                )
            )
        return artifacts

    def register(self, manifest: Manifest) -> list[Artifact]:
        validate_manifest(manifest)
        artifacts: list[Artifact] = []
        if not manifest.wallpapers:
            return artifacts
        if "gnome" in self.desktops:
            artifacts.append(
                self._register_xml(
                    self.gnome_dir,
                    "gnome-wp-list.dtd",
                    manifest,
                    include_artist=False,
                    description="GNOME background properties",
                )
            )
        if "cinnamon" in self.desktops:
            artifacts.append(
                self._register_xml(
                    self.cinnamon_dir,
                    "cinnamon-wp-list.dtd",
                    manifest,
                    include_artist=True,
                    description="Cinnamon background properties",
                )
            )
        if "mate" in self.desktops:
            artifacts.append(
                self._register_xml(
                    self.mate_dir,
                    "mate-wp-list.dtd",
                    manifest,
                    include_artist=True,
                    description="MATE background properties",
                )
            )
        if "kde" in self.desktops:
            artifacts.extend(self._register_kde(manifest))
        if "xfce" in self.desktops:
            artifacts.extend(self._register_xfce(manifest))
        return artifacts

    def open_settings_command(self) -> list[str] | None:
        if "gnome" in self.desktops:
            return ["gnome-control-center", "background"]
        if "cinnamon" in self.desktops:
            return ["cinnamon-settings", "backgrounds"]
        if "mate" in self.desktops:
            return ["mate-control-center"]
        if "kde" in self.desktops:
            return ["systemsettings", "kcm_wallpaper"]
        if "xfce" in self.desktops:
            return ["xfce4-settings-manager"]
        return None
