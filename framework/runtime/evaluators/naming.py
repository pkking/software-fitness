"""Evidence-based semantic rubric for criterion.code-quality.naming.intention-revealing.

P0 reference implementation: deterministic over Python AST and source, no
network or model provider. An external semantic model adapter may replace or
augment the name-quality classification behind the same result contract (see
framework/evaluators/README.md).

Rubric (documented):
  1. Extract declared identifiers: functions, classes, parameters, assigned
     names, loop/comprehension targets, context-manager variables, exception
     variables. Skip dunder protocol names and conventional `self`/`cls`.
  2. Apply the declared short-scope loop/comprehension exception for
     single-letter targets when the loop/comprehension spans <= 3 lines.
  3. Classify each remaining name:
     - explicit placeholder names (`tmp`, `temp`, `foo`, `bar`, `baz`, ...) or
       numbered placeholder names -> violation candidate;
     - type-encoded names (prefix like `str`, `int`, `list`, `bool` followed by
       an uppercase word) -> violation candidate;
     - single-letter names outside the loop/comprehension exception, or short
       no-vowel abbreviations (2-4 chars) -> insufficient-evidence candidate
       (domain convention cannot be determined from code alone);
     - otherwise -> compliant.
  4. Outcome: any violation candidate -> violation (failed); else any
     insufficient-evidence candidate -> insufficient_evidence (not-evaluated);
     else compliance (passed). No declarations -> non_applicability.
"""

import ast
import re

from ..contract import evidence_item
from .base import Evaluator
from .common import location, parse_python, reproduce_command

PLACEHOLDER_NAMES = {
    "tmp",
    "temp",
    "foo",
    "bar",
    "baz",
    "thing",
    "stuff",
    "var",
    "val",
    "data1",
    "data2",
    "var1",
    "val1",
    "x1",
    "y1",
}
PLACEHOLDER_PATTERN = re.compile(
    r"^(tmp|temp|var|val|data|obj|thing|stuff)\d+$", re.IGNORECASE
)
TYPE_ENCODED_PATTERN = re.compile(
    r"^(str|int|float|bool|list|dict|set|tuple|arr|obj|b)[A-Z][A-Za-z0-9]*$"
)
CONVENTIONAL_NAMES = {"self", "cls", "_"}
SHORT_SCOPE_LINES = 3


def _target_names(node):
    if isinstance(node, ast.Name):
        yield node
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            yield from _target_names(elt)
    elif isinstance(node, ast.Starred):
        yield from _target_names(node.value)


class _DeclarationCollector(ast.NodeVisitor):
    def __init__(self, rel_path):
        self.rel_path = rel_path
        self.records = []
        self.function_stack = []

    def _current_function(self):
        return self.function_stack[-1] if self.function_stack else None

    def _add(self, kind, name, node, extra=None):
        record = {
            "kind": kind,
            "name": name,
            "node": node,
            "rel_path": self.rel_path,
            "function": self._current_function(),
        }
        if extra:
            record.update(extra)
        self.records.append(record)

    def visit_FunctionDef(self, node):
        self._add("function", node.name, node, {"function": node.name})
        self.function_stack.append(node.name)
        self._collect_args(node.args)
        self.generic_visit(node)
        self.function_stack.pop()

    def visit_AsyncFunctionDef(self, node):
        self.visit_FunctionDef(node)

    def visit_ClassDef(self, node):
        self._add("class", node.name, node)
        self.generic_visit(node)

    def _collect_args(self, args):
        all_args = (
            list(getattr(args, "posonlyargs", []))
            + list(args.args)
            + list(args.kwonlyargs)
        )
        if args.vararg:
            all_args.append(args.vararg)
        if args.kwarg:
            all_args.append(args.kwarg)
        for arg in all_args:
            self._add("parameter", arg.arg, arg)

    def visit_Assign(self, node):
        for target in node.targets:
            for name_node in _target_names(target):
                self._add("variable", name_node.id, name_node)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        for name_node in _target_names(node.target):
            self._add("variable", name_node.id, name_node)
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        for name_node in _target_names(node.target):
            self._add("variable", name_node.id, name_node)
        self.generic_visit(node)

    def visit_NamedExpr(self, node):
        for name_node in _target_names(node.target):
            self._add("variable", name_node.id, name_node)
        self.generic_visit(node)

    def visit_For(self, node):
        span = (getattr(node, "end_lineno", None) or node.lineno) - node.lineno + 1
        for name_node in _target_names(node.target):
            self._add(
                "loop-variable",
                name_node.id,
                name_node,
                {"scope_lines": span, "scope_node": node},
            )
        self.generic_visit(node)

    def visit_AsyncFor(self, node):
        self.visit_For(node)

    def visit_comprehension(self, node):
        # Targets are collected by the enclosing comprehension visit so the
        # expression span is available; only traverse the iter/ifs here.
        self.generic_visit(node)

    def visit_ListComp(self, node):
        self._visit_comp(node)

    def visit_SetComp(self, node):
        self._visit_comp(node)

    def visit_DictComp(self, node):
        self._visit_comp(node)

    def visit_GeneratorExp(self, node):
        self._visit_comp(node)

    def _visit_comp(self, node):
        span = (getattr(node, "end_lineno", None) or node.lineno) - node.lineno + 1
        for generator in node.generators:
            for name_node in _target_names(generator.target):
                self._add(
                    "comprehension-variable",
                    name_node.id,
                    name_node,
                    {"scope_lines": span, "scope_node": node},
                )
        self.generic_visit(node)

    def visit_With(self, node):
        for item in node.items:
            if item.optional_vars is not None:
                for name_node in _target_names(item.optional_vars):
                    self._add("context-variable", name_node.id, name_node)
        self.generic_visit(node)

    def visit_AsyncWith(self, node):
        self.visit_With(node)

    def visit_ExceptHandler(self, node):
        if node.name:
            self._add("exception-variable", node.name, node)
        self.generic_visit(node)


