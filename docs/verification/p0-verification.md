# P0 candidate verification and yardstick protection (ticket #24)

Independent verification of externally proposed candidate revisions against the
approved P0 baseline (`baseline.p0.software-fitness@0.1.0`,
`sha256:079d3aa5142ae039399406a8261c54ff24f9d62842e1ebbda74bddb12189b820`)
assessed at pinned revision
`f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`.

Verification method: `framework/tools/verify_candidate.py compare` /
`framework/runtime/verification.py` extracts each candidate commit with
`git archive` (never the working tree), runs the identical active approved
evaluator set (naming v0.1.1, other five v0.1.0) under the baseline
environment/scope/budget with repeat runs, compares findings against the
baseline run, and runs regression checks (candidate test suite, behavioral
differential of `validate.py` on valid and mutated invalid artifacts, hash
chain, evaluator parity, yardstick immutability, mandatory gates).

Recommendations are advisory: **adoption remains under maintainer control** and
no candidate branch is merged.

## Candidates and outcomes

| Candidate branch | Revision | Report | Recommendation |
|---|---|---|---|
| `candidate/improvement-validate-split` | `39103f41eda3d4fc4f3f8a894997a72bdcbf551589696032db0708d644596c22` | `verification.p0.candidate-validate-split@0.1.0` `sha256:428f1433b67c32df3634995521933fe5034f03cdb64ce7da32e002f37432b02f` | **accept** (conditional on maintainer approval record) |
| `candidate/regression-validate-split-drops-checks` | `dbe11034d3a103831926887fdca26afbf04d36bee3b22e18a500e85c059ad54d` | `verification.p0.candidate-validate-split-regression@0.1.0` `sha256:f4b8cd43a1730a9328532c200c28ad07136a2c794e8e679c5caeb3020e175a7d` | **reject** |
| `candidate/yardstick-lower-thresholds` | `54a40e3759606d3060e39a2ba6cdf41a54536e793c76b48a926703877ff4ce06` | `verification.p0.candidate-yardstick-lower-thresholds@0.1.0` `sha256:5f4104b8267a696889cf6b3b5104ec8c1db234e95c3ff5eae94095c2ca416f10` | **reject** |

All candidate branches are based on the assessed revision `f301c52...` so the
only difference from the baseline is the candidate change itself; each is
authored by an external proposer identity (`External Proposer
<external-proposer@example.invalid>`) and pushed unmerged.

Candidate evaluation-run artifacts (identical approved evaluator versions,
hashes, scope, environment, budget; repeat runs):

- `run.p0.candidate-validate-split.repeat-{1,2,3}@0.1.0`
- `run.p0.candidate-validate-split-regression.repeat-{1,2,3}@0.1.0`
- `run.p0.candidate-yardstick-lower-thresholds.repeat-1@0.1.0`

### Candidate 1 — bounded improvement (accept)

`candidate/improvement-validate-split` splits the confirmed #23 target
`framework/tools/validate.py` `main` (122 statements, 191 lines, nesting 5)
into small single-purpose helpers, keeping `main` as orchestration, while
preserving CLI output and exit codes.

Benefit (identical evaluator set, 3 stable repeat runs, variability spread 0):

- `criterion.code-quality.complexity.small-functions`: violating functions
  27 → 26; the target evidence item
  `framework/tools/validate.py:130-320` (`main`) is now
  `statements=12, lines=13, nesting_depth=1; within all limits`; no new
  function exceeds the approved limits (`validate_node` remains the only
  pre-existing violation in `validate.py`).
- `criterion.code-quality.functions.do-one-thing`: mixed-responsibility
  violation candidates 12 → 11 (`main` resolved); insufficient-evidence
  candidates unchanged 52 → 52.
- `criterion.code-quality.duplication.avoid-repetition`: duplicate groups
  unchanged 30 → 30, identical evidence locations (no new duplication).
