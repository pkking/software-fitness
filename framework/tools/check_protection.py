#!/usr/bin/env python3
"""Yardstick protection guard (P0, stdlib only).

Detects changes to protected paths from the protection policy and requires a
non-author maintainer approval record pinning the new content hashes (plus a
passing validation report for approved evaluator versions).

Usage:
  python3 framework/tools/check_protection.py --base main --head HEAD
  python3 framework/tools/check_protection.py --base main --head HEAD --pr-author pkking
"""
import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK_ROOT = HERE.parent
REPO_ROOT = FRAMEWORK_ROOT.parent

sys.path.insert(0, str(HERE))
import content_hash  # noqa: E402

DEFAULT_POLICY = FRAMEWORK_ROOT / "approvals" / "policy.software-fitness.p0.json"

ARTIFACT_KINDS = {
    "criterion",
    "evaluator-manifest",
    "evaluation-run",
    "baseline-manifest",
    "approval-record",
    "protection-policy",
    "validation-case-set",
    "validation-config",
    "validation-report",
    "verification-report",
    "heldout-manifest",
    "adaptation-record",
}


def is_protected(path, policy):
    # Ignore interpreter bytecode caches; they are generated artifacts, not yardstick content.
    if "__pycache__" in path or path.endswith(".pyc"):
        return False
    for item in policy.get("protected_paths", []):
        glob = item.get("glob", "")
        if glob and fnmatch.fnmatchcase(path, glob):
            return True
    return False


def _artifact_hash(doc):
    if isinstance(doc, dict) and isinstance(doc.get("content_hash"), str):
        if doc["content_hash"].startswith("sha256:") and len(doc["content_hash"]) == 71:
            return doc["content_hash"]
    return None


def _approval_identity(record):
    return (record.get("approver") or {}).get("identity", "")


def _approval_text(record):
    parts = []
    review = record.get("review") or {}
    if review.get("notes"):
        parts.append(str(review["notes"]))
    decision = record.get("decision") or {}
    if decision.get("rationale"):
        parts.append(str(decision["rationale"]))
    for condition in decision.get("conditions") or []:
        parts.append(str(condition))
    return "\n".join(parts)


def _pins(record, ref, version, content_hash):
    for artifact in record.get("approved_artifacts") or []:
        if (
            artifact.get("ref") == ref
            and artifact.get("version") == version
            and artifact.get("content_hash") == content_hash
        ):
            return True
    return False


def _validation_evidence(reports, ref, version, content_hash):
    for report in reports:
        if report.get("kind") != "validation-report":
            continue
        evaluator_match = any(
            entry.get("ref") == ref
            and entry.get("version") == version
            and entry.get("content_hash") == content_hash
            for entry in report.get("evaluators") or []
        )
        if not evaluator_match:
            continue
        thresholds = report.get("threshold_results") or {}
        heldout = (report.get("splits") or {}).get("heldout") or {}
        if (
            report.get("status") == "completed"
            and thresholds.get("all_required_passed") is True
            and heldout.get("status") == "available"
        ):
            return report
    return None


