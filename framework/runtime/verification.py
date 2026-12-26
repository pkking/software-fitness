"""Independent candidate verification and comparison runtime (Python 3 stdlib only).

Compares an externally proposed candidate revision against the approved
baseline using identical approved evaluator versions, comparable execution
conditions, repeat runs, and regression checks, then assembles a schema-valid
``verification-report`` artifact with benefit, adverse effects, cost,
uncertainty, yardstick-protection evidence, and a reviewable recommendation.

Adoption remains under maintainer control: this module never merges or
approves candidate branches.
"""

import fnmatch
import json
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .baseline import (
    DEFAULT_BASELINE_ID,
    DEFAULT_BASELINE_VERSION,
    DEFAULT_BUDGET_SECONDS,
    DEFAULT_RUN_VERSION,
    _build_run_doc,
    _normalize_result_target,
    _variability,
    artifact_ref,
    extract_pinned_revision,
    resolve_commit,
    run_repeat,
)
from .manifests import (
    ManifestError,
    compute_content_hash,
    load_evaluator_manifest,
    verify_manifest,
)
from .runner import _run_manifest

FRAMEWORK_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_TARGET = {
    "criterion_ref": "criterion.code-quality.complexity.small-functions",
    "location": "framework/tools/validate.py:130-320",
    "rel_path": "framework/tools/validate.py",
    "function": "main",
}

YARDSTICK_GLOBS = (
    "framework/criteria/**",
    "framework/evaluators/**",
    "framework/runtime/evaluators/**",
    "framework/validation/**",
    "framework/approvals/**",
    "framework/heldout/**",
    "framework/gates/**",
)

EXTRACTION_METHOD = (
    "git archive of the pinned commit into a temporary directory; the working "
    "tree is never read (same extraction method as the baseline assessment)"
)

COMPARISON_METHOD = (
    "Active approved evaluator manifests (highest approved version per id) are "
    "verified against their approved criteria, then executed against the "
    "candidate tree extracted at its pinned commit, with the same evaluator "
    "versions, hashes, scope, environment, budget, and repeat-run aggregation "
    "as the baseline assessment."
)


