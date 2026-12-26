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


def _extract_archive(archive_path, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:") as tar:
        tar.extractall(dest)


def _extract_revision(repo, revision, dest):
    proc = subprocess.run(
        ["git", "-C", str(repo), "archive", revision],
        capture_output=True,
        check=True,
    )
    archive = dest.parent / "revision.tar"
    archive.write_bytes(proc.stdout)
    _extract_archive(archive, dest)
    return dest


def _ensure_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _parse_json(stdout):
    """Return (payload, error_message) for one CLI JSON stdout payload."""
    try:
        return json.loads(stdout), None
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON output: {exc}"


def _run_json(command):
    proc, elapsed = _run(command)
    payload, error = _parse_json(proc.stdout)
    return proc, elapsed, payload, error


def _task_record(task, success, elapsed, *, steps=1, detail=""):
    return {
        "task": task,
        "success": success,
        "time_s": round(elapsed, 6),
        "steps": steps,
        "errors": 0 if success else 1,
        "detail": detail,
    }


def _baseline_evaluators():
    manifest = json.loads(BASELINE_MANIFEST.read_text(encoding="utf-8"))
    return manifest["evaluator_set"]


def _baseline_discover_task():
    command = [PYTHON, FITNESS, "list", "--format", "json"]
    proc, elapsed, payload, error = _run_json(command)
    if error:
        success = False
        detail = "plain-text or empty output"
    else:
        success = (
            proc.returncode == 0
            and isinstance(payload, list)
            and len(payload) > 0
        )
        detail = f"evaluators_listed={len(payload)}"
    return _task_record("discover", success, elapsed, detail=detail), command


def _baseline_evaluate_one(index, ref, target_dir, revision, workdir):
    command = [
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
    proc, elapsed = _run(command)
    result_path = workdir / f"baseline-result-{index}.json"
    result_path.write_text(proc.stdout, encoding="utf-8")
    result, error = _parse_json(proc.stdout)
    ok = (
        error is None
        and proc.returncode == 0
        and isinstance(result, dict)
        and result.get("outcome") in ALLOWED_OUTCOMES
    )
    if not ok:
        return None, elapsed, command, f"{ref['ref']}:error"
    return result_path, elapsed, command, f"{ref['ref']}:{result['outcome']}"


def _baseline_evaluate_task(target_dir, revision, workdir):
    eval_results = []
    eval_time = 0.0
    eval_success = True
    eval_detail = []
    commands = []
    evaluators = _baseline_evaluators()
    for index, ref in enumerate(evaluators, start=1):
        result_path, elapsed, command, detail = _baseline_evaluate_one(
            index, ref, target_dir, revision, workdir
        )
        commands.append(command)
        eval_time += elapsed
        eval_detail.append(detail)
        if result_path is None:
            eval_success = False
        else:
            eval_results.append(result_path)
    task = _task_record(
        "evaluate",
        eval_success,
        eval_time,
        steps=len(evaluators),
        detail="; ".join(eval_detail),
    )
    return task, eval_results, eval_success, commands


def _baseline_retrieve_task(eval_results, eval_success):
    retrieve_code = (
        "import json,sys;"
        "paths=sys.argv[1:];"
        "rows=[json.load(open(p)) for p in paths];"
        "print(json.dumps({'results':len(rows),'outcomes':[r['outcome'] for r in rows]}))"
    )
    command = [PYTHON, "-c", retrieve_code] + [str(p) for p in eval_results]
    proc, elapsed, payload, error = _run_json(command)
    if error or not isinstance(payload, dict):
        success = False
        detail = "manual extraction failed"
    else:
        success = (
            proc.returncode == 0
            and eval_success
            and payload.get("results") == len(eval_results)
        )
        detail = f"manually extracted results={payload.get('results')}"
    return _task_record("retrieve", success, elapsed, detail=detail), command


def _baseline_error_task(target_dir):
    command = [
        PYTHON,
        FITNESS,
        "run",
        "--evaluator",
        "evaluator.does.not.exist",
        "--target",
        str(target_dir),
    ]
    proc, elapsed, payload, error = _run_json(command)
    structured = (
        error is None
        and proc.returncode != 0
        and isinstance(payload, dict)
        and payload.get("ok") is False
        and isinstance(payload.get("error"), dict)
        and bool(payload["error"].get("code"))
    )
    detail = (
        f"structured_json_error=true exit={proc.returncode}"
        if structured
        else f"plain stderr only; exit={proc.returncode}; stdout_json=false"
    )
    return _task_record("structured_error", structured, elapsed, detail=detail), command


def _total_command_chars(commands):
    return sum(len(part) for command in commands for part in command)


def run_baseline(repo, revision, target_dir, workdir):
    workdir = _ensure_dir(workdir)
    discover_task, discover_cmd = _baseline_discover_task()
    evaluate_task, eval_results, eval_success, evaluate_cmds = (
        _baseline_evaluate_task(target_dir, revision, workdir)
    )
    retrieve_task, retrieve_cmd = _baseline_retrieve_task(
        eval_results, eval_success
    )
    error_task, error_cmd = _baseline_error_task(target_dir)
    tasks = [discover_task, evaluate_task, retrieve_task, error_task]
    commands = [discover_cmd, *evaluate_cmds, retrieve_cmd, error_cmd]
    return _summarize_run(tasks, _total_command_chars(commands))


def _candidate_discover_task(workdir):
    discover_out = workdir / "discover.json"
    command = [PYTHON, PORTABLE, "discover", "--output", str(discover_out)]
    proc, elapsed, payload, error = _run_json(command)
    if error or not isinstance(payload, dict):
        success = False
        detail = "invalid JSON"
    else:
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
    return _task_record("discover", success, elapsed, detail=detail), command


def _candidate_evaluate_task(repo, revision, workdir):
    evaluate_out = workdir / "evaluate.json"
    command = [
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
    proc, elapsed, payload, error = _run_json(command)
    if error or not isinstance(payload, dict):
        evaluate_payload = None
        success = False
        detail = "invalid JSON"
    else:
        evaluate_payload = payload
        provenance = payload.get("provenance", {})
        revision_info = provenance.get("revision", {})
        pinned = revision_info.get("revision") == revision
        success = (
            proc.returncode == 0
            and payload.get("ok") is True
            and pinned
            and len(payload.get("results", [])) > 0
        )
        detail = (
            f"results={len(payload.get('results', []))} "
            f"revision_pinned={pinned}"
        )
    task = _task_record("evaluate", success, elapsed, detail=detail)
    return task, evaluate_payload, command


def _candidate_retrieve_task(workdir, evaluate_payload):
    evaluate_out = workdir / "evaluate.json"
    retrieve_out = workdir / "retrieve.json"
    command = [
        PYTHON,
        PORTABLE,
        "retrieve",
        "--input",
        str(evaluate_out),
        "--output",
        str(retrieve_out),
    ]
    proc, elapsed, payload, error = _run_json(command)
    if error or not isinstance(payload, dict):
        success = False
        detail = "invalid JSON"
    else:
        expected_sig = (
            evaluate_payload.get("findings_signature_hash")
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
    return _task_record("retrieve", success, elapsed, detail=detail), command


def _candidate_error_task(repo, revision):
    command = [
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
    proc, elapsed, payload, error = _run_json(command)
    if error or not isinstance(payload, dict):
        success = False
        detail = f"exit={proc.returncode} stdout_json=false"
    else:
        code = (payload.get("error") or {}).get("code")
        success = (
            proc.returncode == 3
            and payload.get("ok") is False
            and code == "SCOPE_ERROR"
        )
        detail = f"exit={proc.returncode} code={code} structured_json=true"
    return _task_record("structured_error", success, elapsed, detail=detail), command


def run_candidate(repo, revision, workdir):
    workdir = _ensure_dir(workdir)
    discover_task, discover_cmd = _candidate_discover_task(workdir)
    evaluate_task, evaluate_payload, evaluate_cmd = _candidate_evaluate_task(
        repo, revision, workdir
    )
    retrieve_task, retrieve_cmd = _candidate_retrieve_task(
        workdir, evaluate_payload
    )
    error_task, error_cmd = _candidate_error_task(repo, revision)
    tasks = [discover_task, evaluate_task, retrieve_task, error_task]
    commands = [discover_cmd, evaluate_cmd, retrieve_cmd, error_cmd]
    return _summarize_run(tasks, _total_command_chars(commands))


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


def _collect_runs(repo, revision, warmups, repeats):
    baseline_runs = []
    candidate_runs = []
    with tempfile.TemporaryDirectory(prefix="sf-usability-scenario-") as workspace:
        root = Path(workspace)
        target_dir = _extract_revision(repo, revision, root / "target")
        for index in range(warmups + repeats):
            measured = index >= warmups
            run_dir = _ensure_dir(root / f"run-{index}")
            baseline = run_baseline(repo, revision, target_dir, run_dir / "baseline")
            candidate = run_candidate(repo, revision, run_dir / "candidate")
            if measured:
                baseline_runs.append(baseline)
                candidate_runs.append(candidate)
    return baseline_runs, candidate_runs


def _comparison_summary(baseline_runs, candidate_runs):
    return {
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
    }


SCENARIO_SECTION = {
    "description": "Discover criteria/evaluators, evaluate a pinned revision, retrieve traceable results, and handle a structured out-of-scope error.",
    "tasks": ["discover", "evaluate", "retrieve", "structured_error"],
    "metrics": [
        "task_success",
        "completion_time_s",
        "steps",
        "errors",
        "effort_proxy_command_chars",
    ],
}

LIMITATIONS = [
    "No human participants were involved: this is an agent-scripted walkthrough executed by the AFK agent, not observation of intended users.",
    "A human study would add evidence about comprehension, learnability, error recovery, accessibility, satisfaction, and whether the chosen tasks represent real user goals.",
    "Completion time is wall-clock time on one machine including Python process startup and is environment-dependent; it is not a universal performance claim.",
    "Effort is approximated by step count and command characters, not by measured mental effort.",
    "The baseline workflow is the direct fitness.py CLI without the portable JSON contract; the candidate workflow is the already-approved P0 portable contract, so this measures the existing usability difference rather than a newly merged code change.",
]


def _build_record(revision, warmups, repeats, baseline_runs, candidate_runs):
    return {
        "contract": "software-fitness-usability-scenario/1.0",
        "ticket": "#32",
        "requirement": "#14 (Epic #1 P1 usability)",
        "pinned_revision": revision,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "warmups": warmups,
            "repeats": repeats,
        },
        "scenario": SCENARIO_SECTION,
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
        "comparison": _comparison_summary(baseline_runs, candidate_runs),
        "limitations": LIMITATIONS,
    }


def _write_record(record, out_path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(json.dumps(record["comparison"], indent=2))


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
    baseline_runs, candidate_runs = _collect_runs(
        repo, args.revision, args.warmups, args.repeats
    )
    record = _build_record(
        args.revision, args.warmups, args.repeats, baseline_runs, candidate_runs
    )
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (REPO_ROOT / out_path).resolve()
    _write_record(record, out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
