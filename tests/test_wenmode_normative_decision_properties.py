"""Prove the universal Wenmode AST decisions over generated grammars.

Each property draws a source from one invariant grammar and checks the raw
parse against its strategy model and the classifiers that the D14 controls
prove sensitive. Example:
``test_reference_forms_resolve_identically`` checks NF-2 over generated
reference forms and their direct equivalents.
"""

from __future__ import annotations

import typing as typ
from pathlib import Path

import pytest
from hypothesis import event, example, given, settings
from wenmode import Parser
from wenmode.presets import commonmark

from syrupy_mdast._wenmode import parse_markdown
from tests.support.markdown_contract_loading import load_corpus
from tests.support.strict_json import JSONValue, as_json_value, strict_json_equal
from tests.support.wenmode_decision_doubles import (
    REGRESSION_DOUBLES,
    RegressionDouble,
)
from tests.support.wenmode_decision_model import DecisionEvidence, probe_evidence
from tests.support.wenmode_decision_nullable_strategies import (
    ListExpectation,
    NullableCase,
    nullable_cases,
)
from tests.support.wenmode_decision_property_checks import (
    check_footnote_case,
    check_nullable_case,
    check_reference_case,
)
from tests.support.wenmode_decision_selection import select_decision_corpus_cases
from tests.support.wenmode_decision_strategies import (
    FootnoteCase,
    FootnoteName,
    ReferenceCase,
    ReferenceSpec,
    build_footnote_case,
    build_reference_case,
    footnote_cases,
    reference_cases,
)
from tests.support.wenmode_decisions import (
    load_corpus_evidence,
    load_decision_catalogue,
)

_REFERENCE_DIRECT = build_reference_case(ReferenceSpec("direct"))
_REFERENCE_FULL_IMAGE = build_reference_case(
    ReferenceSpec(
        "full",
        kind="image",
        text="alt",
        url="/p",
        title="two words",
        delimiter="double",
        placement="before",
    )
)
_REFERENCE_COLLAPSED = build_reference_case(
    ReferenceSpec(
        "collapsed",
        title="t",
        delimiter="single",
        placement="after",
    )
)
_REFERENCE_SHORTCUT_IMAGE = build_reference_case(
    ReferenceSpec(
        "shortcut",
        kind="image",
        label="item",
        spelling="ITEM",
        title="title",
        delimiter="paren",
        placement="before",
    )
)
_REFERENCE_UNDEFINED = build_reference_case(ReferenceSpec("shortcut", resolved=False))

_FOOTNOTE_BEFORE = build_footnote_case(
    "before",
    (FootnoteName("note", "Note"),),
    (FootnoteName("note", "NOTE"),),
)
_FOOTNOTE_AFTER = build_footnote_case(
    "after",
    (FootnoteName("alpha", "Alpha"), FootnoteName("bravo", "Bravo")),
    (FootnoteName("alpha", "Alpha"),),
    "ChArLiE",
)
_FOOTNOTE_ORDERED = build_footnote_case(
    "after",
    (FootnoteName("alpha", "Alpha"), FootnoteName("bravo", "Bravo")),
    (FootnoteName("alpha", "Alpha"), FootnoteName("bravo", "BRAVO")),
)

_NULL_EMPTY_TITLE = NullableCase(
    '[x](/u "")\n\n***\n\n```\ncode\n```\n',
    titles=(("link", ""),),
    fences=((None, None),),
)
_NULL_UNTITLED_LINK = NullableCase(
    '[x](/u)\n\n***\n\n![alt](/p "img")\n\n***\n\n```py\ncode\n```\n',
    titles=(("link", None), ("image", "img")),
    image_alts=("alt",),
    fences=(("py", None),),
)
_NULL_LISTS = NullableCase(
    "- [ ] a\n- [x] b\n- c\n\n***\n\n0. d\n\n***\n\n```md meta words\ncode\n```\n",
    fences=(("md", "meta words"),),
    lists=(
        ListExpectation(ordered=False, checked=(False, True, None)),
        ListExpectation(ordered=True, start=0, checked=(None,)),
    ),
)
_NULL_TABLE = NullableCase(
    '[x](/u "t")\n\n***\n\n| h0 | h1 | h2 | h3 |\n'
    "| --- | :--- | :---: | ---: |\n| v0 | v1 | v2 | v3 |\n",
    titles=(("link", "t"),),
    tables=((None, "left", "center", "right"),),
)


def _parse(source: str) -> JSONValue:
    """Parse Markdown through the internal seam and narrow its raw tree."""
    return as_json_value(parse_markdown(source), "actual tree")


def _emit_reference_events(case: ReferenceCase) -> None:
    """Record the reference classes exercised by one generated case."""
    event(f"form: {case.spec.form}")
    event(f"kind: {case.spec.kind}")
    event(f"title delimiter: {case.spec.delimiter}")
    event(f"definition placement: {case.spec.placement}")
    event(f"resolved: {case.spec.resolved}")


