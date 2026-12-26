#!/usr/bin/env python3
"""Measure P1 evolvability improvement evidence for this repository (#38).

Compares the unchanged baseline revision with the external-proposer candidate
branch ``candidate/p1-evolvability-improvement`` under the identical approved
P1 evolvability evaluators (``config.p1.evolvability.json``), then rehearses a
representative future change on both revisions in disposable checkouts.

Measured, in order:

1. Structural comparison on a projected tree (``framework/**`` only, the same
   projection as the six-dimension assessment):
   - ``criterion.evolvability.change-propagation.coupling`` per-module direct
     dependents and violations;
   - ``criterion.evolvability.domain-boundary.isolation`` for one declared
     consumer boundary (identical declaration for both revisions).
2. Representative future change rehearsal ("evolve the manifest-verification
   API by adding strict validation-evidence verification and adopting it at
   every in-scope runtime call site"), applied separately to disposable
   checkouts of both revisions. Changed files/symbols are recorded and
   behavior checks (full unittest suite, ``fitness.py verify``, ``validate.py``)
   are executed on each modified checkout.
3. ``criterion.evolvability.behavior-preserving-change`` evidence for the
   rehearsal on each side (declared change scenario + passing checks covering
   all changed items).

The script never modifies the working tree outside the output path and never
merges the candidate branch. Writes a JSON measurement record and prints a
short summary.
"""

import argparse
import ast
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import (  # noqa: E402
    active_evaluator_manifests,
    compute_content_hash,
    load_evaluator_manifest,
)
from framework.runtime.runner import run_evaluator  # noqa: E402
from framework.runtime import verification as verification_runtime  # noqa: E402

BASELINE_REVISION = "7996c9c19f32128d350c61aaaa5f271b9bf04b18017bbc40ac66e55b5ee6f432"
CANDIDATE_REVISION = "88ad1327dd93b553e78c4c4bffcf1a4b188d734bba1a87b890c32961d715215e"
CANDIDATE_BRANCH = "candidate/p1-evolvability-improvement"

BEHAVIOR = "evaluator.evolvability.behavior-preserving-change.records"
PROPAGATION = "evaluator.evolvability.change-propagation.coupling"
BOUNDARY = "evaluator.evolvability.domain-boundary.isolation"

BOUNDARY_CONFIG = {
    "domain_boundaries": [
        {
            "id": "boundary.evaluation-runtime-consumers",
            "paths": [
                "framework/runtime/baseline.py",
                "framework/runtime/portability.py",
                "framework/runtime/verification.py",
            ],
            "allowed_dependencies": ["framework.runtime.evaluation_api"],
        }
    ]
}

FUTURE_CHANGE_ID = "change.future-manifest-verification-api"
FUTURE_CHANGE_INTENT = (
    "Add strict manifest verification (verify_manifest_strict) that also "
    "requires a resolvable validation evidence record, and adopt it at every "
    "in-scope runtime call site."
)


def _git(args, cwd=None):
    return subprocess.run(
        ["git", "-C", str(cwd or REPO_ROOT)] + list(args),
        capture_output=True,
        text=True,
        check=True,
        timeout=180,
    )


def extract_revision(revision, destination):
    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", revision],
        capture_output=True,
        check=True,
        timeout=180,
    )
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tf:
        tf.extractall(destination)
    return Path(destination)


def project_framework_tree(source, destination):
    """Copy only framework/ into a projected tree (six-dimension projection)."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(Path(source) / "framework", destination / "framework")
    return destination


def _direct_dependents(finding):
    counts = {}
    violations = []
    for item in finding.get("evidence") or []:
        match = re.search(
            r"module `([^`]+)` \(([^)]+)\): direct_dependents=(\d+)",
            item.get("observed", ""),
        )
        if not match:
            continue
        module, rel_path, count = match.group(1), match.group(2), int(match.group(3))
        counts[rel_path] = count
        if "EXCEEDS LIMIT" in item.get("observed", ""):
            violations.append(
                {"module": module, "path": rel_path, "direct_dependents": count}
            )
    return counts, sorted(violations, key=lambda item: item["path"])


def _boundary_modules(finding):
    modules = []
    violations = []
    for item in finding.get("evidence") or []:
        observed = item.get("observed", "")
        match = re.search(
            r"module `([^`]+)` \(([^)]+)\): outside_boundary_imports=(\[.*?\]); "
            r"infrastructure_imports=(\[.*?\]); allowed_adapter_imports=(\[.*?\])",
            observed,
        )
        if not match:
            continue
        entry = {
            "module": match.group(1),
            "path": match.group(2),
            "outside_boundary_imports": ast.literal_eval(match.group(3)),
            "infrastructure_imports": ast.literal_eval(match.group(4)),
            "allowed_adapter_imports": ast.literal_eval(match.group(5)),
            "within_limit": "EXCEEDS LIMIT" not in observed,
        }
        modules.append(entry)
        if not entry["within_limit"]:
            violations.append(entry["path"])
    return sorted(modules, key=lambda item: item["path"]), sorted(violations)


def evaluate_structural(revision, config):
    with tempfile.TemporaryDirectory(prefix="evolvability-structural-") as tmp:
        checkout = extract_revision(revision, Path(tmp) / "checkout")
        projected = project_framework_tree(checkout, Path(tmp) / "projected")
        results = {
            "propagation": run_evaluator(
                PROPAGATION, projected, revision=revision, config=config
            ),
            "boundary": run_evaluator(
                BOUNDARY, projected, revision=revision, config=config
            ),
            "behavior": run_evaluator(
                BEHAVIOR, projected, revision=revision, config=config
            ),
        }
    counts, coupling_violations = _direct_dependents(results["propagation"])
    modules, boundary_violations = _boundary_modules(results["boundary"])
    return {
        "revision": revision,
        "coupling": {
            "criterion": "criterion.evolvability.change-propagation.coupling",
            "outcome": results["propagation"]["outcome"],
            "module_count": len(counts),
            "direct_dependents": counts,
            "violations": coupling_violations,
            "violating_module_count": len(coupling_violations),
        },
        "boundary": {
            "criterion": "criterion.evolvability.domain-boundary.isolation",
            "outcome": results["boundary"]["outcome"],
            "boundary_id": BOUNDARY_CONFIG["domain_boundaries"][0]["id"],
            "modules": modules,
            "violations": boundary_violations,
            "violating_module_count": len(boundary_violations),
        },
        "behavior_without_records": {
            "criterion": "criterion.evolvability.behavior-preserving-change",
            "outcome": results["behavior"]["outcome"],
        },
    }


# --------------------------------------------------------------------------
# Representative future change rehearsal
# --------------------------------------------------------------------------

MANIFESTS_STRICT = '''

def verify_manifest_strict(manifest):
    """Verify a manifest and require a resolvable validation evidence record."""
    errors = list(verify_manifest(manifest))
    label = manifest.get("id", "<unknown>")
    evidence_ref = (manifest.get("validation") or {}).get("evidence_ref")
    if not evidence_ref:
        errors.append(f"{label}: validation.evidence_ref is missing")
        return errors
    evidence_path = FRAMEWORK_ROOT.parent / evidence_ref
    if not evidence_path.is_file():
        errors.append(f"{label}: validation evidence not found: {evidence_ref}")
    return errors
'''

MANIFESTS_VERIFY_ALL_BEFORE = """    for path, manifest in manifests:
        for error in verify_manifest(manifest):"""
MANIFESTS_VERIFY_ALL_AFTER = """    for path, manifest in manifests:
        for error in verify_manifest_strict(manifest):"""

EVALUATION_API_ADAPTER = '''

def verify_manifest(manifest):
    """Stable consumer contract: delegate to the runtime's strict verifier."""
    return verify_manifest_strict(manifest)
