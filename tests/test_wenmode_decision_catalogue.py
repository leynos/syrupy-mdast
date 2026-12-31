"""Validate the decision catalogue loader and evidence version.

Run ``uv run pytest -v tests/test_wenmode_decision_catalogue.py``.
"""

from __future__ import annotations

import dataclasses
import importlib.metadata
import json
import typing as typ
from pathlib import Path

import pytest

from tests.support.markdown_contract import ContractCorpus, JSONValue
from tests.support.markdown_contract_loading import load_corpus
from tests.support.wenmode_decision_rules import classify
from tests.support.wenmode_decision_witnesses import (
    CLASSIFIER_WITNESSES,
    ClassifierWitness,
)
from tests.support.wenmode_decisions import load_decision_catalogue

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_CORPUS_ROOT = Path(__file__).parent / "fixtures" / "markdown_contract"
_CATALOGUE_PATH = (
    Path(__file__).parent / "fixtures" / "wenmode_decisions" / "probes.json"
)
type _Document = dict[str, JSONValue]


@pytest.fixture(scope="module")
def corpus() -> ContractCorpus:
    """Load the authored contract corpus used by catalogue validation tests."""
    return load_corpus(_CORPUS_ROOT)


def _minimal_document() -> _Document:
    """Return one valid miniature catalogue with a probe-backed clause."""
    return {
        "catalogue_version": 1,
        "contract_version": 1,
        "wenmode_evidence_version": "0.15.2",
        "clauses": [
            {
                "id": "NF-2.resolve",
                "adr_source": "NF-2",
                "statement": "Resolved references become link nodes.",
                "classifier": None,
                "probes": ["probe-link"],
                "corpus_cases": ["link-direct"],
            }
        ],
        "probes": [
            {
                "id": "probe-link",
                "clauses": ["NF-2.resolve"],
                "reason": "A direct link keeps its destination and text.",
                "source": "[x](/u)\n",
                "expected": {"type": "root", "children": []},
            }
        ],
    }


def _write_catalogue(tmp_path: Path, document: _Document) -> Path:
    """Write one catalogue document to the test scratch directory."""
    path = tmp_path / "probes.json"
    path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def _clauses(document: _Document) -> list[JSONValue]:
    """Return the mutable clause array of a miniature catalogue."""
    clauses = document["clauses"]
    assert isinstance(clauses, list), "fixture clauses must be an array"
    return clauses


def _clause(document: _Document) -> dict[str, JSONValue]:
    """Return the first mutable clause record of a miniature catalogue."""
    first = _clauses(document)[0]
    assert isinstance(first, dict), "fixture clause must be an object"
    return first


def _probes(document: _Document) -> list[JSONValue]:
    """Return the mutable probe array of a miniature catalogue."""
    probes = document["probes"]
    assert isinstance(probes, list), "fixture probes must be an array"
    return probes


def _probe(document: _Document) -> dict[str, JSONValue]:
    """Return the first mutable probe record of a miniature catalogue."""
    first = _probes(document)[0]
    assert isinstance(first, dict), "fixture probe must be an object"
    return first


def _duplicate_clause(document: _Document) -> None:
    """Repeat the registered clause record under the same id."""
    _clauses(document).append(dict(_clause(document)))


def _duplicate_probe(document: _Document) -> None:
    """Repeat the registered probe record under the same id."""
    _probes(document).append(dict(_probe(document)))


def _unknown_clause(document: _Document) -> None:
    """Point the probe at an unregistered clause id."""
    _probe(document)["clauses"] = ["NF-99.unknown"]


def _unknown_classifier(document: _Document) -> None:
    """Name a classifier outside the closed set."""
    _clause(document)["classifier"] = "mystery-classifier"


def _clause_without_evidence(document: _Document) -> None:
    """Remove both probe and corpus evidence from the clause."""
    _clause(document)["probes"] = []
    _clause(document)["corpus_cases"] = []


def _unselected_corpus_case(document: _Document) -> None:
    """Name a corpus case outside the raw-parse selection."""
    _clause(document)["corpus_cases"] = ["line-endings-lf"]


def _missing_corpus_case(document: _Document) -> None:
    """Name a corpus case that does not exist in the manifest."""
    _clause(document)["corpus_cases"] = ["missing-case"]


