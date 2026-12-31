"""Classify raw Wenmode trees against the ratified decision clauses.

Each classifier is a pure function over a decoded tree and returns violation
records naming the clause and the JSON path that breaks the rule. Example:
``classify("no-null-members", "NF-4.omitted", tree)`` reports a violation at
``"root.children[0].title"`` for a link carrying ``title: null``.

The ``html-escape-scope`` classifier stays pure over its inputs: callers pass
unfiltered reference ``html`` nodes from ``wenmode_decision_mismatch`` so
provenance never hides a parser call or source search inside a classifier.
"""

from __future__ import annotations

import re
import typing as typ

from tests.support.wenmode_decision_assignment import minimum_cost_assignment
from tests.support.wenmode_decision_labels import normalize_label
from tests.support.wenmode_decision_model import (
    NodeVisit,
    Violation,
    walk_mappings,
    walk_nodes,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from tests.support.strict_json import JSONValue
    from tests.support.wenmode_decision_model import ClassifierName

_REFERENCE_NODES = frozenset({"definition", "linkReference", "imageReference"})
_REFERENCE_MEMBERS = ("identifier", "label", "referenceType")
_FOOTNOTE_MEMBERS: dict[str, frozenset[str]] = {
    "footnoteReference": frozenset({"type", "identifier", "label"}),
    "footnoteDefinition": frozenset({"type", "identifier", "label", "children"}),
}
_ALIGNMENTS = frozenset({"left", "center", "right"})


def _reference_resolution(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Flag unresolved reference nodes and reference members on links."""
    violations: list[Violation] = []
    for visit in walk_nodes(tree):
        if visit.node_type in _REFERENCE_NODES:
            violations.append(Violation(clause, visit.path))
        elif visit.node_type in {"link", "image"}:
            violations.extend(
                Violation(clause, f"{visit.path}.{member}")
                for member in _REFERENCE_MEMBERS
                if member in visit.node
            )
    return tuple(violations)


def _definition_identifier_matches(node: dict[str, JSONValue]) -> bool:
    """Return whether a definition's identifier folds its label."""
    identifier, label = node.get("identifier"), node.get("label")
    return isinstance(identifier, str) and (
        isinstance(label, str) and identifier == normalize_label(label)
    )


def _footnote_members(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Check footnote member sets and definition identifier folding."""
    violations: list[Violation] = []
    for visit in walk_nodes(tree):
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
    visits: tuple[NodeVisit, ...],
) -> dict[str, dict[str, JSONValue]]:
    """Index the first footnote definition for each identifier."""
    definitions: dict[str, dict[str, JSONValue]] = {}
    for visit in visits:
        identifier = visit.node.get("identifier")
        if visit.node_type == "footnoteDefinition" and isinstance(identifier, str):
            definitions.setdefault(identifier, visit.node)
    return definitions


def _reference_label_violation(
    clause: str, visit: NodeVisit, definitions: dict[str, dict[str, JSONValue]]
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
    visits = tuple(walk_nodes(tree))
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
    return tuple(
        Violation(clause, f"{path}.{key}")
        for path, mapping in walk_mappings(tree)
        for key, member in mapping.items()
        if member is None
    )


def _image_alt_present(clause: str, tree: JSONValue) -> tuple[Violation, ...]:
    """Require every image node to carry a string alt member."""
    return tuple(
        Violation(clause, f"{visit.path}.alt")
        for visit in walk_nodes(tree)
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


def _align_violations(clause: str, visit: NodeVisit) -> cabc.Iterator[Violation]:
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
        for visit in walk_nodes(tree)
        if visit.node_type == "table"
        for violation in _align_violations(clause, visit)
    )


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
_BLOCK_PARENTS = frozenset({"root", "blockquote", "listItem", "footnoteDefinition"})
_TYPE_1_START = re.compile(r"^<(?:script|pre|style|textarea)(?:\s|>|$)", re.IGNORECASE)
_TAG_PATTERN = "|".join(DISALLOWED_HTML_TAGS)
_DISALLOWED_TAG_START = re.compile(
    rf"<(?=/?(?:{_TAG_PATTERN})(?:\s|/?>|$))", re.IGNORECASE
)
_ESCAPED_LT = re.compile(rf"&lt;(?=/?(?:{_TAG_PATTERN})(?:\s|/?>|$))", re.IGNORECASE)

_CLEAN, _MARKER, _VALUE, _DRIFT = range(4)


def _is_type_one(value: str, visit: NodeVisit) -> bool:
    """Return whether one block html node begins with a type-1 opener."""
    # Type-1 allows leading spaces and needs a delimiter after the tag.
    return visit.parent_type in _BLOCK_PARENTS and (
        _TYPE_1_START.match(value.lstrip(" \t")) is not None
    )


def _escaped_marker_is_exact(node: dict[str, JSONValue]) -> bool:
    """Return whether a node's data marker is exactly ``{"escaped": True}``."""
    data = node.get("data")
    return (
        isinstance(data, dict) and set(data) == {"escaped"} and data["escaped"] is True
    )


def _expected_html(reference: str, visit: NodeVisit) -> tuple[str, bool]:
    """Return the expected value and escaped flag for one reference node."""
    if _is_type_one(reference, visit):
        return reference, False
    filtered = _DISALLOWED_TAG_START.sub("&lt;", reference)
    return filtered, filtered != reference


def _marker_is_wrong(kind: str, *, has_data: bool, exact: bool) -> bool:
    """Return whether the data marker disagrees with the expected tag kind."""
    if kind == "raw":
        return has_data and not exact
    return (not has_data or not exact) if kind == "escaped" else has_data


def _html_tag_kind(value: str) -> str:
    """Classify an html value as carrying raw, escaped, or no tags."""
    if _DISALLOWED_TAG_START.search(value):
        return "raw"
    if _ESCAPED_LT.search(value):
        return "escaped"
    return "plain"


def _marker_violation(clause: str, kind: str, visit: NodeVisit) -> Violation | None:
    """Return a data-marker violation when the marker disagrees with kind."""
    is_wrong = _marker_is_wrong(
        kind,
        has_data="data" in visit.node,
        exact=_escaped_marker_is_exact(visit.node),
    )
    return Violation(clause, f"{visit.path}.data") if is_wrong else None


def _unreferenced_violations(
    clause: str, value: JSONValue, visit: NodeVisit
) -> tuple[Violation, ...]:
    """Return violations for one html node when no source is available."""
    if not isinstance(value, str):
        return (Violation(clause, f"{visit.path}.value"),)
    if _is_type_one(value, visit):
        return (
            (Violation(clause, f"{visit.path}.data"),) if "data" in visit.node else ()
        )
    kind = _html_tag_kind(value)
    violations: list[Violation] = []
    if kind == "raw":
        violations.append(Violation(clause, f"{visit.path}.value"))
    marker = _marker_violation(clause, kind, visit)
    if marker is not None:
        violations.append(marker)
    return tuple(violations)


def _reference_match(
    value: JSONValue, visit: NodeVisit, reference: dict[str, JSONValue]
) -> tuple[int, str, bool]:
    """Return drift severity, expected value, and escaped flag for one pair."""
    if not isinstance(value, str):
        return _DRIFT, "", False
    raw = reference.get("value")
    expected, escaped = (
        _expected_html(raw, visit) if isinstance(raw, str) else (value, False)
    )
    marker_wrong = _marker_is_wrong(
        "escaped" if escaped else "plain",
        has_data="data" in visit.node,
        exact=_escaped_marker_is_exact(visit.node),
    )
    if value == expected:
        return (_MARKER if marker_wrong else _CLEAN), expected, escaped
    is_escape = _html_tag_kind(value) == "raw" and not _is_type_one(value, visit)
    return (_VALUE if is_escape else _DRIFT), expected, escaped


def _matched_violations(
    clause: str, visit: NodeVisit, match: tuple[int, str, bool]
) -> tuple[Violation, ...]:
    """Return violations for one matched reference pair."""
    severity, _expected, escaped = match
    if severity == _DRIFT:
        if isinstance(visit.node.get("value"), str):
            return ()
        return (Violation(clause, f"{visit.path}.value"),)
    violations = (
        (Violation(clause, f"{visit.path}.value"),) if severity == _VALUE else ()
    )
    marker = _marker_violation(clause, "escaped" if escaped else "plain", visit)
    return violations + ((marker,) if marker is not None else ())


def _reference_violations(
    clause: str,
    visits: list[NodeVisit],
    reference_html: cabc.Sequence[dict[str, JSONValue]],
) -> tuple[Violation, ...]:
    """Match html nodes to references and report escape violations."""
    matches = [
        [
            _reference_match(visit.node.get("value"), visit, reference)
            for reference in reference_html
        ]
        for visit in visits
    ]
    scale = (len(matches) + 1) ** 3
    costs = [
        [
            match[0] * scale + (row_number - column) ** 2
            for column, match in enumerate(row_matches)
        ]
        for row_number, row_matches in enumerate(matches)
    ]
    assignment = minimum_cost_assignment(costs)
    return tuple(
        violation
        for row, visit in enumerate(visits)
        for violation in _matched_violations(
            clause, visit, matches[row][assignment[row]]
        )
    )


def _html_escape_scope(
    clause: str,
    tree: JSONValue,
    reference_html: cabc.Sequence[dict[str, JSONValue]] | None = None,
) -> tuple[Violation, ...]:
    """Apply the per-node HTML escape rule to every html node."""
    visits = [visit for visit in walk_nodes(tree) if visit.node_type == "html"]
    if reference_html is None:
        return tuple(
            violation
            for visit in visits
            for violation in _unreferenced_violations(
                clause, visit.node.get("value"), visit
            )
        )
    if len(reference_html) != len(visits):
        message = f"expected {len(reference_html)} html nodes, found {len(visits)}"
        raise ValueError(message)
    return _reference_violations(clause, visits, reference_html)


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
    reference_html: cabc.Sequence[dict[str, JSONValue]] | None = None,
) -> tuple[Violation, ...]:
    """Return the violations one classifier finds in a raw tree.

    ``reference_html`` holds unfiltered reference ``html`` nodes matched to
    the tree's nodes by minimum-cost assignment; a count mismatch raises
    ``ValueError``; ``classify("align-elements", "NF-5.align-null", tree)``
    reports a violation at ``"root.children[0].align"`` when the length
    disagrees with the first row.

    Returns
    -------
    tuple[Violation, ...]
        Violations in document order; empty when the tree satisfies the rule.
    """
    if classifier == "html-escape-scope":
        return _html_escape_scope(clause, tree, reference_html)
    return _CLASSIFIERS[classifier](clause, tree)
