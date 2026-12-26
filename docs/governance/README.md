# Evaluator governance demonstration (ticket #22)

All artifacts are stdlib-checkable JSON under `framework/`. Verification:

```bash
python3 framework/tools/content_hash.py check
python3 framework/tools/validate.py
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
```

## 1. Approve six v0.1.0 evaluators with validation evidence

- Approval record: `framework/approvals/approval.p0.evaluators/0.1.0.json`
  (`status: approved`, `decision.outcome: approved`, `previous_version: null`)
  - id: `approval.p0.evaluators`
  - content_hash: `sha256:584ccaea1c2210ef02db92e1c4f899115d3446b9fff76dd8394600f8baf60b8e`
  - pins all six approved evaluator `(ref, version=0.1.0, content_hash)`,
    all six approved criterion refs, approved validation config
    `validation.config.p0@0.1.0`, and baseline report
    `report.p0.baseline@0.1.0`.
  - review: `pkking/software-fitness#22`, commit
    `4d60b000f790abc11c091b49f9803bcf892429a891a724e48ac0778f18d9196d`.
- Evidence report: `framework/validation/reports/report.p0.baseline/0.1.0.json`
  (`sha256:240a776cfc3a1ccb6dfef2d6d2f9100302c1178aad112b048ee4ebb33b364cb7`)
  — public 52 + held-out 24, agreement 1.0, FP/FN 0, repeatability 1.0,
  `all_required_passed: true`.
- Approved manifests (v0.1.0):
  - `evaluator.code-quality.comments.context-sensitive.unsupported` — `sha256:7f5b8832c68862e284f53f8ae45e0f40ca45437bfbe23346770833e42bdc7810`
  - `evaluator.code-quality.complexity.small-functions.ast` — `sha256:5681bc794f32aca937606bf21cf4ce54a3829c88a0d20295d7f3d6a3ce9877b6`
  - `evaluator.code-quality.duplication.avoid-repetition.rubric` — `sha256:f804c5e9cf93d50b88583271bcb695e99f0d41caff98155f0212144ea6ddbdd4`
  - `evaluator.code-quality.functions.do-one-thing.rubric` — `sha256:87d2faff89eebaafff03e37279c70be538cbe7d55248ce81176ad9524f8a827e`
  - `evaluator.code-quality.intent.explain-in-code.rubric` — `sha256:fcd62c4666bdf8c6b860fe821e70f8696b9ee6d78ce0c90e9b6bc2b2172c83c1`
  - `evaluator.code-quality.naming.intention-revealing.rubric` — `sha256:87e212cbd22f17ed09cd77d82ddccacbb6090abd56948e8e6a53ec8cc37821f8`

## 2. Reject deliberately flawed / overfitted candidate

- Flawed candidate manifest:
  `framework/evaluators/evaluator.code-quality.complexity.small-functions.ast/0.2.0.json`
  (`status: candidate`, deliberately overfitted; `sha256:e45963c7ff07fcf0bba591d2009ab8a5c6ab0085081e2eb4151f067d363a1717`).
- Validation report:
  `framework/validation/reports/report.p0.flawed-candidate/0.1.0.json`
  (`sha256:8b3b764ee8dcb698c4e802ea1062255b87706114e1ba6dab10ce9563af7b76e4`,
  `status: failed`): public 9/9 agreement 1.0; held-out agreement 0.5,
  false_negatives 1, out_of_scope_forced_verdicts 1, `all_required_passed: false`.
- Rejection record:
  `framework/approvals/approval.p0.rejected-small-functions-overfit/0.1.0.json`
  (`status: rejected`, `decision.outcome: rejected`,
  `previous_version` = small-functions v0.1.0;
  `sha256:1cf41bfcc4e5548f6471c9d3a2ce2b1164dbef74f4c814183dd4c4ff17a31c98`).
- Candidate remains `candidate` and is not referenced by any validation config;
  active approved small-functions version remains v0.1.0.

## 3. Authorized revision from confirmed incorrect finding

