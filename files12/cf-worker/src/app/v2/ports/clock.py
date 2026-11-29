"""clock - the clock port: a monotonic time reading and an async sleep.

Layer:   ports
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/ports/test_clock.py
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class ClockPort(Protocol):
    def monotonic(self) -> float:
        """Seconds on a clock that only moves forward. Only the difference between two readings means anything."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Wait `seconds` without blocking the event loop."""
        ...
