#!/usr/bin/env python3
"""Fast post-edit check used by agent hooks (Python 3 stdlib only).

Validates framework artifacts, the canonical hash chain, and JSON syntax for
tracked/working JSON files outside `.git`. Exits non-zero on any failure so the
agent sees the problem before hand-off.
"""
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run(args):
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )


def _check_json_files():
    errors = []
    for path in sorted(REPO_ROOT.rglob("*.json")):
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{path.relative_to(REPO_ROOT)}: {exc}")
    return errors


def main():
    failures = []
    for label, args in (
        ("validate.py", ["framework/tools/validate.py"]),
        ("content_hash.py check", ["framework/tools/content_hash.py", "check"]),
    ):
        proc = _run(args)
        if proc.returncode != 0:
            failures.append(f"{label} failed:\n{(proc.stdout + proc.stderr).strip()}")
    json_errors = _check_json_files()
    if json_errors:
        failures.append("JSON parse errors:\n" + "\n".join(json_errors))
    if failures:
        sys.stderr.write("\n\n".join(failures) + "\n")
        return 1
    print("software-fitness post-edit check: OK (artifacts valid, hash chain consistent, JSON parses)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
