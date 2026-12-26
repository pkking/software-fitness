# P1 cross-project reuse and maintainer-feedback improvement loop (#34)

**Ticket:** [pkking/software-fitness#34](https://github.com/pkking/software-fitness/issues/34) (AFK wayfinder task)
**Branch:** `p1/reuse` (base `main` `2d609c4`; artifact commit `c2143150129647a02363c18cbf43d872720249dc297f9b94589e25ba5f012aca`)
**Held-out branch:** `heldout/p1-reuse` (pushed, never merged; commit `42e89913954c3eb55db12ed58360107e578585fc56ebe7e520e64f7276285ce4`)
**Serves:** requirement #9 / Epic #1 P1 (AT10, AT11), reusing P0 framework contracts, governance, and portability.

## 1. Second repository and authorization

| Field | Value |
|---|---|
| Repository | `pkking/workflows` (public) |
| Pinned revision | `24a9c0a04e9d056197737f372c2f104f0ec9b4c1` (`main`) |
| License | MIT (`pkking/workflows/LICENSE`) |
| Authorization | Public repository owned by `pkking`, maintainer of `pkking/software-fitness`; MIT license permits read-only assessment at the pinned commit. No source is copied into `pkking/software-fitness`; only derived metrics and file:line evidence are recorded. |
| In-scope Python | `yt-obsidian/src/**/*.py`, `repo-distiller/src/**/*.py`, `ci-effective-report/*.py`, `pm-dashboard/*.py` (30 projected files, 335 functions) |
| Excluded | hidden copied skill scripts (`.agents/**`, `ci-effective-report/.agents/**`), tests/fixtures, docs/config |

## 2. Explicit adaptation with preserved lineage

Adaptation record:
`framework/validation/adaptations/adaptation.p1.small-functions-workflows/0.1.0.json`
(`adaptation.p1.small-functions-workflows@0.1.0`,
`sha256:3602c393fbc14d3bbc85c3bb27ca29552f4d90911dadd89bc7b1c3e32a4040ac`).

| Element | Decision | Lineage / hash |
|---|---|---|
| Criterion | **Preserved unchanged** | `criterion.code-quality.complexity.small-functions@0.1.0` — `sha256:9605aeb5e5e33bfe48387b1bcb92882ffa5c20594bcc9d198d0775c48fb144ab` |
| Evaluator | **Reused unchanged** (v0.1.0) for adaptation validation | `evaluator.code-quality.complexity.small-functions.ast@0.1.0` — `sha256:5681bc794f32aca937606bf21cf4ce54a3829c88a0d20295d7f3d6a3ce9877b6` |
| Thresholds | **Preserved unchanged** (`<=25` statements, `<=40` lines, nesting `<=3`; `changed: false`) | `preserved.thresholds` in adaptation record; `adaptations.threshold_changes: []` |
| Definitions / outcome enum | **Preserved unchanged** | `definitions_preserved: true`, `outcome_enum_preserved: true` |
| Stack | **Not adapted** (Python target, Python 3 stdlib runtime) | `adaptations.stack` |
| Scope | **Adapted**: explicit in-scope roots; excludes hidden copied skill scripts/tests/docs/config | `adaptations.scope` (operationalized by `git archive` + path projection; no source modified) |
| Exceptions | **Adapted**: one project exception record for `repo-distiller/src/repo_distiller/ast_parser.py::PythonExtractor._extract_apis` (`exception.legacy-approved`, owner, review date, justification) | `adaptations.exceptions`, `docs/reuse/workflows-exception-config.json` |

Lineage is preserved by content hash: the adaptation record pins the exact
criterion/evaluator refs, versions, and hashes; evaluator revision v0.3.0 also
keeps the criterion ref/version/hash identical and declares
`lineage.supersedes = evaluator.code-quality.complexity.small-functions.ast@0.1.0`.

## 3. Independent validation of the adaptation

Public adapted case set:
`framework/validation/cases/criterion.code-quality.complexity.small-functions.workflows/0.1.0.json`
(`cases.public.small-functions.workflows@0.1.0`,
`sha256:a17ded31f46c913fea4f5a7fb49812abc2d2c54ea7be846610f312731c059116`) —
8 labeled cases (compliant 2, violating 3, ambiguous 1, out-of-scope 2).

Held-out split: branch `heldout/p1-reuse` (never merged), manifest
`framework/validation/heldout/manifest.p1.reuse.json`
(`heldout.p1.reuse@0.1.0`, pinned hash
`sha256:72b743bb78b47c5a5e785554e99420c375c1c8a0edaeb1309d84f9c24cf12b8f`) —
24 cases = 5 unchanged P0 held-out case sets (20 cases) + adapted held-out
`cases.heldout.small-functions.workflows` v0.1.0 (4 cases: compliant qualified
method exception, violating unqualified sibling, ambiguous partial parse,
out-of-scope docs-only). Missing or hash-mismatched held-out data is
`unavailable`, never a pass.

Both configs (`validation.config.p1-reuse@0.1.0`
`sha256:1db76c69cccbfb5ba0e2e90140770511fba9e0fb5fcb9e17a5456888c83e8d1f`;
`validation.config.p1-reuse@0.2.0`
`sha256:81bae760d05470083e273e8f4389171a1749586b9c521bb43c09f36bb458bb89`)
keep the P0 thresholds, public case sets, held-out pin, and the other five
evaluators identical; only the small-functions evaluator version differs.

| Report | Evaluator | Status | Public | Held-out | Overall | Thresholds |
|---|---|---|---|---|---|---|
| `report.p1.adaptation@0.1.0` (`sha256:fc37c9a2e775aa1027f52cd6f38a545085faa433339a54cca5c91191385f0b51`) | small-functions v0.1.0 | failed | 8 cases, agreement 0.875, FP 1, FN 0 | 4 cases, agreement 0.75, FP 1, FN 0 | 76 cases, agreement 0.973684, FP 2, FN 0, repeatability 1.0 | `all_required_passed: false` |
| `report.p1.feedback@0.1.0` (`sha256:83c9d840d1e71a62fd83448900f729d9a7bb2c9ee1cffb2a9eaa4ccf0e953cd8`) | small-functions v0.3.0 | completed | 8 cases, agreement 1.0, FP 0, FN 0 | 4 cases, agreement 1.0, FP 0, FN 0 | 76 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0 | `all_required_passed: true` |

Limitations of the adaptation validation: only one criterion/evaluator is
adapted; cases are finite hand-authored snippets; the AFK labeler had
repository access; branch separation is not access control; scope projection
is an explicit documented step outside the evaluator runtime.

## 4. Maintainer-feedback improvement loop

Confirmed defect:
`docs/reuse/finding.small-functions-exception-scope.md`.
During adaptation validation, evaluator v0.1.0 ignored an approved exception
record scoped to a qualified method (`path::Class.method`) and returned
`failed` for a function covered by `exception.legacy-approved` (false positive
against `criterion.definitions.compliance`). The defect is real in v0.1.0
(`_exception_for` matched only `path::simple-name`); same-named methods in
`pkking/workflows` `repo-distiller/src/repo_distiller/ast_parser.py` exposed it.

Revision: `evaluator.code-quality.complexity.small-functions.ast@0.3.0`
(`sha256:1bcb275622f57f0238862e9691d97f8d29b1b2439c585d408154c883f5b11881`,
`framework/evaluators/evaluator.code-quality.complexity.small-functions.ast/0.3.0.json`),
approved by `framework/approvals/approval.p1.small-functions-qualified-exception/0.1.0.json`
(`sha256:eae83fe6716308a1d1fff19fdb2acd567a1dab31d1f170c35708ec7d62153387`),
`previous_version` = small-functions v0.1.0. v0.3.0 adds version-gated
qualified scope matching (`path::Class.method`, `path::outer.inner`) and
preserves unqualified `path::name` matching and v0.1.0 semantics.

Comparison under unchanged test conditions (same public + held-out case sets,
same thresholds, same harness, both versions run explicitly):

| Version | Public agreement / FP / FN | Held-out agreement / FP / FN | Overall agreement / FP / FN / repeatability |
|---|---|---|---|
| v0.1.0 (preceding approved) | 0.875 / 1 / 0 | 0.75 / 1 / 0 | 0.973684 / 2 / 0 / 1.0 |
| v0.3.0 (approved revision) | 1.0 / 0 / 0 | 1.0 / 0 / 0 | 1.0 / 0 / 0 / 1.0 |

The sibling-method violating case still fails on v0.3.0 (only the recorded
qualified method is covered; the other same-named method still reports
`EXCEEDS LIMITS`), so the fix improves detection without over-exempting.
Prior version v0.1.0 is retained and remains approved; rejected overfit
candidate v0.2.0 remains `status: candidate`; prior validation config/report
artifacts remain retained for comparison.

## 5. Benefit to a subsequent assessment without weakening mandatory gates

Subsequent assessment of `pkking/workflows@24a9c0a04e9d056197737f372c2f104f0ec9b4c1`
with the documented scope projection and approved qualified exception config
(same target, same scope, same exception config; only the approved evaluator
revision changed):

| Run | Evaluator | Outcome | Functions checked | Violating functions | Exception-covered | Evidence items |
|---|---|---|---:|---:|---:|---:|
| Before | v0.1.0 | failed | 335 | 102 | 0 | 335 |
| After | v0.3.0 | failed | 335 | 101 | 1 | 335 |

Concrete benefit: the confirmed false positive at
`repo-distiller/src/repo_distiller/ast_parser.py:94-129`
(`PythonExtractor._extract_apis`) is now reported as covered by the approved
`exception.legacy-approved` record instead of `EXCEEDS LIMITS`. All other 101
violations remain detected, including the same-named sibling methods at
`ast_parser.py:185-206` and `ast_parser.py:312-372`. Full result evidence:
`docs/reuse/evidence/workflows-small-functions-v0.1.0.json` and
`docs/reuse/evidence/workflows-small-functions-v0.3.0.json`.

Mandatory gates remain intact: approved thresholds unchanged
(`change_control: approval-required`), held-out split still required with
pinned manifest hash and `unavailable` on mismatch, context-sensitive
criterion still never emits passed/failed, no aggregate score is synthesized,
and P0 criteria/baseline/verification/portability artifacts are unchanged.
`framework/runtime/verification.py` now loads the baseline-pinned approved
evaluator set when comparing candidates against an approved baseline, so
approving a newer evaluator revision does not break baseline self-comparison
or mix evaluator revisions into candidate comparisons.

## 6. Governance, protected data, retention, and limitations

Approval records (non-author maintainer `pkking`, `not_author_of` new ids,
review ref `pkking/software-fitness#34`):

- `framework/approvals/approval.p1.reuse-adaptation/0.1.0.json`
  (`sha256:d0fb35611a1a579e5a098e2415d4ca6d66e2f4d423c96b4a83761ed8c2b15984`)
  pins the adaptation record, adapted public case set, config v0.1.0, and
  adaptation report.
- `framework/approvals/approval.p1.small-functions-qualified-exception/0.1.0.json`
  (`sha256:eae83fe6716308a1d1fff19fdb2acd567a1dab31d1f170c35708ec7d62153387`)
  pins evaluator v0.3.0, config v0.2.0, feedback report, and
  `previous_version` v0.1.0.

Protected data handling: adapted held-out cases live only on branch
`heldout/p1-reuse` (never merged); main pins only the manifest hash. No
private repository data, credentials, or copyrighted source/book text are
stored; only derived metrics and file:line evidence from the public MIT
repository are recorded. Existing P0 criteria, evaluators, thresholds,
held-out P0 split, baseline, verification, and portability artifacts are
unchanged.

Prior-version retention: small-functions v0.1.0 remains approved at
`framework/evaluators/evaluator.code-quality.complexity.small-functions.ast/0.1.0.json`;
v0.2.0 rejected overfit candidate is retained; v0.3.0 is active approved.
Version-gated runtime behavior reproduces v0.1.0 results; old configs/reports
remain; approval records carry `previous_version` lineage.

Limitations: only the deterministic small-functions criterion is adapted here;
adapted cases are finite hand-authored snippets; labeler was not blind;
held-out protection is branch separation plus hash pinning, not access
control; scope projection for the second repository is explicit and outside
the evaluator runtime; unqualified `path::name` records remain backward
compatible and therefore still match by simple name (use qualified names for
same-named methods/nested functions); the workflows assessment remains failed
because of many pre-existing violations, so the benefit is one confirmed false
positive removed rather than a passing project verdict.

## 7. Verification

Commands run in worktree `/tmp/wf-ticket-34` (branch `p1/reuse`) with the
held-out checkout at `/tmp/wf-heldout-p1`:

```bash
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1-reuse.v0.2.json \
  --heldout-dir /tmp/wf-heldout-p1/framework/validation/heldout \
  --evaluators <six explicit approved id@version values> --format text
```
