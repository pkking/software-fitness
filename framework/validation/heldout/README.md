# Held-out validation cases (branch `heldout/p0-v1`)

This branch holds the held-out split for P0 evaluator validation (ticket #21).
It is **never merged into `main`**. The manifest `manifest.p0.v1.json` pins the
canonical content hash of every held-out case set; the manifest's own canonical
content hash is pinned in `framework/validation/config.p0.json` on the
`validation/p0` branch.

- `manifest.p0.v1.json` — split manifest (id `heldout.p0.v1`, version `0.1.0`).
- `cases/<criterion-id>/0.1.0.json` — independently labeled held-out case sets,
  one per approved criterion v0.1.0, covering compliant, violating, ambiguous,
  and out-of-scope examples.

## Protection limits (explicit)

Branch separation keeps held-out cases out of `main` and out of the normal
candidate-generation workspace. **GitHub repository collaborators can read all
branches**, so this is not access control: a collaborator or an agent with repo
read access could inspect `heldout/p0-v1`. The residual risk is documented in
`framework/validation/README.md` on `validation/p0`; stronger separation
(separate repository or sealed archive) is out of scope for P0.

The validation harness verifies the pinned manifest hash and every case-set
hash before use. If the held-out checkout is missing or any hash mismatches,
the harness reports held-out validation as `unavailable` — never a silent pass.
