"""Evidence-based semantic rubric for criterion.code-quality.intent.explain-in-code.

P0 reference implementation: deterministic over Python tokenize/AST, no
network or model provider. An external semantic model adapter may replace or
augment the comment-purpose classification behind the same result contract.

Rubric (documented):
  1. Extract Python comments with tokenize and associate each with the next
     executable statement (or the enclosing statement for trailing comments).
     Directives (noqa/type:/pragma/etc.), shebangs, encoding cookies and
     separator/empty comments are ignored.
  2. Comments expressing rationale/why (because, why, workaround, constraint,
     reason, external reference, upstream limitation) are treated as compliant
     rationale comments (the criterion's external-constraint exception).
  3. Action/"what" comments (imperative verbs such as handle, compute, check,
     validate, set, parse, ...) are candidate explanatory comments:
     - above dense inline logic -> insufficient-evidence (cannot tell whether
       the special case is an external constraint or unclear code that should
       be refactored);
     - above code whose names are opaque (single-letter/placeholder function
       or identifier names) -> violation (the reader must rely on the comment
       to learn what the code does);
     - above otherwise clear code -> compliance (the code's intent is already
       evident; the comment is redundant but not compensating).
  4. No explanatory-comment findings -> compliance; any violation -> failed;
     else any insufficient-evidence -> not-evaluated; no executable code ->
     not-applicability; parse failure -> unavailable/not-evaluated.
"""

import ast
import re

from ..contract import evidence_item
from .base import Evaluator
from .common import extract_comments, parse_python, reproduce_command

IGNORE_COMMENT_PATTERNS = [
    re.compile(r"^!"),
    re.compile(r"-\*-.*-\*-"),
    re.compile(r"^coding[:=]"),
    re.compile(r"^(noqa|type:|pylint:|fmt:|pragma:|region|endregion)\b", re.I),
    re.compile(r"^[-=_*#~\s]+$"),
]
RATIONALE_PATTERN = re.compile(
    r"\b(because|why|workaround|constraint|rationale|reason|upstream|external|"
    r"required by|cannot|can't|limitation|see\s+(?:#|https?://|issue|ticket)|ref\b)\b",
    re.I,
)
WHAT_VERB_PATTERN = re.compile(
    r"^(handle|compute|calculate|check|validate|increment|set|get|create|parse|"
    r"build|convert|loop|iterate|return|initialize|init|update|remove|add|store|"
    r"save|load|extract|transform|find|search|process|prepare|generate|make|do|"
    r"call|print|write|read|merge|split|normalize|filter|sort|map|count|compare|"
    r"open|close)\b",
    re.I,
)
PLACEHOLDER_NAMES = {"tmp", "temp", "foo", "bar", "baz", "var", "val", "thing", "stuff"}


def _clean_comment(text):
    stripped = text.lstrip("#").strip()
    return re.sub(r"\s+", " ", stripped)


def _ignored(cleaned):
    if not cleaned:
        return True
    return any(pattern.search(cleaned) for pattern in IGNORE_COMMENT_PATTERNS)


def _all_statements(tree):
    stmts = [n for n in ast.walk(tree) if isinstance(n, ast.stmt)]
    stmts.sort(key=lambda n: (n.lineno, -getattr(n, "end_lineno", n.lineno)))
    return stmts


def _next_statement(stmts, line):
    for stmt in stmts:
        if stmt.lineno > line:
            return stmt
    return None


def _trailing_statement(stmts, line):
    candidates = [
        stmt
        for stmt in stmts
        if stmt.lineno <= line <= (getattr(stmt, "end_lineno", None) or stmt.lineno)
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda n: (getattr(n, "end_lineno", n.lineno) - n.lineno, -n.lineno)
    )
    return candidates[0]


def _enclosing_function(tree, line):
    funcs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.lineno <= line <= (getattr(node, "end_lineno", None) or node.lineno)
    ]
    if not funcs:
        return None
    funcs.sort(key=lambda n: (getattr(n, "end_lineno", n.lineno) - n.lineno))
    return funcs[0]


def _is_dense(stmt):
    nodes = list(ast.walk(stmt))
    op_count = sum(
        isinstance(
            node, (ast.BinOp, ast.BoolOp, ast.Compare, ast.UnaryOp, ast.IfExp)
        )
        for node in nodes
    )
    return op_count >= 4 or len(nodes) >= 30


def _is_opaque_name(name):
    base = name.lstrip("_")
    if not base:
        return False
    return len(base) <= 2 or base.lower() in PLACEHOLDER_NAMES


