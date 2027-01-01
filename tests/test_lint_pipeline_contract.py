"""Agreement of the df12-python-lints revision across its invocation sites.

What `make lint-python` runs is tested by running it, in
`tests/test_make_execution_boundary.py`. This module only checks that the two
places naming the plugin revision agree.
"""

from __future__ import annotations

import tomllib
import typing as typ

from tests.support.make_contract import REPO_ROOT, variable_tokens

_DF12_DISTRIBUTION: typ.Final = "df12-python-lints"


def test_df12_python_lints_revision_agrees_across_invocation_sites() -> None:
    """The Makefile and pyproject.toml must request the same plugin revision.

    The lint gate resolves the plugin through the Makefile's
    ``DF12_PYTHON_LINTS_REF``, while ``uv sync`` resolves it through the git
    reference in the dev dependency group. If the two drift, the linted
    ruleset depends on which entry point ran, so this asserts they agree
    without constraining which revision is chosen.
    """
    makefile_tokens = variable_tokens("DF12_PYTHON_LINTS_REF")
    assert len(makefile_tokens) == 1, (
        f"DF12_PYTHON_LINTS_REF must hold a single revision, got {makefile_tokens!r}"
    )
    makefile_revision = makefile_tokens[0]

    pyproject = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    dev_dependencies: list[str] = pyproject["dependency-groups"]["dev"]
    specifiers = [
        specifier
        for specifier in dev_dependencies
        if specifier.startswith(f"{_DF12_DISTRIBUTION} @ ")
    ]
    assert len(specifiers) == 1, (
        f"expected exactly one {_DF12_DISTRIBUTION!r} entry in the dev "
        f"dependency group, found {len(specifiers)}"
    )
    _, _, requirement_url = specifiers[0].partition(" @ ")
    _, separator, pyproject_revision = requirement_url.strip().rpartition("@")
    assert separator, (
        f"the {_DF12_DISTRIBUTION!r} dev dependency must request an explicit "
        f"git revision, got {requirement_url.strip()!r}"
    )

    assert makefile_revision == pyproject_revision, (
        f"{_DF12_DISTRIBUTION} is requested at {makefile_revision!r} by the "
        f"Makefile but {pyproject_revision!r} by pyproject.toml; the lint gate "
        "and the synced environment must resolve the same plugin revision"
    )
