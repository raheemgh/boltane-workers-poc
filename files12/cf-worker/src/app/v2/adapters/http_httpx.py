"""http_httpx - the real HTTP port over httpx: a new client per call, every network failure returned, never raised.

Layer:   adapters
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  one subrequest per call; the caller sets the timeout
Tests:   tests/v2/adapters/test_http_httpx.py
"""

from collections.abc import Mapping

from app.v2.ports.http import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT, HttpReply


def _json(response: object) -> object:
    try:
        return response.json()
    except ValueError:  # an empty body, or a body that is not JSON
        return None


class HttpxClient:
    """HttpPort over httpx. `transport` is for tests only (httpx.MockTransport); leave it None in production."""

    def __init__(self, transport: object = None) -> None:
        self._transport = transport

    async def post_json(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, object], timeout: float
    ) -> HttpReply:
        import httpx  # inside the function: adapters may not import it at module level (ADR-9)

        options: dict[str, object] = {"timeout": timeout}
        if self._transport is not None:
            options["transport"] = self._transport
        try:
            async with httpx.AsyncClient(**options) as client:
                response = await client.post(url, headers=dict(headers), json=dict(body))
        except (httpx.ConnectError, httpx.ConnectTimeout):
            return HttpReply(failure=FAIL_CONNECT)
        except httpx.TimeoutException:
            return HttpReply(failure=FAIL_TIMEOUT)
        except httpx.HTTPError:
            return HttpReply(failure=FAIL_NETWORK)
        return HttpReply(status=response.status_code, body=_json(response))
