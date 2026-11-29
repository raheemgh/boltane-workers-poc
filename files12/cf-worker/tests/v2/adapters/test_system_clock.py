"""test_system_clock - the real clock adapter: it reads time.monotonic and waits with asyncio.sleep, never negative.

Level:   L1
Stage:   V2-03A
"""

import unittest
from unittest import mock

from app.v2.adapters import system_clock
from app.v2.adapters.system_clock import SystemClock


class SystemClockTest(unittest.IsolatedAsyncioTestCase):
    def test_system_clock__monotonic_reads_the_process_clock(self):
        with mock.patch.object(system_clock.time, "monotonic", return_value=42.5):
            self.assertEqual(SystemClock().monotonic(), 42.5)

    def test_system_clock__monotonic_never_goes_back(self):
        clock = SystemClock()
        first = clock.monotonic()
        self.assertIsInstance(first, float)
        self.assertGreaterEqual(clock.monotonic(), first)

    async def test_system_clock__sleep_hands_the_wait_to_asyncio(self):
        waits = []

        async def record(seconds):
            waits.append(seconds)

        with mock.patch.object(system_clock.asyncio, "sleep", new=record):
            await SystemClock().sleep(2.5)
        self.assertEqual(waits, [2.5])

    async def test_system_clock__a_negative_wait_becomes_zero(self):
        waits = []

        async def record(seconds):
            waits.append(seconds)

        with mock.patch.object(system_clock.asyncio, "sleep", new=record):
            await SystemClock().sleep(-3.0)
        self.assertEqual(waits, [0.0])


if __name__ == "__main__":
    unittest.main()
