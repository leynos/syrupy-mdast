"""Constructive Hypothesis strategies and models for decision invariants.

Each strategy draws Markdown that belongs to one invariant grammar and returns
the source together with the model its property checks against. Example:
``reference_cases()`` draws one reference form and returns its source and
direct-form counterpart.
"""

from __future__ import annotations

import dataclasses
import string
import typing as typ

from hypothesis import strategies as st

if typ.TYPE_CHECKING:
    from tests.support.strict_json import JSONValue

type ReferenceForm = typ.Literal["direct", "full", "collapsed", "shortcut"]
type ReferencePlacement = typ.Literal["before", "after", "none"]
type TitleDelimiter = typ.Literal["none", "double", "single", "paren"]
type NodeKind = typ.Literal["link", "image"]

_LABEL_ALPHABET = string.ascii_letters + string.digits
_DESTINATION_ALPHABET = string.ascii_lowercase + string.digits
_FOOTNOTE_LABEL_POOL = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot")
_UNDEFINED_LABEL_POOL = ("golf", "hotel", "india", "juliet")
_FORMS = st.sampled_from(("direct", "full", "collapsed", "shortcut"))
_KINDS = st.sampled_from(("link", "image"))
_PLACEMENTS: st.SearchStrategy[typ.Literal["before", "after"]] = st.sampled_from((
    "before",
    "after",
))
_DELIMITERS = st.sampled_from(("none", "double", "single", "paren"))
_LABELS = st.text(alphabet=_LABEL_ALPHABET, min_size=1, max_size=4)
_TEXT = st.text(alphabet=string.ascii_letters, min_size=1, max_size=4)
_URL = st.text(alphabet=_DESTINATION_ALPHABET, min_size=1, max_size=8)
_PHRASE = st.text(alphabet=string.ascii_letters + " ", min_size=1, max_size=8).map(
    lambda raw: " ".join(raw.split()) or "t"
)  # non-empty phrase


def _case_variant(canonical: str, mask: int) -> str:
    """Return ``canonical`` with each ASCII letter's case chosen by ``mask``."""
    return "".join(
        char.upper() if (mask >> index) & 1 else char.lower()
        for index, char in enumerate(canonical)
    )


@dataclasses.dataclass(frozen=True, slots=True)
class ReferenceSpec:
    """Semantic inputs that determine one reference-form source."""

    form: ReferenceForm
    kind: NodeKind = "link"
    label: str = "ab"
    spelling: str = "aB"
    text: str = "x"
    url: str = "/u"
    title: str | None = None
    delimiter: TitleDelimiter = "none"
    placement: ReferencePlacement = "none"
    resolved: bool = True


@dataclasses.dataclass(frozen=True, slots=True)
class ReferenceCase:
    """A generated reference source, its direct equivalent, and its expectation."""

    source: str
    direct_source: str | None
    expected: JSONValue
    spec: ReferenceSpec


_TITLE_FORMATS = {"double": ' "{}"', "single": " '{}'", "paren": " ({})"}


def _title_suffix(title: str | None, delimiter: TitleDelimiter) -> str:
    """Render the title suffix for a destination or definition line."""
    return "" if title is None else _TITLE_FORMATS.get(delimiter, "").format(title)


def _reference_line(spec: ReferenceSpec, *, direct: bool) -> str:
    """Render the use line, or its direct-form equivalent when ``direct``."""
    prefix = "!" if spec.kind == "image" else ""
    suffix = _title_suffix(spec.title, spec.delimiter)
    text = spec.text if spec.form in {"direct", "full"} else spec.spelling
    if direct or spec.form == "direct":
        return f"{prefix}[{text}]({spec.url}{suffix})"
    if spec.form == "full":
        return f"{prefix}[{spec.text}][{spec.spelling}]"
    if spec.form == "collapsed":
        return f"{prefix}[{spec.spelling}][]"
    return f"{prefix}[{spec.spelling}]"


