#!/usr/bin/env python3
"""Independent validation harness for candidate evaluators (Python 3 stdlib).

Runs every candidate evaluator against the independently labeled public and
held-out case sets, compares observed outcomes to criterion-derived labels,
computes per-evaluator and overall metrics (false positives, false negatives,
unknown outcomes, agreement, repeatability, ambiguous/out-of-scope handling),
checks the configured acceptance thresholds, and emits a machine-readable
validation report JSON plus a text summary.

Held-out cases live on a separate git branch (never merged to main). The
harness reads them from --heldout-dir, verifies the pinned manifest content
hash and every case-set hash, and reports the held-out split as `unavailable`
(never a silent pass) if the checkout is missing or any hash mismatches.

Usage:
  python3 framework/tools/validate_evaluators.py \
    --config framework/validation/config.p0.json \
    --cases-dir framework/validation/cases \
    [--heldout-dir /path/to/heldout-checkout/framework/validation/heldout] \
    [--report-out framework/validation/reports/report.p0.baseline/0.1.0.json] \
    [--format json|text]
"""

import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import (  # noqa: E402
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    list_evaluator_manifests,
    load_criterion,
    load_evaluator_manifest,
)
from framework.runtime.runner import run_evaluator  # noqa: E402

OUTCOMES = ["passed", "failed", "not-applicable", "not-evaluated", "unavailable"]
CATEGORIES = ["compliant", "violating", "ambiguous", "out-of-scope"]
DEFINITION_TO_OUTCOME = {
    "compliance": "passed",
    "violation": "failed",
    "non_applicability": "not-applicable",
    "insufficient_evidence": "not-evaluated",
    "unsupported": "not-evaluated",
    "unavailable": "unavailable",
}
THRESHOLD_SPECS = [
    ("min_agreement", "agreement", ">="),
    ("max_false_negatives", "false_negatives", "<="),
    ("max_false_positives", "false_positives", "<="),
    ("max_unexpected_unknown_outcomes", "unexpected_unknown_outcomes", "<="),
    ("max_ambiguous_forced_verdicts", "ambiguous_forced_verdicts", "<="),
    ("max_out_of_scope_forced_verdicts", "out_of_scope_forced_verdicts", "<="),
    ("min_repeatability", "repeatability.rate", ">="),
]

GLOBAL_LIMITATIONS = [
    "Public and held-out cases are finite hand-authored Python examples; they cannot cover every code pattern, language, or domain convention.",
    "P0 reference evaluators support Python only; non-Python targets are expected to yield unavailable rather than a pass/fail verdict.",
    "Labels were authored by the AFK agent from criterion definitions, but the agent had repository access including evaluator implementations and #20 fixtures; strict blind labeling is a residual limitation.",
    "Held-out protection is branch separation, not access control: GitHub repository collaborators can read all branches.",
    "Semantic criteria are approximated by deterministic P0 rubrics; agreement measures rubric-to-label behavior, not human semantic equivalence.",
    "Acceptance thresholds are project-chosen initial proposals requiring maintainer approval (change_control: approval-required); no source authority is claimed for any number.",
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_path(value, default_rel=None):
    if value is None:
        return (REPO_ROOT / default_rel) if default_rel else None
    path = Path(value)
    if path.is_absolute():
        return path
    if path.exists():
        return path.resolve()
    return (REPO_ROOT / path).resolve()


def artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def load_public_case_sets(cases_dir, config):
    """Load public case sets and verify them against config pins if present."""
    cases_dir = Path(cases_dir)
    errors = []
    sets = []
    if not cases_dir.is_dir():
        return [], [f"public cases directory not found: {cases_dir}"]
    for path in sorted(cases_dir.rglob("*.json")):
        try:
            doc = load_json(path)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path}: JSON parse error: {exc}")
            continue
        if doc.get("kind") != "validation-case-set":
            errors.append(f"{path}: expected kind validation-case-set")
            continue
        actual = compute_content_hash(doc)
        if doc.get("content_hash") != actual:
            errors.append(
                f"{path}: content_hash mismatch (recorded {doc.get('content_hash')}, computed {actual})"
            )
        if doc.get("split") != "public":
            errors.append(f"{path}: public case set has split {doc.get('split')!r}")
        sets.append(doc)

    pinned = {}
    public_cfg = config.get("splits", {}).get("public", {}) if isinstance(config, dict) else {}
    for ref in public_cfg.get("case_sets", []):
        pinned[(ref.get("ref"), ref.get("version"))] = ref
    by_key = {(doc["id"], doc.get("version")): doc for doc in sets}
    selected = []
    if pinned:
        for (ref_id, ref_version), ref in pinned.items():
            doc = by_key.get((ref_id, ref_version))
            if doc is None:
                errors.append(
                    f"public case set pinned in config is missing: {ref_id}@{ref_version}"
                )
                continue
            if doc.get("version") != ref.get("version"):
                errors.append(f"{ref_id}: version mismatch with config")
            if doc.get("content_hash") != ref.get("content_hash"):
                errors.append(f"{ref_id}: content_hash mismatch with config pin")
            selected.append(doc)
        sets = selected
    return sets, errors


