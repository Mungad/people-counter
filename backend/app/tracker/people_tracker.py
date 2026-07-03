"""
YOLO person detection + ByteTrack multi-object tracking.

Each incoming BGR frame is passed through Ultralytics model.track() with:
  - classes=[0] to restrict detections to the COCO "person" class
  - persist=True so ByteTrack IDs remain stable across frames
  - tracker="bytetrack.yaml" for the association algorithm

Annotated frames (boxes + track IDs) are returned as JPEG-ready numpy arrays
alongside the list of active track IDs for metrics updates.
"""

from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from app.camera.capture import PERSON_CLASS_ID

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]
TRACKER_CONFIG = str(BACKEND_DIR / "bytetrack.yaml")
MODEL_CANDIDATES = ("yolo11n.pt", "yolov8n.pt")


class PeopleTracker:
    """Wraps Ultralytics YOLO tracking for person-only counting."""

    def __init__(self) -> None:
        self.model = self._load_model()
        self._tracker_config = TRACKER_CONFIG

    @staticmethod
    def _load_model() -> YOLO:
        """
        Load the smallest available YOLO checkpoint for real-time performance.

        Prefers yolo11n.pt and falls back to yolov8n.pt; Ultralytics downloads
        weights automatically on first use if they are not present locally.
        """
        last_error: Exception | None = None
        for weights in MODEL_CANDIDATES:
            try:
                model = YOLO(weights)
                logger.info("Loaded YOLO weights: %s", weights)
                return model
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning("Failed to load %s: %s", weights, exc)
        raise RuntimeError(f"Could not load YOLO model. Last error: {last_error}")

    def process_frame(self, frame: np.ndarray) -> tuple[np.ndarray, list[int]]:
        """
        Run detection + ByteTrack on one frame.

        Steps:
          1. model.track() runs YOLO inference and ByteTrack association.
          2. Only class 0 (person) boxes are kept.
          3. Active track IDs are extracted from result.boxes.id.
          4. result.plot() renders boxes and IDs onto a copy of the frame.

        Returns:
            annotated_frame: BGR image with overlays drawn by Ultralytics.
            track_ids: list of integer IDs currently visible in the frame.
        """
        results = self.model.track(
            source=frame,
            persist=True,
            tracker=self._tracker_config,
            classes=[PERSON_CLASS_ID],
            verbose=False,
        )

        track_ids: list[int] = []
        annotated = frame.copy()

        if results:
            result = results[0]
            if result.boxes is not None and result.boxes.id is not None:
                track_ids = [int(tid) for tid in result.boxes.id.tolist()]
            annotated = result.plot()

        return annotated, track_ids

    @staticmethod
    def encode_frame_jpeg(frame: np.ndarray, quality: int = 80) -> bytes:
        """
        Compress an annotated BGR frame to JPEG bytes for WebSocket transport.

        The frontend receives base64-encoded JPEG to minimize payload size while
        keeping latency low compared to raw RGB buffers.
        """
        ok, buffer = cv2.imencode(
            ".jpg",
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), quality],
        )
        if not ok:
            raise RuntimeError("Failed to encode frame as JPEG")
        return buffer.tobytes()
