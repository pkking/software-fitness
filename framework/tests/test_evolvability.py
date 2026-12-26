"""Stdlib unittest tests for P1 evolvability criteria, evaluators, and validation."""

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
CONFIG_PATH = FRAMEWORK / "validation" / "config.p1.evolvability.json"
CASES_DIR = FRAMEWORK / "validation" / "cases"
REPORT_PATH = (
    FRAMEWORK
    / "validation"
    / "reports"
    / "report.p1.evolvability"
    / "0.1.0.json"
)

BEHAVIOR = "evaluator.evolvability.behavior-preserving-change.records"
PROPAGATION = "evaluator.evolvability.change-propagation.coupling"
BOUNDARY = "evaluator.evolvability.domain-boundary.isolation"
EVALUATORS = [BEHAVIOR, PROPAGATION, BOUNDARY]
CRITERIA = [
    "criterion.evolvability.behavior-preserving-change",
    "criterion.evolvability.change-propagation.coupling",
    "criterion.evolvability.domain-boundary.isolation",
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


class EvolvabilityArtifactTests(unittest.TestCase):
    def test_three_criteria_approved_with_verified_provenance(self):
        for ref in CRITERIA:
            criterion = load_criterion(ref, "0.1.0")
            self.assertEqual(criterion["status"], "approved")
            self.assertEqual(criterion["direction"] in {
                "behavior-preserving-change",
                "modification-cost",
                "domain-boundary",
            }, True)
            self.assertEqual(criterion["authority"]["attribution"], "project")
            provenance = criterion["principle"]["provenance"]
            self.assertEqual(provenance["page_verification"], "verified")
            self.assertIsInstance(provenance["page"], int)
            self.assertEqual(
                provenance["licensing"]["redistribution"], "paraphrase-only"
            )
            self.assertEqual(criterion["content_hash"], compute_content_hash(criterion))
            thresholds = criterion["criterion"]["heuristic"]["thresholds"]
            self.assertTrue(thresholds)
            for threshold in thresholds:
                self.assertEqual(
                    threshold["change_control"], "approval-required"
                )

    def test_three_evaluators_approved_and_verified(self):
        active = {doc["id"]: doc for _path, doc in active_evaluator_manifests()}
        for evaluator_id in EVALUATORS:
            self.assertIn(evaluator_id, active)
            manifest = active[evaluator_id]
            self.assertEqual(manifest["status"], "approved")
            self.assertEqual(verify_manifest(manifest), [])
            self.assertEqual(manifest["evaluator_kind"], "deterministic")
            self.assertEqual(
                manifest["content_hash"], compute_content_hash(manifest)
            )
            criterion = load_criterion(
                manifest["criterion"]["ref"], manifest["criterion"]["version"]
            )
            self.assertEqual(
                manifest["criterion"]["content_hash"], criterion["content_hash"]
            )
            self.assertEqual(
                manifest["validation"]["evidence_ref"],
                "framework/validation/reports/report.p1.evolvability/0.1.0.json",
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
            for case in doc["cases"]:
                self.assertEqual(
                    case["expected_outcome"],
                    ve.DEFINITION_TO_OUTCOME[case["expected_definition"]],
                )
                total += 1
        self.assertEqual(total, config["splits"]["public"]["case_count"])
        self.assertEqual(total, 24)

    def test_validation_report_pins_and_thresholds(self):
        report = load_json(REPORT_PATH)
        config = load_json(CONFIG_PATH)
        self.assertEqual(report["kind"], "validation-report")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["config"]["content_hash"], config["content_hash"])
        self.assertEqual(report["splits"]["public"]["overall"]["total_cases"], 24)
        self.assertEqual(report["splits"]["heldout"]["overall"]["total_cases"], 12)
        self.assertEqual(report["overall"]["metrics"]["total_cases"], 36)
        self.assertEqual(report["overall"]["metrics"]["agreement"], 1.0)
        self.assertEqual(report["overall"]["metrics"]["repeatability"]["rate"], 1.0)
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertNotIn("case_results", report["splits"]["heldout"])


class EvolvabilityFixtureTests(unittest.TestCase):
    def test_demo_fixtures_match_expected_outcomes(self):
        entries = [
            entry
            for entry in run_demo(FIXTURES)
            if entry["evaluator"] in EVALUATORS
        ]
        self.assertEqual(len(entries), 9)
        mismatches = [
            (entry["evaluator"], entry["fixture"], entry["outcome"])
            for entry in entries
            if not entry["matched"]
        ]
        self.assertEqual(mismatches, [])

    def test_deterministic_repeatability(self):
        first = [entry for entry in run_demo(FIXTURES) if entry["evaluator"] in EVALUATORS]
        second = [entry for entry in run_demo(FIXTURES) if entry["evaluator"] in EVALUATORS]
        self.assertEqual(
            json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True)
        )


