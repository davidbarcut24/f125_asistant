"""Fixed-size ring buffer for smoothing telemetry values."""

from __future__ import annotations

from collections import deque
from typing import TypeVar

T = TypeVar("T", float, int)


class RingBuffer:
    """Stores up to *size* float values. Reports moving average."""

    def __init__(self, size: int) -> None:
        self._buf: deque[float] = deque(maxlen=size)

    def push(self, value: float) -> None:
        self._buf.append(value)

    def mean(self) -> float:
        if not self._buf:
            return 0.0
        return sum(self._buf) / len(self._buf)

    def __len__(self) -> int:
        return len(self._buf)

    @property
    def full(self) -> bool:
        return len(self._buf) == self._buf.maxlen
