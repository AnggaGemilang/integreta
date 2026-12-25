import re

# The closing sentence of a question-and-answer session. It must stand as the
# last paragraph and read exactly like this - users are taught to type the word
# inside it. The wording stays in Indonesian: employees read it on WhatsApp.
CLOSING_SENTENCE = "Ada lagi yang mau ditanyakan? Kalau sudah cukup, ketik *SUDAH*."

SOURCE_MARKER = "Sumber:"

_MARKDOWN_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.DOTALL)
_MARKDOWN_HEADING_RE = re.compile(r"^#{1,6}\s*", re.MULTILINE)
_DASHES_RE = re.compile(r"[—–]")
_WS_ONLY_LINE_RE = re.compile(r"^[ \t]+$", re.MULTILINE)
_MANY_BLANKS_RE = re.compile(r"\n{3,}")


def to_single_asterisk_bold(text: str, bold_char: str = "*") -> str:
    """Turn Markdown's double-asterisk bold into a single one, since WhatsApp
    shows double asterisks literally. Repeated until stable so ****x**** is
    cleaned too - one pass only peels off a single layer."""
    previous = None
    while previous != text:
        previous = text
        text = _MARKDOWN_BOLD_RE.sub(rf"{bold_char}\1{bold_char}", text)
    return text


def strip_markdown_headings(text: str) -> str:
    """Drop heading hashes - WhatsApp does not know them and the user sees the
    raw hash marks."""
    return _MARKDOWN_HEADING_RE.sub("", text)


def replace_dashes(text: str) -> str:
    """Replace em and en dashes with a plain hyphen. In some WhatsApp fonts the
    two look too much like a long minus sign and read as noise."""
    return _DASHES_RE.sub("-", text)


def collapse_blank_lines(text: str) -> str:
    """Tidy blank lines: a line holding only spaces becomes truly empty
    (WhatsApp does not treat it as a paragraph break), at most one blank line in
    a row, and no blank line at the end."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _WS_ONLY_LINE_RE.sub("", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = _MANY_BLANKS_RE.sub("\n\n", text)
    return text.strip("\n")


def split_paragraph_before(text: str, marker: str) -> str:
    """Make sure the marker starts its own paragraph. Used for the "Sumber:"
    section, which the model often glues onto the end of the answer."""
    index = text.find(marker)
    if index <= 0:
        return text

    before = text[:index].rstrip()
    after = text[index:]
    if not before:
        return after
    return f"{before}\n\n{after}"


def ensure_trailing_paragraph(text: str, closing: str) -> str:
    """Make the closing sentence the last paragraph, exactly once.

    Occurrences elsewhere are removed first, so it is not duplicated when the
    model already wrote it mid-answer."""
    body = text.replace(closing, "").strip()
    if not body:
        return closing
    return f"{body}\n\n{closing}"


def truncate(text: str, max_chars: int) -> str:
    """Cut text that runs too long. max_chars <= 0 means no limit."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def normalize_whatsapp(
    text: str,
    *,
    bold_char: str = "*",
    strip_headings: bool = True,
    source_marker: str | None = SOURCE_MARKER,
    closing: str | None = None,
    max_chars: int = 0,
) -> str:
    """The WhatsApp formatting safety net for EVERY outgoing message, not only
    model output - system messages such as greetings and lesson feedback pass
    through here too. Relying on the model to obey the system prompt proved not
    to be enough.

    closing=None is for system messages that must not end with an invitation to
    ask again (the greeting, "number not registered", keyword hints)."""
    text = to_single_asterisk_bold(text, bold_char)
    if strip_headings:
        text = strip_markdown_headings(text)
    text = replace_dashes(text)
    text = collapse_blank_lines(text)

    if source_marker:
        text = split_paragraph_before(text, source_marker)

    if closing:
        text = ensure_trailing_paragraph(text, closing)

    # Truncated after tidying, so the character limit counts the final text.
    return truncate(collapse_blank_lines(text), max_chars)
