# Governance model sketch (PROTOTYPE)

> **PROTOTYPE / THROWAWAY.** Sketch of how approval, versioning, hashing, and
> held-out protection could work with git as the only service. React to it in
> ticket [#18](https://github.com/pkking/software-fitness/issues/18).

## Actors

| Actor | May do | May not do |
|---|---|---|
| Maintainer / approver | approve PRs, merge, write `approval-record`, change criteria/thresholds/gates/held-out set | — |
| Proposing actor (developer or external agent) | propose software changes, propose evaluator/criterion revisions as a PR | silently change approved criteria, evaluator versions, thresholds, mandatory gates, or held-out cases |
| Evaluator author | author/revise evaluator manifests + implementations, submit for validation | approve their own revision |
| Consumer (CI, developer workflow, external agent) | read artifacts, verify hashes, run evaluators, consume findings | mutate approved artifacts |

One rule carries AT6: **the proposing actor's change is evaluated against
artifacts it cannot modify in the same change.**

## Three mechanisms

### 1. Git review is the approval surface

- Every artifact is a file in git; its `version` + `content_hash` are its
  identity.
- Approval = a maintainer's PR approval + merge, recorded as an
  `approval-record` artifact that pins `(kind, id, version, content_hash)` for
  each approved artifact plus the PR reference and the reviewed commit.
- No external service, no database: `gh pr view` / git log are the audit trail,
  the approval record is the machine-readable index into it.
- Approver must not be the author of the approved artifact (self-approval is
  rejected by the guard).

### 2. Versioned manifests + content hashes

- `content_hash = "sha256:" + sha256(canonical_json(artifact minus content_hash, signature, approval))`
  with canonical JSON = sorted keys, no whitespace, UTF-8.
- Any change to bytes → new `content_hash`; any change to an approved artifact
  → new `version` + new `approval-record` with `previous_version` lineage.
- Consumers verify: recompute hash → compare with the approval record → only
  then trust the artifact. A mismatch is a hard failure, never a warning.
- Hashes compose up the chain: criterion → evaluator manifest → evaluation run
  → baseline manifest → approval record. Editing an upstream artifact
  invalidates every downstream pin.

### 3. Protection of held-out cases, thresholds, and mandatory gates

Protected paths (example in `examples/protection-policy.example.json`):

```
criteria/     evaluators/     baseline/     heldout/     gates/
```

- A PR whose diff touches a protected path is rejected by a CI path guard
  **unless** it is approved by a maintainer other than the PR author *and*
  carries an `approval-record` pinning the new hashes.
- The proposing actor's candidate PR is scoped to source paths only; it cannot
  lower a threshold, drop a mandatory gate, or read/modify the held-out set.
- Held-out cases live outside the candidate's reach: a separate ref
  (`heldout/main`) or sealed archive whose content hash is pinned in the
  `approval-record`. Evaluation of a candidate checks out the approved held-out
  ref at the pinned hash; if the hash does not match, the run reports
  `unavailable`, never a silent pass.
- Mandatory gates (correctness/safety/security constraints) are declared with
  `change_control: approval-required`; a candidate that fails a gate cannot be
  accepted regardless of improvement elsewhere ("no local gain compensates").
- Evaluator lifecycle is separate from the software-optimization lifecycle:
  evaluator/criterion revisions are their own PRs with their own validation
  evidence and approval records, never bundled into a candidate change.

## Evaluation of a candidate (flow)

1. Candidate PR proposes a bounded source change; CI pins the approved
   criterion/evaluator/baseline hashes from the latest `approval-record`.
2. CI verifies hashes (fail on mismatch) and checks the protected-path guard.
3. Evaluators run on the candidate revision under the baseline's pinned
   conditions and budget; findings report `status`, evidence, scope, impact,
   uncertainty, and any `exception_applied`.
4. Mandatory gates are evaluated first; a gate failure rejects the candidate
   regardless of other findings.
5. The maintainer accepts/rejects in git review; accepted changes get a new
   baseline manifest + approval record with lineage to the previous version.

## Not yet specified

- Whether the held-out set is a separate ref, a separate repo, or an encrypted
  archive; how the CI job gets read access without exposing it to the proposer.
- Exact CI guard implementation and whether it is a required status check.
- Whether approval records are per-artifact or per-change-set (this prototype
  uses per-change-set with a list of approved artifacts).
