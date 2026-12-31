"""Check generated decision-invariant trees against their strategy models.

Each property test parses a strategy source through the internal seam and
passes the raw tree and its model to one check in this module. Example:
``check_reference_case(case, tree)`` rejects a tree that still carries a
definition node or whose link text is not the reference spelling.
"""

from __future__ import annotations

import re
import typing as typ

from tests.support.strict_json import strict_json_equal
from tests.support.wenmode_decision_rules import classify

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from tests.support.strict_json import JSONValue
    from tests.support.wenmode_decision_model import ClassifierName
    from tests.support.wenmode_decision_nullable_strategies import NullableCase
    from tests.support.wenmode_decision_strategies import (
        FootnoteCase,
        ReferenceCase,
    )

_LINK_IMAGE = frozenset({"link", "image"})
_IMAGE = frozenset({"image"})
_CODE = frozenset({"code"})
_LIST = frozenset({"list"})
_TABLE = frozenset({"table"})
_REFERENCE = frozenset({"footnoteReference"})
_DEFINITION = frozenset({"footnoteDefinition"})
_ALIGN_TAIL = re.compile(r"align\[\d+\]")


def _assert_clean(
    classifier: ClassifierName, clause: str, tree: JSONValue, context: str
) -> None:
    """Require one decision classifier to find no violation in ``tree``."""
    violations = classify(classifier, clause, tree)
    assert not violations, f"{context} violates {clause}: {violations}"


def _typed_nodes(
    value: JSONValue, types: frozenset[str]
) -> cabc.Iterator[dict[str, JSONValue]]:
    """Yield mappings whose ``type`` is in ``types``, depth-first."""
    match value:
        case dict() as mapping:
            if mapping.get("type") in types:
                yield mapping
            for member in mapping.values():
                yield from _typed_nodes(member, types)
        case list() as items:
            for item in items:
                yield from _typed_nodes(item, types)


def _text_content(value: JSONValue) -> str:
    """Return concatenated ``value`` of every text node in document order."""
    match value:
        case dict() as mapping:
            if mapping.get("type") == "text":
                text = mapping.get("value")
                return text if isinstance(text, str) else ""
            return "".join(_text_content(member) for member in mapping.values())
        case list() as items:
            return "".join(_text_content(item) for item in items)
        case _:
            return ""


def check_reference_case(case: ReferenceCase, tree: JSONValue) -> None:
    """Require a parsed reference tree to satisfy every NF-2 invariant.

    Parameters
    ----------
    case : ReferenceCase
        Generated reference model: its source, form specification, and
        expected raw tree.
    tree : JSONValue
        Decoded raw parse of ``case.source``.

    Raises
    ------
    AssertionError
        If the tree violates ``reference-resolution`` or differs strictly
        from ``case.expected``.
    """
    _assert_clean(
        "reference-resolution",
        "NF-2.resolve",
        tree,
        f"reference form {case.spec.form!r}",
    )
    if not strict_json_equal(tree, case.expected):
        message = f"reference form {case.spec.form!r} drifted from expected tree"
        raise AssertionError(message)


def _root_children(tree: JSONValue) -> list[JSONValue]:
    """Return the root's children, or an empty list for a malformed root."""
    if not isinstance(tree, dict) or not isinstance(tree.get("children"), list):
        return []
    return typ.cast("list[JSONValue]", tree.get("children"))


def _root_paragraphs(tree: JSONValue) -> list[dict[str, JSONValue]]:
    """Return root-level paragraph nodes in document order."""
    return [
        child
        for child in _root_children(tree)
        if isinstance(child, dict) and child.get("type") == "paragraph"
    ]


def _assert_definition_placement(case: FootnoteCase, tree: JSONValue) -> None:
    """Require root-level definitions to sit before or after the paragraph."""
    definitions = ["footnoteDefinition"] * len(case.definitions)
    expected = (
        [*definitions, "paragraph"]
        if case.placement == "before"
        else ["paragraph", *definitions]
    )
    actual = [
        child.get("type") if isinstance(child, dict) else None
        for child in _root_children(tree)
    ]
    assert actual == expected, (
        f"root children {actual!r} must place definitions {case.placement!r} "
        "the reference paragraph"
    )


