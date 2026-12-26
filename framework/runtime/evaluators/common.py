"""Shared stdlib AST/source helpers for candidate evaluators."""

import ast
import copy
import io
import tokenize


def parse_python(path):
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"cannot read file: {exc}"
    try:
        return ast.parse(source, filename=str(path)), None
    except SyntaxError as exc:
        return None, f"syntax error at line {exc.lineno}: {exc.msg}"


def iter_functions(tree):
    funcs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    funcs.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0), n.name))
    return funcs


def _child_statement_lists(stmt):
    lists = []
    for field in ("body", "orelse", "finalbody"):
        child = getattr(stmt, field, None)
        if isinstance(child, list) and child and isinstance(child[0], ast.stmt):
            lists.append(child)
    handlers = getattr(stmt, "handlers", None)
    if handlers:
        for handler in handlers:
            lists.append(handler.body)
    if isinstance(stmt, ast.Match):
        for case in stmt.cases:
            lists.append(case.body)
    return lists


def statement_count(body):
    """Count AST statement nodes in a body, excluding nested def/class bodies."""
    total = 0
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        total += 1
        for child_body in _child_statement_lists(stmt):
            total += statement_count(child_body)
    return total


COMPOUND_NODES = tuple(
    node
    for node in [
        getattr(ast, "If", None),
        getattr(ast, "For", None),
        getattr(ast, "AsyncFor", None),
        getattr(ast, "While", None),
        getattr(ast, "Try", None),
        getattr(ast, "TryStar", None),
        getattr(ast, "With", None),
        getattr(ast, "AsyncWith", None),
        getattr(ast, "Match", None),
    ]
    if node is not None
)


def max_nesting_depth(func_node):
    """Maximum nested control-flow depth; flat function body has depth 0."""

    def walk_body(body, depth):
        deepest = depth
        for stmt in body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(stmt, COMPOUND_NODES):
                child_depth = depth + 1
                if child_depth > deepest:
                    deepest = child_depth
                for child_body in _child_statement_lists(stmt):
                    found = walk_body(child_body, child_depth)
                    if found > deepest:
                        deepest = found
        return deepest

    return walk_body(func_node.body, 0)


def location(rel_path, node):
    lineno = getattr(node, "lineno", 0)
    end = getattr(node, "end_lineno", None) or lineno
    if end != lineno:
        return f"{rel_path}:{lineno}-{end}"
    return f"{rel_path}:{lineno}"


class _ShapeNormalizer(ast.NodeTransformer):
    def visit_Name(self, node):
        node.id = "$NAME"
        return node

    def visit_Constant(self, node):
        node.value = "$CONST"
        node.kind = None
        return node


def normalized_stmt_shape(stmt):
    clone = copy.deepcopy(stmt)
    clone = _ShapeNormalizer().visit(clone)
    ast.fix_missing_locations(clone)
    return ast.dump(clone, include_attributes=False)


def extract_comments(path):
    """Return (comments, error). Each comment has line, col, text, trailing."""
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [], f"cannot read file: {exc}"
    lines = source.splitlines()
    comments = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                lineno = tok.start[0]
                col = tok.start[1]
                line_text = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
                trailing = bool(line_text[:col].strip())
                comments.append(
                    {
                        "line": lineno,
                        "col": col,
                        "text": tok.string,
                        "trailing": trailing,
                    }
                )
    except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
        return [], f"tokenization error: {exc}"
    comments.sort(key=lambda c: (c["line"], c["col"]))
    return comments, None


def reproduce_command(manifest, target):
    return (
        "python3 framework/tools/fitness.py run "
        f"--evaluator {manifest['id']} --target {target} "
        "--revision <pinned-revision>"
    )
