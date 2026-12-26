"""Tests for the P1 evolvability improvement demonstration (#38).

Covers:
  - the committed verification report artifact (schema, hash, evidence refs);
  - the approval record governance pin and protection-guard behavior;
  - the empirical measurement record under docs/dimensions/;
  - a self-contained controlled demonstration that the approved evolvability
    evaluators distinguish a bounded boundary improvement from the baseline,
    and that a small diff without behavior evidence is not treated as better.
"""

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
from framework.runtime.runner import run_evaluator  # noqa: E402
from framework.tools import check_protection as cp  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
SCHEMAS = FRAMEWORK / "schemas"
VERIFICATIONS = FRAMEWORK / "verifications"
APPROVALS = FRAMEWORK / "approvals"
EVIDENCE_PATH = (
    REPO_ROOT / "docs" / "dimensions" / "evolvability-improvement-evidence.json"
)
REPORT_ID = "verification.p1.evolvability-improvement"
APPROVAL_ID = "approval.p1.evolvability-improvement"
CANDIDATE_BRANCH = "candidate/p1-evolvability-improvement"
BASELINE_REVISION = "7996c9c19f32128d350c61aaaa5f271b9bf04b18017bbc40ac66e55b5ee6f432"

BEHAVIOR = "evaluator.evolvability.behavior-preserving-change.records"
PROPAGATION = "evaluator.evolvability.change-propagation.coupling"
BOUNDARY = "evaluator.evolvability.domain-boundary.isolation"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def make_tree(root, files):
    root = Path(root)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


