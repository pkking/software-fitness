"""Evidence-based semantic rubric for criterion.code-quality.duplication.avoid-repetition.

P0 reference implementation: deterministic over Python AST and source, no
network or model provider. Clone detection generates candidates and structural
AST equivalence is used as the P0 confirmation step; an external semantic
model adapter or human reviewer can confirm semantic equivalence behind the
same result contract.

Rubric (documented):
  1. Read thresholds from the approved criterion:
     min_duplicate_block_statements (default contract 6) and
     min_duplicate_occurrences (default contract 3); never hardcoded.
  2. Extract statement sequences from each function body and module top level.
  3. Normalize each statement's AST shape by replacing identifier names and
     constant values with placeholders, preserving call/method/attribute names
     and control structure.
  4. Candidate groups:
     - long blocks: minimal consecutive top-level statement windows whose
       recursive statement count reaches min_duplicate_block_statements, with
       identical normalized shape in >= 2 distinct locations;
     - repeated short logic: windows of 2 consecutive non-trivial statements
       with identical normalized shape in >= min_duplicate_occurrences distinct
       locations (skipped when already covered by a reported long block).
     Trivial windows (pass/break/continue/constant return/docstring-only) are
     ignored.
  5. Any candidate group meeting a threshold -> violation (failed); no
     candidates -> compliance (passed); parse failure -> unavailable or
     not-evaluated; no statements -> not-applicability.
"""

import ast
import hashlib

from ..contract import evidence_item
from .base import Evaluator
from .common import (
    iter_functions,
    normalized_stmt_shape,
    parse_python,
    reproduce_command,
    statement_count,
)

TRIVIAL_NODES = (ast.Pass, ast.Break, ast.Continue)


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _is_trivial(stmt):
    if isinstance(stmt, TRIVIAL_NODES):
        return True
    if isinstance(stmt, ast.Return):
        if stmt.value is None:
            return True
        if isinstance(stmt.value, ast.Constant):
            return True
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
        return True
    return False