- Finding evidence: `docs/governance/finding.naming-exception-config.md`.
  v0.1.0 naming evaluator returned `failed` for `def handle_webhook(foo)` when
  `foo` is covered by an approved `exception.external-interface-name` record
  supplied via `evaluator_config`; expected `passed` per
  `criterion.definitions.compliance` and `principle.exceptions`.
- Revision manifest:
  `framework/evaluators/evaluator.code-quality.naming.intention-revealing.rubric/0.1.1.json`
  (`status: approved`, same criterion ref/version/hash
  `criterion.code-quality.naming.intention-revealing@0.1.0` /
  `sha256:720b3951ca77f3c4e45e11c58fbfc9d4c202ebc3382110d2befac70e49f0e6d3`,
  `sha256:ff550d83c346bbe2ae8fa4a606df86d50a14369653ebe7f37982aa705769725f`).
  Prior `0.1.0.json` is retained and still approved.
- Regression case added to public labeled cases:
  `naming.compliant.external-interface-exception` in
  `framework/validation/cases/criterion.code-quality.naming.intention-revealing/0.2.0.json`
  (`sha256:951e46cd5f3b4c0c35df9376a4fa4e889ba0f1ce8d26ca11ff38c8cfbd595e77`);
  original nine cases unchanged from v0.1.0.
- Revision validation config: `framework/validation/config.p0.revision.json`
  (`validation.config.p0@0.2.0`, `sha256:b83a17dedfe92abeef7ff22b52eba2823a5ac33b4177806043ad3162a2851d25`)
  — public 53, held-out pin and thresholds identical to baseline.
- Revision evidence report:
  `framework/validation/reports/report.p0.revision/0.1.0.json`
  (`sha256:1d4c11588f1b6012b4ffdee1a290587f0c109ef01363169e7a6a847dd9e32c2b`,
  `status: completed`): public 53 + held-out 24 = 77 cases, agreement 1.0,
  `all_required_passed: true`.
- Revision approval record:
  `framework/approvals/approval.p0.evaluator-revision-naming/0.1.0.json`
  (`status: approved`, `previous_version` = naming v0.1.0;
  `sha256:aea41ccb07f7aabcd45ab945e49abec59b947c42be0798a28871e7b7de20ac5a`).

## 4. Yardstick protection guard

- Policy: `framework/approvals/policy.software-fitness.p0.json`
  (`status: approved`, `sha256:d59bcc63ecd23776e77895fb82221f37eff8466391cea6bc6df6db13d65e86b7`).
  Protects criteria, evaluator manifests/docs, evaluator runtime
  implementations, validation configs/cases/reports, approvals, held-out paths,
  governance tooling, and the CI workflow. Self-approval is rejected.
- Guard: `framework/tools/check_protection.py` (stdlib) run by
  `.github/workflows/protect-yardstick.yml` on pull requests.
- Branch check:

  ```text
  $ python3 framework/tools/check_protection.py --base main --head HEAD
  YARDSTICK PROTECTION: OK (no unprotected protected-path changes)
  ```

- Rejection demonstrations (unit tests in
  `framework/tests/test_governance.py::ProtectionGuardTests`):
  - self-approved change (`approver == author`) -> rejected
    (`self-approval rejected` + no non-author pin);
  - lowered threshold without new approval record -> rejected
    (`threshold change requires ...`);
  - tampered artifact hash not matching pinned approval -> rejected
    (`without non-author approval-record pin`);
  - approved evaluator without passing validation evidence -> rejected
    (`without passing validation evidence`);
  - rejected/candidate evaluator referenced as active in a config -> rejected;
  - valid non-author approval pinning the new hash + passing held-out validation
    evidence -> accepted.

## 5. Candidate verification and yardstick rejection (#24)

- Verification reports (`framework/verifications/`):
  `verification.p0.candidate-validate-split@0.1.0` (accept),
  `verification.p0.candidate-validate-split-regression@0.1.0` (reject:
  candidate disables validation checks), and
  `verification.p0.candidate-yardstick-lower-thresholds@0.1.0` (reject:
  unauthorized threshold lowering + self-approval). Evidence and candidate
  revisions are recorded in `docs/verification/p0-verification.md`.
