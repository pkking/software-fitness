"""Stdlib unittest tests for the verified P1 code-quality improvement (#37)."""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import compute_content_hash  # noqa: E402
from framework.runtime.verification import (  # noqa: E402
    _classes_detail,
    _error_handling_detail,
    compare_findings,
)
from framework.tools import validate as validator  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
SCHEMAS = FRAMEWORK / "schemas"
BASELINE_ID = "baseline.p1.code-quality"
BASELINE_VERSION = "0.1.0"
REPORT_ID = "verification.p1.code-quality-improvement"
REPORT_VERSION = "0.1.0"
APPROVAL_ID = "approval.p1.code-quality-improvement"
CANDIDATE_BRANCH = "candidate/p1-code-quality-improvement"
CANDIDATE_REVISION = "35655786bc57ebe3ba998e00efce31bbd1c4a9a632bda8b432dfc83bbcf69cea"
BASE_REVISION = "744e8d9f00bbf7b06bbe41c301e40968f9ccdaf4d22a10fef06b184c199a45be"
ERROR_HANDLING = "criterion.code-quality.error-handling.explicit"
CLASSES = "criterion.code-quality.classes.small-cohesive"
SMALL_FUNCTIONS = "criterion.code-quality.complexity.small-functions"
DO_ONE_THING = "criterion.code-quality.functions.do-one-thing"
DUPLICATION = "criterion.code-quality.duplication.avoid-repetition"
NAMING = "criterion.code-quality.naming.intention-revealing"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_schema(doc, schema_name):
    schema = load_json(SCHEMAS / schema_name)
    errors = []
    validator.validate_node(doc, schema, schema, doc.get("id", "<doc>"), errors)
    return errors


