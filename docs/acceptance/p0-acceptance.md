# P0 acceptance audit — Epic #1 AT1–AT7 / requirements #2–#7

**Ticket:** [#26 Confirm P0 acceptance against Epic #1 AT1–AT7](https://github.com/pkking/software-fitness/issues/26) (`wayfinder:grilling`, HITL)
**Branch:** `acceptance/p0` (docs-only; no protected artifact changed)
**Audited main HEAD:** `a40a7b1` (governance: approve #25 portability report and protected tooling changes)
**Pinned baseline revision assessed:** `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`
**Status:** evidence pack prepared; maintainer confirmation requested. Ticket #26 stays OPEN until confirmed.

This document maps every Epic #1 P0 acceptance criterion (AT1–AT7) and
requirement (R1–R9 / issues #2–#7) to concrete, reviewable repository
evidence, records the verification commands actually re-run for this audit,
states explicit limitations and residual gaps, gives a verdict per AT and per
requirement issue, and drafts the update/resolution text for #2–#7 and #26.

Status legend:

- **met** — evidence satisfies the P0 criterion as written.
- **met (qualified)** — satisfies P0 with a recorded residual limitation that
  does not block the P0 proof but should be carried into P1.
- **partial** — substantial evidence exists but a stated sub-clause is not
  fully satisfied.
- **gap** — no adequate evidence.

## 1. Verification actually re-run for this audit

Run in worktree `/tmp/wf-ticket-26` on branch `acceptance/p0` (base `main`
`a40a7b1`), with the held-out split checked out from branch `heldout/p0-v1`
at `/tmp/wf-heldout-26` (never merged).

| Check | Command | Observed result |
|---|---|---|
| Structural/schema validation + hash chain | `python3 framework/tools/validate.py` | rc 0 — "All framework JSON artifacts valid; hash chain consistent." |
| Canonical content hashes + chain | `python3 framework/tools/content_hash.py check` | rc 0 — `chain: consistent` |
| Unit/integration tests | `python3 -m unittest discover -s framework/tests` | rc 0 — `Ran 84 tests ... OK` |
| Evaluator validation harness (public + held-out) | `python3 framework/tools/validate_evaluators.py --heldout-dir /tmp/wf-heldout-26/framework/validation/heldout --format text` | rc 0 — public 52 cases agreement 1.0, FP 0, FN 0, unknown 20, repeatability 1.0; held-out 24 cases (pinned manifest `sha256:48d1a9f1…`) agreement 1.0, FP 0, FN 0, unknown 9, repeatability 1.0; overall 76 cases agreement 1.0; all public/held-out/overall thresholds passed; `all_required_passed=True` |
| Evaluator validation harness (revision config) | `python3 framework/tools/validate_evaluators.py --config framework/validation/config.p0.revision.json --heldout-dir /tmp/wf-heldout-26/framework/validation/heldout --format text` | rc 0 — public 53 + held-out 24 = 77 cases, agreement 1.0, `all_required_passed=True` |
| Baseline validation report reproducibility | harness with explicit `--evaluators` pinned to naming v0.1.0 + `--heldout-dir` | Report body matches `report.p0.baseline/0.1.0.json` exactly; stamped content hash `sha256:240a776c…` matches |
| Revision validation report reproducibility | harness `--config config.p0.revision.json --report-id report.p0.revision --ticket "#22"` | Report body matches `report.p0.revision/0.1.0.json` exactly; stamped content hash `sha256:1d4c1158…` matches |
| Evaluator manifests verify | `python3 framework/tools/fitness.py verify` | rc 0 — all 8 manifests verified against approved criteria |
| Evaluator demo fixtures | `python3 framework/tools/fitness.py demo --format text` | rc 0 — all fixture expectations matched (compliant/violating/ambiguous/unsupported) |
| Protection guard on current branch | `python3 framework/tools/check_protection.py --base main --head HEAD` | rc 0 — `YARDSTICK PROTECTION: OK (no unprotected protected-path changes)` |
| Protection guard vs yardstick candidate | `check_protection.py --base f301c52 --head 54a40e3` | rc 1 — `YARDSTICK PROTECTION: REJECTED` with self-approval, unpinned criterion, threshold-change, unpinned config findings |
| Protection guard vs improvement candidate | `check_protection.py --base f301c52 --head 39103f4` | rc 1 — `YARDSTICK PROTECTION: REJECTED` for protected non-artifact change `framework/tools/validate.py` (requires non-author approval mention; not a yardstick change) |
| Baseline repeat runs | `fitness.py baseline --repo . --revision f301c52… --repeats 3 --baseline-status approved --write` into temp dirs | rc 0 — variability `repeat_run_finding_signature_mismatches` min 0 / max 0 / spread 0 / `stable=True`; findings identical to committed baseline |
| Baseline exact artifact reproducibility | same run with the recorded `--command` string | Baseline manifest and all 3 run artifacts match the committed artifacts byte-for-byte (`sha256:079d3aa5…`, `0a7fd1f4…`, `0c4c44e4…`, `ec433fc1…`) |
| Developer workflow demo | `bash docs/portability/developer-workflow.sh /tmp/pf26/dev` | rc 0 — 6 criteria / 6 evaluators, pinned revision `f301c52…`, findings signature `sha256:6c4b99f0…`, statuses passed 1 / failed 4 / not-evaluated 1, 569 evidence items, `provenance_complete=true` |
| External-agent workflow demo | `bash docs/portability/external-agent-demo.sh /tmp/pf26/ext .` | rc 0 — identical findings signature/statuses/evidence count/provenance to developer workflow |
| Portability report builder | `python3 docs/portability/build_report.py` | rc 0 — report reproduces deterministically; no tracked diff to `framework/portability/portability-report.p0/0.1.0.json` |

### Reproducibility note (AT4)

The committed baseline manifest records the environment command string
`python3 framework/tools/fitness.py baseline --repo . --revision f301c52… --repeats 3 --baseline-status approved --write`
(via `--command` at #23 time). A fresh run without `--command` produces
identical findings, statuses, evidence counts, and zero variability, but a
different artifact `content_hash` because the recorded command metadata
differs. Passing the recorded `--command` reproduces the committed baseline and
all three run artifacts exactly. This is metadata sensitivity, not finding
nondeterminism; it is recorded here so future reproductions use the recorded
command.

## 2. AT1–AT7 acceptance matrix

| AT | Criterion (Epic #1) | Evidence (paths / hashes / commits) | Status | Verdict |
|---|---|---|---|---|
| **AT1** Source-to-criterion | Authorized identified source; provenance, scope, exceptions, observable criteria | `docs/ATTRIBUTION.md` (Clean Code 1st ed., Prentice Hall 2008, ISBN 978-0-13-235088-4, paraphrase-only boundary, no `quote` field); 6 criteria in `framework/criteria/*/0.1.0.json` (e.g. small-functions `sha256:9605aeb5…`, naming `sha256:720b3951…`, context-sensitive `sha256:b6180cef…`); `framework/criteria/README.md`; approval `framework/approvals/approval.p0.criteria/0.1.0.json` (`sha256:e0d1e9eb…`, approved); #17 source/licensing confirmation | met | **met** |
| **AT2** Criterion-to-evaluator | Deterministic check + evidence-based semantic evaluator; identify violations and avoid claiming uncheckable cases | 6 approved evaluator manifests in `framework/evaluators/*/` (deterministic `complexity.small-functions.ast` v0.1.0 `sha256:5681bc79…`; semantic rubrics naming v0.1.1 `sha256:ff550d83…`, do-one-thing, duplication, explain-in-code; unsupported-routing `comments.context-sensitive.unsupported` v0.1.0 `sha256:7f5b8832…`); runtime `framework/runtime/evaluators/`; fixtures `framework/evaluators/fixtures/`; `framework/evaluators/README.md`; `fitness.py demo` all expectations matched; context-sensitive never emits passed/failed | met | **met** |
| **AT3** Validate the evaluators | Independently labeled positive/negative/ambiguous/out-of-scope incl. unseen cases; FP/FN, repeatability, limitations vs agreed baseline | 52 public cases in `framework/validation/cases/` + 24 held-out on branch `heldout/p0-v1` (manifest hash pinned `sha256:48d1a9f1…` in `config.p0.json`); baseline report `report.p0.baseline/0.1.0.json` (`sha256:240a776c…`): agreement 1.0, FP 0, FN 0, repeatability 1.0; overfitted candidate rejected: `report.p0.flawed-candidate/0.1.0.json` (`sha256:8b3b764e…`, held-out agreement 0.5, FN 1, out-of-scope forced 1) + `approval.p0.rejected-small-functions-overfit/0.1.0.json`; harness re-run reproduced report exactly; limitations recorded in `framework/validation/README.md` | met (qualified) — labeler was not blind (had repo access incl. evaluator implementations/#20 fixtures); held-out isolation is branch separation, not access control; case set is finite hand-authored Python | **partial** (independence/isolation limitation; P0 evidence otherwise complete) |
| **AT4** Assess a real project | Reproducible baseline on existing repo; findings with source/test evidence, principles, impact, uncertainty | `framework/runs/run.p0.software-fitness.repeat-{1,2,3}/0.1.0.json` + `framework/baselines/baseline.p0.software-fitness/0.1.0.json` (`sha256:079d3aa5…`) + `approval.p0.baseline/0.1.0.json` (`sha256:8461d614…`) at pinned revision `f301c52…`; scope 20 Python files under `framework/**`; 3 repeats, variability spread 0; statuses passed 1 / failed 4 / not-evaluated 1; findings carry criterion/evaluator refs, file:line evidence, scope, impact, uncertainty; `docs/baselines/p0-assessment.md` + `p0-opportunities.md`; re-run reproduced committed artifacts exactly with recorded command | met | **met** |
| **AT5** Verify an improvement | External proposer change addresses confirmed weakness; compare under unchanged criteria; reject unacceptable regression/mandatory-constraint violation | Confirmed target `framework/tools/validate.py:130-320` main (122 statements/191 lines/nesting 5); external-proposer candidate branch `candidate/improvement-validate-split` (`39103f4`) adopted after verification: `verification.p0.candidate-validate-split/0.1.0.json` (`sha256:428f1433…`) recommendation **accept** (27→26 small-functions violations, 12→11 do-one-thing, no new duplication/violations, 3 stable repeats, all regression checks passed); `verification.p0.candidate-validate-split-regression/0.1.0.json` recommendation **reject** (4/7 validator differential cases diverge — disabled checks); candidate merged as `8b04cce`; `docs/verification/p0-verification.md`; `approval.p0.verification/0.1.0.json` (`sha256:8dc00fef…`) | met | **met** |
| **AT6** Protect the yardstick | Actor cannot silently modify approved evaluators/criteria/thresholds/held-out; authorized reviewable revision from confirmed feedback | Policy `framework/approvals/policy.software-fitness.p0.json` (`sha256:d59bcc63…`, protected paths + self-approval rejected); guard `framework/tools/check_protection.py` + `.github/workflows/protect-yardstick.yml`; tests `framework/tests/test_governance.py::ProtectionGuardTests` + hardening test; guard rejected yardstick candidate `54a40e3` (self-approval, unpinned criterion, threshold lowering, unpinned config); confirmed finding `docs/governance/finding.naming-exception-config.md` → authorized revision naming v0.1.1 (`sha256:ff550d83…`) with regression case and `approval.p0.evaluator-revision-naming/0.1.0.json` (`previous_version` v0.1.0 retained); revision report 77 cases agreement 1.0 | met (qualified) — finding scenario is a synthetic snippet (defect real in v0.1.0); held-out branch readable by repo collaborators; CI workflow file exists but has not executed on GitHub-hosted runners; branch-protection enforcement outside the repo is not verified | **met (qualified)** |
| **AT7** Portable use | Same approved capability/evidence consumed from developer workflow and external agent/CI workflow without shared agent runtime | Contract `software-fitness-portability/1.0`: `framework/runtime/portability.py`, `framework/tools/portable.py` (`discover`/`evaluate`/`retrieve`/`request`); developer workflow `docs/portability/developer-workflow.{md,sh}`; external caller `docs/portability/external-agent-demo.sh` (stdin JSON, scrubs token env vars, does not import framework runtime); CI caller `.github/workflows/fitness-evaluate.yml`; report `framework/portability/portability-report.p0/0.1.0.json` (`sha256:bd89b28d…`) 10/10 comparability checks passed, same findings signature `sha256:6c4b99f0…`; structured errors SCOPE_ERROR 3 / MISSING_EVIDENCE 4 / ACCESS_DENIED 5 / EXECUTION_FAILURE 6; approval `approval.p0.portability/0.1.0.json`; both demos re-run identically in this audit | met (qualified) — CI workflow defined but not executed on a GitHub-hosted runner; external-agent demo ran locally on same host/Python, though via a separate non-framework script and JSON boundary | **met (qualified)** |

## 3. Requirements R1–R9 and requirement issues #2–#7

| Req | Requirement | Covered by | Evidence | Status | Issue verdict |
|---|---|---|---|---|---|
| R1 | Principle traceability | AT1 / #2 | Criteria `principle.provenance`, `source_ref`, `source_claim`, `authority`, `licensing`; `docs/ATTRIBUTION.md`; `approval.p0.criteria` | met | #2 **met → close** |
| R2 | Actionable evaluation criteria | AT1 / #2 | Criteria definitions (compliance/violation/insufficient_evidence/non-applicability/ambiguous), observable evidence, exceptions, thresholds with `change_control`; context-sensitive marked `reliably_operationalizable: false` with `required_context` | met | #2 **met → close** |
| R3 | Evaluator generation and reuse | AT2 / #3 | 6 manifests + runtime + fixtures; deterministic + semantic rubric + unsupported routing; external semantic model adapter plug point documented; `fitness.py verify/demo/run` | met | #3 **met → close** |
| R4 | Evaluator quality | AT3 / #4 | Public + held-out labeled cases, FP/FN/repeatability/thresholds, overfitted rejection, revision approval with lineage; limitations documented | met (qualified) | #4 **met (qualified) → close** |
| R5 | Project fitness assessment | AT4 / #5 | Pinned baseline + 3 runs, 6 criterion statuses, evidence/scope/impact/uncertainty, coverage gaps exposed, no aggregate score | met | #5 **met → close** |
| R6 | Independent improvement verification | AT5 / #6 | Verification runtime/CLI, 3 candidate reports, regression checks, mandatory gates, guard rejection of yardstick change, maintainer-controlled adoption | met (qualified) | #6 **met (qualified) → close** |
| R7 | Continuous learning and governance | AT6 / #4,#6 | Confirmed finding → evaluator v0.1.1 + regression case + approval record (`previous_version` lineage, v0.1.0 retained); approval records for criteria/evaluators/baseline/verification/portability; policy + guard | met (qualified) | #4/#6 **met (qualified)** |
| R8 | Portable integration | AT7 / #7 | JSON-in/out CLI contract, developer + external-agent + CI workflow artifacts, comparability report, structured errors, no framework service/runtime or credentials | met (qualified) | #7 **met (qualified) → close** |
| R9 | Responsible and bounded evaluation | All / #2–#7 | Paraphrase-only licensing boundary, no verbatim source; explicit budgets, network disabled; structured error categories; limitations/coverage gaps reported; no credentials read | met | applies to all |

### Per-issue verdict summary

| Issue | Scope | Verdict | Recommended action |
|---|---|---|---|
| #2 Derive traceable criteria | AT1, R1/R2/R9 | **met** | Close with evidence comment |
| #3 Reusable deterministic + semantic evaluators | AT2, R3/R9 | **met** | Close with evidence comment |
| #4 Validate and govern evaluator revisions | AT3, AT6 (evaluator), R4/R7/R9 | **met (qualified)** | Close; carry blind-label/isolation limitation to P1 |
| #5 Assess real project + baseline | AT4, R5/R9 | **met** | Close with evidence comment |
| #6 Verify improvements, prevent regressions | AT5, AT6 (software), R6/R7/R9 | **met (qualified)** | Close; synthetic finding + held-out access limitations recorded |
| #7 Portable consumption | AT7, R8/R9 | **met (qualified)** | Close; note CI workflow unexecuted on GitHub runner |

## 4. Limitations and residual gaps

These are non-blocking for the P0 proof but must remain visible; none should be
represented as fully solved:

1. **Labeler independence (#21 / AT3 / #4).** Labels were authored from the
   approved criterion definitions and frozen before running candidate
   evaluators, and held-out cases were authored fresh, but the AFK labeler had
   repository access including evaluator implementations and #20 fixtures.
   Strict blind labeling was not possible. Criterion clauses and rationale are
   recorded per case so a maintainer can review labels independently.
2. **Held-out access limitation (#21/#22 / AT3/AT6).** Held-out protection is
   git branch separation (`heldout/p0-v1`, never merged) plus manifest hash
   pinning; GitHub repository collaborators can read all branches, so it is not
   access control. Stronger isolation (separate repo or sealed archive) is
   outside P0 scope.
3. **Synthetic finding scenario (#22 / AT6 / R7).** The confirmed incorrect
   finding is a synthetic demonstration snippet (`docs/governance/finding.naming-exception-config.md`),
   not a real-world project finding. The defect in naming v0.1.0 is real
   (ignores approved `exception.external-interface-name` config) and the
   revision/regression/governance flow is real.
4. **Python-only evaluators.** P0 reference evaluators support Python only;
   non-Python targets return `unavailable` with `unsupported: true`. Semantic
   criteria are deterministic P0 rubrics over AST/`tokenize`, not human semantic
   equivalence or an external model provider.
5. **Finite labeled case set.** 52 public + 24 held-out hand-authored Python
   cases; agreement 1.0 does not prove general precision/recall. Thresholds are
   project-chosen initial proposals (`change_control: approval-required`), not
   source authority.
6. **CI workflow not executed on GitHub runners (AT6/AT7).** `.github/workflows/protect-yardstick.yml`
   and `.github/workflows/fitness-evaluate.yml` exist but no PR was opened and
   no GitHub-hosted run is recorded. Guard and portability comparisons were
   executed locally; the portability comparison used the standalone
   external-agent script locally rather than a GitHub Actions run. Credential
   isolation is by construction (workflow `contents: read`, CLI reads no
   credentials; demo script unsets token env vars).
7. **Baseline reproducibility metadata.** Exact committed baseline hashes
   reproduce only when the recorded `--command` string is passed; a fresh run
   without it yields identical findings/variability but a different metadata
   `content_hash`. Documented in §1; not finding nondeterminism.
8. **Minor documentation drift.** `docs/governance/README.md` still cites the
   pre-#24 policy hash `sha256:ca3dd403…`; the current approved policy file is
   `sha256:d59bcc63…` (updated in `28efaf6` to protect `framework/verifications/**`).
   Candidate verification reports correctly record `ca3dd403…` because those
   candidate trees are based on the earlier pinned revision `f301c52…`. This
   does not affect validation or the hash chain.
9. **Single dimension, single repository, no aggregate score.** P0 covers
   code-quality on `pkking/software-fitness` at one pinned revision; six
   dimensions and cross-project comparison are P1 (AT8/AT9).

## 5. Draft requirement-issue update text (#2–#7)

Each draft is a short resolution/evidence comment suitable for posting on the
issue, followed by the close recommendation. The maintainer/supervisor decides
whether to post and close; this audit does not close them.

### #2 — Derive traceable criteria (AT1)

> **P0 acceptance evidence (AT1, R1/R2/R9) — recommend close.**
> Six approved code-quality criteria v0.1.0 in `framework/criteria/*/0.1.0.json` derived from the authorized source (Clean Code 1st ed., Prentice Hall 2008, ISBN 978-0-13-235088-4; `docs/ATTRIBUTION.md`). Each records source location/edition, original paraphrase, interpretation, applicability, authority, exceptions, observable evidence, compliance/violation/insufficient-evidence/non-applicability definitions, and ambiguous cases; thresholds carry `change_control: approval-required`. `criterion.code-quality.comments.context-sensitive` is explicitly declared not reliably operationalizable with required context (no manufactured rule). Approved by `framework/approvals/approval.p0.criteria/0.1.0.json` (`sha256:e0d1e9eb…`). No book body text or `quote` field is present. Evidence pack: `docs/acceptance/p0-acceptance.md` on branch `acceptance/p0`. Verified: `validate.py` PASS, hash chain consistent, 84 tests OK. Can be closed.

### #3 — Reusable deterministic and semantic evaluators (AT2)

> **P0 acceptance evidence (AT2, R3/R9) — recommend close.**
> Six approved evaluator manifests + Python stdlib runtime in `framework/evaluators/` and `framework/runtime/evaluators/`: one deterministic AST check (`complexity.small-functions.ast` v0.1.0, reads thresholds from the approved criterion), four evidence-based semantic rubrics (naming v0.1.1, do-one-thing, duplication, explain-in-code), and one deterministic locator + unsupported routing (`comments.context-sensitive.unsupported` v0.1.0, never emits passed/failed). Every result carries criterion/evaluator ref/version/hash, evidence, limitations, handling flags, and pinned revision. `fitness.py verify` verifies all 8 manifests against approved criteria; `fitness.py demo` matches all fixture expectations. Approved by `framework/approvals/approval.p0.evaluators/0.1.0.json` (`sha256:584ccaea…`). Limitations: Python-only reference implementation; semantic rubrics are deterministic P0 approximations with a documented external model adapter plug point. Evidence pack: `docs/acceptance/p0-acceptance.md`. Can be closed.

### #4 — Independently validate and govern evaluator revisions (AT3, AT6 evaluator)

> **P0 acceptance evidence (AT3, R4/R7/R9; evaluator-governance part of AT6) — recommend close with recorded limitations.**
> Labeled cases: 52 public (`framework/validation/cases/`) + 24 held-out on branch `heldout/p0-v1` (never merged; manifest hash pinned `sha256:48d1a9f1…`). Baseline report `report.p0.baseline/0.1.0.json` (`sha256:240a776c…`): 76 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed=true`; re-run reproduced report exactly. Deliberately overfitted small-functions v0.2.0 rejected (`report.p0.flawed-candidate/0.1.0.json` held-out agreement 0.5, FN 1, out-of-scope forced 1; `approval.p0.rejected-small-functions-overfit`). Confirmed incorrect finding (naming v0.1.0 ignores approved exception config) → authorized v0.1.1 revision (`approval.p0.evaluator-revision-naming`, `previous_version` v0.1.0 retained, lineage preserved, public regression case added, held-out pin and thresholds unchanged; revision report 77 cases agreement 1.0). Limitations recorded: labeler was not blind (repo access incl. evaluator implementations/#20 fixtures); held-out protection is branch separation, not access control; finite hand-authored Python cases; thresholds project-chosen. Recommend close; carry blind-labeling and stronger isolation to P1.

### #5 — Assess a real project and establish baseline (AT4)

> **P0 acceptance evidence (AT4, R5/R9) — recommend close.**
> Reproducible baseline on `pkking/software-fitness` at pinned revision `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4` (git-archive extraction, 20 in-scope Python files under `framework/**`), 3 repeat runs (`framework/runs/run.p0.software-fitness.repeat-{1,2,3}`) + `baseline.p0.software-fitness@0.1.0` (`sha256:079d3aa5…`) + `approval.p0.baseline` (`sha256:8461d614…`). Variability spread 0; findings carry criterion/evaluator refs, concrete file:line evidence, scope, impact, uncertainty; explicit statuses passed 1 / failed 4 / not-evaluated 1; coverage gaps exposed (context-sensitive not-evaluated, Python-only, rubric-based semantics); no aggregate score. Confirmed actionable opportunity recorded for #24 (`docs/baselines/p0-opportunities.md`). Re-running with the recorded command reproduces the committed baseline/run artifacts exactly. Evidence pack: `docs/acceptance/p0-acceptance.md`. Can be closed.

### #6 — Independently verify improvements and prevent regressions (AT5, AT6 software)

> **P0 acceptance evidence (AT5, R6/R7/R9; software-governance part of AT6) — recommend close with recorded limitations.**
> External-proposer candidate `candidate/improvement-validate-split@39103f4` verified against the baseline under identical approved evaluators/conditions: target `validate.py::main` 122/191/5 → 12/13/1, small-functions violations 27→26, do-one-thing 12→11, no new violations/duplication, 3 stable repeats, all regression checks passed → accept (`verification.p0.candidate-validate-split`, adopted in `8b04cce`). Apparently improved candidate `candidate/regression-validate-split-drops-checks@dbe1103` rejected for disabling validation checks (4/7 differential cases diverge). Yardstick-lowering candidate `candidate/yardstick-lower-thresholds@54a40e3` rejected by guard (self-approval, threshold lowering, unpinned criterion/config) and by 5 failed regression checks. Policy `policy.software-fitness.p0` (`sha256:d59bcc63…`) + guard `check_protection.py` + CI workflow reject unauthorized protected-path changes; approval `approval.p0.verification` (`sha256:8dc00fef…`); adoption remains maintainer-controlled. Limitations: finding scenario synthetic (defect real in v0.1.0); held-out branch readable by collaborators; CI guard workflow not executed on GitHub runners. Recommend close.

### #7 — Portable fitness assessment and verification for external workflows (AT7)

> **P0 acceptance evidence (AT7, R8/R9) — recommend close with recorded limitation.**
> Contract `software-fitness-portability/1.0` via `framework/tools/portable.py` (`discover`/`evaluate`/`retrieve`/`request`, JSON-in/JSON-out, Python stdlib, no network/credentials, existing `fitness.py` commands unchanged). Developer workflow (`docs/portability/developer-workflow.sh`) and external-agent caller (`docs/portability/external-agent-demo.sh`, no framework imports, token env vars scrubbed) both evaluated pinned revision `f301c52…` under `baseline.p0.software-fitness@0.1.0` with identical findings signature `sha256:6c4b99f0…`, statuses, 569 evidence items, and complete provenance; report `framework/portability/portability-report.p0/0.1.0.json` (`sha256:bd89b28d…`) 10/10 comparability checks passed; structured errors demonstrated (`SCOPE_ERROR` 3, `MISSING_EVIDENCE` 4, `ACCESS_DENIED` 5, `EXECUTION_FAILURE` 6); GitHub Actions caller `.github/workflows/fitness-evaluate.yml` defined; approval `approval.p0.portability/0.1.0.json` (`sha256:0eca287e…`). Limitation: GitHub Actions workflow has not been executed on a GitHub-hosted runner; comparison used the standalone external-agent caller locally. Evidence pack: `docs/acceptance/p0-acceptance.md`. Recommend close.

## 6. Maintainer confirmations requested (recommended answers)

These are the remaining HITL confirmations for #26. Each is worded so "yes"
accepts the recommended answer.

❓ **Q1 — Accept P0 acceptance with recorded residual limitations**: Confirm that
AT1–AT7 and #2–#7 are satisfied for the P0 proof as evidenced in
`docs/acceptance/p0-acceptance.md`, with the limitations in §4 recorded rather
than blocking.

➡️ **Recommend: Yes.**

❓ **Q2 — Accept AT3/#4 as met (qualified) despite non-blind labeling and
branch-separation held-out protection**: Confirm that criterion-derived,
pre-frozen labels with per-case clauses and a pinned held-out branch are
sufficient P0 independence, with strict blind labeling and stronger held-out
isolation deferred to P1.

➡️ **Recommend: Yes** (record limitation; do not block P0).

❓ **Q3 — Accept the synthetic finding scenario as P0 evidence for AT6/R7**:
Confirm that the synthetic snippet demonstrating a real v0.1.0 defect, the
authorized naming v0.1.1 revision, added regression case, retained v0.1.0, and
unchanged held-out/thresholds satisfies the P0 governance demonstration.

➡️ **Recommend: Yes** (record limitation).

❓ **Q4 — Accept the standalone external-agent caller as satisfying AT7's
external workflow while the GitHub Actions workflow remains unexecuted on
GitHub runners**: Confirm AT7/#7 is met with the local standalone external
caller plus the committed CI workflow, and that the unexecuted GitHub-runner
path is a recorded limitation.

➡️ **Recommend: Yes** (or, if you prefer, require one `workflow_dispatch` run
before closing #7 — note this requires GitHub Actions access from the repo).

❓ **Q5 — Approve closing #2–#7 with the drafted evidence comments and closing
#26 after this confirmation**: Confirm the draft update texts in §5 may be
posted and the six requirement issues closed, and #26 closed with the draft
resolution in §7.

➡️ **Recommend: Yes.**

❓ **Q6 — Approve the minor follow-up fixes noted in §4 without blocking P0**:
(optional) fix the stale policy hash in `docs/governance/README.md`
(`ca3dd403…` → `d59bcc63…`) and, if desired, record a P1 follow-up for blind
labeling / stronger held-out isolation / multidimensional assessment.

➡️ **Recommend: Yes** (docs-only follow-up; non-blocking).

## 7. Draft resolution for #26 (pending maintainer confirmation)

> **P0 acceptance confirmed against Epic #1 AT1–AT7.**
> Evidence pack: `docs/acceptance/p0-acceptance.md` on branch `acceptance/p0`
> (docs-only; no protected criteria/evaluators/thresholds/held-out/baseline/
> verification/portability artifacts changed).
> Verdicts: AT1 met, AT2 met, AT3 met (qualified — labeler non-blind, held-out
> branch separation), AT4 met, AT5 met, AT6 met (qualified — synthetic finding
> scenario, CI guard workflow not executed on GitHub runners, held-out not
> access-controlled), AT7 met (qualified — CI workflow defined but not executed
> on GitHub runners). Requirements: #2 met, #3 met, #4 met (qualified), #5 met,
> #6 met (qualified), #7 met (qualified); R1–R9 mapped with R4/R6/R7/R8
> qualified.
> Verification re-run: `validate.py` PASS; `content_hash.py check` consistent;
> 84 tests OK; evaluator validation harness with held-out checkout 76 cases
> agreement 1.0 / FP 0 / FN 0 / repeatability 1.0 / `all_required_passed=true`
> (revision config 77 cases agreement 1.0); baseline repeat runs variability
> spread 0 and exact artifact reproduction with recorded command; protection
> guard OK on main and REJECTED on yardstick-lower-thresholds; developer and
> external-agent portability demos identical findings signature
> `sha256:6c4b99f0…`; report builder deterministic; `check_protection.py
> --base main --head acceptance/p0` OK.
> Residual limitations recorded in §4 (non-blind labeler, held-out branch
> separation not access control, synthetic finding scenario, Python-only
> evaluators/rubrics, finite labeled cases, CI workflows not executed on GitHub
> runners, baseline command-metadata sensitivity, minor governance README hash
> drift, single dimension/repository).
> Maintainer confirmed: (Q1) P0 acceptance with recorded limitations; (Q2)
> AT3/#4 qualified acceptance; (Q3) synthetic finding scenario accepted; (Q4)
> standalone external-agent caller accepted for AT7; (Q5) close #2–#7 with
> drafted evidence comments and close #26; (Q6) optional non-blocking doc
> follow-up.
> Recommend closing #2, #3, #4, #5, #6, #7 with the evidence comments in §5,
> and closing #26. P1 (#8–#15) graduates next.
