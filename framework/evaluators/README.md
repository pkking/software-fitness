# Candidate evaluators (P0 reference runtime)

All six v0.1.0 evaluators are **approved** under #22 (approval record
`framework/approvals/approval.p0.evaluators/0.1.0.json`) after independent
public + held-out validation (`framework/validation/reports/report.p0.baseline/0.1.0.json`).
Each evaluator has a manifest at `framework/evaluators/<id>/<version>.json`
following `framework/schemas/evaluator-manifest.schema.json` and pins the
criterion reference, version, and content hash.

Governance additions from #22:

- **Authorized revision:** `evaluator.code-quality.naming.intention-revealing.rubric`
  v0.1.1 fixes the confirmed false positive where v0.1.0 ignored approved
  exception records; v0.1.0 is retained, and v0.1.1 is approved with
  `previous_version` lineage in
  `framework/approvals/approval.p0.evaluator-revision-naming/0.1.0.json`.
- **Rejected flawed candidate:**
  `evaluator.code-quality.complexity.small-functions.ast` v0.2.0 is a
  deliberately overfitted candidate (`status: candidate`) that hardcodes public
  case fingerprints and fails held-out cases; it is rejected by
  `framework/approvals/approval.p0.rejected-small-functions-overfit/0.1.0.json`
  and is not active. See `docs/governance/finding.naming-exception-config.md`.
- **Active selection:** only `status: approved` manifests are active; where
  multiple approved versions exist, the highest version is selected by default
  (`framework/runtime/manifests.py:active_evaluator_manifests`).
