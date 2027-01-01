# syrupy-mdast Users' Guide

## V1 public contract

Install `syrupy-mdast` with Python 3.12 or later. The package supports Syrupy
5.x and 6.x and currently exports `MarkdownAstError` and
`MarkdownAstSnapshotExtension`.

Register the extension on Syrupy's `snapshot` fixture:

```python
from syrupy_mdast import MarkdownAstSnapshotExtension

assertion = snapshot.with_defaults(
    extension_class=MarkdownAstSnapshotExtension,
)
# After serialization is implemented, compare snapshots through the configured
# assertion:
# assert assertion == "# heading"
```

The extension accepts Markdown source as `str` and is configured for text
snapshots with the `mdast.json` suffix after serialization is implemented. The
`exclude`, `include`, and `matcher` controls are not supported and are rejected
with `ValueError`; non-string input is rejected with `TypeError`. A direct
`serialize` call on valid `str` currently raises `NotImplementedError` until
the canonical serialization milestone is delivered. A snapshot assertion
registered through `snapshot.with_defaults` stops earlier, at the `matcher`
rejection, because Syrupy always supplies that control; the serializer
milestone must decide how to satisfy it. The parser itself is already present
internally but is not a supported entrypoint.

The
[canonical Markdown contract corpus](../tests/fixtures/markdown_contract/README.md)
records normative comparison examples and hand-authored expected results for
future parser and canonicalization work. It does not make serialization
available today; a direct `serialize` call on valid `str`, with no property
controls set, continues to raise `NotImplementedError`.

## Handling MarkdownAstError

Catch `MarkdownAstError` around package operations and inspect its required
keyword-only `category` when handling a failure:

```python
from syrupy_mdast import MarkdownAstError

try:
    # Run a package operation here.
    ...
except MarkdownAstError as error:
    print(error.category)
```

The package installs `wenmode==0.15.2` (BSD-3-Clause) as a Python runtime
dependency. Parsing with that dependency does not require a JavaScript runtime
or network access. The public snapshot serialization interface is not yet
implemented.

## Quality Gates

Generated projects use `make all` as the standard local quality gate. It runs
these targets in order:

- `build`: create the local virtual environment and install development
  dependencies with `uv sync --group dev`.
- `check-fmt`: check Ruff formatting for Python sources and, when Rust is
  enabled, `cargo fmt` for the Rust extension.
- `lint`: run `lint-python` and, when Rust is enabled, `lint-rust`.
- `typecheck`: run `ty check`.
- `test`: run pytest and, when Rust is enabled, Rust tests.
- `test-workflow-contracts`: run the shared CV-005 contract checker
  (`cv005-contracts check --repository .`) against this repository's workflows.
  It needs `uv`, which fetches the Python 3.13 the checker runs under.

`audit` (`pip-audit` and, when Rust is enabled, `cargo audit`) is not part of
`make all`; CI runs it as its own step.

`make interrogate` prints Interrogate's verbose report and fails on any
`MISSED` row. The percentage alone is not enough, because it is rounded to one
decimal place and can pass a lone undocumented definition. `INTERROGATE`,
`INTERROGATE_TARGETS` and `INTERROGATE_FLAGS` override the command, the paths
and the options.

The `lint-python` target runs Ruff from the locked environment, then
Interrogate with `make interrogate` to enforce 100% docstring coverage for the
Python targets, then Pylint under PyPy, then the `df12-python-lints` Pylint
pass under CPython `$(DF12_PYTHON)`, and finally `ambrleaks` to sweep syrupy
snapshots under `tests/` for unredacted values, and finally the strict Skylos
dead-code gate over the production package. The PyPy-backed Pylint pass runs
`uv tool run` with `--python $(PYLINT_PYTHON)` (pinned to `pypy@3.12`) and
`--from 'pylint==$(PYLINT_VERSION)'`, with plugins disabled; PyPy 8 implements
Python 3.12, so this pass runs Pylint's classic messages without a
compatibility shim. The `df12-python-lints` plugin is installed from the
revision the `dev` dependency group names; Skylos runs through the installed
`df12-skylos` command, provisioned by `make skylos` at the commit in
`$(DF12_SKYLOS_SHA)` under Python 3.14.

Pytest discovery is limited to the top-level `tests/` tree. Keep generated
project unit tests there rather than in package module directories or
`unittests/` subdirectories, because CI coverage runs through xdist-backed
SlipCover support.

When the Rust extension is enabled, `lint-rust` runs:

- `cargo doc` with warnings denied;
- `cargo clippy` with the generated Clippy configuration; and
- Whitaker with `whitaker --all`.

The generated Makefile installs Whitaker on demand before local Rust linting
when it is not already available.

## Dependency Auditing

Run `make audit` to check generated project dependencies for known
vulnerabilities. All generated projects run `pip-audit` against the Python
environment created by `uv sync --group dev`. Rust-enabled projects also run
`cargo audit` from the `rust_extension` crate directory.

## Rust Test Behaviour

Rust-enabled projects use `cargo nextest run` when `cargo-nextest` is
available. If `cargo-nextest` is not installed, the generated `test` target
falls back to `cargo test`. Rust documentation tests still run through
`cargo test --doc`.

If cargo is missing from the local environment, generated Rust test targets
fail early with a clear error instead of falling through to an unusable `cargo`
invocation.

## Local GitHub Actions Validation

The generated Makefile supports optional local workflow validation using
[`act`](https://github.com/nektos/act). When `act` is installed and Docker is
available, pass `WITH_ACT=1` to the `test` target:

```bash
make test WITH_ACT=1
```

This sets `RUN_ACT_VALIDATION=1` for the pytest invocation, enabling the
act-based integration tests that run the generated CI workflow locally. Omitting
`WITH_ACT` (or setting it to `0`) skips act validation; the rest of the test
suite runs unchanged.

## Cleaning Local State

Run `make clean` to remove local build and cache outputs, including `.venv`,
`.uv-cache`, `.uv-tools`, Python cache directories, coverage outputs, and Rust
`target` output when the Rust extension is enabled.