def _reference_observations(
    value: JSONValue,
    text: str,
    observed: list[tuple[str, object, object]],
) -> str:
    """Walk ``value`` in document order, recording text before each reference."""
    match value:
        case dict() as mapping:
            kind = mapping.get("type")
            if kind == "text":
                content = mapping.get("value")
                return text + (content if isinstance(content, str) else "")
            if kind == "footnoteReference":
                observed.append((text, mapping.get("identifier"), mapping.get("label")))
                return text
            for member in mapping.values():
                text = _reference_observations(member, text, observed)
            return text
        case list() as items:
            for item in items:
                text = _reference_observations(item, text, observed)
            return text
        case _:
            return text


def _assert_reference_identity(
    case: FootnoteCase, paragraph: dict[str, JSONValue]
) -> None:
    """Require references to match the model's order, labels, and text gaps."""
    spellings = {item.identifier: item.spelling for item in case.definitions}
    expected = [
        (reference.identifier, spellings[reference.identifier])
        for reference in case.references
    ]
    observed: list[tuple[str, object, object]] = []
    _reference_observations(paragraph, "", observed)
    assert len(observed) == len(expected), (
        f"expected {len(expected)} footnote references in the paragraph, "
        f"found {len(observed)}"
    )
    prefix = "start"
    for index, (identifier, label) in enumerate(expected):
        prefix = f"{prefix} r{index}"
        text, actual_identifier, actual_label = observed[index]
        assert text == prefix, (
            f"text before footnote reference {index} must be {prefix!r}, got {text!r}"
        )
        assert (actual_identifier, actual_label) == (identifier, label), (
            f"footnote reference {index} must be {(identifier, label)!r}, "
            f"got {(actual_identifier, actual_label)!r}"
        )


def _assert_reference_count(case: FootnoteCase, tree: JSONValue) -> None:
    """Require the tree to hold one footnote reference per model reference."""
    found = len(list(_typed_nodes(tree, _REFERENCE)))
    if found != len(case.references):
        message = f"expected {len(case.references)} footnote references, found {found}"
        raise AssertionError(message)


def check_footnote_case(case: FootnoteCase, tree: JSONValue) -> None:
    """Require a parsed footnote tree to satisfy every NF-3 invariant.

    Parameters
    ----------
    case : FootnoteCase
        Generated footnote model: its source, placement, definitions, and
        reference expectations.
    tree : JSONValue
        Decoded raw parse of ``case.source``.

    Raises
    ------
    AssertionError
        If the tree violates the structural, provenance, placement, identity,
        order, text-gap, or text-preservation invariants.
    """
    context = f"footnote placement {case.placement!r}"
    _assert_clean("footnote-members", "NF-3.structural", tree, context)
    _assert_clean("footnote-label-provenance", "NF-3.label-spelling", tree, context)
    _assert_definition_placement(case, tree)
    _assert_reference_count(case, tree)
    definitions = list(_typed_nodes(tree, _DEFINITION))
    actual_definitions = [
        (node.get("identifier"), node.get("label")) for node in definitions
    ]
    expected_definitions = [
        (definition.identifier, definition.spelling) for definition in case.definitions
    ]
    if actual_definitions != expected_definitions:
        message = "footnote definitions must keep source order, identifiers, labels"
        raise AssertionError(message)
    referenced = {reference.identifier for reference in case.references}
    actual_identifiers = {node.get("identifier") for node in definitions}
    for definition in case.definitions:
        if definition.identifier not in referenced:
            assert definition.identifier in actual_identifiers, (
                f"unused definition {definition.identifier!r} must remain present"
            )
    paragraphs = _root_paragraphs(tree)
    assert len(paragraphs) == 1, "one reference paragraph must remain at root level"
    _assert_reference_identity(case, paragraphs[0])
    text = _text_content(paragraphs[0])
    assert text == case.expected_text, (
        f"reference paragraph text {text!r} must equal {case.expected_text!r}"
    )
    if case.undefined_spelling is not None:
        token = f"[^{case.undefined_spelling}]"
        assert token in text, (
            f"undefined reference text {token!r} must survive in the paragraph"
        )


