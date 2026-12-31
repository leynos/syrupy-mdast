"""Compare decoded JSON values strictly and report the first difference.

Objects compare without regard to member order, lists compare element by
element, and scalars compare only when their types match, so ``True`` is not
equal to ``1``. Example: ``strict_json_equal([1], [1])`` returns ``True``,
while ``first_difference({"a": None}, {})`` returns ``"root.a"``.
"""

from __future__ import annotations

type JSONValue = str | int | bool | list[JSONValue] | dict[str, JSONValue] | None


def _mapping_difference(
    actual: dict[str, JSONValue],
    expected: dict[str, JSONValue],
    path: str,
) -> str | None:
    """Return the first differing member of two mappings, or ``None``."""
    differing_keys = sorted(actual.keys() ^ expected.keys())
    if differing_keys:
        return f"{path}.{differing_keys[0]}"
    for key, expected_member in expected.items():
        difference = first_difference(actual[key], expected_member, f"{path}.{key}")
        if difference is not None:
            return difference
    return None


def _list_difference(
    actual: list[JSONValue],
    expected: list[JSONValue],
    path: str,
) -> str | None:
    """Return the first differing element of two lists, or ``None``."""
    if len(actual) != len(expected):
        return path
    for index, (actual_item, expected_item) in enumerate(
        zip(actual, expected, strict=True)
    ):
        difference = first_difference(actual_item, expected_item, f"{path}[{index}]")
        if difference is not None:
            return difference
    return None


def first_difference(
    actual: JSONValue, expected: JSONValue, path: str = "root"
) -> str | None:
    """Return the path of the first strict difference, or ``None`` when equal.

    Returns
    -------
    str | None
        ``None`` when the values are strictly equal; otherwise a dotted,
        index-qualified path such as ``"root.children[0].value"``.

    Examples
    --------
    ``first_difference(True, 1)`` returns ``"root"`` because the types differ.
    """
    match (actual, expected):
        case (dict() as actual_mapping, dict() as expected_mapping):
            return _mapping_difference(actual_mapping, expected_mapping, path)
        case (list() as actual_items, list() as expected_items):
            return _list_difference(actual_items, expected_items, path)
        case (dict() | list(), _):
            return path
        case (_, dict() | list()):
            return path
        case _:
            if type(actual) is type(expected) and actual == expected:
                return None
            return path


def strict_json_equal(actual: JSONValue, expected: JSONValue) -> bool:
    """Return whether two JSON values are strictly equal.

    Returns
    -------
    bool
        ``True`` exactly when ``first_difference(actual, expected)`` is
        ``None``.
    """
    return first_difference(actual, expected) is None


def _narrow_string(value: str, location: str) -> str:
    """Require a string that encodes as strict UTF-8."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        message = f"{location} contains an invalid Unicode scalar"
        raise ValueError(message) from error
    return value


def as_json_value(value: object, location: str) -> JSONValue:
    """Validate a decoded value and narrow it to the JSON value domain.

    Returns
    -------
    JSONValue
        The same value, typed as a recursive JSON value.

    Raises
    ------
    TypeError
        If the value is a float, has a non-string mapping key, or is not a
        supported JSON value. An invalid Unicode scalar also raises
        ``ValueError``.

    Examples
    --------
    ``as_json_value({"a": [True]}, "payload")`` returns the mapping unchanged.
    """
    match value:
        case None | bool() | int():
            return value
        case float():
            message = f"{location} contains a forbidden floating-point value"
            raise TypeError(message)
        case str() as text:
            return _narrow_string(text, location)
        case list() as items:
            return [
                as_json_value(item, f"{location}[{index}]")
                for index, item in enumerate(items)
            ]
        case dict() as members:
            narrowed: dict[str, JSONValue] = {}
            for key, member in members.items():
                if not isinstance(key, str):
                    message = f"{location} object key must be a string"
                    raise TypeError(message)
                validated_key = _narrow_string(key, f"{location} object key")
                narrowed[validated_key] = as_json_value(member, f"{location}.{key}")
            return narrowed
        case _:
            message = f"{location} contains an unsupported JSON value"
            raise TypeError(message)