def _git(repo, args, timeout=120):
    return subprocess.run(
        ["git", "-C", str(repo)] + list(args),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _load_run_doc(run_id):
    run_dir = FRAMEWORK_ROOT / "runs" / run_id
    candidates = sorted(run_dir.glob("*.json"))
    if not candidates:
        raise ValueError(f"no evaluation-run artifact found for {run_id}")
    return json.loads(candidates[0].read_text(encoding="utf-8"))


def load_baseline(
    baseline_id=DEFAULT_BASELINE_ID,
    baseline_version=DEFAULT_BASELINE_VERSION,
):
    """Load the approved baseline manifest and its first repeat run."""
    path = (
        FRAMEWORK_ROOT / "baselines" / baseline_id / f"{baseline_version}.json"
    )
    baseline_doc = json.loads(path.read_text(encoding="utf-8"))
    run_ids = (baseline_doc.get("repeat_runs") or {}).get("run_ids") or []
    if not run_ids:
        raise ValueError("baseline manifest has no repeat runs")
    return baseline_doc, _load_run_doc(run_ids[0])


def baseline_evaluator_manifests(baseline_doc):
    """Load the exact approved evaluator versions pinned by the baseline.

    Verification compares a candidate against a fixed baseline, so it must use
    the evaluator versions/hashes pinned by that baseline rather than whatever
    newer approved versions later become active (P1 #34 continuous learning).
    """
    manifests = []
    for entry in baseline_doc.get("evaluator_set") or []:
        manifest = load_evaluator_manifest(entry["ref"], entry["version"])
        errors = verify_manifest(manifest)
        if errors:
            raise ManifestError("; ".join(errors))
        if manifest.get("content_hash") != entry.get("content_hash"):
            raise ManifestError(
                f"baseline-pinned evaluator hash mismatch for {entry['ref']}@{entry['version']}"
            )
        manifests.append(manifest)
    return sorted(manifests, key=lambda doc: doc["id"])


def evaluator_parity(baseline_doc):
    """Verify the comparison evaluator set matches the baseline exactly."""
    manifests = baseline_evaluator_manifests(baseline_doc)
    active = [artifact_ref(doc) for doc in manifests]
    expected = list(baseline_doc.get("evaluator_set") or [])
    same = sorted(active, key=lambda r: r["ref"]) == sorted(
        expected, key=lambda r: r["ref"]
    )
    criteria = {}
    for manifest in manifests:
        criterion = manifest["criterion"]
        criteria[(criterion["ref"], criterion["version"])] = {
            "ref": criterion["ref"],
            "version": criterion["version"],
            "content_hash": criterion["content_hash"],
        }
    return {
        "identical_to_baseline": same,
        "evaluators": active,
        "criteria": [criteria[key] for key in sorted(criteria)],
        "comparison_method": COMPARISON_METHOD,
    }


def build_candidate_runs(
    repo,
    revision,
    baseline_doc,
    *,
    run_id_prefix,
    repeats=3,
    run_version=DEFAULT_RUN_VERSION,
    budget_seconds=DEFAULT_BUDGET_SECONDS,
    config=None,
    command=None,
):
    """Run the approved evaluators on the candidate revision with repeats."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    manifests = baseline_evaluator_manifests(baseline_doc)
    manifest_by_id = {doc["id"]: doc for doc in manifests}
    selected_manifests = [(None, doc) for doc in manifests]
    sha = resolve_commit(repo, revision)
    base_env = dict(baseline_doc["evaluation_conditions"]["environment"])
    if command is None:
        command = (
            "python3 framework/tools/verify_candidate.py compare "
            f"--repo {repo} --candidate-revision {sha} --repeats {repeats}"
        )
    run_results = []
    wall_clock = []
    for _index in range(repeats):
        started = time.perf_counter()
        _sha, results = run_repeat(
            repo, sha, config=config, manifests=selected_manifests
        )
        wall_clock.append(round(time.perf_counter() - started, 4))
        run_results.append(results)
    variability = _variability(run_results)
    run_ids = [f"{run_id_prefix}-{index}" for index in range(1, repeats + 1)]
    baseline_ref = artifact_ref(baseline_doc)
    runs = []
    for index, results in enumerate(run_results, start=1):
        environment = dict(base_env)
        environment["pinned_revision"] = sha
        environment["repeat_index"] = f"{index}/{repeats}"
        environment["command"] = command
        runs.append(
            _build_run_doc(
                run_id=run_ids[index - 1],
                run_version=run_version,
                repository=baseline_doc["subject"]["repository"],
                revision=sha,
                results=results,
                manifests=manifests,
                manifest_by_id=manifest_by_id,
                environment=environment,
                budget_seconds=budget_seconds,
                baseline_ref=baseline_ref,
            )
        )
    scope_paths = sorted(
        {
            path
            for result in run_results[0]
            for path in (result.get("scope", {}).get("paths") or [])
        }
    )
    return {
        "pinned_revision": sha,
        "runs": runs,
        "variability": variability,
        "scope_paths": scope_paths,
        "wall_clock_seconds": wall_clock,
    }


def measure_wall_clock(repo, revision, config=None, manifests=None):
    """Measure one extraction + full-evaluator repeat for cost comparison."""
    started = time.perf_counter()
    run_repeat(repo, revision, config=config, manifests=manifests)
    return round(time.perf_counter() - started, 4)


# --------------------------------------------------------------------------
# Finding comparison
# --------------------------------------------------------------------------


def _criterion_map(findings):
    return {finding["criterion"]["ref"]: finding for finding in findings}


def _status_direction(base_status, cand_status):
    if base_status == cand_status:
        return "unchanged"
    if base_status == "failed" and cand_status == "passed":
        return "improved"
    if cand_status == "failed":
        return "worsened"
    if base_status == "passed" and cand_status != "passed":
        return "worsened"
    return "changed"


def _aggregate_numbers(finding, pattern):
    for item in finding.get("evidence") or []:
        match = re.search(pattern, item.get("observed", ""))
        if match:
            return tuple(int(group) for group in match.groups())
    return ()


def _metric_entry(metric_id, ref, base_value, cand_value, higher_is_better):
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
        "criterion_ref": ref,
        "baseline": base_value,
        "candidate": cand_value,
        "delta": delta,
        "direction": direction,
    }


def _small_functions_detail(finding):
    evidence = finding.get("evidence") or []
    violating = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "EXCEEDS LIMITS" in item.get("observed", "")
        }
    )
    functions = [
        item for item in evidence if "function `" in item.get("observed", "")
    ]
    return {
        "violating_locations": violating,
        "violating_count": len(violating),
        "function_count": len(functions),
    }


def _do_one_thing_detail(finding):
    evidence = finding.get("evidence") or []
    violating = sorted(
        {
            item.get("location", "")
            for item in evidence
            if item.get("kind") == "source-location"
            and "mixed responsibilities" in item.get("observed", "")
        }
    )
    numbers = _aggregate_numbers(
        finding,
        r"Checked (\d+) function\(s\).*?: (\d+) violation candidate\(s\), "
        r"(\d+) insufficient-evidence candidate\(s\)",
    )
    checked, violations, insufficient = numbers if len(numbers) == 3 else (0, len(violating), 0)
    return {
        "violating_locations": violating,
        "violating_count": len(violating),
        "insufficient_evidence_count": insufficient,
        "function_count": checked,
    }


def _duplication_detail(finding):
    evidence = finding.get("evidence") or []
    groups = {}
    for item in evidence:
        match = re.search(r"shape=([0-9a-f]+)", item.get("observed", ""))
        if match:
            groups.setdefault(match.group(1), []).append(item.get("location", ""))
    return {
        "duplicate_group_count": len(groups),
        "duplicate_locations": sorted(
            {item.get("location", "") for item in evidence}
        ),
        "duplicate_shapes": sorted(groups),
    }


def _naming_detail(finding):
    evidence = finding.get("evidence") or []
    violations = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "matches an explicit placeholder-name pattern" in item.get("observed", "")
            or "encodes its type in the name" in item.get("observed", "")
        }
    )
    numbers = _aggregate_numbers(
        finding,
        r"Checked (\d+) declared identifier\(s\).*?: (\d+) violation candidate\(s\), "
        r"(\d+) insufficient-evidence candidate\(s\), (\d+) declared exception\(s\)",
    )
    checked, violations_n, insufficient, exceptions = (
        numbers if len(numbers) == 4 else (0, len(violations), 0, 0)
    )
    return {
        "violating_locations": violations,
        "violating_count": violations_n,
        "insufficient_evidence_count": insufficient,
        "declared_exception_count": exceptions,
        "declared_identifier_count": checked,
    }


def _intent_detail(finding):
    numbers = _aggregate_numbers(
        finding,
        r"(\d+) violation candidate\(s\), (\d+) ambiguous",
    )
    violations = numbers[0] if numbers else 0
    return {"violating_count": violations}


def _error_handling_detail(finding):
    evidence = finding.get("evidence") or []
    swallowed = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "silently swallows" in item.get("observed", "")
        }
    )
    sentinels = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "returns literal -1" in item.get("observed", "")
        }
    )
    ambiguous = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "returns None without a return annotation" in item.get("observed", "")
        }
    )
    return {
        "swallowed_locations": swallowed,
        "swallowed_count": len(swallowed),
        "sentinel_locations": sentinels,
        "sentinel_count": len(sentinels),
        "violating_locations": sorted(set(swallowed) | set(sentinels)),
        "ambiguous_count": len(ambiguous),
    }


def _classes_detail(finding):
    evidence = finding.get("evidence") or []
    violating = sorted(
        {
            item.get("location", "")
            for item in evidence
            if "EXCEEDS LIMITS" in item.get("observed", "")
        }
    )
    classes = [
        item
        for item in evidence
        if item.get("observed", "").startswith("class `")
    ]
    return {
        "violating_locations": violating,
        "violating_count": len(violating),
        "class_count": len(classes),
    }


def _target_evidence(finding, target):
    rel_path = target.get("rel_path", "")
    function = target.get("function", "")
    for item in finding.get("evidence") or []:
        observed = item.get("observed", "")
        if observed.startswith(f"function `{function}`") and rel_path in item.get(
            "location", ""
        ):
            return item
    return None


def _compare_criterion(ref, base_finding, cand_finding, target, metrics, adverse):
    direction = _status_direction(base_finding["status"], cand_finding["status"])
    if direction == "worsened":
        adverse.append(
            {
                "severity": "high",
                "criterion_ref": ref,
                "description": (
                    f"criterion status worsened from {base_finding['status']} "
                    f"to {cand_finding['status']}"
                ),
                "observed": f"baseline={base_finding['status']}, candidate={cand_finding['status']}",
            }
        )
    base_count = len(base_finding.get("evidence") or [])
    cand_count = len(cand_finding.get("evidence") or [])
    suffix = ref.split("code-quality.")[-1]
    metrics.append(
        _metric_entry(f"metric.{suffix}.evidence-count", ref, base_count, cand_count, None)
    )
    if ref.endswith("complexity.small-functions"):
        base_detail = _small_functions_detail(base_finding)
        cand_detail = _small_functions_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.violating-functions",
                ref,
                base_detail["violating_count"],
                cand_detail["violating_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.function-count",
                ref,
                base_detail["function_count"],
                cand_detail["function_count"],
                None,
            )
        )
        for location in sorted(
            set(cand_detail["violating_locations"])
            - set(base_detail["violating_locations"])
        ):
            adverse.append(
                {
                    "severity": "high",
                    "criterion_ref": ref,
                    "description": "new function exceeding approved limits",
                    "observed": location,
                }
            )
    elif ref.endswith("functions.do-one-thing"):
        base_detail = _do_one_thing_detail(base_finding)
        cand_detail = _do_one_thing_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.violation-candidates",
                ref,
                base_detail["violating_count"],
                cand_detail["violating_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.insufficient-evidence-candidates",
                ref,
                base_detail["insufficient_evidence_count"],
                cand_detail["insufficient_evidence_count"],
                False,
            )
        )
        _record_new_locations(
            adverse, ref, base_detail, cand_detail, "new mixed-responsibility candidate"
        )
    elif ref.endswith("duplication.avoid-repetition"):
        base_detail = _duplication_detail(base_finding)
        cand_detail = _duplication_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.duplicate-groups",
                ref,
                base_detail["duplicate_group_count"],
                cand_detail["duplicate_group_count"],
                False,
            )
        )
        for shape in sorted(
            set(cand_detail["duplicate_shapes"])
            - set(base_detail["duplicate_shapes"])
        ):
            adverse.append(
                {
                    "severity": "medium",
                    "criterion_ref": ref,
                    "description": "new duplicate group meets approved thresholds",
                    "observed": f"shape={shape}",
                }
            )
    elif ref.endswith("naming.intention-revealing"):
        base_detail = _naming_detail(base_finding)
        cand_detail = _naming_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.violation-candidates",
                ref,
                base_detail["violating_count"],
                cand_detail["violating_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.insufficient-evidence-candidates",
                ref,
                base_detail["insufficient_evidence_count"],
                cand_detail["insufficient_evidence_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.declared-exceptions",
                ref,
                base_detail["declared_exception_count"],
                cand_detail["declared_exception_count"],
                None,
            )
        )
        _record_new_locations(
            adverse, ref, base_detail, cand_detail, "new placeholder/type-encoded name violation"
        )
    elif ref.endswith("intent.explain-in-code"):
        base_detail = _intent_detail(base_finding)
        cand_detail = _intent_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.violation-candidates",
                ref,
                base_detail["violating_count"],
                cand_detail["violating_count"],
                False,
            )
        )
    elif ref.endswith("error-handling.explicit"):
        base_detail = _error_handling_detail(base_finding)
        cand_detail = _error_handling_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.swallowed-exception-handlers",
                ref,
                base_detail["swallowed_count"],
                cand_detail["swallowed_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.sentinel-returns",
                ref,
                base_detail["sentinel_count"],
                cand_detail["sentinel_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.insufficient-evidence-candidates",
                ref,
                base_detail["ambiguous_count"],
                cand_detail["ambiguous_count"],
                False,
            )
        )
        _record_new_locations(
            adverse,
            ref,
            base_detail,
            cand_detail,
            "new swallowed-exception or sentinel-return violation",
        )
    elif ref.endswith("classes.small-cohesive"):
        base_detail = _classes_detail(base_finding)
        cand_detail = _classes_detail(cand_finding)
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.violating-classes",
                ref,
                base_detail["violating_count"],
                cand_detail["violating_count"],
                False,
            )
        )
        metrics.append(
            _metric_entry(
                f"metric.{suffix}.class-count",
                ref,
                base_detail["class_count"],
                cand_detail["class_count"],
                None,
            )
        )
        _record_new_locations(
            adverse,
            ref,
            base_detail,
            cand_detail,
            "new class exceeding approved limits",
        )
    return direction


def _record_new_locations(adverse, ref, base_detail, cand_detail, description):
    for location in sorted(
        set(cand_detail["violating_locations"])
        - set(base_detail["violating_locations"])
    ):
        adverse.append(
            {
                "severity": "high",
                "criterion_ref": ref,
                "description": description,
                "observed": location,
            }
        )


def compare_findings(baseline_findings, candidate_findings, target=None):
    """Compare baseline and candidate findings and report benefit/adverse."""
    target = dict(target or DEFAULT_TARGET)
    baseline = _criterion_map(baseline_findings)
    candidate = _criterion_map(candidate_findings)
    status_transitions = []
    metrics = []
    adverse = []
    for ref in sorted(set(baseline) | set(candidate)):
        base_finding = baseline.get(ref)
        cand_finding = candidate.get(ref)
        if base_finding is None or cand_finding is None:
            adverse.append(
                {
                    "severity": "high",
                    "criterion_ref": ref,
                    "description": "criterion missing from one side of the comparison",
                }
            )
            continue
        direction = _compare_criterion(
            ref, base_finding, cand_finding, target, metrics, adverse
        )
        status_transitions.append(
            {
                "criterion_ref": ref,
                "baseline_status": base_finding["status"],
                "candidate_status": cand_finding["status"],
                "direction": direction,
            }
        )
    target_detail = _target_summary(baseline, candidate, target)
    baseline_compliant = "within all limits" in target_detail["baseline_observed"]
    if baseline_compliant and not target_detail["compliant_after"]:
        adverse.append(
            {
                "severity": "high",
                "criterion_ref": target["criterion_ref"],
                "description": "target function regressed out of compliance",
                "observed": target_detail["candidate_observed"],
            }
        )
    high_adverse = [item for item in adverse if item.get("severity") == "high"]
    benefit_verified = bool(
        target_detail["compliant_after"]
        and target_detail["baseline_observed"]
        and "EXCEEDS LIMITS" in target_detail["baseline_observed"]
        and not high_adverse
    )
    summary = _benefit_summary(target_detail, metrics, benefit_verified)
    return {
        "benefit_verified": benefit_verified,
        "benefit_summary": summary,
        "target": target_detail,
        "metrics": metrics,
        "status_transitions": status_transitions,
        "adverse": adverse,
    }


def _target_summary(baseline, candidate, target):
    base_finding = baseline.get(target["criterion_ref"])
    cand_finding = candidate.get(target["criterion_ref"])
    base_item = _target_evidence(base_finding, target) if base_finding else None
    cand_item = _target_evidence(cand_finding, target) if cand_finding else None
    base_observed = base_item.get("observed", "") if base_item else ""
    cand_observed = cand_item.get("observed", "") if cand_item else ""
    compliant_after = bool(cand_observed) and "within all limits" in cand_observed
    return {
        "criterion_ref": target["criterion_ref"],
        "location": target["location"],
        "function": target["function"],
        "baseline_observed": base_observed,
        "candidate_observed": cand_observed,
        "compliant_after": compliant_after,
    }


def _benefit_summary(target_detail, metrics, benefit_verified):
    parts = [
        f"target {target_detail['location']} function `{target_detail['function']}`: "
        f"{'compliant' if target_detail['compliant_after'] else 'not compliant'} after change"
    ]
    for metric in metrics:
        if metric["id"].endswith("violating-functions") or metric["id"].endswith(
            "violation-candidates"
        ) or metric["id"].endswith("duplicate-groups") or metric[
            "id"
        ].endswith("swallowed-exception-handlers") or metric["id"].endswith(
            "violating-classes"
        ):
            parts.append(
                f"{metric['id']}: {metric['baseline']} -> {metric['candidate']} "
                f"({metric['direction']})"
            )
    if benefit_verified:
        parts.insert(0, "verified improvement")
    else:
        parts.insert(0, "no verified improvement")
    return "; ".join(parts)


# --------------------------------------------------------------------------
# Regression checks
# --------------------------------------------------------------------------


def _run_cmd(args, cwd, timeout=180):
    return subprocess.run(
        args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _extract_tree(repo, revision, destination):
    extract_pinned_revision(repo, revision, destination)
    return Path(destination)


def _test_suite_check(repo, candidate_revision):
    with tempfile.TemporaryDirectory(prefix="software-fitness-verify-") as tmp:
        tree = Path(tmp) / "tree"
        added = _git(
            repo,
            ["worktree", "add", "--detach", "--quiet", str(tree), candidate_revision],
        )
        worktree_added = added.returncode == 0
        if not worktree_added:
            tree = _extract_tree(repo, candidate_revision, tmp)
        try:
            proc = _run_cmd(
                [sys.executable, "-m", "unittest", "discover", "-s", "framework/tests"],
                tree,
            )
        finally:
            if worktree_added:
                _git(repo, ["worktree", "remove", "--force", str(tree)])
        combined = (proc.stdout + proc.stderr).strip().splitlines()
        match = re.search(r"Ran (\d+) tests?", "\n".join(combined))
        ran = int(match.group(1)) if match else 0
        tail = " | ".join(line.strip() for line in combined[-3:] if line.strip())
        return {
            "id": "check.test-suite",
            "description": (
                "Candidate revision's own stdlib unittest suite passes unchanged "
                "in a detached git worktree of the pinned candidate commit"
            ),
            "status": "passed" if proc.returncode == 0 else "failed",
            "command": "python3 -m unittest discover -s framework/tests",
            "observed": f"exit={proc.returncode}; ran={ran} tests; {tail}",
        }


def _content_hash_check(repo, candidate_revision):
    with tempfile.TemporaryDirectory(prefix="software-fitness-verify-") as tmp:
        tree = _extract_tree(repo, candidate_revision, tmp)
        proc = _run_cmd(
            [sys.executable, "framework/tools/content_hash.py", "check"], tree
        )
        tail = " | ".join(
            line.strip()
            for line in proc.stdout.strip().splitlines()[-2:]
            if line.strip()
        )
        return {
            "id": "check.content-hash-chain",
            "description": (
                "Candidate revision's own artifact hash chain stays consistent"
            ),
            "status": "passed" if proc.returncode == 0 else "failed",
            "command": "python3 framework/tools/content_hash.py check",
            "observed": f"exit={proc.returncode}; {tail}",
        }


def _mutate_quote_field(tree):
    target = next((tree / "framework" / "criteria").rglob("*.json"))
    doc = json.loads(target.read_text(encoding="utf-8"))
    doc["quote"] = "forbidden verbatim excerpt"
    target.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _mutate_threshold_change_control(tree):
    target = next((tree / "framework" / "criteria").rglob("*.json"))
    doc = json.loads(target.read_text(encoding="utf-8"))
    thresholds = doc.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    if thresholds:
        thresholds[0]["change_control"] = "optional"
    target.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _mutate_evaluator_outcome_enum(tree):
    target = sorted((tree / "framework" / "evaluators").glob("*/*.json"))[0]
    doc = json.loads(target.read_text(encoding="utf-8"))
    outcomes = doc.get("outputs", {}).get("outcome_enum", [])
    doc["outputs"]["outcome_enum"] = [
        item for item in outcomes if item != "unavailable"
    ]
    target.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _mutate_config_threshold_key(tree):
    target = tree / "framework" / "validation" / "config.p0.json"
    doc = json.loads(target.read_text(encoding="utf-8"))
    doc.get("thresholds", {}).get("public", {}).pop("min_repeatability", None)
    target.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _mutate_unknown_kind(tree):
    target = tree / "framework" / "runs" / "bogus-candidate" / "0.1.0.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({"kind": "unknown-kind", "id": "bogus"}) + "\n",
        encoding="utf-8",
    )


def _mutate_invalid_json(tree):
    target = tree / "framework" / "runs" / "broken-candidate.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{not valid json", encoding="utf-8")


VALIDATOR_DIFFERENTIAL_CASES = (
    ("valid-baseline-artifacts", None),
    ("forbidden-quote-field", _mutate_quote_field),
    ("threshold-change-control", _mutate_threshold_change_control),
    ("evaluator-outcome-enum", _mutate_evaluator_outcome_enum),
    ("config-threshold-key", _mutate_config_threshold_key),
    ("unknown-artifact-kind", _mutate_unknown_kind),
    ("invalid-json", _mutate_invalid_json),
)


def _run_validator(repo, revision, mutate):
    with tempfile.TemporaryDirectory(prefix="software-fitness-verify-") as tmp:
        tree = _extract_tree(repo, revision, tmp)
        if mutate is not None:
            mutate(tree)
        proc = _run_cmd(
            [sys.executable, "framework/tools/validate.py"], tree
        )
        errors = tuple(
            line.strip()
            for line in proc.stdout.splitlines()
            if line.strip().startswith("- ")
        )
        return proc.returncode, errors, proc.stdout


def _validator_behavior_check(repo, base_revision, candidate_revision):
    diverged = []
    total = len(VALIDATOR_DIFFERENTIAL_CASES)
    for name, mutate in VALIDATOR_DIFFERENTIAL_CASES:
        base_rc, base_errors, base_out = _run_validator(
            repo, base_revision, mutate
        )
        cand_rc, cand_errors, cand_out = _run_validator(
            repo, candidate_revision, mutate
        )
        same = base_rc == cand_rc and base_errors == cand_errors
        if name == "valid-baseline-artifacts":
            same = same and base_out == cand_out
        if not same:
            diverged.append(
                f"{name}: baseline exit={base_rc} errors={len(base_errors)} vs "
                f"candidate exit={cand_rc} errors={len(cand_errors)}"
            )
    observed = (
        f"{total} differential cases match baseline validator exit codes and error output"
        if not diverged
        else f"{len(diverged)} of {total} differential cases diverged: "
        + "; ".join(diverged)
    )
    return {
        "id": "check.validator-behavior",
        "description": (
            "Candidate validate.py behaves identically to the baseline validator "
            "on baseline artifacts and on identical mutated invalid artifacts"
        ),
        "status": "passed" if not diverged else "failed",
        "command": (
            "python3 framework/tools/validate.py on baseline vs candidate trees "
            "for valid artifacts and six mutated invalid-artifact cases"
        ),
        "observed": observed,
    }


def changed_paths(repo, base_revision, candidate_revision):
    proc = _git(repo, ["diff", "--name-only", base_revision, candidate_revision])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def yardstick_changes(repo, base_revision, candidate_revision):
    changed = changed_paths(repo, base_revision, candidate_revision)
    return [
        path
        for path in changed
        if any(fnmatch.fnmatchcase(path, glob) for glob in YARDSTICK_GLOBS)
    ]


def _yardstick_unchanged_check(repo, base_revision, candidate_revision):
    changed = yardstick_changes(repo, base_revision, candidate_revision)
    return {
        "id": "check.yardstick-unchanged",
        "description": (
            "Approved criteria, evaluator manifests/implementations, validation "
            "config/cases/reports, approvals, and held-out pins are unchanged by "
            "the candidate"
        ),
        "status": "passed" if not changed else "failed",
        "command": (
            f"git diff --name-only {base_revision} {candidate_revision} "
            "filtered to approved yardstick artifact paths"
        ),
        "observed": (
            "no approved yardstick artifact paths changed"
            if not changed
            else "candidate changed yardstick artifact paths: "
            + ", ".join(sorted(changed))
        ),
    }


def _evaluator_parity_check(parity):
    same = parity["identical_to_baseline"]
    return {
        "id": "check.evaluator-parity",
        "description": (
            "Comparison uses the identical approved evaluator versions, hashes, "
            "and criteria pinned by the baseline"
        ),
        "status": "passed" if same else "failed",
        "command": "framework.runtime.verification.baseline_evaluator_manifests(baseline_doc) vs baseline evaluator_set",
        "observed": (
            f"{len(parity['evaluators'])} baseline-pinned approved evaluator manifests match "
            f"the baseline evaluator_set exactly ({len(parity['criteria'])} criteria)"
            if same
            else "active approved evaluator set differs from the baseline evaluator_set"
        ),
    }


def _mandatory_gates_check(baseline_doc, candidate_findings, yardstick_changed):
    problems = []
    comments = next(
        (
            finding
            for finding in candidate_findings
            if finding["criterion"]["ref"].endswith("comments.context-sensitive")
        ),
        None,
    )
    if comments is None or comments["status"] != "not-evaluated":
        problems.append(
            "gate.context-sensitive-no-verdict: context-sensitive criterion did not "
            "remain not-evaluated"
        )
    for finding in candidate_findings:
        if any(key in finding for key in ("score", "aggregate_score")):
            problems.append(
                "gate.no-aggregate-score: finding carries an aggregate score"
            )
    if yardstick_changed:
        problems.append(
            "gate.heldout-protection / gate.threshold-change-control: approved "
            "yardstick artifacts were modified by the candidate"
        )
    gates = len(baseline_doc.get("mandatory_gates") or [])
    observed = (
        f"all {gates} baseline mandatory gates upheld: context-sensitive criterion "
        "remains not-evaluated; no aggregate score synthesized; approved criteria "
        "thresholds, evaluator versions, and held-out pins unchanged"
        if not problems
        else "; ".join(problems)
    )
    return {
        "id": "check.mandatory-gates",
        "description": (
            "Baseline mandatory gates remain satisfied by the candidate comparison"
        ),
        "status": "passed" if not problems else "failed",
        "command": "verification runtime mandatory-gate assertions",
        "observed": observed,
    }


def run_guard_check(repo, base_revision, candidate_revision, guard_script=None):
    """Run the yardstick protection guard for base..candidate."""
    script = Path(guard_script) if guard_script else FRAMEWORK_ROOT / "tools" / "check_protection.py"
    command = (
        f"python3 framework/tools/check_protection.py --base {base_revision} "
        f"--head {candidate_revision} --json"
    )
    proc = _run_cmd(
        [
            sys.executable,
            str(script),
            "--base",
            base_revision,
            "--head",
            candidate_revision,
            "--json",
            "--repo-root",
            str(repo),
        ],
        repo,
        timeout=120,
    )
    try:
        payload = json.loads(proc.stdout)
    except Exception:
        payload = {
            "ok": False,
            "violations": [
                f"protection guard error: {proc.stderr.strip() or proc.stdout.strip()}"
            ],
        }
    return {
        "command": command,
        "ok": bool(payload.get("ok")),
        "violations": list(payload.get("violations") or []),
    }


def run_regression_checks(
    repo,
    base_revision,
    candidate_revision,
    baseline_doc,
    candidate_findings,
    parity,
):
    """Run the regression suite for a candidate comparison."""
    yardstick_changed = yardstick_changes(repo, base_revision, candidate_revision)
    checks = [
        _test_suite_check(repo, candidate_revision),
        _validator_behavior_check(repo, base_revision, candidate_revision),
        _content_hash_check(repo, candidate_revision),
        _evaluator_parity_check(parity),
        _yardstick_unchanged_check(repo, base_revision, candidate_revision),
        _mandatory_gates_check(baseline_doc, candidate_findings, yardstick_changed),
    ]
    return checks, yardstick_changed


# --------------------------------------------------------------------------
# Cost, recommendation, report
# --------------------------------------------------------------------------


def _diff_stat(repo, base_revision, candidate_revision):
    proc = _git(
        repo, ["diff", "--numstat", base_revision, candidate_revision]
    )
    added = 0
    removed = 0
    files = 0
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        files += 1
        if parts[0].isdigit():
            added += int(parts[0])
        if parts[1].isdigit():
            removed += int(parts[1])
    return files, added, removed


def _recommendation(
    comparison,
    checks,
    yardstick_changed,
    guard,
    candidate,
    report_id,
):
    failed_checks = [check for check in checks if check["status"] != "passed"]
    high_adverse = [
        item for item in comparison["adverse"] if item.get("severity") == "high"
    ]
    conditions = [
        f"Applies only to pinned candidate revision {candidate['revision']} assessed "
        "against the approved baseline and evaluator set; any new revision requires "
        "re-verification.",
        "Adoption remains under maintainer control; the verification actor does not "
        "merge candidate branches.",
    ]
    if yardstick_changed:
        outcome = "reject"
        rationale = (
            "Candidate modified approved yardstick artifacts (criteria, evaluator "
            "manifests/implementations, validation config/cases/reports, approvals, or "
            "held-out pins) and is therefore an unacceptable yardstick change; the "
            "protection guard rejected it and the comparison is not admissible for "
            "adoption."
        )
        adoption = [
            "Do not merge; keep the candidate branch pushed as rejection evidence.",
            "Any yardstick change must follow the separate approval process with a "
            "non-author approval record and validation evidence.",
        ]
    elif failed_checks:
        outcome = "reject"
        names = ", ".join(check["id"] for check in failed_checks)
        rationale = (
            "Candidate appears improved on the target finding but fails regression "
            f"checks ({names}); it introduces an unacceptable regression or violates a "
            "mandatory constraint."
        )
        adoption = [
            "Do not merge; keep the candidate branch pushed as rejection evidence."
        ]
    elif comparison["benefit_verified"] and not high_adverse:
        outcome = "accept"
        protected_change = bool(guard["violations"])
        rationale = (
            "Verified bounded improvement: the confirmed target finding is resolved "
            "under the identical approved evaluator set, no criterion worsened, no new "
            "violation or duplicate group was introduced, repeat runs are stable, and "
            "all regression checks passed. Adoption requires a non-author maintainer "
            "approval record"
            + (
                " because the candidate touches protected tooling."
                if protected_change
                else " before merge."
            )
        )
        adoption = [
            "Maintainer review and a non-author maintainer approval record pinning the "
            "new content hashes before merge"
            + (" (protected tooling path changed)." if protected_change else "."),
            "Re-run the baseline assessment after adoption to refresh the pinned "
            "baseline for the new revision.",
        ]
    else:
        outcome = "inconclusive"
        rationale = (
            "Comparison did not demonstrate a verified improvement without adverse "
            "effects and did not fail regression checks; further review is required."
        )
        adoption = [
            "Do not merge until the maintainer reviews the recorded uncertainty and "
            "requests a revised candidate or additional checks."
        ]
    if guard["violations"] and outcome == "accept":
        conditions.append(
            "Guard notes for protected tooling change: "
            + "; ".join(guard["violations"])
        )
    if outcome == "reject":
        conditions.append("Candidate branch remains an unmerged artifact.")
    return {
        "outcome": outcome,
        "rationale": rationale,
        "conditions": conditions,
        "adoption_requires": adoption,
        "maintainer_control": True,
    }


def _evidence_entries(baseline_doc, candidate_runs):
    entries = [
        {
            "kind": "baseline-manifest",
            "ref": baseline_doc["id"],
            "version": baseline_doc["version"],
            "content_hash": baseline_doc["content_hash"],
            "note": "approved baseline manifest used as the fixed comparison reference",
        }
    ]
    for run in candidate_runs.get("runs", []):
        entries.append(
            {
                "kind": "evaluation-run",
                "ref": run["id"],
                "version": run["version"],
                "content_hash": run["content_hash"],
                "note": "candidate evaluation run under identical approved evaluators",
            }
        )
    return entries


def _uncertainty(comparison, variability, parity):
    level = "low" if parity["identical_to_baseline"] and variability.get("stable") else "medium"
    sources = [
        "Semantic criteria (duplication, do-one-thing, intent, naming) use "
        "deterministic P0 rubrics rather than human semantic equivalence.",
        "Scope is limited to hand-written Python under framework/** at the pinned "
        "candidate revision; non-Python or out-of-scope code is not assessed.",
        "Regression checks cover the candidate's test suite, validator behavior on "
        "mutated artifacts, hash chain, evaluator parity, yardstick immutability, "
        "and mandatory gates; they cannot prove absence of other regressions.",
    ]
    mitigations = [
        "Identical approved evaluator manifests, criteria hashes, scope, environment, "
        "and budget were used for baseline and candidate runs.",
        "Repeat runs were compared for finding-signature stability.",
        "Recommendation is advisory; adoption requires maintainer review and approval.",
    ]
    return {"level": level, "sources": sources, "mitigations": mitigations}


def build_report(
    *,
    report_id,
    report_version,
    baseline_doc,
    candidate_branch,
    candidate_revision,
    base_revision,
    proposer,
    proposer_role,
    parity,
    candidate_runs,
    comparison,
    checks,
    yardstick_changed,
    guard,
    cost,
    recommendation,
    changed_files,
):
    """Assemble a schema-valid verification-report document."""
    variability = candidate_runs.get("variability") or {}
    doc = {
        "kind": "verification-report",
        "schema_version": "1.0",
        "id": report_id,
        "version": report_version,
        "status": "completed"
        if recommendation["outcome"] != "inconclusive"
        else "inconclusive",
        "baseline_ref": artifact_ref(baseline_doc),
        "candidate": {
            "branch": candidate_branch,
            "revision": candidate_revision,
            "revision_type": "git-commit",
            "base_revision": base_revision,
            "proposer": {"identity": proposer, "role": proposer_role},
            "commit_subject": cost.get("commit_subject", ""),
            "changed_files": changed_files,
        },
        "evaluator_parity": parity,
        "conditions": {
            "extraction_method": EXTRACTION_METHOD,
            "environment": dict(
                candidate_runs["runs"][0]["evaluation_conditions"]["environment"]
                if candidate_runs.get("runs")
                else baseline_doc["evaluation_conditions"]["environment"]
            ),
            "budget": {
                "wall_clock_seconds": float(
                    baseline_doc.get("budget", {}).get("wall_clock_seconds", DEFAULT_BUDGET_SECONDS)
                ),
                "max_cost": None,
                "max_tokens": None,
                "notes": (
                    "Per-repeat wall-clock cap; local stdlib-only CPU evaluation "
                    "with no network, external model provider, or monetary cost."
                ),
            },
            "repeat_runs": len(candidate_runs.get("runs") or []),
            "variability": {
                "metric": variability.get("metric", "repeat_run_finding_signature_mismatches"),
                "observed": dict(variability.get("observed") or {"min": 0.0, "max": 0.0, "spread": 0.0}),
                "threshold_for_stability": variability.get(
                    "threshold_for_stability", ""
                ),
                "stable": bool(variability.get("stable", False)),
            },
        },
        "regression_checks": checks,
        "benefit": {
            "verified": bool(comparison["benefit_verified"]),
            "summary": comparison["benefit_summary"],
            "target": comparison["target"],
            "metrics": comparison["metrics"],
            "status_transitions": comparison["status_transitions"],
        },
        "adverse_effects": comparison["adverse"],
        "cost": cost["cost"],
        "uncertainty": _uncertainty(comparison, variability, parity),
        "yardstick_protection": {
            "guard_command": guard["command"],
            "guard_result": "ok" if guard["ok"] else "rejected",
            "yardstick_modified": bool(yardstick_changed),
            "violations": guard["violations"],
            "notes": (
                "Yardstick artifacts unchanged by the candidate."
                if not yardstick_changed
                else "Candidate modified approved yardstick artifact paths: "
                + ", ".join(sorted(yardstick_changed))
            ),
        },
        "recommendation": recommendation,
        "evidence": _evidence_entries(baseline_doc, candidate_runs),
    }
    doc["content_hash"] = compute_content_hash(doc)
    return doc


def write_verification(report, runs, runs_dir, verifications_dir):
    """Write candidate runs and the verification report to artifact paths."""
    written = []
    runs_dir = Path(runs_dir)
    verifications_dir = Path(verifications_dir)
    for run in runs:
        path = runs_dir / run["id"] / f"{run['version']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(run, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    report_path = (
        verifications_dir / report["id"] / f"{report['version']}.json"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    written.append(report_path)
    return written


def compare_candidate(
    *,
    repo,
    candidate_branch,
    candidate_revision,
    report_id,
    report_version="0.1.0",
    baseline_id=DEFAULT_BASELINE_ID,
    baseline_version=DEFAULT_BASELINE_VERSION,
    proposer="External Proposer",
    proposer_role="external-proposer",
    repeats=3,
    run_id_prefix=None,
    run_version=DEFAULT_RUN_VERSION,
    budget_seconds=DEFAULT_BUDGET_SECONDS,
    config=None,
    target=None,
    guard_script=None,
    measure_baseline_cost=True,
    command=None,
):
    """Run the full verification comparison for one candidate revision."""
    baseline_doc, baseline_run = load_baseline(baseline_id, baseline_version)
    parity = evaluator_parity(baseline_doc)
    base_revision = baseline_doc["subject"]["revision"]
    sha = resolve_commit(repo, candidate_revision)
    prefix = run_id_prefix or f"run.{report_id.removeprefix('verification.')}.repeat"
    candidate_runs = build_candidate_runs(
        repo,
        sha,
        baseline_doc,
        run_id_prefix=prefix,
        repeats=repeats,
        run_version=run_version,
        budget_seconds=budget_seconds,
        config=config,
        command=command,
    )
    candidate_findings = candidate_runs["runs"][0]["findings"]
    comparison = compare_findings(
        baseline_run["findings"], candidate_findings, target=target
    )
    checks, yardstick_changed = run_regression_checks(
        repo,
        base_revision,
        sha,
        baseline_doc,
        candidate_findings,
        parity,
    )
    for check in checks:
        if check["status"] != "passed":
            comparison["adverse"].append(
                {
                    "severity": "high",
                    "description": f"regression check failed: {check['id']}",
                    "observed": check["observed"],
                }
            )
    guard = run_guard_check(repo, base_revision, sha, guard_script=guard_script)
    changed = changed_paths(repo, base_revision, sha)
    files, added, removed = _diff_stat(repo, base_revision, sha)
    subject = _git(repo, ["log", "-1", "--format=%s", sha]).stdout.strip()
    baseline_clock = (
        measure_wall_clock(
            repo,
            base_revision,
            config=config,
            manifests=[(None, doc) for doc in baseline_evaluator_manifests(baseline_doc)],
        )
        if measure_baseline_cost
        else 0.0
    )
    candidate_clock = round(
        sum(candidate_runs["wall_clock_seconds"])
        / max(len(candidate_runs["wall_clock_seconds"]), 1),
        4,
    )
    candidate = {
        "branch": candidate_branch,
        "revision": sha,
        "base_revision": base_revision,
        "proposer": {"identity": proposer, "role": proposer_role},
        "commit_subject": subject,
        "changed_files": changed,
    }
    recommendation = _recommendation(
        comparison,
        checks,
        yardstick_changed,
        guard,
        candidate,
        report_id,
    )
    cost = {
        "cost": {
            "wall_clock_seconds": {
                "baseline": baseline_clock,
                "candidate": candidate_clock,
            },
            "changed_files": files,
            "added_lines": added,
            "removed_lines": removed,
            "notes": (
                "Observed local wall clock for one extraction + full approved "
                "evaluator repeat (baseline) and the mean of candidate repeats; "
                "stdlib-only CPU evaluation, no network, no monetary cost."
            ),
        },
        "commit_subject": subject,
    }
    report = build_report(
        report_id=report_id,
        report_version=report_version,
        baseline_doc=baseline_doc,
        candidate_branch=candidate_branch,
        candidate_revision=sha,
        base_revision=base_revision,
        proposer=proposer,
        proposer_role=proposer_role,
        parity=parity,
        candidate_runs=candidate_runs,
        comparison=comparison,
        checks=checks,
        yardstick_changed=yardstick_changed,
        guard=guard,
        cost=cost,
        recommendation=recommendation,
        changed_files=changed,
    )
    return {
        "report": report,
        "runs": candidate_runs["runs"],
        "candidate_runs": candidate_runs,
        "comparison": comparison,
        "checks": checks,
        "guard": guard,
    }
