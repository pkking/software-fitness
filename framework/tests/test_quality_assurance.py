"""Stdlib unittest tests for #33 P1 quality-assurance criteria and evaluators."""

import copy
import json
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
from framework.tools import validate as validator  # noqa: E402
from framework.tools import validate_evaluators as ve  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
CRITERIA = FRAMEWORK / "criteria"
EVALUATORS = FRAMEWORK / "evaluators"
VALIDATION = FRAMEWORK / "validation"
APPROVALS = FRAMEWORK / "approvals"
CASES_DIR = VALIDATION / "cases"
CONFIG_PATH = VALIDATION / "config.p1.quality-assurance.json"
REPORT_PATH = VALIDATION / "reports" / "report.p1.quality-assurance" / "0.1.0.json"

CRITERIA_IDS = [
    "criterion.quality-assurance.risk-based-testing",
    "criterion.quality-assurance.regression-prevention",
    "criterion.quality-assurance.feedback-effectiveness",
]
EVALUATORS_IDS = [
    "evaluator.quality-assurance.risk-based-testing.structured",
    "evaluator.quality-assurance.regression-prevention.structured",
    "evaluator.quality-assurance.feedback-effectiveness.structured",
]
CASE_SET_IDS = [
    "cases.public.qa-risk",
    "cases.public.qa-regression",
    "cases.public.qa-feedback",
]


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


