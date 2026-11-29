"""test_http_httpx_real - the httpx adapter against the real httpx library (MockTransport, no network).

Level:   L2
Stage:   V2-03A
"""

import json
import unittest

try:
    import httpx
except ImportError:  # L1 sandbox: the tests below are skipped
    httpx = None

from app.v2.adapters.http_httpx import HttpxClient

URL = "https://graph.example/v25.0/123456789012345/messages"
HEADERS = {"Authorization": "Bearer TOKEN-SECRET-0001", "Content-Type": "application/json"}
BODY = {"messaging_product": "whatsapp", "type": "text"}


def client_for(handler):
    return HttpxClient(transport=httpx.MockTransport(handler))


@unittest.skipIf(httpx is None, "httpx is not installed: this test needs the real library (L2)")
class RealHttpxTest(unittest.IsolatedAsyncioTestCase):
    async def test_http_httpx_real__the_request_the_server_sees(self):
        seen = {}

        def handler(request):
            seen.update(method=request.method, url=str(request.url), auth=request.headers["authorization"],
                        body=json.loads(request.content))
            return httpx.Response(200, json={"messages": [{"id": "wamid.X1"}]})

        reply = await client_for(handler).post_json(URL, HEADERS, BODY, 3.0)
        self.assertEqual((seen["method"], seen["url"]), ("POST", URL))
        self.assertEqual(seen["auth"], HEADERS["Authorization"])
        self.assertEqual(seen["body"], BODY)
        self.assertEqual((reply.status, reply.failure), (200, None))
        self.assertEqual(reply.body, {"messages": [{"id": "wamid.X1"}]})

    async def test_http_httpx_real__an_error_status_with_json_is_an_answer(self):
        def handler(request):
            return httpx.Response(400, json={"error": {"code": 131047}})

        reply = await client_for(handler).post_json(URL, HEADERS, BODY, 3.0)
        self.assertEqual((reply.status, reply.body, reply.failure), (400, {"error": {"code": 131047}}, None))

    async def test_http_httpx_real__a_page_that_is_not_json_gives_body_none(self):
        def handler(request):
            return httpx.Response(502, text="<html>bad gateway</html>")

        reply = await client_for(handler).post_json(URL, HEADERS, BODY, 3.0)
        self.assertEqual((reply.status, reply.body, reply.failure), (502, None, None))

    async def test_http_httpx_real__an_empty_body_gives_body_none(self):
        reply = await client_for(lambda request: httpx.Response(204)).post_json(URL, HEADERS, BODY, 3.0)
        self.assertEqual((reply.status, reply.body, reply.failure), (204, None, None))

    async def test_http_httpx_real__each_kind_of_transport_error_maps_to_its_failure(self):
        cases = (
            (httpx.ConnectError, "connect"),
            (httpx.ConnectTimeout, "connect"),
            (httpx.ReadTimeout, "timeout"),
            (httpx.WriteTimeout, "timeout"),
            (httpx.ReadError, "network"),
            (httpx.RemoteProtocolError, "network"),
        )
        for error_class, failure in cases:
            def handler(request, error_class=error_class):
                raise error_class("simulated", request=request)

            reply = await client_for(handler).post_json(URL, HEADERS, BODY, 3.0)
            self.assertEqual((reply.status, reply.failure), (0, failure), error_class.__name__)


if __name__ == "__main__":
    unittest.main()
