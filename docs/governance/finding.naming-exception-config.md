# Confirmed incorrect finding: naming evaluator ignores approved exception records

**Ticket:** pkking/software-fitness#22
**Criterion:** `criterion.code-quality.naming.intention-revealing` v0.1.0
(`sha256:720b3951ca77f3c4e45e11c58fbfc9d4c202ebc3382110d2befac70e49f0e6d3`)
**Affected evaluator:** `evaluator.code-quality.naming.intention-revealing.rubric` v0.1.0
**Revision produced:** v0.1.1 (`framework/evaluators/evaluator.code-quality.naming.intention-revealing.rubric/0.1.1.json`)
**Finding kind:** demonstration scenario (synthetic snippet) exposing a real defect in the v0.1.0 implementation.

## Criterion clause

- `criterion.definitions.compliance`: "Every in-scope declared identifier is a descriptive domain name, **or is covered by a declared exception**."
- `principle.exceptions[exception.external-interface-name]`: "The identifier is fixed by an external API, protocol, framework override, or serialized format and cannot be renamed locally." `requires_record: true`.
- Evaluator manifest v0.1.0 `outputs.limitations.known_limitations`: "External-interface names fixed by an API or framework are only exempted when an approved exception record is supplied via --config."

## Concrete snippet and approved exception record

`src/webhook.py`:

```python
def handle_webhook(foo):
    return foo.strip()
```

Approved exception record supplied as `evaluator_config`:

```json
{
  "exceptions": [
    {
      "id": "exception.external-interface-name",
      "function": "src/webhook.py::handle_webhook",
      "identifier": "foo",
      "justification": "External webhook contract fixes the parameter name foo; it cannot be renamed locally."
    }
  ]
}
```

## Observed vs expected

- **v0.1.0 actual:** `failed` (`criterion_definition: violation`) — the implementation ignores `evaluator_config.exceptions` and flags parameter `foo` as a placeholder name.
- **Criterion-expected:** `passed` (`criterion_definition: compliance`) — the identifier is covered by the declared, approved `exception.external-interface-name` record.
- **Classification:** false positive / incorrect finding against the approved criterion.

Reproduce:

```bash
python3 framework/tools/fitness.py run \
  --evaluator evaluator.code-quality.naming.intention-revealing.rubric \
  --version 0.1.0 --target <materialized-snippet-dir> --config <exception-config.json>
```

## Maintainer confirmation (resolution text on #22)

> Confirmed — the v0.1.0 naming evaluator returning `failed` for parameter `foo`
> covered by the approved `exception.external-interface-name` record is an
> incorrect finding (false positive) under `criterion.definitions.compliance`
> and `principle.exceptions`. Authorize a v0.1.1 revision that honors approved
> exception records scoped by path/function plus identifier, preserves criterion
> lineage (`criterion.code-quality.naming.intention-revealing@0.1.0` and its
> content hash), adds this snippet as a public regression case, and re-runs
> independent validation on the unchanged held-out split and unchanged
> thresholds. Retain v0.1.0 in the repository for lineage. The snippet is a
> synthetic demonstration scenario; the defect in the v0.1.0 implementation is
> real.

Ticket #22 remains open for final maintainer/supervisor confirmation of this
resolution and the accompanying approval records.

## Authorized revision

- New evaluator version: v0.1.1, same criterion ref/version/hash, `previous_version`
  points to v0.1.0 in `framework/approvals/approval.p0.evaluator-revision-naming/0.1.0.json`.
- Fix: v0.1.1 matches approved exception records scoped by identifier plus
  path/function and records the exception in evidence; v0.1.0 behavior is
  retained unchanged for reproducibility.
- Regression case added to public labeled cases:
  `naming.compliant.external-interface-exception` in
  `framework/validation/cases/criterion.code-quality.naming.intention-revealing/0.2.0.json`
  (original nine cases and their labels unchanged from v0.1.0).
- Independent validation evidence:
  `framework/validation/reports/report.p0.revision/0.1.0.json` (public 53 incl.
  regression + held-out 24 unchanged; thresholds unchanged; all required passed).
