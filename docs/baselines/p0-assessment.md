# P0 reproducible baseline assessment (ticket #23)

- **Baseline:** `baseline.p0.software-fitness@0.1.0` — `status: approved`
  (`sha256:079d3aa5142ae039399406a8261c54ff24f9d62842e1ebbda74bddb12189b820`)
- **Subject:** `pkking/software-fitness` at pinned revision
  `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`
  (`git-commit`, `dirty: false`; extracted with `git archive`, never the working tree)
- **Criteria:** six approved code-quality criteria v0.1.0
- **Evaluator set (active approved versions):**
  - `evaluator.code-quality.comments.context-sensitive.unsupported` v0.1.0
  - `evaluator.code-quality.complexity.small-functions.ast` v0.1.0
  - `evaluator.code-quality.duplication.avoid-repetition.rubric` v0.1.0
  - `evaluator.code-quality.functions.do-one-thing.rubric` v0.1.0
  - `evaluator.code-quality.intent.explain-in-code.rubric` v0.1.0
  - `evaluator.code-quality.naming.intention-revealing.rubric` v0.1.1
- **Environment:** Python 3.15.3, Linux x86_64, stdlib-only runtime, network
  disabled, no external model provider.
- **Scope:** hand-written Python source under `framework/**` at the pinned
  revision (20 files: `framework/runtime/**` and `framework/tools/**`).
  Excluded: `framework/tests/**`, `framework/evaluators/fixtures/**`,
  generated/vendored code, test files and snapshots, configuration and
  documentation files.
- **Budget:** 300 s wall-clock cap per repeat run, no monetary cost, no token
  budget (`max_cost: null`, `max_tokens: null`); observed wall-clock well under
  1 s per repeat in this environment.

## Repeat runs and variability

| Run ID | Version | Content hash |
|---|---|---|
| `run.p0.software-fitness.repeat-1` | `0.1.0` | `sha256:0a7fd1f421ec477ddd91649deda48952625d1c721092e991f3eba9ae9273275d` |
| `run.p0.software-fitness.repeat-2` | `0.1.0` | `sha256:0c4c44e478cdf3bbbfae9e6494ba0a99d5ff1f2d6e23a093f6a722bf0706f2a4` |
| `run.p0.software-fitness.repeat-3` | `0.1.0` | `sha256:ec433fc1c880a123cf5c2f412888ad6e2d208f4e18008937d6af673b17778d9b` |

Variability metric `repeat_run_finding_signature_mismatches`: min 0, max 0,
spread 0, `stable: true` (identical per-criterion outcomes, evidence counts,
and evidence locations across all three repeat runs). Run artifact hashes
differ only because each run records its repeat index in
`evaluation_conditions.environment.repeat_index`; findings are identical.

## Findings summary (all three repeat runs identical)

| Criterion | Status | Evidence items | Notes |
|---|---|---:|---|
| `criterion.code-quality.comments.context-sensitive` | `not-evaluated` | 19 | Context-required; 18 comments located across 20 files; never passed/failed |
| `criterion.code-quality.complexity.small-functions` | `failed` | 163 | 27 of 163 functions exceed approved limits |
| `criterion.code-quality.duplication.avoid-repetition` | `failed` | 128 | 30 duplicate candidate groups meet approved thresholds |
| `criterion.code-quality.functions.do-one-thing` | `failed` | 164 | 12 mixed-responsibility candidates; 52 additional human-review candidates |
| `criterion.code-quality.intent.explain-in-code` | `passed` | 7 | 23 comments checked; 0 what-comment violations |
| `criterion.code-quality.naming.intention-revealing` | `failed` | 88 | 1 placeholder-name violation (`tmp`); 45 insufficient-evidence candidates; 41 declared exceptions |

Explicit statuses in this run: `passed` (1), `failed` (4), `not-evaluated` (1).
No criterion in this repository is `not-applicable` or `unavailable`, but the
status vocabulary is preserved and the evaluators route unsupported/non-Python
targets to `unavailable` and no-source targets to `not-applicable`.

## Coverage gaps exposed (not filled with a score)

- `criterion.code-quality.comments.context-sensitive` is not evaluated from
  code alone: author intent, external constraints, and reviewer judgment are
  required; the finding is `not-evaluated`, never a pass.
- P0 reference evaluators are Python-only. Non-Python source in scope would be
  `unavailable`; this repository's in-scope source is all Python.
- Semantic criteria (`naming`, `do-one-thing`, `duplication`, `intent`) use
  deterministic P0 rubrics, not a human semantic model; their uncertainty is
  reported as `medium` (and `high` for context-sensitive).
- Thresholds are project-chosen and approval-required; no source authority is
  claimed for any number.

## Reproduce

```bash
# 1. Run the pinned-revision assessment 3 times and write run/baseline artifacts
python3 framework/tools/fitness.py baseline \
  --repo . \
  --revision f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4 \
  --repeats 3 --baseline-status approved --write

# 2. Verify schemas and the canonical hash chain
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check

# 3. Run tests
python3 -m unittest discover -s framework/tests

# 4. Verify yardstick protection for this branch
python3 framework/tools/check_protection.py --base main --head baseline/p0
```

Improvement opportunity for #24: `docs/baselines/p0-opportunities.md`.
