---
description: Independently verify a candidate improvement against an accepted baseline
mode: agent
---

Independently verify a candidate revision against an accepted baseline using unchanged approved criteria, evaluators, thresholds, and mandatory gates. Follow `AGENTS.md` and `docs/governance/README.md`.

Steps:

1. Confirm the baseline manifest and the candidate revision (pinned commit). Read the confirmed finding being addressed with concrete file:line evidence.
2. Verify the candidate uses the **same** approved evaluator versions and comparable conditions; never edit approved criteria/evaluators/thresholds/held-out cases while comparing.
3. Run the comparison using the framework verification tooling (`python3 framework/tools/verify_candidate.py --help`; see `docs/verification/p0-verification.md`).
4. Run regression checks: full test suite on the candidate, validator differential behavior, hash chain consistency, evaluator parity, yardstick guard (`python3 framework/tools/check_protection.py --base <baseline> --head <candidate>`), and mandatory gates.
5. Report benefit, adverse effects, cost, and uncertainty; produce a reviewable recommendation (`accept`, `reject`, or `inconclusive`) with evidence pointers. Reject candidates that introduce unacceptable regressions or attempt yardstick changes.
6. Adoption remains the maintainer's decision. Do not merge the candidate branch yourself.
