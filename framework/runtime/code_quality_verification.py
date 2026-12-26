"""P1 code-quality baseline and verification helpers (Python 3 stdlib only).

Builds a code-quality-scoped reproducible baseline for an external-proposer
candidate comparison and exposes a thin CLI around the shared verification
runtime. Adoption remains under maintainer control; this module never merges
or approves candidate branches.
"""

import argparse
import json
import sys
from pathlib import Path

from .baseline import (
    DEFAULT_BUDGET_SECONDS,
    DEFAULT_REPOSITORY,
    DEFAULT_RUN_VERSION,
    DEFAULT_SCOPE_DESCRIPTION,
    MANDATORY_GATES,
    _base_environment,
    _build_run_doc,
    _variability,
    artifact_ref,
    resolve_commit,
    run_repeat,
    write_artifacts,
)
from .manifests import (
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    verify_manifest,
)
from .verification import FRAMEWORK_ROOT, compare_candidate, write_verification

CODE_QUALITY_CRITERION_PREFIX = "criterion.code-quality."
DEFAULT_CODE_QUALITY_BASELINE_ID = "baseline.p1.code-quality"
DEFAULT_CODE_QUALITY_BASELINE_VERSION = "0.1.0"
DEFAULT_CODE_QUALITY_RUN_PREFIX = "run.p1.code-quality-baseline.repeat"


def code_quality_manifests():
    """Return active approved evaluator manifests for code-quality criteria."""
    manifests = [
        doc
        for _path, doc in active_evaluator_manifests()
        if str(doc.get("criterion", {}).get("ref", "")).startswith(
            CODE_QUALITY_CRITERION_PREFIX
        )
    ]
    if not manifests:
        raise ManifestError(
            "no active approved code-quality evaluator manifests found"
        )
    for manifest in manifests:
        errors = verify_manifest(manifest)
        if errors:
            raise ManifestError("; ".join(errors))
    return sorted(manifests, key=lambda doc: doc["id"])


