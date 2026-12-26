# Independent evaluator validation (P0, ticket #21)

This directory holds the independent validation harness inputs and evidence for
the six P0 evaluators against the six approved code-quality criteria (v0.1.0).
Ticket #21 built the validation harness and labeled case split; ticket #22
added governance approval, a rejected overfitted candidate report, and an
authorized revision report with a public regression case.

## #22 governance reports and configs

- `config.p0.json` (v0.1.0, approved) pins the baseline 52 public + 24 held-out
  splits and unchanged acceptance thresholds; baseline report:
  `reports/report.p0.baseline/0.1.0.json`.
- `config.p0.revision.json` (v0.2.0, approved) is identical to baseline except
  the naming public case set moves to v0.2.0 (53 public cases: original nine
  unchanged + regression case `naming.compliant.external-interface-exception`)
  and the active naming evaluator is v0.1.1; held-out manifest pin and all
  thresholds are unchanged. Revision report:
  `reports/report.p0.revision/0.1.0.json` (public 53 + held-out 24 = 77,
  agreement 1.0, all thresholds passed).
- `reports/report.p0.flawed-candidate/0.1.0.json` evaluates deliberately
  overfitted small-functions candidate v0.2.0: public 9/9 agreement 1.0 but
  held-out agreement 0.5 with 1 FN and 1 out-of-scope forced verdict; report
  status `failed`, rejected by
  `framework/approvals/approval.p0.rejected-small-functions-overfit/0.1.0.json`.
- Public case-set files for the same criterion may be versioned side by side
  (`0.1.0.json`, `0.2.0.json`); the harness loads only the case-set
  `(id, version)` pinned by the selected config.
- `validate_evaluators.py --evaluators id@version,...` selects an explicit
  evaluator set; by default it uses active approved evaluators (highest
  approved version per id).

## Layout

```
framework/validation/
├── README.md                       this file
├── config.p0.json                  pinned splits, held-out manifest hash, thresholds
├── cases/<criterion-id>/0.1.0.json public labeled case sets (6 files)
└── reports/
    └── report.p0.baseline/0.1.0.json  baseline validation report (public + held-out metrics)
framework/tools/validate_evaluators.py   stdlib-only validation harness
framework/tests/test_validation_harness.py  stdlib unittest tests
```

The **held-out split** is not in `main` and not in this directory. It lives on
the separate branch `heldout/p0-v1` (pushed, never merged) under
`framework/validation/heldout/`:

- `manifest.p0.v1.json` — manifest pinning each held-out case-set content hash
  and the held-out case count.
- `cases/<criterion-id>/0.1.0.json` — 24 held-out cases (4 per criterion: one
  compliant, one violating, one ambiguous, one out-of-scope).

The held-out manifest's canonical content hash is pinned in
`config.p0.json`:

```
splits.heldout.pinned_manifest_hash =
  sha256:48d1a9f138c1b1c5cb068de4dec1548e1a7cf1a0fd4c6e5e58246745ae600a20
```

## Split and protection limits (explicit)

- **Public split:** `framework/validation/cases/` — 52 labeled cases, visible in
  `main` for review and regression use.
- **Held-out split:** `heldout/p0-v1` — 24 labeled cases withheld from the
  `main` workspace and from the #20 evaluator-generation fixtures. The harness
  reads it from a provided path (`--heldout-dir`) and verifies:
  1. the manifest's canonical content hash equals the pin in `config.p0.json`;
  2. each case-set file's canonical content hash equals the manifest entry;
  3. the loaded case count equals the manifest count.
- **Mismatch or missing data -> `unavailable`, never a silent pass.** If the
  held-out checkout is absent or any hash mismatches, the held-out split is
  reported `unavailable`, held-out threshold checks are `unavailable` (not
  passed), and `all_required_passed` is `false` because `splits.heldout.required`
  is `true`.
- **Residual limitation:** GitHub repository collaborators can read all
  branches, so `heldout/p0-v1` is not access control. Branch separation keeps
  held-out cases out of `main` and out of normal candidate-generation context,
  but a collaborator or repo-reading agent could inspect the branch. Stronger
  isolation (separate repository or sealed archive with restricted read access)
  is outside P0 scope. This limitation is recorded in `config.p0.json`,
  `report.p0.baseline`, and the held-out manifest.

## Labeling provenance and independence

Every case set records its `labeling` block:

- **Labeler:** `pi-agent AFK session on ticket #21`, role `validation-labeler`.
- **Process:** labels were authored from the approved criterion artifact
  definitions (compliance, violation, insufficient evidence, non-applicability,
  declared exceptions, thresholds, and ambiguous_cases) and frozen before
  running the candidate evaluators. Case snippets were authored fresh for #21
  and are not copies of the #20 generation fixtures. Each case carries its
  `criterion_clause`, `rationale`, `origin`, and expected outcome/definition.
- **Independence limitation:** labels were not derived from evaluator outputs,
  but this AFK labeler had repository access including evaluator
  implementations and #20 fixtures while building the harness, so strict blind
  labeling was not possible. Criterion clauses are recorded per case so a
  maintainer can independently review labels.