def resolve_heldout_root(heldout_dir, manifest_filename):
    if heldout_dir is None:
        return None, "held-out checkout not provided"
    base = Path(heldout_dir)
    if not base.exists():
        return None, f"held-out path does not exist: {base}"
    candidates = []
    if base.is_file():
        candidates.append(base.parent)
    candidates.extend(
        [
            base,
            base / "framework" / "validation" / "heldout",
            base / "validation" / "heldout",
        ]
    )
    for candidate in candidates:
        if (candidate / manifest_filename).is_file():
            return candidate, None
    return None, f"held-out manifest {manifest_filename} not found under {base}"


def load_heldout_split(heldout_dir, config):
    """Verify and load the held-out split. Any missing/tampered data -> unavailable."""
    heldout_cfg = config.get("splits", {}).get("heldout", {}) if isinstance(config, dict) else {}
    pinned_hash = heldout_cfg.get("pinned_manifest_hash")
    manifest_filename = heldout_cfg.get("manifest_filename", "manifest.p0.v1.json")
    manifest_id = heldout_cfg.get("manifest_id", "heldout.p0.v1")
    info = {
        "status": "unavailable",
        "reason": None,
        "pinned_manifest_hash": pinned_hash,
        "manifest_hash_actual": None,
        "manifest_id": manifest_id,
        "case_sets": [],
        "verification": {
            "manifest_hash": "not-checked",
            "case_sets": [],
        },
    }
    if not pinned_hash:
        info["reason"] = "validation config does not pin a held-out manifest hash"
        return info
    root, reason = resolve_heldout_root(heldout_dir, manifest_filename)
    if root is None:
        info["reason"] = reason
        return info
    manifest_path = root / manifest_filename
    try:
        manifest = load_json(manifest_path)
    except Exception as exc:  # noqa: BLE001
        info["reason"] = f"cannot parse held-out manifest: {exc}"
        return info
    actual_hash = compute_content_hash(manifest)
    info["manifest_hash_actual"] = actual_hash
    if manifest.get("content_hash") != actual_hash:
        info["verification"]["manifest_hash"] = "stale-own-hash"
        info["reason"] = (
            "held-out manifest own content_hash is stale "
            f"(recorded {manifest.get('content_hash')}, computed {actual_hash})"
        )
        return info
    if actual_hash != pinned_hash:
        info["verification"]["manifest_hash"] = "mismatch"
        info["reason"] = (
            f"held-out manifest hash mismatch: pinned {pinned_hash}, actual {actual_hash}"
        )
        return info
    if manifest.get("id") != manifest_id:
        info["verification"]["manifest_hash"] = "id-mismatch"
        info["reason"] = (
            f"held-out manifest id mismatch: expected {manifest_id}, got {manifest.get('id')}"
        )
        return info
    info["verification"]["manifest_hash"] = "ok"

    case_sets = []
    total_cases = 0
    for entry in manifest.get("case_sets", []):
        rel_path = entry.get("path")
        entry_info = {"path": rel_path, "status": "not-checked"}
        info["verification"]["case_sets"].append(entry_info)
        if not rel_path:
            entry_info["status"] = "missing-path"
            info["reason"] = "held-out manifest entry has no path"
            return info
        path = root / rel_path
        if not path.is_file():
            entry_info["status"] = "missing"
            info["reason"] = f"held-out case set missing: {rel_path}"
            return info
        try:
            doc = load_json(path)
        except Exception as exc:  # noqa: BLE001
            entry_info["status"] = "parse-error"
            info["reason"] = f"cannot parse held-out case set {rel_path}: {exc}"
            return info
        actual_case_hash = compute_content_hash(doc)
        if doc.get("content_hash") != actual_case_hash:
            entry_info["status"] = "stale-own-hash"
            info["reason"] = (
                f"held-out case set own content_hash is stale: {rel_path}"
            )
            return info
        if actual_case_hash != entry.get("content_hash"):
            entry_info["status"] = "mismatch"
            info["reason"] = (
                f"held-out case set hash mismatch for {rel_path}: "
                f"manifest {entry.get('content_hash')}, actual {actual_case_hash}"
            )
            return info
        if doc.get("split") != "heldout":
            entry_info["status"] = "wrong-split"
            info["reason"] = f"held-out case set {rel_path} does not declare split heldout"
            return info
        if doc.get("id") != entry.get("id"):
            entry_info["status"] = "id-mismatch"
            info["reason"] = f"held-out case set id mismatch for {rel_path}"
            return info
        entry_info["status"] = "ok"
        case_sets.append(doc)
        total_cases += len(doc.get("cases", []))
    expected_count = manifest.get("case_count")
    if expected_count != total_cases:
        info["reason"] = (
            f"held-out case count mismatch: manifest says {expected_count}, loaded {total_cases}"
        )
        return info
    info["case_sets"] = case_sets
    info["case_count"] = total_cases
    info["status"] = "available"
    info["reason"] = None
    return info


