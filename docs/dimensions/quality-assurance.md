# Quality assurance dimension (P1, ticket #33)

**Requirement:** #15 (Quality assurance) — Epic #1 P1.
**Branch:** `p1/quality-assurance` (no PR; supervisor merges/closes).
**Held-out branch:** `heldout/p1-quality-assurance` (never merged; manifest hash pinned in `framework/validation/config.p1.quality-assurance.json`).

This dimension reuses the P0 framework contracts, governance, protection guard,
and validation harness rather than introducing a separate framework. It adds
three traceable criteria, three deterministic evaluators, public and held-out
labeled cases, a validation report, an approval record, and concrete
test-effectiveness evidence for this repository.

## 1. Verified bibliographic sources and licensing boundary

Only bibliographic identifiers (title, authors, edition, publisher/year, ISBN,
chapter/section headings, verified page numbers) and original paraphrases are
recorded here. No source body text, code listing, figure, table, or excerpt is
quoted or redistributed, and no criterion/evidence artifact has a `quote` field.
The #17 paraphrase-only boundary applies even where an online edition carries a
different license.

| Role | Work | Verified edition / ISBN | Verified locations used (bibliographic identifiers only) |
|---|---|---|---|
| Primary | *Software Engineering at Google: Lessons Learned from Programming Over Time* — Titus Winters, Tom Manshreck, Hyrum Wright | 1st edition, O'Reilly Media, March 2020; print ISBN 978-1-492-08279-8; copyright © 2020 Google, LLC | Ch. 11 "Testing Overview": "Testing at the Speed of Modern Development" p. 210, "Write, Run, React" p. 212, "Designing a Test Suite" p. 214, "Test Scope" p. 219, "The Beyoncé Rule" p. 221, "A Note on Code Coverage" p. 222, "The Pitfalls of a Large Test Suite" p. 224; Ch. 12 "Unit Testing": "Preventing Brittle Tests" p. 233, "Test via Public APIs" p. 234, "Test Behaviors, Not Methods" p. 241 |
| Supporting | *How Google Tests Software* — James A. Whittaker, Jason Arbon, Jeff Carollo | 1st edition, Addison-Wesley Professional (Pearson Education), March 2012; print ISBN-13 978-0-321-80302-3, ISBN-10 0-321-80302-7; copyright © 2012 Pearson Education | Ch. 2 "The Software Engineer in Test": "Development and Test Workflow" p. 17, "Automation Planning" p. 28, "Test Runtime Requirements" p. 48; Ch. 3 "The Test Engineer": "Risk" p. 97, "Google Test Analytics" p. 163 |

Verification sources used for the bibliographic facts and page numbers:
publisher/retailer catalog and table-of-contents pages (O'Reilly catalog pages
for both titles; Pearson sample/TOC PDF for *How Google Tests Software*; the
freely published O'Reilly/Google HTML edition table of contents for *Software
Engineering at Google*). Page numbers were checked against those tables of
contents; no body text was copied into this repository.

Authority: the principles are source-grounded and attributed to the sources in
each criterion's `principle.provenance`; all derived rules, thresholds,
exceptions, evidence formats, and definitions are project decisions requiring
maintainer approval. Neither book is cited as authority for any project-chosen
number.

## 2. Adopted principles and criteria (v0.1.0)

