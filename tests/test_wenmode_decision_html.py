"""Prove the per-node Wenmode HTML escape decision over a finite grid.

The grid crosses the nine GFM disallowed tags plus ``pre``, ``div``, and
``span`` with three spellings and block and inline positions. Example:
``test_html_escape_grid[iframe-upper-inline]`` checks two escaped inline
``html`` nodes.
"""

from __future__ import annotations

import dataclasses
import typing as typ

import pytest
from hypothesis import event, given, settings
from hypothesis import strategies as st
from wenmode import Parser
from wenmode.presets import github

import syrupy_mdast._wenmode as wenmode_adapter
from tests.support.strict_json import JSONValue, as_json_value, strict_json_equal
from tests.support.wenmode_decision_doubles import (
    ForbiddenParser,
    forbidden_parser_factory,
    no_html_filter_control,
    seam_provenance,
)
from tests.support.wenmode_decision_mismatch import (
    ReferenceProvenance,
    decision_mismatch,
    reference_html_nodes,
)
from tests.support.wenmode_decision_model import (
    html_escape_evidence,
    walk_nodes,
)
from tests.support.wenmode_decision_rules import DISALLOWED_HTML_TAGS, classify

_ALLOWED = ("pre", "div", "span")
_TYPE_ONE = frozenset({"script", "style", "textarea", "pre"})
_GRID_TAGS = DISALLOWED_HTML_TAGS + _ALLOWED
_SPELLINGS = {
    "lower": str.lower,
    "upper": str.upper,
    "title": str.capitalize,
}
_POSITIONS = ("block", "inline")
_GRID_PARAMS: tuple[tuple[str, str, str], ...] = tuple(
    (tag, spelling, position)
    for tag in _GRID_TAGS
    for spelling in _SPELLINGS
    for position in _POSITIONS
)
_GRID_IDS: tuple[str, ...] = tuple(
    f"{tag}-{spelling}-{position}" for tag, spelling, position in _GRID_PARAMS
)


@dataclasses.dataclass(frozen=True, slots=True)
class HtmlCase:
    """One HTML escape case and its expected ``(value, escaped)`` html nodes."""

    id: str
    source: str
    nodes: tuple[tuple[str, bool], ...]


def _build_case(tag: str, spelling: str, spelled: str, position: str) -> HtmlCase:
    """Build one HTML escape case and its expected ``html`` nodes."""
    case_id = f"{tag}-{spelling}-{position}"
    if position == "block":
        source = f"<{spelled}>\nb\n</{spelled}>\n"
        escaped = tag in DISALLOWED_HTML_TAGS and tag not in _TYPE_ONE
        value = source.replace("<", "&lt;") if escaped else source
        return HtmlCase(case_id, source, ((value, escaped),))
    source = f"a <{spelled}>b</{spelled}> c\n"
    escaped = tag in DISALLOWED_HTML_TAGS
    prefix = "&lt;" if escaped else "<"
    nodes = (
        (f"{prefix}{spelled}>", escaped),
        (f"{prefix}/{spelled}>", escaped),
    )
    return HtmlCase(case_id, source, nodes)


def _grid_case(tag: str, spelling: str, position: str) -> HtmlCase:
    """Build one case from the grid parameters."""
    return _build_case(tag, spelling, _SPELLINGS[spelling](tag), position)


def _parse(source: str) -> JSONValue:
    """Parse Markdown through the internal seam and narrow its raw tree."""
    return as_json_value(wenmode_adapter.parse_markdown(source), "actual tree")


def _reference_nodes(source: str) -> tuple[dict[str, JSONValue], ...]:
    """Return unfiltered reference html nodes through the seam provenance."""
    return seam_provenance().html_nodes(source)


def _expected_node(node: tuple[str, bool]) -> JSONValue:
    """Build the strict expected raw node for one HTML expectation."""
    value, escaped = node
    if escaped:
        return {"type": "html", "value": value, "data": {"escaped": True}}
    return {"type": "html", "value": value}


