"""Whitelist validators for vulnerability verification.

Only these validators are allowed to run. No arbitrary command execution.
No shell=True, no network access, no arbitrary file writes.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ValidationResult:
    success: bool
    verified: bool  # True if vulnerability is confirmed
    evidence: str
    method: str  # description of verification method


# ── Whitelist of allowed validators ────────────────────────────────
# Populated after function definitions below


def get_available_validators() -> list[str]:
    """Return list of available validator names."""
    return [
        "check_import",
        "check_eval_usage",
        "check_sql_concat",
        "check_shell_command",
        "check_pickle_usage",
        "check_path_traversal",
        "check_hardcoded_secret",
    ]


def run_validator(validator_name: str, file_content: str, vuln_data: dict) -> ValidationResult | None:
    """Run a specific validator against file content and vulnerability data."""
    validators = {
        "check_import": _check_import,
        "check_eval_usage": _check_eval_usage,
        "check_sql_concat": _check_sql_concat,
        "check_shell_command": _check_shell_command,
        "check_pickle_usage": _check_pickle_usage,
        "check_path_traversal": _check_path_traversal,
        "check_hardcoded_secret": _check_hardcoded_secret,
    }
    fn = validators.get(validator_name)
    if fn is None:
        return None
    return fn(file_content, vuln_data)


# ── Individual validators ──────────────────────────────────────────

def _check_import(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check if a dangerous module is imported."""
    vuln_type = vuln_data.get("vuln_type", "")
    dangerous_imports = {
        "command_injection": ["subprocess", "os"],
        "code_injection": ["pickle", "marshal"],
        "sql_injection": [],
        "path_traversal": ["os", "pathlib"],
    }
    imports_needed = dangerous_imports.get(vuln_type, [])
    if not imports_needed:
        return ValidationResult(True, False, "No import check needed for this vuln type", "check_import")

    found = []
    for imp in imports_needed:
        if re.search(rf"^\s*(?:from\s+{re.escape(imp)}\s+import|import\s+{re.escape(imp)})\s*$", file_content, re.MULTILINE):
            found.append(imp)

    if found:
        return ValidationResult(True, True, f"Dangerous imports found: {', '.join(found)}", "check_import")
    return ValidationResult(True, False, f"Required imports not found: {', '.join(imports_needed)}", "check_import")


def _check_eval_usage(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check if eval/exec is used with user-controlled input."""
    matches = list(re.finditer(r'\b(eval|exec)\s*\(', file_content))
    if not matches:
        return ValidationResult(True, False, "No eval/exec calls found", "check_eval_usage")

    evidence_lines = []
    for m in matches:
        line_no = file_content[:m.start()].count('\n') + 1
        evidence_lines.append(f"Line {line_no}: {m.group()}")

    return ValidationResult(
        True, True,
        f"eval/exec usage found: {'; '.join(evidence_lines)}",
        "check_eval_usage",
    )


def _check_sql_concat(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check for string concatenation in SQL queries."""
    sql_patterns = [
        r'(?:execute|cursor\.execute)\s*\(\s*["\'].*?\+',
        r'(?:execute|cursor\.execute)\s*\(\s*f["\']',
        r'(?:execute|cursor\.execute)\s*\(\s*["\'].*?%s',
        r'(?:execute|cursor\.execute)\s*\(\s*["\'].*?\{',
    ]
    matches = []
    for pattern in sql_patterns:
        matches.extend(re.finditer(pattern, file_content))

    if matches:
        evidence_lines = []
        for m in matches:
            line_no = file_content[:m.start()].count('\n') + 1
            evidence_lines.append(f"Line {line_no}: {m.group()[:100]}")
        return ValidationResult(
            True, True,
            f"SQL concatenation found: {'; '.join(evidence_lines)}",
            "check_sql_concat",
        )
    return ValidationResult(True, False, "No SQL concatenation patterns found", "check_sql_concat")


def _check_shell_command(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check for shell command execution with user input."""
    shell_patterns = [
        r'subprocess\.\w+\(.*?shell\s*=\s*True',
        r'os\.system\s*\(',
        r'os\.popen\s*\(',
    ]
    matches = []
    for pattern in shell_patterns:
        matches.extend(re.finditer(pattern, file_content))

    if matches:
        evidence_lines = []
        for m in matches:
            line_no = file_content[:m.start()].count('\n') + 1
            evidence_lines.append(f"Line {line_no}: {m.group()[:100]}")
        return ValidationResult(
            True, True,
            f"Shell command execution found: {'; '.join(evidence_lines)}",
            "check_shell_command",
        )
    return ValidationResult(True, False, "No shell command patterns found", "check_shell_command")


def _check_pickle_usage(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check for unsafe pickle deserialization."""
    pickle_patterns = [
        r'pickle\.loads?\s*\(',
        r'pickle\.Unpickler',
        r'marshal\.loads?\s*\(',
    ]
    matches = []
    for pattern in pickle_patterns:
        matches.extend(re.finditer(pattern, file_content))

    if matches:
        evidence_lines = []
        for m in matches:
            line_no = file_content[:m.start()].count('\n') + 1
            evidence_lines.append(f"Line {line_no}: {m.group()[:100]}")
        return ValidationResult(
            True, True,
            f"Unsafe deserialization found: {'; '.join(evidence_lines)}",
            "check_pickle_usage",
        )
    return ValidationResult(True, False, "No unsafe deserialization patterns found", "check_pickle_usage")


def _check_path_traversal(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check for path traversal vulnerabilities."""
    path_patterns = [
        r'open\s*\(.*?\+',
        r'open\s*\(.*?format',
        r'open\s*\(.*?%',
        r'Path\s*\(.*?\+',
        r'os\.path\.join\s*\(.*?request',
    ]
    matches = []
    for pattern in path_patterns:
        matches.extend(re.finditer(pattern, file_content))

    if matches:
        evidence_lines = []
        for m in matches:
            line_no = file_content[:m.start()].count('\n') + 1
            evidence_lines.append(f"Line {line_no}: {m.group()[:100]}")
        return ValidationResult(
            True, True,
            f"Path traversal risk found: {'; '.join(evidence_lines)}",
            "check_path_traversal",
        )
    return ValidationResult(True, False, "No path traversal patterns found", "check_path_traversal")


def _check_hardcoded_secret(file_content: str, vuln_data: dict) -> ValidationResult:
    """Check for hardcoded secrets/credentials."""
    secret_patterns = [
        r'(?:password|secret|api_key|token)\s*=\s*["\'][^"\']{8,}["\']',
        r'(?:PASSWORD|SECRET|API_KEY|TOKEN)\s*=\s*["\'][^"\']{8,}["\']',
        r'(?:passwd|pwd)\s*=\s*["\'][^"\']{4,}["\']',
    ]
    matches = []
    for pattern in secret_patterns:
        matches.extend(re.finditer(pattern, file_content, re.IGNORECASE))

    if matches:
        evidence_lines = []
        for m in matches:
            line_no = file_content[:m.start()].count('\n') + 1
            # Redact actual values
            redacted = re.sub(r'["\'][^"\']+["\']', '"***REDACTED***"', m.group())
            evidence_lines.append(f"Line {line_no}: {redacted}")
        return ValidationResult(
            True, True,
            f"Hardcoded secrets found: {'; '.join(evidence_lines)}",
            "check_hardcoded_secret",
        )
    return ValidationResult(True, False, "No hardcoded secrets found", "check_hardcoded_secret")
