# AGENTS.md — Software Fitness

Instructions for AI coding agents working in this repository (OpenAI Codex, GitHub Copilot, Claude Code, or any other agent). Read this before editing.

## What this repository is

Software Fitness is a **portable, evidence-backed, principle-driven software fitness evaluation framework**. It turns engineering principles into versioned criteria and evaluators, validates those evaluators on labeled + held-out cases, governs changes through hash-pinned approval records, assesses repositories at pinned revisions, and independently verifies candidate improvements.

- Contracts: JSON Schema (draft 2020-12) + JSON artifacts with a canonical SHA-256 hash chain.
- Reference implementation: **Python 3 standard library only** (no third-party packages, no network, no credentials).
- Dimensions: performance efficiency, code quality, architecture fitness, evolvability, usability, quality assurance.
- Outcomes are five-valued: `passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`. There is **no aggregate score**.

## Golden rules (do not violate)

1. **Never silently change the yardstick.** Approved criteria, evaluator manifests, evaluator implementations, thresholds, validation configs/cases/reports, baselines, verification reports, assessments, portability reports, and governance tooling are protected paths. Changing them requires a new version + validation evidence + a non-author maintainer approval record pinning the new content hashes. Self-approval is rejected.
2. **No verbatim copyrighted text.** Criteria may contain only original paraphrases, bibliographic facts, and chapter/section identifiers as citation identifiers. Never add book body text, code listings, figures, tables, or a `quote` field. See `docs/ATTRIBUTION.md`.
3. **Do not invent confidence.** If a criterion cannot be reliably operationalized from code alone, declare it `reliably_operationalizable: false` and route it to `not-evaluated` / `insufficient-evidence` — do not manufacture a rule or threshold.
4. **No aggregate score and no metric gaming.** Report dimension-level evidence, scope, impact, uncertainty, non-applicability, and coverage gaps. Never split code artificially or game thresholds to improve a metric.
5. **Preserve mandatory gates.** Correctness, security, safety, reliability, regression checks, hash chain, and validation evidence must stay intact when proposing a change.
6. **Held-out cases stay out of `main`.** Held-out sets live on `heldout/*` branches, pinned by manifest hash; missing/tampered held-out data must yield `unavailable`, never a pass.
7. **Python 3 stdlib only** for runtime/CLI/tests. JSON artifacts use canonical hashing (`sort_keys`, no whitespace, UTF-8; excludes `content_hash`/`signature`/`approval`).
8. **Keep changes minimal and reviewable.** One concern per commit; do not reformat unrelated files.

## Required checks before finishing

```bash
python3 framework/tools/validate.py                  # schemas + artifact rules + hash chain
python3 framework/tools/content_hash.py check        # canonical hash chain consistency
python3 -m unittest discover -s framework/tests      # full stdlib test suite
python3 framework/tools/check_protection.py --base main --head HEAD   # yardstick guard
```

If you changed an artifact, re-stamp its hash first: `python3 framework/tools/content_hash.py stamp`.
If you changed evaluators/criteria/validation, also run the relevant harness, e.g.:

```bash
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p0.json \
  --heldout-dir <checkout of heldout/p0-v1>/framework/validation/heldout \
  --format text
```

`make portability-verify` runs the core checks together.

## Repository map

| Path | Purpose |
|---|---|
| `framework/schemas/` | JSON Schema contracts for every artifact kind |
| `framework/criteria/<id>/<version>.json` | Approved/versioned criteria (principle provenance embedded) |
| `framework/evaluators/<id>/<version>.json` + `fixtures/` | Evaluator manifests + compliant/violating/ambiguous fixtures |
| `framework/runtime/` + `framework/runtime/evaluators/` | Python 3 stdlib reference runtime and evaluator implementations |
| `framework/validation/` | Configs, thresholds, public labeled cases, reports, adaptations |
| `framework/runs/` `baselines/` `verifications/` `assessments/` `portability/` | Recorded evidence artifacts |
| `framework/approvals/` | Approval records + protection policy (`policy.software-fitness.p0.json`) |
| `framework/tools/` | CLI entry points: `fitness.py`, `portable.py`, `validate.py`, `content_hash.py`, `validate_evaluators.py`, `verify_candidate.py`, `check_protection.py` |
| `framework/tests/` | Stdlib `unittest` suite |
| `docs/` | Acceptance packs, dimension reports, governance, tracker conventions, attribution |
| `scripts/` | Scan CLI (`scan.py`), MCP server (`fitness_mcp_server.py`), agent hook helper (`agent_post_edit_check.py`) |
| `.github/`, `.claude/`, `.codex/`, `.agents/`, `.vscode/`, `.mcp.json` | Agent-native primitives for Copilot, Claude Code, and Codex |

## Common tasks

### Scan a repository (local directory, default current directory, or GitHub repo)