- **P1 reuse feedback revision (#34):**
  `evaluator.code-quality.complexity.small-functions.ast` v0.3.0 fixes the
  confirmed false positive where v0.1.0 ignored qualified exception records
  (`path::Class.method` / `path::outer.inner`) during cross-project reuse on
  `pkking/workflows`. v0.1.0 is retained and approved for lineage, rejected
  overfit candidate v0.2.0 remains `candidate`, and v0.3.0 is the active
  approved version with `previous_version` lineage in
  `framework/approvals/approval.p1.small-functions-qualified-exception/0.1.0.json`.
  Version-gated runtime behavior preserves v0.1.0 semantics.

## Evaluator list

| Evaluator ID | Kind | Criterion (v0.1.0) | Status | Implementation |
|---|---|---|---|---|
| `evaluator.code-quality.complexity.small-functions.ast` | deterministic | `criterion.code-quality.complexity.small-functions` | approved (v0.3.0 active; v0.1.0 retained; rejected overfit v0.2.0 candidate retained) | `framework/runtime/evaluators/small_functions.py` |
| `evaluator.code-quality.naming.intention-revealing.rubric` | semantic | `criterion.code-quality.naming.intention-revealing` | approved (v0.1.1 active; v0.1.0 retained) | `framework/runtime/evaluators/naming.py` |
| `evaluator.code-quality.functions.do-one-thing.rubric` | semantic | `criterion.code-quality.functions.do-one-thing` | approved | `framework/runtime/evaluators/do_one_thing.py` |
| `evaluator.code-quality.duplication.avoid-repetition.rubric` | semantic | `criterion.code-quality.duplication.avoid-repetition` | approved | `framework/runtime/evaluators/duplication.py` |
| `evaluator.code-quality.intent.explain-in-code.rubric` | semantic | `criterion.code-quality.intent.explain-in-code` | approved | `framework/runtime/evaluators/explain_in_code.py` |
| `evaluator.code-quality.comments.context-sensitive.unsupported` | deterministic (locator + unsupported routing) | `criterion.code-quality.comments.context-sensitive` | approved | `framework/runtime/evaluators/context_sensitive.py` |

## Reference runtime (Python 3 stdlib only)

The runtime lives in `framework/runtime/` and is driven by
`framework/tools/fitness.py`. The artifact contracts are JSON in/out and
language/runtime-neutral; Python is only the reference implementation.

| Module | Role |
|---|---|
| `framework/runtime/contract.py` | result contract, outcome mapping, SARIF 2.1.0 export adapter |
| `framework/runtime/manifests.py` | manifest/criterion loading, canonical content-hash + version checks |
| `framework/runtime/target.py` | target tree discovery, pinned revision/tree hash, scope exclusions |
| `framework/runtime/runner.py` | evaluator invocation, demo runner, fixture expectations |
| `framework/runtime/evaluators/` | evaluator contract base + six candidate evaluators |

### Evaluator contract

An evaluator receives a criterion artifact (approved, with thresholds and
definitions), its own manifest, a pinned target source tree, and optional
config. It returns a JSON result:

```json
{
  "contract": "software-fitness-evaluator-result/1.0",
  "subject": {"target": "...", "revision": "...", "revision_type": "git-commit|tree-hash", "dirty": false},
  "criterion": {"ref": "...", "version": "0.1.0", "content_hash": "sha256:..."},
  "evaluator": {"ref": "...", "version": "0.1.0", "content_hash": "sha256:..."},
  "outcome": "passed | failed | not-applicable | not-evaluated | unavailable",
  "handling": {
    "criterion_definition": "compliance | violation | insufficient_evidence | non_applicability | unsupported | unavailable",
    "unsupported": false,
    "ambiguous": false,
    "notes": ["..."]
  },
  "scope": {"description": "...", "paths": ["..."], "excluded": ["..."]},
  "evidence": [{"kind": "...", "location": "...", "observed": "...", "reproduce": "..."}],
  "limitations": ["..."]
}
```

Outcome mapping to the five-value enum:

- `compliance` -> `passed`
- `violation` -> `failed`
- `non_applicability` -> `not-applicable`
- `insufficient_evidence` -> `not-evaluated` (with `ambiguous` notes)
- `unsupported` -> `not-evaluated` with `handling.unsupported: true`
- unparseable/unavailable source -> `unavailable`

Before evaluation the runtime verifies the manifest's own canonical hash, the
criterion artifact exists, its version matches, its recomputed content hash
matches the manifest reference, its status is `approved`, and the five
outcomes are declared. `framework/tools/fitness.py verify` exposes these
checks. Every result carries the criterion and evaluator refs, versions, and
content hashes so a run is reproducible.

Scope: P0 evaluators inspect hand-written Python source files at the pinned
revision and exclude test files/snapshots and vendored/generated directories.
If a target contains only non-Python source languages, the evaluators return
`unavailable` with `unsupported: true` and a limitation instead of claiming
non-applicability. If no source files exist at all, the outcome is
`not-applicable`.

## Rubrics (P0 deterministic reference implementations)

The semantic evaluators are **evidence-based rubrics** over Python AST and
tokenize output. They do not call a network or model provider; repeated runs
on the same pinned tree and criterion are deterministic. Each applies the
criterion's compliance / violation / insufficient-evidence / non-applicability
definitions and emits concrete locations plus explicit limitations.

### `complexity.small-functions` (deterministic)

Reads `max_statements_per_function`, `max_lines_per_function`, and
`max_nesting_depth_per_function` from the approved criterion (never hardcoded;
missing thresholds yield `unavailable`). Per function:

- statements: AST statement nodes in the function body, excluding nested
  def/class bodies;
- lines: `def` line through `end_lineno`;
- nesting depth: nested control-flow blocks (`if`/`for`/`while`/`try`/`with`/
  `match`), flat body = 0.

Thresholds are inclusive upper bounds. An optional `--config` file can supply
approved exception records (`{"exceptions":[{"id":"exception.legacy-approved",
"function":"path.py::name","justification":"..."}]}`); covered functions are
reported with the exception in evidence. From manifest v0.3.0, qualified
records (`path.py::Class.method` or `path.py::outer.inner`) are also matched to
scope an exception to one same-named method/nested function; unqualified
`path::name` records remain supported for backward compatibility and v0.1.0
behavior is version-gated. Parse failure yields `unavailable` (all files) or
`not-evaluated` (partial).

### `naming.intention-revealing` (semantic rubric)

Extracts declared identifiers (functions, classes, parameters, assigned names,
loop/comprehension targets, context/exception variables). Skips dunders and
conventional `self`/`cls`. Single-letter loop/comprehension targets in scopes
of <= 3 lines are covered by the declared exception. Explicit placeholder
names (`tmp`, `temp`, `foo`, `bar`, ...) and type-encoded names (`strName`,
`intCount`, ...) are violation candidates. Single-letter names outside the
exception and short consonant-only abbreviations are insufficient-evidence
candidates flagged for human review (matching the criterion's `d` parameter
ambiguous case). Any violation dominates; else any ambiguity yields
`not-evaluated`.

### `functions.do-one-thing` (semantic rubric)

Per function (nested def/class bodies analyzed separately), walks the body to
find side-effecting calls (documented I/O, persistence, rendering, network
call-name lists), decision constructs (`if`/`for`/`while`/`match`/compare/
bool-op/raise), computation (arithmetic, comprehensions), and distinct calls.
A function that both computes/decides and performs a distinct side effect is a
violation candidate. Without a mixed finding, a function with >= 3 branch
constructs and >= 2 distinct calls is an insufficient-evidence candidate
("several branches whose cohesion is undocumented"). Short orchestration
handlers that only delegate calls are compliant.

### `duplication.avoid-repetition` (semantic rubric)

Reads `min_duplicate_block_statements` (6) and `min_duplicate_occurrences` (3)
from the criterion. Statement sequences are extracted per function and module
top level. Each statement is normalized to AST shape with identifier names and
constant values replaced by placeholders, preserving call/method/attribute
names and control structure. Long-block candidates are minimal consecutive
statement windows whose recursive statement count reaches the statement
threshold, identical in >= 2 distinct locations. Repeated-short-logic
candidates are 2-statement windows repeated >= `min_duplicate_occurrences`
times. Trivial windows (`pass`/`break`/`continue`/constant return/docstring)
are ignored. Structural equivalence is the P0 confirmation step and is
reported as such (a documented approximation, not human semantic equivalence).

### `intent.explain-in-code` (semantic rubric)

Extracts comments with `tokenize` and associates each with the next executable
statement (or enclosing statement for trailing comments); directives and
separator comments are ignored. Rationale/why comments (because, why,
workaround, constraint, reason, external reference, upstream limitation) are
compliant under the criterion's external-constraint exception. Action/"what"
comments (handle, compute, check, validate, set, parse, ...) are candidates:
above dense inline logic -> insufficient-evidence; above opaque names
(single-letter/placeholder function or identifiers) -> violation; above
otherwise clear code -> compliant (redundant comment does not make code depend
on it).

### `comments.context-sensitive` (unsupported routing)

The approved criterion declares `hint: context-required` and
`reliably_operationalizable: false`. This evaluator only extracts comment
locations and adjacent code, appends the criterion's `required_context` items
to limitations, and **never** returns `passed` or `failed`. With comments
present it returns `not-evaluated` with `handling.criterion_definition:
"unsupported"` and `handling.unsupported: true`; with no comments it returns
`not-applicable`; tokenization failure returns `unavailable`/`not-evaluated`.
A runtime guard raises if it ever attempts to auto-pass or auto-fail.

## External semantic model adapter plug point

P0 requires no network or model provider. Each semantic evaluator isolates its
judgment step behind a small classification function over collected evidence
(for example `_DeclarationCollector` records in `naming.py`, `_analyze_function`
in `do_one_thing.py`, window groups in `duplication.py`, and comment
association/classification in `explain_in_code.py`). A future validated
semantic adapter can plug in there behind the same result contract:

- Input: JSON containing the criterion artifact, the collected AST/source
  evidence (with locations), and the required response schema
  (`outcome`, `evidence[]` with path/line/observed, `limitations[]`, rationale).
- Output: the same `handling` classification plus evidence and limitations;
  the runtime still validates that every cited location exists and keeps the
  criterion/evaluator content hashes.
- The adapter would be delivered as a **new evaluator version** (new manifest,
  updated `determinism` fields such as model/prompt hash/seed/temperature, and
  validation evidence from #21). P0 ships no such adapter and calls no model.

## Evidence envelope and SARIF 2.1.0

The internal contract is the JSON result above. `--format sarif` exports a
minimal SARIF 2.1.0 log via `framework/runtime/contract.py` (`to_sarif` /
`to_sarif_many`): one run per result with `tool.driver` identity (name,
version, criterion/evaluator refs and hashes), a criterion taxonomy, a result
with `ruleId` = criterion ref, `kind`/`level` mapped from outcome, locations
from evidence, deterministic `partialFingerprints`, and full outcome/evidence/
limitations in `properties`. This is an envelope adapter, not a claim of full
SARIF conformance validation.

## Demos, tests, and validation

```bash
# list candidates and verify manifest/criterion hash/version bindings
python3 framework/tools/fitness.py list
python3 framework/tools/fitness.py verify

# run one evaluator or all on a target tree
python3 framework/tools/fitness.py run \
  --evaluator evaluator.code-quality.complexity.small-functions.ast \
  --target framework/evaluators/fixtures/evaluator.code-quality.complexity.small-functions.ast/violating
python3 framework/tools/fitness.py run --all --target <path>

# run the compliant/violating/ambiguous fixture demos (JSON includes outcome,
# evidence, limitations, criterion version/hash, evaluator hash)
python3 framework/tools/fitness.py demo
python3 framework/tools/fitness.py demo --format text
python3 framework/tools/fitness.py demo --format sarif

# tests + framework validation
python3 -m unittest discover -s framework/tests -v
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
```

Fixtures live under `framework/evaluators/fixtures/<evaluator-id>/`:
`compliant/`, `violating/`, and where useful `ambiguous/` or `no-comments/`.
For the context-sensitive evaluator, both `compliant/` and `violating/` input
examples deliberately return `not-evaluated` (never auto-pass/fail), and
`no-comments/` returns `not-applicable`.


# P1 performance-efficiency evaluators (ticket #28)

Three v0.1.0 performance evaluators are approved under
`framework/approvals/approval.p1.performance/0.1.0.json` after independent
public + held-out validation (`framework/validation/reports/report.p1.performance/0.1.0.json`).
All three read the language-neutral measurement record
`performance/measurements.json` from the pinned target tree (contract
documented in `docs/dimensions/performance.md`):

- `evaluator.performance.measurement.reproducible-baseline.record`
  (deterministic) — checks baseline/candidate revisions, comparable
  conditions, repeat counts, sample-consistent variability, spread limit, and
  measurement-overhead accounting.
- `evaluator.performance.bottleneck.resource-constraint.rubric` (semantic,
  deterministic reference rubric) — checks the named bottleneck/resource
  constraint, quantitative evidence, causal link to the user-visible metric,
  trade-offs, and passing correctness/reliability checks.
- `evaluator.performance.efficiency.unit-resource-cost.record` (deterministic)
  — checks the user-visible primary metric, positive workload units, resource
  constraint, labeled proxy metrics, and that the claim is not proxy-only.

Missing records yield `not-applicable`; malformed records, missing claim types,
qualitative-only bottleneck evidence, unknown correctness outcomes, or
excessive variability yield `not-evaluated`, never a forced verdict.


# P1 architecture-fitness evaluators (ticket #30)

Three v0.1.0 architecture-fitness evaluators are approved under
`framework/approvals/approval.p1.architecture-fitness/0.1.0.json` after
independent public + held-out validation
(`framework/validation/reports/report.p1.architecture-fitness/0.1.0.json`).
All three are deterministic and read language-neutral JSON records from the
pinned target tree (contract documented in
`docs/dimensions/architecture-fitness.md`):

- `evaluator.architecture-fitness.quality.scenario-evidence.record` — checks
  declared quality-attribute scenarios for all six scenario parts, quantified
  response measures, and declared-attribute coverage in
  `architecture/scenarios.json`.
- `evaluator.architecture-fitness.dependencies.boundary-direction.ast` — checks
  direct static Python imports against declared layers and allowed dependency
  directions in `architecture/boundaries.json`.
- `evaluator.architecture-fitness.tradeoffs.decision-evidence.record` — checks
  accepted architecture decisions for alternatives, quality-attribute
  trade-offs, rationale, and consequences in `architecture/decisions.json`.

Missing records yield `not-applicable`; malformed/empty/stale records and
dynamic imports yield `not-evaluated` (or `unavailable` for non-Python boundary
targets), never a forced verdict. Approved exception records are supplied via
`evaluator_config`.