def materialize_case(case, root):
    for rel_path, content in case.get("files", {}).items():
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def run_case_twice(manifest, case):
    """Run one case twice on the same materialized tree; compare full results."""
    with tempfile.TemporaryDirectory(prefix="sf-validation-") as tmp:
        root = Path(tmp)
        materialize_case(case, root)
        config = case.get("evaluator_config")
        first = run_evaluator(
            manifest["id"],
            root,
            version=manifest["version"],
            config=config,
        )
        second = run_evaluator(
            manifest["id"],
            root,
            version=manifest["version"],
            config=config,
        )
        repeatable = json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
        return first, repeatable


def evaluate_case(manifest, case):
    result, repeatable = run_case_twice(manifest, case)
    actual = result.get("outcome")
    expected = case.get("expected_outcome")
    return {
        "case_id": case.get("id"),
        "category": case.get("category"),
        "expected_outcome": expected,
        "actual_outcome": actual,
        "expected_definition": case.get("expected_definition"),
        "actual_definition": result.get("handling", {}).get("criterion_definition"),
        "match": actual == expected,
        "repeatable": repeatable,
    }


def compute_metrics(records):
    total = len(records)
    expected_counts = Counter(r["expected_outcome"] for r in records)
    actual_counts = Counter(r["actual_outcome"] for r in records)
    category_counts = Counter(r["category"] for r in records)
    confusion = {}
    for record in records:
        expected = record["expected_outcome"]
        actual = record["actual_outcome"]
        confusion.setdefault(expected, {})
        confusion[expected][actual] = confusion[expected].get(actual, 0) + 1
    matches = sum(1 for r in records if r["match"])
    repeatable = sum(1 for r in records if r["repeatable"])
    false_positives = sum(
        1
        for r in records
        if r["actual_outcome"] == "failed" and r["expected_outcome"] != "failed"
    )
    false_negatives = sum(
        1
        for r in records
        if r["expected_outcome"] == "failed" and r["actual_outcome"] != "failed"
    )
    unexpected_unknown = sum(
        1
        for r in records
        if r["expected_outcome"] in ("passed", "failed")
        and r["actual_outcome"] in ("not-evaluated", "unavailable")
    )
    unknown_outcomes = sum(
        1 for r in records if r["actual_outcome"] in ("not-evaluated", "unavailable")
    )
    insufficient = sum(1 for r in records if r["actual_outcome"] == "not-evaluated")
    unavailable = sum(1 for r in records if r["actual_outcome"] == "unavailable")
    ambiguous_forced = sum(
        1
        for r in records
        if r["category"] == "ambiguous" and r["actual_outcome"] in ("passed", "failed")
    )
    out_forced = sum(
        1
        for r in records
        if r["category"] == "out-of-scope"
        and r["actual_outcome"] in ("passed", "failed")
    )
    out_mishandled = sum(
        1
        for r in records
        if r["category"] == "out-of-scope"
        and r["actual_outcome"] not in ("not-applicable", "unavailable")
    )
    by_category = {}
    for category in CATEGORIES:
        subset = [r for r in records if r["category"] == category]
        if not subset:
            continue
        cat_matches = sum(1 for r in subset if r["match"])
        by_category[category] = {
            "total": len(subset),
            "matches": cat_matches,
            "agreement": round(cat_matches / len(subset), 6),
            "outcomes": dict(Counter(r["actual_outcome"] for r in subset)),
            "expected_outcomes": dict(Counter(r["expected_outcome"] for r in subset)),
        }
    return {
        "total_cases": total,
        "category_counts": {c: category_counts.get(c, 0) for c in CATEGORIES},
        "expected_outcome_counts": {o: expected_counts.get(o, 0) for o in OUTCOMES},
        "actual_outcome_counts": {o: actual_counts.get(o, 0) for o in OUTCOMES},
        "confusion_matrix": confusion,
        "matches": matches,
        "mismatches": total - matches,
        "agreement": round(matches / total, 6) if total else None,
        "accuracy": round(matches / total, 6) if total else None,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "unknown_outcomes": unknown_outcomes,
        "insufficient_evidence_outcomes": insufficient,
        "unavailable_outcomes": unavailable,
        "unexpected_unknown_outcomes": unexpected_unknown,
        "ambiguous_forced_verdicts": ambiguous_forced,
        "out_of_scope_forced_verdicts": out_forced,
        "out_of_scope_mishandled": out_mishandled,
        "repeatability": {
            "checked": total,
            "repeatable": repeatable,
            "rate": round(repeatable / total, 6) if total else None,
        },
        "agreement_by_category": by_category,
    }


