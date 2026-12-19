# Universal Wallpaper Installer — Design

**Date:** 2026-12-19
**Status:** Approved for implementation by the project request
**Source collection:** `/home/blackenemy/aniwall` (read-only)

## Intent

Build one Python application that installs a local wallpaper collection into
the shared wallpaper library of Linux, Windows, and macOS, registers the
wallpapers with supported desktop environments, and can safely remove only
what it installed.

The collection is the user's original artwork. It must never be moved,
modified, or deleted. Installation is a copy operation into an app-owned
system directory.

## What the collection contains

- 107 images, 452,690,884 bytes (432 MiB)
- 66 PNG and 41 JPEG files
- No subdirectories
- No corrupt or unreadable files
- No exact SHA-256 duplicates
- No perceptual dHash matches at distance ≤ 8
- Resolutions: 47×1920×1080, 24×2560×1440, 15×3840×2160, 3×3440×1440,
  2×3200×1800, and 16 other sizes from 1920×846 to 6400×3200
- 90 images are 16:9; the rest are ultrawide, 3:2, 2:1, or other aspect ratios
- 15 JPEGs contain EXIF metadata; 55 PNGs use RGBA (no collection image is
  altered or flattened during installation)

## Goals

1. Discover supported images recursively, validate them, report dimensions,
   and detect exact and perceptual duplicates.
2. Install selected or all images system-wide, preserving filenames and
   relative folder structure under an app-owned collection directory.
3. Register images with GNOME, KDE Plasma, XFCE, Cinnamon, and MATE where the
   desktop supports a registration mechanism.
4. Provide a modern PySide6 GUI with thumbnails, selection, progress,
   results, and uninstall.
5. Provide a CLI with JSON output for automation and privileged helper runs.
6. Record every installed file and registration artifact in a manifest.
7. Make uninstall safe, verifiable, and limited to app-owned artifacts.
8. Support reinstall/update without duplicating files or overwriting
   unrelated system wallpapers.
9. Ship tests and packaging scripts for Linux, Windows, and macOS.

## Non-goals

- Do not set or change a user's current wallpaper by default.
- Do not modify protected Apple system files, SIP-protected locations, or
  Windows system files other than creating our own theme file and folder.
- Do not remove distro/OS wallpapers or files not recorded in our manifest.
- Do not download wallpapers or require a network connection.
- Do not convert or re-encode source images during installation.
- Do not claim verified picker integration on platforms that have no public
  registration API.

## Approaches considered

### A. Python + PySide6 + platform modules (chosen)

One codebase, native desktop GUI, Pillow for image validation and thumbnails,
separate Linux/Windows/macOS backends, and a manifest-driven installer.
Packaging is handled by PyInstaller plus native package scripts. This fits the
requested stack and is the most testable option.

### B. Tauri/Electron + native helper binaries

A more polished web UI, but it requires a second toolchain (Rust or Node),
separate privilege helpers, and much larger packaging work. The extra
complexity does not improve wallpaper registration, which is inherently
platform-specific.

### C. Go + Fyne/Wails

A single binary is attractive, but native GUI fidelity and image handling are
weaker, and the user explicitly preferred Python/PySide6 where suitable.

**Decision:** Approach A.

## Architecture

```
src/universal_wallpaper_installer/
  __main__.py, cli.py, config.py, errors.py
  core/
    models.py        dataclasses for wallpapers, manifests, results
    scanner.py       recursive discovery, Pillow validation, hashes
    manifest.py      atomic JSON manifest, schema validation
    installer.py     copy/update/uninstall/verify orchestration
    elevation.py     cross-platform administrator relaunch
    paths.py         safe path helpers and platform path mapping
    thumbnails.py    disk-backed thumbnail cache
  platforms/
    base.py          backend interface and artifact helpers
    linux.py         distro/DE detection, XML, KDE packages, XFCE links
    windows.py       shared folder, .theme registration, Public Pictures link
    macos.py         /Library/Desktop Pictures, settings shortcut
    factory.py       current-OS backend selection
  gui/
    main_window.py   gallery, selection, progress, results
    widgets.py       wallpaper cards and flow layout
    workers.py       scan/install/uninstall/elevation workers
    theme.py         dark visual theme
```

### Install root

Each platform gets one app-owned root:

