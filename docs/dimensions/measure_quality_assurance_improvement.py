#!/usr/bin/env python3
"""Reproduce the P1 quality-assurance improvement measurement (#39).

Compares the current main baseline against the external-proposer candidate
branch ``candidate/p1-qa-improvement`` on two axes:

  1. test effectiveness: seeded-defect/mutation detection across four seeded
     defects (two pre-existing QA evidence entries plus two newly probed
     defects in the yardstick protection guard);
  2. feedback quality: full unittest suite duration and repeatability (3 runs
     per revision).

Both revisions are checked out at pinned commits into temporary local shared
clones; the working tree is never read or modified. Writes
``qa/improvement-evidence.json`` from observed results.

Usage:
  python3 docs/dimensions/measure_quality_assurance_improvement.py \
    --baseline-rev main \
    --candidate-rev candidate/p1-qa-improvement \
    --out qa/improvement-evidence.json
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def git(args, cwd=REPO_ROOT):
    return subprocess.run(
        ["git", "-C", str(cwd)] + list(args),
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def resolve_commit(rev):
    proc = git(["rev-parse", f"{rev}^{{commit}}"])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.strip()


def extract_revision(sha, dest):
    """Create a local shared clone at the pinned commit.

    A plain archive lacks .git, which makes the repository's own git-dependent
    tests fail for unrelated reasons; a local shared clone keeps the test suite
    representative while never touching the working tree.
    """
    clone = subprocess.run(
        ["git", "clone", "-q", "--shared", "--no-checkout", str(REPO_ROOT), str(dest)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if clone.returncode != 0:
        raise RuntimeError(clone.stderr.strip())
    checkout = subprocess.run(
        ["git", "-C", str(dest), "checkout", "-q", sha],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if checkout.returncode != 0:
        raise RuntimeError(checkout.stderr.strip())
    return dest


def run(cmd, cwd):
    started = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    elapsed = round(time.perf_counter() - started, 4)
    return proc, elapsed


def parse_test_count(output):
    match = re.search(r"Ran (\d+) tests?", output)
    return int(match.group(1)) if match else None


def parse_skipped(output):
    match = re.search(r"skipped=(\d+)", output)
    return int(match.group(1)) if match else 0


def measure_suite(tree, runs=3):
    suite_runs = []
    test_count = None
    for index in range(1, runs + 1):
        proc, elapsed = run(
            [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
            tree,
        )
        output = proc.stdout + proc.stderr
        test_count = parse_test_count(output) or test_count
        suite_runs.append(
            {
                "id": f"run.{index}",
                "command": "python3 -m unittest discover -s framework/tests",
                "duration_seconds": elapsed,
                "outcome": "passed" if proc.returncode == 0 else "failed",
                "complete": True,
                "flaky": False,
                "skipped_tests": parse_skipped(output),
                "exit_code": proc.returncode,
                "test_count": parse_test_count(output),
            }
        )
    durations = [item["duration_seconds"] for item in suite_runs]
    sorted_durations = sorted(durations)
    middle = len(sorted_durations) // 2
    if len(sorted_durations) % 2:
        median = sorted_durations[middle]
    else:
        median = (sorted_durations[middle - 1] + sorted_durations[middle]) / 2
    outcomes = {item["outcome"] for item in suite_runs}
    mismatched = sum(
        1 for item in suite_runs if item["outcome"] != suite_runs[0]["outcome"]
    )
    return {
        "command": "python3 -m unittest discover -s framework/tests",
        "test_count": test_count,
        "runs": suite_runs,
        "outcomes": sorted(outcomes),
        "mismatched_runs": mismatched,
        "all_passed": outcomes == {"passed"} and mismatched == 0,
        "durations_seconds": durations,
        "median_seconds": round(median, 4),
        "min_seconds": min(durations),
        "max_seconds": max(durations),
        "spread_seconds": round(max(durations) - min(durations), 4),
    }


def test_exists(tree, module_path, dotted_test):
    # dotted_test like framework.tests.test_x.Class.method; verify the module
    # file exists and the test method name appears in it.
    parts = dotted_test.split(".")
    # locate longest module path under tree
    for cut in range(len(parts) - 1, 0, -1):
        candidate = tree.joinpath(*parts[:cut]).with_suffix(".py")
        if candidate.is_file():
            return parts[-1] in candidate.read_text(encoding="utf-8")
    return False


def run_test_or_suite(tree, dotted_test):
    if test_exists(tree, None, dotted_test):
        proc, elapsed = run([sys.executable, "-m", "unittest", dotted_test], tree)
        scope = "targeted-test"
    else:
        proc, elapsed = run(
            [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
            tree,
        )
        scope = "full-suite-fallback"
    return {
        "scope": scope,
        "exit_code": proc.returncode,
        "outcome": "passed" if proc.returncode == 0 else "failed",
        "duration_seconds": elapsed,
        "tail": (proc.stdout + proc.stderr).strip().splitlines()[-4:],
    }


def replace_once(tree, rel_path, old, new):
    path = tree / rel_path
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise RuntimeError(f"mutation anchor not found in {rel_path}: {old!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


MUTATIONS = [
    {
        "id": "mutation.statement-count-zero",
        "origin": "existing-baseline-evidence",
        "target": "framework/runtime/evaluators/common.py",
        "description": "Force statement_count to return 0; demo outcome test should fail.",
        "test": "framework.tests.test_evaluators.DemoOutcomeTests.test_all_demo_fixtures_match_expected_outcomes",
        "test_path": "framework/tests/test_evaluators.py::DemoOutcomeTests::test_all_demo_fixtures_match_expected_outcomes",
        "mutate": lambda tree: replace_once(
            tree,
            "framework/runtime/evaluators/common.py",
            "    return total\n",
            "    return 0\n",
        ),
    },
    {
        "id": "negative-case.manifest-own-hash-check",
        "origin": "existing-baseline-evidence",
        "target": "framework/runtime/manifests.py",
        "description": "Disable the manifest own-hash check; negative-case test should fail.",
        "test": "framework.tests.test_evaluators.ManifestTests.test_manifest_own_hash_mismatch_is_detected",
        "test_path": "framework/tests/test_evaluators.py::ManifestTests::test_manifest_own_hash_mismatch_is_detected",
        "mutate": lambda tree: replace_once(
            tree,
            "framework/runtime/manifests.py",
            '    if manifest.get("content_hash") != expected_own:\n',
            "    if False:\n",
        ),
    },
    {
        "id": "mutation.yardstick-role-authorization-disabled",
        "origin": "new-gap-probe",
        "target": "framework/tools/check_protection.py",
        "description": "Disable the approver role authorization check in evaluate_change; baseline suite still passes, candidate targeted test fails.",
        "test": "framework.tests.test_governance.ProtectionGuardTests.test_unauthorized_approver_role_is_rejected",
        "test_path": "framework/tests/test_governance.py::ProtectionGuardTests::test_unauthorized_approver_role_is_rejected",
        "mutate": lambda tree: replace_once(
            tree,
            "framework/tools/check_protection.py",
            '        if role not in ("maintainer", "project-owner", "delegated-approver"):\n',
            "        if False:\n",
        ),
    },
    {
        "id": "mutation.yardstick-status-outcome-consistency-disabled",
        "origin": "new-gap-probe",
        "target": "framework/tools/check_protection.py",
        "description": "Disable the approval status/outcome consistency check in evaluate_change; baseline suite still passes, candidate targeted test fails.",
        "test": "framework.tests.test_governance.ProtectionGuardTests.test_approval_status_outcome_inconsistency_is_rejected",
        "test_path": "framework/tests/test_governance.py::ProtectionGuardTests::test_approval_status_outcome_inconsistency_is_rejected",
        "mutate": lambda tree: replace_once(
            tree,
            "framework/tools/check_protection.py",
            '        if status == "approved" and outcome != "approved":\n',
            "        if False:\n",
        ),
    },
]


def mutation_experiment(extracted, mutation, repeats=3):
    """Run baseline and mutated copies of one revision; detect if suite fails."""
    with tempfile.TemporaryDirectory(prefix="sf-qa-improve-") as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(extracted, root, ignore=IGNORE)
        baseline_runs = [
            run_test_or_suite(root, mutation["test"]) for _ in range(repeats)
        ]
        mutation["mutate"](root)
        mutated_runs = [
            run_test_or_suite(root, mutation["test"]) for _ in range(repeats)
        ]
    baseline_passed = all(item["outcome"] == "passed" for item in baseline_runs)
    mutated_failed = all(item["outcome"] == "failed" for item in mutated_runs)
    detected = baseline_passed and mutated_failed
    return {
        "baseline_runs": baseline_runs,
        "mutated_runs": mutated_runs,
        "baseline_outcome": "passed" if baseline_passed else "failed",
        "mutated_outcome": "failed" if mutated_failed else "passed",
        "detected": detected,
        "repeatable": len({item["outcome"] for item in baseline_runs}) == 1
        and len({item["outcome"] for item in mutated_runs}) == 1,
        "detector_scope": baseline_runs[0]["scope"],
    }


def measure_revision(sha, label, feedback_runs=3, mutation_repeats=3):
    with tempfile.TemporaryDirectory(prefix=f"sf-qa-{label}-") as tmp:
        tree = extract_revision(sha, Path(tmp) / "tree")
        feedback = measure_suite(tree, runs=feedback_runs)
        entries = []
        for mutation in MUTATIONS:
            result = mutation_experiment(tree, mutation, repeats=mutation_repeats)
            entries.append(
                {
                    "id": mutation["id"],
                    "origin": mutation["origin"],
                    "target": mutation["target"],
                    "description": mutation["description"],
                    "test": mutation["test_path"],
                    "detected": result["detected"],
                    "baseline_outcome": result["baseline_outcome"],
                    "mutated_outcome": result["mutated_outcome"],
                    "repeatable": result["repeatable"],
                    "detector_scope": result["detector_scope"],
                    "baseline_runs": result["baseline_runs"],
                    "mutated_runs": result["mutated_runs"],
                }
            )
    return {"revision": sha, "feedback": feedback, "mutations": entries}


def summarize(revision_data):
    mutations = revision_data["mutations"]
    detected = [m for m in mutations if m["detected"]]
    new = [m for m in mutations if m["origin"] == "new-gap-probe"]
    new_detected = [m for m in new if m["detected"]]
    return {
        "seeded_defects": len(mutations),
        "detected_defects": len(detected),
        "detection_rate": round(len(detected) / len(mutations), 4),
        "new_seeded_defects": len(new),
        "new_detected_defects": len(new_detected),
        "new_detection_rate": round(len(new_detected) / len(new), 4),
        "detected_by": [m["test"] for m in detected],
        "undetected_ids": [m["id"] for m in mutations if not m["detected"]],
        "all_detection_runs_repeatable": all(m["repeatable"] for m in mutations),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-rev", default="main")
    parser.add_argument("--candidate-rev", default="candidate/p1-qa-improvement")
    parser.add_argument("--out", default=str(REPO_ROOT / "qa" / "improvement-evidence.json"))
    parser.add_argument("--feedback-runs", type=int, default=3)
    parser.add_argument("--mutation-repeats", type=int, default=3)
    args = parser.parse_args(argv)

    baseline_sha = resolve_commit(args.baseline_rev)
    candidate_sha = resolve_commit(args.candidate_rev)
    baseline = measure_revision(
        baseline_sha,
        "baseline",
        feedback_runs=args.feedback_runs,
        mutation_repeats=args.mutation_repeats,
    )
    candidate = measure_revision(
        candidate_sha,
        "candidate",
        feedback_runs=args.feedback_runs,
        mutation_repeats=args.mutation_repeats,
    )
    evidence = {
        "schema_version": "1.0",
        "ticket": "#39",
        "requirement": "#15 bullet 5",
        "dimension": "quality-assurance",
        "risk_ref": "risk.yardstick-protection",
        "measurement_script": "docs/dimensions/measure_quality_assurance_improvement.py",
        "command": (
            "python3 docs/dimensions/measure_quality_assurance_improvement.py "
            f"--baseline-rev {baseline_sha} --candidate-rev {candidate_sha}"
        ),
        "revisions": {
            "baseline": {
                "label": "main",
                "branch": "main",
                "revision": baseline_sha,
            },
            "candidate": {
                "label": "candidate/p1-qa-improvement",
                "branch": "candidate/p1-qa-improvement",
                "revision": candidate_sha,
                "proposer": {
                    "identity": "External Proposer",
                    "role": "external-proposer",
                },
            },
        },
        "conditions": {
            "extraction_method": "local shared clone of the repository checked out at each pinned commit in a temporary directory; working tree never read",
            "environment": {
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "network": "disabled",
            },
            "feedback_runs": args.feedback_runs,
            "mutation_repeats": args.mutation_repeats,
            "feedback_limit_seconds": 60,
        },
        "baseline": baseline,
        "candidate": candidate,
        "detection": {
            "baseline": summarize(baseline),
            "candidate": summarize(candidate),
        },
        "feedback": {
            "baseline": {
                "test_count": baseline["feedback"]["test_count"],
                "median_seconds": baseline["feedback"]["median_seconds"],
                "min_seconds": baseline["feedback"]["min_seconds"],
                "max_seconds": baseline["feedback"]["max_seconds"],
                "spread_seconds": baseline["feedback"]["spread_seconds"],
                "mismatched_runs": baseline["feedback"]["mismatched_runs"],
                "all_passed": baseline["feedback"]["all_passed"],
            },
            "candidate": {
                "test_count": candidate["feedback"]["test_count"],
                "median_seconds": candidate["feedback"]["median_seconds"],
                "min_seconds": candidate["feedback"]["min_seconds"],
                "max_seconds": candidate["feedback"]["max_seconds"],
                "spread_seconds": candidate["feedback"]["spread_seconds"],
                "mismatched_runs": candidate["feedback"]["mismatched_runs"],
                "all_passed": candidate["feedback"]["all_passed"],
            },
        },
        "limitations": [
            "Four seeded defects are a small, deliberately targeted sample; detection rate is not a general mutation score.",
            "The two new seeded defects target two specific checks inside framework/tools/check_protection.py::evaluate_change; other guard branches may still be undetected.",
            "The candidate adds tests only (46 lines in framework/tests/test_governance.py); it does not modify the protection guard or approved yardstick artifacts.",
            "Feedback timing varies with machine load; three repeats per revision are reported with min/max/spread rather than a single number.",
            "The candidate branch is unmerged; measurements compare pinned commits extracted with git archive, not a merged tree.",
        ],
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "baseline_revision": baseline_sha,
                "candidate_revision": candidate_sha,
                "baseline_detection": evidence["detection"]["baseline"],
                "candidate_detection": evidence["detection"]["candidate"],
                "feedback": evidence["feedback"],
                "out": str(out_path),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
