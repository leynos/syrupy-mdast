"""Define the Wenmode decision catalogue records and evidence builders.

Clauses, probes, and evidence are plain frozen records shared by the loader,
the selection guard, the clause classifiers, and the tests. Example:
``clause_index(catalogue)["NF-4.omitted"]`` returns the omitted-member clause.
"""

from __future__ import annotations

import dataclasses
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from tests.support.markdown_contract import CaseRecord, JSONValue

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
class Violation:
    """One clause violation at a path in a decoded raw tree."""

    clause: str
    path: str


@dataclasses.dataclass(frozen=True, slots=True)
class NodeVisit:
    """One typed node and its location during recursive traversal."""

    path: str
    node: dict[str, JSONValue]
    node_type: str
    parent_type: str | None


def child_path(parent: str, key: str | int) -> str:
    """Return the JSON path of one mapping member or list element."""
    if isinstance(key, int):
        return f"{parent}[{key}]"
    return f"{parent}.{key}"


def walk_nodes(
    value: JSONValue, path: str = "root", parent_type: str | None = None
) -> cabc.Iterator[NodeVisit]:
    """Yield typed nodes depth-first with their paths and parent types."""
    match value:
        case dict() as mapping:
            node_type = mapping.get("type")
            if isinstance(node_type, str):
                yield NodeVisit(path, mapping, node_type, parent_type)
                parent_type = node_type
            for key, member in mapping.items():
                yield from walk_nodes(member, child_path(path, key), parent_type)
        case list() as items:
            for index, item in enumerate(items):
                yield from walk_nodes(item, child_path(path, index), parent_type)
        case _:
            return


def walk_mappings(
    value: JSONValue, path: str = "root"
) -> cabc.Iterator[tuple[str, dict[str, JSONValue]]]:
    """Yield every mapping recursively, including data and unknown members."""
    match value:
        case dict() as mapping:
            yield path, mapping
            for key, member in mapping.items():
                yield from walk_mappings(member, child_path(path, key))
        case list() as items:
            for index, item in enumerate(items):
                yield from walk_mappings(item, child_path(path, index))
        case _:
            return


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


def corpus_evidence(
    catalogue: DecisionCatalogue,
    case: CaseRecord,
    *,
    source: str,
    expected: JSONValue,
) -> DecisionEvidence:
    """Build the pure evidence record for one selected corpus case.

    Returns
    -------
    DecisionEvidence
        The case paired with every clause that names it, using the supplied
        source text and decoded expected payload.
    """
    clauses = tuple(
        clause for clause in catalogue.clauses if case.id in clause.corpus_cases
    )
    return DecisionEvidence(
        id=case.id,
        clauses=clauses,
        source=source,
        expected=expected,
    )


def html_escape_evidence(
    evidence_id: str,
    source: str,
    expected: JSONValue,
) -> DecisionEvidence:
    """Build one NF-6.escaped decision evidence item."""
    clause = DecisionClause(
        id="NF-6.escaped",
        adr_source="NF-6",
        statement="Disallowed tags are escaped per node.",
        classifier="html-escape-scope",
        probes=(),
        corpus_cases=(),
    )
    return DecisionEvidence(
        id=evidence_id,
        clauses=(clause,),
        source=source,
        expected=expected,
    )