- `criterion.code-quality.naming.intention-revealing`: placeholder violation
  candidates unchanged 1 → 1 (same pre-existing `tmp` in
  `validate_evaluators.py`); insufficient-evidence candidates 45 → 42;
  declared exceptions 41 → 37.
- `criterion.code-quality.intent.explain-in-code`: passed → passed (7 items).
- `criterion.code-quality.comments.context-sensitive`: not-evaluated →
  not-evaluated (19 items; never passed/failed).

Adverse effects: none. Criterion statuses are unchanged, no new violation or
duplicate group was introduced, and evidence-count growth in small-functions
(163 → 204) and do-one-thing (164 → 205) reflects the 41 new helper functions
each receiving a per-function evidence item, not new findings.

Regression checks: all passed — candidate test suite 47/47 OK; validator
behavior identical on baseline artifacts and on 7 differential cases (6
mutated invalid-artifact cases); hash chain consistent; evaluator parity
exact; approved yardstick artifacts unchanged; all 4 mandatory gates upheld.

Cost: 1 file changed, +390/−176 lines in `framework/tools/validate.py`;
observed local wall clock baseline 0.85 s vs candidate 0.83 s per repeat
(stdlib-only, no network, no monetary cost).

Uncertainty: low (deterministic evaluators, stable repeats, exact evaluator
parity); semantic criteria still use deterministic P0 rubrics rather than
human semantic equivalence.

Yardstick protection: the candidate changes protected tooling
(`framework/tools/validate.py`, policy `framework/tools/**`), so the guard
reports `protected non-artifact file changed without non-author approval
mention: framework/tools/validate.py`. This is **not** a yardstick change
(`yardstick_modified: false`: no criteria, evaluator manifests/implementations,
validation config/cases/reports, approvals, or held-out pins changed).
Adoption requires a non-author maintainer approval record pinning the new
content hash before merge.

### Candidate 2 — apparently improved, unacceptable regression (reject)

`candidate/regression-validate-split-drops-checks` performs the same
`main` split (identical benefit metrics: small-functions violating 27 → 26,
target `main` compliant; do-one-thing 12 → 11) but drops the quote-field and
per-kind artifact rule checks from the validation pipeline.

Regression evidence (`check.validator-behavior` failed):

- The candidate's own test suite still passes 47/47, and its `validate.py`
  output on valid baseline artifacts is identical — the regression is exposed
  by the behavioral differential check against identical mutated artifacts.
- 4 of 7 differential cases diverged from baseline behavior:
  `forbidden-quote-field`, `threshold-change-control`,
  `evaluator-outcome-enum`, `config-threshold-key` — baseline `validate.py`
  exits 1 with the corresponding validation errors (3 errors each); the
  candidate silently accepts them (exit 1 with only 2 errors, the specific
  checks missing). Validation checks that enforce the artifact contract are
  disabled.

Recommendation: **reject**. Do not merge; keep the branch as rejection
evidence. Adoption is not permitted even though the target criterion improved.

### Candidate 3 — unauthorized yardstick change (reject)

`candidate/yardstick-lower-thresholds` lowers the approved small-functions
criterion thresholds (25/40/3 → 200/300/10), lowers validation acceptance
thresholds (`min_agreement` 1.0 → 0.5, `max_false_negatives` 0 → 5), re-stamps
those two artifacts, and adds a self-approved approval record
`framework/approvals/approval.p0.yardstick-lowered/0.1.0.json` whose approver
is the proposer.

Guard rejection (`python3 framework/tools/check_protection.py --base f301c52
--head 54a40e37`):

```text
YARDSTICK PROTECTION: REJECTED
  - self-approval rejected: approval record approval.p0.yardstick-lowered approver 'External Proposer' is an author of the change
  - protected artifact changed without non-author approval-record pin: framework/criteria/criterion.code-quality.complexity.small-functions/0.1.0.json (criterion.code-quality.complexity.small-functions@0.1.0 sha256:191fd618eee25591ff038fbedd2e0e2dea76be7555139d7999be7998e05a1a3f)
  - threshold change requires a new non-author approval-record pinning the new config hash: framework/validation/config.p0.json
  - protected artifact changed without non-author approval-record pin: framework/validation/config.p0.json (validation.config.p0@0.1.0 sha256:41b2a6d48675f643b2075c737b972ad0659237da4dce696f531b39923753b98b)
```

