"""Reference evaluators for P1 performance-efficiency criteria.

All three evaluators read one machine-readable measurement record at
``performance/measurements.json`` in the pinned target tree. The record format
is a project convention documented in docs/dimensions/performance.md; it is
language-neutral JSON, so the evaluators are not limited to Python source
languages, though the reference runtime still pins the target revision through
the shared TargetTree contract.

Evaluators:
  - evaluator.performance.measurement.reproducible-baseline.record (deterministic)
  - evaluator.performance.bottleneck.resource-constraint.rubric (semantic)
  - evaluator.performance.efficiency.unit-resource-cost.record (deterministic)

No verdict is manufactured when the record is malformed, lacks a claim, or is
too noisy or ambiguous: those cases route to not-evaluated (or not-applicable
when no claim exists).
"""

import json
import math
import statistics
from pathlib import Path

from ..contract import evidence_item
from .base import Evaluator
from .common import reproduce_command

RECORD_REL_PATH = "performance/measurements.json"
NON_COMPARATIVE_CLAIMS = {"none", "exploratory", "not-applicable", "no-claim"}
COMPARATIVE_CLAIMS = {"improvement", "regression", "comparison", "comparative", "change"}
IMPROVEMENT_CLAIMS = {"improvement"}
COMPARABILITY_FIELDS = ("hardware", "config", "workload", "warmup_runs")


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _record_path(target):
    root = Path(target.target)
    if root.is_file():
        root = root.parent
    return root / RECORD_REL_PATH


def _load_record(target):
    path = _record_path(target)
    if not path.is_file():
        return None, None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return path, {"error": str(exc)}
    if not isinstance(doc, dict):
        return path, {"error": "measurement record root is not a JSON object"}
    return path, doc


def _claim_type(record):
    claim = record.get("claim")
    if not isinstance(claim, dict):
        return None
    value = claim.get("type")
    if not isinstance(value, str):
        return None
    return value.strip().lower()


def _samples(record, side, metric_name):
    measurements = record.get("measurements")
    if not isinstance(measurements, dict):
        return None
    block = measurements.get(side)
    if not isinstance(block, dict):
        return None
    values = block.get(metric_name)
    if not isinstance(values, list) or not values:
        return None
    if not all(_is_number(item) for item in values):
        return None
    return [float(item) for item in values]


def _stats(values):
    minimum = min(values)
    maximum = max(values)
    median = statistics.median(values)
    spread = maximum - minimum
    ratio = spread / median if median else float("inf")
    return {
        "min": minimum,
        "max": maximum,
        "median": median,
        "spread": spread,
        "relative_spread": ratio,
    }


def _quantitative_evidence_count(items):
    if not isinstance(items, list):
        return 0
    count = 0
    for item in items:
        if isinstance(item, dict):
            observed = item.get("observed", item.get("value"))
            unit = item.get("unit")
            metric = item.get("metric", item.get("name"))
            if _is_number(observed) and _nonempty_str(unit) and _nonempty_str(metric):
                count += 1
        elif isinstance(item, str) and any(ch.isdigit() for ch in item):
            count += 1
    return count


