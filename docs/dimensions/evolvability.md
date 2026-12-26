# Evolvability dimension (P1, ticket #31)

**Requirement:** [#13 Evolvability](https://github.com/pkking/software-fitness/issues/13) (Epic [#1](https://github.com/pkking/software-fitness/issues/1) P1)
**Ticket:** [#31 Derive and validate evolvability principles and evaluators](https://github.com/pkking/software-fitness/issues/31)
**Branch:** `p1/evolvability` (held-out split: `heldout/p1-evolvability`, never merged)
**Framework reuse:** P0 artifact contracts, evaluator runtime/result contract, validation harness, governance/approval model, and portability contract are reused; no separate framework was introduced.

## 1. Verified knowledge sources and licensing boundary

Bibliographic facts were verified against publisher catalogue/table-of-contents material on 2026-12-26. Only public bibliographic facts, chapter/section titles as identifiers, and original paraphrases are stored here. No source body text, code listing, figure, table, or excerpt is reproduced, and no artifact carries a `quote` field (same boundary as #17).

| Role | Work | Edition / publisher / year | ISBN-13 | Verified sections used |
|---|---|---|---|---|
| Primary | *Refactoring: Improving the Design of Existing Code*, Martin Fowler with Kent Beck (contributions) | 2nd edition, Addison-Wesley (Pearson), 2018 (copyright 2019), 448 pp. | 978-0-13-475759-9 (print) | Ch. 2 "Principles in Refactoring" / "Defining Refactoring", p. 45; "The Two Hats", p. 46; Ch. 4 "Building Tests" / "The Value of Self-Testing Code", p. 85; Ch. 3 "Bad Smells in Code" / "Shotgun Surgery", p. 76; "Divergent Change", p. 76; Ch. 2 "Why Should We Refactor?", p. 47 |
| Supporting | *Domain-Driven Design: Tackling Complexity in the Heart of Software*, Eric Evans | 1st edition, Addison-Wesley (Pearson), 2003 (copyright 2004), 560 pp. | 978-0-321-12521-7 | Ch. 4 "Isolating the Domain" / "LAYERED ARCHITECTURE", p. 68; Ch. 14 "Maintaining Model Integrity" / "BOUNDED CONTEXT", p. 335; "ANTICORRUPTION LAYER", p. 364; Ch. 2 "Communication and the Use of Language" / "UBIQUITOUS LANGUAGE", p. 24 |

Verification provenance: publisher product/TOC pages for the named editions (InformIT store entries for ISBN 978-0-13-475771-1 / 978-0-13-475759-9 and 978-0-321-12521-7, plus the publisher sample-pages TOC for Evans). Page numbers are recorded only where verified; edition is part of citation identity. The P1 sources were named as proposed knowledge sources in #13; #31 performs the verification and derivation. See `docs/ATTRIBUTION.md`.

## 2. Principles and derived criteria (v0.1.0)

All three criteria are `status: approved`, `version: 0.1.0`, attributed to the project (`authority.attribution: project`, `level: advisory`), with the source-grounded principle embedded in `principle.provenance`. Thresholds are project-chosen, not source-stated numbers, and carry `change_control: approval-required`.

| Criterion ID | Direction | Source ref (identifier only) | Derived project rule | Project threshold(s) |
|---|---|---|---|---|
| `criterion.evolvability.behavior-preserving-change` | behavior-preserving-change | Refactoring (2nd ed.), Ch. 2 / "Defining Refactoring", p. 45 (related: "The Two Hats", p. 46; Ch. 4 / "The Value of Self-Testing Code", p. 85) | Every declared in-scope change scenario has a recorded changed scope and at least one passing behavior-preservation check covering it, or an approved exception for an intentional behavior change. | `min_behavior_checks_per_change = 1`; `max_unverified_changed_symbols = 0` |
| `criterion.evolvability.change-propagation.coupling` | modification-cost | Refactoring (2nd ed.), Ch. 3 / "Shotgun Surgery", p. 76 (related: "Divergent Change", p. 76; Ch. 2 / "Why Should We Refactor?", p. 47) | Each in-scope Python module's direct dependents count stays at or below the project limit, or the module carries an approved exception record. | `max_direct_dependents_per_module = 4` |
| `criterion.evolvability.domain-boundary.isolation` | domain-boundary | Domain-Driven Design (1st ed.), Ch. 4 / "LAYERED ARCHITECTURE", p. 68 (related: Ch. 14 / "BOUNDED CONTEXT", p. 335; "ANTICORRUPTION LAYER", p. 364; Ch. 2 / "UBIQUITOUS LANGUAGE", p. 24) | For each declared domain boundary with in-scope domain modules, domain modules have no direct infrastructure or outside-boundary imports beyond the limit, except declared allowed adapters or approved exceptions. | `max_direct_infrastructure_imports_per_domain_module = 0` |

Each criterion artifact defines compliance, violation, insufficient-evidence, non-applicability, representative ambiguous cases, observable evidence, applicability, exceptions, limitations, and approval-required thresholds. See `framework/criteria/<id>/0.1.0.json`.

### Small diffs are not treated as better

None of the criteria scores diff size. The behavior-preservation criterion requires recorded behavior evidence for the declared changed scope; the change-propagation criterion evaluates static dependency structure; the domain-boundary criterion evaluates declared boundary isolation. A small diff with no behavior evidence is `not-evaluated`, not `passed`.

## 3. Evaluators and fixtures

| Evaluator ID | Kind | Runtime implementation | Fixtures |
|---|---|---|---|
| `evaluator.evolvability.behavior-preserving-change.records` | deterministic | `framework/runtime/evaluators/evolvability.py` | compliant / violating / ambiguous under `framework/evaluators/fixtures/` |
| `evaluator.evolvability.change-propagation.coupling` | deterministic | `framework/runtime/evaluators/evolvability.py` | compliant / violating / ambiguous |
| `evaluator.evolvability.domain-boundary.isolation` | deterministic | `framework/runtime/evaluators/evolvability.py` | compliant / violating / ambiguous |

All evaluators follow `software-fitness-evaluator-result/1.0`, pin criterion and evaluator content hashes, emit concrete evidence and explicit limitations, and are deterministic/repeatable. Fixture demos may carry a `config.json` supplying structured context records; the runtime passes it as `evaluator_config`.

- **Behavior-preserving change evaluator** validates declared `change_scenarios` and `checks` records supplied via `evaluator_config`. It never executes tests and never infers behavior preservation from the tree or diff size. Missing scenario/check evidence, skipped/unknown checks, or incomplete records yield `not-evaluated`; failing/error checks, fewer checks than required, or uncovered changed items yield `failed`; an approved intentional-behavior-change exception yields `passed`.
- **Change-propagation evaluator** builds the static Python import graph over in-scope modules, counts direct dependents per module, compares with `max_direct_dependents_per_module`, and honors approved module exceptions. Dynamic imports or partial parse failures prevent a compliance verdict (unless a definite violation is already established).
- **Domain-boundary evaluator** applies only to declared `domain_boundaries` (path patterns plus optional `allowed_dependencies` adapters). It flags direct imports of documented infrastructure modules or resolved modules outside the boundary. No declared boundary (and no domain-complexity record) yields `not-applicable`; unresolved boundaries, parse errors, or dynamic imports in domain modules yield `not-evaluated`.

## 4. Independent validation evidence

Public labeled cases: `framework/validation/cases/criterion.evolvability.*/0.1.0.json` — 24 cases (8 per criterion: 2 compliant, 2 violating, 2 ambiguous, 2 out-of-scope). Held-out split: branch `heldout/p1-evolvability` (never merged), 12 cases (4 per criterion: 1 each category), manifest `heldout.p1.evolvability@0.1.0` pinned by `sha256:1c129dac7068a8d0c1f26573b43220b57c998ebd3fb72da509ea7d47d7f427ff` in `framework/validation/config.p1.evolvability.json`. Missing or mismatched held-out data reports `unavailable`, never a pass.

Validation report: `framework/validation/reports/report.p1.evolvability/0.1.0.json` (generated with `framework/tools/validate_evaluators.py`).

| Split | Cases | Agreement | FP | FN | Ambiguous forced | Out-of-scope forced | Repeatability |
|---|---:|---:|---:|---:|---:|---:|---:|
| Public | 24 | 1.0 | 0 | 0 | 0 | 0 | 1.0 |
| Held-out | 12 | 1.0 | 0 | 0 | 0 | 0 | 1.0 |
| Overall | 36 | 1.0 | 0 | 0 | 0 | 0 | 1.0 |

All configured acceptance thresholds passed (`all_required_passed: true`); thresholds remain project-chosen and `change_control: approval-required`. Held-out `unknown` counts include intentionally not-evaluated ambiguous cases and unsupported non-Python out-of-scope cases, matching their labels.

Reproduce:

```bash
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1.evolvability.json \
  --heldout-dir <heldout-p1-evolvability-checkout>/framework/validation/heldout \
  --format text
```

Governance: `framework/approvals/approval.p1.evolvability/0.1.0.json` (approver `pkking`, maintainer, non-author) pins the criteria, evaluator manifests, public case sets, validation config, and validation report hashes; review ref `pkking/software-fitness#31`.

## 5. Dimension-level reporting (requirement #13)

- Findings retain explicit `passed` / `failed` / `not-applicable` / `not-evaluated` / `unavailable` outcomes with evidence, uncertainty notes, and limitations; no aggregate fitness score is synthesized.
- Representative change scenarios supply affected scope (`changed_files` / `changed_symbols`), modification-effort and dependency evidence (module dependents, boundary imports), compatibility/correctness evidence (declared behavior checks), and domain-boundary evidence where a boundary is declared.
- A candidate change is an improvement only when the same criteria/evaluators show better or safer future-change evidence with stable intended behavior and no cross-dimensional regression; P0 mandatory gates (context-sensitive criterion remains not-evaluated, no aggregate score, held-out protection, threshold change control) remain in force and unchanged.
- Uncertainty is reported explicitly: `not-evaluated` means evidence is missing or cannot be determined from code alone, not that the project is compliant.

## 6. Limitations and declared unsupported / non-applicable items

**Declared unsupported (not reliably operationalizable from code alone):**

- **Ubiquitous language consistency** (Domain-Driven Design, Ch. 2 / "UBIQUITOUS LANGUAGE", p. 24): whether terminology is shared and consistent across domain experts and code requires human/domain-expert evidence. No evaluator claims a pass/fail verdict for it; this limitation is recorded in the domain-boundary criterion and manifest.
- **Whether domain modeling or additional abstraction is justified**: the domain-boundary evaluator does not recommend adding a boundary where none is declared. With no declared boundary and no domain-complexity record it returns `not-applicable`; with a domain-complexity record but no boundary declaration it returns `not-evaluated`.

**Non-applicable conditions:**

- Behavior-preserving criterion: targets with no in-scope Python source, or declared scenarios that touch only documentation/configuration/generated/vendored files.
- Change-propagation criterion: targets with no in-scope Python source.
- Domain-boundary criterion: no declared domain boundary and no domain-complexity record, or no in-scope Python source.

**Known limitations:**

- The reference evaluators support Python source files only; non-Python targets return `unavailable` with `unsupported: true`.
- The behavior-preserving evaluator validates declared records and does not execute tests; trust depends on accurate project evidence. It cannot prove semantic behavioral equivalence.
- The change-propagation evaluator uses a static import graph; runtime wiring, reflection, and configuration-driven dependencies are not captured. Coupling is not inherently bad; the threshold is a review trigger.
- The domain-boundary evaluator checks direct static imports of documented infrastructure module names or resolved outside-boundary modules; runtime/reflection wiring and deep transitive dependencies are not captured.
- Thresholds (1 check / 0 unverified items; 4 direct dependents; 0 direct infrastructure imports) are project-chosen initial values requiring maintainer approval to change; neither source is cited as authority for any number.
- Held-out protection relies on branch separation plus manifest hash pinning; GitHub collaborators can read all branches, so this is not access control.
- Validation labels were authored by an AFK agent with repository access including evaluator implementations; strict blind labeling was not possible. Criterion clauses and rationales are recorded per case for independent review.
- Public and held-out cases are finite hand-authored Python examples; they cannot cover every code pattern, language, or domain convention.

## 7. Files added or changed

- `framework/criteria/criterion.evolvability.*/0.1.0.json` (3 criteria)
- `framework/evaluators/evaluator.evolvability.*/0.1.0.json` (3 manifests)
- `framework/evaluators/fixtures/evaluator.evolvability.*/` (compliant/violating/ambiguous fixtures and configs)
- `framework/runtime/evaluators/evolvability.py`, registry entry in `framework/runtime/evaluators/__init__.py`
- `framework/runtime/runner.py` (optional fixture `config.json` support for demo runs)
- `framework/validation/cases/criterion.evolvability.*/0.1.0.json` (24 public cases)
- `framework/validation/config.p1.evolvability.json`
- `framework/validation/reports/report.p1.evolvability/0.1.0.json`
- `framework/approvals/approval.p1.evolvability/0.1.0.json`
- `framework/schemas/criterion.schema.json` (P1 directions), `framework/schemas/validation-config.schema.json` (dimension-scoped minItems)
- `framework/tools/validate.py` (authorized citation patterns), `framework/tools/validate_evaluators.py` (config-pinned manifest selection)
- `framework/tests/test_evolvability.py` plus minimal dimension-aware updates to P0 tests
- `docs/dimensions/evolvability.md`, `docs/ATTRIBUTION.md`
- Held-out split on `heldout/p1-evolvability` (not merged)
