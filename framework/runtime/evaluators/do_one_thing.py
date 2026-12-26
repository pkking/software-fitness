"""Evidence-based semantic rubric for criterion.code-quality.functions.do-one-thing.

P0 reference implementation: deterministic over Python AST and source, no
network or model provider. An external semantic model adapter may replace or
augment the responsibility summary behind the same result contract.

Rubric (documented):
  1. For each in-scope function, walk its own body (nested def/class bodies are
     analyzed as their own functions) and extract:
     - side-effecting calls (I/O, persistence, rendering, network) with
       locations and categories;
     - decision constructs (if/for/while/match/compare/bool-op/raise) and
       computation (arithmetic, comprehensions) with counts and locations;
     - distinct helper calls.
  2. Mixed-responsibility violation candidate: the function both computes or
     decides and performs a distinct side effect (matching the criterion
     heuristic "computes/decides and performs a distinct side effect").
  3. Insufficient-evidence candidate: no mixed violation, but the function has
     at least 3 branch constructs and calls at least 2 distinct helpers, so
     whether the branches are one cohesive workflow or several responsibilities
     cannot be settled from code alone.
  4. Otherwise compliant (including short orchestration handlers that delegate
     steps without business logic).
  5. Outcome: violation -> failed; insufficient evidence -> not-evaluated;
     no functions -> not-applicable; parse failure -> unavailable/not-evaluated.
"""

import ast

from ..contract import evidence_item
from .base import Evaluator
from .common import iter_functions, location, parse_python, reproduce_command

SIDE_EFFECT_CATEGORIES = {
    "io": {
        "open",
        "read",
        "readlines",
        "write",
        "writelines",
        "print",
        "input",
        "send",
        "sendall",
        "recv",
        "recvfrom",
    },
    "persistence": {
        "save",
        "insert",
        "update",
        "delete",
        "commit",
        "execute",
        "executemany",
        "fetch",
        "fetchall",
        "fetchone",
        "persist",
        "store",
        "remove",
        "unlink",
        "makedirs",
        "mkdir",
        "rename",
    },
    "rendering": {"render", "render_template", "draw", "show", "display", "publish"},
    "network": {"post", "put", "patch", "request", "urlopen"},
}

ARITHMETIC_OPS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
)


def _walk_function_body(func):
    nodes = []

    def walk(node):
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ) and node is not func:
            return
        nodes.append(node)
        for child in ast.iter_child_nodes(node):
            walk(child)

    for stmt in func.body:
        walk(stmt)
    return nodes


def _call_name(call):
    parts = []
    node = call.func
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _side_effect_category(call):
    full = _call_name(call)
    if not full:
        return None
    last = full.split(".")[-1]
    for category, names in SIDE_EFFECT_CATEGORIES.items():
        if last in names:
            return category
    return None


def _analyze_function(func):
    nodes = _walk_function_body(func)
    side_effects = []
    decision_nodes = []
    compute_nodes = []
    call_names = set()

    for node in nodes:
        if isinstance(node, ast.Call):
            full = _call_name(node)
            if full:
                call_names.add(full)
            category = _side_effect_category(node)
            if category:
                side_effects.append(
                    {
                        "category": category,
                        "call": full or "<dynamic>",
                        "node": node,
                    }
                )
        if isinstance(
            node,
            (
                ast.If,
                ast.IfExp,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.Match,
                ast.Compare,
                ast.BoolOp,
                ast.Raise,
            ),
        ):
            decision_nodes.append(node)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ARITHMETIC_OPS):
            compute_nodes.append(node)
        if isinstance(
            node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
        ):
            compute_nodes.append(node)

    branch_nodes = [
        n
        for n in decision_nodes
        if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Match))
    ]
    return {
        "side_effects": side_effects,
        "decisions": decision_nodes,
        "compute": compute_nodes,
        "branches": branch_nodes,
        "call_names": call_names,
    }


class DoOneThingEvaluator(Evaluator):
    id = "evaluator.code-quality.functions.do-one-thing.rubric"
    kind = "semantic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        parse_errors = []
        evidence = []
        violations = []
        ambiguous = []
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
            for func in iter_functions(tree):
                checked += 1
                analysis = _analyze_function(func)
                loc = location(rel_path, func)
                side_effects = analysis["side_effects"]
                decisions = analysis["decisions"]
                compute = analysis["compute"]
                has_compute_or_decide = bool(decisions or compute)
                summary = (
                    f"function `{func.name}`: side_effects={len(side_effects)} "
                    f"({', '.join(sorted({s['category'] for s in side_effects})) or 'none'}), "
                    f"decision_nodes={len(decisions)}, compute_nodes={len(compute)}"
                )
                if side_effects and has_compute_or_decide:
                    side_locs = "; ".join(
                        f"{s['category']} `{s['call']}` at line {s['node'].lineno}"
                        for s in side_effects
                    )
                    logic_locs = ", ".join(
                        str(n.lineno) for n in (decisions + compute)[:8]
                    )
                    observed = (
                        summary
                        + f"; mixed responsibilities: side effect(s) [{side_locs}] "
                        + f"combined with compute/decision logic at line(s) {logic_locs}"
                    )
                    evidence.append(
                        evidence_item("source-location", loc, observed, reproduce)
                    )
                    violations.append((loc, func.name, observed))
                elif len(analysis["branches"]) >= 3 and len(analysis["call_names"]) >= 2:
                    observed = (
                        summary
                        + f"; {len(analysis['branches'])} branch constructs and "
                        f"{len(analysis['call_names'])} distinct calls: whether the branches "
                        "form one cohesive workflow or several responsibilities cannot be "
                        "determined from code alone"
                    )
                    evidence.append(
                        evidence_item("judgment", loc, observed, reproduce)
                    )
                    ambiguous.append((loc, func.name, observed))
                else:
                    evidence.append(
                        evidence_item("judgment", loc, summary + "; single cohesive responsibility", reproduce)
                    )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked {checked} function(s) across {files_parsed} parsed file(s): "
                f"{len(violations)} violation candidate(s), "
                f"{len(ambiguous)} insufficient-evidence candidate(s).",
                reproduce,
            )
        )
        scope = target.scope(
            description=(
                "In-scope hand-written Python functions at the pinned revision; "
                "each function body is analyzed separately, excluding nested "
                "function/class bodies."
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
                    f"{len(parse_errors)} in-scope file(s) could not be parsed; "
                    "the function set cannot be fully determined."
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
                    f"{len(violations)} function(s) combine compute/decision logic with a "
                    "distinct side effect."
                ]
                + (
                    [
                        f"{len(ambiguous)} additional function(s) need human review "
                        "(not used to decide the outcome)."
                    ]
                    if ambiguous
                    else []
                ),
                ambiguous=bool(ambiguous),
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
                    f"{len(ambiguous)} function(s) have several branches whose cohesion "
                    "cannot be settled from code alone."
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
            notes=[f"All {checked} checked function(s) have one cohesive responsibility."],
        )
