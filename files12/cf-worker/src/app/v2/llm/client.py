"""client - one model call under a deadline: mask, build, stream, judge, retry once, restore. Returns, never raises.

Layer:   domain
Stage:   V2-03B
Flags:   none
Raises:  never (the stream port returns its failures)
Budget:  at most 2 subrequests; the deadline covers both
Tests:   tests/v2/llm/test_client.py
"""

from dataclasses import dataclass, replace

from app.v2.core.llm_types import LlmCall, LlmResult, LlmUsage
from app.v2.core.pii_masking import MaskResult, mask_phone_numbers
from app.v2.core.safe import as_number
from app.v2.llm.outcome import Verdict, judge, next_models, worth_retry
from app.v2.llm.request import OPENROUTER_URL, LlmFlags, build_body, build_headers, validate_call
from app.v2.llm.stream_parser import ParsedStream, StreamParser
from app.v2.ports.clock import ClockPort
from app.v2.ports.http_stream import HttpStreamPort, StreamEnd

DEFAULT_DEADLINE_S = 20.0  # all attempts together; the whole message pipeline has 25 s (V2-08)
MIN_DEADLINE_S = 1.0
MAX_DEADLINE_S = 25.0
MAX_ATTEMPTS = 2
FIRST_ATTEMPT_SHARE = 0.6  # a hung first attempt must leave room for a second one
MIN_RETRY_S = 5.0  # a second attempt with less time than this is not started
RETRY_PAUSE_S = 0.5


@dataclass(frozen=True)
class AttemptRun:
    """One request and what it came to. The L4 probe uses this too, so it measures the same code."""

    verdict: Verdict
    parsed: ParsedStream
    end: StreamEnd
    elapsed_ms: int
    first_token_ms: int | None


class _Sink:
    """The line sink handed to the port: feeds the parser and notes when the first text arrived."""

    def __init__(self, clock: ClockPort) -> None:
        self.parser = StreamParser()
        self.first_at: float | None = None
        self._clock = clock

    def __call__(self, line: str) -> bool:
        stop = self.parser.feed(line)
        if self.first_at is None and self.parser.has_text:
            self.first_at = self._clock.monotonic()
        return stop


def _ms(seconds: float) -> int:
    return max(0, int(round(seconds * 1000)))


def _deadline(value: object) -> float:
    number = as_number(value)
    if number is None or number <= 0:
        return DEFAULT_DEADLINE_S
    return min(max(float(number), MIN_DEADLINE_S), MAX_DEADLINE_S)


async def run_once(stream: HttpStreamPort, clock: ClockPort, url: str, headers: dict, body: dict, timeout: float) -> AttemptRun:
    sink = _Sink(clock)
    started = clock.monotonic()
    end = await stream.post_stream(url, headers, body, timeout, sink)
    elapsed = clock.monotonic() - started
    parsed = sink.parser.outcome()
    first = None if sink.first_at is None else _ms(sink.first_at - started)
    return AttemptRun(judge(end, parsed), parsed, end, _ms(elapsed), first)


def _result(run: AttemptRun, usage: LlmUsage, masked: MaskResult, attempts: int, latency_ms: int) -> LlmResult:
    verdict, parsed = run.verdict, run.parsed
    return LlmResult(
        ok=verdict.ok,
        text=masked.restore(parsed.text).strip() if verdict.ok else "",
        error=verdict.error,
        finish_reason=parsed.finish_reason,
        truncated=verdict.truncated,
        model=parsed.model,
        provider=parsed.provider,
        usage=usage,
        http_status=verdict.status,
        attempts=attempts,
        latency_ms=latency_ms,
        first_token_ms=run.first_token_ms,
        generation_id=parsed.generation_id or run.end.generation_id,
    )


class LlmClient:
    def __init__(self, stream: HttpStreamPort, clock: ClockPort, url: str = OPENROUTER_URL) -> None:
        self._stream = stream
        self._clock = clock
        self._url = url

    def _timeout(self, attempt: int, deadline_at: float) -> float:
        remaining = max(deadline_at - self._clock.monotonic(), 0.001)
        return remaining * FIRST_ATTEMPT_SHARE if attempt < MAX_ATTEMPTS else remaining

    async def complete(self, call: LlmCall, flags: LlmFlags | None = None) -> LlmResult:
        """Ask the model. Never raises and never returns a canned reply: a failure is `ok=False` with one error code."""
        problem = validate_call(call)
        if problem is not None:
            return LlmResult(ok=False, error=problem)
        flags = flags or LlmFlags()
        masked = mask_phone_numbers(call.user_text)
        started = self._clock.monotonic()
        deadline_at = started + _deadline(call.deadline_s)
        headers = build_headers(call.api_key)
        models, usage, runs = call.models, LlmUsage(), []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if attempt > 1:
                if deadline_at - self._clock.monotonic() - RETRY_PAUSE_S < MIN_RETRY_S:
                    break
                await self._clock.sleep(RETRY_PAUSE_S)
            body = build_body(replace(call, models=models, user_text=masked.masked_text), flags)
            timeout = self._timeout(attempt, deadline_at)
            runs.append(await run_once(self._stream, self._clock, self._url, headers, body, timeout))
            usage = usage.plus(runs[-1].parsed.usage or LlmUsage())
            if not worth_retry(runs[-1].verdict, models):
                break
            models = next_models(models, runs[-1].verdict, runs[-1].parsed.model, runs[-1].end.body)
        latency = _ms(self._clock.monotonic() - started)
        return _result(runs[-1], usage, masked, len(runs), latency)
