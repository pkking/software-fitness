---
description: Assess a repository at a pinned revision with approved criteria and evaluators
mode: agent
---

Assess the target repository using the Software Fitness portable contract. Follow `AGENTS.md` and `.github/skills/software-fitness/SKILL.md`.

Steps:

0. Quick scan (local path, default current directory, or GitHub repo):
   `python3 scripts/scan.py <target> --format json --output /tmp/scan.json`
1. Read `AGENTS.md` and the approved baseline/validation configuration you will use (default `baseline.p0.software-fitness@0.1.0`).
2. Discover applicable criteria and approved evaluators:
   `python3 framework/tools/portable.py discover --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 --output /tmp/discover.json`
3. Evaluate the pinned revision (never an uncommitted working tree):
   `python3 framework/tools/portable.py evaluate --repo . --revision <pinned-sha> --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 --output /tmp/evaluate.json`
4. Retrieve traceable results and provenance:
   `python3 framework/tools/portable.py retrieve --input /tmp/evaluate.json`
5. Report findings with criterion references, concrete evidence (file:line / measurements), affected scope, impact, uncertainty, and explicit statuses (`passed`, `failed`, `not-applicable`, `not-evaluated`, `unavailable`). Do **not** produce an aggregate score or claim competitive superiority.
6. Expose coverage gaps and limitations; if the command fails, report the structured error (`SCOPE_ERROR`, `MISSING_EVIDENCE`, `ACCESS_DENIED`, `EXECUTION_FAILURE`) honestly.
7. Identify at least one confirmed, actionable improvement opportunity with evidence, and do not modify protected paths.
