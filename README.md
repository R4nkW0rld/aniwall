# Universal Wallpaper Installer

A cross-platform Python/PySide6 application that scans a local wallpaper
collection, validates every image, copies selected or all wallpapers into an
app-owned system wallpaper folder, registers them with supported desktop
environments, and safely uninstalls only what it recorded in an atomic manifest.

The source collection is **read-only** to the application. It is never moved,
renamed, re-encoded, or deleted.

![Application icon](packaging/common/icon.png)

## Features

- Modern dark PySide6 gallery with thumbnails, filename, resolution, format,
  size, installed and duplicate badges, search filter, select all / deselect
  all, per-image selection, progress bar, and results log.
- Background scanning and disk-backed thumbnail cache (`SHA-256` keyed) so the
  window stays responsive.
- Install selected or entire collection with duplicate skipping, conflict
  protection, atomic file replacement, and rollback if registration or manifest
  persistence fails.
- Reinstall/update support: identical already-installed files are skipped;
  changed source files replace the app-owned copy without touching unrelated
  wallpapers.
- Uninstall removes only files and registration artifacts recorded in the
  manifest, with hash/ownership verification and optional `--force` for
  app-owned files modified since installation.
- CLI with JSON output, dry-run, verification, status, and hidden helper flags
  used by the GUI's elevation flow.
- Packaging assets for Linux (PyInstaller, DEB, RPM, AppImage script), Windows
  (PyInstaller, zip, Inno Setup script), and macOS (`.app`, zip, DMG script),
  plus a GitHub Actions build matrix.

## Quick start

Requirements: Python 3.10+, `PySide6>=6.6`, `Pillow>=10`.

```bash
python3 -m pip install -e .
universal-wallpaper-installer gui /path/to/wallpaper-collection
# or
python3 -m universal_wallpaper_installer gui /path/to/wallpaper-collection
```

System-wide writes normally require administrator approval. The GUI requests it
through `pkexec` on Linux, `ShellExecute`/PowerShell `RunAs` on Windows, or
`osascript ... with administrator privileges` on macOS. If elevation is
cancelled, no changes are made.

## Install wallpapers with one command

These commands install the entire collection from this folder for every user
on the machine. Run them from the repository root. The scripts request
administrator approval automatically (`sudo` on Linux/macOS, UAC on Windows),
and only bootstrap `Pillow` if your Python does not already have it.

**Linux:**

```bash
bash scripts/install-wallpapers.sh
# or choose another wallpaper folder
bash scripts/install-wallpapers.sh /path/to/wallpapers
```

**macOS:**

```bash
bash scripts/install-wallpapers.sh
# or choose another wallpaper folder
bash scripts/install-wallpapers.sh /path/to/wallpapers
```

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-wallpapers.ps1
# or choose another wallpaper folder
powershell -ExecutionPolicy Bypass -File .\scripts\install-wallpapers.ps1 -Source "D:\Wallpapers"
```

Preview without writing files:

```bash
# Linux / macOS
bash scripts/install-wallpapers.sh --dry-run
# Windows
powershell -ExecutionPolicy Bypass -File .\scripts\install-wallpapers.ps1 -DryRun
```

On Linux/macOS, options after the optional source folder are passed to the
installer CLI (for example `--no-register`, `--json`, or `--dry-run`). On
Windows use `-NoRegister` or `-DryRun`.

## CLI

```text
universal-wallpaper-installer scan [SOURCE] [--json] [--no-perceptual]
universal-wallpaper-installer install [SOURCE] [--all | --select RELPATH ...]
                                              [--dry-run] [--no-register]
universal-wallpaper-installer uninstall [--force] [--dry-run]
universal-wallpaper-installer status [--json]
universal-wallpaper-installer verify [--json]
universal-wallpaper-installer platform [--json]
universal-wallpaper-installer gui [SOURCE]
```

Examples:

```bash
# Inspect a collection without modifying it
universal-wallpaper-installer scan /home/blackenemy/aniwall --json

# Preview installing only two files
universal-wallpaper-installer install /home/blackenemy/aniwall \
  --select "blackenemy-.jpg" --select "blackenemy-.png" --dry-run

# Install selected wallpapers (use sudo or run through the GUI for elevation)
sudo universal-wallpaper-installer install /home/blackenemy/aniwall \
  --select "blackenemy-.jpg" --select "blackenemy-.png"

