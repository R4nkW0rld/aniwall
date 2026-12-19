"""Application-wide constants.

The values here are intentionally boring and stable.  Packaging scripts,
manifests, and registration files all depend on them.
"""

from __future__ import annotations

APP_NAME = "Universal Wallpaper Installer"
APP_SLUG = "universal-wallpaper-installer"
APP_ID = "universal-wallpaper-installer"
VERSION = "1.0.0"

MANIFEST_SCHEMA_VERSION = 1
COLLECTION_DIR_NAME = "Universal Wallpaper Installer"
COLLECTION_DIR_SLUG = "universal-wallpaper-installer"

# Pillow validates every candidate.  Extensions are an allowlist only: a file
# with one of these suffixes still has to decode successfully to be included.
SUPPORTED_EXTENSIONS = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".tif",
        ".tiff",
        ".gif",
    }
)

# Common image containers that Pillow cannot install reliably without optional
# plugins.  They are reported as skipped rather than silently ignored.
UNSUPPORTED_IMAGE_EXTENSIONS = frozenset(
    {
        ".svg",
        ".svgz",
        ".ico",
        ".heic",
        ".heif",
        ".avif",
        ".jxl",
        ".psd",
        ".raw",
        ".cr2",
        ".nef",
        ".dng",
    }
)

# dHash is robust for this use case and needs no extra dependency.  Distances
# at or below this value are reported as visually similar, not as duplicates.
PERCEPTUAL_DUPLICATE_DISTANCE = 8
THUMBNAIL_SIZE = (320, 180)
THUMBNAIL_QUALITY = 84

DEFAULT_PROGRESS_INTERVAL = 1

# Directories that are never part of a wallpaper collection when scanning a
# project tree.  A user can still scan a folder with these names by pointing
# the app directly at it; the scanner only excludes these below the source
# root, not the root itself.
DEFAULT_EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
        "tests",
        "packaging",
    }
)
