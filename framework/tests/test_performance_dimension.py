"""Stdlib tests for the P1 performance-efficiency dimension (ticket #28)."""

import json
import statistics
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import (  # noqa: E402
    active_evaluator_manifests,
    compute_content_hash,
    verify_manifest,
)
from framework.runtime.runner import run_evaluator  # noqa: E402
from framework.tools import validate_evaluators as ve  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
FIXTURES = FRAMEWORK / "evaluators" / "fixtures"
CASES = FRAMEWORK / "validation" / "cases"
CONFIG_PATH = FRAMEWORK / "validation" / "config.p1.performance.json"
REPORT_PATH = (
    FRAMEWORK / "validation" / "reports" / "report.p1.performance" / "0.1.0.json"
)
APPROVAL_PATH = FRAMEWORK / "approvals" / "approval.p1.performance" / "0.1.0.json"
RECORD_PATH = REPO_ROOT / "performance" / "measurements.json"

PERFORMANCE_CRITERIA = {
    "criterion.performance.measurement.reproducible-baseline": {
        "direction": "measurement-driven-analysis",
        "evaluator": "evaluator.performance.measurement.reproducible-baseline.record",
        "section": "2.5.6 Scientific Method",
        "page": 44,
    },
    "criterion.performance.bottleneck.resource-constraint": {
        "direction": "bottleneck-identification",
        "evaluator": "evaluator.performance.bottleneck.resource-constraint.rubric",
        "section": "2.5.9 The USE Method",
        "page": 47,
    },
    "criterion.performance.efficiency.unit-resource-cost": {
        "direction": "resource-efficiency",
        "evaluator": "evaluator.performance.efficiency.unit-resource-cost.record",
        "section": "2.5.11 Workload Characterization",
        "page": 54,
    },
}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def materialize(case, root):
    for rel, content in case["files"].items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class PerformanceCriteriaTests(unittest.TestCase):
    def test_three_performance_criteria_approved_and_traceable(self):
        for crit_id, spec in PERFORMANCE_CRITERIA.items():
            doc = load_json(FRAMEWORK / "criteria" / crit_id / "0.1.0.json")
            self.assertEqual(doc["kind"], "criterion")
            self.assertEqual(doc["status"], "approved")
            self.assertEqual(doc["version"], "0.1.0")
            self.assertEqual(doc["direction"], spec["direction"])
            self.assertIn("Systems Performance (2nd ed.)", doc["source_ref"])
            self.assertIn(spec["section"], doc["source_ref"])
            self.assertIn(f"p. {spec['page']}", doc["source_ref"])
            self.assertEqual(doc["content_hash"], compute_content_hash(doc))
            def keys(node):
                if isinstance(node, dict):
                    for key, value in node.items():
                        yield key
                        yield from keys(value)
                elif isinstance(node, list):
                    for item in node:
                        yield from keys(item)

            self.assertNotIn("quote", set(keys(doc)))
            prov = doc["principle"]["provenance"]
            self.assertEqual(prov["source"]["isbn"], "978-0-13-682015-4")
            self.assertEqual(prov["page_verification"], "verified")
            self.assertEqual(prov["licensing"]["redistribution"], "paraphrase-only")
            self.assertEqual(doc["operationalization"]["reliably_operationalizable"], True)
            for threshold in doc["criterion"]["heuristic"]["thresholds"]:
                self.assertEqual(threshold["change_control"], "approval-required")

    def test_evaluators_approved_pinned_and_report_matches(self):
        manifests = {
            doc["id"]: doc for _p, doc in active_evaluator_manifests()
        }
        report = load_json(REPORT_PATH)
        config = load_json(CONFIG_PATH)
        self.assertEqual(report["status"], "completed")
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertEqual(report["splits"]["public"]["case_count"], 76)
        self.assertEqual(report["splits"]["heldout"]["case_count"], 36)
        self.assertEqual(
            report["splits"]["heldout"]["pinned_manifest_hash"],
            config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertRegex(
            config["splits"]["heldout"]["pinned_manifest_hash"],
            r"^sha256:[0-9a-f]{64}$",
        )
        self.assertEqual(config["thresholds"]["change_control"], "approval-required")
        for crit_id, spec in PERFORMANCE_CRITERIA.items():
            evaluator_id = spec["evaluator"]
            manifest = manifests[evaluator_id]
            self.assertEqual(manifest["status"], "approved")
            self.assertEqual(manifest["criterion"]["ref"], crit_id)
            self.assertEqual(verify_manifest(manifest), [])
            self.assertTrue(
                any(
                    entry["ref"] == evaluator_id
                    and entry["content_hash"] == manifest["content_hash"]
                    for entry in report["evaluators"]
                )
            )
            self.assertTrue(
                any(
                    entry["ref"] == evaluator_id
                    and entry["content_hash"] == manifest["content_hash"]
                    for entry in config["evaluators"]
                )
            )

    def test_approval_record_pins_new_artifacts_and_non_author(self):
        record = load_json(APPROVAL_PATH)
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertEqual(record["approver"]["identity"], "pkking")
        self.assertEqual(record["approver"]["role"], "maintainer")
        self.assertIn("#28", record["review"]["ref"])
        pinned = {
            (item["ref"], item["version"], item["content_hash"])
            for item in record["approved_artifacts"]
        }
        for crit_id, spec in PERFORMANCE_CRITERIA.items():
            crit = load_json(FRAMEWORK / "criteria" / crit_id / "0.1.0.json")
            manifest = load_json(
                FRAMEWORK / "evaluators" / spec["evaluator"] / "0.1.0.json"
            )
            case_set = load_json(CASES / crit_id / "0.1.0.json")
            for doc in (crit, manifest, case_set):
                self.assertIn((doc["id"], doc["version"], doc["content_hash"]), pinned)
                self.assertIn(doc["id"], record["approver"]["not_author_of"])
        for doc in (load_json(CONFIG_PATH), load_json(REPORT_PATH)):
            self.assertIn((doc["id"], doc["version"], doc["content_hash"]), pinned)


class PerformanceEvaluatorTests(unittest.TestCase):
    def test_fixtures_match_expected_outcomes_and_repeat(self):
        for crit_id, spec in PERFORMANCE_CRITERIA.items():
            evaluator_id = spec["evaluator"]
            expected = {
                "compliant": "passed",
                "violating": "failed",
                "ambiguous": "not-evaluated",
            }
            for fixture, outcome in expected.items():
                root = FIXTURES / evaluator_id / fixture
                first = run_evaluator(evaluator_id, root)
                second = run_evaluator(evaluator_id, root)
                self.assertEqual(first["outcome"], outcome, (evaluator_id, fixture))
                self.assertEqual(
                    json.dumps(first, sort_keys=True),
                    json.dumps(second, sort_keys=True),
                )
                self.assertTrue(first["evidence"])
                self.assertTrue(first["limitations"])
                for item in first["evidence"]:
                    for field in ("kind", "location", "observed", "reproduce"):
                        self.assertTrue(item[field])

    def test_public_cases_match_labels(self):
        config = load_json(CONFIG_PATH)
        sets, errors = ve.load_public_case_sets(CASES, config)
        self.assertEqual(errors, [])
        performance_sets = [
            doc
            for doc in sets
            if doc["criterion"]["ref"] in PERFORMANCE_CRITERIA
        ]
        self.assertEqual(len(performance_sets), 3)
        total = 0
        for doc in performance_sets:
            self.assertEqual(doc["split"], "public")
            self.assertEqual(
                {case["category"] for case in doc["cases"]},
                {"compliant", "violating", "ambiguous", "out-of-scope"},
            )
            evaluator_id = PERFORMANCE_CRITERIA[doc["criterion"]["ref"]]["evaluator"]
            for case in doc["cases"]:
                total += 1
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    materialize(case, root)
                    result = run_evaluator(
                        evaluator_id, root, config=case.get("evaluator_config")
                    )
                self.assertEqual(
                    result["outcome"], case["expected_outcome"], case["id"]
                )
                self.assertEqual(
                    result["handling"]["criterion_definition"],
                    case["expected_definition"],
                    case["id"],
                )
        self.assertEqual(total, 24)

    def test_missing_and_malformed_record_do_not_force_verdicts(self):
        evaluator_id = "evaluator.performance.measurement.reproducible-baseline.record"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# docs only\n", encoding="utf-8")
            result = run_evaluator(evaluator_id, root)
            self.assertEqual(result["outcome"], "not-applicable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("def f():\n    return 1\n")
            (root / "performance").mkdir()
            (root / "performance" / "measurements.json").write_text("{bad json")
            result = run_evaluator(evaluator_id, root)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertTrue(result["handling"]["ambiguous"])

    def test_self_assessment_record_satisfies_all_three_criteria(self):
        record = load_json(RECORD_PATH)
        self.assertEqual(record["schema"], "software-fitness-performance-record/1.0")
        self.assertEqual(
            record["subject"]["user_visible_metric"]["kind"], "user-visible"
        )
        self.assertGreater(record["subject"]["workload"]["units"], 0)
        self.assertEqual(record["conditions"]["baseline"], record["conditions"]["candidate"])
        self.assertEqual(
            record["measurements"]["baseline"]["wall_latency_ms"],
            record["measurements"]["baseline"]["wall_latency_ms"],
        )
        for side in ("baseline", "candidate"):
            samples = record["measurements"][side]["wall_latency_ms"]
            self.assertGreaterEqual(len(samples), 3)
            variability = record["variability"][side]
            self.assertAlmostEqual(variability["min"], min(samples))
            self.assertAlmostEqual(variability["max"], max(samples))
            self.assertAlmostEqual(variability["median"], statistics.median(samples))
            self.assertLessEqual(variability["relative_spread"], 0.25)
        self.assertTrue(
            all(proxy["kind"] == "proxy" for proxy in record["proxy_metrics"])
        )
        self.assertTrue(record["claim"]["baseline_revision"])
        self.assertTrue(record["claim"]["candidate_revision"])
        self.assertNotEqual(
            record["claim"]["baseline_revision"], record["claim"]["candidate_revision"]
        )
        self.assertTrue(
            all(check["passed"] is True for check in record["correctness"]["checks"])
        )
        for crit_id, spec in PERFORMANCE_CRITERIA.items():
            result = run_evaluator(spec["evaluator"], REPO_ROOT)
            self.assertEqual(result["outcome"], "passed", crit_id)
            self.assertEqual(result["handling"]["criterion_definition"], "compliance")

    def test_heldout_pin_missing_reports_unavailable(self):
        config = load_json(CONFIG_PATH)
        info = ve.load_heldout_split(None, config)
        self.assertEqual(info["status"], "unavailable")
        self.assertIn("not provided", info["reason"])
        self.assertEqual(config["splits"]["heldout"]["manifest_filename"], "manifest.p1.performance.json")
        self.assertEqual(config["splits"]["heldout"]["manifest_id"], "heldout.p1.performance")
        self.assertTrue(config["splits"]["heldout"]["required"])
        self.assertEqual(
            config["splits"]["heldout"]["on_hash_mismatch"], "unavailable"
        )


if __name__ == "__main__":
    unittest.main()
