"""test_http_stream_httpx - L1 tests for the streaming adapter with a fake httpx module (no network, no waiting).

Level:   L1
Stage:   V2-03B
"""

import asyncio
import sys
import types
import unittest
from unittest import mock

from app.v2.adapters.http_stream_httpx import HttpxStreamClient
from app.v2.ports.http_stream import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT, HttpStreamPort


class HTTPError(Exception): ...
class TransportError(HTTPError): ...
class TimeoutException(TransportError): ...
class ConnectTimeout(TimeoutException): ...
class ReadTimeout(TimeoutException): ...
class NetworkError(TransportError): ...
class ConnectError(NetworkError): ...
class ReadError(NetworkError): ...
class RemoteProtocolError(TransportError): ...


class FakeResponse:
    def __init__(self, script, record):
        self.status_code = script.get("status", 200)
        self.headers = script.get("headers", {})
        self._script, self._record = script, record

    async def aread(self):
        return self._script.get("body", b"")

    async def aiter_lines(self):
        for number, line in enumerate(self._script.get("lines", [])):
            if number == self._script.get("raise_after", -1):
                raise self._script["raise_in_stream"]
            self._record["yielded"] += 1
            yield line
        if self._script.get("stall"):
            await asyncio.sleep(3600)


class FakeStream:
    def __init__(self, script, record):
        self._script, self._record = script, record

    async def __aenter__(self):
        if "raise_on_open" in self._script:
            raise self._script["raise_on_open"]
        return FakeResponse(self._script, self._record)

    async def __aexit__(self, *exc):
        self._record["closed"] += 1
        return False


def fake_httpx(script, record):
    module = types.ModuleType("httpx")
    for cls in (HTTPError, TransportError, TimeoutException, ConnectTimeout, ReadTimeout, NetworkError, ConnectError,
                ReadError, RemoteProtocolError):
        setattr(module, cls.__name__, cls)
    module.Timeout = lambda value: ("timeout", value)

    class AsyncClient:
        def __init__(self, timeout=None, transport=None):
            record["clients"].append({"timeout": timeout, "transport": transport})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def stream(self, method, url, headers=None, json=None):
            record["requests"].append({"method": method, "url": url, "headers": headers, "json": json})
            return FakeStream(script, record)

    module.AsyncClient = AsyncClient
    return module


async def run(script, timeout=5.0, sink=None, transport=None):
    record = {"clients": [], "requests": [], "yielded": 0, "closed": 0}
    seen = []
    on_line = sink or (lambda line: seen.append(line) or False)
    with mock.patch.dict(sys.modules, {"httpx": fake_httpx(script, record)}):
        end = await HttpxStreamClient(transport).post_stream("https://x/y", {"A": "b"}, {"k": 1}, timeout, on_line)
    return end, seen, record


class HttpxStreamClientTest(unittest.IsolatedAsyncioTestCase):
    async def test_client__satisfies_the_port(self):
        self.assertIsInstance(HttpxStreamClient(), HttpStreamPort)

    async def test_post_stream__lines_reach_the_sink_in_order_and_the_end_counts_them(self):
        end, seen, _ = await run({"lines": ["a", "", "b"], "headers": {"x-generation-id": "gen-9"}})
        self.assertEqual((seen, end.status, end.failure, end.lines, end.stopped, end.generation_id), (["a", "", "b"], 200, None, 3, False, "gen-9"))

    async def test_post_stream__the_request_is_a_json_post_with_the_given_headers_and_timeout(self):
        _, _, record = await run({"lines": []}, timeout=7.5, transport="T")
        self.assertEqual(record["requests"], [{"method": "POST", "url": "https://x/y", "headers": {"A": "b"}, "json": {"k": 1}}])
        self.assertEqual(record["clients"], [{"timeout": ("timeout", 7.5), "transport": "T"}])

    async def test_post_stream__every_call_makes_a_new_client(self):
        record = {"clients": [], "requests": [], "yielded": 0, "closed": 0}
        with mock.patch.dict(sys.modules, {"httpx": fake_httpx({"lines": []}, record)}):
            client = HttpxStreamClient()
            for _ in range(2):
                await client.post_stream("u", {}, {}, 1.0, lambda line: False)
        self.assertEqual(len(record["clients"]), 2)

    async def test_post_stream__a_sink_that_says_stop_ends_reading_and_closes_the_connection(self):
        end, _, record = await run({"lines": ["a", "STOP", "c", "d"]}, sink=lambda line: line == "STOP")
        self.assertEqual((end.stopped, end.lines, record["yielded"], record["closed"]), (True, 2, 2, 1))

    async def test_post_stream__an_error_status_returns_the_parsed_body_and_reads_no_lines(self):
        end, seen, _ = await run({"status": 429, "body": b'{"error": {"code": 429}}', "lines": ["never"]})
        self.assertEqual((end.status, end.body, end.lines, seen, end.failure), (429, {"error": {"code": 429}}, 0, [], None))

    async def test_post_stream__an_error_body_that_is_not_json_gives_none(self):
        end, _, _ = await run({"status": 502, "body": b"<html>Bad gateway</html>"})
        self.assertEqual((end.status, end.body), (502, None))

    async def test_post_stream__connect_failures_are_named_connect(self):
        for exc in (ConnectError("x"), ConnectTimeout("x")):
            end, _, _ = await run({"raise_on_open": exc})
            self.assertEqual((end.status, end.failure), (0, FAIL_CONNECT), exc)

    async def test_post_stream__a_read_timeout_is_named_timeout(self):
        end, _, _ = await run({"raise_on_open": ReadTimeout("x")})
        self.assertEqual((end.status, end.failure), (0, FAIL_TIMEOUT))

    async def test_post_stream__other_transport_errors_are_named_network(self):
        for exc in (ReadError("x"), RemoteProtocolError("x"), HTTPError("x")):
            end, _, _ = await run({"raise_on_open": exc})
            self.assertEqual(end.failure, FAIL_NETWORK, exc)

    async def test_post_stream__a_failure_mid_stream_keeps_status_200_and_the_lines_already_given(self):
        end, seen, _ = await run({"lines": ["a", "b", "c"], "raise_after": 2, "raise_in_stream": ReadError("cut")})
        self.assertEqual((seen, end.status, end.failure, end.lines), (["a", "b"], 200, FAIL_NETWORK, 2))

    async def test_post_stream__a_builtin_timeout_from_the_deadline_is_named_timeout(self):
        end, _, _ = await run({"lines": ["a", "b"], "raise_after": 1, "raise_in_stream": TimeoutError()})
        self.assertEqual((end.status, end.failure, end.lines), (200, FAIL_TIMEOUT, 1))

    async def test_post_stream__the_total_deadline_cuts_a_stream_that_stalls(self):
        end, seen, _ = await run({"lines": ["a"], "stall": True}, timeout=0)  # 0 s: expires at the first await, no waiting
        self.assertEqual((end.status, end.failure), (200, FAIL_TIMEOUT))
        self.assertLessEqual(len(seen), 1)

    async def test_post_stream__a_bug_in_the_sink_is_not_hidden_as_a_network_failure(self):
        def broken(line):
            raise ValueError("bug")

        with self.assertRaises(ValueError):
            await run({"lines": ["a"]}, sink=broken)


if __name__ == "__main__":
    unittest.main()
