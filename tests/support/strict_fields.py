"""Read typed test-data fields and locate every rejection.

The corpus and decision-catalogue loaders share these readers so malformed
test data names the record and member that failed. Example:
``string({"id": "case"}["id"], "case id")`` returns ``"case"``.
"""

import collections.abc as cabc


def table(value: object, location: str) -> dict[str, object]:
    """Return a string-keyed table; ``table({"id": "case"}, "case")`` copies it.

    Returns
    -------
    dict[str, object]
        A shallow copy of the mapping.

    Raises
    ------
    TypeError
        If the value is not a mapping with string keys.
    """
    if not isinstance(value, cabc.Mapping) or any(
        not isinstance(key, str) for key in value
    ):
        message = f"{location} must be a table with string keys"
        raise TypeError(message)
    return dict(value.items())


def string(value: object, location: str) -> str:
    """Require a non-empty string; ``string("NF-1", "rules")`` returns that value.

    Returns
    -------
    str
        The validated string.

    Raises
    ------
    TypeError
        If the value is not a string.
    ValueError
        If the value is empty.
    """
    if not isinstance(value, str):
        message = f"{location} must be a string"
        raise TypeError(message)
    if not value:
        message = f"{location} must be a non-empty string"
        raise ValueError(message)
    return value


def string_tuple(value: object, location: str) -> tuple[str, ...]:
    """Return a tuple of strings; ``string_tuple(["NF-1"], "rules")`` preserves order.

    Returns
    -------
    tuple[str, ...]
        The validated strings in their supplied order.

    Raises
    ------
    TypeError
        If the value is not an array of strings.
    """
    if not isinstance(value, list):
        message = f"{location} must be an array of strings"
        raise TypeError(message)
    strings: list[str] = []
    for item in value:
        if not isinstance(item, str):
            message = f"{location} must contain only strings"
            raise TypeError(message)
        strings.append(item)
    return tuple(strings)
