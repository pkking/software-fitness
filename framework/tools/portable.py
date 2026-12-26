#!/usr/bin/env python3
"""Portable consumption CLI over the reference evaluator runtime (stdlib only).

Language/runtime-neutral JSON in/out interface for external callers:
  discover  list applicable criteria and approved evaluator versions/hashes
  evaluate  evaluate a pinned revision with an approved baseline configuration
  retrieve  retrieve traceable results/evidence from saved results or a run
  request   read a JSON request document (file or stdin) and dispatch an action

Every response is JSON on stdout. Errors return a JSON error payload and a
non-zero exit code:
  2 INVALID_REQUEST, 3 SCOPE_ERROR, 4 MISSING_EVIDENCE,
  5 ACCESS_DENIED, 6 EXECUTION_FAILURE.

No framework service, agent runtime, network, or caller credentials are
required or read. See docs/portability/README.md for the contract.
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.portability import (  # noqa: E402
    DEFAULT_BASELINE_ID,
    DEFAULT_BASELINE_VERSION,
    PortabilityError,
    discover,
    dispatch_request,
    error_payload,
    evaluate,
    retrieve,
)


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise PortabilityError(
            "invalid-request",
            f"invalid CLI arguments: {message}",
        )


def _write_output(envelope, output_path):
    text = json.dumps(envelope, indent=2, ensure_ascii=False)
    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)


def _action_from_argv(argv):
    for item in argv or []:
        if not item.startswith("-"):
            return item
    return None


def _run_action(args):
    if args.command == "discover":
        return discover(
            baseline_id=args.baseline_id,
            baseline_version=args.baseline_version,
        )
    if args.command == "evaluate":
        return evaluate(
            repo=args.repo,
            revision=args.revision,
            target=args.target,
            scope=args.scope,
            config=args.config,
            baseline_id=args.baseline_id,
            baseline_version=args.baseline_version,
        )
    if args.command == "retrieve":
        return retrieve(
            input_path=args.input,
            run_id=args.run_id,
            run_version=args.version,
        )
    if args.command == "request":
        if args.input == "-":
            raw = sys.stdin.read()
        else:
            path = Path(args.input)
            if not path.exists():
                raise PortabilityError(
                    "missing-evidence",
                    f"request file not found: {path}",
                    {"artifact": "request", "path": str(path)},
                )
            try:
                raw = path.read_text(encoding="utf-8")
            except PermissionError as exc:
                raise PortabilityError(
                    "access-denied",
                    f"permission denied reading request file: {path}",
                    {"path": str(path), "reason": str(exc)},
                ) from exc
        try:
            request = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PortabilityError(
                "invalid-request",
                f"request is not valid JSON: {exc}",
            ) from exc
        return dispatch_request(request)
    raise PortabilityError("invalid-request", f"unknown command: {args.command}")


def build_parser():
    parser = JsonArgumentParser(
        prog="portable",
        description=(
            "Portable JSON-in/JSON-out consumption interface for approved "
            "software-fitness evaluation capability."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_discover = sub.add_parser("discover", help="discover criteria and approved evaluators")
    p_discover.add_argument("--baseline-id", default=DEFAULT_BASELINE_ID)
    p_discover.add_argument("--baseline-version", default=DEFAULT_BASELINE_VERSION)
    p_discover.add_argument("--output", help="also write JSON response to this path")

    p_eval = sub.add_parser("evaluate", help="evaluate a pinned revision")
    p_eval.add_argument("--repo", default=".", help="git repository path (default: .)")
    p_eval.add_argument("--revision", help="pinned git revision (commit sha)")
    p_eval.add_argument("--target", help="direct target tree/file (alternative to repo+revision)")
    p_eval.add_argument("--scope", help="optional repository-relative scope path")
    p_eval.add_argument("--config", help="optional JSON exception config path")
    p_eval.add_argument("--baseline-id", default=DEFAULT_BASELINE_ID)
    p_eval.add_argument("--baseline-version", default=DEFAULT_BASELINE_VERSION)
    p_eval.add_argument("--output", help="also write JSON response to this path")

    p_retrieve = sub.add_parser("retrieve", help="retrieve traceable results/evidence")
    p_retrieve.add_argument("--input", help="saved evaluation envelope JSON path")
    p_retrieve.add_argument("--run-id", help="recorded evaluation-run id")
    p_retrieve.add_argument("--version", default="0.1.0", help="run artifact version")
    p_retrieve.add_argument("--output", help="also write JSON response to this path")

    p_request = sub.add_parser("request", help="dispatch a JSON request document")
    p_request.add_argument("--input", required=True, help="request JSON file or - for stdin")
    p_request.add_argument("--output", help="also write JSON response to this path")

    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    action = _action_from_argv(argv)
    output_path = None
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        action = args.command
        output_path = getattr(args, "output", None)
        envelope = _run_action(args)
        _write_output(envelope, output_path)
        return 0
    except PortabilityError as exc:
        payload = error_payload(action, exc)
        try:
            if output_path:
                _write_output(payload, output_path)
            else:
                print(json.dumps(payload, indent=2, ensure_ascii=False))
        except Exception:  # noqa: BLE001
            print(json.dumps(payload, ensure_ascii=False))
        return exc.exit_code
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        wrapped = PortabilityError("execution-failure", str(exc))
        payload = error_payload(action, wrapped)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return wrapped.exit_code


if __name__ == "__main__":
    sys.exit(main())
