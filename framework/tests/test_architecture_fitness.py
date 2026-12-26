"""Stdlib unittest tests for P1 architecture-fitness criteria, evaluators, and validation."""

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
    verify_manifest,
)
from framework.runtime.runner import run_demo, run_evaluator  # noqa: E402
from framework.tools import validate_evaluators as ve  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
FIXTURES = FRAMEWORK / "evaluators" / "fixtures"
CONFIG_PATH = FRAMEWORK / "validation" / "config.p1.architecture-fitness.json"
CASES_DIR = FRAMEWORK / "validation" / "cases"
REPORT_PATH = (
    FRAMEWORK
    / "validation"
    / "reports"
    / "report.p1.architecture-fitness"
    / "0.1.0.json"
)

SCENARIO = "evaluator.architecture-fitness.quality.scenario-evidence.record"
BOUNDARY = "evaluator.architecture-fitness.dependencies.boundary-direction.ast"
TRADEOFF = "evaluator.architecture-fitness.tradeoffs.decision-evidence.record"
EVALUATORS = [SCENARIO, BOUNDARY, TRADEOFF]
CRITERIA = [
    "criterion.architecture-fitness.quality.scenario-evidence",
    "criterion.architecture-fitness.dependencies.boundary-direction",
    "criterion.architecture-fitness.tradeoffs.decision-evidence",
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


BOUNDARIES = {
    "layers": [
        {"id": "domain", "paths": ["src/domain/**"]},
        {"id": "application", "paths": ["src/application/**"]},
        {"id": "infrastructure", "paths": ["src/infrastructure/**"]},
    ],
    "allowed_dependencies": {
        "domain": [],
        "application": ["domain"],
        "infrastructure": ["application", "domain"],
    },
}


class ArchitectureArtifactTests(unittest.TestCase):
    @staticmethod
    def _keys(node):
        if isinstance(node, dict):
            keys = set(node)
            for value in node.values():
                keys |= ArchitectureArtifactTests._keys(value)
            return keys
        if isinstance(node, list):
            keys = set()
            for item in node:
                keys |= ArchitectureArtifactTests._keys(item)
            return keys
        return set()

    def test_three_criteria_approved_with_verified_bibliographic_identity(self):
        directions = {
            "criterion.architecture-fitness.quality.scenario-evidence": "scenario-driven-quality",
            "criterion.architecture-fitness.dependencies.boundary-direction": "dependency-boundaries",
            "criterion.architecture-fitness.tradeoffs.decision-evidence": "architecture-tradeoffs",
        }
        for ref in CRITERIA:
            criterion = load_criterion(ref, "0.1.0")
            self.assertEqual(criterion["status"], "approved")
            self.assertEqual(criterion["direction"], directions[ref])
            self.assertEqual(criterion["authority"]["attribution"], "project")
            provenance = criterion["principle"]["provenance"]
            self.assertEqual(provenance["licensing"]["redistribution"], "paraphrase-only")
            self.assertIsNone(provenance["page"])
            self.assertEqual(provenance["page_verification"], "unverified")
            self.assertIn(provenance["source"]["isbn"], {
                "978-0-13-688609-9",
                "978-1-0981-1906-5",
            })
            self.assertEqual(criterion["content_hash"], compute_content_hash(criterion))
            thresholds = criterion["criterion"]["heuristic"]["thresholds"]
            self.assertTrue(thresholds)
            for threshold in thresholds:
                self.assertEqual(threshold["change_control"], "approval-required")
            self.assertNotIn("quote", self._keys(criterion))

    def test_three_evaluators_approved_and_verified(self):
        active = {doc["id"]: doc for _path, doc in active_evaluator_manifests()}
        for evaluator_id in EVALUATORS:
            self.assertIn(evaluator_id, active)
            manifest = active[evaluator_id]
            self.assertEqual(manifest["status"], "approved")
            self.assertEqual(manifest["evaluator_kind"], "deterministic")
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
                "framework/validation/reports/report.p1.architecture-fitness/0.1.0.json",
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
            self.assertTrue(doc["criterion"]["ref"].startswith("criterion.code-quality."))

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
        self.assertEqual(total, 30)
        self.assertRegex(
            config["splits"]["heldout"]["pinned_manifest_hash"],
            r"^sha256:[0-9a-f]{64}$",
        )
        self.assertEqual(config["splits"]["heldout"]["on_hash_mismatch"], "unavailable")

    def test_validation_report_pins_and_thresholds(self):
        report = load_json(REPORT_PATH)
        config = load_json(CONFIG_PATH)
        self.assertEqual(report["kind"], "validation-report")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["config"]["content_hash"], config["content_hash"])
        self.assertEqual(report["splits"]["public"]["overall"]["total_cases"], 30)
        self.assertEqual(report["splits"]["heldout"]["overall"]["total_cases"], 12)
        self.assertEqual(report["overall"]["metrics"]["total_cases"], 42)
        self.assertEqual(report["overall"]["metrics"]["agreement"], 1.0)
        self.assertEqual(report["overall"]["metrics"]["false_positives"], 0)
        self.assertEqual(report["overall"]["metrics"]["false_negatives"], 0)
        self.assertEqual(
            report["overall"]["metrics"]["repeatability"]["rate"], 1.0
        )
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertNotIn("case_results", report["splits"]["heldout"])


