"""request - builds the OpenRouter chat request: flags, model chain, token policy, validation, body and headers.

Layer:   domain
Stage:   V2-03B
Flags:   llm_reasoning_off, llm_provider_sort_latency, llm_data_collection_deny
Raises:  never
Budget:  none
Tests:   tests/v2/llm/test_request.py
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from app.v2.core.errors import ErrorCode
from app.v2.core.flags import FlagSettings, is_enabled
from app.v2.core.llm_types import LlmCall

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Provisional until the model bake-off (D-12, stage V2-10). A store's own model goes in front of this chain.
DEFAULT_MODELS = ("deepseek/deepseek-v4-flash",)

# Token firewall: every call sends max_tokens, no exception. With thinking on, the cap also pays for the
# thinking (stage 4 measured empty replies at 300), which is what the llm_reasoning_off flag is for.
DEFAULT_MAX_OUTPUT_TOKENS = 300
MAX_OUTPUT_TOKENS_CEILING = 1000

_MODEL_SLUG = re.compile(r"~?[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._:-]*")  # used with fullmatch: "$" would let a trailing newline through
_MAX_KEY_LENGTH = 512


@dataclass(frozen=True)
class LlmFlags:
    """The three request-shaping flags, already resolved for one store. All False = the V1 request shape."""

    reasoning_off: bool = False
    sort_latency: bool = False
    data_deny: bool = False


def resolve_llm_flags(
    settings: FlagSettings, *, store_features: Mapping[str, object] | None = None, phone_number_id: object = None
) -> LlmFlags:
    """Resolve the three flags for one store (global list, then the store's own true/false)."""
    where = {"store_features": store_features, "phone_number_id": phone_number_id}
    return LlmFlags(
        reasoning_off=is_enabled("llm_reasoning_off", settings, **where),
        sort_latency=is_enabled("llm_provider_sort_latency", settings, **where),
        data_deny=is_enabled("llm_data_collection_deny", settings, **where),
    )


def resolve_models(store_model: str | None, chain: tuple[str, ...] = DEFAULT_MODELS) -> tuple[str, ...]:
    """The store's own model first, then the default chain; a repeated model keeps only its first place."""
    ordered = ([store_model] if store_model else []) + list(chain)
    return tuple(dict.fromkeys(ordered))


def output_cap(requested: object) -> int:
    """The max_tokens to send: the default when `requested` is missing or not a positive int, never above the ceiling."""
    if isinstance(requested, bool) or not isinstance(requested, int) or requested < 1:
        return DEFAULT_MAX_OUTPUT_TOKENS
    return min(requested, MAX_OUTPUT_TOKENS_CEILING)


def validate_call(call: LlmCall) -> ErrorCode | None:
    """Refuse a call that cannot be sent, before any request is made. None means it can."""
    if not call.api_key or not call.models or not call.system_prompt.strip():
        return ErrorCode.CONFIG_MISSING
    key_ok = len(call.api_key) <= _MAX_KEY_LENGTH and not any(ch.isspace() for ch in call.api_key)
    if not key_ok or not all(isinstance(m, str) and _MODEL_SLUG.fullmatch(m) for m in call.models):
        return ErrorCode.CONFIG_INVALID
    if not call.user_text.strip():
        return ErrorCode.INTERNAL_BUG  # the caller must not ask the model about an empty message
    return None


def provider_prefs(flags: LlmFlags) -> dict:
    """OpenRouter's `provider` object for the flags that are on; {} when none is. Fallbacks always stay allowed."""
    prefs: dict = {}
    if flags.sort_latency:
        prefs["sort"] = "latency"
    if flags.data_deny:
        prefs["data_collection"] = "deny"
    if prefs:
        prefs["allow_fallbacks"] = True
    return prefs


def build_body(call: LlmCall, flags: LlmFlags) -> dict:
    """The JSON body. `call.user_text` must already be masked. One model: `model`; a chain: `models` (OpenRouter's
    own fallback, one subrequest). `stream_options` is deprecated and has no effect per the docs of 2026-11-30;
    it stays so that all flags off is exactly the V1 body, until the L4 probe shows usage arrives without it."""
    models = list(dict.fromkeys(call.models))
    body: dict = {"model": models[0]} if len(models) == 1 else {"models": models}
    body["messages"] = [
        {"role": "system", "content": call.system_prompt},
        {"role": "user", "content": call.user_text},
    ]
    body["max_tokens"] = output_cap(call.max_output_tokens)
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    if flags.reasoning_off:
        body["reasoning"] = {"enabled": False}
    provider = provider_prefs(flags)
    if provider:
        body["provider"] = provider
    return body


def build_headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
