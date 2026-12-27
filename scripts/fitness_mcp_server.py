#!/usr/bin/env python3
"""Minimal read-only MCP stdio server for Software Fitness (Python 3 stdlib only).

Speaks newline-delimited JSON-RPC 2.0 over stdin/stdout. Exposes approved
criteria/evaluators, artifact validation, evaluator execution, and the portable
JSON contract (discover/evaluate) to any MCP client. No network, no credentials,
no third-party dependencies.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "software-fitness", "version": "0.1.0"}

TOOLS = [
    {
        "name": "fitness_list_criteria",
        "description": "List versioned software-fitness criteria with provenance and status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": [
                        "candidate",
                        "draft",
                        "proposed",
                        "approved",
                        "superseded",
                        "retired",
                    ],
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fitness_list_evaluators",
        "description": "List evaluator manifests with status, kind, and criterion references.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": [
                        "candidate",
                        "draft",
                        "proposed",
                        "approved",
                        "superseded",
                        "retired",
                    ],
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fitness_validate",
        "description": "Run schema/artifact validation and the canonical hash-chain check.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "fitness_run_evaluator",
        "description": "Run one approved evaluator on a target source tree and return the JSON result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "evaluator_id": {"type": "string"},
                "target": {"type": "string"},
                "revision": {"type": "string"},
                "version": {"type": "string"},
                "config": {"type": "string"},
            },
            "required": ["evaluator_id", "target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fitness_scan",
        "description": "Scan a local repository directory (default: current directory) or GitHub repository (owner/repo or URL) with approved criteria/evaluators.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "ref": {"type": "string"},
                "scope": {"type": "string"},
                "config": {"type": "string"},
                "evaluator_id": {"type": "string"},
                "dimension": {
                    "type": "string",
                    "enum": [
                        "code-quality",
                        "performance",
                        "architecture-fitness",
                        "evolvability",
                        "usability",
                        "quality-assurance",
                    ],
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fitness_discover",
        "description": "Discover applicable criteria and approved evaluators for a baseline configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_id": {"type": "string"},
                "baseline_version": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fitness_evaluate",
        "description": "Evaluate a pinned revision with approved criteria/evaluators via the portable contract.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "revision": {"type": "string"},
                "baseline_id": {"type": "string"},
                "baseline_version": {"type": "string"},
                "scope": {"type": "string"},
                "config": {"type": "string"},
            },
            "required": ["repo", "revision"],
            "additionalProperties": False,
        },
    },
]


def _run(args, timeout=180):
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _load_dir(subdir):
    base = REPO_ROOT / "framework" / subdir
    docs = []
    for path in sorted(base.glob("*/*.json")):
        try:
            docs.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return docs


def _clean(value, label):
    if not isinstance(value, str) or not value or value.startswith("-"):
        raise ValueError(f"{label} must be a non-empty string not starting with '-'")
    return value


def _existing_path(value, label):
    path = Path(value)
    if not path.is_absolute():
        path = (REPO_ROOT / path).resolve()
    if not path.exists():
        raise ValueError(f"{label} path does not exist: {value}")
    return str(path)


def _criteria(arguments):
    status = arguments.get("status")
    items = []
    for doc in _load_dir("criteria"):
        if status and doc.get("status") != status:
            continue
        op = doc.get("operationalization") or {}
        items.append(
            {
                "id": doc.get("id"),
                "version": doc.get("version"),
                "status": doc.get("status"),
                "title": doc.get("title"),
                "direction": doc.get("direction"),
                "source_ref": doc.get("source_ref"),
                "operationalization_hint": op.get("hint"),
                "reliably_operationalizable": op.get("reliably_operationalizable"),
                "content_hash": doc.get("content_hash"),
            }
        )
    return {"criteria": items, "count": len(items)}


def _evaluators(arguments):
    status = arguments.get("status")
    items = []
    for doc in _load_dir("evaluators"):
        if status and doc.get("status") != status:
            continue
        criterion = doc.get("criterion") or {}
        items.append(
            {
                "id": doc.get("id"),
                "version": doc.get("version"),
                "status": doc.get("status"),
                "evaluator_kind": doc.get("evaluator_kind"),
                "criterion_ref": criterion.get("ref"),
                "criterion_version": criterion.get("version"),
                "content_hash": doc.get("content_hash"),
            }
        )
    return {"evaluators": items, "count": len(items)}


def _validate(_arguments):
    validate = _run(["framework/tools/validate.py"])
    chain = _run(["framework/tools/content_hash.py", "check"])
    ok = validate.returncode == 0 and chain.returncode == 0
    return {
        "ok": ok,
        "validate": {
            "returncode": validate.returncode,
            "output": (validate.stdout + validate.stderr).strip(),
        },
        "content_hash": {
            "returncode": chain.returncode,
            "output": (chain.stdout + chain.stderr).strip(),
        },
    }


def _run_evaluator(arguments):
    evaluator_id = _clean(arguments.get("evaluator_id"), "evaluator_id")
    target = _existing_path(_clean(arguments.get("target"), "target"), "target")
    args = [
        "framework/tools/fitness.py",
        "run",
        "--evaluator",
        evaluator_id,
        "--target",
        target,
        "--format",
        "json",
    ]
    if arguments.get("version"):
        args += ["--version", _clean(arguments.get("version"), "version")]
    if arguments.get("revision"):
        args += ["--revision", _clean(arguments.get("revision"), "revision")]
    if arguments.get("config"):
        args += ["--config", _existing_path(_clean(arguments.get("config"), "config"), "config")]
    proc = _run(args)
    if proc.returncode != 0:
        raise RuntimeError((proc.stdout + proc.stderr).strip() or "evaluator run failed")
    return json.loads(proc.stdout)


def _discover(arguments):
    args = ["framework/tools/portable.py", "discover"]
    for key, flag in (("baseline_id", "--baseline-id"), ("baseline_version", "--baseline-version")):
        if arguments.get(key):
            args += [flag, _clean(arguments.get(key), key)]
    proc = _run(args)
    if proc.returncode != 0:
        raise RuntimeError((proc.stdout + proc.stderr).strip() or "discover failed")
    return json.loads(proc.stdout)


def _evaluate(arguments):
    repo = _existing_path(_clean(arguments.get("repo"), "repo"), "repo")
    revision = _clean(arguments.get("revision"), "revision")
    args = [
        "framework/tools/portable.py",
        "evaluate",
        "--repo",
        repo,
        "--revision",
        revision,
    ]
    for key, flag in (
        ("baseline_id", "--baseline-id"),
        ("baseline_version", "--baseline-version"),
        ("scope", "--scope"),
    ):
        if arguments.get(key):
            args += [flag, _clean(arguments.get(key), key)]
    if arguments.get("config"):
        args += ["--config", _existing_path(_clean(arguments.get("config"), "config"), "config")]
    with tempfile.TemporaryDirectory(prefix="fitness-mcp-") as tmp:
        out = Path(tmp) / "evaluate.json"
        proc = _run(args + ["--output", str(out)])
        if proc.returncode != 0:
            raise RuntimeError((proc.stdout + proc.stderr).strip() or "evaluate failed")
        if out.exists():
            return json.loads(out.read_text(encoding="utf-8"))
        return json.loads(proc.stdout)


def _scan(arguments):
    target = arguments.get("target") or "."
    if target == ".":
        target = str(REPO_ROOT)
    elif Path(target).exists() or (REPO_ROOT / target).exists():
        target = _existing_path(target, "target")
    else:
        target = _clean(target, "target")
    args = ["scripts/scan.py", target, "--format", "json"]
    for key, flag in (("ref", "--ref"), ("evaluator_id", "--evaluator"), ("dimension", "--dimension")):
        if arguments.get(key):
            args += [flag, _clean(arguments.get(key), key)]
    if arguments.get("scope"):
        args += ["--scope", _clean(arguments.get("scope"), "scope")]
    if arguments.get("config"):
        args += ["--config", _existing_path(_clean(arguments.get("config"), "config"), "config")]
    proc = _run(args, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError((proc.stdout + proc.stderr).strip() or "scan failed")
    return json.loads(proc.stdout)


HANDLERS = {
    "fitness_list_criteria": _criteria,
    "fitness_list_evaluators": _evaluators,
    "fitness_validate": _validate,
    "fitness_run_evaluator": _run_evaluator,
    "fitness_scan": _scan,
    "fitness_discover": _discover,
    "fitness_evaluate": _evaluate,
}


def _handle(message):
    method = message.get("method")
    params = message.get("params") or {}
    request_id = message.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        handler = HANDLERS.get(name)
        if handler is None:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32602, "message": f"unknown tool: {name}"},
            }
        try:
            payload = handler(params.get("arguments") or {})
            text = json.dumps(payload, indent=2, sort_keys=True)
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": False},
            }
        except Exception as exc:  # noqa: BLE001 - tool errors are reported to the caller
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"parse error: {exc}"},
            }
        else:
            if message.get("method", "").startswith("notifications/"):
                continue
            response = _handle(message)
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
