"""trimming - cuts a reply the model left unfinished at its last full sentence, and fits text to WhatsApp.

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  pure string work, linear in the text length, no regex
Tests:   tests/v2/response/test_trimming.py
"""

import unicodedata

from app.v2.core.safe import MAX_TEXT

REPLY_LIMIT = MAX_TEXT  # WhatsApp's text limit
MIN_KEEP = 20  # a sentence cut is taken if it keeps this many characters, or two fifths of the text
SENTENCE_END = ".!?…؟۔"
_CLOSERS = "\"')]}»”’*_~`"
_LEAD_IN_ENDINGS = (":", "：")
_ENDING_SYMBOLS = "%"  # a percent sign is punctuation to Unicode, but "10%" is a complete ending
_MAX_LEAD_IN_DROPS = 3


def _is_ignorable(ch: str) -> bool:
    """A closing mark, or a symbol/mark/format character (emoji, currency sign, variation selector)."""
    return ch in _CLOSERS or ch in _ENDING_SYMBOLS or unicodedata.category(ch)[0] in ("S", "M", "C")


def _last_content_index(text: str) -> int:
    """Index of the last character that is not whitespace, a closer or a symbol; -1 if there is none."""
    index = len(text) - 1
    while index >= 0 and (text[index].isspace() or _is_ignorable(text[index])):
        index -= 1
    return index


def ends_cleanly(text: object) -> bool:
    """True if the text ends where a reader expects it to: a full stop, or a symbol such as an emoji or "$".

    An empty text counts as clean (there is nothing to cut). A text that ends in a letter, a digit, a comma
    or a colon does not. This is a heuristic: the model's own finish reason is the primary signal.
    """
    if not isinstance(text, str) or not text.strip():
        return True
    stripped = text.rstrip()
    index = _last_content_index(stripped)
    if index < 0:
        return True
    tail = stripped[index + 1:]
    tail_has_symbol = any(unicodedata.category(ch)[0] == "S" or ch in _ENDING_SYMBOLS for ch in tail)
    return stripped[index] in SENTENCE_END or tail_has_symbol


def _stops_sentence(text: str, index: int) -> bool:
    """The terminator at `index` ends a sentence: it is last, or followed by space, a closer or a symbol."""
    if index + 1 >= len(text):
        return True
    following = text[index + 1]
    return following.isspace() or _is_ignorable(following)


def _after_closers(text: str, index: int) -> int:
    while index < len(text) and _is_ignorable(text[index]) and not text[index].isspace():
        index += 1
    return index


def _sentence_cut(text: str) -> int:
    """Index just after the last full sentence of `text`; 0 when there is none."""
    for index in range(len(text) - 1, -1, -1):
        if text[index] in SENTENCE_END and _stops_sentence(text, index):
            return _after_closers(text, index + 1)
    return 0


def _line_cut(text: str) -> int:
    """Length of the text up to the last complete line; a line that ends with a colon is a lead-in, not complete."""
    index = text.rfind("\n")
    while index > 0:
        previous = text[:index].rstrip()
        if previous and not previous.endswith(_LEAD_IN_ENDINGS):
            return len(previous)
        index = text.rfind("\n", 0, index)
    return 0


def _best_cut(text: str) -> int:
    return max(_sentence_cut(text), _line_cut(text))


def _word_cut(text: str, min_keep: int) -> str:
    """Cut at the last whitespace; the text itself if that would keep fewer than `min_keep` characters."""
    index = max(text.rfind(" "), text.rfind("\n"))
    if index >= min_keep:
        return text[:index].rstrip()
    return text


def _worth_keeping(kept: str, whole: str, min_keep: int) -> bool:
    """A sentence cut is worth taking if it keeps `min_keep` characters or two fifths of the text."""
    return len(kept) >= min_keep or len(kept) * 5 >= len(whole) * 2


def trim_to_last_sentence(text: object, min_keep: int = MIN_KEEP) -> str:
    """Cut an unfinished reply (finish reason "length") at its last full sentence or complete line.

    A text that already ends cleanly is returned as it is. A dangling lead-in such as "Our items:" is dropped
    with the cut. When the cut would keep less than `min_keep` characters and less than two fifths of the text,
    the text is cut at its last word instead.
    No "..." is added.
    """
    if not isinstance(text, str):
        return ""
    stripped = text.rstrip()
    if ends_cleanly(stripped):
        return stripped
    kept = stripped[: _best_cut(stripped)].rstrip()
    for _ in range(_MAX_LEAD_IN_DROPS):
        if not kept.endswith(_LEAD_IN_ENDINGS):
            break
        kept = kept[: _best_cut(kept)].rstrip()
    return kept if _worth_keeping(kept, stripped, min_keep) else _word_cut(stripped, min_keep)


def fit_to_limit(text: object, limit: int = REPLY_LIMIT, reserve: int = 0) -> str:
    """The text, cut at a sentence boundary if it is longer than `limit - reserve` characters.

    `reserve` keeps room for something added afterwards, such as a footer.
    """
    if not isinstance(text, str):
        return ""
    stripped = text.strip()
    room = max(limit - max(reserve, 0), 1)
    if len(stripped) <= room:
        return stripped
    return trim_to_last_sentence(stripped[:room])
