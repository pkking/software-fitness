# Software Fitness

**Evidence-backed, principle-driven software fitness evaluation — portable across languages, CI platforms, and agent runtimes.**

Software Fitness turns engineering principles into traceable, versioned evaluation criteria and reusable evaluators, then uses them to assess a repository, establish a reproducible baseline, and independently verify candidate improvements — without inventing an aggregate score or requiring a particular agent, model provider, or hosting service.

The framework itself is language/runtime-neutral: its contracts are JSON Schema (draft 2020-12) + JSON artifacts with a canonical SHA-256 hash chain, and its reference implementation is a dependency-free Python 3 standard-library runtime and CLI.

---

## What it does

| Capability | What you get |
|---|---|
| **Traceable criteria** | Principles derived from authorized sources with provenance, interpretation, applicability, authority, exceptions, observable evidence, compliance/violation/insufficient-evidence/non-applicability definitions, and approval-required thresholds. No verbatim copyrighted text and no `quote` field. |
| **Reusable evaluators** | Deterministic checks, evidence-backed semantic rubrics, and explicit unsupported routing for criteria that cannot be reliably operationalized. Every result carries criterion/evaluator version + content hash, evidence, and limitations. |
| **Independent validation** | Public + held-out labeled case sets, false-positive/false-negative/unknown/repeatability metrics, agreed thresholds, and tamper/missing held-out handling (`unavailable`, never a silent pass). |
| **Governance** | Versioned manifests, maintainer approval records pinning content hashes, self-approval rejection, retained prior versions, lineage, and a yardstick protection guard (`check_protection.py`). |
| **Reproducible assessment** | Pinned-revision baseline manifests with repeat runs, variability reporting, and explicit five-value outcomes: `passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`. No arbitrary aggregate score. |
| **Independent improvement verification** | Candidate revisions compared with an accepted baseline under identical approved evaluators and conditions, with regression checks and mandatory gates protected; accepted, rejected, and inconclusive recommendations remain reviewable. |
| **Portable consumption** | A JSON-in/JSON-out CLI contract (`discover` / `evaluate` / `retrieve` / `request`) with structured errors, usable by developers, CI, and external agents with their own runtime and credentials. |

Six quality dimensions are modelled: **performance efficiency**, **code quality**, **architecture fitness**, **evolvability**, **usability**, and **quality assurance**. Functional correctness, security, safety, and mandatory reliability obligations remain explicit constraints — a better score elsewhere cannot compensate for violating them.

---

## Scan a repository (local or GitHub)

`scripts/scan.py` is the one-command entry point. Its input is a code repository:

```bash
# Default: scan the current directory with all approved evaluators (24 across six dimensions)
python3 scripts/scan.py

# Scan any local repository path
python3 scripts/scan.py /path/to/repo

# Scan a GitHub repository (owner/repo or URL); default branch, or pin a branch/tag/commit with --ref
python3 scripts/scan.py pkking/workflows
python3 scripts/scan.py https://github.com/pkking/workflows --ref main
python3 scripts/scan.py https://github.com/pkking/workflows --ref 24a9c0a04e9d056197737f372c2f104f0ec9b4c1

# Useful options
python3 scripts/scan.py . --dimension code-quality        # restrict to one dimension
python3 scripts/scan.py . --evaluator evaluator.code-quality.complexity.small-functions.ast
python3 scripts/scan.py . --scope framework               # restrict to a sub-path
python3 scripts/scan.py . --config exceptions.json        # approved exception records
python3 scripts/scan.py . --format json --output report.json   # machine-readable output
python3 scripts/scan.py . --format sarif                  # SARIF 2.1.0 envelope
python3 scripts/scan.py . --fail-on failed                # CI mode: exit 2 when any finding fails
```

- **Default target:** the current directory (`.`) when no target is given.
- **Local directories** are scanned as the working tree with the git HEAD commit recorded (dirty working tree flagged) or a deterministic tree-hash when not a git repository.
- **GitHub repositories** accept `owner/repo`, `github.com/owner/repo`, `https://github.com/owner/repo[.git][/tree/<ref>]`, or `git@github.com:owner/repo.git`. Public repositories are fetched with the Python standard library (GitHub API + codeload tarball) into a temporary directory; private repositories need a token via `--token` or `GITHUB_TOKEN`/`GH_TOKEN` (optional, also raises rate limits).
- **Output:** text report by default (per-dimension status counts, non-passed findings with evidence/limitations, passed list), JSON (`software-fitness-scan/1.0`), or SARIF. Explicit five-value statuses; **no aggregate score**.
- **Exit codes:** `0` scan completed, `1` input/fetch/execution error, `2` scan completed and a finding matched `--fail-on`.

## Quick start

Requires **Python 3** (standard library only; no third-party packages).