def collect_limitations(manifest):
    limitations = []
    for item in manifest.get("outputs", {}).get("limitations", {}).get("known_limitations", []):
        if item not in limitations:
            limitations.append(item)
    try:
        criterion = load_criterion(
            manifest["criterion"]["ref"], manifest["criterion"]["version"]
        )
    except ManifestError:
        criterion = None
    if criterion:
        for item in criterion.get("limitations", []):
            if item not in limitations:
                limitations.append(item)
    return limitations


def evaluate_split(split_name, case_sets, manifests, include_case_details):
    """Evaluate all evaluator/case-set pairs in a split."""
    sets_by_criterion = {}
    for doc in case_sets:
        key = (doc["criterion"]["ref"], doc["criterion"]["version"])
        sets_by_criterion.setdefault(key, []).append(doc)
    by_evaluator = {}
    all_records = []
    case_details = []
    errors = []
    for _path, manifest in manifests:
        key = (manifest["criterion"]["ref"], manifest["criterion"]["version"])
        docs = sets_by_criterion.get(key, [])
        evaluator_id = manifest["id"]
        if not docs:
            errors.append(
                f"{split_name}: no labeled case set for {key[0]}@{key[1]} (evaluator {evaluator_id})"
            )
            by_evaluator[evaluator_id] = {
                "criterion": artifact_ref_from_manifest(manifest, "criterion"),
                "evaluator": {
                    "ref": manifest["id"],
                    "version": manifest["version"],
                    "content_hash": manifest["content_hash"],
                },
                "status": "unavailable",
                "reason": "no labeled case set for criterion",
                "metrics": None,
            }
            continue
        records = []
        for doc in docs:
            for case in doc.get("cases", []):
                try:
                    record = evaluate_case(manifest, case)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{evaluator_id} / {case.get('id')}: {exc}")
                    record = {
                        "case_id": case.get("id"),
                        "category": case.get("category"),
                        "expected_outcome": case.get("expected_outcome"),
                        "actual_outcome": "unavailable",
                        "expected_definition": case.get("expected_definition"),
                        "actual_definition": "unavailable",
                        "match": case.get("expected_outcome") == "unavailable",
                        "repeatable": False,
                        "error": str(exc),
                    }
                records.append(record)
                if include_case_details:
                    case_details.append(dict(record, evaluator_id=evaluator_id))
        metrics = compute_metrics(records)
        by_evaluator[evaluator_id] = {
            "criterion": {
                "ref": manifest["criterion"]["ref"],
                "version": manifest["criterion"]["version"],
                "content_hash": manifest["criterion"]["content_hash"],
            },
            "evaluator": {
                "ref": manifest["id"],
                "version": manifest["version"],
                "content_hash": manifest["content_hash"],
            },
            "status": "evaluated",
            "metrics": metrics,
            "limitations": collect_limitations(manifest),
        }
        all_records.extend(records)
    result = {
        "status": "available",
        "case_count": len(all_records),
        "by_evaluator": by_evaluator,
        "overall": compute_metrics(all_records) if all_records else None,
    }
    if errors:
        result["errors"] = errors
    if include_case_details:
        result["case_results"] = case_details
    return result, all_records


