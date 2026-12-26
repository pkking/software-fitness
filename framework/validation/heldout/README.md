# Held-out split for P1 cross-project reuse (branch heldout/p1-reuse)

**Ticket:** pkking/software-fitness#34
**Never merged to main.**

This branch holds the held-out labeled case split used by
`framework/validation/config.p1-reuse.v0.1.json` and
`config.p1-reuse.v0.2.json` on branch `p1/reuse`.

- Manifest: `manifest.p1.reuse.json` (`heldout.p1.reuse@0.1.0`), canonical
  content hash pinned in both reuse validation configs:
  `sha256:72b743bb78b47c5a5e785554e99420c375c1c8a0edaeb1309d84f9c24cf12b8f`.
- 24 cases: 5 unchanged P0 held-out case sets (context, duplication,
  do-one-thing, intent, naming) copied from `heldout/p0-v1` plus the adapted
  small-functions case set `cases.heldout.small-functions.workflows` v0.1.0
  (4 cases: compliant qualified-method exception, violating unqualified
  sibling, ambiguous partial parse, out-of-scope docs-only).
- Protection: branch separation plus manifest hash pinning; missing or
  mismatched data yields `unavailable`, never a pass. GitHub repository
  collaborators can read all branches, so this is not access control.
- Labels: authored from the approved criterion artifact
  `criterion.code-quality.complexity.small-functions@0.1.0` and the P1
  adaptation record, frozen before comparing evaluator v0.1.0 and v0.3.0.
