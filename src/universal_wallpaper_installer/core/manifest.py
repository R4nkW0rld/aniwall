"""Atomic JSON manifest persistence and validation."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from ..config import MANIFEST_SCHEMA_VERSION, VERSION
from ..errors import ManifestError
from .models import Manifest, utc_now
from .paths import atomic_write_text, validate_relative_path

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_ARTIFACT_KINDS = frozenset({"file", "dir", "symlink", "junction"})
_REQUIRED_KEYS = (
    "schema_version",
    "install_id",
    "platform",
    "backend",
    "install_root",
    "source_root",
    "created_at",
    "updated_at",
    "wallpapers",
    "artifacts",
)


def empty_manifest(
    *,
    platform: str,
    backend: str,
    install_root: Path,
    source_root: Path,
    install_id: str | None = None,
) -> Manifest:
    now = utc_now()
    return Manifest(
        schema_version=MANIFEST_SCHEMA_VERSION,
        app_version=VERSION,
        install_id=install_id or uuid.uuid4().hex,
        platform=platform,
        backend=backend,
        install_root=Path(install_root),
        source_root=Path(source_root),
        created_at=now,
        updated_at=now,
        wallpapers=[],
        artifacts=[],
    )


def _validate_sha(value: str, label: str) -> None:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise ManifestError(f"{label} must be a 64-character lowercase SHA-256")


def validate_manifest(manifest: Manifest) -> None:
    """Validate schema, ownership paths, hashes, and uniqueness."""

    if manifest.schema_version != MANIFEST_SCHEMA_VERSION:
        raise ManifestError(
            f"Unsupported manifest schema version {manifest.schema_version}; "
            f"expected {MANIFEST_SCHEMA_VERSION}"
        )
    if not isinstance(manifest.install_id, str) or not manifest.install_id.strip():
        raise ManifestError("Manifest install_id is empty")
    if not manifest.platform or not manifest.backend:
        raise ManifestError("Manifest platform and backend are required")
    if not manifest.install_root.is_absolute():
        raise ManifestError("Manifest install_root must be an absolute path")
    if not manifest.source_root.is_absolute():
        raise ManifestError("Manifest source_root must be an absolute path")
    if not isinstance(manifest.created_at, str) or not isinstance(manifest.updated_at, str):
        raise ManifestError("Manifest timestamps are invalid")

    def checked_relative(value: str, label: str) -> str:
        try:
            return validate_relative_path(value)
        except ValueError as exc:
            raise ManifestError(f"Unsafe {label} in manifest: {exc}") from exc

    seen_paths: set[str] = set()
    for item in manifest.wallpapers:
        if not item.installed_relpath or not item.source_relpath:
            raise ManifestError("Installed wallpaper is missing a relative path")
        installed_relpath = checked_relative(item.installed_relpath, "installed path")
        checked_relative(item.source_relpath, "source path")
        if installed_relpath in seen_paths:
            raise ManifestError(f"Duplicate installed path in manifest: {installed_relpath}")
        seen_paths.add(installed_relpath)
        _validate_sha(item.sha256, f"SHA-256 for {installed_relpath}")
        if item.size < 0 or item.width <= 0 or item.height <= 0:
            raise ManifestError(f"Invalid image metadata for {installed_relpath}")

    seen_artifacts: set[str] = set()
    for artifact in manifest.artifacts:
        if not artifact.path.is_absolute():
            raise ManifestError(f"Artifact path must be absolute: {artifact.path}")
        if artifact.kind not in _ARTIFACT_KINDS:
            raise ManifestError(f"Unknown artifact kind: {artifact.kind}")
        key = str(artifact.path)
        if key in seen_artifacts:
            raise ManifestError(f"Duplicate artifact path in manifest: {key}")
        seen_artifacts.add(key)
        if artifact.sha256 is not None:
            _validate_sha(artifact.sha256, f"Artifact SHA-256 for {artifact.path}")


class ManifestStore:
    """Load and atomically save the manifest at a fixed path."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> Manifest | None:
        if not self.path.exists():
            return None
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ManifestError(f"Could not read manifest {self.path}: {exc}") from exc
        try:
            data: Any = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ManifestError(f"Manifest is not valid JSON: {self.path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ManifestError("Manifest root must be a JSON object")
        missing = [key for key in _REQUIRED_KEYS if key not in data]
        if missing:
            raise ManifestError(f"Manifest is missing required keys: {', '.join(missing)}")
        try:
            manifest = Manifest.from_dict(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ManifestError(f"Manifest has invalid fields: {exc}") from exc
        validate_manifest(manifest)
        return manifest

    def save(self, manifest: Manifest) -> None:
        validate_manifest(manifest)
        try:
            text = json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False) + "\n"
            atomic_write_text(self.path, text, mode=0o644)
        except OSError as exc:
            raise ManifestError(f"Could not write manifest {self.path}: {exc}") from exc

    def delete(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as exc:
            raise ManifestError(f"Could not remove manifest {self.path}: {exc}") from exc
