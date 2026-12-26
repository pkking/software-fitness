"""Stdlib unittest tests for #22 governance artifacts and yardstick protection."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import active_evaluator_manifests, compute_content_hash  # noqa: E402
from framework.runtime.runner import run_evaluator  # noqa: E402
from framework.tools import check_protection as cp  # noqa: E402

FRAMEWORK = REPO_ROOT / "framework"
APPROVALS = FRAMEWORK / "approvals"
VALIDATION = FRAMEWORK / "validation"
POLICY_PATH = APPROVALS / "policy.software-fitness.p0.json"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def approval_by_id(record_id):
    for path in sorted(APPROVALS.rglob("*.json")):
        doc = load_json(path)
        if doc.get("kind") == "approval-record" and doc.get("id") == record_id:
            return doc
    raise AssertionError(f"approval record not found: {record_id}")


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


class EvaluatorApprovalTests(unittest.TestCase):
    def test_six_v010_evaluators_approved_with_validation_evidence(self):
        record = approval_by_id("approval.p0.evaluators")
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertIsNone(record["previous_version"])
        self.assertEqual(record["approver"]["identity"], "pkking")
        self.assertEqual(record["approver"]["role"], "maintainer")
        self.assertIn("#22", record["review"]["ref"])
        self.assertRegex(record["review"]["commit"], r"^[0-9a-f]{40,64}$")
        self.assertIn(
            "report.p0.baseline/0.1.0.json", record["review"]["notes"]
        )
        self.assertTrue(record["decision"].get("conditions"))

        report = load_json(
            VALIDATION / "reports" / "report.p0.baseline" / "0.1.0.json"
        )
        config = load_json(VALIDATION / "config.p0.json")
        self.assertTrue(has_ref(record["approved_artifacts"], report))
        self.assertTrue(has_ref(record["approved_artifacts"], config))
        self.assertEqual(config["status"], "approved")
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertEqual(report["splits"]["public"]["case_count"], 52)
        self.assertEqual(report["splits"]["heldout"]["case_count"], 24)

        p0_evaluator_ids = {
            "evaluator.code-quality.comments.context-sensitive.unsupported",
            "evaluator.code-quality.complexity.small-functions.ast",
            "evaluator.code-quality.duplication.avoid-repetition.rubric",
            "evaluator.code-quality.functions.do-one-thing.rubric",
            "evaluator.code-quality.intent.explain-in-code.rubric",
            "evaluator.code-quality.naming.intention-revealing.rubric",
        }
        approved_manifests = []
        for path in sorted((FRAMEWORK / "evaluators").glob("*/*.json")):
            doc = load_json(path)
            if doc.get("version") == "0.1.0" and doc.get("id") in p0_evaluator_ids:
                approved_manifests.append(doc)
        self.assertEqual(len(approved_manifests), 6)
        for manifest in approved_manifests:
            self.assertEqual(manifest["status"], "approved")
            self.assertTrue(has_ref(record["approved_artifacts"], manifest))
            criterion = load_json(
                FRAMEWORK
                / "criteria"
                / manifest["criterion"]["ref"]
                / f"{manifest['criterion']['version']}.json"
            )
            self.assertTrue(has_ref(record["approved_artifacts"], criterion))
            self.assertEqual(
                manifest["criterion"]["content_hash"], criterion["content_hash"]
            )
            self.assertEqual(manifest["validation"]["evidence_ref"], "framework/validation/reports/report.p0.baseline/0.1.0.json")


class FlawedCandidateRejectionTests(unittest.TestCase):
    def test_overfitted_candidate_rejected_on_heldout_cases(self):
        flawed_path = (
            FRAMEWORK
            / "evaluators"
            / "evaluator.code-quality.complexity.small-functions.ast"
            / "0.2.0.json"
        )
        flawed = load_json(flawed_path)
        self.assertEqual(flawed["status"], "candidate")
        self.assertIn("FLAWED", flawed["lineage"]["revision_reason"])
        record = approval_by_id("approval.p0.rejected-small-functions-overfit")
        self.assertEqual(record["status"], "rejected")
        self.assertEqual(record["decision"]["outcome"], "rejected")
        self.assertTrue(has_ref(record["approved_artifacts"], flawed))
        prior = load_json(flawed_path.with_name("0.1.0.json"))
        self.assertEqual(record["previous_version"], artifact_ref(prior))

        report = load_json(
            VALIDATION
            / "reports"
            / "report.p0.flawed-candidate"
            / "0.1.0.json"
        )
        self.assertTrue(has_ref(record["approved_artifacts"], report))
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["splits"]["public"]["overall"]["agreement"], 1.0)
        self.assertLess(report["splits"]["heldout"]["overall"]["agreement"], 1.0)
        self.assertGreaterEqual(
            report["splits"]["heldout"]["overall"]["false_negatives"], 1
        )
        self.assertGreaterEqual(
            report["splits"]["heldout"]["overall"]["out_of_scope_forced_verdicts"],
            1,
        )
        self.assertFalse(report["threshold_results"]["all_required_passed"])

        active = {(doc["id"], doc["version"]) for _p, doc in active_evaluator_manifests()}
        self.assertNotIn((flawed["id"], "0.2.0"), active)
        self.assertIn((flawed["id"], "0.3.0"), active)
        for path in sorted(VALIDATION.glob("config*.json")):
            config = load_json(path)
            refs = {(e["ref"], e["version"]) for e in config["evaluators"]}
            self.assertNotIn((flawed["id"], "0.2.0"), refs)


class AuthorizedRevisionTests(unittest.TestCase):
    def test_revision_lineage_evidence_and_prior_version_retention(self):
        dir_path = (
            FRAMEWORK
            / "evaluators"
            / "evaluator.code-quality.naming.intention-revealing.rubric"
        )
        prior = load_json(dir_path / "0.1.0.json")
        revised = load_json(dir_path / "0.1.1.json")
        self.assertTrue((dir_path / "0.1.0.json").is_file())
        self.assertTrue((dir_path / "0.1.1.json").is_file())
        self.assertEqual(prior["status"], "approved")
        self.assertEqual(revised["status"], "approved")
        self.assertEqual(revised["criterion"], prior["criterion"])
        self.assertEqual(revised["criterion"]["ref"], prior["criterion"]["ref"])
        self.assertEqual(revised["criterion"]["version"], prior["criterion"]["version"])
        self.assertEqual(
            revised["criterion"]["content_hash"], prior["criterion"]["content_hash"]
        )
        self.assertEqual(
            revised["lineage"]["supersedes"],
            "evaluator.code-quality.naming.intention-revealing.rubric@0.1.0",
        )

        record = approval_by_id("approval.p0.evaluator-revision-naming")
        self.assertEqual(record["status"], "approved")
        self.assertEqual(record["decision"]["outcome"], "approved")
        self.assertEqual(record["previous_version"], artifact_ref(prior))
        self.assertTrue(has_ref(record["approved_artifacts"], revised))

        report = load_json(
            VALIDATION / "reports" / "report.p0.revision" / "0.1.0.json"
        )
        self.assertTrue(has_ref(record["approved_artifacts"], report))
        self.assertEqual(report["status"], "completed")
        self.assertTrue(report["threshold_results"]["all_required_passed"])
        self.assertEqual(report["splits"]["public"]["case_count"], 53)
        self.assertEqual(report["splits"]["heldout"]["case_count"], 24)
        self.assertEqual(report["overall"]["metrics"]["total_cases"], 77)
        self.assertIn(
            {
                "ref": revised["id"],
                "version": revised["version"],
                "content_hash": revised["content_hash"],
            },
            report["evaluators"],
        )

        baseline_config = load_json(VALIDATION / "config.p0.json")
        revision_config = load_json(VALIDATION / "config.p0.revision.json")
        self.assertEqual(revision_config["thresholds"], baseline_config["thresholds"])
        self.assertEqual(
            revision_config["splits"]["heldout"]["pinned_manifest_hash"],
            baseline_config["splits"]["heldout"]["pinned_manifest_hash"],
        )
        self.assertEqual(revision_config["splits"]["public"]["case_count"], 53)

        old_cases = load_json(
            VALIDATION
            / "cases"
            / "criterion.code-quality.naming.intention-revealing"
            / "0.1.0.json"
        )
        new_cases = load_json(
            VALIDATION
            / "cases"
            / "criterion.code-quality.naming.intention-revealing"
            / "0.2.0.json"
        )
        old_ids = {case["id"] for case in old_cases["cases"]}
        new_by_id = {case["id"]: case for case in new_cases["cases"]}
        for case_id in old_ids:
            self.assertIn(case_id, new_by_id)
        regression = new_by_id["naming.compliant.external-interface-exception"]
        self.assertEqual(regression["expected_outcome"], "passed")
        self.assertTrue(has_ref(record["approved_artifacts"], new_cases))
        self.assertEqual(
            old_cases["content_hash"],
            next(
                entry["content_hash"]
                for entry in baseline_config["splits"]["public"]["case_sets"]
                if entry["ref"] == "cases.public.naming"
            ),
        )

    def test_confirmed_finding_reproduces_on_v010_and_is_fixed_in_v011(self):
        case = load_json(
            VALIDATION
            / "cases"
            / "criterion.code-quality.naming.intention-revealing"
            / "0.2.0.json"
        )
        regression = next(
            c
            for c in case["cases"]
            if c["id"] == "naming.compliant.external-interface-exception"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, content in regression["files"].items():
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            evaluator_id = "evaluator.code-quality.naming.intention-revealing.rubric"
            old_result = run_evaluator(
                evaluator_id,
                root,
                version="0.1.0",
                config=regression.get("evaluator_config"),
            )
            new_result = run_evaluator(
                evaluator_id,
                root,
                version="0.1.1",
                config=regression.get("evaluator_config"),
            )
            self.assertEqual(old_result["outcome"], "failed")
            self.assertEqual(new_result["outcome"], "passed")
            self.assertTrue(
                any(
                    "exception.external-interface-name" in item["observed"]
                    for item in new_result["evidence"]
                )
            )


class ProtectionGuardTests(unittest.TestCase):
    def setUp(self):
        self.policy = load_json(POLICY_PATH)

    def _approval(self, approver="pkking", status="approved", artifacts=None, notes=""):
        outcome = "approved" if status == "approved" else "rejected"
        return {
            "kind": "approval-record",
            "id": "approval.test",
            "status": status,
            "approver": {
                "identity": approver,
                "role": "maintainer",
                "authority_basis": "test",
            },
            "approved_artifacts": artifacts or [],
            "review": {
                "platform": "github",
                "type": "commit-review",
                "ref": "#22",
                "commit": "0" * 40,
                "notes": notes,
            },
            "previous_version": None,
            "decision": {"outcome": outcome, "rationale": "test", "conditions": []},
        }

    def _manifest(self, content_hash="sha256:" + "a" * 64, status="approved"):
        return {
            "kind": "evaluator-manifest",
            "id": "evaluator.test",
            "version": "0.1.0",
            "status": status,
            "content_hash": content_hash,
        }

    def _validation_report(self, manifest):
        return {
            "kind": "validation-report",
            "id": "report.test",
            "version": "0.1.0",
            "status": "completed",
            "evaluators": [artifact_ref(manifest)],
            "threshold_results": {"all_required_passed": True},
            "splits": {"heldout": {"status": "available"}},
        }

    def test_self_approved_change_is_rejected(self):
        manifest = self._manifest()
        record = self._approval(
            approver="author1",
            artifacts=[artifact_ref(manifest)],
        )
        report = self._validation_report(manifest)
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": manifest},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[report],
            validation_configs=[],
        )
        self.assertTrue(any("self-approval rejected" in v for v in violations))
        self.assertTrue(
            any("without non-author approval-record pin" in v for v in violations)
        )

    def test_threshold_change_without_approval_is_rejected(self):
        base = {
            "kind": "validation-config",
            "id": "validation.config.test",
            "version": "0.1.0",
            "thresholds": {"min_agreement": 1.0, "change_control": "approval-required"},
            "content_hash": "sha256:" + "1" * 64,
        }
        head = json.loads(json.dumps(base))
        head["thresholds"]["min_agreement"] = 0.5
        head["content_hash"] = "sha256:" + "2" * 64
        violations = cp.evaluate_change(
            ["framework/validation/config.p0.json"],
            {"framework/validation/config.p0.json": base},
            {"framework/validation/config.p0.json": head},
            [],
            self.policy,
            {"author1"},
            validation_reports=[],
            validation_configs=[head],
        )
        self.assertTrue(
            any("threshold change requires" in v for v in violations), violations
        )

    def test_tampered_artifact_hash_does_not_match_pinned_approval(self):
        pinned = self._manifest("sha256:" + "a" * 64)
        tampered = self._manifest("sha256:" + "b" * 64)
        record = self._approval(artifacts=[artifact_ref(pinned)])
        report = self._validation_report(tampered)
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": tampered},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[report],
            validation_configs=[],
        )
        self.assertTrue(
            any("without non-author approval-record pin" in v for v in violations),
            violations,
        )

    def test_non_author_approval_pinning_new_hash_is_accepted(self):
        manifest = self._manifest()
        record = self._approval(artifacts=[artifact_ref(manifest)])
        report = self._validation_report(manifest)
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": manifest},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[report],
            validation_configs=[],
        )
        self.assertEqual(violations, [])

    def test_approved_evaluator_without_validation_evidence_is_rejected(self):
        manifest = self._manifest()
        record = self._approval(artifacts=[artifact_ref(manifest)])
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": manifest},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[],
            validation_configs=[],
        )
        self.assertTrue(
            any("without passing validation evidence" in v for v in violations),
            violations,
        )

    def test_rejected_candidate_requires_rejection_record_and_must_not_be_active(self):
        candidate = self._manifest("sha256:" + "c" * 64, status="candidate")
        rejection = self._approval(
            status="rejected", artifacts=[artifact_ref(candidate)]
        )
        config = {
            "kind": "validation-config",
            "id": "validation.config.test",
            "version": "0.1.0",
            "status": "approved",
            "evaluators": [artifact_ref(candidate)],
            "content_hash": "sha256:" + "d" * 64,
        }
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": candidate},
            [rejection],
            self.policy,
            {"author1"},
            validation_reports=[],
            validation_configs=[config],
        )
        self.assertTrue(
            any("referenced as active" in v for v in violations), violations
        )

    def test_unauthorized_approver_role_is_rejected(self):
        manifest = self._manifest()
        record = self._approval(artifacts=[artifact_ref(manifest)])
        record["approver"]["role"] = "contributor"
        report = self._validation_report(manifest)
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": manifest},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[report],
            validation_configs=[],
        )
        self.assertTrue(
            any(
                "approver role 'contributor' is not authorized" in v
                for v in violations
            ),
            violations,
        )

    def test_approval_status_outcome_inconsistency_is_rejected(self):
        manifest = self._manifest()
        record = self._approval(artifacts=[artifact_ref(manifest)])
        record["decision"]["outcome"] = "rejected"
        report = self._validation_report(manifest)
        violations = cp.evaluate_change(
            ["framework/evaluators/evaluator.test/0.1.0.json"],
            {},
            {"framework/evaluators/evaluator.test/0.1.0.json": manifest},
            [record],
            self.policy,
            {"author1"},
            validation_reports=[report],
            validation_configs=[],
        )
        self.assertTrue(
            any(
                "status approved but decision outcome 'rejected'" in v
                for v in violations
            ),
            violations,
        )

    def test_protected_non_artifact_change_requires_approval_mention(self):
        changed = ["framework/runtime/evaluators/example.py"]
        violations = cp.evaluate_change(
            changed,
            {},
            {"framework/runtime/evaluators/example.py": None},
            [],
            self.policy,
            {"author1"},
        )
        self.assertTrue(
            any("non-artifact file changed" in v for v in violations), violations
        )
        record = self._approval(
            notes="Reviewed non-JSON change framework/runtime/evaluators/example.py"
        )
        violations = cp.evaluate_change(
            changed,
            {},
            {"framework/runtime/evaluators/example.py": None},
            [record],
            self.policy,
            {"author1"},
        )
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