class CommittedEvidenceTests(unittest.TestCase):
    def test_verification_report_is_schema_valid_and_pinned(self):
        report_path = VERIFICATIONS / REPORT_ID / "0.1.0.json"
        self.assertTrue(report_path.is_file())
        report = load_json(report_path)
        schema = load_json(SCHEMAS / "verification-report.schema.json")
        errors = []
        validator.validate_node(report, schema, schema, report["id"], errors)
        self.assertEqual(errors, [])
        self.assertEqual(report["content_hash"], compute_content_hash(report))
        self.assertEqual(report["status"], "completed")
        self.assertTrue(report["benefit"]["verified"])
        self.assertTrue(report["benefit"]["target"]["compliant_after"])
        self.assertEqual(report["recommendation"]["outcome"], "accept")
        self.assertEqual(
            report["candidate"]["branch"], CANDIDATE_BRANCH
        )
        self.assertEqual(
            report["candidate"]["base_revision"], BASELINE_REVISION
        )
        self.assertEqual(report["yardstick_protection"]["guard_result"], "ok")
        self.assertFalse(report["yardstick_protection"]["yardstick_modified"])
        for check in report["regression_checks"]:
            self.assertEqual(check["status"], "passed", check["id"])

        metrics = {item["id"]: item for item in report["benefit"]["metrics"]}
        self.assertEqual(
            metrics["metric.domain-boundary.isolation.violating-modules"]["baseline"], 3
        )
        self.assertEqual(
            metrics["metric.domain-boundary.isolation.violating-modules"]["candidate"], 0
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.violating-modules"]["baseline"],
            5,
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.violating-modules"]["candidate"],
            3,
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.manifests-direct-dependents"][
                "baseline"
            ],
            6,
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.manifests-direct-dependents"][
                "candidate"
            ],
            4,
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.runner-direct-dependents"][
                "baseline"
            ],
            5,
        )
        self.assertEqual(
            metrics["metric.change-propagation.coupling.runner-direct-dependents"][
                "candidate"
            ],
            3,
        )
        transitions = {
            item["criterion_ref"]: item
            for item in report["benefit"]["status_transitions"]
        }
        self.assertEqual(
            transitions["criterion.evolvability.domain-boundary.isolation"][
                "direction"
            ],
            "improved",
        )
        self.assertEqual(
            transitions["criterion.evolvability.change-propagation.coupling"][
                "baseline_status"
            ],
            "failed",
        )
        self.assertEqual(
            transitions["criterion.evolvability.change-propagation.coupling"][
                "candidate_status"
            ],
            "failed",
        )
        self.assertEqual(
            transitions["criterion.evolvability.behavior-preserving-change"][
                "baseline_status"
            ],
            "passed",
        )
        self.assertEqual(
            transitions["criterion.evolvability.behavior-preserving-change"][
                "candidate_status"
            ],
            "passed",
        )

    def test_report_evidence_refs_resolve_to_existing_artifacts(self):
        report = load_json(VERIFICATIONS / REPORT_ID / "0.1.0.json")
        by_id = {}
        for directory in (
            "criteria",
            "evaluators",
            "runs",
            "baselines",
            "verifications",
            "approvals",
            "validation",
        ):
            for path in sorted((FRAMEWORK / directory).rglob("*.json")):
                if "fixtures" in path.parts:
                    continue
                doc = load_json(path)
                if isinstance(doc, dict) and "id" in doc and "version" in doc:
                    by_id[(doc["id"], doc["version"])] = doc
        self.assertGreaterEqual(len(report["evidence"]), 3)
        for entry in report["evidence"]:
            target = by_id.get((entry["ref"], entry["version"]))
            self.assertIsNotNone(target, entry["ref"])
            self.assertEqual(target["content_hash"], entry["content_hash"])
        baseline = by_id[(report["baseline_ref"]["ref"], report["baseline_ref"]["version"])]
        self.assertEqual(
            baseline["content_hash"], report["baseline_ref"]["content_hash"]
        )

    def test_approval_record_pins_report_with_non_author_maintainer(self):
        approval = load_json(APPROVALS / APPROVAL_ID / "0.1.0.json")
        report = load_json(VERIFICATIONS / REPORT_ID / "0.1.0.json")
        self.assertEqual(approval["kind"], "approval-record")
        self.assertEqual(approval["status"], "approved")
        self.assertEqual(approval["decision"]["outcome"], "approved")
        self.assertEqual(approval["approver"]["identity"], "pkking")
        self.assertEqual(approval["approver"]["role"], "maintainer")
        self.assertIn(REPORT_ID, approval["approver"]["not_author_of"])
        self.assertIn("#38", approval["review"]["ref"])
        self.assertIsNone(approval["previous_version"])
        pinned = [
            item
            for item in approval["approved_artifacts"]
            if item["ref"] == REPORT_ID
            and item["version"] == report["version"]
            and item["content_hash"] == report["content_hash"]
        ]
        self.assertEqual(len(pinned), 1)
        self.assertEqual(approval["content_hash"], compute_content_hash(approval))

    def test_guard_requires_non_author_pin_for_new_report(self):
        report = load_json(VERIFICATIONS / REPORT_ID / "0.1.0.json")
        approval = load_json(APPROVALS / APPROVAL_ID / "0.1.0.json")
        policy = load_json(APPROVALS / "policy.software-fitness.p0.json")
        path = f"framework/verifications/{REPORT_ID}/0.1.0.json"
        head_docs = {
            path: report,
            f"framework/approvals/{APPROVAL_ID}/0.1.0.json": approval,
        }
        # Non-author approval pin passes the guard.
        violations = cp.evaluate_change(
            [path], {}, head_docs, [approval], policy, {"lichaoran"}
        )
        self.assertEqual(violations, [])
        # Without the approval record the same report is rejected.
        violations = cp.evaluate_change(
            [path], {}, {path: report}, [], policy, {"lichaoran"}
        )
        self.assertTrue(
            any("without non-author approval-record pin" in item for item in violations)
        )
        # Self-approval is rejected.
        self_approval = json.loads(json.dumps(approval))
        self_approval["approver"]["identity"] = "lichaoran"
        self_approval["content_hash"] = compute_content_hash(self_approval)
        violations = cp.evaluate_change(
            [path],
            {},
            {
                path: report,
                f"framework/approvals/{APPROVAL_ID}/0.1.0.json": self_approval,
            },
            [self_approval],
            policy,
            {"lichaoran"},
        )
        self.assertTrue(
            any("self-approval rejected" in item for item in violations)
        )

    def test_measurement_record_matches_report_metrics(self):
        self.assertTrue(EVIDENCE_PATH.is_file())
        record = load_json(EVIDENCE_PATH)
        report = load_json(VERIFICATIONS / REPORT_ID / "0.1.0.json")
        self.assertEqual(
            record["candidate_revision"], report["candidate"]["revision"]
        )
        self.assertEqual(record["baseline_revision"], BASELINE_REVISION)
        base = record["structural"]["baseline"]
        cand = record["structural"]["candidate"]
        self.assertEqual(base["coupling"]["violating_module_count"], 5)
        self.assertEqual(cand["coupling"]["violating_module_count"], 3)
        self.assertEqual(
            base["coupling"]["direct_dependents"]["framework/runtime/manifests.py"],
            6,
        )
        self.assertEqual(
            cand["coupling"]["direct_dependents"]["framework/runtime/manifests.py"],
            4,
        )
        self.assertEqual(
            base["coupling"]["direct_dependents"]["framework/runtime/runner.py"], 5
        )
        self.assertEqual(
            cand["coupling"]["direct_dependents"]["framework/runtime/runner.py"], 3
        )
        self.assertEqual(base["boundary"]["outcome"], "failed")
        self.assertEqual(cand["boundary"]["outcome"], "passed")
        self.assertEqual(base["behavior_without_records"]["outcome"], "not-evaluated")
        self.assertEqual(
            record["behavior_preservation"]["baseline"]["outcome"], "passed"
        )
        self.assertEqual(
            record["behavior_preservation"]["candidate"]["outcome"], "passed"
        )
        self.assertEqual(
            len(record["rehearsal"]["baseline"]["changed_files"]), 5
        )
        self.assertEqual(
            len(record["rehearsal"]["candidate"]["changed_files"]), 2
        )
        self.assertEqual(
            len(record["rehearsal"]["baseline"]["changed_symbols"]), 6
        )
        self.assertEqual(
            len(record["rehearsal"]["candidate"]["changed_symbols"]), 3
        )
        for side in ("baseline", "candidate"):
            for check in record["rehearsal"][side]["checks"]:
                self.assertEqual(check["status"], "passed", check["id"])
        self.assertTrue(record["repeatability"]["stable"])
        for check in record["regression_checks"]:
            self.assertEqual(check["status"], "passed", check["id"])

    def test_candidate_branch_ref_matches_report_when_present(self):
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(REPO_ROOT),
                "rev-parse",
                "--verify",
                f"refs/heads/{CANDIDATE_BRANCH}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            self.skipTest("candidate branch not present in local clone")
        report = load_json(VERIFICATIONS / REPORT_ID / "0.1.0.json")
        self.assertEqual(proc.stdout.strip(), report["candidate"]["revision"])


