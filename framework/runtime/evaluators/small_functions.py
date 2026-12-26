"""Deterministic evaluator for criterion.code-quality.complexity.small-functions.

Computes per-function statement count, source line count, and maximum nesting
depth from the Python AST and compares them with the thresholds recorded in
the approved criterion artifact (never hardcoded here).
"""

from ..contract import evidence_item
from .base import Evaluator
from .common import (
    iter_functions,
    location,
    max_nesting_depth,
    parse_python,
    reproduce_command,
    statement_count,
)


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _exception_for(config, rel_path, func_name):
    if not isinstance(config, dict):
        return None
    for record in config.get("exceptions", []):
        if record.get("function") in (
            f"{rel_path}::{func_name}",
            f"{rel_path}:{func_name}",
        ):
            return record
    return None


class SmallFunctionsEvaluator(Evaluator):
    id = "evaluator.code-quality.complexity.small-functions.ast"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        max_statements = _threshold(criterion, "max_statements_per_function")
        max_lines = _threshold(criterion, "max_lines_per_function")
        max_nesting = _threshold(criterion, "max_nesting_depth_per_function")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)

        if None in (max_statements, max_lines, max_nesting):
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define all three required thresholds "
                    "(max_statements_per_function, max_lines_per_function, "
                    "max_nesting_depth_per_function); refusing to fall back to hardcoded limits.",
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
            for func in iter_functions(tree):
                checked += 1
                statements = statement_count(func.body)
                end_lineno = getattr(func, "end_lineno", None) or func.lineno
                lines = end_lineno - func.lineno + 1
                nesting = max_nesting_depth(func)
                loc = location(rel_path, func)
                exceeded = []
                if statements > max_statements:
                    exceeded.append(f"statements {statements} > max {max_statements}")
                if lines > max_lines:
                    exceeded.append(f"lines {lines} > max {max_lines}")
                if nesting > max_nesting:
                    exceeded.append(f"nesting_depth {nesting} > max {max_nesting}")
                observed = (
                    f"function `{func.name}`: statements={statements}, lines={lines}, "
                    f"nesting_depth={nesting} (limits: statements<={max_statements}, "
                    f"lines<={max_lines}, nesting_depth<={max_nesting})"
                )
                if exceeded:
                    exception = _exception_for(config, rel_path, func.name)
                    if exception:
                        observed += (
                            f"; exceeds [{'; '.join(exceeded)}] but covered by approved "
                            f"exception `{exception.get('id')}`: "
                            f"{exception.get('justification', '')}"
                        )
                        evidence.append(
                            evidence_item("metric", loc, observed, reproduce)
                        )
                    else:
                        observed += f"; EXCEEDS LIMITS: {'; '.join(exceeded)}"
                        evidence.append(
                            evidence_item("metric", loc, observed, reproduce)
                        )
                        violating.append((loc, func.name, exceeded))
                else:
                    observed += "; within all limits"
                    evidence.append(evidence_item("metric", loc, observed, reproduce))

        scope = target.scope(
            description=(
                "In-scope hand-written Python functions at the pinned revision; "
                "statement count counts AST statement nodes excluding nested "
                "def/class bodies; line count is def start through end_lineno; "
                "nesting depth counts nested control-flow blocks (flat body = 0)."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        if parse_errors:
            definition = "unavailable" if checked == 0 else "insufficient_evidence"
            notes = [
                f"{len(parse_errors)} in-scope file(s) could not be parsed; "
                "the in-scope function set cannot be determined, so no verdict is claimed."
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition=definition,
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=notes,
                ambiguous=False,
            )

        if checked == 0:
            evidence.append(
                evidence_item(
                    "source-location",
                    "target",
                    "Parsed in-scope Python files contain no function definitions.",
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
                    f"{len(violating)} of {checked} function(s) exceed at least one approved limit."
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
            notes=[f"All {checked} in-scope function(s) are within all approved limits."],
        )

