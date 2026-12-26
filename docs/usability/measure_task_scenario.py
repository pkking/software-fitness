#!/usr/bin/env python3
"""Repeatable empirical usability task scenario for the CLI/tooling workflow.

Representative user task (ticket #32):
  1. discover applicable criteria and approved evaluators
  2. evaluate a pinned revision
  3. retrieve traceable results/evidence
  4. handle a structured error (request an out-of-scope target)

The script measures task success, completion time, step count, command
characters (effort proxy), and errors over repeated runs for two workflows:
  - baseline: direct fitness.py evaluator CLI without a single JSON contract
  - candidate: the portable JSON-in/JSON-out CLI contract (portable.py)

IMPORTANT LIMITATION: this is an agent-scripted, non-human walkthrough. It is a
repeatable proxy for CLI mechanics and structured feedback, not observations of
intended human users. See docs/dimensions/usability.md for what a human study
would add.
"""

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REVISION = "f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4"
PYTHON = sys.executable
PORTABLE = str(REPO_ROOT / "framework" / "tools" / "portable.py")
FITNESS = str(REPO_ROOT / "framework" / "tools" / "fitness.py")
BASELINE_MANIFEST = (
    REPO_ROOT
    / "framework"
    / "baselines"
    / "baseline.p0.software-fitness"
    / "0.1.0.json"
)
ALLOWED_OUTCOMES = {"passed", "failed", "not-applicable", "not-evaluated", "unavailable"}


