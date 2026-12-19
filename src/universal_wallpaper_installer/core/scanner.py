"""Read-only wallpaper discovery, validation, hashing, and duplicate detection."""

from __future__ import annotations

import hashlib
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Callable, Iterable

from PIL import Image, ImageOps, UnidentifiedImageError

from ..config import (
    DEFAULT_EXCLUDED_DIRS,
    PERCEPTUAL_DUPLICATE_DISTANCE,
    SUPPORTED_EXTENSIONS,
    UNSUPPORTED_IMAGE_EXTENSIONS,
)
from ..errors import ScanError
from .models import ProgressEvent, ScanIssue, ScanResult, Wallpaper

ProgressCallback = Callable[[ProgressEvent], None]


def _emit(progress: ProgressCallback | None, event: ProgressEvent) -> None:
    if progress is not None:
        progress(event)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_dhash(image: Image.Image) -> int:
    """Compute a 64-bit difference hash from a decoded Pillow image."""

    try:
        image = ImageOps.exif_transpose(image)
    except Exception:
        # Broken EXIF orientation should not prevent hashing.
        pass
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (24, 24, 32, 255))
        image = Image.alpha_composite(background, rgba)
    gray = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(gray.tobytes())
    value = 0
    for row in range(8):
        offset = row * 9
        for column in range(8):
            value = (value << 1) | (
                1 if pixels[offset + column] > pixels[offset + column + 1] else 0
            )
    return value


def _collect_candidates(
    root: Path,
    excluded_dirs: frozenset[str],
) -> tuple[list[Path], list[ScanIssue], list[ScanIssue]]:
    candidates: list[Path] = []
    skipped: list[ScanIssue] = []
    warnings: list[ScanIssue] = []

    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        keep_dirs: list[str] = []
        for dirname in sorted(dirnames, key=str.lower):
            child = current_path / dirname
            relative = child.relative_to(root).as_posix()
            if dirname in excluded_dirs:
                continue
            if child.is_symlink():
                warnings.append(
                    ScanIssue(
                        path=child,
                        relative_path=relative,
                        message="Symbolic-link directory skipped",
                        level="warning",
                    )
                )
                continue
            keep_dirs.append(dirname)
        dirnames[:] = keep_dirs

        for filename in sorted(filenames, key=str.lower):
            candidate = current_path / filename
            relative = candidate.relative_to(root).as_posix()
            suffix = candidate.suffix.lower()
            if candidate.is_symlink():
                warnings.append(
                    ScanIssue(
                        path=candidate,
                        relative_path=relative,
                        message="Symbolic link skipped",
                        level="warning",
                    )
                )
                continue
            if suffix in SUPPORTED_EXTENSIONS:
                candidates.append(candidate)
            elif suffix in UNSUPPORTED_IMAGE_EXTENSIONS:
                skipped.append(
                    ScanIssue(
                        path=candidate,
                        relative_path=relative,
                        message=f"Unsupported image format: {suffix}",
                        level="skipped",
                    )
                )
            # Non-image files are intentionally ignored.
    return candidates, skipped, warnings


def _inspect_candidate(candidate: Path, root: Path, perceptual: bool) -> Wallpaper:
    relative = candidate.relative_to(root).as_posix()
    with Image.open(candidate) as image:
        width, height = image.size
        image_format = (image.format or candidate.suffix.lstrip(".")).upper()
        if image_format == "MPO":
            image_format = "JPEG"
        mode = image.mode
        frames = int(getattr(image, "n_frames", 1) or 1)
        has_alpha = mode in ("RGBA", "LA", "PA") or "transparency" in image.info
        if frames > 1:
            raise ValueError("animated images are not supported as static wallpapers")
        image.verify()

    with Image.open(candidate) as image:
        image.load()
        dhash = compute_dhash(image) if perceptual else None

    size = candidate.stat().st_size
    return Wallpaper(
        path=candidate,
        relative_path=relative,
        name=candidate.name,
        display_name=candidate.stem or candidate.name,
        width=width,
        height=height,
        format=image_format,
        mode=mode,
        size=size,
        sha256=_sha256_file(candidate),
        dhash=dhash,
        has_alpha=has_alpha,
    )


def _assign_display_names(wallpapers: list[Wallpaper]) -> list[Wallpaper]:
    used: set[str] = set()
    result: list[Wallpaper] = []
    for item in wallpapers:
        base = item.display_name.strip() or item.name
        candidate = base
        suffix = 2
        while candidate.casefold() in used:
            candidate = f"{base} ({suffix})"
            suffix += 1
        used.add(candidate.casefold())
        if candidate == item.display_name:
            result.append(item)
        else:
            from dataclasses import replace

            result.append(replace(item, display_name=candidate))
    return result


