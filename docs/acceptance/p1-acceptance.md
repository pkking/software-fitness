# P1 acceptance audit — Epic #1 AT8–AT11 / requirements #8, #9, #10–#15

**Ticket:** [#36 Confirm Epic #1 P1 acceptance against AT8–AT11](https://github.com/pkking/software-fitness/issues/36) (`wayfinder:grilling`, HITL)
**Branch:** `acceptance/p1` (docs-only; no protected artifact changed)
**Audited main HEAD:** `b9df11b` (merge of `p1/six-dimension`; includes merged P1 branches `p1/performance` `2ebbb70`, `p1/code-quality` `f928a99`, `p1/architecture-fitness` `1208617`, `p1/evolvability` `75d1f4f`, `p1/usability` `4942ce2`, `p1/quality-assurance` `dcecf30`, `p1/reuse` `a635cbe`, `p1/six-dimension` `cf11357`)
**Assessed revisions in six-dimension assessment:** P0 baseline `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`; current main at #35 `0569cd7587dbbcd6f799be56f2ce8e1559ff8c2690ae272709fdde1b280fdc7a`
**Status:** evidence pack prepared; maintainer confirmation requested. Ticket #36 stays OPEN until confirmed.

This document maps every Epic #1 P1 acceptance criterion (AT8–AT11) and
requirement issue (#8, #9, #10–#15) to concrete, reviewable repository
evidence, records the verification commands re-run for this audit, states
explicit limitations and residual gaps, gives a verdict per AT and per
requirement issue, and drafts update/resolution text for #8–#15 and #36.

Status legend:

- **met** — evidence satisfies the criterion as written.
- **met (qualified)** — satisfies the criterion with a recorded residual
  limitation that does not block the P1 demonstration but must remain visible.
- **partial** — substantial evidence exists but a stated acceptance sub-clause
  is not fully satisfied.
- **gap** — no adequate evidence.

## 1. Verification actually re-run for this audit

Run in worktree `/tmp/wf-ticket-36` on branch `acceptance/p1` (base `main`
`b9df11b`), with fresh held-out checkouts from the remote branches under
`/tmp/wf36-heldout-*` (never merged into `main`).

| Check | Command | Observed result |
|---|---|---|
| Structural/schema validation + hash chain | `python3 framework/tools/validate.py` | rc 0 — "All framework JSON artifacts valid; hash chain consistent." |
| Canonical content hashes + chain | `python3 framework/tools/content_hash.py check` | rc 0 — `chain: consistent` |
| Unit/integration tests | `python3 -m unittest discover -s framework/tests` | rc 0 — `Ran 194 tests ... OK` |
| Evaluator manifests verify | `python3 framework/tools/fitness.py verify` | rc 0 — all 27 evaluator manifests verified against approved criteria |
| Evaluator demo fixtures | `python3 framework/tools/fitness.py demo --format text` | rc 0 — 71/71 fixture entries matched, 0 failed |
| Protection guard vs main | `python3 framework/tools/check_protection.py --base main --head HEAD` | rc 0 — `YARDSTICK PROTECTION: OK (no unprotected protected-path changes)` (re-verified after committing this docs-only branch) |
| Held-out manifests pinned and unmerged | manifest `content_hash` vs config `pinned_manifest_hash`; `git merge-base --is-ancestor origin/heldout/<branch> main` | all 8 manifests match pins (`p0-v1` `48d1a9f1…`, `p1-performance` `91eb4377…`, `p1-code-quality` `aef2c87b…`, `p1-architecture-fitness` `06b1d245…`, `p1-evolvability` `1c129dac…`, `p1-usability` `15d22f6f…`, `p1-quality-assurance` `70e67e76…`, `p1-reuse` `72b743bb…`); none is an ancestor of `main` |
| P0 validation harness | `validate_evaluators.py --config config.p0.json --heldout-dir /tmp/wf36-heldout-p0-v1/framework/validation/heldout --format text` | rc 0 — public 52 / held-out 24 = 76 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P0 revision harness | same with `--config config.p0.revision.json` | rc 0 — public 53 / held-out 24 = 77 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 performance harness | `validate_evaluators.py --config config.p1.performance.json --heldout-dir /tmp/wf36-heldout-p1-performance/framework/validation/heldout --format text` | rc 0 — public 76 / held-out 36 = 112 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 code-quality harness | same with `config.p1-code-quality.json` + `p1-code-quality` checkout | rc 0 — public 28 / held-out 12 = 40 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 architecture-fitness harness | same with `config.p1.architecture-fitness.json` + `p1-architecture-fitness` checkout | rc 0 — public 30 / held-out 12 = 42 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 evolvability harness | same with `config.p1.evolvability.json` + `p1-evolvability` checkout | rc 0 — public 24 / held-out 12 = 36 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 usability harness | same with `config.p1.usability.json` + `p1-usability` checkout | rc 0 — public 24 / held-out 12 = 36 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| P1 quality-assurance harness | same with `config.p1.quality-assurance.json` + `p1-quality-assurance` checkout | rc 0 — public 18 / held-out 12 = 30 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| Reuse adaptation harness (pre-fix) | same with `config.p1-reuse.v0.1.json` + `p1-reuse` checkout | rc 0 — public 52 agreement 0.980769 / FP 1; held-out 24 agreement 0.958333 / FP 1; overall 76 agreement 0.973684 / FP 2 / FN 0 / repeatability 1.0; `all_required_passed=False` (intentional pre-fix failure) |
| Reuse feedback harness (post-fix) | same with `config.p1-reuse.v0.2.json` + `p1-reuse` checkout | rc 0 — public 52 / held-out 24 = 76 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=True` |
| Committed P1 validation reports reproduce | regenerate each report with its config/held-out checkout, `--report-id`, `--report-version 0.1.0`, `--ticket "#NN"` | all 8 report bodies match the committed reports exactly (ignoring canonical `content_hash`); committed hashes: performance `24cf045d…`, code-quality `cd3d137e…`, architecture `7054fa32…`, evolvability `44982cfb…`, usability `c2e96602…`, QA `348288fc…`, adaptation `fc37c9a2…`, feedback `83c9d840…` |
| Empirical usability scenario rerun | `python3 docs/usability/measure_task_scenario.py --out /tmp/usability36.json` | rc 0 — baseline→candidate task success 0.0→1.0, steps 9→4, errors 1→0, command chars 2908→959, median total time 1.200→1.066 s; reproduces committed `usability/task-scenario.json` metrics (committed 1.205→1.061 s) |
| Empirical performance measurement rerun | `python3 docs/performance/measure_workload.py --baseline-root /tmp/wf36-baseline-perf --candidate-root /tmp/wf-candidate-28 --target /tmp/wf36-perf-target/framework --revision main --repeats 7 --warmups 1 --workload-units 6 --out /tmp/perf36.json` | rc 0 — median wall latency 1329.7→674.4 ms (1.97× faster, 49.3% lower), throughput 4.51→8.90 eval/s, CPU 0.221→0.112 s/eval, relative spreads 0.0123/0.0272 (limit 0.25), evaluator output parity true; same direction/scale as committed `performance/measurements.json` (1379.8→694.7 ms, 1.99×) |
| QA test-effectiveness script rerun | `python3 docs/dimensions/measure_quality_assurance.py` (run read-only, tracked `qa/feedback-evidence.json` restored afterward) | rc 0 — 3 consecutive 194-test runs passed in ~9.08–9.12 s, 0 mismatches/skips, 2/2 seeded defects detected; committed record from #33 was 3 runs of the then-131-test suite in 6.16–6.19 s |

### Reproducibility note

All P1 validation reports reproduce body-for-body from the committed configs,
public case sets, and held-out branch checkouts when the report id/version and
ticket argument are supplied. As in P0, the held-out manifest hash pin is a
branch-separation integrity check, not access control.

## 2. AT8–AT11 acceptance matrix

| AT | Criterion (Epic #1) | Evidence (paths / hashes / commits) | Status | Verdict |
|---|---|---|---|---|
| **AT8** Multidimensional assessment | All six applicable dimensions on representative software; explicit N/A/unavailable; ≥1 empirical performance or usability scenario; ≥1 cross-dimensional trade-off | Integrated assessment `framework/assessments/assessment.p1.six-dimension/0.1.0.json` (`sha256:8ad865a6…`) with schema `framework/schemas/six-dimension-assessment.schema.json`, runs `run.p1.six-dimension.main` (`sha256:ce4044cd…`) and `run.p1.six-dimension.p0-baseline` (`sha256:8f98aae7…`), approval `approval.p1.six-dimension` (`sha256:e6ed683b…`); 24 approved criteria/evaluators across all six dimensions (#28–#33); report `docs/assessments/p1-six-dimension.md`. Current main: performance 3 passed; code quality 1 passed / 6 failed / 2 not-evaluated; architecture 3 N/A; evolvability 1 failed / 1 not-evaluated / 1 N/A; usability 2 failed / 1 not-evaluated; QA 3 passed. Empirical scenarios: `performance/measurements.json` + `docs/performance/measure_workload.py` (baseline `2d609c4` vs candidate `52a0778`: 1379.8→694.7 ms, 1.99×; rerun 1.97×) and `usability/task-scenario.json` + `docs/usability/measure_task_scenario.py` (task success 0.0→1.0, steps 9→4, errors 1→0; rerun reproduced). Cross-dimensional trade-offs: `tradeoff.usability.portable-contract` (usability gain vs code-size/local complexity/retrieve latency) and `tradeoff.code-quality.validate-split` (lower complexity vs more lines/functions), both with mandatory gates passed. `aggregate_score: null` with explicit rationale. | met (qualified) — architecture fitness is N/A on this repository (no `architecture/` records), evolvability behavior-preservation and usability task-validation are not-evaluated; usability scenario is agent-scripted with no humans; performance candidate is unmerged; evaluators are Python-only and semantic criteria are deterministic rubrics; labeler non-blind and held-out protection is branch separation | **met (qualified)** |
| **AT9** Competitiveness comparison | Compare project revisions and ≥1 relevant alternative under agreed comparable scenarios; no arbitrary aggregate score as proof of superiority | Revision comparison `f301c52` → `0569cd7` in assessment §4 and `run.p1.six-dimension.{p0-baseline,main}` with identical 24-evaluator set/projected scope, 3 repeats each, stable signatures (mismatches 0); alternatives in assessment §5: `alternative.workflow.portable-vs-direct-cli` (same repo/pinned revision, 4 tasks, 5 repeats, `usability/task-scenario.json`) and `alternative.project.pkking-workflows` (public MIT repo at `24a9c0a0…`, same small-functions criterion v0.3.0/thresholds under documented scope projection, `docs/reuse/evidence/workflows-small-functions-v0.{1.0,3.0}.json`); comparability limits recorded for each; no aggregate score. | met (qualified) — revision comparison is confounded by source growth (20 files/5,063 lines → 37 files/14,559 lines); workflow alternative is the same framework's interface; project alternative differs in domain, scope projection, exception configuration, and compares only one criterion; therefore no competitive-superiority claim | **met (qualified)** |
| **AT10** Reuse | Validated principles/evaluators reused across different projects or stacks with explicit project-specific adaptations and preserved lineage | `pkking/workflows@24a9c0a04e9d056197737f372c2f104f0ec9b4c1` (public MIT) assessed in #34; adaptation record `framework/validation/adaptations/adaptation.p1.small-functions-workflows/0.1.0.json` (`sha256:3602c393…`) preserves criterion `criterion.code-quality.complexity.small-functions@0.1.0` (`sha256:9605aeb5…`), evaluator v0.1.0 (`sha256:5681bc79…`), thresholds (unchanged), definitions/outcome enum, and records adapted scope + one approved `exception.legacy-approved`; adapted public case set `cases.public.small-functions.workflows@0.1.0` (`sha256:a17ded31…`, 8 cases) + held-out branch `heldout/p1-reuse` (24 cases incl. 4 adapted, manifest `sha256:72b743bb…`); configs/reports `report.p1.adaptation` (`fc37c9a2…`) and `report.p1.feedback` (`83c9d840…`); approvals `approval.p1.reuse-adaptation` (`d0fb3561…`), `approval.p1.small-functions-qualified-exception` (`eae83fe6…`); `docs/reuse/p1-reuse-feedback.md`. | met (qualified) — only one criterion/evaluator reused, in a second Python repository (no different-language stack), scope projection is explicit and outside evaluator runtime, labeler non-blind, held-out protection is branch separation + hash pin | **met (qualified)** |
| **AT11** Feedback loop | Reviewed maintainer correction becomes reusable criterion/regression case; improves agreement on independent cases; benefits a subsequent assessment | Confirmed defect `docs/reuse/finding.small-functions-exception-scope.md` (v0.1.0 ignored approved qualified exception `path::Class.method` → false positive against compliance definition; exposed on `pkking/workflows` `ast_parser.py`); approved revision `evaluator.code-quality.complexity.small-functions.ast@0.3.0` (`sha256:1bcb2756…`) with `approval.p1.small-functions-qualified-exception` (`eae83fe6…`, `previous_version` v0.1.0 retained approved, rejected overfit v0.2.0 retained as candidate); adapted public regression case `small-functions-workflows.compliant.qualified-method-exception`; unchanged-condition comparison v0.1.0 → v0.3.0: overall agreement 0.973684→1.0, FP 2→0, held-out agreement 0.75→1.0, FN 0, repeatability 1.0, `all_required_passed` false→true; subsequent assessment of `pkking/workflows` before/after: 335 functions, violating 102→101, exception-covered 0→1, confirmed false positive at `ast_parser.py:94-129` removed while sibling same-named violations remain detected (`docs/reuse/evidence/workflows-small-functions-v0.{1.0,3.0}.json`); mandatory gates unchanged. | met (qualified) — defect was exposed by AFK adaptation validation rather than a live human maintainer report (maintainer approval recorded via approval artifact); single criterion, finite hand-authored cases, non-blind labeler, branch-separation held-out protection, unqualified `path::name` remains backward-compatible, workflows assessment remains failed overall (benefit is one false positive removed) | **met (qualified)** |

## 3. Requirements and requirement issues #8, #9, #10–#15

### 3.1 Requirement mapping

| Req | Requirement | Covered by | Evidence | Status |
|---|---|---|---|---|
| R1 | Principle traceability | #8/#9/#10–#15 | All 24 P1 criteria carry `principle.provenance`, verified edition/ISBN/section/page or `page: null` with verification status, paraphrase-only licensing, `docs/ATTRIBUTION.md` updated per dimension; no `quote` field; P1 approval records pin hashes. | met (qualified — architecture page numbers unverified; some usability page numbers unverified) |
| R2 | Actionable evaluation criteria | #10–#15 | Each P1 criterion defines applicability, exceptions, observable evidence, compliance/violation/insufficient-evidence/non-applicability, ambiguous cases, approval-required thresholds; context-required items (comments, boy-scout, task-validation) declared not reliably operationalizable with no manufactured rule. | met |
| R3 | Evaluator generation and reuse | #8/#9/#10–#15 | Shared runtime/result contract reused across 18 new P1 evaluators (24 active total); deterministic record/AST/structured evaluators + deterministic semantic rubrics + unsupported routing; no per-dimension framework. | met (qualified — Python-only reference implementations) |
| R4 | Evaluator quality | #10–#15 | Public + held-out labeled cases per dimension (18+12, 24+12, 24+12, 24+12, 28+12, 30+12, 76+36), all agreement 1.0/FP 0/FN 0/repeatability 1.0; pre-fix reuse adaptation failure retained and superseded; approvals with non-author pins. | met (qualified — finite hand-authored cases, non-blind labeler, held-out branch separation not access control) |
| R5 | Project fitness assessment | #8 / AT8 | `assessment.p1.six-dimension@0.1.0`, two runs, dimension-level evidence/scope/constraints/uncertainty/coverage gaps, five-value outcomes, no aggregate score, explicit N/A and unavailable evidence. | met (qualified — architecture N/A, some not-evaluated, empirical proxies, single repo) |
| R6 | Independent improvement verification | #8 / AT9 | Revision comparison under identical 24-evaluator set/scope, 3 stable repeats; two alternative comparisons with comparability limits; two cross-dimensional trade-offs with mandatory gates protected; no superiority claim. | met (qualified — growth confound, alternatives non-equivalent) |
| R7 | Continuous learning and governance | #9 / AT11 | Confirmed defect → v0.3.0 evaluator revision + regression case + approval with `previous_version` v0.1.0 retained + rejected overfit v0.2.0 retained; P1 approvals for every dimension and reuse/six-dimension; policy/guard intact. | met (qualified — defect AFK-discovered, approval artifacts awaiting/recorded maintainer confirmation, branch separation) |
| R8 | Portable integration | #8/#9 / AT7 inherited | All P1 evaluators/artifacts use existing stdlib JSON CLI/portable contract; no mandatory agent runtime/service; `validate.py`, `content_hash.py`, `fitness.py`, portability contract unchanged in shape. | met (qualified — P0 CI workflow still unexecuted on GitHub-hosted runners) |
| R9 | Responsible and bounded evaluation | #8/#9/#10–#15 | Paraphrase-only sources; no verbatim book text; explicit unsupported/non-applicable declarations; structured errors; local-only stdlib runs, no network/credentials; limitations and comparability limits recorded. | met |

### 3.2 Per-issue verdicts and sub-clause status

| Issue | Scope | Verdict | Recommended action |
|---|---|---|---|
| #8 Extend assessment to six dimensions + comparable alternatives | AT8, AT9; R5/R6/R9 | **met (qualified)** | Close with evidence comment; qualifications recorded |
| #9 Reuse validated knowledge + feedback loop | AT10, AT11; R7/R8/R9 | **met (qualified)** | Close with evidence comment; qualifications recorded |
| #10 Performance efficiency | AT8 dimension; #10 acceptance bullets | **met (qualified)** | Close with evidence comment; candidate unmerged/single workload recorded |
| #11 Code quality | AT8 dimension; #11 acceptance bullets | **partial** | Keep OPEN or obtain maintainer decision: criteria 1–4 and 6 are met, but bullet 5 ("Demonstrate a verified code-quality improvement while preserving intended behavior and avoiding over-fragmentation or metric gaming") is explicitly deferred in `docs/dimensions/code-quality.md` §5; P0 `validate-split` candidate is prior verified evidence but not a P1 demonstration and increased lines/functions |
| #12 Architecture fitness | AT8 dimension; #12 acceptance bullets | **met (qualified)** | Close with evidence comment; repo has no `architecture/` records (3 N/A), candidate/trade-off demonstration is a controlled fixture test, scenario elicitation quality/ATAM/DDIA runtime guarantees unsupported |
| #13 Evolvability | AT8 dimension; #13 acceptance bullets | **partial** | Keep OPEN or obtain maintainer decision: criteria 1–3, 5–6 have evidence (with declared unsupported human judgment for domain modeling), but bullet 4 ("Demonstrate an improvement that makes a representative future change easier or safer while keeping intended observable behavior stable") has no candidate demonstration; repository change scenarios are not-evaluated |
| #14 Usability | AT8 dimension; #14 acceptance bullets | **met (qualified)** | Close with evidence comment; empirical scenario is agent-scripted proxy with no human participants/accessibility study, candidate is already-approved P0 portable contract, static checks are proxies |
| #15 Quality assurance | AT8 dimension; #15 acceptance bullets | **partial** | Keep OPEN or obtain maintainer decision: criteria 1–4 and 6 have evidence (risk map, 2/2 seeded defects detected, flaky/incomplete/coverage-only rejected), but bullet 5 ("Verify an improvement in test effectiveness or feedback quality while preserving required guarantees") has no before/after improvement demonstration; `qa/` records current effectiveness only |

Sub-clause notes for the partial issues:

- **#11 bullet 5 (improvement demonstration).** `docs/dimensions/code-quality.md`
  §5 states: "a verified code-quality improvement candidate against the P0
  baseline remains a follow-up under #11 rather than being manufactured here."
  P0 #24's `validate.py::main` split is a prior verified improvement under P0
  criteria (behavior preserved, small-functions 27→26, do-one-thing 12→11, no
  new duplication) but the P1 assessment records it as a trade-off (+214 lines,
  +41 functions) and it was not evaluated under the P1 error-handling/classes
  criteria.
- **#13 bullet 4 (improvement demonstration).** No candidate or baseline/
  candidate verification exists for evolvability; `docs/dimensions/evolvability.md`
  §5 defines when a candidate would count but provides no such demonstration,
  and the six-dimension run reports `behavior-preserving-change` as
  `not-evaluated` (no change-scenario records).
- **#15 bullet 5 (improvement demonstration).** `qa/feedback-evidence.json` and
  `docs/dimensions/quality-assurance.md` §4 measure current test effectiveness
  (2/2 seeded defects detected, 3 complete runs under 60 s, 0 mismatches) and
  reject coverage-only/test-count claims, but do not show a candidate that
  improved test effectiveness or feedback quality over a baseline.

## 4. Limitations and residual gaps

None should be represented as fully solved:

1. **Approval records vs live human review.** P1 approval records name
   maintainer `pkking` as approver; #30's verification follow-up explicitly
   noted its approval record was prepared as the governance artifact for
   maintainer confirmation rather than a live human review. Ticket #36 requests
   that confirmation for all P1 artifacts.
2. **Non-blind labeling and held-out isolation.** All P1 dimension labelers
   were AFK agents with repository access including evaluator implementations;
   strict blind labeling was not possible. Held-out protection is branch
   separation plus manifest hash pinning, not access control (collaborators can
   read all branches).
3. **Python-only, finite hand-authored validation.** Reference evaluators are
   Python-only; non-Python targets return `unavailable`. Case sets are finite
   hand-authored examples; agreement 1.0 is not general precision/recall.
   Semantic criteria use deterministic rubrics rather than human semantic
   equivalence.
4. **Architecture fitness is N/A on this repository.** No `architecture/`
   records exist at either assessed revision; all three criteria are
   `not-applicable`. Scenario/boundary/decision evaluators are validated on
   fixtures/cases and a controlled candidate fixture test, not repository
   architecture records. Scenario elicitation quality, runtime quality-attribute
   achievement, ATAM judgment, dynamic/transitive boundaries, and DDIA
   distributed guarantees are declared unsupported. Architecture page numbers
   are unverified (`page: null`).
5. **Evolvability context gaps.** `behavior-preserving-change` is
   `not-evaluated` without declared change scenarios; `domain-boundary.isolation`
   is N/A without a declared boundary; whether domain modeling/additional
   abstraction is justified is declared unsupported for automated verdict; no
   verified evolvability improvement candidate exists.
6. **Usability evidence is a proxy.** The empirical scenario is agent-scripted
   with no human participants; comprehension, learnability, satisfaction, and
   accessibility with assistive technology are unavailable; static AST checks
   are proxies; the candidate is the already-approved P0 portable contract.
7. **Performance evidence is bounded.** Single workload on one machine,
   correlational bottleneck attribution, unmerged candidate touching a protected
   runtime path (requires separate approval to adopt), project-convention
   measurement record requiring adapters for external benchmarks; memory, I/O,
   energy, queueing, and hardware counters unsupported. Reruns show host
   variance (1.97× vs committed 1.99×) but same direction and thresholds.
8. **QA evidence is project-provided and static.** Evaluators validate declared
   `qa/` records and statically inspect Python tests without executing target
   code; risk-list completeness, seeded-defect representativeness, and stale
   evidence are not proven; no before/after improvement demonstration.
9. **Code-quality improvement demonstration missing.** Explicitly deferred in
   `docs/dimensions/code-quality.md` §5; formatting and boundary principles are
   declared deferred rather than operationalized; class size is a cohesion
   proxy; boy-scout remains context-required.
10. **Comparisons are not equivalent.** Revision comparison is confounded by
    source growth; workflow alternative is the same framework interface; project
    alternative differs in domain/scope/exception config and compares one
    criterion. No aggregate score and no competitive-superiority claim.
11. **Reuse breadth is limited.** One criterion/evaluator reused in a second
    Python project; no different-language stack; scope projection is outside
    evaluator runtime; unqualified `path::name` exceptions remain backward
    compatible; defect was AFK-discovered; workflows project remains failed
    overall (one confirmed false positive removed).
12. **CI portability path still unexecuted on GitHub runners.** P0
    `fitness-evaluate.yml` / `protect-yardstick.yml` remain defined but no
    GitHub-hosted run is recorded; guard and portability checks were run
    locally.

## 5. Draft requirement-issue update text (#8, #9, #10–#15)

Each draft is a short resolution/evidence comment suitable for posting on the
issue, followed by the close recommendation. The maintainer/supervisor decides
whether to post and close; this audit does not close them.

### #8 — Extend fitness assessment to six dimensions and comparable alternatives (AT8, AT9)

> **P1 acceptance evidence (AT8/AT9, R5/R6/R9) — recommend close with recorded qualifications.**
> Integrated six-dimension assessment `framework/assessments/assessment.p1.six-dimension/0.1.0.json` (`sha256:8ad865a6…`, approval `approval.p1.six-dimension`, report `docs/assessments/p1-six-dimension.md`) covers all 24 approved criteria across performance efficiency, code quality, architecture fitness, evolvability, usability, and quality assurance, with explicit goals/scope/evidence/constraints, N/A (`architecture/` records absent) and unavailable/not-evaluated evidence, no aggregate score (`aggregate_score: null`), empirical performance (`performance/measurements.json`, 1379.8→694.7 ms, 1.99×; rerun 1.97×) and usability (`usability/task-scenario.json`, task success 0.0→1.0, steps 9→4, errors 1→0; rerun reproduced) scenarios, revision comparison `f301c52`→`0569cd7` under identical 24-evaluator scope/3 repeats, alternative comparisons (portable vs direct CLI; `pkking/workflows` on small-functions) with comparability limits, and two measured cross-dimensional trade-offs with mandatory gates protected. Verified: `validate.py` PASS; hash chain consistent; 194 tests OK; all dimension held-out harnesses agreement 1.0/FP 0/FN 0/repeatability 1.0. Qualifications: architecture N/A on this repo, usability proxy has no humans, performance candidate unmerged, revision comparison confounded by source growth, alternatives non-equivalent, Python-only/rubric evaluators, non-blind labeler, branch-separation held-out protection. Can be closed with these qualifications.

### #9 — Reuse validated engineering knowledge across projects and improve from feedback (AT10, AT11)

> **P1 acceptance evidence (AT10/AT11, R7/R8/R9) — recommend close with recorded qualifications.**
> Reused approved `criterion.code-quality.complexity.small-functions@0.1.0` (`sha256:9605aeb5…`) and evaluator v0.1.0 (`sha256:5681bc79…`) unchanged on public MIT `pkking/workflows@24a9c0a0…`; adaptation record `adaptation.p1.small-functions-workflows@0.1.0` (`sha256:3602c393…`) preserves criterion/evaluator/thresholds/definitions lineage and records adapted scope + approved qualified legacy exception; adapted public case set (`sha256:a17ded31…`) and held-out branch `heldout/p1-reuse` (`sha256:72b743bb…`, 24 cases). Confirmed defect `docs/reuse/finding.small-functions-exception-scope.md` (v0.1.0 ignored `path::Class.method` exception → FP) drove approved v0.3.0 (`sha256:1bcb2756…`, approval `eae83fe6…`, `previous_version` v0.1.0 retained, rejected overfit v0.2.0 retained); unchanged-condition comparison v0.1.0→v0.3.0: agreement 0.973684→1.0, FP 2→0, held-out 0.75→1.0, repeatability 1.0, `all_required_passed` false→true; subsequent `pkking/workflows` assessment: 335 functions, violating 102→101, exception-covered 0→1, confirmed false positive at `ast_parser.py:94-129` removed while sibling same-named violations remain detected; mandatory gates unchanged; prior versions/configs/reports retained; limitations/protected-data handling recorded in `docs/reuse/p1-reuse-feedback.md`. Qualifications: one criterion/evaluator in a second Python project (no different-language stack), AFK-discovered defect with recorded maintainer approval, finite non-blind cases, branch-separation held-out protection, workflows still fails overall (one FP removed). Can be closed with these qualifications.

### #10 — Performance efficiency (P1)

> **P1 acceptance evidence (AT8 performance dimension) — recommend close with recorded limitations.**
> Three approved criteria/evaluators v0.1.0 derived from verified *Systems Performance* 2nd ed. (ISBN 978-0-13-682015-4; supporting CS:APP 3rd ed. ISBN 978-0-13-409266-9; paraphrase-only, CS:APP locality declared unsupported), approval `approval.p1.performance`, report `docs/dimensions/performance.md`; 24 public + 12 held-out cases on `heldout/p1-performance` (manifest `91eb4377…`), report `report.p1.performance@0.1.0` (`24cf045d…`) public 76/held-out 36 = 112 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced body-for-body in audit). Empirical workload `fitness.py run --all` over fixed `2d609c4` target tree, 6 evaluations/run, 1 warm-up + 7 interleaved repeats/side, same hardware/config: median wall latency 1379.8→694.7 ms (1.99×, 49.7% lower; audit rerun 1329.7→674.4 ms, 1.97×), throughput 4.35→8.64 eval/s, child CPU 0.2293→0.1154 s/eval, relative spread 0.0139/0.0348 ≤0.25, measurement overhead recorded, proxy cProfile `normalized_stmt_shape` 3.305→0.762 s; bottleneck/resource constraint named and linked to change; trade-offs reported; byte-identical evaluator output, P0 tests/validation gates preserved. Limitations: single workload/machine, correlational bottleneck attribution, unmerged candidate `candidate/p1-performance-duplication-shape@52a0778` touching protected runtime path (requires separate approval), project-convention record schema, memory/I/O/energy/queueing/hardware counters unsupported, Python-only, non-blind labeler, branch-separation held-out protection. Can be closed with these limitations.

### #11 — Code quality (P1)

> **P1 acceptance evidence (AT8 code-quality dimension) — partial; criteria 1–4 and 6 met, criterion 5 deferred.**
> Added approved v0.1.0 criteria/evaluators for explicit error handling (Clean Code Ch. 7 p. 104), small cohesive classes (Ch. 10 p. 136), and context-required boy-scout improvement (Ch. 1 p. 14, never auto-verdicted); Code Complete 2nd ed. verified but uncited; formatting and boundaries deferred rather than manufactured; P0 criteria/evaluators/baseline unchanged; 28 public + 12 held-out cases on `heldout/p1-code-quality` (`aef2c87b…`), report `report.p1.code-quality@0.1.0` (`cd3d137e…`) public 28/held-out 12 = 40 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced); approval `approval.p1.code-quality`; `docs/dimensions/code-quality.md`; semantic/exception cases distinguish documented Optional returns, approved exceptions, and context-required items. Residual gap: `docs/dimensions/code-quality.md` §5 explicitly defers a verified P1 code-quality improvement candidate to follow-up; P0 `validate.py::main` split is prior P0 evidence (behavior preserved, small-functions 27→26, do-one-thing 12→11) but not a P1 demonstration and increased lines/functions (+214 lines, +41 functions) as recorded in the six-dimension trade-off. Recommend keeping #11 OPEN for a P1 verified code-quality improvement demonstration, or maintainer explicitly accepts P0 evidence as satisfying bullet 5; then close.

### #12 — Architecture fitness (P1)

> **P1 acceptance evidence (AT8 architecture-fitness dimension) — recommend close with recorded limitations.**
> Three approved criteria/evaluators v0.1.0 derived from *Software Architecture in Practice* 4th ed. (ISBN 978-0-13-688609-9) and *Designing Data-Intensive Applications* 2nd ed. (ISBN 978-1-0981-1906-5), paraphrase-only, page numbers unverified (`page: null`); approval `approval.p1.architecture-fitness`; report `docs/dimensions/architecture-fitness.md`; 30 public + 12 held-out cases on `heldout/p1-architecture-fitness` (`06b1d245…`), report `report.p1.architecture-fitness@0.1.0` (`7054fa32…`) public 30/held-out 12 = 42 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced). Scenario record contract covers stimulus/environment/response/response_measure and violation-vs-approved-exception; boundary evaluator checks layered imports; decision evaluator checks alternatives/trade-offs; controlled candidate demonstration in `framework/tests/test_architecture_fitness.py::CandidateTradeoffDemonstrationTests` shows boundary inversion failed→passed while P0 small-functions remains passed. Limitations: this repository has no `architecture/` records so all three criteria are `not-applicable` in the six-dimension assessment (coverage gap, not proof of quality); scenario elicitation quality, runtime quality-attribute achievement, ATAM judgment, dynamic/transitive boundaries, and DDIA distributed guarantees declared unsupported; Python-only; finite non-blind cases; branch-separation held-out protection; project-chosen thresholds. Can be closed with these limitations.

### #13 — Evolvability (P1)

> **P1 acceptance evidence (AT8 evolvability dimension) — partial; criteria 1–3, 5–6 have evidence, criterion 4 (improvement demonstration) missing.**
> Three approved criteria/evaluators v0.1.0 derived from *Refactoring* 2nd ed. (ISBN 978-0-13-475759-9) and *DDD* 1st ed. (ISBN 978-0-321-12521-7), paraphrase-only; small diffs explicitly never treated as better; behavior-preserving-change validates declared change scenarios/behavior checks, change-propagation checks static direct dependents (limit 4), domain-boundary checks declared boundaries/adapters; approval `approval.p1.evolvability`; report `docs/dimensions/evolvability.md`; 24 public + 12 held-out cases on `heldout/p1-evolvability` (`1c129dac…`), report `report.p1.evolvability@0.1.0` (`44982cfb…`) public 24/held-out 12 = 36 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced). Limitations/gap: no verified candidate demonstration that a representative future change becomes easier/safer with stable observable behavior exists (criterion 4); repository `behavior-preserving-change` is `not-evaluated` (no change-scenario records) and `domain-boundary` is N/A; whether domain modeling/additional abstraction is justified is declared unsupported for automated verdict; Python-only static analysis; non-blind cases; branch-separation held-out protection. Recommend keeping #13 OPEN for a verified evolvability improvement demonstration (or explicit maintainer acceptance of the declared unsupported/human-judgment scope); then close.

### #14 — Usability (P1)

> **P1 acceptance evidence (AT8 usability dimension) — recommend close with recorded limitations.**
> Three approved criteria/evaluators v0.1.0 derived from *Don't Make Me Think, Revisited* 3rd ed. (ISBN 978-0-321-96551-6) and *The Design of Everyday Things* Revised ed. (ISBN 978-0-465-05065-9), paraphrase-only, GUI-only principles explicitly non-applicable to text CLI, task-validation declared context-required/never auto-verdicted; approval `approval.p1.usability`; report `docs/dimensions/usability.md`; 24 public + 12 held-out cases on `heldout/p1-usability` (`15d22f6f…`), report `report.p1.usability@0.1.0` (`c2e96602…`) public 24/held-out 12 = 36 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced). Empirical task scenario `docs/usability/measure_task_scenario.py` + `usability/task-scenario.json` (1 warm-up + 5 repeats, same pinned revision `f301c52`/target): direct CLI→portable contract task success 0.0→1.0, steps 9→4, errors 1→0, command chars 2908→959, median total time 1.205→1.061 s (audit rerun 1.200→1.066 s, same metrics); mandatory gates protected; explicit limitation that this is an agent-scripted proxy with no human participants. Limitations: no human/accessibility study (comprehension, learnability, satisfaction, assistive-technology accessibility unavailable), semantic help/error text not judged, click/typer and hand-rolled CLI metadata unsupported, static checks are proxies, candidate is the already-approved P0 portable contract not a new code change, Python-only, non-blind cases, branch-separation held-out protection. Can be closed with these limitations.

### #15 — Quality assurance (P1)

> **P1 acceptance evidence (AT8 quality-assurance dimension) — partial; criteria 1–4 and 6 met, criterion 5 (improvement verification) missing.**
> Three approved deterministic criteria/evaluators v0.1.0 derived from *Software Engineering at Google* 1st ed. (ISBN 978-1-492-08279-8) and *How Google Tests Software* 1st ed. (ISBN 978-0-321-80302-3), paraphrase-only; approval `approval.p1.quality-assurance`; report `docs/dimensions/quality-assurance.md`; 18 public + 12 held-out cases on `heldout/p1-quality-assurance` (`70e67e76…`), report `report.p1.quality-assurance@0.1.0` (`348288fc…`) public 18/held-out 12 = 30 cases agreement 1.0, FP/FN 0, repeatability 1.0, `all_required_passed=true` (reproduced). Repository evidence `qa/risk-map.json` maps 7 critical/high risks to existing asserting tests; `qa/regression-evidence.json` records 2/2 seeded defects detected (baseline passed→mutated failed); `qa/feedback-evidence.json` records 3 complete suite runs 6.16–6.19 s (≤60 s), 0 mismatches/skips, detection rate 1.0; validation cases explicitly reject coverage-only/test-count claims and route flaky/incomplete signals to not-evaluated; audit rerun of `docs/dimensions/measure_quality_assurance.py` passed 3× 194-test runs ~9.08–9.12 s with 2/2 defects detected (tracked evidence restored). Residual gap: no before/after candidate demonstrating improved test effectiveness or feedback quality (criterion 5); `qa/` records current effectiveness only. Limitations: evidence is project-provided and statically inspected (no target execution/self-timing), risk-list completeness not proven, Python-only, finite non-blind cases, branch-separation held-out protection, project-chosen thresholds. Recommend keeping #15 OPEN for a verified test-effectiveness/feedback-quality improvement demonstration (or explicit maintainer acceptance of current evidence as satisfying criterion 5); then close.

## 6. Maintainer confirmations requested (recommended answers)

These are the remaining HITL confirmations for #36. Each is worded so "yes"
accepts the recommended answer.

❓ **Q1 — Accept AT8–AT11 as met (qualified) with the recorded limitations**:
Confirm that the four P1 Epic acceptance criteria are satisfied by the
evidence in `docs/acceptance/p1-acceptance.md`, with the limitations in §4
recorded rather than blocking.

➡️ **Recommend: Yes.**

❓ **Q2 — Accept #8, #9, #10, #12, #14 as met (qualified) and close them with
the drafted evidence comments**: Confirm that the six-dimension assessment,
reuse/feedback loop, performance, architecture fitness, and usability
requirement issues are satisfied with recorded qualifications and may be
closed.

➡️ **Recommend: Yes.**

❓ **Q3 — Disposition of #11, #13, #15 partial verdicts**: Each has all
acceptance bullets evidenced except one explicit improvement demonstration
(#11 bullet 5 deferred in `docs/dimensions/code-quality.md`; #13 bullet 4 no
candidate; #15 bullet 5 no before/after effectiveness improvement). Choose:
(a) keep #11/#13/#15 OPEN as follow-ups for bounded candidate demonstrations
(recommended); or (b) accept current evidence/declared unsupported scope as
satisfying those bullets and close them with recorded gaps.

➡️ **Recommend: (a)** — keep #11, #13, #15 open for the missing improvement
demonstrations (or accept (b) only by explicit maintainer decision, in which
case record it in each issue).

❓ **Q4 — Confirm P1 approval records as maintainer-approved governance
artifacts**: Confirm that the P1 approval records naming `pkking` as
non-author maintainer (dimension criteria/evaluators/configs/reports, reuse
adaptation and v0.3.0 revision, six-dimension assessment/runs) are accepted as
approved, noting #30's earlier caveat that the record was prepared for
maintainer confirmation rather than a live human review.

➡️ **Recommend: Yes.**

❓ **Q5 — Accept the recorded limitations without blocking**: Confirm the
non-blocking limitations in §4 (non-blind labelers, held-out branch separation
not access control, Python-only/rubric evaluators, architecture N/A on this
repo, agent-scripted usability proxy, single-machine performance with unmerged
candidate, project-provided QA evidence, non-equivalent comparisons, single
criterion/project reuse, CI workflow unexecuted on GitHub runners) are
recorded and carried forward rather than blocking.

➡️ **Recommend: Yes.**

❓ **Q6 — Approve closing #36 and decide Epic #1 closure**: Confirm the draft
resolution in §7 may be posted and #36 closed. Note: AT8–AT11 are met
(qualified), but Epic #1 requirement tracking still lists #11/#13/#15 open if
Q3(a) is chosen; Epic #1 can close only after those three are closed or the
maintainer explicitly accepts their partial evidence under Q3(b).

➡️ **Recommend: Yes on closing #36; defer closing Epic #1 until #11/#13/#15
are resolved per Q3 (or close Epic #1 now if Q3(b) is chosen).**

## 7. Draft resolution for #36 (pending maintainer confirmation)

> **P1 acceptance audited against Epic #1 AT8–AT11.**
> Evidence pack: `docs/acceptance/p1-acceptance.md` on branch `acceptance/p1`
> (docs-only; no protected criteria/evaluators/thresholds/held-out/baseline/
> verification/portability/validation/assessment artifacts changed).
> AT verdicts: AT8 met (qualified — architecture N/A on repo, proxy usability
> scenario, unmerged performance candidate, Python-only/rubric evaluators,
> non-blind labeler, branch-separation held-out protection); AT9 met (qualified
> — revision comparison confounded by source growth, alternatives
> non-equivalent, no aggregate/superiority claim); AT10 met (qualified — one
> criterion/evaluator in a second Python project, explicit adaptation with
> preserved lineage, branch-separation held-out protection); AT11 met
> (qualified — AFK-exposed confirmed defect → approved v0.3.0 revision with
> regression case, held-out agreement 0.75→1.0, workflows FP 102→101 removed,
> prior versions retained).
> Requirement verdicts: #8 met (qualified), #9 met (qualified), #10 met
> (qualified), #12 met (qualified), #14 met (qualified); #11 partial
> (improvement demonstration deferred), #13 partial (no improvement
> demonstration), #15 partial (no before/after test-effectiveness improvement).
> Verification re-run: `validate.py` PASS; `content_hash.py check` consistent;
> 194 tests OK; `fitness.py verify` 27 manifests OK; `fitness.py demo` 71/71;
> protection guard OK; all 8 held-out manifests match pins and none is merged
> to main; all P0/P1/reuse harnesses pass thresholds with held-out checkouts
> (public+held-out agreements 1.0, FP 0, FN 0, repeatability 1.0; pre-fix reuse
> adaptation failure retained as historical); all 8 P1 validation report bodies
> reproduce exactly; empirical usability scenario rerun reproduced task success
> 0.0→1.0/steps 9→4/errors 1→0; empirical performance rerun 1329.7→674.4 ms
> (1.97×, same direction as committed 1.99×) with output parity; QA script
> rerun 3×194 tests passed ~9.1 s, 2/2 seeded defects detected.
> Residual gaps/limitations recorded in §4; draft requirement-issue comments in
> §5. Recommend closing #8, #9, #10, #12, #14 with drafted comments; keeping
> #11, #13, #15 open pending missing improvement demonstrations unless
> maintainer explicitly accepts current evidence; Epic #1 can close once those
> three are resolved or accepted.
> Maintainer confirmed: (Q1) AT8–AT11 met (qualified) with limitations; (Q2)
> close #8/#9/#10/#12/#14; (Q3) disposition of #11/#13/#15; (Q4) P1 approval
> records accepted; (Q5) recorded limitations non-blocking; (Q6) close #36 and
> Epic #1 disposition.
