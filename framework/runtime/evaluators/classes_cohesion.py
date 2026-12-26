"""Deterministic evaluator for criterion.code-quality.classes.small-cohesive.

Computes per-class method count and source line span from the Python AST and
compares them with the thresholds recorded in the approved criterion artifact
(never hardcoded here). Approved exception records may be supplied via
evaluator_config keyed by `class` (path::ClassName).
"""

import ast

from ..contract import evidence_item
from .base import Evaluator
from .common import location, parse_python, reproduce_command


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _exception_for(config, rel_path, class_name):
    if not isinstance(config, dict):
        return None
    candidates = {
        f"{rel_path}::{class_name}",
        f"{rel_path}:{class_name}",
        class_name,
    }
    for record in config.get("exceptions", []):
        if not isinstance(record, dict):
            continue
        for key in ("class", "function", "target"):
            value = record.get(key)
            if value and value in candidates:
                return record
    return None


def _iter_classes(tree):
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    classes.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0), n.name))
    return classes


class ClassesSmallCohesiveEvaluator(Evaluator):
    id = "evaluator.code-quality.classes.small-cohesive.ast"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        max_methods = _threshold(criterion, "max_methods_per_class")
        max_lines = _threshold(criterion, "max_lines_per_class")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)

        if max_methods is None or max_lines is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define both required thresholds "
                    "(max_methods_per_class, max_lines_per_class); refusing to fall "
                    "back to hardcoded limits.",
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
        violating = []
        checked = 0
        files_parsed = 0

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
            for cls in _iter_classes(tree):
                checked += 1
                methods = [
                    node
                    for node in cls.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                method_count = len(methods)
                end_lineno = getattr(cls, "end_lineno", None) or cls.lineno
                lines = end_lineno - cls.lineno + 1
                loc = location(rel_path, cls)
                exceeded = []
                if method_count > max_methods:
                    exceeded.append(f"methods {method_count} > max {max_methods}")
                if lines > max_lines:
                    exceeded.append(f"lines {lines} > max {max_lines}")
                observed = (
                    f"class `{cls.name}`: methods={method_count}, lines={lines} "
                    f"(limits: methods<={max_methods}, lines<={max_lines})"
                )
                if exceeded:
                    exception = _exception_for(config, rel_path, cls.name)
                    if exception is not None:
                        observed += (
                            f"; exceeds [{'; '.join(exceeded)}] but covered by approved "
                            f"exception `{exception.get('id')}`: "
                            f"{exception.get('justification', '')}"
                        )
                        evidence.append(evidence_item("metric", loc, observed, reproduce))
                    else:
                        observed += f"; EXCEEDS LIMITS: {'; '.join(exceeded)}"
                        evidence.append(evidence_item("metric", loc, observed, reproduce))
                        violating.append((loc, cls.name, exceeded))
                else:
                    observed += "; within all limits"
                    evidence.append(evidence_item("metric", loc, observed, reproduce))

        scope = target.scope(
            description=(
                "In-scope hand-written Python classes at the pinned revision; method "
                "count counts direct function definitions in the class body; line "
                "count spans class start through end_lineno."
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
                    "in-scope class set cannot be determined, so no verdict is claimed."
                ],
                ambiguous=definition == "insufficient_evidence",
            )

        if checked == 0:
            evidence.append(
                evidence_item(
                    "source-location",
                    "target",
                    "Parsed in-scope Python files contain no class definitions.",
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
            )

        if violating:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(violating)} of {checked} class(es) exceed at least one approved limit."
                ],
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            scope=scope,
            notes=[f"All {checked} in-scope class(es) are within all approved limits."],
        )
