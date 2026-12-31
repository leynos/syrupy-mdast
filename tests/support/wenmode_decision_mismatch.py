"""Resolve HTML provenance and attribute strict decision-evidence mismatches.

``reference_html_nodes`` parses the unfiltered reference html nodes of a
source through an explicitly supplied parser profile and factory; it never
reads the internal seam's globals. ``decision_mismatch`` compares one evidence
item's actual raw tree strictly with its authored expectation, then runs the
declared clause classifiers on mismatch. Example: a synthesized null title
reports ``decision evidence 'link-title-absent' violates NF-4.omitted: ...``.
"""

from __future__ import annotations

import dataclasses
import typing as typ

from wenmode.presets import HtmlBlock, RawHtml, create_preset

from tests.support.strict_json import as_json_value, first_difference
from tests.support.wenmode_decision_model import walk_nodes
from tests.support.wenmode_decision_rules import Violation, classify

if typ.TYPE_CHECKING:
    from tests.support.markdown_contract import JSONValue
    from tests.support.wenmode_adapter import RuleSource
    from tests.support.wenmode_decision_model import DecisionClause, DecisionEvidence


class ReferenceDocument(typ.Protocol):
    """Parsed document exposing the raw Wenmode tree."""

    def to_ast(self) -> dict[str, object]:
        """Return the raw tree."""


class ReferenceParser(typ.Protocol):
    """Parser exposing one parse call for a raw tree."""

    def parse(self, source: str) -> ReferenceDocument:
        """Parse one Markdown source."""


class ParserFactory(typ.Protocol):
    """Callable that builds a reference parser for a preset profile."""

    def __call__(self, rules: RuleSource, *, positions: bool) -> ReferenceParser:
        """Return a parser for ``rules``."""


@dataclasses.dataclass(frozen=True, slots=True)
class ReferenceProvenance:
    """Explicit parser profile and factory for unfiltered reference html."""

    profile: RuleSource
    parser_factory: ParserFactory

    def html_nodes(self, source: str) -> tuple[dict[str, JSONValue], ...]:
        """Return unfiltered reference html nodes for ``source``."""
        return reference_html_nodes(
            source, profile=self.profile, parser_factory=self.parser_factory
        )


def reference_html_nodes(
    source: str,
    *,
    profile: RuleSource,
    parser_factory: ParserFactory,
) -> tuple[dict[str, JSONValue], ...]:
    """Return unfiltered reference html nodes for a source, in document order.

    Parameters
    ----------
    source
        Markdown source to parse with HTML filtering replaced.
    profile
        Wenmode rule collection or preset factory to use as the base profile.
    parser_factory
        Callable that builds a parser for the prepared preset rules.

    Returns
    -------
    tuple[dict[str, JSONValue], ...]
        Unfiltered reference ``html`` node mappings in document order.

    A parsed value outside the strict JSON domain raises ``TypeError`` or
    ``ValueError`` from the narrowing boundary.

    Examples
    --------
    ``reference_html_nodes(source, profile=github(), parser_factory=Parser)``
    returns the unfiltered reference html nodes of the GitHub profile.
    """
    preset = create_preset(profile, replace=[HtmlBlock(), RawHtml()])
    parsed = parser_factory(preset, positions=False).parse(source).to_ast()
    reference = as_json_value(parsed, "reference tree")
    return tuple(
        visit.node for visit in walk_nodes(reference) if visit.node_type == "html"
    )


@dataclasses.dataclass(frozen=True, slots=True)
class _ClassifyInputs:
    """Inputs for running one declared clause classifier."""

    source: str
    provenance: ReferenceProvenance | None = None
    reference_html: tuple[dict[str, JSONValue], ...] | None = None


def _classify_clause(
    clause: DecisionClause,
    actual: JSONValue,
    inputs: _ClassifyInputs,
) -> tuple[Violation, ...]:
    """Run one declared clause classifier through a single dispatch path."""
    if clause.classifier is None:
        return ()
    if clause.classifier != "html-escape-scope":
        return classify(clause.classifier, clause.id, actual)
    reference = inputs.reference_html
    if reference is None:
        if inputs.provenance is None:
            message = f"clause {clause.id!r} requires reference provenance"
            raise ValueError(message)
        reference = reference_html_nodes(
            inputs.source,
            profile=inputs.provenance.profile,
            parser_factory=inputs.provenance.parser_factory,
        )
    return classify(clause.classifier, clause.id, actual, reference_html=reference)


