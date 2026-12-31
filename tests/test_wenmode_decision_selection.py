"""Test the raw-parse corpus selection and its structural guard.

Run ``uv run pytest -v tests/test_wenmode_decision_selection.py``.
"""

from __future__ import annotations

import dataclasses
import json
import typing as typ

import pytest

from tests.support.markdown_contract import (
    CaseKind,
    CaseRecord,
    ContractCorpus,
    JSONValue,
    LineEndings,
)
from tests.support.wenmode_decisions import select_decision_corpus_cases

if typ.TYPE_CHECKING:
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class _GuardCase:
    """One crafted corpus case for the raw-parse structural guard."""

    golden: JSONValue
    message: str = ""
    line_endings: LineEndings | None = "lf"
    rules: tuple[str, ...] = ("NF-2",)
    kind: CaseKind = "markdown"


def _plain_text(value: str) -> JSONValue:
    """Build one exact-shape plain-text node for a crafted golden."""
    return {"type": "text", "value": value}


_ADJACENT_TEXT_GOLDEN: JSONValue = {
    "type": "root",
    "children": [
        {"type": "paragraph", "children": [_plain_text("a"), _plain_text("b")]}
    ],
}


def _corpus_with_case(tmp_path: Path, guard_case: _GuardCase) -> ContractCorpus:
    """Build a one-case corpus whose golden is the crafted payload."""
    source_path = tmp_path / "source.txt"
    source_path.write_bytes(b"x\n")
    expected_path = tmp_path / "expected.json"
    expected_path.write_text(
        json.dumps(guard_case.golden, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    record = CaseRecord(
        id="candidate",
        rules=guard_case.rules,
        reason="Raw-parse guard test case.",
        witness="x",
        kind=guard_case.kind,
        input=source_path,
        expected=expected_path,
        line_endings=guard_case.line_endings,
    )
    return ContractCorpus(
        cases=(record,), relations=(), wenmode_evidence_version="0.15.2"
    )


_GUARD_CASES = (
    pytest.param(
        _GuardCase(golden=_ADJACENT_TEXT_GOLDEN, message="merge-plain-text"),
        id="adjacent-plain-text",
    ),
    pytest.param(
        _GuardCase(
            golden=_ADJACENT_TEXT_GOLDEN,
            message="merge-plain-text",
            line_endings=None,
            kind="synthetic",
        ),
        id="synthetic-adjacent-plain-text",
    ),
    pytest.param(
        _GuardCase(
            golden={
                "type": "root",
                "children": [{"type": "paragraph", "children": [_plain_text("a\rb")]}],
            },
            message="normalize-line-endings",
        ),
        id="carriage-return",
    ),
    pytest.param(
        _GuardCase(
            golden={
                "type": "root",
                "children": [{"type": "paragraph", "position": {"line": 1}}],
            },
            message="remove-position",
        ),
        id="position-member",
    ),
    pytest.param(
        _GuardCase(
            golden={
                "type": "root",
                "children": [{"type": "paragraph", "data": {}}],
            },
            message="remove-empty-data",
        ),
        id="empty-data",
    ),
    pytest.param(
        _GuardCase(
            golden={"type": "root", "children": []},
            message="normalize-line-endings",
            line_endings="crlf",
        ),
        id="crlf-line-endings",
    ),
)


@pytest.mark.parametrize("guard_case", _GUARD_CASES)
def test_structural_guard_rejects_raw_parse_gap(
    tmp_path: Path, guard_case: _GuardCase
) -> None:
    """A case whose golden needs canonicalization is a loader error."""
    case_corpus = _corpus_with_case(tmp_path, guard_case)

    with pytest.raises(ValueError, match=guard_case.message) as caught:
        select_decision_corpus_cases(case_corpus)

    assert "candidate" in str(caught.value), (
        "guard errors must name the offending corpus case"
    )


def test_clean_markdown_case_is_selected(tmp_path: Path) -> None:
    """A raw-parse-ready Markdown case passes the guard and is selected."""
    clean = _GuardCase(golden={"type": "root", "children": []})
    selected = select_decision_corpus_cases(_corpus_with_case(tmp_path, clean))

    assert tuple(case.id for case in selected) == ("candidate",), (
        "the clean Markdown case must be selected"
    )


def test_transformation_tagged_case_is_not_selected(tmp_path: Path) -> None:
    """A case carrying a transformation rule is excluded from selection."""
    tagged = _GuardCase(
        golden=_ADJACENT_TEXT_GOLDEN,
        rules=("NF-2", "merge-plain-text"),
    )

    selected = select_decision_corpus_cases(_corpus_with_case(tmp_path, tagged))

    assert not selected, "a transformation-tagged case must not be selected"


def test_carriage_return_in_member_name_is_not_rejected(tmp_path: Path) -> None:
    """Line-ending normalization does not rewrite member names."""
    golden: JSONValue = {"type": "root", "children": [], "unknown\rfield": 0}
    clean = _GuardCase(golden=golden)

    selected = select_decision_corpus_cases(_corpus_with_case(tmp_path, clean))

    assert tuple(case.id for case in selected) == ("candidate",), (
        "a carriage return in a member name must not fail the guard"
    )


def test_clean_synthetic_case_is_not_selected(tmp_path: Path) -> None:
    """A clean synthetic NF-2 to NF-7 case is excluded without a guard error."""
    synthetic = _GuardCase(
        golden={"type": "root", "children": []},
        line_endings=None,
        kind="synthetic",
    )

    selected = select_decision_corpus_cases(_corpus_with_case(tmp_path, synthetic))

    assert not selected, "a synthetic case must not enter the Markdown selection"
