"""Define the Wenmode decision catalogue records and evidence builders.

Clauses, probes, and evidence are plain frozen records shared by the loader,
the selection guard, the clause classifiers, and the tests. Example:
``clause_index(catalogue)["NF-4.omitted"]`` returns the omitted-member clause.
"""

from __future__ import annotations

import dataclasses
import typing as typ

from tests.support.markdown_contract import (
    CaseRecord,
    JSONValue,
    read_expected_payload,
    read_source,
)

type ClassifierName = typ.Literal[
    "reference-resolution",
    "footnote-members",
    "footnote-label-provenance",
    "no-null-members",
    "image-alt-present",
    "align-elements",
    "html-escape-scope",
]

# PEP 695 aliases hide their Literal args behind ``__value__`` on 3.12+.
CLASSIFIER_NAMES: frozenset[str] = frozenset(typ.get_args(ClassifierName.__value__))


@dataclasses.dataclass(frozen=True, slots=True)
class DecisionClause:
    """One ratified parser decision clause and the evidence that pins it."""

    id: str
    adr_source: str
    statement: str
    classifier: ClassifierName | None
    probes: tuple[str, ...]
    corpus_cases: tuple[str, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class DecisionProbe:
    """One hand-authored source and its reviewed expected raw tree."""

    id: str
    clauses: tuple[str, ...]
    reason: str
    source: str
    expected: JSONValue


@dataclasses.dataclass(frozen=True, slots=True)
class DecisionCatalogue:
    """The validated clauses and probes loaded from one catalogue file."""

    catalogue_version: int
    contract_version: int
    wenmode_evidence_version: str
    clauses: tuple[DecisionClause, ...]
    probes: tuple[DecisionProbe, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class DecisionEvidence:
    """One probe or corpus case paired with the clauses it evidences."""

    id: str
    clauses: tuple[DecisionClause, ...]
    source: str
    expected: JSONValue


def clause_index(catalogue: DecisionCatalogue) -> dict[str, DecisionClause]:
    """Return catalogue clauses keyed by clause identifier.

    Returns
    -------
    dict[str, DecisionClause]
        Every registered clause, for example
        ``clause_index(catalogue)["NF-4.omitted"]``.
    """
    return {clause.id: clause for clause in catalogue.clauses}


def probe_evidence(
    catalogue: DecisionCatalogue, probe: DecisionProbe
) -> DecisionEvidence:
    """Build the evidence record for one catalogue probe.

    Returns
    -------
    DecisionEvidence
        The probe paired with its resolved clause records.
    """
    clauses = clause_index(catalogue)
    return DecisionEvidence(
        id=probe.id,
        clauses=tuple(clauses[clause_id] for clause_id in probe.clauses),
        source=probe.source,
        expected=probe.expected,
    )


def corpus_evidence(catalogue: DecisionCatalogue, case: CaseRecord) -> DecisionEvidence:
    """Build the evidence record for one selected corpus case.

    Returns
    -------
    DecisionEvidence
        The case paired with every clause that names it.
    """
    clauses = tuple(
        clause for clause in catalogue.clauses if case.id in clause.corpus_cases
    )
    return DecisionEvidence(
        id=case.id,
        clauses=clauses,
        source=read_source(case.input),
        expected=read_expected_payload(case.expected),
    )