def evidence_violations(
    clause: DecisionClause,
    actual: JSONValue,
    source: str,
    provenance: ReferenceProvenance | None = None,
) -> tuple[Violation, ...]:
    """Return violations for one declared clause with explicit provenance.

    Parameters
    ----------
    clause
        Declared clause whose classifier runs.
    actual
        Decoded actual tree to classify.
    source
        Evidence source used when reference html nodes are required.
    provenance
        Explicit parser profile and factory. Required when the clause uses
        ``html-escape-scope``; no seam globals are read.

    Returns
    -------
    tuple[Violation, ...]
        Violations in document order, empty when the clause holds.

    Raises
    ------
    ValueError
        If an ``html-escape-scope`` clause has no provenance, its reference
        node count differs from the actual tree, or an equal-count
        correspondence is ambiguous.

    Examples
    --------
    ``evidence_violations(clause, tree, evidence.source, seam_provenance())``
    returns the paths where ``clause`` fails on ``tree``.
    """
    if clause.classifier == "html-escape-scope" and provenance is None:
        message = f"clause {clause.id!r} requires reference provenance"
        raise ValueError(message)
    return _classify_clause(clause, actual, _ClassifyInputs(source, provenance))


def _violations_for(
    evidence: DecisionEvidence,
    actual: JSONValue,
    provenance: ReferenceProvenance | None,
    reference_html: tuple[dict[str, JSONValue], ...] | None,
) -> tuple[
    tuple[tuple[DecisionClause, tuple[Violation, ...]], ...],
    tuple[str, ...],
]:
    """Return violated clauses and classifier errors found in ``actual``."""
    violations: list[tuple[DecisionClause, tuple[Violation, ...]]] = []
    errors: list[str] = []
    inputs = _ClassifyInputs(evidence.source, provenance, reference_html)
    for clause in evidence.clauses:
        try:
            found = _classify_clause(clause, actual, inputs)
        except ValueError as error:
            errors.append(f"{clause.id}: {error}")
            continue
        if found:
            violations.append((clause, found))
    return tuple(violations), tuple(errors)


def _violation_message(
    evidence_id: str,
    violations: tuple[tuple[DecisionClause, tuple[Violation, ...]], ...],
) -> str:
    """Render one line per violated clause naming its paths."""
    return "\n".join(
        f"decision evidence {evidence_id!r} violates {clause.id}: "
        + ", ".join(violation.path for violation in found)
        for clause, found in violations
    )


def decision_mismatch(
    evidence: DecisionEvidence,
    actual: JSONValue,
    *,
    provenance: ReferenceProvenance | None = None,
    reference_html: tuple[dict[str, JSONValue], ...] | None = None,
) -> str | None:
    """Compare one evidence item strictly and attribute any mismatch.

    Parameters
    ----------
    evidence
        Authored evidence, owned clauses, and expected tree.
    actual
        Parsed raw tree to compare with ``evidence.expected``.
    provenance
        Explicit parser profile and factory used for reference html nodes.
    reference_html
        Already computed unfiltered reference html nodes; when supplied no
        parser is constructed for the evidence source.

    Returns
    -------
    str | None
        ``None`` when ``actual`` strictly equals the evidence's expected tree.
        Otherwise each violated clause with its paths, or an
        ``"unclassified drift"`` message naming the first differing path and
        the declared clauses as candidates. Classifier ``ValueError`` results
        (for example a reference-count mismatch or missing provenance) are
        appended as ``classifier errors: ...`` in that unclassified-drift
        message instead of becoming clause violations.

    Examples
    --------
    ``decision_mismatch(evidence, parse_markdown(evidence.source))`` returns
    ``None`` for evidence that matches its hand-authored expected tree.
    """
    difference = first_difference(actual, evidence.expected)
    if difference is None:
        return None
    violations, errors = _violations_for(evidence, actual, provenance, reference_html)
    if violations:
        return _violation_message(evidence.id, violations)
    candidates = ", ".join(clause.id for clause in evidence.clauses)
    detail = f"; classifier errors: {'; '.join(errors)}" if errors else ""
    return (
        f"decision evidence {evidence.id!r} shows unclassified drift at "
        f"{difference}; declared clauses: {candidates}{detail}"
    )
