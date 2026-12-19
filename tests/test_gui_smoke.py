from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from universal_wallpaper_installer.gui.main_window import MainWindow, UninstallDialog  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _image(path: Path, color=(20, 40, 80), size=(640, 360), mode="RGB"):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new(mode, size, color)
    if mode == "RGBA":
        image.putalpha(200)
    image.save(path)
    return path


def _wait(qapp, predicate, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            qapp.processEvents()
            return True
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for GUI condition")


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_main_window_gallery_install_and_uninstall(tmp_path, qapp):
    source = tmp_path / "source"
    _image(source / "alpha.png", color=(10, 20, 30))
    _image(source / "cars" / "beta.jpg", color=(120, 60, 20))
    _image(source / "cars" / "gamma.png", color=(5, 90, 120), mode="RGBA")
    prefix = tmp_path / "prefix"
    source_before = _hashes(source)

    window = MainWindow(
        source=source,
        prefix=prefix,
        desktops=("gnome",),
        auto_scan=True,
    )
    window.show()
    try:
        _wait(qapp, lambda: window.scan_result is not None)
        _wait(qapp, lambda: len(window.cards) == 3)
        _wait(qapp, lambda: not window._scanning)

        # No writes on startup.
        assert not prefix.exists()
        assert window.scan_result.total == 3
        names = {card.wallpaper.name for card in window.cards}
        assert names == {"alpha.png", "beta.jpg", "gamma.png"}
        assert "3 images" in window.summary_label.text()
        assert "3" in window.platform_badge.text() or "GNOME" in window.platform_badge.text()

        # Select all / deselect all.
        window.set_all_selected(True)
        assert all(card.is_selected() for card in window.cards)
        assert "3 selected" in window.summary_label.text()
        window.set_all_selected(False)
        assert not any(card.is_selected() for card in window.cards)

        # Individual selection via checkbox.
        target = next(card for card in window.cards if card.relpath == "cars/beta.jpg")
        target.checkbox.setChecked(True)
        assert target.is_selected()
        assert target.property("selected") is True
        assert "1 selected" in window.summary_label.text()

        # Search filter hides other cards.
        window.search_box.setText("gamma")
        assert not target.isVisible()
        gamma = next(card for card in window.cards if card.relpath == "cars/gamma.png")
        assert gamma.isVisible()
        window.search_box.setText("")
        assert target.isVisible()

        # Install the selected wallpaper only.
        window.start_install_selected()
        _wait(qapp, lambda: not window._busy and window.last_install_result is not None)
        result = window.last_install_result
        assert result.success is True
        assert result.installed_count == 1
        root = prefix / "usr/share/backgrounds/universal-wallpaper-installer"
        assert (root / "cars" / "beta.jpg").exists()
        assert not (root / "alpha.png").exists()
        assert (prefix / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml").exists()
        assert window.progress_bar.value() == 100
        assert "Installed 1" in window.status_label.text()
        assert window.log_view.toPlainText().strip()
        assert window.manifest is not None and len(window.manifest.wallpapers) == 1
        assert target.installed_badge.isVisibleTo(window)

        # Install the whole collection.
        window.start_install(None)
        _wait(qapp, lambda: not window._busy and window.last_install_result.installed_count == 2)
        assert (root / "alpha.png").exists()
        assert (root / "cars" / "gamma.png").exists()
        assert len(window.manifest.wallpapers) == 3

        # Uninstall dialog explanation and force option.
        dialog = UninstallDialog(window)
        from PySide6.QtWidgets import QLabel

        dialog_text = " ".join(label.text() for label in dialog.findChildren(QLabel))
        assert "manifest" in dialog_text
        assert "never touched" in dialog_text
        assert dialog.force is False
        dialog.force_checkbox.setChecked(True)
        assert dialog.force is True
        dialog.deleteLater()

        # Uninstall removes only app-owned artifacts and leaves sources intact.
        window.start_uninstall()
        _wait(qapp, lambda: not window._busy and window.last_uninstall_result is not None)
        assert window.last_uninstall_result.success is True
        assert not root.exists()
        assert not (prefix / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml").exists()
        assert window.manifest is None
        assert _hashes(source) == source_before
        assert "Removed 3" in window.status_label.text()
    finally:
        window.close()
        qapp.processEvents()


def test_cancelled_elevation_leaves_system_unchanged(tmp_path, qapp):
    source = tmp_path / "source"
    _image(source / "one.png")
    prefix = tmp_path / "prefix"
    window = MainWindow(source=source, prefix=prefix, desktops=("gnome",), auto_scan=False)
    try:
        window._set_busy(True)
        window._on_helper_failed(
            "Administrator elevation was cancelled or failed (exit code 126). No changes were made."
        )
        assert window._busy is False
        assert not prefix.exists()
        assert "cancelled" in window.status_label.text().lower()
        assert "No changes" in window.log_view.toPlainText()
    finally:
        window.close()
        qapp.processEvents()


def test_launching_window_with_no_scan_does_not_write(tmp_path, qapp):
    source = tmp_path / "source"
    _image(source / "one.png")
    prefix = tmp_path / "prefix"
    before = _hashes(tmp_path)
    window = MainWindow(source=source, prefix=prefix, desktops=("gnome",), auto_scan=False)
    try:
        assert window.scan_result is None
        assert window.cards == []
        assert _hashes(tmp_path) == before
        assert window.install_all_button.isEnabled() is False
        assert window.uninstall_button.isEnabled() is False
    finally:
        window.close()
        qapp.processEvents()