| Criterion id | Direction | Source-grounded principle (original paraphrase) | Source location (primary) | Operationalization |
|---|---|---|---|---|
| `criterion.quality-assurance.risk-based-testing` | Risk-based testing | Testing effort should follow risk: each critical/high failure mode should map to a test that fails if that behavior breaks; coverage percentages are diagnostic, not proof of mitigation. | *Software Engineering at Google* (1st ed.), Ch. 11 "Testing Overview" / "Designing a Test Suite", p. 214 (related: "Test Scope" p. 219, "A Note on Code Coverage" p. 222, "The Pitfalls of a Large Test Suite" p. 224) | Deterministic: `qa/risk-map.json` declares risks/severities/linked tests; every critical/high risk must link an existing asserting Python test; coverage-only claims are rejected. |
| `criterion.quality-assurance.regression-prevention` | Regression prevention | A behavior that must not break needs a test that fails when it breaks; regression protection is demonstrated by detecting representative defects/mutations, not by test counts. | *Software Engineering at Google* (1st ed.), Ch. 11 "Testing Overview" / "The Beyoncé Rule", p. 221 (related: Ch. 12 "Unit Testing" / "Preventing Brittle Tests" p. 233, "Test via Public APIs" p. 234, "Test Behaviors, Not Methods" p. 241) | Deterministic: `qa/regression-evidence.json` entries (mutation/regression/negative-case) must link existing asserting Python tests and show baseline passed → mutated/defective failed, with zero undetected entries. |
| `criterion.quality-assurance.feedback-effectiveness` | Feedback speed/reliability + test effectiveness | Feedback should be fast enough to run frequently and reliable enough to trust; slow, flaky, incomplete, or coverage-only signals do not demonstrate effectiveness. | *Software Engineering at Google* (1st ed.), Ch. 11 "Testing Overview" / "Testing at the Speed of Modern Development", p. 210 (related: "Write, Run, React" p. 212, "A Note on Code Coverage" p. 222, "The Pitfalls of a Large Test Suite" p. 224) | Deterministic: `qa/feedback-evidence.json` records complete suite runs within the feedback limit, repeat-run reliability, and seeded-defect detection linked to asserting Python tests; coverage-only/test-count claims are rejected. |

Supporting-source grounding: *How Google Tests Software* (1st ed.) Ch. 3 "The
Test Engineer" / "Risk", p. 97 informs the risk-based mapping; Ch. 2 "The
Software Engineer in Test" / "Development and Test Workflow", p. 17 informs
regression prevention; Ch. 2 "Test Runtime Requirements", p. 48 and Ch. 3
"Google Test Analytics", p. 163 inform feedback speed/reliability and test
analytics.

Each criterion artifact carries applicability, justified exceptions with
`requires_record: true`, observable evidence, explicit compliance/violation/
insufficient-evidence/non-applicability definitions with ambiguous cases,
limitations, and project-chosen thresholds with
`change_control: approval-required`. The thresholds are project-chosen initial
proposals, not source-stated numbers:

- risk-based: at least 1 linked asserting test per required (`critical`, `high`)
  risk, 0 unmapped required risks, at least 1 declared risk;
- regression prevention: at least 1 recorded entry, at least 1 detected, 0
  undetected;
- feedback effectiveness: ≤60 s per complete suite run, ≥2 repeat runs, 0
  reliability mismatches, 0 skipped tests, ≥1 seeded and ≥1 detected defect,
  detection rate 1.0.

## 3. Evaluators and independent validation

Three approved deterministic evaluators implement the criteria:

- `evaluator.quality-assurance.risk-based-testing.structured`
- `evaluator.quality-assurance.regression-prevention.structured`
- `evaluator.quality-assurance.feedback-effectiveness.structured`

They are registered in `framework/runtime/evaluators/__init__.py`, implemented
in `risk_based_testing.py`, `regression_prevention.py`,
`feedback_effectiveness.py`, and shared helpers in `qa_common.py`. They inspect
project-provided structured `qa/` evidence and parse Python test files
statically; they never execute target code.

Validation configuration:
`framework/validation/config.p1.quality-assurance.json` (`validation.config.p1.quality-assurance@0.1.0`).
Public labeled case sets: 18 cases (6 per criterion; compliant 2, violating 2,
ambiguous 1, out-of-scope 1). Held-out split: 12 cases on branch
`heldout/p1-quality-assurance` (4 per criterion: compliant 1, violating 1,
ambiguous 1, out-of-scope 1), manifest `heldout.p1.v1@0.1.0` pinned by hash in
the config. Missing or hash-mismatched held-out data is `unavailable`, never a
pass.

Validation report:
`framework/validation/reports/report.p1.quality-assurance/0.1.0.json`
(`report.p1.quality-assurance@0.1.0`, status `completed`):

| Split | Cases | Agreement | FP | FN | Unknown outcomes | Ambiguous forced | Out-of-scope forced | Repeatability |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Public | 18 | 1.0 | 0 | 0 | 3 | 0 | 0 | 1.0 |
| Held-out | 12 | 1.0 | 0 | 0 | 3 | 0 | 0 | 1.0 |
| Overall | 30 | 1.0 | 0 | 0 | 6 | 0 | 0 | 1.0 |

