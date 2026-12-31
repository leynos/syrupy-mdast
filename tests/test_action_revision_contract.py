"""Contracts for the action revisions this repository pins.

A composite action that reaches a retired third-party action fails during
action preparation, so these contracts refuse the revisions known to be
retired, and hold every shared-actions reference to a full commit SHA.
"""

from __future__ import annotations

import json
import re

import pytest
import yaml

from tests.support.make_contract import (
    REPO_ROOT,
    mapping,
    objects,
    workflow_document,
    workflow_paths,
)

_ACTION_REVISIONS = "tests/support/retired_action_revisions.json"


def _revision_fixture() -> dict[str, object]:
    """Return the retired pins.

    Returns
    -------
    dict[str, object]
        The fixture's ``retired`` section.
    """
    return mapping(
        json.loads((REPO_ROOT / _ACTION_REVISIONS).read_text(encoding="utf-8")),
        subject="retired action revisions fixture",
    )


def _workflow_uses() -> list[tuple[str, str]]:
    """Return every ``(key, revision)`` pair a workflow step pins.

    Returns
    -------
    list[tuple[str, str]]
        Each ``uses:`` value split into its action path and revision.
    """
    references = [
        reference
        for workflow_path in workflow_paths()
        for reference in _uses_of(workflow_document(workflow_path))
    ]
    return [
        (action, revision)
        for action, _, revision in (
            reference.partition("@") for reference in references
        )
        if revision
    ]


def _uses_of(document: dict[str, object]) -> list[str]:
    """Return every job-level and step-level ``uses:`` scalar in a workflow.

    The parsed scalar is read, not the line, so a quoted reference is seen
    without its quotes.

    Parameters
    ----------
    document : dict[str, object]
        A parsed workflow.

    Returns
    -------
    list[str]
        Each ``uses:`` value, as GitHub reads it.
    """
    jobs = mapping(document.get("jobs", {}), subject="workflow jobs")
    holders = [
        holder
        for job in jobs.values()
        if isinstance(job, dict)
        for holder in (job, *objects(job.get("steps", []), subject="job steps"))
    ]
    return [str(holder["uses"]) for holder in holders if "uses" in holder]


def _repository_pin(reference: str) -> str:
    """Return ``owner/repository@revision`` for any action reference."""
    path, _, revision = reference.partition("@")
    return "/".join(path.split("/")[:2]) + "@" + revision


def _is_retired(dependency: str, retired: dict[str, object]) -> bool:
    """Return whether a dependency is a retired pin or a sub-action of one.

    A retired entry naming a whole repository at a revision, such as
    ``actions/cache@<sha>``, also retires the sub-actions that revision
    ships, such as ``actions/cache/restore@<sha>``: they fail in the same
    action preparation. An entry naming one action path retires only that
    path.

    Parameters
    ----------
    dependency : str
        The nested ``uses:`` reference to judge.
    retired : dict[str, object]
        The fixture's retired pins.

    Returns
    -------
    bool
        Whether the dependency is retired.
    """
    whole_repositories = {pin for pin in retired if pin == _repository_pin(pin)}
    return dependency in retired or _repository_pin(dependency) in whole_repositories


def test_the_obsolete_codescene_revision_is_rejected() -> None:
    """The superseded revision must not come back, in any workflow.

    Its nested ``actions/cache`` pin was retired by GitHub, so a workflow that
    reaches it fails during action preparation, before any step runs. That
    failure is invisible to a local test run, which is exactly why it is
    asserted here.
    """
    retired = mapping(_revision_fixture()["retired"], subject="retired pins")
    for workflow_path in workflow_paths():
        text = (REPO_ROOT / workflow_path).read_text(encoding="utf-8")
        for pin, reason in retired.items():
            assert pin not in text, f"{workflow_path} pins a retired action: {reason}"
        found = _retired_references(_uses_of(workflow_document(workflow_path)), retired)
        assert not found, f"{workflow_path} pins retired actions: {found}"


def _retired_references(references: list[str], retired: dict[str, object]) -> list[str]:
    """Return the references that are retired pins or their sub-actions."""
    return [reference for reference in references if _is_retired(reference, retired)]


def test_a_direct_retired_sub_action_is_refused() -> None:
    """A workflow naming a retired revision's sub-action fails the same way."""
    retired = mapping(_revision_fixture()["retired"], subject="retired pins")
    references = [
        "actions/checkout@v4",
        "actions/cache/restore@6849a6489940f00c2f30c0fb92c6274307ccb58a",
    ]
    found = _retired_references(references, retired)
    assert found == [references[1]], found


def test_shared_action_references_are_pinned_to_a_commit() -> None:
    """Every shared-actions reference names a full commit SHA, whichever it is."""
    references = [
        (action, revision)
        for action, revision in _workflow_uses()
        if action.startswith("leynos/shared-actions/")
    ]
    assert references, "expected at least one shared-actions reference"
    for action, revision in references:
        assert re.fullmatch(r"[0-9a-f]{40}", revision), (
            f"{action}@{revision} must be pinned to a full commit SHA"
        )


@pytest.mark.parametrize(
    ("dependency", "expected"),
    [
        ("actions/cache@6849a6489940f00c2f30c0fb92c6274307ccb58a", True),
        ("actions/cache/restore@6849a6489940f00c2f30c0fb92c6274307ccb58a", True),
        ("actions/cache/save@6849a6489940f00c2f30c0fb92c6274307ccb58a", True),
        ("actions/cache/save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9", False),
        (
            (
                "leynos/shared-actions/.github/actions/generate-coverage"
                "@395f8e8630d431abb4a136847f1c14c4ad5a0ccc"
            ),
            False,
        ),
    ],
)
def test_a_retired_revision_retires_its_sub_actions(
    dependency: str, *, expected: bool
) -> None:
    """A sub-action of a retired repository revision fails the same way."""
    retired = mapping(_revision_fixture()["retired"], subject="retired pins")
    assert _is_retired(dependency, retired) == expected, dependency


def test_a_quoted_reference_is_read_without_its_quotes() -> None:
    """A quoted ``uses:`` must not escape the revision checks."""
    document = yaml.safe_load(
        "jobs:\n  a:\n    steps:\n"
        '      - uses: "leynos/shared-actions/.github/actions/x@abc"\n'
        "  b:\n    uses: 'leynos/shared-actions/.github/workflows/y.yml@def'\n"
    )
    found = _uses_of(document)
    assert found == [
        "leynos/shared-actions/.github/actions/x@abc",
        "leynos/shared-actions/.github/workflows/y.yml@def",
    ], found
