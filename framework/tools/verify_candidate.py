#!/usr/bin/env python3
"""Candidate verification CLI (Python 3 stdlib only).

Compares an externally proposed candidate revision against the approved
baseline with the identical approved evaluator set, comparable conditions,
repeat runs, regression checks, and yardstick protection evidence. Writes
schema-valid evaluation-run and verification-report artifacts. Adoption
remains under maintainer control; this tool never merges candidate branches.

Usage:
  python3 framework/tools/verify_candidate.py compare \
    --repo . \
    --candidate-branch candidate/improvement-validate-split \
    --candidate-revision <commit-sha> \
    --report-id verification.p0.candidate-validate-split \
    --proposer "External Proposer" --repeats 3 --write
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.verification import (  # noqa: E402
    FRAMEWORK_ROOT,
    compare_candidate,
    write_verification,
)


def _print_text(report):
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
            f"  metric={metric['id']} {metric['baseline']}->{metric['candidate']} "
            f"({metric['direction']})"
        )


def cmd_compare(args):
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
            measure_baseline_cost=not args.skip_baseline_cost,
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
    if args.format == "text":
        _print_text(result["report"])
        return 0
    print(json.dumps(result["report"], indent=2, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="verify_candidate",
        description=(
            "Independently verify an externally proposed candidate revision "
            "against the approved baseline."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_compare = sub.add_parser(
        "compare", help="compare a candidate revision against the baseline"
    )
    p_compare.add_argument("--repo", default=str(REPO_ROOT))
    p_compare.add_argument("--candidate-branch", required=True)
    p_compare.add_argument("--candidate-revision", required=True)
    p_compare.add_argument("--report-id", required=True)
    p_compare.add_argument("--report-version", default="0.1.0")
    p_compare.add_argument("--baseline-id", default="baseline.p0.software-fitness")
    p_compare.add_argument("--baseline-version", default="0.1.0")
    p_compare.add_argument("--proposer", default="External Proposer")
    p_compare.add_argument("--proposer-role", default="external-proposer")
    p_compare.add_argument("--repeats", type=int, default=3)
    p_compare.add_argument("--run-id-prefix", default=None)
    p_compare.add_argument("--budget-seconds", type=float, default=300.0)
    p_compare.add_argument("--skip-baseline-cost", action="store_true")
    p_compare.add_argument("--runs-dir", default=str(FRAMEWORK_ROOT / "runs"))
    p_compare.add_argument(
        "--verifications-dir", default=str(FRAMEWORK_ROOT / "verifications")
    )
    p_compare.add_argument("--write", action="store_true")
    p_compare.add_argument("--format", choices=["json", "text"], default="json")
    p_compare.set_defaults(func=cmd_compare)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
