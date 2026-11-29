"""system_clock - the real clock for the clock port: time.monotonic and asyncio.sleep.

Layer:   adapters
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/adapters/test_system_clock.py
"""

import asyncio
import time


class SystemClock:
    """ClockPort over the process clock. Nothing is read when the module is imported (ADR-9)."""

    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds))
