"""Stdlib unittest tests for the reference evaluator runtime and candidates."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.contract import to_sarif, to_sarif_many  # noqa: E402
from framework.runtime.manifests import (  # noqa: E402
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    list_evaluator_manifests,
    verify_manifest,
)
from framework.runtime.runner import (  # noqa: E402
    run_all,
    run_demo,
    run_evaluator,
)
from framework.runtime.target import TargetTree  # noqa: E402

FIXTURES = REPO_ROOT / "framework" / "evaluators" / "fixtures"
FITNESS = REPO_ROOT / "framework" / "tools" / "fitness.py"


def fixture_dir(evaluator_id, name):
    return FIXTURES / evaluator_id / name


class ManifestTests(unittest.TestCase):
    def test_active_approved_manifests_verify(self):
        manifests = active_evaluator_manifests()
        self.assertEqual(len(manifests), 15)
        kinds = set()
        criteria = set()
        versions = {}
        for _path, doc in manifests:
            self.assertEqual(doc["status"], "approved")
            self.assertEqual(verify_manifest(doc), [])
            versions[doc["id"]] = doc["version"]
            kinds.add(doc["evaluator_kind"])
            criteria.add(doc["criterion"]["ref"])
            self.assertEqual(
                sorted(doc["outputs"]["outcome_enum"]),
                sorted(
                    [
                        "passed",
                        "failed",
                        "not-applicable",
                        "not-evaluated",
                        "unavailable",
                    ]
                ),
            )
            self.assertTrue(doc["outputs"]["limitations"]["must_report"])
            self.assertEqual(doc["implementation"]["runtime"], "python3-stdlib")
        self.assertEqual(kinds, {"deterministic", "semantic"})
        self.assertEqual(len(criteria), 15)
        self.assertEqual(
            versions["evaluator.code-quality.naming.intention-revealing.rubric"],
            "0.1.1",
        )
        self.assertEqual(
            versions["evaluator.code-quality.complexity.small-functions.ast"],
            "0.3.0",
        )

    def test_all_manifests_retain_prior_and_rejected_versions(self):
        manifests = [
            (path, doc)
            for path, doc in list_evaluator_manifests()
            if doc["id"].startswith("evaluator.code-quality.")
        ]
        by_key = {(doc["id"], doc["version"]): doc for _p, doc in manifests}
        self.assertEqual(len(manifests), 9)
        self.assertEqual(
            by_key[
                ("evaluator.code-quality.naming.intention-revealing.rubric", "0.1.0")
            ]["status"],
            "approved",
        )
        self.assertEqual(
            by_key[
                ("evaluator.code-quality.naming.intention-revealing.rubric", "0.1.1")
            ]["status"],
            "approved",
        )
        self.assertEqual(
            by_key[
                ("evaluator.code-quality.complexity.small-functions.ast", "0.1.0")
            ]["status"],
            "approved",
        )
        self.assertEqual(
            by_key[
                ("evaluator.code-quality.complexity.small-functions.ast", "0.3.0")
            ]["status"],
            "approved",
        )
        flawed = by_key[
            ("evaluator.code-quality.complexity.small-functions.ast", "0.2.0")
        ]
        self.assertEqual(flawed["status"], "candidate")
        self.assertIn("FLAWED", flawed["lineage"]["revision_reason"])

    def test_manifest_criterion_hash_mismatch_is_detected(self):
        _path, doc = active_evaluator_manifests()[0]
        tampered = json.loads(json.dumps(doc))
        tampered["criterion"]["content_hash"] = "sha256:" + "0" * 64
        tampered["content_hash"] = compute_content_hash(tampered)
        errors = verify_manifest(tampered)
        self.assertTrue(any("criterion content_hash mismatch" in e for e in errors))
        with self.assertRaises(ManifestError):
            from framework.runtime.runner import _run_manifest

            _run_manifest(
                tampered,
                fixture_dir(tampered["id"], "compliant"),
            )

    def test_manifest_own_hash_mismatch_is_detected(self):
        _path, doc = active_evaluator_manifests()[0]
        tampered = json.loads(json.dumps(doc))
        tampered["content_hash"] = "sha256:" + "f" * 64
        errors = verify_manifest(tampered)
        self.assertTrue(any("manifest content_hash mismatch" in e for e in errors))


class DemoOutcomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = run_demo(FIXTURES)

    def test_all_demo_fixtures_match_expected_outcomes(self):
        self.assertTrue(self.entries)
        mismatches = [
            (e["evaluator"], e["fixture"], e["outcome"], e["expected_outcome"])
            for e in self.entries
            if not e["matched"]
        ]
        self.assertEqual(mismatches, [])

    def test_each_evaluator_has_compliant_and_violating_examples(self):
        by_evaluator = {}
        for entry in self.entries:
            by_evaluator.setdefault(entry["evaluator"], set()).add(entry["fixture"])
        self.assertGreaterEqual(len(by_evaluator), 12)
        for evaluator_id, fixtures in by_evaluator.items():
            self.assertIn("compliant", fixtures, evaluator_id)
            self.assertIn("violating", fixtures, evaluator_id)

    def test_required_result_fields_present_and_evidence_concrete(self):
        for entry in self.entries:
            result = entry["result"]
            self.assertEqual(result["contract"], "software-fitness-evaluator-result/1.0")
            self.assertIn(
                result["outcome"],
                ["passed", "failed", "not-applicable", "not-evaluated", "unavailable"],
            )
            self.assertRegex(result["criterion"]["content_hash"], r"^sha256:[0-9a-f]{64}$")
            self.assertRegex(result["evaluator"]["content_hash"], r"^sha256:[0-9a-f]{64}$")
            self.assertTrue(result["evidence"], entry["evaluator"])
            self.assertTrue(result["limitations"], entry["evaluator"])
            for item in result["evidence"]:
                for field in ("kind", "location", "observed", "reproduce"):
                    self.assertIn(field, item)
                    self.assertTrue(item[field], f"{entry['evaluator']} missing {field}")
            self.assertIn("handling", result)
            self.assertIn("unsupported", result["handling"])
            self.assertIn("ambiguous", result["handling"])

    def test_deterministic_repeatability(self):
        again = run_demo(FIXTURES)
        self.assertEqual(
            json.dumps(self.entries, sort_keys=True),
            json.dumps(again, sort_keys=True),
        )

    def test_deterministic_and_semantic_candidates_pass_and_fail(self):
        expected = {
            "evaluator.code-quality.complexity.small-functions.ast": "deterministic",
            "evaluator.code-quality.naming.intention-revealing.rubric": "semantic",
            "evaluator.code-quality.functions.do-one-thing.rubric": "semantic",
            "evaluator.code-quality.duplication.avoid-repetition.rubric": "semantic",
            "evaluator.code-quality.intent.explain-in-code.rubric": "semantic",
        }
        for evaluator_id in expected:
            compliant = run_evaluator(
                evaluator_id, fixture_dir(evaluator_id, "compliant")
            )
            violating = run_evaluator(
                evaluator_id, fixture_dir(evaluator_id, "violating")
            )
            self.assertEqual(compliant["outcome"], "passed", evaluator_id)
            self.assertEqual(violating["outcome"], "failed", evaluator_id)

    def test_ambiguous_fixtures_return_not_evaluated(self):
        ambiguous = {
            "evaluator.code-quality.naming.intention-revealing.rubric",
            "evaluator.code-quality.functions.do-one-thing.rubric",
            "evaluator.code-quality.intent.explain-in-code.rubric",
            "evaluator.performance.measurement.reproducible-baseline.record",
            "evaluator.performance.bottleneck.resource-constraint.rubric",
            "evaluator.performance.efficiency.unit-resource-cost.record",
            "evaluator.architecture-fitness.quality.scenario-evidence.record",
            "evaluator.architecture-fitness.dependencies.boundary-direction.ast",
            "evaluator.architecture-fitness.tradeoffs.decision-evidence.record",
        }
        for evaluator_id in ambiguous:
            result = run_evaluator(
                evaluator_id, fixture_dir(evaluator_id, "ambiguous")
            )
            self.assertEqual(result["outcome"], "not-evaluated", evaluator_id)
            self.assertTrue(result["handling"]["ambiguous"], evaluator_id)
            self.assertEqual(
                result["handling"]["criterion_definition"], "insufficient_evidence"
            )


class UnsupportedRoutingTests(unittest.TestCase):
    CONTEXT_ID = "evaluator.code-quality.comments.context-sensitive.unsupported"

    def test_context_sensitive_never_passes_or_fails(self):
        for name in ("compliant", "violating", "no-comments"):
            result = run_evaluator(self.CONTEXT_ID, fixture_dir(self.CONTEXT_ID, name))
            self.assertNotIn(result["outcome"], ("passed", "failed"))
            self.assertTrue(result["handling"]["unsupported"])

    def test_context_sensitive_routes_comments_to_not_evaluated(self):
        for name in ("compliant", "violating"):
            result = run_evaluator(self.CONTEXT_ID, fixture_dir(self.CONTEXT_ID, name))
            self.assertEqual(result["outcome"], "not-evaluated")
            self.assertEqual(result["handling"]["criterion_definition"], "unsupported")
            self.assertTrue(
                any("requires context" in item.lower() for item in result["limitations"])
            )

    def test_context_sensitive_without_comments_is_not_applicable(self):
        result = run_evaluator(
            self.CONTEXT_ID, fixture_dir(self.CONTEXT_ID, "no-comments")
        )
        self.assertEqual(result["outcome"], "not-applicable")
        self.assertEqual(result["handling"]["criterion_definition"], "non_applicability")


class RuntimeEdgeCaseTests(unittest.TestCase):
    def test_docs_only_target_is_not_applicable(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "README.md").write_text("# docs only\n")
            result = run_evaluator(
                "evaluator.code-quality.complexity.small-functions.ast", tmp
            )
            self.assertEqual(result["outcome"], "not-applicable")
            self.assertEqual(result["handling"]["criterion_definition"], "non_applicability")

    def test_non_python_source_is_unsupported_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "app.js").write_text("function main() { return 1; }\n")
            result = run_evaluator(
                "evaluator.code-quality.complexity.small-functions.ast", tmp
            )
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(result["handling"]["unsupported"])

    def test_unparseable_python_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "broken.py").write_text("def broken(:\n    pass\n")
            result = run_evaluator(
                "evaluator.code-quality.complexity.small-functions.ast", tmp
            )
            self.assertEqual(result["outcome"], "unavailable")
            self.assertTrue(
                any("parse" in item["observed"].lower() for item in result["evidence"])
            )

    def test_approved_exception_config_covers_violating_function(self):
        evaluator_id = "evaluator.code-quality.complexity.small-functions.ast"
        config = {
            "exceptions": [
                {
                    "id": "exception.legacy-approved",
                    "function": "example.py::overgrown_routine",
                    "justification": "legacy function approved for P0 demo",
                }
            ]
        }
        result = run_evaluator(
            evaluator_id,
            fixture_dir(evaluator_id, "violating"),
            config=config,
        )
        self.assertEqual(result["outcome"], "passed")
        self.assertTrue(
            any("exception.legacy-approved" in item["observed"] for item in result["evidence"])
        )

    def test_pinned_revision_is_recorded_and_tree_hash_is_stable(self):
        target = fixture_dir(
            "evaluator.code-quality.complexity.small-functions.ast", "compliant"
        )
        first = TargetTree(target).subject
        second = TargetTree(target).subject
        self.assertEqual(first, second)
        self.assertEqual(first["revision_type"], "tree-hash")
        self.assertRegex(first["revision"], r"^sha256:[0-9a-f]{64}$")

    def test_run_all_covers_active_evaluators(self):
        target = fixture_dir(
            "evaluator.code-quality.complexity.small-functions.ast", "compliant"
        )
        results = run_all(target)
        self.assertEqual(len(results), len(active_evaluator_manifests()))
        refs = {r["criterion"]["ref"] for r in results}
        self.assertTrue(
            {
                "criterion.code-quality.comments.context-sensitive",
                "criterion.code-quality.complexity.small-functions",
                "criterion.code-quality.duplication.avoid-repetition",
                "criterion.code-quality.functions.do-one-thing",
                "criterion.code-quality.intent.explain-in-code",
                "criterion.code-quality.naming.intention-revealing",
                "criterion.performance.measurement.reproducible-baseline",
                "criterion.performance.bottleneck.resource-constraint",
                "criterion.performance.efficiency.unit-resource-cost",
                "criterion.evolvability.behavior-preserving-change",
                "criterion.evolvability.change-propagation.coupling",
                "criterion.evolvability.domain-boundary.isolation",
                "criterion.architecture-fitness.quality.scenario-evidence",
                "criterion.architecture-fitness.dependencies.boundary-direction",
                "criterion.architecture-fitness.tradeoffs.decision-evidence",
            }
            <= refs
        )


class SarifEnvelopeTests(unittest.TestCase):
    def test_sarif_export_shape(self):
        result = run_evaluator(
            "evaluator.code-quality.complexity.small-functions.ast",
            fixture_dir(
                "evaluator.code-quality.complexity.small-functions.ast", "violating"
            ),
        )
        sarif = to_sarif(result)
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"]), 1)
        run = sarif["runs"][0]
        self.assertEqual(
            run["tool"]["driver"]["name"], "software-fitness-reference-evaluator"
        )
        self.assertEqual(len(run["results"]), 1)
        sarif_result = run["results"][0]
        self.assertEqual(sarif_result["ruleId"], result["criterion"]["ref"])
        self.assertEqual(sarif_result["kind"], "fail")
        self.assertEqual(sarif_result["level"], "error")
        self.assertEqual(
            sarif_result["properties"]["evaluator"]["content_hash"],
            result["evaluator"]["content_hash"],
        )
        self.assertIn("partialFingerprints", sarif_result)

    def test_sarif_many_and_not_evaluated_mapping(self):
        entries = run_demo(FIXTURES)
        sarif = to_sarif_many([entry["result"] for entry in entries])
        self.assertEqual(len(sarif["runs"]), len(entries))
        context = run_evaluator(
            "evaluator.code-quality.comments.context-sensitive.unsupported",
            fixture_dir(
                "evaluator.code-quality.comments.context-sensitive.unsupported",
                "compliant",
            ),
        )
        context_sarif = to_sarif(context)["runs"][0]["results"][0]
        self.assertEqual(context_sarif["kind"], "review")
        self.assertEqual(context_sarif["level"], "warning")


class CliTests(unittest.TestCase):
    def _run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(FITNESS), *args],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            timeout=60,
        )

    def test_cli_verify_and_list(self):
        verify = self._run_cli("verify")
        self.assertEqual(verify.returncode, 0, verify.stderr)
        expected_count = len(list_evaluator_manifests())
        self.assertIn(
            f"All {expected_count} evaluator manifest(s) verified", verify.stdout
        )
        listing = self._run_cli("list", "--format", "json")
        self.assertEqual(listing.returncode, 0, listing.stderr)
        docs = json.loads(listing.stdout)
        self.assertEqual(len(docs), expected_count)
        statuses = [d["status"] for d in docs]
        self.assertEqual(statuses.count("candidate"), 1)
        self.assertEqual(statuses.count("approved"), expected_count - 1)
        candidate = next(d for d in docs if d["status"] == "candidate")
        self.assertEqual(candidate["version"], "0.2.0")
        self.assertEqual(
            candidate["id"],
            "evaluator.code-quality.complexity.small-functions.ast",
        )

    def test_cli_run_and_demo(self):
        evaluator_id = "evaluator.code-quality.complexity.small-functions.ast"
        run = self._run_cli(
            "run",
            "--evaluator",
            evaluator_id,
            "--target",
            str(fixture_dir(evaluator_id, "violating")),
            "--format",
            "json",
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["outcome"], "failed")
        demo = self._run_cli("demo", "--format", "json")
        self.assertEqual(demo.returncode, 0, demo.stderr)
        payload = json.loads(demo.stdout)
        self.assertTrue(payload["all_matched"])
        self.assertGreaterEqual(
            len(payload["entries"]), 2 * len(active_evaluator_manifests())
        )


if __name__ == "__main__":
    unittest.main()
