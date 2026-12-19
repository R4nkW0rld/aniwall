"""Shared backend interface and artifact cleanup rules."""

from __future__ import annotations

import os
import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from ..core.models import (
    ActionRecord,
    Artifact,
    CleanupOutcome,
    Manifest,
    PlatformInfo,
)
from ..core.paths import is_within, sha256_file
from ..errors import RegistrationError


@dataclass(frozen=True)
class PlatformPaths:
    install_root: Path
    manifest_path: Path
    data_dir: Path


def _skip(path: Path, reason: str, code: str) -> ActionRecord:
    return ActionRecord(relative_path=str(path), reason=reason, code=code)


def _entry_within(path: Path, root: Path) -> bool:
    """Check that a symlink/junction entry itself lives inside ``root``.

    ``is_within`` resolves the final component, which is wrong for a symlink
    whose target intentionally lives in the app-owned install root instead of
    the registration directory.  The parent directory is resolved to prevent
    traversal through a symlinked directory.
    """

    try:
        if not path.name or path.name in (".", ".."):
            return False
        parent = path.parent.resolve(strict=False)
        container = Path(root).resolve(strict=False)
        return parent == container or parent.is_relative_to(container)
    except (OSError, RuntimeError, ValueError):
        return False


def _cleanup_one(
    artifact: Artifact,
    roots: tuple[Path, ...],
    install_root: Path,
    *,
    force: bool,
    dry_run: bool,
) -> tuple[str | None, ActionRecord | None, ActionRecord | None]:
    """Return (removed_path, skipped, failed) for one manifest artifact."""

    path = artifact.path
    if artifact.kind in ("symlink", "junction"):
        inside_allowed = any(_entry_within(path, root) for root in roots)
    else:
        inside_allowed = any(is_within(path, root) for root in roots)
    if not inside_allowed:
        return (
            None,
            _skip(path, "Registration artifact is outside the backend's allowed directories", "unsafe_path"),
            None,
        )

    if artifact.kind == "file":
        if not path.exists():
            return None, _skip(path, "Registration file is already absent", "missing"), None
        if not path.is_file():
            return None, _skip(path, "Recorded file artifact is not a regular file", "not_file"), None
        if artifact.sha256:
            try:
                actual = sha256_file(path)
            except OSError as exc:
                return None, None, _skip(path, f"Could not read registration file: {exc}", "read_error")
            if actual != artifact.sha256 and not force:
                return (
                    None,
                    _skip(path, "Registration file was modified since installation; use force to remove", "modified"),
                    None,
                )
        if dry_run:
            return str(path), None, None
        try:
            path.unlink()
        except OSError as exc:
            return None, None, _skip(path, f"Could not remove registration file: {exc}", "remove_error")
        return str(path), None, None

    if artifact.kind == "symlink":
        if not path.is_symlink():
            if path.exists():
                return None, _skip(path, "Recorded symlink is now a different file", "not_symlink"), None
            return None, _skip(path, "Registration symlink is already absent", "missing"), None
        try:
            link_target = Path(os.readlink(path))
        except OSError as exc:
            return None, None, _skip(path, f"Could not read symlink: {exc}", "read_error")
        if not link_target.is_absolute():
            link_target = path.parent / link_target
        resolved = link_target.resolve(strict=False)
        if not is_within(resolved, install_root):
            return (
                None,
                _skip(path, "Symlink points outside the app-owned wallpaper directory", "unsafe_symlink"),
                None,
            )
        if dry_run:
            return str(path), None, None
        try:
            path.unlink()
        except OSError as exc:
            return None, None, _skip(path, f"Could not remove symlink: {exc}", "remove_error")
        return str(path), None, None

    if artifact.kind == "junction":
        if not path.exists() and not path.is_symlink():
            return None, _skip(path, "Junction is already absent", "missing"), None
        if dry_run:
            return str(path), None, None
        try:
            if os.name == "nt":
                os.rmdir(path)
            elif path.is_symlink():
                path.unlink()
            else:
                os.rmdir(path)
        except OSError as exc:
            return None, None, _skip(path, f"Could not remove junction: {exc}", "remove_error")
        return str(path), None, None

    if artifact.kind == "dir":
        if path.is_symlink():
            return None, _skip(path, "Recorded directory artifact is a symlink", "unsafe_path"), None
        if not path.exists():
            return None, _skip(path, "Registration directory is already absent", "missing"), None
        if not path.is_dir():
            return None, _skip(path, "Recorded directory artifact is not a directory", "not_dir"), None
        if dry_run:
            return str(path), None, None
        try:
            shutil.rmtree(path)
        except OSError as exc:
            return None, None, _skip(path, f"Could not remove registration directory: {exc}", "remove_error")
        return str(path), None, None

    return None, _skip(path, f"Unknown artifact kind: {artifact.kind}", "unknown_kind"), None


