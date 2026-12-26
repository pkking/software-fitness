"""Stdlib unittest tests for candidate verification, comparison, and rejection."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.verification import (  # noqa: E402
    DEFAULT_TARGET,
    _content_hash_check,
    _mandatory_gates_check,
    _recommendation,
    _test_suite_check,
    _validator_behavior_check,
    _yardstick_unchanged_check,
    compare_candidate,
    compare_findings,
)
from framework.tools import check_protection as cp  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

SCHEMAS = REPO_ROOT / "framework" / "schemas"
VERIFICATIONS = REPO_ROOT / "framework" / "verifications"
BASELINE_REVISION = "f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4"

SF = "criterion.code-quality.complexity.small-functions"
DOT = "criterion.code-quality.functions.do-one-thing"
DUP = "criterion.code-quality.duplication.avoid-repetition"
NAMING = "criterion.code-quality.naming.intention-revealing"
INTENT = "criterion.code-quality.intent.explain-in-code"
COMMENTS = "criterion.code-quality.comments.context-sensitive"


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo)] + list(args),
        capture_output=True,
        text=True,
        check=True,
    )


def _make_repo(root, files):
    repo = Path(root)
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "verify-test@example.com")
    _git(repo, "config", "user.name", "Verify Test")
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "initial")
    return repo, _git(repo, "rev-parse", "HEAD").stdout.strip()


def _commit(repo, files, message="change"):
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD").stdout.strip()


def _finding(criterion_ref, status, evidence):
    return {
        "id": "finding." + criterion_ref,
        "criterion": {
            "ref": criterion_ref,
            "version": "0.1.0",
            "content_hash": "sha256:" + "a" * 64,
        },
        "evaluator": {
            "ref": "evaluator." + criterion_ref,
            "version": "0.1.0",
            "content_hash": "sha256:" + "b" * 64,
        },
        "status": status,
        "scope": {"description": "scope"},
        "evidence": evidence,
        "impact": {
            "dimension": "code-quality",
            "severity": "low",
            "rationale": "test",
        },
        "uncertainty": {"level": "low", "sources": ["test"]},
    }


def _sf_evidence(location, compliant=False):
    if compliant:
        observed = (
            "function `main`: statements=12, lines=13, nesting_depth=1 "
            "(limits: statements<=25, lines<=40, nesting_depth<=3); within all limits"
        )
    else:
        observed = (
            "function `main`: statements=122, lines=191, nesting_depth=5 "
            "(limits: statements<=25, lines<=40, nesting_depth<=3); "
            "EXCEEDS LIMITS: statements 122 > max 25"
        )
    return {"kind": "metric", "location": location, "observed": observed}


def _dot_evidence(violation_locations, checked, violations, insufficient):
    evidence = [
        {
            "kind": "source-location",
            "location": location,
            "observed": "function `f`: side_effects=1 (io), decision_nodes=2; mixed responsibilities: side effect(s) [io `print`] combined with compute/decision logic",
        }
        for location in violation_locations
    ]
    evidence.append(
        {
            "kind": "judgment",
            "location": "aggregate",
            "observed": (
                f"Checked {checked} function(s) across 2 parsed file(s): "
                f"{violations} violation candidate(s), "
                f"{insufficient} insufficient-evidence candidate(s)."
            ),
        }
    )
    return evidence


def _dup_evidence(shapes):
    evidence = []
    for shape in shapes:
        evidence.append(
            {
                "kind": "source-location",
                "location": f"framework/tools/validate.py:{len(evidence) + 10}",
                "observed": (
                    f"duplicate long-block candidate shape={shape} statements=6 "
                    "occurrence=1/2 in `f`; normalized AST shape identical"
                ),
            }
        )
    return evidence


def _naming_evidence(violation_locations, checked, violations, insufficient, exceptions):
    evidence = [
        {
            "kind": "source-location",
            "location": location,
            "observed": "context-variable `tmp` matches an explicit placeholder-name pattern; the name hides the entity's role and is not covered by an exception",
        }
        for location in violation_locations
    ]
    evidence.append(
        {
            "kind": "judgment",
            "location": "aggregate",
            "observed": (
                f"Checked {checked} declared identifier(s) across 2 parsed file(s): "
                f"{violations} violation candidate(s), "
                f"{insufficient} insufficient-evidence candidate(s), "
                f"{exceptions} declared exception(s)."
            ),
        }
    )
    return evidence


def _intent_evidence(checked, violations, ambiguous):
    return [
        {
            "kind": "judgment",
            "location": "aggregate",
            "observed": (
                f"Checked {checked} comment(s) across 2 parsed file(s): "
                f"{violations} violation candidate(s), {ambiguous} ambiguous."
            ),
        }
    ]


def _baseline_findings():
    return [
        _finding(COMMENTS, "not-evaluated", [{"kind": "source-location", "location": "a.py:1", "observed": "comment candidate"}]),
        _finding(
            SF,
            "failed",
            [
                _sf_evidence("framework/tools/validate.py:130-320"),
                _sf_evidence("framework/tools/other.py:1-2"),
                _sf_evidence("framework/tools/other.py:5-8", compliant=True),
            ],
        ),
        _finding(DUP, "failed", _dup_evidence(["abc123", "def456"])),
        _finding(
            DOT,
            "failed",
            _dot_evidence(
                ["framework/tools/validate.py:130-320", "framework/tools/other.py:1-2"],
                10,
                2,
                1,
            ),
        ),
        _finding(INTENT, "passed", _intent_evidence(5, 0, 0)),
        _finding(
            NAMING,
            "failed",
            _naming_evidence(
                ["framework/tools/validate_evaluators.py:291"], 100, 1, 5, 2
            ),
        ),
    ]


def _improved_findings():
    return [
        _finding(COMMENTS, "not-evaluated", [{"kind": "source-location", "location": "a.py:1", "observed": "comment candidate"}]),
        _finding(
            SF,
            "failed",
            [
                _sf_evidence("framework/tools/validate.py:365-375", compliant=True),
                _sf_evidence("framework/tools/other.py:1-2"),
            ],
        ),
        _finding(DUP, "failed", _dup_evidence(["abc123", "def456"])),
        _finding(
            DOT,
            "failed",
            _dot_evidence(["framework/tools/other.py:1-2"], 11, 1, 1),
        ),
        _finding(INTENT, "passed", _intent_evidence(5, 0, 0)),
        _finding(
            NAMING,
            "failed",
            _naming_evidence(
                ["framework/tools/validate_evaluators.py:291"], 120, 1, 4, 1
            ),
        ),
    ]


class ComparisonLogicTests(unittest.TestCase):
    def test_verified_improvement_without_adverse_effects(self):
        result = compare_findings(_baseline_findings(), _improved_findings())
        self.assertTrue(result["benefit_verified"])
        self.assertEqual(result["adverse"], [])
        self.assertTrue(result["target"]["compliant_after"])
        metrics = {m["id"]: m for m in result["metrics"]}
        self.assertEqual(
            metrics["metric.complexity.small-functions.violating-functions"]["delta"], -1
        )
        self.assertEqual(
            metrics["metric.complexity.small-functions.violating-functions"]["direction"],
            "improved",
        )
        self.assertEqual(
            metrics["metric.functions.do-one-thing.violation-candidates"]["delta"], -1
        )
        self.assertEqual(
            metrics["metric.duplication.avoid-repetition.duplicate-groups"]["delta"], 0
        )

    def test_new_violations_and_duplicate_groups_are_adverse(self):
        candidate = _improved_findings()
        candidate[1]["evidence"].append(_sf_evidence("framework/tools/new.py:1-2"))
        candidate[2] = _finding(DUP, "failed", _dup_evidence(["abc123", "def456", "999999"]))
        candidate[5] = _finding(
            NAMING,
            "failed",
            _naming_evidence(
                [
                    "framework/tools/validate_evaluators.py:291",
                    "framework/tools/validate.py:400",
                ],
                120,
                2,
                4,
                1,
            ),
        )
        result = compare_findings(_baseline_findings(), candidate)
        self.assertFalse(result["benefit_verified"])
        descriptions = [item["description"] for item in result["adverse"]]
        self.assertIn("new function exceeding approved limits", descriptions)
        self.assertIn("new placeholder/type-encoded name violation", descriptions)
        self.assertIn("new duplicate group meets approved thresholds", descriptions)
        self.assertTrue(
            any(item["severity"] == "high" for item in result["adverse"])
        )

    def test_worsened_status_is_adverse(self):
        candidate = _improved_findings()
        candidate[4] = _finding(INTENT, "failed", _intent_evidence(5, 2, 0))
        result = compare_findings(_baseline_findings(), candidate)
        self.assertFalse(result["benefit_verified"])
        intent = [
            item
            for item in result["status_transitions"]
            if item["criterion_ref"] == INTENT
        ][0]
        self.assertEqual(intent["direction"], "worsened")
        self.assertTrue(
            any(
                item.get("criterion_ref") == INTENT and item["severity"] == "high"
                for item in result["adverse"]
            )
        )

    def test_target_not_compliant_blocks_benefit(self):
        candidate = _baseline_findings()
        candidate[1]["evidence"][0] = _sf_evidence("framework/tools/validate.py:1-5")
        result = compare_findings(_baseline_findings(), candidate)
        self.assertFalse(result["benefit_verified"])
        self.assertFalse(result["target"]["compliant_after"])


class RecommendationLogicTests(unittest.TestCase):
    def _comparison(self, benefit_verified=True, adverse=None):
        return {
            "benefit_verified": benefit_verified,
            "adverse": list(adverse or []),
        }

    def _checks(self, failed=None):
        checks = [
            {"id": "check.test-suite", "status": "passed"},
            {"id": "check.validator-behavior", "status": "passed"},
        ]
        if failed:
            for check in checks:
                if check["id"] == failed:
                    check["status"] = "failed"
        return checks

    def _candidate(self):
        return {
            "revision": "0" * 40,
            "branch": "candidate/test",
        }

    def test_accept_requires_verified_benefit_and_passing_checks(self):
        rec = _recommendation(
            self._comparison(),
            self._checks(),
            False,
            {"ok": True, "violations": []},
            self._candidate(),
            "verification.test",
        )
        self.assertEqual(rec["outcome"], "accept")
        self.assertTrue(rec["maintainer_control"])
        self.assertTrue(any("approval record" in item for item in rec["adoption_requires"]))

    def test_failed_regression_check_rejects_apparently_improved_candidate(self):
        rec = _recommendation(
            self._comparison(),
            self._checks(failed="check.validator-behavior"),
            False,
            {"ok": True, "violations": []},
            self._candidate(),
            "verification.test",
        )
        self.assertEqual(rec["outcome"], "reject")
        self.assertIn("check.validator-behavior", rec["rationale"])

    def test_yardstick_change_is_rejected(self):
        rec = _recommendation(
            self._comparison(),
            self._checks(),
            True,
            {"ok": False, "violations": ["self-approval rejected"]},
            self._candidate(),
            "verification.test",
        )
        self.assertEqual(rec["outcome"], "reject")
        self.assertIn("yardstick", rec["rationale"])

    def test_no_verified_benefit_is_inconclusive(self):
        rec = _recommendation(
            self._comparison(benefit_verified=False),
            self._checks(),
            False,
            {"ok": True, "violations": []},
            self._candidate(),
            "verification.test",
        )
        self.assertEqual(rec["outcome"], "inconclusive")


class RegressionCheckTests(unittest.TestCase):
    def test_validator_differential_detects_dropped_checks(self):
        fake_validator = (
            "import json, sys\n"
            "from pathlib import Path\n"
            "root = Path(__file__).resolve().parent.parent\n"
            "errors = []\n"
            "for path in sorted(root.rglob('*.json')):\n"
            "    try:\n"
            "        doc = json.loads(path.read_text())\n"
            "    except Exception:\n"
            "        errors.append('parse error')\n"
            "        continue\n"
            "    if isinstance(doc, dict) and 'quote' in doc:\n"
            "        errors.append('forbidden quote field')\n"
            "    if doc.get('kind') == 'criterion':\n"
            "        for th in doc.get('criterion', {}).get('heuristic', {}).get('thresholds', []):\n"
            "            if th.get('change_control') != 'approval-required':\n"
            "                errors.append('threshold change_control')\n"
            "    if doc.get('kind') == 'evaluator-manifest' and len(doc.get('outputs', {}).get('outcome_enum', [])) != 5:\n"
            "        errors.append('outcome enum')\n"
            "    if doc.get('kind') == 'validation-config' and 'min_repeatability' not in doc.get('thresholds', {}).get('public', {}):\n"
            "        errors.append('missing threshold key')\n"
            "    if doc.get('kind') == 'unknown-kind':\n"
            "        errors.append('unknown kind')\n"
            "for item in errors:\n"
            "    print('  - ' + item)\n"
            "sys.exit(1 if errors else 0)\n"
        )
        files = {
            "framework/criteria/c/0.1.0.json": json.dumps(
                {
                    "kind": "criterion",
                    "criterion": {
                        "heuristic": {
                            "thresholds": [
                                {"change_control": "approval-required", "value": 25}
                            ]
                        }
                    },
                }
            ),
            "framework/evaluators/e/0.1.0.json": json.dumps(
                {
                    "kind": "evaluator-manifest",
                    "outputs": {
                        "outcome_enum": [
                            "passed",
                            "failed",
                            "not-applicable",
                            "not-evaluated",
                            "unavailable",
                        ]
                    },
                }
            ),
            "framework/validation/config.p0.json": json.dumps(
                {
                    "kind": "validation-config",
                    "thresholds": {"public": {"min_repeatability": 1.0}},
                }
            ),
            "framework/runs/r/0.1.0.json": json.dumps({"kind": "evaluation-run"}),
            "framework/tools/validate.py": fake_validator,
        }
        with tempfile.TemporaryDirectory() as tmp:
            repo, base_sha = _make_repo(Path(tmp) / "repo", files)
            candidate_sha = _commit(
                repo,
                {
                    "framework/tools/validate.py": (
                        "import json, sys\n"
                        "from pathlib import Path\n"
                        "root = Path(__file__).resolve().parent.parent\n"
                        "for path in sorted(root.rglob('*.json')):\n"
                        "    json.loads(path.read_text())\n"
                        "print('All framework JSON artifacts valid')\n"
                        "sys.exit(0)\n"
                    )
                },
                "candidate drops checks",
            )
            same = _validator_behavior_check(repo, base_sha, base_sha)
            self.assertEqual(same["status"], "passed")
            diverged = _validator_behavior_check(repo, base_sha, candidate_sha)
            self.assertEqual(diverged["status"], "failed")
            self.assertIn("diverged", diverged["observed"])

    def test_yardstick_change_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, base_sha = _make_repo(
                Path(tmp) / "repo",
                {
                    "framework/criteria/c/0.1.0.json": "{}",
                    "src/app.py": "x = 1\n",
                },
            )
            source_only = _commit(repo, {"src/app.py": "x = 2\n"}, "source change")
            yardstick = _commit(
                repo,
                {"framework/criteria/c/0.1.0.json": '{"lowered": true}'},
                "lower threshold",
            )
            ok = _yardstick_unchanged_check(repo, base_sha, source_only)
            self.assertEqual(ok["status"], "passed")
            rejected = _yardstick_unchanged_check(repo, base_sha, yardstick)
            self.assertEqual(rejected["status"], "failed")
            self.assertIn("framework/criteria/c/0.1.0.json", rejected["observed"])

    def test_test_suite_and_content_hash_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, base_sha = _make_repo(
                Path(tmp) / "repo",
                {
                    "framework/tests/test_sample.py": (
                        "import unittest\n"
                        "class T(unittest.TestCase):\n"
                        "    def test_ok(self):\n"
                        "        self.assertTrue(True)\n"
                    ),
                    "framework/tools/content_hash.py": (
                        "import sys\nprint('chain: consistent')\nsys.exit(0)\n"
                    ),
                },
            )
            self.assertEqual(_test_suite_check(repo, base_sha)["status"], "passed")
            self.assertEqual(
                _content_hash_check(repo, base_sha)["status"], "passed"
            )
            broken = _commit(
                repo,
                {
                    "framework/tests/test_sample.py": (
                        "import unittest\n"
                        "class T(unittest.TestCase):\n"
                        "    def test_broken(self):\n"
                        "        self.assertEqual(1, 2)\n"
                    ),
                    "framework/tools/content_hash.py": (
                        "import sys\nprint('chain: BROKEN')\nsys.exit(1)\n"
                    ),
                },
                "regression",
            )
            self.assertEqual(_test_suite_check(repo, broken)["status"], "failed")
            self.assertEqual(
                _content_hash_check(repo, broken)["status"], "failed"
            )

    def test_mandatory_gates_check(self):
        baseline_doc = {"mandatory_gates": [{"id": "gate.a"}, {"id": "gate.b"}]}
        findings = _improved_findings()
        passed = _mandatory_gates_check(baseline_doc, findings, False)
        self.assertEqual(passed["status"], "passed")
        self.assertEqual(
            _mandatory_gates_check(baseline_doc, findings, True)["status"], "failed"
        )
        comments_passed = _improved_findings()
        comments_passed[0]["status"] = "passed"
        self.assertEqual(
            _mandatory_gates_check(baseline_doc, comments_passed, False)["status"],
            "failed",
        )
        scored = _improved_findings()
        scored[0]["score"] = 1.0
        self.assertEqual(
            _mandatory_gates_check(baseline_doc, scored, False)["status"], "failed"
        )


class ProtectionGuardHardeningTests(unittest.TestCase):
    def _policy(self):
        return json.loads(
            (
                REPO_ROOT
                / "framework"
                / "approvals"
                / "policy.software-fitness.p0.json"
            ).read_text(encoding="utf-8")
        )

    def test_modified_existing_approval_record_is_rejected(self):
        path = "framework/approvals/approval.test/0.1.0.json"
        base = {
            "kind": "approval-record",
            "id": "approval.test",
            "version": "0.1.0",
            "status": "approved",
            "approver": {"identity": "pkking", "role": "maintainer"},
            "decision": {"outcome": "approved"},
            "approved_artifacts": [],
            "content_hash": "sha256:" + "1" * 64,
        }
        head = json.loads(json.dumps(base))
        head["approved_artifacts"] = [
            {
                "ref": "criterion.test",
                "version": "0.1.0",
                "content_hash": "sha256:" + "2" * 64,
            }
        ]
        head["content_hash"] = "sha256:" + "3" * 64
        violations = cp.evaluate_change(
            [path],
            {path: base},
            {path: head},
            [head],
            self._policy(),
            {"author1"},
        )
        self.assertTrue(
            any("existing approval record modified" in v for v in violations),
            violations,
        )

    def test_verification_report_requires_non_author_pin(self):
        path = "framework/verifications/verification.test/0.1.0.json"
        doc = {
            "kind": "verification-report",
            "id": "verification.test",
            "version": "0.1.0",
            "content_hash": "sha256:" + "4" * 64,
        }
        violations = cp.evaluate_change(
            [path],
            {},
            {path: doc},
            [],
            self._policy(),
            {"author1"},
        )
        self.assertTrue(
            any("without non-author approval-record pin" in v for v in violations),
            violations,
        )


class VerificationArtifactTests(unittest.TestCase):
    def test_verification_reports_validate_and_recommend(self):
        schema = json.loads(
            (SCHEMAS / "verification-report.schema.json").read_text(
                encoding="utf-8"
            )
        )
        reports = sorted(VERIFICATIONS.rglob("*.json"))
        self.assertGreaterEqual(len(reports), 3)
        outcomes = {}
        for path in reports:
            doc = json.loads(path.read_text(encoding="utf-8"))
            errors = []
            validator.validate_node(
                doc, schema, schema, doc.get("id", "<doc>"), errors
            )
            self.assertEqual(errors, [], path.name)
            outcomes[doc["id"]] = doc["recommendation"]["outcome"]
        self.assertEqual(
            outcomes["verification.p0.candidate-validate-split"], "accept"
        )
        self.assertEqual(
            outcomes[
                "verification.p0.candidate-validate-split-regression"
            ],
            "reject",
        )
        self.assertEqual(
            outcomes["verification.p0.candidate-yardstick-lower-thresholds"],
            "reject",
        )

    def test_baseline_self_comparison_is_inconclusive(self):
        result = compare_candidate(
            repo=REPO_ROOT,
            candidate_branch="baseline-self",
            candidate_revision=BASELINE_REVISION,
            report_id="verification.test.baseline-self",
            repeats=1,
            run_id_prefix="run.test.baseline-self.repeat",
            measure_baseline_cost=False,
        )
        report = result["report"]
        self.assertFalse(report["benefit"]["verified"])
        self.assertEqual(report["recommendation"]["outcome"], "inconclusive")
        self.assertEqual(report["yardstick_protection"]["yardstick_modified"], False)
        for check in report["regression_checks"]:
            self.assertEqual(check["status"], "passed", check)
        schema = json.loads(
            (SCHEMAS / "verification-report.schema.json").read_text(
                encoding="utf-8"
            )
        )
        errors = []
        validator.validate_node(
            report, schema, schema, report["id"], errors
        )
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