@given(case=reference_cases())
@settings(max_examples=100, deadline=None)
@example(case=_REFERENCE_DIRECT)
@example(case=_REFERENCE_FULL_IMAGE)
@example(case=_REFERENCE_COLLAPSED)
@example(case=_REFERENCE_SHORTCUT_IMAGE)
@example(case=_REFERENCE_UNDEFINED)
def test_reference_forms_resolve_identically(case: ReferenceCase) -> None:
    """Every reference form resolves and equals its direct equivalent."""
    _emit_reference_events(case)
    tree = _parse(case.source)
    check_reference_case(case, tree)
    if case.direct_source is not None:
        direct = _parse(case.direct_source)
        assert strict_json_equal(tree, direct), (
            f"{case.spec.form!r} form must be strictly equal to its direct form"
        )


def _emit_footnote_events(case: FootnoteCase) -> None:
    """Record the footnote classes exercised by one generated case."""
    spellings = {item.identifier: item.spelling for item in case.definitions}
    varied = any(
        reference.spelling != spellings[reference.identifier]
        for reference in case.references
    )
    used = {reference.identifier for reference in case.references}
    unused = any(item.identifier not in used for item in case.definitions)
    event(f"placement: {case.placement}")
    event(f"unused definitions: {unused}")
    event(f"undefined reference: {case.undefined_spelling is not None}")
    event(f"case-varied reference: {varied}")


@given(case=footnote_cases())
@settings(max_examples=100, deadline=None)
@example(case=_FOOTNOTE_BEFORE)
@example(case=_FOOTNOTE_AFTER)
def test_footnotes_stay_structural(case: FootnoteCase) -> None:
    """Footnotes stay structural, ordered, case-insensitive, and text-preserving."""
    _emit_footnote_events(case)
    tree = _parse(case.source)
    check_footnote_case(case, tree)


def _emit_optional_events(name: str, values: tuple[object | None, ...]) -> None:
    """Emit present or absent event labels for one optional member family."""
    if any(value is not None for value in values):
        event(f"optional {name}: present")
    if any(value is None for value in values):
        event(f"optional {name}: absent")


def _emit_nullable_events(case: NullableCase) -> None:
    """Record block families and nullable-member presence for one case."""
    for name, values in (
        ("title", tuple(title for _, title in case.titles)),
        ("lang", tuple(lang for lang, _ in case.fences)),
        ("meta", tuple(meta for _, meta in case.fences)),
        ("start", tuple(expectation.start for expectation in case.lists)),
        (
            "checked",
            tuple(
                checked for expectation in case.lists for checked in expectation.checked
            ),
        ),
        ("align null", tuple(align for table in case.tables for align in table)),
    ):
        _emit_optional_events(name, values)
    for kind in ("link", "image"):
        if any(node_kind == kind for node_kind, _ in case.titles):
            event(f"block: {kind}")
    if case.fences:
        event("block: fence")
    if any(not expectation.ordered for expectation in case.lists):
        event("block: bullet-list")
    if any(expectation.ordered for expectation in case.lists):
        event("block: ordered-list")
    if case.tables:
        event("block: table")


@given(case=nullable_cases())
@settings(max_examples=100, deadline=None)
@example(case=_NULL_EMPTY_TITLE)
@example(case=_NULL_UNTITLED_LINK)
@example(case=_NULL_LISTS)
@example(case=_NULL_TABLE)
def test_nullable_members_are_omitted(case: NullableCase) -> None:
    """Nullable members are present exactly when the source supplies them."""
    _emit_nullable_events(case)
    tree = _parse(case.source)
    check_nullable_case(case, tree)


def _regression_double(identifier: str) -> RegressionDouble:
    """Return the regression double with the given identifier."""
    return next(double for double in REGRESSION_DOUBLES if double.id == identifier)


