"""v2_outbound_fakes - a scripted fake HTTP port and a hand-moved clock for the outbound tests.

Layer:   tooling
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/outbound/test_meta_sender.py
"""

from collections import namedtuple

# What an HttpReply looks like to the code under test: it only ever reads these three attributes.
Reply = namedtuple("Reply", ("status", "body", "failure"), defaults=(0, None, None))


class FakeClock:
    """A clock that moves only when told to; its sleep just moves it and remembers the pause."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class FakeHttp:
    """An HttpPort that answers from a script. Each item is a Reply, or (Reply, seconds the call takes)."""

    def __init__(self, clock: FakeClock, *script) -> None:
        self.clock = clock
        self.script = list(script)
        self.calls: list[dict] = []

    async def post_json(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": dict(headers), "body": body, "timeout": timeout})
        item = self.script.pop(0)  # an empty script is a bug in the test: let it fail loudly
        reply, took = (item, 0.0) if isinstance(item, Reply) else item
        self.clock.advance(took)
        return reply


def ok_reply(message_id: str = "wamid.TEST0001", **contact) -> Reply:
    """The reply Meta gives for an accepted text (shape from Meta's BSUID page)."""
    contacts = [{"input": "96399123456", "wa_id": "96399123456", **contact}]
    return Reply(200, {"messaging_product": "whatsapp", "contacts": contacts, "messages": [{"id": message_id}]})


def error_reply(code: int, status: int = 400, **extra) -> Reply:
    """A Meta error reply in the documented shape; `extra` overrides or adds fields of the error object."""
    error = {"message": f"(#{code}) test", "type": "OAuthException", "code": code, "error_subcode": 1, "fbtrace_id": "T"}
    error.update(extra)
    return Reply(status, {"error": error})
