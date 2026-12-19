from __future__ import annotations

import os
import shutil
from pathlib import Path


def bash_executable() -> str:
    """Return a native Bash executable on Windows instead of the WSL launcher."""
    if os.name != "nt":
        return "bash"

    candidates: list[Path] = []

    git = shutil.which("git")
    if git:
        git_dir = Path(git).resolve()
        candidates.extend(
            [
                git_dir.parent.parent / "bin" / "bash.exe",
                git_dir.parent / "bash.exe",
            ]
        )
        candidates.extend(parent / "bin" / "bash.exe" for parent in git_dir.parents)

    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        program_files = os.environ.get(variable)
        if program_files:
            candidates.append(Path(program_files) / "Git" / "bin" / "bash.exe")

    candidates.append(Path(r"C:\Program Files\Git\bin\bash.exe"))

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    raise RuntimeError("Git Bash is required to run the Unix shell-script tests")
