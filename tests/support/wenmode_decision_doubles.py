"""Real-preset controls and synthetic regression doubles for decision evidence.

A preset control replaces the seam's GitHub profile with another public
Wenmode preset so decision evidence fails in a controlled way. A regression
double wraps the real parser and changes one ratified decision in its tree.
Example: ``PRESET_CONTROLS[0].install(monkeypatch)`` swaps the seam profile.
"""

from __future__ import annotations

import dataclasses
import typing as typ

from wenmode import Parser
from wenmode.presets import (
    HtmlBlock,
    RawHtml,
    commonmark,
    create_preset,
    github,
    streaming,
)

import syrupy_mdast._wenmode as wenmode_adapter
from tests.support.strict_json import JSONValue, as_json_value
from tests.support.wenmode_decision_mismatch import ReferenceProvenance

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

    from tests.support.wenmode_adapter import RuleSource
    from tests.support.wenmode_decision_mismatch import ReferenceParser

type NodeTransform = cabc.Callable[[dict[str, JSONValue]], dict[str, JSONValue]]
type TreeTransform = cabc.Callable[[JSONValue], JSONValue]


def seam_provenance() -> ReferenceProvenance:
    """Return parser provenance read from the seam's current names.

    Preset controls patch ``wenmode_adapter.github`` and regression doubles
    patch ``wenmode_adapter.Parser``; calling this after installation passes
    those active names explicitly into reference-html resolution.

    Returns
    -------
    ReferenceProvenance
        The seam's current profile output and parser factory.

    Examples
    --------
    ``seam_provenance().html_nodes("# plain")`` returns an empty tuple.
    """
    return ReferenceProvenance(
        profile=wenmode_adapter.github(),
        parser_factory=wenmode_adapter.Parser,
    )


class ForbiddenParser:
    """Parser stand-in that fails if hidden parsing constructs it."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        """Refuse construction to prove supplied references need no parser."""
        _ = (args, kwargs)
        message = "reference provenance must not construct a parser"
        raise AssertionError(message)


def forbidden_parser_factory(rules: object, *, positions: bool) -> ReferenceParser:
    """Refuse parser construction to prove supplied references need none."""
    message = (
        f"reference provenance must not construct a parser for {rules!r} "
        f"(positions={positions!r})"
    )
    raise AssertionError(message)


@dataclasses.dataclass(frozen=True, slots=True)
class PresetControl:
    """One alternative Wenmode profile and its predicted clause sets.

    ``predicted_violations`` counts clauses named by mismatching evidence;
    ``predicted_attributed`` counts clauses whose classifier reports a
    violation on a mismatching evidence tree.
    """

    id: str
    profile: cabc.Callable[[], RuleSource]
    predicted_violations: frozenset[str]
    predicted_attributed: frozenset[str]

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Patch the internal seam's ``github`` name for one test."""
        monkeypatch.setattr(wenmode_adapter, "github", self.profile)


def no_html_filter_control() -> PresetControl:
    """Return the recorded no-html-filter preset control."""
    return next(c for c in PRESET_CONTROLS if c.id == "no-html-filter")


def _no_html_filter() -> RuleSource:
    """Return the GitHub preset with unfiltered raw HTML and HTML blocks."""
    return create_preset(github(), replace=[RawHtml(), HtmlBlock()])


PRESET_CONTROLS: tuple[PresetControl, ...] = (
    PresetControl(
        id="streaming",
        profile=streaming,
        predicted_violations=frozenset({
            "NF-2.resolve",
            "NF-2.casefold",
            "NF-2.first-wins",
            "NF-2.unused",
            "NF-2.image",
            "NF-3.structural",
            "NF-3.label-spelling",
            "NF-3.order",
            "NF-3.duplicate",
            "NF-3.unused",
            "NF-3.repeat",
            "NF-4.omitted",
            "NF-6.escaped",
            "NF-6.case",
        }),
        predicted_attributed=frozenset({"NF-6.escaped", "NF-6.case"}),
    ),
    PresetControl(
        id="commonmark",
        profile=commonmark,
        predicted_violations=frozenset({
            "NF-2.resolve",
            "NF-3.structural",
            "NF-3.label-spelling",
            "NF-3.order",
            "NF-3.duplicate",
            "NF-3.unused",
            "NF-3.repeat",
            "NF-4.omitted",
            "NF-5.align-null",
            "NF-6.escaped",
            "NF-6.case",
        }),
        predicted_attributed=frozenset({"NF-6.escaped", "NF-6.case"}),
    ),
    PresetControl(
        id="no-html-filter",
        profile=_no_html_filter,
        predicted_violations=frozenset({"NF-6.escaped", "NF-6.case"}),
        predicted_attributed=frozenset({"NF-6.escaped", "NF-6.case"}),
    ),
)