# Check, then remove only what this app installed
universal-wallpaper-installer verify
sudo universal-wallpaper-installer uninstall
```

Exit codes: `0` success, `1` operation completed with errors, `2` runtime or
usage error. Dry-run modes never write files, manifests, or registrations.

Hidden helper flags `--prefix`, `--manifest`, `--install-root`,
`--selection-file`, `--progress-file`, `--result-file`, and `--elevated` are
used for safe tests and the GUI's administrator helper. `--prefix` redirects
all system paths below a temporary root.

## Where files are installed

| Platform | App-owned install root | Manifest | Registration |
|---|---|---|---|
| Linux | `/usr/share/backgrounds/universal-wallpaper-installer/` | `/var/lib/universal-wallpaper-installer/manifest.json` | GNOME, Cinnamon, MATE XML; KDE Plasma packages; XFCE backdrop symlinks |
| Windows | `%SystemRoot%\Web\Wallpaper\Universal Wallpaper Installer\` | `%ProgramData%\UniversalWallpaperInstaller\manifest.json` | App-owned slideshow `.theme` in `%SystemRoot%\Resources\Themes`; optional Public Pictures junction |
| macOS | `/Library/Desktop Pictures/Universal Wallpaper Installer/` | `/Library/Application Support/UniversalWallpaperInstaller/manifest.json` | Shared folder only; no protected system writes |

Original filenames and relative subfolder structure are preserved. Example:
`cars/night.png` becomes `<install-root>/cars/night.png`.

### Linux registration details

- **GNOME:** `/usr/share/gnome-background-properties/universal-wallpaper-installer.xml`
  (`gnome-wp-list.dtd`), one `<wallpaper>` entry per installed image.
- **Cinnamon:** `/usr/share/cinnamon-background-properties/universal-wallpaper-installer.xml`
  (`cinnamon-wp-list.dtd`).
- **MATE:** `/usr/share/mate-background-properties/universal-wallpaper-installer.xml`
  (`mate-wp-list.dtd`).
- **KDE Plasma:** one package per image under
  `/usr/share/wallpapers/UniversalWallpaperInstaller-<sha12>/` containing
  `metadata.json` (`KPackageStructure: Plasma/Wallpaper`), legacy
  `metadata.desktop`, and `contents/images/<W>x<H>.<ext>` plus
  `contents/screenshot.<ext>` symlinks pointing at the app-owned copy.
- **XFCE:** symlinks in `/usr/share/xfce4/backdrops/` pointing at the copies.

### Windows and macOS limitations

**Windows** has no public API for third-party apps to inject arbitrary images
into the built-in background picker gallery. This app copies images into the
shared `Web\Wallpaper` tree and creates an app-owned `.theme` file with a
`[Slideshow]` section referencing the collection. The theme appears in
Personalization → Themes, and the folder can be browsed through Settings. A
directory junction under Public Pictures is attempted only on real Windows
hosts. Windows support is unit-tested with injected paths and has **not** been
run on a Windows machine in this development environment.

**macOS** modern versions provide no public registration API for the built-in
Wallpaper gallery. Images are installed under `/Library/Desktop Pictures`; add
the folder in System Settings → Wallpaper with “Add Photo → Choose Folder”.
The app never writes to `/System/Library/Desktop Pictures` or other
SIP-protected locations. The “Open wallpaper settings” button opens the
Wallpaper settings pane. macOS support is unit-tested with injected paths and
has **not** been run on a Mac in this development environment.

**Other Linux desktops** receive the generic shared copy under `/usr/share/backgrounds`
without picker registration. Unknown desktops report `supports_registration:
false`.

## Verification status (important)

Verified in this repository's environment (Kali GNU/Linux Rolling, GNOME,
Python 3.14.10, PySide6 6.11.2, Pillow 13.0.0):

- 110 automated tests covering scanner, duplicate detection, manifest/path
  safety, Linux XML/KDE/XFCE registration, Windows and macOS modules with
  simulated prefixes, installer/reinstall/rollback/uninstall/verify, CLI JSON
  flows, elevation command construction, GUI offscreen flows, packaging
  assets, and the one-command install scripts.
- End-to-end temp-prefix install/verify/uninstall against the real 107-image
  collection, confirming source files are unchanged.
- `scripts/install-wallpapers.sh` tested end-to-end on Linux (including a
  temporary `--prefix`); `scripts/install-wallpapers.ps1` syntax-checked with
  PowerShell 7 on Linux, but not executed on a real Windows host here.
- GNOME XML generated and parsed in tests; actual desktop picker visibility and
  system-wide privileged writes were **not** visually verified here and should
  be checked on the target host (log out/in if the panel caches the list).
- KDE, Cinnamon, MATE, and XFCE registration logic is exercised with simulated
  system prefixes; those desktops were not installed in this environment.
- `appimagetool` is not installed here, so the AppImage script is syntax-checked
  but no AppImage was produced. DEB/RPM scripts are provided; build output
  depends on host packaging tools.

See `docs/COLLECTION_REPORT.md` for the source collection audit and
`docs/superpowers/specs/` + `docs/superpowers/plans/` for design and plan.

## Safety model

1. Source files are only opened for reading; scanning and hashing never writes.
2. Every install destination is validated with `safe_join` to stay strictly
   under the app-owned install root (path traversal, absolute paths, and
   symlink escapes are rejected).
3. Existing files are skipped as conflicts unless the manifest proves the app
   owns that exact path. Unowned files are never overwritten, even with force.
4. Files are copied to a temporary sibling, hashed while copying, verified
   against the scanned SHA-256, `fsync`ed, chmodded, and atomically renamed.
5. Manifest and registration writes use temporary files + fsync + atomic
   replace.
6. If registration or manifest persistence fails, newly written files are
   rolled back and restored backups are put back.
7. Uninstall removes only manifest-recorded files after hash verification; a
   modified app-owned file requires `--force`. Registration artifacts must live
   under the backend's allowed roots and symlinks are removed only when they
   point into the app-owned install root.
8. Uninstall stops before deleting wallpapers if registration cleanup is
   incomplete, avoiding dangling picker entries.
9. The app does not change the current wallpaper by default.

## Duplicate handling

- **Exact duplicates:** SHA-256 grouped; later files in sorted path order are
  marked `duplicate_of` and skipped during install if identical content is
  already installed.
- **Perceptual near-duplicates:** 64-bit dHash (difference hash) computed from
  a 9×8 grayscale image; Hamming distance ≤ 8 is reported as visually similar.
  Near-duplicates are flagged in scan results and logged as warnings, but remain
  independently selectable because visually similar wallpapers may be
  intentional variants.

## Packaging

All build scripts run from the repository root. Output goes to `dist/`.

```bash
python3 -m pip install -e ".[dev]" pyinstaller
python3 scripts/generate_icons.py