class _PerformanceRecordEvaluator(Evaluator):
    """Shared loading/result helpers for measurement-record evaluators."""

    def _limitations(self, criterion, manifest):
        merged = super()._limitations(criterion, manifest)
        for item in (
            "Performance evidence is read from performance/measurements.json at the pinned revision; a missing or malformed record is reported as not-applicable or not-evaluated, never forced to pass/fail.",
        ):
            if item not in merged:
                merged.append(item)
        return merged

    def _scope(self, target, record_rel):
        paths = [record_rel] if record_rel else []
        return target.scope(
            description=(
                "Performance measurement record at the pinned revision; "
                "language-neutral JSON evidence."
            ),
            paths=paths,
            excluded=[
                "unmeasured source code changes",
                "claims without a machine-readable record",
                "documentation and configuration files",
            ],
        )

    def _missing_threshold_result(self, criterion, manifest, target, reproduce, missing):
        evidence = [
            evidence_item(
                "source-location",
                RECORD_REL_PATH,
                "Approved criterion does not define required threshold parameter(s): "
                + ", ".join(missing)
                + "; refusing to hardcode thresholds.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="unavailable",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
        )

    def _no_record_result(self, criterion, manifest, target, reproduce):
        evidence = [
            evidence_item(
                "judgment",
                RECORD_REL_PATH,
                "No performance measurement record found at the pinned revision; "
                "the criterion does not apply because no performance claim or record exists.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, None),
        )

    def _malformed_result(self, criterion, manifest, target, reproduce, error):
        evidence = [
            evidence_item(
                "judgment",
                RECORD_REL_PATH,
                f"Measurement record could not be interpreted: {error}; no verdict is forced.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="insufficient_evidence",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
            ambiguous=True,
        )

    def _claim_none_result(self, criterion, manifest, target, reproduce, claim_type):
        evidence = [
            evidence_item(
                "judgment",
                RECORD_REL_PATH,
                f"Measurement record declares claim type {claim_type!r}; no applicable claim to evaluate.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
        )


class PerformanceReproducibleBaselineEvaluator(_PerformanceRecordEvaluator):
    id = "evaluator.performance.measurement.reproducible-baseline.record"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        path, record = _load_record(target)
        if record is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if "error" in record:
            return self._malformed_result(
                criterion, manifest, target, reproduce, record["error"]
            )

        required = {
            "min_repeat_runs_per_side": _threshold(criterion, "min_repeat_runs_per_side"),
            "max_relative_spread": _threshold(criterion, "max_relative_spread"),
            "require_comparable_conditions": _threshold(
                criterion, "require_comparable_conditions"
            ),
            "require_measurement_overhead": _threshold(
                criterion, "require_measurement_overhead"
            ),
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            return self._missing_threshold_result(
                criterion, manifest, target, reproduce, missing
            )

        claim_type = _claim_type(record)
        if claim_type in NON_COMPARATIVE_CLAIMS:
            return self._claim_none_result(
                criterion, manifest, target, reproduce, claim_type
            )
        if claim_type is None:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Measurement record is present but does not declare a claim type; "
                    "no comparative claim can be confirmed or rejected.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )
        if claim_type not in COMPARATIVE_CLAIMS:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    f"Unrecognized claim type {claim_type!r}; cannot determine applicability.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )

        claim = record.get("claim") if isinstance(record.get("claim"), dict) else {}
        subject = record.get("subject") if isinstance(record.get("subject"), dict) else {}
        uvm = subject.get("user_visible_metric") if isinstance(subject.get("user_visible_metric"), dict) else {}
        metric_name = claim.get("metric") or uvm.get("name")
        issues = []
        if not _nonempty_str(claim.get("baseline_revision")):
            issues.append("claim.baseline_revision is missing")
        if not _nonempty_str(claim.get("candidate_revision")):
            issues.append("claim.candidate_revision is missing")
        if not _nonempty_str(metric_name):
            issues.append("primary metric name is missing")

        conditions = record.get("conditions")
        if not isinstance(conditions, dict):
            issues.append("conditions block is missing")
        else:
            base_cond = conditions.get("baseline")
            cand_cond = conditions.get("candidate")
            if not isinstance(base_cond, dict) or not isinstance(cand_cond, dict):
                issues.append("baseline/candidate conditions are missing")
            elif required["require_comparable_conditions"]:
                for field in COMPARABILITY_FIELDS:
                    if base_cond.get(field) is None or cand_cond.get(field) is None:
                        issues.append(f"conditions.{field} is missing for baseline or candidate")
                    elif base_cond.get(field) != cand_cond.get(field):
                        issues.append(
                            f"conditions.{field} differs between baseline "
                            f"({base_cond.get(field)!r}) and candidate ({cand_cond.get(field)!r})"
                        )

        min_repeats = required["min_repeat_runs_per_side"]
        max_spread = required["max_relative_spread"]
        noisy = []
        stats_evidence = []
        if _nonempty_str(metric_name):
            for side in ("baseline", "candidate"):
                values = _samples(record, side, metric_name)
                if values is None:
                    issues.append(
                        f"measurements.{side}.{metric_name} is missing or not a numeric sample list"
                    )
                    continue
                if len(values) < min_repeats:
                    issues.append(
                        f"measurements.{side}.{metric_name} has {len(values)} repeat(s), "
                        f"below approved minimum {min_repeats}"
                    )
                stats = _stats(values)
                variability = record.get("variability")
                reported = (
                    variability.get(side)
                    if isinstance(variability, dict) and isinstance(variability.get(side), dict)
                    else None
                )
                if reported is None:
                    issues.append(f"variability.{side} is missing")
                else:
                    for key in ("min", "max", "median"):
                        expected = stats[key]
                        actual = reported.get(key)
                        if not _is_number(actual):
                            issues.append(f"variability.{side}.{key} is missing or not numeric")
                        elif abs(float(actual) - expected) > max(1e-6, abs(expected) * 1e-6):
                            issues.append(
                                f"variability.{side}.{key}={actual!r} is inconsistent with "
                                f"samples (computed {expected!r})"
                            )
                if stats["relative_spread"] > float(max_spread):
                    noisy.append(
                        f"{side} relative spread {stats['relative_spread']:.4f} exceeds "
                        f"approved limit {max_spread}"
                    )
                stats_evidence.append(
                    evidence_item(
                        "metric",
                        f"{RECORD_REL_PATH}#measurements.{side}.{metric_name}",
                        f"{side} {metric_name}: repeats={len(values)} min={stats['min']:.4f} "
                        f"median={stats['median']:.4f} max={stats['max']:.4f} "
                        f"relative_spread={stats['relative_spread']:.4f}",
                        reproduce,
                    )
                )

        if required["require_measurement_overhead"]:
            overhead = record.get("measurement_overhead")
            if not isinstance(overhead, dict):
                issues.append("measurement_overhead block is missing")
            else:
                if not _nonempty_str(overhead.get("method")):
                    issues.append("measurement_overhead.method is missing")
                if not _is_number(overhead.get("estimated_overhead_ms")):
                    issues.append(
                        "measurement_overhead.estimated_overhead_ms is missing or not numeric"
                    )

        if noisy:
            evidence = stats_evidence + [
                evidence_item(
                    "metric",
                    f"{RECORD_REL_PATH}#variability",
                    "Variability is too high to establish a claim: " + "; ".join(noisy),
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )

        if issues:
            evidence = stats_evidence + [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Comparative claim is not supported by a reproducible baseline: "
                    + "; ".join(issues),
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
            )

        evidence = stats_evidence + [
            evidence_item(
                "judgment",
                f"{RECORD_REL_PATH}#conditions",
                "Baseline and candidate conditions match on hardware, config, workload, "
                "and warmup_runs; repeat runs meet the approved minimum; variability is "
                "consistent with samples and within the spread limit; measurement "
                "overhead is recorded with its method.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
        )


class PerformanceBottleneckEvaluator(_PerformanceRecordEvaluator):
    id = "evaluator.performance.bottleneck.resource-constraint.rubric"
    kind = "semantic"

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        _path, record = _load_record(target)
        if record is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if "error" in record:
            return self._malformed_result(
                criterion, manifest, target, reproduce, record["error"]
            )

        required = {
            "min_bottleneck_evidence_items": _threshold(
                criterion, "min_bottleneck_evidence_items"
            ),
            "require_tradeoffs": _threshold(criterion, "require_tradeoffs"),
            "require_correctness_checks": _threshold(
                criterion, "require_correctness_checks"
            ),
            "max_failed_correctness_checks": _threshold(
                criterion, "max_failed_correctness_checks"
            ),
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            return self._missing_threshold_result(
                criterion, manifest, target, reproduce, missing
            )

        claim_type = _claim_type(record)
        if claim_type in NON_COMPARATIVE_CLAIMS or claim_type in ("regression",):
            return self._claim_none_result(
                criterion, manifest, target, reproduce, claim_type
            )
        if claim_type is None:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Measurement record is present but does not declare a claim type; "
                    "improvement attribution cannot be confirmed.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )
        if claim_type not in IMPROVEMENT_CLAIMS:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    f"Claim type {claim_type!r} is not an improvement claim; bottleneck attribution does not apply.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
            )

        claim = record.get("claim") if isinstance(record.get("claim"), dict) else {}
        bottleneck = record.get("bottleneck")
        issues = []
        ambiguous = []
        evidence = []
        if not isinstance(bottleneck, dict):
            issues.append("bottleneck block is missing")
            bottleneck = {}
        resource = bottleneck.get("resource")
        bottleneck_evidence = bottleneck.get("evidence")
        if not _nonempty_str(resource):
            issues.append("bottleneck.resource is missing")
        quantitative = _quantitative_evidence_count(bottleneck_evidence)
        if not isinstance(bottleneck_evidence, list) or not bottleneck_evidence:
            issues.append("bottleneck.evidence is missing")
        elif quantitative < int(required["min_bottleneck_evidence_items"]):
            ambiguous.append(
                "bottleneck.evidence is qualitative only (no quantitative observation "
                "with metric, numeric value, and unit)"
            )
        addressed_by = bottleneck.get("addressed_by")
        if not _nonempty_str(addressed_by):
            issues.append("bottleneck.addressed_by is missing")
        bottleneck_metric = bottleneck.get("user_visible_metric")
        claim_metric = claim.get("metric")
        if not _nonempty_str(bottleneck_metric):
            issues.append("bottleneck.user_visible_metric is missing")
        elif _nonempty_str(claim_metric) and bottleneck_metric != claim_metric:
            issues.append(
                f"bottleneck.user_visible_metric {bottleneck_metric!r} does not match "
                f"claim.metric {claim_metric!r}"
            )

        trade_offs = record.get("trade_offs")
        if required["require_tradeoffs"] and (
            not isinstance(trade_offs, list) or not trade_offs
        ):
            issues.append("trade_offs are missing or empty")

        correctness = record.get("correctness")
        checks = correctness.get("checks") if isinstance(correctness, dict) else None
        failed_checks = []
        unknown_checks = []
        if required["require_correctness_checks"] and (
            not isinstance(checks, list) or not checks
        ):
            issues.append("correctness.checks are missing or empty")
        elif isinstance(checks, list):
            for check in checks:
                if isinstance(check, dict):
                    name = check.get("name") or check.get("check") or "unnamed-check"
                    outcome = check.get("passed")
                    if outcome is True:
                        continue
                    if outcome is False:
                        failed_checks.append(name)
                    else:
                        unknown_checks.append(name)
                elif isinstance(check, str):
                    unknown_checks.append(check)
                else:
                    unknown_checks.append("unnamed-check")
        if len(failed_checks) > int(required["max_failed_correctness_checks"]):
            issues.append(
                "correctness/reliability check(s) failed: " + ", ".join(failed_checks)
            )
        if unknown_checks and not failed_checks:
            ambiguous.append(
                "correctness/reliability check outcome(s) unknown: "
                + ", ".join(unknown_checks)
            )

        if isinstance(bottleneck, dict) and bottleneck:
            evidence.append(
                evidence_item(
                    "judgment",
                    f"{RECORD_REL_PATH}#bottleneck",
                    f"bottleneck resource={resource!r}; quantitative_evidence_items="
                    f"{quantitative}; addressed_by={addressed_by!r}; "
                    f"user_visible_metric={bottleneck_metric!r}",
                    reproduce,
                )
            )
        if isinstance(trade_offs, list):
            evidence.append(
                evidence_item(
                    "judgment",
                    f"{RECORD_REL_PATH}#trade_offs",
                    f"reported trade-offs: {len(trade_offs)}",
                    reproduce,
                )
            )
        if isinstance(checks, list):
            evidence.append(
                evidence_item(
                    "judgment",
                    f"{RECORD_REL_PATH}#correctness",
                    f"correctness checks: total={len(checks)} failed={len(failed_checks)} "
                    f"unknown={len(unknown_checks)}",
                    reproduce,
                )
            )

        if issues:
            evidence.append(
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Improvement claim is not anchored in a verified bottleneck: "
                    + "; ".join(issues),
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
            )
        if ambiguous:
            evidence.append(
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Bottleneck attribution is insufficient: " + "; ".join(ambiguous),
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )

        evidence.append(
            evidence_item(
                "judgment",
                f"{RECORD_REL_PATH}#bottleneck",
                "Improvement claim names a quantified bottleneck/resource constraint, "
                "links the change to the user-visible metric, reports trade-offs, and "
                "records passing correctness/reliability checks.",
                reproduce,
            )
        )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
        )


class PerformanceUnitResourceCostEvaluator(_PerformanceRecordEvaluator):
    id = "evaluator.performance.efficiency.unit-resource-cost.record"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        _path, record = _load_record(target)
        if record is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if "error" in record:
            return self._malformed_result(
                criterion, manifest, target, reproduce, record["error"]
            )

        required = {
            "require_user_visible_metric": _threshold(
                criterion, "require_user_visible_metric"
            ),
            "require_workload_units": _threshold(criterion, "require_workload_units"),
            "require_proxy_label": _threshold(criterion, "require_proxy_label"),
            "max_proxy_only_claims": _threshold(criterion, "max_proxy_only_claims"),
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            return self._missing_threshold_result(
                criterion, manifest, target, reproduce, missing
            )

        claim_type = _claim_type(record)
        if claim_type in NON_COMPARATIVE_CLAIMS:
            return self._claim_none_result(
                criterion, manifest, target, reproduce, claim_type
            )
        if claim_type is None:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Measurement record is present but does not declare a claim type; "
                    "efficiency claim basis cannot be confirmed.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )
        if claim_type not in COMPARATIVE_CLAIMS:
            evidence = [
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    f"Unrecognized claim type {claim_type!r}; cannot determine applicability.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )

        claim = record.get("claim") if isinstance(record.get("claim"), dict) else {}
        subject = record.get("subject") if isinstance(record.get("subject"), dict) else {}
        uvm = subject.get("user_visible_metric")
        if not isinstance(uvm, dict):
            uvm = {}
        workload = subject.get("workload")
        if not isinstance(workload, dict):
            workload = {}
        proxy_metrics = record.get("proxy_metrics")
        issues = []
        ambiguous = []
        evidence = []

        proxy_only = False
        if not uvm:
            if isinstance(proxy_metrics, list) and proxy_metrics:
                issues.append(
                    "no user-visible metric is recorded while proxy metrics are present "
                    "(proxy-only efficiency claim)"
                )
                proxy_only = True
            else:
                issues.append("subject.user_visible_metric is missing")
        else:
            if required["require_user_visible_metric"] and uvm.get("kind") != "user-visible":
                issues.append(
                    f"subject.user_visible_metric.kind is {uvm.get('kind')!r}, expected 'user-visible'"
                )
                proxy_only = True
            if not _nonempty_str(uvm.get("name")):
                issues.append("subject.user_visible_metric.name is missing")
            if not _nonempty_str(uvm.get("unit")):
                issues.append("subject.user_visible_metric.unit is missing")

        workload_units = workload.get("units")
        if required["require_workload_units"]:
            if not _is_number(workload_units) or workload_units <= 0:
                issues.append(
                    "subject.workload.units is missing or not a positive number"
                )
        if not _nonempty_str(subject.get("resource_constraint")):
            issues.append("subject.resource_constraint is missing")

        claim_metric = claim.get("metric")
        uvm_name = uvm.get("name") if isinstance(uvm, dict) else None
        proxy_names = set()
        if isinstance(proxy_metrics, list):
            for index, proxy in enumerate(proxy_metrics):
                if not isinstance(proxy, dict):
                    issues.append(f"proxy_metrics[{index}] is not an object")
                    continue
                pname = proxy.get("name")
                if _nonempty_str(pname):
                    proxy_names.add(pname)
                if required["require_proxy_label"] and proxy.get("kind") != "proxy":
                    issues.append(
                        f"proxy_metrics[{index}] ({pname!r}) is not labeled kind='proxy'"
                    )
                if not _nonempty_str(proxy.get("note")):
                    issues.append(
                        f"proxy_metrics[{index}] ({pname!r}) lacks a diagnostic note"
                    )
        elif proxy_metrics is not None:
            issues.append("proxy_metrics must be a list when present")

        if not _nonempty_str(claim_metric):
            if not proxy_only:
                ambiguous.append("claim.metric is missing, so the claim basis is ambiguous")
        elif _nonempty_str(uvm_name):
            if claim_metric in proxy_names and claim_metric != uvm_name:
                issues.append(
                    f"claim.metric {claim_metric!r} is a proxy metric, not the "
                    f"user-visible metric {uvm_name!r} (proxy-only claim)"
                )
                proxy_only = True
            elif claim_metric != uvm_name:
                issues.append(
                    f"claim.metric {claim_metric!r} does not match user-visible metric {uvm_name!r}"
                )

        if _nonempty_str(uvm_name) and not proxy_only:
            for side in ("baseline", "candidate"):
                values = _samples(record, side, uvm_name)
                if values is None:
                    issues.append(
                        f"measurements.{side}.{uvm_name} is missing or not a numeric sample list"
                    )

        evidence.append(
            evidence_item(
                "metric",
                f"{RECORD_REL_PATH}#subject",
                f"primary metric={uvm_name!r} kind={uvm.get('kind')!r} unit={uvm.get('unit')!r}; "
                f"workload_units={workload_units!r}; "
                f"resource_constraint={subject.get('resource_constraint')!r}; "
                f"claim.metric={claim_metric!r}; proxy_metrics={sorted(proxy_names)}",
                reproduce,
            )
        )
        if isinstance(proxy_metrics, list):
            evidence.append(
                evidence_item(
                    "judgment",
                    f"{RECORD_REL_PATH}#proxy_metrics",
                    f"proxy metrics declared: {len(proxy_metrics)}",
                    reproduce,
                )
            )

        if issues:
            evidence.append(
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Efficiency claim does not satisfy unit-resource reporting: "
                    + "; ".join(issues),
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
            )
        if ambiguous:
            evidence.append(
                evidence_item(
                    "judgment",
                    RECORD_REL_PATH,
                    "Efficiency claim basis is ambiguous: " + "; ".join(ambiguous),
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, RECORD_REL_PATH),
                ambiguous=True,
            )

        evidence.append(
            evidence_item(
                "metric",
                f"{RECORD_REL_PATH}#claim",
                "Efficiency claim uses a user-visible primary metric with positive "
                "workload units and a named resource constraint; proxy metrics are "
                "explicitly labeled diagnostic and are not the claim basis.",
                reproduce,
            )
        )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, RECORD_REL_PATH),
        )
