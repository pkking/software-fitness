# Verified evolvability improvement demonstration (#38)

**Requirement:** [#13 Evolvability](https://github.com/pkking/software-fitness/issues/13), acceptance bullet 4 — demonstrate an improvement that makes a representative future change easier or safer while keeping intended observable behavior stable.
**Ticket:** [#38 Demonstrate a verified evolvability improvement for a representative future change](https://github.com/pkking/software-fitness/issues/38)
**Evidence branch:** `p1/improve-evolvability` (based on `main` `7996c9c19f32128d350c61aaaa5f271b9bf04b18017bbc40ac66e55b5ee6f432`)
**External-proposer candidate branch:** `candidate/p1-evolvability-improvement` at `88ad1327dd93b553e78c4c4bffcf1a4b188d734bba1a87b890c32961d715215e` (based on the same `main` commit; unmerged; author/committer `External Proposer <external-proposer@example.invalid>`)
**Approved evaluators reused unchanged:** `config.p1.evolvability.json` — `evaluator.evolvability.behavior-preserving-change.records@0.1.0`, `evaluator.evolvability.change-propagation.coupling@0.1.0`, `evaluator.evolvability.domain-boundary.isolation@0.1.0` with the approved thresholds (`min_behavior_checks_per_change=1`, `max_unverified_changed_symbols=0`, `max_direct_dependents_per_module=4`, `max_direct_infrastructure_imports_per_domain_module=0`). No criterion, evaluator manifest/implementation, threshold, held-out pin, baseline, validation, portability, assessment, or existing verification artifact was modified.

## 1. Representative future change scenario

**Scenario `change.future-manifest-verification-api`:** evolve the evaluation runtime's manifest-verification API by adding strict verification (`verify_manifest_strict`, which also requires a resolvable validation-evidence record) and adopting it at every in-scope runtime call site.

This is representative for this repository: evaluator manifests are the entry point for every evaluation, manifest verification is already duplicated across runtime consumers (`baseline.py`, `portability.py`, `verification.py`, plus `runner.py`), and P0/P1 evolution repeatedly changed manifest/evaluator loading behavior (revisions, qualified exceptions, new dimensions). The scenario exercises the three approved evolvability criteria: affected scope and behavior evidence (`behavior-preserving-change`), change propagation across module boundaries (`change-propagation.coupling`), and dependency direction across a declared consumer/runtime boundary (`domain-boundary.isolation`).

**Small diffs are not treated as better.** The candidate and baseline rehearsals add/remove a similar number of lines (`+23/−9` vs `+21/−2`). The claimed benefit is reduced affected scope and resolved boundary/coupling violations — not diff size. `criterion.evolvability.behavior-preserving-change` never scores diff size: a small change without passing behavior-check coverage is `not-evaluated`/`failed`, as also demonstrated in `framework/tests/test_evolvability_improvement.py::ControlledBoundaryDemonstrationTests.test_small_diff_without_behavior_evidence_is_not_treated_as_better`.

## 2. Candidate change

`candidate/p1-evolvability-improvement` (`88ad1327…`) introduces a single documented adapter boundary, `framework/runtime/evaluation_api.py`, and routes the three high-level runtime consumers through it:

- `framework/runtime/evaluation_api.py` (new): pure static re-exports of the manifest, runner, and target entry points used by consumers. No behavior, no dynamic imports (`importlib`/`__import__`), so the approved static coupling evaluator stays analyzable.
- `framework/runtime/baseline.py`, `framework/runtime/portability.py`, `framework/runtime/verification.py`: import from `.evaluation_api` instead of importing `manifests`, `runner`, and `target` directly.
- `framework/tests/test_evaluation_api.py` (new): behavioral-parity tests for the boundary and a structural assertion that the three consumers import only the boundary, not the internal runtime modules.

The CLI tools (`framework/tools/fitness.py`, `framework/tools/validate_evaluators.py`) are deliberately untouched: `manifests` drops from 6 to 4 direct dependents (runner, evaluation_api, fitness, validate_evaluators) and `runner` from 5 to 3 (evaluation_api, fitness, validate_evaluators), both within the approved limit of 4, without modifying protected tooling.

## 3. Baseline vs candidate measurements

Measured by `docs/dimensions/measure_evolvability_improvement.py`; raw record in `docs/dimensions/evolvability-improvement-evidence.json`. Both revisions are extracted with `git archive` into a projected `framework/**` tree (same projection as the six-dimension assessment) and evaluated with the identical approved evaluators, criteria hashes, thresholds, and scope. The declared boundary `boundary.evaluation-runtime-consumers` (`framework/runtime/baseline.py`, `framework/runtime/portability.py`, `framework/runtime/verification.py`, allowed adapter `framework.runtime.evaluation_api`) is identical for both sides; evaluator_config change-scenario records describe each side's actual rehearsal change.

| Measurement (approved evaluator) | Baseline `7996c9c` | Candidate `88ad132` | Direction |
|---|---:|---:|---|
| `change-propagation.coupling` violating modules (limit 4) | 5 | 3 | improved (2 module violations resolved) |
| `manifests.py` direct dependents | 6 (EXCEEDS LIMIT) | 4 (within limit) | improved |
| `runner.py` direct dependents | 5 (EXCEEDS LIMIT) | 3 (within limit) | improved |
| `contract.py` / `evaluators/base.py` / `evaluators/common.py` dependents | 19 / 17 / 18 | 19 / 17 / 18 | unchanged pre-existing evaluator-core violations |
| `change-propagation.coupling` overall outcome | failed | failed | unchanged (pre-existing violations remain) |
| `domain-boundary.isolation` outcome for declared consumer boundary | failed | passed | improved |
| Consumer modules importing outside the boundary | 3 of 3 (7 outside imports) | 0 of 3 (only declared adapter) | improved |
| `behavior-preserving-change` for the rehearsed change | passed (0 unverified items) | passed (0 unverified items) | unchanged (gate upheld) |
| Rehearsal affected files | 5 | 2 | improved scope |
| Rehearsal changed symbols | 6 | 3 | improved scope |
| Rehearsal added / removed lines | +23 / −9 | +21 / −2 | similar (not the benefit) |
| Structural evaluation wall clock (mean of 2 repeats) | ~0.25 s | ~0.25 s | comparable |
| Repeat-run structural signature spread (2 repeats) | 0.0 | 0.0 | stable |

The declared boundary's baseline violations are concrete: `baseline.py` imports `manifests`+`runner` (2), `portability.py` imports `manifests`+`runner`+`target` (3), `verification.py` imports `manifests`+`runner` (2); candidate imports only the allowed adapter in each. The `change-propagation.coupling` overall criterion remains `failed` because the pre-existing evaluator-core violations (`contract`, `evaluators/base`, `evaluators/common`) are untouched; only the `manifests` and `runner` module violations are resolved. No unchanged result is reported as a gain.

## 4. Behavior-preservation evidence

The future change was rehearsed in disposable git clones of both revisions (never in the candidate commit), applying the same strict-verification change:

- **Baseline rehearsal (`7996c9c` + change):** edits `framework/runtime/manifests.py`, `runner.py`, `baseline.py`, `portability.py`, `verification.py` (5 files, 6 changed symbols). Executed checks: full unittest suite `206 tests OK`; `fitness.py verify` exit 0 ("All 27 evaluator manifest(s) verified against approved criteria"); `validate.py` exit 0 (hash chain consistent). All passed.
- **Candidate rehearsal (`88ad132` + change):** edits `framework/runtime/manifests.py` and `framework/runtime/evaluation_api.py` (2 files, 3 changed symbols); consumers unchanged because the adapter absorbs the internal API change. Executed checks: full unittest suite `209 tests OK`; `fitness.py verify` exit 0; `validate.py` exit 0. All passed.
- **Approved behavior-preserving-change evaluator:** both sides `passed` with declared changed items covered by passing checks (0 unverified changed items). Without change-scenario records the evaluator returns `not-evaluated` on both sides, confirming it does not infer preservation from the tree or diff size.
- **Candidate regression checks** (all passed, recorded in the verification report):
  - candidate test suite: exit 0, `209 tests OK`;
  - validator behavioral differential: 7 cases (valid artifacts + 6 mutated invalid artifacts) match baseline exit codes and error output;
  - content-hash chain: consistent;
  - evaluator parity: 3 approved evolvability evaluator manifests match the pinned config set exactly;
  - yardstick unchanged: no approved criteria/evaluator/validation/approval/held-out path changed by the candidate;
  - mandatory gates: context-sensitive criterion remains `not-evaluated`, no aggregate score, thresholds/held-out pins unchanged;
  - protection guard (`check_protection.py --base 7996c9c --head 88ad132`): `OK (no unprotected protected-path changes)`;
  - CLI output parity: `fitness.py verify` and `fitness.py demo --format text` outputs byte-identical between baseline and candidate revisions.

## 5. When abstraction / domain modeling is justified vs unnecessary complexity

**Justified here.** The repository already has a layered split between an evaluation runtime core (manifest loading, evaluator dispatch, target discovery) and high-level consumers (baseline assessment, portability evaluation, candidate verification). Before the change, three consumers depended directly on three internal modules and two of those modules exceeded the approved afferent-coupling limit; the consumer boundary had no declared adapter and failed the approved domain-boundary criterion. The adapter is a genuine anticorruption boundary (DDD *Layered Architecture* / *Anticorruption Layer* direction): it gives consumers one stable contract and gives the internal runtime freedom to change the manifest-verification API without propagating edits into every consumer (demonstrated by the rehearsal: 5 → 2 affected files, 6 → 3 changed symbols, behavior checks passing on both sides). It is small, static, and behavior-free, so it does not add domain complexity.

**Not justified (and deliberately avoided).**

- Wrapping single-consumer or passive leaf modules (e.g. `framework/runtime/target.py`, `framework/runtime/contract.py`) in extra facades would add indirection without reducing change propagation; `contract.py` is a passive result-contract module imported by every evaluator, and reducing its count requires evaluator changes, not an adapter.
- Introducing domain entities/value objects, repositories, or an event model for this framework's stateless record transformations would be unnecessary domain modeling: the domain logic is simple JSON/AST record validation, and the approved criteria do not reward abstraction for its own sake.
- Adding a boundary solely to lower a metric number is not sufficient: the evaluator verifies isolation against a *declared* boundary but explicitly does not judge whether the boundary is justified. The justification here rests on the observed duplication and consumer coupling, the rehearsal's reduced affected scope, and preserved observable behavior.
- Dynamic auto-discovery/registration (`importlib`, `__import__`) would make the static coupling evaluator report `not-evaluated`; the adapter therefore stays static and explicit.

## 6. Verification artifact, governance, and approval

- Verification report: `framework/verifications/verification.p1.evolvability-improvement/0.1.0.json` (schema `framework/schemas/verification-report.schema.json`; `content_hash` `sha256:d6b401746532a44ef8992816f5df6247b4fa7529ac3566d02f21b2c8001bd4e3`; recommendation `accept`).
- Approval record: `framework/approvals/approval.p1.evolvability-improvement/0.1.0.json` — approver `pkking` (maintainer), `not_author_of` includes `verification.p1.evolvability-improvement`, pins the verification report `(ref, version, content_hash)`, review ref `pkking/software-fitness#38`, `previous_version: null`. The record is a non-author governance pin: the candidate and evidence commits are authored by `External Proposer` / `lichaoran`, not `pkking`.
- Candidate branch stays unmerged; adoption remains under maintainer control.
- Reused evidence artifacts (pinned in the report's `evidence`): `baseline.p0.software-fitness@0.1.0`, `validation.config.p1-evolvability@0.1.0`, `report.p1.evolvability@0.1.0`, and the three approved evolvability evaluator manifests.

## 7. Limitations and uncertainty

- The declared consumer boundary is a project design declaration supplied through `evaluator_config`; the domain-boundary evaluator checks isolation against it but does not judge whether the abstraction is justified (justification is documented above and is a maintainer review decision).
- The coupling evaluator counts static direct import dependents only; it does not capture intra-module change propagation or runtime wiring.
- The representative future change is a simulated rehearsal applied in disposable git clones, not a production change; its affected-scope counts and executed checks are supplemental evidence to the approved evaluator verdicts.
- The behavior-preserving-change evaluator validates declared scenario/check records and does not execute tests itself; the rehearsal checks were executed separately in both modified clones.
- One representative future change does not establish evolvability improvement for every future change.
- The candidate adds one adapter module and one import indirection; the benefit depends on consumers importing through the boundary rather than bypassing it (enforced by `test_evaluation_api.py` for the three current consumers).
- Python-only static analysis, project-chosen thresholds, and one declared boundary limit the scope of the claim.

## 8. Recommendation

**Accept** `candidate/p1-evolvability-improvement` (`88ad1327dd93b553e78c4c4bffcf1a4b188d734bba1a87b890c32961d715215e`) as a verified bounded evolvability improvement for the representative future change, conditional on maintainer review and the non-author approval record above. Do not merge the candidate branch automatically; keep it pushed as proposal evidence. The verification actor does not merge or approve candidate branches.

## 9. Reproduce

```bash
python3 docs/dimensions/measure_evolvability_improvement.py
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1.evolvability.json \
  --heldout-dir <heldout-p1-evolvability-checkout>/framework/validation/heldout \
  --format text
```
