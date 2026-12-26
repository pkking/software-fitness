#!/usr/bin/env python3
"""Reference evaluator runtime CLI (Python 3 stdlib only).

Commands:
  list    list evaluator manifests and criterion bindings
  verify  verify evaluator manifest hashes and criterion ref/version/hash
  run     run one evaluator (--evaluator ID) or all (--all) on a target tree
  demo    run every evaluator on its compliant/violating fixture examples

JSON is the neutral interchange format; `--format sarif` exports a minimal
SARIF 2.1.0 evidence envelope adapter (see framework/evaluators/README.md).
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.contract import to_sarif, to_sarif_many  # noqa: E402
from framework.runtime.manifests import (  # noqa: E402
    FRAMEWORK_ROOT,
    ManifestError,
    list_evaluator_manifests,
    verify_all,
)
from framework.runtime.runner import (  # noqa: E402
    load_config,
    run_all,
    run_demo,
    run_evaluator,
)


def _print_json(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_list(args):
    manifests = list_evaluator_manifests()
    if args.format == "json":
        _print_json(
            [
                {
                    "id": doc["id"],
                    "version": doc["version"],
                    "status": doc["status"],
                    "evaluator_kind": doc["evaluator_kind"],
                    "criterion": doc["criterion"],
                    "content_hash": doc["content_hash"],
                    "entrypoint": doc["implementation"]["entrypoint"],
                }
                for _, doc in manifests
            ]
        )
        return 0
    for _, doc in manifests:
        print(
            f"{doc['id']}@{doc['version']} status={doc['status']} "
            f"kind={doc['evaluator_kind']} criterion={doc['criterion']['ref']}@"
            f"{doc['criterion']['version']} hash={doc['content_hash']}"
        )
    return 0


def cmd_verify(args):
    manifests, errors = verify_all()
    for path, doc in manifests:
        status = "OK" if not any(doc["id"] in e for e in errors) else "BAD"
        print(f"[{status}] {path.relative_to(FRAMEWORK_ROOT)} ({doc['id']})")
    if errors:
        print("\nVerification errors:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(f"\nAll {len(manifests)} evaluator manifest(s) verified against approved criteria.")
    return 0


def cmd_run(args):
    config = load_config(args.config)
    try:
        if args.all:
            results = run_all(
                args.target, revision=args.revision, config=config
            )
        else:
            if not args.evaluator:
                print("error: --evaluator ID or --all is required", file=sys.stderr)
                return 2
            results = [
                run_evaluator(
                    args.evaluator,
                    args.target,
                    version=args.version,
                    revision=args.revision,
                    config=config,
                )
            ]
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "sarif":
        if len(results) == 1:
            _print_json(to_sarif(results[0]))
        else:
            _print_json(to_sarif_many(results))
    elif len(results) == 1:
        _print_json(results[0])
    else:
        _print_json({"schema_version": "1.0", "results": results})
    return 0


def cmd_demo(args):
    fixtures_dir = Path(args.fixtures_dir)
    if not fixtures_dir.is_absolute():
        fixtures_dir = REPO_ROOT / fixtures_dir
    entries = run_demo(
        fixtures_dir,
        evaluator_filter=args.evaluator,
        revision=args.revision,
    )
    if args.format == "sarif":
        _print_json(to_sarif_many([entry["result"] for entry in entries]))
        return 0
    if args.format == "text":
        for entry in entries:
            result = entry["result"]
            mark = "OK" if entry["matched"] else "MISMATCH"
            print(
                f"[{mark}] {entry['evaluator']} / {entry['fixture']}: "
                f"outcome={result['outcome']} (expected {entry['expected_outcome']})"
            )
            print(
                f"       criterion={result['criterion']['ref']}@{result['criterion']['version']} "
                f"evaluator_hash={result['evaluator']['content_hash']}"
            )
            print(f"       evidence={len(result['evidence'])} item(s); "
                  f"limitations={len(result['limitations'])} item(s)")
        return 0
    _print_json(
        {
            "schema_version": "1.0",
            "demo": True,
            "fixtures_dir": str(fixtures_dir),
            "all_matched": all(entry["matched"] for entry in entries),
            "entries": entries,
        }
    )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="fitness",
        description="Software fitness reference evaluator runtime (Python 3 stdlib).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list evaluator manifests")
    p_list.add_argument("--format", choices=["text", "json"], default="text")
    p_list.set_defaults(func=cmd_list)

    p_verify = sub.add_parser("verify", help="verify manifests and criterion refs")
    p_verify.set_defaults(func=cmd_verify)

    p_run = sub.add_parser("run", help="run evaluator(s) on a target tree")
    p_run.add_argument("--evaluator", help="evaluator id")
    p_run.add_argument("--version", help="evaluator version (optional if unique)")
    p_run.add_argument("--all", action="store_true", help="run all evaluators")
    p_run.add_argument("--target", required=True, help="target source tree or file")
    p_run.add_argument("--revision", help="pinned revision (git commit or tree hash)")
    p_run.add_argument("--config", help="optional JSON config (approved exceptions)")
    p_run.add_argument("--format", choices=["json", "sarif"], default="json")
    p_run.set_defaults(func=cmd_run)

    p_demo = sub.add_parser("demo", help="run evaluator demos on fixture examples")
    p_demo.add_argument(
        "--fixtures-dir",
        default="framework/evaluators/fixtures",
        help="fixtures directory (default: framework/evaluators/fixtures)",
    )
    p_demo.add_argument("--evaluator", help="limit demo to one evaluator id")
    p_demo.add_argument("--revision", help="pinned revision label")
    p_demo.add_argument("--format", choices=["json", "text", "sarif"], default="json")
    p_demo.set_defaults(func=cmd_demo)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
