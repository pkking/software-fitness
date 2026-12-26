"""Stdlib unittest tests for P1 code-quality criteria, evaluators, and validation (#29)."""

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
    load_criterion,
    load_evaluator_manifest,
    verify_manifest,
)
from framework.runtime.runner import run_demo, run_evaluator  # noqa: E402
from framework.tools import validate_evaluators as ve  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
FIXTURES = FRAMEWORK / "evaluators" / "fixtures"
CONFIG_PATH = FRAMEWORK / "validation" / "config.p1-code-quality.json"
CASES_DIR = FRAMEWORK / "validation" / "cases"
REPORT_PATH = (
    FRAMEWORK
    / "validation"
    / "reports"
    / "report.p1.code-quality"
    / "0.1.0.json"
)
APPROVAL_PATH = (
    FRAMEWORK / "approvals" / "approval.p1.code-quality" / "0.1.0.json"
)

ERROR_HANDLING = "evaluator.code-quality.error-handling.explicit.rubric"
CLASSES = "evaluator.code-quality.classes.small-cohesive.ast"
BOY_SCOUT = "evaluator.code-quality.boy-scout.improvement.unsupported"
EVALUATORS = [ERROR_HANDLING, CLASSES, BOY_SCOUT]
CRITERIA = [
    "criterion.code-quality.error-handling.explicit",
    "criterion.code-quality.classes.small-cohesive",
    "criterion.code-quality.boy-scout.improvement",
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def make_target(tmp, files):
    root = Path(tmp)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


class CodeQualityP1ArtifactTests(unittest.TestCase):
    def test_three_criteria_approved_with_verified_provenance(self):
        directions = set()
        for ref in CRITERIA:
            criterion = load_criterion(ref, "0.1.0")
            self.assertEqual(criterion["status"], "approved")
            self.assertEqual(criterion["authority"]["attribution"], "project")
            directions.add(criterion["direction"])
            provenance = criterion["principle"]["provenance"]
            self.assertEqual(provenance["page_verification"], "verified")
            self.assertIsInstance(provenance["page"], int)
            self.assertEqual(
                provenance["licensing"]["redistribution"], "paraphrase-only"
            )
            self.assertEqual(criterion["content_hash"], compute_content_hash(criterion))
            self.assertNotIn("quote", criterion)
            thresholds = criterion["criterion"]["heuristic"]["thresholds"]
            self.assertTrue(thresholds)
            for threshold in thresholds:
                self.assertEqual(threshold["change_control"], "approval-required")

        self.assertEqual(
            directions,
            {"error-handling", "cohesion-responsibility", "context-sensitive"},
        )

    def test_boy_scout_declared_context_required_not_operationalizable(self):
        criterion = load_criterion(
            "criterion.code-quality.boy-scout.improvement", "0.1.0"
        )
        op = criterion["operationalization"]
        self.assertEqual(op["hint"], "context-required")
        self.assertFalse(op["reliably_operationalizable"])
        self.assertTrue(op.get("why_not_operationalizable"))
        self.assertTrue(op.get("required_context"))
        self.assertIn(
            "No automatic pass/fail rule is manufactured",
            criterion["criterion"]["derived_rule"],
        )

    def test_three_evaluators_approved_and_verified(self):
        active = {doc["id"]: doc for _path, doc in active_evaluator_manifests()}
        for evaluator_id in EVALUATORS:
            self.assertIn(evaluator_id, active)
            manifest = active[evaluator_id]
            self.assertEqual(manifest["status"], "approved")
            self.assertEqual(verify_manifest(manifest), [])
            self.assertEqual(manifest["content_hash"], compute_content_hash(manifest))
            criterion = load_criterion(
                manifest["criterion"]["ref"], manifest["criterion"]["version"]
            )
            self.assertEqual(
                manifest["criterion"]["content_hash"], criterion["content_hash"]
            )
            self.assertEqual(
                manifest["validation"]["evidence_ref"],
                "framework/validation/reports/report.p1.code-quality/0.1.0.json",
            )

    def test_config_selects_dimension_scoped_manifests(self):
        config = load_json(CONFIG_PATH)
        manifests = ve.select_config_manifests(config)
        self.assertEqual(
            sorted(doc["id"] for _path, doc in manifests), sorted(EVALUATORS)
        )
        p0_config = load_json(FRAMEWORK / "validation" / "config.p0.json")
        p0_manifests = ve.select_config_manifests(p0_config)
        self.assertEqual(len(p0_manifests), 6)
        for _path, doc in p0_manifests:
            self.assertTrue(
                doc["criterion"]["ref"].startswith("criterion.code-quality.")
            )

    def test_public_cases_cover_three_criteria_and_four_categories(self):
        config = load_json(CONFIG_PATH)
        sets, errors = ve.load_public_case_sets(CASES_DIR, config)
        self.assertEqual(errors, [])
        self.assertEqual(len(sets), 3)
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
        self.assertEqual(total, 28)

    def test_heldout_pin_and_missing_split_is_unavailable(self):
        config = load_json(CONFIG_PATH)
        heldout = config["splits"]["heldout"]
        self.assertEqual(heldout["branch"], "heldout/p1-code-quality")
        self.assertEqual(heldout["manifest_id"], "heldout.p1.code-quality")
        self.assertEqual(heldout["case_count"], 12)
        self.assertEqual(heldout["on_hash_mismatch"], "unavailable")
        self.assertTrue(heldout["required"])
        self.assertRegex(
            heldout["pinned_manifest_hash"], r"^sha256:[0-9a-f]{64}$"
        )
        missing = ve.load_heldout_split(None, config)
        self.assertEqual(missing["status"], "unavailable")
        wrong = ve.load_heldout_split("/nonexistent/heldout", config)
        self.assertEqual(wrong["status"], "unavailable")
        self.assertFalse(
            ve.evaluate_thresholds(
                None, config["thresholds"]["heldout"], status="unavailable"
            )["passed"]
        )

    def test_validation_report_passes_public_and_heldout_thresholds(self):
        report = load_json(REPORT_PATH)
        config = load_json(CONFIG_PATH)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["ticket"], "#29")
        self.assertEqual(
            report["config"]["content_hash"], config["content_hash"]
        )
        self.assertEqual(report["splits"]["public"]["case_count"], 28)
        self.assertEqual(report["splits"]["heldout"]["case_count"], 12)
        self.assertEqual(report["splits"]["heldout"]["status"], "available")
        self.assertEqual(
            report["splits"]["heldout"]["pinned_manifest_hash"],
            config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        overall = report["overall"]["metrics"]
        self.assertEqual(overall["total_cases"], 40)
        self.assertEqual(overall["agreement"], 1.0)
        self.assertEqual(overall["false_positives"], 0)
        self.assertEqual(overall["false_negatives"], 0)
        self.assertEqual(overall["repeatability"]["rate"], 1.0)
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertEqual(
            report["threshold_results"]["change_control"], "approval-required"
        )
        evaluator_refs = {entry["ref"] for entry in report["evaluators"]}
        self.assertEqual(evaluator_refs, set(EVALUATORS))
        criterion_refs = {entry["ref"] for entry in report["criteria"]}
        self.assertEqual(criterion_refs, set(CRITERIA))

    def test_approval_record_pins_new_artifacts_and_non_json_paths(self):
        record = load_json(APPROVAL_PATH)
        config = load_json(CONFIG_PATH)
        report = load_json(REPORT_PATH)
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertIsNone(record["previous_version"])
        self.assertEqual(record["approver"]["identity"], "pkking")
        self.assertEqual(record["approver"]["role"], "maintainer")
        self.assertIn("#29", record["review"]["ref"])
        self.assertRegex(record["review"]["commit"], r"^[0-9a-f]{40,64}$")
        self.assertTrue(record["decision"].get("conditions"))

        pinned = {
            (item["ref"], item["version"], item["content_hash"])
            for item in record["approved_artifacts"]
        }
        for ref in CRITERIA:
            criterion = load_criterion(ref, "0.1.0")
            self.assertIn(
                (ref, "0.1.0", criterion["content_hash"]), pinned
            )
            self.assertIn(ref, record["approver"]["not_author_of"])
        for evaluator_id in EVALUATORS:
            manifest = load_evaluator_manifest(evaluator_id, "0.1.0")
            self.assertIn(
                (evaluator_id, "0.1.0", manifest["content_hash"]), pinned
            )
            self.assertIn(evaluator_id, record["approver"]["not_author_of"])
        for case_set in config["splits"]["public"]["case_sets"]:
            self.assertIn(
                (case_set["ref"], case_set["version"], case_set["content_hash"]),
                pinned,
            )
        self.assertIn(
            (config["id"], config["version"], config["content_hash"]), pinned
        )
        self.assertIn(
            (report["id"], report["version"], report["content_hash"]), pinned
        )
        self.assertIn(config["id"], record["approver"]["not_author_of"])
        self.assertIn(report["id"], record["approver"]["not_author_of"])

        notes = record["review"]["notes"]
        for path in (
            "framework/runtime/evaluators/__init__.py",
            "framework/runtime/evaluators/error_handling.py",
            "framework/runtime/evaluators/classes_cohesion.py",
            "framework/runtime/evaluators/boy_scout.py",
        ):
            self.assertIn(path, notes)
        self.assertIn(config["splits"]["heldout"]["pinned_manifest_hash"], notes)


class ErrorHandlingEvaluatorTests(unittest.TestCase):
    def test_compliant_explicit_handler_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {
                    "src/io.py": (
                        "def read_config(path):\n"
                        "    try:\n"
                        "        return path.read_text()\n"
                        "    except OSError as exc:\n"
                        "        log_error(str(exc))\n"
                        "        raise\n"
                    )
                },
            )
            result = run_evaluator(ERROR_HANDLING, target)
            self.assertEqual(result["outcome"], "passed")

    def test_swallowed_handler_and_sentinels_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {"src/store.py": "def save(record, path):\n    try:\n        path.write_text(record)\n    except:\n        pass\n"},
            )
            self.assertEqual(run_evaluator(ERROR_HANDLING, target)["outcome"], "failed")
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp, {"src/count.py": "def parse_count(text):\n    if not text:\n        return -1\n    return int(text)\n"}
            )
            self.assertEqual(run_evaluator(ERROR_HANDLING, target)["outcome"], "failed")
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp, {"src/item.py": "def locate(items, key) -> str:\n    for item in items:\n        if item.key == key:\n            return item.value\n    return None\n"}
            )
            self.assertEqual(run_evaluator(ERROR_HANDLING, target)["outcome"], "failed")

    def test_documented_optional_and_exception_record_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {
                    "src/users.py": "from typing import Optional\n\ndef find(users, uid) -> Optional[str]:\n    for user in users:\n        if user.id == uid:\n            return user.name\n    return None\n"
                },
            )
            self.assertEqual(run_evaluator(ERROR_HANDLING, target)["outcome"], "passed")
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {"src/api.py": "def parse(payload):\n    try:\n        return decode(payload)\n    except ValueError:\n        return None\n"},
            )
            self.assertEqual(run_evaluator(ERROR_HANDLING, target)["outcome"], "failed")
            config = {
                "exceptions": [
                    {
                        "id": "exception.boundary-translation",
                        "function": "src/api.py::parse",
                        "justification": "API boundary translation.",
                    }
                ]
            }
            result = run_evaluator(ERROR_HANDLING, target, config=config)
            self.assertEqual(result["outcome"], "passed")
            self.assertTrue(
                any("exception.boundary-translation" in e["observed"] for e in result["evidence"])
            )

    def test_unannotated_none_and_parse_failures_do_not_claim_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp, {"src/lookup.py": "def find(items, key):\n    for item in items:\n        if item.key == key:\n            return item\n    return None\n"}
            )
            result = run_evaluator(ERROR_HANDLING, target)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertEqual(
                result["handling"]["criterion_definition"], "insufficient_evidence"
            )
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {"src/ok.py": "def tiny(v):\n    return v\n", "src/broken.py": "def broken(:\n    pass\n"},
            )
            self.assertEqual(
                run_evaluator(ERROR_HANDLING, target)["outcome"], "not-evaluated"
            )
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/broken.py": "def broken(:\n    pass\n"})
            self.assertEqual(
                run_evaluator(ERROR_HANDLING, target)["outcome"], "unavailable"
            )

    def test_non_python_and_docs_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/app.js": "export function run() {}\n"})
            result = run_evaluator(ERROR_HANDLING, target)
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(result["handling"]["unsupported"])
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"docs/guide.md": "# docs\n"})
            self.assertEqual(
                run_evaluator(ERROR_HANDLING, target)["outcome"], "not-applicable"
            )