def _check_html_case(case: HtmlCase) -> None:
    """Parse one HTML case and require its nodes to obey the escape scope."""
    tree = _parse(case.source)
    violations = classify(
        "html-escape-scope",
        "NF-6.escaped",
        tree,
        reference_html=_reference_nodes(case.source),
    )
    assert not violations, f"{case.id} violates html-escape-scope: {violations}"
    actual: JSONValue = typ.cast(
        "JSONValue",
        [visit.node for visit in walk_nodes(tree) if visit.node_type == "html"],
    )
    expected: JSONValue = [_expected_node(node) for node in case.nodes]
    assert strict_json_equal(actual, expected), (
        f"{case.id} html nodes drifted from the escape scope rule"
    )


@pytest.mark.parametrize(("tag", "spelling", "position"), _GRID_PARAMS, ids=_GRID_IDS)
def test_html_escape_grid(tag: str, spelling: str, position: str) -> None:
    """Every tag, spelling, and position obeys the per-node HTML scope."""
    _check_html_case(_grid_case(tag, spelling, position))


_SCOPE_CASES: tuple[HtmlCase, ...] = (
    HtmlCase(
        "type-one-pre",
        "<pre>\n<iframe>\n</pre>\n",
        (("<pre>\n<iframe>\n</pre>\n", False),),
    ),
    HtmlCase(
        "type-one-script",
        "<script>\n<iframe>\n</script>\n",
        (("<script>\n<iframe>\n</script>\n", False),),
    ),
    HtmlCase(
        "div-nested-script",
        "<div>\n<script>\n</div>\n",
        (("<div>\n&lt;script>\n</div>\n", True),),
    ),
    HtmlCase(
        "comment-nested-iframe",
        "<!-- <iframe> -->\n",
        (("<!-- &lt;iframe> -->\n", True),),
    ),
    HtmlCase(
        "attribute-nested-iframe",
        'a <a href="<iframe>">b</a>\n',
        (('<a href="&lt;iframe>">', True), ("</a>", False)),
    ),
    HtmlCase("name-boundary-iframes", "<iframes>\n", (("<iframes>\n", False),)),
    HtmlCase("name-boundary-titlex", "x <titlex> y\n", (("<titlex>", False),)),
    HtmlCase(
        "type-one-indented-script",
        "  <script>x</script>\n",
        (("  <script>x</script>\n", False),),
    ),
    HtmlCase(
        "pre-prefix-tag",
        "<prefix>\n<iframe>\n</prefix>\n",
        (("<prefix>\n&lt;iframe>\n</prefix>\n", True),),
    ),
    HtmlCase(
        "literal-entity-attribute",
        '<div title="&lt;iframe>">\n</div>\n',
        (('<div title="&lt;iframe>">\n</div>\n', False),),
    ),
    HtmlCase(
        "literal-then-filtered-inline",
        "literal &lt;iframe> and <iframe>\n",
        (("&lt;iframe>", True),),
    ),
    HtmlCase(
        "literal-and-filtered-in-one-block",
        '<div title="&lt;iframe>"><iframe></div>\n',
        (('<div title="&lt;iframe>">&lt;iframe></div>\n', True),),
    ),
    HtmlCase(
        "identical-values-one-filtered",
        'a <a title="&lt;iframe>">b</a> <a title="<iframe>">c</a>\n',
        (
            ('<a title="&lt;iframe>">', False),
            ("</a>", False),
            ('<a title="&lt;iframe>">', True),
            ("</a>", False),
        ),
    ),
)


@pytest.mark.parametrize("case", _SCOPE_CASES, ids=lambda case: case.id)
def test_html_escape_scope_cases(case: HtmlCase) -> None:
    """Fixed scope cases obey the block, comment, attribute, and boundary rules."""
    _check_html_case(case)


