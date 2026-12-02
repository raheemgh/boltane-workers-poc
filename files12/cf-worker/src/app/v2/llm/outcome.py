"""outcome - judges one attempt: a usable reply, or one V2 error code; whether another try is worth it.

Layer:   domain
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/llm/test_outcome.py
"""

import re
from dataclasses import dataclass

from app.v2.core.errors import ErrorCode
from app.v2.core.safe import as_dict
from app.v2.llm.stream_parser import ParsedStream
from app.v2.ports.http_stream import FAIL_TIMEOUT, StreamEnd

AUTH_STATUSES = frozenset({401, 402})  # a key that is refused or has no credit: retrying cannot help
RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504, 524, 529})  # the server side may recover in seconds
TRUNCATING_FINISH = frozenset({"length", "content_filter"})  # the text stops where the model was cut off


@dataclass(frozen=True)
class Verdict:
    ok: bool
    error: ErrorCode | None = None
    truncated: bool = False
    status: int | None = None  # the HTTP status, or the code of a mid-stream error; None when no answer came


def code_for_status(status: int | None) -> ErrorCode:
    """The V2 code for an HTTP status (or the code of an error that arrived inside the stream)."""
    if status in AUTH_STATUSES:
        return ErrorCode.LLM_AUTH
    return ErrorCode.LLM_TIMEOUT if status == 408 else ErrorCode.LLM_UPSTREAM


def _failure_code(failure: str | None) -> ErrorCode:
    return ErrorCode.LLM_TIMEOUT if failure == FAIL_TIMEOUT else ErrorCode.LLM_UPSTREAM


def _no_answer_code(end: StreamEnd) -> ErrorCode:
    return _failure_code(end.failure) if end.status == 0 else code_for_status(end.status)


def judge(end: StreamEnd, parsed: ParsedStream) -> Verdict:
    """Why an attempt did or did not give a usable reply. Order matters: the first rule that fits decides."""
    if end.status != 200:
        return Verdict(False, _no_answer_code(end), status=end.status or None)
    if parsed.error is not None:  # an error object inside a 200 stream: whatever text came before is not a reply
        return Verdict(False, code_for_status(parsed.error.code), status=parsed.error.code or 200)
    if end.failure and not parsed.done:  # cut off by a deadline or a network failure
        return Verdict(False, _failure_code(end.failure), status=200)
    if parsed.finish_reason == "error":
        return Verdict(False, ErrorCode.LLM_UPSTREAM, status=200)
    if not parsed.text.strip():  # no text, or thinking that used up the whole max_tokens
        return Verdict(False, ErrorCode.LLM_EMPTY, status=200)
    if not (parsed.done or parsed.finish_reason):  # closed with no end marker at all: cut off silently
        return Verdict(False, ErrorCode.LLM_UPSTREAM, status=200)
    return Verdict(True, truncated=parsed.finish_reason in TRUNCATING_FINISH, status=200)


def worth_retry(verdict: Verdict, models: tuple[str, ...] = ()) -> bool:
    """Is another request likely to do better? (The client also checks that the deadline leaves time.)

    A 400 on a chain is worth one more try: OpenRouter answers 400 at once, with no fallback, when a model name in
    the chain is not valid (live probe 2026-12-01), and a store's own model name is the likely culprit.
    """
    if verdict.ok:
        return False
    if verdict.status == 400:
        return len(models) > 1
    if verdict.error is not ErrorCode.LLM_UPSTREAM:
        return verdict.error in (ErrorCode.LLM_EMPTY, ErrorCode.LLM_TIMEOUT)
    return verdict.status in (None, 200) or verdict.status in RETRY_STATUSES


def error_message(body: object) -> str:
    """The message text of an OpenRouter error body, or "" when there is none."""
    text = as_dict(as_dict(body).get("error")).get("message")
    return text if isinstance(text, str) else ""


def without_bad_models(models: tuple[str, ...], body: object) -> tuple[str, ...]:
    """After a 400 on a chain: leave out the models the error message names, or the first one when it names none."""
    text = error_message(body)
    named = tuple(m for m in models if _names(text, m))
    left = tuple(m for m in models if m not in (named or models[:1]))
    return left or models[-1:]


def _names(text: str, slug: str) -> bool:
    """Does `text` name this model? "a/b" is not named by a text that only mentions "a/b-pro"."""
    return re.search(rf"(?<![\w./:~-]){re.escape(slug)}(?![\w./:~-])", text) is not None


def next_models(
    models: tuple[str, ...], verdict: Verdict, model_used: str | None, body: object = None
) -> tuple[str, ...]:
    """The chain for the next attempt. After a 400 the bad model is left out; after a failure in the model's own
    answer the model that failed goes to the back; anything else keeps the chain as it was."""
    if verdict.status == 400:
        return without_bad_models(models, body) if len(models) > 1 else models
    own_answer = verdict.error is ErrorCode.LLM_EMPTY or verdict.status == 200
    if not own_answer or model_used not in models or len(models) < 2:
        return models
    return tuple(m for m in models if m != model_used) + (model_used,)