All public, held-out, and overall threshold sets pass
(`all_required_passed: true`). Unknown-outcome counts are the expected
ambiguous `not-evaluated` labels, not mismatches. Approval record:
`framework/approvals/approval.p1.quality-assurance/0.1.0.json` pins the three
criteria, three evaluator manifests, validation config, report, and public case
sets; the approver is `pkking` (maintainer) with `not_author_of` listing the new
ids.

## 4. Test-effectiveness evidence for this repository

Evidence artifacts live in `qa/` and are reproducible with
`python3 docs/dimensions/measure_quality_assurance.py`:

- `qa/risk-map.json` — risk-based coverage mapping for this repository;
- `qa/regression-evidence.json` — mutation and negative-case detection
  demonstration;
- `qa/feedback-evidence.json` — feedback time/reliability measurements and
  effectiveness summary.

Running the three P1 evaluators on this repository returns `passed` for all
three criteria against the committed evidence bundle.

### 4.1 Risk-based coverage mapping (distinguishing coverage from detection)

| Risk | Severity | Critical behavior | Linked existing asserting tests |
|---|---|---|---|
| `risk.manifest-hash-integrity` | critical | Artifact hashes and references are verified before use | `framework/tests/test_evaluators.py::ManifestTests::test_manifest_own_hash_mismatch_is_detected`, `...::test_manifest_criterion_hash_mismatch_is_detected` |
| `risk.heldout-hash-pin` | critical | Missing/tampered held-out cases report unavailable, never pass | `framework/tests/test_validation_harness.py::HeldoutProtectionTests::test_tampered_manifest_hash_reports_unavailable`, `...::test_tampered_case_set_hash_reports_unavailable` |
| `risk.yardstick-protection` | critical | Protected yardstick changes require non-author approval pin | `framework/tests/test_governance.py::ProtectionGuardTests::test_self_approved_change_is_rejected`, `...::test_non_author_approval_pinning_new_hash_is_accepted` |
| `risk.context-sensitive-no-auto-verdict` | high | Context-required criterion never auto-passes/fails | `framework/tests/test_evaluators.py::UnsupportedRoutingTests::test_context_sensitive_never_passes_or_fails` |
| `risk.threshold-change-control` | high | Threshold changes require a new approval pin | `framework/tests/test_governance.py::ProtectionGuardTests::test_threshold_change_without_approval_is_rejected` |
| `risk.baseline-reproducibility` | high | Repeated baseline runs over a pinned revision are stable | `framework/tests/test_baseline.py::BaselineReproducibilityTests::test_repeat_runs_and_baseline_are_reproducible_and_schema_valid` |
| `risk.portability-error-contract` | high | Missing evidence returns structured JSON error and non-zero exit | `framework/tests/test_portability.py::ErrorHandlingTests::test_missing_evidence_for_unknown_run_and_baseline` |

Every critical/high risk has at least one linked existing test with an
assertion. No line-coverage percentage is used as a pass criterion; the
criteria explicitly reject coverage-only claims (tested by violating cases
`qa-risk.violating.coverage-only-critical`,
`qa-regression.violating.coverage-only`, and
`qa-feedback.violating.coverage-only-effectiveness`).

### 4.2 Mutation and negative-case detection demonstration

`docs/dimensions/measure_quality_assurance.py` copies the repository to a
temporary directory, runs a targeted test on the baseline, applies a seeded
defect, reruns the test, and records whether the baseline passed while the
mutated copy failed. Observed results:

| Evidence entry | Seeded change | Targeted test | Baseline | Mutated | Detected |
|---|---|---|---|---|---|
| `mutation.statement-count-zero` | Force `statement_count` in `framework/runtime/evaluators/common.py` to return 0 | `framework/tests/test_evaluators.py::DemoOutcomeTests::test_all_demo_fixtures_match_expected_outcomes` | passed | failed | yes |
| `negative-case.manifest-own-hash-check` | Disable the own-hash mismatch check in `framework/runtime/manifests.py` | `framework/tests/test_evaluators.py::ManifestTests::test_manifest_own_hash_mismatch_is_detected` | passed | failed | yes |

