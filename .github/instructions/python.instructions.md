---
applyTo: "**/*.py"
---

# Python instructions

- Use **Python 3 standard library only**. Do not add third-party dependencies to runtime, CLI, or tests.
- Use `pathlib.Path` for filesystem paths; never rely on the current working directory implicitly.
- Handle errors explicitly. Never swallow `json.JSONDecodeError` or broad exceptions with `except Exception: pass`; return structured errors or propagate them.
- Keep functions within the approved limits (≤25 statements, ≤40 lines, nesting depth ≤3) and keep classes small and cohesive. Do not split code artificially to game thresholds.
- Keep modules cohesive with a single responsibility; prefer clear imports over deep relative coupling.
- Tests live under `framework/tests/` and use `unittest`. Prefer deriving expected counts from manifests/configs instead of hardcoding numbers that break when new dimensions are added.
- After editing JSON artifacts under `framework/`, run:
  ```bash
  python3 framework/tools/content_hash.py stamp
  python3 framework/tools/validate.py
  python3 framework/tools/content_hash.py check
  python3 -m unittest discover -s framework/tests
  ```
- Do not modify approved criteria, evaluator manifests/implementations, thresholds, validation cases/reports, baselines, verification reports, assessments, portability reports, or governance tooling without a new version, validation evidence, and a non-author maintainer approval record.
