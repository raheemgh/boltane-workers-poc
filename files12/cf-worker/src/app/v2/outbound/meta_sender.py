"""meta_sender - sends a WhatsApp text, or marks a message read with a typing indicator, through the Graph API.

Layer:   domain
Stage:   V2-03A
Flags:   none
Raises:  never (every failure comes back as a SendResult)
Budget:  one subrequest per attempt: 2 attempts for a text (3 at most), 1 for the typing indicator
Tests:   tests/v2/outbound/test_meta_sender.py
"""

import re

from app.v2.core.errors import ErrorCode
from app.v2.core.outbound_types import MetaAccount, Recipient, SendResult
from app.v2.core.safe import MAX_TEXT, as_dict, as_list, clean_text
from app.v2.outbound.meta_errors import classify_reply, meta_code, meta_subcode, retry_is_safe
from app.v2.ports.clock import ClockPort
from app.v2.ports.http import HttpPort, HttpReply

GRAPH_API_VERSION = "v25.0"  # V1 stays on v23.0; v25.0 is the version Meta's typing-indicator page shows (2026-11-28)
GRAPH_URL = "https://graph.facebook.com"
SEND_TIMEOUT_SECONDS = 8.0  # one attempt at a text
TYPING_TIMEOUT_SECONDS = 3.0  # the typing indicator is cosmetic: never wait long for it
SEND_BUDGET_SECONDS = 15.0  # used when the caller gives no deadline
MIN_ATTEMPT_SECONDS = 1.0  # starting a request with less time left than this is pointless
BACKOFF_SECONDS = 0.5  # before the second attempt; doubled for each attempt after that
DEFAULT_ATTEMPTS = 2
MAX_ATTEMPTS = 3  # the ceiling whatever the caller asks for: every attempt costs a subrequest (ADR-5)

_PHONE = re.compile(r"[0-9]{6,15}")
_BSUID = re.compile(r"[A-Za-z0-9._-]{3,160}")
_PHONE_NUMBER_ID = re.compile(r"[0-9]{5,30}")
_PRINTABLE = re.compile(r"[\x21-\x7e]{4,512}")  # no space, no control character: safe in a header and in a URL


def messages_url(phone_number_id: str, version: str = GRAPH_API_VERSION) -> str:
    return f"{GRAPH_URL}/{version}/{phone_number_id}/messages"


def recipient_field(to: Recipient) -> tuple[str, str] | None:
    """('to', phone) when the phone is usable, else ('recipient', bsuid); None when neither is."""
    if isinstance(to.phone, str) and _PHONE.fullmatch(to.phone):
        return "to", to.phone
    if isinstance(to.bsuid, str) and _BSUID.fullmatch(to.bsuid):
        return "recipient", to.bsuid
    return None


def text_body(target: tuple[str, str], text: str) -> dict:
    key, value = target
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        key: value,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }


def read_typing_body(message_id: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
        "typing_indicator": {"type": "text"},
    }


def message_id_of(body: object) -> str | None:
    """The wamid Meta gave the message we sent, or None."""
    messages = as_list(as_dict(body).get("messages"))
    value = as_dict(messages[0]).get("id") if messages else None
    return value if isinstance(value, str) and _PRINTABLE.fullmatch(value) else None


def check_account(account: MetaAccount) -> ErrorCode | None:
    """Why this account cannot send, or None. A missing value is CONFIG_MISSING, a malformed one CONFIG_INVALID."""
    token, number_id = account.access_token, account.phone_number_id
    if not token or not number_id:
        return ErrorCode.CONFIG_MISSING
    if not (isinstance(token, str) and _PRINTABLE.fullmatch(token)):
        return ErrorCode.CONFIG_INVALID
    if not (isinstance(number_id, str) and _PHONE_NUMBER_ID.fullmatch(number_id)):
        return ErrorCode.CONFIG_INVALID
    return None


