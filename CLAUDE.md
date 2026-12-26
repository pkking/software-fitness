# CLAUDE.md — Software Fitness

See @AGENTS.md for the full agent instructions. Key points for Claude Code:

## Project

Portable, evidence-backed, principle-driven software fitness evaluation. Contracts are JSON Schema (draft 2020-12) + JSON artifacts with a canonical SHA-256 hash chain; reference implementation is **Python 3 stdlib only**. Six dimensions, 24 approved criteria/evaluators, five-valued outcomes, **no aggregate score**.

## Golden rules

- **Never silently change the yardstick:** approved criteria, evaluators, thresholds, validation cases/reports, baselines, verification/assessment/portability artifacts, and governance tooling are protected paths. Changes need a new version + independent validation evidence + a non-author maintainer approval record pinning new hashes (self-approval rejected).
- **No verbatim copyrighted text** in criteria; original paraphrases + bibliographic/chapter identifiers only, no `quote` field (`docs/ATTRIBUTION.md`).
- **Do not manufacture rules** for criteria that need human context; declare `reliably_operationalizable: false` and route to `not-evaluated`/`insufficient-evidence`.
- **Preserve mandatory gates** (correctness, security, safety, reliability, regression checks, hash chain, validation evidence).
- **Held-out cases stay off `main`** (`heldout/*` branches, hash pinned); tamper/missing → `unavailable`, never pass.

## Commands

```bash
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/check_protection.py --base main --head HEAD
python3 framework/tools/fitness.py list --format json
python3 framework/tools/fitness.py verify
python3 framework/tools/portable.py discover --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 --output /tmp/discover.json
```

After editing an artifact, re-stamp with `python3 framework/tools/content_hash.py stamp`.

## Where things live

- `framework/` — schemas, criteria, evaluators, runtime, validation, runs, baselines, verifications, assessments, approvals, tools, tests
- `docs/` — acceptance evidence, dimension reports, governance, attribution, tracker conventions
- `scripts/fitness_mcp_server.py` — stdlib MCP server (read-only tools)
- `.claude/skills/software-fitness/SKILL.md` — project skill; `.claude/commands/assess-fitness.md` — saved prompt; `.claude/agents/fitness-maintainer.md` — subagent
- `.claude/rules/yardstick-protection.md` — path-specific rule for protected artifacts

## Workflow

1. Read the relevant criterion/evaluator/approval artifacts before proposing changes.
2. Keep candidate improvements behavior-preserving with tests before/after; verify baseline vs candidate under identical approved evaluators/conditions; report benefit, adverse effects, cost, uncertainty.
3. Leave adoption to the maintainer; do not merge candidate branches yourself.
4. Finish by running the required checks above and reporting their results.
