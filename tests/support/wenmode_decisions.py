"""Load the Wenmode decision catalogue and select raw-parse corpus cases.

The catalogue records the clauses of ADR-004 NF-2 to NF-7, the hand-authored
probes that pin them, and the corpus cases that already demonstrate them.
Selection admits only Markdown corpus cases whose golden needs no
canonicalization; a golden that does need one is a loader error. Example:
``load_decision_catalogue(path, corpus=corpus).clauses`` returns the ordered
clause registry.
"""

from __future__ import annotations

import dataclasses
import re
import typing as typ
from pathlib import Path

from tests.support.markdown_contract import read_expected_payload
from tests.support.strict_fields import string, string_tuple, table
from tests.support.wenmode_decision_guard import assert_raw_parse_guard
from tests.support.wenmode_decision_model import (
    CLASSIFIER_NAMES,
    DecisionCatalogue,
    DecisionClause,
    DecisionProbe,
)

if typ.TYPE_CHECKING:
    from tests.support.markdown_contract import (
        CaseRecord,
        ContractCorpus,
        JSONValue,
    )
    from tests.support.wenmode_decision_model import ClassifierName

_ADR_004_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "adrs"
    / "adr-0004-parser-profile-and-normalization.md"
)

_NF_DECISION_RULES = frozenset(f"NF-{number}" for number in range(2, 8))
_TRANSFORMATION_RULES = frozenset({
    "remove-position",
    "remove-empty-data",
    "merge-plain-text",
    "normalize-line-endings",
    "order-members",
})
_NF_BULLET = re.compile(r"^- (NF-[0-9]+)\.", re.MULTILINE)
_AMENDMENT_HEADING = re.compile(
    r"^## Amendment \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)", re.MULTILINE
)


def select_decision_corpus_cases(corpus: ContractCorpus) -> tuple[CaseRecord, ...]:
    """Return the corpus cases whose raw parse must equal their goldens.

    Returns
    -------
    tuple[CaseRecord, ...]
        Markdown cases intersecting NF-2 to NF-7 whose rules name no
        transformation and whose goldens pass the raw-parse structural guard.

    A candidate case whose golden requires a canonicalization transformation
    raises ``ValueError``.

    Examples
    --------
    ``select_decision_corpus_cases(load_corpus(root))`` returns 48 cases.
    """
    selected: list[CaseRecord] = []
    for case in corpus.cases:
        rules = frozenset(case.rules)
        if not rules & _NF_DECISION_RULES or rules & _TRANSFORMATION_RULES:
            continue
        assert_raw_parse_guard(case)
        if case.kind == "markdown":
            selected.append(case)
    return tuple(selected)


def _adr_sources() -> frozenset[str]:
    """Return the NF bullets and amendment headings cited by ADR-004."""
    text = _ADR_004_PATH.read_text(encoding="utf-8")
    amendments = (f"Amendment {date}" for date in _AMENDMENT_HEADING.findall(text))
    return frozenset(_NF_BULLET.findall(text)) | frozenset(amendments)


def _header_version(root: dict[str, object], name: str, filename: str) -> int:
    """Require a supported catalogue header version equal to one."""
    value = root.get(name)
    if type(value) is not int or value != 1:
        message = f"{filename}: {name} must be 1"
        raise ValueError(message)
    return value


def _classifier(value: object, clause_id: str, filename: str) -> ClassifierName | None:
    """Validate an optional classifier name for one clause."""
    if value is None:
        return None
    if not isinstance(value, str):
        message = (
            f"{filename}: clause {clause_id!r} classifier must be a string or null"
        )
        raise TypeError(message)
    if value not in CLASSIFIER_NAMES:
        message = f"{filename}: clause {clause_id!r} has unknown classifier {value!r}"
        raise ValueError(message)
    return typ.cast("ClassifierName", value)


@dataclasses.dataclass(frozen=True, slots=True)
class _ClauseScope:
    """File location, ADR sources, and corpus selection shared by clauses."""

    filename: str
    adr_sources: frozenset[str]
    selected_ids: frozenset[str]
    corpus_ids: frozenset[str]


def _validate_clause_cases(
    clause_id: str,
    corpus_cases: tuple[str, ...],
    scope: _ClauseScope,
) -> None:
    """Require every named corpus case to exist and be selected."""
    for case_id in corpus_cases:
        if case_id not in scope.corpus_ids:
            message = (
                f"{scope.filename}: clause {clause_id!r} names missing corpus case "
                f"{case_id!r}"
            )
            raise ValueError(message)
        if case_id not in scope.selected_ids:
            message = (
                f"{scope.filename}: clause {clause_id!r} names unselected corpus "
                f"case {case_id!r}"
            )
            raise ValueError(message)


