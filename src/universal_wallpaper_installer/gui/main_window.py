"""Main PySide6 window for the Universal Wallpaper Installer."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_NAME, VERSION
from ..core.elevation import default_helper_args, is_admin
from ..core.installer import install_wallpapers, uninstall_wallpapers
from ..core.manifest import ManifestStore
from ..core.models import InstallOptions, Manifest, ScanResult
from ..core.paths import atomic_write_text
from ..errors import ManifestError, UWIError
from ..platforms.factory import create_backend
from .theme import apply_theme
from .widgets import FlowLayout, WallpaperCard
from .workers import ActionWorker, ElevatedWorker, ScanWorker


class UninstallDialog(QDialog):
    """Confirmation dialog explaining the manifest-limited uninstall."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Uninstall wallpapers")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Remove installed wallpapers and registrations?")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        explanation = QLabel(
            "This removes only app-owned files and desktop registration entries "
            "recorded in the installation manifest. Original wallpapers in the source "
            "folder and unrelated system wallpapers or settings are never touched."
        )
        explanation.setWordWrap(True)
        explanation.setObjectName("muted")
        layout.addWidget(explanation)

        self.force_checkbox = QCheckBox(
            "Also remove app-owned files that were modified after installation"
        )
        self.force_checkbox.setObjectName("forceCheck")
        layout.addWidget(self.force_checkbox)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        remove_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        remove_button.setText("Uninstall")
        remove_button.setObjectName("dangerButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def force(self) -> bool:
        return self.force_checkbox.isChecked()


class MainWindow(QMainWindow):
    """Wallpaper gallery with scan, install, progress, results, and uninstall."""

    def __init__(
        self,
        *,
        source: str | Path | None = None,
        prefix: str | Path | None = None,
        manifest: str | Path | None = None,
        install_root: str | Path | None = None,
        desktops: tuple[str, ...] | None = None,
        auto_scan: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.resize(1280, 860)

        self.prefix = str(prefix) if prefix is not None else None
        self.manifest_override = str(manifest) if manifest is not None else None
        self.install_root_override = str(install_root) if install_root is not None else None
        self.desktop_overrides = tuple(desktops) if desktops else None

        self.backend = create_backend(
            prefix=prefix,
            desktops=desktops,
            manifest_path=manifest,
            install_root=install_root,
        )
        self.manifest: Manifest | None = None
        self.scan_result: ScanResult | None = None
        self.cards: list[WallpaperCard] = []
        self._cards_by_sha: dict[str, list[WallpaperCard]] = {}
        self._thumbnail_cache: dict[str, str] = {}
        self._busy = False
        self._scanning = False
        self._scan_worker: ScanWorker | None = None
        self._action_worker: ActionWorker | None = None
        self._helper_worker: ElevatedWorker | None = None
        self._helper_timer: QTimer | None = None
        self._helper_progress_seen = 0
        self._helper_temp_dir: Path | None = None
        self._helper_mode = ""
        self.last_install_result = None
        self.last_uninstall_result = None

        default_source = Path(source) if source else self._default_source()
        self._build_ui(str(default_source))
        self._load_manifest()
        self._update_header()
        self._append_log(f"Ready. Source folder: {default_source}")
        for note in self.backend.limitations:
            self._append_log(f"Note: {note}")
        self._update_controls()

        if auto_scan and default_source.is_dir():
            QTimer.singleShot(0, self.start_scan)

    @staticmethod
    def _default_source() -> Path:
        pictures = Path.home() / "Pictures"
        return pictures if pictures.is_dir() else Path.home()

    # ------------------------------------------------------------------ UI
    def _build_ui(self, initial_source: str) -> None:
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 16, 20, 16)
        title_column = QVBoxLayout()
        title_column.setSpacing(2)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        title_column.addWidget(title)
        self.platform_badge = QLabel()
        self.platform_badge.setObjectName("platformBadge")
        self.platform_badge.setSizePolicy(self.platform_badge.sizePolicy())
        title_column.addWidget(self.platform_badge, alignment=Qt.AlignmentFlag.AlignLeft)
        header_layout.addLayout(title_column)
        header_layout.addStretch(1)
        self.elevation_label = QLabel()
        self.elevation_label.setObjectName("muted")
        header_layout.addWidget(self.elevation_label)
        root.addWidget(header)

        content = QVBoxLayout()
        content.setContentsMargins(20, 14, 20, 16)
        content.setSpacing(10)
        root.addLayout(content, 1)

        source_row = QHBoxLayout()
        source_caption = QLabel("Collection folder")
        source_caption.setObjectName("muted")
        source_row.addWidget(source_caption)
        self.source_entry = QLineEdit(initial_source)
        self.source_entry.setObjectName("sourceEdit")
        self.source_entry.returnPressed.connect(lambda: self.start_scan(self.source_entry.text()))
        source_row.addWidget(self.source_entry, 1)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.setObjectName("browseButton")
        self.browse_button.clicked.connect(self.browse_source)
        source_row.addWidget(self.browse_button)
        self.scan_button = QPushButton("Scan folder")
        self.scan_button.setObjectName("scanButton")
        self.scan_button.clicked.connect(lambda: self.start_scan(self.source_entry.text()))
        source_row.addWidget(self.scan_button)
        content.addLayout(source_row)

        filter_row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setObjectName("searchEdit")
        self.search_box.setPlaceholderText("Filter by filename, folder, or resolution…")
        self.search_box.textChanged.connect(self._apply_filter)
        filter_row.addWidget(self.search_box, 1)
        self.select_all_button = QPushButton("Select all")
        self.select_all_button.setObjectName("selectAllButton")
        self.select_all_button.clicked.connect(lambda: self.set_all_selected(True))
        filter_row.addWidget(self.select_all_button)
        self.deselect_all_button = QPushButton("Deselect all")
        self.deselect_all_button.setObjectName("deselectAllButton")
        self.deselect_all_button.clicked.connect(lambda: self.set_all_selected(False))
        filter_row.addWidget(self.deselect_all_button)
        content.addLayout(filter_row)

        action_row = QHBoxLayout()
        self.install_selected_button = QPushButton("Install selected")
        self.install_selected_button.setObjectName("primaryButton")
        self.install_selected_button.clicked.connect(self.start_install_selected)
        action_row.addWidget(self.install_selected_button)
        self.install_all_button = QPushButton("Install entire collection")
        self.install_all_button.setObjectName("installAllButton")
        self.install_all_button.clicked.connect(lambda: self.start_install(None))
        action_row.addWidget(self.install_all_button)
        self.uninstall_button = QPushButton("Uninstall…")
        self.uninstall_button.setObjectName("dangerButton")
        self.uninstall_button.clicked.connect(self.open_uninstall_dialog)
        action_row.addWidget(self.uninstall_button)
        self.settings_button = QPushButton("Open wallpaper settings")
        self.settings_button.setObjectName("settingsButton")
        self.settings_button.clicked.connect(self.open_wallpaper_settings)
        action_row.addWidget(self.settings_button)
        action_row.addStretch(1)
        self.summary_label = QLabel()
        self.summary_label.setObjectName("summaryLabel")
        action_row.addWidget(self.summary_label)
        content.addLayout(action_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("progressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        content.addWidget(self.progress_bar)

        self.status_label = QLabel("Idle")
        self.status_label.setObjectName("statusLabel")
        content.addWidget(self.status_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.gallery_widget = QWidget()
        self.flow = FlowLayout(self.gallery_widget, margin=4, spacing=14)
        self.gallery_widget.setLayout(self.flow)
        scroll.setWidget(self.gallery_widget)
        content.addWidget(scroll, 1)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(130)
        self.log_view.setPlaceholderText("Installation progress and results appear here.")
        content.addWidget(self.log_view)

    # ------------------------------------------------------------- state
    def _update_header(self) -> None:
        info = self.backend.info(is_admin=is_admin() or self.prefix is not None)
        self.platform_badge.setText(f"{info.display_name}  ·  {info.backend}")
        if self.prefix is not None:
            self.elevation_label.setText("Test prefix mode (no administrator needed)")
        elif is_admin():
            self.elevation_label.setText("Running with administrator privileges")
        else:
            self.elevation_label.setText("Administrator approval requested for system changes")

    def _append_log(self, message: str) -> None:
        self.log_view.appendPlainText(message)

    def _load_manifest(self) -> None:
        try:
            self.manifest = ManifestStore(self.backend.manifest_path).load()
        except ManifestError as exc:
            self.manifest = None
            self._append_log(f"Warning: {exc}")

    def refresh_manifest(self) -> None:
        self._load_manifest()
        installed = (
            {item.installed_relpath for item in self.manifest.wallpapers}
            if self.manifest is not None
            else set()
        )
        for card in self.cards:
            card.set_installed(card.relpath in installed)
        self._update_summary()
        self._update_controls()

    def _selected_relpaths(self) -> list[str]:
        return [card.relpath for card in self.cards if card.is_selected()]

    def _update_summary(self) -> None:
        if self.scan_result is None:
            self.summary_label.setText("No scan yet")
            return
        total = self.scan_result.total
        size_mb = self.scan_result.total_size / (1024 * 1024)
        selected = len(self._selected_relpaths())
        installed = len(self.manifest.wallpapers) if self.manifest else 0
        self.summary_label.setText(
            f"{total} images · {size_mb:.1f} MB · {selected} selected · {installed} installed"
        )

    def _update_controls(self) -> None:
        busy = self._busy
        has_cards = bool(self.cards)
        self.browse_button.setEnabled(not busy and not self._scanning)
        self.scan_button.setEnabled(not busy and not self._scanning)
        self.search_box.setEnabled(not busy)
        self.select_all_button.setEnabled(not busy and has_cards)
        self.deselect_all_button.setEnabled(not busy and has_cards)
        self.install_selected_button.setEnabled(not busy and has_cards)
        self.install_all_button.setEnabled(not busy and self.scan_result is not None)
        self.uninstall_button.setEnabled(not busy and self.manifest is not None)
        self.settings_button.setEnabled(not busy)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_controls()

    # -------------------------------------------------------------- scan
    def browse_source(self) -> None:
        initial = self.source_entry.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "Choose wallpaper folder", initial)
        if chosen:
            self.source_entry.setText(chosen)
            self.start_scan(chosen)

    def start_scan(self, source: str | Path | None = None) -> None:
        if self._busy or self._scanning:
            return
        if source is not None and str(source).strip():
            self.source_entry.setText(str(source))
        source_path = Path(self.source_entry.text().strip()).expanduser()
        if not source_path.is_dir():
            self.status_label.setText("Source folder does not exist")
            self._append_log(f"Error: source folder does not exist: {source_path}")
            return
        self.source_entry.setText(str(source_path))
        self._clear_cards()
        self.scan_result = None
        self._scanning = True
        self._load_manifest()
        self.progress_bar.setRange(0, 0)
        self.status_label.setText("Scanning collection…")
        self._append_log(f"Scanning {source_path} …")
        self._update_summary()
        self._update_controls()

        worker = ScanWorker(str(source_path))
        worker.progress.connect(self._on_scan_progress)
        worker.completed.connect(self._on_scan_completed)
        worker.thumbnail_ready.connect(self._on_thumbnail_ready)
        worker.thumbs_done.connect(self._on_thumbs_done)
        worker.failed.connect(self._on_scan_failed)
        worker.finished.connect(self._on_scan_finished)
        self._scan_worker = worker
        worker.start()

    def _clear_cards(self) -> None:
        while self.flow.count():
            item = self.flow.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.cards = []
        self._cards_by_sha = {}
        self.flow.invalidate()

    def _on_scan_progress(self, event) -> None:
        total = getattr(event, "total", 0) or 0
        current = getattr(event, "current", 0) or 0
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(current)
        self.status_label.setText(getattr(event, "message", "Scanning…"))

    def _on_scan_completed(self, result: ScanResult) -> None:
        self.scan_result = result
        self._scanning = False
        self._clear_cards()
        installed = (
            {item.installed_relpath for item in self.manifest.wallpapers}
            if self.manifest is not None
            else set()
        )
        for wallpaper in result.wallpapers:
            card = WallpaperCard(wallpaper)
            card.set_selected(False)
            card.set_installed(wallpaper.relative_path in installed)
            cached = self._thumbnail_cache.get(wallpaper.sha256)
            if cached:
                card.set_thumbnail(cached)
            card.selection_changed.connect(self._on_card_selection_changed)
            self.flow.addWidget(card)
            self.cards.append(card)
            self._cards_by_sha.setdefault(wallpaper.sha256, []).append(card)
        self.progress_bar.setRange(0, max(1, result.total))
        self.progress_bar.setValue(result.total)
        self.flow.invalidate()
        self._apply_filter(self.search_box.text())
        self._update_summary()
        self._update_controls()
        summary = (
            f"Scan complete: {result.total} valid wallpaper(s), "
            f"{result.duplicate_count} exact duplicate(s), {len(result.issues)} issue(s), "
            f"{len(result.skipped)} unsupported file(s)."
        )
        self.status_label.setText(summary)
        self._append_log(summary)
        for issue in result.issues:
            self._append_log(f"  ! {issue.relative_path}: {issue.message}")
        for item in result.skipped:
            self._append_log(f"  - {item.relative_path}: {item.message}")

    def _on_thumbnail_ready(self, sha256: str, path: str) -> None:
        self._thumbnail_cache[sha256] = path
        for card in self._cards_by_sha.get(sha256, []):
            card.set_thumbnail(path)

    def _on_thumbs_done(self) -> None:
        self._scanning = False
        if self.cards:
            self.status_label.setText(f"Ready — {len(self.cards)} wallpaper(s) loaded")
        self._update_controls()

    def _on_scan_failed(self, message: str) -> None:
        self._scanning = False
        self.status_label.setText("Scan failed")
        self._append_log(f"Scan error: {message}")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._update_controls()

    def _on_scan_finished(self) -> None:
        worker = self._scan_worker
        self._scan_worker = None
        if worker is not None:
            worker.deleteLater()
        self._scanning = False
        self._update_controls()

    def _on_card_selection_changed(self, _relpath: str, _selected: bool) -> None:
        self._update_summary()

    def set_all_selected(self, selected: bool) -> None:
        for card in self.cards:
            if card.isVisible():
                card.set_selected(selected)
        self._update_summary()

    def _apply_filter(self, query: str) -> None:
        for card in self.cards:
            card.setVisible(card.matches(query))
        self.flow.invalidate()
        self.gallery_widget.updateGeometry()
        self._update_summary()

    # ----------------------------------------------------------- install
    def start_install_selected(self) -> None:
        selected = self._selected_relpaths()
        if not selected:
            self.status_label.setText("Select at least one wallpaper first")
            self._append_log("No wallpapers selected. Tick cards or use Select all.")
            return
        self.start_install(selected)

    def start_install(self, selected: list[str] | None) -> None:
        if self._busy:
            return
        if self.scan_result is None:
            self.status_label.setText("Scan the source folder first")
            return
        relpaths = (
            list(selected)
            if selected is not None
            else [item.relative_path for item in self.scan_result.wallpapers]
        )
        if not relpaths:
            self.status_label.setText("No valid wallpapers to install")
            return
        source_path = Path(self.source_entry.text().strip()).expanduser()
        self._load_manifest()

        if self._needs_elevation():
            self._start_elevated_install(source_path, relpaths)
            return

        options = InstallOptions(
            source_root=source_path,
            selected_relpaths=tuple(relpaths),
            register=True,
            desktops=self.desktop_overrides,
            prefix=Path(self.prefix) if self.prefix else None,
            manifest_path=self.backend.manifest_path,
            install_root=self.backend.install_root,
            scan_result=self.scan_result,
        )

        def action(emit):
            return install_wallpapers(options, self.backend, progress=emit)

        self._set_busy(True)
        self.progress_bar.setRange(0, max(1, len(relpaths)))
        self.progress_bar.setValue(0)
        self.status_label.setText(f"Installing {len(relpaths)} wallpaper(s)…")
        self._append_log(f"Installing {len(relpaths)} wallpaper(s) into {self.backend.install_root}")
        worker = ActionWorker(action)
        worker.progress.connect(self._on_task_progress)
        worker.completed.connect(self._on_install_completed)
        worker.failed.connect(self._on_task_failed)
        worker.finished.connect(self._on_action_finished)
        self._action_worker = worker
        worker.start()

    def _on_task_progress(self, event) -> None:
        total = getattr(event, "total", 0) or 0
        current = getattr(event, "current", 0) or 0
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(current)
        message = getattr(event, "message", "")
        level = getattr(event, "level", "info")
        if message:
            self.status_label.setText(message)
            if getattr(event, "phase", "") in ("register", "complete", "duplicates") or level in ("warning", "error"):
                self._append_log(message)

    def _on_install_completed(self, result) -> None:
        self._set_busy(False)
        self.last_install_result = result
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._append_log(result.message)
        for item in result.failed:
            self._append_log(f"  ! {item.relative_path}: {item.reason} [{item.code}]")
        for item in result.skipped:
            if item.code not in ("already_installed",):
                self._append_log(f"  - {item.relative_path}: {item.reason} [{item.code}]")
        self.status_label.setText(result.message)
        self.refresh_manifest()

    def _on_task_failed(self, message: str) -> None:
        self._set_busy(False)
        self.status_label.setText("Operation failed")
        self._append_log(f"Error: {message}")

    def _on_action_finished(self) -> None:
        worker = self._action_worker
        self._action_worker = None
        if worker is not None:
            worker.deleteLater()
        if not self._busy:
            self._update_controls()

    # --------------------------------------------------------- uninstall
    def open_uninstall_dialog(self) -> None:
        if self.manifest is None:
            self._append_log("Nothing is installed.")
            return
        dialog = UninstallDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.start_uninstall(force=dialog.force)

    def start_uninstall(self, *, force: bool = False) -> None:
        if self._busy:
            return
        self._load_manifest()
        if self.manifest is None:
            self.status_label.setText("Nothing is installed")
            self._append_log("Nothing is installed for this application.")
            self._update_controls()
            return
        if self._needs_elevation():
            self._start_elevated_uninstall(force)
            return
        self._set_busy(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_label.setText("Removing installed wallpapers…")
        self._append_log("Starting uninstall of manifest-recorded files and registrations…")

        def action(emit):
            return uninstall_wallpapers(self.backend, force=force, progress=emit)

        worker = ActionWorker(action)
        worker.progress.connect(self._on_task_progress)
        worker.completed.connect(self._on_uninstall_completed)
        worker.failed.connect(self._on_task_failed)
        worker.finished.connect(self._on_action_finished)
        self._action_worker = worker
        worker.start()

    def _on_uninstall_completed(self, result) -> None:
        self._set_busy(False)
        self.last_uninstall_result = result
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._append_log(result.message)
        for item in result.failed:
            self._append_log(f"  ! {item.relative_path}: {item.reason} [{item.code}]")
        for item in result.skipped:
            if item.code != "missing":
                self._append_log(f"  - {item.relative_path}: {item.reason} [{item.code}]")
        self.status_label.setText(result.message)
        self.refresh_manifest()

    # --------------------------------------------------------- elevation
    def _needs_elevation(self) -> bool:
        if self.prefix is not None:
            return False
        return not is_admin()

    def _desktop_helper_args(self) -> list[str]:
        args: list[str] = []
        for desktop in self.backend.desktops:
            args.extend(["--desktop", desktop])
        if self.manifest_override:
            args.extend(["--manifest", self.manifest_override])
        if self.install_root_override:
            args.extend(["--install-root", self.install_root_override])
        return args

    def _write_selection(self, temp_dir: Path, relpaths: list[str]) -> Path:
        selection = temp_dir / "selection.json"
        atomic_write_text(selection, json.dumps(relpaths) + "\n")
        return selection

    def _start_elevated_install(self, source_path: Path, relpaths: list[str]) -> None:
        temp_dir = Path(tempfile.mkdtemp(prefix="uwi-elevate-"))
        selection = self._write_selection(temp_dir, relpaths)
        args = default_helper_args() + [
            "install",
            str(source_path),
            "--elevated",
            "--selection-file",
            str(selection),
            "--progress-file",
            str(temp_dir / "progress.jsonl"),
            "--result-file",
            str(temp_dir / "result.json"),
            "--json",
            *self._desktop_helper_args(),
        ]
        self._start_helper(args, temp_dir, "install")
        self._append_log(
            "Requesting administrator approval to install "
            f"{len(relpaths)} wallpaper(s) system-wide…"
        )

    def _start_elevated_uninstall(self, force: bool) -> None:
        temp_dir = Path(tempfile.mkdtemp(prefix="uwi-elevate-"))
        args = default_helper_args() + [
            "uninstall",
            "--elevated",
            "--progress-file",
            str(temp_dir / "progress.jsonl"),
            "--result-file",
            str(temp_dir / "result.json"),
            "--json",
            *self._desktop_helper_args(),
        ]
        if force:
            args.append("--force")
        self._start_helper(args, temp_dir, "uninstall")
        self._append_log("Requesting administrator approval to uninstall system wallpapers…")

    def _start_helper(self, args: list[str], temp_dir: Path, mode: str) -> None:
        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        self.status_label.setText("Waiting for administrator approval…")
        self._helper_mode = mode
        self._helper_temp_dir = temp_dir
        self._helper_progress_seen = 0
        self._helper_result_file = temp_dir / "result.json"
        self._helper_progress_file = temp_dir / "progress.jsonl"

        worker = ElevatedWorker(args, str(self._helper_result_file), str(self._helper_progress_file))
        worker.completed.connect(self._on_helper_completed)
        worker.failed.connect(self._on_helper_failed)
        worker.finished.connect(self._on_helper_finished)
        self._helper_worker = worker

        timer = QTimer(self)
        timer.setInterval(120)
        timer.timeout.connect(self._poll_helper_progress)
        self._helper_timer = timer
        timer.start()
        worker.start()

    def _poll_helper_progress(self) -> None:
        path = getattr(self, "_helper_progress_file", None)
        if path is None or not path.is_file():
            return
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        while self._helper_progress_seen < len(lines):
            raw = lines[self._helper_progress_seen]
            self._helper_progress_seen += 1
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            total = int(event.get("total") or 0)
            current = int(event.get("current") or 0)
            if total > 0:
                self.progress_bar.setRange(0, total)
                self.progress_bar.setValue(current)
            message = str(event.get("message") or "")
            if message:
                self.status_label.setText(message)
                if event.get("phase") in ("register", "complete") or event.get("level") in ("warning", "error"):
                    self._append_log(message)

    def _stop_helper_timer(self) -> None:
        if self._helper_timer is not None:
            self._helper_timer.stop()
            self._helper_timer.deleteLater()
            self._helper_timer = None

    def _on_helper_completed(self, payload: dict) -> None:
        self._stop_helper_timer()
        self._set_busy(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._append_log(str(payload.get("message", "")))
        for item in payload.get("failed", []):
            if isinstance(item, dict):
                self._append_log(f"  ! {item.get('relative_path')}: {item.get('reason')}")
        self.status_label.setText(str(payload.get("message") or "Done"))
        self.refresh_manifest()

    def _on_helper_failed(self, message: str) -> None:
        self._stop_helper_timer()
        self._set_busy(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.status_label.setText("Administrator action was cancelled or failed — nothing changed")
        self._append_log(f"{message}")
        self._load_manifest()
        self._update_controls()

    def _on_helper_finished(self) -> None:
        worker = self._helper_worker
        self._helper_worker = None
        if worker is not None:
            worker.deleteLater()
        if self._helper_temp_dir is not None:
            shutil.rmtree(self._helper_temp_dir, ignore_errors=True)
            self._helper_temp_dir = None
        self._update_controls()

    # ---------------------------------------------------------- settings
    def open_wallpaper_settings(self) -> None:
        command = self.backend.open_settings_command()
        if not command:
            message = (
                "No known wallpaper-settings command for this desktop. "
                "Open the system wallpaper settings manually."
            )
            self.status_label.setText(message)
            self._append_log(message)
            return
        if self.prefix is not None:
            self._append_log(f"Wallpaper settings command: {' '.join(command)}")
            return
        try:
            subprocess.Popen(command)
            self._append_log(f"Opened wallpaper settings: {' '.join(command)}")
        except OSError as exc:
            self._append_log(f"Could not open wallpaper settings: {exc}")

    # ------------------------------------------------------------ close
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._helper_timer is not None:
            self._stop_helper_timer()
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.requestInterruption()
            self._scan_worker.wait(5000)
        for worker in (self._action_worker, self._helper_worker):
            if worker is not None and worker.isRunning():
                worker.wait(5000)
        if self._helper_temp_dir is not None:
            shutil.rmtree(self._helper_temp_dir, ignore_errors=True)
            self._helper_temp_dir = None
        super().closeEvent(event)


def run_gui(
    *,
    source: str | None = None,
    prefix: str | None = None,
    manifest: str | None = None,
    install_root: str | None = None,
    desktops: tuple[str, ...] | None = None,
) -> int:
    """Launch the graphical interface."""

    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    apply_theme(app)
    window = MainWindow(
        source=source,
        prefix=prefix,
        manifest=manifest,
        install_root=install_root,
        desktops=desktops,
    )
    window.show()
    if owns_app:
        return int(app.exec())
    return 0
