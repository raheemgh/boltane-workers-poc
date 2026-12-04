"""language - picks ar or en for a customer message, and the store's language when the evidence is thin.

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  one pass over at most 1,000 characters, no regex
Tests:   tests/v2/response/test_language.py
"""

import unicodedata
from dataclasses import dataclass

ARABIC = "ar"
ENGLISH = "en"
SUPPORTED = (ARABIC, ENGLISH)
DEFAULT_LANGUAGE = ARABIC  # ADR-7
MAX_SCAN = 1000  # characters looked at
MIN_ENGLISH_WORDS = 2  # common English words needed before a Latin text counts as English

_ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
_ARABIZI_DIGITS = frozenset("2356789")  # 3 = ع, 7 = ح, 5 = خ, ... as in 3ndak, 7abibi, sa7
_QUANTITY_SUFFIXES = frozenset(
    {"st", "nd", "rd", "th", "am", "pm", "kg", "g", "gb", "mb", "cm", "mm", "ml", "m", "x", "d", "k", "l", "s"}
)
_ENGLISH_WORDS = frozenset(
    {"the", "is", "are", "was", "were", "be", "you", "your", "we", "our", "they", "he", "she", "it", "its",
     "what", "which", "who", "how", "when", "where", "why", "do", "does", "did", "can", "could", "would",
     "should", "will", "please", "thanks", "thank", "hello", "hi", "hey", "price", "prices", "much", "many",
     "want", "need", "have", "has", "had", "there", "this", "that", "these", "those", "with", "for", "and",
     "or", "but", "not", "of", "to", "in", "on", "at", "from", "by", "about", "any", "some", "available",
     "open", "closed", "delivery", "order", "menu", "time", "today", "tomorrow", "me", "my", "i", "am", "if",
     "so", "also", "just", "get", "give", "tell", "know"}
)


@dataclass(frozen=True)
class Evidence:
    """What a text contains, counted in words."""

    arabic_words: int = 0
    latin_words: int = 0
    english_words: int = 0  # common English words among the Latin words
    arabizi_words: int = 0  # Latin words that use Arabic chat digits, such as 3ndak


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "'" or unicodedata.category(ch) == "Mn"


def _tokens(text: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for ch in text[:MAX_SCAN]:
        if _is_word_char(ch):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []
    if current:
        tokens.append("".join(current))
    return tokens


def _has_arabic(token: str) -> bool:
    return any(lo <= ord(ch) <= hi for ch in token for lo, hi in _ARABIC_RANGES)


def _has_latin(token: str) -> bool:
    return any(ch.isascii() and ch.isalpha() for ch in token)


def _next_to_letter(token: str, index: int) -> bool:
    before = index > 0 and token[index - 1].isalpha()
    after = index + 1 < len(token) and token[index + 1].isalpha()
    return before or after


def _is_arabizi(token: str) -> bool:
    """A Latin word with an Arabic chat digit beside a letter (3ndak, sa7), but not 2pm, 5kg or 3rd."""
    if not _has_latin(token):
        return False
    if token.lstrip("0123456789").lower() in _QUANTITY_SUFFIXES:
        return False
    return any(ch in _ARABIZI_DIGITS and _next_to_letter(token, i) for i, ch in enumerate(token))


def scan(text: object) -> Evidence:
    """Count the Arabic, Latin, common English and Arabizi words of a text."""
    if not isinstance(text, str):
        return Evidence()
    arabic = latin = english = arabizi = 0
    for token in _tokens(text):
        if _has_arabic(token):
            arabic += 1
        elif _has_latin(token):
            latin += 1
            english += token.lower() in _ENGLISH_WORDS
            arabizi += _is_arabizi(token)
    return Evidence(arabic, latin, english, arabizi)


def detect_language(text: object) -> str | None:
    """"ar" or "en" when the text gives clear evidence, else None.

    Arabic words win unless English clearly dominates. A Latin text is English only with at least two common
    English words and no Arabic chat digits (so "3ndak shu el price" is not English). One word like "hello"
    or "menu" is not enough.
    """
    found = scan(text)
    if found.arabic_words and (found.arabic_words >= found.latin_words or found.english_words < MIN_ENGLISH_WORDS):
        return ARABIC
    if found.latin_words and found.english_words >= MIN_ENGLISH_WORDS and not found.arabizi_words:
        return ENGLISH
    return None


def normalize_language(language: object) -> str:
    """`language` if it is a supported code, else the default (ADR-7: Arabic)."""
    return language if isinstance(language, str) and language in SUPPORTED else DEFAULT_LANGUAGE


def pick_language(text: object, default: object = DEFAULT_LANGUAGE) -> str:
    """The language of the text if it is clear, else the store's default language."""
    return detect_language(text) or normalize_language(default)
