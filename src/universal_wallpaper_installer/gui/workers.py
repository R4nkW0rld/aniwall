"""Background workers for scanning, thumbnails, install, and uninstall."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QThread, Signal

from ..core.models import ProgressEvent
from ..core.scanner import scan_collection
from ..core.thumbnails import ThumbnailCache
from ..errors import UWIError


class ScanWorker(QThread):
    """Scan the source collection and populate the thumbnail cache."""

    progress = Signal(object)
    thumbnail_ready = Signal(str, str)
    completed = Signal(object)
    thumbs_done = Signal()
    failed = Signal(str)

    def __init__(self, source: str, cache_dir: str | None = None) -> None:
        super().__init__()
        self.source = source
        self.cache = ThumbnailCache(cache_dir)

    def run(self) -> None:  # noqa: D401
        try:
            result = scan_collection(
                self.source,
                perceptual=True,
                progress=self.progress.emit,
            )
        except (UWIError, OSError, ValueError) as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(f"Unexpected scan error: {exc}")
            return

        self.completed.emit(result)
        for wallpaper in result.wallpapers:
            if self.isInterruptionRequested():
                break
            try:
                thumbnail = self.cache.get(wallpaper)
            except (UWIError, OSError, ValueError):
                continue
            if self.isInterruptionRequested():
                break
            self.thumbnail_ready.emit(wallpaper.sha256, str(thumbnail))
        self.thumbs_done.emit()


class ActionWorker(QThread):
    """Run an install/uninstall callable with a progress callback."""

    progress = Signal(object)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, action: Callable[[Callable[[ProgressEvent], None]], object]) -> None:
        super().__init__()
        self.action = action

    def run(self) -> None:
        try:
            result = self.action(self.progress.emit)
        except Exception as exc:  # noqa: BLE001 - surfaced to the GUI log
            self.failed.emit(str(exc))
        else:
            self.completed.emit(result)


class ElevatedWorker(QThread):
    """Run the CLI helper with administrator elevation and read its result."""

    completed = Signal(dict)
    failed = Signal(str)

    def __init__(self, args: list[str], result_file: str, progress_file: str) -> None:
        super().__init__()
        self.args = args
        self.result_file = result_file
        self.progress_file = progress_file

    def run(self) -> None:
        import json
        from pathlib import Path

        from ..core.elevation import run_elevated

        try:
            run_elevated(self.args)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return
        try:
            payload = json.loads(Path(self.result_file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.failed.emit(f"Elevated helper did not return a result: {exc}")
            return
        self.completed.emit(payload)
