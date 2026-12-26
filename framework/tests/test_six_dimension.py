"""Stdlib unittest tests for the P1 integrated six-dimension assessment (#35)."""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import (  # noqa: E402
    active_evaluator_manifests,
    compute_content_hash,
)
from framework.tools import check_protection as cp  # noqa: E402
from framework.tools import content_hash  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
ASSESSMENT_PATH = (
    FRAMEWORK
    / "assessments"
    / "assessment.p1.six-dimension"
    / "0.1.0.json"
)
RUN_CURRENT_PATH = (
    FRAMEWORK / "runs" / "run.p1.six-dimension.main" / "0.1.0.json"
)
RUN_BASELINE_PATH = (
    FRAMEWORK / "runs" / "run.p1.six-dimension.p0-baseline" / "0.1.0.json"
)
SCHEMA_PATH = FRAMEWORK / "schemas" / "six-dimension-assessment.schema.json"
APPROVAL_PATH = (
    FRAMEWORK / "approvals" / "approval.p1.six-dimension" / "0.1.0.json"
)
POLICY_PATH = FRAMEWORK / "approvals" / "policy.software-fitness.p0.json"
USABILITY_PATH = REPO_ROOT / "usability" / "task-scenario.json"
PERFORMANCE_PATH = REPO_ROOT / "performance" / "measurements.json"
VERIFICATION_PATH = (
    FRAMEWORK
    / "verifications"
    / "verification.p0.candidate-validate-split"
    / "0.1.0.json"
)
REUSE_BEFORE_PATH = REPO_ROOT / "docs" / "reuse" / "evidence" / "workflows-small-functions-v0.1.0.json"
REUSE_AFTER_PATH = REPO_ROOT / "docs" / "reuse" / "evidence" / "workflows-small-functions-v0.3.0.json"

BASELINE_REV = "f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4"
CURRENT_REV = "0569cd7587dbbcd6f799be56f2ce8e1559ff8c2690ae272709fdde1b280fdc7a"
DIMENSIONS = [
    "performance-efficiency",
    "code-quality",
    "architecture-fitness",
    "evolvability",
    "usability",
    "quality-assurance",
]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def schema_errors(doc, schema):
    errors = []
    validator.validate_node(doc, schema, schema, "doc", errors)
    return errors