class ControlledBoundaryDemonstrationTests(unittest.TestCase):
    """Self-contained demonstration using the approved evolvability evaluators."""

    def _baseline_files(self):
        files = {
            "app/runtime/manifests.py": (
                "def load_manifest(name):\n    return {'id': name}\n"
            ),
            "app/runtime/runner.py": (
                "from app.runtime.manifests import load_manifest\n\n"
                "def run_evaluator(name):\n    return load_manifest(name)\n"
            ),
            "app/consumers/assessment.py": (
                "from app.runtime.manifests import load_manifest\n"
                "from app.runtime.runner import run_evaluator\n\n"
                "def assess(name):\n    return run_evaluator(name)\n"
            ),
        }
        for index in range(1, 6):
            files[f"app/plugins/plugin_{index}.py"] = (
                "from app.runtime.manifests import load_manifest\n\n"
                f"def load_{index}():\n    return load_manifest('p{index}')\n"
            )
        return files

    def _candidate_files(self):
        files = self._baseline_files()
        files["app/runtime/evaluation_api.py"] = (
            "from app.runtime.manifests import load_manifest\n"
            "from app.runtime.runner import run_evaluator\n\n"
            "__all__ = ['load_manifest', 'run_evaluator']\n"
        )
        files["app/consumers/assessment.py"] = (
            "from app.runtime.evaluation_api import run_evaluator\n\n"
            "def assess(name):\n    return run_evaluator(name)\n"
        )
        for index in range(1, 6):
            files[f"app/plugins/plugin_{index}.py"] = (
                "from app.runtime.evaluation_api import load_manifest\n\n"
                f"def load_{index}():\n    return load_manifest('p{index}')\n"
            )
        return files

    def test_boundary_and_coupling_improve_with_behavior_evidence(self):
        boundary_config = {
            "domain_boundaries": [
                {
                    "id": "boundary.consumers",
                    "paths": ["app/consumers/**"],
                    "allowed_dependencies": ["app.runtime.evaluation_api"],
                }
            ]
        }
        scenario = {
            "change_scenarios": [
                {
                    "id": "change.manifest-api",
                    "changed_files": ["app/runtime/manifests.py"],
                    "changed_symbols": [
                        "app/runtime/manifests.py::load_manifest"
                    ],
                    "checks": [
                        {
                            "id": "check.consumer-contract",
                            "kind": "unit-tests",
                            "status": "passed",
                            "covers": [
                                "app/runtime/manifests.py::load_manifest"
                            ],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            baseline = make_tree(Path(tmp) / "baseline", self._baseline_files())
            candidate = make_tree(Path(tmp) / "candidate", self._candidate_files())

            base_boundary = run_evaluator(BOUNDARY, baseline, config=boundary_config)
            cand_boundary = run_evaluator(BOUNDARY, candidate, config=boundary_config)
            self.assertEqual(base_boundary["outcome"], "failed")
            self.assertEqual(cand_boundary["outcome"], "passed")

            base_coupling = run_evaluator(
                PROPAGATION, baseline, config=boundary_config
            )
            cand_coupling = run_evaluator(
                PROPAGATION, candidate, config=boundary_config
            )
            self.assertEqual(base_coupling["outcome"], "failed")
            self.assertEqual(cand_coupling["outcome"], "failed")
            base_manifest_observed = [
                item["observed"]
                for item in base_coupling["evidence"]
                if "direct_dependents=" in item["observed"]
                and item["location"] == "app/runtime/manifests.py"
            ][0]
            cand_manifest_observed = [
                item["observed"]
                for item in cand_coupling["evidence"]
                if "direct_dependents=" in item["observed"]
                and item["location"] == "app/runtime/manifests.py"
            ][0]
            self.assertIn("direct_dependents=7", base_manifest_observed)
            self.assertIn("EXCEEDS LIMIT", base_manifest_observed)
            self.assertIn("direct_dependents=2", cand_manifest_observed)
            self.assertIn("within limit", cand_manifest_observed)

            base_behavior = run_evaluator(BEHAVIOR, baseline, config=scenario)
            cand_behavior = run_evaluator(BEHAVIOR, candidate, config=scenario)
            self.assertEqual(base_behavior["outcome"], "passed")
            self.assertEqual(cand_behavior["outcome"], "passed")

    def test_small_diff_without_behavior_evidence_is_not_treated_as_better(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = make_tree(
                Path(tmp) / "tree",
                {
                    "app/model.py": "def compute():\n    return 1\n",
                },
            )
            no_evidence = run_evaluator(BEHAVIOR, tree)
            self.assertEqual(no_evidence["outcome"], "not-evaluated")

            uncovered = {
                "change_scenarios": [
                    {
                        "id": "change.small",
                        "changed_files": ["app/model.py"],
                        "changed_symbols": ["app/model.py::compute"],
                        "checks": [
                            {
                                "id": "check.unrelated",
                                "kind": "unit-tests",
                                "status": "passed",
                                "covers": ["other.py"],
                            }
                        ],
                    }
                ]
            }
            result = run_evaluator(BEHAVIOR, tree, config=uncovered)
            self.assertEqual(result["outcome"], "failed")


if __name__ == "__main__":
    unittest.main()
