"""Test strict JSON equality, difference paths, and value narrowing.

Run ``uv run pytest -v tests/test_strict_json.py``.
"""

from __future__ import annotations

import json
import typing as typ

import pytest
from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from tests.support.strict_json import (
    JSONValue,
    as_json_value,
    first_difference,
    strict_json_equal,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_KEYS = ("a", "b", "c", "d")
_FRESH_KEYS = ("x", "y", "z", "w")
_SCALAR_VALUES: tuple[JSONValue, ...] = (None, True, False, 0, 1, -1, "x", "y", "xy")
_CODE_DRAWS = 7


def _decode_json(codes: list[int]) -> JSONValue:
    """Decode a fixed-length code list into a JSON value.

    Returns
    -------
    JSONValue
        The decoded value.

    Examples
    --------
    ``_decode_json([13, 6, 0, 0, 0, 0, 0])`` returns ``{"b": "x"}``.
    """
    value, _ = _decode_at(codes, 0)
    return value


def _decode_at(codes: list[int], index: int) -> tuple[JSONValue, int]:
    """Decode one value starting at ``index``.

    Returns
    -------
    tuple[JSONValue, int]
        The decoded value and the next unused code index.
    """
    if index >= len(codes):
        return None, index
    code = codes[index]
    index += 1
    if code < len(_SCALAR_VALUES):
        return _SCALAR_VALUES[code], index
    if code == 9:
        return [], index
    if code <= 12:
        items: list[JSONValue] = []
        for _ in range(code - 9):
            child, index = _decode_at(codes, index)
            items.append(child)
        return items, index
    mapping: dict[str, JSONValue] = {}
    for offset in range(code - 12):
        child, index = _decode_at(codes, index)
        mapping[_KEYS[(code + offset) % len(_KEYS)]] = child
    return mapping, index


@st.composite
def _json_values(draw: st.DrawFn) -> JSONValue:
    """Build recursive JSON values from supported scalars, lists, and objects."""
    codes = [draw(st.integers(min_value=0, max_value=15)) for _ in range(_CODE_DRAWS)]
    return _decode_json(codes)


def _json_text(value: JSONValue) -> str:
    """Render a value so Python equality cannot hide bool/int differences."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _replacement_scalar(value: JSONValue) -> JSONValue:
    """Return a scalar that differs strictly from ``value``."""
    match value:
        case None:
            return False
        case bool():
            return int(value)
        case int():
            return value + 1
        case str():
            return value + "!"
        case _:
            message = "replacement requires a scalar value"
            raise AssertionError(message)


def _fresh_key(existing: cabc.Iterable[str]) -> str:
    """Return a key not present in ``existing``."""
    taken = set(existing)
    return next(key for key in _FRESH_KEYS if key not in taken)


def _mapping_mutations(
    mapping: dict[str, JSONValue],
) -> cabc.Iterator[tuple[str, JSONValue]]:
    """Yield whole-mapping mutations: add, delete, and rename a member."""
    yield "add-member", {**mapping, _fresh_key(mapping): None}
    if not mapping:
        return
    first_key = next(iter(mapping), "")
    yield (
        "delete-member",
        {key: member for key, member in mapping.items() if key != first_key},
    )
    renamed_key = _fresh_key((*mapping, first_key))
    yield (
        "rename-member",
        {
            (renamed_key if key == first_key else key): member
            for key, member in mapping.items()
        },
    )


def _list_mutations(items: list[JSONValue]) -> cabc.Iterator[tuple[str, JSONValue]]:
    """Yield whole-list mutations: insert, delete, and swap distinct items."""
    yield "insert-element", [*items, None]
    if not items:
        return
    yield "delete-element", list(items[1:])
    for index, first in enumerate(items):
        for later in range(index + 1, len(items)):
            if _json_text(first) != _json_text(items[later]):
                swapped = list(items)
                swapped[index], swapped[later] = swapped[later], swapped[index]
                yield "swap-elements", swapped
                return


def _member_mutations(
    mapping: dict[str, JSONValue],
) -> cabc.Iterator[tuple[str, JSONValue]]:
    """Yield single-site mutations inside each member of ``mapping``."""
    for key, member in mapping.items():
        for kind, mutated in _mutations(member):
            yield kind, {**mapping, key: mutated}


def _item_mutations(
    items: list[JSONValue],
) -> cabc.Iterator[tuple[str, JSONValue]]:
    """Yield single-site mutations inside each element of ``items``."""
    for index, item in enumerate(items):
        for kind, mutated in _mutations(item):
            yield kind, [*items[:index], mutated, *items[index + 1 :]]


def _mutations(value: JSONValue) -> cabc.Iterator[tuple[str, JSONValue]]:
    """Yield every applicable single-site mutation of ``value``."""
    match value:
        case dict() as mapping:
            yield from _mapping_mutations(mapping)
            yield from _member_mutations(mapping)
        case list() as items:
            yield from _list_mutations(items)
            yield from _item_mutations(items)
        case _:
            yield "replace-scalar", _replacement_scalar(value)


def test_bools_are_not_equal_to_matching_integers() -> None:
    """Strict equality rejects Python's bool/int conflation."""
    true_value: JSONValue = True
    false_value: JSONValue = False
    assert not strict_json_equal(true_value, 1), "True must not equal 1"
    assert not strict_json_equal(false_value, 0), "False must not equal 0"
    assert first_difference(true_value, 1) == "root", (
        "difference must name the root path"
    )


def test_member_order_is_ignored() -> None:
    """Strict equality ignores object member order but not list order."""
    assert strict_json_equal({"a": 1, "b": [2, 3]}, {"b": [2, 3], "a": 1}), (
        "object member order must not affect strict equality"
    )


def test_added_none_member_is_detected() -> None:
    """A null-valued member is a real difference from an absent member."""
    assert not strict_json_equal({"a": None}, {}), "an added null member differs"
    assert first_difference({"a": None}, {}) == "root.a", (
        "difference path must name the added member"
    )


def test_swapped_list_elements_are_detected() -> None:
    """List order is significant even when members are equal by value."""
    assert not strict_json_equal([1, 2], [2, 1]), "swapped elements differ"
    assert first_difference([1, 2], [2, 1]) == "root[0]", (
        "difference path must name the first changed element"
    )


def test_nested_difference_reports_member_path() -> None:
    """Difference reporting descends through lists and mappings."""
    actual: JSONValue = {"children": [{"type": "text", "value": "x"}]}
    expected: JSONValue = {"children": [{"type": "text", "value": "y"}]}
    assert first_difference(actual, expected) == "root.children[0].value", (
        "nested difference must report the complete path"
    )


def test_identical_values_have_no_difference() -> None:
    """Identical structures report no difference."""
    value: JSONValue = {"type": "root", "children": [None, True, 0, "x"]}
    assert first_difference(value, value) is None, "identical values must be equal"


@pytest.mark.parametrize(
    "value",
    [None, True, 0, "x", [1, "a"], {"k": [None, False]}],
    ids=["null", "true", "zero", "text", "list", "object"],
)
def test_as_json_value_accepts_supported_values(value: JSONValue) -> None:
    """Supported JSON values pass through the narrowing helper unchanged."""
    assert strict_json_equal(as_json_value(value, "sample"), value), (
        "supported JSON values must be returned unchanged"
    )


@pytest.mark.parametrize(
    ("value", "error_type", "message"),
    [
        (1.5, TypeError, "forbidden floating-point value"),
        ("\ud800", ValueError, "invalid Unicode scalar"),
        ({"\ud800": "x"}, ValueError, "object key contains an invalid Unicode scalar"),
        ({1: "x"}, TypeError, "object key must be a string"),
    ],
    ids=["float", "surrogate", "surrogate-key", "non-string-key"],
)
def test_as_json_value_rejects_unsupported_values(
    value: object, error_type: type[Exception], message: str
) -> None:
    """Unsupported JSON domain values raise located errors."""
    with pytest.raises(error_type, match=message):
        as_json_value(value, "sample")


@given(value=_json_values())
@settings(max_examples=100, deadline=None)
@example(value={"a": True, "b": [0, "x"]})
@example(value=[None, {"a": "x"}])
@example(value=[])
def test_single_site_mutations_are_detected(value: JSONValue) -> None:
    """Every single-site mutation is detected and reported."""
    assert strict_json_equal(value, value), "a value must equal itself"
    for kind, mutated in _mutations(value):
        event(f"mutation kind: {kind}")
        assert _json_text(mutated) != _json_text(value), (
            f"generated {kind} mutation was a no-op"
        )
        assert not strict_json_equal(mutated, value), (
            f"strict comparison missed a {kind} mutation"
        )
        assert first_difference(mutated, value) is not None, (
            f"difference reporting missed a {kind} mutation"
        )