class BehaviorPreservingEvaluatorTests(unittest.TestCase):
    def test_missing_change_evidence_is_not_evaluated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            result = run_evaluator(BEHAVIOR, root)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertEqual(
                result["handling"]["criterion_definition"], "insufficient_evidence"
            )
            self.assertTrue(result["handling"]["ambiguous"])

    def test_passing_check_and_exception_pass(self):
        config = {
            "change_scenarios": [
                {
                    "id": "scenario.one",
                    "changed_files": ["src/app.py"],
                    "changed_symbols": ["src/app.py::run"],
                    "checks": [
                        {
                            "id": "check.one",
                            "kind": "unit-test",
                            "status": "passed",
                            "covers": ["src/app.py::run"],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            self.assertEqual(
                run_evaluator(BEHAVIOR, root, config=config)["outcome"], "passed"
            )
        exception_config = {
            "change_scenarios": [
                {
                    "id": "scenario.two",
                    "changed_files": ["src/app.py"],
                    "changed_symbols": ["src/app.py::run"],
                    "exception_id": "exception.intentional-behavior-change",
                }
            ],
            "exceptions": [
                {
                    "id": "exception.intentional-behavior-change",
                    "requirement": "REQ-1",
                    "justification": "Approved requirement change.",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 2\n"})
            self.assertEqual(
                run_evaluator(BEHAVIOR, root, config=exception_config)["outcome"],
                "passed",
            )

    def test_failing_or_uncovered_check_fails(self):
        base = {
            "change_scenarios": [
                {
                    "id": "scenario.fail",
                    "changed_files": ["src/app.py"],
                    "changed_symbols": ["src/app.py::run"],
                    "checks": [
                        {
                            "id": "check.fail",
                            "kind": "unit-test",
                            "status": "failed",
                            "covers": ["src/app.py::run"],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            self.assertEqual(
                run_evaluator(BEHAVIOR, root, config=base)["outcome"], "failed"
            )
        uncovered = {
            "change_scenarios": [
                {
                    "id": "scenario.uncovered",
                    "changed_files": ["src/app.py"],
                    "changed_symbols": ["src/app.py::run"],
                    "checks": [
                        {
                            "id": "check.other",
                            "kind": "unit-test",
                            "status": "passed",
                            "covers": ["src/other.py::other"],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            self.assertEqual(
                run_evaluator(BEHAVIOR, root, config=uncovered)["outcome"], "failed"
            )


class ChangePropagationEvaluatorTests(unittest.TestCase):
    def _hub_files(self, count):
        files = {"base.py": "def rule(value):\n    return value\n"}
        for index in range(1, count + 1):
            files[f"m{index}.py"] = (
                "import base\n\ndef use(value):\n    return base.rule(value)\n"
            )
        return files

    def test_hub_over_limit_fails_and_exception_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, self._hub_files(5))
            self.assertEqual(run_evaluator(PROPAGATION, root)["outcome"], "failed")
        exception_config = {
            "exceptions": [
                {
                    "id": "exception.legacy-hub-approved",
                    "module": "base.py",
                    "justification": "Legacy hub approved.",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, self._hub_files(5))
            self.assertEqual(
                run_evaluator(PROPAGATION, root, config=exception_config)["outcome"],
                "passed",
            )

    def test_dynamic_import_and_partial_parse_are_not_evaluated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "loader.py": "import importlib\n\ndef load(name):\n    return importlib.import_module(name)\n"
                },
            )
            self.assertEqual(
                run_evaluator(PROPAGATION, root)["outcome"], "not-evaluated"
            )
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "good.py": "def value():\n    return 1\n",
                    "broken.py": "def broken(:\n    pass\n",
                },
            )
            self.assertEqual(
                run_evaluator(PROPAGATION, root)["outcome"], "not-evaluated"
            )


class DomainBoundaryEvaluatorTests(unittest.TestCase):
    def test_no_boundary_declared_is_not_applicable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            result = run_evaluator(BOUNDARY, root)
            self.assertEqual(result["outcome"], "not-applicable")
            self.assertEqual(
                result["handling"]["criterion_definition"], "non_applicability"
            )

    def test_infrastructure_import_fails_and_allowed_adapter_passes(self):
        config = {
            "domain_boundaries": [
                {"id": "boundary.orders", "paths": ["src/domain/**"]}
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/domain/model.py": "import sqlite3\n\ndef load():\n    return sqlite3.connect('db')\n"
                },
            )
            self.assertEqual(
                run_evaluator(BOUNDARY, root, config=config)["outcome"], "failed"
            )
        allowed_config = {
            "domain_boundaries": [
                {
                    "id": "boundary.orders",
                    "paths": ["src/domain/**"],
                    "allowed_dependencies": ["src/adapters/acl.py"],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/domain/model.py": "from src.adapters import acl\n\ndef run(raw):\n    return acl.translate(raw)\n",
                    "src/adapters/acl.py": "def translate(raw):\n    return str(raw)\n",
                },
            )
            self.assertEqual(
                run_evaluator(BOUNDARY, root, config=allowed_config)["outcome"],
                "passed",
            )

    def test_unresolved_boundary_is_not_evaluated(self):
        config = {
            "domain_boundaries": [
                {"id": "boundary.orders", "paths": ["src/domain/**"]}
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            self.assertEqual(
                run_evaluator(BOUNDARY, root, config=config)["outcome"],
                "not-evaluated",
            )


if __name__ == "__main__":
    unittest.main()