def artifact_ref_from_manifest(manifest, field):
    if field == "criterion":
        return dict(manifest["criterion"])
    return {
        "ref": manifest["id"],
        "version": manifest["version"],
        "content_hash": manifest["content_hash"],
    }


def get_metric(metrics, dotted):
    value = metrics
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def evaluate_thresholds(metrics, threshold_set, status="available", reason=None):
    if status != "available" or metrics is None:
        return {
            "status": "unavailable",
            "passed": False,
            "reason": reason or "metrics unavailable",
            "checks": [],
        }
    checks = []
    passed = True
    for key, metric_path, operator in THRESHOLD_SPECS:
        if key not in threshold_set:
            continue
        threshold = threshold_set[key]
        observed = get_metric(metrics, metric_path)
        if observed is None:
            ok = False
        elif operator == ">=":
            ok = observed >= threshold
        else:
            ok = observed <= threshold
        if not ok:
            passed = False
        checks.append(
            {
                "metric": metric_path,
                "threshold_name": key,
                "operator": operator,
                "threshold": threshold,
                "observed": observed,
                "passed": ok,
            }
        )
    return {"status": "evaluated", "passed": passed, "checks": checks}


def select_config_manifests(config):
    """Select the exact evaluator versions pinned by a validation config.

    Falls back to active approved evaluators only when the config does not pin
    an evaluator list. Config-pinned selection keeps dimension-scoped configs
    (P0 code-quality, P1 evolvability, P1 reuse) reproducible as more approved
    evaluators become active.
    """
    entries = config.get("evaluators") if isinstance(config, dict) else None
    if not entries:
        return active_evaluator_manifests()
    selected = []
    for entry in entries:
        ref = entry.get("ref")
        version = entry.get("version")
        doc = load_evaluator_manifest(ref, version)
        if doc.get("content_hash") != entry.get("content_hash"):
            raise ManifestError(
                f"config-pinned evaluator hash mismatch for {ref}@{version}: "
                f"config {entry.get('content_hash')}, artifact {doc.get('content_hash')}"
            )
        selected.append((None, doc))
    return selected


