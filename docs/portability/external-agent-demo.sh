#!/usr/bin/env bash
# External agent/CI caller demo (#25): a non-framework caller using its own
# runtime and credentials, invoking only the JSON-in/JSON-out CLI contract.
# The caller's credentials are explicitly withheld from the framework process.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
OUT_DIR="${1:-$DEFAULT_ROOT/docs/portability/out/external-agent}"
REPO="${2:-$DEFAULT_ROOT}"
REVISION="${FITNESS_REVISION:-f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4}"
BASELINE_ID="${FITNESS_BASELINE_ID:-baseline.p0.software-fitness}"
BASELINE_VERSION="${FITNESS_BASELINE_VERSION:-0.1.0}"
CLI="$REPO/framework/tools/portable.py"

# Simulated caller-owned credentials. They are never passed to the framework.
export EXTERNAL_AGENT_TOKEN="${EXTERNAL_AGENT_TOKEN:-caller-only-token-not-for-framework}"
export GITHUB_TOKEN="${GITHUB_TOKEN:-caller-only-github-token}"

mkdir -p "$OUT_DIR"

run_cli() {
  env -u EXTERNAL_AGENT_TOKEN -u GITHUB_TOKEN -u GH_TOKEN \
    python3 "$CLI" request --input - "$@"
}

python3 - "$BASELINE_ID" "$BASELINE_VERSION" <<'PY' | run_cli --output "$OUT_DIR/discover.json" >/dev/null
import json
import sys
print(json.dumps({
    "action": "discover",
    "baseline_id": sys.argv[1],
    "baseline_version": sys.argv[2],
}))
PY

python3 - "$REPO" "$REVISION" "$BASELINE_ID" "$BASELINE_VERSION" <<'PY' | run_cli --output "$OUT_DIR/evaluate.json" >/dev/null
import json
import sys
print(json.dumps({
    "action": "evaluate",
    "repo": sys.argv[1],
    "revision": sys.argv[2],
    "baseline_id": sys.argv[3],
    "baseline_version": sys.argv[4],
}))
PY

python3 - "$OUT_DIR/evaluate.json" <<'PY' | run_cli --output "$OUT_DIR/retrieve.json" >/dev/null
import json
import sys
print(json.dumps({
    "action": "retrieve",
    "input": sys.argv[1],
}))
PY

python3 - "$OUT_DIR" <<'PY'
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
discover = json.loads((out / "discover.json").read_text(encoding="utf-8"))
evaluate = json.loads((out / "evaluate.json").read_text(encoding="utf-8"))
retrieve = json.loads((out / "retrieve.json").read_text(encoding="utf-8"))
print(json.dumps({
    "workflow": "external-agent",
    "caller_credentials_owner": "external caller (withheld from framework process)",
    "contract": evaluate["contract"],
    "output_dir": str(out),
    "captured": ["discover.json", "evaluate.json", "retrieve.json"],
    "criteria_discovered": len(discover["criteria"]),
    "evaluators_discovered": len(discover["evaluators"]),
    "pinned_revision": evaluate["provenance"]["revision"]["revision"],
    "findings_signature_hash": evaluate["findings_signature_hash"],
    "statuses": evaluate["statuses"],
    "evidence_count": evaluate["evidence_count"],
    "retrieved_signature_hash": retrieve["findings_signature_hash"],
    "provenance_complete": retrieve["provenance_complete"],
}, indent=2))
PY
