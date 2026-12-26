"""Shared helpers for P1 quality-assurance evaluators.

These helpers inspect project-provided structured evidence artifacts (under
``qa/``) and parse Python test files statically. They never execute target
code and never infer semantic quality beyond the declared evidence.
"""

import ast
import json
from pathlib import Path

EXCLUDED_DIRS = {
    ".git",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
    "vendor",
    "vendored",
    "third_party",
    "generated",
    "fixtures",
    "snapshots",
    "build",
    "dist",
    ".venv",
    "venv",
}

ALLOWED_EVIDENCE_KINDS = {"mutation", "regression", "negative-case"}


def iter_python_files(root):
    root = Path(root)
    if root.is_file():
        if root.suffix == ".py":
            yield root.name, root
        return
    for path in sorted(root.rglob("*.py")):
        rel_parts = path.relative_to(root).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts[:-1]):
            continue
        yield path.relative_to(root).as_posix(), path


def has_any_python(root):
    return any(True for _ in iter_python_files(root))


def is_test_file(name):
    return name.startswith("test_") or name.endswith("_test.py")


def _has_assertion(func_node):
    for node in ast.walk(func_node):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr.startswith("assert") or attr in {"raises", "warns", "fail"}:
                return True
    return False


def discover_tests(root):
    """Return (tests_by_id, parse_errors).

    Test ids use ``path::test_name`` for module-level tests and
    ``path::ClassName::test_name`` for class methods.
    """
    tests = {}
    parse_errors = []
    for rel, path in iter_python_files(root):
        if not is_test_file(path.name):
            continue
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            parse_errors.append((rel, f"{type(exc).__name__}: {exc}"))
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                tests[f"{rel}::{node.name}"] = {
                    "location": f"{rel}:{node.lineno}",
                    "has_assert": _has_assertion(node),
                }
            elif isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test_"):
                        tests[f"{rel}::{node.name}::{child.name}"] = {
                            "location": f"{rel}:{child.lineno}",
                            "has_assert": _has_assertion(child),
                        }
    return tests, parse_errors


def load_json_artifact(root, rel_path):
    path = Path(root) / rel_path
    if not path.is_file():
        return None, "missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"parse-error: {exc}"


def threshold_value(criterion, parameter, default=None):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return default