class CodeQualityImprovementArtifactTests(unittest.TestCase):
    def setUp(self):
        self.baseline = load_json(
            FRAMEWORK / "baselines" / BASELINE_ID / f"{BASELINE_VERSION}.json"
        )
        self.report = load_json(
            FRAMEWORK / "verifications" / REPORT_ID / f"{REPORT_VERSION}.json"
        )
        self.approval = load_json(
            FRAMEWORK / "approvals" / APPROVAL_ID / f"{BASELINE_VERSION}.json"
        )

    def test_baseline_is_schema_valid_and_pins_code_quality_evaluators(self):
        self.assertEqual(
            validate_schema(self.baseline, "baseline-manifest.schema.json"), []
        )
        self.assertEqual(self.baseline["status"], "approved")
        self.assertEqual(self.baseline["subject"]["revision"], BASE_REVISION)
        self.assertEqual(self.baseline["repeat_runs"]["count"], 3)
        self.assertTrue(self.baseline["variability"]["stable"])
        self.assertEqual(len(self.baseline["mandatory_gates"]), 4)
        evaluators = {item["ref"] for item in self.baseline["evaluator_set"]}
        self.assertEqual(len(evaluators), 9)
        self.assertIn(
            "evaluator.code-quality.error-handling.explicit.rubric", evaluators
        )
        self.assertIn(
            "evaluator.code-quality.classes.small-cohesive.ast", evaluators
        )
        self.assertIn(
            "evaluator.code-quality.complexity.small-functions.ast", evaluators
        )
        self.assertEqual(
            self.baseline["content_hash"], compute_content_hash(self.baseline)
        )
        for run_id in self.baseline["repeat_runs"]["run_ids"]:
            run = load_json(FRAMEWORK / "runs" / run_id / f"{BASELINE_VERSION}.json")
            self.assertEqual(validate_schema(run, "evaluation-run.schema.json"), [])
            self.assertEqual(run["subject"]["revision"], BASE_REVISION)
            self.assertEqual(run["content_hash"], compute_content_hash(run))

    def test_verification_report_is_schema_valid_and_recommends_accept(self):
        self.assertEqual(
            validate_schema(self.report, "verification-report.schema.json"), []
        )
        self.assertEqual(self.report["status"], "completed")
        self.assertEqual(self.report["baseline_ref"]["ref"], BASELINE_ID)
        self.assertEqual(
            self.report["baseline_ref"]["content_hash"],
            self.baseline["content_hash"],
        )
        candidate = self.report["candidate"]
        self.assertEqual(candidate["branch"], CANDIDATE_BRANCH)
        self.assertEqual(candidate["revision"], CANDIDATE_REVISION)
        self.assertEqual(candidate["base_revision"], BASE_REVISION)
        self.assertEqual(candidate["proposer"]["identity"], "External Proposer")
        self.assertEqual(candidate["proposer"]["role"], "external-proposer")
        self.assertEqual(
            candidate["changed_files"], ["docs/usability/measure_task_scenario.py"]
        )
        self.assertTrue(self.report["evaluator_parity"]["identical_to_baseline"])
        self.assertEqual(len(self.report["evaluator_parity"]["evaluators"]), 9)
        self.assertEqual(self.report["conditions"]["repeat_runs"], 3)
        self.assertTrue(self.report["conditions"]["variability"]["stable"])
        self.assertEqual(self.report["adverse_effects"], [])
        self.assertTrue(self.report["benefit"]["verified"])
        self.assertTrue(self.report["benefit"]["target"]["compliant_after"])
        self.assertEqual(
            self.report["benefit"]["target"]["function"], "run_baseline"
        )
        self.assertEqual(
            self.report["benefit"]["target"]["location"],
            "docs/usability/measure_task_scenario.py:79-226",
        )
        self.assertEqual(self.report["recommendation"]["outcome"], "accept")
        self.assertTrue(self.report["recommendation"]["maintainer_control"])
        self.assertEqual(
            self.report["content_hash"], compute_content_hash(self.report)
        )

    def test_verification_report_regression_checks_and_guard(self):
        checks = {check["id"]: check for check in self.report["regression_checks"]}
        self.assertEqual(
            set(checks),
            {
                "check.test-suite",
                "check.validator-behavior",
                "check.content-hash-chain",
                "check.evaluator-parity",
                "check.yardstick-unchanged",
                "check.mandatory-gates",
            },
        )
        for check in checks.values():
            self.assertEqual(check["status"], "passed", check)
        self.assertIn("ran=194 tests", checks["check.test-suite"]["observed"])
        self.assertIn("7 differential cases", checks["check.validator-behavior"]["observed"])
        protection = self.report["yardstick_protection"]
        self.assertEqual(protection["guard_result"], "ok")
        self.assertFalse(protection["yardstick_modified"])
        self.assertEqual(protection["violations"], [])

    def test_verification_report_benefit_metrics_and_transitions(self):
        metrics = {item["id"]: item for item in self.report["benefit"]["metrics"]}
        self.assertEqual(
            metrics[f"metric.error-handling.explicit.swallowed-exception-handlers"]["baseline"],
            16,
        )
        self.assertEqual(
            metrics[f"metric.error-handling.explicit.swallowed-exception-handlers"]["candidate"],
            8,
        )
        self.assertEqual(
            metrics[f"metric.error-handling.explicit.swallowed-exception-handlers"]["direction"],
            "improved",
        )
        self.assertEqual(
            metrics["metric.complexity.small-functions.violating-functions"]["delta"],
            -3,
        )
        self.assertEqual(
            metrics["metric.functions.do-one-thing.violation-candidates"]["delta"],
            -4,
        )
        self.assertEqual(
            metrics["metric.duplication.avoid-repetition.duplicate-groups"]["delta"],
            -4,
        )
        self.assertEqual(
            metrics["metric.naming.intention-revealing.violation-candidates"]["delta"],
            -1,
        )
        self.assertEqual(
            metrics["metric.classes.small-cohesive.violating-classes"]["delta"], 0
        )
        transitions = {
            item["criterion_ref"]: item
            for item in self.report["benefit"]["status_transitions"]
        }
        self.assertEqual(
            transitions["criterion.code-quality.comments.context-sensitive"][
                "candidate_status"
            ],
            "not-evaluated",
        )
        self.assertFalse(
            any(item["direction"] == "worsened" for item in transitions.values())
        )

    def test_report_evidence_refs_match_committed_artifacts(self):
        for entry in self.report["evidence"]:
            if entry["kind"] == "baseline-manifest":
                doc = self.baseline
            elif entry["kind"] == "evaluation-run":
                doc = load_json(
                    FRAMEWORK / "runs" / entry["ref"] / f"{entry['version']}.json"
                )
            else:
                continue
            self.assertEqual(entry["content_hash"], doc["content_hash"])
            self.assertEqual(doc["content_hash"], compute_content_hash(doc))

    def test_approval_record_pins_all_new_artifacts_and_is_non_author(self):
        self.assertEqual(
            validate_schema(self.approval, "approval-record.schema.json"), []
        )
        self.assertEqual(self.approval["status"], "approved")
        self.assertEqual(self.approval["decision"]["outcome"], "approved")
        self.assertEqual(self.approval["approver"]["identity"], "pkking")
        self.assertEqual(self.approval["approver"]["role"], "maintainer")
        self.assertIn("#37", self.approval["review"]["ref"])
        self.assertRegex(self.approval["review"]["commit"], r"^[0-9a-f]{40,64}$")
        self.assertEqual(
            self.approval["content_hash"], compute_content_hash(self.approval)
        )

        expected = [self.baseline, self.report]
        for run_id in self.baseline["repeat_runs"]["run_ids"]:
            expected.append(
                load_json(FRAMEWORK / "runs" / run_id / f"{BASELINE_VERSION}.json")
            )
        for entry in self.report["evidence"]:
            if entry["kind"] == "evaluation-run":
                expected.append(
                    load_json(
                        FRAMEWORK / "runs" / entry["ref"] / f"{entry['version']}.json"
                    )
                )
        pinned = {
            (item["ref"], item["version"], item["content_hash"])
            for item in self.approval["approved_artifacts"]
        }
        not_author = set(self.approval["approver"]["not_author_of"])
        for doc in expected:
            key = (doc["id"], doc["version"], doc["content_hash"])
            self.assertIn(key, pinned)
            self.assertIn(doc["id"], not_author)

    def test_docs_record_weakness_candidate_and_anti_gaming(self):
        text = (
            REPO_ROOT / "docs" / "dimensions" / "code-quality-improvement.md"
        ).read_text(encoding="utf-8")
        for token in (
            "docs/usability/measure_task_scenario.py:94-95",
            "candidate/p1-code-quality-improvement",
            CANDIDATE_REVISION,
            "Over-fragmentation and metric-gaming analysis",
            "No metric gaming",
            "swallowed exception handlers",
            "verification.p1.code-quality-improvement",
        ):
            self.assertIn(token, text)


