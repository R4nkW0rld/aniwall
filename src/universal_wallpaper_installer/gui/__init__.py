"""PySide6 graphical interface for Universal Wallpaper Installer."""

from __future__ import annotations

__all__ = ["MainWindow", "UninstallDialog", "run_gui"]


def run_gui(
    *,
    source: str | None = None,
    prefix: str | None = None,
    manifest: str | None = None,
    install_root: str | None = None,
    desktops: tuple[str, ...] | None = None,
) -> int:
    from .main_window import run_gui as launch

    return launch(
        source=source,
        prefix=prefix,
        manifest=manifest,
        install_root=install_root,
        desktops=desktops,
    )


def __getattr__(name: str):
    if name in ("MainWindow", "UninstallDialog"):
        from . import main_window

        return getattr(main_window, name)
    raise AttributeError(name)
