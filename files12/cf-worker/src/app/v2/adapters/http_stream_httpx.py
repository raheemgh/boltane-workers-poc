"""http_stream_httpx - the real streaming HTTP port over httpx: a new client per call, every network failure returned.

Layer:   adapters
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  one subrequest per call
Tests:   tests/v2/adapters/test_http_stream_httpx.py
"""

import asyncio
import json

from app.v2.ports.http_stream import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT, LineSink, StreamEnd

MAX_ERROR_BODY = 8192  # bytes of an error body that are read and parsed


class _Progress:
    """What happened so far. It lives outside the try block, so a failure can still report it."""

    def __init__(self) -> None:
        self.status = 0
        self.body: object = None
        self.lines = 0
        self.stopped = False
        self.generation_id: str | None = None


def _json_or_none(raw: bytes) -> object:
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None


def _failure_for(httpx, exc: BaseException) -> str:
    """Name the transport failure. A connect failure means the request certainly never reached the server."""
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return FAIL_CONNECT
    if isinstance(exc, httpx.TimeoutException):
        return FAIL_TIMEOUT
    return FAIL_NETWORK


async def _read(response, on_line: LineSink, progress: _Progress) -> None:
    progress.status = response.status_code
    progress.generation_id = response.headers.get("x-generation-id")
    if progress.status != 200:
        progress.body = _json_or_none((await response.aread())[:MAX_ERROR_BODY])
        return
    async for line in response.aiter_lines():
        progress.lines += 1
        if on_line(line):
            progress.stopped = True
            return


class HttpxStreamClient:
    """Implements HttpStreamPort. `transport` is for tests only (httpx.MockTransport)."""

    def __init__(self, transport: object = None) -> None:
        self._transport = transport

    async def post_stream(self, url, headers, body, timeout, on_line) -> StreamEnd:
        import httpx  # inside the function: an adapter loads outside libraries only when it runs

        progress = _Progress()
        failure = None
        try:
            client = httpx.AsyncClient(timeout=httpx.Timeout(timeout), transport=self._transport)
            # httpx limits each read, not the whole stream: asyncio.timeout is what enforces the total deadline.
            async with asyncio.timeout(timeout), client:
                async with client.stream("POST", url, headers=dict(headers), json=dict(body)) as response:
                    await _read(response, on_line, progress)
        except TimeoutError:
            failure = FAIL_TIMEOUT
        except httpx.HTTPError as exc:
            failure = _failure_for(httpx, exc)
        return StreamEnd(
            status=progress.status,
            failure=failure,
            body=progress.body,
            lines=progress.lines,
            stopped=progress.stopped,
            generation_id=progress.generation_id,
        )
