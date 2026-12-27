---
name: software-fitness
description: Assess software fitness with traceable criteria and approved evaluators, validate evaluator candidates on labeled and held-out cases, and verify candidate improvements against an accepted baseline without changing the yardstick.
---

# Software Fitness skill

Use this skill when you need to assess a repository's technical fitness, inspect approved criteria/evaluators, validate an evaluator change, or independently verify a candidate software improvement.

## Ground rules

- Contracts are JSON Schema (draft 2020-12) + JSON artifacts with canonical SHA-256 hashes; reference runtime is Python 3 stdlib only.
- Outcomes are five-valued: `passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`. Never invent an aggregate score.
- Protected paths (approved criteria, evaluator manifests/implementations, thresholds, validation cases/reports, baselines, verification/assessment/portability artifacts, governance tooling) require a new version + independent validation evidence + a non-author maintainer approval record pinning new hashes.
- Never include verbatim copyrighted text; only original paraphrases and bibliographic/chapter identifiers, no `quote` field.
- Held-out cases live on `heldout/*` branches, never merged; missing/tampered data → `unavailable`, never a pass.

## Quick scan (local directory, default current directory, or GitHub repo)

```bash
python3 scripts/scan.py                       # scan current directory
python3 scripts/scan.py /path/to/repo         # local repository
python3 scripts/scan.py owner/repo            # GitHub repository (default branch)
python3 scripts/scan.py https://github.com/owner/repo --ref <branch|tag|sha>
python3 scripts/scan.py . --dimension code-quality --format json --output report.json
```

Text report by default; `--format json` (`software-fitness-scan/1.0`) or `--format sarif`; `--fail-on failed` exits 2 when any finding fails. No aggregate score.

## Workflow

1. **Discover** applicable criteria and approved evaluators:
   ```bash
   python3 framework/tools/portable.py discover \
     --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
     --output /tmp/discover.json
   ```
2. **Evaluate** a pinned revision (not a dirty working tree):
   ```bash
   python3 framework/tools/portable.py evaluate \
     --repo . --revision <pinned-sha> \
     --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
     --output /tmp/evaluate.json
   ```
3. **Retrieve** traceable results and provenance:
   ```bash
   python3 framework/tools/portable.py retrieve --input /tmp/evaluate.json
   ```
4. **Report** findings with criterion/evaluator refs and hashes, concrete evidence, scope, impact, uncertainty, and coverage gaps. Distinguish not-applicable / not-evaluated / unavailable from failed.
5. **Verify improvements** with identical approved evaluators and conditions; run regression checks and the yardstick guard; recommend accept/reject/inconclusive. Never edit the yardstick during a comparison.
6. **Validate evaluator candidates** with `framework/tools/validate_evaluators.py` on public + held-out cases and compare metrics against thresholds.

## Useful commands

```bash
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
python3 framework/tools/fitness.py list --format json
python3 framework/tools/fitness.py verify
python3 framework/tools/fitness.py demo --format text
python3 framework/tools/fitness.py run --evaluator <id> --target <dir> --format json
```

## References

- `AGENTS.md`, `framework/README.md`, `docs/governance/README.md`
- Acceptance evidence: `docs/acceptance/`
- Dimension reports: `docs/dimensions/`
- Attribution/licensing: `docs/ATTRIBUTION.md`