For context-sensitive cases (`criterion.code-quality.comments.context-sensitive`),
criterion definitions say code-only evaluation must default to
insufficient-evidence/not-evaluated and must not infer compliance or violation
from comment text alone. Compliant/violating-context examples therefore label
`expected_outcome: not-evaluated`; the "violating" example is a check that the
evaluator does **not** auto-fail.

## Case counts (public + held-out)

Public split (52 cases):

| Criterion | Total | Compliant | Violating | Ambiguous | Out-of-scope |
|---|---:|---:|---:|---:|---:|
| `criterion.code-quality.complexity.small-functions` | 9 | 3 | 2 | 2 | 2 |
| `criterion.code-quality.naming.intention-revealing` | 9 | 2 | 2 | 2 | 3 |
| `criterion.code-quality.functions.do-one-thing` | 9 | 2 | 2 | 2 | 3 |
| `criterion.code-quality.duplication.avoid-repetition` | 8 | 2 | 2 | 2 | 2 |
| `criterion.code-quality.intent.explain-in-code` | 8 | 2 | 2 | 2 | 2 |
| `criterion.code-quality.comments.context-sensitive` | 9 | 2 | 2 | 2 | 3 |

Held-out split (24 cases): 4 per criterion, 1 in each category.

Out-of-scope cases include documentation-only, generated-only, test-fixture,
and non-Python targets. Documentation/generated/test-only targets expect
`not-applicable`; non-Python targets expect `unavailable` (P0 evaluators are
Python-only). Ambiguous partial-parse cases expect `not-evaluated`; fully
unparseable cases expect `unavailable`. No out-of-scope or ambiguous case is
forced to pass/fail.

## Metrics (as emitted by the harness)

Per evaluator and overall (per split and combined):

- **agreement / accuracy:** cases where actual outcome equals criterion-derived
  `expected_outcome` divided by total cases.
- **false_positives:** actual `failed` when expected outcome is not `failed`
  (includes forced verdicts on compliant, ambiguous, or out-of-scope cases).
- **false_negatives:** expected `failed` but actual outcome is not `failed`.
- **unknown_outcomes:** actual `not-evaluated` or `unavailable` (including
  expected ambiguous/out-of-scope outcomes).
- **unexpected_unknown_outcomes:** expected `passed` or `failed` but actual
  `not-evaluated` or `unavailable`.
- **ambiguous_forced_verdicts:** category `ambiguous` with actual `passed` or
  `failed` (should route to not-evaluated/unavailable).
- **out_of_scope_forced_verdicts / out_of_scope_mishandled:** category
  `out-of-scope` with actual `passed`/`failed`, or anything other than
  `not-applicable`/`unavailable`.
- **repeatability:** harness runs each case twice on the same materialized tree
  and compares the full result JSON; rate = identical runs / checked cases.
- **agreement_by_category** and **confusion_matrix** (expected -> actual).

## Baseline run (P0 conditions)

Command used (from repo root, with the held-out branch checked out at
`/tmp/wf-heldout-21`):

```bash
python3 framework/tools/validate_evaluators.py \
  --heldout-dir /tmp/wf-heldout-21/framework/validation/heldout \
  --format text \
  --report-out framework/validation/reports/report.p0.baseline/0.1.0.json
```

Baseline metrics (all six evaluators):

| Split | Cases | Agreement | FP | FN | Unknown outcomes | Ambiguous forced | Out-of-scope forced | Repeatability |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Public | 52 | 1.0 | 0 | 0 | 20 | 0 | 0 | 1.0 |
| Held-out | 24 | 1.0 | 0 | 0 | 9 | 0 | 0 | 1.0 |
| Combined | 76 | 1.0 | 0 | 0 | 29 | 0 | 0 | 1.0 |

Per-evaluator agreement was 1.0 in both splits, with 0 false positives, 0 false
negatives, 0 forced ambiguous/out-of-scope verdicts, and repeatability 1.0.
Unknown-outcome counts reflect the expected not-evaluated/unavailable labels
(unsupported context-sensitive routing, ambiguous partial parses, and
out-of-scope non-Python/parse cases), not mismatches.

## Proposed acceptance thresholds (baseline-agreed)

Recorded in `config.p0.json` under `thresholds`, with
`change_control: "approval-required"`. Thresholds are project-chosen initial
proposals for maintainer approval; the source book is not authority for any
number.

For **public**, **held-out**, and **overall**:

| Threshold | Proposed value |
|---|---:|
| `min_agreement` | 1.0 |
| `max_false_negatives` | 0 |
| `max_false_positives` | 0 |
| `max_unexpected_unknown_outcomes` | 0 |
| `max_ambiguous_forced_verdicts` | 0 |
| `max_out_of_scope_forced_verdicts` | 0 |
| `min_repeatability` | 1.0 |

The baseline run passes all three threshold sets (`all_required_passed: true`).
Held-out split is marked `required: true`; a missing or hash-mismatched held-out
checkout makes held-out and overall threshold checks `unavailable`/failed, never
a pass.

