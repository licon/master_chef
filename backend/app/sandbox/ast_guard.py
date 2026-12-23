"""Static Python AST security guard enforcing module, builtin, method, and path whitelists."""

import ast
from pathlib import PurePosixPath, PureWindowsPath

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
        "memoryview",
        "exit",
        "quit",
        "help",
        "dir",
    }
)

FORBIDDEN_PATH_METHODS: frozenset[str] = frozenset(
    {
        "unlink",
        "rmdir",
        "chmod",
        "lchmod",
        "chown",
        "symlink_to",
        "hardlink_to",
        "rename",
        "replace",
        "glob",
        "rglob",
        "iterdir",
        "expanduser",
        "readlink",
    }
)

PATH_SENSITIVE_CALLS: frozenset[str] = frozenset(
    {
        "open",
        "Path",
        "PurePath",
        "PosixPath",
        "PurePosixPath",
    }
)

PATH_SENSITIVE_METHODS: frozenset[str] = frozenset(
    {
        "save_svg",
        "save_png",
    }
)


class ASTSecurityViolationError(ValueError):
    """Raised when generated Python code violates sandbox static audit rules."""


def _validate_literal_relative_path(raw_value: str, context: str) -> None:
    """Ensure a static path literal stays strictly relative to the sandbox working directory."""
    stripped = raw_value.strip()
    if not stripped:
        return
    if stripped.startswith(("/", "~", "\\")) or (len(stripped) >= 2 and stripped[1] == ":"):
        raise ASTSecurityViolationError(
            f"Absolute or home path '{raw_value}' is forbidden in {context}; "
            "use relative filenames like 'scene.svg' or 'timeline.json'"
        )
    posix_parts = PurePosixPath(stripped).parts
    win_parts = PureWindowsPath(stripped).parts
    if ".." in posix_parts or ".." in win_parts:
        raise ASTSecurityViolationError(
            f"Parent directory traversal ('..') in '{raw_value}' is forbidden in {context}"
        )


def _inspect_call_node(node: ast.Call) -> None:
    """Inspect function and method calls for forbidden builtins, methods, and unsafe paths."""
    if isinstance(node.func, ast.Name):
        func_name = node.func.id
        if func_name in FORBIDDEN_CALL_NAMES:
            raise ASTSecurityViolationError(f"Forbidden builtin call: '{func_name}()'")
        if func_name in PATH_SENSITIVE_CALLS and node.args:
            first_arg = node.args[0]
            if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                _validate_literal_relative_path(first_arg.value, f"{func_name}()")
    elif isinstance(node.func, ast.Attribute):
        method_name = node.func.attr
        if method_name in FORBIDDEN_PATH_METHODS:
            raise ASTSecurityViolationError(f"Forbidden filesystem method call: '.{method_name}()'")
        if method_name == "save_png":
            raise ASTSecurityViolationError(
                "Bitmap export '.save_png()' is forbidden; use '.save_svg(\"scene.svg\")'"
            )
        if method_name in PATH_SENSITIVE_METHODS and node.args:
            first_arg = node.args[0]
            if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                _validate_literal_relative_path(first_arg.value, f".{method_name}()")


def audit_python_code(source_code: str) -> None:
    """Parse and inspect Python AST, raising ASTSecurityViolationError on unsafe constructs."""
    if not source_code or not source_code.strip():
        raise ASTSecurityViolationError("Generated Python script is empty")

    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        raise ASTSecurityViolationError(f"Python syntax error: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod not in ALLOWED_TOP_LEVEL_MODULES:
                    raise ASTSecurityViolationError(
                        f"Disallowed import module: '{alias.name}'. "
                        f"Allowed modules: {sorted(ALLOWED_TOP_LEVEL_MODULES)}"
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                raise ASTSecurityViolationError("Relative imports are forbidden in sandbox scripts")
            root_mod = (node.module or "").split(".")[0]
            if root_mod not in ALLOWED_TOP_LEVEL_MODULES:
                raise ASTSecurityViolationError(
                    f"Disallowed import-from module: '{node.module}'. "
                    f"Allowed modules: {sorted(ALLOWED_TOP_LEVEL_MODULES)}"
                )
        elif isinstance(node, ast.Call):
            _inspect_call_node(node)
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ASTSecurityViolationError(f"Access to dunder attribute '{node.attr}' is blocked")
