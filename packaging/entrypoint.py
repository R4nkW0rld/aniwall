#!/usr/bin/env python3
"""PyInstaller entry point for the bundled desktop application."""

from __future__ import annotations

import sys

from universal_wallpaper_installer.cli import main

if __name__ == "__main__":
    sys.exit(main())
