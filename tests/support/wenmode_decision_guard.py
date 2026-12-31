"""Guard that selected corpus cases need no canonicalization transformation.

A case whose golden needs a transformation must carry the matching rule tag so
it is excluded from the raw-parse comparison instead of silently mismatch.
Example: ``assert_raw_parse_guard(case)`` raises for adjacent plain-text
siblings and names ``merge-plain-text``.
"""

from __future__ import annotations

import itertools

from tests.support.markdown_contract import (
    CaseRecord,
    JSONValue,
    all_mappings,
    read_expected_payload,
)


def _is_plain_text(value: JSONValue) -> bool:
    """Return whether a value is an exact-shape plain-text node."""
    return (
        isinstance(value, dict)
        and set(value) == {"type", "value"}
        and value.get("type") == "text"
        and isinstance(value.get("value"), str)
    )


def _contains_cr(value: JSONValue) -> bool:
    """Return whether any string value in a JSON value holds a carriage return."""
    # Member names are excluded: line-ending canonicalization leaves them alone.
    match value:
        case str() as text:
            return "\r" in text
        case list() as items:
            return any(_contains_cr(item) for item in items)
        case dict() as mapping:
            return any(_contains_cr(member) for member in mapping.values())
        case _:
            return False


def _has_adjacent_plain_text(value: JSONValue) -> bool:
    """Return whether any list holds adjacent exact-shape plain-text nodes."""
    match value:
        case list() as items:
            if any(
                _is_plain_text(first) and _is_plain_text(second)
                for first, second in itertools.pairwise(items)
            ):
                return True
            return any(_has_adjacent_plain_text(item) for item in items)
        case dict() as mapping:
            return any(_has_adjacent_plain_text(member) for member in mapping.values())
        case _:
            return False


def _golden_transformation(payload: JSONValue) -> tuple[str, str] | None:
    """Return the payload problem and transformation tag it requires."""
    if _contains_cr(payload):
        return "contains a CR", "normalize-line-endings"
    if any("position" in mapping for mapping in all_mappings(payload)):
        return "contains a position member", "remove-position"
    if any(
        "data" in mapping and mapping["data"] == {} for mapping in all_mappings(payload)
    ):
        return "contains an empty data mapping", "remove-empty-data"
    if _has_adjacent_plain_text(payload):
        return (
            "holds adjacent exact-shape plain-text siblings",
            "merge-plain-text",
        )
    return None


def assert_raw_parse_guard(case: CaseRecord) -> None:
    """Require a candidate case's golden to need no canonicalization step.

    Synthetic cases omit line-ending metadata, so only Markdown cases can fail
    the line-ending check. Golden decoding raises ``OSError``, ``ValueError``,
    or ``TypeError`` from the payload boundary when the golden is unreadable or
    malformed.

    Raises
    ------
    ValueError
        If the golden needs a transformation, or a Markdown case declares line
        endings other than ``lf`` or ``none``.
    """
    payload = read_expected_payload(case.expected)
    transformation = _golden_transformation(payload)
    if transformation is not None:
        problem, tag = transformation
        message = (
            f"corpus case {case.id!r} golden {problem}; add the {tag!r} "
            "transformation tag"
        )
        raise ValueError(message)
    if case.kind == "markdown" and case.line_endings not in {"lf", "none"}:
        message = (
            f"corpus case {case.id!r} line_endings {case.line_endings!r} "
            "requires the 'normalize-line-endings' transformation tag"
        )
        raise ValueError(message)