def _expected_reference_tree(spec: ReferenceSpec, use_line: str) -> JSONValue:
    """Build the strict expected root tree for one reference spec."""
    node: dict[str, JSONValue]
    if not spec.resolved:
        node = {"type": "text", "value": use_line}
    else:
        text = spec.text if spec.form in {"direct", "full"} else spec.spelling
        if spec.kind == "image":
            node = {"type": "image", "url": spec.url, "alt": text}
        else:
            node = {
                "type": "link",
                "url": spec.url,
                "children": [{"type": "text", "value": text}],
            }
        if spec.title is not None:
            node["title"] = spec.title
    return {"type": "root", "children": [{"type": "paragraph", "children": [node]}]}


def build_reference_case(spec: ReferenceSpec) -> ReferenceCase:
    """Build the source, direct form, and expected tree for one reference spec."""
    use_line = _reference_line(spec, direct=False)
    expected = _expected_reference_tree(spec, use_line)
    if spec.form == "direct":
        return ReferenceCase(f"{use_line}\n", f"{use_line}\n", expected, spec)
    if not spec.resolved:
        return ReferenceCase(f"{use_line}\n", None, expected, spec)
    suffix = _title_suffix(spec.title, spec.delimiter)
    definition = f"[{spec.label}]: {spec.url}{suffix}"
    if spec.placement == "before":
        source = f"{definition}\n\n{use_line}\n"
    else:
        source = f"{use_line}\n\n{definition}\n"
    direct_source = f"{_reference_line(spec, direct=True)}\n"
    return ReferenceCase(source, direct_source, expected, spec)


def _draw_reference_use_state(
    draw: st.DrawFn, form: ReferenceForm
) -> tuple[str | None, TitleDelimiter, ReferencePlacement, bool]:
    """Draw title, delimiter, placement, and resolution for one form."""
    resolved_flag = draw(st.booleans())
    placement: ReferencePlacement = draw(_PLACEMENTS)
    delimiter: TitleDelimiter = draw(_DELIMITERS)
    title = draw(_PHRASE)
    if form != "direct" and not resolved_flag:
        return None, "none", "none", False
    placement = "none" if form == "direct" else placement
    if delimiter == "none":
        return None, "none", placement, True
    return title, delimiter, placement, True


@st.composite
def reference_cases(draw: st.DrawFn) -> ReferenceCase:
    """Draw one reference-form source and its model."""
    form: ReferenceForm = draw(_FORMS)
    kind: NodeKind = draw(_KINDS)
    label = draw(_LABELS)
    spelling = _case_variant(label, draw(st.integers(0, 127)))
    use = _draw_reference_use_state(draw, form)
    return build_reference_case(
        ReferenceSpec(form, kind, label, spelling, draw(_TEXT), f"/{draw(_URL)}", *use)
    )


@dataclasses.dataclass(frozen=True, slots=True)
class FootnoteName:
    """One footnote definition or reference identifier and source spelling."""

    identifier: str
    spelling: str


@dataclasses.dataclass(frozen=True, slots=True)
class FootnoteCase:
    """A generated footnote source with its structural model."""

    source: str
    expected_text: str
    placement: typ.Literal["before", "after"]
    definitions: tuple[FootnoteName, ...]
    references: tuple[FootnoteName, ...]
    undefined_spelling: str | None


def build_footnote_case(
    placement: typ.Literal["before", "after"],
    definitions: tuple[FootnoteName, ...],
    references: tuple[FootnoteName, ...],
    undefined_spelling: str | None = None,
) -> FootnoteCase:
    """Build the source and text model for one footnote document."""
    parts = ["start"]
    expected_parts = ["start"]
    for index, reference in enumerate(references):
        parts.append(f" r{index}[^{reference.spelling}]")
        expected_parts.append(f" r{index}")
    if undefined_spelling is not None:
        token = f" u[^{undefined_spelling}]"
        parts.append(token)
        expected_parts.append(token)
    parts.append(" end")
    expected_parts.append(" end")
    paragraph_line = "".join(parts)
    definition_lines = "\n\n".join(
        f"[^{definition.spelling}]: note {index}"
        for index, definition in enumerate(definitions)
    )
    if placement == "before":
        source = f"{definition_lines}\n\n{paragraph_line}\n"
    else:
        source = f"{paragraph_line}\n\n{definition_lines}\n"
    return FootnoteCase(
        source,
        "".join(expected_parts),
        placement,
        definitions,
        references,
        undefined_spelling,
    )


