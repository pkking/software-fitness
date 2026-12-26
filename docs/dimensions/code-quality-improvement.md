# Verified P1 code-quality improvement (ticket #37)

**Requirement:** [#11 Code quality](https://github.com/pkking/software-fitness/issues/11) (Epic [#1](https://github.com/pkking/software-fitness/issues/1) P1), acceptance bullet 5
**Ticket:** [#37 Demonstrate a verified P1 code-quality improvement without over-fragmentation or metric gaming (P1)](https://github.com/pkking/software-fitness/issues/37) (`wayfinder:task`, AFK)
**Verification branch:** `p1/improve-code-quality` (base `main` `744e8d9f00bbf7b06bbe41c301e40968f9ccdaf4d22a10fef06b184c199a45be`)
**Candidate branch:** `candidate/p1-code-quality-improvement` @ `35655786bc57ebe3ba998e00efce31bbd1c4a9a632bda8b432dfc83bbcf69cea` (external proposer; unmerged)
**Baseline artifact:** `baseline.p1.code-quality@0.1.0` (`sha256:829532acabc1363b3ddc6c376fda04f19dbe1cc46264f61e75b0f3523e985cdd`)
**Verification report:** `verification.p1.code-quality-improvement@0.1.0` (`sha256:5beef3b728d23a9e1e5da1ffb90d95b4c2667c0e1d85af904d24a8c25e3b946e`)
**Approval record:** `approval.p1.code-quality-improvement@0.1.0`

This document records a real confirmed P1 code-quality weakness, the bounded
external-proposer candidate that addresses it, the identical-condition
baseline/candidate comparison, the regression and validation evidence, and the
explicit anti-gaming analysis. Adoption remains under maintainer control; the
candidate branch is pushed unmerged.

## 1. Confirmed weakness (baseline `main` `744e8d9`)

Assessed with the active approved code-quality evaluator set pinned in
`baseline.p1.code-quality@0.1.0`: the three P1 criteria
(`criterion.code-quality.error-handling.explicit@0.1.0`,
`criterion.code-quality.classes.small-cohesive@0.1.0`,
`criterion.code-quality.boy-scout.improvement@0.1.0`) plus the six P0
code-quality criteria (active approved evaluator versions: naming v0.1.1,
small-functions v0.3.0, duplication v0.1.0, do-one-thing v0.1.0, intent
v0.1.0, comments v0.1.0).

`docs/usability/measure_task_scenario.py` is in scope and contains a cluster of
confirmed findings across P1 and P0 criteria:

- **P1 explicit error handling** (`criterion.code-quality.error-handling.explicit`):
  eight exception handlers in `run_baseline` and `run_candidate` catch
  `json.JSONDecodeError` and only assign a fallback variable
  (`docs/usability/measure_task_scenario.py:94-95, 137-139, 174-176, 209-210,
  253-255, 296-298, 339-341, 375-377`). The evaluator reports 8 of the
  repository's 16 swallowed-handler violations in this single file.
- **P0 small functions** (`criterion.code-quality.complexity.small-functions`):
  `run_baseline` (lines 79-226, 61 statements / 148 lines / nesting 2),
  `run_candidate` (lines 229-388, 51 statements / 160 lines / nesting 1), and
  `main` (lines 442-554, 30 statements / 113 lines / nesting 3) exceed the
  approved limits (statements <= 25, lines <= 40, nesting <= 3).
- **P0 do one thing** (`criterion.code-quality.functions.do-one-thing`):
  `_extract_revision` (lines 60-71), `run_baseline`, `run_candidate`, and
  `main` combine compute/decision logic with distinct side effects.
- **P0 duplication** (`criterion.code-quality.duplication.avoid-repetition`):
  repeated JSON-parsing and task-record blocks contribute to the file's
  duplicate groups; repository total is 154 duplicate groups.
- **P0 naming** (`criterion.code-quality.naming.intention-revealing`): the
  context variable `tmp` at line 468 is a placeholder-name violation.
- **P1 class cohesion** (`criterion.code-quality.classes.small-cohesive`): the
  changed file defines no classes; repository class findings (15 of 35 classes
  over limits, all in evaluator implementations) are unchanged.

## 2. Candidate change and design rationale

Candidate `candidate/p1-code-quality-improvement` changes one file,
`docs/usability/measure_task_scenario.py` (+308 / -285 lines), authored and
committed as `External Proposer <external-proposer@example.invalid>` on top of
`main` `744e8d9`. It is not merged.

Design:

1. **Explicit JSON error result instead of eight swallowed handlers.** A shared
   `_parse_json(stdout)` returns an explicit `(payload, error_message)` result;
   callers branch on the explicit result and preserve their documented failure
   details. `_run_json(command)` combines the repeated run-and-parse pair.
   Malformed JSON is now an explicit, structured outcome instead of an
   implicitly swallowed exception, while valid-run output stays unchanged.
2. **Task-scoped decomposition along existing scenario boundaries.** The four
   scenario tasks (discover, evaluate, retrieve, structured_error) become
   cohesive helpers for each workflow (`_baseline_*_task`, `_candidate_*_task`)
   with shared `_task_record` and `_total_command_chars` helpers. `run_baseline`,
   `run_candidate`, and `main` remain thin orchestrators.
3. **Separate I/O from computation where it was mixed.** Archive extraction is
   isolated in `_extract_archive`, directory preparation in `_ensure_dir`, and
   output writing/printing in `_write_record`; `_extract_revision` and `main`
   keep their responsibilities. `_build_record` composes module constants
   `SCENARIO_SECTION` and `LIMITATIONS` with `_comparison_summary`.
4. **Clearer naming.** The temporary workspace context variable `tmp` is
   renamed to `workspace`.

The candidate preserves the scenario's observable contract: task success
counts, steps, errors, detail strings, command characters, comparison values,
JSON schema/fields, and CLI arguments are unchanged for valid runs. A three-run
differential check of the baseline and candidate scripts on pinned revision
`f301c52` produced identical deterministic output (all fields except wall-clock
timings) in 3/3 runs.

## 3. Verification method and results

Verification used the shared verification runtime extended minimally for P1
code-quality metrics (error-handling swallowed/sentinel counts and class
violation counts) and a code-quality-scoped baseline builder
(`framework/runtime/code_quality_verification.py`). Both baseline and candidate
were extracted with `git archive` from their pinned commits and evaluated with
the identical 9 approved code-quality evaluator manifests, scope, environment,
budget, and 3 repeat runs. The comparison target is
`docs/usability/measure_task_scenario.py:79-226` `run_baseline` under
`criterion.code-quality.complexity.small-functions`.

Repeat stability: 3/3 repeats per side, finding-signature mismatch spread 0
(`stable: true`).

### Benefit (identical evaluators and conditions)

| Criterion | Metric | Baseline | Candidate | Delta / direction |
|---|---|---|---|---|
| P1 error-handling | swallowed exception handlers | 16 | 8 | -8 improved (all 8 in changed file removed) |
| P1 error-handling | sentinel returns | 0 | 0 | unchanged |
| P0 small-functions | violating functions | 86 | 83 | -3 improved (0 new) |
| P0 small-functions | target `run_baseline` | 61 stmts / 148 lines / nesting 2 (exceeds) | 8 stmts / 13 lines / nesting 0 (within limits) | compliant after |
| P0 do-one-thing | violation candidates | 35 | 31 | -4 improved (0 new) |
| P0 duplication | duplicate groups | 154 | 150 | -4 improved (0 new shapes) |
| P0 naming | violation candidates | 9 | 8 | -1 improved (0 new) |
| P1 classes | violating classes | 15 of 35 | 15 of 35 | unchanged |
| P0 intent | violation candidates | 0 | 0 | unchanged |
| P0 comments | outcome | not-evaluated | not-evaluated | unchanged (context-required gate upheld) |
| P0 boy-scout | outcome | not-evaluated | not-evaluated | unchanged (context-required gate upheld) |

The report records `benefit.verified: true` and no adverse effects
(`adverse_effects: []`).

### Regression checks (all passed)

- **Full test suite:** candidate revision in a detached git worktree, 194 tests
  run, `OK` (exit 0). (The verification runtime was minimally updated to run the
  suite in a detached git worktree so tests that inspect git history are not
  falsely failed by a bare `git archive` tree lacking `.git`.)
- **Validator behavior differential:** 7/7 cases (valid baseline artifacts plus
  six mutated invalid-artifact cases) match baseline validator exit codes and
  error output.
- **Hash chain:** candidate tree `content_hash.py check` consistent.
- **Evaluator parity:** 9 baseline-pinned approved evaluator manifests match
  the baseline `evaluator_set` exactly (9 criteria).
- **Yardstick immutability:** candidate changes no approved yardstick artifact
  path (`yardstick_modified: false`).
- **Mandatory gates:** all 4 baseline mandatory gates upheld (context-sensitive
  criterion remains not-evaluated, no aggregate score, held-out/threshold
  controls unchanged).
- **Protection guard on candidate diff:** `YARDSTICK PROTECTION: OK` — the
  candidate modifies only unprotected `docs/**` within the external-proposer
  scope; guard violations are empty.
- **Behavior differential:** 3/3 baseline-vs-candidate scenario runs identical
  on all deterministic fields (timing fields excluded).

### Adverse effects, cost, uncertainty

- **Adverse effects:** none observed. Criterion statuses are unchanged; no new
  violation locations or duplicate shapes were introduced. Evidence-count and
  function-count growth (small-functions 462 -> 481 functions; do-one-thing
  evidence 463 -> 482) reflects the added cohesive helpers receiving per-function
  evidence items, not new findings.
- **Cost:** 1 file changed, +308/-285 lines; observed local wall clock per
  extraction + full evaluator repeat 2.9144 s baseline vs 2.8769 s candidate
  (mean of candidate repeats; stdlib-only, no network, no monetary cost).
- **Uncertainty:** low. Deterministic evaluators and 3 stable repeats; the
  semantic P0 rubrics remain deterministic approximations rather than human
  semantic judgment, scope is hand-written Python, and regression checks cannot
  prove absence of unrelated regressions. The scenario script is an
  agent-scripted proxy with no human participants (unchanged limitation).

## 4. Over-fragmentation and metric-gaming analysis

- **Not merely splitting to hit thresholds.** The change is not a mechanical
  split of one function into many small wrappers: it removes eight real P1
  swallowed-exception handlers by introducing an explicit structured result,
  removes four duplicate short-logic blocks (duplicate groups 154 -> 150),
  removes the placeholder name `tmp`, and separates I/O from decision/compute
  logic in the changed file. The target function `run_baseline` drops from
  61/148/2 to 8/13/0 while its task semantics and metrics stay identical.
- **Cohesion along existing boundaries.** New helpers map to the four scenario
  tasks for each workflow plus shared parsing/record/command/output utilities;
  each helper is single-purpose and substantial (the task helpers are 14-35
  lines), rather than arbitrary one-line fragments. Module constants hold the
  scenario description and limitations.
- **Function-count growth is disclosed and bounded.** The changed file adds 19
  new functions while resolving all 4 pre-existing do-one-thing violations and
  all 3 small-functions violations in the file; no new violating locations
  appear. The candidate touches only one file and preserves the script's public
  CLI and output contract.
- **No metric gaming.** Thresholds, criteria, evaluator versions/hashes,
  held-out data, validation configs, baseline/assessment artifacts, and
  protected evaluator implementations are unchanged. The improvement is
  measured by the same approved evaluators on both sides; no aggregate score is
  synthesized; context-required criteria remain not-evaluated. The candidate is
  in the external-proposer `docs/**` scope and the guard passes with no
  violations.
- **No approved-artifact manipulation.** The P1 baseline and verification
  artifacts are new, schema-valid, content-hashed artifacts pinned by a
  non-author maintainer approval record; existing P0/P1 criteria, evaluators,
  thresholds, held-out pins, baselines, verification reports, portability,
  validation, and assessment artifacts are untouched.

## 5. Validation and reproduction

Committed artifacts:

- `framework/baselines/baseline.p1.code-quality/0.1.0.json` and
  `framework/runs/run.p1.code-quality-baseline.repeat-{1,2,3}/0.1.0.json`
- `framework/runs/run.p1.code-quality-improvement.repeat-{1,2,3}/0.1.0.json`
- `framework/verifications/verification.p1.code-quality-improvement/0.1.0.json`
- `framework/approvals/approval.p1.code-quality-improvement/0.1.0.json`
- `framework/tests/test_code_quality_improvement.py`

Commands:

```bash
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1-code-quality.json \
  --heldout-dir /path/to/heldout/p1-code-quality/checkout --format text

# Reproduce the P1 baseline and candidate comparison
python3 -m framework.runtime.code_quality_verification build-baseline \
  --repo . --revision 744e8d9f00bbf7b06bbe41c301e40968f9ccdaf4d22a10fef06b184c199a45be \
  --repeats 3 --baseline-status approved --write
python3 -m framework.runtime.code_quality_verification compare \
  --repo . --candidate-branch candidate/p1-code-quality-improvement \
  --candidate-revision 35655786bc57ebe3ba998e00efce31bbd1c4a9a632bda8b432dfc83bbcf69cea \
  --report-id verification.p1.code-quality-improvement \
  --baseline-id baseline.p1.code-quality --repeats 3 \
  --target-criterion criterion.code-quality.complexity.small-functions \
  --target-location docs/usability/measure_task_scenario.py:79-226 \
  --target-rel-path docs/usability/measure_task_scenario.py \
  --target-function run_baseline --write
```

## 6. Limitations and recommendation

Limitations:

- The candidate improves violation counts within two criteria that remain
  `failed` repository-wide (16 -> 8 swallowed handlers; 86 -> 83 small-function
  violations; 154 -> 150 duplicate groups). It does not claim repository-wide
  criterion compliance.
- The changed file is a measurement script under `docs/**`; its behavior is
  verified by deterministic differential runs on the pinned scenario plus the
  repository test suite, not by a new human usability study.
- Semantic P0 rubrics are deterministic approximations; held-out validation is
  branch-separated with hash pinning, not access control.
- The verification runtime changes (`framework/runtime/verification.py`,
  `framework/runtime/code_quality_verification.py`) are non-protected runtime
  additions/changes documented in the approval record; no protected tooling was
  modified.

Recommendation: **accept the candidate for maintainer review/adoption**
(verification report outcome `accept`, conditional on maintainer approval and
re-verification of any new revision). The candidate branch stays unmerged; the
ticket remains open for supervisor adoption/closure.