def _statement_sequences(tree):
    sequences = []
    module_body = [
        stmt
        for stmt in tree.body
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    if module_body:
        sequences.append(("<module>", module_body))
    for func in iter_functions(tree):
        if func.body:
            sequences.append((func.name, func.body))
    return sequences


def _shape(stmt, cache):
    shape = cache.get(stmt)
    if shape is None:
        shape = normalized_stmt_shape(stmt)
        cache[stmt] = shape
    return shape


def _add_long_windows(groups, rel_path, sequences, min_block, shape_cache):
    for scope_name, body in sequences:
        for start in range(len(body)):
            window = []
            weight = 0
            for end in range(start, len(body)):
                window.append(body[end])
                weight += statement_count([body[end]])
                if weight >= min_block:
                    break
            if weight < min_block:
                continue
            if all(_is_trivial(stmt) for stmt in window):
                continue
            key = "\n".join(_shape(stmt, shape_cache) for stmt in window)
            entry = {
                "rel_path": rel_path,
                "scope": scope_name,
                "start_line": window[0].lineno,
                "end_line": getattr(window[-1], "end_lineno", None)
                or window[-1].lineno,
                "statements": weight,
            }
            groups.setdefault(key, []).append(entry)


def _add_short_windows(groups, rel_path, sequences, shape_cache):
    window_size = 2
    for scope_name, body in sequences:
        for start in range(0, len(body) - window_size + 1):
            window = body[start : start + window_size]
            if all(_is_trivial(stmt) for stmt in window):
                continue
            shape_parts = [_shape(stmt, shape_cache) for stmt in window]
            key = "\n".join(shape_parts)
            entry = {
                "rel_path": rel_path,
                "scope": scope_name,
                "start_line": window[0].lineno,
                "end_line": getattr(window[-1], "end_lineno", None)
                or window[-1].lineno,
                "statements": statement_count(window),
            }
            groups.setdefault(key, []).append(entry)


class DuplicationAvoidRepetitionEvaluator(Evaluator):
    id = "evaluator.code-quality.duplication.avoid-repetition.rubric"
    kind = "semantic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        min_block = _threshold(criterion, "min_duplicate_block_statements")
        min_occurrences = _threshold(criterion, "min_duplicate_occurrences")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)

        if min_block is None or min_occurrences is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define min_duplicate_block_statements "
                    "and min_duplicate_occurrences; refusing to hardcode thresholds.",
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

        min_block = int(min_block)
        min_occurrences = int(min_occurrences)
        parse_errors = []
        evidence = []
        candidate_groups = []
        checked_sequences = 0
        files_parsed = 0
        long_groups = {}
        short_groups = {}
        shape_cache = {}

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
            sequences = _statement_sequences(tree)
            checked_sequences += len(sequences)
            _add_long_windows(long_groups, rel_path, sequences, min_block, shape_cache)
            _add_short_windows(short_groups, rel_path, sequences, shape_cache)

        long_candidate_ranges = {}
        for key, occurrences in long_groups.items():
            unique_locations = {
                (o["rel_path"], o["start_line"], o["end_line"])
                for o in occurrences
            }
            if len(unique_locations) >= 2:
                candidate_groups.append(
                    {
                        "kind": "long-block",
                        "key": key,
                        "occurrences": occurrences,
                    }
                )
                for occ in occurrences:
                    long_candidate_ranges.setdefault(occ["rel_path"], []).append(
                        (occ["start_line"], occ["end_line"])
                    )
        for key, occurrences in short_groups.items():
            unique_locations = {
                (o["rel_path"], o["start_line"], o["end_line"])
                for o in occurrences
            }
            if len(unique_locations) < min_occurrences:
                continue
            covered = True
            for occ in occurrences:
                ranges = long_candidate_ranges.get(occ["rel_path"], [])
                if not any(
                    start <= occ["start_line"] and occ["end_line"] <= end
                    for start, end in ranges
                ):
                    covered = False
                    break
            if covered:
                continue
            candidate_groups.append(
                {
                    "kind": "repeated-short-logic",
                    "key": key,
                    "occurrences": occurrences,
                }
            )

        scope = target.scope(
            description=(
                "In-scope hand-written Python function bodies and module-level "
                "statements at the pinned revision; duplicate windows are compared "
                "after normalizing identifier names and constant values."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        for group in candidate_groups:
            digest = hashlib.sha256(group["key"].encode("utf-8")).hexdigest()[:16]
            occurrences = sorted(
                group["occurrences"],
                key=lambda o: (o["rel_path"], o["start_line"], o["scope"]),
            )
            locations = ", ".join(
                f"{o['rel_path']}:{o['start_line']}-{o['end_line']} ({o['scope']})"
                for o in occurrences
            )
            for index, occ in enumerate(occurrences, start=1):
                observed = (
                    f"duplicate {group['kind']} candidate shape={digest} "
                    f"statements={occ['statements']} occurrence={index}/{len(occurrences)} "
                    f"in `{occ['scope']}`; normalized AST shape identical across "
                    f"locations: {locations}"
                )
                evidence.append(
                    evidence_item(
                        "source-location",
                        f"{occ['rel_path']}:{occ['start_line']}-{occ['end_line']}",
                        observed,
                        reproduce,
                    )
                )

        evidence.append(
            evidence_item(
                "metric",
                "aggregate",
                f"Scanned {checked_sequences} statement sequence(s) across "
                f"{files_parsed} parsed file(s) with thresholds "
                f"min_block_statements={min_block}, "
                f"min_occurrences={min_occurrences}: "
                f"{len(candidate_groups)} duplicate candidate group(s).",
                reproduce,
            )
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
                    f"{len(parse_errors)} in-scope file(s) could not be parsed; "
                    "duplicate comparison is incomplete."
                ],
                ambiguous=definition == "insufficient_evidence",
            )

        if checked_sequences == 0:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
            )

        if candidate_groups:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(candidate_groups)} duplicated block group(s) meet the "
                    "approved project thresholds and share identical normalized AST shape."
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
            notes=["No duplicated block group met the approved project thresholds."],
        )
