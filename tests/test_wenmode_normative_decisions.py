"""Prove ratified Wenmode AST decisions through raw parses and controls.

Example: ``test_probe_matches_ratified_decision`` parses each hand-authored
probe through the internal seam and compares its raw tree strictly with the
reviewed expected tree.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from syrupy_mdast._wenmode import parse_markdown
from tests.support.markdown_contract import (
    ContractCorpus,
    JSONValue,
    node_mappings,
)
from tests.support.markdown_contract_loading import load_corpus
from tests.support.strict_json import as_json_value, strict_json_equal
from tests.support.wenmode_decision_doubles import (
    PRESET_CONTROLS,
    REGRESSION_DOUBLES,
    PresetControl,
    RegressionDouble,
    seam_provenance,
)
from tests.support.wenmode_decision_mismatch import (
    decision_mismatch,
    evidence_violations,
)
from tests.support.wenmode_decision_model import (
    DecisionCatalogue,
    DecisionClause,
    DecisionEvidence,
    probe_evidence,
)
from tests.support.wenmode_decision_rules import Violation, classify
from tests.support.wenmode_decision_selection import select_decision_corpus_cases
from tests.support.wenmode_decisions import (
    load_corpus_evidence,
    load_decision_catalogue,
)

_CORPUS_ROOT = Path(__file__).parent / "fixtures" / "markdown_contract"
_CATALOGUE_PATH = (
    Path(__file__).parent / "fixtures" / "wenmode_decisions" / "probes.json"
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
        _EvidenceParam(load_corpus_evidence(catalogue, case), None)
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


def _decision_mismatch(evidence: DecisionEvidence, actual: JSONValue) -> str | None:
    """Compare one evidence tree using the seam's current provenance."""
    return decision_mismatch(evidence, actual, provenance=seam_provenance())


def _clause_violations(
    clause: DecisionClause,
    actual: JSONValue,
    evidence: DecisionEvidence,
) -> tuple[Violation, ...]:
    """Return violations for one clause using the seam's current provenance."""
    return evidence_violations(clause, actual, evidence.source, seam_provenance())


@pytest.mark.parametrize("item", _PROBE_PARAMS, ids=_param_id)
def test_probe_matches_ratified_decision(item: _EvidenceParam) -> None:
    """Each probe's raw parse strictly equals its authored expected tree."""
    evidence = _require_evidence(item)
    mismatch = _decision_mismatch(evidence, _parse(evidence.source))
    assert mismatch is None, f"probe {evidence.id!r} must match: {mismatch}"


@pytest.mark.parametrize("item", _CORPUS_PARAMS, ids=_param_id)
def test_corpus_case_matches_raw_parse(item: _EvidenceParam) -> None:
    """Each selected corpus case's raw parse strictly equals its golden."""
    evidence = _require_evidence(item)
    mismatch = _decision_mismatch(evidence, _parse(evidence.source))
    assert mismatch is None, f"case {evidence.id!r} must match: {mismatch}"


@pytest.mark.parametrize("item", _ALL_PARAMS, ids=_param_id)
def test_evidence_satisfies_clause_classifiers(item: _EvidenceParam) -> None:
    """Every evidence item satisfies each classifier of its declared clauses."""
    evidence = _require_evidence(item)
    actual = _parse(evidence.source)

    for clause in evidence.clauses:
        if clause.classifier is None:
            continue
        violations = _clause_violations(clause, actual, evidence)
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
    violations = classify("footnote-members", "NF-3.structural", tree)
    assert not violations, f"Normalized labels must pass: {violations}"


@pytest.fixture(scope="module")
def corpus() -> ContractCorpus:
    """Return the authored contract corpus used by attribution controls."""
    return load_corpus(_CORPUS_ROOT)


@pytest.fixture(scope="module")
def catalogue(corpus: ContractCorpus) -> DecisionCatalogue:
    """Return the validated decision catalogue for attribution controls."""
    return load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)


def _all_evidence(
    catalogue: DecisionCatalogue, corpus: ContractCorpus
) -> tuple[DecisionEvidence, ...]:
    """Return every probe and selected corpus case as evidence records."""
    probes = tuple(probe_evidence(catalogue, probe) for probe in catalogue.probes)
    cases = tuple(
        load_corpus_evidence(catalogue, case)
        for case in select_decision_corpus_cases(corpus)
    )
    return probes + cases


