"""Pinned-revision baseline assessment runner (Python 3 stdlib only).

Extracts a git revision with ``git archive`` into a temporary directory (never
reading the working tree), executes the active approved evaluators repeatedly,
and assembles schema-valid ``evaluation-run`` and ``baseline-manifest``
artifacts with deterministic content hashes.
"""

import io
import json
import platform
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from .manifests import (
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    verify_manifest,
)
from .runner import _run_manifest, run_all

DEFAULT_REPOSITORY = "pkking/software-fitness"
DEFAULT_BASELINE_ID = "baseline.p0.software-fitness"
DEFAULT_BASELINE_VERSION = "0.1.0"
DEFAULT_RUN_ID_PREFIX = "run.p0.software-fitness.repeat"
DEFAULT_RUN_VERSION = "0.1.0"
DEFAULT_BUDGET_SECONDS = 300.0

DEFAULT_SCOPE_DESCRIPTION = (
    "Hand-written Python source files under framework/** at the pinned revision "
    "(runtime and tools); excluded: framework/tests/**, "
    "framework/evaluators/fixtures/**, generated or vendored code, test files "
    "and snapshots, configuration and documentation files."
)

MANDATORY_GATES = [
    {
        "id": "gate.context-sensitive-no-verdict",
        "description": (
            "criterion.code-quality.comments.context-sensitive remains "
            "context-required; its evaluator must never emit passed or failed "
            "without human context."
        ),
        "change_control": "approval-required",
    },
    {
        "id": "gate.no-aggregate-score",
        "description": (
            "Findings retain explicit passed/failed/not-applicable/not-evaluated/"
            "unavailable statuses and coverage gaps; no arbitrary aggregate "
            "fitness score is synthesized."
        ),
        "change_control": "approval-required",
    },
    {
        "id": "gate.heldout-protection",
        "description": (
            "Held-out validation cases remain on branch heldout/p0-v1 with the "
            "manifest hash pinned in the validation config; missing or "
            "mismatched held-out data is unavailable, never a pass."
        ),
        "change_control": "approval-required",
    },
    {
        "id": "gate.threshold-change-control",
        "description": (
            "Approved criteria thresholds and evaluator versions remain "
            "change_control=approval-required and are not altered by the "
            "baseline assessment."
        ),
        "change_control": "approval-required",
    },
]


def _git(repo, args, timeout=120):
    return subprocess.run(
        ["git", "-C", str(repo)] + args,
        capture_output=True,
        timeout=timeout,
    )


def resolve_commit(repo, revision):
    """Resolve a revision to a full 40-hex git commit sha."""
    proc = _git(repo, ["rev-parse", "--verify", f"{revision}^{{commit}}"])
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise ValueError(
            f"cannot resolve git revision {revision!r} in {repo}: {detail}"
        )
    sha = proc.stdout.decode("utf-8").strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise ValueError(f"resolved revision is not a git commit sha: {sha!r}")
    return sha


def extract_pinned_revision(repo, revision, destination):
    """Extract the exact git revision into destination without working-tree state."""
    sha = resolve_commit(repo, revision)
    proc = _git(repo, ["archive", "--format=tar", sha], timeout=120)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise ValueError(f"git archive failed for {sha}: {detail}")
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
        try:
            archive.extractall(destination, filter="data")
        except TypeError:  # Python < 3.12 compatibility
            archive.extractall(destination)
    return sha


def artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def _finding_id(criterion_ref):
    suffix = (
        criterion_ref[len("criterion.") :]
        if criterion_ref.startswith("criterion.")
        else criterion_ref
    )
    return "finding." + suffix


def _impact(result):
    outcome = result["outcome"]
    ref = result["criterion"]["ref"]
    if outcome == "failed":
        return {
            "dimension": "code-quality",
            "severity": "medium",
            "rationale": (
                f"Approved criterion {ref} reported a violation at the pinned "
                "revision; the repository cannot claim compliance for this "
                "criterion until the cited evidence is addressed or an approved "
                "exception is recorded."
            ),
        }
    if outcome == "passed":
        return {
            "dimension": "code-quality",
            "severity": "low",
            "rationale": (
                f"Approved criterion {ref} reported compliance within the "
                "approved rubric and scope at the pinned revision."
            ),
        }
    if outcome == "not-evaluated":
        return {
            "dimension": "code-quality",
            "severity": "low",
            "rationale": (
                f"Approved criterion {ref} produced no verdict from code alone; "
                "this is a coverage gap and must not be counted as a pass."
            ),
        }
    if outcome == "not-applicable":
        return {
            "dimension": "code-quality",
            "severity": "low",
            "rationale": (
                f"Approved criterion {ref} does not apply to the pinned scope."
            ),
        }
    return {
        "dimension": "code-quality",
        "severity": "low",
        "rationale": (
            f"Approved criterion {ref} could not be evaluated on the pinned "
            "scope; unavailable evidence is never treated as a pass."
        ),
    }


