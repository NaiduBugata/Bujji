"""backend/process_manager.py

Process orchestration for the FastAPI bridge.

New requirement (2026-03): run the assistant *silently in the background*
as a subprocess of the FastAPI backend (no PowerShell window).

Constraints
-----------
- Do NOT modify anything inside `agent/`.
- The frontend continues calling:
    GET  /status
    POST /agent/start

Notes
-----
The assistant (`agent/counselling_main.py`) prints a startup banner and then
immediately calls `ConversationManager.opening_message()` and speaks it. So simply
starting the assistant is sufficient to produce the greeting audio.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, Optional

import psutil

from .conversation_events import reset_events
from .config import settings
from .utils.process_utils import spawn_powershell_new_window


@dataclass(frozen=True)
class Status:
    assistantRunning: bool
    assistantCount: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assistantRunning": self.assistantRunning,
            "assistantCount": self.assistantCount,
        }


ASSISTANT_MARKER = "counselling_main.py"


def _safe_cmdline(proc: psutil.Process) -> str:
    try:
        cmdline = proc.cmdline() or []
        if isinstance(cmdline, list):
            return " ".join(cmdline)
        return str(cmdline)
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return ""
    except Exception:
        return ""


def _find_assistant_processes_pm() -> list[tuple[psutil.Process, str]]:
    """Return assistant processes with their safe cmdline string."""
    found: list[tuple[psutil.Process, str]] = []
    for proc in psutil.process_iter(attrs=["name"]):
        try:
            name = (proc.info.get("name") or "").lower()
        except Exception:
            name = ""
        if "python" not in name:
            continue

        cmd = _safe_cmdline(proc).lower()
        if ASSISTANT_MARKER in cmd:
            found.append((proc, cmd))
    return found


def count_assistant_processes_pm() -> int:
    """Count running assistant processes (by cmdline marker)."""
    return len(_find_assistant_processes_pm())


def is_assistant_running_pm() -> bool:
    return count_assistant_processes_pm() > 0


def _terminate_assistant_processes_pm(processes: list[tuple[psutil.Process, str]]) -> None:
    """Best-effort termination of assistant processes."""
    for proc, _cmd in processes:
        try:
            proc.terminate()
        except Exception:
            pass
    _, alive = psutil.wait_procs([p for p, _ in processes], timeout=2)
    for proc in alive:
        try:
            proc.kill()
        except Exception:
            pass


def _resolve_python_executable(project_root: Path) -> str:
    """Prefer repo-local venv python, else fallback to `python`."""
    venv_py = project_root / ".venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    return "python"


class AssistantManager:
    """Singleton-style manager for a background assistant subprocess."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._stdout_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None
        self._last_output: list[str] = []

    def _drain(self, stream, tag: str) -> None:
        try:
            for line in iter(stream.readline, ""):
                if not line:
                    break
                # Keep a small ring buffer for debugging.
                with self._lock:
                    self._last_output.append(f"[{tag}] {line.rstrip()}" )
                    if len(self._last_output) > 200:
                        self._last_output = self._last_output[-200:]
        except Exception:
            pass

    def running(self) -> bool:
        with self._lock:
            if self._proc is None:
                return False
            return self._proc.poll() is None

    def start(self) -> bool:
        """Start assistant if not already running.

        Returns True if a new process was started, False if it was already running.
        """
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return False

            project_root = settings.assistant_dir.parent
            python_exe = _resolve_python_executable(project_root)

            # Must be equivalent to: python agent/counselling_main.py --voice --language telugu
            cmd = [
                python_exe,
                str(settings.relay_script_path),
                "--voice",
                "--language",
                "telugu",
            ]

            creationflags = 0
            startupinfo = None
            if os.name == "nt":
                creationflags |= subprocess.CREATE_NO_WINDOW
                creationflags |= subprocess.CREATE_NEW_PROCESS_GROUP
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE

            self._proc = subprocess.Popen(
                cmd,
                cwd=str(project_root),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                creationflags=creationflags,
                startupinfo=startupinfo,
            )

            # Drain stdout/stderr to prevent blocking if buffers fill.
            if self._proc.stdout is not None:
                self._stdout_thread = threading.Thread(
                    target=self._drain, args=(self._proc.stdout, "stdout"), daemon=True
                )
                self._stdout_thread.start()
            if self._proc.stderr is not None:
                self._stderr_thread = threading.Thread(
                    target=self._drain, args=(self._proc.stderr, "stderr"), daemon=True
                )
                self._stderr_thread.start()

            return True

    def stop(self) -> None:
        with self._lock:
            if self._proc is None:
                return
            try:
                self._proc.terminate()
            except Exception:
                pass


_assistant_manager = AssistantManager()


def get_status() -> Status:
    # Preserve previous external-process visibility by using psutil count.
    n = count_assistant_processes_pm()
    return Status(assistantRunning=n > 0, assistantCount=n)


_start_lock = threading.Lock()


def start_assistant() -> None:
    """Start the assistant.

    On Windows we intentionally launch an interactive PowerShell window so the
    microphone + voice loop behaves the same way as the legacy launcher.
    """

    with _start_lock:
        existing = _find_assistant_processes_pm()

        # Keep exactly one healthy assistant process; remove stale/duplicates.
        expected_python = str((settings.assistant_dir / ".venv" / "Scripts" / "python.exe")).lower()
        healthy = [item for item in existing if expected_python in item[1]]

        if len(existing) == 1 and len(healthy) == 1:
            return

        if existing:
            _terminate_assistant_processes_pm(existing)

        project_root = settings.assistant_dir.parent
        reset_events()

        if os.name == "nt":
            spawn_powershell_new_window(
                project_root=project_root,
                working_dir=project_root,
                assistant_args=[
                    "backend/assistant_relay.py",
                    "--voice",
                    "--language",
                    "telugu",
                ],
            )
            return

        # Non-Windows fallback: background subprocess manager.
        _assistant_manager.start()
