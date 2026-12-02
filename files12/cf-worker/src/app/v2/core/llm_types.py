"""llm_types - plain values for one model call: what goes in, what comes out, and the usage row.

Layer:   core
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/core/test_llm_types.py
"""

from dataclasses import dataclass, field

from app.v2.core.errors import ErrorCode


@dataclass(frozen=True)
class LlmCall:
    """One request to the model. The key, the prompt and the customer text never show in repr."""

    api_key: str = field(repr=False)
    models: tuple[str, ...] = ()  # in order of preference; the first is the primary
    system_prompt: str = field(default="", repr=False)  # the store's own text; it is never masked
    user_text: str = field(default="", repr=False)  # the customer's text; phone numbers are masked before sending
    max_output_tokens: int | None = None  # None means the default; always cut to the ceiling
    deadline_s: float | None = None  # all attempts together; None means the default


@dataclass(frozen=True)
class LlmUsage:
    """What OpenRouter reported for a call. None means "not reported", never "zero"."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None  # part of completion_tokens that was spent thinking
    cost_usd: float | None = None  # OpenRouter's usage.cost: credits charged, 1 credit = 1 USD

    def plus(self, other: "LlmUsage") -> "LlmUsage":
        """Field-wise sum over attempts; a field stays None only when both sides are None."""
        return LlmUsage(
            _add(self.prompt_tokens, other.prompt_tokens),
            _add(self.completion_tokens, other.completion_tokens),
            _add(self.reasoning_tokens, other.reasoning_tokens),
            _add(self.cost_usd, other.cost_usd),
        )


def _add(left, right):
    if left is None:
        return right
    return left if right is None else left + right


@dataclass(frozen=True)
class LlmResult:
    """What a call came to. `error` is None exactly when `ok` is True.

    `text` is the reply with the customer's phone numbers put back; it is empty when `ok` is False.
    A failure never carries a canned reply: the caller picks the Arabic fallback message (V2-04).
    """

    ok: bool
    text: str = field(default="", repr=False)
    error: ErrorCode | None = None
    finish_reason: str | None = None  # "stop", "length", ... as the provider reported it
    truncated: bool = False  # the text stops where the model was cut off (finish "length"): V2-04 trims it
    model: str | None = None  # the model that actually answered (may differ from the primary)
    provider: str | None = None
    usage: LlmUsage = LlmUsage()
    http_status: int | None = None  # the last HTTP status, or the code of a mid-stream error
    attempts: int = 0  # requests made = subrequests used
    latency_ms: int = 0  # from the first request to the verdict, retries included
    first_token_ms: int | None = None  # of the last attempt
    generation_id: str | None = None  # OpenRouter's id, for looking the call up later

    def usage_row(self) -> dict:
        """The columns of usage_events this result fills. The finalizer adds store, session and event ids."""
        return {
            "model": self.model,
            "provider": self.provider,
            "prompt_tokens": self.usage.prompt_tokens,
            "completion_tokens": self.usage.completion_tokens,
            "cost_usd": self.usage.cost_usd,
            "latency_ms": self.latency_ms,
            "finish_reason": self.finish_reason,
            "error_code": self.error.value if self.error else None,
        }