def _draw_footnote_definitions(
    draw: st.DrawFn,
) -> tuple[tuple[FootnoteName, ...], tuple[bool, ...]]:
    """Draw one to three definitions and their used flags."""
    count = draw(st.integers(min_value=1, max_value=3))
    pool = list(_FOOTNOTE_LABEL_POOL)
    labels = [
        pool.pop(draw(st.integers(min_value=0, max_value=limit))) for limit in (5, 4, 3)
    ]
    spellings = tuple(
        _case_variant(label, draw(st.integers(0, 127))) for label in labels
    )
    used_mask = draw(st.integers(min_value=0, max_value=3))
    definitions = tuple(
        FootnoteName(labels[index], spellings[index]) for index in range(count)
    )
    used = (True, *(bool(used_mask & (1 << (index - 1))) for index in range(1, count)))
    return definitions, used


def _draw_footnote_references(
    draw: st.DrawFn,
    definitions: tuple[FootnoteName, ...],
    used: tuple[bool, ...],
) -> tuple[FootnoteName, ...]:
    """Draw one or two references for each used definition."""
    counts = tuple(draw(st.integers(min_value=1, max_value=2)) for _ in range(3))
    vary_masks = tuple(draw(st.integers(min_value=0, max_value=3)) for _ in range(3))
    references: list[FootnoteName] = []
    for index, definition in enumerate(definitions):
        if not used[index]:
            continue
        for ref_index in range(counts[index]):
            vary = bool(vary_masks[index] & (1 << ref_index))
            spelling = definition.spelling.swapcase() if vary else definition.spelling
            references.append(FootnoteName(definition.identifier, spelling))
    return tuple(references)


@st.composite
def footnote_cases(draw: st.DrawFn) -> FootnoteCase:
    """Draw one footnote document and its structural model."""
    definitions, used = _draw_footnote_definitions(draw)
    references = _draw_footnote_references(draw, definitions, used)
    placement = draw(_PLACEMENTS)
    include_undefined = draw(st.booleans())
    undefined_index = draw(st.integers(min_value=0, max_value=3))
    undefined_mask = draw(st.integers(min_value=0, max_value=127))
    undefined = (
        _case_variant(_UNDEFINED_LABEL_POOL[undefined_index], undefined_mask)
        if include_undefined
        else None
    )
    return build_footnote_case(placement, definitions, references, undefined)


type Alignment = typ.Literal["left", "center", "right"]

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
    url = f"/{draw(st.text(alphabet=_DESTINATION_ALPHABET, min_size=1, max_size=6))}"
    title_text = draw(_PHRASE)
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
    meta = draw(_PHRASE)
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


@st.composite
def nullable_cases(draw: st.DrawFn) -> NullableCase:
    """Draw one nullable-member document and its member model."""
    mask = draw(st.integers(min_value=1, max_value=63))
    blocks = [
        _draw_link_block(draw, "link"),
        _draw_link_block(draw, "image"),
        _draw_fence_block(draw),
        _draw_list_block(draw, ordered=False),
        _draw_list_block(draw, ordered=True),
        _draw_table_block(draw),
    ]
    selected = [block for index, block in enumerate(blocks) if mask & (1 << index)]
    source = "\n\n***\n\n".join(block.source for block in selected) + "\n"
    return NullableCase(
        source,
        tuple(item for block in selected for item in block.titles),
        tuple(item for block in selected for item in block.image_alts),
        tuple(item for block in selected for item in block.fences),
        tuple(item for block in selected for item in block.lists),
        tuple(item for block in selected for item in block.tables),
    )