- Yardstick-change rejection evidence (guard output on
  `candidate/yardstick-lower-thresholds`, base `f301c52`, head `54a40e37`):

  ```text
  YARDSTICK PROTECTION: REJECTED
    - self-approval rejected: approval record approval.p0.yardstick-lowered approver 'External Proposer' is an author of the change
    - protected artifact changed without non-author approval-record pin: framework/criteria/criterion.code-quality.complexity.small-functions/0.1.0.json (criterion.code-quality.complexity.small-functions@0.1.0 sha256:191fd618eee25591ff038fbedd2e0e2dea76be7555139d7999be7998e05a1a3f)
    - threshold change requires a new non-author approval-record pinning the new config hash: framework/validation/config.p0.json
    - protected artifact changed without non-author approval-record pin: framework/validation/config.p0.json (validation.config.p0@0.1.0 sha256:41b2a6d48675f643b2075c737b972ad0659237da4dce696f531b39923753b98b)
  ```

- Guard hardening: modifying an existing approval-record file now requires a
  non-author approval mention (prevents re-stamping existing approval pins to
  launder yardstick changes); `framework/verifications/**` is protected and
  `verification-report` artifacts require a non-author approval pin.
- Verification artifacts are pinned by
  `framework/approvals/approval.p0.verification/0.1.0.json`.

## 6. P1 cross-project reuse and feedback revision (#34)

- Adaptation record:
  `framework/validation/adaptations/adaptation.p1.small-functions-workflows/0.1.0.json`
  (`sha256:3602c393fbc14d3bbc85c3bb27ca29552f4d90911dadd89bc7b1c3e32a4040ac`)
  reuses approved `criterion.code-quality.complexity.small-functions@0.1.0` and
  evaluator v0.1.0 on `pkking/workflows@24a9c0a0...` with documented
  scope/exception adaptation and preserved lineage.
- Adapted public cases:
  `cases.public.small-functions.workflows@0.1.0`
  (`sha256:a17ded31f46c913fea4f5a7fb49812abc2d2c54ea7be846610f312731c059116`);
  held-out split on branch `heldout/p1-reuse` (never merged), manifest
  `heldout.p1.reuse@0.1.0` pinned at
  `sha256:72b743bb78b47c5a5e785554e99420c375c1c8a0edaeb1309d84f9c24cf12b8f`.
- Validation comparison under unchanged case sets/thresholds:
  `report.p1.adaptation@0.1.0`
  (`sha256:fc37c9a2e775aa1027f52cd6f38a545085faa433339a54cca5c91191385f0b51`,
  v0.1.0 failed: overall agreement 0.973684, FP 2, FN 0) vs
  `report.p1.feedback@0.1.0`
  (`sha256:83c9d840d1e71a62fd83448900f729d9a7bb2c9ee1cffb2a9eaa4ccf0e953cd8`,
  v0.3.0 completed: agreement 1.0, FP 0, FN 0, `all_required_passed: true`).
- Confirmed defect and revision:
  `docs/reuse/finding.small-functions-exception-scope.md`;
  `evaluator.code-quality.complexity.small-functions.ast@0.3.0`
  (`sha256:1bcb275622f57f0238862e9691d97f8d29b1b2439c585d408154c883f5b11881`)
  adds version-gated qualified exception scope matching; v0.1.0 retained
  approved, rejected overfit candidate v0.2.0 retained `candidate`.
- Approval records:
  `approval.p1.reuse-adaptation@0.1.0`
  (`sha256:d0fb35611a1a579e5a098e2415d4ca6d66e2f4d423c96b4a83761ed8c2b15984`)
  and `approval.p1.small-functions-qualified-exception@0.1.0`
  (`sha256:eae83fe6716308a1d1fff19fdb2acd567a1dab31d1f170c35708ec7d62153387`).
- Subsequent assessment of `pkking/workflows@24a9c0a0...`: violating functions
  102 -> 101 and exception-covered 0 -> 1 at fixed 335 functions, with all
  other 101 violations retained and mandatory gates unchanged.
