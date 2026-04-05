from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from uuid import uuid4


_EVENTS_PATH = Path(tempfile.gettempdir()) / "vignan_conversation_events.jsonl"
_DEFAULT_STATUS = "🎤 Listening"


def events_path() -> Path:
    _EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not _EVENTS_PATH.exists():
        _EVENTS_PATH.touch()
    return _EVENTS_PATH


def reset_events() -> None:
    events_path().write_text("", encoding="utf-8")


def append_message(role: str, text: str) -> Dict[str, Any] | None:
    clean_text = _clean_text(text)
    if not clean_text:
        return None
    return _append_event({
        "type": "message",
        "role": role,
        "text": clean_text,
    })


def append_status(status: str) -> Dict[str, Any] | None:
    clean_status = (status or "").strip()
    if not clean_status:
        return None
    return _append_event({
        "type": "status",
        "status": clean_status,
    })


def append_aux_event(payload: Dict[str, Any]) -> Dict[str, Any] | None:
    event_type = str((payload or {}).get("type") or "").strip()
    if not event_type:
        return None
    clean_payload = {key: value for key, value in (payload or {}).items() if value is not None}
    clean_payload["type"] = event_type
    return _append_event(clean_payload)


def read_events() -> List[Dict[str, Any]]:
    path = events_path()
    items: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            items.append(payload)
    return items


def read_messages() -> List[Dict[str, Any]]:
    return [
        event
        for event in read_events()
        if event.get("type") == "message" and event.get("text")
    ]


def latest_status() -> str:
    for event in reversed(read_events()):
        if event.get("type") == "status" and event.get("status"):
            return str(event["status"])
    return _DEFAULT_STATUS


def _append_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    event = {
        "id": uuid4().hex,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    with events_path().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        handle.flush()
    return event


def _clean_text(text: str) -> str:
    clean = "\n".join(part.strip() for part in str(text or "").splitlines()).strip()
    return clean