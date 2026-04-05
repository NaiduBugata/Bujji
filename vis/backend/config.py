"""backend/config.py

Central configuration for the FastAPI bridge.

Goal
----
Replicate the behavior of `launcher/server.js` using Python.

Notes
-----
- We intentionally keep the public API stable for the existing frontend:
    GET  /status
    POST /agent/start
- The assistant launch command must remain equivalent to:
    python agent/counselling_main.py --voice --language telugu

This file only defines configuration values; execution logic lives in
`process_manager.py` and `utils/process_utils.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    # Assistant
    assistant_dir: Path = PROJECT_ROOT / "agent"
    assistant_script_path: Path = PROJECT_ROOT / "agent" / "counselling_main.py"
    relay_script_path: Path = PROJECT_ROOT / "backend" / "assistant_relay.py"

    # This is the canonical command (first element may be replaced at runtime
    # with the repo venv python path when available).
    assistant_command: List[str] = (
        "python",
        "agent/counselling_main.py",
        "--voice",
        "--language",
        "telugu",
    )

    # Server
    server_host: str = "127.0.0.1"
    server_port: int = 5055


settings = Settings()
