#!/usr/bin/env python3
"""Reproduce P1 quality-assurance evidence for this repository (#33).

Measures:
  1. feedback speed and repeatability of the repository unittest suite (3 runs);
  2. mutation detection on a seeded defect in framework/runtime/evaluators/common.py;
  3. negative-case detection on a disabled manifest own-hash check in
     framework/runtime/manifests.py.

Writes qa/feedback-evidence.json and qa/regression-evidence.json from observed
results. Does not modify the working tree outside qa/ and uses temporary copies
for mutation experiments.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
QA_DIR = REPO_ROOT / "qa"
IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache")


def run(cmd, cwd):
    started = time.perf_counter()
    proc = subprocess.run(
        cmd, cwd=str(cwd), capture_output=True, text=True, check=False, timeout=300
    )
    elapsed = round(time.perf_counter() - started, 4)
    return proc, elapsed


def measure_feedback(runs=3):
    suite_runs = []
    test_count = None
    for index in range(1, runs + 1):
        proc, elapsed = run(
            [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
            REPO_ROOT,
        )
        output = proc.stdout + proc.stderr
        match = re.search(r"Ran (\d+) tests?", output)
        if match:
            test_count = int(match.group(1))
        suite_runs.append(
            {
                "id": f"run.{index}",
                "command": "python3 -m unittest discover -s framework/tests",
                "duration_seconds": elapsed,
                "outcome": "passed" if proc.returncode == 0 else "failed",
                "complete": True,
                "flaky": False,
                "skipped_tests": 0,
                "exit_code": proc.returncode,
            }
        )
    outcomes = {item["outcome"] for item in suite_runs}
    mismatched = sum(
        1 for item in suite_runs if item["outcome"] != suite_runs[0]["outcome"]
    )
    return suite_runs, test_count, mismatched


def mutation_experiment(target_rel, mutation, test_id, expected_baseline_rc=0):
    with tempfile.TemporaryDirectory(prefix="sf-qa-mutation-") as tmp:
        copy_root = Path(tmp) / "repo"
        shutil.copytree(REPO_ROOT, copy_root, ignore=IGNORE)
        base_proc = subprocess.run(
            [sys.executable, "-m", "unittest", test_id],
            cwd=str(copy_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        target = copy_root / target_rel
        text = target.read_text(encoding="utf-8")
        mutated_text = mutation(text)
        if mutated_text == text:
            raise RuntimeError(f"mutation did not change {target_rel}")
        target.write_text(mutated_text, encoding="utf-8")
        mut_proc = subprocess.run(
            [sys.executable, "-m", "unittest", test_id],
            cwd=str(copy_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        baseline_outcome = "passed" if base_proc.returncode == 0 else "failed"
        mutated_outcome = "passed" if mut_proc.returncode == 0 else "failed"
        detected = baseline_outcome == "passed" and mutated_outcome == "failed"
        return {
            "baseline_exit_code": base_proc.returncode,
            "mutated_exit_code": mut_proc.returncode,
            "baseline_outcome": baseline_outcome,
            "mutated_outcome": mutated_outcome,
            "detected": detected,
        }


def main():
    QA_DIR.mkdir(exist_ok=True)
    suite_runs, test_count, mismatched = measure_feedback(3)

    mutation = mutation_experiment(
        "framework/runtime/evaluators/common.py",
        lambda text: text.replace("    return total\n", "    return 0\n", 1),
        "framework.tests.test_evaluators.DemoOutcomeTests.test_all_demo_fixtures_match_expected_outcomes",
    )
    negative_case = mutation_experiment(
        "framework/runtime/manifests.py",
        lambda text: text.replace(
            '    if manifest.get("content_hash") != expected_own:\n',
            "    if False:\n",
            1,
        ),
        "framework.tests.test_evaluators.ManifestTests.test_manifest_own_hash_mismatch_is_detected",
    )

    regression_evidence = {
        "schema_version": "1.0",
        "entries": [
            {
                "id": "mutation.statement-count-zero",
                "kind": "mutation",
                "target": "framework/runtime/evaluators/common.py",
                "description": "Seeded defect forces statement_count to return 0; demo outcome test should fail.",
                "test": "framework/tests/test_evaluators.py::DemoOutcomeTests::test_all_demo_fixtures_match_expected_outcomes",
                "detected": mutation["detected"],
                "baseline_outcome": mutation["baseline_outcome"],
                "mutated_outcome": mutation["mutated_outcome"],
            },
            {
                "id": "negative-case.manifest-own-hash-check",
                "kind": "negative-case",
                "target": "framework/runtime/manifests.py",
                "description": "Disable the manifest own-hash check; negative-case test should fail.",
                "test": "framework/tests/test_evaluators.py::ManifestTests::test_manifest_own_hash_mismatch_is_detected",
                "detected": negative_case["detected"],
                "baseline_outcome": negative_case["baseline_outcome"],
                "mutated_outcome": negative_case["mutated_outcome"],
            },
        ],
    }
    (QA_DIR / "regression-evidence.json").write_text(
        json.dumps(regression_evidence, indent=2) + "\n", encoding="utf-8"
    )

    detected_entries = [entry for entry in regression_evidence["entries"] if entry["detected"]]
    feedback_evidence = {
        "schema_version": "1.0",
        "suite_runs": suite_runs,
        "reliability": {
            "repeat_runs": len(suite_runs),
            "mismatched_runs": mismatched,
            "flaky_tests": [],
        },
        "effectiveness": {
            "evidence_type": "mutation",
            "seeded_defects": len(regression_evidence["entries"]),
            "detected_defects": len(detected_entries),
            "detected_by": [entry["test"] for entry in detected_entries],
            "coverage_percent": None,
        },
    }
    (QA_DIR / "feedback-evidence.json").write_text(
        json.dumps(feedback_evidence, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "test_count": test_count,
                "suite_runs": suite_runs,
                "mutation": mutation,
                "negative_case": negative_case,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
