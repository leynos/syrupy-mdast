"""Prove ratified Wenmode AST decisions through raw parses and controls.

Example: ``test_probe_matches_ratified_decision`` parses each hand-authored
probe through the internal seam and compares its raw tree strictly with the
reviewed expected tree.
"""

from __future__ import annotations

import dataclasses
import itertools
import typing as typ
from pathlib import Path

import pytest
from wenmode.presets import GFM_DISALLOWED_HTML_TAGS

from syrupy_mdast._wenmode import parse_markdown
from tests.support.markdown_contract import (
    CaseRecord,
    ContractCorpus,
    JSONValue,
    RelationKind,
    RelationRecord,
    node_mappings,
    read_source,
)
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
    DecisionCatalogue,
    DecisionEvidence,
    corpus_evidence,
    probe_evidence,
)
from tests.support.wenmode_decision_rules import DISALLOWED_HTML_TAGS, classify
from tests.support.wenmode_decisions import (
    load_decision_catalogue,
    select_decision_corpus_cases,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_CORPUS_ROOT = Path(__file__).parent / "fixtures" / "markdown_contract"
_CATALOGUE_PATH = (
    Path(__file__).parent / "fixtures" / "wenmode_decisions" / "probes.json"
)
_NF_DECISION_RULES = frozenset(f"NF-{number}" for number in range(2, 8))
_TRANSFORMATION_RULES = frozenset({
    "remove-position",
    "remove-empty-data",
    "merge-plain-text",
    "normalize-line-endings",
    "order-members",
})
_GFM_SPECIFICATION_TAGS = (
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


@dataclasses.dataclass(frozen=True, slots=True)
class _Loaded:
    """Loaded corpus and catalogue, or the located catalogue load error."""

    corpus: ContractCorpus | None
    catalogue: DecisionCatalogue | None
    error: str | None


@dataclasses.dataclass(frozen=True, slots=True)
class _EvidenceParam:
    """One parametrized evidence item, or a single load-error failure."""

    evidence: DecisionEvidence | None
    error: str | None


def _load_corpus_and_catalogue() -> _Loaded:
    """Load the corpus and catalogue, capturing located loader errors."""
    corpus: ContractCorpus | None = None
    try:
        corpus = load_corpus(_CORPUS_ROOT)
        catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    except (OSError, TypeError, ValueError) as error:
        return _Loaded(
            corpus=corpus,
            catalogue=None,
            error=f"{type(error).__name__}: {error}",
        )
    return _Loaded(corpus=corpus, catalogue=catalogue, error=None)


_LOADED = _load_corpus_and_catalogue()


def _load_error() -> str:
    """Return the located load failure, or a fallback message."""
    return _LOADED.error or "decision catalogue failed to load"


def _probe_params() -> tuple[_EvidenceParam, ...]:
    """Build one evidence parameter per probe or a single load-error parameter."""
    catalogue = _LOADED.catalogue
    if catalogue is None:
        return (_EvidenceParam(None, _load_error()),)
    return tuple(
        _EvidenceParam(probe_evidence(catalogue, probe), None)
        for probe in catalogue.probes
    )


def _corpus_params() -> tuple[_EvidenceParam, ...]:
    """Build one evidence parameter per selected case or a load-error parameter."""
    corpus = _LOADED.corpus
    catalogue = _LOADED.catalogue
    if corpus is None or catalogue is None:
        return (_EvidenceParam(None, _load_error()),)
    return tuple(
        _EvidenceParam(corpus_evidence(catalogue, case), None)
        for case in select_decision_corpus_cases(corpus)
    )


_PROBE_PARAMS = _probe_params()
_CORPUS_PARAMS = _corpus_params()
_ALL_PARAMS = (
    (_EvidenceParam(None, _load_error()),)
    if _LOADED.catalogue is None or _LOADED.corpus is None
    else _PROBE_PARAMS + _CORPUS_PARAMS
)


def _param_id(item: _EvidenceParam) -> str:
    """Return a pytest id naming the evidence or the load-error parameter."""
    if item.evidence is None:
        return "catalogue-load-error"
    return item.evidence.id


def _require_evidence(item: _EvidenceParam) -> DecisionEvidence:
    """Return the parametrized evidence or fail with the loader message."""
    if item.evidence is None:
        pytest.fail(item.error or "decision catalogue failed to load")
    return item.evidence


def _require_catalogue() -> DecisionCatalogue:
    """Return the loaded catalogue or fail with its located loader message."""
    catalogue = _LOADED.catalogue
    if catalogue is None:
        pytest.fail(_load_error())
    return catalogue


def _require_corpus() -> ContractCorpus:
    """Return the loaded corpus or fail with its located loader message."""
    corpus = _LOADED.corpus
    if corpus is None:
        pytest.fail(_load_error())
    return corpus


def _parse(source: str) -> JSONValue:
    """Parse Markdown through the internal seam and narrow its raw tree."""
    return as_json_value(parse_markdown(source), "actual tree")


@pytest.mark.parametrize("item", _PROBE_PARAMS, ids=_param_id)
def test_probe_matches_ratified_decision(item: _EvidenceParam) -> None:
    """Each probe's raw parse strictly equals its authored expected tree."""
    evidence = _require_evidence(item)
    mismatch = decision_mismatch(evidence, _parse(evidence.source))
    assert mismatch is None, f"probe {evidence.id!r} must match: {mismatch}"


@pytest.mark.parametrize("item", _CORPUS_PARAMS, ids=_param_id)
def test_corpus_case_matches_raw_parse(item: _EvidenceParam) -> None:
    """Each selected corpus case's raw parse strictly equals its golden."""
    evidence = _require_evidence(item)
    mismatch = decision_mismatch(evidence, _parse(evidence.source))
    assert mismatch is None, f"case {evidence.id!r} must match: {mismatch}"


@pytest.mark.parametrize("item", _ALL_PARAMS, ids=_param_id)
def test_evidence_satisfies_clause_classifiers(item: _EvidenceParam) -> None:
    """Every evidence item satisfies each classifier of its declared clauses."""
    evidence = _require_evidence(item)
    actual = _parse(evidence.source)

    for clause in evidence.clauses:
        if clause.classifier is None:
            continue
        violations = classify(
            clause.classifier, clause.id, actual, source=evidence.source
        )
        assert not violations, (
            f"evidence {evidence.id!r} violates {clause.id}: {violations}"
        )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("[^Ä]: note\n\nx[^Ä]\n", ("ä", "Ä")),
        ("[^&amp;amp;]: note\n\nx[^&amp;]\n", ("&", "&amp;")),
        ("[^a\\*b]: note\n\nx[^a\\*b]\n", ("a*b", "a*b")),
        ("[^&#65;]: note\n\nx[^A]\n", ("a", "A")),
    ],
)
def test_footnote_label_normalization_matches_classifier(
    source: str, expected: tuple[str, str]
) -> None:
    """Wenmode 0.15.2 label normalization matches the classifier."""
    tree = _parse(source)
    node = next(n for n in node_mappings(tree) if n.get("type") == "footnoteDefinition")
    actual = (node.get("identifier"), node.get("label"))
    assert actual == expected, f"labels must fold to {expected!r}, got {actual!r}"
    violations = classify("footnote-members", "NF-3.structural", tree, source=source)
    assert not violations, f"Normalized labels must pass: {violations}"