class ClassesEvaluatorTests(unittest.TestCase):
    def test_boundary_limits_and_exception_record(self):
        methods = "\n".join(
            f"    def step_{i:02d}(self, value):\n        return value + {i}\n"
            for i in range(1, 13)
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/boundary.py": f"class Boundary:\n{methods}"})
            result = run_evaluator(CLASSES, target)
            self.assertEqual(result["outcome"], "passed")
        methods14 = "\n".join(
            f"    def step_{i:02d}(self, value):\n        return value + {i}\n"
            for i in range(1, 15)
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/legacy.py": f"class Legacy:\n{methods14}"})
            self.assertEqual(run_evaluator(CLASSES, target)["outcome"], "failed")
            config = {
                "exceptions": [
                    {
                        "id": "exception.legacy-approved",
                        "class": "src/legacy.py::Legacy",
                        "justification": "Legacy approved.",
                    }
                ]
            }
            result = run_evaluator(CLASSES, target, config=config)
            self.assertEqual(result["outcome"], "passed")
            self.assertTrue(
                any("exception.legacy-approved" in e["observed"] for e in result["evidence"])
            )

    def test_line_limit_violation_and_parse_handling(self):
        long_body = "\n".join(f"        total += {i}" for i in range(1, 206))
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {"src/long.py": f"class Long:\n    def accumulate(self):\n        total = 0\n{long_body}\n        return total\n"},
            )
            self.assertEqual(run_evaluator(CLASSES, target)["outcome"], "failed")
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(
                tmp,
                {"src/ok.py": "class Tiny:\n    def value(self):\n        return 1\n", "src/broken.py": "class Broken(:\n    pass\n"},
            )
            self.assertEqual(run_evaluator(CLASSES, target)["outcome"], "not-evaluated")
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/broken.py": "class Broken(:\n    pass\n"})
            self.assertEqual(run_evaluator(CLASSES, target)["outcome"], "unavailable")

    def test_no_classes_is_not_applicable(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            result = run_evaluator(CLASSES, target)
            self.assertEqual(result["outcome"], "not-applicable")
            self.assertEqual(
                result["handling"]["criterion_definition"], "non_applicability"
            )


class BoyScoutEvaluatorTests(unittest.TestCase):
    def test_never_passes_or_fails_and_reports_required_context(self):
        for name in ("compliant", "violating", "ambiguous"):
            result = run_evaluator(BOY_SCOUT, FIXTURES / BOY_SCOUT / name)
            self.assertNotIn(result["outcome"], ("passed", "failed"))
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertTrue(result["handling"]["unsupported"])
            self.assertEqual(
                result["handling"]["criterion_definition"], "unsupported"
            )
            self.assertTrue(
                any("requires context" in item.lower() for item in result["limitations"])
            )

    def test_non_python_and_docs_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"src/app.js": "export function run() {}\n"})
            result = run_evaluator(BOY_SCOUT, target)
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(result["handling"]["unsupported"])
        with tempfile.TemporaryDirectory() as tmp:
            target = make_target(tmp, {"docs/guide.md": "# docs\n"})
            result = run_evaluator(BOY_SCOUT, target)
            self.assertEqual(result["outcome"], "not-applicable")


class CodeQualityP1DemoTests(unittest.TestCase):
    def test_new_evaluator_fixtures_match_expected_outcomes(self):
        entries = run_demo(FIXTURES)
        by_evaluator = {}
        for entry in entries:
            by_evaluator.setdefault(entry["evaluator"], []).append(entry)
        for evaluator_id in EVALUATORS:
            self.assertIn(evaluator_id, by_evaluator)
            for entry in by_evaluator[evaluator_id]:
                self.assertTrue(entry["matched"], entry)
                if evaluator_id == BOY_SCOUT:
                    self.assertEqual(entry["outcome"], "not-evaluated")


if __name__ == "__main__":
    unittest.main()
