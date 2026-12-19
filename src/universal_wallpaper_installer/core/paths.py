"""Path containment and atomic-write helpers."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath

_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")


def _relative_parts(relative: str | Path) -> tuple[str, ...]:
    if isinstance(relative, Path):
        relative = relative.as_posix()
    if not isinstance(relative, str):
        raise ValueError("Relative path must be a string")
    if not relative or "\x00" in relative:
        raise ValueError("Relative path is empty or contains a NUL byte")
    if "\\" in relative:
        # Manifest paths are always POSIX-style.  Rejecting backslashes avoids
        # cross-platform ambiguity and Windows path traversal tricks.
        raise ValueError("Relative path must use forward slashes")
    if relative.startswith("/") or _DRIVE_PREFIX.match(relative):
        raise ValueError("Absolute paths are not allowed")
    posix = PurePosixPath(relative)
    windows = PureWindowsPath(relative)
    if posix.is_absolute() or windows.is_absolute() or windows.drive or windows.anchor:
        raise ValueError("Absolute paths are not allowed")
    parts = tuple(part for part in posix.parts if part not in ("", "."))
    if not parts or any(part == ".." for part in parts):
        raise ValueError("Path traversal is not allowed")
    return parts


def validate_relative_path(relative: str | Path) -> str:
    """Validate and return a normalized POSIX relative path."""

    return "/".join(_relative_parts(relative))


def is_within(path: Path | str, root: Path | str) -> bool:
    """Return True when ``path`` resolves strictly below ``root``."""

    try:
        candidate = Path(path).resolve(strict=False)
        container = Path(root).resolve(strict=False)
        return candidate != container and candidate.is_relative_to(container)
    except (OSError, RuntimeError, ValueError):
        return False


def safe_join(root: Path | str, relative: str | Path) -> Path:
    """Join an untrusted relative path under ``root`` or raise ValueError.

    The check is performed after resolving existing symlinks, so a link inside
    the root cannot redirect a write outside it.
    """

    container = Path(root)
    parts = _relative_parts(relative)
    candidate = container.joinpath(*parts)
    try:
        container_resolved = container.resolve(strict=False)
        candidate_resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Could not resolve destination path: {exc}") from exc
    if (
        candidate_resolved == container_resolved
        or not candidate_resolved.is_relative_to(container_resolved)
    ):
        raise ValueError("Destination escapes the installation root")
    return candidate


def atomic_write_bytes(path: Path | str, data: bytes, mode: int = 0o644) -> None:
    """Atomically replace ``path`` with ``data`` using a sibling temp file."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target)
        try:
            directory_fd = os.open(target.parent, os.O_RDONLY)
        except OSError:
            directory_fd = None
        if directory_fd is not None:
            try:
                os.fsync(directory_fd)
            except OSError:
                pass
            finally:
                os.close(directory_fd)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)


def atomic_write_text(path: Path | str, text: str, mode: int = 0o644) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), mode=mode)


def sha256_file(path: Path | str) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
