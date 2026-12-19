#!/usr/bin/env bash
# Install all wallpapers from a folder system-wide on Linux or macOS.
#
# Usage:
#   bash scripts/install-wallpapers.sh [SOURCE_DIR] [installer options...]
#
# SOURCE_DIR defaults to this repository folder. All remaining arguments are
# passed to `universal_wallpaper_installer install` (for example --dry-run,
# --no-register, --json, or --prefix for a test).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$ROOT"
if [ "$#" -gt 0 ] && [[ "$1" != -* ]]; then
  SOURCE="$1"
  shift
fi

if [ ! -d "$SOURCE" ]; then
  echo "error: wallpaper source folder not found: $SOURCE" >&2
  exit 2
fi
SOURCE="$(cd "$SOURCE" && pwd)"

PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "error: Python 3.10+ was not found (set PYTHON=/path/to/python3)." >&2
  exit 2
fi
if ! "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "error: Python 3.10 or newer is required." >&2
  exit 2
fi

# The CLI only needs Pillow. If it is unavailable, create a small helper venv.
if ! "$PYTHON_BIN" -c 'import PIL' >/dev/null 2>&1; then
  VENV_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/universal-wallpaper-installer/cli-venv"
  if [ ! -x "$VENV_DIR/bin/python" ]; then
    echo "Pillow not found; creating a helper environment in $VENV_DIR ..." >&2
    "$PYTHON_BIN" -m venv "$VENV_DIR"
    "$VENV_DIR/bin/python" -m pip install --disable-pip-version-check --quiet "Pillow>=10"
  fi
  PYTHON_BIN="$VENV_DIR/bin/python"
fi

CLI=("$PYTHON_BIN" -m universal_wallpaper_installer install "$SOURCE" --all)
if [ "$#" -gt 0 ]; then
  CLI+=("$@")
fi

# A redirected --prefix is a non-system test and must not require sudo.
PREFIX_FLAG=0
for arg in "$@"; do
  case "$arg" in
    --prefix|--prefix=*) PREFIX_FLAG=1 ;;
  esac
done

if [ "$PREFIX_FLAG" -eq 1 ] || [ "$(id -u)" -eq 0 ]; then
  exec env PYTHONPATH="$ROOT/src" "${CLI[@]}"
fi
if command -v sudo >/dev/null 2>&1; then
  exec sudo env PYTHONPATH="$ROOT/src" "${CLI[@]}"
fi
echo "error: administrator privileges are required. Run as root or install sudo." >&2
exit 2
