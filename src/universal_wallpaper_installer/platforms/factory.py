"""Operating-system backend selection."""

from __future__ import annotations

import os
import platform as _platform
from pathlib import Path

from ..errors import UnsupportedPlatformError
from .base import PlatformBackend
from .linux import LinuxBackend, detect_linux_desktops
from .macos import MacOSBackend
from .windows import WindowsBackend


def detect_platform_name(system_name: str | None = None) -> str:
    system = (system_name or _platform.system()).strip().lower()
    if system == "linux":
        return "linux"
    if system == "windows":
        return "windows"
    if system == "darwin":
        return "macos"
    raise UnsupportedPlatformError(f"Unsupported operating system: {system_name or _platform.system()}")


def create_backend(
    *,
    prefix: Path | str | None = None,
    desktops: tuple[str, ...] | list[str] | None = None,
    system_name: str | None = None,
    env: dict[str, str] | None = None,
    manifest_path: Path | str | None = None,
    install_root: Path | str | None = None,
) -> PlatformBackend:
    name = detect_platform_name(system_name)
    # Prefix mode is used to simulate an explicitly selected target backend
    # when tests or wrappers run on a different host OS.
    if prefix is not None and desktops:
        desktop_names = {
            str(desktop).strip().lower()
            for desktop in desktops
        }
        if desktop_names and desktop_names <= {"gnome", "cinnamon", "mate", "kde", "xfce"}:
            name = "linux"
    if name == "linux":
        return LinuxBackend(
            prefix=prefix,
            desktops=desktops,
            env=env,
            manifest_path=manifest_path,
            install_root=install_root,
        )
    if name == "windows":
        return WindowsBackend(
            prefix=prefix,
            env=env,
            manifest_path=manifest_path,
            install_root=install_root,
        )
    if name == "macos":
        return MacOSBackend(
            prefix=prefix,
            manifest_path=manifest_path,
            install_root=install_root,
        )
    raise UnsupportedPlatformError(f"Unsupported operating system: {name}")


def current_desktops(env: dict[str, str] | None = None) -> tuple[str, ...]:
    if detect_platform_name() != "linux":
        return ()
    return detect_linux_desktops(os.environ if env is None else env)
