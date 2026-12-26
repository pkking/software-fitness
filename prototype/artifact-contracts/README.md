# PROTOTYPE — framework artifact contracts and approval model

> **PROTOTYPE / THROWAWAY.** Draft for reaction, not a spec. Branch
> `prototype/artifact-contracts`, ticket
> [#18](https://github.com/pkking/software-fitness/issues/18).
> Nothing here is adopted; every file carries `"prototype": true`.
> All principle text is **original placeholder paraphrase** — no book text is
> reproduced. Source edition/section values are placeholders pending #17.

A cheap, concrete take on the language/runtime-neutral file contracts for the
P0 loop: principles/criteria, evaluator manifests, evaluation runs/findings,
baseline manifests, approval records — plus a sketch of the governance model
(git review + versioned manifests + content hashes + held-out protection).

## Layout

```
prototype/artifact-contracts/
├── README.md                         # this file: what to react to + open questions
├── governance.md                     # approval model sketch (actors, hashing, protected paths)
├── schemas/                          # JSON Schema draft 2020-12, one per artifact
│   ├── criterion.schema.json
│   ├── evaluator-manifest.schema.json
│   ├── evaluation-run.schema.json
│   ├── baseline-manifest.schema.json
│   └── approval-record.schema.json
├── examples/                         # one filled example of each artifact
│   ├── criterion.example.json
│   ├── evaluator-manifest.example.json
│   ├── evaluation-run.example.json
│   ├── baseline-manifest.example.json
│   ├── approval-record.example.json
│   └── protection-policy.example.json   # sketch only, no schema yet
└── tools/
    └── content_hash.py               # stdlib-only: stamp + verify the hash chain
```

## One-command check

```
python3 prototype/artifact-contracts/tools/content_hash.py check
```

Recomputes every example's canonical content hash and verifies that every
cross-artifact reference (`ref` + `version` + `content_hash`) matches the
referenced example. Stdlib only — the point is that a consumer needs no runtime
beyond a JSON parser and SHA-256.

## Notes on the examples

- Hashes are real and were stamped by `tools/content_hash.py stamp`; re-run
  `check` after any edit to see the chain break and be re-stamped.
- The `evaluation-run` example is repeat run `r1`; the baseline lists `r1..r3`
  and `r2`/`r3` are omitted from this prototype for brevity.
- All observed numbers, validation counts, PR refs, and provenance
  edition/section values are **placeholders** — illustrative shape, not a real
  measurement.
- `examples/protection-policy.example.json` is a sketch of the held-out /
  threshold / gate protection model; it has no schema yet.

## Provisional choices this prototype takes a position on

| Question | Prototype's position | Why |
|---|---|---|
| Schema language | JSON Schema draft 2020-12 | Machine-checkable, language-neutral, no runtime |
| Example encoding | JSON (valid YAML 1.2 too) | Parses with Python stdlib; keeps hashing dependency-free |
| Content hash | SHA-256 over canonical JSON (`sort_keys`, no whitespace, UTF-8), excluding `content_hash` and `signature`/`approval` blocks | Formatting edits don't churn hashes; artifact hashes can reference each other |
| Principle vs criterion | One `criterion` artifact with the principle block embedded | Provenance travels with the rule; splitting is an open question |
| Findings | Inside an `evaluation-run` artifact (`findings[]`) | A run is the reproducibility unit; findings are its rows |
| Status vocabulary | `passed \| failed \| not-applicable \| not-evaluated \| unavailable` | Matches AT4/R5 wording; no aggregate score |
| Approval | Git PR approval by a maintainer + an `approval-record` file pinning hashes | Git review is the only approval surface; no external service |

## Open questions for the maintainer

1. **YAML vs JSON Schema / encoding.** JSON Schema + JSON examples here (stdlib
   hashable, JSON is valid YAML). Would you rather author artifacts in YAML
   (readable diffs, but the Python stdlib reference CLI then needs a YAML parser
   or a vendored subset)? Or JSON Schema for validation + YAML for authoring?
2. **Single file vs directory layout.** This prototype is one artifact per file
   in a flat `examples/`-style tree. Real repo layout could be
   `criteria/<id>/<version>.json`, or one index file per dimension, or
   `criterion` as Markdown + front matter for reviewability. Which reads best in
   a PR diff?
3. **How hashes are computed / canonicalized.** Canonical JSON over the parsed
   object (excludes `content_hash`, `signature`, `approval` blocks) vs hashing
   raw file bytes vs a JCS (RFC 8785) profile. Canonical-JSON excludes
   formatting churn but needs every consumer to canonicalize identically; raw
   bytes are trivial but churn on reformat. Also: is the hash of a *set* of
   artifacts a Merkle root, or per-file hashes listed in the approval record?
4. **Principle and criterion: one artifact or two?** Currently the principle
   (source + edition + section + interpretation + authority) is embedded in the
   criterion. Two artifacts would let one principle spawn several criteria with
   independent versions — at the cost of an extra indirection.
5. **How approval and held-out protection are expressed.** Proposal in
   `governance.md`: (a) approval = maintainer PR approval + `approval-record`
   file pinning exact hashes; (b) protected paths (`criteria/`, `evaluators/`,
   `baseline/`, `heldout/`, `gates/`) that the proposing actor cannot change —
   enforced by a CI path guard that requires a second maintainer approval and an
   approval record; (c) held-out cases in a separate ref/archive whose hash is
   pinned in the approval record. Is a path-based guard in CI enough, or do you
   want the held-out set in a separate repository/branch with no read access for
   the proposing actor?
6. **Exception records.** Exceptions live in the `approval-record` and are
   referenced from findings (`exception_applied`). Should exceptions instead be
   first-class artifacts with their own expiry and re-approval, or stay inline?
7. **Thresholds and mandatory gates.** Thresholds sit in the criterion and are
   marked `change_control: approval-required`; mandatory gates are sketched in
   `protection-policy.example.json`. Should gates be a separate artifact type
   with their own schema, or a field on the criterion?
8. **Identity of actors.** `approver.identity` is a GitHub login here. Is git
   commit authorship + PR approval record sufficient, or do you want a signed
   approval (e.g. signed commit / detached signature) on the approval record?
9. **Where these files live in the repo** (`framework/`, `contracts/`,
   `prototype/` → promoted path) and whether the reference CLI owns a
   `validate` command against these schemas.
