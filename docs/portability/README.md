# Portable consumption contract (P0, ticket #25)

This directory records the P0 demonstration that the same approved evaluation
capability can be consumed from a developer workflow and from an external
agent/CI workflow without a framework service, agent runtime, or handing the
caller's runtime/credentials to this framework.

The interface is a plain process CLI with JSON in/JSON out:
`framework/tools/portable.py` (Python 3 stdlib only, no network). Existing
`framework/tools/fitness.py` commands remain unchanged and available.

## Contract

Contract identifier: `software-fitness-portability/1.0`.

| Action | Purpose | Request fields (CLI flags or JSON request) |
|---|---|---|
| `discover` | List applicable criteria and approved evaluator versions/hashes | `baseline_id`, `baseline_version` |
| `evaluate` | Evaluate a pinned revision (or target tree) with an approved baseline configuration | `repo`, `revision` (or `target`), optional `scope`, `config`, `baseline_id`, `baseline_version` |
| `retrieve` | Retrieve traceable results/evidence from a saved evaluation envelope or recorded `evaluation-run` artifact | `input` or `run_id` (+ `run_version`) |

Callers may use CLI subcommands or post a single JSON request document:

```bash
python3 framework/tools/portable.py discover --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0
python3 framework/tools/portable.py evaluate --repo . --revision <commit-sha> --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0
python3 framework/tools/portable.py retrieve --input evaluate.json

# language-neutral JSON request/response over stdin
printf '%s' '{"action":"discover"}' | python3 framework/tools/portable.py request --input -
```

All successful responses are JSON objects with `contract`, `action`, `ok: true`.
`evaluate` responses include explicit provenance: pinned `revision` (value,
type, dirty), `baseline` ref/version/hash, `evaluation_configuration` with
approved evaluator and criterion ref/version/hash lists, optional exception
config hash, aggregated `scope`, per-result evidence, `findings_signature`,
`findings_signature_hash`, `statuses`, and `evidence_count`. Every result also
carries its criterion and evaluator `{ref, version, content_hash}`.

## Structured errors

Failures return a JSON payload on stdout with `ok: false` and a non-zero exit
code. No stack trace or plain-text error is the primary interface.

| Category | Code | Exit | Example |
|---|---|---:|---|
| invalid request | `INVALID_REQUEST` | 2 | unknown action, missing revision |
| scope | `SCOPE_ERROR` | 3 | requested scope outside approved `framework/**` scope, excluded path, or no in-scope source |
| missing evidence | `MISSING_EVIDENCE` | 4 | unknown run/results artifact, missing baseline/config/evaluator/criterion |
| denied access | `ACCESS_DENIED` | 5 | unreadable target file/directory, permission error |
| execution failure | `EXECUTION_FAILURE` | 6 | invalid/unresolvable revision, evaluator failure, malformed config |

Error payload shape:

```json
{
  "contract": "software-fitness-portability/1.0",
  "action": "evaluate",
  "ok": false,
  "error": {
    "category": "scope",
    "code": "SCOPE_ERROR",
    "message": "...",
    "details": {...},
    "exit_code": 3
  }
}
```

## Workflows and evidence

- Developer workflow: [`developer-workflow.md`](developer-workflow.md) +
  `docs/portability/developer-workflow.sh` (`make portability-developer`).
- External agent/CI workflow: [`external-agent-workflow.md`](external-agent-workflow.md) +
  `docs/portability/external-agent-demo.sh` and
  `.github/workflows/fitness-evaluate.yml` (`make portability-external`).
- Comparability/error report:
  `framework/portability/portability-report.p0/0.1.0.json`
  (schema `framework/schemas/portability-report.schema.json`).

Both workflows evaluate the same pinned revision
`f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4` with the
approved configuration `baseline.p0.software-fitness@0.1.0` (six approved
evaluators v0.1.0 plus naming v0.1.1, six approved criteria v0.1.0). The
report proves identical revision, baseline configuration, evaluator/criterion
versions and hashes, findings signature, statuses, evidence digest/count, and
retrieval provenance, and records all four required error cases.

## Reproduce

```bash
# Developer workflow (captures JSON to the output directory)
bash docs/portability/developer-workflow.sh /tmp/developer-out

# External agent/CI caller workflow (JSON requests over stdin; credentials withheld)
bash docs/portability/external-agent-demo.sh /tmp/external-out .

# Regenerate the comparison artifact and validate the framework
python3 docs/portability/build_report.py
python3 framework/tools/content_hash.py check
python3 framework/tools/validate.py
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
```

## Limitations

- P0 evaluators are Python-only deterministic rubrics; portability covers the
  consumption contract and approved capability, not multi-language evaluators.
- Neutrality is at the JSON CLI boundary; the reference implementation is
  Python 3 stdlib.
- The GitHub Actions workflow is a caller-owned runner definition using the
  same CLI commands; the recorded local comparability run executes the
  standalone external-agent script with the same JSON request pattern.
- Credential isolation is demonstrated by construction (the CLI reads no
  environment credentials and the external caller withholds its token); P0 has
  no hosted authorization service.
- The approved evaluator configuration is pinned by
  `baseline.p0.software-fitness@0.1.0`; changing it requires a maintainer
  approval record.
