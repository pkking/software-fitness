# Developer workflow demo (#25)

Runnable local workflow using only a shell and Python 3 stdlib; no framework
service, agent runtime, network, or credentials.

## Run

```bash
bash docs/portability/developer-workflow.sh /tmp/developer-out
# or
make portability-developer OUT=/tmp/developer-out
```

The script performs three JSON CLI calls against pinned revision
`f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4` and
approved configuration `baseline.p0.software-fitness@0.1.0`:

1. **Discover** applicable criteria and approved evaluator versions/hashes:
   `python3 framework/tools/portable.py discover --output /tmp/developer-out/discover.json`
2. **Evaluate** the pinned revision:
   `python3 framework/tools/portable.py evaluate --repo . --revision <pinned> --output /tmp/developer-out/evaluate.json`
3. **Retrieve** traceable results/evidence:
   `python3 framework/tools/portable.py retrieve --input /tmp/developer-out/evaluate.json --output /tmp/developer-out/retrieve.json`

Captured JSON files: `discover.json`, `evaluate.json`, `retrieve.json` in the
output directory. The script prints a compact JSON summary to stdout.

## Observed result (approved baseline revision)

- 6 approved criteria discovered; 6 approved evaluators discovered.
- Findings: `comments.context-sensitive` = `not-evaluated`,
  `complexity.small-functions` = `failed`, `duplication.avoid-repetition` =
  `failed`, `functions.do-one-thing` = `failed`, `intent.explain-in-code` =
  `passed`, `naming.intention-revealing` = `failed`.
- `evidence_count` = 569; `findings_signature_hash` =
  `sha256:6c4b99f03c716d8ee1d6bfff35596a42568dd7851fa1c125bb445b9309a7bc26`.
- `retrieve` returns `provenance_complete: true` with the same signature hash.

## Error handling

The same CLI returns JSON error payloads with non-zero exits:

```bash
python3 framework/tools/portable.py evaluate --repo . --revision <pinned> --scope framework/tests; echo $?  # 3 SCOPE_ERROR
python3 framework/tools/portable.py retrieve --run-id run.p0.does-not-exist; echo $?                         # 4 MISSING_EVIDENCE
python3 framework/tools/portable.py evaluate --repo . --revision not-a-pinned-revision; echo $?               # 6 EXECUTION_FAILURE
# denied access: evaluate --target <dir containing an unreadable file> -> 5 ACCESS_DENIED
```