def _mark_duplicates(wallpapers: list[Wallpaper]) -> list[Wallpaper]:
    sha_groups: dict[str, list[Wallpaper]] = defaultdict(list)
    for item in wallpapers:
        sha_groups[item.sha256].append(item)

    duplicate_of: dict[str, str] = {}
    for group in sha_groups.values():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda item: item.relative_path.casefold())
        canonical = ordered[0].relative_path
        for item in ordered[1:]:
            duplicate_of[item.relative_path] = canonical

    near: dict[str, set[str]] = defaultdict(set)
    hashed = [item for item in wallpapers if item.dhash is not None]
    for index, left in enumerate(hashed):
        for right in hashed[index + 1 :]:
            if left.sha256 == right.sha256:
                continue
            distance = (left.dhash ^ right.dhash).bit_count()  # type: ignore[operator]
            if distance <= PERCEPTUAL_DUPLICATE_DISTANCE:
                near[left.relative_path].add(right.relative_path)
                near[right.relative_path].add(left.relative_path)

    from dataclasses import replace

    marked: list[Wallpaper] = []
    for item in wallpapers:
        marked.append(
            replace(
                item,
                duplicate_of=duplicate_of.get(item.relative_path),
                near_duplicates=tuple(sorted(near.get(item.relative_path, ()))),
            )
        )
    return marked


def scan_collection(
    source_root: Path | str,
    *,
    perceptual: bool = True,
    exclude: Iterable[str] = (),
    progress: ProgressCallback | None = None,
) -> ScanResult:
    """Scan a wallpaper collection without modifying it.

    The source directory is read-only from the application's perspective.
    Unreadable or corrupt candidates are reported in ``issues`` and skipped.
    Exact duplicates and perceptual near-duplicates are flagged but remain
    independently selectable.
    """

    started = time.monotonic()
    root = Path(source_root).expanduser()
    if not root.exists():
        raise ScanError(f"Source folder does not exist: {root}")
    if not root.is_dir():
        raise ScanError(f"Source path is not a folder: {root}")
    root = root.resolve()

    excluded_dirs = frozenset(DEFAULT_EXCLUDED_DIRS) | frozenset(exclude)
    candidates, skipped, warnings = _collect_candidates(root, excluded_dirs)
    total = len(candidates)
    _emit(
        progress,
        ProgressEvent(
            phase="scan",
            current=0,
            total=total,
            message=f"Found {total} image candidate(s); validating",
        ),
    )

    wallpapers: list[Wallpaper] = []
    issues: list[ScanIssue] = list(warnings)
    for index, candidate in enumerate(candidates, start=1):
        relative = candidate.relative_to(root).as_posix()
        try:
            wallpaper = _inspect_candidate(candidate, root, perceptual)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
            issues.append(
                ScanIssue(
                    path=candidate,
                    relative_path=relative,
                    message=f"Could not read image: {exc}",
                    level="error",
                )
            )
        except Exception as exc:  # Pillow can raise plugin-specific exceptions.
            issues.append(
                ScanIssue(
                    path=candidate,
                    relative_path=relative,
                    message=f"Unsupported or corrupt image: {exc}",
                    level="error",
                )
            )
        else:
            wallpapers.append(wallpaper)
        _emit(
            progress,
            ProgressEvent(
                phase="scan",
                current=index,
                total=total,
                message=f"Validated {relative}",
                item=relative,
            ),
        )

    wallpapers.sort(key=lambda item: item.relative_path.casefold())
    if perceptual:
        _emit(
            progress,
            ProgressEvent(
                phase="duplicates",
                current=0,
                total=total,
                message="Checking for duplicates",
            ),
        )
    wallpapers = _assign_display_names(wallpapers)
    wallpapers = _mark_duplicates(wallpapers)

    elapsed = time.monotonic() - started
    result = ScanResult(
        source_root=root,
        wallpapers=wallpapers,
        issues=issues,
        skipped=skipped,
        elapsed_seconds=elapsed,
    )
    _emit(
        progress,
        ProgressEvent(
            phase="complete",
            current=result.total,
            total=result.total,
            message=f"Found {result.total} valid wallpaper(s)",
            data={
                "total": result.total,
                "issues": len(issues),
                "skipped": len(skipped),
                "duplicates": result.duplicate_count,
            },
        ),
    )
    return result
