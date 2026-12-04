"""non_text - what to do with each kind of WhatsApp message: answer it, acknowledge it once, or stay silent.

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  one set lookup
Tests:   tests/v2/response/test_non_text.py
"""

from dataclasses import dataclass

from app.v2.core.events import (
    TYPE_AUDIO,
    TYPE_BUTTON,
    TYPE_CONTACTS,
    TYPE_DOCUMENT,
    TYPE_IMAGE,
    TYPE_INTERACTIVE,
    TYPE_LOCATION,
    TYPE_ORDER,
    TYPE_REACTION,
    TYPE_STICKER,
    TYPE_SYSTEM,
    TYPE_TEXT,
    TYPE_UNSUPPORTED,
    TYPE_VIDEO,
    TYPE_WELCOME,
)
from app.v2.response.messages import KEY_NON_TEXT_ACK

ACTION_ANSWER = "answer"  # the model answers it, like a text
ACTION_ACK = "ack"  # one fixed message says that only text can be read for now
ACTION_IGNORE = "ignore"  # no reply: a reaction, a sticker, or news about the customer's account

# Together these three sets hold every type in core.events.MESSAGE_TYPES exactly once (a test checks it).
ANSWERED_TYPES = frozenset({TYPE_TEXT, TYPE_INTERACTIVE, TYPE_BUTTON, TYPE_LOCATION})
IGNORED_TYPES = frozenset({TYPE_REACTION, TYPE_STICKER, TYPE_SYSTEM, TYPE_WELCOME})
ACKNOWLEDGED_TYPES = frozenset(
    {TYPE_IMAGE, TYPE_AUDIO, TYPE_VIDEO, TYPE_DOCUMENT, TYPE_CONTACTS, TYPE_ORDER, TYPE_UNSUPPORTED}
)


@dataclass(frozen=True)
class NonTextPolicy:
    action: str
    message_key: str | None = None  # the messages.py key to send; set only for ACTION_ACK


def policy_for(message_type: object) -> NonTextPolicy:
    """The policy for a message type. A type that is not known is treated as unsupported and acknowledged."""
    kind = message_type if isinstance(message_type, str) else ""
    if kind in ANSWERED_TYPES:
        return NonTextPolicy(ACTION_ANSWER)
    if kind in IGNORED_TYPES:
        return NonTextPolicy(ACTION_IGNORE)
    return NonTextPolicy(ACTION_ACK, KEY_NON_TEXT_ACK)
