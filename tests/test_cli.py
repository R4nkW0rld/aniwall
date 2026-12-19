from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from universal_wallpaper_installer.cli import main


def _image(path: Path, color=(10, 20, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (640, 360), color).save(path)
    return path


def _prefix_args(prefix: Path):
    return [
        "--prefix",
        str(prefix),
        "--desktop",
        "gnome",
    ]


def test_platform_json(capsys):
    # --json is accepted on the top-level parser for this subcommand.
    code = main(["platform", "--json", "--prefix", "/tmp/uwi-platform-test"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["platform"] in {"linux", "windows", "macos"}
    assert "install_root" in data


def test_scan_json_reports_collection(tmp_path, capsys):
    _image(tmp_path / "a.png")
    _image(tmp_path / "sub" / "b.jpg")
    (tmp_path / "broken.png").write_bytes(b"bad")
    code = main(["scan", str(tmp_path), "--json", "--perceptual"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total"] == 2
    assert data["formats"] == {"JPEG": 1, "PNG": 1}
    assert len(data["issues"]) == 1


def test_install_status_verify_uninstall_cli(tmp_path, capsys):
    source = tmp_path / "source"
    _image(source / "a.png")
    _image(source / "sub" / "b.jpg", color=(100, 20, 30))
    prefix = tmp_path / "prefix"
    common = _prefix_args(prefix)

    code = main(["install", str(source), "--all", "--json", *common])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert code == 0, data
    assert data["success"] is True
    assert data["installed_count"] == 2
    assert data["registered_desktops"] == ["gnome"]
    root = prefix / "usr/share/backgrounds/universal-wallpaper-installer"
    assert (root / "sub" / "b.jpg").exists()
    xml = prefix / "usr/share/gnome-background-properties/universal-wallpaper-installer.xml"
    assert xml.exists()

    code = main(["status", "--json", *common])
    status = json.loads(capsys.readouterr().out)
    assert code == 0
    assert status["installed_count"] == 2
    assert status["source_root"] == str(source.resolve())
    assert status["install_root"] == str(root)
    assert status["backend"] == "linux-gnome"

    code = main(["verify", "--json", *common])
    verify = json.loads(capsys.readouterr().out)
    assert code == 0 and verify["ok"] is True

    code = main(["uninstall", "--json", *common])
    removed = json.loads(capsys.readouterr().out)
    assert code == 0, removed
    assert removed["success"] is True
    assert not root.exists()
    assert not xml.exists()
    assert (source / "a.png").exists()

    code = main(["verify", "--json", *common])
    assert code != 0
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_install_selection_file_and_result_progress_files(tmp_path, capsys):
    source = tmp_path / "source"
    _image(source / "a.png")
    _image(source / "b.png", color=(90, 90, 90))
    prefix = tmp_path / "prefix"
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps(["b.png"]))
    result_file = tmp_path / "result.json"
    progress_file = tmp_path / "progress.jsonl"

    code = main(
        [
            "install",
            str(source),
            "--selection-file",
            str(selection),
            "--result-file",
            str(result_file),
            "--progress-file",
            str(progress_file),
            "--elevated",
            "--json",
            *_prefix_args(prefix),
        ]
    )
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert result_file.exists()
    assert json.loads(result_file.read_text())["installed_count"] == 1
    lines = progress_file.read_text().strip().splitlines()
    assert lines
    assert json.loads(lines[-1])["phase"] == "complete"
    root = prefix / "usr/share/backgrounds/universal-wallpaper-installer"
    assert (root / "b.png").exists()
    assert not (root / "a.png").exists()


def test_install_dry_run_no_writes(tmp_path, capsys):
    source = tmp_path / "source"
    _image(source / "a.png")
    prefix = tmp_path / "prefix"
    code = main(["install", str(source), "--all", "--dry-run", "--json", *_prefix_args(prefix)])
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["dry_run"] is True
    assert not prefix.exists()


def test_scan_missing_source_exit_code(tmp_path, capsys):
    code = main(["scan", str(tmp_path / "missing"), "--json"])
    assert code != 0
    payload = json.loads(capsys.readouterr().out)
    assert "error" in payload


def test_gui_command_accepts_source_and_prefix(tmp_path, monkeypatch):
    import universal_wallpaper_installer.gui as gui

    called = {}

    def fake_run_gui(**kwargs):
        called.update(kwargs)
        return 0

    monkeypatch.setattr(gui, "run_gui", fake_run_gui)
    assert main(["gui", str(tmp_path), "--prefix", str(tmp_path / "p")]) == 0
    assert called["source"] == str(tmp_path)
    assert called["prefix"] == str(tmp_path / "p")