def _without_data(tree: JSONValue) -> JSONValue:
    """Return the tree with every ``data`` mapping removed recursively."""
    match tree:
        case dict() as mapping:
            return {
                key: _without_data(value)
                for key, value in mapping.items()
                if key != "data"
            }
        case list() as items:
            return [_without_data(item) for item in items]
        case _:
            return tree


@pytest.mark.parametrize(
    ("case_id", "expected_path"),
    [
        ("literal-then-filtered-inline", "root.children[0].children[3].data"),
        ("literal-and-filtered-in-one-block", "root.children[0].data"),
        ("identical-values-one-filtered", "root.children[0].children[5].data"),
    ],
)
def test_dropped_marker_is_reported(case_id: str, expected_path: str) -> None:
    """A dropped escaped marker is reported where the source filtered a tag."""
    case = next(entry for entry in _SCOPE_CASES if entry.id == case_id)
    tree = _without_data(_parse(case.source))
    violations = classify(
        "html-escape-scope",
        "NF-6.escaped",
        tree,
        reference_html=_reference_nodes(case.source),
    )

    assert tuple(violation.path for violation in violations) == (expected_path,), (
        f"{case_id} must report the dropped marker at {expected_path}"
    )


def test_reference_count_mismatch_raises() -> None:
    """A reference/tree html count mismatch is an error, not a rule change."""
    source = "literal &lt;iframe> and <iframe>\n"
    reference = _reference_nodes(source)
    kept = [
        visit.node for visit in walk_nodes(_parse(source)) if visit.node_type == "html"
    ]
    trimmed: JSONValue = {"type": "root", "children": []}

    with pytest.raises(ValueError, match="expected 1 html nodes, found 0"):
        classify("html-escape-scope", "NF-6.escaped", trimmed, reference_html=reference)
    assert len(kept) == len(reference), (
        f"expected {len(reference)} kept html nodes, found {len(kept)}"
    )


def test_classifier_does_not_parse_with_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Supplying reference html keeps the classifier from parsing."""
    source = "literal &lt;iframe> and <iframe>\n"
    tree = _parse(source)
    reference = _reference_nodes(source)
    monkeypatch.setattr(wenmode_adapter, "Parser", ForbiddenParser)
    violations = classify(
        "html-escape-scope",
        "NF-6.escaped",
        tree,
        reference_html=reference,
    )
    assert not violations, f"expected no violations, got {violations}"


def test_reference_html_nodes_ignores_seam_globals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicit profile and factory keep reference parsing off seam globals."""
    source = "literal &lt;iframe> and <iframe>\n"
    monkeypatch.setattr(wenmode_adapter, "github", ForbiddenParser)
    monkeypatch.setattr(wenmode_adapter, "Parser", ForbiddenParser)
    nodes = reference_html_nodes(source, profile=github(), parser_factory=Parser)
    assert len(nodes) == 1, f"expected one reference html node, got {len(nodes)}"


def test_decision_mismatch_with_reference_does_not_parse() -> None:
    """Supplied reference nodes keep decision_mismatch from parsing."""
    source = "literal &lt;iframe> and <iframe>\n"
    tree = _parse(source)
    reference = _reference_nodes(source)
    evidence = html_escape_evidence("dropped-marker", source, tree)
    provenance = ReferenceProvenance(
        profile=github(),
        parser_factory=forbidden_parser_factory,
    )
    mismatch = decision_mismatch(
        evidence,
        _without_data(tree),
        provenance=provenance,
        reference_html=reference,
    )
    assert mismatch is not None, "the dropped marker must be attributed"
    assert "violates NF-6.escaped" in mismatch, (
        f"the supplied reference must attribute the dropped marker: {mismatch}"
    )


