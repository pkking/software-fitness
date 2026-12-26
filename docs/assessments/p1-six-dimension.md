# P1 integrated six-dimension assessment (ticket #35)

**Requirement:** #8 (Epic #1 P1; AT8, AT9) — extends fitness assessment to the six
dimensions and comparable alternatives.
**Ticket:** [#35](https://github.com/pkking/software-fitness/issues/35) (AFK wayfinder task).
**Branch:** `p1/six-dimension` (no PR opened; supervisor merges/closes).
**Base:** `main` `0569cd7587dbbcd6f799be56f2ce8e1559ff8c2690ae272709fdde1b280fdc7a`.
**Assessed revisions:**
- P0 baseline pinned revision: `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`
- Current main revision: `0569cd7587dbbcd6f799be56f2ce8e1559ff8c2690ae272709fdde1b280fdc7a`

**Structured artifacts:**

| Artifact | Path | Purpose |
|---|---|---|
| Six-dimension assessment | `framework/assessments/assessment.p1.six-dimension/0.1.0.json` | Goals/scope/constraints, dimension results, empirical scenarios, revision comparison, alternative comparisons, trade-offs, gates |
| Evaluation run (current) | `framework/runs/run.p1.six-dimension.main/0.1.0.json` | All 24 active approved evaluators on current main under recorded conditions |
| Evaluation run (baseline) | `framework/runs/run.p1.six-dimension.p0-baseline/0.1.0.json` | Same 24 evaluators on P0 baseline revision under the same projected scope |
| Assessment schema | `framework/schemas/six-dimension-assessment.schema.json` | Draft 2020-12 subset contract for the integrated report |
| Approval record | `framework/approvals/approval.p1.six-dimension/0.1.0.json` | Non-author maintainer `pkking` pinning new artifacts and changed tooling paths |

No approved criteria, evaluators, thresholds, held-out cases, baseline,
verification, portability, or validation reports were modified. Minimal tooling
changes: `framework/tools/content_hash.py` registers the `assessments/` artifact
directory/kind, `framework/tools/validate.py` maps the new kind to its schema,
and `framework/schemas/evaluation-run.schema.json` additively accepts the
evidence kinds emitted by approved P1 evaluators.

## 1. Goals, scope, evidence, and constraints by dimension

All six dimensions use the approved criteria/evaluators from tickets #28–#33
(24 active approved evaluator manifests, 24 approved criteria). Goals, scope,
evidence sources, and constraints are recorded per dimension in the structured
assessment artifact; summary:

| Dimension | Project-relevant goal | Scope / evidence | Applicable constraints and declared limits |
|---|---|---|---|
| Performance efficiency | Measure user-visible CLI latency/throughput/unit-resource cost and attribute it to a named bottleneck. | `performance/measurements.json`; `fitness.py run --all` workload; P1 validation report. | Comparable conditions, ≥3 repeats/side, spread ≤0.25, overhead accounted, correctness checks passed; proxy metrics diagnostic only; hardware counters/memory/I/O/energy and queueing unsupported. |
| Code quality | Assess complexity, cohesion, duplication, naming, intent, explicit error handling, class size, boy-scout improvement. | Hand-written Python under `framework/**` (tests/fixtures/docs scripts excluded); P0 + P1 validation reports. | Context-required comments/boy-scout never auto-verdict; thresholds approval-required; deterministic rubrics approximate semantic judgment. |
| Architecture fitness | Check declared scenarios, dependency/boundary fitness, and decision trade-off evidence. | `architecture/scenarios.json`, `boundaries.json`, `decisions.json` when present; P1 validation report. | Missing records are `not-applicable`; malformed/ambiguous records `not-evaluated`; runtime quality-attribute achievement, ATAM judgment, DDIA distributed guarantees, dynamic imports unsupported. |
| Evolvability | Bound change propagation and check behavior-preservation/domain-boundary evidence. | Static Python import graph; change-scenario/domain-boundary records via `evaluator_config`; P1 validation report. | Behavior-preservation never inferred from diff size; missing context is `not-evaluated`; domain boundary only applies when declared; runtime wiring/reflection not captured. |
| Usability | Check concise CLI output, self-explaining CLI metadata, and representative user-task evidence. | CLI modules under `framework/**`; `usability/task-scenario.json`; P1 validation report. | Task-validation context-required and never auto-verdict; agent-scripted scenario has no human participants; GUI-only principles non-applicable; semantic help-text quality unsupported. |
| Quality assurance | Check risk-based testing, regression prevention via detected seeded defects, and feedback speed/reliability/effectiveness. | `qa/risk-map.json`, `qa/regression-evidence.json`, `qa/feedback-evidence.json`; linked asserting tests; P1 validation report. | Coverage-only/test-count-only claims rejected; critical/high risks need asserting tests; pass→fail mutation evidence required; feedback ≤60 s, ≥2 repeats, 0 mismatches. |

## 2. Assessment conditions and scope projection

- **Extraction:** each pinned commit is extracted with `git archive` into a
  temporary tree; the working tree is never read.
- **Projected scope:** copy `framework/**` (excluding `framework/tests/**` and
  `framework/evaluators/fixtures/**`), plus root-level dimension records
  (`performance/`, `usability/`, `qa/`, `architecture/`) present at that
  revision. `docs/**` Python helper scripts are excluded so the code-quality
  and evolvability source scope is comparable across revisions.
- **Evaluator set:** all 24 active approved evaluator manifests (highest
  approved version per id, including small-functions v0.3.0 and naming v0.1.1).
- **Repeatability:** 3 repeat runs per revision; finding-signature mismatches
  min 0 / max 0 / spread 0 (`stable: true`).
- **Environment:** Python 3.15.3, Linux x86_64 (`7.3.9-1-cachyos`), stdlib-only
  runtime, network disabled, 300 s wall-clock cap per repeat, no monetary/token
  cost.
- **No aggregate score:** `aggregate_score` is `null`; per-dimension and
  per-criterion five-value outcomes are reported instead.

## 3. Integrated six-dimension assessment (current main `0569cd7`)

| Dimension | Passed | Failed | N/A | Not evaluated | Unavailable | Notes |
|---|---:|---:|---:|---:|---:|---|
| Performance efficiency | 3 | 0 | 0 | 0 | 0 | All three criteria pass on `performance/measurements.json` |
| Code quality | 1 | 6 | 0 | 2 | 0 | Only `intent.explain-in-code` passes; comments/boy-scout not-evaluated |
| Architecture fitness | 0 | 0 | 3 | 0 | 0 | No `architecture/` records; explicit non-applicability |
| Evolvability | 0 | 1 | 1 | 1 | 0 | Coupling failed (5/37 modules over limit); behavior-preserving not-evaluated; domain-boundary N/A |
| Usability | 0 | 2 | 0 | 1 | 0 | 3 concise-output and 24 discoverability/feedback violations; task-validation not-evaluated |
| Quality assurance | 3 | 0 | 0 | 0 | 0 | Risk links, seeded-defect detection, and 3 repeat suite runs pass |

Dimension-level evidence and uncertainty:

- **Performance efficiency (3 passed, medium uncertainty).** Empirical record
  compares baseline `2d609c4` vs unmerged candidate `52a0778` on a fixed target
  tree: median CLI wall latency 1379.8 → 694.7 ms (1.99× faster, 49.7% lower),
  throughput 4.35 → 8.64 evaluations/s, child CPU 0.2293 → 0.1154 s/eval,
  relative spread 0.0139 / 0.0348 (limit 0.25), proxy cProfile
  `normalized_stmt_shape` cumtime 3.305 → 0.762 s, and identical evaluator
  stdout SHA-256. Limits: single machine/workload, correlational bottleneck
  attribution, candidate branch unmerged.
- **Code quality (1 passed, 6 failed, 2 not-evaluated; medium uncertainty).**
  Current main: 78/433 functions exceed small-function limits; 15/35 classes
  exceed class limits; 137 duplicate block groups; 7 explicit error-handling
  violations; 27 do-one-thing violation candidates (125 human-review); 5
  opaque/placeholder identifiers (55 human-review); `intent.explain-in-code`
  passes. Comments and boy-scout remain context-required and never receive
  pass/fail.
- **Architecture fitness (3 not-applicable; high uncertainty for any
  architectural claim).** No scenario/boundary/decision records exist at either
  revision; the evaluators correctly return `not-applicable` rather than a
  fabricated pass. Validation evidence is on fixtures and a controlled
  boundary-inversion demonstration, not repository architecture records.
- **Evolvability (1 failed, 1 not-evaluated, 1 N/A; medium uncertainty).**
  `change-propagation.coupling` reports 5 of 37 modules over the direct-dependent
  limit 4 (`contract` 19, `base` 17, `common` 18, and two others);
  `behavior-preserving-change` has no change-scenario records;
  `domain-boundary.isolation` has no declared boundary.
- **Usability (2 failed, 1 not-evaluated; high uncertainty).** Static checks
  report 3 concise-output violations and 24 discoverability/feedback violations
  across CLI modules. The empirical agent-scripted scenario (`usability/task-scenario.json`)
  shows the portable JSON contract improving task success 0.0 → 1.0 (3/4 → 4/4),
  steps 9 → 4, errors 1 → 0, command chars 2908 → 959, median total time
  1.205 → 1.061 s. A rerun on this host reproduced success 0.0 → 1.0, steps
  9 → 4, errors 1 → 0, chars 2980 → 1013, median total time 1.206 → 1.108 s
  (path-length/host sensitivity noted). No human participants were involved;
  task-validation remains `not-evaluated`.
- **Quality assurance (3 passed; medium uncertainty).** `qa/risk-map.json` links
  every critical/high risk to asserting tests; `qa/regression-evidence.json`
  records two seeded defects detected via baseline passed → mutated failed;
  `qa/feedback-evidence.json` records 3 complete suite runs (6.16–6.19 s, limit
  60 s) with 0 reliability mismatches and 0 skipped tests.

## 4. Revision comparison (`f301c52` → `0569cd7`)

Same 24 approved evaluators, same projected scope rule, same environment, 3
repeat runs per revision with stable signatures. Absolute counts are confounded
by source growth (20 files / 5,063 lines → 37 files / 14,559 lines); no global
superiority claim is made.

| Dimension | Baseline `f301c52` | Current `0569cd7` | Observed change / evidence |
|---|---|---|---|
| Performance efficiency | 3 N/A | 3 passed | Newly applicable measurement record; all 3 criteria pass |
| Code quality | 1 passed, 6 failed, 2 not-evaluated | 1 passed, 6 failed, 2 not-evaluated | Small-functions 27/163 → 78/433 (rate 16.6% → 18.0%); classes 4/12 → 15/35; duplication groups 30 → 137; do-one-thing 12 → 27; naming 1 → 5; error-handling 6 → 7 across 20 → 37 files (rate 0.30 → 0.19); intent passes both |
| Architecture fitness | 3 N/A | 3 N/A | Unchanged non-applicability (no architecture records) |
| Evolvability | 1 failed, 1 not-evaluated, 1 N/A | 1 failed, 1 not-evaluated, 1 N/A | Coupling modules over limit 3/20 → 5/37 (rate 15.0% → 13.5%); behavior-preserving not-evaluated both; domain-boundary N/A both |
| Usability | 2 failed, 1 not-evaluated | 2 failed, 1 not-evaluated | Cognitive-load violations 6 → 3; discoverability/feedback 6 → 24 as more CLI modules were added; task-validation not-evaluated both; empirical scenario record newly available at current main |
| Quality assurance | 3 not-evaluated | 3 passed | Newly applicable `qa/` evidence records; all 3 criteria pass |

Uncertainty: the projected scope holds the scope rule constant, but code growth
means absolute violation counts are not normalized per line; rates are reported
alongside counts. `docs/**` helper scripts are excluded in both revisions.
No dimension moved from failed to passed in code quality, evolvability, or
usability; the clear gains are newly available/validated evidence for
performance and quality assurance plus an empirical usability scenario record.

## 5. Comparison with relevant alternatives

### 5.1 Alternative workflow: direct `fitness.py` CLI vs portable JSON contract

Same repository, pinned revision `f301c52`, same four tasks (discover, evaluate,
retrieve, structured error), same environment, 1 warm-up + 5 measured repeats
per workflow (`usability/task-scenario.json`):

| Metric | Direct CLI | Portable contract | Direction |
|---|---:|---:|---|
| Task success rate | 0.0 (3/4 tasks) | 1.0 (4/4 tasks) | higher better |
| Total steps | 9 | 4 | lower better |
| Errors | 1 | 0 | lower better |
| Command characters (effort proxy) | 2908 | 959 | lower better |
| Total time median (s) | 1.205 | 1.061 | lower better |
| Retrieve time median (s) | 0.015 | 0.042 | lower better (portable slower) |
| Evaluate time median (s) | 1.106 | 0.910 | lower better |

Comparability limits: agent-scripted with no human participants; command
characters depend on absolute path length (rerun: 2980 vs 1013); single
machine/Python version; the direct CLI is an alternative interface over the
same framework, not a competing product. No competitive-superiority claim is
made; metric-level differences and trade-offs are reported.

### 5.2 Alternative project: `pkking/workflows` on the same small-functions criterion

Public MIT repository `pkking/workflows` at `24a9c0a04e9d056197737f372c2f104f0ec9b4c1`
was assessed in #34 with the same approved criterion
`criterion.code-quality.complexity.small-functions@0.1.0`, evaluator v0.3.0, and
thresholds under an explicit scope projection (30 files, 335 functions, one
approved legacy exception).

| Metric | software-fitness current main | pkking/workflows |
|---|---:|---:|
| Functions checked | 433 | 335 |
| Violating functions | 78 | 101 |
| Violating rate | 18.0% | 30.1% |
| Exception-covered functions | 0 | 1 |

Both fail the criterion. Comparability limits: different repositories/domains,
different scope projections, workflows supplies an approved exception record
while software-fitness supplies none, and only one criterion is compared.
Therefore no competitive-superiority claim is made from these numbers or from
any aggregate score.

## 6. Measured cross-dimensional trade-off (mandatory gates protected)

### 6.1 Portable contract: usability gain vs code-size/performance cost

Both sides measured from recorded evidence (`usability/task-scenario.json`,
`framework/portability/portability-report.p0/0.1.0.json`, current run):

| Metric | Before (direct CLI) | After (portable contract) | Change |
|---|---:|---:|---|
| Task success rate | 0.0 | 1.0 | +1.0 (4/4 tasks) |
| Steps | 9 | 4 | −5 steps |
| Errors | 1 | 0 | structured-error task fixed |
| Command characters | 2908 | 959 | −1949 (~67% lower) |
| Retrieve time median (s) | 0.015 | 0.042 | +0.027 s (~2.8× slower) |
| Portable contract source lines | 0 | 1220 | +1034 `runtime/portability.py` + 186 `tools/portable.py` |
| Small-function violations in new modules | 0 | 11 of 32 functions | static complexity cost |

Mandatory gates protected (all passed): P0 baseline/verification/portability
artifacts unchanged; portability comparability (`comparable=true`, identical
findings signature and 569 evidence items); unit tests, `validate.py`, and
content hash chain; held-out validation reruns; yardstick protection guard.
Conclusion: usability task success/effort improved at a measured code-size and
local complexity/retrieval-latency cost; the trade-off is reported as evidence,
not collapsed into an aggregate score.

### 6.2 Adopted `validate.py::main` split: complexity vs code size

From `framework/verifications/verification.p0.candidate-validate-split/0.1.0.json`:

| Metric | Baseline | Candidate | Change |
|---|---:|---:|---|
| `validate.py::main` statements | 122 | 12 | −110 |
| `validate.py::main` lines | 191 | 13 | −178 |
| `validate.py::main` nesting depth | 5 | 1 | −4 |
| Small-functions violating functions | 27 | 26 | −1 |
| Do-one-thing violation candidates | 12 | 11 | −1 |
| Added / removed lines | 0 / 0 | 390 / 176 | net +214 lines |
| Total functions in scope | 163 | 204 | +41 helpers |

Mandatory gates protected (all passed): validator exit codes/error output match
on 7 differential cases; test suite passed (47 tests at candidate time);
content hash chain consistent; evaluator parity identical; yardstick artifacts
unchanged; mandatory gates passed. Trade-off: lower per-function complexity and
fewer violation candidates at the cost of more lines/functions (maintainability
proxies); this candidate was later merged and is not a new change under #35.

## 7. Validation evidence (held-out checkouts rerun)

All dimension validation configs were re-run with their held-out branch
checkouts (never merged) on this branch:

| Config | Held-out checkout | Public / held-out cases | Agreement | FP/FN | `all_required_passed` |
|---|---|---|---:|---:|---|
| `config.p0.json` | `heldout/p0-v1` | 52 / 24 | 1.0 | 0/0 | true |
| `config.p0.revision.json` | `heldout/p0-v1` | 53 / 24 | 1.0 | 0/0 | true |
| `config.p1-code-quality.json` | `heldout/p1-code-quality` | 28 / 12 | 1.0 | 0/0 | true |
| `config.p1.architecture-fitness.json` | `heldout/p1-architecture-fitness` | 30 / 12 | 1.0 | 0/0 | true |
| `config.p1.evolvability.json` | `heldout/p1-evolvability` | 24 / 12 | 1.0 | 0/0 | true |
| `config.p1.performance.json` | `heldout/p1-performance` | 76 / 36 | 1.0 | 0/0 | true |
| `config.p1.quality-assurance.json` | `heldout/p1-quality-assurance` | 18 / 12 | 1.0 | 0/0 | true |
| `config.p1.usability.json` | `heldout/p1-usability` | 24 / 12 | 1.0 | 0/0 | true |
| `config.p1-reuse.v0.1.json` | `heldout/p1-reuse` | 52 / 24 | 0.981 / 0.958 | 1/0 | false (intentional pre-fix FP) |
| `config.p1-reuse.v0.2.json` | `heldout/p1-reuse` | 52 / 24 | 1.0 | 0/0 | true |

Missing or hash-mismatched held-out data is reported `unavailable` and never
passes; repeatability is 1.0 throughout.

## 8. Verification results

Run on branch `p1/six-dimension` (worktree `/tmp/wf-ticket-35`):

- `python3 framework/tools/validate.py` — PASS (all framework JSON artifacts
  valid; hash chain consistent).
- `python3 framework/tools/content_hash.py check` — chain consistent.
- `python3 -m unittest discover -s framework/tests` — PASS (194 tests OK,
  including 15 new tests in `framework/tests/test_six_dimension.py`).
- `python3 framework/tools/fitness.py verify` — all 27 evaluator manifests
  verified against approved criteria; `fitness.py demo --format text` — 71/71
  fixture entries matched expected outcomes.
- `python3 framework/tools/check_protection.py --base main --head HEAD` —
  `YARDSTICK PROTECTION: OK` with `approval.p1.six-dimension@0.1.0` pinning the
  two new evaluation runs and mentioning the changed protected tooling files
  (`framework/tools/content_hash.py`, `framework/tools/validate.py`).
- Validation harness reruns with held-out checkouts: table in section 7.

## 9. Limitations

- Architecture-fitness is `not-applicable` on this repository (no architecture
  records); evolvability behavior-preservation and usability task-validation
  are `not-evaluated` without context records. These are explicit coverage
  gaps, not passes.
- Reference evaluators are Python-only; semantic criteria use deterministic
  rubrics and finite hand-authored validation cases; labeler was not blind and
  held-out branch separation is not access control.
- Empirical usability evidence is an agent-scripted proxy with no human
  participants; empirical performance evidence is one workload on one machine
  with an unmerged candidate branch.
- The cross-project alternative (`pkking/workflows`) differs in domain, scope
  projection, and exception configuration; the workflow alternative is the same
  framework under a scripted scenario. Neither supports competitive-superiority
  claims.
- Revision comparison excludes `docs/**` Python helper scripts by scope
  projection and is confounded by substantial source growth; absolute counts
  are not per-line normalized.
- No aggregate score is produced; mandatory correctness, security, safety, and
  reliability gates are reported separately and remain protected.

## 10. Draft resolution

AFK task complete; ticket left OPEN for supervisor merge/close. Branch
`p1/six-dimension` adds the integrated six-dimension assessment artifact and
schema, two evaluation-run artifacts for the assessed revisions, a non-author
maintainer approval record, this report, and stdlib unittest coverage. All
framework validation, hash-chain, test, protection-guard, and held-out
validation checks pass. Dimension-level evidence is reported without an
aggregate score; non-applicability/unavailable evidence is explicit; revision
and alternative comparisons show comparability limits; and measurable
cross-dimensional trade-offs are documented with mandatory gates protected.
