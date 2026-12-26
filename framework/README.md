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
│   ├── verification-report.schema.json
│   ├── approval-record.schema.json
│   └── protection-policy.schema.json
├── criteria/<id>/<version>.json     criteria with embedded principle provenance
│   ├── README.md                    code-quality (P0) and performance (P1) criteria index
├── evaluators/<id>/<version>.json   candidate evaluator manifests (introduced in #20)
│   ├── README.md                    candidate evaluator list, rubrics, contract, SARIF notes
│   └── fixtures/<evaluator-id>/     compliant/violating/ambiguous demo fixtures
├── runtime/                         Python 3 stdlib reference evaluator runtime
│   ├── contract.py                  result contract + SARIF 2.1.0 export adapter
│   ├── manifests.py                 manifest/criterion hash + version checks
│   ├── target.py                    pinned target tree discovery/revision identity
│   ├── runner.py                    evaluation/demo runner
│   ├── baseline.py                  pinned-revision repeat-run baseline assessment
│   ├── verification.py              candidate comparison, regression checks, reports
│   └── evaluators/                  evaluator contract base + candidate evaluators
├── validation/                      #21 independent evaluator validation
│   ├── README.md                    split, protection limits, metrics, thresholds
│   ├── config.p0.json               pinned splits, held-out manifest hash, thresholds
│   ├── cases/<criterion-id>/0.1.0.json  public labeled case sets (held-out lives on heldout/p0-v1)
│   └── reports/report.p0.baseline/0.1.0.json  baseline validation report
├── tests/                           stdlib unittest tests for runtime/evaluators/validation
├── runs/<id>/<version>.json         evaluation runs and findings (#23 baseline)
├── baselines/<id>/<version>.json    baseline manifests (#23 baseline)
├── verifications/<id>/<version>.json  candidate verification reports (#24)
├── portability/<id>/<version>.json  portable consumption comparison report (#25)
├── assessments/<id>/<version>.json  six-dimension assessment reports (#35)
├── approvals/<id>/<version>.json    approval records
│   └── policy.software-fitness.p0.json   protection-policy sketch
└── tools/
    ├── content_hash.py        canonical-JSON SHA-256 stamp/check + hash chain
    ├── validate.py            stdlib structural + schema-subset validator
    ├── fitness.py             reference evaluator runtime CLI (list/verify/run/demo/baseline)
    ├── portable.py            #25 portable JSON-in/JSON-out consumption CLI (discover/evaluate/retrieve/request)
    ├── verify_candidate.py    #24 candidate verification CLI (compare/regression/report)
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
check. Verification reports live under `framework/verifications/` and join the
same canonical hash chain (`content_hash.py`).

## Governance notes (from #17 and #18)

- **Approval** = maintainer PR approval + merge + an `approval-record`
  artifact pinning `(ref, version, content_hash)` for approved artifacts.
  Self-approval is rejected; protected paths are guarded in CI.
- **Protected paths** include `framework/criteria/**`, `framework/evaluators/**`,
  `framework/runs/**`, `framework/baselines/**`, `framework/verifications/**`,
  `framework/heldout/**`, `framework/gates/**`, `framework/tools/**`, and
  `framework/approvals/**`. Existing approval records cannot be modified
  without a non-author approval mention (re-stamping pins is rejected).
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
- **Approved evaluators (#22):** the six v0.1.0 evaluator manifests are
  `status: approved` under
  `approvals/approval.p0.evaluators/0.1.0.json`, which pins their content
  hashes, criterion refs, validation config, and baseline evidence report
  (`validation/reports/report.p0.baseline/0.1.0.json`, 52 public + 24 held-out
  cases, agreement 1.0). The protection policy is
  `approvals/policy.software-fitness.p0.json` (`status: approved`), enforced by
  `tools/check_protection.py` and `.github/workflows/protect-yardstick.yml`.
- **Governance demonstrations (#22):**
  - Deliberately overfitted candidate
    `evaluators/evaluator.code-quality.complexity.small-functions.ast/0.2.0.json`
    (`status: candidate`, passes public 9/9, fails held-out agreement 0.5 with
    1 FN and 1 out-of-scope forced verdict) is rejected by
    `approvals/approval.p0.rejected-small-functions-overfit/0.1.0.json` and is
    not active.
  - Authorized revision
    `evaluators/evaluator.code-quality.naming.intention-revealing.rubric/0.1.1.json`
    fixes the confirmed finding in `docs/governance/finding.naming-exception-config.md`
    (v0.1.0 ignored approved exception records), preserves criterion lineage,
    adds public regression case `naming.compliant.external-interface-exception`
    (naming public case set v0.2.0, 53 public cases), retains v0.1.0, and is
    approved by `approvals/approval.p0.evaluator-revision-naming/0.1.0.json`
    with evidence `validation/reports/report.p0.revision/0.1.0.json` (77 cases,
    agreement 1.0, held-out and thresholds unchanged).
- **Candidate verification (#24):** `tools/verify_candidate.py` /
  `runtime/verification.py` compare an external proposer's candidate revision
  against `baseline.p0.software-fitness@0.1.0` using the identical approved
  evaluator set, comparable conditions, repeat runs, and regression checks
  (test suite, validator behavioral differential, hash chain, evaluator parity,
  yardstick immutability, mandatory gates). Reports live under
  `verifications/`: `verification.p0.candidate-validate-split` (accept),
  `verification.p0.candidate-validate-split-regression` (reject, disabled
  validation checks), and `verification.p0.candidate-yardstick-lower-thresholds`
  (reject, guard rejected unauthorized threshold lowering + self-approval).
  Candidate branches stay unmerged; adoption remains under maintainer control.
  See `docs/verification/p0-verification.md`.
- **Portable consumption (#25):** `tools/portable.py` /
  `runtime/portability.py` provide a JSON-in/JSON-out contract
  (`software-fitness-portability/1.0`) for `discover`, `evaluate`, `retrieve`,
  and `request` actions with explicit structured errors and provenance.
  `docs/portability/` documents a local developer workflow and an external
  agent/CI workflow (`docs/portability/external-agent-demo.sh`,
  `.github/workflows/fitness-evaluate.yml`). Both evaluate pinned revision
  `f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4` with
  `baseline.p0.software-fitness@0.1.0`; comparability and error-case evidence
  are recorded in `portability/portability-report.p0/0.1.0.json`.
- **Performance dimension (#28):** three approved v0.1.0 criteria and
  evaluators cover measurement reproducibility, bottleneck/resource-constraint
  attribution, and user-visible unit-resource efficiency, reading the
  language-neutral `performance/measurements.json` record. Evidence and
  empirical baseline/candidate measurements live in
  `docs/dimensions/performance.md` and `performance/measurements.json`.
  Validation uses `validation/config.p1.performance.json` with held-out cases
  on branch `heldout/p1-performance` (never merged; manifest hash pinned);
  report `validation/reports/report.p1.performance/0.1.0.json`.
- **Architecture-fitness dimension (#30):** three approved v0.1.0 criteria and
  evaluators cover measurable quality-attribute scenarios, declared
  dependency/boundary fitness, and architecture decision trade-off evidence,
  reading language-neutral records under `architecture/` in the target tree.
  Evidence and declared unsupported items live in
  `docs/dimensions/architecture-fitness.md`. Validation uses
  `validation/config.p1.architecture-fitness.json` with held-out cases on
  branch `heldout/p1-architecture-fitness` (never merged; manifest hash
  pinned); report `validation/reports/report.p1.architecture-fitness/0.1.0.json`.
- **Six-dimension assessment (#35):** `assessment.p1.six-dimension@0.1.0`
  (schema `six-dimension-assessment.schema.json`) integrates all 24 active
  approved evaluators over a projected scope for the P0 baseline revision
  `f301c52…` and current main, with evaluation runs
  `run.p1.six-dimension.p0-baseline` and `run.p1.six-dimension.main`,
  empirical usability/performance scenarios, revision and alternative
  comparisons with comparability limits, measured cross-dimensional trade-offs,
  explicit non-applicability/unavailable evidence, and no aggregate score.
  Report: `docs/assessments/p1-six-dimension.md`; approval:
  `approvals/approval.p1.six-dimension/0.1.0.json`.
- **Validation (#21):** public labeled cases live under `validation/cases/`
  (52 cases); held-out cases live only on branch `heldout/p0-v1` (24 cases) and
  are verified against the manifest hash pinned in `validation/config.p0.json`
  (missing/mismatch -> `unavailable`, never silent pass). Acceptance thresholds
  are project-chosen and `change_control: approval-required`. See
  `validation/README.md` for split protection limits (GitHub collaborators can
  read all branches), metrics, baseline results, and how to run the harness.
