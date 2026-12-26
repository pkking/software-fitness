# GitHub Copilot repository instructions — Software Fitness

Software Fitness is a portable, evidence-backed, principle-driven software fitness evaluation framework. Its contracts are JSON Schema (draft 2020-12) + JSON artifacts with a canonical SHA-256 hash chain; the reference implementation is **Python 3 standard library only** (no third-party packages, no network, no credentials).

## Project conventions

- Outcomes are five-valued: `passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`. Never introduce an aggregate score.
- Criteria, evaluators, thresholds, validation cases/reports, baselines, verification reports, assessments, portability reports, and governance tooling are **protected paths**. Do not modify them without a new version, independent validation evidence, and a non-author maintainer approval record pinning new hashes.
- Never include verbatim copyrighted text in criteria or docs; use original paraphrases and bibliographic/chapter identifiers only, with no `quote` field (see `docs/ATTRIBUTION.md`).
- Declare criteria that cannot be reliably operationalized as `reliably_operationalizable: false`; route them to `not-evaluated`/`insufficient-evidence` instead of inventing rules.
- Python code: stdlib only, `pathlib`, explicit error handling (never swallow `JSONDecodeError` or broad exceptions), small cohesive functions (≤25 statements, ≤40 lines, nesting depth ≤3), small cohesive classes.
- JSON artifacts use stable ids, semantic versions, and canonical content hashes; re-stamp with `python3 framework/tools/content_hash.py stamp`.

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

## Where to look

- Full agent instructions: `AGENTS.md`
- Skill: `.github/skills/software-fitness/SKILL.md`
- Prompts: `.github/prompts/assess-fitness.prompt.md`, `.github/prompts/verify-improvement.prompt.md`
- Custom agent: `.github/agents/fitness-maintainer.agent.md`
- Governance: `docs/governance/README.md`, `framework/approvals/policy.software-fitness.p0.json`
- Acceptance evidence: `docs/acceptance/`
- MCP server: `scripts/fitness_mcp_server.py` (configured in `.vscode/mcp.json`)

## Workflow

1. Confirm the relevant criterion/evaluator/approval artifacts and existing evidence before editing.
2. For improvement work, create a candidate branch with behavior-preserving evidence and verify baseline vs candidate under identical approved evaluators/conditions; report benefit, adverse effects, cost, and uncertainty.
3. Do not merge candidate branches or approve your own yardstick changes.
4. Run the required checks and report results.
