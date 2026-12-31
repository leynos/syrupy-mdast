# Repository layout

This document describes the shape of the `syrupy-mdast` repository and the
responsibilities of its major paths. It is the canonical home for
repository-layout guidance; procedures for working in those paths live in the
[developer guide](developers-guide.md).

The sketch below shows the tracked top-level paths. It is illustrative, not
exhaustive: dot-directories for tool caches and virtual environments are
omitted.

```text
.
├── .github/               # CI workflows, Dependabot, and local actions
├── .rules/                # Python coding guidelines for contributors
├── docs/                  # design, guides, ADRs, roadmap, ExecPlans
├── syrupy_mdast/          # installable Python package
├── tests/                 # tests, test support, and fixtures
├── AGENTS.md              # contributor and agent instructions
├── Makefile               # formatting, lint, test, and audit targets
├── pyproject.toml         # packaging and tool configuration
├── uv.lock                # locked Python dependency graph
└── typos.local.toml       # narrow repository spelling exceptions
```

## Source code and tests

- `syrupy_mdast/` is the installable package. `__init__.py` exports the public
  contract, `_extension.py` holds the Syrupy adapter, `_wenmode.py` is the
  internal Wenmode parser seam, and `_core/` holds dependency-free domain
  errors and the core import boundary. Only `_core/` is kept free of Wenmode,
  Syrupy, and test imports; the boundary is enforced by tests.
- `tests/` holds every unit, behavioural, property, and contract test. Tests
  live outside the package because coverage uses xdist-backed SlipCover.
  `tests/features/` holds the pytest-bdd feature files bound by their companion
  `tests/test_*_bdd.py` modules.
- `tests/support/` holds test-only helpers shared by several suites. Nothing
  here is imported by the installed package.
- `tests/fixtures/markdown_contract/` holds the canonical Markdown contract
  corpus: `sources/*.txt` Markdown inputs (the `.txt` suffix keeps their bytes
  visible), `expected/*.json` hand-authored payloads, `synthetic/*.json`
  synthetic trees, `assertions/contract-assertions.json`, and `manifest.toml`,
  which names each case, its rules, and its relations.
- `tests/fixtures/wenmode_decisions/` holds `probes.json`, the strict JSON
  catalogue of ADR-004 clauses and probes, with its schema `README.md`.

## Documentation and configuration

- `docs/` holds long-lived reference material: the technical design, user and
  developer guides, this layout document, the roadmap, the migration guide, the
  scripting standards, and the documentation style guide.
- `docs/adrs/` holds accepted Architecture Decision Records (ADRs); ADR-004
  records the parser profile and normalization contract.
- `docs/execplans/` holds living ExecPlans. The plan budgets exclude this
  directory from their net-line counts.
- `.github/workflows/` holds the Continuous Integration (CI) workflows;
  `.github/actions/` holds the local `build-wheels` and `pure-python-wheel`
  composite actions they call.
- `.rules/` holds the Python guidelines referenced by `AGENTS.md`.
- `.concordat/` holds repository enrolment metadata read by host tooling.
- `Makefile`, `pyproject.toml`, `uv.lock`, `typos.local.toml`, and the
  `.*lint*` configuration files define the local gates.

## Wenmode decision evidence paths

Roadmap 1.2.3 adds the following test-only modules. They own raw-parser
decision evidence and must not gain canonicalization logic. Their operating
procedures are in the developer guide section
[Verify Wenmode's normative AST decisions](developers-guide.md#verify-wenmodes-normative-ast-decisions).

| Path                                                    | Responsibility                                                                   |
| :------------------------------------------------------ | :------------------------------------------------------------------------------- |
| `tests/fixtures/wenmode_decisions/probes.json`          | Clauses, probes, classifiers, and corpus-case evidence for NF-2 to NF-7.         |
| `tests/fixtures/wenmode_decisions/README.md`            | Schema, hand-authoring rule, and expected-change rule for the catalogue.         |
| `tests/support/wenmode_decisions.py`                    | Catalogue loader, ADR-004 source parsing, and corpus-evidence I/O boundary.      |
| `tests/support/wenmode_decision_selection.py`           | Corpus selection policy over the NF-2 to NF-7 rule tags.                         |
| `tests/support/wenmode_decision_guard.py`               | Structural guard proving a selected corpus golden needs no canonicalization.     |
| `tests/support/wenmode_decision_model.py`               | Frozen catalogue and evidence records, pure evidence builders, and tree walkers. |
| `tests/support/wenmode_decision_labels.py`              | Wenmode-mirroring footnote label normalization.                                  |
| `tests/support/wenmode_decision_assignment.py`          | Pure minimum-cost assignment solver for HTML node matching.                      |
| `tests/support/wenmode_decision_rules.py`               | The seven clause classifiers and `classify`; no parser construction.             |
| `tests/support/wenmode_decision_mismatch.py`            | Explicit reference provenance and violation attribution for strict mismatches.   |
| `tests/support/wenmode_decision_witnesses.py`           | Handwritten positive and negative classifier witnesses.                          |
| `tests/support/wenmode_decision_doubles.py`             | Preset controls, regression doubles, seam provenance, and forbidden parser.      |
| `tests/support/wenmode_decision_strategies.py`          | Reference and footnote Hypothesis grammars and models.                           |
| `tests/support/wenmode_decision_nullable_strategies.py` | Nullable-member Hypothesis grammar and model.                                    |
| `tests/support/wenmode_decision_property_checks.py`     | Model checks shared by the generated properties.                                 |
| `tests/features/wenmode_normative_decisions.feature`    | Behavioural decision scenarios through the public Wenmode parser.                |
| `tests/support/strict_json.py`                          | Order-insensitive strict JSON equality and difference paths.                     |
| `tests/support/strict_fields.py`                        | Typed field readers shared with the corpus loader.                               |
| `tests/test_wenmode_normative_decisions.py`             | Probes, selected corpus cases, relations, controls, and selection checks.        |
| `tests/test_wenmode_decision_catalogue.py`              | Catalogue integrity and classifier witnesses.                                    |
| `tests/test_wenmode_decision_selection.py`              | Selection, structural guard, evidence-builder, and loader-boundary tests.        |
| `tests/test_wenmode_decision_assignment.py`             | Hypothesis optimality and query-path tests for the assignment solver.            |
| `tests/test_wenmode_decision_html.py`                   | Exhaustive HTML escape grid, scope cases, and explicit-provenance parser tests.  |
| `tests/test_wenmode_normative_decision_properties.py`   | Generated properties, negative controls, and CommonMark family check.            |
| `tests/test_wenmode_normative_decisions_bdd.py`         | Contract scenarios through the public Wenmode parser.                            |
| `tests/test_strict_json.py`                             | Strict JSON comparator and value-narrowing tests.                                |
