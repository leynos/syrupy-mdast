"""Handwritten positive and negative trees for each clause classifier.

Each witness carries the violation paths its classifier must return. An empty
path tuple is a positive witness that must be clean. Example: a tree with a
``link`` carrying ``"identifier"`` is a negative witness for
``reference-resolution`` at ``"root.children[0].children[0].identifier"``.
"""

from __future__ import annotations

import dataclasses
import typing as typ

if typ.TYPE_CHECKING:
    from tests.support.strict_json import JSONValue
    from tests.support.wenmode_decision_model import ClassifierName


@dataclasses.dataclass(frozen=True, slots=True)
class ClassifierWitness:
    """One handwritten tree and the violation paths it must produce."""

    id: str
    classifier: ClassifierName
    tree: JSONValue
    paths: tuple[str, ...]


def _w(
    witness_id: str,
    classifier: ClassifierName,
    tree: JSONValue,
    paths: tuple[str, ...] = (),
) -> ClassifierWitness:
    """Build one classifier witness record."""
    return ClassifierWitness(witness_id, classifier, tree, paths)


def _node(kind: str, **members: JSONValue) -> dict[str, JSONValue]:
    """Build one typed node with the given members."""
    return {"type": kind, **members}


def _root(*children: JSONValue) -> JSONValue:
    """Build a root node holding the given block children."""
    return _node("root", children=list(children))


def _paragraph(*children: JSONValue) -> JSONValue:
    """Build a paragraph node holding the given inline children."""
    return _node("paragraph", children=list(children))


def _text(value: str) -> JSONValue:
    """Build a text node with the given value."""
    return _node("text", value=value)


def _link(**members: JSONValue) -> JSONValue:
    """Build a paragraph link with text ``x`` and the given extra members."""
    return _node("link", children=[_text("x")], url="/u", **members)


def _cell() -> JSONValue:
    """Build an empty table cell."""
    return _node("tableCell", children=[])


def _table(**members: JSONValue) -> JSONValue:
    """Build a two-column table with the given members."""
    return _node(
        "table", children=[_node("tableRow", children=[_cell(), _cell()])], **members
    )


def _footnote_reference(**members: JSONValue) -> JSONValue:
    """Build a footnote reference node with the given members."""
    return _node("footnoteReference", **members)


def _footnote_definition(**members: JSONValue) -> JSONValue:
    """Build a footnote definition node with the given members."""
    return _node("footnoteDefinition", **members)


def _html(**members: JSONValue) -> JSONValue:
    """Build an html node with the given members."""
    return _node("html", **members)


def _reference_witnesses() -> list[ClassifierWitness]:
    """Build reference-resolution witnesses."""
    return [
        _w("reference-clean", "reference-resolution", _root(_paragraph(_link()))),
        _w(
            "reference-link-identifier",
            "reference-resolution",
            _root(_paragraph(_link(identifier="r"))),
            ("root.children[0].children[0].identifier",),
        ),
        _w(
            "reference-definition-node",
            "reference-resolution",
            _root(_node("definition", identifier="r", label="r", url="/u")),
            ("root.children[0]",),
        ),
    ]


def _footnote_member_witnesses() -> list[ClassifierWitness]:
    """Build footnote-members witnesses."""
    return [
        _w(
            "footnote-members-clean",
            "footnote-members",
            _root(
                _paragraph(_footnote_reference(identifier="n", label="n")),
                _footnote_definition(identifier="n", label="n", children=[]),
            ),
        ),
        _w(
            "footnote-members-missing-label",
            "footnote-members",
            _root(_paragraph(_footnote_reference(identifier="n"))),
            ("root.children[0].children[0]",),
        ),
        _w(
            "footnote-members-unfolded-identifier",
            "footnote-members",
            _root(_footnote_definition(identifier="N", label="N", children=[])),
            ("root.children[0].identifier",),
        ),
        _w(
            "footnote-members-unicode-fold",
            "footnote-members",
            _root(_footnote_definition(identifier="ä", label="Ä", children=[])),
        ),
    ]


