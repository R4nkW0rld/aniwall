#!/usr/bin/env bash
# Build the macOS .app bundle, zip archive, and DMG. Run on macOS.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "error: macOS packaging must run on macOS (DMG/bundle tooling)." >&2
  exit 1
fi

VERSION="$(python3 -c "import sys; sys.path.insert(0,'src'); from universal_wallpaper_installer.config import VERSION; print(VERSION)")"
ICON_SRC="packaging/common/icon.png"
ICNS="packaging/macos/universal-wallpaper-installer.icns"

if command -v iconutil >/dev/null 2>&1 && command -v sips >/dev/null 2>&1; then
  ICONSET="build/universal-wallpaper-installer.iconset"
  rm -rf "$ICONSET"
  mkdir -p "$ICONSET"
  for SIZE in 16 32 128 256 512; do
    sips -z "$SIZE" "$SIZE" "$ICON_SRC" --out "$ICONSET/icon_${SIZE}x${SIZE}.png" >/dev/null
    DOUBLE=$((SIZE * 2))
    sips -z "$DOUBLE" "$DOUBLE" "$ICON_SRC" --out "$ICONSET/icon_${SIZE}x${SIZE}@2x.png" >/dev/null
  done
  mkdir -p packaging/macos
  iconutil -c icns "$ICONSET" -o "$ICNS"
fi

python3 -m PyInstaller --noconfirm --clean \
  --distpath dist/macos --workpath build/pyinstaller-macos \
  packaging/universal-wallpaper-installer.spec

APP="dist/macos/Universal Wallpaper Installer.app"
if [[ ! -d "$APP" ]]; then
  echo "error: expected app bundle was not created: $APP" >&2
  exit 1
fi

if [[ -n "${CODESIGN_IDENTITY:-}" ]]; then
  codesign --force --deep --options runtime --sign "$CODESIGN_IDENTITY" "$APP"
elif command -v codesign >/dev/null 2>&1; then
  # Ad-hoc signature for local testing only; distribution requires Developer ID + notarization.
  codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
fi

mkdir -p dist
ZIP="dist/Universal-Wallpaper-Installer-${VERSION}-macOS.zip"
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"
echo "Built $ZIP"

DMG="dist/Universal-Wallpaper-Installer-${VERSION}-macOS.dmg"
rm -f "$DMG"
hdiutil create -volname "Universal Wallpaper Installer" -srcfolder "$APP" -ov -format UDZO "$DMG"
echo "Built $DMG"