class P1MetricComparisonTests(unittest.TestCase):
    def _finding(self, ref, status, evidence):
        return {
            "id": "finding." + ref,
            "criterion": {
                "ref": ref,
                "version": "0.1.0",
                "content_hash": "sha256:" + "a" * 64,
            },
            "evaluator": {
                "ref": "evaluator." + ref,
                "version": "0.1.0",
                "content_hash": "sha256:" + "b" * 64,
            },
            "status": status,
            "scope": {"description": "scope"},
            "evidence": evidence,
            "impact": {
                "dimension": "code-quality",
                "severity": "low",
                "rationale": "test",
            },
            "uncertainty": {"level": "low", "sources": ["test"]},
        }

    def test_error_handling_detail_counts_and_new_violation_adverse(self):
        base = [
            self._finding(
                ERROR_HANDLING,
                "failed",
                [
                    {
                        "kind": "source-location",
                        "location": "docs/usability/measure_task_scenario.py:94-95",
                        "observed": "exception handler in `run_baseline` catches `json.JSONDecodeError` and silently swallows the error (body contains no raise and no handling call)",
                    }
                ],
            )
        ]
        candidate = [
            self._finding(
                ERROR_HANDLING,
                "failed",
                [
                    {
                        "kind": "source-location",
                        "location": "framework/tools/other.py:10-11",
                        "observed": "exception handler in `other` catches `ValueError` and silently swallows the error (body contains no raise and no handling call)",
                    }
                ],
            )
        ]
        self.assertEqual(_error_handling_detail(base[0])["swallowed_count"], 1)
        result = compare_findings(base, candidate)
        metrics = {m["id"]: m for m in result["metrics"]}
        self.assertEqual(
            metrics[f"metric.error-handling.explicit.swallowed-exception-handlers"]["delta"],
            0,
        )
        self.assertTrue(
            any(
                item["description"] == "new swallowed-exception or sentinel-return violation"
                and item["severity"] == "high"
                for item in result["adverse"]
            )
        )

    def test_classes_detail_and_new_violating_class_adverse(self):
        base = [
            self._finding(
                CLASSES,
                "failed",
                [
                    {
                        "kind": "metric",
                        "location": "framework/runtime/evaluators/a.py:1-300",
                        "observed": "class `A`: methods=1, lines=300 (limits: methods<=12, lines<=200); EXCEEDS LIMITS: lines 300 > max 200",
                    }
                ],
            )
        ]
        candidate = [
            self._finding(
                CLASSES,
                "failed",
                [
                    {
                        "kind": "metric",
                        "location": "framework/runtime/evaluators/b.py:1-300",
                        "observed": "class `B`: methods=1, lines=300 (limits: methods<=12, lines<=200); EXCEEDS LIMITS: lines 300 > max 200",
                    }
                ],
            )
        ]
        self.assertEqual(_classes_detail(base[0])["violating_count"], 1)
        result = compare_findings(base, candidate)
        self.assertTrue(
            any(
                item["description"] == "new class exceeding approved limits"
                and item["severity"] == "high"
                for item in result["adverse"]
            )
        )


if __name__ == "__main__":
    unittest.main()
