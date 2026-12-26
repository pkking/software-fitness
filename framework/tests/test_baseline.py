"""Stdlib unittest tests for pinned-revision baseline assessment and reproducibility."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.baseline import (  # noqa: E402
    build_baseline,
    extract_pinned_revision,
    write_artifacts,
)
from framework.runtime.manifests import (  # noqa: E402
    active_evaluator_manifests,
    compute_content_hash,
)
from framework.runtime.target import TargetTree, resolve_revision  # noqa: E402
from framework.tools import validate as validator  # noqa: E402

SCHEMAS = REPO_ROOT / "framework" / "schemas"
FITNESS = REPO_ROOT / "framework" / "tools" / "fitness.py"


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo)] + list(args),
        capture_output=True,
        text=True,
        check=True,
    )


def _make_repo(root):
    repo = Path(root)
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "baseline-test@example.com")
    _git(repo, "config", "user.name", "Baseline Test")
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text(
        "def add(left, right):\n"
        "    total = left + right\n"
        "    return total\n",
        encoding="utf-8",
    )
    # Fixtures and test files must stay out of the code-quality scope.
    (repo / "fixtures").mkdir()
    long_body = "\n".join(f"    value_{index} = {index}" for index in range(30))
    (repo / "fixtures" / "bad.py").write_text(
        "def overgrown_fixture():\n" + long_body + "\n    return value_0\n",
        encoding="utf-8",
    )
    (repo / "test_app.py").write_text(
        "def test_add():\n    assert True\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "initial")
    sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    return repo, sha


def _validate_schema(doc, schema_name):
    schema = json.loads((SCHEMAS / schema_name).read_text(encoding="utf-8"))
    errors = []
    validator.validate_node(doc, schema, schema, doc.get("id", "<doc>"), errors)
    return errors


class PinnedExtractionTests(unittest.TestCase):
    def test_extract_pinned_revision_ignores_working_tree_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, sha = _make_repo(root / "repo")
            (repo / "src" / "app.py").write_text("changed = True\n", encoding="utf-8")
            (repo / "untracked.py").write_text("x = 1\n", encoding="utf-8")
            dest = root / "extracted"
            resolved = extract_pinned_revision(repo, sha, dest)
            self.assertEqual(resolved, sha)
            self.assertEqual(
                (dest / "src" / "app.py").read_text(encoding="utf-8"),
                "def add(left, right):\n"
                "    total = left + right\n"
                "    return total\n",
            )
            self.assertFalse((dest / "untracked.py").exists())

    def test_sha256_length_commit_revision_is_git_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = resolve_revision(tmp, "a" * 64)
            self.assertEqual(info["revision_type"], "git-commit")
            self.assertFalse(info["dirty"])

    def test_fixtures_and_tests_are_excluded_from_target_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha = _make_repo(Path(tmp) / "repo")
            dest = Path(tmp) / "extracted"
            extract_pinned_revision(repo, sha, dest)
            tree = TargetTree(dest, revision=sha)
            paths = [rel for rel, _ in tree.python_files]
            self.assertEqual(paths, ["src/app.py"])
            self.assertIn("fixtures/bad.py", tree.excluded_files)
            self.assertIn("test_app.py", tree.excluded_files)


class BaselineReproducibilityTests(unittest.TestCase):
    def test_repeat_runs_and_baseline_are_reproducible_and_schema_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, sha = _make_repo(root / "repo")
            kwargs = dict(
                repo=str(repo),
                revision=sha,
                repeats=3,
                run_id_prefix="run.test.baseline.repeat",
                run_version="0.1.0",
                baseline_id="baseline.test.baseline",
                baseline_version="0.1.0",
                baseline_status="proposed",
                repository="example/repo",
                command="python3 framework/tools/fitness.py baseline --repo <tmp> --revision <sha> --repeats 3 --write",
            )
            first = build_baseline(**kwargs)
            second = build_baseline(**kwargs)

            self.assertEqual(first["pinned_revision"], sha)
            self.assertEqual(len(first["runs"]), 3)
            baseline = first["baseline"]
            self.assertEqual(baseline["kind"], "baseline-manifest")
            self.assertEqual(baseline["subject"]["revision"], sha)
            self.assertEqual(baseline["repeat_runs"]["count"], 3)
            self.assertEqual(
                baseline["repeat_runs"]["run_ids"],
                [f"run.test.baseline.repeat-{i}" for i in (1, 2, 3)],
            )
            self.assertTrue(baseline["variability"]["stable"])
            self.assertEqual(baseline["variability"]["observed"]["spread"], 0.0)
            self.assertEqual(baseline["content_hash"], compute_content_hash(baseline))
            self.assertEqual(_validate_schema(baseline, "baseline-manifest.schema.json"), [])

            active = {doc["id"]: doc for _p, doc in active_evaluator_manifests()}
            self.assertEqual(len(baseline["evaluator_set"]), len(active))
            for ref in baseline["evaluator_set"]:
                self.assertIn(ref["ref"], active)
                self.assertEqual(ref["version"], active[ref["ref"]]["version"])
                self.assertEqual(
                    ref["content_hash"], active[ref["ref"]]["content_hash"]
                )

            findings_signatures = []
            for index, run in enumerate(first["runs"], start=1):
                self.assertEqual(run["kind"], "evaluation-run")
                self.assertEqual(run["id"], f"run.test.baseline.repeat-{index}")
                self.assertEqual(run["subject"]["revision"], sha)
                self.assertEqual(run["subject"]["revision_type"], "git-commit")
                self.assertFalse(run["subject"]["dirty"])
                self.assertEqual(run["content_hash"], compute_content_hash(run))
                self.assertEqual(
                    run["evaluation_conditions"]["baseline_ref"]["content_hash"],
                    baseline["content_hash"],
                )
                self.assertEqual(_validate_schema(run, "evaluation-run.schema.json"), [])
                self.assertEqual(len(run["findings"]), len(active))
                allowed = {
                    "passed",
                    "failed",
                    "not-applicable",
                    "not-evaluated",
                    "unavailable",
                }
                for finding in run["findings"]:
                    self.assertIn(finding["status"], allowed)
                    self.assertTrue(finding["evidence"])
                    self.assertTrue(finding["scope"]["description"])
                    self.assertNotIn("fixtures/bad.py", finding["scope"].get("paths", []))
                    self.assertNotIn("test_app.py", finding["scope"].get("paths", []))
                    self.assertEqual(
                        finding["criterion"]["content_hash"],
                        active[
                            next(
                                ref
                                for ref in active
                                if active[ref]["criterion"]["ref"]
                                == finding["criterion"]["ref"]
                            )
                        ]["criterion"]["content_hash"],
                    )
                findings_signatures.append(
                    json.dumps(run["findings"], sort_keys=True)
                )
            self.assertEqual(len(set(findings_signatures)), 1)

            # Rebuilding with identical conditions produces identical artifacts.
            self.assertEqual(
                json.dumps(first["runs"], sort_keys=True),
                json.dumps(second["runs"], sort_keys=True),
            )
            self.assertEqual(
                json.dumps(first["baseline"], sort_keys=True),
                json.dumps(second["baseline"], sort_keys=True),
            )

            written = write_artifacts(first, root / "runs", root / "baselines")
            self.assertEqual(len(written), 4)
            self.assertTrue(
                (root / "runs" / "run.test.baseline.repeat-1" / "0.1.0.json").is_file()
            )
            self.assertTrue(
                (root / "baselines" / "baseline.test.baseline" / "0.1.0.json").is_file()
            )

    def test_cli_baseline_command_writes_repeat_runs_and_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, sha = _make_repo(root / "repo")
            runs_dir = root / "out-runs"
            baselines_dir = root / "out-baselines"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(FITNESS),
                    "baseline",
                    "--repo",
                    str(repo),
                    "--revision",
                    sha,
                    "--repeats",
                    "2",
                    "--run-id-prefix",
                    "run.cli.test.repeat",
                    "--baseline-id",
                    "baseline.cli.test",
                    "--baseline-version",
                    "0.1.0",
                    "--repository",
                    "example/repo",
                    "--runs-dir",
                    str(runs_dir),
                    "--baselines-dir",
                    str(baselines_dir),
                    "--write",
                    "--format",
                    "json",
                ],
                capture_output=True,
                text=True,
                cwd=str(REPO_ROOT),
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = json.loads(proc.stdout)
            self.assertEqual(summary["pinned_revision"], sha)
            self.assertEqual(summary["baseline"]["id"], "baseline.cli.test")
            self.assertEqual(len(summary["runs"]), 2)
            self.assertTrue(summary["variability"]["stable"])
            self.assertTrue(
                (runs_dir / "run.cli.test.repeat-1" / "0.1.0.json").is_file()
            )
            self.assertTrue(
                (runs_dir / "run.cli.test.repeat-2" / "0.1.0.json").is_file()
            )
            self.assertTrue(
                (baselines_dir / "baseline.cli.test" / "0.1.0.json").is_file()
            )


if __name__ == "__main__":
    unittest.main()
