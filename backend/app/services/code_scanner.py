"""Python file traversal, ignore rules, candidate filtering, and context extraction."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

# Demo limits per spec 06
MAX_PYTHON_FILES = 100
MAX_SOURCE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CANDIDATES = 20
MAX_VULNS = 15
MAX_FILE_READ_BYTES = 100 * 1024  # 100 KB per file

# Directories to always ignore
IGNORED_DIRS = frozenset({
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", ".tox", "env", "build",
    "dist", ".eggs", "*.egg-info",
})

# Keywords that indicate potentially dangerous calls
DANGEROUS_KEYWORDS = [
    "execute", "eval", "exec", "pickle", "loads", "dumps",
    "subprocess", "os.system", "os.popen", "shell",
    "format", "cursor.execute", "raw", "mark_safe",
    "input", "open", "render_template_string",
]

# AST node types that indicate dangerous patterns
DANGEROUS_CALL_NAMES = {
    "eval", "exec", "compile", "__import__",
    "getattr", "setattr", "delattr",
    "subprocess.call", "subprocess.run", "subprocess.Popen",
    "os.system", "os.popen", "os.exec",
    "pickle.loads", "pickle.load",
    "yaml.load", "yaml.unsafe_load",
    "marshal.loads", "marshal.load",
}


@dataclass
class SourceFile:
    path: str  # relative to project root
    content: str
    size: int


@dataclass
class Candidate:
    file_path: str
    line_number: int
    function_name: str
    code_snippet: str
    reason: str
    full_function: str  # the enclosing function source


def scan_python_files(project_dir: str) -> list[SourceFile]:
    """Traverse project directory, return all .py files respecting ignore rules."""
    root = Path(project_dir)
    files: list[SourceFile] = []
    total_bytes = 0

    for py_file in sorted(root.rglob("*.py")):
        # Check if any parent is in ignored dirs
        rel = py_file.relative_to(root)
        parts = rel.parts
        if any(part in IGNORED_DIRS or part.endswith(".egg-info") for part in parts[:-1]):
            continue
        if py_file.name.startswith("."):
            continue

        try:
            content = py_file.read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError):
            continue

        size = len(content.encode("utf-8"))
        if total_bytes + size > MAX_SOURCE_BYTES:
            break
        if len(files) >= MAX_PYTHON_FILES:
            break

        total_bytes += size
        files.append(SourceFile(
            path=str(rel),
            content=content,
            size=size,
        ))

    return files


def find_candidates(files: list[SourceFile]) -> list[Candidate]:
    """Find potentially dangerous code patterns using keyword scan + AST analysis."""
    candidates: list[Candidate] = []

    for sf in files:
        # Keyword-based scan
        lines = sf.content.splitlines()
        for i, line in enumerate(lines, 1):
            for kw in DANGEROUS_KEYWORDS:
                if kw in line.lower():
                    candidates.append(Candidate(
                        file_path=sf.path,
                        line_number=i,
                        function_name="<module>",
                        code_snippet=line.strip(),
                        reason=f"keyword match: {kw}",
                        full_function=line.strip(),
                    ))
                    break
            if len(candidates) >= MAX_CANDIDATES:
                return candidates

        # AST-based scan
        try:
            tree = ast.parse(sf.content, filename=sf.path)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                call_name = _get_call_name(node)
                if call_name in DANGEROUS_CALL_NAMES:
                    # Find enclosing function
                    func_name = _find_enclosing_function(tree, node.lineno)
                    snippet = _extract_snippet(sf.content, node.lineno, context_lines=3)
                    full_func = _extract_full_function(sf.content, tree, node.lineno)

                    candidates.append(Candidate(
                        file_path=sf.path,
                        line_number=node.lineno,
                        function_name=func_name,
                        code_snippet=snippet,
                        reason=f"AST match: {call_name}()",
                        full_function=full_func,
                    ))
                    if len(candidates) >= MAX_CANDIDATES:
                        return candidates

    return candidates


def build_context(candidates: list[Candidate], max_chars: int = 30000) -> str:
    """Build a context string from candidates, respecting size limits."""
    parts = []
    current_len = 0

    for c in candidates:
        entry = (
            f"\n--- File: {c.file_path}, Line: {c.line_number}, "
            f"Function: {c.function_name} ---\n"
            f"Reason: {c.reason}\n"
            f"```python\n{c.full_function}\n```\n"
        )
        entry_len = len(entry)
        if current_len + entry_len > max_chars:
            break
        parts.append(entry)
        current_len += entry_len

    return "".join(parts)


def extract_file_content(project_dir: str, file_path: str) -> str | None:
    """Read a specific file from the project, with size limit."""
    full_path = Path(project_dir) / file_path
    try:
        resolved = full_path.resolve()
        project_resolved = Path(project_dir).resolve()
        if not str(resolved).startswith(str(project_resolved)):
            return None
        content = full_path.read_text(encoding="utf-8", errors="replace")
        if len(content.encode("utf-8")) > MAX_FILE_READ_BYTES:
            content = content[:MAX_FILE_READ_BYTES]
        return content
    except (OSError, PermissionError):
        return None


# ── internal helpers ────────────────────────────────────────────────

def _get_call_name(node: ast.Call) -> str:
    """Extract the full dotted name of a call (e.g. 'subprocess.run')."""
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        parts = []
        current = node.func
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        return ".".join(reversed(parts))
    return ""


def _find_enclosing_function(tree: ast.Module, target_line: int) -> str:
    """Find the function or class containing the target line."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if hasattr(node, "end_lineno") and node.lineno <= target_line <= (node.end_lineno or node.lineno):
                return node.name
        if isinstance(node, ast.ClassDef):
            if hasattr(node, "end_lineno") and node.lineno <= target_line <= (node.end_lineno or node.lineno):
                return f"{node.name}.*"
    return "<module>"


def _extract_snippet(content: str, line_number: int, context_lines: int = 3) -> str:
    """Extract a few lines around the target line."""
    lines = content.splitlines()
    start = max(0, line_number - context_lines - 1)
    end = min(len(lines), line_number + context_lines)
    snippet_lines = []
    for i in range(start, end):
        marker = ">>>" if i == line_number - 1 else "   "
        snippet_lines.append(f"{marker} {i + 1:4d} | {lines[i]}")
    return "\n".join(snippet_lines)


def _extract_full_function(content: str, tree: ast.Module, target_line: int) -> str:
    """Extract the full source of the enclosing function."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if hasattr(node, "end_lineno") and node.lineno <= target_line <= (node.end_lineno or node.lineno):
                lines = content.splitlines()
                start = max(0, node.lineno - 1)
                end = node.end_lineno or node.lineno
                return "\n".join(lines[start:end])
    # Fallback: return a window around the line
    return _extract_snippet(content, target_line, context_lines=10)
