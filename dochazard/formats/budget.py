from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from dochazard.formats.base import FormatInspectionError

__all__ = ["InspectionBudget", "InspectionTimeout"]


class InspectionTimeout(FormatInspectionError):
    pass


@dataclass(slots=True)
class InspectionBudget:
    seconds: float
    clock: Callable[[], float] = time.monotonic
    _started: float = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if isinstance(self.seconds, bool) or not isinstance(self.seconds, (int, float)):
            raise TypeError("seconds must be a number")
        if self.seconds <= 0:
            raise ValueError("seconds must be positive")
        self._started = self.clock()

    @property
    def elapsed(self) -> float:
        return max(self.clock() - self._started, 0.0)

    @property
    def remaining(self) -> float:
        return max(float(self.seconds) - self.elapsed, 0.0)

    @property
    def expired(self) -> bool:
        return self.elapsed >= float(self.seconds)

    def check(self) -> None:
        if self.expired:
            raise InspectionTimeout(f"inspection exceeded {self.seconds} seconds")