def refusal(account: MetaAccount, target: tuple[str, str] | None, text: str | None) -> ErrorCode | None:
    """Why a text must not be sent at all (no request is made), or None."""
    problem = check_account(account)
    if problem is not None:
        return problem
    if target is None or not text or not text.strip():
        return ErrorCode.INTERNAL_BUG  # the caller should never get here without a recipient and a text
    return None


class MetaSender:
    """Sends through an HttpPort and times itself with a ClockPort. Keeps no state between calls."""

    def __init__(
        self,
        http: HttpPort,
        clock: ClockPort,
        *,
        version: str = GRAPH_API_VERSION,
        max_attempts: int = DEFAULT_ATTEMPTS,
        retry_unsure: bool = False,
    ) -> None:
        self._http = http
        self._clock = clock
        self._version = version
        self._attempts = min(max(max_attempts, 1), MAX_ATTEMPTS)
        self._retry_unsure = retry_unsure  # also retry after a timeout or network error (may double the reply)

    async def send_text(
        self, account: MetaAccount, to: Recipient, text: str, deadline: float | None = None
    ) -> SendResult:
        """Send a plain text. `deadline` is a clock.monotonic() reading: no request starts, or runs, past it."""
        target = recipient_field(to)
        clean = clean_text(text, MAX_TEXT)
        problem = refusal(account, target, clean)
        if problem is not None:
            return SendResult(ok=False, error=problem)
        body = text_body(target, clean)
        return await self._post(account, body, deadline, self._attempts, SEND_TIMEOUT_SECONDS)

    async def mark_read_typing(
        self, account: MetaAccount, message_id: str, deadline: float | None = None
    ) -> SendResult:
        """Mark an incoming message read and show "typing..." (it ends when we reply, or after 25 s). One attempt."""
        problem = check_account(account)
        if problem is None and not (isinstance(message_id, str) and _PRINTABLE.fullmatch(message_id)):
            problem = ErrorCode.INTERNAL_BUG
        if problem is not None:
            return SendResult(ok=False, error=problem)
        return await self._post(account, read_typing_body(message_id), deadline, 1, TYPING_TIMEOUT_SECONDS)

    async def _post(
        self, account: MetaAccount, body: dict, deadline: float | None, attempts: int, timeout: float
    ) -> SendResult:
        start = self._clock.monotonic()
        limit = start + SEND_BUDGET_SECONDS if deadline is None else deadline
        url = messages_url(account.phone_number_id, self._version)
        headers = {"Authorization": "Bearer " + account.access_token, "Content-Type": "application/json"}
        result = SendResult(ok=False, error=ErrorCode.INTERNAL_DEADLINE)  # what we return if no attempt can start
        for attempt in range(1, attempts + 1):
            remaining = limit - self._clock.monotonic()
            if remaining < MIN_ATTEMPT_SECONDS:
                break
            reply = await self._http.post_json(url, headers, body, min(timeout, remaining))
            result = self._result(reply, attempt, start)
            if result.ok or not self._worth_retrying(result, reply):
                break
            delay = BACKOFF_SECONDS * 2 ** (attempt - 1)
            if attempt == attempts or limit - self._clock.monotonic() < delay + MIN_ATTEMPT_SECONDS:
                break
            await self._clock.sleep(delay)
        return result

    def _result(self, reply: HttpReply, attempts: int, start: float) -> SendResult:
        error = classify_reply(reply.status, reply.body, reply.failure)
        elapsed = int((self._clock.monotonic() - start) * 1000)
        if error is None:
            return SendResult(
                ok=True,
                message_id=message_id_of(reply.body),
                http_status=reply.status,
                attempts=attempts,
                elapsed_ms=elapsed,
            )
        return SendResult(
            ok=False,
            error=error,
            http_status=reply.status or None,
            meta_code=meta_code(reply.body),
            meta_subcode=meta_subcode(reply.body),
            attempts=attempts,
            elapsed_ms=elapsed,
        )

    def _worth_retrying(self, result: SendResult, reply: HttpReply) -> bool:
        """Only a temporary failure is retried, and only when a second copy of the message cannot appear."""
        return result.error is ErrorCode.META_TEMPORARY and (retry_is_safe(reply.failure) or self._retry_unsure)
