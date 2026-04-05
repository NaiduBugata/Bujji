"""backend/main.py

FastAPI replacement for the legacy Node bridge.

Run
---
    uvicorn backend.main:app --host 127.0.0.1 --port 5055

This server is intentionally tiny:
- Only two endpoints: /status and /agent/start
- Starts the existing Python assistant in a separate PowerShell window
- Uses psutil for process detection

We do not modify:
- `agent/` (assistant)
- `client/` (frontend)

So behavior remains identical from the kiosk UI perspective.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routes.agent_routes import router as agent_router


app = FastAPI(title="VIS Bridge (FastAPI)")

# Mirror the Node bridge permissive CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(agent_router)
