"""pii_masking - hides phone numbers of any country before text leaves for the model, and puts them back.

Layer:   core
Stage:   V2-03B
Flags:   none
Raises:  never
Budget:  pure functions, one regex pass over the text
Tests:   tests/v2/core/test_pii_masking.py

A copy of V1 app/services/pii_masking.py (its "v2 scope"): the same public API (mask_phone_numbers and
MaskResult.restore) and the same answer on every case of tests/v2/fixtures/pii/masking_cases.json. V1 stays
frozen. Widening the masking (names, addresses) happens here in V2 (stage V2-20), never in V1.
The only code change is that _looks_like_phone is split in two, to fit the conventions' branch limit.

What counts as a phone number (checked after turning any Unicode decimal digit, Arabic-Indic or Persian, into 0-9):
  international  starts with "+" or "00", then 8-15 digits; spaces, dots, dashes and brackets between groups are fine
  national       one leading 0, then 9-11 digits in at most 5 groups
  bare           one run of 9-15 digits, or 3-6 groups of 2-4 digits joined by one separator, or the US "(415) 555-2671"
  neighbours     two numbers side by side are masked separately (the longest valid numbers win)

Why it errs towards masking: masking is reversible (restore puts the customer's own text back in the reply), so a
false positive costs the model a little context, while a false negative sends personal data to a third party.
Left alone on purpose: fewer than 9 digits (prices, years, order numbers, 8-digit dates), thousands-grouped amounts
("1,250,000"), dd-mm-yyyy and yyyy-mm-dd dates, times, coordinates, dotted IPv4 addresses.
Known and accepted: a bare 9+ digit number that is not a phone (a long order id) is masked too.
Not covered at all: payment card numbers (16+ digits), e-mail addresses, street addresses, names.
"""

import re
import unicodedata
from dataclasses import dataclass, field

# A run of digit groups with only space / NBSP / dot / dash / parentheses
# between them, optionally starting with "+" and/or "(". \d is Unicode-aware,
# so Arabic-Indic and Persian digits are candidates too. The only boundary
# is "not touching another digit" — letters on either side are fine (an
# Arabic "و" glued to a number, a Latin tag in front of it, …).
_SEPARATORS = r"[ \t\u00a0\u202f.\-()]"
_PHONE_PATTERN = re.compile(rf"(?<!\d)\+?\(?\d(?:{_SEPARATORS}*\d)*(?!\d)")

_DIGIT_GROUP = re.compile(r"\d+")
_IPV4 = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_US_PAREN_FORM = re.compile(r"\(\d{3}\)[ .\-\u00a0]*\d{3}[ .\-\u00a0]*\d{4}")

# Longest run of digit groups examined as ONE span (keeps the splitting step
# cheap on adversarial input; a real phone number has at most ~8 groups).
_MAX_GROUPS_PER_SPAN = 12


def _ascii_digits(text: str) -> str:
    """Convert every Unicode decimal digit (category Nd) to 0-9; leave all else as is."""
    return "".join(
        str(unicodedata.digit(ch)) if unicodedata.category(ch) == "Nd" else ch for ch in text
    )


def _looks_like_phone(core: str) -> bool:
    """`core` is already ASCII-digit-normalised (see _phone_spans)."""
    groups = _DIGIT_GROUP.findall(core)
    digits = "".join(groups)
    count = len(digits)

    if core.lstrip("(").startswith("+"):
        return 8 <= count <= 15 and len(groups) <= 8
    if digits.startswith("00"):
        return 8 <= count - 2 <= 15 and len(groups) <= 8
    if digits.startswith("0"):
        return 9 <= count <= 11 and len(groups) <= 5
    return _looks_like_bare_phone(core, groups, count)


def _looks_like_bare_phone(core: str, groups: list[str], count: int) -> bool:
    """A number with no "+", "00" or leading "0": one long run, the US form, or evenly grouped digits."""
    if len(groups) == 1:
        return 9 <= count <= 15
    if "(" in core:
        return bool(_US_PAREN_FORM.fullmatch(core))

    separators = set(re.findall(r"\D", core))
    return (
        len(separators) == 1
        and 3 <= len(groups) <= 6
        and 9 <= count <= 15
        and 1 <= len(groups[0]) <= 4
        and all(2 <= len(group) <= 4 for group in groups[1:])
    )


def _phone_spans(candidate: re.Match) -> list[tuple[int, int]]:
    """Longest valid phone numbers inside one candidate run, as absolute (start, end) offsets."""
    text = candidate.group(0)
    # Unicode digits map 1:1 to ASCII digits, so offsets in `norm` are offsets in `text`.
    norm = _ascii_digits(text)
    if _IPV4.fullmatch(norm):
        return []

    groups = list(_DIGIT_GROUP.finditer(norm))
    lead = norm[: groups[0].start()]  # what precedes the first digit: "", "+", "(", "+(" …
    spans: list[tuple[int, int]] = []

    i = 0
    while i < len(groups):
        last = min(len(groups) - 1, i + _MAX_GROUPS_PER_SPAN - 1)
        for j in range(last, i - 1, -1):
            end = groups[j].end()
            if i == 0:
                # Keep a leading "+" (it is part of the number). Keep a leading "(" ONLY for the
                # US form "(415) 555-2671"; otherwise it is ordinary punctuation, e.g. "(0999123456)".
                start = 0 if ("+" in lead or _US_PAREN_FORM.fullmatch(norm[:end])) else groups[0].start()
            else:
                start = groups[i].start()
            if _looks_like_phone(norm[start:end]):
                spans.append((candidate.start() + start, candidate.start() + end))
                i = j + 1
                break
        else:
            i += 1
    return spans


@dataclass
class MaskResult:
    masked_text: str
    _found: list[str] = field(default_factory=list)

    def restore(self, text: str) -> str:
        """Replaces every [PHONE_n] placeholder in `text` with the
        original number it stood for. Safe to call on text with no
        placeholders at all — it's a no-op then."""
        for i, original in enumerate(self._found, start=1):
            text = text.replace(f"[PHONE_{i}]", original)
        return text


def mask_phone_numbers(text: str) -> MaskResult:
    found: list[str] = []
    pieces: list[str] = []
    cursor = 0

    for candidate in _PHONE_PATTERN.finditer(text):
        for start, end in _phone_spans(candidate):
            found.append(text[start:end])
            pieces.append(text[cursor:start])
            pieces.append(f"[PHONE_{len(found)}]")
            cursor = end

    pieces.append(text[cursor:])
    return MaskResult(masked_text="".join(pieces), _found=found)
