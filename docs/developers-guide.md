# Developer guide

This guide explains the contributor workflow for this repository.

## Local workflow

The public entrypoint for formatting, linting, typechecking, and tests is
`make all`. Narrower Make targets may be invoked when investigating a specific
failure, and changes should be reconciled with the aggregate gate before being
considered complete.

`make lint` runs Ruff (pinned to `$(RUFF_VERSION)`), `make interrogate` for
100% docstring coverage across `$(PYTHON_TARGETS)`, the PyPy-backed Pylint
runner, the `df12-python-lints` Pylint pass under CPython `$(DF12_PYTHON)`,
`ambrleaks` over `tests/`, and the strict Skylos dead-code gate. See
[ADR-001](adrs/adr-0001-python-lint-architecture.md) for the four-tier lint
architecture.

`make interrogate` prints Interrogate's verbose report and fails on any
`MISSED` row. The percentage alone is not enough, because it is rounded to one
decimal place and can pass a lone undocumented definition. `INTERROGATE`,
`INTERROGATE_TARGETS` and `INTERROGATE_FLAGS` override the command, the paths
and the options.

Ruff and ty versions are pinned in three places: `RUFF_VERSION` and
`TY_VERSION` in the `Makefile`, the matching environment variables in
`.github/workflows/ci.yml`, and the `==`-pinned entries in the `dev` dependency
group of `pyproject.toml`. `tests/test_toolchain_contract.py` asserts the three
sites agree; bump them together.

### Skylos dead-code gate

