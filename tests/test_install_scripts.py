from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from pathlib import PureWindowsPath

import pytest
from PIL import Image

from tests._shell import bash_executable

ROOT = Path(__file__).resolve().parents[1]
BASH_SCRIPT = ROOT / "scripts" / "install-wallpapers.sh"
PS_SCRIPT = ROOT / "scripts" / "install-wallpapers.ps1"


def _bash_path(path: Path) -> str:
    if os.name != "nt":
        return str(path)
    absolute = str(path.resolve()).replace("\\", "/")
    drive = PureWindowsPath(absolute).drive
    if drive:
        return "/" + drive.rstrip(":").lower() + absolute[len(drive):]
    return absolute


def _image(path: Path, color=(10, 80, 120)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 36), color).save(path)


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_install_scripts_exist_and_are_documented():
    assert BASH_SCRIPT.is_file()
    assert PS_SCRIPT.is_file()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "bash scripts/install-wallpapers.sh" in readme
    assert r"scripts\install-wallpapers.ps1" in readme


def test_unix_install_script_installs_and_preserves_source(tmp_path):
    source = tmp_path / "source"
    _image(source / "alpha.png")
    _image(source / "nested" / "beta.jpg")
    before = _hashes(source)
    prefix = tmp_path / "prefix"
    env = os.environ.copy()
    env["PYTHON"] = _bash_path(Path(sys.executable)) if os.name == "nt" else sys.executable
    env.pop("PYTHONPATH", None)

    completed = subprocess.run(
        [
            bash_executable(),
            _bash_path(BASH_SCRIPT),
            _bash_path(source),
            "--prefix",
            _bash_path(prefix),
            "--desktop",
            "gnome",
            "--json",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["success"] is True
    assert payload["installed_count"] == 2
    assert payload["registered_desktops"] == ["gnome"]
    install_root = prefix / "usr/share/backgrounds/universal-wallpaper-installer"
    assert (install_root / "alpha.png").is_file()
    assert (install_root / "nested" / "beta.jpg").is_file()
    assert (
        prefix / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml"
    ).is_file()
    assert _hashes(source) == before

    uninstall = subprocess.run(
        [
            sys.executable,
            "-m",
            "universal_wallpaper_installer",
            "uninstall",
            "--prefix",
            str(prefix),
            "--desktop",
            "gnome",
            "--json",
        ],
        cwd=ROOT,
        env={**env, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert uninstall.returncode == 0, uninstall.stderr
    assert json.loads(uninstall.stdout)["success"] is True
    assert not prefix.exists()
    assert _hashes(source) == before


def test_unix_install_script_dry_run_writes_nothing(tmp_path):
    source = tmp_path / "source"
    _image(source / "alpha.png")
    prefix = tmp_path / "prefix"
    env = {
        **os.environ,
        "PYTHON": _bash_path(Path(sys.executable)) if os.name == "nt" else sys.executable,
    }
    completed = subprocess.run(
        [
            bash_executable(),
            _bash_path(BASH_SCRIPT),
            _bash_path(source),
            "--dry-run",
            "--prefix",
            _bash_path(prefix),
            "--json",
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["dry_run"] is True
    assert not prefix.exists()


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh is not installed")
def test_windows_install_script_parses():
    command = (
        "$tokens = $null; $errors = $null; "
        "[System.Management.Automation.Language.Parser]::ParseFile($env:UWI_SCRIPT, "
        "[ref]$tokens, [ref]$errors) | Out-Null; "
        "if ($errors.Count -gt 0) { "
        "$errors | ForEach-Object { [Console]::Error.WriteLine($_.Message) }; exit 1 }"
    )
    completed = subprocess.run(
        ["pwsh", "-NoProfile", "-Command", command],
        env={**os.environ, "UWI_SCRIPT": str(PS_SCRIPT)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    text = PS_SCRIPT.read_text(encoding="utf-8")
    assert "IsInRole" in text and "Start-Process" in text and "RunAs" in text
    assert "universal_wallpaper_installer" in text
