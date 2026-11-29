"""test_clock - the clock port: the real clock and the hand-moved fake both satisfy it, and the fake behaves.

Level:   L1
Stage:   V2-03A
"""

import unittest

from app.v2.adapters.system_clock import SystemClock
from app.v2.ports.clock import ClockPort
from v2_outbound_fakes import FakeClock


class ClockPortTest(unittest.IsolatedAsyncioTestCase):
    def test_clock__the_real_clock_and_the_fake_satisfy_the_port(self):
        self.assertIsInstance(SystemClock(), ClockPort)
        self.assertIsInstance(FakeClock(), ClockPort)
        self.assertNotIsInstance(object(), ClockPort)

    async def test_clock__the_fake_sleep_moves_time_and_remembers_the_pause(self):
        clock = FakeClock(start=10.0)
        await clock.sleep(0.5)
        await clock.sleep(1.0)
        self.assertEqual(clock.slept, [0.5, 1.0])
        self.assertEqual(clock.monotonic(), 11.5)

    def test_clock__the_fake_only_moves_when_told_to(self):
        clock = FakeClock(start=5.0)
        self.assertEqual(clock.monotonic(), clock.monotonic())
        clock.advance(2.5)
        self.assertEqual(clock.monotonic(), 7.5)


if __name__ == "__main__":
    unittest.main()
