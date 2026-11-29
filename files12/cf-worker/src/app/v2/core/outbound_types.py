"""outbound_types - plain values for sending a WhatsApp message: the account, the recipient, the result.

Layer:   core
Stage:   V2-03A
Flags:   none
Raises:  never
Budget:  none
Tests:   tests/v2/core/test_outbound_types.py
"""

from dataclasses import dataclass, field

from app.v2.core.errors import ErrorCode


@dataclass(frozen=True)
class MetaAccount:
    """The sending side: a business phone number id and the token allowed to use it. The token never shows in repr."""

    phone_number_id: str
    access_token: str = field(repr=False)


@dataclass(frozen=True)
class Recipient:
    """Who gets the message: a phone (digits only, no "+") and/or a BSUID. Meta lets the phone win when both are sent."""

    phone: str | None = None
    bsuid: str | None = None


@dataclass(frozen=True)
class SendResult:
    """What one send (or one mark-read) came to. `error` is None exactly when `ok` is True.

    Only codes, ids and counters live here: never a message text and never a token.
    """

    ok: bool
    error: ErrorCode | None = None
    message_id: str | None = None  # the wamid Meta gave the message we sent
    http_status: int | None = None  # the last HTTP status; None when no attempt got an answer
    meta_code: int | None = None  # Meta's own error.code, kept so V2-07 can alert on specific codes
    meta_subcode: int | None = None
    attempts: int = 0  # requests made = subrequests used
    elapsed_ms: int = 0