def _uncertainty(result, manifest):
    outcome = result["outcome"]
    kind = manifest.get("evaluator_kind")
    if outcome in ("unavailable", "not-evaluated"):
        level = "high"
    elif kind == "deterministic":
        level = "low"
    else:
        level = "medium"
    sources = [str(item) for item in (result.get("limitations") or [])]
    if not sources:
        sources = ["Evaluator did not report explicit limitations."]
    if outcome == "failed":
        mitigations = [
            "Inspect each cited file:line evidence item and either refactor or "
            "record an approved exception in the evaluator config; re-run the "
            "baseline command to verify."
        ]
    elif outcome == "passed":
        mitigations = [
            "Re-run the baseline command after code changes and review the "
            "evidence for semantic criteria."
        ]
    elif outcome == "not-evaluated":
        mitigations = [
            "Supply the required author/reviewer context or perform manual "
            "review; do not count this criterion as passed."
        ]
    else:
        mitigations = [
            "Provide a supported in-scope source tree or required artifact; "
            "unavailable is never treated as a pass."
        ]
    return {"level": level, "sources": sources, "mitigations": mitigations}


def _finding_from_result(result, manifest):
    evidence = []
    for item in result.get("evidence") or []:
        entry = {"kind": item["kind"], "observed": item["observed"]}
        if item.get("location"):
            entry["location"] = item["location"]
        if item.get("reproduce"):
            entry["reproduce"] = item["reproduce"]
        evidence.append(entry)
    if not evidence:
        evidence = [
            {
                "kind": "judgment",
                "location": "target",
                "observed": "Evaluator returned no evidence items.",
            }
        ]
    scope = result.get("scope") or {}
    scope_doc = {"description": scope.get("description", "")}
    if "paths" in scope:
        scope_doc["paths"] = list(scope.get("paths") or [])
    if "excluded" in scope:
        scope_doc["excluded"] = list(scope.get("excluded") or [])
    return {
        "id": _finding_id(result["criterion"]["ref"]),
        "criterion": dict(result["criterion"]),
        "evaluator": dict(result["evaluator"]),
        "status": result["outcome"],
        "scope": scope_doc,
        "evidence": evidence,
        "impact": _impact(result),
        "uncertainty": _uncertainty(result, manifest),
    }


def _evaluator_versions(manifests):
    return "; ".join(
        f"{manifest['id']}@{manifest['version']}" for manifest in manifests
    )


def _base_environment(
    *,
    repository,
    revision,
    scope_description,
    manifests,
    command,
    repeats,
):
    return {
        "target_repository": repository,
        "pinned_revision": revision,
        "revision_type": "git-commit",
        "evaluation_scope": scope_description,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "evaluator_selection": (
            "active approved evaluator manifests (highest approved version per id)"
        ),
        "evaluator_versions": _evaluator_versions(manifests),
        "repeat_count": str(repeats),
        "network": "disabled",
        "command": command,
    }


def _signature(results):
    signature = []
    for result in sorted(results, key=lambda item: item["criterion"]["ref"]):
        signature.append(
            (
                result["criterion"]["ref"],
                result["outcome"],
                len(result.get("evidence") or []),
                tuple(
                    item.get("location", "")
                    for item in (result.get("evidence") or [])
                ),
            )
        )
    return tuple(signature)


def _variability(run_results):
    signatures = [_signature(results) for results in run_results]
    base = signatures[0]
    mismatches = []
    for signature in signatures:
        if len(signature) != len(base):
            mismatches.append(abs(len(signature) - len(base)))
            continue
        mismatches.append(
            sum(1 for left, right in zip(base, signature) if left != right)
        )
    low = float(min(mismatches))
    high = float(max(mismatches))
    return {
        "metric": "repeat_run_finding_signature_mismatches",
        "observed": {"min": low, "max": high, "spread": high - low},
        "threshold_for_stability": (
            "spread == 0 and max == 0: every repeat run must produce identical "
            "per-criterion outcomes, evidence counts, and evidence locations"
        ),
        "stable": high == 0.0 and low == 0.0,
    }


