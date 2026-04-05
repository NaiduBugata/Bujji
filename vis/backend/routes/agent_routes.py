"""backend/routes/agent_routes.py

HTTP routes that replicate the Node bridge API:
- GET  /status
- POST /agent/start

Frontend compatibility:
- The frontend calls `POST http://localhost:5055/agent/start`.
- It may call `GET  http://localhost:5055/status`.

We keep responses JSON and CORS-friendly.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter
from fastapi import Request
from fastapi.responses import StreamingResponse

from ..conversation_events import events_path, latest_status, read_events, read_messages
from ..process_manager import get_status, start_assistant


router = APIRouter()


@router.get("/status")
def status():
    return get_status().to_dict()


@router.post("/agent/start")
def agent_start():
    st = get_status().to_dict()

    if st["assistantRunning"]:
        # Already running: return current status
        return st

    # Not running: spawn and return started=true
    start_assistant()

    # Match required response shape.
    return {"started": True}


@router.get("/api/conversation-history")
def conversation_history():
    return {
        "messages": read_messages(),
        "voiceStatus": latest_status(),
    }


@router.get("/api/conversation-stream")
async def conversation_stream(request: Request):
    async def event_generator():
        read_offset = 0

        while True:
            if await request.is_disconnected():
                break

            path = events_path()
            try:
                file_size = path.stat().st_size
            except OSError:
                file_size = 0

            if file_size < read_offset:
                # Event log was reset/truncated; restart from beginning.
                read_offset = 0

            new_events = []
            with path.open("r", encoding="utf-8") as handle:
                handle.seek(read_offset)
                for raw_line in handle:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        payload = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(payload, dict):
                        new_events.append(payload)
                read_offset = handle.tell()

            if new_events:
                for event in new_events:
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            else:
                yield ": keep-alive\n\n"

            await asyncio.sleep(0.2)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
