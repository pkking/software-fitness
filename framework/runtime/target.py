"""Pinned target source tree discovery and deterministic revision identity."""

import hashlib
import re
import subprocess
from pathlib import Path

EXCLUDED_DIR_SEGMENTS = {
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
    "build",
    "dist",
    ".venv",
    "venv",
    "tests",
    "test",
    "spec",
    "specs",
    "fixtures",
    "snapshots",
}

TEST_FILE_PATTERNS = ("test_*.py", "*_test.py", "conftest.py")

PYTHON_SUFFIX = ".py"
OTHER_SOURCE_SUFFIXES = {
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".java",
    ".kt",
    ".kts",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".cxx",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".scala",
    ".m",
    ".lua",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".sql",
}


def _is_test_filename(name):
    return any(Path(name).match(pattern) for pattern in TEST_FILE_PATTERNS)


def _is_excluded_path(rel_parts):
    return any(part in EXCLUDED_DIR_SEGMENTS for part in rel_parts[:-1])


def _iter_candidate_files(target):
    target = Path(target)
    if target.is_file():
        yield target
        return
    for path in sorted(target.rglob("*")):
        if path.is_file():
            yield path


def tree_hash(target):
    target = Path(target)
    h = hashlib.sha256()
    if target.is_file():
        files = [target]
        base = target.parent
    else:
        files = sorted(p for p in target.rglob("*") if p.is_file())
        base = target
    for path in files:
        rel = path.relative_to(base).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return "sha256:" + h.hexdigest()


def _git_revision(target):
    target = Path(target)
    repo = target if target.is_dir() else target.parent
    if not (repo / ".git").exists():
        return None
    try:
        rev = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
        return rev, bool(status.strip())
    except Exception:
        return None


def resolve_revision(target, explicit_revision=None):
    if explicit_revision:
        revision_type = (
            "git-commit"
            if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", explicit_revision)
            else "tree-hash"
        )
        dirty = False
        git_info = _git_revision(target)
        if git_info and git_info[0] == explicit_revision:
            dirty = git_info[1]
        return {
            "revision": explicit_revision,
            "revision_type": revision_type,
            "dirty": dirty,
        }
    git_info = _git_revision(target)
    if git_info:
        return {
            "revision": git_info[0],
            "revision_type": "git-commit",
            "dirty": git_info[1],
        }
    return {
        "revision": tree_hash(target),
        "revision_type": "tree-hash",
        "dirty": False,
    }


class TargetTree:
    """In-scope file inventory for a pinned target source tree."""

    def __init__(self, target, revision=None):
        self.target = Path(target)
        if not self.target.exists():
            raise FileNotFoundError(f"target does not exist: {self.target}")
        self.revision_info = resolve_revision(self.target, revision)
        self.python_files = []
        self.other_source_files = []
        self.excluded_files = []
        for path in _iter_candidate_files(self.target):
            if self.target.is_file():
                rel = path.name
                rel_parts = (path.name,)
            else:
                rel_path = path.relative_to(self.target)
                rel = rel_path.as_posix()
                rel_parts = rel_path.parts
            if _is_excluded_path(rel_parts) or _is_test_filename(path.name):
                if path.suffix == PYTHON_SUFFIX or path.suffix in OTHER_SOURCE_SUFFIXES:
                    self.excluded_files.append(rel)
                continue
            if path.suffix == PYTHON_SUFFIX:
                self.python_files.append((rel, path))
            elif path.suffix in OTHER_SOURCE_SUFFIXES:
                self.other_source_files.append((rel, path))

    @property
    def subject(self):
        return {
            "target": str(self.target),
            "revision": self.revision_info["revision"],
            "revision_type": self.revision_info["revision_type"],
            "dirty": self.revision_info["dirty"],
        }

    def scope(self, description=None, paths=None, excluded=None):
        return {
            "description": description
            or "In-scope hand-written Python source files at the pinned revision.",
            "paths": list(paths if paths is not None else [rel for rel, _ in self.python_files]),
            "excluded": list(
                excluded
                if excluded is not None
                else [
                    "test files and snapshots",
                    "generated or vendored code",
                    "configuration and documentation files",
                ]
            ),
        }

    def has_any_source(self):
        return bool(self.python_files or self.other_source_files)
