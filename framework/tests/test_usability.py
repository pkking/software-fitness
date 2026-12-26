"""Stdlib unittest tests for P1 usability criteria, evaluators, validation, and scenario."""

import json
import subprocess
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
CASES = FRAMEWORK / "validation" / "cases"
CONFIG_PATH = FRAMEWORK / "validation" / "config.p1.usability.json"
REPORT_PATH = (
    FRAMEWORK / "validation" / "reports" / "report.p1.usability" / "0.1.0.json"
)
APPROVAL_PATH = FRAMEWORK / "approvals" / "approval.p1.usability" / "0.1.0.json"
SCENARIO_PATH = REPO_ROOT / "usability" / "task-scenario.json"
SCENARIO_SCRIPT = REPO_ROOT / "docs" / "usability" / "measure_task_scenario.py"

COGNITIVE_CRIT = "criterion.usability.cognitive-load.concise-cli-output"
DISCOVER_CRIT = "criterion.usability.discoverability.self-explaining-cli"
TASK_CRIT = "criterion.usability.task-validation.representative-user-task"
COGNITIVE_EVAL = "evaluator.usability.cognitive-load.concise-cli-output.ast"
DISCOVER_EVAL = "evaluator.usability.discoverability.self-explaining-cli.ast"
TASK_EVAL = "evaluator.usability.task-validation.representative-user-task.unsupported"
CRITERIA = [COGNITIVE_CRIT, DISCOVER_CRIT, TASK_CRIT]
EVALUATORS = [COGNITIVE_EVAL, DISCOVER_EVAL, TASK_EVAL]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def make_target(tmp, files):
    root = Path(tmp)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


class UsabilityArtifactTests(unittest.TestCase):
    def test_three_criteria_approved_with_verified_provenance(self):
        expected = {
            COGNITIVE_CRIT: ("usability-cognitive-load", "verified", 10),
            DISCOVER_CRIT: ("usability-discoverability-feedback", "unverified", None),
            TASK_CRIT: ("usability-task-validation", "unverified", None),
        }
        for ref in CRITERIA:
            criterion = load_criterion(ref, "0.1.0")
            direction, page_verification, page = expected[ref]
            self.assertEqual(criterion["status"], "approved")
            self.assertEqual(criterion["direction"], direction)
            self.assertEqual(criterion["authority"]["attribution"], "project")
            provenance = criterion["principle"]["provenance"]
            self.assertEqual(provenance["page_verification"], page_verification)
            self.assertEqual(provenance["page"], page)
            self.assertEqual(
                provenance["licensing"]["redistribution"], "paraphrase-only"
            )
            self.assertEqual(criterion["content_hash"], compute_content_hash(criterion))
            def keys(node):
                if isinstance(node, dict):
                    for key, value in node.items():
                        yield key
                        yield from keys(value)
                elif isinstance(node, list):
                    for item in node:
                        yield from keys(item)
            self.assertNotIn("quote", set(keys(criterion)))
            for threshold in criterion["criterion"]["heuristic"]["thresholds"]:
                self.assertEqual(threshold["change_control"], "approval-required")
        self.assertEqual(
            load_criterion(TASK_CRIT, "0.1.0")["operationalization"]["hint"],
            "context-required",
        )
        self.assertFalse(
            load_criterion(TASK_CRIT, "0.1.0")["operationalization"][
                "reliably_operationalizable"
            ]
        )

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
                "framework/validation/reports/report.p1.usability/0.1.0.json",
            )

    def test_config_selects_dimension_scoped_manifests(self):
        config = load_json(CONFIG_PATH)
        manifests = ve.select_config_manifests(config)
        self.assertEqual(
            sorted(doc["id"] for _path, doc in manifests), sorted(EVALUATORS)
        )
        self.assertEqual(config["thresholds"]["change_control"], "approval-required")
        self.assertEqual(
            config["splits"]["heldout"]["on_hash_mismatch"], "unavailable"
        )
        self.assertRegex(
            config["splits"]["heldout"]["pinned_manifest_hash"],
            r"^sha256:[0-9a-f]{64}$",
        )
        self.assertEqual(config["splits"]["heldout"]["branch"], "heldout/p1-usability")

    def test_public_cases_cover_three_criteria_and_four_categories(self):
        config = load_json(CONFIG_PATH)
        sets, errors = ve.load_public_case_sets(CASES, config)
        self.assertEqual(errors, [])
        self.assertEqual(len(sets), 3)
        total = 0
        for doc in sets:
            self.assertEqual(
                {case["category"] for case in doc["cases"]},
                {"compliant", "violating", "ambiguous", "out-of-scope"},
                doc["id"],
            )
            for case in doc["cases"]:
                self.assertEqual(
                    case["expected_outcome"],
                    ve.DEFINITION_TO_OUTCOME[case["expected_definition"]],
                )
                total += 1
        self.assertEqual(total, 24)
        self.assertEqual(total, config["splits"]["public"]["case_count"])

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
        self.assertEqual(
            report["splits"]["heldout"]["pinned_manifest_hash"],
            config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertNotIn("case_results", report["splits"]["heldout"])

    def test_missing_heldout_does_not_pass(self):
        config = load_json(CONFIG_PATH)
        report = ve.run_validation(config, CASES, None)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["splits"]["heldout"]["status"], "unavailable")
        self.assertFalse(report["threshold_results"]["all_required_passed"])

    def test_approval_record_pins_new_artifacts_and_non_author(self):
        record = load_json(APPROVAL_PATH)
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertEqual(record["approver"]["identity"], "pkking")
        self.assertEqual(record["approver"]["role"], "maintainer")
        self.assertIn("#32", record["review"]["ref"])
        self.assertRegex(record["review"]["commit"], r"^[0-9a-f]{40,64}$")
        pinned = {
            (item["ref"], item["version"], item["content_hash"])
            for item in record["approved_artifacts"]
        }
        for ref in CRITERIA:
            crit = load_criterion(ref, "0.1.0")
            self.assertIn((crit["id"], crit["version"], crit["content_hash"]), pinned)
            self.assertIn(crit["id"], record["approver"]["not_author_of"])
            case_set = load_json(CASES / ref / "0.1.0.json")
            self.assertIn(
                (case_set["id"], case_set["version"], case_set["content_hash"]), pinned
            )
        for evaluator_id in EVALUATORS:
            manifest = load_json(FRAMEWORK / "evaluators" / evaluator_id / "0.1.0.json")
            self.assertIn(
                (manifest["id"], manifest["version"], manifest["content_hash"]), pinned
            )
            self.assertIn(manifest["id"], record["approver"]["not_author_of"])
        for doc in (load_json(CONFIG_PATH), load_json(REPORT_PATH)):
            self.assertIn((doc["id"], doc["version"], doc["content_hash"]), pinned)


