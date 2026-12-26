#!/usr/bin/env bash
# Developer workflow demo (#25): discover criteria, evaluate a pinned revision
# with the approved baseline configuration, and retrieve traceable results.
# Uses only local shell + Python 3 stdlib; no framework service or credentials.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
OUT_DIR="${1:-$ROOT/docs/portability/out/developer}"
REVISION="${FITNESS_REVISION:-f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4}"
BASELINE_ID="${FITNESS_BASELINE_ID:-baseline.p0.software-fitness}"
BASELINE_VERSION="${FITNESS_BASELINE_VERSION:-0.1.0}"
CLI="$ROOT/framework/tools/portable.py"

mkdir -p "$OUT_DIR"

python3 "$CLI" discover \
  --baseline-id "$BASELINE_ID" \
  --baseline-version "$BASELINE_VERSION" \
  --output "$OUT_DIR/discover.json" >/dev/null

python3 "$CLI" evaluate \
  --repo "$ROOT" \
  --revision "$REVISION" \
  --baseline-id "$BASELINE_ID" \
  --baseline-version "$BASELINE_VERSION" \
  --output "$OUT_DIR/evaluate.json" >/dev/null

python3 "$CLI" retrieve \
  --input "$OUT_DIR/evaluate.json" \
  --output "$OUT_DIR/retrieve.json" >/dev/null

python3 - "$OUT_DIR" <<'PY'
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
discover = json.loads((out / "discover.json").read_text(encoding="utf-8"))
evaluate = json.loads((out / "evaluate.json").read_text(encoding="utf-8"))
retrieve = json.loads((out / "retrieve.json").read_text(encoding="utf-8"))
print(json.dumps({
    "workflow": "developer-local",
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
