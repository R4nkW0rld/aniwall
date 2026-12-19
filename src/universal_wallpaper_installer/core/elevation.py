"""Cross-platform administrator elevation helpers."""

from __future__ import annotations

import os
import platform as _platform
import shlex
import subprocess
import sys
from typing import Callable

from ..errors import ElevationError


def is_admin() -> bool:
    """Return True when the current process already has administrator rights."""

    if os.name == "nt":
        try:
            import ctypes

            return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            return False
    getter = getattr(os, "geteuid", None)
    if getter is None:
        return False
    try:
        return getter() == 0
    except OSError:
        return False


def _quote_windows_argument(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_elevation_command(
    args: list[str],
    *,
    system_name: str | None = None,
) -> list[str]:
    """Build the host command that runs ``args`` with administrator rights."""

    system = (system_name or _platform.system()).strip().lower()
    if system == "linux":
        return ["pkexec", *args]
    if system == "darwin":
        quoted = shlex.join(args).replace("\\", "\\\\").replace('"', '\\"')
        return [
            "osascript",
            "-e",
            f'do shell script "{quoted}" with administrator privileges',
        ]
    if system == "windows":
        executable = args[0]
        arguments = args[1:]
        argument_array = "@(" + ",".join(_quote_windows_argument(item) for item in arguments) + ")"
        script = (
            "Start-Process -Verb RunAs -Wait -FilePath "
            f"{_quote_windows_argument(executable)} -ArgumentList {argument_array}"
        )
        return [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            script,
        ]
    raise ElevationError(f"Elevation is not supported on platform: {system_name or _platform.system()}")


def run_elevated(
    args: list[str],
    *,
    system_name: str | None = None,
    runner: Callable[[list[str]], object] | None = None,
) -> int:
    """Run a helper with administrator privileges and wait for it.

    Returns 0 on success.  Raises ``ElevationError`` when elevation was
    cancelled, unavailable, or failed.
    """

    command = build_elevation_command(args, system_name=system_name)
    execute = runner if runner is not None else (lambda cmd: subprocess.run(cmd, check=False))
    try:
        completed = execute(command)
    except FileNotFoundError as exc:
        raise ElevationError(
            f"Administrator helper is unavailable: {command[0]} was not found."
        ) from exc
    except OSError as exc:
        raise ElevationError(f"Could not start administrator helper: {exc}") from exc
    returncode = int(getattr(completed, "returncode", 1))
    if returncode != 0:
        raise ElevationError(
            "Administrator elevation was cancelled or failed "
            f"(exit code {returncode}). No changes were made."
        )
    return 0


def default_helper_args() -> list[str]:
    """Command prefix that re-invokes this application."""

    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, "-m", "universal_wallpaper_installer"]
