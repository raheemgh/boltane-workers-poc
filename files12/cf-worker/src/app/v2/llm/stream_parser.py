"""stream_parser - reads an OpenRouter chat stream line by line: text, finish reason, model, provider, usage, errors.

Layer:   domain
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  one pass over the lines, one json.loads per event, no regex
Tests:   tests/v2/llm/test_stream_parser.py
"""

import json
from dataclasses import dataclass, field

from app.v2.core.llm_types import LlmUsage
from app.v2.core.safe import as_dict, as_int, as_list, as_number

_REASONING_KEYS = ("reasoning", "reasoning_content", "reasoning_details")
_INT_MAX = 2_147_483_647  # usage_events keeps tokens in integer columns
_COST_LIMIT = 1_000_000  # and the cost in numeric(12, 6)


@dataclass(frozen=True)
class StreamError:
    """An error object that arrived inside the stream, after the HTTP status was already 200."""

    code: int | None = None  # error.code (an HTTP-like number)
    kind: str | None = None  # error.metadata.error_type, when OpenRouter sent it


@dataclass(frozen=True)
class ParsedStream:
    """Everything read from one answer. `text` is the model's visible reply only, never its thinking."""

    text: str = field(default="", repr=False)
    finish_reason: str | None = None
    model: str | None = None
    provider: str | None = None
    generation_id: str | None = None
    usage: LlmUsage | None = None
    error: StreamError | None = None
    saw_reasoning: bool = False  # thinking chunks arrived (they cost tokens, and eat max_tokens)
    done: bool = False  # the "[DONE]" marker arrived
    events: int = 0  # JSON events read
    skipped: int = 0  # non-empty lines that were neither SSE comments nor readable JSON


def _count(value: object) -> int | None:
    number = as_int(value)
    return number if number is not None and 0 <= number <= _INT_MAX else None


def parse_usage(usage: dict) -> LlmUsage:
    """Read OpenRouter's usage object. A value that the database would refuse is dropped, not kept."""
    cost = as_number(usage.get("cost"))
    details = as_dict(usage.get("completion_tokens_details"))
    return LlmUsage(
        prompt_tokens=_count(usage.get("prompt_tokens")),
        completion_tokens=_count(usage.get("completion_tokens")),
        reasoning_tokens=_count(details.get("reasoning_tokens")),
        cost_usd=float(cost) if cost is not None and 0 <= cost < _COST_LIMIT else None,
    )


def _load(payload: str) -> dict | None:
    if not payload.startswith("{"):
        return None
    try:
        data = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _error_from(error: dict) -> StreamError:
    kind = as_dict(error.get("metadata")).get("error_type")
    return StreamError(code=as_int(error.get("code")), kind=kind if isinstance(kind, str) else None)


class StreamParser:
    """Feed it the lines of one answer, then ask for `outcome()`. It never raises."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._meta: dict[str, str] = {}
        self._finish: str | None = None
        self._usage: LlmUsage | None = None
        self._error: StreamError | None = None
        self._reasoning = False
        self._done = False
        self._events = 0
        self._skipped = 0

    @property
    def has_text(self) -> bool:
        return bool(self._parts)

    def feed(self, line: str) -> bool:
        """Read one line. True means the stream is over and reading can stop ("[DONE]" or an error event).

        The terminal finish_reason is NOT a reason to stop: OpenRouter sends the usage chunk (tokens, cost) after it.
        """
        text = line.strip() if isinstance(line, str) else ""
        if not text or text.startswith(":"):  # a blank line, or an SSE comment such as ": OPENROUTER PROCESSING"
            return False
        payload = text[5:].strip() if text.startswith("data:") else text  # a bare JSON line is read too
        if payload == "[DONE]":
            self._done = True
            return True
        data = _load(payload)
        if data is None:
            self._skipped += 1
            return False
        return self._event(data)

    def _event(self, data: dict) -> bool:
        self._events += 1
        for key in ("id", "model", "provider"):
            value = data.get(key)
            if isinstance(value, str) and value:
                self._meta[key] = value
        choices = as_list(data.get("choices"))
        if choices:
            self._choice(as_dict(choices[0]))
        usage = as_dict(data.get("usage"))
        if usage:
            self._usage = parse_usage(usage)
        error = as_dict(data.get("error"))
        if error:
            self._error = _error_from(error)
            return True
        return False

    def _choice(self, choice: dict) -> None:
        delta = as_dict(choice.get("delta"))
        content = delta.get("content")
        if isinstance(content, str) and content:
            self._parts.append(content)
        if any(delta.get(key) for key in _REASONING_KEYS):
            self._reasoning = True
        finish = choice.get("finish_reason")
        if isinstance(finish, str) and finish:
            self._finish = finish

    def outcome(self) -> ParsedStream:
        return ParsedStream(
            text="".join(self._parts),
            finish_reason=self._finish,
            model=self._meta.get("model"),
            provider=self._meta.get("provider"),
            generation_id=self._meta.get("id"),
            usage=self._usage,
            error=self._error,
            saw_reasoning=self._reasoning,
            done=self._done,
            events=self._events,
            skipped=self._skipped,
        )
