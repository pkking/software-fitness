"""Stdlib unittest tests for the #21 validation harness, metrics, and split protection."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import compute_content_hash  # noqa: E402
from framework.tools import validate_evaluators as ve  # noqa: E402

CONFIG_PATH = REPO_ROOT / "framework" / "validation" / "config.p0.json"
CASES_DIR = REPO_ROOT / "framework" / "validation" / "cases"
REPORT_PATH = (
    REPO_ROOT
    / "framework"
    / "validation"
    / "reports"
    / "report.p0.baseline"
    / "0.1.0.json"
)
TOOL_PATH = REPO_ROOT / "framework" / "tools" / "validate_evaluators.py"


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def make_synthetic_heldout(root, public_sets):
    """Build a temp held-out split from public sets (test fixture only, never committed)."""
    root = Path(root)
    entries = []
    total = 0
    for public_doc in public_sets:
        doc = copy.deepcopy(public_doc)
        doc["id"] = doc["id"].replace("cases.public.", "cases.heldout.")
        doc["split"] = "heldout"
        doc["content_hash"] = ""
        doc["content_hash"] = compute_content_hash(doc)
        rel_path = Path("cases") / doc["criterion"]["ref"] / f"{doc['version']}.json"
        out_path = root / rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        entries.append(
            {
                "path": rel_path.as_posix(),
                "id": doc["id"],
                "criterion_ref": doc["criterion"]["ref"],
                "criterion_version": doc["criterion"]["version"],
                "content_hash": doc["content_hash"],
                "case_count": len(doc["cases"]),
            }
        )
        total += len(doc["cases"])
    manifest = {
        "kind": "heldout-manifest",
        "schema_version": "1.0",
        "id": "heldout.p0.v1",
        "version": "0.1.0",
        "split": "heldout",
        "source_branch": "heldout/p0-v1",
        "protection": {
            "storage": "synthetic test fixture",
            "on_hash_mismatch": "unavailable",
            "residual_limitation": "test fixture only",
        },
        "case_sets": entries,
        "case_count": total,
        "content_hash": "",
    }
    manifest["content_hash"] = compute_content_hash(manifest)
    (root / "manifest.p0.v1.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return root, manifest


class ValidationCaseSetTests(unittest.TestCase):
    def test_public_case_sets_cover_six_criteria_and_four_categories(self):
        config = load_config()
        sets, errors = ve.load_public_case_sets(CASES_DIR, config)
        self.assertEqual(errors, [])
        self.assertEqual(len(sets), 6)
        criteria = {doc["criterion"]["ref"] for doc in sets}
        self.assertEqual(len(criteria), 6)
        total = 0
        for doc in sets:
            categories = {case["category"] for case in doc["cases"]}
            self.assertEqual(
                categories,
                {"compliant", "violating", "ambiguous", "out-of-scope"},
                doc["id"],
            )
            self.assertTrue(doc["labeling"]["labeler"]["identity"])
            self.assertTrue(doc["labeling"]["process"])
            self.assertTrue(doc["labeling"]["independence"])
            for case in doc["cases"]:
                self.assertIn(case["expected_outcome"], ve.OUTCOMES)
                self.assertEqual(
                    case["expected_outcome"],
                    ve.DEFINITION_TO_OUTCOME[case["expected_definition"]],
                )
                self.assertTrue(case["criterion_clause"])
                self.assertTrue(case["rationale"])
                self.assertTrue(case["files"])
                total += 1
        self.assertEqual(total, config["splits"]["public"]["case_count"])

    def test_config_pins_thresholds_change_control_and_heldout_hash(self):
        config = load_config()
        self.assertEqual(config["thresholds"]["change_control"], "approval-required")
        self.assertEqual(config["splits"]["heldout"]["on_hash_mismatch"], "unavailable")
        self.assertEqual(
            config["protection"]["on_missing_or_hash_mismatch"], "unavailable"
        )
        self.assertRegex(
            config["splits"]["heldout"]["pinned_manifest_hash"],
            r"^sha256:[0-9a-f]{64}$",
        )
        self.assertTrue(config["splits"]["heldout"]["required"])


class MetricsTests(unittest.TestCase):
    def _record(self, expected, actual, category, repeatable=True):
        return {
            "case_id": f"{category}-{expected}-{actual}",
            "category": category,
            "expected_outcome": expected,
            "actual_outcome": actual,
            "expected_definition": "compliance",
            "actual_definition": "compliance",
            "match": expected == actual,
            "repeatable": repeatable,
        }

    def test_metrics_false_positives_negatives_unknown_and_out_of_scope(self):
        records = [
            self._record("passed", "failed", "compliant"),  # false positive
            self._record("failed", "passed", "violating"),  # false negative
            self._record("passed", "not-evaluated", "compliant"),  # unexpected unknown
            self._record("failed", "failed", "violating"),  # match
            self._record("not-evaluated", "failed", "ambiguous"),  # ambiguous forced
            self._record("not-applicable", "passed", "out-of-scope"),  # out forced
            self._record("not-applicable", "not-applicable", "out-of-scope"),
            self._record("passed", "passed", "compliant", repeatable=False),
        ]
        metrics = ve.compute_metrics(records)
        self.assertEqual(metrics["total_cases"], 8)
        # Actual failed on compliant (FP) and on ambiguous (forced verdict also FP).
        self.assertEqual(metrics["false_positives"], 2)
        self.assertEqual(metrics["false_negatives"], 1)
        self.assertEqual(metrics["unexpected_unknown_outcomes"], 1)
        self.assertEqual(metrics["unknown_outcomes"], 1)
        self.assertEqual(metrics["ambiguous_forced_verdicts"], 1)
        self.assertEqual(metrics["out_of_scope_forced_verdicts"], 1)
        self.assertEqual(metrics["out_of_scope_mishandled"], 1)
        self.assertEqual(metrics["matches"], 3)
        self.assertAlmostEqual(metrics["agreement"], 3 / 8, places=6)
        self.assertEqual(metrics["repeatability"]["repeatable"], 7)
        self.assertAlmostEqual(metrics["repeatability"]["rate"], 7 / 8, places=6)
        self.assertEqual(metrics["confusion_matrix"]["passed"]["failed"], 1)
        self.assertEqual(metrics["category_counts"]["compliant"], 3)
        self.assertEqual(
            metrics["agreement_by_category"]["out-of-scope"]["total"], 2
        )

    def test_metrics_handle_empty_record_set(self):
        metrics = ve.compute_metrics([])
        self.assertEqual(metrics["total_cases"], 0)
        self.assertIsNone(metrics["agreement"])
        self.assertIsNone(metrics["repeatability"]["rate"])


class HeldoutProtectionTests(unittest.TestCase):
    def test_missing_heldout_reports_unavailable(self):
        config = load_config()
        info = ve.load_heldout_split(None, config)
        self.assertEqual(info["status"], "unavailable")
        self.assertIn("not provided", info["reason"])

    def test_valid_heldout_checkout_verifies_manifest_and_case_sets(self):
        config = load_config()
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            info = ve.load_heldout_split(root, cfg)
            self.assertEqual(info["status"], "available", info.get("reason"))
            self.assertEqual(info["verification"]["manifest_hash"], "ok")
            self.assertTrue(
                all(e["status"] == "ok" for e in info["verification"]["case_sets"])
            )

    def test_tampered_manifest_hash_reports_unavailable(self):
        config = load_config()
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            # Tamper the manifest and refresh its own hash so only the pin catches it.
            manifest_path = root / "manifest.p0.v1.json"
            tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
            tampered["source_branch"] = "tampered"
            tampered["content_hash"] = compute_content_hash(tampered)
            manifest_path.write_text(json.dumps(tampered, indent=2), encoding="utf-8")
            info = ve.load_heldout_split(root, cfg)
            self.assertEqual(info["status"], "unavailable")
            self.assertIn("manifest hash mismatch", info["reason"])

    def test_tampered_case_set_hash_reports_unavailable(self):
        config = load_config()
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            case_path = root / manifest["case_sets"][0]["path"]
            doc = json.loads(case_path.read_text(encoding="utf-8"))
            doc["cases"][0]["rationale"] += " tampered"
            case_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            info = ve.load_heldout_split(root, cfg)
            self.assertEqual(info["status"], "unavailable")
            self.assertIn("stale", info["reason"])

    def test_missing_case_set_reports_unavailable(self):
        config = load_config()
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            (root / manifest["case_sets"][0]["path"]).unlink()
            info = ve.load_heldout_split(root, cfg)
            self.assertEqual(info["status"], "unavailable")
            self.assertIn("missing", info["reason"])


class HarnessTests(unittest.TestCase):
    def test_public_only_run_reports_heldout_unavailable_and_does_not_pass(self):
        config = load_config()
        report = ve.run_validation(config, CASES_DIR, None)
        self.assertEqual(report["status"], "partial")
        public = report["splits"]["public"]
        self.assertEqual(public["status"], "available")
        self.assertEqual(public["overall"]["total_cases"], 52)
        self.assertEqual(public["overall"]["agreement"], 1.0)
        self.assertEqual(public["overall"]["false_positives"], 0)
        self.assertEqual(public["overall"]["false_negatives"], 0)
        self.assertEqual(public["overall"]["repeatability"]["rate"], 1.0)
        heldout = report["splits"]["heldout"]
        self.assertEqual(heldout["status"], "unavailable")
        self.assertIn("not provided", heldout["reason"])
        tr = report["threshold_results"]
        self.assertTrue(tr["public"]["passed"])
        self.assertEqual(tr["heldout"]["status"], "unavailable")
        self.assertFalse(tr["heldout"]["passed"])
        self.assertFalse(tr["overall"]["passed"])
        self.assertFalse(tr["all_required_passed"])

    def test_full_run_with_synthetic_heldout_passes_thresholds(self):
        config = load_config()
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            cfg["splits"]["heldout"]["case_count"] = manifest["case_count"]
            cfg["content_hash"] = compute_content_hash(cfg)
            report = ve.run_validation(cfg, CASES_DIR, root)
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["splits"]["heldout"]["status"], "available")
            self.assertEqual(
                report["splits"]["heldout"]["overall"]["agreement"], 1.0
            )
            self.assertTrue(report["threshold_results"]["all_required_passed"])
            self.assertNotIn("case_results", report["splits"]["heldout"])

    def test_cli_writes_report_json_and_text_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            report_path = Path(tmp) / "report.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(TOOL_PATH),
                    "--config",
                    str(CONFIG_PATH),
                    "--cases-dir",
                    str(CASES_DIR),
                    "--report-out",
                    str(report_path),
                    "--format",
                    "text",
                ],
                capture_output=True,
                text=True,
                cwd=str(REPO_ROOT),
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("PUBLIC split: available", proc.stdout)
            self.assertIn("HELDOUT split: unavailable", proc.stdout)
            self.assertIn("all_required_passed=False", proc.stdout)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["kind"], "validation-report")
            self.assertEqual(report["status"], "partial")


class CommittedBaselineReportTests(unittest.TestCase):
    def test_committed_baseline_report_metrics_and_pins(self):
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        config = load_config()
        self.assertEqual(report["kind"], "validation-report")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["config"]["ref"], config["id"])
        self.assertEqual(report["config"]["content_hash"], config["content_hash"])
        self.assertEqual(
            report["splits"]["heldout"]["pinned_manifest_hash"],
            config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertEqual(report["splits"]["public"]["overall"]["agreement"], 1.0)
        self.assertEqual(report["splits"]["heldout"]["overall"]["agreement"], 1.0)
        self.assertEqual(report["overall"]["metrics"]["total_cases"], 76)
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        # Held-out case-level details must not be copied onto main.
        self.assertNotIn("case_results", report["splits"]["heldout"])


if __name__ == "__main__":
    unittest.main()
