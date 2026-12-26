"""Deterministic evaluator for criterion.quality-assurance.risk-based-testing."""

from ..contract import evidence_item
from .base import Evaluator
from .common import reproduce_command
from .qa_common import (
    discover_tests,
    has_any_python,
    load_json_artifact,
    threshold_value,
)

RISK_MAP_PATH = "qa/risk-map.json"
VALID_SEVERITIES = {"critical", "high", "medium", "low"}


def _required_severities(value):
    if isinstance(value, list):
        return {str(item).lower() for item in value}
    if isinstance(value, str):
        return {item.strip().lower() for item in value.split(",") if item.strip()}
    return {"critical", "high"}


class RiskBasedTestingEvaluator(Evaluator):
    id = "evaluator.quality-assurance.risk-based-testing.structured"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not has_any_python(target.target):
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        min_tests = int(threshold_value(criterion, "min_tests_per_required_risk", 1))
        min_risks = int(threshold_value(criterion, "min_risks_declared", 1))
        required = _required_severities(
            threshold_value(criterion, "required_risk_severities", ["critical", "high"])
        )
        evidence = []

        doc, error = load_json_artifact(target.target, RISK_MAP_PATH)
        if error:
            evidence.append(
                evidence_item(
                    "source-location",
                    RISK_MAP_PATH,
                    f"Risk map artifact unavailable ({error}); risk-based coverage cannot be established.",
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
                notes=["Risk map missing or unparseable; no pass/fail verdict is inferred."],
                ambiguous=True,
            )

        risks = doc.get("risks") if isinstance(doc, dict) else None
        if not isinstance(risks, list):
            evidence.append(
                evidence_item(
                    "source-location",
                    RISK_MAP_PATH,
                    "Risk map is malformed: expected an object with a `risks` list.",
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
                notes=["Risk map structure could not be interpreted."],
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
                notes=["Test file parse errors prevent determining the full linked test set."],
                ambiguous=True,
            )

        if len(risks) < min_risks:
            evidence.append(
                evidence_item(
                    "judgment",
                    RISK_MAP_PATH,
                    f"Risk map declares {len(risks)} risk(s), below the minimum {min_risks}; risk coverage is unproven.",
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
                notes=["No sufficient declared risk set to evaluate."],
                ambiguous=True,
            )

        malformed = []
        violations = []
        for index, risk in enumerate(risks):
            if (
                not isinstance(risk, dict)
                or not risk.get("id")
                or not risk.get("behavior")
                or str(risk.get("severity", "")).lower() not in VALID_SEVERITIES
            ):
                malformed.append(index)
                evidence.append(
                    evidence_item(
                        "source-location",
                        f"{RISK_MAP_PATH}#risks[{index}]",
                        "Risk entry is missing a valid id, behavior, or severity (critical/high/medium/low).",
                        reproduce,
                    )
                )
                continue
            risk_id = str(risk["id"])
            severity = str(risk["severity"]).lower()
            linked = risk.get("tests") if isinstance(risk.get("tests"), list) else []
            coverage_claim = (
                risk.get("coverage_percent") is not None
                or bool(risk.get("coverage_claim"))
            )
            valid_links = []
            for test_id in linked:
                if test_id not in tests:
                    violations.append(
                        f"risk `{risk_id}` ({severity}) links missing test `{test_id}`"
                    )
                elif not tests[test_id]["has_assert"]:
                    violations.append(
                        f"risk `{risk_id}` ({severity}) links test `{test_id}` without an assertion"
                    )
                else:
                    valid_links.append(test_id)
            observed = (
                f"risk `{risk_id}` severity={severity}; linked_tests={linked}; "
                f"valid_linked_asserting_tests={valid_links}; "
                f"coverage_claim={'yes' if coverage_claim else 'no'}"
            )
            evidence.append(
                evidence_item(
                    "source-location",
                    f"{RISK_MAP_PATH}#risks[{index}]",
                    observed,
                    reproduce,
                )
            )
            if severity in required and len(valid_links) < min_tests:
                if coverage_claim:
                    violations.append(
                        f"risk `{risk_id}` ({severity}) relies on a coverage claim without "
                        f"{min_tests} linked existing asserting test(s)"
                    )
                else:
                    violations.append(
                        f"risk `{risk_id}` ({severity}) has {len(valid_links)} linked existing "
                        f"asserting test(s), below minimum {min_tests}"
                    )

        if malformed:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=[
                    "One or more risk entries are incomplete or use an invalid severity; "
                    "risk coverage cannot be determined without complete entries."
                ],
                ambiguous=True,
            )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked {len(risks)} declared risk(s) against {len(tests)} parsed Python test(s); "
                f"violations={len(violations)}.",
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
                notes=violations,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            notes=[
                "Every declared critical/high risk links at least one existing test with an assertion."
            ],
        )