def cleanup_artifacts(
    artifacts: list[Artifact],
    allowed_roots: tuple[Path, ...],
    install_root: Path,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> CleanupOutcome:
    """Safely remove registration artifacts recorded in the manifest."""

    outcome = CleanupOutcome()
    for artifact in artifacts:
        removed, skipped, failed = _cleanup_one(
            artifact,
            allowed_roots,
            install_root,
            force=force,
            dry_run=dry_run,
        )
        if removed:
            outcome.removed.append(removed)
        if skipped:
            outcome.skipped.append(skipped)
        if failed:
            outcome.failed.append(failed)
    return outcome


class PlatformBackend(ABC):
    """Interface implemented by each operating-system backend.

    Backends own all platform path conventions and registration file formats.
    The installer core only copies files, calls ``register``, and records the
    returned artifacts in the manifest.
    """

    platform_name: str = "unknown"
    backend_id: str = "unknown"
    display_name: str = "Unknown platform"
    limitations: tuple[str, ...] = ()
    supported_desktops: tuple[str, ...] = ()

    def __init__(self, paths: PlatformPaths, desktops: tuple[str, ...] = ()) -> None:
        self.paths = paths
        self.desktops = tuple(desktops)

    @property
    def install_root(self) -> Path:
        return self.paths.install_root

    @property
    def manifest_path(self) -> Path:
        return self.paths.manifest_path

    @property
    def data_dir(self) -> Path:
        return self.paths.data_dir

    @property
    def supports_registration(self) -> bool:
        return any(desktop in self.supported_desktops for desktop in self.desktops)

    def registration_roots(self) -> tuple[Path, ...]:
        """Directories under which this backend may own registration artifacts."""

        return ()

    @abstractmethod
    def register(self, manifest: Manifest) -> list[Artifact]:
        """Create or refresh registration artifacts for manifest wallpapers."""

    def unregister(
        self,
        manifest: Manifest,
        *,
        force: bool = False,
        dry_run: bool = False,
    ) -> CleanupOutcome:
        """Remove only registration artifacts recorded in the manifest."""

        return cleanup_artifacts(
            manifest.artifacts,
            self.registration_roots(),
            self.install_root,
            force=force,
            dry_run=dry_run,
        )

    def open_settings_command(self) -> list[str] | None:
        """Command that opens the platform wallpaper settings UI, if known."""

        return None

    def info(self, *, is_admin: bool = False) -> PlatformInfo:
        return PlatformInfo(
            name=self.platform_name,
            backend=self.backend_id,
            display_name=self.display_name,
            install_root=self.install_root,
            manifest_path=self.manifest_path,
            supports_registration=self.supports_registration,
            desktops=list(self.desktops),
            limitations=list(self.limitations),
            is_admin=is_admin,
            needs_elevation=not is_admin,
        )

    @staticmethod
    def ensure_owned_or_absent(
        path: Path,
        manifest: Manifest,
        *,
        kind: str = "file",
        description: str = "registration artifact",
    ) -> None:
        """Refuse to overwrite a path not already owned by this manifest."""

        if not path.exists() and not path.is_symlink():
            return
        for artifact in manifest.artifacts:
            if artifact.path == path:
                return
        raise RegistrationError(
            f"Refusing to overwrite existing unowned {description}: {path}"
        )