def _claim_id(seen_ids: set[str], record_id: str, kind: str, filename: str) -> None:
    """Record one identifier, rejecting duplicates of its record kind."""
    if record_id in seen_ids:
        message = f"{filename}: duplicate {kind} id {record_id!r}"
        raise ValueError(message)
    seen_ids.add(record_id)


def _validate_adr_source(clause_id: str, adr_source: str, scope: _ClauseScope) -> None:
    """Require a clause source to resolve to a cited ADR-004 location."""
    if adr_source not in scope.adr_sources:
        message = (
            f"{scope.filename}: clause {clause_id!r} adr_source {adr_source!r} "
            "does not resolve to an ADR-004 NF bullet or amendment heading"
        )
        raise ValueError(message)


def _clause_record(
    clause: dict[str, object], location: str, clause_id: str, scope: _ClauseScope
) -> DecisionClause:
    """Validate one clause mapping and build its immutable record."""
    adr_source = string(clause.get("adr_source"), f"{location} adr_source")
    _validate_adr_source(clause_id, adr_source, scope)
    probes = string_tuple(clause.get("probes"), f"{location} probes")
    corpus_cases = string_tuple(clause.get("corpus_cases"), f"{location} corpus_cases")
    if not probes and not corpus_cases:
        message = f"{scope.filename}: clause {clause_id!r} has no evidence"
        raise ValueError(message)
    _validate_clause_cases(clause_id, corpus_cases, scope)
    return DecisionClause(
        id=clause_id,
        adr_source=adr_source,
        statement=string(clause.get("statement"), f"{location} statement"),
        classifier=_classifier(clause.get("classifier"), clause_id, scope.filename),
        probes=probes,
        corpus_cases=corpus_cases,
    )


def _load_clauses(
    raw_clauses: list[object], scope: _ClauseScope
) -> tuple[DecisionClause, ...]:
    """Validate and build clause records in file order."""
    clauses: list[DecisionClause] = []
    seen_ids: set[str] = set()
    for index, raw_clause in enumerate(raw_clauses):
        location = f"{scope.filename}: clause at index {index}"
        clause = table(raw_clause, location)
        clause_id = string(clause.get("id"), f"{location} id")
        _claim_id(seen_ids, clause_id, "clause", scope.filename)
        clauses.append(_clause_record(clause, location, clause_id, scope))
    return tuple(clauses)


def _require_named_clauses(
    probe_id: str, named_clauses: tuple[str, ...], filename: str
) -> None:
    """Require a probe to name at least one clause."""
    if not named_clauses:
        message = f"{filename}: probe {probe_id!r} names no clause"
        raise ValueError(message)


def _require_known_clauses(
    probe_id: str,
    named_clauses: tuple[str, ...],
    clause_ids: frozenset[str],
    filename: str,
) -> None:
    """Require every clause named by a probe to be registered."""
    for clause_id in named_clauses:
        if clause_id not in clause_ids:
            message = (
                f"{filename}: probe {probe_id!r} names unknown clause {clause_id!r}"
            )
            raise ValueError(message)


def _validate_probe_clauses(
    probe_id: str,
    named_clauses: tuple[str, ...],
    clause_ids: frozenset[str],
    filename: str,
) -> None:
    """Require a probe to name only registered clauses, and at least one."""
    _require_named_clauses(probe_id, named_clauses, filename)
    _require_known_clauses(probe_id, named_clauses, clause_ids, filename)


def _is_root_tree(value: object) -> bool:
    """Return whether a value is a root mapping with a children array."""
    if not isinstance(value, dict):
        return False
    return value.get("type") == "root" and isinstance(value.get("children"), list)


def _probe_record(
    probe: dict[str, object],
    location: str,
    probe_id: str,
    named_clauses: tuple[str, ...],
) -> DecisionProbe:
    """Validate one probe mapping and build its immutable record."""
    expected = probe.get("expected")
    if not _is_root_tree(expected):
        message = (
            f"{location}: probe {probe_id!r} expected must be a root node "
            "with a children array"
        )
        raise ValueError(message)
    return DecisionProbe(
        id=probe_id,
        clauses=named_clauses,
        reason=string(probe.get("reason"), f"{location} reason"),
        source=string(probe.get("source"), f"{location} source"),
        expected=typ.cast("JSONValue", expected),
    )


