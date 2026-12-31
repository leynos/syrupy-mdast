"""Define the Wenmode decision catalogue records and evidence builders.

Clauses, probes, and evidence are plain frozen records shared by the loader,
the selection guard, the clause classifiers, and the tests. Example:
``clause_index(catalogue)["NF-4.omitted"]`` returns the omitted-member clause.
"""

from __future__ import annotations

import dataclasses
import html
import re
import string
import typing as typ
from html.entities import html5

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

_WHITESPACE_RUN = re.compile(r"\s+")
_MAX_CODEPOINT = 0x10FFFF
_SURROGATE_START = 0xD800
_SURROGATE_END = 0xDFFF
_BACKSLASH_ESCAPE = re.compile(rf"\\([{re.escape(string.punctuation)}])")
_CHARACTER_REFERENCE = re.compile(
    r"&(?:#[xX][0-9A-Fa-f]+|#\d+|[A-Za-z][A-Za-z0-9]{1,31});"
)


def _decode_reference(match: re.Match[str]) -> str:
    """Decode one character reference as Wenmode 0.15.2 does."""
    raw = match.group(0)
    if not raw.startswith("&#"):
        return html.unescape(raw) if raw[1:] in html5 else raw
    codepoint = int(raw[3:-1], 16) if raw[2] in "xX" else int(raw[2:-1])
    if codepoint == 0:
        return "\ufffd"
    if codepoint > _MAX_CODEPOINT or _SURROGATE_START <= codepoint <= _SURROGATE_END:
        return raw
    return html.unescape(raw)


def normalize_label(label: str) -> str:
    """Decode escapes and references, collapse whitespace, and case-fold."""
    unescaped = _BACKSLASH_ESCAPE.sub(r"\1", label)
    decoded = _CHARACTER_REFERENCE.sub(_decode_reference, unescaped)
    return _WHITESPACE_RUN.sub(" ", decoded.strip()).casefold()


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


@dataclasses.dataclass(slots=True)
class _AssignmentState:
    """Mutable Hungarian assignment state for one square cost matrix."""

    costs: list[list[int]]
    size: int
    row_potential: list[int]
    column_potential: list[int]
    owner: list[int]
    way: list[int]
    best: list[int]
    used: list[bool]

    @classmethod
    def for_costs(cls, costs: list[list[int]]) -> _AssignmentState:
        """Return zeroed state for ``costs``."""
        size = len(costs)
        width = size + 1
        return cls(
            costs,
            size,
            [0] * width,
            [0] * width,
            [0] * width,
            [0] * width,
            [0] * width,
            [False] * width,
        )

    def relax(self, current_row: int, column: int) -> tuple[int, int]:
        """Update column slacks and return ``(next_column, delta)``."""
        delta = 10**18
        next_column = 0
        for candidate in range(1, self.size + 1):
            if self.used[candidate]:
                continue
            reduced = (
                self.costs[current_row - 1][candidate - 1]
                - self.row_potential[current_row]
                - self.column_potential[candidate]
            )
            if reduced < self.best[candidate]:
                self.best[candidate] = reduced
                self.way[candidate] = column
            if self.best[candidate] < delta:
                delta = self.best[candidate]
                next_column = candidate
        return next_column, delta

    def augment(self, row: int) -> None:
        """Augment one row's shortest path through the column owners."""
        self.owner[0] = row
        column = 0
        self.best = [10**18] * (self.size + 1)
        self.used = [False] * (self.size + 1)
        while True:
            self.used[column] = True
            current_row = self.owner[column]
            next_column, delta = self.relax(current_row, column)
            for candidate in range(self.size + 1):
                if self.used[candidate]:
                    self.row_potential[self.owner[candidate]] += delta
                    self.column_potential[candidate] -= delta
                else:
                    self.best[candidate] -= delta
            column = next_column
            if self.owner[column] == 0:
                break
        while column:
            previous = self.way[column]
            self.owner[column] = self.owner[previous]
            column = previous


def minimum_cost_assignment(costs: list[list[int]]) -> tuple[int, ...]:
    """Return a column for each row minimizing the total assignment cost.

    Parameters
    ----------
    costs
        Square matrix of non-negative assignment costs.

    Returns
    -------
    tuple[int, ...]
        Column index assigned to each row.

    Examples
    --------
    ``minimum_cost_assignment([[0, 2], [1, 0]])`` returns ``(0, 1)``.
    """
    state = _AssignmentState.for_costs(costs)
    for row in range(1, state.size + 1):
        state.augment(row)
    result = [0] * state.size
    for column in range(1, state.size + 1):
        result[state.owner[column] - 1] = column - 1
    return tuple(result)