def _probe_without_clause(document: _Document) -> None:
    """Remove every clause reference from the probe."""
    _probe(document)["clauses"] = []


def _unresolvable_adr_source(document: _Document) -> None:
    """Cite an ADR-004 source that does not exist."""
    _clause(document)["adr_source"] = "NF-99"


def _float_expected_value(document: _Document) -> None:
    """Place a forbidden float inside the expected tree."""
    payload: object = {"type": "root", "children": [{"value": 1.5}]}
    _probe(document)["expected"] = typ.cast("JSONValue", payload)


def _non_string_source(document: _Document) -> None:
    """Replace the probe source with a non-string value."""
    _probe(document)["source"] = 7


def _non_root_expected(document: _Document) -> None:
    """Replace the probe expected tree with a non-root node."""
    _probe(document)["expected"] = {"type": "paragraph", "children": []}


def _evidence_version_mismatch(document: _Document) -> None:
    """Claim evidence from a different Wenmode release."""
    document["wenmode_evidence_version"] = "0.15.3"


def _clause_names_unlinked_probe(document: _Document) -> None:
    """Name a probe from a second clause that the probe does not name."""
    second = dict(_clause(document))
    second["id"] = "NF-2.second"
    _clauses(document).append(second)


def _probe_names_unlinked_clause(document: _Document) -> None:
    """Name a clause from a probe that the clause does not name back."""
    _probe(document)["clauses"] = ["NF-2.resolve", "NF-2.second"]
    second = dict(_clause(document))
    second["id"] = "NF-2.second"
    second["probes"] = []
    _clauses(document).append(second)


@dataclasses.dataclass(frozen=True, slots=True)
class _InvalidCase:
    """One malformed catalogue mutation and its expected rejection."""

    mutate: cabc.Callable[[_Document], None]
    error_type: type[Exception]
    message: str


_INVALID_CASES = (
    pytest.param(
        _InvalidCase(
            _duplicate_clause, ValueError, r"probes\.json: duplicate clause id"
        ),
        id="duplicate-clause-id",
    ),
    pytest.param(
        _InvalidCase(_duplicate_probe, ValueError, r"probes\.json: duplicate probe id"),
        id="duplicate-probe-id",
    ),
    pytest.param(
        _InvalidCase(_unknown_clause, ValueError, r"names unknown clause"),
        id="unknown-clause",
    ),
    pytest.param(
        _InvalidCase(_unknown_classifier, ValueError, r"has unknown classifier"),
        id="unknown-classifier",
    ),
    pytest.param(
        _InvalidCase(
            _clause_without_evidence,
            ValueError,
            r"clause 'NF-2\.resolve' has no evidence",
        ),
        id="clause-without-evidence",
    ),
    pytest.param(
        _InvalidCase(
            _unselected_corpus_case, ValueError, r"names unselected corpus case"
        ),
        id="unselected-corpus-case",
    ),
    pytest.param(
        _InvalidCase(_missing_corpus_case, ValueError, r"names missing corpus case"),
        id="missing-corpus-case",
    ),
    pytest.param(
        _InvalidCase(_probe_without_clause, ValueError, r"names no clause"),
        id="probe-without-clause",
    ),
    pytest.param(
        _InvalidCase(
            _unresolvable_adr_source, ValueError, r"does not resolve to an ADR-004"
        ),
        id="unresolvable-adr-source",
    ),
    pytest.param(
        _InvalidCase(
            _float_expected_value, TypeError, r"forbidden floating-point value"
        ),
        id="float-scalar",
    ),
    pytest.param(
        _InvalidCase(_non_string_source, TypeError, r"source must be a string"),
        id="non-string-source",
    ),
    pytest.param(
        _InvalidCase(_non_root_expected, ValueError, r"expected must be a root node"),
        id="non-root-expected",
    ),
    pytest.param(
        _InvalidCase(
            _evidence_version_mismatch,
            ValueError,
            r"does not match the corpus manifest",
        ),
        id="evidence-version-mismatch",
    ),
    pytest.param(
        _InvalidCase(
            _clause_names_unlinked_probe,
            ValueError,
            r"clause 'NF-2\.second' names probe 'probe-link' "
            r"that does not name the clause",
        ),
        id="clause-probe-unlinked",
    ),
    pytest.param(
        _InvalidCase(
            _probe_names_unlinked_clause,
            ValueError,
            r"probe 'probe-link' names clause 'NF-2\.second' "
            r"that does not name the probe",
        ),
        id="probe-clause-unlinked",
    ),
)


