"""Command-line interface for scanning, installing, and uninstalling wallpapers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .config import APP_NAME, VERSION
from .core.elevation import is_admin
from .core.installer import install_wallpapers, uninstall_wallpapers, verify_installation
from .core.manifest import ManifestStore
from .core.models import InstallOptions, ProgressEvent
from .core.paths import atomic_write_text
from .core.scanner import scan_collection
from .errors import UWIError
from .platforms.base import PlatformBackend
from .platforms.factory import create_backend, detect_platform_name


class _ProgressFileWriter:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._handle = None

    def __enter__(self) -> "_ProgressFileWriter":
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.path.open("w", encoding="utf-8")
        return self

    def __exit__(self, *exc_info) -> None:
        if self._handle is not None:
            self._handle.close()

    def __call__(self, event: ProgressEvent) -> None:
        if self._handle is not None:
            self._handle.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
            self._handle.flush()

    def emit_console(self, event: ProgressEvent, as_json: bool) -> None:
        if as_json:
            return
        if event.phase == "copy" and event.total and event.current:
            print(f"[{event.current}/{event.total}] {event.message}", file=sys.stderr)
        elif event.level in ("warning", "error"):
            print(event.message, file=sys.stderr)


def _parse_desktops(values: Sequence[str] | None) -> tuple[str, ...] | None:
    if not values:
        return None
    result: list[str] = []
    for value in values:
        result.extend(part.strip() for part in str(value).split(",") if part.strip())
    return tuple(result) or None


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON output")
    parser.add_argument("--prefix", help=argparse.SUPPRESS)
    parser.add_argument("--manifest", help=argparse.SUPPRESS)
    parser.add_argument("--install-root", dest="install_root", help=argparse.SUPPRESS)
    parser.add_argument(
        "--desktop",
        action="append",
        help="Explicit desktop override (gnome, kde, xfce, cinnamon, mate)",
    )
    parser.add_argument("--progress-file", help=argparse.SUPPRESS)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="universal-wallpaper-installer",
        description=f"{APP_NAME} — safely install a wallpaper collection system-wide.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Scan a folder and report valid wallpapers and duplicates")
    scan.add_argument("source", nargs="?", default=".", help="Source wallpaper folder")
    scan.add_argument("--no-perceptual", action="store_true", help="Skip perceptual near-duplicate checks")
    scan.add_argument("--perceptual", action="store_true", help="Compute dHash near-duplicate report")
    _add_common(scan)

    install = sub.add_parser("install", help="Install all or selected wallpapers system-wide")
    install.add_argument("source", nargs="?", default=".", help="Source wallpaper folder")
    install.add_argument("--all", action="store_true", help="Install the entire collection")
    install.add_argument("--select", action="append", default=[], help="Relative path to install (repeatable)")
    install.add_argument("--selection-file", help="JSON file containing a list of relative paths")
    install.add_argument("--dry-run", action="store_true", help="Report actions without writing")
    install.add_argument("--no-register", action="store_true", help="Skip desktop picker registration")
    install.add_argument("--result-file", help=argparse.SUPPRESS)
    install.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    _add_common(install)

    uninstall = sub.add_parser("uninstall", help="Remove only files and registrations this app installed")
    uninstall.add_argument("--force", action="store_true", help="Remove app-owned files modified since install")
    uninstall.add_argument("--dry-run", action="store_true", help="Report actions without removing")
    uninstall.add_argument("--result-file", help=argparse.SUPPRESS)
    uninstall.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    _add_common(uninstall)

    status = sub.add_parser("status", help="Show installation status from the manifest")
    _add_common(status)

    verify = sub.add_parser("verify", help="Verify installed files and registration artifacts")
    _add_common(verify)

    platform_cmd = sub.add_parser("platform", help="Show detected platform, backend, and paths")
    _add_common(platform_cmd)

    gui = sub.add_parser("gui", help="Launch the graphical interface")
    gui.add_argument("source", nargs="?", default=None, help="Initial source wallpaper folder")
    gui.add_argument("--prefix", help=argparse.SUPPRESS)
    gui.add_argument("--manifest", help=argparse.SUPPRESS)
    gui.add_argument("--install-root", dest="install_root", help=argparse.SUPPRESS)
    gui.add_argument("--desktop", action="append")
    return parser


def _backend(args: argparse.Namespace) -> PlatformBackend:
    return create_backend(
        prefix=args.prefix,
        desktops=_parse_desktops(getattr(args, "desktop", None)),
        manifest_path=getattr(args, "manifest", None),
        install_root=getattr(args, "install_root", None),
    )


def _print_json(data: dict) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _write_result(path: str | None, payload: dict) -> None:
    if path:
        atomic_write_text(Path(path), json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def _cmd_platform(args: argparse.Namespace) -> int:
    backend = _backend(args)
    info = backend.info(is_admin=is_admin()).to_dict()
    info["app_version"] = VERSION
    if args.json:
        _print_json(info)
    else:
        print(f"{APP_NAME} {VERSION}")
        print(f"Platform: {info['name']}")
        print(f"Backend: {info['backend']} ({info['display_name']})")
        print(f"Install root: {info['install_root']}")
        print(f"Manifest: {info['manifest_path']}")
        print(f"Desktops: {', '.join(info['desktops']) or 'none detected'}")
        print(f"Registration: {'yes' if info['supports_registration'] else 'no'}")
        print(f"Administrator: {'yes' if info['is_admin'] else 'no'}")
        for limitation in info["limitations"]:
            print(f"Note: {limitation}")
    return 0


def _cmd_scan(args: argparse.Namespace, progress: _ProgressFileWriter) -> int:
    perceptual = not args.no_perceptual
    result = scan_collection(Path(args.source), perceptual=perceptual, progress=progress)
    payload = result.to_dict()
    if args.json:
        _print_json(payload)
    else:
        print(f"Source: {result.source_root}")
        print(f"Wallpapers: {result.total} ({result.total_size / (1024 * 1024):.1f} MiB)")
        print("Formats: " + ", ".join(f"{k} {v}" for k, v in result.format_counts().items()))
        print(f"Exact duplicates: {result.duplicate_count}")
        print(f"Near duplicates: {result.near_duplicate_count}")
        print(f"Unreadable: {len(result.issues)}; unsupported: {len(result.skipped)}")
        for wallpaper in result.wallpapers:
            flags = []
            if wallpaper.is_duplicate:
                flags.append(f"duplicate of {wallpaper.duplicate_of}")
            if wallpaper.near_duplicates:
                flags.append(f"near: {', '.join(wallpaper.near_duplicates[:3])}")
            suffix = f"  [{'; '.join(flags)}]" if flags else ""
            print(f"  {wallpaper.relative_path}  {wallpaper.resolution} {wallpaper.format}{suffix}")
        for issue in result.issues:
            print(f"  ! {issue.relative_path}: {issue.message}", file=sys.stderr)
        for item in result.skipped:
            print(f"  - {item.relative_path}: {item.message}", file=sys.stderr)
    return 0


def _cmd_install(args: argparse.Namespace, progress: _ProgressFileWriter) -> int:
    backend = _backend(args)
    selected: tuple[str, ...] | None = None
    if args.selection_file:
        try:
            loaded = json.loads(Path(args.selection_file).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise UWIError(f"Could not read selection file: {exc}") from exc
        if isinstance(loaded, dict):
            loaded = loaded.get("selected", [])
        if not isinstance(loaded, list) or not all(isinstance(item, str) for item in loaded):
            raise UWIError("Selection file must contain a JSON list of relative paths")
        selected = tuple(loaded)
    elif args.select and not args.all:
        selected = tuple(args.select)
    options = InstallOptions(
        source_root=Path(args.source),
        selected_relpaths=selected,
        dry_run=args.dry_run,
        register=not args.no_register,
        desktops=_parse_desktops(args.desktop),
        prefix=Path(args.prefix) if args.prefix else None,
        manifest_path=Path(args.manifest) if args.manifest else None,
        install_root=Path(args.install_root) if args.install_root else None,
    )
    result = install_wallpapers(options, backend, progress=progress)
    payload = result.to_dict()
    _write_result(args.result_file, payload)
    if args.json:
        _print_json(payload)
    else:
        print(result.message)
        print(f"Installed: {result.installed_count}; skipped: {len(result.skipped)}; failed: {len(result.failed)}")
        for item in result.failed:
            print(f"  ! {item.relative_path}: {item.reason}", file=sys.stderr)
        for item in result.skipped:
            print(f"  - {item.relative_path}: {item.reason} ({item.code})", file=sys.stderr)
    return 0 if result.success else 1


def _cmd_uninstall(args: argparse.Namespace, progress: _ProgressFileWriter) -> int:
    backend = _backend(args)
    result = uninstall_wallpapers(
        backend,
        force=args.force,
        dry_run=args.dry_run,
        progress=progress,
    )
    payload = result.to_dict()
    _write_result(args.result_file, payload)
    if args.json:
        _print_json(payload)
    else:
        print(result.message)
        print(
            f"Removed files: {len(result.removed_files)}; "
            f"artifacts: {len(result.removed_artifacts)}; "
            f"skipped: {len(result.skipped)}; failed: {len(result.failed)}"
        )
        for item in result.failed:
            print(f"  ! {item.relative_path}: {item.reason}", file=sys.stderr)
        for item in result.skipped:
            print(f"  - {item.relative_path}: {item.reason} ({item.code})", file=sys.stderr)
    return 0 if result.success else 1


def _cmd_status(args: argparse.Namespace) -> int:
    backend = _backend(args)
    store = ManifestStore(backend.manifest_path)
    manifest = store.load()
    payload: dict = {
        "platform": backend.platform_name,
        "backend": backend.backend_id,
        "install_root": str(backend.install_root),
        "manifest_path": str(backend.manifest_path),
        "installed_count": 0,
        "manifest_exists": manifest is not None,
    }
    if manifest is not None:
        payload.update(
            {
                "installed_count": len(manifest.wallpapers),
                "total_size": sum(item.size for item in manifest.wallpapers),
                "source_root": str(manifest.source_root),
                "install_id": manifest.install_id,
                "updated_at": manifest.updated_at,
                "artifact_count": len(manifest.artifacts),
                "wallpapers": [item.to_dict() for item in manifest.wallpapers],
            }
        )
    if args.json:
        _print_json(payload)
    else:
        print(f"Backend: {backend.backend_id}")
        print(f"Install root: {backend.install_root}")
        print(f"Manifest: {backend.manifest_path}")
        if manifest is None:
            print("Installed wallpapers: 0")
        else:
            print(f"Installed wallpapers: {len(manifest.wallpapers)}")
            print(f"Source collection: {manifest.source_root}")
            print(f"Registration artifacts: {len(manifest.artifacts)}")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    backend = _backend(args)
    result = verify_installation(backend)
    payload = result.to_dict()
    if args.json:
        _print_json(payload)
    else:
        print("Verified OK" if result.ok else "Verification found problems")
        print(f"Checked files: {result.checked_files}")
        for item in result.missing:
            print(f"  ! missing: {item}")
        for item in result.modified:
            print(f"  ! modified: {item}")
        for message in result.messages:
            print(message)
    return 0 if result.ok else 1


def _cmd_gui(args: argparse.Namespace) -> int:
    from . import gui as gui_package

    return int(
        gui_package.run_gui(
            source=args.source,
            prefix=args.prefix,
            manifest=args.manifest,
            install_root=args.install_root,
            desktops=_parse_desktops(args.desktop),
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    progress = _ProgressFileWriter(
        Path(args.progress_file) if getattr(args, "progress_file", None) else None
    )
    try:
        with progress:
            if args.command == "platform":
                return _cmd_platform(args)
            if args.command == "scan":
                return _cmd_scan(args, progress)
            if args.command == "install":
                return _cmd_install(args, progress)
            if args.command == "uninstall":
                return _cmd_uninstall(args, progress)
            if args.command == "status":
                return _cmd_status(args)
            if args.command == "verify":
                return _cmd_verify(args)
            if args.command == "gui":
                return _cmd_gui(args)
    except UWIError as exc:
        if getattr(args, "json", False):
            _print_json({"error": str(exc), "type": type(exc).__name__})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        if getattr(args, "json", False):
            _print_json({"error": str(exc), "type": type(exc).__name__})
        else:
            print(f"System error: {exc}", file=sys.stderr)
        return 2
    return 0