Both representative defects were detected (2/2 seeded defects). This is a
bounded demonstration, not a full mutation-testing campaign.

### 4.3 Feedback time and reliability measurement

Three consecutive runs of `python3 -m unittest discover -s framework/tests`
(108 tests) were measured on this repository:

| Run | Outcome | Duration (s) | Complete | Flaky | Skipped |
|---|---|---:|---|---|---:|
| 1 | passed | 5.7887 | yes | no | 0 |
| 2 | passed | 5.8810 | yes | no | 0 |
| 3 | passed | 5.8419 | yes | no | 0 |

All complete runs are far below the project-chosen 60-second limit; repeat runs
agree (0 mismatches, 3 repeat runs) and the suite detected both seeded defects
(detection rate 1.0). Flaky, incomplete, and misleading signals are handled
explicitly: an incomplete or flaky run routes to `not-evaluated`
(`qa-feedback.ambiguous.incomplete-run`,
`qa-feedback.heldout.ambiguous.too-few-repeat-runs`), a coverage-only
effectiveness claim is a `violation`
(`qa-feedback.violating.coverage-only-effectiveness`), and slow or unreliable
feedback is a `violation`.

## 5. Limitations and uncertainty

- **Structured evidence is project-provided.** The evaluators validate declared
  `qa/` evidence and linked Python test existence/assertions; they do not prove
  that the risk list is complete, that seeded defects are representative, or
  that recorded evidence is not stale or selectively reported. Independent
  reproduction is required for high-assurance decisions.
- **Static inspection only.** P1 evaluators do not execute target code or
  measure wall-clock time themselves; the feedback measurements in `qa/` are
  recorded from this environment and may differ on other hardware or CI.
- **Python-only reference implementation.** Python test discovery only;
  non-Python test suites are reported `unavailable`/unsupported.
- **Finite hand-authored validation cases.** 18 public + 12 held-out cases are
  labeled from criterion definitions by an AFK agent with repository access to
  evaluator implementations; strict blind labeling was not possible.
- **Held-out protection is not access control.** GitHub collaborators can read
  all branches; branch separation plus hash pinning prevents accidental
  mainline feedback but does not restrict read access.
- **Proxy limits.** Assertion presence and linked test existence are proxies for
  meaningful tests; test brittleness and semantic quality are not judged.
- **Project-chosen thresholds.** All numeric thresholds are initial project
  proposals with `approval-required` change control, not empirical field-study
  results and not source-stated numbers.
- **No cross-dimensional claim.** This document reports only the quality
  assurance dimension; trade-offs and mandatory gates across dimensions remain
  owned by #8.

## 6. Declared unsupported / non-applicable items

| Item | Disposition | Reason |
|---|---|---|
| Exploratory/manual test adequacy (whether manual testing is sufficient) | Unsupported / context-required; not operationalized in P1 | Requires human context about risk, users, and procedures; cannot be decided from repository artifacts alone. |
| Non-Python test suites and runtimes | Unavailable/unsupported in P1 reference evaluators | Static test discovery and assertion checks support Python only. |
| Production defect-escape, incident, and telemetry data | Not collected / unsupported in P1 | Out of repository-artifact scope; no production data source is authorized or available. |
| Line-coverage percentage as a pass criterion | Rejected by criteria | Coverage is diagnostic only; coverage-only claims are violations. |
| Test count as an effectiveness metric | Rejected by criteria | Counts do not demonstrate defect detection. |
| Universal numeric thresholds (e.g., mandatory 100% coverage) | Not adopted | No source authority or empirical calibration supports universal numbers; thresholds are project-chosen and approval-required. |
| Performance/load/stress testing adequacy | Non-applicable to this dimension slice | Separate concern outside the P1 quality-assurance criteria. |
| Safety-critical certification / regulatory compliance | Non-applicable | Requires domain-specific standards and authority outside this framework slice. |
| Documentation-only, configuration-only, generated-only, or vendored-only targets | Non-applicable | No executable in-scope test artifacts for these criteria. |