def make_synthetic_heldout(root, public_sets):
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
        "id": "heldout.p1.v1",
        "version": "0.1.0",
        "split": "heldout",
        "source_branch": "heldout/p1-quality-assurance",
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
    (root / "manifest.p1.v1.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return root, manifest


class QualityAssuranceCriteriaTests(unittest.TestCase):
    def test_three_approved_criteria_with_provenance_and_no_quote_fields(self):
        for cid in CRITERIA_IDS:
            path = CRITERIA / cid / "0.1.0.json"
            doc = load_json(path)
            self.assertEqual(doc["kind"], "criterion")
            self.assertEqual(doc["status"], "approved")
            self.assertEqual(doc["version"], "0.1.0")
            self.assertEqual(doc["direction"], cid.split("quality-assurance.")[1])
            self.assertIn("Software Engineering at Google (1st ed.)", doc["source_ref"])
            self.assertTrue(doc["source_claim"])
            provenance = doc["principle"]["provenance"]
            self.assertEqual(provenance["source"]["authors"][:3], [
                "Titus Winters",
                "Tom Manshreck",
                "Hyrum Wright",
            ])
            self.assertEqual(provenance["source"]["isbn"], "978-1-492-08279-8")
            self.assertEqual(provenance["page_verification"], "verified")
            self.assertEqual(provenance["licensing"]["redistribution"], "paraphrase-only")
            self.assertFalse(validator.find_key(doc, "quote"))
            thresholds = doc["criterion"]["heuristic"]["thresholds"]
            self.assertTrue(thresholds)
            self.assertTrue(
                all(item["change_control"] == "approval-required" for item in thresholds)
            )
            self.assertTrue(doc["criterion"]["definitions"]["ambiguous_cases"])

    def test_supporting_source_reference_is_paraphrased_bibliographic_only(self):
        texts = [
            load_json(CRITERIA / cid / "0.1.0.json")["principle"]["interpretation"]
            for cid in CRITERIA_IDS
        ]
        joined = "\n".join(texts)
        self.assertIn("How Google Tests Software (1st ed.)", joined)
        for section in ('Ch. 2 "The Software Engineer in Test"', 'Ch. 3 "The Test Engineer"'):
            self.assertIn(section, joined)


class QualityAssuranceEvaluatorTests(unittest.TestCase):
    def test_three_approved_evaluators_verify_and_are_active(self):
        active = {doc["id"]: doc for _p, doc in active_evaluator_manifests()}
        for eid in EVALUATORS_IDS:
            self.assertIn(eid, active)
            doc = active[eid]
            self.assertEqual(doc["status"], "approved")
            self.assertEqual(verify_manifest(doc), [])
            self.assertEqual(doc["evaluator_kind"], "deterministic")
            self.assertTrue(doc["outputs"]["limitations"]["must_report"])
            self.assertTrue(doc["outputs"]["limitations"]["cannot_evaluate_when"])
            self.assertEqual(
                doc["validation"]["evidence_ref"],
                "framework/validation/reports/report.p1.quality-assurance/0.1.0.json",
            )

    def test_fixtures_produce_expected_outcomes(self):
        expected = {
            "compliant": "passed",
            "violating": "failed",
            "ambiguous": "not-evaluated",
        }
        for eid in EVALUATORS_IDS:
            for name, outcome in expected.items():
                target = EVALUATORS / "fixtures" / eid / name
                result = run_evaluator(eid, target)
                self.assertEqual(result["outcome"], outcome, f"{eid}/{name}")
                self.assertTrue(result["evidence"])
                self.assertTrue(result["limitations"])

    def test_repository_qa_evidence_passes_all_three_evaluators(self):
        for eid in EVALUATORS_IDS:
            result = run_evaluator(eid, REPO_ROOT)
            self.assertEqual(result["outcome"], "passed", eid)
            self.assertEqual(result["handling"]["criterion_definition"], "compliance")

    def test_coverage_only_and_flaky_signals_are_not_accepted_as_pass(self):
        cases = {
            EVALUATORS_IDS[0]: "violating",
            EVALUATORS_IDS[1]: "ambiguous",
            EVALUATORS_IDS[2]: "violating",
        }
        for eid, fixture in cases.items():
            result = run_evaluator(eid, EVALUATORS / "fixtures" / eid / fixture)
            self.assertNotEqual(result["outcome"], "passed", eid)


class QualityAssuranceValidationTests(unittest.TestCase):
    def test_public_case_sets_cover_three_criteria_and_four_categories(self):
        config = load_json(CONFIG_PATH)
        sets, errors = ve.load_public_case_sets(CASES_DIR, config)
        self.assertEqual(errors, [])
        self.assertEqual(len(sets), 3)
        self.assertEqual({doc["id"] for doc in sets}, set(CASE_SET_IDS))
        total = 0
        for doc in sets:
            categories = {case["category"] for case in doc["cases"]}
            self.assertEqual(
                categories,
                {"compliant", "violating", "ambiguous", "out-of-scope"},
                doc["id"],
            )
            for case in doc["cases"]:
                self.assertEqual(
                    case["expected_outcome"],
                    ve.DEFINITION_TO_OUTCOME[case["expected_definition"]],
                )
                self.assertTrue(all(isinstance(v, str) for v in case["files"].values()))
                total += 1
        self.assertEqual(total, 18)
        self.assertEqual(config["splits"]["public"]["case_count"], 18)

    def test_heldout_pin_and_missing_checkout_never_pass(self):
        config = load_json(CONFIG_PATH)
        self.assertRegex(
            config["splits"]["heldout"]["pinned_manifest_hash"],
            r"^sha256:[0-9a-f]{64}$",
        )
        self.assertEqual(config["splits"]["heldout"]["branch"], "heldout/p1-quality-assurance")
        info = ve.load_heldout_split(None, config)
        self.assertEqual(info["status"], "unavailable")
        report = ve.run_validation(config, CASES_DIR, None, ticket="#33")
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["splits"]["public"]["overall"]["total_cases"], 18)
        self.assertEqual(report["splits"]["public"]["overall"]["agreement"], 1.0)
        self.assertFalse(report["threshold_results"]["all_required_passed"])

    def test_full_run_with_synthetic_heldout_passes_thresholds(self):
        config = load_json(CONFIG_PATH)
        public_sets, _ = ve.load_public_case_sets(CASES_DIR, config)
        with tempfile.TemporaryDirectory() as tmp:
            root, manifest = make_synthetic_heldout(tmp, public_sets)
            cfg = copy.deepcopy(config)
            cfg["splits"]["heldout"]["pinned_manifest_hash"] = manifest["content_hash"]
            cfg["splits"]["heldout"]["case_count"] = manifest["case_count"]
            cfg["content_hash"] = compute_content_hash(cfg)
            report = ve.run_validation(cfg, CASES_DIR, root, ticket="#33")
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["splits"]["heldout"]["overall"]["agreement"], 1.0)
            self.assertTrue(report["threshold_results"]["all_required_passed"])

    def test_committed_report_metrics_and_pins(self):
        report = load_json(REPORT_PATH)
        config = load_json(CONFIG_PATH)
        self.assertEqual(report["kind"], "validation-report")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["ticket"], "#33")
        self.assertEqual(report["config"]["ref"], config["id"])
        self.assertEqual(report["config"]["content_hash"], config["content_hash"])
        self.assertEqual(
            report["splits"]["heldout"]["pinned_manifest_hash"],
            config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertEqual(report["splits"]["public"]["case_count"], 18)
        self.assertEqual(report["splits"]["heldout"]["case_count"], 12)
        self.assertEqual(report["overall"]["metrics"]["total_cases"], 30)
        self.assertEqual(report["splits"]["public"]["overall"]["agreement"], 1.0)
        self.assertEqual(report["splits"]["heldout"]["overall"]["agreement"], 1.0)
        self.assertEqual(report["overall"]["metrics"]["false_positives"], 0)
        self.assertEqual(report["overall"]["metrics"]["false_negatives"], 0)
        self.assertEqual(report["overall"]["metrics"]["repeatability"]["rate"], 1.0)
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertNotIn("case_results", report["splits"]["heldout"])


class QualityAssuranceGovernanceTests(unittest.TestCase):
    def test_approval_record_pins_new_artifacts_and_notes_runtime_changes(self):
        record = load_json(APPROVALS / "approval.p1.quality-assurance" / "0.1.0.json")
        self.assertEqual(record["kind"], "approval-record")
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertEqual(record["approver"]["identity"], "pkking")
        self.assertEqual(record["approver"]["role"], "maintainer")
        self.assertIn("#33", record["review"]["ref"])
        self.assertRegex(record["review"]["commit"], r"^[0-9a-f]{40,64}$")
        not_author = set(record["approver"].get("not_author_of", []))
        for expected in CRITERIA_IDS + EVALUATORS_IDS + CASE_SET_IDS:
            self.assertIn(expected, not_author)
        self.assertIn("validation.config.p1.quality-assurance", not_author)
        self.assertIn("report.p1.quality-assurance", not_author)
        self.assertIn("heldout.p1.v1", not_author)

        approved = record["approved_artifacts"]
        for cid in CRITERIA_IDS:
            self.assertTrue(has_ref(approved, load_json(CRITERIA / cid / "0.1.0.json")))
        for eid in EVALUATORS_IDS:
            self.assertTrue(has_ref(approved, load_json(EVALUATORS / eid / "0.1.0.json")))
        self.assertTrue(has_ref(approved, load_json(CONFIG_PATH)))
        self.assertTrue(has_ref(approved, load_json(REPORT_PATH)))
        for sid, cid in zip(CASE_SET_IDS, CRITERIA_IDS):
            self.assertTrue(
                has_ref(approved, load_json(CASES_DIR / cid / "0.1.0.json"))
            )
        notes = record["review"].get("notes", "")
        for path in [
            "framework/runtime/evaluators/qa_common.py",
            "framework/runtime/evaluators/risk_based_testing.py",
            "framework/runtime/evaluators/regression_prevention.py",
            "framework/runtime/evaluators/feedback_effectiveness.py",
            "framework/runtime/evaluators/__init__.py",
            "framework/tools/validate.py",
            "framework/tools/validate_evaluators.py",
            "framework/tools/content_hash.py",
        ]:
            self.assertIn(path, notes)

    def test_docs_dimension_declares_limitations_and_unsupported_items(self):
        doc_path = REPO_ROOT / "docs" / "dimensions" / "quality-assurance.md"
        text = doc_path.read_text(encoding="utf-8")
        for phrase in [
            "Risk-based testing",
            "Regression prevention",
            "Feedback speed/reliability",
            "Test-effectiveness",
            "Limitations",
            "Unsupported",
            "978-1-492-08279-8",
            "978-0-321-80302-3",
        ]:
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