- Linux: `/usr/share/backgrounds/universal-wallpaper-installer/`
- Windows: `%SystemRoot%\Web\Wallpaper\Universal Wallpaper Installer\`
- macOS: `/Library/Desktop Pictures/Universal Wallpaper Installer/`

Source-relative paths are preserved below that root. A source file at
`cars/cyberpunk.jpg` becomes
`<install-root>/cars/cyberpunk.jpg`. Original filenames are never changed.

### Manifest

A JSON manifest is written atomically to a platform data directory:

- Linux: `/var/lib/universal-wallpaper-installer/manifest.json`
- Windows: `%ProgramData%\UniversalWallpaperInstaller\manifest.json`
- macOS: `/Library/Application Support/UniversalWallpaperInstaller/manifest.json`

It records schema version, app version, platform/backend, install root, source
root, each installed file's relative path, SHA-256, size, dimensions, and every
registration artifact created. The manifest is the sole authority for
uninstall.

### Registration mechanisms

- **GNOME:** XML file in `/usr/share/gnome-background-properties/` using the
  documented `gnome-wp-list.dtd` format. Each image is a `<wallpaper>` entry.
- **Cinnamon:** XML file in `/usr/share/cinnamon-background-properties/` using
  `cinnamon-wp-list.dtd`.
- **MATE:** XML file in `/usr/share/mate-background-properties/`.
- **KDE Plasma:** one `Plasma/Wallpaper` package per image under
  `/usr/share/wallpapers/UniversalWallpaperInstaller-<id>/`, with
  `metadata.json`, legacy `metadata.desktop`, and `contents/images/WxH.ext`
  symlinks pointing at the app-owned copy. This is the package structure
  Plasma's image wallpaper plugin reads.
- **XFCE:** symlinks in `/usr/share/xfce4/backdrops/` to the app-owned copies.
  XFCE's desktop settings lists images from that directory.
- **Windows:** copy under `%SystemRoot%\Web\Wallpaper`, plus an app-owned
  `.theme` file in `%SystemRoot%\Resources\Themes` whose `[Slideshow]` section
  references the collection. Windows Personalization enumerates system themes
  and can browse the shared folder. Windows has no public API for injecting
  arbitrary images into the built-in "recent pictures" gallery; this
  limitation is documented. A directory junction in
  `%PUBLIC%\Pictures\Universal Wallpaper Collection` is attempted for easier
  browsing.
- **macOS:** copy under `/Library/Desktop Pictures`. Modern macOS does not
  expose a public API for adding third-party images to the built-in Wallpaper
  gallery. The app opens Wallpaper settings and documents
  `Add Photo > Choose Folder`; it never writes to `/System/Library`.

Registration is attempted only for detected desktops, or for an explicit
`--desktop` override. Unknown desktops still receive the generic shared copy
and a clear "registration unavailable" result.

## Safety rules

1. Source files are opened read-only; the installer never writes to the source
   root.
2. Every destination must resolve below the app-owned install root.
3. Existing files are skipped unless the manifest proves the app owns them.
   Unowned files are never overwritten.
4. Files are copied to a temporary file in the destination directory, hashed,
   then atomically renamed.
5. Manifest and registration files are written atomically.
6. Uninstall removes only paths recorded in the manifest and only after
   checking ownership/hashes. Registration artifacts must live under the
   expected registration roots.
7. Symlinks are only removed when they point into the app-owned install root.
8. Permission failures produce actionable errors and never partial silent
   success.
9. The app never changes the current desktop wallpaper unless a future explicit
   option is added.

## Elevation

The GUI stays unprivileged. When a system write is required it launches a CLI
helper with a temporary selection/progress/result file:

- Linux: `pkexec` (fallback: clear error if unavailable)
- Windows: `ShellExecuteExW` with the `runas` verb, waiting for completion
- macOS: `osascript ... with administrator privileges`

The helper runs the same installer code, writes JSON progress, and returns a
JSON result. If elevation is cancelled, nothing is changed.

## GUI

A dark, modern gallery with:

- Source folder picker and rescan
- Platform/backend badge and elevation status
- Summary counts (total, selected, installed, total size)
- Search filter
- Thumbnail cards with filename, resolution, format, duplicate/installed badge
- Select all / deselect all
- Install selected / install entire collection
- Progress bar, phase text, and a results log
- Uninstall dialog with confirmation and a manifest explanation
- "Open wallpaper settings" button where supported

Thumbnails are generated on a worker thread and cached by SHA-256 under the
user cache directory, so the UI never blocks on 107 large images.

## CLI

```
universal-wallpaper-installer scan [SOURCE] [--json]
universal-wallpaper-installer install [SOURCE] [--all|--select ...] [--dry-run]
universal-wallpaper-installer uninstall [--force] [--dry-run]
universal-wallpaper-installer status [--json]
universal-wallpaper-installer verify
universal-wallpaper-installer platform
universal-wallpaper-installer gui
```

Hidden `--prefix`, `--manifest`, and `--install-root` overrides support tests
and safe dry runs. Hidden `--elevated` runs the helper without trying to
elevate again.

## Packaging

- PyInstaller spec for a one-folder app on all platforms.
- Linux: AppImage script, DEB build script, RPM spec/build script, `.desktop`
  entry and SVG icon.
- Windows: PowerShell build script producing a standalone executable folder
  and optional Inno Setup installer script.
- macOS: PyInstaller `.app`, `Info.plist`, and DMG build script.
- GitHub Actions matrix for Linux, Windows, and macOS builds.

## Testing strategy

Tests use temporary prefixes and never write to real system wallpaper
directories. Coverage:

- OS and desktop detection
- Recursive scan, supported formats, corrupted files, dimensions, hashes
- Exact and perceptual duplicate detection
- Manifest atomicity and corruption handling
- Copy, skip, conflict, reinstall/update, dry-run
- Path traversal and unowned-file protection
- Linux GNOME/Cinnamon/MATE XML, KDE package structure, XFCE links
- Windows theme file and uninstall
- macOS install root and uninstall
- Uninstall preserving unrelated files and the source collection
- CLI JSON install/uninstall
- GUI offscreen smoke test

Platform limitations are stated in the README and verified only where the
implementation can be exercised in this environment. Linux is tested here on
Kali GNOME; Windows and macOS modules are unit-tested with injected paths but
must be validated on real hosts before claiming full native verification.