class ArchitectureFixtureTests(unittest.TestCase):
    def test_demo_fixtures_match_expected_outcomes(self):
        entries = [
            entry for entry in run_demo(FIXTURES) if entry["evaluator"] in EVALUATORS
        ]
        self.assertEqual(len(entries), 9)
        mismatches = [
            (entry["evaluator"], entry["fixture"], entry["outcome"])
            for entry in entries
            if not entry["matched"]
        ]
        self.assertEqual(mismatches, [])
        ambiguous = [
            entry
            for entry in entries
            if entry["fixture"] == "ambiguous"
        ]
        for entry in ambiguous:
            self.assertEqual(entry["outcome"], "not-evaluated", entry["evaluator"])
            self.assertTrue(entry["result"]["handling"]["ambiguous"], entry["evaluator"])

    def test_deterministic_repeatability(self):
        first = [entry for entry in run_demo(FIXTURES) if entry["evaluator"] in EVALUATORS]
        second = [entry for entry in run_demo(FIXTURES) if entry["evaluator"] in EVALUATORS]
        self.assertEqual(
            json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True)
        )


class ScenarioEvaluatorTests(unittest.TestCase):
    def test_missing_record_is_not_applicable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/app.py": "def run():\n    return 1\n"})
            result = run_evaluator(SCENARIO, root)
            self.assertEqual(result["outcome"], "not-applicable")
            self.assertEqual(
                result["handling"]["criterion_definition"], "non_applicability"
            )

    def test_complete_scenario_passes_and_missing_part_fails(self):
        good = {
            "scenarios": [
                {
                    "id": "scenario.availability.recover",
                    "quality_attribute": "availability",
                    "source": "node",
                    "stimulus": "node loss",
                    "artifact": "service",
                    "environment": "normal operation",
                    "response": "failover completes",
                    "response_measure": "within 5 seconds",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/scenarios.json": json.dumps(good)}
            )
            self.assertEqual(run_evaluator(SCENARIO, root)["outcome"], "passed")
        bad = json.loads(json.dumps(good))
        bad["scenarios"][0].pop("environment")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/scenarios.json": json.dumps(bad)}
            )
            self.assertEqual(run_evaluator(SCENARIO, root)["outcome"], "failed")

    def test_exception_record_covers_missing_part(self):
        bad = {
            "scenarios": [
                {
                    "id": "scenario.availability.exception",
                    "quality_attribute": "availability",
                    "source": "node",
                    "stimulus": "node loss",
                    "artifact": "service",
                    "response": "failover completes",
                    "response_measure": "within 5 seconds",
                }
            ]
        }
        config = {
            "exceptions": [
                {
                    "id": "exception.scenario-part-approved",
                    "scenario": "scenario.availability.exception",
                    "justification": "Environment is recorded in runbook.",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/scenarios.json": json.dumps(bad)}
            )
            result = run_evaluator(SCENARIO, root, config=config)
            self.assertEqual(result["outcome"], "passed")
            self.assertTrue(
                any(
                    "exception.scenario-part-approved" in item["observed"]
                    for item in result["evidence"]
                )
            )


class BoundaryEvaluatorTests(unittest.TestCase):
    def test_layered_imports_pass_and_forbidden_import_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "architecture/boundaries.json": json.dumps(BOUNDARIES),
                    "src/domain/model.py": "class Order:\n    pass\n",
                    "src/application/service.py": "from src.domain.model import Order\n\ndef make():\n    return Order()\n",
                },
            )
            self.assertEqual(run_evaluator(BOUNDARY, root)["outcome"], "passed")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "architecture/boundaries.json": json.dumps(BOUNDARIES),
                    "src/domain/model.py": "from src.infrastructure.repo import save\n\ndef persist():\n    return save()\n",
                    "src/infrastructure/repo.py": "def save():\n    return 1\n",
                },
            )
            result = run_evaluator(BOUNDARY, root)
            self.assertEqual(result["outcome"], "failed")
            self.assertTrue(
                any("VIOLATION" in item["observed"] for item in result["evidence"])
            )

    def test_non_python_target_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "architecture/boundaries.json": json.dumps(BOUNDARIES),
                    "src/domain/model.js": "export function model() { return 1; }\n",
                },
            )
            result = run_evaluator(BOUNDARY, root)
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(result["handling"]["unsupported"])


