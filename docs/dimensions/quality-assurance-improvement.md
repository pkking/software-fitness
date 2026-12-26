# Quality-assurance improvement verification (P1, ticket #39)

**Requirement:** #15 (Quality assurance) — Epic #1 P1, acceptance bullet 5
("Verify an improvement in test effectiveness or feedback quality while
preserving required guarantees; do not reward meaningless increases in coverage
or test counts").
**Ticket:** [#39 Verify an improvement in test effectiveness or feedback quality (P1)](https://github.com/pkking/software-fitness/issues/39)
**Evidence branch:** `p1/improve-quality-assurance` (docs, QA evidence,
verification report, approval record, tests; no PR).
**Candidate branch:** `candidate/p1-qa-improvement` (external proposer,
unmerged, pushed for supervisor adoption/close).
**Baseline revision:** `main` @ `744e8d9f00bbf7b06bbe41c301e40968f9ccdaf4d22a10fef06b184c199a45be`.
**Candidate revision:** `candidate/p1-qa-improvement` @ `452ffebbd2d1a8fbb0efacd2efb4ff05fe9366944bfab0b4eed8ccf2cbb30e19`
(base `744e8d9`, proposer `External Proposer`, role `external-proposer`).

This document records a bounded improvement verification for the quality
assurance dimension: the baseline gap found in current QA evidence, the
external-proposer candidate change, repeatable before/after measurements with
variability, preserved guarantees, honest limitations, and a recommendation.
It does not modify approved criteria, evaluators, thresholds, held-out cases,
baselines, verification, portability, validation, or assessment artifacts.

## 1. Baseline from current QA evidence

Current QA evidence on `main` (`qa/risk-map.json`, `qa/regression-evidence.json`,
`qa/feedback-evidence.json`) reports:

- **Risk map:** 7 declared risks (3 critical, 4 high), each linked to an
  existing asserting Python test. One critical risk is
  `risk.yardstick-protection`: "Protected criteria, thresholds, evaluators, and
  approvals cannot be changed without a non-author maintainer approval pin."
- **Seeded-defect detection:** 2 seeded defects / 2 detected
  (`mutation.statement-count-zero` and
  `negative-case.manifest-own-hash-check`), both by targeted tests in
  `framework/tests/test_evaluators.py`.
- **Feedback:** committed `qa/feedback-evidence.json` records 3 complete,
  reliable runs of the then-131-test suite in 6.16–6.19 s. Re-measured on
  current `main` for this ticket, the suite runs 194 tests in a median
  9.2801 s (min 9.1919 s, max 9.3327 s, 3 repeats, 0 mismatched runs, all
  passed), well under the approved 60 s feedback threshold.

### 1.1 Identified gap: critical risk behavior not actually detected

The linked tests for `risk.yardstick-protection`
(`test_self_approved_change_is_rejected`,
`test_non_author_approval_pinning_new_hash_is_accepted`) cover self-approval
and the acceptance path, but no test exercises two authorization invariants in
`framework/tools/check_protection.py::evaluate_change`:

1. the approver role authorization check
   (`role not in ("maintainer", "project-owner", "delegated-approver")`);
2. the approval-record status/outcome consistency check
   (`status == "approved" and outcome != "approved"`).

Concrete seeded-defect probes against the 194-test `main` suite:

| Seeded defect | Seeded change | Baseline targeted test | Baseline mutated suite | Detected on `main` |
|---|---|---|---|---|
| `mutation.yardstick-role-authorization-disabled` | Replace the role check condition with `if False:` in `framework/tools/check_protection.py` | absent (full suite run) | `Ran 194 tests ... OK` | **no (0/3 repeats)** |
| `mutation.yardstick-status-outcome-consistency-disabled` | Replace the status/outcome check condition with `if False:` in `framework/tools/check_protection.py` | absent (full suite run) | `Ran 194 tests ... OK` | **no (0/3 repeats)** |

Both mutations leave the entire baseline suite green, so an approval record
with an unauthorized role (e.g. `contributor`) or with `status: approved` but
`decision.outcome: rejected` would not be caught by the tests linked to the
critical yardstick-protection risk. This is a detection gap, not merely coverage or test count:
the declared critical behavior is only partially protected by tests.

## 2. Candidate change summary

Branch `candidate/p1-qa-improvement` (base `main` `744e8d9`, commit
`452ffeb`, authored by `External Proposer <external-proposer@example.com>`)
changes exactly one non-protected file:

- `framework/tests/test_governance.py` — adds 46 lines (0 removed) to
  `ProtectionGuardTests`:
  - `test_unauthorized_approver_role_is_rejected`: an approval record with
    approver role `contributor` must produce the "not authorized" violation;
  - `test_approval_status_outcome_inconsistency_is_rejected`: an approval record
    with `status: approved` and `decision.outcome: rejected` must produce the
    status/outcome violation.

The candidate does not touch approved criteria, evaluator manifests or runtime
implementations, thresholds, held-out data, baselines, validation artifacts,
assessment artifacts, or verification artifacts. It does not change the
protection guard implementation; it only adds targeted regression tests that
fail when those two guard checks are disabled.

## 3. Measurement method

Reproducible script:
`python3 docs/dimensions/measure_quality_assurance_improvement.py`
(writes `qa/improvement-evidence.json`; committed evidence file records the
observed run).

Method:

- Extract each pinned revision by creating a temporary local shared clone and
  checking out the pinned commit (`git clone --shared --no-checkout`, then
  `git checkout <sha>`); the working tree is never read or modified.
- Measure feedback: run `python3 -m unittest discover -s framework/tests`
  3 times per revision; record per-run duration, test count, outcome, exit
  code, skipped tests, mismatched runs, median/min/max/spread.
- Measure detection: for each of four seeded defects (the two pre-existing QA
  evidence defects plus the two new gap probes), run the relevant test on an
  unmutated copy and on a mutated copy, 3 repeats per condition. On the
  baseline, where the new targeted test does not exist, the full suite is run
  as fallback so detection is not assumed from test absence. Detection means
  unmutated run passed and mutated run failed.

Environment: Python 3.15.3, Linux, stdlib only, no network; feedback cap 300 s
per run, approved feedback threshold 60 s.

## 4. Before/after results (with variability)

Committed evidence: `qa/improvement-evidence.json`.

### 4.1 Test effectiveness — seeded-defect detection

| Metric | Baseline `main` (`744e8d9`) | Candidate (`452ffeb`) | Delta |
|---|---:|---:|---:|
| Seeded defects evaluated | 4 | 4 | 0 |
| Detected defects | 2 | 4 | +2 |
| Detection rate | 0.50 | 1.00 | +0.50 |
| New gap-probe defects detected | 0 / 2 | 2 / 2 | +2 |
| Existing QA evidence defects retained | 2 / 2 | 2 / 2 | unchanged |
| Detection repeatability | 3/3 identical outcomes per mutation | 3/3 identical outcomes per mutation | stable |

Per-defect outcomes:

| Seeded defect | Baseline detected | Candidate detected | Candidate detecting test |
|---|---|---|---|
| `mutation.statement-count-zero` | yes | yes | `framework/tests/test_evaluators.py::DemoOutcomeTests::test_all_demo_fixtures_match_expected_outcomes` |
| `negative-case.manifest-own-hash-check` | yes | yes | `framework/tests/test_evaluators.py::ManifestTests::test_manifest_own_hash_mismatch_is_detected` |
| `mutation.yardstick-role-authorization-disabled` | **no** | **yes** | `framework/tests/test_governance.py::ProtectionGuardTests::test_unauthorized_approver_role_is_rejected` |
| `mutation.yardstick-status-outcome-consistency-disabled` | **no** | **yes** | `framework/tests/test_governance.py::ProtectionGuardTests::test_approval_status_outcome_inconsistency_is_rejected` |

### 4.2 Feedback quality — suite timing and reliability

| Metric | Baseline `main` | Candidate | Delta |
|---|---:|---:|---:|
| Test count (context only, not an effectiveness metric) | 194 | 196 | +2 |
| Median duration (3 runs) | 9.2801 s | 9.3936 s | +0.1135 s (~1.2%) |
| Min / max duration | 9.1919 / 9.3327 s | 9.2825 / 9.4404 s | — |
| Spread (max − min) | 0.1408 s | 0.1579 s | +0.0171 s |
| Mismatched runs | 0 | 0 | unchanged |
| All runs passed | yes | yes | unchanged |
| Within approved 60 s feedback threshold | yes | yes | unchanged |

## 5. Guarantee preservation and validation

- Candidate branch (`452ffeb`) test suite: `Ran 196 tests ... OK`.
- Candidate branch `python3 framework/tools/validate.py`: exit 0,
  "All framework JSON artifacts valid; hash chain consistent."
- Candidate branch `python3 framework/tools/content_hash.py check`: exit 0,
  `chain: consistent`.
- Candidate branch protection guard vs `main`:
  `python3 framework/tools/check_protection.py --base main --head HEAD`:
  `YARDSTICK PROTECTION: OK (no unprotected protected-path changes)`.
- Evidence branch (`p1/improve-quality-assurance`) checks are re-run after
  committing: `validate.py`, `content_hash.py check`, full unittest suite,
  guard vs `main`, and the P1 quality-assurance validation harness with the
  held-out checkout (`config.p1.quality-assurance.json`,
  `heldout/p1-quality-assurance`): 30 cases (18 public + 12 held-out),
  agreement 1.0, FP 0, FN 0, repeatability 1.0,
  `all_required_passed: true`, thresholds unchanged.
- No approved criteria, evaluator manifests/runtime implementations,
  thresholds, held-out cases, baselines, portability artifacts, validation
  artifacts, or assessment artifacts were changed by either branch. The
  three approved QA evaluators still pass on the repository QA evidence.
- No gate was weakened, removed, or bypassed; the candidate adds assertions
  only.

## 6. Benefit, adverse effects, cost, uncertainty

- **Benefit:** two previously undetected seeded defects in a critical
  yardstick-protection behavior are now detected (new-defect detection 0/2 →
  2/2; overall 2/4 → 4/4), with existing detection retained and repeatable
  outcomes across 3 repeats.
- **Adverse effects:** low. Suite runtime increased by ~0.11 s median (~1.2%)
  and test count by 2 (reported for cost context only, not as a quality claim).
  The candidate tests are tightly coupled to two exact guard error messages,
  so future message rewording would require test updates.
- **Cost:** candidate changes 1 file, +46 lines, −0 lines; p1 evidence branch
  adds the measurement script, QA evidence file, verification report, approval
  record, docs, and tests. No new dependencies, no network, no runtime cost.
### Limitations

- **Uncertainty / limitations:**
  - Four seeded defects are a small targeted sample, not a general mutation
    score; the two new probes target two specific checks in
    `check_protection.py::evaluate_change`, and other guard branches may still
    be untested.
  - Detection is measured on extracted pinned revisions; the candidate branch
    is unmerged and adoption remains a maintainer decision.
  - Feedback timing varies with machine load; 3 repeats per revision with
    min/max/spread are reported rather than a single timing claim.
  - The baseline measurement uses the current 194-test suite (the committed
    `qa/feedback-evidence.json` timing predates later P1 test additions); both
    are far below the 60 s threshold.
  - The candidate tests assert current guard violation text; they verify the
    guard behavior, not the wording contract beyond the two checked phrases.

## 7. Recommendation

**Accept as a bounded, verified improvement** (advisory; maintainer control).
The candidate branch `candidate/p1-qa-improvement` @ `452ffeb` is pushed
unmerged for supervisor review/adoption. Adoption should retain the existing
approved QA artifacts and evidence, and may merge the candidate tests (or
equivalent tests) into `framework/tests/test_governance.py`; re-run the
standard validation commands and the QA validation harness after adoption.
Ticket #39 remains open for supervisor merge/adoption/close.