def _load_probes(
    raw_probes: list[object], filename: str, clause_ids: frozenset[str]
) -> tuple[DecisionProbe, ...]:
    """Validate and build probe records in file order."""
    probes: list[DecisionProbe] = []
    seen_ids: set[str] = set()
    for index, raw_probe in enumerate(raw_probes):
        location = f"{filename}: probe at index {index}"
        probe = table(raw_probe, location)
        probe_id = string(probe.get("id"), f"{location} id")
        _claim_id(seen_ids, probe_id, "probe", filename)
        named_clauses = string_tuple(probe.get("clauses"), f"{location} clauses")
        _validate_probe_clauses(probe_id, named_clauses, clause_ids, filename)
        probes.append(_probe_record(probe, location, probe_id, named_clauses))
    return tuple(probes)


def _validate_clause_probe_refs(
    clauses: tuple[DecisionClause, ...],
    probes: tuple[DecisionProbe, ...],
    filename: str,
) -> None:
    """Require every probe named by a clause to exist and name the clause."""
    probes_by_id = {probe.id: probe for probe in probes}
    for clause in clauses:
        for probe_id in clause.probes:
            probe = probes_by_id.get(probe_id)
            if probe is None:
                message = (
                    f"{filename}: clause {clause.id!r} names unknown probe {probe_id!r}"
                )
                raise ValueError(message)
            if clause.id not in probe.clauses:
                message = (
                    f"{filename}: clause {clause.id!r} names probe {probe_id!r} "
                    "that does not name the clause"
                )
                raise ValueError(message)


def _validate_probe_clause_refs(
    clauses: tuple[DecisionClause, ...],
    probes: tuple[DecisionProbe, ...],
    filename: str,
) -> None:
    """Require every clause named by a probe to name that probe back."""
    clauses_by_id = {clause.id: clause for clause in clauses}
    for probe in probes:
        for clause_id in probe.clauses:
            clause = clauses_by_id[clause_id]
            if probe.id not in clause.probes:
                message = (
                    f"{filename}: probe {probe.id!r} names clause {clause_id!r} "
                    "that does not name the probe"
                )
                raise ValueError(message)


def _records(value: object, location: str, *, allow_empty: bool) -> list[object]:
    """Require a JSON array of catalogue records."""
    if not isinstance(value, list):
        message = f"{location} must be an array"
        raise TypeError(message)
    if not allow_empty and not value:
        message = f"{location} must not be empty"
        raise ValueError(message)
    return value


def _load_header(
    root: dict[str, object], path: Path, corpus: ContractCorpus
) -> tuple[int, int, str]:
    """Validate catalogue versions and the shared evidence version."""
    catalogue_version = _header_version(root, "catalogue_version", path.name)
    contract_version = _header_version(root, "contract_version", path.name)
    evidence_version = string(
        root.get("wenmode_evidence_version"),
        f"{path.name}: wenmode_evidence_version",
    )
    if evidence_version != corpus.wenmode_evidence_version:
        message = (
            f"{path.name}: wenmode_evidence_version {evidence_version!r} "
            "does not match the corpus manifest "
            f"{corpus.wenmode_evidence_version!r}"
        )
        raise ValueError(message)
    return catalogue_version, contract_version, evidence_version


def load_decision_catalogue(path: Path, *, corpus: ContractCorpus) -> DecisionCatalogue:
    """Load and cross-validate one decision catalogue file.

    Returns
    -------
    DecisionCatalogue
        The validated ordered clauses and probes.

    Invalid catalogue JSON, clauses, probes, or references raise located
    validation errors.

    Examples
    --------
    ``load_decision_catalogue(catalogue_path, corpus=corpus)`` validates the
    registry against the selected corpus cases.
    """
    root = table(read_expected_payload(path), f"{path.name}: root")
    catalogue_version, contract_version, evidence_version = _load_header(
        root, path, corpus
    )
    scope = _ClauseScope(
        filename=path.name,
        adr_sources=_adr_sources(),
        selected_ids=frozenset(
            case.id for case in select_decision_corpus_cases(corpus)
        ),
        corpus_ids=frozenset(case.id for case in corpus.cases),
    )
    raw_clauses = _records(
        root.get("clauses"), f"{path.name}: clauses", allow_empty=False
    )
    clauses = _load_clauses(raw_clauses, scope)
    raw_probes = _records(root.get("probes"), f"{path.name}: probes", allow_empty=True)
    probes = _load_probes(
        raw_probes, path.name, frozenset(clause.id for clause in clauses)
    )
    for validate in (_validate_clause_probe_refs, _validate_probe_clause_refs):
        validate(clauses, probes, path.name)
    return DecisionCatalogue(
        catalogue_version,
        contract_version,
        evidence_version,
        clauses,
        probes,
    )