class UsabilityEvaluatorTests(unittest.TestCase):
    def test_fixtures_match_expected_outcomes_and_repeat(self):
        entries = [e for e in run_demo(FIXTURES) if e["evaluator"] in EVALUATORS]
        self.assertEqual(len(entries), 10)
        self.assertEqual(
            [(e["evaluator"], e["fixture"]) for e in entries if not e["matched"]],
            [],
        )
        for evaluator_id in EVALUATORS:
            for fixture in sorted((FIXTURES / evaluator_id).iterdir()):
                if not fixture.is_dir() or not any(fixture.rglob("*.py")):
                    continue
                first = run_evaluator(evaluator_id, fixture)
                second = run_evaluator(evaluator_id, fixture)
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
        mapping = {
            COGNITIVE_CRIT: COGNITIVE_EVAL,
            DISCOVER_CRIT: DISCOVER_EVAL,
            TASK_CRIT: TASK_EVAL,
        }
        for doc in sets:
            evaluator_id = mapping[doc["criterion"]["ref"]]
            for case in doc["cases"]:
                with tempfile.TemporaryDirectory() as tmp:
                    root = make_target(tmp, case["files"])
                    result = run_evaluator(evaluator_id, root)
                self.assertEqual(
                    result["outcome"], case["expected_outcome"], case["id"]
                )

    def test_cognitive_load_limits_and_delegation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/cli.py": (
                        "import argparse\n\n\ndef main():\n"
                        "    parser = argparse.ArgumentParser(description='Run.')\n"
                        "    parser.parse_args()\n"
                        "    print('a')\n    print('b')\n    print('c')\n"
                    )
                },
            )
            self.assertEqual(run_evaluator(COGNITIVE_EVAL, root)["outcome"], "passed")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/cli.py": (
                        "import argparse\n\n\ndef main():\n"
                        "    parser = argparse.ArgumentParser(description='Run.')\n"
                        "    parser.parse_args()\n"
                        "    print('a\\nb')\n"
                    )
                },
            )
            result = run_evaluator(COGNITIVE_EVAL, root)
            self.assertEqual(result["outcome"], "failed")
            self.assertEqual(result["handling"]["criterion_definition"], "violation")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {"src/cli.py": "from helper import emit\n\n\ndef main():\n    emit()\n\n\nif __name__ == '__main__':\n    main()\n"},
            )
            result = run_evaluator(COGNITIVE_EVAL, root)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertTrue(result["handling"]["ambiguous"])

    def test_discoverability_feedback_and_unsupported_frameworks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/cli.py": (
                        "import argparse\n\n\ndef main():\n"
                        "    parser = argparse.ArgumentParser(description='Run.')\n"
                        "    parser.add_argument('--target', help='Target path.')\n"
                        "    parser.parse_args()\n"
                    )
                },
            )
            self.assertEqual(run_evaluator(DISCOVER_EVAL, root)["outcome"], "passed")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/cli.py": (
                        "import argparse\n\n\ndef main():\n"
                        "    parser = argparse.ArgumentParser(description='Run.')\n"
                        "    parser.add_argument('--target', help='Target path.')\n"
                        "    try:\n        parser.parse_args()\n"
                        "    except Exception:\n        pass\n"
                    )
                },
            )
            result = run_evaluator(DISCOVER_EVAL, root)
            self.assertEqual(result["outcome"], "failed")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {"src/cli.py": "import click\n\n@click.command()\ndef main():\n    pass\n"},
            )
            result = run_evaluator(DISCOVER_EVAL, root)
            self.assertEqual(result["outcome"], "not-evaluated")

    def test_task_validation_never_passes_or_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(
                tmp,
                {
                    "src/cli.py": (
                        "import argparse\n\n\ndef run_task_scenario():\n"
                        "    return {'success': True}\n\n\ndef main():\n"
                        "    parser = argparse.ArgumentParser(description='Task.')\n"
                        "    parser.parse_args()\n"
                        "    return run_task_scenario()\n"
                    )
                },
            )
            result = run_evaluator(TASK_EVAL, root)
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertEqual(result["handling"]["criterion_definition"], "unsupported")
            self.assertTrue(result["handling"]["unsupported"])
            self.assertNotIn(result["outcome"], ("passed", "failed"))
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/library.py": "def add(a, b):\n    return a + b\n"})
            result = run_evaluator(TASK_EVAL, root)
            self.assertEqual(result["outcome"], "not-applicable")
        with tempfile.TemporaryDirectory() as tmp:
            root = make_target(tmp, {"src/tool.js": "export function main() {}\n"})
            result = run_evaluator(TASK_EVAL, root)
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(result["handling"]["unsupported"])


