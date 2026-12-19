# End-to-End Verification Results

**Date:** 2026-12-19
**Host:** Kali GNU/Linux Rolling / GNOME / Python 3.14.10
**Source collection:** `/home/blackenemy/aniwall` (107 images, 452,690,884 bytes)

All runs used temporary `--prefix` roots under `/tmp/opencode`; no real system
wallpaper directories were written.

## 1. Real collection scan

```bash
PYTHONPATH=src python3 -m universal_wallpaper_installer scan \
  /home/blackenemy/aniwall --json
```

Result:

- total: 107
- total_size: 452,690,884
- formats: JPEG 41, PNG 66
- duplicates: 0
- near_duplicates: 0
- issues (corrupt/unreadable): 0
- skipped (unsupported): 0
- elapsed: 26.369 s (includes decoding and dHash generation)

This matches the independent collection audit in `docs/COLLECTION_REPORT.md`.

## 2. Full install → status → verify → uninstall (GNOME)

```bash
PREFIX=/tmp/opencode/uwi-e2e-full
PYTHONPATH=src python3 -m universal_wallpaper_installer install \
  /home/blackenemy/aniwall --all --json --prefix "$PREFIX" --desktop gnome
PYTHONPATH=src python3 -m universal_wallpaper_installer status \
  --json --prefix "$PREFIX" --desktop gnome
PYTHONPATH=src python3 -m universal_wallpaper_installer verify \
  --json --prefix "$PREFIX" --desktop gnome
PYTHONPATH=src python3 -m universal_wallpaper_installer uninstall \
  --json --prefix "$PREFIX" --desktop gnome
```

Observed:

- install: `success=true`, `installed_count=107`, `registered_desktops=["gnome"]`,
  0 failed, 0 skipped
- status: `installed_count=107`, backend `linux-gnome`, source root
  `/home/blackenemy/aniwall`
- verify: `ok=true`, `checked_files=107`, 0 missing, 0 modified
- uninstall: `success=true`, 107 files removed, 1 registration artifact removed,
  0 failed
- generated GNOME XML existed at
  `<prefix>/usr/share/gnome-background-properties/universal-wallpaper-installer.xml`
  and was removed
- prefix directory removed after uninstall

## 3. All five Linux registration implementations (selected 2 images)

Selected `blackenemy-.jpg` and `blackenemy-.png`, with `--desktop gnome --desktop
kde --desktop xfce --desktop cinnamon --desktop mate`.

Observed before uninstall:

- `success=true`, `installed_count=2`,
  `registered_desktops=["gnome", "cinnamon", "mate", "kde", "xfce"]`
- GNOME, Cinnamon, and MATE XML files created under their respective
  `/usr/share/*-background-properties/` directories
- XFCE symlinks created in `usr/share/xfce4/backdrops/` pointing at the
  app-owned copies
- two KDE packages created under `usr/share/wallpapers/`:
  - `UniversalWallpaperInstaller-cd96891c6ec0`: `metadata.json`,
    `metadata.desktop`, `contents/images/1920x1080.jpg`,
    `contents/screenshot.jpg`
  - `UniversalWallpaperInstaller-1787e9503d84`: `metadata.json`,
    `metadata.desktop`, `contents/images/2560x1440.png`,
    `contents/screenshot.png`
- verify: `ok=true`, `checked_files=2`, 0 missing, 0 modified
- uninstall: `success=true`, 2 installed files and 7 registration artifacts
  removed (3 XML files, 2 XFCE symlinks, 2 KDE package directories), 0 failed,
  0 skipped
- prefix directory removed after uninstall

## 4. Source preservation

Digest command:

```bash
python3 scripts/source_digest.py /home/blackenemy/aniwall
```

Before and after all install/uninstall runs:

```json
{
  "directory": "/home/blackenemy/aniwall",
  "count": 107,
  "total_size": 452690884,
  "digest": "3c59f39a64c87760a8c0395ce37d4ce815de5a1790c49dbd13ba992c34236e6a"
}
```

The digest was identical before and after verification, confirming the source
collection was never modified.

## 5. Frozen Linux bundle and packages

- PyInstaller one-folder bundle built successfully from
  `packaging/universal-wallpaper-installer.spec`; the frozen binary returned
  `platform --json` correctly and launched the offscreen GUI until timed out
  intentionally (no crash or import error).
- DEB built: `dist/universal-wallpaper-installer_1.0.0_amd64.deb` (~66 MiB).
- RPM built: `dist/universal-wallpaper-installer-1.0.0-1.x86_64.rpm` (~71 MiB).
- AppImage not built: `appimagetool` is not installed on this host
  (`packaging/linux/build_appimage.sh` exits with a clear error; syntax checked).
- Windows bundle/Inno Setup and macOS `.app`/DMG were not built here (host is
  Linux); their scripts/specs are provided and covered by packaging asset tests.

## 6. One-command install script (real collection)

```bash
bash scripts/install-wallpapers.sh /home/blackenemy/aniwall \
  --prefix /tmp/opencode/uwi-script-e2e --desktop gnome --json
```

Observed:

- install: `success=true`, 107 wallpapers installed, GNOME registered
- verify: `ok=true`, 107 checked, 0 missing, 0 modified
- uninstall: `success=true`, 107 files and 1 registration artifact removed
- source digest before and after: identical
  (`3c59f39a64c87760a8c0395ce37d4ce815de5a1790c49dbd13ba992c34236e6a`)
- `scripts/install-wallpapers.ps1` parsed successfully with PowerShell 7 on
  Linux; execution was not possible on a real Windows host here.