def test_reordered_html_nodes_are_unclassified_drift() -> None:
    """Swapped html nodes keep count and markers but report unclassified drift."""
    source = 'a <a href="<iframe>">b</a>\n'
    tree = _parse(source)
    nodes = [visit.node for visit in walk_nodes(tree) if visit.node_type == "html"]
    swapped: JSONValue = {"type": "root", "children": [nodes[1], nodes[0]]}
    evidence = html_escape_evidence("swapped-html-nodes", source, tree)
    mismatch = decision_mismatch(
        evidence, swapped, reference_html=_reference_nodes(source)
    )
    assert mismatch is not None, "swapped html nodes must produce a mismatch"
    assert "unclassified drift" in mismatch, f"not unclassified drift: {mismatch}"
    assert "violates NF-6.escaped" not in mismatch, f"false clause: {mismatch}"


def test_html_value_drift_is_unclassified_drift() -> None:
    """Value drift outside the escape scope is reported as unclassified."""
    for source, index, value in (
        ('a <a href="<iframe>">b</a>\n', 1, "</b>"),
        ("<pre>\n<iframe>\n</pre>\n", 0, "<pre>\n<script>\n</pre>\n"),
    ):
        tree = _parse(source)
        nodes = [visit.node for visit in walk_nodes(tree) if visit.node_type == "html"]
        children: list[JSONValue] = list(nodes)
        children[index] = {**nodes[index], "value": value}
        drifted: JSONValue = {"type": "root", "children": children}
        evidence = html_escape_evidence("html-value-drift", source, tree)
        mismatch = decision_mismatch(
            evidence, drifted, reference_html=_reference_nodes(source)
        )
        assert mismatch is not None, "value drift must produce a mismatch"
        assert "unclassified drift" in mismatch, f"not unclassified drift: {mismatch}"
        assert "violates NF-6.escaped" not in mismatch, f"false clause: {mismatch}"


def test_reordered_html_nodes_keep_marker_violation_paths() -> None:
    """Reordered nodes with a missing marker report the marker at its node."""
    source = 'a <a href="<iframe>">b</a>\n'
    tree = _parse(source)
    nodes = [visit.node for visit in walk_nodes(tree) if visit.node_type == "html"]
    plain = {key: value for key, value in nodes[0].items() if key != "data"}
    reordered: JSONValue = {"type": "root", "children": [nodes[1], plain]}
    evidence = html_escape_evidence("reordered-missing-marker", source, tree)
    mismatch = decision_mismatch(
        evidence, reordered, reference_html=_reference_nodes(source)
    )
    assert mismatch is not None, "reordered missing marker must mismatch"
    assert "root.children[1].data" in mismatch, f"wrong path: {mismatch}"
    assert "violates NF-6.escaped" in mismatch, f"not attributed: {mismatch}"


def test_html_escape_grid_fails_without_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The no-html-filter control makes every escaped grid case fail."""
    no_html_filter_control().install(monkeypatch)
    for tag in _GRID_TAGS:
        for spelling in _SPELLINGS:
            for position in _POSITIONS:
                case = _grid_case(tag, spelling, position)
                if not any(escaped for _, escaped in case.nodes):
                    _check_html_case(case)
                    continue
                with pytest.raises(AssertionError, match="html-escape-scope"):
                    _check_html_case(case)


@st.composite
def _mixed_case_cases(draw: st.DrawFn) -> HtmlCase:
    """Draw an HTML escape case with a mixed-case tag spelling."""
    tag = draw(st.sampled_from(_GRID_TAGS))
    flags = [draw(st.booleans()) for _ in range(len(tag))]
    if all(flags) or not any(flags):
        flags[-1] = not flags[-1]
    spelled = "".join(
        char.upper() if upper else char.lower()
        for char, upper in zip(tag, flags, strict=True)
    )
    position = draw(st.sampled_from(_POSITIONS))
    return _build_case(tag, "mixed", spelled, position)


@given(case=_mixed_case_cases())
@settings(max_examples=100, deadline=None)
def test_mixed_case_spellings_follow_escape_scope(case: HtmlCase) -> None:
    """Mixed-case spellings obey the same per-node escape rule."""
    event(f"escaped: {any(escaped for _, escaped in case.nodes)}")
    event(f"html nodes: {len(case.nodes)}")
    _check_html_case(case)
