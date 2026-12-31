r"""Normalize footnote labels the way Wenmode 0.15.2 compares them.

Escaped punctuation and character references are decoded before whitespace
collapses and Unicode ``casefold()`` folds case. Example:
``normalize_label("A\\*B")`` returns ``"a*b"``.
"""

from __future__ import annotations

import html
import re
import string
from html.entities import html5

_WHITESPACE_RUN = re.compile(r"\s+")
_MAX_CODEPOINT = 0x10FFFF
_SURROGATE_START = 0xD800
_SURROGATE_END = 0xDFFF
_BACKSLASH_ESCAPE = re.compile(rf"\\([{re.escape(string.punctuation)}])")
_CHARACTER_REFERENCE = re.compile(
    r"&(?:#[xX][0-9A-Fa-f]+|#\d+|[A-Za-z][A-Za-z0-9]{1,31});"
)


def _decode_reference(match: re.Match[str]) -> str:
    """Decode one character reference as Wenmode 0.15.2 does."""
    raw = match.group(0)
    if not raw.startswith("&#"):
        return html.unescape(raw) if raw[1:] in html5 else raw
    codepoint = int(raw[3:-1], 16) if raw[2] in "xX" else int(raw[2:-1])
    if codepoint == 0:
        return "\ufffd"
    if codepoint > _MAX_CODEPOINT or _SURROGATE_START <= codepoint <= _SURROGATE_END:
        return raw
    return html.unescape(raw)


def normalize_label(label: str) -> str:
    """Decode escapes and references, collapse whitespace, and case-fold."""
    unescaped = _BACKSLASH_ESCAPE.sub(r"\1", label)
    decoded = _CHARACTER_REFERENCE.sub(_decode_reference, unescaped)
    return _WHITESPACE_RUN.sub(" ", decoded.strip()).casefold()