def _null_paths(value: JSONValue, path: str) -> list[str]:
    """Return JSON paths of every null value in a decoded tree."""
    match value:
        case None:
            return [path]
        case dict() as mapping:
            return [
                nested
                for key, member in mapping.items()
                for nested in _null_paths(member, f"{path}.{key}")
            ]
        case list() as items:
            return [
                nested
                for index, item in enumerate(items)
                for nested in _null_paths(item, f"{path}[{index}]")
            ]
        case _:
            return []


def _assert_lists_match(case: NullableCase, tree: JSONValue) -> None:
    """Require lists, their ordered and start members, and checked flags."""
    list_nodes = list(_typed_nodes(tree, _LIST))
    assert len(list_nodes) == len(case.lists), (
        f"expected {len(case.lists)} lists, found {len(list_nodes)}"
    )
    for index, (node, expectation) in enumerate(
        zip(list_nodes, case.lists, strict=True)
    ):
        assert node.get("ordered") is expectation.ordered, (
            f"list {index} ordered must be {expectation.ordered!r}"
        )
        expected_start = "absent" if expectation.start is None else expectation.start
        assert strict_json_equal(
            node.get("start") if "start" in node else "absent", expected_start
        ), f"list {index} start must be {expected_start!r}"
        items = typ.cast("list[dict[str, JSONValue]]", node.get("children"))
        actual_checked: JSONValue = [
            item.get("checked") if "checked" in item else "absent" for item in items
        ]
        expected_checked: JSONValue = [
            "absent" if value is None else value for value in expectation.checked
        ]
        assert strict_json_equal(actual_checked, expected_checked), (
            f"list {index} checked members must be {expected_checked!r}"
        )


def _assert_tables_match(case: NullableCase, tree: JSONValue) -> None:
    """Require table align arrays to equal the model's alignments."""
    table_nodes = list(_typed_nodes(tree, _TABLE))
    assert len(table_nodes) == len(case.tables), (
        f"expected {len(case.tables)} tables, found {len(table_nodes)}"
    )
    for index, (node, expected) in enumerate(
        zip(table_nodes, case.tables, strict=True)
    ):
        assert strict_json_equal(node.get("align"), list(expected)), (
            f"table {index} align must be {list(expected)!r}"
        )


def check_nullable_case(case: NullableCase, tree: JSONValue) -> None:
    """Require a parsed nullable-member tree to satisfy NF-4 and NF-5.

    Parameters
    ----------
    case : NullableCase
        Generated nullable-member model: its source and expected titles,
        alts, fences, lists, and tables.
    tree : JSONValue
        Decoded raw parse of ``case.source``.

    Raises
    ------
    AssertionError
        If a classifier, null placement, or member presence disagrees with
        the model.
    """
    for classifier, clause in (
        ("no-null-members", "NF-4.omitted"),
        ("image-alt-present", "NF-4.alt-present"),
        ("align-elements", "NF-5.align-null"),
    ):
        _assert_clean(classifier, clause, tree, "nullable document")
    for path in _null_paths(tree, "root"):
        if not _ALIGN_TAIL.fullmatch(path.rsplit(".", 1)[-1]):
            message = f"null value at {path} must be in align"
            raise AssertionError(message)
    titles = tuple(
        (node.get("type"), node.get("title"))
        for node in _typed_nodes(tree, _LINK_IMAGE)
    )
    assert titles == case.titles, f"title members {titles!r} must equal {case.titles!r}"
    alts = tuple(node.get("alt") for node in _typed_nodes(tree, _IMAGE))
    assert alts == case.image_alts, (
        f"image alts {alts!r} must equal {case.image_alts!r}"
    )
    fences = tuple(
        (node.get("lang"), node.get("meta")) for node in _typed_nodes(tree, _CODE)
    )
    assert fences == case.fences, f"fences {fences!r} must equal {case.fences!r}"
    _assert_lists_match(case, tree)
    _assert_tables_match(case, tree)
