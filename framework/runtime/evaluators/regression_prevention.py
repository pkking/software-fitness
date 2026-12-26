"""Deterministic evaluator for criterion.quality-assurance.regression-prevention."""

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

REGRESSION_PATH = "qa/regression-evidence.json"


class RegressionPreventionEvaluator(Evaluator):
    id = "evaluator.quality-assurance.regression-prevention.structured"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not has_any_python(target.target):
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        min_entries = int(threshold_value(criterion, "min_regression_entries", 1))
        min_detected = int(threshold_value(criterion, "min_detected_regressions", 1))
        max_undetected = int(threshold_value(criterion, "max_undetected_regressions", 0))
        evidence = []

        doc, error = load_json_artifact(target.target, REGRESSION_PATH)
        if error:
            evidence.append(
                evidence_item(
                    "source-location",
                    REGRESSION_PATH,
                    f"Regression/mutation evidence unavailable ({error}); defect-detection capability cannot be established.",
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
                notes=["Regression evidence missing or unparseable; no verdict is inferred."],
                ambiguous=True,
            )

        entries = doc.get("entries") if isinstance(doc, dict) else None
        if not isinstance(entries, list):
            evidence.append(
                evidence_item(
                    "source-location",
                    REGRESSION_PATH,
                    "Regression evidence is malformed: expected an object with an `entries` list.",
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
                notes=["Regression evidence structure could not be interpreted."],
                ambiguous=True,
            )

        coverage_claim = isinstance(doc, dict) and (
            doc.get("coverage_percent") is not None or bool(doc.get("coverage_claim"))
        )
        if len(entries) == 0:
            if coverage_claim:
                evidence.append(
                    evidence_item(
                        "metric",
                        REGRESSION_PATH,
                        "Evidence records only a coverage claim with no mutation/regression/negative-case entries; coverage alone is not defect-detection evidence.",
                        reproduce,
                    )
                )
                return self._result(
                    criterion=criterion,
                    manifest=manifest,
                    target=target,
                    definition="violation",
                    evidence=evidence,
                    limitations=limitations,
                    notes=["Coverage-only claim rejected as test-effectiveness evidence."],
                )
            evidence.append(
                evidence_item(
                    "source-location",
                    REGRESSION_PATH,
                    "No mutation, regression, or negative-case entries recorded.",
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
                notes=["No defect-detection evidence recorded."],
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
                notes=["Test file parse errors prevent verifying linked regression tests."],
                ambiguous=True,
            )

        violations = []
        ambiguous = []
        detected_count = 0
        for index, entry in enumerate(entries):
            location = f"{REGRESSION_PATH}#entries[{index}]"
            if not isinstance(entry, dict) or not entry.get("id"):
                ambiguous.append(f"entry[{index}] is malformed or missing id")
                evidence.append(
                    evidence_item("source-location", location, "Malformed regression evidence entry.", reproduce)
                )
                continue
            entry_id = str(entry["id"])
            kind = str(entry.get("kind", "")).lower()
            test_id = entry.get("test")
            observed = (
                f"entry `{entry_id}` kind={kind or 'missing'}; test={test_id}; "
                f"detected={entry.get('detected')}; baseline={entry.get('baseline_outcome')}; "
                f"mutated={entry.get('mutated_outcome')}; flaky={entry.get('flaky', False)}"
            )
            evidence.append(evidence_item("test-result", location, observed, reproduce))
            if kind not in ALLOWED_EVIDENCE_KINDS:
                violations.append(
                    f"entry `{entry_id}` kind {kind!r} is not mutation/regression/negative-case defect-detection evidence"
                )
                continue
            if entry.get("flaky") is True or entry.get("detected") is None:
                ambiguous.append(
                    f"entry `{entry_id}` has an unreliable or missing detection signal (flaky/missing)"
                )
                continue
            if not test_id or test_id not in tests:
                violations.append(f"entry `{entry_id}` links missing test `{test_id}`")
            elif not tests[test_id]["has_assert"]:
                violations.append(
                    f"entry `{entry_id}` links test `{test_id}` without an assertion"
                )
            if entry.get("detected") is not True:
                violations.append(f"entry `{entry_id}` was not detected by its test")
                continue
            if entry.get("baseline_outcome") != "passed" or entry.get("mutated_outcome") != "failed":
                violations.append(
                    f"entry `{entry_id}` does not show baseline passed -> mutated/defective failed"
                )
                continue
            if test_id in tests and tests[test_id]["has_assert"]:
                detected_count += 1

        undetected = sum(1 for entry in entries if isinstance(entry, dict) and entry.get("detected") is False)
        if undetected > max_undetected:
            violations.append(
                f"{undetected} undetected entr(y/ies) exceed max_undetected_regressions={max_undetected}"
            )
        if len(entries) < min_entries:
            ambiguous.append(f"{len(entries)} entr(y/ies) below minimum {min_entries}")
        if detected_count < min_detected and not violations and not ambiguous:
            violations.append(
                f"detected_count={detected_count} below min_detected_regressions={min_detected}"
            )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked {len(entries)} regression/mutation entr(y/ies) against {len(tests)} parsed Python test(s); "
                f"detected={detected_count}; violations={len(violations)}; ambiguous={len(ambiguous)}.",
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
                "Every recorded regression/mutation entry links an existing asserting test and shows pass->fail detection."
            ],
        )
