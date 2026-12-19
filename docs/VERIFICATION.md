# Verification Report

**Date:** 2026-12-19
**Host:** Kali GNU/Linux Rolling, GNOME, Python 3.14.10, PySide6 6.11.2, Pillow 13.0.0

## Automated suite

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 -m pytest
```

Coverage:

- `tests/test_models.py`: constants, model serialization, progress events, manifest round-trip.
- `tests/test_scanner.py`: recursive formats, dimensions, hashes, corruption and
  unsupported reporting, non-image ignoring, read-only source, exclusions,
  symlink skipping, exact and perceptual duplicates, unique display names,
  thumbnail cache, progress events.
- `tests/test_paths.py`, `tests/test_manifest.py`: traversal/absolute/symlink
  escape rejection, atomic writes, manifest validation, corrupt/schema-mismatch
  errors.
- `tests/test_platform_factory.py`, `test_platform_linux.py`,
  `test_platform_windows.py`, `test_platform_macos.py`: platform/prefix path
  mapping, desktop detection, GNOME/Cinnamon/MATE XML content and escaping, KDE
  package structure and reinstall replacement, XFCE symlinks, unowned file
  refusal, uninstall safety, Windows `.theme` and macOS folder-only behavior.
- `tests/test_installer.py`, `test_elevation.py`: first install, idempotent
  reinstall, update changed source, subset install, unknown selection,
  unowned conflict protection, dry-run, registration failure rollback,
  duplicate skip, manifest-based uninstall, missing source, modified file force
  behavior, dry-run uninstall, tampered manifest refusal, verify, progress,
  elevation command construction/cancellation handling.
- `tests/test_cli.py`: platform/scan/install/status/verify/uninstall JSON flows,
  selection/result/progress files, dry-run, error exit code, GUI dispatch.
- `tests/test_gui_smoke.py`: offscreen gallery scan, selection controls,
  filter, install selected, install all, uninstall dialog, uninstall, no
  startup writes, source preservation.
- `tests/test_packaging_assets.py`: required assets, version consistency,
  desktop entry, shell syntax, PyInstaller spec bundle references.
- `tests/test_install_scripts.py`: one-command Linux/macOS script installs and
  uninstalls with a temp prefix while preserving sources, dry-run writes
  nothing, Windows PowerShell script parses and contains UAC elevation and
  CLI invocation logic.

## End-to-end verification

See `docs/E2E_RESULTS.md` for the recorded real-collection temp-prefix
install/verify/uninstall run and the source digest before and after.

## What was not verified on real hardware

- Actual GNOME background picker display after privileged `/usr/share` write
  and logout/login (XML format validated; temp-prefix path only tested locally).
- KDE Plasma, Cinnamon, MATE, and XFCE desktops themselves.
- Windows 10/11 host execution of the PowerShell build, Inno Setup installer,
  theme display, and Public Pictures junction.
- macOS host execution of `.app`/DMG build, signing/notarization, and Wallpaper
  settings instructions.
- AppImage generation (`appimagetool` unavailable on this host).
- Windows and macOS packages are built only by the CI workflow or on their
  native hosts; they were not produced here.