def _footnote_provenance_witnesses() -> list[ClassifierWitness]:
    """Build footnote-label-provenance witnesses."""
    return [
        _w(
            "provenance-clean",
            "footnote-label-provenance",
            _root(
                _paragraph(_footnote_reference(identifier="note", label="Note")),
                _footnote_definition(identifier="note", label="Note", children=[]),
            ),
        ),
        _w(
            "provenance-label-mismatch",
            "footnote-label-provenance",
            _root(
                _paragraph(_footnote_reference(identifier="note", label="note")),
                _footnote_definition(identifier="note", label="Note", children=[]),
            ),
            ("root.children[0].children[0].label",),
        ),
        _w(
            "provenance-undefined",
            "footnote-label-provenance",
            _root(
                _paragraph(_footnote_reference(identifier="missing", label="missing"))
            ),
            ("root.children[0].children[0]",),
        ),
    ]


def _null_and_alt_witnesses() -> list[ClassifierWitness]:
    """Build no-null-members and image-alt-present witnesses."""
    return [
        _w(
            "no-null-clean",
            "no-null-members",
            _root(_paragraph(_link()), _table(align=[None, "left"])),
        ),
        _w(
            "no-null-title",
            "no-null-members",
            _root(_paragraph(_link(title=None))),
            ("root.children[0].children[0].title",),
        ),
        _w(
            "no-null-data-member",
            "no-null-members",
            _root(_html(value="x", data={"escaped": None})),
            ("root.children[0].data.escaped",),
        ),
        _w(
            "image-alt-clean",
            "image-alt-present",
            _root(_paragraph(_node("image", url="/p", alt=""))),
        ),
        _w(
            "image-alt-missing",
            "image-alt-present",
            _root(_paragraph(_node("image", url="/p"))),
            ("root.children[0].children[0].alt",),
        ),
        _w(
            "image-alt-non-string",
            "image-alt-present",
            _root(_paragraph(_node("image", url="/p", alt=7))),
            ("root.children[0].children[0].alt",),
        ),
    ]


def _align_witnesses() -> list[ClassifierWitness]:
    """Build align-elements witnesses."""
    return [
        _w(
            "align-clean",
            "align-elements",
            _root(_table(align=[None, "left"])),
        ),
        _w(
            "align-wrong-length",
            "align-elements",
            _root(_table(align=["left"])),
            ("root.children[0].align",),
        ),
        _w(
            "align-invalid-entry",
            "align-elements",
            _root(_table(align=["middle", None])),
            ("root.children[0].align[0]",),
        ),
    ]


def _html_witnesses() -> list[ClassifierWitness]:
    """Build html-escape-scope witnesses."""
    return [
        _w(
            "html-clean",
            "html-escape-scope",
            _root(
                _html(value="<pre>\n<iframe>\n</pre>\n"),
                _html(value="<div>\n</div>\n"),
                _html(value="&lt;iframe>\n", data={"escaped": True}),
            ),
        ),
        _w(
            "html-raw-disallowed",
            "html-escape-scope",
            _root(_html(value="<iframe>\n")),
            ("root.children[0].value",),
        ),
        _w(
            "html-dropped-marker",
            "html-escape-scope",
            _root(_html(value="&lt;iframe>\n")),
            ("root.children[0].data",),
        ),
        _w(
            "html-false-marker",
            "html-escape-scope",
            _root(_html(value="&lt;iframe>\n", data={"escaped": False})),
            ("root.children[0].data",),
        ),
        _w(
            "html-type-one-marker",
            "html-escape-scope",
            _root(_html(value="<script>x</script>\n", data={"escaped": True})),
            ("root.children[0].data",),
        ),
    ]


CLASSIFIER_WITNESSES: tuple[ClassifierWitness, ...] = (
    *_reference_witnesses(),
    *_footnote_member_witnesses(),
    *_footnote_provenance_witnesses(),
    *_null_and_alt_witnesses(),
    *_align_witnesses(),
    *_html_witnesses(),
)
