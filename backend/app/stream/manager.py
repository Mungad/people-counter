"""
Background video processing loop and WebSocket fan-out.

Architecture:
  1. A daemon thread reads frames from CameraCapture.read().
  2. Each frame is processed by PeopleTracker.process_frame().
  3. Metrics (current + cumulative counts, FPS, status) are updated in memory.
  4. The latest JPEG frame + metrics JSON are pushed to all connected WebSocket clients.

Clients receive a single JSON envelope per tick so the browser can update the
video viewport and analytics cards without polling.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from fastapi import WebSocket

from app.camera.capture import CameraCapture, CameraOpenError
from app.metrics.counters import PeopleCounterMetrics
from app.tracker.people_tracker import PeopleTracker

logger = logging.getLogger(__name__)


class StreamStatus(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"


@dataclass
class StreamState:
    """Shared mutable state guarded by _lock for thread/async safety."""

    status: StreamStatus = StreamStatus.STOPPED
    camera_index: int = 0
    fps: float = 0.0
    error_message: str | None = None
    latest_payload: dict[str, Any] | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class StreamManager:
    """
    Orchestrates camera IO, YOLO tracking, metrics, and WebSocket broadcasting.

    Control commands (start/pause/reset/switch camera) mutate StreamState; the
    processing thread observes those flags on each loop iteration.
    """

    def __init__(self) -> None:
        self.metrics = PeopleCounterMetrics()
        self.state = StreamState()
        self._tracker = PeopleTracker()
        self._camera = CameraCapture()
        self._clients: set[WebSocket] = set()
        self._clients_lock = asyncio.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # not paused initially

    async def register_client(self, websocket: WebSocket) -> None:
        async with self._clients_lock:
            self._clients.add(websocket)

    async def unregister_client(self, websocket: WebSocket) -> None:
        async with self._clients_lock:
            self._clients.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        """Send the latest analytics + frame envelope to every live WebSocket."""
        async with self._clients_lock:
            dead: list[WebSocket] = []
            for ws in self._clients:
                try:
                    await ws.send_json(payload)
                except Exception:  # noqa: BLE001
                    dead.append(ws)
            for ws in dead:
                self._clients.discard(ws)

    def _set_status(self, status: StreamStatus, error: str | None = None) -> None:
        with self._state_lock():
            self.state.status = status
            self.state.error_message = error

    def _state_lock(self):
        return self.state._lock

    def get_public_state(self) -> dict[str, Any]:
        """Snapshot for REST health endpoint and initial UI hydration."""
        metrics = self.metrics.snapshot()
        with self._state_lock():
            return {
                "status": self.state.status.value,
                "camera_index": self.state.camera_index,
                "fps": round(self.state.fps, 1),
                "error_message": self.state.error_message,
                "current_count": metrics["current_count"],
                "cumulative_count": metrics["cumulative_count"],
            }

    def start(self, camera_index: int | None = None) -> None:
        """Start or resume the processing thread."""
        if camera_index is not None:
            with self._state_lock():
                self.state.camera_index = camera_index

        self._pause_event.set()
        self._stop_event.clear()

        if self._thread and self._thread.is_alive():
            with self._state_lock():
                if self.state.status == StreamStatus.PAUSED:
                    self.state.status = StreamStatus.RUNNING
            return

        self._thread = threading.Thread(target=self._processing_loop, daemon=True)
        self._thread.start()

    def pause(self) -> None:
        """Pause frame processing while keeping the worker thread alive."""
        self._pause_event.clear()
        with self._state_lock():
            self.state.status = StreamStatus.PAUSED

    def stop(self) -> None:
        """Stop processing and release camera hardware."""
        self._stop_event.set()
        self._pause_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        self._camera.release()
        with self._state_lock():
            self.state.status = StreamStatus.STOPPED
            self.state.fps = 0.0

    def reset_cumulative(self) -> None:
        """Reset total unique visitor counter to zero."""
        self.metrics.reset_cumulative()

    def switch_camera(self, camera_index: int) -> None:
        """
        Change camera index and restart capture.

        The processing loop detects index changes and re-opens the device safely.
        """
        with self._state_lock():
            self.state.camera_index = camera_index
        self._camera.release()
        self.start()

    def _processing_loop(self) -> None:
        """
        Main capture → track → encode → broadcast loop (runs in a background thread).

        Frame pipeline:
          grab BGR frame → YOLO+ByteTrack → update metrics → JPEG encode →
          schedule WebSocket broadcast on the asyncio event loop.
        """
        self._set_status(StreamStatus.RUNNING)
        frame_times: list[float] = []
        active_index = -1

        while not self._stop_event.is_set():
            if not self._pause_event.is_set():
                time.sleep(0.05)
                continue

            with self._state_lock():
                desired_index = self.state.camera_index

            if not self._camera.is_open or active_index != desired_index:
                try:
                    self._camera.camera_index = desired_index
                    self._camera.open()
                    active_index = desired_index
                    self._set_status(StreamStatus.RUNNING)
                except CameraOpenError as exc:
                    logger.error("Camera initialization failed: %s", exc)
                    self._set_status(StreamStatus.ERROR, str(exc))
                    time.sleep(1.0)
                    continue

            loop_start = time.perf_counter()
            ok, frame = self._camera.read()
            if not ok or frame is None:
                logger.warning("Frame read failed; attempting camera reopen")
                self._camera.release()
                active_index = -1
                time.sleep(0.5)
                continue

            try:
                annotated, track_ids = self._tracker.process_frame(frame)
                self.metrics.update_from_track_ids(track_ids)
                jpeg_bytes = PeopleTracker.encode_frame_jpeg(annotated)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Frame processing error: %s", exc)
                self._set_status(StreamStatus.ERROR, str(exc))
                time.sleep(0.2)
                continue

            frame_times.append(loop_start)
            cutoff = loop_start - 1.0
            frame_times = [t for t in frame_times if t >= cutoff]
            fps = len(frame_times) / 1.0 if frame_times else 0.0

            metrics = self.metrics.snapshot()
            with self._state_lock():
                self.state.fps = fps
                self.state.status = StreamStatus.RUNNING
                self.state.error_message = None

            payload = {
                "type": "frame",
                "status": StreamStatus.RUNNING.value,
                "camera_index": desired_index,
                "fps": round(fps, 1),
                "current_count": metrics["current_count"],
                "cumulative_count": metrics["cumulative_count"],
                "frame": base64.b64encode(jpeg_bytes).decode("ascii"),
            }

            with self._state_lock():
                self.state.latest_payload = payload

            if self._loop and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self.broadcast(payload), self._loop)

            # Yield briefly so CPU is not pegged at 100% on idle systems.
            elapsed = time.perf_counter() - loop_start
            if elapsed < 0.01:
                time.sleep(0.01)

        self._camera.release()
        self._set_status(StreamStatus.STOPPED)

    def attach_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Called once at FastAPI startup so the worker can schedule broadcasts."""
        self._loop = loop
