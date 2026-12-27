"""Tests for the repository scan CLI (local directory and GitHub input parsing)."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCAN_SCRIPT = REPO_ROOT / "scripts" / "scan.py"


def _load_scan_module():
    spec = importlib.util.spec_from_file_location("fitness_scan", SCAN_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_scan(args, cwd=REPO_ROOT):
    return subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd),
        timeout=180,
    )


class GitHubTargetParsingTests(unittest.TestCase):
    def test_parse_variants(self):
        scan = _load_scan_module()
        cases = {
            "owner/repo": {"owner": "owner", "repo": "repo", "ref": None},
            "https://github.com/owner/repo": {"owner": "owner", "repo": "repo", "ref": None},
            "https://github.com/owner/repo.git": {"owner": "owner", "repo": "repo", "ref": None},
            "github.com/owner/repo/tree/main": {"owner": "owner", "repo": "repo", "ref": "main"},
            "git@github.com:owner/repo.git": {"owner": "owner", "repo": "repo", "ref": None},
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(scan.parse_github_target(value), expected)

    def test_parse_with_ref_override(self):
        scan = _load_scan_module()
        parsed = scan.parse_github_target("owner/repo", ref_override="v1.2.3")
        self.assertEqual(parsed["ref"], "v1.2.3")

    def test_non_github_inputs_return_none(self):
        scan = _load_scan_module()
        for value in ("", ".", "/tmp/repo", "not a repo", "https://gitlab.com/a/b"):
            with self.subTest(value=value):
                self.assertIsNone(scan.parse_github_target(value))

    def test_criterion_dimension(self):
        scan = _load_scan_module()
        self.assertEqual(
            scan.criterion_dimension("criterion.code-quality.naming.intention-revealing"),
            "code-quality",
        )
        self.assertEqual(
            scan.criterion_dimension("criterion.architecture-fitness.quality.scenario-evidence"),
            "architecture-fitness",
        )
        self.assertEqual(scan.criterion_dimension("other"), "other")


class ScanCliTests(unittest.TestCase):
    def test_local_scan_json_reports_failed_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bad.py").write_text(
                "def fragile(path):\n"
                "    try:\n"
                "        with open(path) as fh:\n"
                "            return fh.read()\n"
                "    except Exception:\n"
                "        return ''\n",
                encoding="utf-8",
            )
            proc = _run_scan(
                [
                    tmp,
                    "--evaluator",
                    "evaluator.code-quality.error-handling.explicit.rubric",
                    "--format",
                    "json",
                ]
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["contract"], "software-fitness-scan/1.0")
        self.assertEqual(report["target"]["source"], "local")
        self.assertEqual(report["summary"]["aggregate_score"], None)
        self.assertEqual(report["summary"]["status_counts"]["failed"], 1)
        self.assertEqual(len(report["evaluators"]), 1)
        finding = report["findings"][0]
        self.assertEqual(finding["status"], "failed")
        self.assertEqual(finding["criterion"], "criterion.code-quality.error-handling.explicit")
        self.assertTrue(finding["evidence"])

    def test_default_target_is_current_directory(self):
        proc = _run_scan(
            [
                "--evaluator",
                "evaluator.code-quality.complexity.small-functions.ast",
                "--format",
                "json",
            ]
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["target"]["input"], ".")
        self.assertEqual(report["target"]["path"], str(REPO_ROOT))
        self.assertEqual(report["target"]["source"], "local")
        self.assertRegex(report["target"]["revision"], r"^[0-9a-f]{40,64}$")

    def test_dimension_filter_and_fail_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bad.py").write_text(
                "def fragile(path):\n"
                "    try:\n"
                "        return open(path).read()\n"
                "    except Exception:\n"
                "        return ''\n",
                encoding="utf-8",
            )
            proc = _run_scan(
                [
                    tmp,
                    "--dimension",
                    "code-quality",
                    "--evaluator",
                    "evaluator.code-quality.error-handling.explicit.rubric",
                    "--fail-on",
                    "failed",
                ]
            )
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("Software Fitness scan", proc.stdout)
        self.assertIn("FAILED", proc.stdout)
        self.assertIn("no aggregate score", proc.stdout)

    def test_text_and_sarif_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ok.py").write_text(
                "def add(left, right):\n    return left + right\n", encoding="utf-8"
            )
            text_proc = _run_scan(
                [
                    tmp,
                    "--evaluator",
                    "evaluator.code-quality.complexity.small-functions.ast",
                ]
            )
            sarif_proc = _run_scan(
                [
                    tmp,
                    "--evaluator",
                    "evaluator.code-quality.complexity.small-functions.ast",
                    "--format",
                    "sarif",
                ]
            )
        self.assertEqual(text_proc.returncode, 0, text_proc.stderr)
        self.assertIn("Summary: passed=1", text_proc.stdout)
        self.assertEqual(sarif_proc.returncode, 0, sarif_proc.stderr)
        sarif = json.loads(sarif_proc.stdout)
        self.assertEqual(sarif["version"], "2.1.0")

    def test_missing_local_target_errors(self):
        proc = _run_scan(["/tmp/definitely-not-a-real-repo-path-xyz"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("scan error", proc.stderr)


if __name__ == "__main__":
    unittest.main()
