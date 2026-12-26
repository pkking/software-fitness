"""Stdlib unittest tests for #39 P1 quality-assurance improvement evidence."""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import compute_content_hash  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
SCHEMAS = FRAMEWORK / "schemas"
QA = REPO_ROOT / "qa"
EVIDENCE_PATH = QA / "improvement-evidence.json"
VERIFICATION_PATH = (
    FRAMEWORK
    / "verifications"
    / "verification.p1.qa-improvement"
    / "0.1.0.json"
)
APPROVAL_PATH = (
    FRAMEWORK / "approvals" / "approval.p1.qa-improvement" / "0.1.0.json"
)
DOCS_PATH = REPO_ROOT / "docs" / "dimensions" / "quality-assurance-improvement.md"
SCRIPT_PATH = (
    REPO_ROOT
    / "docs"
    / "dimensions"
    / "measure_quality_assurance_improvement.py"
)
QA_APPROVAL_PATH = (
    FRAMEWORK / "approvals" / "approval.p1.quality-assurance" / "0.1.0.json"
)

QA_CRITERIA = [
    "criterion.quality-assurance.risk-based-testing",
    "criterion.quality-assurance.regression-prevention",
    "criterion.quality-assurance.feedback-effectiveness",
]
QA_EVALUATORS = [
    "evaluator.quality-assurance.risk-based-testing.structured",
    "evaluator.quality-assurance.regression-prevention.structured",
    "evaluator.quality-assurance.feedback-effectiveness.structured",
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_schema(doc, schema_name):
    schema = load_json(SCHEMAS / schema_name)
    errors = []
    validator.validate_node(doc, schema, schema, doc.get("id", "<doc>"), errors)
    return errors


class QualityAssuranceImprovementEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.evidence = load_json(EVIDENCE_PATH)

    def test_evidence_records_baseline_and_candidate_revisions(self):
        evidence = self.evidence
        self.assertEqual(evidence["schema_version"], "1.0")
        self.assertEqual(evidence["ticket"], "#39")
        self.assertEqual(evidence["dimension"], "quality-assurance")
        self.assertEqual(evidence["risk_ref"], "risk.yardstick-protection")
        revisions = evidence["revisions"]
        self.assertRegex(revisions["baseline"]["revision"], r"^[0-9a-f]{40,64}$")
        self.assertRegex(revisions["candidate"]["revision"], r"^[0-9a-f]{40,64}$")
        self.assertEqual(revisions["candidate"]["branch"], "candidate/p1-qa-improvement")
        self.assertEqual(
            revisions["candidate"]["proposer"],
            {"identity": "External Proposer", "role": "external-proposer"},
        )
        self.assertTrue(SCRIPT_PATH.is_file())
        self.assertIn(
            "measure_quality_assurance_improvement.py",
            evidence["measurement_script"],
        )

    def test_detection_improvement_and_existing_detection_retained(self):
        detection = self.evidence["detection"]
        baseline = detection["baseline"]
        candidate = detection["candidate"]
        self.assertEqual(baseline["seeded_defects"], 4)
        self.assertEqual(candidate["seeded_defects"], 4)
        self.assertEqual(baseline["detected_defects"], 2)
        self.assertEqual(candidate["detected_defects"], 4)
        self.assertEqual(baseline["detection_rate"], 0.5)
        self.assertEqual(candidate["detection_rate"], 1.0)
        self.assertEqual(baseline["new_detected_defects"], 0)
        self.assertEqual(candidate["new_detected_defects"], 2)
        self.assertEqual(
            set(baseline["undetected_ids"]),
            {
                "mutation.yardstick-role-authorization-disabled",
                "mutation.yardstick-status-outcome-consistency-disabled",
            },
        )
        self.assertEqual(candidate["undetected_ids"], [])
        self.assertTrue(baseline["all_detection_runs_repeatable"])
        self.assertTrue(candidate["all_detection_runs_repeatable"])
        for test_id in baseline["detected_by"]:
            self.assertIn(test_id, candidate["detected_by"])
        self.assertIn(
            "framework/tests/test_governance.py::ProtectionGuardTests::"
            "test_unauthorized_approver_role_is_rejected",
            candidate["detected_by"],
        )
        self.assertIn(
            "framework/tests/test_governance.py::ProtectionGuardTests::"
            "test_approval_status_outcome_inconsistency_is_rejected",
            candidate["detected_by"],
        )

    def test_feedback_reliability_and_cost_recorded(self):
        feedback = self.evidence["feedback"]
        baseline = feedback["baseline"]
        candidate = feedback["candidate"]
        self.assertEqual(baseline["test_count"], 194)
        self.assertEqual(candidate["test_count"], 196)
        self.assertTrue(baseline["all_passed"])
        self.assertTrue(candidate["all_passed"])
        self.assertEqual(baseline["mismatched_runs"], 0)
        self.assertEqual(candidate["mismatched_runs"], 0)
        for key in ("median_seconds", "min_seconds", "max_seconds", "spread_seconds"):
            self.assertLess(baseline[key], 60.0)
            self.assertLess(candidate[key], 60.0)
        self.assertLessEqual(candidate["min_seconds"], candidate["median_seconds"])
        self.assertLessEqual(candidate["median_seconds"], candidate["max_seconds"])
        self.assertEqual(self.evidence["conditions"]["feedback_limit_seconds"], 60)
        self.assertTrue(self.evidence["limitations"])

    def test_measurement_script_is_valid_python_and_declares_mutations(self):
        import ast

        source = SCRIPT_PATH.read_text(encoding="utf-8")
        ast.parse(source)
        for mutation_id in (
            "mutation.statement-count-zero",
            "negative-case.manifest-own-hash-check",
            "mutation.yardstick-role-authorization-disabled",
            "mutation.yardstick-status-outcome-consistency-disabled",
        ):
            self.assertIn(mutation_id, source)
        self.assertIn("git", source)
        self.assertIn("clone", source)


class QualityAssuranceImprovementVerificationTests(unittest.TestCase):
    def setUp(self):
        self.report = load_json(VERIFICATION_PATH)
        self.approval = load_json(APPROVAL_PATH)
        self.evidence = load_json(EVIDENCE_PATH)

    def test_verification_report_is_schema_valid_and_pinned(self):
        self.assertEqual(validate_schema(self.report, "verification-report.schema.json"), [])
        self.assertEqual(self.report["kind"], "verification-report")
        self.assertEqual(self.report["id"], "verification.p1.qa-improvement")
        self.assertEqual(self.report["version"], "0.1.0")
        self.assertEqual(self.report["status"], "completed")
        self.assertEqual(
            self.report["content_hash"], compute_content_hash(self.report)
        )
        self.assertEqual(
            self.report["candidate"]["revision"],
            self.evidence["revisions"]["candidate"]["revision"],
        )
        self.assertEqual(
            self.report["candidate"]["base_revision"],
            self.evidence["revisions"]["baseline"]["revision"],
        )
        self.assertEqual(
            self.report["candidate"]["branch"], "candidate/p1-qa-improvement"
        )
        self.assertEqual(
            self.report["candidate"]["changed_files"],
            ["framework/tests/test_governance.py"],
        )
        self.assertEqual(
            self.report["candidate"]["proposer"],
            {"identity": "External Proposer", "role": "external-proposer"},
        )

    def test_report_records_benefit_cost_uncertainty_and_recommendation(self):
        benefit = self.report["benefit"]
        self.assertTrue(benefit["verified"])
        self.assertTrue(benefit["target"]["compliant_after"])
        metrics = {item["id"]: item for item in benefit["metrics"]}
        self.assertEqual(
            metrics["metric.regression-prevention.seeded-defects-detected"]["baseline"],
            2,
        )
        self.assertEqual(
            metrics["metric.regression-prevention.seeded-defects-detected"]["candidate"],
            4,
        )
        self.assertEqual(
            metrics["metric.regression-prevention.seeded-defects-detected"]["direction"],
            "improved",
        )
        self.assertEqual(
            metrics["metric.regression-prevention.new-gap-defects-detected"]["baseline"],
            0,
        )
        self.assertEqual(
            metrics["metric.regression-prevention.new-gap-defects-detected"]["candidate"],
            2,
        )
        self.assertTrue(self.report["adverse_effects"])
        self.assertEqual(self.report["cost"]["changed_files"], 1)
        self.assertEqual(self.report["cost"]["added_lines"], 46)
        self.assertEqual(self.report["cost"]["removed_lines"], 0)
        self.assertIn(self.report["uncertainty"]["level"], ("low", "medium", "high"))
        self.assertTrue(self.report["uncertainty"]["sources"])
        self.assertTrue(self.report["uncertainty"]["mitigations"])
        self.assertEqual(self.report["yardstick_protection"]["guard_result"], "ok")
        self.assertFalse(self.report["yardstick_protection"]["yardstick_modified"])
        self.assertEqual(self.report["yardstick_protection"]["violations"], [])
        self.assertEqual(self.report["recommendation"]["outcome"], "accept")
        self.assertTrue(self.report["recommendation"]["maintainer_control"])
        self.assertTrue(self.report["recommendation"]["adoption_requires"])
        checks = {check["id"]: check for check in self.report["regression_checks"]}
        for check in checks.values():
            self.assertEqual(check["status"], "passed")
        self.assertIn("check.yardstick-unchanged", checks)
        self.assertIn("check.qa-evaluators-and-heldout", checks)
        self.assertIn("check.evidence-branch-guard", checks)

    def test_report_evaluator_parity_matches_approved_qa_artifacts(self):
        parity = self.report["evaluator_parity"]
        self.assertTrue(parity["identical_to_baseline"])
        expected = {}
        for ref in QA_CRITERIA:
            doc = load_json(FRAMEWORK / "criteria" / ref / "0.1.0.json")
            expected[ref] = doc["content_hash"]
        for entry in parity["criteria"]:
            self.assertEqual(entry["content_hash"], expected[entry["ref"]])
        expected_eval = {}
        for ref in QA_EVALUATORS:
            doc = load_json(FRAMEWORK / "evaluators" / ref / "0.1.0.json")
            expected_eval[ref] = doc["content_hash"]
        for entry in parity["evaluators"]:
            self.assertEqual(entry["content_hash"], expected_eval[entry["ref"]])

    def test_approval_record_pins_report_and_has_non_author_maintainer(self):
        self.assertEqual(validate_schema(self.approval, "approval-record.schema.json"), [])
        approval = self.approval
        self.assertEqual(approval["kind"], "approval-record")
        self.assertEqual(approval["id"], "approval.p1.qa-improvement")
        self.assertEqual(approval["status"], "approved")
        self.assertEqual(approval["decision"]["outcome"], "approved")
        self.assertEqual(approval["approver"]["identity"], "pkking")
        self.assertEqual(approval["approver"]["role"], "maintainer")
        self.assertIn("#39", approval["review"]["ref"])
        self.assertEqual(
            approval["review"]["commit"], self.report["candidate"]["revision"]
        )
        self.assertEqual(
            approval["content_hash"], compute_content_hash(approval)
        )
        not_author = set(approval["approver"]["not_author_of"])
        for expected in (
            "verification.p1.qa-improvement",
            "approval.p1.qa-improvement",
            "qa.improvement-evidence",
            "candidate/p1-qa-improvement",
        ):
            self.assertIn(expected, not_author)
        pinned = [
            item
            for item in approval["approved_artifacts"]
            if item["ref"] == self.report["id"]
            and item["version"] == self.report["version"]
        ]
        self.assertEqual(len(pinned), 1)
        self.assertEqual(pinned[0]["content_hash"], self.report["content_hash"])
        notes = approval["review"]["notes"]
        for path in (
            "framework/tests/test_governance.py",
            "qa/improvement-evidence.json",
            "docs/dimensions/quality-assurance-improvement.md",
            "framework/tests/test_quality_assurance_improvement.py",
        ):
            self.assertIn(path, notes)

    def test_approved_qa_artifacts_remain_unchanged(self):
        record = load_json(QA_APPROVAL_PATH)
        pinned = {
            item["ref"]: item["content_hash"] for item in record["approved_artifacts"]
        }
        for ref in QA_CRITERIA:
            doc = load_json(FRAMEWORK / "criteria" / ref / "0.1.0.json")
            self.assertEqual(doc["content_hash"], pinned[ref])
        for ref in QA_EVALUATORS:
            doc = load_json(FRAMEWORK / "evaluators" / ref / "0.1.0.json")
            self.assertEqual(doc["content_hash"], pinned[ref])
        report = load_json(
            FRAMEWORK / "validation" / "reports" / "report.p1.quality-assurance" / "0.1.0.json"
        )
        self.assertEqual(report["content_hash"], pinned["report.p1.quality-assurance"])

    def test_docs_describe_gap_metrics_guarantees_and_limitations(self):
        text = DOCS_PATH.read_text(encoding="utf-8")
        for phrase in (
            "risk.yardstick-protection",
            "test_unauthorized_approver_role_is_rejected",
            "test_approval_status_outcome_inconsistency_is_rejected",
            "2/4",
            "4/4",
            "0 / 2",
            "2 / 2",
            "9.2801",
            "9.3936",
            "Guarantee preservation",
            "Limitations",
            "Accept as a bounded, verified improvement",
            "not merely coverage or test count",
        ):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