@pytest.mark.parametrize("invalid", _INVALID_CASES)
def test_invalid_catalogue_is_rejected(
    tmp_path: Path, corpus: ContractCorpus, invalid: _InvalidCase
) -> None:
    """Each malformed catalogue raises a located validation error."""
    document = _minimal_document()
    invalid.mutate(document)
    path = _write_catalogue(tmp_path, document)

    with pytest.raises(invalid.error_type, match=invalid.message) as caught:
        load_decision_catalogue(path, corpus=corpus)

    assert "probes.json" in str(caught.value), (
        "catalogue errors must name the catalogue file"
    )


@pytest.mark.parametrize(
    "expected",
    [{"type": "root", "children": False}, {"type": "root"}],
    ids=["non-array-children", "absent-children"],
)
def test_probe_expected_requires_children_array(
    tmp_path: Path, corpus: ContractCorpus, expected: JSONValue
) -> None:
    """A probe expected root must carry a children array."""
    document = _minimal_document()
    _probe(document)["expected"] = expected
    path = _write_catalogue(tmp_path, document)

    with pytest.raises(ValueError, match=r"root node with a children array"):
        load_decision_catalogue(path, corpus=corpus)


def test_duplicate_json_member_is_rejected(
    tmp_path: Path, corpus: ContractCorpus
) -> None:
    """A repeated JSON member is rejected before schema validation."""
    path = tmp_path / "probes.json"
    path.write_text(
        '{"catalogue_version": 1, "catalogue_version": 1}\n', encoding="utf-8"
    )

    with pytest.raises(ValueError, match=r"duplicate JSON object member") as caught:
        load_decision_catalogue(path, corpus=corpus)

    assert "probes.json" in str(caught.value), (
        "duplicate-member errors must name the catalogue file"
    )


def test_valid_miniature_catalogue_loads(
    tmp_path: Path, corpus: ContractCorpus
) -> None:
    """A valid miniature catalogue loads its clauses, probes, and versions."""
    path = _write_catalogue(tmp_path, _minimal_document())

    catalogue = load_decision_catalogue(path, corpus=corpus)

    assert (catalogue.catalogue_version, catalogue.contract_version) == (1, 1), (
        "catalogue and contract versions must both be one"
    )
    assert catalogue.wenmode_evidence_version == "0.15.2", (
        "the catalogue must record the corpus evidence version"
    )
    assert tuple(clause.id for clause in catalogue.clauses) == ("NF-2.resolve",), (
        "clauses must preserve file order"
    )
    assert catalogue.clauses[0].classifier is None, (
        "a corpus-backed clause may leave its classifier unset"
    )
    assert tuple(probe.id for probe in catalogue.probes) == ("probe-link",), (
        "probes must preserve file order"
    )


@pytest.mark.parametrize(
    "witness",
    CLASSIFIER_WITNESSES,
    ids=lambda witness: witness.id,
)
def test_classifier_witnesses(witness: ClassifierWitness) -> None:
    """Positive witnesses are clean and negative witnesses name their path."""
    violations = classify(witness.classifier, "NF-witness", witness.tree)

    assert tuple(violation.path for violation in violations) == witness.paths, (
        f"witness {witness.id!r} must report paths {witness.paths!r}"
    )


def test_repository_catalogue_loads(corpus: ContractCorpus) -> None:
    """The committed catalogue validates against the committed corpus."""
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)

    assert len(catalogue.clauses) >= 15, (
        "the committed catalogue must hold every corpus-backed clause"
    )


def test_evidence_version_matches_installed_wenmode(
    corpus: ContractCorpus,
) -> None:
    """The shared evidence version matches the installed Wenmode release."""
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    installed = importlib.metadata.version("wenmode")

    assert catalogue.wenmode_evidence_version == corpus.wenmode_evidence_version, (
        "the catalogue must share the corpus manifest evidence version"
    )
    assert catalogue.wenmode_evidence_version == installed, (
        f"installed Wenmode {installed!r} differs from the catalogue evidence "
        f"version {catalogue.wenmode_evidence_version!r}"
    )
