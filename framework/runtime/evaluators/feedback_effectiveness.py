"""Deterministic evaluator for criterion.quality-assurance.feedback-effectiveness."""

from ..contract import evidence_item
from .base import Evaluator
from .common import reproduce_command
from .qa_common import (
    ALLOWED_EVIDENCE_KINDS,
    discover_tests,
    has_any_python,
    load_json_artifact,
    threshold_value,
)

FEEDBACK_PATH = "qa/feedback-evidence.json"


class FeedbackEffectivenessEvaluator(Evaluator):
    id = "evaluator.quality-assurance.feedback-effectiveness.structured"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not has_any_python(target.target):
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        max_seconds = float(threshold_value(criterion, "max_feedback_seconds", 60))
        min_repeat = int(threshold_value(criterion, "min_repeat_runs", 2))
        max_mismatch = int(threshold_value(criterion, "max_reliability_mismatches", 0))
        max_skipped = int(threshold_value(criterion, "max_skipped_tests", 0))
        min_seeded = int(threshold_value(criterion, "min_seeded_defects", 1))
        min_detected = int(threshold_value(criterion, "min_detected_defects", 1))
        min_rate = float(threshold_value(criterion, "min_detection_rate", 1.0))
        evidence = []

        doc, error = load_json_artifact(target.target, FEEDBACK_PATH)
        if error:
            evidence.append(
                evidence_item(
                    "source-location",
                    FEEDBACK_PATH,
                    f"Feedback evidence unavailable ({error}); speed, reliability, and effectiveness cannot be established.",
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=["Feedback evidence missing or unparseable; no verdict is inferred."],
                ambiguous=True,
            )
        if not isinstance(doc, dict):
            evidence.append(
                evidence_item(
                    "source-location",
                    FEEDBACK_PATH,
                    "Feedback evidence is malformed: expected a JSON object.",
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=["Feedback evidence structure could not be interpreted."],
                ambiguous=True,
            )

        tests, parse_errors = discover_tests(target.target)
        if parse_errors:
            for rel, detail in parse_errors:
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel,
                        f"Could not parse test file while building test index: {detail}",
                        reproduce,
                    )
                )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=["Test file parse errors prevent verifying detected_by test links."],
                ambiguous=True,
            )

        violations = []
        ambiguous = []
        runs = doc.get("suite_runs")
        if not isinstance(runs, list) or not runs:
            ambiguous.append("suite_runs is missing or empty")
        else:
            for index, run in enumerate(runs):
                location = f"{FEEDBACK_PATH}#suite_runs[{index}]"
                if not isinstance(run, dict):
                    ambiguous.append(f"suite_runs[{index}] is malformed")
                    continue
                run_id = run.get("id", str(index))
                duration = run.get("duration_seconds")
                complete = run.get("complete")
                flaky = run.get("flaky")
                skipped = run.get("skipped_tests", 0)
                outcome = run.get("outcome")
                observed = (
                    f"run `{run_id}` duration_seconds={duration}; outcome={outcome}; "
                    f"complete={complete}; flaky={flaky}; skipped_tests={skipped}"
                )
                evidence.append(evidence_item("metric", location, observed, reproduce))
                if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration < 0:
                    ambiguous.append(f"run `{run_id}` has missing/invalid duration_seconds")
                if complete is not True:
                    ambiguous.append(f"run `{run_id}` is incomplete (complete={complete})")
                if flaky is True:
                    ambiguous.append(f"run `{run_id}` is marked flaky")
                if not isinstance(skipped, int) or skipped > max_skipped:
                    ambiguous.append(
                        f"run `{run_id}` has skipped_tests={skipped}, above max_skipped_tests={max_skipped}"
                    )
                if complete is True and isinstance(duration, (int, float)) and duration > max_seconds:
                    violations.append(
                        f"run `{run_id}` duration {duration}s exceeds max_feedback_seconds={max_seconds}"
                    )
                if complete is True and outcome == "failed":
                    violations.append(f"run `{run_id}` reports a failing test-suite outcome")

        reliability = doc.get("reliability")
        if not isinstance(reliability, dict):
            ambiguous.append("reliability evidence is missing")
        else:
            repeat_runs = reliability.get("repeat_runs")
            mismatched = reliability.get("mismatched_runs")
            flaky_tests = reliability.get("flaky_tests") or []
            evidence.append(
                evidence_item(
                    "metric",
                    f"{FEEDBACK_PATH}#reliability",
                    f"repeat_runs={repeat_runs}; mismatched_runs={mismatched}; flaky_tests={flaky_tests}",
                    reproduce,
                )
            )
            if not isinstance(repeat_runs, int) or repeat_runs < min_repeat:
                ambiguous.append(
                    f"reliability.repeat_runs={repeat_runs} below min_repeat_runs={min_repeat}"
                )
            if not isinstance(mismatched, int):
                ambiguous.append("reliability.mismatched_runs is missing/invalid")
            elif mismatched > max_mismatch:
                violations.append(
                    f"reliability.mismatched_runs={mismatched} exceeds max_reliability_mismatches={max_mismatch}"
                )
            if flaky_tests:
                violations.append(
                    f"reliability reports flaky test(s): {', '.join(str(t) for t in flaky_tests)}"
                )

        effectiveness = doc.get("effectiveness")
        if not isinstance(effectiveness, dict):
            ambiguous.append("effectiveness evidence is missing")
        else:
            evidence_type = str(effectiveness.get("evidence_type", "")).lower()
            seeded = effectiveness.get("seeded_defects")
            detected = effectiveness.get("detected_defects")
            detected_by = effectiveness.get("detected_by") or []
            observed = (
                f"evidence_type={evidence_type or 'missing'}; seeded_defects={seeded}; "
                f"detected_defects={detected}; detected_by={detected_by}; "
                f"coverage_percent={effectiveness.get('coverage_percent')}"
            )
            evidence.append(
                evidence_item("test-result", f"{FEEDBACK_PATH}#effectiveness", observed, reproduce)
            )
            if evidence_type not in ALLOWED_EVIDENCE_KINDS:
                violations.append(
                    f"effectiveness.evidence_type={evidence_type!r} is not mutation/regression/negative-case evidence "
                    "(coverage or test-count claims are rejected)"
                )
            else:
                if not isinstance(seeded, int) or seeded < min_seeded:
                    ambiguous.append(
                        f"effectiveness.seeded_defects={seeded} below min_seeded_defects={min_seeded}"
                    )
                if not isinstance(detected, int) or detected < min_detected:
                    violations.append(
                        f"effectiveness.detected_defects={detected} below min_detected_defects={min_detected}"
                    )
                if isinstance(seeded, int) and seeded > 0 and isinstance(detected, int):
                    rate = detected / seeded
                    if rate < min_rate:
                        violations.append(
                            f"effectiveness detection rate {rate:.3f} below min_detection_rate={min_rate}"
                        )
                if not isinstance(detected_by, list) or not detected_by:
                    ambiguous.append("effectiveness.detected_by has no linked test ids")
                else:
                    for test_id in detected_by:
                        if test_id not in tests:
                            violations.append(
                                f"effectiveness.detected_by links missing test `{test_id}`"
                            )
                        elif not tests[test_id]["has_assert"]:
                            violations.append(
                                f"effectiveness.detected_by test `{test_id}` has no assertion"
                            )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked feedback evidence with {len(runs) if isinstance(runs, list) else 0} suite run(s) "
                f"against {len(tests)} parsed Python test(s); violations={len(violations)}; ambiguous={len(ambiguous)}.",
                reproduce,
            )
        )
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                notes=violations + ambiguous,
            )
        if ambiguous:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=ambiguous,
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            notes=[
                "Feedback evidence is fast, repeatable, complete, and demonstrates seeded-defect detection."
            ],
        )
