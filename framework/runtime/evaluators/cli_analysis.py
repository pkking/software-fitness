"""Shared stdlib helpers for P1 usability CLI evaluators.

The helpers analyse hand-written Python source at a pinned revision to locate
CLI entry points and static user-facing output/metadata. They are a proxy for
usability inspection, not a substitute for observation of intended users.
"""

import ast

from .common import parse_python

CLI_IMPORT_MODULES = {"argparse", "click", "typer"}
DECORATIVE_CHARS = set("=*-_#~+")


def parse_modules(target):
    """Return (parsed_modules, parse_errors) for in-scope Python files."""
    modules = []
    errors = []
    for rel_path, path in target.python_files:
        tree, error = parse_python(path)
        if error:
            errors.append((rel_path, error))
            continue
        modules.append({"rel_path": rel_path, "path": path, "tree": tree})
    return modules, errors


def _imported_roots(tree):
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                roots.add(node.module.split(".")[0])
    return roots


def _call_name(call):
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def module_has_cli_marker(tree):
    """True when a module appears to expose or implement a CLI surface."""
    if _imported_roots(tree) & CLI_IMPORT_MODULES:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node) in {
            "ArgumentParser",
            "OptionParser",
        }:
            return True
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            left = node.test.left
            if (
                isinstance(left, ast.Name)
                and left.id == "__name__"
                and any(
                    isinstance(c, ast.Constant) and c.value == "__main__"
                    for c in node.test.comparators
                )
            ):
                return True
    return False


def is_output_call(call):
    if not isinstance(call, ast.Call):
        return False
    func = call.func
    if isinstance(func, ast.Name) and func.id == "print":
        return True
    if isinstance(func, ast.Attribute) and func.attr in {"write", "writelines"}:
        value = func.value
        if (
            isinstance(value, ast.Attribute)
            and isinstance(value.value, ast.Name)
            and value.value.id == "sys"
            and value.attr in {"stdout", "stderr"}
        ):
            return True
    return False


def _node_text(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            else:
                parts.append("{}")
        return "".join(parts)
    return None


def static_call_text(call):
    """Return static message text when all arguments are resolvable strings."""
    if not call.args:
        return ""
    texts = []
    for arg in call.args:
        text = _node_text(arg)
        if text is None:
            return None
        texts.append(text)
    return " ".join(texts)


def message_line_count(text):
    if text is None:
        return None
    return text.count("\n") + 1


def has_decorative_separator(text):
    if not text:
        return False
    for line in text.splitlines():
        stripped = line.strip()
        if (
            len(stripped) >= 3
            and len(set(stripped)) == 1
            and stripped[0] in DECORATIVE_CHARS
        ):
            return True
    return False


def _child_statement_lists(node):
    lists = []
    for field in ("body", "orelse", "finalbody"):
        value = getattr(node, field, None)
        if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
            lists.append(value)
    handlers = getattr(node, "handlers", None)
    if handlers:
        for handler in handlers:
            lists.append(handler.body)
    if isinstance(node, ast.Match):
        for case in node.cases:
            lists.append(case.body)
    return lists


def output_calls_with_runs(tree):
    """Return (output_calls, max_consecutive_run, run_locations)."""
    calls = []
    max_run = 0
    run_locations = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and is_output_call(node):
            calls.append(node)

    for node in ast.walk(tree):
        for stmts in _child_statement_lists(node):
            run = 0
            start = None
            for stmt in stmts:
                is_output = (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Call)
                    and is_output_call(stmt.value)
                )
                if is_output:
                    if run == 0:
                        start = stmt
                    run += 1
                    if run > max_run:
                        max_run = run
                        run_locations = [(start, run)]
                    elif run == max_run and run > 0:
                        run_locations.append((start, run))
                else:
                    run = 0
                    start = None
    # Deduplicate locations for the same maximal run.
    unique = []
    seen = set()
    for stmt, run in run_locations:
        key = (getattr(stmt, "lineno", 0), run)
        if key not in seen:
            seen.add(key)
            unique.append((stmt, run))
    return calls, max_run, unique


def _is_builtin_name(name):
    return name in {
        "print",
        "len",
        "str",
        "int",
        "float",
        "bool",
        "list",
        "dict",
        "set",
        "tuple",
        "open",
        "range",
        "enumerate",
        "sorted",
        "isinstance",
        "super",
        "Exception",
    }


def has_delegated_call(tree):
    """True when a module calls a non-builtin helper that may perform output."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if is_output_call(node):
            continue
        name = _call_name(node)
        if name and not _is_builtin_name(name):
            # Parser construction/argument methods are not output helpers.
            if name in {
                "ArgumentParser",
                "OptionParser",
                "add_argument",
                "parse_args",
                "add_subparsers",
                "add_parser",
                "set_defaults",
            }:
                continue
            return True
    return False


def module_assignments(tree):
    values = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target = stmt.targets[0]
            if isinstance(target, ast.Name):
                text = _node_text(stmt.value)
                if text is not None:
                    values[target.id] = text
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.value is not None:
                text = _node_text(stmt.value)
                if text is not None:
                    values[stmt.target.id] = text
    return values


def resolve_string(node, assignments, seen=None):
    """Resolve a string literal, joined string, or module constant; else None."""
    if node is None:
        return None
    seen = seen or set()
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        text = _node_text(node)
        return text
    if isinstance(node, ast.Name):
        if node.id in seen:
            return None
        seen.add(node.id)
        if node.id in assignments:
            return assignments[node.id]
    return None


def parser_calls(tree):
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _call_name(node) in {"ArgumentParser"}
    ]


def add_argument_calls(tree):
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _call_name(node) == "add_argument"
    ]


def _is_silent_handler_body(body):
    for stmt in body:
        if isinstance(stmt, ast.Pass):
            continue
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is Ellipsis
        ):
            continue
        if isinstance(stmt, ast.Return):
            if stmt.value is None or (
                isinstance(stmt.value, ast.Constant) and stmt.value.value is None
            ):
                continue
        if isinstance(stmt, ast.Continue):
            continue
        return False
    return True


def silent_exception_handlers(tree):
    silent = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if _is_silent_handler_body(node.body):
            silent.append(node)
    return silent
