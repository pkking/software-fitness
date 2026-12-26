# Code-quality criteria index (P0 approved v1)

All criteria below are `status: approved`, version `0.1.0`, approved by the
maintainer on ticket #19 (approval record:
`framework/approvals/approval.p0.criteria/0.1.0.json`). Source: *Clean Code: A Handbook of Agile
Software Craftsmanship*, Robert C. Martin, 1st edition, Prentice Hall (Pearson),
2008 (copyright 2009), ISBN-13 978-0-13-235088-4, authorized in #17. Citation
convention per #17; chapter/section titles are bibliographic identifiers only
and every `source_claim` is an original one-line paraphrase (no verbatim source
text, no `quote` field).

## Criteria

| ID | Version | Status | #2 direction | Title | Operationalization | Source location |
|---|---|---|---|---|---|---|
| `criterion.code-quality.naming.intention-revealing` | 0.1.0 | approved | readability & naming | Use names that reveal intent | semantic | Ch. 2 "Meaningful Names" / "Use Intention-Revealing Names", p. 18 |
| `criterion.code-quality.functions.do-one-thing` | 0.1.0 | approved | cohesion & responsibility | Keep each function focused on one responsibility | semantic | Ch. 3 "Functions" / "Do One Thing", p. 35 |
| `criterion.code-quality.duplication.avoid-repetition` | 0.1.0 | approved | duplication & abstraction | Avoid duplicated logic through appropriate abstraction | semantic | Ch. 3 "Functions" / "Don't Repeat Yourself", p. 48 |
| `criterion.code-quality.intent.explain-in-code` | 0.1.0 | approved | intent | Make intent evident in the code itself | semantic | Ch. 4 "Comments" / "Explain Yourself in Code", p. 55 |
| `criterion.code-quality.complexity.small-functions` | 0.1.0 | approved | manageable complexity | Keep functions small enough to comprehend in one pass | deterministic | Ch. 3 "Functions" / "Small!", p. 34 |
| `criterion.code-quality.comments.context-sensitive` | 0.1.0 | approved | context-sensitive principle | Do not rely on comments to excuse unclear code (context-required) | context-required | Ch. 4 "Comments" / "Comments Do Not Make Up for Bad Code", p. 55 (related: "Good Comments", p. 55) |

## Mapping to #2 directions

- **Readability & naming:** `criterion.code-quality.naming.intention-revealing`
- **Cohesion & responsibility:** `criterion.code-quality.functions.do-one-thing`
- **Duplication & abstraction:** `criterion.code-quality.duplication.avoid-repetition`
- **Intent:** `criterion.code-quality.intent.explain-in-code`
- **Manageable complexity:** `criterion.code-quality.complexity.small-functions`
- **Context-sensitive principle:** `criterion.code-quality.comments.context-sensitive`

## What is not reliably operationalizable

`criterion.code-quality.comments.context-sensitive` is declared
`operationalization.hint: "context-required"` and
`reliably_operationalizable: false`.

Whether a comment is warranted instead of a refactor cannot be decided from
code alone. It depends on author intent, external constraints or linked issues,
whether a clearer refactor is feasible, and project documentation-comment
conventions. The criterion therefore defines **no** automatic pass/fail rule
and sets no source-derived threshold: automated evaluators may locate comments
and gather context, but without the required context the outcome must be
`insufficient-evidence` / `not-evaluated`. `required_context` and
`why_not_operationalizable` are recorded in the artifact.

## Notes

- Every criterion keeps `source_ref`, `source_claim`, `principle.provenance`,
  `criterion.derived_rule`, `criterion.heuristic`, and `authority` structurally
  distinct. Thresholds and definitions are project-chosen and carry
  `change_control: thresholds: approval-required`.
- Each criterion defines compliance, violation, insufficient evidence,
  non-applicability, and representative ambiguous cases.
- Verify with `python3 framework/tools/validate.py` from the repo root.


# Performance-efficiency criteria index (P1, ticket #28)

Three performance-efficiency criteria are `status: approved`, version `0.1.0`,
derived from *Systems Performance: Enterprise and the Cloud* (Brendan Gregg,
2nd edition, Addison-Wesley/Pearson, 2021, ISBN-13 978-0-13-682015-4) under
the #17 paraphrase-only boundary. Edition, chapter/section headings, and page
numbers were verified against the publisher table of contents; every
`source_claim` is an original paraphrase with no `quote` field.

| ID | Version | Direction | Title | Operationalization | Source location |
|---|---|---|---|---|---|
| `criterion.performance.measurement.reproducible-baseline` | 0.1.0 | measurement-driven-analysis | Establish performance claims with reproducible baseline comparisons | deterministic | Ch. 2 "Methodologies" / "2.5.6 Scientific Method", p. 44 |
| `criterion.performance.bottleneck.resource-constraint` | 0.1.0 | bottleneck-identification | Anchor improvements in an identified bottleneck or resource constraint | semantic | Ch. 2 "Methodologies" / "2.5.9 The USE Method", p. 47 |
| `criterion.performance.efficiency.unit-resource-cost` | 0.1.0 | resource-efficiency | Report efficiency as work per unit of constrained resource, not proxies alone | deterministic | Ch. 2 "Methodologies" / "2.5.11 Workload Characterization", p. 54 |

Hardware/software microarchitectural locality (the CS:APP supporting source)
is declared unsupported for automated verdict in P1 rather than manufactured
into a rule. See `docs/dimensions/performance.md` for empirical evidence,
measurements, limitations, and unsupported items.

# Architecture-fitness criteria index (P1, ticket #30)

Three architecture-fitness criteria are `status: approved`, version `0.1.0`,
derived under the #17 paraphrase-only boundary from *Software Architecture in
Practice* (Bass, Clements, Kazman, 4th edition, Addison-Wesley Professional,
2021, ISBN-13 978-0-13-688609-9) and the supporting *Designing Data-Intensive
Applications* (Kleppmann and Riccomini, 2nd edition, O'Reilly Media, 2026,
ISBN-13 978-1-0981-1906-5). Edition and chapter/section titles are verified
bibliographic identifiers; page numbers are unverified (`page: null`). Every
`source_claim` is an original paraphrase with no `quote` field.

| ID | Version | Direction | Title | Operationalization | Source location |
|---|---|---|---|---|---|
| `criterion.architecture-fitness.quality.scenario-evidence` | 0.1.0 | scenario-driven-quality | Specify quality attributes as measurable architecture scenarios | deterministic | Software Architecture in Practice (4th ed.), Ch. 3 "Understanding Quality Attributes" / "Specifying Quality Attribute Requirements: Quality Attribute Scenarios" |
| `criterion.architecture-fitness.dependencies.boundary-direction` | 0.1.0 | dependency-boundaries | Respect declared dependency boundaries between architecture layers | deterministic | Software Architecture in Practice (4th ed.), Ch. 8 "Modifiability" / "Tactics for Modifiability" |
| `criterion.architecture-fitness.tradeoffs.decision-evidence` | 0.1.0 | architecture-tradeoffs | Record alternatives and quality-attribute trade-offs for architecture decisions | deterministic | Designing Data-Intensive Applications (2nd ed.), Ch. 1 "Trade-Offs in Data Systems Architecture" / "Distributed Versus Single-Node Systems" |

Stakeholder scenario elicitation, runtime quality-attribute achievement, and
expert architecture trade-off judgment are declared unsupported for automated
verdict. See `docs/dimensions/architecture-fitness.md` for record conventions,
validation evidence, limitations, and unsupported items.