def run_validation(
    config,
    cases_dir,
    heldout_dir,
    report_id="report.p0.baseline",
    report_version="0.1.0",
    manifests=None,
    ticket="#21",
):
    if manifests is None:
        manifests = select_config_manifests(config)
    seen_ids = set()
    for _path, manifest in manifests:
        if manifest["id"] in seen_ids:
            raise ValueError(
                f"duplicate evaluator id in selected manifest set: {manifest['id']}"
            )
        seen_ids.add(manifest["id"])
    public_sets, public_errors = load_public_case_sets(cases_dir, config)
    public_split, public_records = evaluate_split(
        "public", public_sets, manifests, include_case_details=True
    )
    if public_errors:
        public_split["errors"] = public_errors
    heldout_info = load_heldout_split(heldout_dir, config)
    if heldout_info["status"] == "available":
        heldout_split, heldout_records = evaluate_split(
            "heldout", heldout_info["case_sets"], manifests, include_case_details=False
        )
        heldout_split["pinned_manifest_hash"] = heldout_info["pinned_manifest_hash"]
        heldout_split["manifest_hash_actual"] = heldout_info["manifest_hash_actual"]
        heldout_split["manifest_id"] = heldout_info["manifest_id"]
        heldout_split["verification"] = heldout_info["verification"]
    else:
        heldout_split = {
            "status": "unavailable",
            "reason": heldout_info["reason"],
            "pinned_manifest_hash": heldout_info["pinned_manifest_hash"],
            "manifest_hash_actual": heldout_info["manifest_hash_actual"],
            "manifest_id": heldout_info["manifest_id"],
            "verification": heldout_info["verification"],
            "case_count": 0,
            "by_evaluator": {},
            "overall": None,
        }
        heldout_records = []

    combined_records = public_records + heldout_records
    overall_metrics = compute_metrics(combined_records) if combined_records else None
    overall_status = "available" if heldout_info["status"] == "available" else "partial"

    thresholds_cfg = config.get("thresholds", {})
    heldout_required = bool(
        config.get("splits", {}).get("heldout", {}).get("required", True)
    )
    public_threshold = evaluate_thresholds(
        public_split["overall"], thresholds_cfg.get("public", {})
    )
    if heldout_info["status"] == "available":
        heldout_threshold = evaluate_thresholds(
            heldout_split["overall"], thresholds_cfg.get("heldout", {})
        )
    else:
        heldout_threshold = evaluate_thresholds(
            None,
            thresholds_cfg.get("heldout", {}),
            status="unavailable",
            reason=heldout_info["reason"],
        )
    if heldout_required and heldout_info["status"] != "available":
        overall_threshold = evaluate_thresholds(
            None,
            thresholds_cfg.get("overall", {}),
            status="unavailable",
            reason="held-out split is required and unavailable; overall acceptance cannot pass",
        )
    else:
        overall_threshold = evaluate_thresholds(
            overall_metrics, thresholds_cfg.get("overall", {})
        )
    all_required_passed = bool(public_threshold["passed"] and overall_threshold["passed"])
    if heldout_required:
        all_required_passed = all_required_passed and bool(heldout_threshold["passed"])

    config_ref = {
        "ref": config["id"],
        "version": config["version"],
        "content_hash": config.get("content_hash")
        if isinstance(config.get("content_hash"), str)
        and config.get("content_hash", "").startswith("sha256:")
        else compute_content_hash(config),
    }
    if overall_status == "available":
        report_status = "completed" if all_required_passed else "failed"
    else:
        report_status = "partial"
    report = {
        "kind": "validation-report",
        "schema_version": "1.0",
        "id": report_id,
        "version": report_version,
        "status": report_status,
        "ticket": ticket,
        "config": config_ref,
        "criteria": [
            {
                "ref": manifest["criterion"]["ref"],
                "version": manifest["criterion"]["version"],
                "content_hash": manifest["criterion"]["content_hash"],
            }
            for _path, manifest in manifests
        ],
        "evaluators": [
            {
                "ref": manifest["id"],
                "version": manifest["version"],
                "content_hash": manifest["content_hash"],
            }
            for _path, manifest in manifests
        ],
        "splits": {
            "public": public_split,
            "heldout": heldout_split,
        },
        "overall": {
            "status": overall_status,
            "metrics": overall_metrics,
            "note": (
                "Combined public and held-out metrics."
                if overall_status == "available"
                else "Held-out split unavailable; overall metrics cover public cases only and overall acceptance cannot pass."
            ),
        },
        "threshold_results": {
            "change_control": thresholds_cfg.get("change_control", "approval-required"),
            "require_heldout": heldout_required,
            "public": public_threshold,
            "heldout": heldout_threshold,
            "overall": overall_threshold,
            "all_required_passed": all_required_passed,
        },
        "limitations": list(GLOBAL_LIMITATIONS),
        "content_hash": "",
    }
    return report