```bash
# 1. Validate all artifacts and the canonical hash chain
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check

# 2. Run the test suite
python3 -m unittest discover -s framework/tests

# 3. Inspect approved criteria and evaluators
python3 framework/tools/fitness.py list --format json
python3 framework/tools/fitness.py verify

# 4. Run evaluator demos on compliant/violating fixtures
python3 framework/tools/fitness.py demo --format text

# 5. Evaluate a target tree with an evaluator (JSON result)
python3 framework/tools/fitness.py run \
  --evaluator evaluator.code-quality.complexity.small-functions.ast \
  --target framework --format json

# 6. Portable contract: discover → evaluate → retrieve
python3 framework/tools/portable.py discover \
  --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
  --output /tmp/discover.json
python3 framework/tools/portable.py evaluate \
  --repo . --revision <pinned-commit-sha> \
  --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 \
  --output /tmp/evaluate.json
python3 framework/tools/portable.py retrieve --input /tmp/evaluate.json

# 7. Governance guard (before opening a PR)
python3 framework/tools/check_protection.py --base main --head HEAD
```

`make portability-verify` runs the validation, hash-chain, test, and guard checks together.

---

## How it works

```text
Authorized source (edition/section, paraphrase-only)
        │
        ▼
Criterion  (framework/criteria/<id>/<version>.json)
        │  provenance · applicability · exceptions · observable evidence
        ▼
Evaluator manifest + implementation  (framework/evaluators/, framework/runtime/evaluators/)
        │  outcome + evidence + limitations · criterion/evaluator content hashes
        ▼
Independent validation  (public cases + held-out branch, FP/FN/repeatability/thresholds)
        │
        ▼
Maintainer approval record  (framework/approvals/, pins hashes, previous_version lineage)
        │
        ├──► Baseline assessment  (framework/baselines/, framework/runs/, repeat runs)
        │
        ├──► Candidate verification  (framework/verifications/, accept/reject/inconclusive)
        │
        └──► Six-dimension assessment  (framework/assessments/, no aggregate score)
```

Key invariants:

- **Hashes compose:** `content_hash = "sha256:" + sha256(canonical_json(artifact))` (sorted keys, no whitespace, UTF-8), excluding `content_hash` / `signature` / `approval`. References use `{ref, version, content_hash}` from criterion → evaluator → run → baseline → approval.
- **Outcomes are explicit:** `passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`. Ambiguous and out-of-scope inputs are never forced into pass/fail.
- **Unsupported is a first-class outcome:** criteria that need human/domain context (e.g. comment-vs-refactor judgment, user-task validation) declare `reliably_operationalizable: false` and are routed to `not-evaluated`/`insufficient-evidence`.
- **The yardstick is protected:** approved criteria, evaluators, thresholds, validation configs/cases, baselines, verification reports, and governance tooling are protected paths; changes require a non-author maintainer approval record pinning new hashes and passing validation evidence. Self-approval is rejected.

---

## Repository layout

```text
.
├── README.md                     # this file
├── AGENTS.md                     # agent instructions (Codex/Copilot/any agent)
├── CLAUDE.md                     # Claude Code project memory
├── framework/
│   ├── schemas/                  # JSON Schema draft 2020-12 contracts
│   ├── criteria/<id>/<version>.json
│   ├── evaluators/<id>/<version>.json + fixtures/
│   ├── validation/               # configs, public labeled cases, reports, adaptations
│   ├── runs/                     # evaluation runs and findings
│   ├── baselines/                # reproducible baseline manifests
│   ├── verifications/            # candidate comparison reports
│   ├── assessments/              # six-dimension assessment reports
│   ├── approvals/                # approval records + protection policy
│   ├── portability/              # portability comparability report
│   ├── runtime/                  # Python 3 stdlib reference runtime
│   ├── tools/                    # CLI: fitness.py, portable.py, validate.py, …
│   └── tests/                    # stdlib unittest suite
├── docs/
│   ├── acceptance/               # P0/P1 acceptance evidence packs
│   ├── dimensions/               # per-dimension principles, evidence, limitations
│   ├── governance/               # approval model, guard, finding evidence
│   ├── baselines/ assessments/ verification/ reuse/ portability/ usability/ performance/
│   ├── agents/                   # tracker conventions + execution DAG
│   └── ATTRIBUTION.md            # source attribution & licensing boundary
├── performance/ usability/ qa/   # empirical measurement evidence
├── scripts/                      # repo scan CLI, MCP server, agent hook helper
├── .github/                      # Copilot instructions/prompts/agents/skills/hooks + CI workflows
├── .claude/ .codex/ .agents/     # Claude Code and Codex primitives
├── .mcp.json .vscode/mcp.json    # MCP server configuration
├── Makefile
└── LICENSE
```

---

## Agent-native integration

This repository ships repository-scoped primitives for GitHub Copilot, Claude Code, and OpenAI Codex, all backed by the same stdlib CLI and JSON contracts:

| Primitive | GitHub Copilot | Claude Code | OpenAI Codex |
|---|---|---|---|
| Instructions | `.github/copilot-instructions.md`, `.github/instructions/python.instructions.md`, `AGENTS.md` | `CLAUDE.md`, `.claude/rules/yardstick-protection.md` | `AGENTS.md` |
| Saved prompts | `.github/prompts/assess-fitness.prompt.md`, `.github/prompts/verify-improvement.prompt.md` | `.claude/commands/assess-fitness.md`, `.claude/skills/software-fitness/SKILL.md` | `.agents/skills/software-fitness/SKILL.md` |
| Custom agents | `.github/agents/fitness-maintainer.agent.md` | `.claude/agents/fitness-maintainer.md` | `.codex/agents/fitness-maintainer.toml` |
| Skills | `.github/skills/software-fitness/SKILL.md` | `.claude/skills/software-fitness/SKILL.md` | `.agents/skills/software-fitness/SKILL.md` |
| MCP config | `.vscode/mcp.json` | `.mcp.json` | `.codex/config.toml` |
| Agent hooks | `.github/hooks/fitness-guard.json` | `.claude/settings.json` | `.codex/hooks.json` |

### MCP server

`scripts/fitness_mcp_server.py` is a minimal stdio MCP server (JSON-RPC 2.0, stdlib only, read-only, no network) exposing the framework's capability to any MCP client:

- `fitness_list_criteria` — list criteria with version, status, direction, operationalization
- `fitness_list_evaluators` — list evaluator manifests with status, kind, criterion refs
- `fitness_validate` — run schema/hash-chain validation and return the result
- `fitness_run_evaluator` — run one approved evaluator on a target tree
- `fitness_scan` — scan a local repository directory (default: current directory) or GitHub repository (`owner/repo` or URL)
- `fitness_discover` / `fitness_evaluate` — portable contract discovery and pinned-revision evaluation

Try it directly:

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  | python3 scripts/fitness_mcp_server.py
```

### Agent hooks

`.github/hooks/fitness-guard.json`, `.claude/settings.json`, and `.codex/hooks.json` invoke `python3 scripts/agent_post_edit_check.py` after edits — a fast stdlib check running artifact validation and the canonical hash-chain check, so broken JSON or unstamped hashes are caught before hand-off.

### Using the framework from any agent

Any agent can consume the same approved capability through the plain CLI:

```bash
python3 framework/tools/portable.py request --input request.json --output result.json
```

Structured errors are returned with distinct exit codes: `SCOPE_ERROR` (3), `MISSING_EVIDENCE` (4), `ACCESS_DENIED` (5), `EXECUTION_FAILURE` (6). No framework service, credentials, or agent runtime is required.

---

## Evidence and acceptance

- **P0 acceptance (AT1–AT7, requirements #2–#7):** `docs/acceptance/p0-acceptance.md`
- **P1 acceptance (AT8–AT11, requirements #8, #9, #10–#15):** `docs/acceptance/p1-acceptance.md` + `docs/acceptance/p1-acceptance-addendum.md`
- **Governance and guard:** `docs/governance/README.md`, `framework/approvals/policy.software-fitness.p0.json`
- **Dimensions:** `docs/dimensions/*.md`
- **Portability:** `docs/portability/README.md`, `framework/portability/portability-report.p0/0.1.0.json`
- **Six-dimension assessment:** `docs/assessments/p1-six-dimension.md`

Current state on `main`: 24 approved criteria/evaluators across six dimensions, 232 stdlib tests passing, schema validation + canonical hash chain consistent, protection guard green, and public/held-out validation harnesses at agreement 1.0 with zero false positives/negatives on the labeled case sets.

---

## Governance: changing the yardstick

Approved criteria, evaluators, thresholds, validation case sets/reports, baselines, verification reports, and governance tooling are protected. To change them:

1. Propose the change on a branch with a new version (do not overwrite an approved version).
2. Add independent validation evidence (public + held-out, unchanged thresholds) and a new approval record (`framework/approvals/<id>/<version>.json`) pinning the new `(ref, version, content_hash)` with `previous_version` lineage.
3. A **non-author maintainer** approves; self-approval is rejected by `check_protection.py`.
4. Run `python3 framework/tools/check_protection.py --base main --head HEAD` — it must report `YARDSTICK PROTECTION: OK`.

Held-out case sets live on separate `heldout/*` branches that are never merged; their manifest hashes are pinned in validation configs and approval records. Missing or tampered held-out data yields `unavailable`, never a silent pass.

---

## Responsible use and limitations

- **No aggregate score:** dimension-level evidence, uncertainty, coverage gaps, and non-applicability are reported instead of a single competitive score.
- **Python-only reference evaluators:** non-Python targets return `unavailable`/`unsupported`; semantic criteria use deterministic rubrics as documented approximations, not human semantic equivalence.
- **Licensing:** only original paraphrases, bibliographic facts, and chapter/section identifiers are stored. Contributors asserting source-grounded claims must hold an authorized copy of the cited edition. See `docs/ATTRIBUTION.md`.
- **Recorded limitations:** non-blind labelers, held-out branch separation is not access control, finite hand-authored case sets, architecture dimension may be `not-applicable` on repositories without architecture records, usability scenarios are scripted proxies without human participants, single-machine performance measurements, non-equivalent cross-project comparisons, and CI workflows defined but not executed on GitHub-hosted runners.

---

## License

MIT — see `LICENSE`. Original repository content only; source works cited in `docs/ATTRIBUTION.md` are not redistributed. This project is not affiliated with or endorsed by the authors or publishers of those works.
