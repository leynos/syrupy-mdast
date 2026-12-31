"""Test the raw-parse corpus selection and its structural guard.

Run ``uv run pytest -v tests/test_wenmode_decision_selection.py``.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
import typing as typ
from pathlib import Path

import pytest
from wenmode.presets import GFM_DISALLOWED_HTML_TAGS

from syrupy_mdast._wenmode import parse_markdown
from tests.support.markdown_contract import (
    CaseKind,
    CaseRecord,
    ContractCorpus,
    JSONValue,
    LineEndings,
    RelationKind,
    RelationRecord,
    read_source,
)
from tests.support.markdown_contract_loading import load_corpus
from tests.support.strict_json import as_json_value, strict_json_equal
from tests.support.wenmode_decision_model import corpus_evidence
from tests.support.wenmode_decision_rules import DISALLOWED_HTML_TAGS
from tests.support.wenmode_decision_selection import select_decision_corpus_cases
from tests.support.wenmode_decisions import (
    load_corpus_evidence,
    load_decision_catalogue,
)

if typ.TYPE_CHECKING:
    from tests.support.wenmode_decision_model import DecisionCatalogue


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


_FIXTURES = Path(__file__).parent / "fixtures"
_CORPUS_ROOT = _FIXTURES / "markdown_contract"
_CATALOGUE_PATH = _FIXTURES / "wenmode_decisions" / "probes.json"
_NF_DECISION_RULES = frozenset(f"NF-{number}" for number in range(2, 8))
_TRANSFORMATION_RULES = frozenset({
    "remove-position",
    "remove-empty-data",
    "merge-plain-text",
    "normalize-line-endings",
    "order-members",
})
_GFM_SPECIFICATION_TAGS = (
    "title",
    "textarea",
    "style",
    "xmp",
    "iframe",
    "noembed",
    "noframes",
    "script",
    "plaintext",
)


def _parse(source: str) -> JSONValue:
    """Parse Markdown through the internal seam and narrow its raw tree."""
    return as_json_value(parse_markdown(source), "actual tree")


def _assert_relation(relation: RelationRecord, trees: tuple[JSONValue, ...]) -> None:
    """Require equal relations to share one tree and distinct ones to differ."""
    kind: RelationKind = relation.relation
    if kind == "equal":
        first = trees[0]
        for index, tree in enumerate(trees[1:], start=1):
            assert strict_json_equal(tree, first), (
                f"relation {relation.id!r} must be equal at index {index}"
            )
        return
    for left, right in itertools.combinations(trees, 2):
        assert not strict_json_equal(left, right), (
            f"relation {relation.id!r} must keep its cases distinct"
        )


def test_corpus_relations_hold_on_raw_parse() -> None:
    """Selected corpus relation groups hold on raw parser output."""
    corpus = load_corpus(_CORPUS_ROOT)
    selected: dict[str, CaseRecord] = {
        case.id: case for case in select_decision_corpus_cases(corpus)
    }
    active = tuple(
        relation
        for relation in corpus.relations
        if all(case_id in selected for case_id in relation.cases)
    )

    assert len(active) >= 17, "at least 17 relation groups must be selected"
    for relation in active:
        trees = tuple(
            _parse(read_source(selected[case_id].input)) for case_id in relation.cases
        )
        _assert_relation(relation, trees)


def _expected_selection_ids(corpus: ContractCorpus) -> set[str]:
    """Return case IDs matching the selection's rule and kind filters."""
    return {
        case.id
        for case in corpus.cases
        if case.kind == "markdown"
        and set(case.rules) & _NF_DECISION_RULES
        and not set(case.rules) & _TRANSFORMATION_RULES
    }


