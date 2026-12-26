# External agent/CI workflow demo (#25)

This workflow is **not** this repository's agent runtime. A caller-owned
runtime (GitHub Actions runner or standalone shell script) invokes the same
JSON-in/JSON-out CLI with its own runtime and credentials. The framework
receives no credentials and hosts no service.

## Standalone external-agent caller

`docs/portability/external-agent-demo.sh` is a plain bash script that does not
import the framework runtime. It sends JSON request documents over stdin to
`python3 framework/tools/portable.py request --input -`, and explicitly removes
its caller-owned token variables from the CLI process environment
(`env -u EXTERNAL_AGENT_TOKEN -u GITHUB_TOKEN -u GH_TOKEN`).

```bash
bash docs/portability/external-agent-demo.sh /tmp/external-out .
# or
make portability-external OUT=/tmp/external-out
```

It captures `discover.json`, `evaluate.json`, and `retrieve.json` in the output
directory and prints a compact JSON summary. Against the approved baseline
revision and configuration it discovers 6 criteria/evaluators, evaluates the
pinned revision, and retrieves the same findings signature/statuses/evidence as
the developer workflow.

## GitHub Actions CI caller

`.github/workflows/fitness-evaluate.yml` is a `workflow_dispatch` workflow on a
caller-owned GitHub-hosted runner:

- checks out full history so the pinned revision can be extracted with
  `git archive`;
- runs `discover`, `evaluate`, and `retrieve` as plain CLI steps;
- verifies provenance and retrieval signature parity;
- uploads `out/*.json` as workflow artifacts.

The workflow's `permissions: contents: read` token is used only by
`actions/checkout`; the evaluation CLI steps receive no repository secrets and
read no credential environment variables. No framework hosting or agent runtime
is involved.

## Error cases (demonstrated in the report)

| Case | Command pattern | Exit | Code |
|---|---|---:|---|
| scope | `evaluate --scope framework/tests` | 3 | `SCOPE_ERROR` |
| missing evidence | `retrieve --run-id run.p0.does-not-exist` | 4 | `MISSING_EVIDENCE` |
| denied access | `evaluate --target <unreadable-target>` | 5 | `ACCESS_DENIED` |
| execution failure | `evaluate --revision not-a-pinned-revision` | 6 | `EXECUTION_FAILURE` |

All error cases return `ok: false` JSON payloads with structured error fields;
see `framework/portability/portability-report.p0/0.1.0.json`.
