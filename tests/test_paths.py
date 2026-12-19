from __future__ import annotations

import pytest
import os
import stat

from universal_wallpaper_installer.core.paths import (
    atomic_write_bytes,
    atomic_write_text,
    is_within,
    safe_join,
)


def test_safe_join_accepts_relative_path(tmp_path):
    assert safe_join(tmp_path, "cars/cyberpunk.png") == tmp_path / "cars" / "cyberpunk.png"


@pytest.mark.parametrize(
    "relative",
    [
        "",
        ".",
        "../escape.png",
        "cars/../../escape.png",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "C:\\Windows\\win.ini",
        "a/\x00b.png",
    ],
)
def test_safe_join_rejects_unsafe_paths(tmp_path, relative):
    with pytest.raises(ValueError):
        safe_join(tmp_path, relative)


def test_safe_join_rejects_symlink_escape(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        safe_join(root, "link/escape.png")


def test_is_within(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    child = root / "a" / "b.png"
    assert is_within(child, root)
    assert not is_within(tmp_path / "other.png", root)
    assert not is_within(root, root)


def test_atomic_write_replaces_content_and_leaves_no_temp(tmp_path):
    target = tmp_path / "dir" / "file.txt"
    atomic_write_text(target, "first")
    atomic_write_text(target, "second")
    assert target.read_text() == "second"
    assert sorted(p.name for p in target.parent.iterdir()) == ["file.txt"]


def test_atomic_write_bytes_permissions(tmp_path):
    target = tmp_path / "file.bin"
    atomic_write_bytes(target, b"abc", mode=0o644)
    assert target.read_bytes() == b"abc"
    if os.name == "nt":
        assert target.stat().st_mode & stat.S_IWRITE
    else:
        assert target.stat().st_mode & 0o777 == 0o644