def test_corpus_selection_covers_every_decision() -> None:
    """The raw-parse selection is bounded below and covers NF-2 to NF-7."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue: DecisionCatalogue = load_decision_catalogue(
        _CATALOGUE_PATH, corpus=corpus
    )
    selected = select_decision_corpus_cases(corpus)
    selected_ids = {case.id for case in selected}

    assert len(selected) >= 48, "at least 48 raw-parse cases must be selected"
    assert selected_ids == _expected_selection_ids(corpus), (
        "selection must match the rule and kind filters exactly"
    )
    selected_rules = {rule for case in selected for rule in case.rules}
    assert selected_rules >= _NF_DECISION_RULES, (
        "selected cases must cover every NF-2 to NF-7 rule"
    )
    for clause in catalogue.clauses:
        missing = sorted(set(clause.corpus_cases) - selected_ids)
        assert not missing, f"clause {clause.id!r} names unselected cases {missing!r}"
    tag_excluded = [
        case.id
        for case in corpus.cases
        if set(case.rules) & _NF_DECISION_RULES
        and set(case.rules) & _TRANSFORMATION_RULES
    ]
    assert not tag_excluded, f"tag exclusion removes no cases: {tag_excluded!r}"


def test_disallowed_tag_list_matches_gfm() -> None:
    """The classifier tag list equals GFM's specification and Wenmode's."""
    assert DISALLOWED_HTML_TAGS == GFM_DISALLOWED_HTML_TAGS, (
        "classifier tags must match Wenmode's public GFM tag list"
    )
    assert DISALLOWED_HTML_TAGS == _GFM_SPECIFICATION_TAGS, (
        "classifier tags must equal the GFM specification's nine tags"
    )


def test_corpus_evidence_is_pure(tmp_path: Path) -> None:
    """corpus_evidence uses supplied text and payload without reading files."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    missing = tmp_path / "missing"
    case = dataclasses.replace(
        next(case for case in corpus.cases if case.id == "link-direct"),
        input=missing,
        expected=missing / "expected.json",
    )

    evidence = corpus_evidence(
        catalogue,
        case,
        source="[x](/u)\n",
        expected={"type": "root", "children": []},
    )

    assert evidence.source == "[x](/u)\n", "source text must pass through unchanged"
    assert evidence.expected == {"type": "root", "children": []}, (
        "expected payload must pass through unchanged"
    )


def test_load_corpus_evidence_reports_missing_source(tmp_path: Path) -> None:
    """A missing case source file surfaces as OSError from the loader."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    original = next(case for case in corpus.cases if case.id == "link-direct")
    case = dataclasses.replace(original, input=tmp_path / "missing-source.md")

    with pytest.raises(OSError, match=r"missing-source\.md"):
        load_corpus_evidence(catalogue, case)


def test_load_corpus_evidence_reports_invalid_expected(tmp_path: Path) -> None:
    """Malformed expected JSON surfaces as ValueError from the loader."""
    corpus = load_corpus(_CORPUS_ROOT)
    catalogue = load_decision_catalogue(_CATALOGUE_PATH, corpus=corpus)
    original = next(case for case in corpus.cases if case.id == "link-direct")
    expected = tmp_path / "invalid-expected.json"
    expected.write_text("{invalid\n", encoding="utf-8")
    case = dataclasses.replace(original, expected=expected)

    with pytest.raises(ValueError, match=r"invalid JSON") as caught:
        load_corpus_evidence(catalogue, case)

    assert expected.name in str(caught.value), "error must name the invalid payload"


@pytest.mark.parametrize(
    ("content", "error_type", "message"),
    [
        pytest.param(None, OSError, r"missing\.json", id="missing-file"),
        pytest.param("{invalid\n", ValueError, "invalid JSON", id="invalid-json"),
    ],
)
def test_catalogue_loader_reports_boundary_errors(
    tmp_path: Path,
    content: str | None,
    error_type: type[Exception],
    message: str,
) -> None:
    """Catalogue I/O and JSON parse errors surface from the loader boundary."""
    path = tmp_path / "missing.json" if content is None else tmp_path / "probes.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    corpus = load_corpus(_CORPUS_ROOT)

    with pytest.raises(error_type, match=message):
        load_decision_catalogue(path, corpus=corpus)
