# P0 baseline improvement opportunities (candidate-change targets for #24)

Baseline: `baseline.p0.software-fitness@0.1.0`
(`sha256:079d3aa5142ae039399406a8261c54ff24f9d62842e1ebbda74bddb12189b820`)
Pinned revision: `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`
(`pkking/software-fitness`, `main` before this branch's commits)

Evidence comes from the deterministic repeat runs
`run.p0.software-fitness.repeat-1..3@0.1.0`; all three produced identical
finding statuses, evidence counts, and evidence locations (variability spread 0).

## Confirmed opportunity 1 (primary, ready for #24): split `validate.py::main`

**Criterion:** `criterion.code-quality.complexity.small-functions` v0.1.0
(`sha256:9605aeb5e5e33bfe48387b1bcb92882ffa5c20594bcc9d198d0775c48fb144ab`)
**Status:** `failed` (27 of 163 in-scope functions exceed approved limits)

**Evidence:**
- Location: `framework/tools/validate.py:130-320` — function `main`
- Measured by `evaluator.code-quality.complexity.small-functions.ast` v0.1.0:
  `statements=122, lines=191, nesting_depth=5` against approved limits
  `statements<=25, lines<=40, nesting_depth<=3`.
- Same finding also reports `do-one-thing` mixed-responsibility evidence for
  this function (`framework/tools/validate.py:130-320`, 8 I/O side effects plus
  83 decision nodes; `run.p0.software-fitness.repeat-1`, finding
  `finding.code-quality.functions.do-one-thing`).

**Why actionable:** `main` is a single monolithic validation pipeline that
walks every JSON file, loads schemas, dispatches by artifact kind, performs
criterion/evaluator/validation-case/config/report-specific checks, and prints
the summary. The checks are independent and can be extracted without changing
the CLI behavior or any protected artifact.

**Suggested bounded improvement for #24:**
1. Extract the per-kind validation branches into small helpers (for example
   `validate_criterion`, `validate_evaluator_manifest`,
   `validate_validation_case_set`, `validate_validation_config`,
   `validate_validation_report`) in `framework/tools/validate.py`.
2. Keep `main` as parsing, dispatch, and reporting orchestration under the
   approved limits (statements <= 25, lines <= 40, nesting <= 3).
3. Re-run the pinned baseline and confirm the `validate.py::main` evidence item
   is within limits with no behavior change to `validate.py` output/exit codes.

**Acceptance check for #24:**
```bash
python3 framework/tools/fitness.py run \
  --evaluator evaluator.code-quality.complexity.small-functions.ast \
  --target . --revision <candidate-revision>
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
```

## Confirmed opportunity 2 (secondary): deduplicate evaluator `evaluate` preambles

**Criterion:** `criterion.code-quality.duplication.avoid-repetition` v0.1.0
(`sha256:87af27ad397c67c18d9af2688c23048303091dd6b90e26d65e85a87a5d8da9db`)
**Status:** `failed` (30 duplicate candidate groups meet the approved thresholds
`min_block_statements=6`, `min_occurrences=3`)

**Evidence:**
- `framework/runtime/evaluators/do_one_thing.py:183-191`,
  `framework/runtime/evaluators/explain_in_code.py:150-158`, and
  `framework/runtime/evaluators/naming.py:253-259` share identical normalized
  AST shape `shape=afe45a8e0f5186da` (6-statement blocks) in their `evaluate`
  methods. Additional repeated groups span the same three evaluators.

**Suggested bounded improvement for #24:** if #24 prefers a duplication target,
extract the shared source-loading / parse-error / evidence-preamble setup into
a small helper in `framework/runtime/evaluators/common.py` (note: this file is
under the protected `framework/runtime/evaluators/**` path, so it requires a
non-author maintainer approval record and validation evidence).

## Confirmed opportunity 3 (small, naming): rename `tmp` variable

**Criterion:** `criterion.code-quality.naming.intention-revealing` v0.1.0
(`sha256:720b3951ca77f3c4e45e11c58fbfc9d4c202ebc3382110d2befac70e49f0e6d3`)
**Status:** `failed` (1 violation, 45 insufficient-evidence candidates)

**Evidence:** `framework/tools/validate_evaluators.py:291` — context variable
`tmp` matches the explicit placeholder-name pattern and is not covered by an
approved exception.

**Suggested bounded improvement for #24:** rename `tmp` to a role-revealing
name (for example `temp_dir` / `work_dir`) in
`framework/tools/validate_evaluators.py` and re-run the baseline; note
`framework/tools/**` is protected, so the change needs a non-author approval
record.
