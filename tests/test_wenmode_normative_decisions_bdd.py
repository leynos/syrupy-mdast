"""Behavioural contract scenarios for Wenmode's ratified AST decisions.

These scenarios bind ``tests/features/wenmode_normative_decisions.feature``
and are contract scenarios for the internal seam, not acceptance tests of the
public package. Example: the attribution outline installs a regression double
and requires ``decision_mismatch`` to report exactly its recorded clause.
"""

from __future__ import annotations

import typing as typ
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

import syrupy_mdast._wenmode as wenmode_adapter
from tests.support.markdown_contract import JSONValue, all_mappings, node_mappings
from tests.support.markdown_contract_loading import load_corpus
from tests.support.strict_json import as_json_value, strict_json_equal
from tests.support.wenmode_decision_doubles import (
    PRESET_CONTROLS,
    REGRESSION_DOUBLES,
    PresetControl,
    RegressionDouble,
)
from tests.support.wenmode_decision_mismatch import decision_mismatch
from tests.support.wenmode_decision_model import (
    DecisionEvidence,
    corpus_evidence,
    probe_evidence,
)
from tests.support.wenmode_decision_rules import classify
from tests.support.wenmode_decisions import (
    load_decision_catalogue,
    select_decision_corpus_cases,
)

_FEATURE = Path(__file__).parent / "features" / "wenmode_normative_decisions.feature"
scenarios(str(_FEATURE))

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


@pytest.fixture
def scenario_state() -> dict[str, object]:
    """Hold evidence produced by the current decision scenario."""
    return {}


@pytest.fixture(scope="session")
def decision_evidence() -> dict[str, DecisionEvidence]:
    """Return every probe and selected corpus case keyed by evidence id."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    probes = tuple(probe_evidence(catalogue, probe) for probe in catalogue.probes)
    cases = tuple(
        corpus_evidence(catalogue, case)
        for case in select_decision_corpus_cases(corpus)
    )
    return {evidence.id: evidence for evidence in (*probes, *cases)}


def _parse(source: str) -> JSONValue:
    """Parse Markdown through the internal Wenmode seam."""
    return as_json_value(wenmode_adapter.parse_markdown(source), "actual tree")


def _state_evidence(scenario_state: dict[str, object]) -> DecisionEvidence:
    """Return the decision evidence selected by the scenario's Given step."""
    evidence = scenario_state.get("evidence")
    assert isinstance(evidence, DecisionEvidence), "evidence must be selected first"
    return evidence


def _state_tree(scenario_state: dict[str, object]) -> JSONValue:
    """Return the parsed tree stored by the scenario's When step."""
    assert "tree" in scenario_state, "the scenario must parse the evidence first"
    return typ.cast("JSONValue", scenario_state["tree"])


def _state_failing(scenario_state: dict[str, object]) -> frozenset[str]:
    """Return the evidence ids that mismatched in the CommonMark scenario."""
    failing = scenario_state.get("failing")
    assert isinstance(failing, frozenset), "evidence must be checked first"
    return failing


def _paragraph_texts(tree: JSONValue) -> list[str]:
    """Return concatenated text for every paragraph in document order."""
    return [
        "".join(
            str(node["value"])
            for node in node_mappings(paragraph)
            if node.get("type") == "text" and isinstance(node.get("value"), str)
        )
        for paragraph in node_mappings(tree)
        if paragraph.get("type") == "paragraph"
    ]


def _contains_null(value: JSONValue) -> bool:
    """Return whether any nested object member or list item is null."""
    match value:
        case None:
            return True
        case dict() as mapping:
            return any(_contains_null(member) for member in mapping.values())
        case list() as items:
            return any(_contains_null(item) for item in items)
        case _:
            return False


def _regression_double(description: str) -> RegressionDouble:
    """Return the recorded regression double with the given description."""
    matches = [d for d in REGRESSION_DOUBLES if d.description == description]
    assert len(matches) == 1, f"unknown regression double {description!r}"
    return matches[0]


def _preset_control(control_id: str) -> PresetControl:
    """Return the recorded preset control with the given identifier."""
    matches = [c for c in PRESET_CONTROLS if c.id == control_id]
    assert len(matches) == 1, f"unknown preset control {control_id!r}"
    return matches[0]


@given(parsers.parse('the decision evidence "{evidence_id}"'))
def select_decision_evidence(
    scenario_state: dict[str, object],
    decision_evidence: dict[str, DecisionEvidence],
    evidence_id: str,
) -> None:
    """Select one catalogue probe or selected corpus case by identifier."""
    assert evidence_id in decision_evidence, (
        f"unknown decision evidence {evidence_id!r}"
    )
    scenario_state["evidence"] = decision_evidence[evidence_id]


