"""Classify raw Wenmode trees against the ratified decision clauses.

Each classifier is a pure function over a decoded tree and returns violation
records naming the clause and the JSON path that breaks the rule. Example:
``classify("no-null-members", "NF-4.omitted", tree)`` reports a violation at
``"root.children[0].title"`` for a link carrying ``title: null``.

The ``html-escape-scope`` classifier accepts the evidence source as optional
context so it can tell parser-applied escaping from a literal ``&lt;`` entity
the source already contained.
"""

from __future__ import annotations

import dataclasses
import re
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from tests.support.strict_json import JSONValue
    from tests.support.wenmode_decision_model import ClassifierName

DISALLOWED_HTML_TAGS: tuple[str, ...] = (
    "title",
    "textarea",
    "style",
    "xmp",
    "iframe",
    "noembed",
    "noframes",
    "script",
    "plaintext",
)
_BLOCK_PARENTS = frozenset({
    "root",
    "blockquote",
    "listItem",
    "footnoteDefinition",
})
_REFERENCE_NODES = frozenset({"definition", "linkReference", "imageReference"})
_REFERENCE_MEMBERS = ("identifier", "label", "referenceType")
_FOOTNOTE_MEMBERS: dict[str, frozenset[str]] = {
    "footnoteReference": frozenset({"type", "identifier", "label"}),
    "footnoteDefinition": frozenset({"type", "identifier", "label", "children"}),
}
_ALIGNMENTS = frozenset({"left", "center", "right"})
_TYPE_1_START = re.compile(r"^<(?:script|pre|style|textarea)(?:\s|>|$)", re.IGNORECASE)
_TAG_PATTERN = "|".join(DISALLOWED_HTML_TAGS)
_RAW_TAG = re.compile(rf"<(?P<close>/)?(?:{_TAG_PATTERN})(?=[\s/>]|$)", re.IGNORECASE)
_ESCAPED_LT = re.compile(rf"&lt;(?=/?(?:{_TAG_PATTERN})(?=[\s/>]|$))", re.IGNORECASE)
_WHITESPACE_RUN = re.compile(r"\s+")


@dataclasses.dataclass(frozen=True, slots=True)
class Violation:
    """One clause violation at a path in a decoded raw tree."""

    clause: str
    path: str


@dataclasses.dataclass(frozen=True, slots=True)
class _Visit:
    """One typed node and its location during recursive traversal."""

    path: str
    node: dict[str, JSONValue]
    node_type: str
    parent_type: str | None


def _child_path(parent: str, key: str | int) -> str:
    """Return the JSON path of one mapping member or list element."""
    if isinstance(key, int):
        return f"{parent}[{key}]"
    return f"{parent}.{key}"


def _walk_nodes(
    value: JSONValue, path: str = "root", parent_type: str | None = None
) -> cabc.Iterator[_Visit]:
    """Yield typed nodes depth-first with their paths and parent types."""
    match value:
        case dict() as mapping:
            node_type = mapping.get("type")
            if isinstance(node_type, str):
                yield _Visit(path, mapping, node_type, parent_type)
                parent_type = node_type
            for key, member in mapping.items():
                yield from _walk_nodes(member, _child_path(path, key), parent_type)
        case list() as items:
            for index, item in enumerate(items):
                yield from _walk_nodes(item, _child_path(path, index), parent_type)
        case _:
            return


def _walk_mappings(
    value: JSONValue, path: str = "root"
) -> cabc.Iterator[tuple[str, dict[str, JSONValue]]]:
    """Yield every mapping recursively, including data and unknown members."""
    match value:
        case dict() as mapping:
            yield path, mapping
            for key, member in mapping.items():
                yield from _walk_mappings(member, _child_path(path, key))
        case list() as items:
            for index, item in enumerate(items):
                yield from _walk_mappings(item, _child_path(path, index))
        case _:
            return


