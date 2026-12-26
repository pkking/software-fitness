# Architecture-fitness dimension (P1, ticket #30)

**Requirement:** [#12 Architecture fitness](https://github.com/pkking/software-fitness/issues/12) (Epic [#1](https://github.com/pkking/software-fitness/issues/1) P1)
**Ticket:** [#30 Derive and validate architecture fitness principles and evaluators](https://github.com/pkking/software-fitness/issues/30)
**Branch:** `p1/architecture-fitness` (held-out split: `heldout/p1-architecture-fitness`, never merged)
**Framework reuse:** P0 artifact contracts, evaluator runtime/result contract, validation harness, governance/approval model, and portability contract are reused; no separate framework was introduced.

## 1. Verified knowledge sources and licensing boundary

Bibliographic facts were verified against publisher catalogue/table-of-contents material on 2026-12-26. Only public bibliographic facts, chapter/section titles as identifiers, and original paraphrases are stored here. No source body text, code listing, figure, table, or excerpt is reproduced, and no artifact carries a `quote` field (same boundary as #17). Page numbers were not verified for these editions, so `page` is `null` and `page_verification` is `unverified`; edition and chapter/section titles are the citation identity.

| Role | Work | Edition / publisher / year | ISBN-13 | Verified sections used |
|---|---|---|---|---|
| Primary | *Software Architecture in Practice*, Len Bass, Paul Clements, Rick Kazman | 4th edition, Addison-Wesley Professional (Pearson), 2021 (copyright 2022) | 978-0-13-688609-9 (print); 978-0-13-688567-2 (eText) | Ch. 3 "Understanding Quality Attributes" / "Specifying Quality Attribute Requirements: Quality Attribute Scenarios" (3.3); Ch. 8 "Modifiability" / "Tactics for Modifiability" (8.2, including "Restrict Dependencies"); related: Ch. 3 / "Quality Attribute Considerations"; Ch. 21 "Evaluating an Architecture"; Ch. 15 "Software Interfaces"; Ch. 20 "Designing an Architecture" / "More on ADD Step 6: Creating Preliminary Documentation during the Design" |
| Supporting | *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*, Martin Kleppmann and Chris Riccomini | 2nd edition, O'Reilly Media, 2026 | 978-1-0981-1906-5 (print); 978-1-0981-1905-8 (digital) | Ch. 1 "Trade-Offs in Data Systems Architecture" / "Distributed Versus Single-Node Systems"; related: Ch. 2 "Defining Nonfunctional Requirements" / "Reliability and Fault Tolerance" |

Edition/co-authorship note: the 1st edition of *Designing Data-Intensive Applications* (Martin Kleppmann, O'Reilly Media, 2017, ISBN 978-1-4493-7332-0) exists, but the 2nd edition (Kleppmann and Riccomini) was selected because its first two chapters directly address architecture trade-offs and nonfunctional requirements. Verification provenance: publisher product/table-of-contents pages for the named editions; see `docs/ATTRIBUTION.md`.

## 2. Principles and derived criteria (v0.1.0)

All three criteria are `status: approved`, `version: 0.1.0`, attributed to the project (`authority.attribution: project`, `level: advisory`), with the source-grounded principle embedded in `principle.provenance`. Thresholds are project-chosen, not source-stated numbers, and carry `change_control: approval-required`.

| Criterion ID | Direction | Source ref (identifier only) | Derived project rule | Project threshold(s) |
|---|---|---|---|---|
| `criterion.architecture-fitness.quality.scenario-evidence` | scenario-driven-quality | Software Architecture in Practice (4th ed.), Ch. 3 / "Specifying Quality Attribute Requirements: Quality Attribute Scenarios" | Every scenario in `architecture/scenarios.json` names id, quality_attribute, source, stimulus, artifact, environment, response, and a quantified response_measure; every declared quality attribute has at least the minimum scenario count; or an approved exception applies. | `min_scenarios_per_quality_attribute = 1`; `require_quantified_response_measure = true` |
| `criterion.architecture-fitness.dependencies.boundary-direction` | dependency-boundaries | Software Architecture in Practice (4th ed.), Ch. 8 / "Tactics for Modifiability" | Every in-scope Python module assigned to a declared layer imports only its own layer or layers allowed by `allowed_dependencies`; forbidden cross-layer imports stay within the approved per-module limit, or an approved exception covers the edge. | `max_forbidden_cross_layer_imports_per_module = 0` |
| `criterion.architecture-fitness.tradeoffs.decision-evidence` | architecture-tradeoffs | Designing Data-Intensive Applications (2nd ed.), Ch. 1 / "Distributed Versus Single-Node Systems" | Every accepted decision in `architecture/decisions.json` records id, title, context, decision, rationale, consequences, at least the minimum alternatives, and at least the minimum quality attributes with explicit trade-offs, or an approved exception applies. | `min_alternatives_considered = 2`; `min_quality_attributes_traded_off = 2` |

Each criterion artifact defines compliance, violation, insufficient-evidence, non-applicability, representative ambiguous cases, observable evidence, applicability, exceptions, limitations, and approval-required thresholds. See `framework/criteria/<id>/0.1.0.json`.

### Project-convention architecture records

The evaluators read language-neutral JSON records from the pinned target tree. These formats are project conventions, not claims about a source's exact schema:

- `architecture/scenarios.json` — `{ "declared_quality_attributes": [...], "scenarios": [{ "id", "quality_attribute", "source", "stimulus", "artifact", "environment", "response", "response_measure" }] }`
- `architecture/boundaries.json` — `{ "layers": [{ "id", "paths": [...] }], "allowed_dependencies": { "<layer>": ["<layer>", ...] } }`
- `architecture/decisions.json` — `{ "decisions": [{ "id", "title", "status", "context", "decision", "alternatives": [...], "quality_attributes": [{ "attribute", "trade_off" }], "rationale", "consequences" }] }`

Approved exception records are supplied through `evaluator_config` (scenario-level, dependency-edge-level, or decision-level). They are never inferred from code.

## 3. Evaluators and fixtures

| Evaluator ID | Kind | Runtime implementation | Fixtures |
|---|---|---|---|
| `evaluator.architecture-fitness.quality.scenario-evidence.record` | deterministic | `framework/runtime/evaluators/architecture_fitness.py` | compliant / violating / ambiguous under `framework/evaluators/fixtures/` |
| `evaluator.architecture-fitness.dependencies.boundary-direction.ast` | deterministic | `framework/runtime/evaluators/architecture_fitness.py` | compliant / violating / ambiguous |
| `evaluator.architecture-fitness.tradeoffs.decision-evidence.record` | deterministic | `framework/runtime/evaluators/architecture_fitness.py` | compliant / violating / ambiguous |

All evaluators follow `software-fitness-evaluator-result/1.0`, pin criterion and evaluator content hashes, emit concrete evidence and explicit limitations, and are deterministic/repeatable. Missing records yield `not-applicable`; malformed, empty, stale, or dynamic-import cases yield `not-evaluated` (or `unavailable` for unsupported non-Python boundary targets), never a forced pass/fail.

## 4. Validation evidence

Public labeled cases live under `framework/validation/cases/` (30 cases: 10 per criterion; 3 compliant, 3 violating, 2 ambiguous, 2 out-of-scope). Held-out cases live only on branch `heldout/p1-architecture-fitness` (12 cases: 4 per criterion; 1 compliant, 1 violating, 1 ambiguous, 1 out-of-scope), never merged. The held-out manifest `heldout.p1.architecture-fitness@0.1.0` is pinned in `framework/validation/config.p1.architecture-fitness.json` at:

```
sha256:06b1d24516bf79bd42f54c253f348735aa1826032c23e313489b4ea7674d5f4a
```

Validation command (held-out checkout supplied via `--heldout-dir`):

```bash
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1.architecture-fitness.json \
  --heldout-dir /tmp/wf-heldout-30/framework/validation/heldout \
  --report-id report.p1.architecture-fitness \
  --report-out framework/validation/reports/report.p1.architecture-fitness/0.1.0.json \
  --ticket "#30" --format text
```

Observed result (`framework/validation/reports/report.p1.architecture-fitness/0.1.0.json`):

| Split | Cases | Agreement | FP | FN | Repeatability | Thresholds |
|---|---:|---:|---:|---:|---:|---|
| Public | 30 | 1.0 | 0 | 0 | 1.0 | passed |
| Held-out | 12 | 1.0 | 0 | 0 | 1.0 | passed |
| Overall | 42 | 1.0 | 0 | 0 | 1.0 | `all_required_passed: true` |

Unknown-outcome counts reflect expected `not-evaluated`/`unavailable` labels for ambiguous and out-of-scope cases, not mismatches. Missing or hash-mismatched held-out data reports the held-out split `unavailable` and fails overall acceptance, never a silent pass.

### Candidate demonstration and cross-attribute effect

The repository itself has no `architecture/` records at the pinned revision, so a controlled baseline/candidate fixture demonstration is implemented in `framework/tests/test_architecture_fitness.py::CandidateTradeoffDemonstrationTests`:

- **Baseline:** `src/domain/model.py` directly imports `src/infrastructure/repo.py`; boundary evaluator outcome `failed` (forbidden cross-layer edge, limit 0).
- **Candidate:** persistence dependency is inverted so `src/infrastructure/repo.py` imports the domain entity and the domain no longer imports infrastructure; boundary evaluator outcome `passed`.
- **Effect on another quality attribute (code quality):** the approved P0 small-functions evaluator reports `passed` on both baseline and candidate, so the boundary fix did not introduce a code-quality complexity regression. The fix changes dependency direction rather than adding runtime behavior; latency, availability, and operational effects were not measured here and remain outside this dimension's evidence.

## 5. Limitations and declared unsupported / non-applicable items

Declared unsupported (no automated verdict is manufactured):

- **Scenario elicitation quality:** stakeholder workshops, quality-attribute utility trees, and scenario prioritization are human activities; the evaluator checks declared scenario completeness only.
- **Runtime quality-attribute achievement:** fault injection, load tests, latency/availability measurement, and benchmark evidence are not produced here; empirical runtime evidence belongs to the performance dimension or dedicated test suites.
- **Architecture evaluation judgment:** ATAM-style sensitivity-point/trade-off-point analysis, pattern/tactic optimality, and whether a chosen trade-off is correct require expert human review.
- **Distributed data-system guarantees from DDIA:** consistency models, consensus/replication correctness, scalability benchmarking, and fault-tolerance runtime behavior are declared unsupported for automated verdict in this dimension; the supporting source is used only for the trade-off-evidence principle.
- **Boundary analysis depth:** only direct static Python imports are checked. Dynamic imports, reflection, runtime plugin loading, transitive dependency paths, and non-Python source languages are not resolved (`not-evaluated` or `unavailable`).
- **Unassigned modules and undeclared boundaries:** modules not matching a declared layer are outside the boundary model; projects with no `architecture/` record are `not-applicable`, which is a coverage gap rather than proof of architectural quality.

Non-applicable by design:

- Projects with no `architecture/scenarios.json`, `architecture/boundaries.json`, or `architecture/decisions.json` record for the respective criterion.
- Decision records containing only proposed/draft or superseded/rejected/deprecated decisions.
- Documentation-only or configuration-only targets without the relevant architecture record.

Residual limitations:

- Public and held-out cases are finite hand-authored records; agreement measures evaluator-to-label behavior, not universal architectural adequacy.
- The labeler was not blind to evaluator implementations (documented in case-set labeling and validation config).
- Held-out protection is branch separation plus manifest hash pinning, not access control; repository collaborators can read all branches.
- Thresholds are project-chosen and require maintainer approval (`change_control: approval-required`).