def _build_run_doc(
    *,
    run_id,
    run_version,
    repository,
    revision,
    results,
    manifests,
    manifest_by_id,
    environment,
    budget_seconds,
    baseline_ref,
):
    findings = [
        _finding_from_result(result, manifest_by_id[result["evaluator"]["ref"]])
        for result in sorted(results, key=lambda item: item["criterion"]["ref"])
    ]
    doc = {
        "kind": "evaluation-run",
        "schema_version": "1.0",
        "id": run_id,
        "version": run_version,
        "status": "completed",
        "subject": {
            "repository": repository,
            "revision": revision,
            "revision_type": "git-commit",
            "dirty": False,
        },
        "evaluation_conditions": {
            "environment": dict(environment),
            "budget": {
                "wall_clock_seconds": float(budget_seconds),
                "max_cost": None,
                "max_tokens": None,
                "notes": (
                    "Per-repeat wall-clock cap; local stdlib-only CPU evaluation "
                    "with no network, external model provider, or monetary cost."
                ),
            },
            "baseline_ref": dict(baseline_ref),
        },
        "findings": findings,
    }
    doc["content_hash"] = compute_content_hash(doc)
    return doc


def _build_baseline_doc(
    *,
    baseline_id,
    baseline_version,
    status,
    repository,
    revision,
    evaluator_set,
    manifests,
    environment,
    scope_description,
    scope_paths,
    budget_seconds,
    run_ids,
    repeats,
    variability,
    command,
):
    doc = {
        "kind": "baseline-manifest",
        "schema_version": "1.0",
        "id": baseline_id,
        "version": baseline_version,
        "status": status,
        "subject": {
            "repository": repository,
            "revision": revision,
            "revision_type": "git-commit",
        },
        "evaluator_set": evaluator_set,
        "evaluation_conditions": {
            "description": (
                f"P0 code-quality baseline of {repository} at pinned commit "
                f"{revision}. Scope: {scope_description} Coverage gaps: "
                "criterion.code-quality.comments.context-sensitive is "
                "context-required and returns not-evaluated (never passed or "
                "failed); P0 reference evaluators support Python only, so any "
                "non-Python source in scope would be unavailable; semantic "
                "criteria use deterministic rubrics and do not prove human "
                "semantic equivalence."
            ),
            "environment": dict(environment),
            "workload_or_cases": (
                f"All {len(scope_paths)} in-scope Python source files at pinned "
                f"revision {revision}; repeat runs: {repeats}."
            ),
            "network": "disabled",
        },
        "budget": {
            "wall_clock_seconds": float(budget_seconds),
            "max_cost": None,
            "max_tokens": None,
            "notes": (
                "Cap for each repeat run; local stdlib-only CPU evaluation with "
                "no network, external model provider, or monetary cost."
            ),
        },
        "repeat_runs": {
            "count": int(repeats),
            "run_ids": list(run_ids),
            "aggregation": "all-runs",
        },
        "variability": variability,
        "mandatory_gates": [dict(gate) for gate in MANDATORY_GATES],
        "lineage": {
            "derived_from": [
                "#5 (P0 assess a real software project and establish its baseline)",
                "#23 (establish the reproducible baseline assessment)",
                f"pinned revision {revision} of {repository}",
            ]
            + [f"{run_id}@{DEFAULT_RUN_VERSION}" for run_id in run_ids],
            "supersedes": None,
            "revision_reason": (
                "Initial reproducible P0 code-quality baseline assessment of "
                f"{repository} at pinned revision {revision}."
            ),
            "change_summary": (
                "First baseline manifest; repeat runs, variability, mandatory "
                "gates, and pinned evaluator set recorded."
            ),
        },
    }
    doc["content_hash"] = compute_content_hash(doc)
    return doc


def _normalize_result_target(results, target_path):
    """Replace the temporary extraction path so repeat artifacts are reproducible."""
    marker = str(target_path)
    for result in results:
        for item in result.get("evidence") or []:
            reproduce = item.get("reproduce")
            if isinstance(reproduce, str) and marker in reproduce:
                item["reproduce"] = reproduce.replace(
                    marker, "<pinned-revision-tree>"
                )
    return results


def run_repeat(repo, revision, config=None, manifests=None):
    """Extract the pinned revision and run all active approved evaluators."""
    with tempfile.TemporaryDirectory(prefix="software-fitness-pinned-") as tmp:
        sha = extract_pinned_revision(repo, revision, tmp)
        results = run_all(tmp, revision=sha, config=config, manifests=manifests)
        _normalize_result_target(results, tmp)
    return sha, results


