# P1 acceptance addendum — closure of the three partial requirements (#11, #13, #15)

**Ticket:** [#36 Confirm Epic #1 P1 acceptance against AT8–AT11](https://github.com/pkking/software-fitness/issues/36)
**Supersedes:** the `partial` verdicts for #11, #13, #15 in `docs/acceptance/p1-acceptance.md` §3.2.
**Verdict:** all Epic #1 P1 acceptance criteria AT8–AT11 are met (qualified with the recorded limitations); requirements #8, #9, #10–#15 are satisfied.

The initial P1 audit (`docs/acceptance/p1-acceptance.md`) recorded three requirements as `partial` because their "verified improvement" acceptance bullet lacked a demonstration. Three follow-up tickets supplied that evidence:

## #11 — Code quality bullet 5 (verified improvement, no over-fragmentation / metric gaming)

- Ticket [#37](https://github.com/pkking/software-fitness/issues/37); external-proposer candidate `candidate/p1-code-quality-improvement@3565578` verified and adopted.
- Confirmed P1 weakness: swallowed `JSONDecodeError` handlers in `docs/usability/measure_task_scenario.py` (8 of 16 repo violations), plus P0 small-functions/do-one-thing/duplication/naming findings.
- Identical approved evaluators, 3 stable repeats: swallowed handlers 16 -> 8; small-functions violating 86 -> 83 (target `run_baseline` 61/148/2 -> 8/13/0 compliant); do-one-thing 35 -> 31; duplicate groups 154 -> 150 (0 new shapes); naming 9 -> 8; classes unchanged 15/35; no adverse effects; `benefit_verified: true`.
- Anti-gaming analysis: explicit `(payload, error)` result replaces real swallowed handlers; helpers follow scenario task boundaries; not threshold splitting; no protected criteria/evaluators/thresholds/held-out/baseline artifacts changed.
- Regression/validation: candidate 194 tests OK, 7/7 validator differential, hash chain consistent, 9/9 evaluator parity, yardstick unchanged, all mandatory gates passed; P1 code-quality held-out harness 28 public + 12 held-out agreement 1.0.
- Evidence: `framework/verifications/verification.p1.code-quality-improvement/0.1.0.json`, `docs/dimensions/code-quality-improvement.md`, `framework/baselines/baseline.p1.code-quality/0.1.0.json`, `framework/runs/run.p1.code-quality-*/0.1.0.json`.

## #13 — Evolvability bullet 4 (verified improvement for a representative future change)

- Ticket [#38](https://github.com/pkking/software-fitness/issues/38); external-proposer candidate `candidate/p1-evolvability-improvement@88ad132` verified and adopted.
- Scenario `change.future-manifest-verification-api`: add `verify_manifest_strict` requiring resolvable validation evidence and adopt it at every in-scope runtime call site. Small diffs explicitly not treated as better (+23/−9 vs +21/−2).
- Baseline -> candidate under identical approved evolvability evaluators v0.1.0: coupling violating modules 5 -> 3; `manifests.py` dependents 6 -> 4 (within limit 4); `runner.py` 5 -> 3; declared domain-boundary isolation failed -> passed (3 -> 0 violating modules; 7 -> 0 outside-boundary imports); behavior-preserving-change passed -> passed (0 unverified changed items); rehearsal affected scope 5 -> 2 files, 6 -> 3 symbols.
- Behavior evidence: rehearsal clones baseline 5 files/206 tests OK, candidate 2 files/209 tests OK; `fitness.py verify` and `validate.py` exit 0 both sides; regression checks all passed (validator differential 7/7, hash chain, evaluator parity, yardstick unchanged, mandatory gates, guard OK, CLI outputs byte-identical).
- Abstraction justification: layered consumer/runtime boundary with real duplication and coupling violations; avoided wrapping leaf/single-consumer modules or adding domain entities for stateless record validation.
- Evidence: `framework/verifications/verification.p1.evolvability-improvement/0.1.0.json`, `docs/dimensions/evolvability-improvement.md`, `framework/runtime/evaluation_api.py`, `framework/tests/test_evaluation_api.py`.

## #15 — Quality assurance bullet 5 (verified improvement in test effectiveness / feedback quality)

- Ticket [#39](https://github.com/pkking/software-fitness/issues/39); external-proposer candidate `candidate/p1-qa-improvement@452ffeb` verified and adopted.
- Baseline gap: `risk.yardstick-protection`'s linked tests did not detect disabling either the approver-role authorization check or the approved-status/outcome consistency check in `framework/tools/check_protection.py::evaluate_change` (seeded mutations left the 194-test suite green, 0/3 repeats detected).
- Before/after (3 repeats): seeded-defect detection 2/4 (new gap probes 0/2, rate 0.50) -> 4/4 (new gap probes 2/2, rate 1.00); existing 2/2 retained; 3/3 identical outcomes per mutation. Feedback: 194 tests median 9.2801 s -> 196 tests median 9.3936 s (+0.1135 s, ~1.2%), within the 60 s threshold, 0 mismatches.
- Guarantees preserved: 196-test candidate / 204-test evidence branch / 206-test combined suite OK; `validate.py` PASS; hash chain consistent; guard OK; QA held-out harness 30 cases agreement 1.0, thresholds unchanged; approved QA evaluators unchanged.
- Evidence: `qa/improvement-evidence.json`, `docs/dimensions/quality-assurance-improvement.md`, `framework/verifications/verification.p1.qa-improvement/0.1.0.json`, `framework/approvals/approval.p1.qa-improvement/0.1.0.json`, `framework/tests/test_quality_assurance_improvement.py`.

## Residual limitations (unchanged, recorded)

Non-blind labelers; held-out branch separation is not access control; Python-only reference evaluators and deterministic rubric proxies; architecture dimension is `not-applicable` on this repository (no `architecture/` records); usability empirical scenario is an agent-scripted proxy without human participants; performance measurements are single-machine; cross-project comparison is non-equivalent (one criterion/evaluator in a second Python project); revision comparison is confounded by source growth; CI workflows are defined but have not executed on GitHub-hosted runners; some P1 approval records were prepared by agents and confirmed via maintainer pre-authorization.