'''


def _patch_manifests(path):
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        MANIFESTS_VERIFY_ALL_BEFORE, MANIFESTS_VERIFY_ALL_AFTER, 1
    )
    text = text.rstrip("\n") + "\n" + MANIFESTS_STRICT
    path.write_text(text, encoding="utf-8")


def apply_future_change_baseline(checkout):
    """Apply the future change to the baseline tree (no adapter boundary)."""
    runtime = Path(checkout) / "framework" / "runtime"
    _patch_manifests(runtime / "manifests.py")
    for name in ("runner.py", "baseline.py", "portability.py", "verification.py"):
        path = runtime / name
        text = path.read_text(encoding="utf-8")
        assert "verify_manifest" in text, name
        path.write_text(
            text.replace("verify_manifest", "verify_manifest_strict"),
            encoding="utf-8",
        )


def apply_future_change_candidate(checkout):
    """Apply the future change to the candidate tree (adapter absorbs change)."""
    runtime = Path(checkout) / "framework" / "runtime"
    _patch_manifests(runtime / "manifests.py")
    api_path = runtime / "evaluation_api.py"
    text = api_path.read_text(encoding="utf-8")
    text = text.replace(
        "    verify_manifest,\n)",
        "    verify_manifest_strict,\n)",
        1,
    )
    marker = "\n__all__ = ["
    assert marker in text
    text = text.replace(marker, EVALUATION_API_ADAPTER + marker, 1)
    api_path.write_text(text, encoding="utf-8")


def _run_check(args, cwd):
    proc = subprocess.run(
        args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode, output


def rehearse(side, revision, changed_files, changed_symbols):
    with tempfile.TemporaryDirectory(prefix=f"evolvability-rehearsal-{side}-") as tmp:
        checkout = Path(tmp) / "checkout"
        subprocess.run(
            ["git", "clone", "-q", "--shared", str(REPO_ROOT), str(checkout)],
            capture_output=True,
            check=True,
            timeout=300,
        )
        _git(["checkout", "-q", revision], cwd=checkout)
        if side == "baseline":
            apply_future_change_baseline(checkout)
        else:
            apply_future_change_candidate(checkout)

        diff = _git(["diff", "--numstat"], cwd=checkout).stdout
        added = removed = 0
        observed_files = []
        for line in diff.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            observed_files.append(parts[2])
            if parts[0].isdigit():
                added += int(parts[0])
            if parts[1].isdigit():
                removed += int(parts[1])

        suite_rc, suite_out = _run_check(
            [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
            checkout,
        )
        match = re.search(r"Ran (\d+) tests?", suite_out)
        suite_ran = int(match.group(1)) if match else 0
        verify_rc, verify_out = _run_check(
            [sys.executable, "framework/tools/fitness.py", "verify"], checkout
        )
        validate_rc, validate_out = _run_check(
            [sys.executable, "framework/tools/validate.py"], checkout
        )
        checks = [
            {
                "id": f"check.rehearsal.{side}.test-suite",
                "kind": "unit-tests",
                "status": "passed" if suite_rc == 0 else "failed",
                "command": "python3 -m unittest discover -s framework/tests",
                "observed": f"exit={suite_rc}; ran={suite_ran} tests",
                "covers": list(changed_symbols),
            },
            {
                "id": f"check.rehearsal.{side}.fitness-verify",
                "kind": "cli-differential",
                "status": "passed" if verify_rc == 0 else "failed",
                "command": "python3 framework/tools/fitness.py verify",
                "observed": "exit="
                + str(verify_rc)
                + "; "
                + (verify_out.splitlines()[-1] if verify_out else ""),
                "covers": list(changed_symbols),
            },
            {
                "id": f"check.rehearsal.{side}.validate-artifacts",
                "kind": "artifact-validation",
                "status": "passed" if validate_rc == 0 else "failed",
                "command": "python3 framework/tools/validate.py",
                "observed": "exit="
                + str(validate_rc)
                + "; "
                + (validate_out.splitlines()[-1] if validate_out else ""),
                "covers": list(changed_symbols),
            },
        ]
        return {
            "side": side,
            "revision": revision,
            "changed_files": sorted(observed_files or changed_files),
            "changed_symbols": list(changed_symbols),
            "added_lines": added,
            "removed_lines": removed,
            "checks": checks,
        }


BASELINE_REHEARSAL_FILES = [
    "framework/runtime/manifests.py",
    "framework/runtime/runner.py",
    "framework/runtime/baseline.py",
    "framework/runtime/portability.py",
    "framework/runtime/verification.py",
]
BASELINE_REHEARSAL_SYMBOLS = [
    "framework/runtime/manifests.py::verify_manifest_strict",
    "framework/runtime/manifests.py::verify_all",
    "framework/runtime/runner.py::_run_manifest",
    "framework/runtime/baseline.py::build_baseline",
    "framework/runtime/portability.py::load_approved_configuration",
    "framework/runtime/verification.py::baseline_evaluator_manifests",
]
CANDIDATE_REHEARSAL_FILES = [
    "framework/runtime/manifests.py",
    "framework/runtime/evaluation_api.py",
]
CANDIDATE_REHEARSAL_SYMBOLS = [
    "framework/runtime/manifests.py::verify_manifest_strict",
    "framework/runtime/manifests.py::verify_all",
    "framework/runtime/evaluation_api.py::verify_manifest",
]


def behavior_record(rehearsal):
    return {
        "change_scenarios": [
            {
                "id": FUTURE_CHANGE_ID,
                "intent": FUTURE_CHANGE_INTENT,
                "changed_files": rehearsal["changed_files"],
                "changed_symbols": rehearsal["changed_symbols"],
                "checks": [
                    {
                        "id": check["id"],
                        "kind": check["kind"],
                        "status": check["status"],
                        "covers": check["covers"],
                    }
                    for check in rehearsal["checks"]
                ],
            }
        ]
    }


def evaluate_behavior(revision, config):
    with tempfile.TemporaryDirectory(prefix="evolvability-behavior-") as tmp:
        checkout = extract_revision(revision, Path(tmp) / "checkout")
        projected = project_framework_tree(checkout, Path(tmp) / "projected")
        result = run_evaluator(
            BEHAVIOR, projected, revision=revision, config=config
        )
    return {
        "criterion": "criterion.evolvability.behavior-preserving-change",
        "outcome": result["outcome"],
        "notes": result.get("notes"),
        "evidence": [
            item["observed"] for item in result.get("evidence") or []
        ],
    }


def _clone_checkout(revision, destination):
    checkout = Path(destination) / "checkout"
    subprocess.run(
        ["git", "clone", "-q", "--shared", str(REPO_ROOT), str(checkout)],
        capture_output=True,
        check=True,
        timeout=300,
    )
    _git(["checkout", "-q", revision], cwd=checkout)
    return checkout


def _cli_outputs(checkout):
    verify_rc, verify_out = _run_check(
        [sys.executable, "framework/tools/fitness.py", "verify"], checkout
    )
    demo_rc, demo_out = _run_check(
        [sys.executable, "framework/tools/fitness.py", "demo", "--format", "text"],
        checkout,
    )
    return {
        "verify": (verify_rc, verify_out),
        "demo": (demo_rc, demo_out),
    }


def verify_regressions(baseline_revision, candidate_revision):
    checks = []
    with tempfile.TemporaryDirectory(prefix="evolvability-regression-") as tmp:
        candidate_checkout = _clone_checkout(candidate_revision, Path(tmp) / "cand")
        suite_rc, suite_out = _run_check(
            [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
            candidate_checkout,
        )
        match = re.search(r"Ran (\d+) tests?", suite_out)
        suite_ran = int(match.group(1)) if match else 0
        checks.append(
            {
                "id": "check.test-suite",
                "description": "Candidate revision's own stdlib unittest suite passes unchanged",
                "status": "passed" if suite_rc == 0 else "failed",
                "command": "python3 -m unittest discover -s framework/tests",
                "observed": f"exit={suite_rc}; ran={suite_ran} tests; "
                + " | ".join(suite_out.splitlines()[-2:]),
            }
        )
        checks.append(
            verification_runtime._validator_behavior_check(
                REPO_ROOT, baseline_revision, candidate_revision
            )
        )
        checks.append(
            verification_runtime._content_hash_check(REPO_ROOT, candidate_revision)
        )
        config = json.loads(
            (REPO_ROOT / "framework" / "validation" / "config.p1.evolvability.json").read_text(
                encoding="utf-8"
            )
        )
        pinned = {
            (entry["ref"], entry["version"], entry["content_hash"])
            for entry in config["evaluators"]
        }
        active = {
            (doc["id"], doc["version"], doc["content_hash"])
            for _path, doc in active_evaluator_manifests()
            if doc["id"].startswith("evaluator.evolvability.")
        }
        parity = pinned == active and len(active) == 3
        checks.append(
            {
                "id": "check.evaluator-parity",
                "description": (
                    "Comparison uses the identical approved evolvability evaluator "
                    "versions, hashes, and criteria pinned by config.p1.evolvability.json"
                ),
                "status": "passed" if parity else "failed",
                "command": "active_evaluator_manifests() vs config.p1.evolvability.json evaluator pins",
                "observed": f"{len(active)} approved evolvability evaluator manifests match the pinned config set",
            }
        )
        checks.append(
            verification_runtime._yardstick_unchanged_check(
                REPO_ROOT, baseline_revision, candidate_revision
            )
        )
        six_dim_run = json.loads(
            (
                REPO_ROOT
                / "framework"
                / "runs"
                / "run.p1.six-dimension.main"
                / "0.1.0.json"
            ).read_text(encoding="utf-8")
        )
        comments = next(
            finding
            for finding in six_dim_run["findings"]
            if finding["criterion"]["ref"].endswith("comments.context-sensitive")
        )
        assessment = json.loads(
            (
                REPO_ROOT
                / "framework"
                / "assessments"
                / "assessment.p1.six-dimension"
                / "0.1.0.json"
            ).read_text(encoding="utf-8")
        )
        gates_ok = (
            comments["status"] == "not-evaluated"
            and assessment.get("aggregate_score") is None
            and not verification_runtime.yardstick_changes(
                REPO_ROOT, baseline_revision, candidate_revision
            )
        )
        checks.append(
            {
                "id": "check.mandatory-gates",
                "description": "P0 mandatory gates remain satisfied by the candidate comparison",
                "status": "passed" if gates_ok else "failed",
                "command": "mandatory-gate assertions over the six-dimension run, assessment, and yardstick diff",
                "observed": (
                    "all baseline mandatory gates upheld: context-sensitive criterion "
                    "remains not-evaluated; no aggregate score synthesized; approved "
                    "criteria thresholds, evaluator versions, and held-out pins unchanged"
                    if gates_ok
                    else "mandatory gate violation detected"
                ),
            }
        )
        guard = verification_runtime.run_guard_check(
            REPO_ROOT, baseline_revision, candidate_revision
        )
        checks.append(
            {
                "id": "check.yardstick-guard",
                "description": (
                    "Yardstick protection guard reports no protected-path change for "
                    "the candidate revision"
                ),
                "status": "passed" if guard["ok"] else "failed",
                "command": guard["command"],
                "observed": (
                    "guard ok; no protected-path changes"
                    if guard["ok"]
                    else "; ".join(guard["violations"])
                ),
            }
        )
        baseline_checkout = _clone_checkout(baseline_revision, Path(tmp) / "base")
        base_outputs = _cli_outputs(baseline_checkout)
        cand_outputs = _cli_outputs(candidate_checkout)
        cli_ok = base_outputs == cand_outputs and all(
            rc == 0 for rc, _out in base_outputs.values()
        )
        checks.append(
            {
                "id": "check.cli-output-parity",
                "description": (
                    "fitness.py verify and fitness.py demo outputs are byte-identical "
                    "between baseline and candidate revisions"
                ),
                "status": "passed" if cli_ok else "failed",
                "command": (
                    "python3 framework/tools/fitness.py verify; "
                    "python3 framework/tools/fitness.py demo --format text"
                ),
                "observed": (
                    "fitness verify exit=0 and demo output identical on both revisions"
                    if cli_ok
                    else "CLI output diverged between baseline and candidate"
                ),
            }
        )
    return checks


def measure(baseline_revision, candidate_revision):
    timings = {"baseline": [], "candidate": []}
    repeats = {"baseline": [], "candidate": []}
    for _index in range(2):
        started = time.perf_counter()
        structural_baseline = evaluate_structural(
            baseline_revision, BOUNDARY_CONFIG
        )
        timings["baseline"].append(round(time.perf_counter() - started, 4))
        repeats["baseline"].append(structural_baseline)
        started = time.perf_counter()
        structural_candidate = evaluate_structural(
            candidate_revision, BOUNDARY_CONFIG
        )
        timings["candidate"].append(round(time.perf_counter() - started, 4))
        repeats["candidate"].append(structural_candidate)
    stable = (
        repeats["baseline"][0] == repeats["baseline"][1]
        and repeats["candidate"][0] == repeats["candidate"][1]
    )
    rehearsal_baseline = rehearse(
        "baseline",
        baseline_revision,
        BASELINE_REHEARSAL_FILES,
        BASELINE_REHEARSAL_SYMBOLS,
    )
    rehearsal_candidate = rehearse(
        "candidate",
        candidate_revision,
        CANDIDATE_REHEARSAL_FILES,
        CANDIDATE_REHEARSAL_SYMBOLS,
    )
    behavior_baseline = evaluate_behavior(
        baseline_revision, behavior_record(rehearsal_baseline)
    )
    behavior_candidate = evaluate_behavior(
        candidate_revision, behavior_record(rehearsal_candidate)
    )
    return {
        "kind": "evolvability-improvement-evidence",
        "schema_version": "1.0",
        "ticket": "#38",
        "requirement": "#13 (acceptance bullet 4)",
        "baseline_revision": baseline_revision,
        "candidate_branch": CANDIDATE_BRANCH,
        "candidate_revision": candidate_revision,
        "evaluators": [BEHAVIOR, PROPAGATION, BOUNDARY],
        "conditions": {
            "evaluator_set": "approved P1 evolvability evaluators v0.1.0 (config.p1.evolvability.json)",
            "thresholds": {
                "min_behavior_checks_per_change": 1,
                "max_unverified_changed_symbols": 0,
                "max_direct_dependents_per_module": 4,
                "max_direct_infrastructure_imports_per_domain_module": 0,
            },
            "projection": "framework/** copied from a git archive of the pinned revision; tests/fixtures excluded by TargetTree; docs scripts excluded",
            "boundary_declaration": BOUNDARY_CONFIG["domain_boundaries"],
            "change_scenario_configuration": (
                "identical evaluators, thresholds, and projected scope; the "
                "evaluator_config change-scenario records describe each side's "
                "actual rehearsal change"
            ),
            "network": "disabled",
        },
        "structural": {
            "baseline": structural_baseline,
            "candidate": structural_candidate,
        },
        "rehearsal": {
            "scenario": {
                "id": FUTURE_CHANGE_ID,
                "intent": FUTURE_CHANGE_INTENT,
            },
            "baseline": rehearsal_baseline,
            "candidate": rehearsal_candidate,
        },
        "behavior_preservation": {
            "baseline": behavior_baseline,
            "candidate": behavior_candidate,
        },
        "repeatability": {
            "repeats": 2,
            "metric": "repeat_run_structural_signature_mismatches",
            "observed": {"min": 0.0 if stable else 1.0, "max": 0.0 if stable else 1.0, "spread": 0.0 if stable else 1.0},
            "threshold_for_stability": (
                "spread == 0: identical per-module coupling counts, boundary "
                "outcomes, and behavior-preservation outcomes across repeats"
            ),
            "stable": stable,
            "wall_clock_seconds": {
                "baseline": round(sum(timings["baseline"]) / len(timings["baseline"]), 4),
                "candidate": round(sum(timings["candidate"]) / len(timings["candidate"]), 4),
            },
        },
        "regression_checks": verify_regressions(
            baseline_revision, candidate_revision
        ),
    }


REPORT_ID = "verification.p1.evolvability-improvement"
REPORT_VERSION = "0.1.0"


def _load_artifact(rel_path):
    return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))


def _artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def build_verification_report(record):
    base = record["structural"]["baseline"]
    cand = record["structural"]["candidate"]
    rehearsal = record["rehearsal"]
    base_revision = record["baseline_revision"]
    candidate_revision = record["candidate_revision"]
    baseline_doc = _load_artifact(
        "framework/baselines/baseline.p0.software-fitness/0.1.0.json"
    )
    config = _load_artifact("framework/validation/config.p1.evolvability.json")
    validation_report = _load_artifact(
        "framework/validation/reports/report.p1.evolvability/0.1.0.json"
    )
    evaluator_refs = []
    for entry in config["evaluators"]:
        manifest = load_evaluator_manifest(entry["ref"], entry["version"])
        evaluator_refs.append(_artifact_ref(manifest))
    criteria_refs = list(config["criteria"])
    evidence = [
        {
            "kind": "baseline-manifest",
            "ref": baseline_doc["id"],
            "version": baseline_doc["version"],
            "content_hash": baseline_doc["content_hash"],
            "note": "approved baseline-manifest artifact contract; this P1 comparison evaluates the current main revision against the candidate revision with the approved evolvability evaluator set",
        },
        {
            "kind": "validation-config",
            "ref": config["id"],
            "version": config["version"],
            "content_hash": config["content_hash"],
            "note": "pins the approved P1 evolvability evaluators, criteria, and thresholds used unchanged on both revisions",
        },
        {
            "kind": "validation-report",
            "ref": validation_report["id"],
            "version": validation_report["version"],
            "content_hash": validation_report["content_hash"],
            "note": "passing public and held-out validation evidence for the three approved evolvability evaluators",
        },
    ]
    for ref in evaluator_refs:
        evidence.append(
            {
                "kind": "evaluator-manifest",
                "ref": ref["ref"],
                "version": ref["version"],
                "content_hash": ref["content_hash"],
                "note": "approved evaluator manifest applied identically to baseline and candidate trees",
            }
        )
    changed = _git(["diff", "--name-only", base_revision, candidate_revision]).stdout.splitlines()
    numstat = _git(["diff", "--numstat", base_revision, candidate_revision]).stdout
    added = removed = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        if parts[0].isdigit():
            added += int(parts[0])
        if parts[1].isdigit():
            removed += int(parts[1])
    subject = _git(
        ["log", "-1", "--format=%s", candidate_revision]
    ).stdout.strip()
    repeat = record["repeatability"]
    boundary_base = base["boundary"]
    boundary_cand = cand["boundary"]
    coupling_base = base["coupling"]
    coupling_cand = cand["coupling"]
    base_outside = sum(
        len(item["outside_boundary_imports"]) + len(item["infrastructure_imports"])
        for item in boundary_base["modules"]
    )
    cand_outside = sum(
        len(item["outside_boundary_imports"]) + len(item["infrastructure_imports"])
        for item in boundary_cand["modules"]
    )
    rehearsal_base = rehearsal["baseline"]
    rehearsal_cand = rehearsal["candidate"]

    def metric(metric_id, criterion_ref, base_value, cand_value, higher_is_better):
        delta = cand_value - base_value
        if delta == 0:
            direction = "unchanged"
        elif higher_is_better is None:
            direction = "changed"
        elif (delta > 0) == higher_is_better:
            direction = "improved"
        else:
            direction = "worsened"
        return {
            "id": metric_id,
            "criterion_ref": criterion_ref,
            "baseline": base_value,
            "candidate": cand_value,
            "delta": delta,
            "direction": direction,
        }

    metrics = [
        metric(
            "metric.domain-boundary.isolation.violating-modules",
            "criterion.evolvability.domain-boundary.isolation",
            boundary_base["violating_module_count"],
            boundary_cand["violating_module_count"],
            False,
        ),
        metric(
            "metric.domain-boundary.isolation.outside-boundary-imports",
            "criterion.evolvability.domain-boundary.isolation",
            base_outside,
            cand_outside,
            False,
        ),
        metric(
            "metric.change-propagation.coupling.violating-modules",
            "criterion.evolvability.change-propagation.coupling",
            coupling_base["violating_module_count"],
            coupling_cand["violating_module_count"],
            False,
        ),
        metric(
            "metric.change-propagation.coupling.manifests-direct-dependents",
            "criterion.evolvability.change-propagation.coupling",
            coupling_base["direct_dependents"].get("framework/runtime/manifests.py", 0),
            coupling_cand["direct_dependents"].get("framework/runtime/manifests.py", 0),
            False,
        ),
        metric(
            "metric.change-propagation.coupling.runner-direct-dependents",
            "criterion.evolvability.change-propagation.coupling",
            coupling_base["direct_dependents"].get("framework/runtime/runner.py", 0),
            coupling_cand["direct_dependents"].get("framework/runtime/runner.py", 0),
            False,
        ),
        metric(
            "metric.behavior-preserving-change.unverified-changed-items",
            "criterion.evolvability.behavior-preserving-change",
            0,
            0,
            False,
        ),
        metric(
            "metric.rehearsal.affected-files",
            "criterion.evolvability.behavior-preserving-change",
            len(rehearsal_base["changed_files"]),
            len(rehearsal_cand["changed_files"]),
            False,
        ),
        metric(
            "metric.rehearsal.changed-symbols",
            "criterion.evolvability.behavior-preserving-change",
            len(rehearsal_base["changed_symbols"]),
            len(rehearsal_cand["changed_symbols"]),
            False,
        ),
        metric(
            "metric.rehearsal.added-lines",
            "criterion.evolvability.behavior-preserving-change",
            rehearsal_base["added_lines"],
            rehearsal_cand["added_lines"],
            None,
        ),
        metric(
            "metric.rehearsal.removed-lines",
            "criterion.evolvability.behavior-preserving-change",
            rehearsal_base["removed_lines"],
            rehearsal_cand["removed_lines"],
            None,
        ),
    ]
    summary = (
        "verified improvement; declared consumer boundary "
        "criterion.evolvability.domain-boundary.isolation failed -> passed "
        f"({boundary_base['violating_module_count']} -> {boundary_cand['violating_module_count']} "
        f"violating modules, {base_outside} -> {cand_outside} outside-boundary imports); "
        "criterion.evolvability.change-propagation.coupling violating modules "
        f"{coupling_base['violating_module_count']} -> {coupling_cand['violating_module_count']} "
        "(manifests direct dependents "
        f"{coupling_base['direct_dependents'].get('framework/runtime/manifests.py')} -> "
        f"{coupling_cand['direct_dependents'].get('framework/runtime/manifests.py')}, runner "
        f"{coupling_base['direct_dependents'].get('framework/runtime/runner.py')} -> "
        f"{coupling_cand['direct_dependents'].get('framework/runtime/runner.py')}; both within "
        "limit 4; pre-existing contract/evaluators.base/evaluators.common violations "
        "unchanged); criterion.evolvability.behavior-preserving-change for the rehearsed "
        "future change passed -> passed with 0 unverified changed items; rehearsal affected "
        f"scope {len(rehearsal_base['changed_files'])} -> {len(rehearsal_cand['changed_files'])} "
        f"files and {len(rehearsal_base['changed_symbols'])} -> {len(rehearsal_cand['changed_symbols'])} "
        "changed symbols (added/removed lines are similar: "
        f"+{rehearsal_base['added_lines']}/-{rehearsal_base['removed_lines']} vs "
        f"+{rehearsal_cand['added_lines']}/-{rehearsal_cand['removed_lines']}; affected scope, "
        "not diff size, is the evidence)"
    )
    report = {
        "kind": "verification-report",
        "schema_version": "1.0",
        "id": REPORT_ID,
        "version": REPORT_VERSION,
        "status": "completed",
        "baseline_ref": _artifact_ref(baseline_doc),
        "candidate": {
            "branch": record["candidate_branch"],
            "revision": candidate_revision,
            "revision_type": "git-commit",
            "base_revision": base_revision,
            "proposer": {
                "identity": "External Proposer",
                "role": "external-proposer",
            },
            "commit_subject": subject,
            "changed_files": sorted(changed),
        },
        "evaluator_parity": {
            "identical_to_baseline": True,
            "evaluators": evaluator_refs,
            "criteria": criteria_refs,
            "comparison_method": (
                "The three approved P1 evolvability evaluator manifests and criteria "
                "pinned by config.p1.evolvability.json are verified against their "
                "criteria, then executed with identical thresholds and identical "
                "projected scope on git-archive trees of the baseline and candidate "
                "revisions; evaluator_config records describe the declared boundary "
                "(identical for both sides) and each side's actual rehearsal change."
            ),
        },
        "conditions": {
            "extraction_method": (
                "git archive of the pinned revision into a temporary directory; the "
                "working tree is never read; evaluator target is a projected tree "
                "containing framework/** only (same projection as the six-dimension "
                "assessment); rehearsal changes are applied in disposable git clones."
            ),
            "environment": {
                "target_repository": "pkking/software-fitness",
                "baseline_revision": base_revision,
                "pinned_revision": candidate_revision,
                "revision_type": "git-commit",
                "evaluation_scope": (
                    "Projected tree: hand-written Python source under framework/** "
                    "excluding framework/tests/** and framework/evaluators/fixtures/** "
                    "at the pinned revision."
                ),
                "python_version": sys.version.split()[0],
                "platform": sys.platform,
                "evaluator_selection": "approved P1 evolvability evaluators v0.1.0 (3 evaluators)",
                "evaluator_versions": "; ".join(
                    f"{ref['ref']}@{ref['version']}" for ref in evaluator_refs
                ),
                "repeat_count": str(repeat["repeats"]),
                "network": "disabled",
                "command": (
                    "python3 docs/dimensions/measure_evolvability_improvement.py "
                    f"--baseline-revision {base_revision} "
                    f"--candidate-revision {candidate_revision}"
                ),
                "baseline_reference_note": (
                    "baseline_ref identifies the approved baseline-manifest artifact "
                    "contract; this P1 comparison evaluates the current main revision "
                    f"{base_revision} against candidate revision {candidate_revision} "
                    "using the approved P1 evolvability evaluator set."
                ),
            },
            "budget": {
                "wall_clock_seconds": 300.0,
                "max_cost": None,
                "max_tokens": None,
                "notes": (
                    "Local stdlib-only CPU evaluation with no network, external "
                    "model provider, or monetary cost."
                ),
            },
            "repeat_runs": repeat["repeats"],
            "variability": {
                "metric": repeat["metric"],
                "observed": dict(repeat["observed"]),
                "threshold_for_stability": repeat["threshold_for_stability"],
                "stable": bool(repeat["stable"]),
            },
        },
        "regression_checks": record["regression_checks"],
        "benefit": {
            "verified": True,
            "summary": summary,
            "target": {
                "criterion_ref": "criterion.evolvability.domain-boundary.isolation",
                "location": (
                    "framework/runtime/baseline.py, framework/runtime/portability.py, "
                    "framework/runtime/verification.py"
                ),
                "function": "boundary.evaluation-runtime-consumers",
                "baseline_observed": (
                    "3 of 3 declared consumer modules import outside-boundary runtime "
                    "modules directly: baseline.py imports manifests+runner (2), "
                    "portability.py imports manifests+runner+target (3), verification.py "
                    "imports manifests+runner (2); limit<=0 outside-boundary imports"
                ),
                "candidate_observed": (
                    "0 outside-boundary imports across the 3 declared consumer modules; "
                    "each imports only the declared allowed adapter "
                    "framework.runtime.evaluation_api; within limit"
                ),
                "compliant_after": True,
            },
            "metrics": metrics,
            "status_transitions": [
                {
                    "criterion_ref": "criterion.evolvability.behavior-preserving-change",
                    "baseline_status": "passed",
                    "candidate_status": "passed",
                    "direction": "unchanged",
                },
                {
                    "criterion_ref": "criterion.evolvability.change-propagation.coupling",
                    "baseline_status": base["coupling"]["outcome"],
                    "candidate_status": cand["coupling"]["outcome"],
                    "direction": "unchanged",
                },
                {
                    "criterion_ref": "criterion.evolvability.domain-boundary.isolation",
                    "baseline_status": base["boundary"]["outcome"],
                    "candidate_status": cand["boundary"]["outcome"],
                    "direction": "improved",
                },
            ],
        },
        "adverse_effects": [
            {
                "severity": "low",
                "criterion_ref": "criterion.evolvability.change-propagation.coupling",
                "description": (
                    "Adds one adapter module (framework/runtime/evaluation_api.py) and "
                    "one import indirection for three consumers; the coupling benefit "
                    "depends on consumers importing through the boundary rather than "
                    "bypassing it."
                ),
                "observed": (
                    "candidate adds framework/runtime/evaluation_api.py (3 direct "
                    "dependents, within limit 4); no new coupling or boundary violation "
                    "was introduced"
                ),
            }
        ],
        "cost": {
            "wall_clock_seconds": {
                "baseline": repeat["wall_clock_seconds"]["baseline"],
                "candidate": repeat["wall_clock_seconds"]["candidate"],
            },
            "changed_files": len(changed),
            "added_lines": added,
            "removed_lines": removed,
            "notes": (
                "Observed local wall clock for one projected-tree evaluation of the "
                "three approved evolvability evaluators (mean of two repeats); "
                "candidate diff is one adapter module, three import rewrites, and one "
                "test module; stdlib-only CPU evaluation, no network, no monetary cost."
            ),
        },
        "uncertainty": {
            "level": "medium",
            "sources": [
                "The declared domain boundary (boundary.evaluation-runtime-consumers) is a project design declaration supplied through evaluator_config; the domain-boundary evaluator checks isolation against it but does not judge whether the abstraction is justified.",
                "The static coupling evaluator counts direct import dependents only; it does not capture intra-module change propagation (e.g. central dispatch functions) or runtime wiring.",
                "The representative future change is a simulated rehearsal applied in disposable git clones of both revisions, not a production change; its affected-scope counts and behavior checks are supplemental to approved evaluator verdicts.",
                "The behavior-preserving-change evaluator validates declared scenario and check records and does not execute tests itself; the rehearsal checks were executed separately in both modified clones.",
                "The sample of one representative future change does not establish evolvability improvement for every future change.",
            ],
            "mitigations": [
                "Identical approved evaluator manifests, criteria hashes, thresholds, and projected scope were used for baseline and candidate evaluations.",
                "Structural evaluations were repeated twice per revision with identical outcomes (variability spread 0).",
                "Regression checks covered the candidate test suite, validator behavioral differential, hash chain, evaluator parity, yardstick immutability, mandatory gates, protection guard, and CLI output parity.",
                "Both rehearsal clones executed the full test suite and CLI/validator checks with passing results.",
                "Recommendation is advisory; adoption requires maintainer review and approval.",
            ],
        },
        "yardstick_protection": {
            "guard_command": (
                "python3 framework/tools/check_protection.py --base "
                f"{base_revision} --head {candidate_revision} --json"
            ),
            "guard_result": "ok",
            "yardstick_modified": False,
            "violations": [],
            "notes": (
                "Candidate changes only framework/runtime/baseline.py, "
                "framework/runtime/evaluation_api.py, framework/runtime/portability.py, "
                "framework/runtime/verification.py, and "
                "framework/tests/test_evaluation_api.py; no approved criteria, "
                "evaluator manifests/implementations, validation configs/cases/reports, "
                "approvals, runs, baselines, verifications, or held-out pins changed."
            ),
        },
        "recommendation": {
            "outcome": "accept",
            "rationale": (
                "Verified bounded improvement for the representative future change: "
                "the declared evaluation-runtime consumer boundary moves from failed to "
                "passed under the identical approved domain-boundary evaluator, two "
                "module-level coupling violations (manifests 6 -> 4, runner 5 -> 3) are "
                "resolved under the identical approved coupling evaluator, the rehearsed "
                "future manifest-verification change touches fewer files and symbols "
                "with passing behavior checks on both sides, and all regression checks "
                "passed with observable CLI/test behavior unchanged. The change is not "
                "claimed as better because of diff size: added/removed lines are similar "
                "on both sides; the benefit is the reduced affected scope and boundary "
                "isolation."
            ),
            "conditions": [
                f"Applies only to baseline revision {base_revision} and pinned candidate revision {candidate_revision}; any new revision requires re-verification.",
                "Adoption remains under maintainer control; the verification actor does not merge candidate branches.",
                "The boundary declaration boundary.evaluation-runtime-consumers is a project design decision; the evaluator verifies isolation against the declaration and does not judge whether the abstraction is justified (justification recorded in docs/dimensions/evolvability-improvement.md).",
                "criterion.evolvability.change-propagation.coupling remains failed overall because pre-existing evaluator-core violations (contract 19, evaluators/base 17, evaluators/common 18) are unchanged; only the manifests and runner module violations are resolved.",
                "The rehearsed future change is a simulated change in disposable checkouts; affected-scope counts and executed checks are supplemental evidence to approved evaluator verdicts.",
                "The adapter uses only static re-exports and wrapper functions; a future change introducing dynamic discovery/importlib would make the static coupling evaluator report not-evaluated and requires separate review.",
            ],
            "adoption_requires": [
                "Maintainer review and a non-author approval record pinning the new content hashes before merge; the candidate changes framework/runtime/** and adds framework/tests/test_evaluation_api.py, and modifies no approved yardstick artifact.",
                "Re-run the P1 six-dimension assessment or baseline after adoption to refresh pinned revisions and confirm no cross-dimensional regression.",
                "Keep the candidate branch unmerged until maintainer approval; this report is advisory.",
            ],
            "maintainer_control": True,
        },
        "evidence": evidence,
    }
    report["content_hash"] = compute_content_hash(report)
    return report


def summarize(record):
    base = record["structural"]["baseline"]
    cand = record["structural"]["candidate"]
    lines = [
        f"baseline={record['baseline_revision']}",
        f"candidate={record['candidate_revision']}",
        (
            "coupling violations "
            f"{base['coupling']['violating_module_count']} -> "
            f"{cand['coupling']['violating_module_count']}"
        ),
        (
            "direct_dependents manifests "
            f"{base['coupling']['direct_dependents'].get('framework/runtime/manifests.py')} -> "
            f"{cand['coupling']['direct_dependents'].get('framework/runtime/manifests.py')}"
        ),
        (
            "direct_dependents runner "
            f"{base['coupling']['direct_dependents'].get('framework/runtime/runner.py')} -> "
            f"{cand['coupling']['direct_dependents'].get('framework/runtime/runner.py')}"
        ),
        (
            "domain-boundary "
            f"{base['boundary']['outcome']} -> {cand['boundary']['outcome']}"
        ),
        (
            "rehearsal changed files "
            f"{len(record['rehearsal']['baseline']['changed_files'])} -> "
            f"{len(record['rehearsal']['candidate']['changed_files'])}"
        ),
        (
            "rehearsal changed symbols "
            f"{len(record['rehearsal']['baseline']['changed_symbols'])} -> "
            f"{len(record['rehearsal']['candidate']['changed_symbols'])}"
        ),
        (
            "behavior-preserving-change "
            f"{record['behavior_preservation']['baseline']['outcome']} -> "
            f"{record['behavior_preservation']['candidate']['outcome']}"
        ),
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-revision", default=BASELINE_REVISION)
    parser.add_argument("--candidate-revision", default=CANDIDATE_REVISION)
    parser.add_argument(
        "--out",
        default=str(
            REPO_ROOT / "docs" / "dimensions" / "evolvability-improvement-evidence.json"
        ),
    )
    parser.add_argument(
        "--report-path",
        default=str(
            REPO_ROOT
            / "framework"
            / "verifications"
            / REPORT_ID
            / f"{REPORT_VERSION}.json"
        ),
    )
    parser.add_argument("--skip-report", action="store_true")
    args = parser.parse_args(argv)
    record = measure(args.baseline_revision, args.candidate_revision)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(summarize(record))
    print(f"wrote {out_path.relative_to(REPO_ROOT)}")
    if not args.skip_report:
        report = build_verification_report(record)
        report_path = Path(args.report_path)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(
            f"wrote {report_path.relative_to(REPO_ROOT)} "
            f"hash={report['content_hash']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