def _map_nodes(value: JSONValue, transform: NodeTransform) -> JSONValue:
    """Apply ``transform`` to every mapping in a decoded tree."""
    match value:
        case dict() as mapping:
            updated = {
                key: _map_nodes(member, transform) for key, member in mapping.items()
            }
            return transform(updated)
        case list() as items:
            return [_map_nodes(item, transform) for item in items]
        case _:
            return value


def _add_null_title(node: dict[str, JSONValue]) -> dict[str, JSONValue]:
    """Add a null title member to every link that lacks one."""
    if node.get("type") == "link" and "title" not in node:
        return {**node, "title": None}
    return node


def _keep_definitions(tree: JSONValue) -> JSONValue:
    """Prepend an ordinary definition node to the root children."""
    if not isinstance(tree, dict) or tree.get("type") != "root":
        message = "keep-definitions double requires a root mapping"
        raise TypeError(message)
    children = tree.get("children")
    if not isinstance(children, list):
        message = "keep-definitions double requires a root children list"
        raise TypeError(message)
    definition: JSONValue = {
        "type": "definition",
        "identifier": "r",
        "label": "r",
        "url": "/u",
        "title": "t",
    }
    result: dict[str, JSONValue] = dict(tree)
    result["children"] = [definition, *children]
    return result


def _fold_reference_label(node: dict[str, JSONValue]) -> dict[str, JSONValue]:
    """Lower-case a footnote reference's label while definitions stay intact."""
    label = node.get("label")
    if node.get("type") == "footnoteReference" and isinstance(label, str):
        return {**node, "label": label.lower()}
    return node


def _drop_escaped_data(node: dict[str, JSONValue]) -> dict[str, JSONValue]:
    """Remove the escaped data marker from every html node."""
    if node.get("type") == "html" and "data" in node:
        return {key: member for key, member in node.items() if key != "data"}
    return node


def _synth_null_title(tree: JSONValue) -> JSONValue:
    """Return the tree with a null title added to each untitled link."""
    return _map_nodes(tree, _add_null_title)


def _fold_footnote_labels(tree: JSONValue) -> JSONValue:
    """Return the tree with footnote reference labels case-folded."""
    return _map_nodes(tree, _fold_reference_label)


def _drop_data_markers(tree: JSONValue) -> JSONValue:
    """Return the tree with every html node's data marker removed."""
    return _map_nodes(tree, _drop_escaped_data)


@dataclasses.dataclass(frozen=True, slots=True)
class RegressionDouble:
    """One synthetic tree change that violates exactly its recorded clause."""

    id: str
    evidence_id: str
    clause: str
    description: str
    transform: TreeTransform

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Patch the internal seam's parser for one test."""
        monkeypatch.setattr(wenmode_adapter, "Parser", self)

    def __call__(self, rules: RuleSource, *, positions: bool) -> RegressionParser:
        """Wrap one real parser so its trees receive this double's change."""
        return RegressionParser(self, rules, positions=positions)


class RegressionDocument:
    """Document proxy that transforms one real parse result's AST."""

    def __init__(self, document: object, double: RegressionDouble) -> None:
        """Retain the real document and double that owns the transform."""
        self._document = document
        self._double = double

    def to_ast(self) -> dict[str, object]:
        """Convert the real document and return the transformed raw tree."""
        delegate = typ.cast("typ.Any", self._document)
        raw = as_json_value(delegate.to_ast(), "tree")
        transformed = self._double.transform(raw)
        return typ.cast("dict[str, object]", transformed)


class RegressionParser:
    """Parser proxy that delegates to one real Wenmode parser."""

    def __init__(
        self, double: RegressionDouble, rules: RuleSource, *, positions: bool
    ) -> None:
        """Build the real parser and retain the transforming double."""
        self._parser = Parser(rules, positions=positions)
        self._double = double

    def parse(self, source: str) -> RegressionDocument:
        """Parse with the real parser and wrap the returned document."""
        return RegressionDocument(self._parser.parse(source), self._double)


REGRESSION_DOUBLES: tuple[RegressionDouble, ...] = (
    RegressionDouble(
        id="null-title",
        evidence_id="link-title-absent",
        clause="NF-4.omitted",
        description="synthesizes a null title on links",
        transform=_synth_null_title,
    ),
    RegressionDouble(
        id="kept-definitions",
        evidence_id="link-full-reference-before",
        clause="NF-2.resolve",
        description="keeps ordinary definition nodes",
        transform=_keep_definitions,
    ),
    RegressionDouble(
        id="folded-labels",
        evidence_id="footnote-label-from-definition",
        clause="NF-3.label-spelling",
        description="case-folds footnote labels",
        transform=_fold_footnote_labels,
    ),
    RegressionDouble(
        id="dropped-data",
        evidence_id="html-filtered-iframe",
        clause="NF-6.escaped",
        description="drops the escaped data marker",
        transform=_drop_data_markers,
    ),
)
