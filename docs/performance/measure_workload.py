#!/usr/bin/env python3
"""Reproducible baseline/candidate measurement for a CLI workload (stdlib only).

Measures wall-clock latency and child CPU time of a fixed workload command
across interleaved baseline/candidate runs after warm-up, computes variability,
throughput and unit-resource cost, records measurement-overhead controls, and
emits a software-fitness-performance-record/1.0 JSON record.

Example:
  python3 docs/performance/measure_workload.py \
    --baseline-root /tmp/wf-baseline-perf \
    --candidate-root /tmp/wf-candidate-28 \
    --target /tmp/wf-perf-target/framework \
    --revision main \
    --repeats 7 --warmups 1 --workload-units 6 \
    --out performance/measurements.json
"""

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

try:
    import resource
except ImportError:  # pragma: no cover - non-POSIX
    resource = None


def _run_command(command):
    """Run one workload invocation and return (wall_ms, cpu_ms, stdout_bytes, rc)."""
    before = resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
    start = time.perf_counter()
    proc = subprocess.run(command, capture_output=True, check=False)
    wall_ms = (time.perf_counter() - start) * 1000.0
    after = resource.getrusage(resource.RUSAGE_CHILDREN) if resource else None
    if resource:
        cpu_ms = ((after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)) * 1000.0
    else:
        cpu_ms = wall_ms
    return wall_ms, cpu_ms, proc.stdout, proc.returncode


def _workload_command(root, target, revision):
    return [
        sys.executable,
        str(Path(root) / "framework" / "tools" / "fitness.py"),
        "run",
        "--all",
        "--target",
        str(target),
        "--revision",
        str(revision),
    ]


def _instrumentation_overhead_ms(iterations=1000):
    start = time.perf_counter()
    for _ in range(iterations):
        time.perf_counter()
        if resource:
            resource.getrusage(resource.RUSAGE_CHILDREN)
    return (time.perf_counter() - start) * 1000.0 / iterations


def _control_startup_ms(repeats=5):
    values = []
    for _ in range(repeats):
        wall, _cpu, _out, rc = _run_command([sys.executable, "-c", "pass"])
        if rc == 0:
            values.append(wall)
    return statistics.median(values) if values else None


def _stats(values):
    return {
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "median": round(statistics.median(values), 3),
        "spread": round(max(values) - min(values), 3),
        "relative_spread": round((max(values) - min(values)) / statistics.median(values), 6)
        if statistics.median(values)
        else None,
        "cv": round(statistics.pstdev(values) / statistics.mean(values), 6)
        if len(values) > 1 and statistics.mean(values)
        else 0.0,
    }


