"""Reusable gallery widgets and responsive flow layout."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Wallpaper


class FlowLayout(QLayout):
    """Simple responsive flow layout for wallpaper cards."""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, spacing: int = 12) -> None:
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:  # type: ignore[override]
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # type: ignore[override]
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # type: ignore[override]
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and not widget.isVisible():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._spacing
            if next_x - self._spacing > effective.right() and line_height > 0:
                x = effective.x()
                y += line_height + self._spacing
                next_x = x + hint.width() + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class WallpaperCard(QFrame):
    """Selectable wallpaper thumbnail card."""

    selection_changed = Signal(str, bool)

    def __init__(self, wallpaper: Wallpaper, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.wallpaper = wallpaper
        self.relpath = wallpaper.relative_path
        self.setObjectName("wallpaperCard")
        self.setProperty("selected", False)
        self.setFixedWidth(270)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(wallpaper.relative_path)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        self.thumbnail_label = QLabel("Loading thumbnail…")
        self.thumbnail_label.setObjectName("thumbnail")
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail_label.setFixedSize(250, 141)
        layout.addWidget(self.thumbnail_label)

        top_row = QHBoxLayout()
        self.checkbox = QCheckBox()
        self.checkbox.setObjectName("cardCheck")
        self.checkbox.setToolTip(f"Select {wallpaper.relative_path}")
        self.checkbox.toggled.connect(self._checkbox_toggled)
        top_row.addWidget(self.checkbox)

        self.name_label = QLabel(wallpaper.name)
        self.name_label.setObjectName("cardName")
        self.name_label.setToolTip(wallpaper.relative_path)
        self.name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.name_label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        top_row.addWidget(self.name_label, 1)
        layout.addLayout(top_row)

        size_mb = wallpaper.size / (1024 * 1024)
        meta = f"{wallpaper.width}×{wallpaper.height}  ·  {wallpaper.format}  ·  {size_mb:.1f} MB"
        self.meta_label = QLabel(meta)
        self.meta_label.setObjectName("cardMeta")
        layout.addWidget(self.meta_label)

        badges = QHBoxLayout()
        badges.setSpacing(6)
        self.installed_badge = QLabel("✓ Installed")
        self.installed_badge.setObjectName("badgeInstalled")
        self.installed_badge.setVisible(False)
        badges.addWidget(self.installed_badge)

        self.duplicate_badge = QLabel()
        self.duplicate_badge.setObjectName("badgeDuplicate")
        if wallpaper.is_duplicate:
            self.duplicate_badge.setText("Exact duplicate")
        elif wallpaper.near_duplicates:
            self.duplicate_badge.setText("Visually similar")
        else:
            self.duplicate_badge.setVisible(False)
        badges.addWidget(self.duplicate_badge)
        badges.addStretch(1)
        layout.addLayout(badges)

    def sizeHint(self) -> QSize:
        return QSize(270, 245)

    def _checkbox_toggled(self, checked: bool) -> None:
        self._apply_selected_style(checked)
        self.selection_changed.emit(self.relpath, checked)

    def set_selected(self, selected: bool) -> None:
        if self.checkbox.isChecked() == selected:
            self._apply_selected_style(selected)
            return
        self.checkbox.blockSignals(True)
        self.checkbox.setChecked(selected)
        self.checkbox.blockSignals(False)
        self._apply_selected_style(selected)

    def is_selected(self) -> bool:
        return self.checkbox.isChecked()

    def _apply_selected_style(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def set_installed(self, installed: bool) -> None:
        self.installed_badge.setVisible(installed)

    def set_thumbnail(self, path: str) -> None:
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        scaled = pixmap.scaled(
            self.thumbnail_label.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = max(0, (scaled.width() - self.thumbnail_label.width()) // 2)
        y = max(0, (scaled.height() - self.thumbnail_label.height()) // 2)
        cropped = scaled.copy(x, y, self.thumbnail_label.width(), self.thumbnail_label.height())
        self.thumbnail_label.setPixmap(cropped)

    def matches(self, query: str) -> bool:
        needle = query.strip().casefold()
        if not needle:
            return True
        haystack = " ".join(
            [self.wallpaper.name, self.wallpaper.relative_path, self.wallpaper.resolution]
        ).casefold()
        return needle in haystack

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.checkbox.toggle()
            event.accept()
            return
        super().mousePressEvent(event)
