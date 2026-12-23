"""Static Python AST security guard enforcing module and builtin call whitelists."""

import ast

ALLOWED_TOP_LEVEL_MODULES: frozenset[str] = frozenset(
    {
        "drawsvg",
        "svgwrite",
        "math",
        "cmath",
        "random",
        "json",
        "colorsys",
        "itertools",
        "functools",
        "dataclasses",
        "typing",
        "pathlib",
    }
)

FORBIDDEN_CALL_NAMES: frozenset[str] = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "__import__",
        "globals",
        "locals",
        "vars",
        "getattr",
        "setattr",
        "delattr",
        "breakpoint",
        "input",
    }
)


class ASTSecurityViolationError(ValueError):
    """Raised when generated Python code violates sandbox static audit rules."""


def audit_python_code(source_code: str) -> None:
    """Parse and inspect Python AST, raising ASTSecurityViolationError on unsafe constructs."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        raise ASTSecurityViolationError(f"Python syntax error: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod not in ALLOWED_TOP_LEVEL_MODULES:
                    raise ASTSecurityViolationError(f"Disallowed import module: '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod not in ALLOWED_TOP_LEVEL_MODULES:
                raise ASTSecurityViolationError(f"Disallowed import-from module: '{node.module}'")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALL_NAMES:
                raise ASTSecurityViolationError(f"Forbidden builtin call: '{node.func.id}()'")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ASTSecurityViolationError(f"Access to dunder attribute '{node.attr}' is blocked")
