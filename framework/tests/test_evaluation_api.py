"""Tests for the evaluation-runtime API boundary (evaluation_api).

The boundary is an adapter: high-level consumers import manifest, runner, and
target entry points from it instead of the internal runtime modules. These
tests assert behavioral parity with the underlying implementations so the
adapter can absorb future internal API changes without breaking consumers.
"""

import ast
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime import evaluation_api  # noqa: E402
from framework.runtime import manifests, runner, target  # noqa: E402

CONSUMERS = (
    REPO_ROOT / "framework" / "runtime" / "baseline.py",
    REPO_ROOT / "framework" / "runtime" / "portability.py",
    REPO_ROOT / "framework" / "runtime" / "verification.py",
)
INTERNAL_MODULES = {"manifests", "runner", "target"}


def _imported_modules(path):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


class EvaluationApiBoundaryTests(unittest.TestCase):
    def test_facade_matches_runtime_implementations(self):
        active = evaluation_api.active_evaluator_manifests()
        self.assertEqual(
            [doc["id"] for _path, doc in active],
            [doc["id"] for _path, doc in manifests.active_evaluator_manifests()],
        )
        self.assertGreaterEqual(len(active), 24)
        for _path, manifest in active:
            self.assertEqual(
                evaluation_api.verify_manifest(manifest),
                manifests.verify_manifest(manifest),
            )
            self.assertEqual(evaluation_api.verify_manifest(manifest), [])
        sample = {"id": "sample", "version": "0.1.0"}
        self.assertEqual(
            evaluation_api.compute_content_hash(sample),
            manifests.compute_content_hash(sample),
        )
        criterion_ref = (
            "criterion.evolvability.change-propagation.coupling",
            "0.1.0",
        )
        self.assertEqual(
            evaluation_api.load_criterion(*criterion_ref),
            manifests.load_criterion(*criterion_ref),
        )
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "app.py").write_text(
                "def value():\n    return 1\n", encoding="utf-8"
            )
            manifest = evaluation_api.load_evaluator_manifest(
                "evaluator.code-quality.complexity.small-functions.ast", "0.1.0"
            )
            self.assertEqual(
                evaluation_api._run_manifest(manifest, tmp),
                runner._run_manifest(manifest, tmp),
            )

    def test_high_level_consumers_import_only_the_boundary(self):
        for path in CONSUMERS:
            imported = _imported_modules(path)
            direct = {
                name
                for name in imported
                if name.split(".")[-1] in INTERNAL_MODULES
            }
            self.assertEqual(
                direct,
                set(),
                f"{path.name} imports internal runtime modules directly: {direct}",
            )
            self.assertIn("evaluation_api", imported, path.name)

    def test_target_discovery_through_boundary_matches_implementation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "mod.py").write_text(
                "def value():\n    return 1\n", encoding="utf-8"
            )
            via_boundary = evaluation_api.TargetTree(root, revision="tree-hash")
            via_target = target.TargetTree(root, revision="tree-hash")
            self.assertEqual(
                [rel for rel, _ in via_boundary.python_files],
                [rel for rel, _ in via_target.python_files],
            )
            self.assertEqual(
                evaluation_api.resolve_revision(root, "tree-hash"),
                target.resolve_revision(root, "tree-hash"),
            )


if __name__ == "__main__":
    unittest.main()