def _reference_resolution(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Flag unresolved reference nodes and reference members on links."""
    violations: list[Violation] = []
    for visit in _walk_nodes(tree):
        if visit.node_type in _REFERENCE_NODES:
            violations.append(Violation(clause, visit.path))
        elif visit.node_type in {"link", "image"}:
            violations.extend(
                Violation(clause, f"{visit.path}.{member}")
                for member in _REFERENCE_MEMBERS
                if member in visit.node
            )
    return tuple(violations)


def _normalized_identifier(label: str) -> str:
    """Collapse whitespace and case-fold a label as Wenmode does."""
    return _WHITESPACE_RUN.sub(" ", label.strip()).casefold()


def _definition_identifier_matches(node: dict[str, JSONValue]) -> bool:
    """Return whether a definition's identifier folds its label."""
    identifier = node.get("identifier")
    label = node.get("label")
    return (
        isinstance(identifier, str)
        and isinstance(label, str)
        and identifier == _normalized_identifier(label)
    )


def _footnote_members(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Check footnote member sets and definition identifier folding."""
    violations: list[Violation] = []
    for visit in _walk_nodes(tree):
        expected = _FOOTNOTE_MEMBERS.get(visit.node_type)
        if expected is None:
            continue
        if frozenset(visit.node) != expected:
            violations.append(Violation(clause, visit.path))
        if visit.node_type == "footnoteDefinition" and not (
            _definition_identifier_matches(visit.node)
        ):
            violations.append(Violation(clause, f"{visit.path}.identifier"))
    return tuple(violations)


def _first_definitions(
    visits: tuple[_Visit, ...],
) -> dict[str, dict[str, JSONValue]]:
    """Index the first footnote definition for each identifier."""
    definitions: dict[str, dict[str, JSONValue]] = {}
    for visit in visits:
        if visit.node_type != "footnoteDefinition":
            continue
        identifier = visit.node.get("identifier")
        if isinstance(identifier, str):
            definitions.setdefault(identifier, visit.node)
    return definitions


def _reference_label_violation(
    clause: str,
    visit: _Visit,
    definitions: dict[str, dict[str, JSONValue]],
) -> Violation | None:
    """Return the provenance violation for one footnote reference, if any."""
    identifier = visit.node.get("identifier")
    if not isinstance(identifier, str) or identifier not in definitions:
        return Violation(clause, visit.path)
    if visit.node.get("label") != definitions[identifier].get("label"):
        return Violation(clause, f"{visit.path}.label")
    return None


def _footnote_label_provenance(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Check references repeat the first matching definition's label."""
    visits = tuple(_walk_nodes(tree))
    definitions = _first_definitions(visits)
    violations: list[Violation] = []
    for visit in visits:
        if visit.node_type != "footnoteReference":
            continue
        violation = _reference_label_violation(clause, visit, definitions)
        if violation is not None:
            violations.append(violation)
    return tuple(violations)


def _no_null_members(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Flag every mapping member whose value is null."""
    violations: list[Violation] = []
    for path, mapping in _walk_mappings(tree):
        violations.extend(
            Violation(clause, f"{path}.{key}")
            for key, member in mapping.items()
            if member is None
        )
    return tuple(violations)


def _image_alt_present(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Require every image node to carry a string alt member."""
    return tuple(
        Violation(clause, f"{visit.path}.alt")
        for visit in _walk_nodes(tree)
        if visit.node_type == "image" and not isinstance(visit.node.get("alt"), str)
    )


def _table_width(node: dict[str, JSONValue]) -> int | None:
    """Return the cell count of the first table row, or ``None``."""
    children = node.get("children")
    if not isinstance(children, list) or not children:
        return None
    first_row = children[0]
    if not isinstance(first_row, dict) or first_row.get("type") != "tableRow":
        return None
    cells = first_row.get("children")
    return len(cells) if isinstance(cells, list) else None


def _is_valid_alignment(entry: JSONValue) -> bool:
    """Return whether one table align entry is null or a known alignment."""
    return entry is None or (isinstance(entry, str) and entry in _ALIGNMENTS)


def _align_violations(clause: str, visit: _Visit) -> cabc.Iterator[Violation]:
    """Yield alignment violations for one table node."""
    align = visit.node.get("align")
    path = f"{visit.path}.align"
    if not isinstance(align, list):
        yield Violation(clause, path)
        return
    width = _table_width(visit.node)
    if width is None or len(align) != width:
        yield Violation(clause, path)
    for index, entry in enumerate(align):
        if not _is_valid_alignment(entry):
            yield Violation(clause, f"{path}[{index}]")


def _align_elements(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Check table align entries against the first row's cell count."""
    return tuple(
        violation
        for visit in _walk_nodes(tree)
        if visit.node_type == "table"
        for violation in _align_violations(clause, visit)
    )


def _is_type_one(value: str, visit: _Visit) -> bool:
    """Return whether one block html node begins with a type-1 opener."""
    # Wenmode allows leading spaces before the opener and requires a delimiter
    # after the complete tag name, so ``<prefix>`` is not ``<pre>``.
    return visit.parent_type in _BLOCK_PARENTS and (
        _TYPE_1_START.match(value.lstrip(" \t")) is not None
    )


def _escaped_marker_is_exact(node: dict[str, JSONValue]) -> bool:
    """Return whether a node's data marker is exactly ``{"escaped": True}``."""
    data = node.get("data")
    return (
        isinstance(data, dict) and set(data) == {"escaped"} and data["escaped"] is True
    )


def _escaped_from_source(value: str, source: str) -> bool:
    """Return whether a value's escaped tags came from parser filtering."""
    # A literal ``&lt;`` entity stays escaped in the value, so the value occurs
    # verbatim in the source; a filtered raw tag does not, but its unescaped
    # line does.
    if value in source:
        return False
    unescaped = _ESCAPED_LT.sub("<", value)
    return any(
        _RAW_TAG.search(line) and line in source for line in unescaped.splitlines()
    )


def _html_tag_kind(value: str, source: str | None) -> str:
    """Classify an html value as carrying raw, escaped, or no tags."""
    if _RAW_TAG.search(value):
        return "raw"
    if not _ESCAPED_LT.search(value):
        return "plain"
    if source is None or _escaped_from_source(value, source):
        return "escaped"
    return "plain"


def _marker_is_wrong(kind: str, *, has_data: bool, exact: bool) -> bool:
    """Return whether the data marker disagrees with the value's tag kind."""
    match kind:
        case "raw":
            return has_data and not exact
        case "escaped":
            return not has_data or not exact
        case _:
            return has_data


def _html_node_violations(
    clause: str, visit: _Visit, source: str | None
) -> cabc.Iterator[Violation]:
    """Yield escape-scope violations for one html node."""
    value = visit.node.get("value")
    path = visit.path
    if not isinstance(value, str):
        yield Violation(clause, f"{path}.value")
        return
    has_data = "data" in visit.node
    if _is_type_one(value, visit):
        if has_data:
            yield Violation(clause, f"{path}.data")
        return
    kind = _html_tag_kind(value, source)
    exact = _escaped_marker_is_exact(visit.node)
    if _marker_is_wrong(kind, has_data=has_data, exact=exact):
        yield Violation(clause, f"{path}.data")
    if kind == "raw":
        yield Violation(clause, f"{path}.value")


def _html_escape_scope(
    clause: str, tree: JSONValue, source: str | None = None
) -> tuple[Violation, ...]:
    """Apply the per-node HTML escape rule to every html node."""
    return tuple(
        violation
        for visit in _walk_nodes(tree)
        if visit.node_type == "html"
        for violation in _html_node_violations(clause, visit, source)
    )


_CLASSIFIERS: dict[
    ClassifierName, cabc.Callable[[str, JSONValue], tuple[Violation, ...]]
] = {
    "reference-resolution": _reference_resolution,
    "footnote-members": _footnote_members,
    "footnote-label-provenance": _footnote_label_provenance,
    "no-null-members": _no_null_members,
    "image-alt-present": _image_alt_present,
    "align-elements": _align_elements,
}


def classify(
    classifier: ClassifierName,
    clause: str,
    tree: JSONValue,
    *,
    source: str | None = None,
) -> tuple[Violation, ...]:
    """Return the violations one classifier finds in a raw tree.

    Parameters
    ----------
    classifier : ClassifierName
        One of the seven closed-set classifier names.
    clause : str
        Clause identifier recorded on every returned violation.
    tree : JSONValue
        Decoded raw Wenmode tree to inspect.
    source : str | None, optional
        Evidence source, for telling literal entities from applied escaping.

    Returns
    -------
    tuple[Violation, ...]
        Violations in document order; empty when the tree satisfies the rule.
        ``classify("align-elements", "NF-5.align-null", tree)`` reports a
        violation at ``"root.children[0].align"`` when the length disagrees
        with the first row.
    """
    if classifier == "html-escape-scope":
        return _html_escape_scope(clause, tree, source=source)
    return _CLASSIFIERS[classifier](clause, tree)
