"""Typed data structures shared by the core, platform, CLI, and GUI layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import gcd
from pathlib import Path
from typing import Any


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp with seconds precision."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _path_or_none(value: str | None) -> Path | None:
    return Path(value) if value else None


# ---------------------------------------------------------------------------
# Scanning


@dataclass(frozen=True)
class Wallpaper:
    """A validated image discovered in the source collection.

    ``path`` is always under the source root.  The source is never written to.
    """

    path: Path
    relative_path: str
    name: str
    display_name: str
    width: int
    height: int
    format: str
    mode: str
    size: int
    sha256: str
    dhash: int | None = None
    duplicate_of: str | None = None
    near_duplicates: tuple[str, ...] = ()
    has_alpha: bool = False

    @property
    def extension(self) -> str:
        return Path(self.name).suffix.lower()

    @property
    def resolution(self) -> str:
        return f"{self.width}×{self.height}"

    @property
    def aspect_ratio(self) -> str:
        divisor = gcd(self.width, self.height) or 1
        return f"{self.width // divisor}:{self.height // divisor}"

    @property
    def is_duplicate(self) -> bool:
        return self.duplicate_of is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "relative_path": self.relative_path,
            "name": self.name,
            "display_name": self.display_name,
            "width": self.width,
            "height": self.height,
            "resolution": self.resolution,
            "aspect_ratio": self.aspect_ratio,
            "format": self.format,
            "mode": self.mode,
            "size": self.size,
            "sha256": self.sha256,
            "dhash": self.dhash,
            "duplicate_of": self.duplicate_of,
            "near_duplicates": list(self.near_duplicates),
            "has_alpha": self.has_alpha,
        }


@dataclass
class ScanIssue:
    """A skipped or unreadable candidate inside the source tree."""

    path: Path
    message: str
    level: str = "warning"
    relative_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "relative_path": self.relative_path,
            "message": self.message,
            "level": self.level,
        }


@dataclass
class ScanResult:
    """Result of scanning a collection without modifying it."""

    source_root: Path
    wallpapers: list[Wallpaper]
    issues: list[ScanIssue]
    skipped: list[ScanIssue]
    elapsed_seconds: float

    @property
    def total(self) -> int:
        return len(self.wallpapers)

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.wallpapers)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for item in self.wallpapers if item.is_duplicate)

    @property
    def near_duplicate_count(self) -> int:
        return sum(1 for item in self.wallpapers if item.near_duplicates)

    def format_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.wallpapers:
            counts[item.format] = counts.get(item.format, 0) + 1
        return dict(sorted(counts.items()))

    def resolution_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.wallpapers:
            counts[item.resolution] = counts.get(item.resolution, 0) + 1
        return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_root": str(self.source_root),
            "total": self.total,
            "total_size": self.total_size,
            "formats": self.format_counts(),
            "resolutions": self.resolution_counts(),
            "duplicates": self.duplicate_count,
            "near_duplicates": self.near_duplicate_count,
            "issues": [issue.to_dict() for issue in self.issues],
            "skipped": [issue.to_dict() for issue in self.skipped],
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "wallpapers": [item.to_dict() for item in self.wallpapers],
        }


# ---------------------------------------------------------------------------
# Manifest


@dataclass(frozen=True)
class Artifact:
    """A file, directory, symlink, or junction created for registration."""

    path: Path
    kind: str = "file"
    sha256: str | None = None
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "kind": self.kind,
            "sha256": self.sha256,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Artifact":
        return cls(
            path=Path(data["path"]),
            kind=str(data.get("kind", "file")),
            sha256=data.get("sha256"),
            description=str(data.get("description", "")),
        )


@dataclass
class InstalledWallpaper:
    """One installed copy recorded in the manifest."""

    source_relpath: str
    installed_relpath: str
    sha256: str
    size: int
    width: int
    height: int
    format: str
    installed_at: str
    display_name: str = ""
    mode: str = ""
    dhash: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_relpath": self.source_relpath,
            "installed_relpath": self.installed_relpath,
            "sha256": self.sha256,
            "size": self.size,
            "width": self.width,
            "height": self.height,
            "format": self.format,
            "installed_at": self.installed_at,
            "display_name": self.display_name,
            "mode": self.mode,
            "dhash": self.dhash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InstalledWallpaper":
        return cls(
            source_relpath=str(data["source_relpath"]),
            installed_relpath=str(data["installed_relpath"]),
            sha256=str(data["sha256"]),
            size=int(data["size"]),
            width=int(data["width"]),
            height=int(data["height"]),
            format=str(data["format"]),
            installed_at=str(data["installed_at"]),
            display_name=str(data.get("display_name", "")),
            mode=str(data.get("mode", "")),
            dhash=data.get("dhash"),
        )


@dataclass
class Manifest:
    """The complete ownership record for one installation."""

    schema_version: int
    app_version: str
    install_id: str
    platform: str
    backend: str
    install_root: Path
    source_root: Path
    created_at: str
    updated_at: str
    wallpapers: list[InstalledWallpaper] = field(default_factory=list)
    artifacts: list[Artifact] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "app_version": self.app_version,
            "install_id": self.install_id,
            "platform": self.platform,
            "backend": self.backend,
            "install_root": str(self.install_root),
            "source_root": str(self.source_root),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "wallpapers": [item.to_dict() for item in self.wallpapers],
            "artifacts": [item.to_dict() for item in self.artifacts],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Manifest":
        return cls(
            schema_version=int(data["schema_version"]),
            app_version=str(data.get("app_version", "")),
            install_id=str(data["install_id"]),
            platform=str(data["platform"]),
            backend=str(data["backend"]),
            install_root=Path(data["install_root"]),
            source_root=Path(data["source_root"]),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
            wallpapers=[
                InstalledWallpaper.from_dict(item) for item in data.get("wallpapers", [])
            ],
            artifacts=[Artifact.from_dict(item) for item in data.get("artifacts", [])],
        )

    def wallpaper_for(self, installed_relpath: str) -> InstalledWallpaper | None:
        for item in self.wallpapers:
            if item.installed_relpath == installed_relpath:
                return item
        return None

    def has_hash(self, sha256: str) -> InstalledWallpaper | None:
        for item in self.wallpapers:
            if item.sha256 == sha256:
                return item
        return None


# ---------------------------------------------------------------------------
# Operations


@dataclass
class InstallOptions:
    """Inputs for an install or dry-run."""

    source_root: Path
    selected_relpaths: tuple[str, ...] | None = None
    force: bool = False
    dry_run: bool = False
    register: bool = True
    desktops: tuple[str, ...] | None = None
    prefix: Path | None = None
    manifest_path: Path | None = None
    install_root: Path | None = None
    scan_result: ScanResult | None = None


@dataclass
class ActionRecord:
    """A skipped or failed file/artifact with a machine-readable code."""

    relative_path: str
    reason: str
    code: str = "skipped"

    def to_dict(self) -> dict[str, Any]:
        return {
            "relative_path": self.relative_path,
            "reason": self.reason,
            "code": self.code,
        }


@dataclass
class InstallResult:
    success: bool
    message: str
    install_root: Path
    manifest_path: Path
    installed: list[InstalledWallpaper] = field(default_factory=list)
    skipped: list[ActionRecord] = field(default_factory=list)
    failed: list[ActionRecord] = field(default_factory=list)
    artifacts: list[Artifact] = field(default_factory=list)
    dry_run: bool = False
    needs_elevation: bool = False
    backend: str = ""
    registered_desktops: list[str] = field(default_factory=list)

    @property
    def installed_count(self) -> int:
        return len(self.installed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "message": self.message,
            "install_root": str(self.install_root),
            "manifest_path": str(self.manifest_path),
            "installed_count": self.installed_count,
            "installed": [item.to_dict() for item in self.installed],
            "skipped": [item.to_dict() for item in self.skipped],
            "failed": [item.to_dict() for item in self.failed],
            "artifacts": [item.to_dict() for item in self.artifacts],
            "dry_run": self.dry_run,
            "needs_elevation": self.needs_elevation,
            "backend": self.backend,
            "registered_desktops": list(self.registered_desktops),
        }


@dataclass
class CleanupOutcome:
    """Result of removing registration artifacts recorded in a manifest."""

    removed: list[str] = field(default_factory=list)
    skipped: list[ActionRecord] = field(default_factory=list)
    failed: list[ActionRecord] = field(default_factory=list)


@dataclass
class UninstallResult:
    success: bool
    message: str
    manifest_path: Path
    removed_files: list[str] = field(default_factory=list)
    removed_artifacts: list[str] = field(default_factory=list)
    skipped: list[ActionRecord] = field(default_factory=list)
    failed: list[ActionRecord] = field(default_factory=list)
    dry_run: bool = False
    needs_elevation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "message": self.message,
            "manifest_path": str(self.manifest_path),
            "removed_files": list(self.removed_files),
            "removed_artifacts": list(self.removed_artifacts),
            "skipped": [item.to_dict() for item in self.skipped],
            "failed": [item.to_dict() for item in self.failed],
            "dry_run": self.dry_run,
            "needs_elevation": self.needs_elevation,
        }


@dataclass
class VerificationResult:
    ok: bool
    manifest_path: Path
    checked_files: int = 0
    missing: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "manifest_path": str(self.manifest_path),
            "checked_files": self.checked_files,
            "missing": list(self.missing),
            "modified": list(self.modified),
            "messages": list(self.messages),
        }


@dataclass
class ProgressEvent:
    phase: str
    current: int
    total: int
    message: str
    item: str | None = None
    level: str = "info"
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def percent(self) -> int:
        if self.total <= 0:
            return 0
        return max(0, min(100, round(self.current * 100 / self.total)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "current": self.current,
            "total": self.total,
            "message": self.message,
            "item": self.item,
            "level": self.level,
            "data": self.data,
        }


@dataclass
class PlatformInfo:
    name: str
    backend: str
    display_name: str
    install_root: Path
    manifest_path: Path
    supports_registration: bool
    desktops: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    is_admin: bool = False
    needs_elevation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.name,
            "name": self.name,
            "backend": self.backend,
            "display_name": self.display_name,
            "install_root": str(self.install_root),
            "manifest_path": str(self.manifest_path),
            "supports_registration": self.supports_registration,
            "desktops": list(self.desktops),
            "limitations": list(self.limitations),
            "is_admin": self.is_admin,
            "needs_elevation": self.needs_elevation,
        }