def _has_vowel(text):
    return any(ch in "aeiouyAEIOUY" for ch in text)


def _supports_config_exceptions(manifest):
    version = str(manifest.get("version", "0.1.0"))
    try:
        parts = tuple(int(part) for part in version.split("."))
    except ValueError:
        return False
    return parts >= (0, 1, 1)


def _exception_for_identifier(config, rel_path, record, name):
    """Match an approved exception record scoped to file/function + identifier."""
    if not isinstance(config, dict):
        return None
    function = record.get("function")
    for item in config.get("exceptions", []):
        if not isinstance(item, dict):
            continue
        if item.get("identifier") != name:
            continue
        scoped = False
        target_function = item.get("function")
        if target_function:
            if target_function in (
                f"{rel_path}::{function}",
                f"{rel_path}:{function}",
                function,
            ):
                scoped = True
        target_path = item.get("file") or item.get("path")
        if target_path and target_path == rel_path:
            scoped = True
        if scoped:
            return item
    return None


class NamingIntentionRevealingEvaluator(Evaluator):
    id = "evaluator.code-quality.naming.intention-revealing.rubric"
    kind = "semantic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        use_config_exceptions = _supports_config_exceptions(manifest)
        parse_errors = []
        evidence = []
        violations = []
        ambiguous = []
        exceptions = []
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
            collector = _DeclarationCollector(rel_path)
            collector.visit(tree)
            for record in collector.records:
                name = record["name"]
                kind = record["kind"]
                node = record["node"]
                if name.startswith("__") and name.endswith("__"):
                    continue
                if name in CONVENTIONAL_NAMES:
                    continue
                base = name.lstrip("_")
                if not base:
                    continue
                checked += 1
                loc = location(rel_path, node)
                single_letter = len(base) == 1
                short_scope_loop = (
                    kind in ("loop-variable", "comprehension-variable")
                    and record.get("scope_lines", SHORT_SCOPE_LINES + 1)
                    <= SHORT_SCOPE_LINES
                )
                if use_config_exceptions:
                    approved_exception = _exception_for_identifier(
                        config, rel_path, record, name
                    )
                    if approved_exception is not None:
                        exceptions.append(
                            (
                                loc,
                                name,
                                kind,
                                approved_exception.get(
                                    "id", "exception.external-interface-name"
                                ),
                                "approved exception record supplied via evaluator_config",
                            )
                        )
                        continue
                if single_letter and short_scope_loop:
                    exceptions.append(
                        (
                            loc,
                            name,
                            kind,
                            "exception.loop-index-single-letter",
                            "declared short-scope loop/comprehension exception",
                        )
                    )
                    continue
                if single_letter:
                    ambiguous.append(
                        (
                            loc,
                            f"{kind} `{name}` is a single-letter identifier outside the "
                            "short-scope loop/comprehension exception; whether it is a "
                            "documented domain convention cannot be determined from code alone",
                        )
                    )
                    continue
                if base.lower() in PLACEHOLDER_NAMES or PLACEHOLDER_PATTERN.match(base):
                    violations.append(
                        (
                            loc,
                            f"{kind} `{name}` matches an explicit placeholder-name pattern; "
                            "the name hides the entity's role and is not covered by an exception",
                        )
                    )
                    continue
                if TYPE_ENCODED_PATTERN.match(base):
                    violations.append(
                        (
                            loc,
                            f"{kind} `{name}` encodes its type in the name instead of "
                            "expressing its domain role; not covered by an exception",
                        )
                    )
                    continue
                if 2 <= len(base) <= 4 and not _has_vowel(base):
                    ambiguous.append(
                        (
                            loc,
                            f"{kind} `{name}` is a short consonant-only abbreviation; "
                            "whether it is a domain term or an opaque abbreviation requires review",
                        )
                    )
                    continue

        scope = target.scope(
            description=(
                "In-scope hand-written Python declarations at the pinned revision "
                "(functions, classes, parameters, assigned names, loop/comprehension "
                "targets, context/exception variables)."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        for loc, observed in violations:
            evidence.append(evidence_item("source-location", loc, observed, reproduce))
        for loc, observed in ambiguous:
            evidence.append(evidence_item("source-location", loc, observed, reproduce))
        for loc, name, kind, exception_id, exception_note in exceptions:
            evidence.append(
                evidence_item(
                    "judgment",
                    loc,
                    f"{kind} `{name}` is covered by {exception_note} "
                    f"(`{exception_id}`).",
                    reproduce,
                )
            )
        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked {checked} declared identifier(s) across {files_parsed} parsed "
                f"file(s): {len(violations)} violation candidate(s), "
                f"{len(ambiguous)} insufficient-evidence candidate(s), "
                f"{len(exceptions)} declared exception(s).",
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
                    "the declaration set cannot be fully determined."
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
                    f"{len(violations)} identifier(s) flagged as opaque or placeholder names."
                ]
                + (
                    [
                        f"{len(ambiguous)} additional identifier(s) need human review "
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
                    f"{len(ambiguous)} identifier(s) could not be judged from code alone; "
                    "flagged for human review rather than asserting a violation."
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
            notes=[f"All {checked} checked declaration(s) are descriptive domain names."],
        )
