#!/usr/bin/env bash
# Build a Linux AppImage from the PyInstaller one-folder bundle.
# Requires appimagetool on PATH (https://github.com/AppImage/appimagetool).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if ! command -v appimagetool >/dev/null 2>&1; then
  echo "error: appimagetool is not installed. Install it or use package-deb.sh / package-rpm.sh." >&2
  exit 1
fi

VERSION="$(python3 -c "import sys; sys.path.insert(0,'src'); from universal_wallpaper_installer.config import VERSION; print(VERSION)")"
ARCH="$(uname -m)"

python3 -m PyInstaller --noconfirm --clean \
  --distpath dist/linux --workpath build/pyinstaller-appimage \
  packaging/universal-wallpaper-installer.spec

APPDIR="$ROOT/build/AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" \
  "$APPDIR/usr/share/icons/hicolor/512x512/apps"

cp -a dist/linux/universal-wallpaper-installer "$APPDIR/usr/lib/universal-wallpaper-installer"
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/universal-wallpaper-installer/universal-wallpaper-installer" "$@"
APPRUN
chmod 0755 "$APPDIR/AppRun"

install -m 0644 packaging/linux/universal-wallpaper-installer.desktop \
  "$APPDIR/universal-wallpaper-installer.desktop"
install -m 0644 packaging/linux/universal-wallpaper-installer.desktop \
  "$APPDIR/usr/share/applications/universal-wallpaper-installer.desktop"
install -m 0644 packaging/common/icon.png \
  "$APPDIR/universal-wallpaper-installer.png"
install -m 0644 packaging/common/icon.png \
  "$APPDIR/usr/share/icons/hicolor/512x512/apps/universal-wallpaper-installer.png"

mkdir -p dist
OUT="$ROOT/dist/Universal_Wallpaper_Installer-${VERSION}-${ARCH}.AppImage"
ARCH="$ARCH" appimagetool "$APPDIR" "$OUT"
echo "Built $OUT"