def build_code_quality_baseline(
    *,
    repo,
    revision,
    repeats=3,
    run_id_prefix=DEFAULT_CODE_QUALITY_RUN_PREFIX,
    run_version=DEFAULT_RUN_VERSION,
    baseline_id=DEFAULT_CODE_QUALITY_BASELINE_ID,
    baseline_version=DEFAULT_CODE_QUALITY_BASELINE_VERSION,
    baseline_status="proposed",
    repository=DEFAULT_REPOSITORY,
    config=None,
    budget_seconds=DEFAULT_BUDGET_SECONDS,
    command=None,
    scope_description=DEFAULT_SCOPE_DESCRIPTION,
):
    """Run the code-quality evaluator set and return baseline + run artifacts."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    manifests = code_quality_manifests()
    manifest_by_id = {doc["id"]: doc for doc in manifests}
    evaluator_set = [artifact_ref(doc) for doc in manifests]
    selected = [(None, doc) for doc in manifests]

    sha = resolve_commit(repo, revision)
    if command is None:
        command = (
            "python3 -m framework.runtime.code_quality_verification "
            f"build-baseline --repo {repo} --revision {sha} "
            f"--repeats {repeats} --write"
        )

    run_results = []
    for _index in range(repeats):
        _sha, results = run_repeat(
            repo, sha, config=config, manifests=selected
        )
        run_results.append(results)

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
    run_ids = [
        f"{run_id_prefix}-{index}" for index in range(1, repeats + 1)
    ]
    variability = _variability(run_results)
    baseline_doc = {
        "kind": "baseline-manifest",
        "schema_version": "1.0",
        "id": baseline_id,
        "version": baseline_version,
        "status": baseline_status,
        "subject": {
            "repository": repository,
            "revision": sha,
            "revision_type": "git-commit",
        },
        "evaluator_set": evaluator_set,
        "evaluation_conditions": {
            "description": (
                f"P1 code-quality baseline of {repository} at pinned commit "
                f"{sha}. Scope: {scope_description} Coverage gaps: P1/P0 "
                "code-quality evaluators support Python only; semantic criteria "
                "use deterministic rubrics and do not prove human semantic "
                "equivalence; criterion.code-quality.comments.context-sensitive "
                "and criterion.code-quality.boy-scout.improvement are "
                "context-required and never auto-passed or auto-failed."
            ),
            "environment": dict(environment),
            "workload_or_cases": (
                f"All {len(scope_paths)} in-scope Python source files at pinned "
                f"revision {sha}; repeat runs: {repeats}."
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
                "#11 (P1 code-quality requirement)",
                "#37 (verified P1 code-quality improvement demonstration)",
                f"pinned revision {sha} of {repository}",
            ]
            + [f"{run_id}@{run_version}" for run_id in run_ids],
            "supersedes": None,
            "revision_reason": (
                "Code-quality-scoped baseline for independent verification of "
                f"an external-proposer candidate against {repository} at "
                f"pinned revision {sha}."
            ),
            "change_summary": (
                "P1 code-quality baseline manifest; repeat runs, variability, "
                "mandatory gates, and the active approved code-quality "
                "evaluator set recorded."
            ),
        },
    }
    baseline_doc["content_hash"] = compute_content_hash(baseline_doc)
    baseline_ref = artifact_ref(baseline_doc)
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


def _cmd_build_baseline(args):
    try:
        result = build_code_quality_baseline(
            repo=args.repo,
            revision=args.revision,
            repeats=args.repeats,
            run_id_prefix=args.run_id_prefix,
            run_version=args.run_version,
            baseline_id=args.baseline_id,
            baseline_version=args.baseline_version,
            baseline_status=args.baseline_status,
            repository=args.repository,
            budget_seconds=args.budget_seconds,
            command=args.command,
        )
    except (ManifestError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.write:
        write_artifacts(result, args.runs_dir, args.baselines_dir)
    baseline = result["baseline"]
    if args.format == "text":
        print(
            f"baseline={baseline['id']}@{baseline['version']} "
            f"hash={baseline['content_hash']} runs={len(result['runs'])} "
            f"scope_files={len(result['scope_paths'])} "
            f"stable={baseline['variability']['stable']}"
        )
        return 0
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _target_from_args(args):
    if not args.target_criterion:
        return None
    return {
        "criterion_ref": args.target_criterion,
        "location": args.target_location,
        "rel_path": args.target_rel_path,
        "function": args.target_function,
    }


def _cmd_compare(args):
    target = _target_from_args(args)
    command = (
        "python3 -m framework.runtime.code_quality_verification compare "
        f"--repo {args.repo} --candidate-branch {args.candidate_branch} "
        f"--candidate-revision {args.candidate_revision} "
        f"--report-id {args.report_id} --baseline-id {args.baseline_id} "
        f"--repeats {args.repeats}"
    )
    if args.target_criterion:
        command += (
            f" --target-criterion {args.target_criterion} "
            f"--target-location {args.target_location} "
            f"--target-rel-path {args.target_rel_path} "
            f"--target-function {args.target_function}"
        )
    try:
        result = compare_candidate(
            repo=args.repo,
            candidate_branch=args.candidate_branch,
            candidate_revision=args.candidate_revision,
            report_id=args.report_id,
            report_version=args.report_version,
            baseline_id=args.baseline_id,
            baseline_version=args.baseline_version,
            proposer=args.proposer,
            proposer_role=args.proposer_role,
            repeats=args.repeats,
            run_id_prefix=args.run_id_prefix,
            budget_seconds=args.budget_seconds,
            target=target,
            measure_baseline_cost=not args.skip_baseline_cost,
            command=command,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.write:
        write_verification(
            result["report"],
            result["runs"],
            args.runs_dir,
            args.verifications_dir,
        )
    report = result["report"]
    if args.format == "text":
        print(
            f"report={report['id']}@{report['version']} "
            f"hash={report['content_hash']}"
        )
        print(f"candidate={report['candidate']['revision']}")
        print(f"benefit_verified={report['benefit']['verified']}")
        print(f"recommendation={report['recommendation']['outcome']}")
        for check in report["regression_checks"]:
            print(f"  check={check['id']} status={check['status']}")
        for metric in report["benefit"]["metrics"]:
            print(
                f"  metric={metric['id']} {metric['baseline']}->"
                f"{metric['candidate']} ({metric['direction']})"
            )
        return 0
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="code_quality_verification",
        description=(
            "Build a P1 code-quality baseline and verify an external-proposer "
            "candidate revision against it."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_base = sub.add_parser(
        "build-baseline",
        help="run the active approved code-quality evaluators and write baseline artifacts",
    )
    p_base.add_argument("--repo", default=str(FRAMEWORK_ROOT.parent))
    p_base.add_argument("--revision", required=True)
    p_base.add_argument("--repeats", type=int, default=3)
    p_base.add_argument("--run-id-prefix", default=DEFAULT_CODE_QUALITY_RUN_PREFIX)
    p_base.add_argument("--run-version", default=DEFAULT_RUN_VERSION)
    p_base.add_argument("--baseline-id", default=DEFAULT_CODE_QUALITY_BASELINE_ID)
    p_base.add_argument(
        "--baseline-version", default=DEFAULT_CODE_QUALITY_BASELINE_VERSION
    )
    p_base.add_argument(
        "--baseline-status",
        choices=["draft", "proposed", "approved", "superseded", "retired"],
        default="proposed",
    )
    p_base.add_argument("--repository", default=DEFAULT_REPOSITORY)
    p_base.add_argument("--budget-seconds", type=float, default=DEFAULT_BUDGET_SECONDS)
    p_base.add_argument("--command", default=None)
    p_base.add_argument("--runs-dir", default=str(FRAMEWORK_ROOT / "runs"))
    p_base.add_argument(
        "--baselines-dir", default=str(FRAMEWORK_ROOT / "baselines")
    )
    p_base.add_argument("--write", action="store_true")
    p_base.add_argument("--format", choices=["json", "text"], default="json")
    p_base.set_defaults(func=_cmd_build_baseline)

    p_compare = sub.add_parser(
        "compare", help="compare a candidate revision against a baseline"
    )
    p_compare.add_argument("--repo", default=str(FRAMEWORK_ROOT.parent))
    p_compare.add_argument("--candidate-branch", required=True)
    p_compare.add_argument("--candidate-revision", required=True)
    p_compare.add_argument("--report-id", required=True)
    p_compare.add_argument("--report-version", default="0.1.0")
    p_compare.add_argument(
        "--baseline-id", default=DEFAULT_CODE_QUALITY_BASELINE_ID
    )
    p_compare.add_argument(
        "--baseline-version", default=DEFAULT_CODE_QUALITY_BASELINE_VERSION
    )
    p_compare.add_argument("--proposer", default="External Proposer")
    p_compare.add_argument("--proposer-role", default="external-proposer")
    p_compare.add_argument("--repeats", type=int, default=3)
    p_compare.add_argument("--run-id-prefix", default=None)
    p_compare.add_argument("--budget-seconds", type=float, default=DEFAULT_BUDGET_SECONDS)
    p_compare.add_argument("--target-criterion", default=None)
    p_compare.add_argument("--target-location", default="")
    p_compare.add_argument("--target-rel-path", default="")
    p_compare.add_argument("--target-function", default="")
    p_compare.add_argument("--skip-baseline-cost", action="store_true")
    p_compare.add_argument("--runs-dir", default=str(FRAMEWORK_ROOT / "runs"))
    p_compare.add_argument(
        "--verifications-dir", default=str(FRAMEWORK_ROOT / "verifications")
    )
    p_compare.add_argument("--write", action="store_true")
    p_compare.add_argument("--format", choices=["json", "text"], default="json")
    p_compare.set_defaults(func=_cmd_compare)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