@when("the evidence is parsed through the internal Wenmode seam")
def parse_selected_evidence(scenario_state: dict[str, object]) -> None:
    """Parse the selected evidence source through the internal seam."""
    scenario_state["tree"] = _parse(_state_evidence(scenario_state).source)


@then(parsers.parse('the tree holds one link to "{url}" titled "{title}"'))
def tree_holds_one_link(
    scenario_state: dict[str, object], url: str, title: str
) -> None:
    """Require exactly one link with the named destination and title."""
    links = [
        node
        for node in node_mappings(_state_tree(scenario_state))
        if node.get("type") == "link"
    ]
    assert len(links) == 1, f"expected one link node, found {len(links)}"
    assert links[0].get("url") == url, f"link destination must be {url!r}"
    assert links[0].get("title") == title, f"link title must be {title!r}"


@then("the tree holds no definition, reference, identifier, or label member")
def tree_has_no_reference_members(scenario_state: dict[str, object]) -> None:
    """Require no definition/reference nodes or identifier/label members."""
    for mapping in all_mappings(_state_tree(scenario_state)):
        assert mapping.get("type") not in {
            "definition",
            "linkReference",
            "imageReference",
        }, f"unexpected reference node type {mapping.get('type')!r}"
        for member in ("identifier", "label", "referenceType"):
            assert member not in mapping, f"unexpected {member!r} member"


@then("the tree holds no link or image node")
def tree_has_no_link_or_image(scenario_state: dict[str, object]) -> None:
    """Require an unresolved reference to remain literal paragraph text."""
    found = [
        node.get("type")
        for node in node_mappings(_state_tree(scenario_state))
        if node.get("type") in {"link", "image"}
    ]
    assert not found, f"unresolved reference must not resolve, found {found!r}"


@then("the paragraph text equals the source line")
def paragraph_text_equals_source(scenario_state: dict[str, object]) -> None:
    """Require the unresolved evidence paragraph text to equal its source line."""
    evidence = _state_evidence(scenario_state)
    texts = _paragraph_texts(_state_tree(scenario_state))
    assert texts == [evidence.source.removesuffix("\n")], (
        f"paragraph text {texts!r} must equal the unresolved source line"
    )


@then(
    parsers.parse(
        'every footnote node has identifier "{identifier}" and label "{label}"'
    )
)
def footnote_nodes_have_labels(
    scenario_state: dict[str, object], identifier: str, label: str
) -> None:
    """Require every footnote reference and definition to share the spelling."""
    footnotes = [
        node
        for node in node_mappings(_state_tree(scenario_state))
        if node.get("type") in {"footnoteReference", "footnoteDefinition"}
    ]
    assert footnotes, "the evidence must contain footnote nodes"
    for node in footnotes:
        assert node.get("identifier") == identifier, (
            f"footnote identifier must be {identifier!r}"
        )
        assert node.get("label") == label, f"footnote label must be {label!r}"


@then("no member anywhere in the tree is null")
def tree_has_no_null_members(scenario_state: dict[str, object]) -> None:
    """Require the parsed tree to contain no null member or list item."""
    assert not _contains_null(_state_tree(scenario_state)), (
        "a null member was found in the parsed tree"
    )


@then("the ordered list starts at 0 and the task item is unchecked")
def falsy_list_members_are_kept(scenario_state: dict[str, object]) -> None:
    """Require the ordered start and unchecked task item while omissions stay."""
    nodes = node_mappings(_state_tree(scenario_state))
    ordered = [
        node for node in nodes if node.get("type") == "list" and node.get("ordered")
    ]
    assert len(ordered) == 1, f"expected one ordered list, found {len(ordered)}"
    assert strict_json_equal(ordered[0].get("start"), 0), (
        "the ordered list must start at the integer 0"
    )
    task_items = [
        node for node in nodes if node.get("type") == "listItem" and "checked" in node
    ]
    assert len(task_items) == 1, f"expected one task list item, found {len(task_items)}"
    assert task_items[0].get("checked") is False, "the task item must be unchecked"
    unordered = [
        node
        for node in nodes
        if node.get("type") == "list" and node.get("ordered") is False
    ]
    assert unordered, "the evidence must contain unordered lists"
    assert all("start" not in node for node in unordered), (
        "unordered lists must omit the start member"
    )


@then("the tree is one unescaped html node equal to the source")
def tree_is_unescaped_html(scenario_state: dict[str, object]) -> None:
    """Require one type-1 html node whose value is the unescaped source."""
    evidence = _state_evidence(scenario_state)
    nodes = [
        node
        for node in node_mappings(_state_tree(scenario_state))
        if node.get("type") == "html"
    ]
    assert len(nodes) == 1, f"expected one html node, found {len(nodes)}"
    assert nodes[0].get("value") == evidence.source, (
        "the type-1 html value must equal the source"
    )
    assert "data" not in nodes[0], "a type-1 html node must not be escaped"


