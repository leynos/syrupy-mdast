"""Constructive Hypothesis strategies for nullable-member invariants.

Each strategy draws Markdown blocks that vary the optional members of NF-4 and
NF-5 and returns the source together with the model its property checks
against. Example: ``nullable_cases()`` draws a document of up to six blocks
separated by thematic breaks and reports the expected titles, alts, fences,
lists, and table alignments.
"""

from __future__ import annotations

import dataclasses
import string
import typing as typ
from functools import reduce

from hypothesis import strategies as st

from tests.support.wenmode_decision_strategies import NodeKind, phrase_strategy

type Alignment = typ.Literal["left", "center", "right"]

_NULLABLE_ALPHABET = string.ascii_lowercase + string.digits
_ALIGNS = st.sampled_from((None, "left", "center", "right"))
_DELIMITER_CELLS: dict[Alignment | None, str] = {
    None: "---",
    "left": ":---",
    "center": ":---:",
    "right": "---:",
}


@dataclasses.dataclass(frozen=True, slots=True)
class ListExpectation:
    """Expected ordered, start, and checked members of one list block."""

    ordered: bool
    start: int | None = None
    checked: tuple[bool | None, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class NullableCase:
    """A nullable-member source, or block fragment, with its member model."""

    source: str
    titles: tuple[tuple[NodeKind, str | None], ...] = ()
    image_alts: tuple[str, ...] = ()
    fences: tuple[tuple[str | None, str | None], ...] = ()
    lists: tuple[ListExpectation, ...] = ()
    tables: tuple[tuple[Alignment | None, ...], ...] = ()


def _draw_link_block(draw: st.DrawFn, kind: NodeKind) -> NullableCase:
    """Draw a direct link or image paragraph block."""
    text = draw(st.text(alphabet=string.ascii_letters, min_size=1, max_size=4))
    suffix = draw(st.text(alphabet=_NULLABLE_ALPHABET, min_size=1, max_size=6))
    url = f"/{suffix}"
    title_text = draw(phrase_strategy())
    suffix, title = {
        "absent": ("", None),
        "empty": (' ""', ""),
        "text": (f' "{title_text}"', title_text),
    }[draw(st.sampled_from(("absent", "empty", "text")))]
    prefix = "!" if kind == "image" else ""
    return NullableCase(
        f"{prefix}[{text}]({url}{suffix})",
        titles=((kind, title),),
        image_alts=(text,) if kind == "image" else (),
    )


def _draw_fence_block(draw: st.DrawFn) -> NullableCase:
    """Draw a fenced code block with optional language and meta."""
    mode = draw(st.sampled_from(("none", "lang", "meta")))
    lang = draw(st.sampled_from(("py", "md", "txt", "c")))
    meta = draw(phrase_strategy())
    info = {"none": "", "lang": lang, "meta": f"{lang} {meta}"}[mode]
    expected_lang = None if mode == "none" else lang
    expected_meta = meta if mode == "meta" else None
    return NullableCase(
        f"```{info}\ncode\n```", fences=((expected_lang, expected_meta),)
    )


def _draw_list_block(draw: st.DrawFn, *, ordered: bool) -> NullableCase:
    """Draw a three-item bullet or ordered list block."""
    first = draw(st.integers(min_value=0, max_value=9)) if ordered else 0
    lines: list[str] = []
    checked: list[bool | None] = []
    for index in range(3):
        marker = draw(st.sampled_from(("plain", "unchecked", "checked")))
        content = draw(st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=4))
        item, expected = {
            "plain": (content, None),
            "unchecked": (f"[ ] {content}", False),
            "checked": (f"[x] {content}", True),
        }[marker]
        checked.append(expected)
        if ordered:
            lines.append(f"{first + index}. {item}")
        else:
            lines.append(f"- {item}")
    expectation = ListExpectation(ordered, first if ordered else None, tuple(checked))
    return NullableCase(source="\n".join(lines), lists=(expectation,))


def _draw_table_block(draw: st.DrawFn) -> NullableCase:
    """Draw a pipe table block and its expected alignments."""
    columns = draw(st.integers(min_value=1, max_value=3))
    alignments = tuple(draw(_ALIGNS) for _ in range(3))[:columns]
    rows = (
        [f"h{index}" for index in range(columns)],
        [_DELIMITER_CELLS[align] for align in alignments],
        [f"v{index}" for index in range(columns)],
    )
    line = "\n".join("| " + " | ".join(cells) + " |" for cells in rows)
    return NullableCase(source=line, tables=(alignments,))


def _draw_nullable_blocks(draw: st.DrawFn) -> list[NullableCase]:
    """Draw the six block fragments of one nullable-member document."""
    return [
        _draw_link_block(draw, "link"),
        _draw_link_block(draw, "image"),
        _draw_fence_block(draw),
        _draw_list_block(draw, ordered=False),
        _draw_list_block(draw, ordered=True),
        _draw_table_block(draw),
    ]


def _combine_blocks(first: NullableCase, second: NullableCase) -> NullableCase:
    """Join two document fragments and concatenate their member models."""
    return NullableCase(
        f"{first.source}\n\n***\n\n{second.source}",
        first.titles + second.titles,
        first.image_alts + second.image_alts,
        first.fences + second.fences,
        first.lists + second.lists,
        first.tables + second.tables,
    )


@st.composite
def nullable_cases(draw: st.DrawFn) -> NullableCase:
    """Draw one nullable-member document and its member model."""
    mask = draw(st.integers(min_value=1, max_value=63))
    blocks = _draw_nullable_blocks(draw)
    selected = [block for index, block in enumerate(blocks) if mask & (1 << index)]
    merged = reduce(_combine_blocks, selected)
    return dataclasses.replace(merged, source=f"{merged.source}\n")