def evaluate_change(
    changed_paths,
    base_docs,
    head_docs,
    approval_records,
    policy,
    authors,
    validation_reports=None,
    validation_configs=None,
):
    """Evaluate a change set and return a list of human-readable violations."""
    authors = {a for a in (authors or set()) if a}
    violations = []
    approvals = [
        a
        for a in approval_records or []
        if isinstance(a, dict) and a.get("kind") == "approval-record"
    ]
    reports = validation_reports
    if reports is None:
        reports = [
            doc
            for doc in (head_docs or {}).values()
            if isinstance(doc, dict) and doc.get("kind") == "validation-report"
        ]
    configs = validation_configs
    if configs is None:
        configs = [
            doc
            for doc in (head_docs or {}).values()
            if isinstance(doc, dict) and doc.get("kind") == "validation-config"
        ]

    active_evaluator_refs = set()
    for config in configs:
        for entry in config.get("evaluators") or []:
            active_evaluator_refs.add((entry.get("ref"), entry.get("version")))

    # Approval-record sanity and self-approval rejection.
    for record in approvals:
        record_id = record.get("id", "<unknown>")
        approver = _approval_identity(record)
        if not approver:
            violations.append(
                f"approval record {record_id} has no approver identity"
            )
        if approver and approver in authors:
            violations.append(
                f"self-approval rejected: approval record {record_id} approver "
                f"{approver!r} is an author of the change"
            )
        status = record.get("status")
        outcome = (record.get("decision") or {}).get("outcome")
        if status == "approved" and outcome != "approved":
            violations.append(
                f"approval record {record_id}: status approved but decision outcome {outcome!r}"
            )
        if status == "rejected" and outcome != "rejected":
            violations.append(
                f"approval record {record_id}: status rejected but decision outcome {outcome!r}"
            )
        role = (record.get("approver") or {}).get("role")
        if role not in ("maintainer", "project-owner", "delegated-approver"):
            violations.append(
                f"approval record {record_id}: approver role {role!r} is not authorized"
            )

    def non_author_records():
        for record in approvals:
            if _approval_identity(record) in authors:
                continue
            yield record

    def approved_pin(ref, version, content_hash):
        for record in non_author_records():
            if record.get("status") != "approved":
                continue
            if (record.get("decision") or {}).get("outcome") != "approved":
                continue
            if _pins(record, ref, version, content_hash):
                return record
        return None

    def rejected_pin(ref, version, content_hash):
        for record in non_author_records():
            if record.get("status") != "rejected":
                continue
            if (record.get("decision") or {}).get("outcome") != "rejected":
                continue
            if _pins(record, ref, version, content_hash):
                return record
        return None

    def path_mentioned(path):
        for record in non_author_records():
            if record.get("status") not in ("approved", "rejected"):
                continue
            if path in _approval_text(record):
                return record
        return None

    for path in sorted(changed_paths or []):
        if not is_protected(path, policy):
            continue
        head_doc = (head_docs or {}).get(path)
        base_doc = (base_docs or {}).get(path)

        # Approval record files themselves: self-approval/role checks above.
        if path.startswith("framework/approvals/") and isinstance(head_doc, dict) and head_doc.get("kind") == "approval-record":
            if isinstance(base_doc, dict) and base_doc.get("kind") == "approval-record":
                if not path_mentioned(path):
                    violations.append(
                        f"existing approval record modified without non-author approval mention: {path}"
                    )
            continue

        if head_doc is None and path not in (head_docs or {}):
            # Deletion (or non-JSON/missing head doc): require explicit mention.
            if path_mentioned(path):
                continue
            violations.append(
                f"protected path deleted or changed without non-author approval: {path}"
            )
            continue

        if not isinstance(head_doc, dict) or head_doc.get("kind") not in ARTIFACT_KINDS:
            if path_mentioned(path):
                continue
            violations.append(
                f"protected non-artifact file changed without non-author approval mention: {path}"
            )
            continue

        kind = head_doc.get("kind")
        if kind == "protection-policy":
            if path_mentioned(path):
                continue
            violations.append(
                f"protection policy changed without non-author approval mention: {path}"
            )
            continue

        ref = head_doc.get("id")
        version = head_doc.get("version")
        content_hash_value = _artifact_hash(head_doc)

        if kind == "evaluator-manifest":
            status = head_doc.get("status")
            if status == "approved":
                pin = approved_pin(ref, version, content_hash_value)
                if pin is None:
                    violations.append(
                        f"protected artifact changed without non-author approval-record pin: "
                        f"{path} ({ref}@{version} {content_hash_value})"
                    )
                if _validation_evidence(reports, ref, version, content_hash_value) is None:
                    violations.append(
                        f"evaluator version approved without passing validation evidence: "
                        f"{path} ({ref}@{version} {content_hash_value})"
                    )
            else:
                pin = rejected_pin(ref, version, content_hash_value)
                if pin is None:
                    violations.append(
                        f"non-approved evaluator candidate changed without rejection approval-record: "
                        f"{path} ({ref}@{version} {content_hash_value})"
                    )
                if (ref, version) in active_evaluator_refs:
                    violations.append(
                        f"rejected/candidate evaluator is referenced as active in a validation config: "
                        f"{ref}@{version}"
                    )
            continue

        if kind == "validation-config":
            if isinstance(base_doc, dict) and base_doc.get("thresholds") != head_doc.get("thresholds"):
                if approved_pin(ref, version, content_hash_value) is None:
                    violations.append(
                        f"threshold change requires a new non-author approval-record pinning the new config hash: {path}"
                    )
            if approved_pin(ref, version, content_hash_value) is None:
                violations.append(
                    f"protected artifact changed without non-author approval-record pin: "
                    f"{path} ({ref}@{version} {content_hash_value})"
                )
            continue

        if kind == "baseline-manifest" and isinstance(base_doc, dict):
            base_gates = {
                g.get("id") for g in base_doc.get("mandatory_gates") or []
            }
            head_gates = {
                g.get("id") for g in head_doc.get("mandatory_gates") or []
            }
            if base_gates - head_gates and approved_pin(ref, version, content_hash_value) is None:
                violations.append(
                    f"mandatory gate removal requires a new non-author approval-record pinning the new hash: {path}"
                )
                continue

        if kind in ("validation-report", "verification-report"):
            if approved_pin(ref, version, content_hash_value) is None and rejected_pin(
                ref, version, content_hash_value
            ) is None:
                violations.append(
                    f"protected artifact changed without non-author approval-record pin: "
                    f"{path} ({ref}@{version} {content_hash_value})"
                )
            continue

        if approved_pin(ref, version, content_hash_value) is None:
            violations.append(
                f"protected artifact changed without non-author approval-record pin: "
                f"{path} ({ref}@{version} {content_hash_value})"
            )

    return violations