def _assert_relation(relation: RelationRecord, trees: tuple[JSONValue, ...]) -> None:
    """Require equal relations to share one tree and distinct ones to differ."""
    kind: RelationKind = relation.relation
    if kind == "equal":
        first = trees[0]
        for index, tree in enumerate(trees[1:], start=1):
            assert strict_json_equal(tree, first), (
                f"relation {relation.id!r} must be equal at index {index}"
            )
        return
    for left, right in itertools.combinations(trees, 2):
        assert not strict_json_equal(left, right), (
            f"relation {relation.id!r} must keep its cases distinct"
        )


def test_corpus_relations_hold_on_raw_parse() -> None:
    """Selected corpus relation groups hold on raw parser output."""
    corpus = _require_corpus()
    selected: dict[str, CaseRecord] = {
        case.id: case for case in select_decision_corpus_cases(corpus)
    }
    active = tuple(
        relation
        for relation in corpus.relations
        if all(case_id in selected for case_id in relation.cases)
    )

    assert len(active) >= 17, "at least 17 relation groups must be selected"
    for relation in active:
        trees = tuple(
            _parse(read_source(selected[case_id].input)) for case_id in relation.cases
        )
        _assert_relation(relation, trees)


def _expected_selection_ids(corpus: ContractCorpus) -> set[str]:
    """Return case IDs matching the selection's rule and kind filters."""
    return {
        case.id
        for case in corpus.cases
        if case.kind == "markdown"
        and set(case.rules) & _NF_DECISION_RULES
        and not set(case.rules) & _TRANSFORMATION_RULES
    }