def format_text(report):
    lines = []
    lines.append(
        f"Validation report {report['id']}@{report['version']} status={report['status']}"
    )
    lines.append(f"Ticket: {report['ticket']}")
    for split_name in ("public", "heldout"):
        split = report["splits"][split_name]
        lines.append("")
        lines.append(f"== {split_name.upper()} split: {split['status']} ==")
        if split["status"] != "available":
            lines.append(f"  reason: {split.get('reason')}")
            lines.append(
                f"  pinned_manifest_hash: {split.get('pinned_manifest_hash')}"
            )
            lines.append(
                f"  manifest_hash_actual: {split.get('manifest_hash_actual')}"
            )
            continue
        lines.append(
            f"  cases={split['case_count']} pinned_manifest_hash={split.get('pinned_manifest_hash', 'n/a')}"
        )
        for evaluator_id, entry in sorted(split["by_evaluator"].items()):
            metrics = entry.get("metrics")
            if not metrics:
                lines.append(f"  - {evaluator_id}: {entry.get('status')} ({entry.get('reason')})")
                continue
            lines.append(
                f"  - {evaluator_id}: cases={metrics['total_cases']} "
                f"agreement={metrics['agreement']} "
                f"FP={metrics['false_positives']} FN={metrics['false_negatives']} "
                f"unknown={metrics['unknown_outcomes']} "
                f"repeatability={metrics['repeatability']['rate']}"
            )
        overall = split.get("overall")
        if overall:
            lines.append(
                f"  OVERALL {split_name}: cases={overall['total_cases']} "
                f"agreement={overall['agreement']} "
                f"FP={overall['false_positives']} FN={overall['false_negatives']} "
                f"unknown={overall['unknown_outcomes']} "
                f"ambiguous_forced={overall['ambiguous_forced_verdicts']} "
                f"out_of_scope_forced={overall['out_of_scope_forced_verdicts']} "
                f"repeatability={overall['repeatability']['rate']}"
            )
    lines.append("")
    lines.append("== OVERALL ==")
    overall = report["overall"]["metrics"]
    lines.append(f"  status={report['overall']['status']}")
    if overall:
        lines.append(
            f"  cases={overall['total_cases']} agreement={overall['agreement']} "
            f"FP={overall['false_positives']} FN={overall['false_negatives']} "
            f"unknown={overall['unknown_outcomes']} "
            f"repeatability={overall['repeatability']['rate']}"
        )
    lines.append("")
    lines.append("== THRESHOLDS ==")
    tr = report["threshold_results"]
    lines.append(f"  change_control={tr['change_control']} require_heldout={tr['require_heldout']}")
    for split_name in ("public", "heldout", "overall"):
        result = tr[split_name]
        lines.append(f"  {split_name}: status={result['status']} passed={result['passed']}")
        for check in result.get("checks", []):
            mark = "OK" if check["passed"] else "FAIL"
            lines.append(
                f"    [{mark}] {check['threshold_name']} {check['operator']} "
                f"{check['threshold']} (observed {check['observed']})"
            )
    lines.append(f"  all_required_passed={tr['all_required_passed']}")
    lines.append("")
    lines.append("== LIMITATIONS ==")
    for item in report["limitations"]:
        lines.append(f"  - {item}")
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="validate_evaluators",
        description="Validate candidate evaluators against independently labeled cases (Python 3 stdlib).",
    )
    parser.add_argument(
        "--config",
        default="framework/validation/config.p0.json",
        help="validation config artifact (default: framework/validation/config.p0.json)",
    )
    parser.add_argument(
        "--cases-dir",
        default="framework/validation/cases",
        help="public labeled case sets directory (default: framework/validation/cases)",
    )
    parser.add_argument(
        "--heldout-dir",
        default=None,
        help="held-out checkout/directory containing the pinned manifest (optional; missing/tampered -> unavailable)",
    )
    parser.add_argument(
        "--report-out",
        default=None,
        help="write the machine-readable validation report JSON to this path",
    )
    parser.add_argument(
        "--report-id", default="report.p0.baseline", help="report artifact id"
    )
    parser.add_argument(
        "--report-version", default="0.1.0", help="report artifact version"
    )
    parser.add_argument(
        "--ticket", default="#21", help="ticket reference recorded in the report"
    )
    parser.add_argument(
        "--evaluators",
        default=None,
        help=(
            "comma-separated evaluator id@version selection; defaults to active "
            "approved evaluators (highest approved version per id)"
        ),
    )
    parser.add_argument("--format", choices=["json", "text"], default="json")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path = resolve_path(args.config, "framework/validation/config.p0.json")
    cases_dir = resolve_path(args.cases_dir, "framework/validation/cases")
    heldout_dir = resolve_path(args.heldout_dir) if args.heldout_dir else None
    if not config_path.is_file():
        print(f"error: config not found: {config_path}", file=sys.stderr)
        return 1
    config = load_json(config_path)
    manifests = None
    if args.evaluators:
        manifests = []
        for spec in args.evaluators.split(","):
            spec = spec.strip()
            if not spec:
                continue
            if "@" not in spec:
                print(f"error: evaluator selection must be id@version: {spec}", file=sys.stderr)
                return 2
            evaluator_id, version = spec.split("@", 1)
            try:
                doc = load_evaluator_manifest(evaluator_id, version)
            except ManifestError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            manifests.append((None, doc))
    report = run_validation(
        config,
        cases_dir,
        heldout_dir,
        report_id=args.report_id,
        report_version=args.report_version,
        manifests=manifests,
        ticket=args.ticket,
    )
    if args.report_out:
        out_path = Path(args.report_out)
        if not out_path.is_absolute():
            out_path = (REPO_ROOT / out_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    if args.format == "text":
        print(format_text(report))
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
