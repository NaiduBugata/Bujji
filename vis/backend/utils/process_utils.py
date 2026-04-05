"""backend/utils/process_utils.py

Windows-focused process helpers.

Responsibilities
----------------
- Scan running processes using psutil.
- Detect assistant processes by presence of `counselling_main.py` in cmdline.
- Spawn the assistant in a *new PowerShell window*.

This module is intentionally defensive:
- psutil can raise AccessDenied/NoSuchProcess frequently on Windows.
- cmdlines may be None.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Iterable, List, Optional

import psutil


ASSISTANT_MARKER = "counselling_main.py"


def _safe_cmdline(proc: psutil.Process) -> List[str]:
    try:
        cmdline = proc.cmdline()
        return cmdline if isinstance(cmdline, list) else []
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return []
    except Exception:
        return []


def iter_assistant_processes() -> List[psutil.Process]:
    """Return a list of psutil.Process objects matching the assistant marker."""
    matches: List[psutil.Process] = []
    # On Windows, querying cmdline for every process can be slow and in some
    # cases can appear to hang due to protected processes.
    # The assistant is always a Python process, so only inspect Python procs.
    for proc in psutil.process_iter(attrs=["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
        except Exception:
            name = ""

        if "python" not in name:
            continue

        cmdline = _safe_cmdline(proc)
        if not cmdline:
            continue

        joined = " ".join(cmdline).lower()
        if ASSISTANT_MARKER in joined:
            matches.append(proc)
    return matches


def count_assistant_processes() -> int:
    return len(iter_assistant_processes())


def is_assistant_running() -> bool:
    return count_assistant_processes() > 0


def _resolve_python_executable(project_root: Path) -> str:
    """Prefer repo-local venv python (mirrors old Node bridge), else fallback to `python`."""
    venv_py = project_root / ".venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    return "python"


def _ps_single_quote(value: str) -> str:
    """Escape a string for use inside single-quoted PowerShell strings."""
    return value.replace("'", "''")


def spawn_powershell_new_window(
    *,
    project_root: Path,
    working_dir: Path,
    assistant_args: Iterable[str],
) -> None:
    """Spawn the assistant in a new PowerShell console window.

    This replicates the Node bridge behavior:
    - A brand new PowerShell window is opened.
    - The assistant runs interactively and stays open (`-NoExit`).

    Parameters
    ----------
    project_root:
        Repository root path.
    working_dir:
        Directory to `Set-Location` into before executing the command.
    assistant_args:
        Iterable of args like: ["agent/counselling_main.py", "--voice", "--language", "telugu"]

    Notes
    -----
    We run PowerShell with a command that:
      1) cd to working_dir
      2) invoke the preferred python executable

    We use CREATE_NEW_CONSOLE to guarantee a separate window.
    """

    python_exe = _resolve_python_executable(project_root)

    wd_ps = _ps_single_quote(str(working_dir))
    py_ps = _ps_single_quote(python_exe)

    # Build: Set-Location ...; & 'python.exe' arg1 arg2 ...
    arg_list = [str(a) for a in assistant_args]
    # Quote each arg for PowerShell; simplest safe approach: single-quote each.
    arg_ps = " ".join([f"'{_ps_single_quote(a)}'" for a in arg_list])

    ps_command = f"Set-Location -LiteralPath '{wd_ps}'; & '{py_ps}' {arg_ps}"

    creationflags = 0
    if os.name == "nt":
        creationflags |= subprocess.CREATE_NEW_CONSOLE
        creationflags |= subprocess.CREATE_NEW_PROCESS_GROUP

    subprocess.Popen(
        [
            "powershell",
            "-NoExit",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps_command,
        ],
        cwd=str(project_root),
        creationflags=creationflags,
        close_fds=False,
    )
