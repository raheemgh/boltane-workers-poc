"""meta_errors - what a Meta reply to a send means: success, or one V2 error class, and whether a retry is safe.

Layer:   domain
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  pure functions, no I/O
Tests:   tests/v2/outbound/test_meta_errors.py
"""

from app.v2.core.errors import ErrorCode
from app.v2.core.safe import as_bool, as_dict, as_int
from app.v2.ports.http import FAIL_CONNECT

# Error codes by class, read on 2026-11-28 from Meta's WhatsApp error-codes page (updated 2026-06-18) and its
# typing, prepaid-billing, throughput and BSUID pages, cross-checked on vendor docs (360dialog, Sleekflow,
# EngageLab, AiSensy). The V2-03 card names 190, 131047, 100, 131026, 131030, 130429, 131056, 131000, 131042,
# 131050, 131051 and 131062. The others are additions from the same docs: authorization and permission errors
# (0, 3, 10, 104, 131005, 200-299), rate limits (4, 80007) and server trouble (131016, 131057).
# Any code not listed is META_PERMANENT, unless the HTTP status or Meta's own is_transient flag says otherwise.
AUTH_CODES = frozenset({0, 3, 10, 104, 190, 131005, *range(200, 300)})  # token missing, expired, or without permission
WINDOW_CODES = frozenset({131047})  # the 24 h customer-service window is closed
PERMANENT_CODES = frozenset({100, 131026, 131030})  # bad parameter, undeliverable, number not allowed
TEMPORARY_CODES = frozenset({4, 80007, 130429, 131000, 131016, 131056, 131057})  # rate limits and server trouble
PAYMENT_CODES = frozenset({131042})  # business eligibility payment issue
OPTOUT_CODES = frozenset({131050})  # the user stopped marketing messages
UNSUPPORTED_CODES = frozenset({131051})  # unsupported message type
BSUID_CODES = frozenset({131062})  # a BSUID recipient is not supported for this message

CLASS_BY_CODE = {
    code: error_code
    for error_code, codes in (
        (ErrorCode.META_AUTH, AUTH_CODES),
        (ErrorCode.META_WINDOW_CLOSED, WINDOW_CODES),
        (ErrorCode.META_PERMANENT, PERMANENT_CODES),
        (ErrorCode.META_TEMPORARY, TEMPORARY_CODES),
        (ErrorCode.META_PAYMENT, PAYMENT_CODES),
        (ErrorCode.META_OPTOUT, OPTOUT_CODES),
        (ErrorCode.META_UNSUPPORTED, UNSUPPORTED_CODES),
        (ErrorCode.META_BSUID, BSUID_CODES),
    )
    for code in codes
}

TEMPORARY_STATUSES = frozenset({408, 429})
AUTH_STATUS = 401
SERVER_ERROR_FROM = 500


def error_object(body: object) -> dict:
    """The `error` object of a Meta reply body, or {} when it has none."""
    return as_dict(as_dict(body).get("error"))


def meta_code(body: object) -> int | None:
    return as_int(error_object(body).get("code"))


def meta_subcode(body: object) -> int | None:
    return as_int(error_object(body).get("error_subcode"))


def _class_of(status: int, error: dict) -> ErrorCode:
    """The class of a reply that carries an error (or a non-2xx status). A known code beats the status."""
    known = CLASS_BY_CODE.get(as_int(error.get("code")))
    if known is not None:
        return known
    if status == AUTH_STATUS:
        return ErrorCode.META_AUTH
    if status >= SERVER_ERROR_FROM or status in TEMPORARY_STATUSES or as_bool(error.get("is_transient")) is True:
        return ErrorCode.META_TEMPORARY
    return ErrorCode.META_PERMANENT


def classify_reply(status: int, body: object, failure: str | None = None) -> ErrorCode | None:
    """None when the send worked, else the V2 error class. `failure` is HttpReply.failure (no answer at all)."""
    if failure is not None:
        return ErrorCode.META_TEMPORARY
    error = error_object(body)
    if not error and 200 <= status < 300:
        return None
    return _class_of(status, error)


def retry_is_safe(failure: str | None) -> bool:
    """True when sending the same message again cannot leave the customer with two copies.

    That is the case when Meta answered (so we know it refused) or when the connection was never made. After a
    timeout or another network error the first request may have been accepted, so a retry could double the reply.
    """
    return failure is None or failure == FAIL_CONNECT