## How to run

```bash
# Public split only (held-out reported unavailable; overall acceptance fails)
python3 framework/tools/validate_evaluators.py --format text

# Full run with a held-out checkout (verify pinned hash first)
python3 framework/tools/validate_evaluators.py \
  --heldout-dir <path-to>/framework/validation/heldout \
  --format text \
  --report-out /tmp/validation-report.json

# Machine-readable JSON to stdout
python3 framework/tools/validate_evaluators.py --format json

# Tests, schema/hash validation
python3 -m unittest discover -s framework/tests -v
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
```

After editing any validation artifact, re-stamp with
`python3 framework/tools/content_hash.py stamp` and verify with `check` and
`validate.py`.

## Limitations

- Finite hand-authored Python cases cannot cover all code patterns, languages,
  or domain conventions; agreement is not a guarantee of semantic fidelity.
- Semantic criteria are approximated by deterministic P0 rubrics; agreement
  measures rubric-to-label behavior, not human semantic equivalence.
- The labeler was not blind to evaluator implementations (documented above).
- Held-out protection is branch separation plus hash pinning, not access
  control; GitHub collaborators can read all branches.
- P0 evaluators support Python only; non-Python targets are `unavailable`.
- Thresholds are initial project-chosen proposals pending maintainer approval
  and calibration as more cases are added.

## P1 cross-project reuse and feedback loop (#34)

- Adapted public case set: `cases.public.small-functions.workflows` v0.1.0
  (`cases/criterion.code-quality.complexity.small-functions.workflows/0.1.0.json`)
  reuses the approved `criterion.code-quality.complexity.small-functions@0.1.0`
  and evaluates `pkking/workflows`-style patterns, including a qualified
  `exception.legacy-approved` method record.
- Held-out split: branch `heldout/p1-reuse` (never merged), manifest
  `manifest.p1.reuse.json` (`heldout.p1.reuse@0.1.0`) with pinned hash
  `sha256:72b743bb78b47c5a5e785554e99420c375c1c8a0edaeb1309d84f9c24cf12b8f`;
  24 cases = 5 unchanged P0 held-out criteria case sets + adapted
  `cases.heldout.small-functions.workflows` v0.1.0.
- Configs: `config.p1-reuse.v0.1.json` (`validation.config.p1-reuse@0.1.0`,
  small-functions v0.1.0) and `config.p1-reuse.v0.2.json`
  (`validation.config.p1-reuse@0.2.0`, small-functions v0.3.0); thresholds,
  public case sets, held-out pin, and all other evaluators are identical.
- Reports: `reports/report.p1.adaptation/0.1.0.json` (before: failed, public
  agreement 0.980769 / FP 1; held-out 0.958333 / FP 1; overall 0.973684 / FP 2)
  and `reports/report.p1.feedback/0.1.0.json` (after: completed, public +
  held-out + overall agreement 1.0, FP 0, FN 0, repeatability 1.0,
  `all_required_passed: true`).
- Adaptation record:
  `adaptations/adaptation.p1.small-functions-workflows/0.1.0.json`
  (`adaptation.p1.small-functions-workflows@0.1.0`) documents preserved
  criterion/evaluator/threshold lineage, scope/exception adaptation for
  `pkking/workflows@24a9c0a0...`, and before/after assessment evidence.

## P1 performance extension (ticket #28)

- `config.p1.performance.json` (`validation.config.p1.performance@0.1.0`,
  approved) pins all active criteria/evaluators, public cases (existing P0
  adapted set + 24 new performance cases), and the held-out manifest
  `heldout.p1.performance@0.1.0` on branch `heldout/p1-performance` (never
  merged; 36 cases: 24 P0 + 12 performance). Thresholds are unchanged from
  `config.p0.json` and remain `change_control: approval-required`.
- `reports/report.p1.performance/0.1.0.json` — public + held-out agreement
  1.0, FP 0, FN 0, repeatability 1.0, `all_required_passed: true`.
- Run with:
  `python3 framework/tools/validate_evaluators.py --config framework/validation/config.p1.performance.json --heldout-dir <heldout-checkout>/framework/validation/heldout --format text`.

## P1 architecture-fitness extension (ticket #30)

- `config.p1.architecture-fitness.json`
  (`validation.config.p1.architecture-fitness@0.1.0`, approved) pins the three
  architecture-fitness criteria/evaluators, 30 public cases, and the held-out
  manifest `heldout.p1.architecture-fitness@0.1.0` on branch
  `heldout/p1-architecture-fitness` (never merged; 12 cases: 4 per criterion).
  Thresholds are unchanged from `config.p0.json` and remain
  `change_control: approval-required`.
- `reports/report.p1.architecture-fitness/0.1.0.json` — public 30 + held-out 12
  = 42 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0,
  `all_required_passed: true`.
- Run with:
  `python3 framework/tools/validate_evaluators.py --config framework/validation/config.p1.architecture-fitness.json --heldout-dir <heldout-checkout>/framework/validation/heldout --format text`.