# Linux
bash packaging/linux/build_deb.sh       # needs dpkg-deb
bash packaging/linux/build_rpm.sh       # needs rpmbuild
bash packaging/linux/build_appimage.sh  # needs appimagetool on PATH

# Windows (PowerShell)
./packaging/windows/build_windows.ps1            # zip + optional Inno Setup .exe
./packaging/windows/build_windows.ps1 -SkipInstaller

# macOS (on macOS)
bash packaging/macos/build_macos.sh     # .app, zip, DMG; optional CODESIGN_IDENTITY
```

The PyInstaller spec builds a one-folder bundle (`universal-wallpaper-installer`);
on macOS it also builds `Universal Wallpaper Installer.app`. The Windows Inno
Setup script is `packaging/windows/installer.iss`; distribution code signing
and Apple notarization are deployment-specific and not configured here.

## Tests

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest
```

Tests use `tmp_path` prefixes and never write to real `/usr/share`,
`/var/lib`, `/Library`, or `C:\Windows` locations. Run `scripts/source_digest.py`
before and after E2E checks to verify the source collection is unchanged.

## Project layout

```text
src/universal_wallpaper_installer/
  config.py, errors.py, cli.py, __main__.py
  core/       models, scanner, thumbnails, paths, manifest, installer, elevation
  platforms/  base, factory, linux, windows, macos
  gui/        main_window, widgets, workers, theme
tests/        unit, integration, CLI, offscreen GUI, packaging checks
packaging/    PyInstaller spec, icons, Linux/Windows/macOS build assets
scripts/      one-command install helpers, icon generator, source digest verifier
docs/         collection report, design spec, implementation plan
```