def test_reference_check_rejects_kept_definitions_double(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The reference check rejects the kept-definitions regression double."""
    double = _regression_double("kept-definitions")
    double.install(monkeypatch)
    tree = _parse(_REFERENCE_FULL_IMAGE.source)
    with pytest.raises(AssertionError, match=r"NF-2\.resolve"):
        check_reference_case(_REFERENCE_FULL_IMAGE, tree)


def test_footnote_check_rejects_folded_labels_double(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The footnote check rejects the folded-labels regression double."""
    double = _regression_double("folded-labels")
    double.install(monkeypatch)
    tree = _parse(_FOOTNOTE_BEFORE.source)
    with pytest.raises(AssertionError, match=r"NF-3\.label-spelling"):
        check_footnote_case(_FOOTNOTE_BEFORE, tree)


def test_nullable_check_rejects_null_title_double(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The nullable check rejects the null-title regression double."""
    double = _regression_double("null-title")
    double.install(monkeypatch)
    tree = _parse(_NULL_UNTITLED_LINK.source)
    with pytest.raises(AssertionError, match=r"NF-4\.omitted"):
        check_nullable_case(_NULL_UNTITLED_LINK, tree)


def _swap_first_references(tree: JSONValue) -> JSONValue:
    """Swap the first two footnote references in the root paragraph."""
    assert isinstance(tree, dict), "parsed root must be a mapping"
    children = typ.cast("list[JSONValue]", tree["children"])
    paragraph = children[0]
    assert isinstance(paragraph, dict), "first root child must be a paragraph"
    paragraph_children = list(typ.cast("list[JSONValue]", paragraph["children"]))
    positions = [
        index
        for index, child in enumerate(paragraph_children)
        if isinstance(child, dict) and child.get("type") == "footnoteReference"
    ]
    assert len(positions) >= 2, "mutation needs two footnote references"
    first, second = positions[0], positions[1]
    paragraph_children[first], paragraph_children[second] = (
        paragraph_children[second],
        paragraph_children[first],
    )
    return {
        **tree,
        "children": [{**paragraph, "children": paragraph_children}, *children[1:]],
    }


def _move_definitions_before_paragraph(tree: JSONValue) -> JSONValue:
    """Move every root definition before the reference paragraph."""
    assert isinstance(tree, dict), "parsed root must be a mapping"
    children = typ.cast("list[JSONValue]", tree["children"])
    definitions = [
        child
        for child in children
        if isinstance(child, dict) and child.get("type") == "footnoteDefinition"
    ]
    others = [child for child in children if child not in definitions]
    return {**tree, "children": [*definitions, *others]}


def test_footnote_check_rejects_swapped_references() -> None:
    """References keep their model identity, order, and text gaps."""
    tree = _parse(_FOOTNOTE_ORDERED.source)
    check_footnote_case(_FOOTNOTE_ORDERED, tree)
    swapped = _swap_first_references(tree)

    with pytest.raises(AssertionError, match=r"footnote reference 0 must be"):
        check_footnote_case(_FOOTNOTE_ORDERED, swapped)


def test_footnote_check_rejects_moved_definitions() -> None:
    """Definitions stay on the model's side of the reference paragraph."""
    tree = _parse(_FOOTNOTE_ORDERED.source)
    moved = _move_definitions_before_paragraph(tree)

    with pytest.raises(AssertionError, match=r"must place definitions 'after'"):
        check_footnote_case(_FOOTNOTE_ORDERED, moved)


_FIXTURES = Path(__file__).parent / "fixtures"
_CORPUS_ROOT = _FIXTURES / "markdown_contract"
_CATALOGUE_PATH = _FIXTURES / "wenmode_decisions" / "probes.json"
_COMMONMARK_FAILING_FAMILIES = {
    "structural footnote": frozenset({
        "NF-3.structural",
        "NF-3.label-spelling",
        "NF-3.order",
        "NF-3.duplicate",
        "NF-3.unused",
        "NF-3.repeat",
    }),
    "table alignment": frozenset({"NF-5.align-null"}),
    "HTML escaping": frozenset({"NF-6.escaped"}),
}


def _all_evidence() -> tuple[DecisionEvidence, ...]:
    """Return every probe and selected corpus case as decision evidence."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    return (
        *(probe_evidence(catalogue, probe) for probe in catalogue.probes),
        *(
            load_corpus_evidence(catalogue, case)
            for case in select_decision_corpus_cases(corpus)
        ),
    )


def _commonmark_failing() -> frozenset[str]:
    """Return evidence ids whose strict trees CommonMark changes."""
    failing: set[str] = set()
    for item in _all_evidence():
        tree = as_json_value(
            Parser(commonmark(), positions=False).parse(item.source).to_ast(),
            "actual tree",
        )
        if not strict_json_equal(tree, item.expected):
            failing.add(item.id)
    return frozenset(failing)


def test_commonmark_keeps_ordinary_reference_evidence() -> None:
    """CommonMark breaks footnote, table, and HTML evidence but spares ordinary refs."""
    evidence = _all_evidence()
    failing = _commonmark_failing()
    for family, clause_ids in _COMMONMARK_FAILING_FAMILIES.items():
        members = {
            item.id
            for item in evidence
            if clause_ids & {clause.id for clause in item.clauses}
        }
        assert members, f"the catalogue must contain {family} evidence"
        passed = sorted(members - failing)
        assert not passed, f"{family} evidence passed under CommonMark: {passed}"
    ordinary = {
        item.id
        for item in evidence
        if any(clause.id.startswith("NF-2.") for clause in item.clauses)
        and not any(clause.id.startswith("NF-3.") for clause in item.clauses)
    }
    assert ordinary, "the catalogue must contain ordinary reference evidence"
    failed = sorted(ordinary & failing)
    assert not failed, f"ordinary reference evidence failed under CommonMark: {failed}"
