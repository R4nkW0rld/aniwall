#!/usr/bin/env python3
"""Print a stable digest of the read-only wallpaper collection.

Usage: python3 scripts/source_digest.py [SOURCE_DIR]
The digest covers sorted (filename, raw SHA-256) pairs for supported still
image extensions directly inside SOURCE_DIR. It is used to prove that the
installer and uninstaller never modify the original collection.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    files = sorted(
        (
            path
            for path in root.iterdir()
            if path.is_file() and path.suffix.lower() in EXTENSIONS
        ),
        key=lambda path: path.name,
    )
    overall = hashlib.sha256()
    total_size = 0
    for path in files:
        data = path.read_bytes()
        total_size += len(data)
        overall.update(path.name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    payload = {
        "directory": str(root),
        "count": len(files),
        "total_size": total_size,
        "digest": overall.hexdigest(),
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
