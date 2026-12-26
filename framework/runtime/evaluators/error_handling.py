"""Evidence-based semantic rubric for criterion.code-quality.error-handling.explicit.

P1 reference implementation: deterministic over Python AST, no network or model
provider. An external semantic model adapter may replace or augment the
error-handling classification behind the same result contract.

Rubric (documented):
  1. Extract every try/except handler with its enclosing function and line.
     A handler is an explicit handling action when its own body (nested
     function/class bodies excluded) contains a raise or a call (logging,
     translation, recovery, or reporting). A handler whose body contains
     neither a raise nor a call (only pass/continue/break/return) is a
     silently swallowed exception candidate.
  2. Extract return paths in each function's own body, excluding nested
     function/class bodies and excluding returns inside exception handlers
     (covered by rule 1). A literal -1 return is an ambiguous sentinel error
     candidate. A None return is compliant when the function's return
     annotation documents Optional/None; a violation when the annotation is
     present and non-optional; and an insufficient-evidence candidate when the
     function has no return annotation (documented absence vs error sentinel
     cannot be settled from code alone).
  3. Approved exception records supplied via evaluator_config can cover a
     handler or function (`handler`/`function` fields matching
     `path::function::line`, `path::line`, or `path::function`).
  4. Outcome: any violation candidate -> violation (failed); else any
     insufficient-evidence candidate -> insufficient_evidence (not-evaluated);
     parse failure -> unavailable (all files) or insufficient_evidence
     (partial); no in-scope functions or handlers -> non_applicability; else
     compliance (passed).
"""

import ast

from ..contract import evidence_item
from .base import Evaluator
from .common import iter_functions, location, parse_python, reproduce_command

