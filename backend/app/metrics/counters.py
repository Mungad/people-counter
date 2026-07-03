"""
In-memory people counting metrics.

Two distinct counters are maintained:
  1. current_count  — unique tracking IDs visible in the latest processed frame.
  2. cumulative_count — total unique tracking IDs seen since session start (or last reset).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class PeopleCounterMetrics:
    """Thread-safe store for live and cumulative headcount."""

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _seen_ids: set[int] = field(default_factory=set, repr=False)
    current_count: int = 0
    cumulative_count: int = 0

    def update_from_track_ids(self, track_ids: list[int]) -> None:
        """
        Refresh metrics from the active ByteTrack IDs in the current frame.

        - current_count mirrors the number of unique IDs in *track_ids*.
        - cumulative_count grows whenever a new ID appears for the first time
          in this session.
        """
        unique_ids = set(track_ids)
        with self._lock:
            self.current_count = len(unique_ids)
            new_ids = unique_ids - self._seen_ids
            if new_ids:
                self._seen_ids.update(new_ids)
                self.cumulative_count = len(self._seen_ids)

    def reset_cumulative(self) -> None:
        """Clear historical visitor count and start a fresh session."""
        with self._lock:
            self._seen_ids.clear()
            self.cumulative_count = 0

    def snapshot(self) -> dict[str, int]:
        """Return a JSON-serializable copy of both counters."""
        with self._lock:
            return {
                "current_count": self.current_count,
                "cumulative_count": self.cumulative_count,
            }