def _run(command, *, cwd=None):
    start = time.perf_counter()
    proc = subprocess.run(
        command,
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    elapsed = time.perf_counter() - start
    return proc, elapsed


def _extract_revision(repo, revision, dest):
    proc = subprocess.run(
        ["git", "-C", str(repo), "archive", revision],
        capture_output=True,
        check=True,
    )
    archive = dest.parent / "revision.tar"
    archive.write_bytes(proc.stdout)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:") as tar:
        tar.extractall(dest)
    return dest


def _baseline_evaluators():
    manifest = json.loads(BASELINE_MANIFEST.read_text(encoding="utf-8"))
    return manifest["evaluator_set"]


def run_baseline(repo, revision, target_dir, workdir):
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    tasks = []
    commands_chars = 0

    discover_cmd = [PYTHON, FITNESS, "list", "--format", "json"]
    commands_chars += sum(len(part) for part in discover_cmd)
    proc, elapsed = _run(discover_cmd)
    success = False
    detail = "non-zero exit or invalid JSON"
    try:
        listing = json.loads(proc.stdout)
        success = proc.returncode == 0 and isinstance(listing, list) and len(listing) > 0
        detail = f"evaluators_listed={len(listing)}"
    except json.JSONDecodeError:
        detail = "plain-text or empty output"
    tasks.append(
        {
            "task": "discover",
            "success": success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if success else 1,
            "detail": detail,
        }
    )

    eval_results = []
    eval_steps = 0
    eval_time = 0.0
    eval_success = True
    eval_detail = []
    for index, ref in enumerate(_baseline_evaluators(), start=1):
        cmd = [
            PYTHON,
            FITNESS,
            "run",
            "--evaluator",
            ref["ref"],
            "--version",
            ref["version"],
            "--target",
            str(target_dir),
            "--revision",
            revision,
            "--format",
            "json",
        ]
        commands_chars += sum(len(part) for part in cmd)
        proc, elapsed = _run(cmd)
        eval_time += elapsed
        eval_steps += 1
        result_path = workdir / f"baseline-result-{index}.json"
        result_path.write_text(proc.stdout, encoding="utf-8")
        try:
            result = json.loads(proc.stdout)
            ok = proc.returncode == 0 and result.get("outcome") in ALLOWED_OUTCOMES
        except json.JSONDecodeError:
            result = None
            ok = False
        if not ok:
            eval_success = False
            eval_detail.append(f"{ref['ref']}:error")
        else:
            eval_results.append(result_path)
            eval_detail.append(f"{ref['ref']}:{result['outcome']}")
    tasks.append(
        {
            "task": "evaluate",
            "success": eval_success,
            "time_s": round(eval_time, 6),
            "steps": eval_steps,
            "errors": 0 if eval_success else 1,
            "detail": "; ".join(eval_detail),
        }
    )

    retrieve_code = (
        "import json,sys;"
        "paths=sys.argv[1:];"
        "rows=[json.load(open(p)) for p in paths];"
        "print(json.dumps({'results':len(rows),'outcomes':[r['outcome'] for r in rows]}))"
    )
    retrieve_cmd = [PYTHON, "-c", retrieve_code] + [str(p) for p in eval_results]
    commands_chars += sum(len(part) for part in retrieve_cmd)
    proc, elapsed = _run(retrieve_cmd)
    try:
        payload = json.loads(proc.stdout)
        retrieve_success = (
            proc.returncode == 0
            and eval_success
            and payload.get("results") == len(eval_results)
        )
        detail = f"manually extracted results={payload.get('results')}"
    except json.JSONDecodeError:
        retrieve_success = False
        detail = "manual extraction failed"
    tasks.append(
        {
            "task": "retrieve",
            "success": retrieve_success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if retrieve_success else 1,
            "detail": detail,
        }
    )

    error_cmd = [
        PYTHON,
        FITNESS,
        "run",
        "--evaluator",
        "evaluator.does.not.exist",
        "--target",
        str(target_dir),
    ]
    commands_chars += sum(len(part) for part in error_cmd)
    proc, elapsed = _run(error_cmd)
    structured = False
    try:
        payload = json.loads(proc.stdout)
        structured = (
            proc.returncode != 0
            and isinstance(payload, dict)
            and payload.get("ok") is False
            and isinstance(payload.get("error"), dict)
            and bool(payload["error"].get("code"))
        )
    except json.JSONDecodeError:
        structured = False
    detail = (
        f"structured_json_error=true exit={proc.returncode}"
        if structured
        else f"plain stderr only; exit={proc.returncode}; stdout_json=false"
    )
    tasks.append(
        {
            "task": "structured_error",
            "success": structured,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if structured else 1,
            "detail": detail,
        }
    )
    return _summarize_run(tasks, commands_chars)


def run_candidate(repo, revision, workdir):
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    tasks = []
    commands_chars = 0
    discover_out = workdir / "discover.json"
    evaluate_out = workdir / "evaluate.json"
    retrieve_out = workdir / "retrieve.json"

    cmd = [PYTHON, PORTABLE, "discover", "--output", str(discover_out)]
    commands_chars += sum(len(part) for part in cmd)
    proc, elapsed = _run(cmd)
    try:
        payload = json.loads(proc.stdout)
        success = (
            proc.returncode == 0
            and payload.get("ok") is True
            and len(payload.get("criteria", [])) > 0
            and len(payload.get("evaluators", [])) > 0
        )
        detail = (
            f"criteria={len(payload.get('criteria', []))} "
            f"evaluators={len(payload.get('evaluators', []))}"
        )
    except json.JSONDecodeError:
        success = False
        detail = "invalid JSON"
    tasks.append(
        {
            "task": "discover",
            "success": success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if success else 1,
            "detail": detail,
        }
    )

    cmd = [
        PYTHON,
        PORTABLE,
        "evaluate",
        "--repo",
        str(repo),
        "--revision",
        revision,
        "--output",
        str(evaluate_out),
    ]
    commands_chars += sum(len(part) for part in cmd)
    proc, elapsed = _run(cmd)
    evaluate_payload = None
    try:
        evaluate_payload = json.loads(proc.stdout)
        success = (
            proc.returncode == 0
            and evaluate_payload.get("ok") is True
            and evaluate_payload.get("provenance", {})
            .get("revision", {})
            .get("revision")
            == revision
            and len(evaluate_payload.get("results", [])) > 0
        )
        detail = (
            f"results={len(evaluate_payload.get('results', []))} "
            f"revision_pinned={evaluate_payload.get('provenance', {}).get('revision', {}).get('revision') == revision}"
        )
    except json.JSONDecodeError:
        success = False
        detail = "invalid JSON"
    tasks.append(
        {
            "task": "evaluate",
            "success": success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if success else 1,
            "detail": detail,
        }
    )

    cmd = [
        PYTHON,
        PORTABLE,
        "retrieve",
        "--input",
        str(evaluate_out),
        "--output",
        str(retrieve_out),
    ]
    commands_chars += sum(len(part) for part in cmd)
    proc, elapsed = _run(cmd)
    try:
        payload = json.loads(proc.stdout)
        expected_sig = (
            (evaluate_payload or {}).get("findings_signature_hash")
            if isinstance(evaluate_payload, dict)
            else None
        )
        success = (
            proc.returncode == 0
            and payload.get("ok") is True
            and payload.get("provenance_complete") is True
            and payload.get("findings_signature_hash") == expected_sig
            and expected_sig is not None
        )
        detail = (
            f"provenance_complete={payload.get('provenance_complete')} "
            f"signature_matches={payload.get('findings_signature_hash') == expected_sig}"
        )
    except json.JSONDecodeError:
        success = False
        detail = "invalid JSON"
    tasks.append(
        {
            "task": "retrieve",
            "success": success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if success else 1,
            "detail": detail,
        }
    )

    cmd = [
        PYTHON,
        PORTABLE,
        "evaluate",
        "--repo",
        str(repo),
        "--revision",
        revision,
        "--scope",
        "framework/tests",
    ]
    commands_chars += sum(len(part) for part in cmd)
    proc, elapsed = _run(cmd)
    try:
        payload = json.loads(proc.stdout)
        code = (payload.get("error") or {}).get("code")
        success = (
            proc.returncode == 3
            and payload.get("ok") is False
            and code == "SCOPE_ERROR"
        )
        detail = f"exit={proc.returncode} code={code} structured_json=true"
    except json.JSONDecodeError:
        success = False
        detail = f"exit={proc.returncode} stdout_json=false"
    tasks.append(
        {
            "task": "structured_error",
            "success": success,
            "time_s": round(elapsed, 6),
            "steps": 1,
            "errors": 0 if success else 1,
            "detail": detail,
        }
    )
    return _summarize_run(tasks, commands_chars)


def _summarize_run(tasks, commands_chars):
    return {
        "tasks": tasks,
        "task_success": all(task["success"] for task in tasks),
        "tasks_succeeded": sum(1 for task in tasks if task["success"]),
        "tasks_total": len(tasks),
        "total_time_s": round(sum(task["time_s"] for task in tasks), 6),
        "total_steps": sum(task["steps"] for task in tasks),
        "total_errors": sum(task["errors"] for task in tasks),
        "command_chars": commands_chars,
    }


def _stats(values):
    values = list(values)
    return {
        "runs": len(values),
        "min": round(min(values), 6),
        "median": round(statistics.median(values), 6),
        "max": round(max(values), 6),
        "mean": round(statistics.fmean(values), 6),
        "spread": round(max(values) - min(values), 6),
        "stdev": round(statistics.stdev(values), 6) if len(values) > 1 else 0.0,
    }


def _aggregate(runs):
    return {
        "runs": len(runs),
        "task_success_rate": round(
            sum(1 for run in runs if run["task_success"]) / len(runs), 6
        ),
        "tasks_succeeded_per_run": [run["tasks_succeeded"] for run in runs],
        "tasks_total_per_run": runs[0]["tasks_total"],
        "total_time_s": _stats(run["total_time_s"] for run in runs),
        "total_steps_per_run": runs[0]["total_steps"],
        "total_errors_per_run": [run["total_errors"] for run in runs],
        "command_chars_per_run": runs[0]["command_chars"],
        "task_time_s": {
            task["task"]: _stats(run["tasks"][index]["time_s"] for run in runs)
            for index, task in enumerate(runs[0]["tasks"])
        },
        "task_success_by_task": {
            task["task"]: [
                run["tasks"][index]["success"] for run in runs
            ]
            for index, task in enumerate(runs[0]["tasks"])
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the repeatable empirical usability task scenario."
    )
    parser.add_argument(
        "--repo", default=str(REPO_ROOT), help="Repository to evaluate."
    )
    parser.add_argument(
        "--revision", default=DEFAULT_REVISION, help="Pinned revision to evaluate."
    )
    parser.add_argument(
        "--repeats", type=int, default=5, help="Measured repeat runs per workflow."
    )
    parser.add_argument(
        "--warmups", type=int, default=1, help="Warm-up runs excluded from results."
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "usability" / "task-scenario.json"),
        help="Path to write the measurement record JSON.",
    )
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    baseline_runs = []
    candidate_runs = []
    with tempfile.TemporaryDirectory(prefix="sf-usability-scenario-") as tmp:
        root = Path(tmp)
        target_dir = _extract_revision(repo, args.revision, root / "target")
        for index in range(args.warmups + args.repeats):
            measured = index >= args.warmups
            run_dir = root / f"run-{index}"
            run_dir.mkdir(parents=True, exist_ok=True)
            baseline = run_baseline(repo, args.revision, target_dir, run_dir / "baseline")
            candidate = run_candidate(repo, args.revision, run_dir / "candidate")
            if measured:
                baseline_runs.append(baseline)
                candidate_runs.append(candidate)

    record = {
        "contract": "software-fitness-usability-scenario/1.0",
        "ticket": "#32",
        "requirement": "#14 (Epic #1 P1 usability)",
        "pinned_revision": args.revision,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "warmups": args.warmups,
            "repeats": args.repeats,
        },
        "scenario": {
            "description": "Discover criteria/evaluators, evaluate a pinned revision, retrieve traceable results, and handle a structured out-of-scope error.",
            "tasks": [
                "discover",
                "evaluate",
                "retrieve",
                "structured_error",
            ],
            "metrics": [
                "task_success",
                "completion_time_s",
                "steps",
                "errors",
                "effort_proxy_command_chars",
            ],
        },
        "workflows": {
            "baseline_direct_fitness_cli": {
                "description": "Direct fitness.py list/run CLI without the portable JSON contract; retrieval requires manual extraction code.",
                "runs": baseline_runs,
                "aggregate": _aggregate(baseline_runs),
            },
            "candidate_portable_json_contract": {
                "description": "Portable JSON-in/JSON-out CLI contract (discover/evaluate/retrieve) with structured error payloads.",
                "runs": candidate_runs,
                "aggregate": _aggregate(candidate_runs),
            },
        },
        "comparison": {
            "baseline_task_success_rate": round(
                sum(1 for run in baseline_runs if run["task_success"]) / len(baseline_runs), 6
            ),
            "candidate_task_success_rate": round(
                sum(1 for run in candidate_runs if run["task_success"]) / len(candidate_runs), 6
            ),
            "baseline_steps": baseline_runs[0]["total_steps"],
            "candidate_steps": candidate_runs[0]["total_steps"],
            "baseline_errors": baseline_runs[0]["total_errors"],
            "candidate_errors": candidate_runs[0]["total_errors"],
            "baseline_command_chars": baseline_runs[0]["command_chars"],
            "candidate_command_chars": candidate_runs[0]["command_chars"],
            "baseline_total_time_median_s": _stats(
                run["total_time_s"] for run in baseline_runs
            )["median"],
            "candidate_total_time_median_s": _stats(
                run["total_time_s"] for run in candidate_runs
            )["median"],
        },
        "limitations": [
            "No human participants were involved: this is an agent-scripted walkthrough executed by the AFK agent, not observation of intended users.",
            "A human study would add evidence about comprehension, learnability, error recovery, accessibility, satisfaction, and whether the chosen tasks represent real user goals.",
            "Completion time is wall-clock time on one machine including Python process startup and is environment-dependent; it is not a universal performance claim.",
            "Effort is approximated by step count and command characters, not by measured mental effort.",
            "The baseline workflow is the direct fitness.py CLI without the portable JSON contract; the candidate workflow is the already-approved P0 portable contract, so this measures the existing usability difference rather than a newly merged code change.",
        ],
    }
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (REPO_ROOT / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(record["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