def _git(args, repo_root):
    return subprocess.run(
        ["git", "-C", str(repo_root)] + args,
        capture_output=True,
        text=True,
        check=False,
    )


def _git_json(repo_root, ref, path):
    proc = _git(["show", f"{ref}:{path}"], repo_root)
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except Exception:
        return None


def _git_exists(repo_root, ref, path):
    return _git(["cat-file", "-e", f"{ref}:{path}"], repo_root).returncode == 0


def _git_tree_json(repo_root, ref, directory):
    proc = _git(["ls-tree", "-r", "--name-only", ref, directory], repo_root)
    if proc.returncode != 0:
        return []
    docs = []
    for path in proc.stdout.splitlines():
        path = path.strip()
        if not path.endswith(".json"):
            continue
        doc = _git_json(repo_root, ref, path)
        if isinstance(doc, dict):
            docs.append(doc)
    return docs


def run_guard(repo_root, base, head, policy_path=None, authors=None, pr_author=None):
    policy_path = Path(policy_path) if policy_path else DEFAULT_POLICY
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    diff = _git(["diff", "--name-only", base, head], repo_root)
    if diff.returncode != 0:
        raise RuntimeError(diff.stderr.strip())
    changed = [line.strip() for line in diff.stdout.splitlines() if line.strip()]
    base_docs = {}
    head_docs = {}
    for path in changed:
        if path.endswith(".json"):
            base_doc = _git_json(repo_root, base, path)
            if base_doc is not None:
                base_docs[path] = base_doc
            head_doc = _git_json(repo_root, head, path)
            if head_doc is not None:
                head_docs[path] = head_doc
        else:
            if _git_exists(repo_root, head, path):
                head_docs[path] = None
    approval_records = [
        doc
        for doc in _git_tree_json(repo_root, head, "framework/approvals")
        if doc.get("kind") == "approval-record"
    ]
    validation_reports = _git_tree_json(
        repo_root, head, "framework/validation/reports"
    )
    validation_configs = [
        doc
        for doc in _git_tree_json(repo_root, head, "framework/validation")
        if doc.get("kind") == "validation-config"
    ]
    author_set = set(authors or [])
    log = _git(
        ["log", "--format=%an%n%ae%n%cn%n%ce", f"{base}..{head}"], repo_root
    )
    if log.returncode == 0:
        for line in log.stdout.splitlines():
            line = line.strip()
            if line:
                author_set.add(line)
    if pr_author:
        author_set.add(pr_author)
    return evaluate_change(
        changed,
        base_docs,
        head_docs,
        approval_records,
        policy,
        author_set,
        validation_reports=validation_reports,
        validation_configs=validation_configs,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="check_protection",
        description="Reject unprotected or self-approved changes to protected yardstick paths.",
    )
    parser.add_argument("--base", required=True, help="base git revision")
    parser.add_argument("--head", required=True, help="head git revision")
    parser.add_argument("--policy", default=None, help="protection policy JSON path")
    parser.add_argument(
        "--author",
        action="append",
        default=[],
        help="additional author identity (repeatable; git author/committer identities are added automatically)",
    )
    parser.add_argument("--pr-author", default=None, help="PR author login")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--json", action="store_true", help="emit JSON result")
    args = parser.parse_args(argv)
    try:
        violations = run_guard(
            Path(args.repo_root),
            args.base,
            args.head,
            policy_path=args.policy,
            authors=args.author,
            pr_author=args.pr_author,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"protection guard error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"ok": not violations, "violations": violations}, indent=2))
    else:
        if violations:
            print("YARDSTICK PROTECTION: REJECTED")
            for item in violations:
                print(f"  - {item}")
        else:
            print("YARDSTICK PROTECTION: OK (no unprotected protected-path changes)")
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())
