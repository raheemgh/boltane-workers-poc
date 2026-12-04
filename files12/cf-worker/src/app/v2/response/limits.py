"""limits - the customer message length limit, counted in characters (replaces the length/4 token guess).

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  one len() call
Tests:   tests/v2/response/test_limits.py
"""

from dataclasses import dataclass

# V1 accepted up to 1,200 characters in practice (300 estimated tokens x 4). The same number, now explicit and
# independent of the language: Arabic text takes about 1.6 times more tokens than length/4 says (audit B4).
MAX_INPUT_CHARS = 1200


@dataclass(frozen=True)
class InputCheck:
    ok: bool
    length: int  # characters counted, surrounding whitespace excluded
    limit: int


def check_input(text: object, limit: int = MAX_INPUT_CHARS) -> InputCheck:
    """Is the customer text within `limit` characters? Anything that is not a str counts as empty."""
    length = len(text.strip()) if isinstance(text, str) else 0
    return InputCheck(length <= limit, length, limit)
