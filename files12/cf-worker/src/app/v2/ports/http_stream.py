"""http_stream - the streaming HTTP port: one JSON POST whose answer is read line by line.

Layer:   ports
Stage:   V2-03B
Flags:   none
Raises:  never (a transport failure is returned in StreamEnd.failure, not raised)
Budget:  one subrequest per call
Tests:   tests/v2/ports/test_http_stream.py
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from app.v2.ports.http import FAIL_CONNECT, FAIL_NETWORK, FAIL_TIMEOUT

__all__ = ["FAIL_CONNECT", "FAIL_NETWORK", "FAIL_TIMEOUT", "HttpStreamPort", "LineSink", "StreamEnd"]

LineSink = Callable[[str], bool]  # gets each line of the answer; returns True to say "enough, close the connection"


@dataclass(frozen=True)
class StreamEnd:
    """How one streamed request ended. Lines already delivered stay delivered, whatever the failure."""

    status: int = 0  # the HTTP status, or 0 when no answer came
    failure: str | None = None  # None when the stream ran to its end; otherwise one of the FAIL_* names
    body: object = None  # for a status other than 200: the parsed JSON error body, or None
    lines: int = 0  # lines handed to the sink
    stopped: bool = False  # the sink asked to stop and the connection was closed early
    generation_id: str | None = None  # the X-Generation-Id header, when the server sent one


@runtime_checkable
class HttpStreamPort(Protocol):
    async def post_stream(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, object], timeout: float, on_line: LineSink
    ) -> StreamEnd:
        """POST `body` as JSON. On a 200 answer call `on_line(line)` for every line; stop when it returns True.

        `timeout` is the total time allowed for the whole call, the stream included. Network trouble and a passed
        deadline come back in `failure`; they are never raised.
        """
        ...
