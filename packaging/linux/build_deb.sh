#!/usr/bin/env bash
# Build a Linux .deb containing the PyInstaller one-folder bundle.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

VERSION="$(python3 -c "import sys; sys.path.insert(0,'src'); from universal_wallpaper_installer.config import VERSION; print(VERSION)")"
MACHINE="$(uname -m)"
case "$MACHINE" in
  x86_64|amd64) ARCH="amd64" ;;
  aarch64|arm64) ARCH="arm64" ;;
  armv7l) ARCH="armhf" ;;
  *) ARCH="$MACHINE" ;;
esac

python3 -m PyInstaller --noconfirm --clean \
  --distpath dist/linux --workpath build/pyinstaller-linux \
  packaging/universal-wallpaper-installer.spec

STAGE="$ROOT/build/deb/universal-wallpaper-installer_${VERSION}_${ARCH}"
rm -rf "$STAGE"
mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/opt" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/scalable/apps" \
  "$STAGE/usr/share/icons/hicolor/512x512/apps" \
  "$STAGE/usr/share/doc/universal-wallpaper-installer"

cp -a dist/linux/universal-wallpaper-installer "$STAGE/opt/universal-wallpaper-installer"

cat > "$STAGE/usr/bin/universal-wallpaper-installer" <<'LAUNCHER'
#!/bin/sh
exec /opt/universal-wallpaper-installer/universal-wallpaper-installer "$@"
LAUNCHER
chmod 0755 "$STAGE/usr/bin/universal-wallpaper-installer"

install -m 0644 packaging/linux/universal-wallpaper-installer.desktop \
  "$STAGE/usr/share/applications/universal-wallpaper-installer.desktop"
install -m 0644 packaging/common/icon.svg \
  "$STAGE/usr/share/icons/hicolor/scalable/apps/universal-wallpaper-installer.svg"
install -m 0644 packaging/common/icon.png \
  "$STAGE/usr/share/icons/hicolor/512x512/apps/universal-wallpaper-installer.png"
install -m 0644 README.md LICENSE \
  "$STAGE/usr/share/doc/universal-wallpaper-installer/"

SIZE_KB="$(du -sk "$STAGE/opt" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: universal-wallpaper-installer
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${SIZE_KB}
Depends: libc6, libstdc++6, libgl1, libegl1, libxkbcommon0, libxcb-cursor0
Recommends: pkexec
Maintainer: Universal Wallpaper Installer contributors
Homepage: https://example.invalid/universal-wallpaper-installer
Description: Cross-platform local wallpaper collection installer
 A graphical and command-line installer that copies a local wallpaper collection
 into shared system wallpaper folders, registers it with supported desktop
 environments, and safely removes only manifest-recorded app-owned files.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

mkdir -p dist
dpkg-deb --build --root-owner-group "$STAGE" \
  "$ROOT/dist/universal-wallpaper-installer_${VERSION}_${ARCH}.deb"
echo "Built dist/universal-wallpaper-installer_${VERSION}_${ARCH}.deb"
