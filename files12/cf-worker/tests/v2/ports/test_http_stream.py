"""test_http_stream - L1 tests for the streaming HTTP port: the reply value and the protocol check.

Level:   L1
Stage:   V2-03B
"""

import dataclasses
import unittest

from app.v2.ports import http, http_stream
from app.v2.ports.http_stream import HttpStreamPort, StreamEnd


class HasPostStream:
    async def post_stream(self, url, headers, body, timeout, on_line):
        return StreamEnd()


class HttpStreamPortTest(unittest.TestCase):
    def test_stream_end__defaults_mean_no_answer(self):
        end = StreamEnd()
        self.assertEqual((end.status, end.failure, end.body, end.lines, end.stopped), (0, None, None, 0, False))

    def test_stream_end__is_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            StreamEnd().status = 200

    def test_port__a_class_with_post_stream_satisfies_it(self):
        self.assertIsInstance(HasPostStream(), HttpStreamPort)

    def test_port__a_class_without_post_stream_does_not(self):
        self.assertNotIsInstance(object(), HttpStreamPort)

    def test_failure_names__are_the_ones_of_the_plain_http_port(self):
        self.assertEqual(
            (http_stream.FAIL_CONNECT, http_stream.FAIL_TIMEOUT, http_stream.FAIL_NETWORK),
            (http.FAIL_CONNECT, http.FAIL_TIMEOUT, http.FAIL_NETWORK),
        )


if __name__ == "__main__":
    unittest.main()
