# Universal Wallpaper Installer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tested, cross-platform Python/PySide6 wallpaper collection installer with safe manifest-driven uninstall.

**Architecture:** A read-only scanner feeds an installer that copies into an app-owned shared directory and records every file and picker-registration artifact in an atomic JSON manifest. Separate Linux, Windows, and macOS backends own platform paths and registration. A PySide6 GUI and JSON-capable CLI share the same core.

**Tech Stack:** Python 3.10+, PySide6, Pillow, pytest, PyInstaller, native packaging scripts.

**Spec:** `docs/superpowers/specs/2026-12-19-universal-wallpaper-installer-design.md`

## Global Constraints

- Never modify, move, or delete source wallpaper files.
- Copy only into app-owned directories.
- Never overwrite unowned files.
- Uninstall only manifest-recorded paths after ownership checks.
- Preserve original filenames and relative folder structure.
- Keep platform code isolated in `platforms/`.
- GUI must work offscreen in tests.
- No network access at runtime.
- Supported image formats: JPEG, PNG, WEBP, BMP, TIFF, GIF (static first frame), plus any Pillow-validated allowlisted extension.

## Review Focus

- A manifest path is tampered with to point outside the install root: install/uninstall must refuse.
- A destination file exists but is not ours: install must skip it, never overwrite it.
- The source collection contains a corrupt or unsupported file: scan must report it and continue.
- Elevation is cancelled: the GUI must leave the system unchanged and explain why.
- Uninstall after a source file was deleted: installed copies must still be removable from the manifest.

---

### Task 1: Project skeleton, constants, models, errors

