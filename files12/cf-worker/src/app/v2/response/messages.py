"""messages - the fixed customer messages in Arabic and English, which error gets which, and the footer.

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  dictionary lookups only
Tests:   tests/v2/response/test_messages.py
"""

from app.v2.core.errors import ErrorCode
from app.v2.core.safe import MAX_TEXT
from app.v2.response.language import ARABIC, ENGLISH, normalize_language
from app.v2.response.trimming import fit_to_limit

KEY_TEMPORARY_FAILURE = "temporary_failure"
KEY_RATE_LIMITED = "rate_limited"
KEY_BUDGET_BLOCKED = "budget_blocked"
KEY_LIMIT_REACHED = "limit_reached"
KEY_TOO_LONG = "too_long"
KEY_NON_TEXT_ACK = "non_text_ack"

MESSAGES = {
    KEY_TEMPORARY_FAILURE: {
        ARABIC: "عذراً، تعذّر الرد الآن بسبب مشكلة مؤقتة. أعد إرسال رسالتك بعد قليل من فضلك.",
        ENGLISH: "Sorry, I couldn't reply right now because of a temporary problem. "
        "Please send your message again in a moment.",
    },
    KEY_RATE_LIMITED: {
        ARABIC: "وصلتني رسائلك، لكنها كثيرة في وقت قصير. انتظر لحظات ثم أرسل رسالتك التالية.",
        ENGLISH: "I received your messages, but there were many in a short time. "
        "Please wait a moment and then send your next message.",
    },
    KEY_BUDGET_BLOCKED: {
        ARABIC: "وصلنا إلى الحد الأقصى لهذه المحادثة. للمتابعة تواصل مع المتجر مباشرة أو أرسل رسالة جديدة لاحقاً.",
        ENGLISH: "We've reached the limit for this conversation. "
        "To continue, please contact the store directly or send a new message later.",
    },
    # Neutral on purpose: the customer is not told about the store's monthly plan (audit Q-18).
    KEY_LIMIT_REACHED: {
        ARABIC: "نعتذر، خدمة الرد الآلي غير متاحة الآن. تواصل مع المتجر مباشرة أو أعد المحاولة لاحقاً.",
        ENGLISH: "Sorry, the automatic reply service is not available right now. "
        "Please contact the store directly or try again later.",
    },
    KEY_TOO_LONG: {
        ARABIC: "رسالتك طويلة قليلاً عليّ. هل يمكنك اختصارها أو تقسيمها إلى أسئلة أقصر؟",
        ENGLISH: "Your message is a bit long for me. Could you shorten it or split it into shorter questions?",
    },
    KEY_NON_TEXT_ACK: {
        ARABIC: "وصلتني رسالتك، لكنني أستطيع حالياً قراءة الرسائل النصية فقط. اكتب لي سؤالك وسأساعدك بكل سرور.",
        ENGLISH: "I received your message, but I can only read text messages for now. "
        "Please type your question and I'll gladly help.",
    },
}

# The message to send when handling a customer message ended with this error, or None for "send nothing":
# the customer is blocked, nothing could be read, or the failure is in sending itself.
ERROR_KEYS: dict[ErrorCode, str | None] = {
    ErrorCode.CONFIG_MISSING: KEY_TEMPORARY_FAILURE,
    ErrorCode.CONFIG_INVALID: KEY_TEMPORARY_FAILURE,
    ErrorCode.CONFIG_FLAG_UNKNOWN: None,
    ErrorCode.DB_UNAVAILABLE: KEY_TEMPORARY_FAILURE,
    ErrorCode.DB_CONSTRAINT: KEY_TEMPORARY_FAILURE,
    ErrorCode.DB_UNEXPECTED: KEY_TEMPORARY_FAILURE,
    ErrorCode.INBOUND_MALFORMED: None,
    ErrorCode.INBOUND_STORE_UNKNOWN: None,
    ErrorCode.GATE_RATE_LIMITED: KEY_RATE_LIMITED,
    ErrorCode.GATE_CAP_REACHED: KEY_LIMIT_REACHED,
    ErrorCode.GATE_BLOCKED: None,
    ErrorCode.GATE_COST_GUARD: KEY_BUDGET_BLOCKED,
    ErrorCode.LLM_TIMEOUT: KEY_TEMPORARY_FAILURE,
    ErrorCode.LLM_EMPTY: KEY_TEMPORARY_FAILURE,
    ErrorCode.LLM_UPSTREAM: KEY_TEMPORARY_FAILURE,
    ErrorCode.LLM_AUTH: KEY_TEMPORARY_FAILURE,
    ErrorCode.META_AUTH: None,
    ErrorCode.META_WINDOW_CLOSED: None,
    ErrorCode.META_PERMANENT: None,
    ErrorCode.META_TEMPORARY: None,
    ErrorCode.META_PAYMENT: None,
    ErrorCode.META_OPTOUT: None,
    ErrorCode.META_UNSUPPORTED: None,
    ErrorCode.META_BSUID: None,
    ErrorCode.INTERNAL_DEADLINE: KEY_TEMPORARY_FAILURE,
    ErrorCode.INTERNAL_BUG: KEY_TEMPORARY_FAILURE,
}

# The low-tier branding footer (V1: package == "low-tier" only; the caller decides). The URL is the GitHub Pages
# site until a domain is bought; it can be overridden by the caller (V2-08 reads it from the Worker settings).
BRANDING_URL = "https://raheemgh.github.io/Boltane/"
_FOOTERS = {ARABIC: "🤖 مدعوم من Boltane — {url}", ENGLISH: "🤖 Powered by Boltane — {url}"}
_FOOTER_SEPARATOR = "\n\n"


def message(key: object, language: object = ARABIC) -> str:
    """The text for `key` in `language`. An unknown key gives the temporary-failure text; an unknown language Arabic."""
    texts = MESSAGES.get(key) if isinstance(key, str) else None
    return (texts or MESSAGES[KEY_TEMPORARY_FAILURE])[normalize_language(language)]


def key_for_error(code: object) -> str | None:
    """The message key to send for an error, or None when nothing should be sent."""
    return ERROR_KEYS.get(code) if isinstance(code, ErrorCode) else None


def message_for_error(code: object, language: object = ARABIC) -> str | None:
    """The customer text for an error, or None when nothing should be sent."""
    key = key_for_error(code)
    return None if key is None else message(key, language)


def branding_footer(language: object = ARABIC, url: object = BRANDING_URL) -> str:
    """"Powered by Boltane" in the customer's language; a bad `url` falls back to BRANDING_URL."""
    address = url if isinstance(url, str) and url.strip() else BRANDING_URL
    return _FOOTERS[normalize_language(language)].format(url=address.strip())


def with_footer(text: object, footer: str, limit: int = MAX_TEXT) -> str:
    """The reply followed by the footer, the reply cut at a sentence if both together would pass `limit`."""
    body = fit_to_limit(text, limit, reserve=len(footer) + len(_FOOTER_SEPARATOR))
    return f"{body}{_FOOTER_SEPARATOR}{footer}" if body else footer
