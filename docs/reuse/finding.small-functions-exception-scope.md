# Confirmed defect: small-functions evaluator ignores qualified exception scope

**Ticket:** pkking/software-fitness#34
**Criterion:** `criterion.code-quality.complexity.small-functions` v0.1.0
(`sha256:9605aeb5e5e33bfe48387b1bcb92882ffa5c20594bcc9d198d0775c48fb144ab`)
**Affected evaluator:** `evaluator.code-quality.complexity.small-functions.ast` v0.1.0
(`sha256:5681bc794f32aca937606bf21cf4ce54a3829c88a0d20295d7f3d6a3ce9877b6`)
**Revision produced:** v0.3.0
(`framework/evaluators/evaluator.code-quality.complexity.small-functions.ast/0.3.0.json`)
**Finding kind:** defect exposed by cross-project reuse adaptation and validation
on `pkking/workflows@24a9c0a04e9d056197737f372c2f104f0ec9b4c1` (real behavior in
the v0.1.0 implementation; case snippets are authored fresh, not copied repo code).

## Criterion clause

- `criterion.definitions.compliance`: "Every in-scope function is at or below
  all project limits, **or is covered by an approved exception record**."
- `principle.exceptions[exception.legacy-approved]`: "A legacy function outside
  the current change scope is explicitly recorded as an approved exception with
  an owner and review date." `requires_record: true`.
- Evaluator manifest v0.1.0 input constraint: optional `evaluator_config`
  carrying approved exception records keyed by `path::function`.

## Defect

`framework/runtime/evaluators/small_functions.py` v0.1.0 matched exception
records only against `f"{rel_path}::{simple_function_name}"`. When a file
contains several same-named methods or nested functions (for example
`PythonExtractor._extract_apis`, `TypeScriptExtractor._extract_apis`, and
`GoExtractor._extract_apis` in `pkking/workflows`
`repo-distiller/src/repo_distiller/ast_parser.py`), a precise approved
exception record scoped to `path::Class.method` is ignored, so the covered
function is still reported as `failed` (a false positive against the approved
criterion's compliance definition). The unqualified fallback `path::name`
remains ambiguous for same-named methods.

## Reproduce

Adapted public regression case
`small-functions-workflows.compliant.qualified-method-exception` in
`framework/validation/cases/criterion.code-quality.complexity.small-functions.workflows/0.1.0.json`:

```python
class PythonExtractor:
    def _extract_apis(self, source):
        ...  # 27 statements
        return py_api_26


class TypeScriptExtractor:
    def _extract_apis(self, source):
        return source
```

Approved exception record supplied as `evaluator_config`:

```json
{
  "exceptions": [
    {
      "id": "exception.legacy-approved",
      "function": "repo-distiller/src/repo_distiller/ast_parser.py::PythonExtractor._extract_apis",
      "owner": "workflows-maintainer",
      "review_date": "2026-12-26",
      "justification": "Legacy Python API extractor approved as a recorded project exception during P1 reuse adaptation."
    }
  ]
}
```

- **v0.1.0 actual:** `failed` (`criterion_definition: violation`) — qualified
  record ignored; `PythonExtractor._extract_apis` flagged `EXCEEDS LIMITS`.
- **Criterion-expected:** `passed` (`criterion_definition: compliance`) — the
  only over-limit function is covered by the declared approved exception; the
  sibling method is within limits.
- **Classification:** false positive / incorrect finding against the approved
  criterion.

The adapted validation run on the unchanged case sets records the defect
(`framework/validation/reports/report.p1.adaptation/0.1.0.json`: public
agreement 0.980769, FP 1; held-out agreement 0.958333, FP 1; overall FP 2).

## Fix and validation

Evaluator revision v0.3.0 adds version-gated qualified exception matching
(`path::Class.method` / `path::outer.inner`) while preserving unqualified
`path::name` matching and all v0.1.0 behavior for earlier manifests. Criterion
ref/version/hash and thresholds are unchanged. The same public + held-out case
sets are re-run under unchanged conditions
(`framework/validation/reports/report.p1.feedback/0.1.0.json`: public,
held-out, and overall agreement 1.0; FP 0; FN 0; repeatability 1.0;
`all_required_passed: true`). The sibling-method violating case still fails,
confirming the fix does not over-exempt other same-named methods.

## Maintainer confirmation

Reviewed and approved by maintainer `pkking` in
`framework/approvals/approval.p1.small-functions-qualified-exception/0.1.0.json`
with `previous_version` lineage to v0.1.0 (retained approved) and the rejected
overfit candidate v0.2.0 retained as `status: candidate`.