**Files:**
- Create: `pyproject.toml`, `src/universal_wallpaper_installer/__init__.py`, `__main__.py`, `config.py`, `errors.py`, `core/__init__.py`, `core/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces: `APP_NAME`, `APP_SLUG`, `VERSION`, `SUPPORTED_EXTENSIONS`, `Wallpaper`, `InstalledWallpaper`, `Artifact`, `Manifest`, `InstallResult`, `UninstallResult`, `ProgressEvent`, error classes.

- [ ] Write tests for dataclass defaults and manifest round-trip shape.
- [ ] Run tests and verify import failure.
- [ ] Implement the model/config/error modules.
- [ ] Run tests until green.

### Task 2: Scanner and duplicate detection

**Files:**
- Create: `core/scanner.py`, `core/thumbnails.py`
- Test: `tests/test_scanner.py`

**Interfaces:**
- Produces: `scan_collection(source_root, *, perceptual=True, exclude=(), progress=None) -> ScanResult`; `ScanResult` contains `wallpapers`, `errors`, `skipped`, counts. `Wallpaper` has `path`, `relative_path`, `name`, `width`, `height`, `format`, `mode`, `size`, `sha256`, `dhash`, `duplicate_of`, `near_duplicates`.
- Produces: `ThumbnailCache.get(wallpaper) -> Path`.

- [ ] Test recursive discovery, all supported formats, dimensions, hash, corrupted-file reporting, unsupported extensions, exact duplicates, near duplicates, and read-only source.
- [ ] Run tests and verify failure.
- [ ] Implement scanner with Pillow, SHA-256, dHash, safe relative paths, excluded directories, and progress events.
- [ ] Implement thumbnail cache with atomic JPEG writes.
- [ ] Run tests until green.

### Task 3: Manifest store and path safety

**Files:**
- Create: `core/paths.py`, `core/manifest.py`
- Test: `tests/test_manifest.py`, `tests/test_paths.py`

**Interfaces:**
- Produces: `safe_join(root, relative) -> Path`; `is_within(path, root) -> bool`; `ManifestStore(path).load() -> Manifest`; `.save(manifest)`; `.exists()`; `.delete()`.
- Produces: `empty_manifest(platform, backend, install_root, source_root) -> Manifest`; schema validation.

- [ ] Test traversal rejection, absolute-path rejection, atomic save, missing manifest, corrupt manifest, schema mismatch, and source-root preservation.
- [ ] Run tests and verify failure.
- [ ] Implement path helpers and manifest store with `tempfile` + `os.replace` + `fsync`.
- [ ] Run tests until green.

### Task 4: Platform base and factory

**Files:**
- Create: `platforms/__init__.py`, `platforms/base.py`, `platforms/factory.py`
- Test: `tests/test_platform_factory.py`

**Interfaces:**
- Produces: `PlatformPaths` dataclass; `PlatformBackend` abstract class with `install_root`, `manifest_path`, `register(manifest)`, `unregister(manifest, force=False)`, `open_settings_command()`, `limitations`.
- Produces: `detect_platform_name()`, `create_backend(prefix=None, desktop=None)`, `UnsupportedPlatformError`.

- [ ] Test OS mapping with mocked `platform.system`, prefix mapping, and unsupported OS.
- [ ] Run tests and verify failure.
- [ ] Implement base/factory.
- [ ] Run tests until green.

### Task 5: Linux backend

**Files:**
- Create: `platforms/linux.py`
- Test: `tests/test_platform_linux.py`

**Interfaces:**
- Produces: `LinuxBackend(prefix=None, desktops=None, env=None)`; `detect_linux_desktops(env)`; `detect_distro()`.
- Registration writes GNOME/Cinnamon/MATE XML, KDE packages, XFCE symlinks; returns `Artifact` records.

- [ ] Test XML content/escaping, KDE metadata and resolution symlinks, XFCE symlink creation, unregister cleanup, unrelated files untouched, desktop detection.
- [ ] Run tests and verify failure.
- [ ] Implement Linux backend with injected prefix/env.
- [ ] Run tests until green.

### Task 6: Windows and macOS backends

**Files:**
- Create: `platforms/windows.py`, `platforms/macos.py`
- Test: `tests/test_platform_windows.py`, `tests/test_platform_macos.py`

**Interfaces:**
- Produces: `WindowsBackend(prefix=None, env=None)` with theme registration; `MacOSBackend(prefix=None)` with shared folder and settings shortcut.
- Both expose the base interface and record artifacts.

- [ ] Test Windows shared path, `.theme` slideshow entries, uninstall; macOS install path, no protected writes, uninstall.
- [ ] Run tests and verify failure.
- [ ] Implement both backends with lazy OS-specific imports.
- [ ] Run tests until green.

### Task 7: Installer core

**Files:**
- Create: `core/installer.py`, `core/progress.py`, `core/elevation.py`
- Test: `tests/test_installer.py`, `tests/test_elevation.py`

**Interfaces:**
- Produces: `install_wallpapers(options, backend, progress=None) -> InstallResult`; `uninstall_wallpapers(backend, *, force=False, dry_run=False, progress=None) -> UninstallResult`; `verify_installation(backend) -> VerificationResult`.
- Produces: `InstallOptions`, `install_result_to_dict`, `uninstall_result_to_dict`.
- Produces: `is_admin()`, `build_helper_command(...)`, `run_elevated(...)`.

- [ ] Test first install, skip already installed, update changed source, conflict with unowned destination, dry-run, registration failure, uninstall, force behavior, source preservation, verify.
- [ ] Run tests and verify failure.
- [ ] Implement atomic copy, manifest merge, registration, cleanup, and elevation helpers.
- [ ] Run tests until green.

### Task 8: CLI

**Files:**
- Create: `cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Produces: `main(argv=None) -> int`; subcommands `scan`, `install`, `uninstall`, `status`, `verify`, `platform`, `gui`; `--json`, `--prefix`, `--manifest`, `--install-root`, `--selection-file`, `--result-file`, `--progress-file`, `--elevated`.

- [ ] Test `platform --json`, `scan --json`, install/uninstall with temp prefix, exit codes, and result file writing.
- [ ] Run tests and verify failure.
- [ ] Implement argparse CLI and JSON event output.
- [ ] Run tests until green.

### Task 9: GUI

**Files:**
- Create: `gui/__init__.py`, `gui/main_window.py`, `gui/widgets.py`, `gui/workers.py`, `gui/theme.py`
- Test: `tests/test_gui_smoke.py`

**Interfaces:**
- Produces: `run_gui(source=None, prefix=None) -> int`; `MainWindow`.
- Uses scanner, installer, manifest, and elevation helpers.

- [ ] Test offscreen app construction, source scan, select/deselect, filtering, and no writes on startup.
- [ ] Run tests and verify failure.
- [ ] Implement gallery, cards, workers, install/uninstall flows, progress/results, and dark theme.
- [ ] Run tests until green.

### Task 10: Packaging, docs, and verification

**Files:**
- Create: `README.md`, `LICENSE`, `packaging/universal-wallpaper-installer.spec`, `packaging/linux/*`, `packaging/windows/*`, `packaging/macos/*`, `scripts/*`, `.github/workflows/build.yml`, `docs/COLLECTION_REPORT.md`
- Test: run full suite, CLI help, offscreen GUI smoke, and package metadata checks.

- [ ] Build docs and packaging assets.
- [ ] Run `pytest`, CLI help, and a temp-prefix end-to-end install/uninstall.
- [ ] Verify source image count and hashes before/after.
- [ ] Report tested platforms and limitations.