Skylos runs through the installed `df12-skylos` command from
[df12-python-lints](https://github.com/leynos/df12-python-lints), provisioned by
`make skylos` at the commit in `$(DF12_SKYLOS_SHA)` (its `skylos` extra
carries the one Skylos pin). It scans the production roots in
`[tool.df12_skylos]`, excluding the paths in `[tool.skylos] exclude`, with the
strict gate configuration in `pyproject.toml`, so any unreviewed production
dead-code finding fails `make lint`. The tool runs under Python 3.14 because
Skylos parses source with its own runtime AST; pinning the interpreter prevents
phantom findings on newer syntax.

Investigate every finding before responding to it. Remove genuine dead code.
For verified false positives, prefer a typed
`[[tool.skylos.dead_code.entrypoints]]` rule in `pyproject.toml` when an
implicit runtime caller can be modelled. Class attributes are not modelled by
entry-point rules: record those as documented allow-list entries using the bare
symbol name, because qualified names silently do not suppress the finding:

```bash
make skylos-allow SYMBOL=<symbol> REASON="<evidence for the runtime caller>"
```

`SYMBOL` and `REASON` are both required and must contain non-whitespace text;
`df12-skylos allow` exits with status 2 otherwise. The variable is named
`SYMBOL` (not `NAME`) because WSL injects `NAME` with the hostname. The write
is serialized with a lock on the ignored `.pyproject.toml.df12.lock` file, so
concurrent recordings cannot lose entries.

Bare-name allow-list entries apply repository-wide. Record a concrete runtime
reader in the reason, so a later symbol with the same name cannot inherit an
exception silently.

### How the Makefile workflows are covered

Two complementary layers protect the `lint` and `typecheck` workflows:

- **Structural contracts** (`tests/test_lint_pipeline_contract.py`,
  `tests/test_skylos_lint_contract.py`) parse the Makefile with `makeutil` and
  assert what it *declares*: the tier order, each invocation's shape, and
  agreement between the sites that pin a tool.
- **Execution-boundary tests** (`tests/test_make_execution_boundary.py`)
  assert what Make actually *does*. They run `make -f <repository Makefile>`
  from a temporary directory with `UV` overridden to a recorder script, so
  every tier is dispatched and its expanded arguments captured without any real
  linter, type checker, or `uv` download running. They cover the dispatch
  order, the arguments each tier receives, and failure propagation — that a
  failing tier fails the target and that no later tier runs.

Add to both layers when changing a workflow: the structural contract guards the
recipe, and the execution test guards the behaviour.

### Makefile parser for contract tests

`make test` requires the `makeutil` Makefile parser on `PATH`; the contract
tests use it to assert Make interfaces structurally instead of matching source
text. CI installs it with the shared `install-makeutil` action, which downloads
a prebuilt release and checks it against a pinned digest and the release's own
`.sha256` file. Locally, download `makeutil-x86_64-unknown-linux-musl` (or the
`aarch64` build) from the release the `install-makeutil` action defaults to,
listed at <https://github.com/leynos/makeutil/releases>, verify it against the
matching `.sha256` file, and put it on `PATH` as `makeutil`.

Every CI job that runs the full pytest suite installs Makeutil independently
through that action and smoke-tests the binary in a `Verify makeutil` step;
`tests/test_skylos_lint_contract.py` asserts the pinned action reference, the
absence of a from-source pin, and the smoke step in each applicable workflow.
The assertions themselves live in `tests/support/makeutil_contract.py`; bump
the pinned action reference there and in the workflows together.

Run `make audit` as the dependency vulnerability gate. It runs `pip-audit` for
Python dependencies, and Rust-enabled projects also run `cargo audit` from the
`rust_extension` crate directory.

Run `make spelling` to enforce en-GB-oxendict spelling in tracked Markdown. The
shared `typos-config-builder` gate (v0.1.4, run under Python 3.14) regenerates
`typos.toml` from the live shared dictionary and the `typos.local.toml` overlay
on every run, so a word added to the shared dictionary needs no change here and
`typos.toml` must never be drift checked in continuous integration. It is a
generated artefact that is committed whenever the gate changes it; the local
cache that keeps the gate usable when the authority is temporarily unreachable
is ignored by Git. Add only narrow project-specific terms and exclusions to
`typos.local.toml`, whose inline-code exemption applies to Markdown only; never
edit generated `typos.toml` by hand. `make all` runs the gate.

## Maintain syrupy-mdast

Treat the [technical design](syrupy-mdast-design.md) as the normative v1
architecture and follow the [roadmap](roadmap.md) for its implementation
sequence.

V1 uses Python dependencies only. Bun, Node.js, TypeScript, JavaScript
manifests, lockfiles, and installed JavaScript package assets are not runtime,
build, test, or wheel dependencies.

### Maintain the canonical contract corpus

The test-only
[canonical Markdown contract corpus](../tests/fixtures/markdown_contract/README.md)
contains the reviewed examples for ADR-004. `manifest.toml` orders cases and
relations; `sources/` preserves raw Markdown bytes in `.txt` files;
`synthetic/` holds AST-shaped inputs; `expected/` contains hand-authored JSON;
and `assertions/contract-assertions.json` indexes rules, relations, node types,
preferred member order, and focused semantic markers.

Run the focused integrity suite with:

```bash
uv run pytest -v tests/test_markdown_contract.py tests/test_markdown_contract_loading.py
```

Its loader and integrity tests are test support only: they validate metadata,
source bytes, expected payloads, and relationships without parsing Markdown or
canonicalizing trees. Passing this suite proves fixture integrity, not parser
conformance. Semantic assertions in `tests/support/markdown_contract.py` are
private to corpus tests and are reused for authored payloads and copied-golden
negative controls; they never generate expected output. Manifest-shape and path
helpers stay private to `markdown_contract_loading.py`; its
`_register_unique_identifier` helper checks both case and relation IDs.

When changing a case, review the manifest, source or synthetic input, source
witness, expected payload, relation membership, assertion index, and focused
test assertions together. Preserve source bytes and declared line endings;
never regenerate expected JSON from the parser or canonicalizer under test.
Future parser and canonicalizer tests must consume these authored expectations
as independent results and verify runtime conformance at their implementation
seams.

Editing a case tagged `NF-2` to `NF-7` now also affects the decision suite
described in
[Verify Wenmode's normative AST decisions](#verify-wenmodes-normative-ast-decisions).
An `NF-2` to `NF-7` case without a transformation tag must strictly equal raw
Wenmode output, so changing one of those goldens needs the same ADR review as
the decision catalogue.

### V1 public contract

The package-level public surface is deliberately limited to `MarkdownAstError`
and `MarkdownAstSnapshotExtension`. The dependency-free `syrupy_mdast._core`
package owns the error taxonomy and must not import Syrupy or Wenmode.
`_extension.py` is the thin Syrupy adapter: it uses the `mdast.json` filename
suffix and text write mode, accepts only `str` input, and rejects unsupported
Syrupy property controls before the unimplemented serialization seam.

The package targets Python 3.12 or later and declares Syrupy `>=5.0.0,<7.0.0`
and the reviewed `wenmode==0.15.2` release (BSD-3-Clause).
`syrupy_mdast/py.typed` is part of the wheel so type checkers can use the
package's annotations from installed distributions.

### Verify the Python-only dependency boundary

The test-only `tests/support/package_boundary.py` classifies archive paths.
`tests/support/local_commands.py` supplies the bounded runner, the
virtual-environment interpreter lookup, and the credential-scrubbed environment
shared by the packaging helpers: `run_command` fails on a non-zero exit, while
`run_command_expecting_failure` returns the process for a deliberate failure.
`tests/support/wenmode_installation.py` prepares a local wheelhouse and creates
fresh wheel and editable installations through `install_project`, while
`tests/support/wenmode_offline_install.py` proves a missing Wenmode wheel fails
visibly. The session `wheelhouse` fixture in `tests/conftest.py` is shared by
the installation scenarios and the manifest contract, so the project wheel,
runtime wheels, and build backend are downloaded and inspected once per test
worker. Reuse these helpers for package boundary tests, not production parsing.
Run the installation, manifest, and classifier checks with:

```bash
uv run pytest -v tests/test_package_boundary.py \
  tests/test_package_manifest_contract.py tests/test_wenmode_dependency_bdd.py
```

Wheelhouse preparation fetches wheels before isolation. Installation uses an
empty cache and `--offline --no-index`; the child probe restricts `PATH` and
uses audit-hook negative controls before parsing. The container acceptance
matrix and its network and executable-absence controls are specified in the
[1.2.1 execution plan](execplans/1-2-1-wenmode-runtime-dependency.md). Audit
hooks are test instrumentation, not a security sandbox.

### Upgrade Wenmode

1. Keep Wenmode exactly pinned.
2. Run the canonical corpus against the pinned and candidate versions.
3. Run the Wenmode normative-decision suites and the upgrade drill described in
   [Verify Wenmode's normative AST decisions](#verify-wenmodes-normative-ast-decisions).
4. Classify every snapshot payload difference before merge.
5. Update the corpus manifest's and the decision catalogue's
   `wenmode_evidence_version` together, and only after the ADR-003 report
   classifies the differences.
6. Record any required snapshot migration and release-note work.

### Verify a wheel

1. Build and install the wheel in an isolated Python environment.
2. Run CommonMark and GitHub Flavoured Markdown (GFM) assertions.
3. Inspect the wheel and reject JavaScript source, JavaScript manifests,
   JavaScript lockfiles, and installed JavaScript package directories.

### Verify the internal Wenmode seam

`syrupy_mdast/_wenmode.py` owns the only call into Wenmode. Every call builds a
fresh GitHub-profile parser with positions disabled, parses once, and returns
`to_ast()` unchanged; the module caches nothing and stays out of
`syrupy_mdast.__all__`. Its contract and isolation evidence live in
`tests/test_wenmode_adapter.py`, `tests/test_wenmode_adapter_properties.py`,
`tests/test_wenmode_adapter_concurrency.py`, and
`tests/test_wenmode_adapter_workers.py`, with shared doubles and documents in
`tests/support/wenmode_adapter.py`. The doubles patch the module's own `Parser`
and `github` names, and `parse_directly` supplies an expectation that does not
come from the code under test.

Wenmode resets its reference and footnote tables when a parser is reused, so a
correct tree proves nothing about parser ownership. Assert construction counts
and retained instances instead of comparing sequential output alone; that is
what rejects a cached parser. The concurrency tests coordinate through a
two-party barrier and per-source events rather than sleeps, and every wait,
join, and future result carries a five-second bound. A global lock around
`parse` is a known limitation of the negative control: it deadlocks the nested
call until the global pytest timeout instead of failing a bounded assertion.

Run the focused suites sequentially:

```bash
uv run pytest -v tests/test_wenmode_adapter.py \
  tests/test_wenmode_adapter_bdd.py
uv run pytest -v tests/test_wenmode_adapter_properties.py \
  --hypothesis-show-statistics
uv run pytest -v tests/test_wenmode_adapter_concurrency.py
uv run pytest -v -n 2 --dist=each tests/test_wenmode_adapter_workers.py
```

`--dist=each` is required for worker evidence: it runs the worker test once per
xdist worker, so the report must name both `gw0` and `gw1`. The Hypothesis
statistics report a few "invalid" cases (about 5% of examples); those are
entropy overruns, not rejected inputs, and the classification events must still
show definition, redefinition, and definition-free sequences.

Installed evidence covers the same seam from outside the checkout.
`tests/support/wenmode_runtime_probe.py` runs in a fresh wheel installation and
a fresh editable installation with JavaScript runtimes absent and socket and
subprocess audit events denied, then parses five documents through
`syrupy_mdast._wenmode.parse_markdown`. The fifth document repeats the labels
of the fourth without defining them, so its literal text proves the two calls
kept separate reference and footnote state.
`tests/support/wenmode_seam_sensitivity.py` reruns that probe with the seam
replaced by a callable that raises `SeamBypassError` and requires the probe to
fail with that name. The control is not ceremonial: a probe that imported
Wenmode directly succeeds under the same replacement, as the recorded negative
control showed, so only a failing control makes the passing run evidence about
the seam. `install_and_probe` runs the control in both installation modes,
which keeps the wheel and editable reports equally sensitive. The probe is
installation and isolation evidence about the seam, not evidence about the
public surface: the seam has no public entrypoint until roadmap 2.1.1
implements the parsing pipeline and 2.3.1 the snapshot serialization. The
public surface is covered by `tests/test_public_api_contract.py` and,
behaviourally, by the scenarios in `tests/features/public_extension.feature`.

Run the public-boundary scenarios and the installed evidence directly:

```bash
uv run pytest -v tests/test_public_extension_bdd.py
uv run pytest -v tests/test_wenmode_dependency_bdd.py tests/test_package_boundary.py
```

### Verify Wenmode's normative AST decisions

Roadmap 1.2.3 pins the four GitHub-profile decisions that ADR-004 ratified
before any parsing feature existed: resolved ordinary references (`NF-2`),
structural footnotes (`NF-3`), omitted nullable members (`NF-4` and `NF-5`),
and raw HTML (`NF-6` and `NF-7`). The
[2026-11-16 amendment](adrs/adr-0004-parser-profile-and-normalization.md#amendment-2026-11-16-footnote-labels-and-html-filtering-scope)
records the corrected wording these tests follow. The unit suites run through
the internal seam `syrupy_mdast._wenmode.parse_markdown` so regression doubles
and preset controls reach the parser, while the behavioural scenarios parse
through Wenmode's public `Parser(github(), positions=False)` API because the
package's public parse surface arrives with roadmap 2.1.1. Both compare raw
`to_ast()` output with reviewed data and never canonicalize.

The paths, fixtures, and test modules for this suite are listed in the
[repository layout](repository-layout.md#wenmode-decision-evidence-paths)
document. `tests/fixtures/wenmode_decisions/README.md` documents the schema,
the hand-authoring rule, and the expected-change rule. The seven clause
classifiers are `reference-resolution`, `footnote-members`,
`footnote-label-provenance`, `no-null-members`, `image-alt-present`,
`align-elements`, and `html-escape-scope`; each returns the violation paths in
a tree. The three real-preset controls and four regression doubles are in
`tests/support/wenmode_decision_doubles.py`.

Comparisons are strict JSON equality: member order is ignored, but types,
member sets, list lengths, and list order must match exactly. `true` is not
equal to `1`. A failure is attributed by the clause classifiers of the clauses
that name the evidence, so a parser change names the violated clause and its
paths, or reports unclassified drift when no classifier covers it. To add a
probe, author its `source` and root-shaped `expected` tree from the ADR text,
add the record, and list its ID beside the clause and in the probe's `clauses`.
The two lists must agree in both directions: a one-sided link is a loader
error. To add a clause, cite an existing ADR-004 `NF` bullet or amendment
heading and give it at least one probe or selected corpus case. Do not change
an existing `expected` value to match parser output: changing one requires an
ADR-004 amendment or a superseding ADR, cited in the commit.

Corpus selection is the `NF-2` to `NF-7` Markdown cases whose rule tags include
no transformation identifier, plus a structural guard: a selected case must use
`lf` or `none` line endings and its golden must hold no CR in any string value,
no `position`, no empty `data`, and no adjacent exact-shape plain-text
siblings; member names are not rewritten by line-ending normalization, so a
carriage return there is not a guard error. A case that fails the guard is a
loader error telling its author to add the transformation tag. A synthetic case
is structurally checked too, but its missing line-ending metadata is not a
guard error; only Markdown cases face that check. Today the tag-based exclusion
removes no case; the guard is what proves a selected case needs no
canonicalization. `NF-2` to `NF-7` cases named by clauses must be selected, and
at least 48 cases are required.

The generated footnote property checks the model's root-level placement (all
definitions before or all after the reference paragraph), each reference's
identifier and label in order, and the text gap before each reference, so
swapping references or moving definitions fails the property. The
`html-escape-scope` classifier is pure over its inputs: callers pass
`reference_html` nodes produced by
`reference_html_nodes(source, profile=…, parser_factory=…)` or
`ReferenceProvenance(profile, parser_factory)` from
`tests/support/wenmode_decision_mismatch.py`. The reference profile is
`github()` with `create_preset(..., replace=[HtmlBlock(), RawHtml()])`, and the
parser factory is explicit, so the classifier module never constructs a parser.
`tests/support/wenmode_decision_doubles.py::seam_provenance()` reads the seam's
current `Parser` and `github` names for controls and regression doubles; unit
and property tests pass that provenance explicitly to `decision_mismatch` and
`evidence_violations`. The classifier matches the unfiltered reference `html`
nodes to the tree's nodes with a minimum-cost assignment ordered by severity
and document-order displacement: an exact value with the correct marker costs
least, then a marker-only mismatch, a raw disallowed escape, and unrelated
value drift, with the nearest document position breaking ties. A count mismatch
raises `ValueError`; unrelated value drift adds no clause violation, so
`decision_mismatch` reports unclassified drift rather than a false clause
violation, while a dropped marker on a filtered tag is reported at the matched
node's `.data` path. When callers pass the reference nodes directly,
`decision_mismatch` classifies without constructing a parser.
`test_reordered_html_nodes_are_unclassified_drift`,
`test_html_value_drift_is_unclassified_drift`, and
`test_reordered_html_nodes_keep_marker_violation_paths` cover those paths. The
assignment solver lives in `tests/support/wenmode_decision_assignment.py`; its
property test compares it with brute-force permutation search and proves it
does not mutate its input. The `footnote-members` classifier normalizes a
definition label the way Wenmode 0.15.2 does through
`tests/support/wenmode_decision_labels.py`: it decodes backslash escapes and
character references, collapses whitespace, and applies Unicode `casefold()`.
`tests/support/wenmode_decision_mismatch.py` routes both `evidence_violations`
and `decision_mismatch` through one classifier dispatch, so an
`html-escape-scope` clause takes the same explicit-provenance path in both.
`decision_mismatch` documents that classifier `ValueError` results, such as a
count mismatch or a missing reference provenance, become classifier-error
detail in the unclassified-drift message rather than a clause violation.

Evidence loading has a pure model and explicit I/O boundaries.
`tests/support/wenmode_decision_model.py::corpus_evidence(catalogue, case,
source=…, expected=…)`
builds a `DecisionEvidence` from supplied text;
`tests/support/wenmode_decisions.py::load_corpus_evidence(catalogue, case)`
performs the file reads and is tested for missing-source (`OSError`) and
invalid-JSON (`ValueError`) failures. The same module holds the catalogue
loader and ADR-004 source parsing, while
`tests/support/wenmode_decision_selection.py::select_decision_corpus_cases`
holds corpus selection policy. `tests/test_wenmode_decision_selection.py`
covers the pure evidence builder, both loader boundaries, and the selection
guard. The behavioural scenarios in
`tests/test_wenmode_normative_decisions_bdd.py` use only the public Wenmode
parser and the evidence loaders; the regression-double outline and the
CommonMark preset-family test live in the unit layers
(`tests/test_wenmode_normative_decisions.py` and
`tests/test_wenmode_normative_decision_properties.py`).

Run the focused suites with:

```bash
uv run pytest -v -n 2 \
  tests/test_strict_json.py \
  tests/test_wenmode_decision_catalogue.py \
  tests/test_wenmode_decision_selection.py \
  tests/test_wenmode_decision_assignment.py \
  tests/test_wenmode_normative_decisions.py \
  tests/test_wenmode_decision_html.py \
  tests/test_wenmode_normative_decision_properties.py \
  tests/test_wenmode_normative_decisions_bdd.py \
  --hypothesis-show-statistics
```

The upgrade drill proves the suite detects a real upstream change without
installing into the worktree or `/tmp`. `uv run --isolated` keeps its ephemeral
environment in uv's cache, and `-o FILE` avoids the ANSI colour codes
`uv export` otherwise writes when stdout is redirected here:

```bash
set -o pipefail
uv export --frozen --no-hashes --no-emit-project --no-header \
  --no-emit-package wenmode -o /tmp/drill-reqs-syrupy-mdast.txt
for version in 1.0.0rc1 0.15.3; do
  uv run --isolated --no-project --python 3.12 \
    --with-requirements /tmp/drill-reqs-syrupy-mdast.txt \
    --with "wenmode==${version}" \
    python -m pytest -p no:cacheprovider -q \
      tests/test_wenmode_decision_catalogue.py \
      tests/test_wenmode_normative_decisions.py \
      tests/test_wenmode_decision_html.py
done
git status --short   # expect no output
```

`test_evidence_version_matches_installed_wenmode` must fail naming the drilled
version, while every decision-evidence test passes. That tripwire is the single
evidence-version source: the catalogue loader requires
`wenmode_evidence_version` to equal the corpus manifest's value, and only this
test compares the shared value with the installed Wenmode release. Confirm the
invocation with `tests/test_wenmode_adapter.py` before running the drill.

Re-use policy: the modules above are test-only and own raw-parser decision
evidence. Roadmap 2.1.1 may reuse `select_decision_corpus_cases`,
`first_difference`, `strict_json_equal`, the `strict_fields` readers, and the
classifiers for wider corpus conformance. Canonicalization must not be added
here; it belongs to roadmap 2.1.2.

### Run the verification layers

- Run dependency-free domain tests directly.
- Test the Wenmode, canonical JSON, and Syrupy adapters independently.
- Run end-to-end tests from the source tree and an installed wheel.
- Reject Wenmode and Syrupy imports from the domain core with architecture
  tests.
- Run same-process contention, interleaving, and re-entrant parser-isolation
  tests.
- Cover both serial pytest and pytest-xdist execution.

## Automation scripts

The [Scripting standards](scripting-standards.md) document provides guidance
for adding or updating helper scripts. New and updated scripts are expected to
use `Cyclopts` for command-line interfaces, `cuprum` for typed and
catalogue-bound external command execution, `pathlib` for filesystem paths, and
`cmd-mox` for tests that mock external executables.

Script changes should update the scripting guide when they introduce a new
convention, command catalogue, testing pattern, or operational expectation that
future contributors need to follow.

## GitHub Actions

This repository includes GitHub Actions workflows and local composite actions
under `.github/`.

- `.github/workflows/ci.yml` runs on pushes to `main` and on pull requests. It
  sets up Python 3.13, installs `uv`, validates the `Makefile` with `mbake`,
  installs the pinned Makeutil parser, runs `make build`, `make check-fmt`,
  `make lint` (Ruff + `make interrogate` + the PyPy-backed Pylint runner + the
  `df12-python-lints` pass + `ambrleaks` + the strict Skylos dead-code gate),
  `make typecheck`, and `make audit`. On a pull request it then delegates test
  execution and coverage generation to the shared coverage action, which
  ratchets coverage against the baseline `main` last saved. When the Rust
  extension is enabled, it also sets up Rust, installs Rust lint and test
  tools, and passes `rust_extension/Cargo.toml` to coverage.
- The same workflow's additive `compatibility-matrix` job uses
  `fail-fast: false` and tests Python 3.12, 3.13, and 3.14 against the Syrupy
  floor (`5.0.0`) and the newest release below 7.0.0. The floor lane explicitly
  installs `syrupy==5.0.0` after dependency synchronization; the latest lane
  runs `uv pip install --upgrade "syrupy<7.0.0"` so it explicitly upgrades
  within the declared upper bound. Each lane runs the package contract tests.
  The `tests/test_compatibility_matrix_contract.py` test checks the matrix
  dimensions, their relationship to the package dependency range, and the
  explicit latest-lane installation command.
- `.github/workflows/coverage-main.yml` runs on pushes to `main` and on manual
  dispatch. It runs the test suite through the shared coverage action, which
  writes the ratchet baseline, and uploads the report to CodeScene. It is the
  only workflow that contacts CodeScene; see
  [CodeScene coverage publication](#codescene-coverage-publication).
- `.github/workflows/act-validation.yml` runs rendered workflow validation in a
  separate workflow. It installs `act`, checks Docker availability, installs
  the pinned Makeutil parser, and runs `make test WITH_ACT=1` outside the
  coverage path.
- `.github/workflows/release.yml` publishes wheels when a `v*.*.*` tag is
  pushed. It builds a pure Python wheel, creates a GitHub release with
  generated release notes, downloads wheel artefacts, and uploads them to the
  tag release.
- `.github/workflows/build-wheels.yml` is a reusable workflow for extension
  builds. It accepts a Python version and builds wheels across Linux, Windows,
  and macOS architectures via `.github/actions/build-wheels`.
- `.github/actions/build-wheels` wraps `cibuildwheel` with `uvx` and uploads
  architecture-specific wheel artefacts.
- `.github/actions/pure-python-wheel` builds a pure Python wheel with
  `uv build --wheel` and uploads the resulting artefact.
- `.github/dependabot.yml` enables dependency update pull requests for GitHub
  Actions and Python packages. Rust-enabled projects also receive Cargo updates.

### Dependabot policy

Every ecosystem is checked for updates daily. Each has one wildcard `groups`
rule limited to `minor` and `patch` updates, so routine bumps arrive as a
single pull request per ecosystem. Ungrouped bumps each edit the same files, so
whichever merges first leaves the remaining pull requests out of date, which
disables their auto-merge and strands them until someone rebases them by hand.
One group removes the same-file collision. Major updates stay ungrouped: each
arrives in its own pull request, where it can be reviewed and built on its own.
The `github-actions` entry also lists a `shared-actions` group
(`leynos/shared-actions*`, no `update-types`) ahead of the wildcard group. A
bump of a shared-actions pin moves one commit SHA to another and has no semver
level, so the typed wildcard group never takes it.

The `github-actions` entry uses `directories` rather than `directory`, because
`/` covers only `.github/workflows` and the root action manifest. Dependabot
does not descend into `.github/actions`, so each composite action needs its own
glob entry; without one, those action pins silently fall behind the workflows
that call them.

`tests/test_dependabot_config_contract.py` enforces these properties. It
derives the expected action directories from the repository, so adding a
composite action fails the suite until Dependabot is configured to watch it.

### CodeScene coverage publication

[ADR-002](adrs/adr-0002-main-owns-codescene-coverage-publication.md) records
the decision and the options it rejected.

Main owns CodeScene. `.github/workflows/coverage-main.yml` is the one
publisher: on each push to `main` it measures coverage, writes the ratchet
baseline, and uploads the report. Pull requests measure coverage in `ci.yml`
and ratchet it against that baseline, but never contact CodeScene. A pull
request runs arbitrary head-repository code, so a CodeScene step it could reach
would either hand `CS_ACCESS_TOKEN` to a fork or leave a secret-less fork
waiting on a check that can never be produced.

- The pull-request lane's `Test and Measure Coverage` step runs only on pull
  requests, sets `with-ratchet: 'true'` and `publish-artefact: 'false'`, and
  holds no CodeScene step, client, host, or credential. The rule covers every
  workflow a pull request can start, including local reusable workflows and
  local composite actions those workflows run.
- Both coverage steps set `UV_PYTHON: '3.13'` in their `env`, and the contract
  requires the two `env` mappings to match. `generate-coverage` builds its own
  venv with `uv venv`, which takes the newest Python uv can find. The lint step
  downloads CPython 3.14 for its tools, so an unpinned pull-request lane
  measured under 3.14 while the publisher measured under 3.13. The two count
  lines differently, which put every pull request about three points below the
  baseline with no code change.
- The publisher's check step runs one exact command,
  `echo "available=${{ secrets.CS_ACCESS_TOKEN != '' }}" >> "$GITHUB_OUTPUT"`.
  The upload step runs only when that output is `true` and the ref is
  `refs/heads/main`, and passes the secret straight to the uploader's
  `access-token` input. No `env` block holds the token, because the uploader is
  a composite action that hands its step's `env` to the nested steps it runs.
- No checksum input is passed. The uploader verifies the CLI archive it
  downloads against `archive_sha256` in its own `cli-manifest.json` on every
  run, so the manifest the pinned revision carries is the single source of
  truth for that digest.
- The publisher's concurrency group is `coverage-main-${{ github.ref }}`, never
  cancelled. Runs for `main` never overlap, and a newer trigger replaces an
  older pending run rather than queueing behind it. GitHub does not promise to
  start runs in trigger order, so this does not guarantee commit order. A
  manual re-run of an older run keeps its SHA and its run id: it republishes
  that commit's coverage to CodeScene, but replaces no ratchet baseline unless
  the original run saved none.
- The publisher's job declares `environment: codescene`, whose deployment
  policy admits `main` alone. A `workflow_dispatch` aimed at a branch is
  therefore refused for the whole job rather than running and skipping the
  upload; dispatch the publisher on `main`. The token belongs in that
  environment, but moving it there is a pending owner step. Until it moves,
  `CS_ACCESS_TOKEN` is a repository secret that any workflow could read, and
  the contracts above, not the environment, keep it out of what a pull request
  can start. Once it moves, branch code cannot be given the token whatever a
  workflow says. The shared contract's `environment.placement` clause holds the
  placement: every job invoking the uploader declares the environment, no other
  job does, nothing a pull request can start does, names are compared without
  case, and a name computed by an expression is refused.
- With no `CS_ACCESS_TOKEN` secret, as on a fork or before the owner provisions
  one, the check step answers `false` and the upload is skipped; the run shows
  the upload step as skipped rather than failing `main`.
- Merges made by the Dependabot automerge workflow with `GITHUB_TOKEN` fire no
  push, so they reach the publisher only through a later push or a dispatch.
- A dispatch that replaces a pending push uploads the same or a newer commit.
  `generate-coverage` saves the baseline only on a push, so the baseline can
  lag by more than one commit until a later push saves it.

`make test-workflow-contracts` holds this shape by running
`cv005-contracts check`, the shared contract library in `leynos/shared-actions`
(`packages/cv005-contracts`), from a full commit named by `CV005_CONTRACTS_REF`
in the Makefile, and CI runs it as its own step. A fix to the rules is
therefore a pin bump. The target needs `uv`, which fetches the Python 3.13 the
library runs under. The repository's parameters are in `.github/cv005.toml`: its
`repository` name and a `[selection]` table whose
`python-source = "./syrupy_mdast"` is the scope both coverage lanes measure, so
coverage covers the package and not its tests. The publisher's generator must
carry it and every pull-request lane must match it; the ratchet baseline
re-saves at that scope on the next push to `main`. The library reads every
workflow and local action a pull request can reach, and its own suite proves
each rule refuses the shape it exists to refuse, so this repository keeps no
copy of the readers or the refusal cases. Workflows are read strictly: a
duplicate key, or a workflow declaring both a quoted and an unquoted `on` key,
is refused rather than silently resolved.

### Why an immutable pin still needs maintenance

Pinning to a full commit SHA stops a *tag* from moving. It does not freeze the
pins inside the pinned thing. A composite action runs its own `uses:` entries,
so `leynos/shared-actions/…@<sha>` resolves to whatever *that* revision pins,
and a third-party action there can be retired without the composite's own SHA
changing at all.

That is not hypothetical. The `upload-codescene-coverage` revision at
`395f8e86…` nested `actions/cache@6849a648…`, which is v4.1.2. GitHub retired
that release, and any job reaching it fails during **action preparation** —
before the first step runs:

```text
This request has been automatically failed because it uses a deprecated
version of `actions/cache: 6849a648...`.
```

Two properties make this failure mode worth its own maintenance rule. It is
invisible to every local gate, because nothing local resolves a composite's
transitive pins; and it presents as a workflow that passed yesterday and fails
today with no commit in between, which invites the wrong diagnosis (a flaky
runner, or the repository's own change).

So the rule is: a full-SHA pin buys immutability, not staleness immunity. Treat
the transitive dependency set of every pinned composite as scheduled
maintenance. `tests/support/retired_action_revisions.json` lists the revisions
known to be retired, and `tests/test_action_revision_contract.py` fails when a
workflow names one of them or pins a shared action to anything but a full
commit SHA. It keeps no list of approved revisions, so a Dependabot update
needs no edit to the tests. The check reads only what the workflows name, so
when GitHub retires a nested action, add it and each composite revision that
reaches it.

## YAML lint

`make lint` runs `make yamllint` and `make actionlint` as prerequisites.
`make yamllint` runs `yamllint --strict` over every tracked `.yml` and `.yaml`
file, reading `.yamllint.yml`, which extends the estate base
`.yamllint-estate.yml` (a verbatim copy of the estate canon; do not edit it).
The base ignores Helm chart templates (`**/charts/**/templates/`), so a tracked
file there is passed to yamllint but not checked, and a local `ignore` in
`.yamllint.yml` replaces that entry rather than adding to it. Run it from the
repository root, because yamllint resolves `extends` against the current
directory. `make actionlint` checks the GitHub Actions workflows, accepting the
runner labels in `.github/actionlint.yaml`, and runs ShellCheck over their Bash
and `sh` `run:` scripts when it is on `PATH` (it skips PowerShell steps).

Install the tools locally at the versions CI uses:
`uv tool install yamllint==1.38.0`, and the `actionlint` 1.7.12 and
`shellcheck` 0.11.0 release binaries (a package manager's builds can differ and
change what the lint reports). CI installs the same pinned versions with the
`install-yaml-lint` action of `leynos/shared-actions` before it runs
`make lint`. The `YAMLLINT` and `ACTIONLINT` variables name the commands when
they are not on `PATH`.

## Running uv through the helper

Every `uv` call in the Makefile goes through `scripts/uv_gate.py`, a copy of
the helper in
[shared-actions](https://github.com/leynos/shared-actions/tree/main/uv_gate),
with two exceptions, which do not use the helper: the spelling baseline
requires typos-config-builder at a release tag to be called directly; and
`uv build` builds release artefacts in its own environment. The helper cleans
the environment, uses the global uv cache, runs offline first, and goes online
at most once, only when uv proves a cache entry, a managed Python or a Git
source is missing. The copy is vendored byte for byte and is never edited in
place: the concordat `uv-gate-baseline` rule audits its digest, so the
repository's file-length and scripting-stack conventions do not apply to it,
and Ruff excludes it. `make prepare` installs the locked environment, and every
gate that runs the project depends on it. A caller's `UV=/path/to/uv` is
honoured by putting that uv's directory on `PATH`, so the executable must be
named `uv`. A Git-sourced tool that is not cached yet needs uv 0.11.28 or
newer; with an older uv, running the tool once with `uvx` warms the cache.
`uv.lock` changes only through a manual `uv lock`; the gates never change it.
