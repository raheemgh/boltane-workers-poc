"""formatting - turns the Markdown a model writes into text that WhatsApp shows as intended.

Layer:   domain
Stage:   V2-04A
Flags:   none
Raises:  never
Budget:  pure string work on at most 4,096 characters, a fixed number of passes, no nested quantifiers
Tests:   tests/v2/response/test_formatting.py
"""

import re

from app.v2.core.safe import MAX_TEXT

MAX_FORMAT_CHARS = MAX_TEXT  # longer text is cut anyway before it is sent

# WhatsApp shows: *bold*  _italic_  ~strike~  `code`  ```block```  "- " and "1. " lists  "> " quotes.
# It does not show: **bold**, # headings, tables, [text](url), horizontal rules, HTML.
_OPEN, _CLOSE = "\ue000", "\ue001"  # wrap the index of a protected code span
_BOLD = "\ue002"  # stands for a WhatsApp bold star, so no later rule reads it as Markdown
_ESC_OPEN, _ESC_CLOSE = "\ue003", "\ue004"  # wrap a backslash-escaped character
_MARKERS = (_OPEN, _CLOSE, _BOLD, _ESC_OPEN, _ESC_CLOSE)

_FENCE = re.compile(r"```.*?```", re.DOTALL)
_FENCE_LANGUAGE = re.compile(r"^```[A-Za-z0-9_+#.-]{1,20}\n")
_INLINE_CODE = re.compile(r"`[^`\n]+`")
_PLACEHOLDER = re.compile(f"{_OPEN}(\\d+){_CLOSE}")
_HTML_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_HTML_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9]{0,15}(?:\s[^<>\n]{0,100})?/?>")
_RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_BULLET = re.compile(r"^\s*[-*+•]\s+(?:\[[ xX]\]\s+)?(.*)$")
_NUMBERED = re.compile(r"^\s*(\d{1,3})[.)]\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
_IMAGE = re.compile(r"!\[([^\]\n]{0,200})\]\((https?://[^\s)]{1,500})\)")
_LINK = re.compile(r"\[([^\]\n]{1,200})\]\((https?://[^\s)]{1,500})\)")
_ESCAPED = re.compile(r"\\([*_~`#>\[\]()\-|])")
_BOLD_STARS = re.compile(r"(?<![\w*])\*\*(?!\s)([^\n]{1,200}?)(?<!\s)\*\*(?![\w*])")
_BOLD_UNDERSCORES = re.compile(r"(?<![\w_])__(?!\s)([^\n]{1,200}?)(?<!\s)__(?![\w_])")
_STRIKE = re.compile(r"(?<!~)~~(?!\s)([^~\n]{1,200}?)(?<!\s)~~(?!~)")
_BLANK_RUNS = re.compile(r"\n{3,}")
_CELL_JOIN = " — "


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for marker in _MARKERS:
        text = text.replace(marker, "")
    return text


def _protect_code(text: str) -> tuple[str, list[str]]:
    """Swap code blocks and code spans for placeholders so no rule touches what is inside them."""
    stash: list[str] = []

    def keep(match: re.Match) -> str:
        block = match.group(0)
        if block.startswith("```"):
            block = _FENCE_LANGUAGE.sub("```\n", block)  # WhatsApp would show the language name
        stash.append(block)
        return f"{_OPEN}{len(stash) - 1}{_CLOSE}"

    text = _FENCE.sub(keep, text)
    return _INLINE_CODE.sub(keep, text), stash


def _restore_code(text: str, stash: list[str]) -> str:
    return _PLACEHOLDER.sub(lambda m: stash[int(m.group(1))], text)


def _strip_html(text: str) -> str:
    return _HTML_TAG.sub("", _HTML_BREAK.sub("\n", text))


def _bold_text(content: str) -> str:
    """The inside of a bold span; ***x*** (bold italic) loses its inner stars, WhatsApp has no such thing."""
    content = content.strip()
    if len(content) > 2 and content.startswith("*") and content.endswith("*"):
        content = content[1:-1].strip()
    return f"{_BOLD}{content}{_BOLD}"


def _bold_line(text: str) -> str:
    return f"{_BOLD}{text.replace('*', '').strip()}{_BOLD}"


def _table_line(line: str, following: str) -> str | None:
    """A table row as a list line; the header row (the one above the ---|--- row) as a bold line."""
    cells = [cell.strip() for cell in _TABLE_ROW.match(line).group(1).split("|") if cell.strip()]
    if not cells:
        return None
    joined = _CELL_JOIN.join(cells)
    is_header = "|" in following and _TABLE_SEPARATOR.match(following) is not None
    return _bold_line(joined) if is_header else f"- {joined}"


def _convert_line(line: str, following: str) -> str | None:
    """One Markdown line in WhatsApp form, or None to drop it (rules, table separators)."""
    if _RULE.match(line) or ("|" in line and _TABLE_SEPARATOR.match(line)):
        return None
    heading = _HEADING.match(line)
    if heading:
        return _bold_line(heading.group(1)) if heading.group(1).strip("*_ ") else None
    if _TABLE_ROW.match(line):
        return _table_line(line, following)
    quote = _QUOTE.match(line)
    if quote:
        return f"> {quote.group(1)}".rstrip()
    bullet = _BULLET.match(line)
    if bullet:
        return f"- {bullet.group(1)}".rstrip()
    numbered = _NUMBERED.match(line)
    if numbered:
        return f"{numbered.group(1)}. {numbered.group(2)}".rstrip()
    return line.rstrip()


def _convert_lines(text: str) -> str:
    lines = text.split("\n")
    converted = []
    for index, line in enumerate(lines):
        following = lines[index + 1] if index + 1 < len(lines) else ""
        result = _convert_line(line, following)
        if result is not None:
            converted.append(result)
    return "\n".join(converted)


def _link(match: re.Match) -> str:
    label, url = match.group(1).strip(), match.group(2)
    return url if not label or label.startswith("http") else f"{label}: {url}"


def _image(match: re.Match) -> str:
    alt, url = match.group(1).strip(), match.group(2)
    return f"{alt}: {url}" if alt else url


def _convert_inline(text: str) -> str:
    text = _IMAGE.sub(_image, text)
    text = _LINK.sub(_link, text)
    text = _ESCAPED.sub(lambda m: f"{_ESC_OPEN}{m.group(1)}{_ESC_CLOSE}", text)
    text = _BOLD_STARS.sub(lambda m: _bold_text(m.group(1)), text)
    text = _BOLD_UNDERSCORES.sub(lambda m: _bold_text(m.group(1)), text)
    text = _STRIKE.sub(lambda m: f"~{m.group(1).strip()}~", text)
    return text.replace(_BOLD, "*").replace(_ESC_OPEN, "").replace(_ESC_CLOSE, "")


def to_whatsapp(text: object) -> str:
    """Markdown in, WhatsApp text out. Anything that is not a str gives an empty string.

    Bold ** and __ become *, headings become a bold line, tables become list lines, links become "label: url",
    rules and HTML are dropped, `code` and ```blocks``` are kept as they are, and runs of blank lines shrink to one.
    A single *x* is left alone: a model told to write for WhatsApp means bold, and WhatsApp shows it as bold.
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    cleaned, stash = _protect_code(_normalize(text[:MAX_FORMAT_CHARS]))
    converted = _convert_inline(_convert_lines(_strip_html(cleaned)))
    return _BLANK_RUNS.sub("\n\n", _restore_code(converted, stash)).strip()
