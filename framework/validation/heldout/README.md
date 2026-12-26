# Held-out validation cases (branch `heldout/p1-quality-assurance`)

This branch holds the held-out split for P1 quality-assurance evaluator
validation (ticket #33). It is **never merged into `main`**. The manifest
`manifest.p1.v1.json` pins the canonical content hash of every held-out case
set; the manifest's own canonical content hash is pinned in
`framework/validation/config.p1.quality-assurance.json` on branch
`p1/quality-assurance`.

- `manifest.p1.v1.json` — split manifest (id `heldout.p1.v1`, version `0.1.0`).
- `cases/<criterion-id>/0.1.0.json` — independently labeled held-out case sets,
  one per quality-assurance criterion v0.1.0, covering compliant, violating,
  ambiguous, and out-of-scope examples (4 cases each, 12 total).

## Protection limits (explicit)

Branch separation keeps held-out cases out of `main` and out of the normal
candidate-generation workspace. **GitHub repository collaborators can read all
branches**, so this is not access control. The validation harness verifies the
pinned manifest hash and every case-set hash before use; missing or mismatched
held-out data is reported `unavailable` — never a silent pass.
