"""test_http_stream_httpx_real - L2 tests: the streaming adapter against real httpx and MockTransport (skipped without httpx).

Level:   L2
Stage:   V2-03B
"""

import asyncio
import unittest

from app.v2.adapters.http_stream_httpx import HttpxStreamClient
from app.v2.ports.http_stream import FAIL_CONNECT, FAIL_TIMEOUT

try:
    import httpx
except ImportError:  # L2 needs the real library; L1 covers the logic with a fake
    httpx = None


async def post(handler, timeout=5.0, stop_on=None):
    seen = []

    def sink(line):
        seen.append(line)
        return line == stop_on

    client = HttpxStreamClient(httpx.MockTransport(handler))
    return await client.post_stream("https://openrouter.test/chat", {"Authorization": "x"}, {"stream": True}, timeout, sink), seen


@unittest.skipIf(httpx is None, "httpx is not installed")
class RealHttpxStreamTest(unittest.IsolatedAsyncioTestCase):
    async def test_post_stream__arabic_lines_come_through_even_when_a_chunk_splits_a_character(self):
        data = "data: أهلاً بك\n\ndata: [DONE]\n\n".encode("utf-8")

        async def parts():
            yield data[:9]  # cuts inside the first Arabic letter
            yield data[9:]

        end, seen = await post(lambda request: httpx.Response(200, headers={"x-generation-id": "gen-real"}, content=parts()))
        self.assertEqual([line for line in seen if line], ["data: أهلاً بك", "data: [DONE]"])
        self.assertEqual((end.status, end.failure, end.generation_id), (200, None, "gen-real"))

    async def test_post_stream__a_sink_that_says_stop_ends_the_stream(self):
        end, seen = await post(lambda request: httpx.Response(200, content=b"data: a\n\ndata: [DONE]\n\ndata: late\n\n"), stop_on="data: [DONE]")
        self.assertEqual((end.stopped, "data: late" in seen), (True, False))

    async def test_post_stream__an_error_status_returns_its_json_body(self):
        end, seen = await post(lambda request: httpx.Response(429, json={"error": {"code": 429, "message": "slow"}}))
        self.assertEqual((end.status, end.body["error"]["code"], seen), (429, 429, []))

    async def test_post_stream__the_request_carries_json_and_headers(self):
        captured = {}

        def handler(request):
            captured.update(method=request.method, auth=request.headers["authorization"], body=request.content)
            return httpx.Response(200, content=b"data: [DONE]\n\n")

        await post(handler)
        self.assertEqual((captured["method"], captured["auth"], b'"stream"' in captured["body"]), ("POST", "x", True))

    async def test_post_stream__a_connect_error_is_named_connect(self):
        def handler(request):
            raise httpx.ConnectError("refused")

        end, _ = await post(handler)
        self.assertEqual((end.status, end.failure), (0, FAIL_CONNECT))

    async def test_post_stream__the_total_deadline_cuts_a_stream_that_trickles(self):
        async def slow():
            yield b"data: first\n\n"
            await asyncio.sleep(5)
            yield b"data: second\n\n"

        end, seen = await post(lambda request: httpx.Response(200, content=slow()), timeout=0.3)
        self.assertEqual((end.status, end.failure), (200, FAIL_TIMEOUT))
        self.assertIn("data: first", seen)
        self.assertNotIn("data: second", seen)


if __name__ == "__main__":
    unittest.main()