HANDLING_CALL_NAMES = {
    "log",
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "exception",
    "critical",
    "fatal",
    "print",
    "write",
    "emit",
    "record",
    "notify",
    "alert",
    "report",
    "audit",
    "trace",
    "warn_user",
    "send",
}


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _walk_own(node):
    """Yield descendant nodes, skipping nested function/class bodies."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield child
        yield from _walk_own(child)


def _handler_type(handler):
    if handler.type is None:
        return "bare"
    try:
        return ast.unparse(handler.type)
    except Exception:  # noqa: BLE001
        return "exception"


def _handler_has_explicit_action(handler):
    for node in _walk_own(handler):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            else:
                name = ""
            if name.lower() in HANDLING_CALL_NAMES or name:
                return True
    return False


class _HandlerCollector(ast.NodeVisitor):
    def __init__(self, rel_path):
        self.rel_path = rel_path
        self.stack = []
        self.handlers = []

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_AsyncFunctionDef(self, node):
        self.visit_FunctionDef(node)

    def visit_Try(self, node):
        function = self.stack[-1] if self.stack else "<module>"
        for handler in node.handlers:
            self.handlers.append((handler, function))
        self.generic_visit(node)

    def visit_TryStar(self, node):
        self.visit_Try(node)


def _exception_for(config, rel_path, function, line):
    if not isinstance(config, dict):
        return None
    candidates = {
        f"{rel_path}::{function}::{line}",
        f"{rel_path}:{line}",
        f"{rel_path}::{function}",
        function,
    }
    for record in config.get("exceptions", []):
        if not isinstance(record, dict):
            continue
        for key in ("handler", "function"):
            value = record.get(key)
            if value and value in candidates:
                return record
    return None


def _returns_in_body(body):
    result = []

    def visit(node, in_handler):
        if isinstance(node, ast.Return):
            result.append((node, in_handler))
            return
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        next_in_handler = in_handler or isinstance(node, ast.ExceptHandler)
        for child in ast.iter_child_nodes(node):
            visit(child, next_in_handler)

    for stmt in body:
        visit(stmt, False)
    return result


def _annotation_text(func):
    if getattr(func, "returns", None) is None:
        return None
    try:
        return ast.unparse(func.returns)
    except Exception:  # noqa: BLE001
        return None


def _is_minus_one(value):
    return (
        isinstance(value, ast.UnaryOp)
        and isinstance(value.op, ast.USub)
        and isinstance(value.operand, ast.Constant)
        and value.operand.value == 1
    )


def _is_none(value):
    return isinstance(value, ast.Constant) and value.value is None


class ErrorHandlingExplicitEvaluator(Evaluator):
    id = "evaluator.code-quality.error-handling.explicit.rubric"
    kind = "semantic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        max_swallowed = _threshold(
            criterion, "max_silently_swallowed_exception_handlers"
        )
        max_sentinels = _threshold(criterion, "max_ambiguous_sentinel_error_returns")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)

        if max_swallowed is None or max_sentinels is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define both required thresholds "
                    "(max_silently_swallowed_exception_handlers, "
                    "max_ambiguous_sentinel_error_returns); refusing to hardcode limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=limitations,
            )

        parse_errors = []
        evidence = []
        violations = []
        ambiguous = []
        checked = 0
        files_parsed = 0
        handlers_checked = 0
        returns_checked = 0

        for rel_path, path in target.python_files:
            tree, error = parse_python(path)
            if error:
                parse_errors.append((rel_path, error))
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        f"Could not parse in-scope file: {error}",
                        reproduce,
                    )
                )
                continue
            files_parsed += 1

            collector = _HandlerCollector(rel_path)
            collector.visit(tree)
            for handler, function in collector.handlers:
                handlers_checked += 1
                checked += 1
                loc = location(rel_path, handler)
                caught = _handler_type(handler)
                explicit = _handler_has_explicit_action(handler)
                if explicit:
                    evidence.append(
                        evidence_item(
                            "source-location",
                            loc,
                            f"exception handler in `{function}` catches `{caught}` and "
                            "contains an explicit handling action (raise or call)",
                            reproduce,
                        )
                    )
                    continue
                exception = _exception_for(
                    config, rel_path, function, getattr(handler, "lineno", 0)
                )
                if exception is not None:
                    evidence.append(
                        evidence_item(
                            "source-location",
                            loc,
                            f"exception handler in `{function}` catches `{caught}` with no "
                            f"explicit handling action but is covered by approved exception "
                            f"`{exception.get('id')}`: {exception.get('justification', '')}",
                            reproduce,
                        )
                    )
                    continue
                observed = (
                    f"exception handler in `{function}` catches `{caught}` and silently "
                    "swallows the error (body contains no raise and no handling call)"
                )
                evidence.append(evidence_item("source-location", loc, observed, reproduce))
                violations.append((loc, "swallowed-exception", observed))

            for func in iter_functions(tree):
                checked += 1
                annotation = _annotation_text(func)
                for node, in_handler in _returns_in_body(func.body):
                    if in_handler:
                        continue
                    value = node.value
                    if value is None:
                        continue
                    loc = location(rel_path, node)
                    if _is_minus_one(value):
                        returns_checked += 1
                        exception = _exception_for(
                            config, rel_path, func.name, getattr(node, "lineno", 0)
                        )
                        if exception is not None:
                            evidence.append(
                                evidence_item(
                                    "source-location",
                                    loc,
                                    f"function `{func.name}` returns sentinel -1 but is covered "
                                    f"by approved exception `{exception.get('id')}`: "
                                    f"{exception.get('justification', '')}",
                                    reproduce,
                                )
                            )
                            continue
                        observed = (
                            f"function `{func.name}` returns literal -1 as an error sentinel; "
                            "callers must remember an out-of-band error convention instead of "
                            "handling an explicit exception"
                        )
                        evidence.append(
                            evidence_item("source-location", loc, observed, reproduce)
                        )
                        violations.append((loc, "sentinel-return", observed))
                        continue
                    if _is_none(value):
                        returns_checked += 1
                        if annotation is None:
                            observed = (
                                f"function `{func.name}` returns None without a return "
                                "annotation; code alone cannot settle whether this is a "
                                "documented absence or an ambiguous error sentinel"
                            )
                            evidence.append(
                                evidence_item("source-location", loc, observed, reproduce)
                            )
                            ambiguous.append((loc, "unannotated-none-return", observed))
                            continue
                        if "None" in annotation or "Optional" in annotation:
                            evidence.append(
                                evidence_item(
                                    "source-location",
                                    loc,
                                    f"function `{func.name}` returns None with documented "
                                    f"return annotation `{annotation}` (legitimate absence)",
                                    reproduce,
                                )
                            )
                            continue
                        exception = _exception_for(
                            config, rel_path, func.name, getattr(node, "lineno", 0)
                        )
                        if exception is not None:
                            evidence.append(
                                evidence_item(
                                    "source-location",
                                    loc,
                                    f"function `{func.name}` returns None despite annotation "
                                    f"`{annotation}` but is covered by approved exception "
                                    f"`{exception.get('id')}`",
                                    reproduce,
                                )
                            )
                            continue
                        observed = (
                            f"function `{func.name}` returns None despite non-optional return "
                            f"annotation `{annotation}`; this is an ambiguous sentinel error "
                            "return rather than an explicit failure signal"
                        )
                        evidence.append(
                            evidence_item("source-location", loc, observed, reproduce)
                        )
                        violations.append((loc, "sentinel-return", observed))

        evidence.append(
            evidence_item(
                "metric",
                "aggregate",
                f"Scanned {files_parsed} parsed file(s), {handlers_checked} exception "
                f"handler(s), and {returns_checked} sentinel return candidate(s) with "
                f"limits max_silently_swallowed_exception_handlers={max_swallowed}, "
                f"max_ambiguous_sentinel_error_returns={max_sentinels}.",
                reproduce,
            )
        )
        scope = target.scope(
            description=(
                "In-scope hand-written Python exception handlers and return paths at "
                "the pinned revision; nested function/class bodies are analyzed as "
                "their own scopes and returns inside handlers are covered by the "
                "handler rule."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        if parse_errors:
            definition = "unavailable" if files_parsed == 0 else "insufficient_evidence"
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition=definition,
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(parse_errors)} in-scope file(s) could not be parsed; the "
                    "in-scope error-handling constructs cannot be fully determined, "
                    "so no verdict is claimed."
                ],
                ambiguous=definition == "insufficient_evidence",
            )

        if checked == 0:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=["Parsed in-scope Python files contain no functions or exception handlers."],
            )

        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(violations)} explicit error-handling violation(s) found "
                    f"across {files_parsed} parsed file(s)."
                ],
            )
        if ambiguous:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(ambiguous)} error-handling candidate(s) require contract or "
                    "reviewer context; no violation is claimed."
                ],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            scope=scope,
            notes=[
                f"All {handlers_checked} handler(s) and {returns_checked} sentinel "
                "candidate(s) are compliant within the approved rubric."
            ],
        )
