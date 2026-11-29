"""test_http_httpx - the httpx adapter: request shape, replies, and which failure each kind of error becomes.

Level:   L1
Stage:   V2-03A
"""

import ast
import inspect
import sys
import types
import unittest
from unittest import mock

from app.v2.adapters import http_httpx
from app.v2.adapters.http_httpx import HttpxClient
from app.v2.ports.http import HttpPort, HttpReply

URL = "https://graph.example/v25.0/123456789012345/messages"
HEADERS = {"Authorization": "Bearer TOKEN-SECRET-0001", "Content-Type": "application/json"}
BODY = {"messaging_product": "whatsapp", "type": "text"}


# The same family tree httpx has: HTTPError > TransportError > TimeoutException / NetworkError.
class HTTPError(Exception):
    pass


class TransportError(HTTPError):
    pass


class TimeoutException(TransportError):
    pass


class ConnectTimeout(TimeoutException):
    pass


class ReadTimeout(TimeoutException):
    pass


class NetworkError(TransportError):
    pass


class ConnectError(NetworkError):
    pass


class ReadError(NetworkError):
    pass


class Response:
    def __init__(self, status, body=None, bad_json=False):
        self.status_code, self._body, self._bad = status, body, bad_json

    def json(self):
        if self._bad:
            raise ValueError("not json")
        return self._body


def fake_httpx(outcome, seen):
    """A stand-in `httpx` whose client returns (or raises) `outcome` and records what it was asked."""
    module = types.ModuleType("httpx")
    for cls in (HTTPError, TimeoutException, ConnectTimeout, ReadTimeout, ConnectError, ReadError):
        setattr(module, cls.__name__, cls)

    class AsyncClient:
        def __init__(self, **options):
            seen["options"] = options

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers=None, json=None):
            seen.update(url=url, headers=headers, json=json)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    module.AsyncClient = AsyncClient
    return module


class HttpxClientTest(unittest.IsolatedAsyncioTestCase):
    async def call(self, outcome, client=None):
        seen = {}
        with mock.patch.dict(sys.modules, {"httpx": fake_httpx(outcome, seen)}):
            reply = await (client or HttpxClient()).post_json(URL, HEADERS, BODY, 3.0)
        return reply, seen

    async def test_http_httpx__the_request_carries_url_headers_body_and_timeout(self):
        _, seen = await self.call(Response(200, {}))
        self.assertEqual((seen["url"], seen["headers"], seen["json"]), (URL, HEADERS, BODY))
        self.assertEqual(seen["options"], {"timeout": 3.0})

    async def test_http_httpx__the_caller_dicts_are_copied_not_shared(self):
        _, seen = await self.call(Response(200, {}))
        self.assertIsNot(seen["headers"], HEADERS)
        self.assertIsNot(seen["json"], BODY)

    async def test_http_httpx__a_test_transport_is_passed_through_only_when_given(self):
        marker = object()
        _, seen = await self.call(Response(200, {}), HttpxClient(transport=marker))
        self.assertIs(seen["options"]["transport"], marker)
        _, seen = await self.call(Response(200, {}))
        self.assertNotIn("transport", seen["options"])

    async def test_http_httpx__an_answer_comes_back_with_its_status_and_parsed_body(self):
        reply, _ = await self.call(Response(200, {"messages": [{"id": "wamid.X1"}]}))
        self.assertEqual(reply, HttpReply(status=200, body={"messages": [{"id": "wamid.X1"}]}, failure=None))

    async def test_http_httpx__an_error_status_is_an_answer_not_a_failure(self):
        reply, _ = await self.call(Response(400, {"error": {"code": 131047}}))
        self.assertEqual((reply.status, reply.failure), (400, None))
        self.assertEqual(reply.body, {"error": {"code": 131047}})

    async def test_http_httpx__a_body_that_is_not_json_becomes_none(self):
        reply, _ = await self.call(Response(502, bad_json=True))
        self.assertEqual((reply.status, reply.body, reply.failure), (502, None, None))

    async def test_http_httpx__connection_errors_mean_the_request_never_left(self):
        for error in (ConnectError("refused"), ConnectTimeout("slow connect")):
            reply, _ = await self.call(error)
            self.assertEqual((reply.status, reply.failure), (0, "connect"), type(error).__name__)

    async def test_http_httpx__other_timeouts_mean_unsure(self):
        reply, _ = await self.call(ReadTimeout("no answer"))
        self.assertEqual((reply.status, reply.failure), (0, "timeout"))

    async def test_http_httpx__any_other_network_error_means_unsure(self):
        for error in (ReadError("reset"), HTTPError("odd"), TransportError("odd")):
            reply, _ = await self.call(error)
            self.assertEqual((reply.status, reply.failure), (0, "network"), type(error).__name__)

    async def test_http_httpx__a_failure_never_raises_and_never_carries_a_body(self):
        reply, _ = await self.call(ReadTimeout("x"))
        self.assertIsNone(reply.body)

    def test_http_httpx__the_class_satisfies_the_port(self):
        self.assertIsInstance(HttpxClient(), HttpPort)

    def test_http_httpx__httpx_is_imported_only_inside_the_function(self):
        top_level = [n for n in ast.parse(inspect.getsource(http_httpx)).body if isinstance(n, (ast.Import, ast.ImportFrom))]
        names = {a.name for n in top_level if isinstance(n, ast.Import) for a in n.names}
        modules = {n.module for n in top_level if isinstance(n, ast.ImportFrom)}
        self.assertNotIn("httpx", names | modules)


if __name__ == "__main__":
    unittest.main()
