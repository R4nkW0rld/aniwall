"""Dark visual theme for the PySide6 interface."""

from __future__ import annotations

DARK_STYLESHEET = """
* {
    font-family: "Inter", "Segoe UI", "Noto Sans", "Ubuntu", sans-serif;
    font-size: 13px;
    color: #e6e9f2;
}
QMainWindow, QDialog, QWidget#centralWidget {
    background: #0d1017;
}
QFrame#header {
    background: #121725;
    border-bottom: 1px solid #232b3d;
}
QLabel#appTitle {
    font-size: 22px;
    font-weight: 700;
    color: #f4f6fb;
}
QLabel#platformBadge {
    background: #1d2a44;
    color: #8ec5ff;
    border: 1px solid #2e4570;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
}
QLabel#muted, QLabel#summaryLabel, QLabel#statusLabel {
    color: #9aa6bf;
}
QLineEdit, QPlainTextEdit {
    background: #131a28;
    border: 1px solid #2a3449;
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: #355c9a;
}
QLineEdit:focus {
    border-color: #4f8cff;
}
QPushButton {
    background: #1b2436;
    border: 1px solid #2d3a55;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background: #24314a;
    border-color: #3d5178;
}
QPushButton:pressed {
    background: #172033;
}
QPushButton:disabled {
    color: #5c6880;
    background: #141a27;
    border-color: #20293b;
}
QPushButton#primaryButton {
    background: #2f6fed;
    border-color: #2f6fed;
    color: #ffffff;
}
QPushButton#primaryButton:hover {
    background: #3d7cff;
}
QPushButton#dangerButton {
    background: #3a1d24;
    border-color: #6d2d3a;
    color: #ffb3bf;
}
QPushButton#dangerButton:hover {
    background: #4d222c;
}
QFrame#wallpaperCard {
    background: #121826;
    border: 1px solid #222c40;
    border-radius: 12px;
}
QFrame#wallpaperCard:hover {
    border-color: #3a4d73;
    background: #151d2e;
}
QFrame#wallpaperCard[selected="true"] {
    border: 2px solid #4f8cff;
    background: #16223a;
}
QLabel#thumbnail {
    background: #0a0d14;
    border-radius: 8px;
    color: #5c6880;
}
QLabel#cardName {
    font-weight: 600;
    color: #f0f3fa;
}
QLabel#cardMeta {
    color: #8e9bb5;
    font-size: 12px;
}
QLabel#badgeInstalled {
    background: #173a2b;
    color: #6fe3a1;
    border-radius: 7px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#badgeDuplicate {
    background: #3b2d12;
    color: #ffcf70;
    border-radius: 7px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
}
QProgressBar {
    background: #131a28;
    border: 1px solid #2a3449;
    border-radius: 7px;
    height: 16px;
    text-align: center;
    color: #dce4f5;
}
QProgressBar::chunk {
    background: #2f6fed;
    border-radius: 6px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: #0d1017;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2b3750;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QCheckBox {
    spacing: 6px;
}
"""


def apply_theme(app) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_STYLESHEET)