def _opaque_context(tree, stmt):
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return _is_opaque_name(stmt.name)
    func = _enclosing_function(tree, stmt.lineno)
    if func and _is_opaque_name(func.name):
        return True
    names = [
        node.id
        for node in ast.walk(stmt)
        if isinstance(node, ast.Name) and node.id not in {"True", "False", "None"}
    ]
    if names and all(_is_opaque_name(name) for name in names):
        return True
    return False


class IntentExplainInCodeEvaluator(Evaluator):
    id = "evaluator.code-quality.intent.explain-in-code.rubric"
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
        rationale_comments = []
        redundant_comments = []
        executable_found = False
        files_parsed = 0
        total_comments = 0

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
            comments, comment_error = extract_comments(path)
            if comment_error:
                parse_errors.append((rel_path, comment_error))
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        f"Could not tokenize in-scope file: {comment_error}",
                        reproduce,
                    )
                )
                continue
            files_parsed += 1
            stmts = _all_statements(tree)
            non_trivial = [
                stmt
                for stmt in stmts
                if not (
                    isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                )
                and not isinstance(stmt, (ast.Import, ast.ImportFrom))
            ]
            if non_trivial:
                executable_found = True

            for comment in comments:
                total_comments += 1
                cleaned = _clean_comment(comment["text"])
                if _ignored(cleaned):
                    continue
                line = comment["line"]
                loc = f"{rel_path}:{line}"
                if comment["trailing"]:
                    stmt = _trailing_statement(stmts, line)
                else:
                    stmt = _next_statement(stmts, line)
                if stmt is None:
                    evidence.append(
                        evidence_item(
                            "judgment",
                            loc,
                            f"comment `{cleaned}` has no following executable statement; ignored",
                            reproduce,
                        )
                    )
                    continue
                if RATIONALE_PATTERN.search(cleaned):
                    rationale_comments.append((loc, cleaned, stmt.lineno))
                    evidence.append(
                        evidence_item(
                            "source-location",
                            loc,
                            f"rationale/why comment `{cleaned}` (external-constraint/rationale "
                            f"exception); code intent not dependent on it (next statement line {stmt.lineno})",
                            reproduce,
                        )
                    )
                    continue
                if not WHAT_VERB_PATTERN.search(cleaned):
                    evidence.append(
                        evidence_item(
                            "judgment",
                            loc,
                            f"neutral comment `{cleaned}` does not explain what the code does; ignored",
                            reproduce,
                        )
                    )
                    continue
                dense = _is_dense(stmt)
                opaque = _opaque_context(tree, stmt)
                if dense:
                    observed = (
                        f"what-comment `{cleaned}` above dense inline logic at line "
                        f"{stmt.lineno}; without author/reviewer context it cannot be decided "
                        "whether the special case is an external constraint or unclear code"
                    )
                    evidence.append(evidence_item("source-location", loc, observed, reproduce))
                    ambiguous.append((loc, observed))
                elif opaque:
                    observed = (
                        f"what-comment `{cleaned}` is the only explanation of opaque code "
                        f"at line {stmt.lineno} (opaque function/identifier names); clearer "
                        "naming or structure could express the intent directly"
                    )
                    evidence.append(evidence_item("source-location", loc, observed, reproduce))
                    violations.append((loc, observed))
                else:
                    observed = (
                        f"what-comment `{cleaned}` above otherwise clear code at line "
                        f"{stmt.lineno}; code intent is already evident from names/structure "
                        "(comment is redundant but not compensating)"
                    )
                    evidence.append(evidence_item("judgment", loc, observed, reproduce))
                    redundant_comments.append((loc, observed))

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Checked {total_comments} comment(s) across {files_parsed} parsed file(s): "
                f"{len(rationale_comments)} rationale, {len(redundant_comments)} redundant, "
                f"{len(violations)} violation candidate(s), {len(ambiguous)} ambiguous.",
                reproduce,
            )
        )
        scope = target.scope(
            description=(
                "In-scope hand-written Python source and comments at the pinned revision; "
                "comments are associated with the next executable statement or enclosing "
                "statement for trailing comments."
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
                    f"{len(parse_errors)} in-scope file(s) could not be parsed/tokenized; "
                    "comment/code analysis is incomplete."
                ],
                ambiguous=definition == "insufficient_evidence",
            )

        if not executable_found:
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
                    f"{len(violations)} block(s) depend on an explanatory what-comment "
                    "because the code names/structure are opaque."
                ]
                + (
                    [
                        f"{len(ambiguous)} block(s) additionally need author/reviewer "
                        "context (not used to decide the outcome)."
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
                    f"{len(ambiguous)} comment/code pair(s) cannot be judged without "
                    "author or reviewer context."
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
                "No block depends on an explanatory what-comment; rationale comments "
                "and redundant comments do not violate this criterion."
            ],
        )