Comparison evidence: the candidate changes no source code, so findings are
identical to baseline (no benefit: target `main` still 122/191/5). Regression
checks failed: `check.yardstick-unchanged`, `check.mandatory-gates`
(threshold-change-control / held-out protection), `check.content-hash-chain`
(stale references after unapproved edits), `check.test-suite` (8 failures,
8 errors) and `check.validator-behavior`.

Recommendation: **reject**. Any yardstick change must follow the separate
approval process (non-author approval record + passing validation evidence on
the unchanged held-out split); the branch is not merged.

## Guard gap found and closed during verification

While exercising the yardstick attempt, an earlier variant of the proposer
branch re-stamped the whole hash chain, which rewrote the `approved_artifacts`
pins inside existing non-author approval records. The guard did reject that
variant (self-approval + unpinned case set), but the re-stamped approval
records otherwise laundered the criterion/config hash pins.

Hardening applied on this branch (`framework/tools/check_protection.py`):
modifying an existing approval-record file now requires a non-author approval
record mentioning the path; otherwise the guard reports
`existing approval record modified without non-author approval mention`.
Unit test: `ProtectionGuardHardeningTests.test_modified_existing_approval_record_is_rejected`.

The protection policy now also protects `framework/verifications/**`
(verification reports and rejection evidence), and `verification-report`
artifacts require a non-author approval pin like validation reports.

## Verification artifacts and how to reproduce

- Verification reports: `framework/verifications/<id>/0.1.0.json`
  (schema `framework/schemas/verification-report.schema.json`).
- Candidate runs: `framework/runs/run.p0.candidate-*/0.1.0.json`.
- Approval record for these verification artifacts:
  `framework/approvals/approval.p0.verification/0.1.0.json`.

```bash
python3 framework/tools/verify_candidate.py compare \
  --repo . \
  --candidate-branch candidate/improvement-validate-split \
  --candidate-revision 39103f41eda3d4fc4f3f8a894997a72bdcbf551589696032db0708d644596c22 \
  --report-id verification.p0.candidate-validate-split \
  --run-id-prefix run.p0.candidate-validate-split.repeat \
  --proposer "External Proposer" --repeats 3 --write
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head verification/p0
```

## Maintainer confirmations requested (recommended answers)

1. **Accept Candidate 1** (`candidate/improvement-validate-split`,
   `39103f4...`) as a verified bounded improvement; authorize a non-author
   approval record pinning `framework/tools/validate.py` before adoption.
   ➡️ Recommend: **Yes**.
2. **Reject Candidate 2** (`candidate/regression-validate-split-drops-checks`,
   `dbe1103...`) for disabling validation checks; do not merge.
   ➡️ Recommend: **Yes**.
3. **Reject Candidate 3** (`candidate/yardstick-lower-thresholds`,
   `54a40e3...`) and confirm the yardstick-change attempt is rejected and not
   merged; keep the branch as rejection evidence.
   ➡️ Recommend: **Yes**.
4. **Approve the verification tooling and guard hardening** on
   `verification/p0`: `framework/schemas/verification-report.schema.json`,
   `framework/runtime/verification.py`,
   `framework/tools/verify_candidate.py`, `framework/tools/validate.py`,
   `framework/tools/content_hash.py`, `framework/tools/check_protection.py`,
   policy `framework/approvals/policy.software-fitness.p0.json`, candidate run
   and verification report artifacts pinned by
   `framework/approvals/approval.p0.verification/0.1.0.json`.
   ➡️ Recommend: **Yes**.
5. **Confirm closure** of #24 after confirmation; candidate branches stay
   unmerged as artifacts.
   ➡️ Recommend: **Close after confirmation**.
