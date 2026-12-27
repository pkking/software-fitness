---
description: Assess a repository at a pinned revision with approved criteria and evaluators
---

Assess the target repository using the Software Fitness portable contract. Read `AGENTS.md` and `.claude/skills/software-fitness/SKILL.md` first.

0. Quick scan (local path, default current directory, or GitHub repo):
   `python3 scripts/scan.py <target> --format json --output /tmp/scan.json`
1. Discover applicable criteria and approved evaluators:
   `python3 framework/tools/portable.py discover --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 --output /tmp/discover.json`
2. Evaluate the pinned revision (never a dirty working tree):
   `python3 framework/tools/portable.py evaluate --repo . --revision <pinned-sha> --baseline-id baseline.p0.software-fitness --baseline-version 0.1.0 --output /tmp/evaluate.json`
3. Retrieve traceable results:
   `python3 framework/tools/portable.py retrieve --input /tmp/evaluate.json`
4. Report findings with criterion/evaluator refs and hashes, concrete evidence, scope, impact, uncertainty, and explicit five-value statuses. No aggregate score, no competitive-superiority claims.
5. Expose coverage gaps and limitations; identify at least one confirmed actionable improvement opportunity. Do not modify protected paths.
