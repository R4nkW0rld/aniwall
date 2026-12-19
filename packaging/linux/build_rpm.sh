#!/usr/bin/env bash
# Build an RPM containing the PyInstaller one-folder bundle. Requires rpmbuild.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if ! command -v rpmbuild >/dev/null 2>&1; then
  echo "error: rpmbuild is not installed. Install rpm-build or use package-deb.sh." >&2
  exit 1
fi

VERSION="$(python3 -c "import sys; sys.path.insert(0,'src'); from universal_wallpaper_installer.config import VERSION; print(VERSION)")"
TOPDIR="$ROOT/build/rpmbuild"
rm -rf "$TOPDIR"
mkdir -p "$TOPDIR"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}

python3 -m PyInstaller --noconfirm --clean \
  --distpath dist/linux --workpath build/pyinstaller-rpm \
  packaging/universal-wallpaper-installer.spec

cp -a dist/linux/universal-wallpaper-installer "$TOPDIR/SOURCES/app"
cat > "$TOPDIR/SOURCES/universal-wallpaper-installer-launcher.sh" <<'LAUNCHER'
#!/bin/sh
exec /opt/universal-wallpaper-installer/universal-wallpaper-installer "$@"
LAUNCHER
cp packaging/linux/universal-wallpaper-installer.desktop "$TOPDIR/SOURCES/universal-wallpaper-installer.desktop"
cp packaging/common/icon.svg "$TOPDIR/SOURCES/icon.svg"
cp packaging/common/icon.png "$TOPDIR/SOURCES/icon.png"
cp README.md LICENSE "$TOPDIR/SOURCES/"

sed "s/^Version:.*/Version:        ${VERSION}/" \
  packaging/linux/rpm/universal-wallpaper-installer.spec \
  > "$TOPDIR/SPECS/universal-wallpaper-installer.spec"

rpmbuild -bb --define "_topdir $TOPDIR" \
  "$TOPDIR/SPECS/universal-wallpaper-installer.spec"

find "$TOPDIR/RPMS" -type f -name '*.rpm' -exec cp {} "$ROOT/dist/" \;
echo "RPM(s) copied to dist/"