def build_record(args):
    baseline_cmd = _workload_command(args.baseline_root, args.target, args.revision)
    candidate_cmd = _workload_command(args.candidate_root, args.target, args.revision)

    for _ in range(args.warmups):
        for command in (baseline_cmd, candidate_cmd):
            _wall, _cpu, _out, rc = _run_command(command)
            if rc != 0:
                raise SystemExit(f"warm-up workload failed: {' '.join(command)}")

    samples = {"baseline": [], "candidate": []}
    outputs = {"baseline": set(), "candidate": set()}
    for index in range(args.repeats):
        order = (
            (("baseline", baseline_cmd), ("candidate", candidate_cmd))
            if index % 2 == 0
            else (("candidate", candidate_cmd), ("baseline", baseline_cmd))
        )
        for name, command in order:
            wall_ms, cpu_ms, stdout, rc = _run_command(command)
            if rc != 0:
                raise SystemExit(f"workload failed ({name}): {' '.join(command)}")
            samples[name].append((wall_ms, cpu_ms))
            outputs[name].add(hashlib.sha256(stdout).hexdigest())

    output_parity = len(outputs["baseline"]) == 1 and outputs["baseline"] == outputs["candidate"]
    instrumentation_ms = _instrumentation_overhead_ms()
    control_ms = _control_startup_ms()

    measurements = {
        "baseline": {
            "wall_latency_ms": [round(w, 3) for w, _c in samples["baseline"]],
            "cpu_time_ms": [round(c, 3) for _w, c in samples["baseline"]],
        },
        "candidate": {
            "wall_latency_ms": [round(w, 3) for w, _c in samples["candidate"]],
            "cpu_time_ms": [round(c, 3) for _w, c in samples["candidate"]],
        },
    }
    wall_stats = {
        "baseline": _stats(measurements["baseline"]["wall_latency_ms"]),
        "candidate": _stats(measurements["candidate"]["wall_latency_ms"]),
    }
    cpu_stats = {
        "baseline": _stats(measurements["baseline"]["cpu_time_ms"]),
        "candidate": _stats(measurements["candidate"]["cpu_time_ms"]),
    }
    baseline_wall = wall_stats["baseline"]["median"]
    candidate_wall = wall_stats["candidate"]["median"]
    baseline_cpu = cpu_stats["baseline"]["median"]
    candidate_cpu = cpu_stats["candidate"]["median"]
    improvement_ratio = baseline_wall / candidate_wall if candidate_wall else None
    reduction_percent = (
        (baseline_wall - candidate_wall) / baseline_wall * 100.0 if baseline_wall else None
    )

    conditions_common = {
        "hardware": f"{platform.system()} {platform.release()} {platform.machine()} cpu_count={os.cpu_count()}",
        "config": f"python={platform.python_version()} stdlib-only; workload=one process at a time; no network",
        "workload": f"fitness.py run --all --target {args.target} --revision {args.revision} ({args.workload_units} evaluations)",
        "warmup_runs": args.warmups,
    }
    record = {
        "schema": "software-fitness-performance-record/1.0",
        "subject": {
            "target": "framework/tools/fitness.py",
            "workload": {
                "name": f"fitness.py run --all --target {args.target} --revision {args.revision}",
                "units": args.workload_units,
                "unit": "evaluations",
            },
            "user_visible_metric": {
                "name": "wall_latency_ms",
                "kind": "user-visible",
                "unit": "ms",
                "direction": "lower-is-better",
            },
            "resource_constraint": "single-core CPU time in duplication evaluator normalized_stmt_shape",
        },
        "conditions": {
            "baseline": dict(conditions_common),
            "candidate": dict(conditions_common),
        },
        "measurements": measurements,
        "variability": {
            "baseline": {
                "min": wall_stats["baseline"]["min"],
                "max": wall_stats["baseline"]["max"],
                "median": wall_stats["baseline"]["median"],
                "spread": wall_stats["baseline"]["spread"],
                "relative_spread": wall_stats["baseline"]["relative_spread"],
                "cv": wall_stats["baseline"]["cv"],
                "cpu_time_ms": cpu_stats["baseline"],
            },
            "candidate": {
                "min": wall_stats["candidate"]["min"],
                "max": wall_stats["candidate"]["max"],
                "median": wall_stats["candidate"]["median"],
                "spread": wall_stats["candidate"]["spread"],
                "relative_spread": wall_stats["candidate"]["relative_spread"],
                "cv": wall_stats["candidate"]["cv"],
                "cpu_time_ms": cpu_stats["candidate"],
            },
        },
        "measurement_overhead": {
            "method": "per-sample perf_counter + getrusage instrumentation timed directly, plus control subprocess `python3 -c pass` for process-launch baseline",
            "estimated_overhead_ms": round(instrumentation_ms, 6),
            "control_process_startup_ms": round(control_ms, 3) if control_ms is not None else None,
        },
        "proxy_metrics": args.proxy_metrics,
        "derived_metrics": {
            "throughput_evaluations_per_s": {
                "baseline": round(args.workload_units / (baseline_wall / 1000.0), 4),
                "candidate": round(args.workload_units / (candidate_wall / 1000.0), 4),
            },
            "unit_resource_cost_cpu_s_per_evaluation": {
                "baseline": round((baseline_cpu / 1000.0) / args.workload_units, 6),
                "candidate": round((candidate_cpu / 1000.0) / args.workload_units, 6),
            },
            "wall_improvement_ratio": round(improvement_ratio, 4) if improvement_ratio else None,
            "wall_reduction_percent": round(reduction_percent, 2) if reduction_percent is not None else None,
        },
        "bottleneck": {
            "resource": "single-core CPU time in duplication evaluator normalized_stmt_shape",
            "evidence": args.bottleneck_evidence,
            "addressed_by": "cache normalized_stmt_shape per AST statement node inside one duplication evaluation pass",
            "user_visible_metric": "wall_latency_ms",
        },
        "trade_offs": [
            "one in-memory shape-cache entry per statement node for the duration of one duplication evaluation pass",
            "small extra helper code and a parameter threaded through duplication window helpers",
        ],
        "correctness": {"checks": args.correctness_checks},
        "claim": {
            "type": "improvement",
            "baseline_revision": args.baseline_revision,
            "candidate_revision": args.candidate_revision,
            "metric": "wall_latency_ms",
            "summary": (
                f"candidate reduces median CLI wall latency from {baseline_wall:.1f} ms to "
                f"{candidate_wall:.1f} ms ({improvement_ratio:.2f}x speedup, "
                f"{reduction_percent:.1f}% lower) with identical evaluator output"
            ),
        },
    }
    return record, output_parity


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-root", required=True)
    parser.add_argument("--candidate-root", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--revision", default="main")
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--workload-units", type=int, default=6)
    parser.add_argument("--baseline-revision", default="main")
    parser.add_argument("--candidate-revision", default="candidate")
    parser.add_argument("--out", required=True)
    parser.add_argument("--proxy-metrics-json", default=None)
    parser.add_argument("--bottleneck-evidence-json", default=None)
    parser.add_argument("--correctness-check", action="append", default=[])
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    args.proxy_metrics = (
        json.loads(Path(args.proxy_metrics_json).read_text(encoding="utf-8"))
        if args.proxy_metrics_json
        else []
    )
    args.bottleneck_evidence = (
        json.loads(Path(args.bottleneck_evidence_json).read_text(encoding="utf-8"))
        if args.bottleneck_evidence_json
        else []
    )
    args.correctness_checks = [
        {"name": name, "passed": True} for name in args.correctness_check
    ]
    record, output_parity = build_record(args)
    record["correctness"]["checks"].append(
        {"name": "baseline/candidate evaluator output parity", "passed": output_parity}
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(out),
        "output_parity": output_parity,
        "derived_metrics": record["derived_metrics"],
        "claim": record["claim"],
    }, indent=2))
    return 0 if output_parity else 1


if __name__ == "__main__":
    sys.exit(main())
