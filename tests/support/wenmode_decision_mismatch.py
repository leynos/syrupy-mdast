"""Attribute strict decision-evidence mismatches through clause classifiers.

``decision_mismatch`` compares one evidence item's actual raw tree strictly
with its authored expectation, then runs the classifiers of its declared
clauses on mismatch. Example: a synthesized null title reports
``violates NF-4.omitted: root.children[0].children[0].title``.
"""

from __future__ import annotations

import typing as typ

from tests.support.strict_json import first_difference
from tests.support.wenmode_decision_rules import (
    Violation,
    classify,
    reference_html_nodes,
)

if typ.TYPE_CHECKING:
    from tests.support.markdown_contract import JSONValue
    from tests.support.wenmode_decision_model import DecisionClause, DecisionEvidence


def evidence_violations(
    clause: DecisionClause, actual: JSONValue, source: str
) -> tuple[Violation, ...]:
    """Return violations for one declared clause, supplying HTML provenance."""
    if clause.classifier is None:
        return ()
    reference = (
        reference_html_nodes(source)
        if clause.classifier == "html-escape-scope"
        else None
    )
    return classify(clause.classifier, clause.id, actual, reference_html=reference)


def _violations_for(
    evidence: DecisionEvidence, actual: JSONValue
) -> tuple[
    tuple[tuple[DecisionClause, tuple[Violation, ...]], ...],
    tuple[str, ...],
]:
    """Return violated clauses and classifier errors found in ``actual``."""
    violations: list[tuple[DecisionClause, tuple[Violation, ...]]] = []
    errors: list[str] = []
    for clause in evidence.clauses:
        try:
            found = evidence_violations(clause, actual, evidence.source)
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


def decision_mismatch(evidence: DecisionEvidence, actual: JSONValue) -> str | None:
    """Compare one evidence item strictly and attribute any mismatch.

    Returns
    -------
    str | None
        ``None`` when ``actual`` strictly equals the evidence's expected tree.
        Otherwise each violated clause with its paths, or an
        ``"unclassified drift"`` message naming the first differing path and
        the declared clauses as candidates.

    Examples
    --------
    ``decision_mismatch(evidence, parse_markdown(evidence.source))`` returns
    ``None`` for evidence that matches its hand-authored expected tree.
    """
    difference = first_difference(actual, evidence.expected)
    if difference is None:
        return None
    violations, errors = _violations_for(evidence, actual)
    if violations:
        return _violation_message(evidence.id, violations)
    candidates = ", ".join(clause.id for clause in evidence.clauses)
    detail = f"; classifier errors: {'; '.join(errors)}" if errors else ""
    return (
        f"decision evidence {evidence.id!r} shows unclassified drift at "
        f"{difference}; declared clauses: {candidates}{detail}"
    )
