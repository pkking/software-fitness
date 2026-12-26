"""Stdlib unittest tests for the #25 portable consumption contract."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.manifests import compute_content_hash  # noqa: E402
from framework.runtime.portability import (  # noqa: E402
    CONTRACT,
    PortabilityError,
    compare_evaluations,
    discover,
    evaluate,
    retrieve,
)
from framework.tools import validate as validator  # noqa: E402

SCHEMAS = REPO_ROOT / "framework" / "schemas"
PORTABLE = REPO_ROOT / "framework" / "tools" / "portable.py"
REPORT_PATH = (
    REPO_ROOT
    / "framework"
    / "portability"
    / "portability-report.p0"
    / "0.1.0.json"
)
PINNED_BASELINE_REVISION = (
    "f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4"
)


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo)] + list(args),
        capture_output=True,
        text=True,
        check=True,
    )


def _make_repo(root, filename="framework/runtime/app.py", body=None):
    repo = Path(root)
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "portability-test@example.com")
    _git(repo, "config", "user.name", "Portability Test")
    target = repo / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if body is None:
        body = (
            "def add(left, right):\n"
            "    total = left + right\n"
            "    return total\n"
        )
    target.write_text(body, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "initial")
    sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    return repo, sha


def _run_cli(args, input_text=None, cwd=None):
    proc = subprocess.run(
        [sys.executable, str(PORTABLE)] + list(args),
        cwd=str(cwd or REPO_ROOT),
        input=input_text,
        capture_output=True,
        text=True,
        check=False,
    )
    payload = json.loads(proc.stdout)
    return proc.returncode, payload


class DiscoveryTests(unittest.TestCase):
    def test_discover_lists_approved_criteria_and_evaluators(self):
        envelope = discover()
        self.assertEqual(envelope["contract"], CONTRACT)
        self.assertEqual(envelope["action"], "discover")
        self.assertTrue(envelope["ok"])
        self.assertEqual(len(envelope["criteria"]), 6)
        self.assertEqual(len(envelope["evaluators"]), 6)
        self.assertEqual(envelope["baseline"]["ref"], "baseline.p0.software-fitness")
        for item in envelope["criteria"]:
            self.assertTrue(item["content_hash"].startswith("sha256:"))
            self.assertEqual(item["version"], "0.1.0")
        for evaluator in envelope["evaluators"]:
            self.assertTrue(evaluator["content_hash"].startswith("sha256:"))
            self.assertEqual(evaluator["status"], "approved")
            self.assertIn(evaluator["evaluator_kind"], ("deterministic", "semantic"))
        versions = {e["ref"]: e["version"] for e in envelope["evaluators"]}
        self.assertEqual(
            versions["evaluator.code-quality.naming.intention-revealing.rubric"],
            "0.1.1",
        )

    def test_discover_via_json_request_stdin(self):
        code, payload = _run_cli(
            ["request", "--input", "-"],
            input_text=json.dumps({"action": "discover"}),
        )
        self.assertEqual(code, 0)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["discovery_digest"], discover()["discovery_digest"])


class EvaluationAndRetrievalTests(unittest.TestCase):
    def test_evaluate_pinned_revision_and_retrieve(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            envelope = evaluate(repo=repo, revision=sha)
            self.assertEqual(envelope["contract"], CONTRACT)
            self.assertEqual(envelope["action"], "evaluate")
            self.assertTrue(envelope["ok"])
            self.assertEqual(envelope["provenance"]["revision"]["revision"], sha)
            self.assertEqual(
                envelope["provenance"]["baseline"]["ref"],
                "baseline.p0.software-fitness",
            )
            self.assertEqual(len(envelope["results"]), 6)
            self.assertEqual(len(envelope["provenance"]["evaluator_set"]), 6)
            self.assertEqual(len(envelope["provenance"]["criteria"]), 6)
            self.assertEqual(
                set(envelope["statuses"]),
                {r["criterion"]["ref"] for r in envelope["results"]},
            )
            self.assertTrue(envelope["findings_signature_hash"].startswith("sha256:"))
            for result in envelope["results"]:
                self.assertIn("content_hash", result["criterion"])
                self.assertIn("content_hash", result["evaluator"])
                self.assertIn("evidence", result)
                self.assertIn("limitations", result)

            saved = Path(tmp) / "evaluate.json"
            saved.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
            retrieved = retrieve(input_path=saved)
            self.assertTrue(retrieved["ok"])
            self.assertTrue(retrieved["provenance_complete"])
            self.assertEqual(
                retrieved["findings_signature_hash"],
                envelope["findings_signature_hash"],
            )
            self.assertEqual(retrieved["statuses"], envelope["statuses"])
            self.assertEqual(retrieved["evidence_count"], envelope["evidence_count"])

    def test_evaluate_cli_captures_same_result_and_retrieve_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            eval_path = Path(tmp) / "evaluate.json"
            code, payload = _run_cli(
                [
                    "evaluate",
                    "--repo",
                    str(repo),
                    "--revision",
                    sha,
                    "--output",
                    str(eval_path),
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["findings_signature_hash"],
                             json.loads(eval_path.read_text(encoding="utf-8"))["findings_signature_hash"])
            code, retrieved = _run_cli(["retrieve", "--input", str(eval_path)])
            self.assertEqual(code, 0)
            self.assertTrue(retrieved["provenance_complete"])
            self.assertEqual(
                retrieved["findings_signature_hash"],
                payload["findings_signature_hash"],
            )

    def test_retrieve_recorded_baseline_run_artifact(self):
        envelope = retrieve(run_id="run.p0.software-fitness.repeat-1", run_version="0.1.0")
        self.assertTrue(envelope["ok"])
        self.assertTrue(envelope["provenance_complete"])
        self.assertEqual(
            envelope["provenance"]["revision"]["revision"],
            PINNED_BASELINE_REVISION,
        )
        self.assertEqual(len(envelope["findings"]), 6)
        self.assertTrue(envelope["findings_signature_hash"].startswith("sha256:"))

    def test_evaluate_with_exception_config_records_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            config_path = Path(tmp) / "config.json"
            config_path.write_text(
                json.dumps({"exceptions": []}), encoding="utf-8"
            )
            envelope = evaluate(repo=repo, revision=sha, config=config_path)
            config_info = envelope["provenance"]["evaluation_configuration"][
                "exception_config"
            ]
            self.assertIsNotNone(config_info)
            self.assertTrue(config_info["content_hash"].startswith("sha256:"))


class ErrorHandlingTests(unittest.TestCase):
    def assert_error(self, code, payload, exit_code, category, error_code):
        self.assertEqual(code, exit_code)
        self.assertEqual(payload["contract"], CONTRACT)
        self.assertIs(payload["ok"], False)
        error = payload["error"]
        self.assertEqual(error["category"], category)
        self.assertEqual(error["code"], error_code)
        self.assertEqual(error["exit_code"], exit_code)
        self.assertTrue(error["message"])

    def test_scope_error_for_excluded_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            code, payload = _run_cli(
                [
                    "evaluate",
                    "--repo",
                    str(repo),
                    "--revision",
                    sha,
                    "--scope",
                    "framework/tests",
                ]
            )
            self.assert_error(code, payload, 3, "scope", "SCOPE_ERROR")

    def test_scope_error_for_escaping_or_unapproved_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            for scope in ("../outside", "docs"):
                code, payload = _run_cli(
                    [
                        "evaluate",
                        "--repo",
                        str(repo),
                        "--revision",
                        sha,
                        "--scope",
                        scope,
                    ]
                )
                self.assert_error(code, payload, 3, "scope", "SCOPE_ERROR")

    def test_missing_evidence_for_unknown_run_and_baseline(self):
        code, payload = _run_cli(
            ["retrieve", "--run-id", "run.p0.does-not-exist", "--version", "0.1.0"]
        )
        self.assert_error(code, payload, 4, "missing-evidence", "MISSING_EVIDENCE")
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            code, payload = _run_cli(
                [
                    "evaluate",
                    "--repo",
                    str(repo),
                    "--revision",
                    sha,
                    "--baseline-id",
                    "baseline.p0.does-not-exist",
                    "--baseline-version",
                    "0.1.0",
                ]
            )
            self.assert_error(
                code, payload, 4, "missing-evidence", "MISSING_EVIDENCE"
            )

    @unittest.skipIf(os.geteuid() == 0, "root can read mode-000 files")
    def test_denied_access_for_unreadable_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            target.mkdir()
            unreadable = target / "target.py"
            unreadable.write_text("def hidden():\n    return 1\n", encoding="utf-8")
            unreadable.chmod(0)
            try:
                code, payload = _run_cli(["evaluate", "--target", str(target)])
            finally:
                unreadable.chmod(0o600)
            self.assert_error(code, payload, 5, "access-denied", "ACCESS_DENIED")

    def test_execution_failure_for_invalid_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _sha = _make_repo(Path(tmp) / "repo")
            code, payload = _run_cli(
                [
                    "evaluate",
                    "--repo",
                    str(repo),
                    "--revision",
                    "not-a-pinned-revision",
                ]
            )
            self.assert_error(
                code, payload, 6, "execution-failure", "EXECUTION_FAILURE"
            )

    def test_invalid_request_returns_json_error(self):
        code, payload = _run_cli(
            ["request", "--input", "-"],
            input_text=json.dumps({"action": "unknown"}),
        )
        self.assert_error(code, payload, 2, "invalid-request", "INVALID_REQUEST")
        with self.assertRaises(PortabilityError) as ctx:
            evaluate(repo=".", revision=None)
        self.assertEqual(ctx.exception.category, "invalid-request")


class ComparabilityTests(unittest.TestCase):
    def test_two_callers_evaluating_same_revision_are_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            first = evaluate(repo=repo, revision=sha)
            second = evaluate(repo=repo, revision=sha)
            comparison = compare_evaluations(first, second)
            self.assertTrue(comparison["comparable"])
            self.assertTrue(all(check["passed"] for check in comparison["checks"]))
            self.assertEqual(
                comparison["findings_signature_hash"],
                first["findings_signature_hash"],
            )

    def test_different_revisions_are_not_comparable(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            first = evaluate(repo=repo, revision=sha)
            (repo / "framework" / "runtime" / "app.py").write_text(
                "def add(left, right):\n    return left + right\n", encoding="utf-8"
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "-m", "second")
            sha2 = _git(repo, "rev-parse", "HEAD").stdout.strip()
            second = evaluate(repo=repo, revision=sha2)
            comparison = compare_evaluations(first, second)
            self.assertFalse(comparison["comparable"])
            failed = {c["id"] for c in comparison["checks"] if not c["passed"]}
            self.assertIn("same_revision", failed)


class ReportArtifactTests(unittest.TestCase):
    def test_report_artifact_is_valid_and_proves_comparability_and_errors(self):
        self.assertTrue(REPORT_PATH.is_file())
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        schema = json.loads(
            (SCHEMAS / "portability-report.schema.json").read_text(encoding="utf-8")
        )
        errors = []
        validator.validate_node(
            report, schema, schema, report.get("id", "<report>"), errors
        )
        self.assertEqual(errors, [])
        rule_errors = []
        validator._check_portability_report_rules(
            str(REPORT_PATH.relative_to(REPO_ROOT)), REPORT_PATH, report, rule_errors
        )
        self.assertEqual(rule_errors, [])
        self.assertEqual(report["content_hash"], compute_content_hash(report))
        self.assertTrue(report["comparability"]["comparable"])
        self.assertTrue(
            all(check["passed"] for check in report["comparability"]["checks"])
        )
        self.assertEqual(
            {case["category"] for case in report["error_cases"]},
            {"scope", "missing-evidence", "access-denied", "execution-failure"},
        )
        for case in report["error_cases"]:
            self.assertGreater(case["observed_exit_code"], 0)
            self.assertIs(case["error_payload"]["ok"], False)
        kinds = {caller["kind"] for caller in report["callers"]}
        self.assertIn("developer-workflow", kinds)
        self.assertTrue(kinds & {"external-agent", "external-ci"})

    def test_report_matches_current_pinned_revision_evaluation(self):
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        revision = report["subject"]["revision"]
        probe = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{revision}^{{commit}}"],
            capture_output=True,
        )
        if probe.returncode != 0:
            self.skipTest("pinned baseline revision not available in this checkout")
        envelope = evaluate(repo=REPO_ROOT, revision=revision)
        self.assertEqual(
            envelope["findings_signature_hash"],
            report["comparability"]["findings_signature_hash"],
        )
        self.assertEqual(
            envelope["statuses"], report["comparability"]["statuses"]
        )
        self.assertEqual(
            envelope["evidence_count"], report["comparability"]["evidence_count"]
        )


if __name__ == "__main__":
    unittest.main()
