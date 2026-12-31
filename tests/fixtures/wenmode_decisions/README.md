# Wenmode decision evidence catalogue

`probes.json` is the test-only catalogue that pins ADR-004's ratified
GitHub-profile decisions (NF-2 to NF-7, as clarified by the
[2026-11-16 amendment](../../../docs/adrs/adr-0004-parser-profile-and-normalization.md#amendment-2026-11-16-footnote-labels-and-html-filtering-scope))
against raw Wenmode output.

## Schema

- `catalogue_version` and `contract_version` must both be `1`.
- `wenmode_evidence_version` must equal the Markdown corpus manifest's value.
- `clauses` is an ordered array of clause records. Each has a unique `id`, an
  `adr_source` resolving to an ADR-004 NF bullet or an `Amendment YYYY-MM-DD`
  heading, a `statement`, a `classifier` name or `null`, and its `probes` and
  `corpus_cases` evidence IDs. Every clause needs at least one evidence item.
- `probes` is an ordered array of probe records. Each has a unique `id`, the
  `clauses` it evidences, a `reason`, a Markdown `source` string, and a
  root-shaped `expected` tree whose `children` member is an array.

The corpus cases named by clauses must be Markdown cases selected by the
raw-parse rule, which excludes transformation-tagged cases and cases whose
golden needs canonicalization.

Probe and clause links must agree in both directions: a clause's `probes` may
name only a probe whose `clauses` names that clause, and a probe's `clauses`
may name only a clause whose `probes` names that probe. The loader rejects a
one-sided link with a located error.

## Hand-authoring rule

Every `expected` tree is hand-authored and reviewed from the ADR text. Tests
never generate, rewrite, or accept expected trees from parser output. To add a
probe, author its source and expected tree from the ratified clause, add the
record, and list its ID beside the clause and in the probe's `clauses`.

Do not change an existing `expected` value to match parser output. Changing one
requires an ADR-004 amendment or a superseding ADR, cited in the commit.
