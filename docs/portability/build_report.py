#!/usr/bin/env python3
"""Run both portability workflows and write the P0 comparison artifact (#25)."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import compute_content_hash  # noqa: E402
from framework.runtime.portability import (  # noqa: E402
    CONTRACT,
    compare_evaluations,
    error_payload,
)

PINNED_REVISION = "f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4"
BASELINE_ID = "baseline.p0.software-fitness"
BASELINE_VERSION = "0.1.0"
CLI = REPO_ROOT / "framework" / "tools" / "portable.py"
REPORT_PATH = (
    REPO_ROOT
    / "framework"
    / "portability"
    / "portability-report.p0"
    / "0.1.0.json"
)


def _sanitize(value, replacements):
    if isinstance(value, str):
        for old, new in replacements:
            if old:
                value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [_sanitize(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize(item, replacements) for key, item in value.items()}
    return value


def _run_workflow(script, out_dir, extra_args=()):
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / script), str(out_dir), *extra_args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"workflow {script} failed ({proc.returncode}): {proc.stderr.strip()}"
        )
    out = Path(out_dir)
    return {
        name: json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("discover", "evaluate", "retrieve")
    }


def _caller_summary(
    caller_id,
    kind,
    runtime,
    credentials_owner,
    entrypoint,
    command,
    outputs,
):
    discover = outputs["discover"]
    evaluate = outputs["evaluate"]
    retrieve = outputs["retrieve"]
    return {
        "id": caller_id,
        "kind": kind,
        "runtime": runtime,
        "credentials_owner": credentials_owner,
        "entrypoint": entrypoint,
        "command": command,
        "discovery": {
            "criteria_count": len(discover["criteria"]),
            "evaluator_count": len(discover["evaluators"]),
            "discovery_digest": discover["discovery_digest"],
            "baseline": discover["baseline"],
        },
        "evaluation": {
            "revision": evaluate["provenance"]["revision"]["revision"],
            "findings_signature_hash": evaluate["findings_signature_hash"],
            "statuses": evaluate["statuses"],
            "evaluator_set": evaluate["provenance"]["evaluator_set"],
            "criteria": evaluate["provenance"]["criteria"],
            "evidence_count": evaluate["evidence_count"],
        },
        "retrieval": {
            "contract": retrieve["contract"],
            "provenance_complete": retrieve["provenance_complete"],
            "results_count": len(retrieve["results"]),
            "findings_signature_hash": retrieve["findings_signature_hash"],
            "evidence_count": retrieve["evidence_count"],
        },
    }


def _run_cli(args):
    proc = subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    payload = json.loads(proc.stdout)
    return proc.returncode, payload


def _error_cases():
    cases = []

    def record(case_id, category, code, expected_exit, command, args, replacements):
        returncode, payload = _run_cli(args)
        payload = _sanitize(payload, replacements)
        if returncode != expected_exit:
            raise RuntimeError(
                f"error case {case_id}: expected exit {expected_exit}, got {returncode}: {payload}"
            )
        if payload.get("ok") is not False:
            raise RuntimeError(f"error case {case_id}: expected ok=false payload")
        error = payload.get("error") or {}
        if error.get("category") != category or error.get("code") != code:
            raise RuntimeError(f"error case {case_id}: unexpected error payload: {payload}")
        cases.append(
            {
                "id": case_id,
                "category": category,
                "code": code,
                "command": command,
                "expected_exit_code": expected_exit,
                "observed_exit_code": returncode,
                "nonzero_exit": returncode != 0,
                "structured_json": isinstance(payload, dict) and payload.get("ok") is False,
                "message": error.get("message", ""),
                "error_payload": payload,
            }
        )

    record(
        "scope-outside-approved-scope",
        "scope",
        "SCOPE_ERROR",
        3,
        f"python3 framework/tools/portable.py evaluate --repo . --revision {PINNED_REVISION} --scope framework/tests",
        [
            "evaluate",
            "--repo",
            ".",
            "--revision",
            PINNED_REVISION,
            "--scope",
            "framework/tests",
        ],
        [(str(REPO_ROOT), "<repo-root>")],
    )
    record(
        "missing-evidence-unknown-run",
        "missing-evidence",
        "MISSING_EVIDENCE",
        4,
        "python3 framework/tools/portable.py retrieve --run-id run.p0.does-not-exist --version 0.1.0",
        ["retrieve", "--run-id", "run.p0.does-not-exist", "--version", "0.1.0"],
        [(str(REPO_ROOT), "<repo-root>")],
    )

    with tempfile.TemporaryDirectory(prefix="software-fitness-unreadable-") as tmp:
        target = Path(tmp)
        unreadable = target / "target.py"
        unreadable.write_text("def hidden():\n    return 1\n", encoding="utf-8")
        unreadable.chmod(0)
        try:
            record(
                "denied-access-unreadable-target",
                "access-denied",
                "ACCESS_DENIED",
                5,
                f"python3 framework/tools/portable.py evaluate --target <unreadable-target> --baseline-id {BASELINE_ID} --baseline-version {BASELINE_VERSION}",
                [
                    "evaluate",
                    "--target",
                    str(target),
                    "--baseline-id",
                    BASELINE_ID,
                    "--baseline-version",
                    BASELINE_VERSION,
                ],
                [
                    (str(REPO_ROOT), "<repo-root>"),
                    (str(target), "<unreadable-target>"),
                ],
            )
        finally:
            unreadable.chmod(0o600)

    record(
        "execution-failure-invalid-revision",
        "execution-failure",
        "EXECUTION_FAILURE",
        6,
        "python3 framework/tools/portable.py evaluate --repo . --revision not-a-pinned-revision",
        ["evaluate", "--repo", ".", "--revision", "not-a-pinned-revision"],
        [(str(REPO_ROOT), "<repo-root>")],
    )
    return cases


def build_report():
    with tempfile.TemporaryDirectory(prefix="software-fitness-portability-") as tmp:
        root = Path(tmp)
        developer = _run_workflow(
            "docs/portability/developer-workflow.sh", root / "developer"
        )
        external = _run_workflow(
            "docs/portability/external-agent-demo.sh",
            root / "external",
            extra_args=(str(REPO_ROOT),),
        )

    comparability = compare_evaluations(
        developer["evaluate"], external["evaluate"]
    )
    extra_checks = [
        {
            "id": "same_discovery_digest",
            "passed": developer["discover"]["discovery_digest"]
            == external["discover"]["discovery_digest"],
            "detail": developer["discover"]["discovery_digest"],
        },
        {
            "id": "retrieval_matches_evaluation",
            "passed": (
                developer["retrieve"]["findings_signature_hash"]
                == developer["evaluate"]["findings_signature_hash"]
                and external["retrieve"]["findings_signature_hash"]
                == external["evaluate"]["findings_signature_hash"]
            ),
            "detail": "both callers retrieve the same signature/hash they evaluated",
        },
    ]
    comparability["checks"].extend(extra_checks)
    comparability["comparable"] = all(
        check["passed"] for check in comparability["checks"]
    )

    evaluate_provenance = developer["evaluate"]["provenance"]
    configuration = evaluate_provenance["evaluation_configuration"]
    report = {
        "kind": "portability-report",
        "schema_version": "1.0",
        "id": "portability-report.p0",
        "version": "0.1.0",
        "status": "completed",
        "ticket": "#25",
        "contract": CONTRACT,
        "subject": {
            "repository": "pkking/software-fitness",
            "revision": evaluate_provenance["revision"]["revision"],
            "revision_type": evaluate_provenance["revision"]["revision_type"],
        },
        "approved_configuration": {
            "baseline": configuration["baseline"],
            "evaluators": configuration["evaluators"],
            "criteria": configuration["criteria"],
            "exception_config": configuration.get("exception_config"),
        },
        "callers": [
            _caller_summary(
                "developer-local",
                "developer-workflow",
                "local shell + Python 3 stdlib CLI (no framework service, no agent runtime)",
                "local developer (no credentials required or passed)",
                "docs/portability/developer-workflow.sh",
                "bash docs/portability/developer-workflow.sh <out-dir>",
                developer,
            ),
            _caller_summary(
                "external-agent",
                "external-agent",
                "standalone external caller (bash + Python 3 stdlib JSON request/response; no framework runtime imported)",
                "external caller (caller-owned token withheld from framework process)",
                "docs/portability/external-agent-demo.sh; .github/workflows/fitness-evaluate.yml",
                "bash docs/portability/external-agent-demo.sh <out-dir> <repo>",
                external,
            ),
        ],
        "comparability": comparability,
        "error_cases": _error_cases(),
        "reproduction": {
            "developer_workflow": [
                "bash docs/portability/developer-workflow.sh /tmp/developer-out",
                "cat /tmp/developer-out/discover.json /tmp/developer-out/evaluate.json /tmp/developer-out/retrieve.json",
            ],
            "external_agent_workflow": [
                "bash docs/portability/external-agent-demo.sh /tmp/external-out .",
                "cat /tmp/external-out/discover.json /tmp/external-out/evaluate.json /tmp/external-out/retrieve.json",
            ],
            "ci_workflow": [
                ".github/workflows/fitness-evaluate.yml (workflow_dispatch, revision "
                + PINNED_REVISION
                + ")",
            ],
            "report_generation": [
                "python3 docs/portability/build_report.py",
                "python3 framework/tools/content_hash.py stamp",
                "python3 framework/tools/validate.py",
            ],
        },
        "limitations": [
            "P0 reference evaluators are Python-only deterministic rubrics; this demonstration proves portable consumption of the approved capability, not multi-language evaluator support.",
            "Language/runtime neutrality is provided at the JSON-in/JSON-out CLI contract boundary; the reference implementation itself is Python 3 stdlib.",
            "The GitHub Actions workflow invokes the same CLI commands on a caller-owned runner, while the recorded comparability run executes the standalone external-agent script locally with the same JSON request pattern.",
            "Credential isolation is demonstrated by construction: the CLI reads no environment credentials and the external caller explicitly withholds its token from the framework process; P0 has no hosted authorization service.",
            "The approved configuration is pinned to baseline.p0.software-fitness@0.1.0; evaluating another revision reuses that approved evaluator set, and changing the approved set requires a new maintainer approval record.",
            "Missing-evidence, denied-access, and execution-failure cases are demonstrated against local fixtures/targets; they do not attempt to model network or remote-service failures because P0 requires no service.",
        ],
    }
    report["content_hash"] = compute_content_hash(report)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report


def main():
    report = build_report()
    print(
        json.dumps(
            {
                "report": str(REPORT_PATH.relative_to(REPO_ROOT)),
                "id": report["id"],
                "version": report["version"],
                "content_hash": report["content_hash"],
                "comparable": report["comparability"]["comparable"],
                "error_cases": [
                    {
                        "category": case["category"],
                        "code": case["code"],
                        "exit_code": case["observed_exit_code"],
                    }
                    for case in report["error_cases"]
                ],
            },
            indent=2,
        )
    )
    return 0 if report["comparability"]["comparable"] else 1


if __name__ == "__main__":
    sys.exit(main())
