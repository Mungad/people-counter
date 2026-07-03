"""
FastAPI application entry point.

HTTP routes expose health/state and control actions; the /ws/stream WebSocket
delivers real-time annotated frames and analytics to the React dashboard.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.stream.manager import StreamManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

stream_manager = StreamManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Attach asyncio loop to StreamManager and ensure camera release on shutdown."""
    loop = asyncio.get_running_loop()
    stream_manager.attach_event_loop(loop)
    yield
    stream_manager.stop()


app = FastAPI(
    title="People Counter API",
    description="Real-time YOLO + ByteTrack people counting service",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ControlResponse(BaseModel):
    ok: bool
    state: dict


class CameraSelectRequest(BaseModel):
    camera_index: int = Field(ge=0, le=2)


class CommandRequest(BaseModel):
    action: str


@app.get("/api/health")
async def health() -> dict:
    """Lightweight liveness probe."""
    return {"ok": True}


@app.get("/api/state", response_model=ControlResponse)
async def get_state() -> ControlResponse:
    """Return current stream status, FPS, and counter values."""
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


class StartRequest(BaseModel):
    camera_index: int | None = Field(default=None, ge=0, le=2)


@app.post("/api/control/start", response_model=ControlResponse)
async def start_stream(body: StartRequest | None = None) -> ControlResponse:
    """
    Start or resume live camera processing.

    Optionally accepts a camera_index (0–2) before opening the device.
    """
    index = body.camera_index if body else None
    stream_manager.start(camera_index=index)
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


@app.post("/api/control/pause", response_model=ControlResponse)
async def pause_stream() -> ControlResponse:
    """Pause processing while keeping the session alive."""
    stream_manager.pause()
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


@app.post("/api/control/stop", response_model=ControlResponse)
async def stop_stream() -> ControlResponse:
    """Stop the worker thread and release the webcam."""
    stream_manager.stop()
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


@app.post("/api/control/reset", response_model=ControlResponse)
async def reset_counters() -> ControlResponse:
    """Reset cumulative unique visitor count to zero."""
    stream_manager.reset_cumulative()
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


@app.post("/api/control/camera", response_model=ControlResponse)
async def select_camera(body: CameraSelectRequest) -> ControlResponse:
    """Switch to a different camera index (0, 1, or 2)."""
    stream_manager.switch_camera(body.camera_index)
    return ControlResponse(ok=True, state=stream_manager.get_public_state())


@app.websocket("/ws/stream")
async def websocket_stream(websocket: WebSocket) -> None:
    """
    Real-time analytics + annotated video stream.

    Each message is JSON:
      {
        "type": "frame",
        "status": "running",
        "camera_index": 0,
        "fps": 28.4,
        "current_count": 3,
        "cumulative_count": 12,
        "frame": "<base64 JPEG of annotated frame>"
      }

    The browser paints the JPEG into an <img> element and updates stat cards
    from the numeric fields — no separate SSE channel is required.
    """
    await websocket.accept()
    await stream_manager.register_client(websocket)
    logger.info("WebSocket client connected")

    # Push the most recent frame immediately so the UI is not blank on connect.
    with stream_manager.state._lock:
        cached = stream_manager.state.latest_payload
    if cached:
        await websocket.send_json(cached)
    else:
        await websocket.send_json(
            {
                "type": "state",
                **stream_manager.get_public_state(),
                "frame": None,
            }
        )

    try:
        while True:
            # Control messages from the frontend (optional path alongside REST).
            message = await websocket.receive_json()
            action = message.get("action")
            if action == "start":
                stream_manager.start(camera_index=message.get("camera_index"))
            elif action == "pause":
                stream_manager.pause()
            elif action == "stop":
                stream_manager.stop()
            elif action == "reset":
                stream_manager.reset_cumulative()
            elif action == "camera":
                idx = message.get("camera_index", 0)
                stream_manager.switch_camera(int(idx))
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    finally:
        await stream_manager.unregister_client(websocket)