class TradeoffEvaluatorTests(unittest.TestCase):
    def test_accepted_decision_requires_alternatives_and_tradeoffs(self):
        good = {
            "decisions": [
                {
                    "id": "adr.1",
                    "title": "Single node",
                    "status": "accepted",
                    "context": "Small workload.",
                    "decision": "Use one node.",
                    "alternatives": ["single node", "cluster"],
                    "quality_attributes": [
                        {"attribute": "operability", "trade_off": "simpler ops"},
                        {"attribute": "availability", "trade_off": "single failure domain"},
                    ],
                    "rationale": "Simplicity first.",
                    "consequences": "Revisit when load grows.",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/decisions.json": json.dumps(good)}
            )
            self.assertEqual(run_evaluator(TRADEOFF, root)["outcome"], "passed")
        bad = json.loads(json.dumps(good))
        bad["decisions"][0]["alternatives"] = ["single node"]
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/decisions.json": json.dumps(bad)}
            )
            self.assertEqual(run_evaluator(TRADEOFF, root)["outcome"], "failed")

    def test_proposed_only_is_not_evaluated(self):
        doc = {
            "decisions": [
                {
                    "id": "adr.draft",
                    "title": "Draft",
                    "status": "proposed",
                    "context": "Draft discussion.",
                    "decision": "Undecided.",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp, {"architecture/decisions.json": json.dumps(doc)}
            )
            result = run_evaluator(TRADEOFF, root)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertTrue(result["handling"]["ambiguous"])


class CandidateTradeoffDemonstrationTests(unittest.TestCase):
    def test_boundary_fix_changes_architecture_fitness_and_code_quality_stays_passed(self):
        baseline_files = {
            "architecture/boundaries.json": json.dumps(BOUNDARIES),
            "src/domain/model.py": (
                "from src.infrastructure.repo import save_order\n\n"
                "class Order:\n"
                "    def __init__(self, order_id):\n"
                "        self.order_id = order_id\n\n"
                "    def persist(self):\n"
                "        return save_order(self.order_id)\n"
            ),
            "src/infrastructure/repo.py": (
                "def save_order(order_id):\n"
                "    return order_id\n"
            ),
        }
        candidate_files = {
            "architecture/boundaries.json": json.dumps(BOUNDARIES),
            "src/domain/model.py": (
                "class Order:\n"
                "    def __init__(self, order_id):\n"
                "        self.order_id = order_id\n"
            ),
            "src/infrastructure/repo.py": (
                "from src.domain.model import Order\n\n"
                "def save_order(order_id):\n"
                "    order = Order(order_id)\n"
                "    return order.order_id\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            baseline = make_target(Path(tmp) / "baseline", baseline_files)
            candidate = make_target(Path(tmp) / "candidate", candidate_files)
            base_boundary = run_evaluator(BOUNDARY, baseline)
            cand_boundary = run_evaluator(BOUNDARY, candidate)
            self.assertEqual(base_boundary["outcome"], "failed")
            self.assertEqual(cand_boundary["outcome"], "passed")
            base_quality = run_evaluator(
                "evaluator.code-quality.complexity.small-functions.ast", baseline
            )
            cand_quality = run_evaluator(
                "evaluator.code-quality.complexity.small-functions.ast", candidate
            )
            self.assertEqual(base_quality["outcome"], "passed")
            self.assertEqual(cand_quality["outcome"], "passed")
            self.assertGreaterEqual(len(candidate_files), len(baseline_files))