def build_baseline(
    *,
    repo,
    revision,
    repeats=3,
    run_id_prefix=DEFAULT_RUN_ID_PREFIX,
    run_version=DEFAULT_RUN_VERSION,
    baseline_id=DEFAULT_BASELINE_ID,
    baseline_version=DEFAULT_BASELINE_VERSION,
    baseline_status="proposed",
    repository=DEFAULT_REPOSITORY,
    config=None,
    budget_seconds=DEFAULT_BUDGET_SECONDS,
    command=None,
    scope_description=DEFAULT_SCOPE_DESCRIPTION,
):
    """Run the pinned-revision assessment and return run + baseline artifacts."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    manifests = [doc for _path, doc in active_evaluator_manifests()]
    if not manifests:
        raise ManifestError("no active approved evaluator manifests found")
    for manifest in manifests:
        errors = verify_manifest(manifest)
        if errors:
            raise ManifestError("; ".join(errors))
    manifests.sort(key=lambda doc: doc["id"])
    manifest_by_id = {doc["id"]: doc for doc in manifests}
    evaluator_set = [artifact_ref(doc) for doc in manifests]

    sha = resolve_commit(repo, revision)
    if command is None:
        command = (
            "python3 framework/tools/fitness.py baseline "
            f"--repo {repo} --revision {sha} --repeats {repeats} --write"
        )

    run_results = []
    for _index in range(repeats):
        _sha, results = run_repeat(repo, sha, config=config)
        run_results.append(results)

    scope_paths = []
    if run_results and run_results[0]:
        scope_paths = sorted(
            {
                path
                for result in run_results[0]
                for path in (result.get("scope", {}).get("paths") or [])
            }
        )
    environment = _base_environment(
        repository=repository,
        revision=sha,
        scope_description=scope_description,
        manifests=manifests,
        command=command,
        repeats=repeats,
    )
    run_ids = [f"{run_id_prefix}-{index}" for index in range(1, repeats + 1)]
    variability = _variability(run_results)

    baseline_doc = _build_baseline_doc(
        baseline_id=baseline_id,
        baseline_version=baseline_version,
        status=baseline_status,
        repository=repository,
        revision=sha,
        evaluator_set=evaluator_set,
        manifests=manifests,
        environment=environment,
        scope_description=scope_description,
        scope_paths=scope_paths,
        budget_seconds=budget_seconds,
        run_ids=run_ids,
        repeats=repeats,
        variability=variability,
        command=command,
    )
    baseline_ref = {
        "ref": baseline_doc["id"],
        "version": baseline_doc["version"],
        "content_hash": baseline_doc["content_hash"],
    }
    runs = []
    for index, results in enumerate(run_results, start=1):
        run_environment = dict(environment)
        run_environment["repeat_index"] = f"{index}/{repeats}"
        runs.append(
            _build_run_doc(
                run_id=run_ids[index - 1],
                run_version=run_version,
                repository=repository,
                revision=sha,
                results=results,
                manifests=manifests,
                manifest_by_id=manifest_by_id,
                environment=run_environment,
                budget_seconds=budget_seconds,
                baseline_ref=baseline_ref,
            )
        )
    return {
        "pinned_revision": sha,
        "runs": runs,
        "baseline": baseline_doc,
        "scope_paths": scope_paths,
    }


def write_artifacts(result, runs_dir, baselines_dir):
    """Write run and baseline artifacts into <id>/<version>.json layout."""
    written = []
    runs_dir = Path(runs_dir)
    baselines_dir = Path(baselines_dir)
    for doc in result["runs"]:
        path = runs_dir / doc["id"] / f"{doc['version']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(path)
    baseline = result["baseline"]
    path = baselines_dir / baseline["id"] / f"{baseline['version']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(baseline, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    written.append(path)
    return written


def summarize(result):
    baseline = result["baseline"]
    findings = result["runs"][0]["findings"] if result["runs"] else []
    return {
        "pinned_revision": result["pinned_revision"],
        "scope_file_count": len(result.get("scope_paths") or []),
        "baseline": {
            "id": baseline["id"],
            "version": baseline["version"],
            "status": baseline["status"],
            "content_hash": baseline["content_hash"],
        },
        "runs": [
            {
                "id": run["id"],
                "version": run["version"],
                "content_hash": run["content_hash"],
                "finding_count": len(run["findings"]),
            }
            for run in result["runs"]
        ],
        "variability": baseline["variability"],
        "findings": [
            {
                "criterion": finding["criterion"]["ref"],
                "evaluator": (
                    f"{finding['evaluator']['ref']}@{finding['evaluator']['version']}"
                ),
                "status": finding["status"],
                "evidence_count": len(finding["evidence"]),
            }
            for finding in findings
        ],
    }
