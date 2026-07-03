"""
Webcam capture with resilient initialization.

Frames are grabbed with OpenCV VideoCapture. If the default backend fails,
the module iterates camera indices (0, 1, 2) and alternative backends
(V4L2 on Linux, DSHOW on Windows, AVFoundation on macOS) until a stream opens.
Hardware is always released via release() / context manager exit.
"""

from __future__ import annotations

import logging
import platform
import sys
from typing import Iterator

import cv2
import numpy as np

logger = logging.getLogger(__name__)

PERSON_CLASS_ID = 0
DEFAULT_CAMERA_INDICES = (0, 1, 2)


class CameraOpenError(RuntimeError):
    """Raised when no camera index/backend combination can be opened."""


def _platform_backends() -> list[int | None]:
    """
    Return an ordered list of OpenCV capture backends to try on this OS.

    None lets OpenCV pick its default first; platform-specific backends follow.
    """
    system = platform.system()
    if system == "Windows":
        return [None, cv2.CAP_DSHOW, cv2.CAP_MSMF]
    if system == "Darwin":
        return [None, cv2.CAP_AVFOUNDATION]
    # Linux and other Unix-like systems
    return [None, cv2.CAP_V4L2]


class CameraCapture:
    """
    Thread-unsafe single-camera reader.

    Usage:
        cam = CameraCapture(camera_index=0)
        cam.open()
        ok, frame = cam.read()
        cam.release()
    """

    def __init__(self, camera_index: int = 0) -> None:
        self.camera_index = camera_index
        self._cap: cv2.VideoCapture | None = None
        self._is_open = False

    @property
    def is_open(self) -> bool:
        return self._is_open and self._cap is not None and self._cap.isOpened()

    def open(self, indices: tuple[int, ...] | None = None) -> None:
        """
        Attempt to open a camera stream.

        Tries the requested index first, then falls back across indices 0–2
        and multiple VideoCapture backends until one succeeds.
        """
        self.release()
        candidates = [self.camera_index]
        for idx in indices or DEFAULT_CAMERA_INDICES:
            if idx not in candidates:
                candidates.append(idx)

        last_error: Exception | None = None
        for index in candidates:
            for backend in _platform_backends():
                try:
                    cap = (
                        cv2.VideoCapture(index)
                        if backend is None
                        else cv2.VideoCapture(index, backend)
                    )
                    if cap.isOpened():
                        # Warm-up read confirms the device actually delivers frames.
                        ok, _ = cap.read()
                        if ok:
                            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                            cap.set(cv2.CAP_PROP_FPS, 30)
                            self._cap = cap
                            self.camera_index = index
                            self._is_open = True
                            backend_name = backend if backend is not None else "default"
                            logger.info(
                                "Camera opened: index=%s backend=%s",
                                index,
                                backend_name,
                            )
                            return
                        cap.release()
                except Exception as exc:  # noqa: BLE001 — collect and continue fallback
                    last_error = exc
                    logger.warning(
                        "Camera open failed index=%s backend=%s: %s",
                        index,
                        backend,
                        exc,
                    )

        raise CameraOpenError(
            f"Unable to open any camera among indices {candidates}. "
            f"Last error: {last_error}"
        )

    def read(self) -> tuple[bool, np.ndarray | None]:
        """Grab the next BGR frame from the active camera."""
        if not self.is_open or self._cap is None:
            return False, None
        return self._cap.read()

    def release(self) -> None:
        """Safely release camera hardware so other processes can use it."""
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None
                self._is_open = False
                logger.info("Camera released (index=%s)", self.camera_index)

    def __enter__(self) -> CameraCapture:
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()

    def __del__(self) -> None:
        self.release()


def iter_frames(camera: CameraCapture) -> Iterator[np.ndarray]:
    """
    Generator that yields consecutive frames until read() fails or camera closes.

    Intended for offline/testing loops; the live service uses CameraCapture.read()
    inside its own asyncio-friendly processing thread.
    """
    while camera.is_open:
        ok, frame = camera.read()
        if not ok or frame is None:
            break
        yield frame
