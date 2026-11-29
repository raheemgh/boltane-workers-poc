"""http - the HTTP port: one JSON POST, and what came back (or why nothing did).

Layer:   ports
Stage:   V2-03A
Flags:   none
Raises:  never (a transport failure is returned in HttpReply.failure, not raised)
Budget:  one subrequest per call
Tests:   tests/v2/ports/test_http.py
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

FAIL_CONNECT = "connect"  # no connection was made: the request certainly did not reach the server
FAIL_TIMEOUT = "timeout"  # the request may have reached the server; the answer did not come in time
FAIL_NETWORK = "network"  # another transport error; the request may or may not have reached the server


@dataclass(frozen=True)
class HttpReply:
    status: int = 0  # the HTTP status, or 0 when there was no answer
    body: object = None  # the parsed JSON, or None (empty body, or not JSON)
    failure: str | None = None  # None when an answer came; otherwise one of the FAIL_* names


@runtime_checkable
class HttpPort(Protocol):
    async def post_json(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, object], timeout: float
    ) -> HttpReply:
        """POST `body` as JSON and return the reply. Network trouble comes back in `failure`, it is never raised."""
        ...