def test_corpus_selection_covers_every_decision() -> None:
    """The raw-parse selection is bounded below and covers NF-2 to NF-7."""
    corpus = _require_corpus()
    catalogue = _require_catalogue()
    selected = select_decision_corpus_cases(corpus)
    selected_ids = {case.id for case in selected}

    assert len(selected) >= 48, "at least 48 raw-parse cases must be selected"
    assert selected_ids == _expected_selection_ids(corpus), (
        "selection must match the rule and kind filters exactly"
    )
    selected_rules = {rule for case in selected for rule in case.rules}
    assert selected_rules >= _NF_DECISION_RULES, (
        "selected cases must cover every NF-2 to NF-7 rule"
    )
    for clause in catalogue.clauses:
        missing = sorted(set(clause.corpus_cases) - selected_ids)
        assert not missing, f"clause {clause.id!r} names unselected cases {missing!r}"
    tag_excluded = [
        case.id
        for case in corpus.cases
        if set(case.rules) & _NF_DECISION_RULES
        and set(case.rules) & _TRANSFORMATION_RULES
    ]
    assert not tag_excluded, f"tag exclusion removes no cases: {tag_excluded!r}"


def test_disallowed_tag_list_matches_gfm() -> None:
    """The classifier tag list equals GFM's specification and Wenmode's."""
    assert DISALLOWED_HTML_TAGS == GFM_DISALLOWED_HTML_TAGS, (
        "classifier tags must match Wenmode's public GFM tag list"
    )
    assert DISALLOWED_HTML_TAGS == _GFM_SPECIFICATION_TAGS, (
        "classifier tags must equal the GFM specification's nine tags"
    )


def _all_evidence(
    catalogue: DecisionCatalogue, corpus: ContractCorpus
) -> tuple[DecisionEvidence, ...]:
    """Return every probe and selected corpus case as evidence records."""
    probes = tuple(probe_evidence(catalogue, probe) for probe in catalogue.probes)
    cases = tuple(
        corpus_evidence(catalogue, case)
        for case in select_decision_corpus_cases(corpus)
    )
    return probes + cases


def _failing_clauses(
    evidence_items: cabc.Iterable[DecisionEvidence],
) -> frozenset[str]:
    """Return clauses named by evidence whose strict comparison fails."""
    failing: set[str] = set()
    for evidence in evidence_items:
        if decision_mismatch(evidence, _parse(evidence.source)) is None:
            continue
        failing.update(clause.id for clause in evidence.clauses)
    return frozenset(failing)


@pytest.mark.parametrize("control", PRESET_CONTROLS, ids=lambda control: control.id)
def test_preset_control_violates_predicted_clauses(
    monkeypatch: pytest.MonkeyPatch, control: PresetControl
) -> None:
    """Each alternative preset violates exactly its recorded clause set."""
    catalogue = _require_catalogue()
    corpus = _require_corpus()
    evidence = _all_evidence(catalogue, corpus)
    control.install(monkeypatch)

    failing = _failing_clauses(evidence)

    assert failing == control.predicted_violations, (
        f"control {control.id!r} violated {sorted(failing)}; "
        f"predicted {sorted(control.predicted_violations)}"
    )


def _reported_clauses(evidence: DecisionEvidence, actual: JSONValue) -> frozenset[str]:
    """Return clauses whose classifiers report violations on ``actual``."""
    return frozenset(
        clause.id
        for clause in evidence.clauses
        if clause.classifier is not None
        and classify(clause.classifier, clause.id, actual, source=evidence.source)
    )


@pytest.mark.parametrize("double", REGRESSION_DOUBLES, ids=lambda double: double.id)
def test_regression_double_violates_its_clause(
    monkeypatch: pytest.MonkeyPatch, double: RegressionDouble
) -> None:
    """Each synthetic double changes the tree and reports only its clause."""
    catalogue = _require_catalogue()
    corpus = _require_corpus()
    evidence_by_id = {
        evidence.id: evidence for evidence in _all_evidence(catalogue, corpus)
    }
    evidence = evidence_by_id[double.evidence_id]
    baseline = _parse(evidence.source)
    double.install(monkeypatch)
    actual = _parse(evidence.source)

    assert not strict_json_equal(actual, baseline), (
        f"double {double.id!r} must change the parsed tree"
    )
    reported = _reported_clauses(evidence, actual)
    assert reported == frozenset({double.clause}), (
        f"double {double.id!r} reported {sorted(reported)}"
    )
    mismatch = decision_mismatch(evidence, actual)
    assert mismatch is not None, f"double {double.id!r} must produce a mismatch message"
    assert f"violates {double.clause}" in mismatch, (
        f"double {double.id!r} must name {double.clause}: {mismatch}"
    )