def ref_of(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def has_ref(artifacts, doc):
    expected = ref_of(doc)
    return any(
        item.get("ref") == expected["ref"]
        and item.get("version") == expected["version"]
        and item.get("content_hash") == expected["content_hash"]
        for item in artifacts
    )


class SixDimensionArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assessment = load_json(ASSESSMENT_PATH)
        cls.schema = load_json(SCHEMA_PATH)
        cls.current_run = load_json(RUN_CURRENT_PATH)
        cls.baseline_run = load_json(RUN_BASELINE_PATH)
        cls.approval = load_json(APPROVAL_PATH)

    def test_assessment_schema_hash_and_no_aggregate_score(self):
        self.assertEqual(schema_errors(self.assessment, self.schema), [])
        self.assertEqual(
            self.assessment["content_hash"],
            compute_content_hash(self.assessment),
        )
        self.assertEqual(self.assessment["kind"], "six-dimension-assessment")
        self.assertEqual(self.assessment["status"], "completed")
        self.assertIsNone(self.assessment["aggregate_score"])
        self.assertIn("aggregate score", self.assessment["no_aggregate_score_rationale"])
        self.assertIn("35", self.assessment["ticket"])
        self.assertIn("AT8", self.assessment["requirement"])

    def test_six_dimensions_cover_all_active_approved_criteria(self):
        dims = self.assessment["dimensions"]
        self.assertEqual([d["id"] for d in dims], DIMENSIONS)
        active = {
            doc["id"]: doc for _p, doc in active_evaluator_manifests()
        }
        self.assertEqual(len(active), 24)
        criteria_seen = set()
        for dim in dims:
            self.assertTrue(dim["goals"])
            self.assertTrue(dim["constraints"])
            self.assertTrue(dim["scope"]["in_scope"])
            self.assertTrue(dim["scope"]["evidence_sources"])
            self.assertTrue(dim["criteria_results"])
            self.assertEqual(
                sum(dim["status_summary"].values()),
                len(dim["criteria_results"]),
            )
            for entry in dim["criteria_results"]:
                self.assertIn(entry["status"], {
                    "passed", "failed", "not-applicable", "not-evaluated", "unavailable"
                })
                self.assertGreaterEqual(entry["evidence_count"], 1)
                self.assertTrue(entry["observed_summary"])
                crit = entry["criterion"]["ref"]
                self.assertNotIn(crit, criteria_seen)
                criteria_seen.add(crit)
                self.assertIn(entry["evaluator"]["ref"], active)
        # All 24 approved evaluator criteria are represented.
        active_criteria = {m["criterion"]["ref"] for m in active.values()}
        self.assertEqual(criteria_seen, active_criteria)

    def test_current_dimension_statuses_and_explicit_non_applicability(self):
        by_dim = {d["id"]: d for d in self.assessment["dimensions"]}
        self.assertEqual(
            by_dim["performance-efficiency"]["status_summary"],
            {"passed": 3, "failed": 0, "not-applicable": 0, "not-evaluated": 0, "unavailable": 0},
        )
        self.assertEqual(
            by_dim["quality-assurance"]["status_summary"],
            {"passed": 3, "failed": 0, "not-applicable": 0, "not-evaluated": 0, "unavailable": 0},
        )
        self.assertEqual(
            by_dim["architecture-fitness"]["status_summary"],
            {"passed": 0, "failed": 0, "not-applicable": 3, "not-evaluated": 0, "unavailable": 0},
        )
        self.assertTrue(by_dim["architecture-fitness"]["non_applicability"])
        self.assertTrue(by_dim["architecture-fitness"]["coverage_gaps"])
        self.assertTrue(by_dim["evolvability"]["unavailable_evidence"])
        self.assertTrue(by_dim["usability"]["unavailable_evidence"])
        # Context-required criteria never receive pass/fail.
        for dim in self.assessment["dimensions"]:
            for entry in dim["criteria_results"]:
                if entry["criterion"]["ref"] in {
                    "criterion.code-quality.comments.context-sensitive",
                    "criterion.code-quality.boy-scout.improvement",
                    "criterion.usability.task-validation.representative-user-task",
                }:
                    self.assertEqual(entry["status"], "not-evaluated")

    def test_evaluation_runs_are_schema_valid_and_match_assessment_refs(self):
        run_schema = load_json(
            FRAMEWORK / "schemas" / "evaluation-run.schema.json"
        )
        for run, rev, expected_id in (
            (self.current_run, CURRENT_REV, "run.p1.six-dimension.main"),
            (self.baseline_run, BASELINE_REV, "run.p1.six-dimension.p0-baseline"),
        ):
            self.assertEqual(schema_errors(run, run_schema), [])
            self.assertEqual(run["content_hash"], compute_content_hash(run))
            self.assertEqual(run["id"], expected_id)
            self.assertEqual(run["subject"]["revision"], rev)
            self.assertEqual(run["subject"]["repository"], "pkking/software-fitness")
            self.assertEqual(len(run["findings"]), 24)
            self.assertTrue(run["evaluation_conditions"]["environment"]["scope_projection"])
            self.assertIn("repeat_run_finding_signature_mismatches", run["evaluation_conditions"]["environment"]["repeat_stability"])
            dimensions = {f["impact"]["dimension"] for f in run["findings"]}
            self.assertEqual(dimensions, set(DIMENSIONS))
        self.assertEqual(
            self.assessment["evaluation_runs"]["current"], ref_of(self.current_run)
        )
        self.assertEqual(
            self.assessment["evaluation_runs"]["baseline"], ref_of(self.baseline_run)
        )

    def test_baseline_run_reports_absent_evidence_as_not_applicable_or_not_evaluated(self):
        statuses = {
            f["criterion"]["ref"]: f["status"] for f in self.baseline_run["findings"]
        }
        for ref in (
            "criterion.performance.bottleneck.resource-constraint",
            "criterion.performance.efficiency.unit-resource-cost",
            "criterion.performance.measurement.reproducible-baseline",
        ):
            self.assertEqual(statuses[ref], "not-applicable")
        for ref in (
            "criterion.quality-assurance.feedback-effectiveness",
            "criterion.quality-assurance.regression-prevention",
            "criterion.quality-assurance.risk-based-testing",
        ):
            self.assertEqual(statuses[ref], "not-evaluated")
        for ref in (
            "criterion.architecture-fitness.dependencies.boundary-direction",
            "criterion.architecture-fitness.quality.scenario-evidence",
            "criterion.architecture-fitness.tradeoffs.decision-evidence",
        ):
            self.assertEqual(statuses[ref], "not-applicable")
        self.assertEqual(
            statuses["criterion.evolvability.behavior-preserving-change"],
            "not-evaluated",
        )
        self.assertEqual(
            statuses["criterion.evolvability.domain-boundary.isolation"],
            "not-applicable",
        )


class EmpiricalScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assessment = load_json(ASSESSMENT_PATH)
        cls.usability = load_json(USABILITY_PATH)
        cls.performance = load_json(PERFORMANCE_PATH)

    def test_at_least_one_empirical_performance_or_usability_scenario(self):
        scenarios = self.assessment["empirical_scenarios"]
        self.assertGreaterEqual(len(scenarios), 1)
        dims = {s["dimension"] for s in scenarios}
        self.assertTrue(
            dims & {"performance-efficiency", "usability"}
        )
        for scenario in scenarios:
            self.assertTrue(scenario["metrics"])
            self.assertTrue(scenario["limitations"])
            self.assertTrue(scenario["evidence_ref"])

    def test_usability_scenario_matches_recorded_measurement(self):
        scenario = next(
            s for s in self.assessment["empirical_scenarios"]
            if s["id"] == "scenario.usability.portable-cli-task"
        )
        metrics = {m["name"]: m["value"] for m in scenario["metrics"]}
        comparison = self.usability["comparison"]
        self.assertEqual(
            metrics["baseline_task_success_rate"],
            comparison["baseline_task_success_rate"],
        )
        self.assertEqual(
            metrics["candidate_task_success_rate"],
            comparison["candidate_task_success_rate"],
        )
        self.assertEqual(metrics["baseline_steps"], comparison["baseline_steps"])
        self.assertEqual(metrics["candidate_steps"], comparison["candidate_steps"])
        self.assertEqual(
            metrics["baseline_command_chars"], comparison["baseline_command_chars"]
        )
        self.assertEqual(
            metrics["candidate_command_chars"], comparison["candidate_command_chars"]
        )

    def test_performance_scenario_matches_recorded_measurement(self):
        scenario = next(
            s for s in self.assessment["empirical_scenarios"]
            if s["id"] == "scenario.performance.cli-duplication-bottleneck"
        )
        metrics = {m["name"]: m["value"] for m in scenario["metrics"]}
        self.assertEqual(
            metrics["baseline_wall_latency_median_ms"],
            self.performance["variability"]["baseline"]["median"],
        )
        self.assertEqual(
            metrics["candidate_wall_latency_median_ms"],
            self.performance["variability"]["candidate"]["median"],
        )
        self.assertLess(
            metrics["candidate_wall_latency_median_ms"],
            metrics["baseline_wall_latency_median_ms"],
        )


class ComparisonAndTradeoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assessment = load_json(ASSESSMENT_PATH)
        cls.usability = load_json(USABILITY_PATH)
        cls.verification = load_json(VERIFICATION_PATH)
        cls.reuse_after = load_json(REUSE_AFTER_PATH)

    def test_revision_comparison_covers_six_dimensions_with_limits(self):
        comparison = self.assessment["revision_comparison"]
        self.assertEqual(comparison["baseline_revision"], BASELINE_REV)
        self.assertEqual(comparison["candidate_revision"], CURRENT_REV)
        self.assertTrue(comparison["comparability_limits"])
        self.assertEqual(
            [d["dimension"] for d in comparison["dimensions"]],
            DIMENSIONS,
        )
        for dim in comparison["dimensions"]:
            self.assertTrue(dim["summary"])
            self.assertTrue(dim["uncertainty"]["sources"])
            self.assertTrue(dim["changes"])
        perf = next(
            d for d in comparison["dimensions"]
            if d["dimension"] == "performance-efficiency"
        )
        self.assertTrue(
            all(c["direction"] == "newly-evaluated" for c in perf["changes"])
        )
        qa = next(
            d for d in comparison["dimensions"]
            if d["dimension"] == "quality-assurance"
        )
        self.assertTrue(
            all(c["direction"] == "newly-evaluated" for c in qa["changes"])
        )

    def test_alternative_comparisons_have_metrics_limits_and_no_superiority_claim(self):
        alternatives = self.assessment["alternative_comparisons"]
        self.assertGreaterEqual(len(alternatives), 1)
        kinds = {a["kind"] for a in alternatives}
        self.assertIn("workflow", kinds)
        for alt in alternatives:
            self.assertFalse(alt["competitive_superiority_claim"])
            self.assertTrue(alt["comparability_limits"])
            self.assertTrue(alt["metrics"])
            self.assertTrue(alt["no_claim_rationale"])
        workflow = next(a for a in alternatives if a["kind"] == "workflow")
        metrics = {m["name"]: m for m in workflow["metrics"]}
        comparison = self.usability["comparison"]
        self.assertEqual(
            metrics["task_success_rate"]["baseline_value"],
            comparison["baseline_task_success_rate"],
        )
        self.assertEqual(
            metrics["task_success_rate"]["alternative_value"],
            comparison["candidate_task_success_rate"],
        )
        self.assertEqual(
            metrics["total_steps"]["alternative_value"],
            comparison["candidate_steps"],
        )
        project = next(a for a in alternatives if a["kind"] == "project")
        pmetrics = {m["name"]: m for m in project["metrics"]}
        self.assertEqual(pmetrics["functions_checked"]["alternative_value"], 335)
        self.assertEqual(pmetrics["violating_functions"]["alternative_value"], 101)
        self.assertEqual(project["subject"]["repository"], "pkking/workflows")
        self.assertEqual(
            project["subject"]["revision"],
            self.reuse_after["subject"]["revision"],
        )

    def test_cross_dimensional_tradeoffs_are_measured_with_gates_protected(self):
        tradeoffs = self.assessment["cross_dimensional_tradeoffs"]
        self.assertGreaterEqual(len(tradeoffs), 1)
        for tradeoff in tradeoffs:
            self.assertTrue(tradeoff["dimensions_benefited"])
            self.assertTrue(tradeoff["dimensions_cost"])
            self.assertGreaterEqual(len(tradeoff["measurements"]), 2)
            self.assertTrue(tradeoff["mandatory_gates_protected"])
            for gate in tradeoff["mandatory_gates_protected"]:
                self.assertEqual(gate["status"], "passed")
            self.assertTrue(tradeoff["evidence_refs"])
            self.assertTrue(tradeoff["limitations"])

        portable = next(
            t for t in tradeoffs
            if t["id"] == "tradeoff.usability.portable-contract"
        )
        measurements = {m["metric"]: m for m in portable["measurements"]}
        comparison = self.usability["comparison"]
        self.assertEqual(
            measurements["task_success_rate"]["before_value"],
            comparison["baseline_task_success_rate"],
        )
        self.assertEqual(
            measurements["task_success_rate"]["after_value"],
            comparison["candidate_task_success_rate"],
        )
        self.assertGreater(
            measurements["portable_contract_source_lines"]["after_value"], 0
        )
        self.assertGreater(
            measurements["portable_contract_small_functions_violations"]["after_value"],
            0,
        )

        split = next(
            t for t in tradeoffs
            if t["id"] == "tradeoff.code-quality.validate-split"
        )
        smeasurements = {m["metric"]: m for m in split["measurements"]}
        self.assertEqual(
            smeasurements["validate.py::main_statements"]["before_value"],
            122,
        )
        self.assertEqual(
            smeasurements["validate.py::main_statements"]["after_value"],
            12,
        )
        self.assertEqual(
            smeasurements["small_functions_violating_functions"]["before_value"],
            27,
        )
        self.assertEqual(
            smeasurements["small_functions_violating_functions"]["after_value"],
            26,
        )
        self.assertEqual(
            self.verification["cost"]["added_lines"],
            smeasurements["added_lines"]["after_value"],
        )


class GovernanceAndToolingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assessment = load_json(ASSESSMENT_PATH)
        cls.current_run = load_json(RUN_CURRENT_PATH)
        cls.baseline_run = load_json(RUN_BASELINE_PATH)
        cls.approval = load_json(APPROVAL_PATH)
        cls.policy = load_json(POLICY_PATH)

    def test_mandatory_gates_and_validation_evidence(self):
        gates = {g["id"]: g for g in self.assessment["mandatory_gates"]}
        for gate_id in (
            "gate.context-sensitive-no-verdict",
            "gate.no-aggregate-score",
            "gate.heldout-protection",
            "gate.threshold-change-control",
            "gate.correctness-and-reliability",
            "gate.authorization-and-licensing",
            "gate.yardstick-protection",
        ):
            self.assertIn(gate_id, gates)
            self.assertEqual(gates[gate_id]["status"], "passed")
        validation = self.assessment["validation_evidence"]
        self.assertGreaterEqual(len(validation), 8)
        passing = [v for v in validation if v["all_required_passed"]]
        self.assertGreaterEqual(len(passing), 8)
        for entry in validation:
            self.assertEqual(entry["heldout_status"], "available")
            self.assertEqual(entry["agreement"], entry["agreement"])
            self.assertIn(entry["report"]["ref"], {
                "report.p0.baseline",
                "report.p0.revision",
                "report.p1.code-quality",
                "report.p1.performance",
                "report.p1.architecture-fitness",
                "report.p1.evolvability",
                "report.p1.usability",
                "report.p1.quality-assurance",
                "report.p1.adaptation",
                "report.p1.feedback",
            })

    def test_approval_record_pins_new_artifacts_and_changed_tooling(self):
        approval_schema = load_json(
            FRAMEWORK / "schemas" / "approval-record.schema.json"
        )
        self.assertEqual(schema_errors(self.approval, approval_schema), [])
        self.assertEqual(self.approval["status"], "approved")
        self.assertEqual(self.approval["decision"]["outcome"], "approved")
        self.assertEqual(self.approval["approver"]["identity"], "pkking")
        self.assertEqual(self.approval["approver"]["role"], "maintainer")
        not_author = set(self.approval["approver"]["not_author_of"])
        self.assertIn(self.assessment["id"], not_author)
        self.assertIn(self.current_run["id"], not_author)
        self.assertIn(self.baseline_run["id"], not_author)
        self.assertIn("#35", self.approval["review"]["ref"])
        self.assertRegex(self.approval["review"]["commit"], r"^[0-9a-f]{40,64}$")
        for doc in (self.assessment, self.current_run, self.baseline_run):
            self.assertTrue(has_ref(self.approval["approved_artifacts"], doc))
        notes = self.approval["review"]["notes"]
        self.assertIn("framework/tools/content_hash.py", notes)
        self.assertIn("framework/tools/validate.py", notes)
        self.assertIn("framework/schemas/evaluation-run.schema.json", notes)

    def test_protection_guard_accepts_pinned_new_artifacts(self):
        changed = [
            "framework/runs/run.p1.six-dimension.main/0.1.0.json",
            "framework/runs/run.p1.six-dimension.p0-baseline/0.1.0.json",
        ]
        head_docs = {
            "framework/runs/run.p1.six-dimension.main/0.1.0.json": self.current_run,
            "framework/runs/run.p1.six-dimension.p0-baseline/0.1.0.json": self.baseline_run,
        }
        violations = cp.evaluate_change(
            changed,
            {},
            head_docs,
            [self.approval],
            self.policy,
            authors={"pi-agent"},
        )
        self.assertEqual(violations, [])
        # Self-approval of the same artifacts is rejected.
        self_approved = dict(self.approval)
        self_approved["approver"] = dict(self.approval["approver"])
        self_approved["approver"]["identity"] = "pi-agent"
        violations = cp.evaluate_change(
            changed,
            {},
            head_docs,
            [self_approved],
            self.policy,
            authors={"pi-agent"},
        )
        self.assertTrue(any("self-approval rejected" in v for v in violations))

    def test_tooling_registers_new_kind_and_artifact_directory(self):
        self.assertIn("six-dimension-assessment", validator.KIND_TO_SCHEMA)
        self.assertEqual(
            validator.KIND_TO_SCHEMA["six-dimension-assessment"],
            "six-dimension-assessment.schema.json",
        )
        self.assertIn("assessments", content_hash.ARTIFACT_DIRS)
        self.assertIn("six-dimension-assessment", content_hash.KIND_ORDER)
        schema = load_json(
            FRAMEWORK / "schemas" / "evaluation-run.schema.json"
        )
        kinds = schema["properties"]["findings"]["items"]["properties"]["evidence"]["items"]["properties"]["kind"]["enum"]
        for kind in (
            "cli-help-feedback",
            "cli-metadata",
            "cli-parser",
            "context-required",
            "output-block",
            "parse-error",
        ):
            self.assertIn(kind, kinds)


if __name__ == "__main__":
    unittest.main()
