# Software Fitness framework artifacts

Versioned, machine-checkable artifacts promoted from the agreed contracts in
ticket #18. All files are JSON; schemas are JSON Schema draft 2020-12. No
runtime beyond a JSON parser and SHA-256 is required to read or verify them.

## Layout

```
framework/
├── schemas/                  JSON Schema draft 2020-12 contracts
│   ├── criterion.schema.json
│   ├── evaluator-manifest.schema.json
│   ├── evaluation-run.schema.json
│   ├── baseline-manifest.schema.json
│   ├── approval-record.schema.json
│   └── protection-policy.schema.json
├── criteria/<id>/<version>.json     criteria with embedded principle provenance
├── evaluators/<id>/<version>.json   candidate evaluator manifests (introduced in #20)
│   ├── README.md                    candidate evaluator list, rubrics, contract, SARIF notes
│   └── fixtures/<evaluator-id>/     compliant/violating/ambiguous demo fixtures
├── runtime/                         Python 3 stdlib reference evaluator runtime
│   ├── contract.py                  result contract + SARIF 2.1.0 export adapter
│   ├── manifests.py                 manifest/criterion hash + version checks
│   ├── target.py                    pinned target tree discovery/revision identity
│   ├── runner.py                    evaluation/demo runner
│   └── evaluators/                  evaluator contract base + candidate evaluators
├── validation/                      #21 independent evaluator validation
│   ├── README.md                    split, protection limits, metrics, thresholds
│   ├── config.p0.json               pinned splits, held-out manifest hash, thresholds
│   ├── cases/<criterion-id>/0.1.0.json  public labeled case sets (held-out lives on heldout/p0-v1)
│   └── reports/report.p0.baseline/0.1.0.json  baseline validation report
├── tests/                           stdlib unittest tests for runtime/evaluators/validation
├── runs/<id>/<version>.json         evaluation runs and findings (introduced later)
├── baselines/<id>/<version>.json    baseline manifests (introduced later)
├── approvals/<id>/<version>.json    approval records (introduced later)
│   └── policy.software-fitness.p0.json   protection-policy sketch
└── tools/
    ├── content_hash.py        canonical-JSON SHA-256 stamp/check + hash chain
    ├── validate.py            stdlib structural + schema-subset validator
    ├── fitness.py             reference evaluator runtime CLI (list/verify/run/demo)
    └── validate_evaluators.py #21 validation harness (public + held-out metrics/report)
```

Each artifact is one file versioned by directory: `<id>` is the artifact's
`id` (for example `criterion.code-quality.naming.intention-revealing`) and
`<version>` is its semantic version (`0.1.0`). The protection policy sketch
lives under `approvals/` until a dedicated policy directory is needed.

## Hashing and verification

`content_hash = "sha256:" + sha256(canonical_json(artifact))`, where canonical
JSON is UTF-8, sorted keys, no whitespace, excluding the top-level keys
`content_hash`, `signature`, and `approval`. Cross-artifact references use
`{ "ref": <id>, "version": <version>, "content_hash": <hash> }` and compose up
the chain: criterion -> evaluator manifest -> evaluation run -> baseline
manifest -> approval record.

Re-stamp after editing an artifact, then verify:

```
python3 framework/tools/content_hash.py stamp
python3 framework/tools/content_hash.py check
python3 framework/tools/validate.py
```

`validate.py` parses every JSON file under `framework/`, validates artifacts
against their schema with a stdlib JSON-Schema subset, checks criterion
citation/context rules, rejects any `quote` field, and runs the hash-chain
check.

## Governance notes (from #17 and #18)

- **Approval** = maintainer PR approval + merge + an `approval-record`
  artifact pinning `(ref, version, content_hash)` for approved artifacts.
  Self-approval is rejected; protected paths are guarded in CI.
- **Protected paths** include `framework/criteria/**`, `framework/evaluators/**`,
  `framework/runs/**`, `framework/baselines/**`, `framework/heldout/**`,
  `framework/gates/**`, and `framework/approvals/**`.
- **Thresholds** are project-chosen and carry `change_control:
  approval-required`. The source is never cited as authority for a number it
  does not state.
- **Licensing:** see `docs/ATTRIBUTION.md`. Records carry original paraphrase
  only, chapter/section titles as bibliographic identifiers, and no quote
  field. Do not paste book body text, listings, figures, tables, or excerpts
  into this repository.
- **Status:** the six P0 criteria in `criteria/` are `approved` (v0.1.0) under
  `approvals/approval.p0.criteria/0.1.0.json`, which pins their content hashes.
  Thresholds remain approval-required pending #21 calibration.
- **Candidate evaluators:** the six evaluator manifests under `evaluators/`
  are `status: candidate` (v0.1.0), one per approved criterion (deterministic
  and evidence-based semantic kinds). They are not approved; independent
  validation evidence now exists under `validation/` (baseline report
  `report.p0.baseline@0.1.0`), with approval/revision governance still pending
  #22. The evaluator-manifest schema `status` enum includes `candidate`
  additively, matching the criterion schema. See `evaluators/README.md` for
  rubrics, runtime contract, unsupported routing, and demo/test commands.
- **Validation (#21):** public labeled cases live under `validation/cases/`
  (52 cases); held-out cases live only on branch `heldout/p0-v1` (24 cases) and
  are verified against the manifest hash pinned in `validation/config.p0.json`
  (missing/mismatch -> `unavailable`, never silent pass). Acceptance thresholds
  are project-chosen and `change_control: approval-required`. See
  `validation/README.md` for split protection limits (GitHub collaborators can
  read all branches), metrics, baseline results, and how to run the harness.