```bash
python3 scripts/scan.py                       # current directory, all 24 approved evaluators
python3 scripts/scan.py /path/to/repo         # local repository path
python3 scripts/scan.py owner/repo            # GitHub repository (default branch)
python3 scripts/scan.py https://github.com/owner/repo --ref <branch|tag|sha>
python3 scripts/scan.py . --dimension code-quality --format json --output report.json
python3 scripts/scan.py . --fail-on failed    # exit 2 when any finding fails
```

`scripts/scan.py` prints a text report by default (JSON `software-fitness-scan/1.0` or SARIF with `--format`), records the pinned revision/scope, and reports explicit five-value statuses with evidence/limitations and **no aggregate score**. GitHub fetching uses the public GitHub API + codeload tarball via stdlib; set `GITHUB_TOKEN`/`GH_TOKEN` or `--token` for private repos or higher rate limits.

### Assess a repository at a pinned revision

```bash
python3 framework/tools/portable.py discover \
  --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
  --output /tmp/discover.json
python3 framework/tools/portable.py evaluate \
  --repo . --revision <pinned-sha> \
  --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
  --output /tmp/evaluate.json
python3 framework/tools/portable.py retrieve --input /tmp/evaluate.json
```

Structured error exit codes: `SCOPE_ERROR` (3), `MISSING_EVIDENCE` (4), `ACCESS_DENIED` (5), `EXECUTION_FAILURE` (6).

### List/verify/run evaluators

```bash
python3 framework/tools/fitness.py list --format json
python3 framework/tools/fitness.py verify
python3 framework/tools/fitness.py demo --format text
python3 framework/tools/fitness.py run --evaluator <evaluator-id> --target <dir> --format json
```

### Propose a bounded software improvement

1. Find a confirmed finding from a baseline/assessment with concrete file:line evidence.
2. Work on a candidate branch (e.g. `candidate/<name>`), keep behavior-preserving evidence (tests before/after), and do not touch protected paths.
3. Verify baseline vs candidate with identical approved evaluators/conditions using `framework/tools/verify_candidate.py` / `framework/runtime/verification.py`; report benefit, adverse effects, cost, and uncertainty.
4. Adoption remains the maintainer's decision. Do not merge candidate branches yourself.

### Propose an evaluator/criteria revision

1. New version directory/file (never overwrite an approved version).
2. Add a confirmed finding document under `docs/governance/` (concrete snippet + criterion clause).
3. Add independent validation evidence on **unchanged** public + held-out case sets and thresholds, plus a regression case in a new public case-set version.
4. Add an approval record under `framework/approvals/<id>/<version>.json` with `previous_version` lineage, approver `pkking`/maintainer, `not_author_of` the new artifact ids, and a review ref.
5. Run `check_protection.py` and confirm `YARDSTICK PROTECTION: OK`.

## Coding conventions

- **Python:** 3 stdlib only; `pathlib`; explicit error handling (do not swallow `JSONDecodeError` or broad exceptions); functions should respect approved limits (≤25 statements, ≤40 lines, nesting depth ≤3); classes small and cohesive.
- **JSON artifacts:** stable ids (`criterion.<dimension>.<topic>`, `evaluator.<dimension>.<topic>.<kind>`, `approval.<...>`), semantic versions, canonical content hashes, no comments in JSON.
- **Docs:** keep evidence reproducible (commands + pinned revisions + hashes), record limitations honestly, never claim competitive superiority from a score.
- **Tests:** add/adjust stdlib `unittest` tests under `framework/tests/`; avoid hardcoding counts that break when new dimensions are added — derive from manifests/configs where practical.

## Governance reference

- Protection policy: `framework/approvals/policy.software-fitness.p0.json`
- Guard: `framework/tools/check_protection.py`, CI workflow `.github/workflows/protect-yardstick.yml`
- Acceptance evidence: `docs/acceptance/p0-acceptance.md`, `docs/acceptance/p1-acceptance.md`, `docs/acceptance/p1-acceptance-addendum.md`
- Source attribution and licensing boundary: `docs/ATTRIBUTION.md`
- Tracker conventions: `docs/agents/issue-tracker.md`; execution DAG: `docs/agents/dag.md`

## Skills, prompts, agents, MCP, hooks

- Reusable skill: `.github/skills/software-fitness/SKILL.md`, `.claude/skills/software-fitness/SKILL.md`, `.agents/skills/software-fitness/SKILL.md`
- Prompts: `.github/prompts/assess-fitness.prompt.md`, `.github/prompts/verify-improvement.prompt.md`, `.claude/commands/assess-fitness.md`
- Custom agent: `.github/agents/fitness-maintainer.agent.md`, `.claude/agents/fitness-maintainer.md`, `.codex/agents/fitness-maintainer.toml`
- Scan CLI: `scripts/scan.py` (local path, default current directory, or GitHub repo)
- MCP server: `scripts/fitness_mcp_server.py` configured in `.vscode/mcp.json`, `.mcp.json`, `.codex/config.toml` (tools include `fitness_scan`)
- Hooks: `.github/hooks/fitness-guard.json`, `.claude/settings.json`, `.codex/hooks.json` → `scripts/agent_post_edit_check.py`