class UsabilityScenarioTests(unittest.TestCase):
    def test_recorded_scenario_has_proxy_measurements_and_limitations(self):
        record = load_json(SCENARIO_PATH)
        self.assertEqual(record["contract"], "software-fitness-usability-scenario/1.0")
        self.assertEqual(record["ticket"], "#32")
        baseline = record["workflows"]["baseline_direct_fitness_cli"]
        candidate = record["workflows"]["candidate_portable_json_contract"]
        self.assertEqual(baseline["aggregate"]["task_success_rate"], 0.0)
        self.assertEqual(candidate["aggregate"]["task_success_rate"], 1.0)
        self.assertEqual(baseline["aggregate"]["total_steps_per_run"], 9)
        self.assertEqual(candidate["aggregate"]["total_steps_per_run"], 4)
        self.assertEqual(baseline["aggregate"]["total_errors_per_run"], [1] * 5)
        self.assertEqual(candidate["aggregate"]["total_errors_per_run"], [0] * 5)
        self.assertEqual(baseline["aggregate"]["runs"], 5)
        self.assertGreater(baseline["aggregate"]["command_chars_per_run"], candidate["aggregate"]["command_chars_per_run"])
        self.assertGreaterEqual(baseline["aggregate"]["total_time_s"]["spread"], 0.0)
        self.assertTrue(
            any("no human participants" in item.lower() for item in record["limitations"])
        )
        self.assertTrue(
            any("human study" in item.lower() for item in record["limitations"])
        )

    def test_scenario_script_runs_repeatably(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "scenario.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCENARIO_SCRIPT),
                    "--repeats",
                    "1",
                    "--warmups",
                    "0",
                    "--out",
                    str(out_path),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            record = load_json(out_path)
            self.assertEqual(record["environment"]["repeats"], 1)
            self.assertEqual(
                record["comparison"]["candidate_task_success_rate"], 1.0
            )
            self.assertEqual(
                record["comparison"]["baseline_task_success_rate"], 0.0
            )


if __name__ == "__main__":
    unittest.main()
