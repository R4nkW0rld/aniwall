from __future__ import annotations

import os
import shlex
import subprocess
import sys
from typing import Callable

import pytest

from universal_wallpaper_installer.core import elevation
from universal_wallpaper_installer.errors import ElevationError


def test_build_linux_command():
    cmd = elevation.build_elevation_command(["/usr/bin/python", "-m", "app"], system_name="Linux")
    assert cmd[0] == "pkexec"
    assert cmd[1:] == ["/usr/bin/python", "-m", "app"]


def test_build_macos_command():
    cmd = elevation.build_elevation_command(["/usr/bin/app", "install"], system_name="Darwin")
    assert cmd[0] == "osascript"
    assert "administrator privileges" in " ".join(cmd)
    assert "/usr/bin/app" in " ".join(cmd)


def test_build_windows_command():
    cmd = elevation.build_elevation_command(
        [r"C:\Program Files\uwi\uwi.exe", "install", "C:\\Images"], system_name="Windows"
    )
    joined = " ".join(cmd).lower()
    assert "powershell" in joined
    assert "runas" in joined
    assert "wait" in joined
    assert "uwi.exe" in joined


def test_is_admin_returns_bool():
    assert isinstance(elevation.is_admin(), bool)


def test_run_elevated_uses_runner_and_checks_exit(monkeypatch):
    calls = []

    class Completed:
        returncode = 0

    def runner(cmd):
        calls.append(cmd)
        return Completed()

    assert elevation.run_elevated(["helper"], system_name="Linux", runner=runner) == 0
    assert calls == [["pkexec", "helper"]]


def test_run_elevated_cancelled_raises(monkeypatch):
    class Completed:
        returncode = 126

    with pytest.raises(ElevationError):
        elevation.run_elevated(["helper"], system_name="Linux", runner=lambda _cmd: Completed())


def test_run_elevated_missing_tool_raises():
    def runner(_cmd):
        raise FileNotFoundError("pkexec")

    with pytest.raises(ElevationError):
        elevation.run_elevated(["helper"], system_name="Linux", runner=runner)
