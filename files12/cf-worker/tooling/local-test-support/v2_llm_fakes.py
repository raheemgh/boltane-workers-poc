"""v2_llm_fakes - a hand-moved clock, a scripted streaming port and an OpenRouter-shaped SSE builder for tests.

Layer:   tooling
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/llm/test_client.py
"""

import json


class FakeClock:
    """Implements ClockPort. Time moves only when a test (or a scripted step) moves it; sleep never waits."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _chunk(content="", finish=None, usage=None, extra=None, model="deepseek/deepseek-v4-flash", provider="DeepInfra"):
    """One data event shaped like OpenRouter's (docs of 2026-11-30): id, model, provider, one choice."""
    delta = {"role": "assistant", "content": content}
    delta.update(extra or {})
    event = {"id": "gen-test-1", "object": "chat.completion.chunk", "model": model, "provider": provider,
             "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    if usage is not None:
        event["usage"] = usage
    return "data: " + json.dumps(event, ensure_ascii=False)


def sse(pieces, finish="stop", usage=None, thinking=None, **options):
    """The lines of a good answer: a keep-alive comment, thinking, text pieces, the finish chunk, the usage chunk, [DONE].

    The usage chunk repeats the finish reason in a content-free choice, as OpenRouter does. Options:
    done=False leaves out the [DONE] line; empty_choices_usage=True gives the usage chunk `choices: []` instead (the
    OpenAI shape, which older code assumed); model= and provider= name the answering model and provider.
    """
    done = options.pop("done", True)
    empty_choices_usage = options.pop("empty_choices_usage", False)
    names = options
    lines = [": OPENROUTER PROCESSING", ""]
    if thinking:
        lines += [_chunk(extra={"reasoning": thinking}, **names), ""]
    for piece in pieces:
        lines += [_chunk(piece, **names), ""]
    if finish:
        lines += [_chunk("", finish=finish, **names), ""]
    if usage is not None and empty_choices_usage:
        lines += ["data: " + json.dumps({"id": "gen-test-1", "choices": [], "usage": usage}), ""]
    elif usage is not None:
        lines += [_chunk("", finish=finish, usage=usage, **names), ""]
    return lines + (["data: [DONE]", ""] if done else [])


def mid_stream_error(pieces=(), code=502, kind="provider_error"):
    """Lines of a stream that fails after a 200: optional text, then OpenRouter's error chunk (finish_reason "error")."""
    error = {"id": "gen-test-1", "model": "deepseek/deepseek-v4-flash", "provider": "DeepInfra",
             "error": {"code": code, "message": "provider failed", "metadata": {"error_type": kind}},
             "choices": [{"index": 0, "delta": {"content": ""}, "finish_reason": "error"}]}
    lines = [": OPENROUTER PROCESSING", ""]
    for piece in pieces:
        lines += [_chunk(piece), ""]
    return lines + ["data: " + json.dumps(error), ""]


def ok(lines, advance=0.0):
    """A step: HTTP 200 with these lines; `advance` seconds pass while it streams."""
    return {"status": 200, "lines": lines, "advance": advance}


def http(status, body=None, advance=0.0):
    """A step: an HTTP error answer with a JSON body."""
    return {"status": status, "body": body, "advance": advance}


def down(name, advance=0.0):
    """A step: no answer at all (a FAIL_* name)."""
    return {"status": 0, "failure": name, "advance": advance}


def cut(lines, name, advance=0.0):
    """A step: HTTP 200, these lines, then the connection fails (a FAIL_* name)."""
    return {"status": 200, "lines": lines, "failure": name, "advance": advance}


class FakeStreamPort:
    """Implements HttpStreamPort. Each call takes the next step. `end_cls` is app.v2.ports.http_stream.StreamEnd
    (passed in because tooling code may not import app code)."""

    def __init__(self, steps, end_cls, clock=None) -> None:
        self.steps = list(steps)
        self.end_cls = end_cls
        self.clock = clock
        self.calls: list[dict] = []

    async def post_stream(self, url, headers, body, timeout, on_line):
        self.calls.append({"url": url, "headers": dict(headers), "body": json.loads(json.dumps(body)), "timeout": timeout})
        step = self.steps.pop(0)
        if self.clock is not None:
            self.clock.advance(step.get("advance", 0.0))
        delivered, stopped = 0, False
        for line in step.get("lines", []):
            delivered += 1
            if on_line(line):
                stopped = True
                break
        return self.end_cls(status=step["status"], failure=step.get("failure"), body=step.get("body"),
                            lines=delivered, stopped=stopped, generation_id=step.get("generation_id"))
