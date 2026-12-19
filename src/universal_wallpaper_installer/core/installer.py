"""Manifest-driven installation, verification, and safe uninstall."""

from __future__ import annotations

import hashlib
import os
import tempfile
import uuid
from pathlib import Path
from typing import Callable

from ..config import PERCEPTUAL_DUPLICATE_DISTANCE, VERSION
from ..errors import ManifestError, RegistrationError, ScanError
from ..platforms.base import PlatformBackend
from .manifest import ManifestStore, validate_manifest
from .models import (
    ActionRecord,
    Artifact,
    InstallOptions,
    InstallResult,
    InstalledWallpaper,
    Manifest,
    ProgressEvent,
    UninstallResult,
    VerificationResult,
    utc_now,
)
from .paths import is_within, safe_join, sha256_file, validate_relative_path
from .scanner import scan_collection

ProgressCallback = Callable[[ProgressEvent], None]


def _emit(progress: ProgressCallback | None, event: ProgressEvent) -> None:
    if progress is not None:
        progress(event)


def _same_path(left: Path, right: Path) -> bool:
    return left.resolve(strict=False) == right.resolve(strict=False)


def _copy_atomic(source: Path, destination: Path, expected_sha256: str) -> None:
    """Copy ``source`` to a temporary sibling, verify its hash, then replace."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".uwi"
    )
    temporary = Path(temporary_name)
    digest = hashlib.sha256()
    try:
        with source.open("rb") as reader, os.fdopen(descriptor, "wb") as writer:
            for chunk in iter(lambda: reader.read(1024 * 1024), b""):
                digest.update(chunk)
                writer.write(chunk)
            writer.flush()
            os.fsync(writer.fileno())
        if digest.hexdigest() != expected_sha256:
            raise OSError(f"Source file changed while copying: {source}")
        os.chmod(temporary, 0o644)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _load_existing(store: ManifestStore, backend: PlatformBackend) -> Manifest | None:
    manifest = store.load()
    if manifest is None:
        return manifest
    if not _same_path(manifest.install_root, backend.install_root):
        raise ManifestError(
            "Existing manifest belongs to a different installation root: "
            f"{manifest.install_root} != {backend.install_root}"
        )
    if manifest.platform != backend.platform_name:
        raise ManifestError(
            "Existing manifest belongs to a different platform: "
            f"{manifest.platform} != {backend.platform_name}"
        )
    return manifest


def _rollback_copies(
    created: list[Path],
    backups: dict[Path, Path],
    created_dirs: list[Path],
) -> None:
    for path in created:
        path.unlink(missing_ok=True)
    created.clear()
    for path, backup in backups.items():
        try:
            if backup.exists() and not path.exists():
                os.replace(backup, path)
        except OSError:
            pass
    backups.clear()
    for directory in sorted(created_dirs, key=lambda item: len(item.parts), reverse=True):
        try:
            os.rmdir(directory)
        except OSError:
            pass
    created_dirs.clear()


def _snapshot_artifacts(manifest: Manifest) -> dict[Path, bytes]:
    snapshot: dict[Path, bytes] = {}
    for artifact in manifest.artifacts:
        if artifact.kind == "file" and artifact.path.is_file():
            try:
                snapshot[artifact.path] = artifact.path.read_bytes()
            except OSError:
                pass
    return snapshot


def _restore_artifacts(snapshot: dict[Path, bytes]) -> None:
    for path, data in snapshot.items():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.restore")
            temporary.write_bytes(data)
            os.replace(temporary, path)
        except OSError:
            pass


def _remove_new_artifacts(artifacts: list[Artifact], previous: dict[Path, bytes]) -> None:
    import shutil

    for artifact in artifacts:
        if artifact.path in previous:
            continue
        try:
            if artifact.kind == "file":
                artifact.path.unlink(missing_ok=True)
            elif artifact.kind in ("symlink", "junction"):
                if artifact.path.is_symlink():
                    artifact.path.unlink()
            elif artifact.kind == "dir" and artifact.path.is_dir():
                shutil.rmtree(artifact.path)
        except OSError:
            pass


def _plan_selection(
    scan_result,
    selected_relpaths: tuple[str, ...] | None,
    result: InstallResult,
) -> list:
    if selected_relpaths is None:
        return list(scan_result.wallpapers)

    available = {item.relative_path: item for item in scan_result.wallpapers}
    selected = []
    seen: set[str] = set()
    for raw in selected_relpaths:
        try:
            relpath = validate_relative_path(raw)
        except ValueError as exc:
            result.failed.append(
                ActionRecord(relative_path=str(raw), reason=str(exc), code="invalid_selection")
            )
            continue
        if relpath in seen:
            continue
        seen.add(relpath)
        wallpaper = available.get(relpath)
        if wallpaper is None:
            result.failed.append(
                ActionRecord(
                    relative_path=relpath,
                    reason="Selected image is not in the scanned collection",
                    code="not_found",
                )
            )
            continue
        selected.append(wallpaper)
    return selected


def install_wallpapers(
    options: InstallOptions,
    backend: PlatformBackend,
    *,
    progress: ProgressCallback | None = None,
) -> InstallResult:
    """Copy selected wallpapers into the backend's app-owned root and register.

    Source files are always opened read-only.  Unowned destination files are
    never overwritten.  All file writes are atomic and newly written files are
    rolled back when the manifest cannot be persisted.
    """

    source_root = Path(options.source_root).expanduser()
    if not source_root.exists():
        raise ScanError(f"Source folder does not exist: {source_root}")
    source_root = source_root.resolve()
    install_root = backend.install_root
    store = ManifestStore(options.manifest_path or backend.manifest_path)
    result = InstallResult(
        success=True,
        message="",
        install_root=install_root,
        manifest_path=store.path,
        dry_run=options.dry_run,
        backend=backend.backend_id,
    )

    scan_result = options.scan_result or scan_collection(
        source_root, perceptual=False, progress=progress
    )
    selected = _plan_selection(scan_result, options.selected_relpaths, result)
    if result.failed:
        result.success = False

    existing = _load_existing(store, backend)
    if existing is None:
        manifest = Manifest(
            schema_version=1,
            app_version=VERSION,
            install_id=uuid.uuid4().hex,
            platform=backend.platform_name,
            backend=backend.backend_id,
            install_root=install_root,
            source_root=source_root,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
    else:
        manifest = existing
    original_snapshot = manifest.to_dict()

    created_paths: list[Path] = []
    backups: dict[Path, Path] = {}
    created_dirs: list[Path] = []
    total = len(selected)
    aborted = False

    for index, wallpaper in enumerate(selected, start=1):
        relpath = wallpaper.relative_path
        try:
            destination = safe_join(install_root, relpath)
        except ValueError as exc:
            result.failed.append(ActionRecord(relpath, str(exc), "unsafe_path"))
            result.success = False
            continue

        owned = manifest.wallpaper_for(relpath)
        duplicate = manifest.has_hash(wallpaper.sha256)
        if duplicate is not None and duplicate.installed_relpath != relpath:
            result.skipped.append(
                ActionRecord(
                    relpath,
                    f"Identical content already installed as {duplicate.installed_relpath}",
                    "duplicate",
                )
            )
            _emit(progress, ProgressEvent("copy", index, total, f"Skipping duplicate {relpath}", relpath))
            continue

        near = sorted(
            item.installed_relpath
            for item in manifest.wallpapers
            if item.installed_relpath != relpath
            and item.dhash is not None
            and wallpaper.dhash is not None
            and item.sha256 != wallpaper.sha256
            and (item.dhash ^ wallpaper.dhash).bit_count() <= PERCEPTUAL_DUPLICATE_DISTANCE
        )
        if near:
            _emit(
                progress,
                ProgressEvent(
                    "copy",
                    index,
                    total,
                    f"Near-duplicate warning for {relpath}: similar to {', '.join(near[:3])}",
                    relpath,
                    level="warning",
                ),
            )

        if destination.is_symlink():
            result.skipped.append(
                ActionRecord(relpath, "Destination is a symlink; refusing to follow it", "conflict")
            )
            result.success = False
            continue

        if destination.exists():
            if owned is None:
                result.skipped.append(
                    ActionRecord(
                        relpath,
                        "Destination exists and is not owned by this app; left untouched",
                        "conflict",
                    )
                )
                result.success = False
                _emit(
                    progress,
                    ProgressEvent("copy", index, total, f"Conflict: {relpath} is unowned", relpath, "error"),
                )
                continue
            if not destination.is_file():
                result.skipped.append(
                    ActionRecord(relpath, "Owned destination is not a regular file", "conflict")
                )
                result.success = False
                continue
            try:
                current_sha = sha256_file(destination)
            except OSError as exc:
                result.failed.append(ActionRecord(relpath, f"Could not read destination: {exc}", "read_error"))
                result.success = False
                continue
            if current_sha == wallpaper.sha256:
                updated_entry = InstalledWallpaper(
                    source_relpath=relpath,
                    installed_relpath=relpath,
                    sha256=wallpaper.sha256,
                    size=wallpaper.size,
                    width=wallpaper.width,
                    height=wallpaper.height,
                    format=wallpaper.format,
                    installed_at=owned.installed_at,
                    display_name=wallpaper.display_name,
                    mode=wallpaper.mode,
                    dhash=wallpaper.dhash,
                )
                manifest.wallpapers[manifest.wallpapers.index(owned)] = updated_entry
                result.skipped.append(
                    ActionRecord(relpath, "Already installed with identical content", "already_installed")
                )
                _emit(progress, ProgressEvent("copy", index, total, f"Already installed: {relpath}", relpath))
                continue

        entry = InstalledWallpaper(
            source_relpath=relpath,
            installed_relpath=relpath,
            sha256=wallpaper.sha256,
            size=wallpaper.size,
            width=wallpaper.width,
            height=wallpaper.height,
            format=wallpaper.format,
            installed_at=utc_now(),
            display_name=wallpaper.display_name,
            mode=wallpaper.mode,
            dhash=wallpaper.dhash,
        )

        if options.dry_run:
            result.installed.append(entry)
            if owned is None:
                manifest.wallpapers.append(entry)
            else:
                manifest.wallpapers[manifest.wallpapers.index(owned)] = entry
            _emit(progress, ProgressEvent("copy", index, total, f"Would install {relpath}", relpath))
            continue

        try:
            if not destination.parent.exists():
                missing: list[Path] = []
                cursor = destination.parent
                while not cursor.exists() and (
                    cursor == install_root or is_within(cursor, install_root)
                ):
                    missing.append(cursor)
                    cursor = cursor.parent
                destination.parent.mkdir(parents=True, exist_ok=True)
                created_dirs.extend(missing)
            if destination.exists():
                backup = destination.with_name(f".{destination.name}.uwi-backup")
                os.replace(destination, backup)
                backups[destination] = backup
            _copy_atomic(wallpaper.path, destination, wallpaper.sha256)
            created_paths.append(destination)
        except PermissionError as exc:
            result.failed.append(ActionRecord(relpath, f"Permission denied: {exc}", "permission"))
            result.success = False
            result.needs_elevation = True
            result.message = "Administrator privileges are required to install system wallpapers."
            _rollback_copies(created_paths, backups, created_dirs)
            manifest = Manifest.from_dict(original_snapshot)
            aborted = True
            break
        except OSError as exc:
            result.failed.append(ActionRecord(relpath, f"Copy failed: {exc}", "copy_error"))
            result.success = False
            backup = backups.pop(destination, None)
            if backup is not None and backup.exists() and not destination.exists():
                try:
                    os.replace(backup, destination)
                except OSError:
                    pass
            continue

        result.installed.append(entry)
        if owned is None:
            manifest.wallpapers.append(entry)
        else:
            manifest.wallpapers[manifest.wallpapers.index(owned)] = entry
        _emit(progress, ProgressEvent("copy", index, total, f"Installed {relpath}", relpath))

    manifest.updated_at = utc_now()

    if not aborted and not options.dry_run:
        try:
            validate_manifest(manifest)
        except ManifestError as exc:
            result.success = False
            result.failed.append(ActionRecord("", str(exc), "manifest_error"))
            _rollback_copies(created_paths, backups, created_dirs)
            aborted = True

    if not aborted and not options.dry_run:
        artifact_snapshot = _snapshot_artifacts(manifest)
        new_artifacts: list[Artifact] = []
        if options.register and manifest.wallpapers and backend.supports_registration:
            _emit(
                progress,
                ProgressEvent("register", 0, 1, "Registering wallpapers with the desktop environment"),
            )
            try:
                new_artifacts = backend.register(manifest)
            except PermissionError as exc:
                result.success = False
                result.needs_elevation = True
                result.message = f"Administrator privileges are required for registration: {exc}"
                result.failed.append(ActionRecord("", str(exc), "permission"))
                _restore_artifacts(artifact_snapshot)
                _rollback_copies(created_paths, backups, created_dirs)
                manifest = Manifest.from_dict(original_snapshot)
                aborted = True
            except (RegistrationError, OSError, ValueError) as exc:
                result.success = False
                result.message = f"Registration failed: {exc}"
                result.failed.append(ActionRecord("", str(exc), "registration_error"))
                _restore_artifacts(artifact_snapshot)
                _rollback_copies(created_paths, backups, created_dirs)
                manifest = Manifest.from_dict(original_snapshot)
                aborted = True
            else:
                roots = backend.registration_roots()
                retained = [
                    item
                    for item in manifest.artifacts
                    if not any(is_within(item.path, root) for root in roots)
                ]
                manifest.artifacts = retained + list(new_artifacts)
                manifest.updated_at = utc_now()
                result.artifacts = list(manifest.artifacts)
                result.registered_desktops = [
                    desktop for desktop in backend.desktops if desktop in backend.supported_desktops
                ]

    if not aborted and not options.dry_run:
        try:
            validate_manifest(manifest)
            store.save(manifest)
        except PermissionError as exc:
            result.success = False
            result.needs_elevation = True
            result.message = f"Administrator privileges are required to save the manifest: {exc}"
            result.failed.append(ActionRecord("", str(exc), "permission"))
            _remove_new_artifacts(new_artifacts, artifact_snapshot)
            _restore_artifacts(artifact_snapshot)
            _rollback_copies(created_paths, backups, created_dirs)
            aborted = True
        except ManifestError as exc:
            result.success = False
            result.message = f"Could not save manifest: {exc}"
            result.failed.append(ActionRecord("", str(exc), "manifest_error"))
            _remove_new_artifacts(new_artifacts, artifact_snapshot)
            _restore_artifacts(artifact_snapshot)
            _rollback_copies(created_paths, backups, created_dirs)
            aborted = True
        else:
            result.artifacts = list(manifest.artifacts)
            for backup in backups.values():
                backup.unlink(missing_ok=True)
            backups.clear()
            created_paths.clear()
            created_dirs.clear()
    else:
        for backup in backups.values():
            backup.unlink(missing_ok=True)
        backups.clear()

    if result.dry_run and result.success:
        message = f"Dry run: would install {len(result.installed)} wallpaper(s)"
    elif result.success:
        message = (
            f"Installed {len(result.installed)} wallpaper(s) to {install_root}"
            if result.installed
            else "No new wallpapers to install"
        )
    elif not result.message:
        message = "Installation finished with errors"
    else:
        message = result.message
    result.message = message
    _emit(
        progress,
        ProgressEvent(
            "complete",
            total,
            total,
            result.message,
            level="info" if result.success else "error",
            data={"success": result.success},
        ),
    )
    return result


def _cleanup_empty_dirs(start: Path, root: Path) -> None:
    if start != root and not is_within(start, root):
        return
    cursor = start
    while cursor == root or is_within(cursor, root):
        try:
            cursor.rmdir()
        except OSError:
            break
        if cursor == root:
            break
        cursor = cursor.parent


def _prune_prefix_dirs(starts: list[Path], boundary: Path | None) -> None:
    """Remove empty directories up to an injected test prefix, never in production."""

    if boundary is None:
        return
    resolved_boundary = boundary.resolve(strict=False)
    for start in starts:
        candidate = start
        while True:
            resolved = candidate.resolve(strict=False)
            if resolved != resolved_boundary and not is_within(resolved, resolved_boundary):
                break
            try:
                candidate.rmdir()
            except FileNotFoundError:
                pass
            except OSError:
                break
            if resolved == resolved_boundary:
                break
            candidate = candidate.parent


def uninstall_wallpapers(
    backend: PlatformBackend,
    *,
    force: bool = False,
    dry_run: bool = False,
    progress: ProgressCallback | None = None,
) -> UninstallResult:
    """Remove only files and registration artifacts recorded in the manifest."""

    store = ManifestStore(backend.manifest_path)
    result = UninstallResult(
        success=True,
        message="",
        manifest_path=store.path,
        dry_run=dry_run,
    )
    manifest = store.load()
    if manifest is None:
        result.message = "Nothing is installed for this application."
        _emit(progress, ProgressEvent("complete", 0, 0, result.message))
        return result
    if not _same_path(manifest.install_root, backend.install_root):
        raise ManifestError(
            "Manifest install root does not match this backend: "
            f"{manifest.install_root} != {backend.install_root}"
        )
    if manifest.platform != backend.platform_name:
        raise ManifestError("Manifest platform does not match this platform")

    _emit(progress, ProgressEvent("unregister", 0, 1, "Removing registration artifacts"))
    outcome = None
    try:
        outcome = backend.unregister(manifest, force=force, dry_run=dry_run)
    except PermissionError as exc:
        result.success = False
        result.needs_elevation = True
        result.message = f"Administrator privileges are required: {exc}"
        result.failed.append(ActionRecord("", str(exc), "permission"))
    except OSError as exc:
        result.success = False
        result.message = f"Could not remove registrations: {exc}"
        result.failed.append(ActionRecord("", str(exc), "remove_error"))
    if outcome is None:
        _emit(progress, ProgressEvent("complete", 0, 0, result.message, level="error"))
        return result

    dropped_artifacts: set[Path] = set()
    blocking_artifact = False
    if outcome is not None:
        result.removed_artifacts = list(outcome.removed)
        result.skipped.extend(outcome.skipped)
        result.failed.extend(outcome.failed)
        if outcome.failed:
            result.success = False
            blocking_artifact = True
        for item in outcome.skipped:
            if item.code not in ("missing",):
                result.success = False
                blocking_artifact = True
        removed_set = set(outcome.removed)
        skipped_blocking = {
            item.relative_path
            for item in outcome.skipped
            if item.code not in ("missing",)
        }
        failed_set = {item.relative_path for item in outcome.failed}
        for artifact in manifest.artifacts:
            key = str(artifact.path)
            if key in removed_set or any(
                item.relative_path == key and item.code == "missing" for item in outcome.skipped
            ):
                dropped_artifacts.add(artifact.path)
            elif key in skipped_blocking or key in failed_set:
                blocking_artifact = True

    if blocking_artifact:
        # Do not delete wallpapers while registration cleanup is incomplete:
        # that could leave desktop entries pointing at missing images.
        if not result.message:
            result.message = (
                "Uninstall stopped before removing wallpapers because registration "
                "artifacts could not be cleaned up safely."
            )
        _emit(
            progress,
            ProgressEvent("complete", 0, len(manifest.wallpapers), result.message, level="error"),
        )
        return result

    remaining_wallpapers: list[InstalledWallpaper] = []
    total = len(manifest.wallpapers)
    for index, wallpaper in enumerate(manifest.wallpapers, start=1):
        relpath = wallpaper.installed_relpath
        try:
            destination = safe_join(manifest.install_root, relpath)
        except ValueError as exc:
            result.failed.append(ActionRecord(relpath, str(exc), "unsafe_path"))
            result.success = False
            remaining_wallpapers.append(wallpaper)
            continue
        if destination.is_symlink():
            result.skipped.append(
                ActionRecord(relpath, "Installed path is a symlink; refusing to remove", "unsafe_path")
            )
            result.success = False
            remaining_wallpapers.append(wallpaper)
            continue
        if not destination.exists():
            result.skipped.append(ActionRecord(relpath, "Installed file is already absent", "missing"))
            _emit(progress, ProgressEvent("remove", index, total, f"Already absent: {relpath}", relpath))
            continue
        if not destination.is_file():
            result.skipped.append(ActionRecord(relpath, "Installed path is not a regular file", "not_file"))
            result.success = False
            remaining_wallpapers.append(wallpaper)
            continue
        try:
            current_sha = sha256_file(destination)
        except OSError as exc:
            result.failed.append(ActionRecord(relpath, f"Could not read file: {exc}", "read_error"))
            result.success = False
            remaining_wallpapers.append(wallpaper)
            continue
        if current_sha != wallpaper.sha256 and not force:
            result.skipped.append(
                ActionRecord(
                    relpath,
                    "Installed file was modified since installation; use force to remove",
                    "modified",
                )
            )
            result.success = False
            remaining_wallpapers.append(wallpaper)
            _emit(
                progress,
                ProgressEvent("remove", index, total, f"Modified, keeping: {relpath}", relpath, "warning"),
            )
            continue
        if not dry_run:
            try:
                destination.unlink()
            except PermissionError as exc:
                result.failed.append(ActionRecord(relpath, f"Permission denied: {exc}", "permission"))
                result.needs_elevation = True
                result.success = False
                remaining_wallpapers.append(wallpaper)
                continue
            except OSError as exc:
                result.failed.append(ActionRecord(relpath, f"Could not remove: {exc}", "remove_error"))
                result.success = False
                remaining_wallpapers.append(wallpaper)
                continue
            _cleanup_empty_dirs(destination.parent, manifest.install_root)
        result.removed_files.append(relpath)
        _emit(progress, ProgressEvent("remove", index, total, f"Removed {relpath}", relpath))

    if not dry_run:
        has_leftovers = bool(remaining_wallpapers) or bool(blocking_artifact)
        if has_leftovers:
            manifest.wallpapers = remaining_wallpapers
            manifest.artifacts = [
                item for item in manifest.artifacts if item.path not in dropped_artifacts
            ]
            manifest.updated_at = utc_now()
            try:
                validate_manifest(manifest)
                store.save(manifest)
            except PermissionError as exc:
                result.success = False
                result.needs_elevation = True
                result.failed.append(ActionRecord("", str(exc), "permission"))
            except ManifestError as exc:
                result.success = False
                result.failed.append(ActionRecord("", str(exc), "manifest_error"))
        else:
            try:
                store.delete()
            except PermissionError as exc:
                result.success = False
                result.needs_elevation = True
                result.failed.append(ActionRecord("", str(exc), "permission"))
            except ManifestError as exc:
                result.success = False
                result.failed.append(ActionRecord("", str(exc), "manifest_error"))
            if result.success:
                _cleanup_empty_dirs(manifest.install_root, manifest.install_root)
                try:
                    manifest.install_root.parent.rmdir()
                except OSError:
                    pass
                prune_starts: list[Path] = [store.path.parent]
                for artifact in manifest.artifacts:
                    prune_starts.append(artifact.path.parent)
                prune_starts.append(manifest.install_root.parent)
                _prune_prefix_dirs(
                    prune_starts, getattr(backend, "prefix_root", None)
                )

    if result.success:
        result.message = (
            f"Dry run: would remove {len(result.removed_files)} file(s)"
            if dry_run
            else f"Removed {len(result.removed_files)} installed wallpaper(s)"
        )
    elif not result.message:
        result.message = "Uninstall completed with issues; review the results."
    _emit(
        progress,
        ProgressEvent(
            "complete",
            total,
            total,
            result.message,
            level="info" if result.success else "error",
        ),
    )
    return result


def verify_installation(backend: PlatformBackend) -> VerificationResult:
    """Verify manifest-recorded files and registration artifacts exist intact."""

    store = ManifestStore(backend.manifest_path)
    manifest = store.load()
    result = VerificationResult(ok=True, manifest_path=store.path)
    if manifest is None:
        result.ok = False
        result.messages.append("No installation manifest was found.")
        return result
    if not _same_path(manifest.install_root, backend.install_root):
        raise ManifestError("Manifest install root does not match this backend")

    for wallpaper in manifest.wallpapers:
        result.checked_files += 1
        try:
            destination = safe_join(manifest.install_root, wallpaper.installed_relpath)
        except ValueError:
            result.missing.append(wallpaper.installed_relpath)
            continue
        if not destination.is_file() or destination.is_symlink():
            result.missing.append(wallpaper.installed_relpath)
            continue
        try:
            actual = sha256_file(destination)
        except OSError:
            result.missing.append(wallpaper.installed_relpath)
            continue
        if actual != wallpaper.sha256:
            result.modified.append(wallpaper.installed_relpath)

    for artifact in manifest.artifacts:
        if artifact.kind == "file":
            if not artifact.path.is_file():
                result.missing.append(str(artifact.path))
                continue
            if artifact.sha256:
                try:
                    if sha256_file(artifact.path) != artifact.sha256:
                        result.modified.append(str(artifact.path))
                except OSError:
                    result.missing.append(str(artifact.path))
        elif artifact.kind == "symlink":
            if not artifact.path.is_symlink():
                result.missing.append(str(artifact.path))
                continue
            try:
                target = artifact.path.resolve(strict=False)
            except OSError:
                result.missing.append(str(artifact.path))
                continue
            if not is_within(target, manifest.install_root):
                result.modified.append(str(artifact.path))
        elif artifact.kind in ("dir", "junction"):
            if artifact.kind == "junction":
                if not artifact.path.exists() and not artifact.path.is_symlink():
                    result.missing.append(str(artifact.path))
            elif not artifact.path.is_dir() or artifact.path.is_symlink():
                result.missing.append(str(artifact.path))

    result.ok = not result.missing and not result.modified
    result.messages.append(
        "Installation is consistent."
        if result.ok
        else f"Missing: {len(result.missing)}; modified: {len(result.modified)}"
    )
    return result
