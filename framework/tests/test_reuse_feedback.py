"""Stdlib unittest tests for #34 cross-project reuse and feedback-loop artifacts."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import active_evaluator_manifests, compute_content_hash  # noqa: E402
from framework.runtime.runner import run_evaluator  # noqa: E402
from framework.tools import check_protection as cp  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
APPROVALS = FRAMEWORK / "approvals"
VALIDATION = FRAMEWORK / "validation"
SCHEMAS = FRAMEWORK / "schemas"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def has_ref(artifacts, doc):
    expected = artifact_ref(doc)
    return any(
        item.get("ref") == expected["ref"]
        and item.get("version") == expected["version"]
        and item.get("content_hash") == expected["content_hash"]
        for item in artifacts
    )


def approval_by_id(record_id):
    for path in sorted(APPROVALS.rglob("*.json")):
        doc = load_json(path)
        if doc.get("kind") == "approval-record" and doc.get("id") == record_id:
            return doc
    raise AssertionError(f"approval record not found: {record_id}")


def materialize(case, root):
    for rel, content in case["files"].items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


ADAPTATION_PATH = (
    VALIDATION
    / "adaptations"
    / "adaptation.p1.small-functions-workflows"
    / "0.1.0.json"
)
PUBLIC_CASES_PATH = (
    VALIDATION
    / "cases"
    / "criterion.code-quality.complexity.small-functions.workflows"
    / "0.1.0.json"
)
CONFIG_BEFORE = VALIDATION / "config.p1-reuse.v0.1.json"
CONFIG_AFTER = VALIDATION / "config.p1-reuse.v0.2.json"
REPORT_BEFORE = VALIDATION / "reports" / "report.p1.adaptation" / "0.1.0.json"
REPORT_AFTER = VALIDATION / "reports" / "report.p1.feedback" / "0.1.0.json"
SMALL_FUNCTIONS_DIR = (
    FRAMEWORK / "evaluators" / "evaluator.code-quality.complexity.small-functions.ast"
)


class AdaptationLineageTests(unittest.TestCase):
    def test_adaptation_record_schema_and_preserved_lineage(self):
        record = load_json(ADAPTATION_PATH)
        schema = load_json(SCHEMAS / "adaptation-record.schema.json")
        errors = []
        validator.validate_node(record, schema, schema, "adaptation", errors)
        self.assertEqual(errors, [])

        self.assertEqual(record["status"], "approved")
        self.assertIn("#34", record["ticket"])
        self.assertEqual(record["subject"]["repository"], "pkking/workflows")
        self.assertEqual(
            record["subject"]["revision"],
            "24a9c0a04e9d056197737f372c2f104f0ec9b4c1",
        )
        self.assertIn("MIT", record["subject"]["license"])
        self.assertIn("pkking", record["subject"]["authorization"])

        criterion = load_json(
            FRAMEWORK
            / "criteria"
            / "criterion.code-quality.complexity.small-functions"
            / "0.1.0.json"
        )
        evaluator_010 = load_json(SMALL_FUNCTIONS_DIR / "0.1.0.json")
        self.assertEqual(record["preserved"]["criterion"], artifact_ref(criterion))
        self.assertEqual(record["preserved"]["evaluator"], artifact_ref(evaluator_010))
        self.assertTrue(record["preserved"]["definitions_preserved"])
        self.assertTrue(record["preserved"]["outcome_enum_preserved"])
        expected_thresholds = {
            t["parameter"]: t["value"]
            for t in criterion["criterion"]["heuristic"]["thresholds"]
        }
        observed_thresholds = {
            t["parameter"]: t["value"] for t in record["preserved"]["thresholds"]
        }
        self.assertEqual(observed_thresholds, expected_thresholds)
        self.assertTrue(all(t["changed"] is False for t in record["preserved"]["thresholds"]))
        self.assertEqual(record["adaptations"]["threshold_changes"], [])
        self.assertEqual(record["adaptations"]["stack"]["language"], "Python")
        self.assertFalse(record["adaptations"]["stack"]["adapted"])

        exception = record["adaptations"]["exceptions"][0]
        self.assertEqual(exception["id"], "exception.legacy-approved")
        self.assertIn("::PythonExtractor._extract_apis", exception["function"])
        self.assertTrue(exception["owner"])
        self.assertTrue(exception["review_date"])

        public_cases = load_json(PUBLIC_CASES_PATH)
        config_before = load_json(CONFIG_BEFORE)
        config_after = load_json(CONFIG_AFTER)
        report_before = load_json(REPORT_BEFORE)
        report_after = load_json(REPORT_AFTER)
        self.assertEqual(
            record["validation"]["public_case_set"], artifact_ref(public_cases)
        )
        self.assertEqual(
            record["validation"]["adaptation_config"], artifact_ref(config_before)
        )
        self.assertEqual(
            record["validation"]["adaptation_report"], artifact_ref(report_before)
        )
        self.assertEqual(
            record["validation"]["feedback_config"], artifact_ref(config_after)
        )
        self.assertEqual(
            record["validation"]["feedback_report"], artifact_ref(report_after)
        )
        self.assertEqual(record["validation"]["heldout"]["branch"], "heldout/p1-reuse")
        self.assertEqual(
            record["validation"]["heldout"]["pinned_manifest_hash"],
            config_before["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertEqual(
            record["validation"]["heldout"]["pinned_manifest_hash"],
            config_after["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertTrue(record["limitations"])
        self.assertTrue(record["protected_data_handling"])
        self.assertTrue(record["prior_version_retention"])


class ReuseValidationComparisonTests(unittest.TestCase):
    def test_before_and_after_configs_hold_conditions_constant(self):
        config_before = load_json(CONFIG_BEFORE)
        config_after = load_json(CONFIG_AFTER)
        config_p0 = load_json(VALIDATION / "config.p0.json")
        self.assertEqual(config_before["thresholds"], config_p0["thresholds"])
        self.assertEqual(config_after["thresholds"], config_p0["thresholds"])
        self.assertEqual(config_before["criteria"], config_after["criteria"])
        self.assertEqual(
            config_before["splits"]["public"], config_after["splits"]["public"]
        )
        self.assertEqual(
            config_before["splits"]["heldout"], config_after["splits"]["heldout"]
        )
        self.assertTrue(config_after["splits"]["heldout"]["required"])
        self.assertEqual(
            config_after["splits"]["heldout"]["on_hash_mismatch"], "unavailable"
        )
        before_evals = {
            (e["ref"], e["version"]) for e in config_before["evaluators"]
        }
        after_evals = {(e["ref"], e["version"]) for e in config_after["evaluators"]}
        self.assertEqual(
            before_evals - after_evals,
            {("evaluator.code-quality.complexity.small-functions.ast", "0.1.0")},
        )
        self.assertEqual(
            after_evals - before_evals,
            {("evaluator.code-quality.complexity.small-functions.ast", "0.3.0")},
        )

    def test_before_report_exposes_false_positives_and_after_passes(self):
        before = load_json(REPORT_BEFORE)
        after = load_json(REPORT_AFTER)
        sf_id = "evaluator.code-quality.complexity.small-functions.ast"
        for report in (before, after):
            self.assertEqual(report["splits"]["public"]["case_count"], 52)
            self.assertEqual(report["splits"]["heldout"]["case_count"], 24)
            self.assertEqual(report["splits"]["heldout"]["status"], "available")
            self.assertEqual(report["overall"]["metrics"]["total_cases"], 76)
            self.assertEqual(
                report["splits"]["heldout"]["pinned_manifest_hash"],
                "sha256:72b743bb78b47c5a5e785554e99420c375c1c8a0edaeb1309d84f9c24cf12b8f",
            )

        self.assertEqual(before["status"], "failed")
        self.assertFalse(before["threshold_results"]["all_required_passed"])
        before_public = before["splits"]["public"]["by_evaluator"][sf_id]["metrics"]
        before_heldout = before["splits"]["heldout"]["by_evaluator"][sf_id]["metrics"]
        self.assertEqual(before_public["total_cases"], 8)
        self.assertAlmostEqual(before_public["agreement"], 0.875, places=6)
        self.assertEqual(before_public["false_positives"], 1)
        self.assertEqual(before_public["false_negatives"], 0)
        self.assertEqual(before_heldout["total_cases"], 4)
        self.assertAlmostEqual(before_heldout["agreement"], 0.75, places=6)
        self.assertEqual(before_heldout["false_positives"], 1)
        self.assertEqual(before_heldout["false_negatives"], 0)
        self.assertEqual(before["overall"]["metrics"]["false_positives"], 2)
        self.assertEqual(before["overall"]["metrics"]["repeatability"]["rate"], 1.0)

        self.assertEqual(after["status"], "completed")
        self.assertTrue(after["threshold_results"]["all_required_passed"])
        after_public = after["splits"]["public"]["by_evaluator"][sf_id]["metrics"]
        after_heldout = after["splits"]["heldout"]["by_evaluator"][sf_id]["metrics"]
        self.assertEqual(after_public["agreement"], 1.0)
        self.assertEqual(after_public["false_positives"], 0)
        self.assertEqual(after_public["false_negatives"], 0)
        self.assertEqual(after_heldout["agreement"], 1.0)
        self.assertEqual(after_heldout["false_positives"], 0)
        self.assertEqual(after_heldout["false_negatives"], 0)
        self.assertEqual(after["overall"]["metrics"]["agreement"], 1.0)
        self.assertEqual(after["overall"]["metrics"]["false_positives"], 0)
        self.assertEqual(after["overall"]["metrics"]["false_negatives"], 0)
        self.assertEqual(after["overall"]["metrics"]["repeatability"]["rate"], 1.0)


class QualifiedExceptionRegressionTests(unittest.TestCase):
    def _case(self, case_id):
        doc = load_json(PUBLIC_CASES_PATH)
        return next(case for case in doc["cases"] if case["id"] == case_id)

    def test_qualified_exception_case_reproduces_on_v010_and_is_fixed_in_v030(self):
        case = self._case(
            "small-functions-workflows.compliant.qualified-method-exception"
        )
        evaluator_id = "evaluator.code-quality.complexity.small-functions.ast"
        with tempfile.TemporaryDirectory() as tmp:
            materialize(case, tmp)
            old = run_evaluator(
                evaluator_id,
                tmp,
                version="0.1.0",
                config=case["evaluator_config"],
            )
            new = run_evaluator(
                evaluator_id,
                tmp,
                version="0.3.0",
                config=case["evaluator_config"],
            )
        self.assertEqual(old["outcome"], "failed")
        self.assertEqual(new["outcome"], "passed")
        self.assertTrue(
            any("EXCEEDS LIMITS" in item["observed"] for item in old["evidence"])
        )
        self.assertTrue(
            any(
                "exception.legacy-approved" in item["observed"]
                and "PythonExtractor._extract_apis" in item["observed"]
                for item in new["evidence"]
            )
        )

    def test_qualified_exception_does_not_over_exempt_sibling_method(self):
        case = self._case(
            "small-functions-workflows.violating.sibling-method-not-exempt"
        )
        evaluator_id = "evaluator.code-quality.complexity.small-functions.ast"
        with tempfile.TemporaryDirectory() as tmp:
            materialize(case, tmp)
            old = run_evaluator(
                evaluator_id,
                tmp,
                version="0.1.0",
                config=case["evaluator_config"],
            )
            new = run_evaluator(
                evaluator_id,
                tmp,
                version="0.3.0",
                config=case["evaluator_config"],
            )
        self.assertEqual(old["outcome"], "failed")
        self.assertEqual(new["outcome"], "failed")
        self.assertEqual(
            sum("EXCEEDS LIMITS" in item["observed"] for item in old["evidence"]), 2
        )
        self.assertEqual(
            sum("EXCEEDS LIMITS" in item["observed"] for item in new["evidence"]), 1
        )
        self.assertEqual(
            sum(
                "covered by approved exception" in item["observed"]
                for item in new["evidence"]
            ),
            1,
        )

    def test_unqualified_legacy_exception_still_works_on_v030(self):
        evaluator_id = "evaluator.code-quality.complexity.small-functions.ast"
        config = {
            "exceptions": [
                {
                    "id": "exception.legacy-approved",
                    "function": "example.py::overgrown_routine",
                    "justification": "legacy function approved for P0 demo",
                }
            ]
        }
        fixture = (
            FRAMEWORK
            / "evaluators"
            / "fixtures"
            / evaluator_id
            / "violating"
        )
        old = run_evaluator(evaluator_id, fixture, version="0.1.0", config=config)
        new = run_evaluator(evaluator_id, fixture, version="0.3.0", config=config)
        self.assertEqual(old["outcome"], "passed")
        self.assertEqual(new["outcome"], "passed")
        self.assertTrue(
            any(
                "exception.legacy-approved" in item["observed"]
                for item in new["evidence"]
            )
        )

    def test_heldout_adapted_cases_are_not_in_main(self):
        self.assertFalse((VALIDATION / "heldout").exists())
        public = load_json(PUBLIC_CASES_PATH)
        self.assertTrue(
            all(not case["id"].startswith("heldout.") for case in public["cases"])
        )


class FeedbackGovernanceTests(unittest.TestCase):
    def test_revision_manifest_lineage_and_prior_version_retention(self):
        prior = load_json(SMALL_FUNCTIONS_DIR / "0.1.0.json")
        rejected = load_json(SMALL_FUNCTIONS_DIR / "0.2.0.json")
        revised = load_json(SMALL_FUNCTIONS_DIR / "0.3.0.json")
        self.assertEqual(prior["status"], "approved")
        self.assertEqual(rejected["status"], "candidate")
        self.assertEqual(revised["status"], "approved")
        self.assertEqual(revised["criterion"], prior["criterion"])
        self.assertEqual(
            revised["lineage"]["supersedes"],
            "evaluator.code-quality.complexity.small-functions.ast@0.1.0",
        )
        self.assertIn("finding.small-functions-exception-scope", " ".join(revised["lineage"]["derived_from"]))
        self.assertTrue(
            any(
                "Unqualified path::name exception records" in item
                for item in revised["outputs"]["limitations"]["known_limitations"]
            )
        )
        active = {(doc["id"], doc["version"]) for _p, doc in active_evaluator_manifests()}
        self.assertIn((revised["id"], "0.3.0"), active)
        self.assertNotIn((revised["id"], "0.2.0"), active)

    def test_approval_records_pin_new_artifacts_and_lineage(self):
        adaptation = load_json(ADAPTATION_PATH)
        public_cases = load_json(PUBLIC_CASES_PATH)
        config_before = load_json(CONFIG_BEFORE)
        config_after = load_json(CONFIG_AFTER)
        report_before = load_json(REPORT_BEFORE)
        report_after = load_json(REPORT_AFTER)
        prior = load_json(SMALL_FUNCTIONS_DIR / "0.1.0.json")
        revised = load_json(SMALL_FUNCTIONS_DIR / "0.3.0.json")

        adapt_approval = approval_by_id("approval.p1.reuse-adaptation")
        self.assertEqual(adapt_approval["status"], "approved")
        self.assertEqual(adapt_approval["approver"]["identity"], "pkking")
        self.assertEqual(adapt_approval["approver"]["role"], "maintainer")
        self.assertIn("#34", adapt_approval["review"]["ref"])
        self.assertIn(
            "adaptation.p1.small-functions-workflows",
            adapt_approval["approver"]["not_author_of"],
        )
        for doc in (adaptation, public_cases, config_before, report_before):
            self.assertTrue(has_ref(adapt_approval["approved_artifacts"], doc))

        revision_approval = approval_by_id(
            "approval.p1.small-functions-qualified-exception"
        )
        self.assertEqual(revision_approval["status"], "approved")
        self.assertEqual(revision_approval["approver"]["identity"], "pkking")
        self.assertEqual(revision_approval["approver"]["role"], "maintainer")
        self.assertIn("#34", revision_approval["review"]["ref"])
        self.assertEqual(revision_approval["previous_version"], artifact_ref(prior))
        self.assertIn(
            "evaluator.code-quality.complexity.small-functions.ast",
            revision_approval["approver"]["not_author_of"],
        )
        for doc in (revised, config_after, report_after):
            self.assertTrue(has_ref(revision_approval["approved_artifacts"], doc))
        self.assertIn("framework/runtime/evaluators/small_functions.py", revision_approval["review"]["notes"])

    def test_adaptation_record_is_a_governed_artifact_kind(self):
        self.assertIn("adaptation-record", cp.ARTIFACT_KINDS)
        self.assertIn("adaptation-record", validator.KIND_TO_SCHEMA)


class SubsequentAssessmentBenefitTests(unittest.TestCase):
    def test_assessment_before_and_after_show_concrete_benefit(self):
        record = load_json(ADAPTATION_PATH)
        before = record["assessment"]["before"]
        after = record["assessment"]["after"]
        self.assertEqual(before["evaluator_version"], "0.1.0")
        self.assertEqual(after["evaluator_version"], "0.3.0")
        self.assertEqual(before["functions_checked"], after["functions_checked"])
        self.assertEqual(before["evidence_items"], after["evidence_items"])
        self.assertEqual(before["violating_functions"], 102)
        self.assertEqual(before["exception_covered_functions"], 0)
        self.assertEqual(after["violating_functions"], 101)
        self.assertEqual(after["exception_covered_functions"], 1)
        self.assertEqual(before["outcome"], "failed")
        self.assertEqual(after["outcome"], "failed")
        self.assertEqual(
            record["assessment"]["mandatory_gates"],
            {
                "thresholds_unchanged": True,
                "heldout_required_and_pinned": True,
                "context_sensitive_no_verdict": True,
                "no_aggregate_score": True,
            },
        )

    def test_assessment_evidence_files_match_summary_and_specificity(self):
        record = load_json(ADAPTATION_PATH)
        for key in ("before", "after"):
            run = record["assessment"][key]
            path = REPO_ROOT / run["evidence_path"]
            self.assertTrue(path.is_file(), path)
            result = load_json(path)
            self.assertEqual(result["outcome"], run["outcome"])
            self.assertEqual(result["evaluator"]["version"], run["evaluator_version"])
            self.assertEqual(
                result["evaluator"]["content_hash"], run["evaluator_content_hash"]
            )
            evidence = result["evidence"]
            self.assertEqual(len(evidence), run["evidence_items"])
            self.assertEqual(
                sum(e["kind"] == "metric" for e in evidence),
                run["functions_checked"],
            )
            self.assertEqual(
                sum("EXCEEDS LIMITS" in e["observed"] for e in evidence),
                run["violating_functions"],
            )
            self.assertEqual(
                sum("covered by approved exception" in e["observed"] for e in evidence),
                run["exception_covered_functions"],
            )
        after = load_json(
            REPO_ROOT / record["assessment"]["after"]["evidence_path"]
        )
        covered = [
            e for e in after["evidence"] if "covered by approved exception" in e["observed"]
        ]
        self.assertEqual(len(covered), 1)
        self.assertIn("ast_parser.py:94-129", covered[0]["location"])
        self.assertIn("PythonExtractor._extract_apis", covered[0]["observed"])
        violating_locations = [
            e["location"]
            for e in after["evidence"]
            if "EXCEEDS LIMITS" in e["observed"]
        ]
        self.assertTrue(
            any("ast_parser.py:185-206" in loc for loc in violating_locations)
        )
        self.assertTrue(
            any("ast_parser.py:312-372" in loc for loc in violating_locations)
        )


if __name__ == "__main__":
    unittest.main()