def _failing_evidence(
    evidence_items: tuple[DecisionEvidence, ...],
) -> tuple[frozenset[str], frozenset[str]]:
    """Return clauses named by failing evidence and clauses its classifiers report."""
    failing: set[str] = set()
    attributed: set[str] = set()
    for evidence in evidence_items:
        actual = _parse(evidence.source)
        if _decision_mismatch(evidence, actual) is None:
            continue
        failing.update(clause.id for clause in evidence.clauses)
        attributed.update(
            clause.id
            for clause in evidence.clauses
            if _clause_violations(clause, actual, evidence)
        )
    return frozenset(failing), frozenset(attributed)


@pytest.mark.parametrize("control", PRESET_CONTROLS, ids=lambda control: control.id)
def test_preset_control_violates_predicted_clauses(
    monkeypatch: pytest.MonkeyPatch,
    control: PresetControl,
    corpus: ContractCorpus,
    catalogue: DecisionCatalogue,
) -> None:
    """Each preset names its predicted failing clauses and attributed clauses."""
    evidence = _all_evidence(catalogue, corpus)
    control.install(monkeypatch)

    failing, attributed = _failing_evidence(evidence)

    assert failing == control.predicted_violations, (
        f"control {control.id!r} failing evidence names {sorted(failing)}; "
        f"predicted {sorted(control.predicted_violations)}"
    )
    assert attributed == control.predicted_attributed, (
        f"control {control.id!r} attributed {sorted(attributed)}; "
        f"predicted {sorted(control.predicted_attributed)}"
    )


def test_control_drift_without_classifier_is_unclassified(
    monkeypatch: pytest.MonkeyPatch,
    corpus: ContractCorpus,
    catalogue: DecisionCatalogue,
) -> None:
    """A first-wins drift without a tree classifier reports unclassified drift."""
    evidence = next(
        item
        for item in _all_evidence(catalogue, corpus)
        if item.id == "reference-first-definition-wins"
    )
    control = next(c for c in PRESET_CONTROLS if c.id == "streaming")
    control.install(monkeypatch)

    actual = _parse(evidence.source)
    mismatch = _decision_mismatch(evidence, actual)

    assert mismatch is not None, "streaming must mismatch the first-wins probe"
    assert "unclassified drift" in mismatch, (
        f"first-wins drift needs a tree classifier to be named: {mismatch}"
    )
    assert not any(
        _clause_violations(clause, actual, evidence) for clause in evidence.clauses
    ), "the reference-resolution classifier must stay clean for first-wins drift"


def test_removed_html_node_is_unclassified_drift(
    catalogue: DecisionCatalogue,
) -> None:
    """A removed html node errors provenance instead of naming a clause."""
    clause = next(c for c in catalogue.clauses if c.id == "NF-6.escaped")
    source = '<div title="&lt;iframe>">\n</div>\n'
    evidence = DecisionEvidence(
        id="literal-entity-node-removed",
        clauses=(clause,),
        source=source,
        expected={
            "type": "root",
            "children": [
                {"type": "html", "value": '<div title="&lt;iframe>">\n</div>\n'}
            ],
        },
    )

    mismatch = _decision_mismatch(evidence, {"type": "root", "children": []})

    assert mismatch is not None, "the removed node must produce a mismatch"
    assert "unclassified drift" in mismatch, (
        f"a provider mismatch must not be attributed to a clause: {mismatch}"
    )
    assert "classifier errors: NF-6.escaped" in mismatch, (
        f"the provenance error must be surfaced: {mismatch}"
    )
    assert "violates NF-6.escaped" not in mismatch, (
        f"no clause violation is attributable without provenance: {mismatch}"
    )


def _reported_clauses(evidence: DecisionEvidence, actual: JSONValue) -> frozenset[str]:
    """Return clauses whose classifiers report violations on ``actual``."""
    return frozenset(
        clause.id
        for clause in evidence.clauses
        if _clause_violations(clause, actual, evidence)
    )


@pytest.mark.parametrize("double", REGRESSION_DOUBLES, ids=lambda double: double.id)
def test_regression_double_violates_its_clause(
    monkeypatch: pytest.MonkeyPatch,
    double: RegressionDouble,
    corpus: ContractCorpus,
    catalogue: DecisionCatalogue,
) -> None:
    """Each synthetic double changes the tree and reports only its clause."""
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
    mismatch = _decision_mismatch(evidence, actual)
    assert mismatch is not None, f"double {double.id!r} must produce a mismatch message"
    assert f"violates {double.clause}" in mismatch, (
        f"double {double.id!r} must name {double.clause}: {mismatch}"
    )