@then("the single html node is marked escaped")
def html_node_is_marked_escaped(scenario_state: dict[str, object]) -> None:
    """Require the single html node to carry the exact escaped marker."""
    nodes = [
        node
        for node in node_mappings(_state_tree(scenario_state))
        if node.get("type") == "html"
    ]
    assert len(nodes) == 1, f"expected one html node, found {len(nodes)}"
    assert strict_json_equal(nodes[0].get("data"), {"escaped": True}), (
        "the html node must be marked escaped"
    )


@given(parsers.parse("a parser double that {regression}"))
def install_regression_double(
    scenario_state: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    regression: str,
) -> None:
    """Install the regression double that matches the scenario description."""
    _regression_double(regression).install(monkeypatch)


@when(parsers.parse('the decision evidence "{evidence_id}" is checked'))
def check_decision_evidence(
    scenario_state: dict[str, object],
    decision_evidence: dict[str, DecisionEvidence],
    evidence_id: str,
) -> None:
    """Check one evidence item through the seam and record its mismatch."""
    assert evidence_id in decision_evidence, (
        f"unknown decision evidence {evidence_id!r}"
    )
    evidence = decision_evidence[evidence_id]
    actual = _parse(evidence.source)
    scenario_state["evidence"] = evidence
    scenario_state["actual"] = actual
    scenario_state["mismatch"] = decision_mismatch(evidence, actual)


@then(parsers.parse('the check reports exactly the violated clause "{clause}"'))
def check_reports_exact_clause(scenario_state: dict[str, object], clause: str) -> None:
    """Require the mismatch check to attribute exactly the named clause."""
    evidence = _state_evidence(scenario_state)
    mismatch = scenario_state.get("mismatch")
    assert isinstance(mismatch, str), "the regression double must produce a mismatch"
    actual = typ.cast("JSONValue", scenario_state["actual"])
    reported = frozenset(
        item.id
        for item in evidence.clauses
        if item.classifier is not None
        and classify(item.classifier, item.id, actual, source=evidence.source)
    )
    expected = frozenset({clause})
    assert reported == expected, f"reported {sorted(reported)}, expected {clause}"
    assert f"violates {clause}" in mismatch, (
        f"the mismatch report must name {clause}: {mismatch}"
    )


@given("the internal seam uses Wenmode's CommonMark preset")
def install_commonmark_preset(
    scenario_state: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Install the recorded CommonMark preset over the internal seam."""
    _preset_control("commonmark").install(monkeypatch)


@when("every decision evidence item is checked")
def check_every_evidence_item(
    scenario_state: dict[str, object],
    decision_evidence: dict[str, DecisionEvidence],
) -> None:
    """Check every probe and selected corpus case through the seam."""
    failing = frozenset(
        evidence_id
        for evidence_id, evidence in decision_evidence.items()
        if decision_mismatch(evidence, _parse(evidence.source)) is not None
    )
    scenario_state["failing"] = failing


@then("the structural footnote, table alignment, and HTML escaping evidence fails")
def broken_decision_families_fail(
    scenario_state: dict[str, object],
    decision_evidence: dict[str, DecisionEvidence],
) -> None:
    """Require each broken family's evidence to mismatch under CommonMark."""
    failing = _state_failing(scenario_state)
    for family, clauses in _COMMONMARK_FAILING_FAMILIES.items():
        members = {
            evidence_id
            for evidence_id, evidence in decision_evidence.items()
            if clauses & {clause.id for clause in evidence.clauses}
        }
        assert members, f"the catalogue must contain {family} evidence"
        passing = sorted(members - failing)
        assert not passing, f"{family} evidence passed under CommonMark: {passing}"


@then("the ordinary reference evidence outside footnotes passes")
def ordinary_reference_evidence_passes(
    scenario_state: dict[str, object],
    decision_evidence: dict[str, DecisionEvidence],
) -> None:
    """Require ordinary reference evidence without footnotes to match."""
    failing = _state_failing(scenario_state)
    ordinary = {
        evidence_id
        for evidence_id, evidence in decision_evidence.items()
        if any(clause.id.startswith("NF-2.") for clause in evidence.clauses)
        and not any(clause.id.startswith("NF-3.") for clause in evidence.clauses)
    }
    assert ordinary, "the catalogue must contain ordinary reference evidence"
    failed = sorted(ordinary & failing)
    assert not failed, f"ordinary reference evidence failed under CommonMark: {failed}"
