"""Code Auditor Agent - uses keyword/AST candidates to identify potential vulnerabilities."""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..code_scanner import scan_python_files, find_candidates, build_context, extract_file_content
from ..deepseek_client import DeepSeekClient, DeepSeekError
from .base import BaseAgent


class AuditCandidate(BaseModel):
    file_path: str
    line_number: int
    function_name: str
    code_snippet: str
    potential_issue: str
    severity: str  # critical, high, medium, low, info


class AuditResult(BaseModel):
    candidates: list[AuditCandidate]
    summary: str


class CodeAuditor(BaseAgent):
    agent_name = "code_auditor"

    async def execute(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        # Use candidates from environment scan or re-scan
        files = scan_python_files(project_dir)
        candidates = find_candidates(files)
        self._log(db, project_id, "INFO", f"Analyzing {len(candidates)} candidates from {len(files)} files")

        candidate_context = build_context(candidates, max_chars=4000)

        prompt = f"""Analyze these code candidates for security vulnerabilities. Return a JSON object with "candidates" array and "summary" string.

Candidates ({len(candidates)} total):
{candidate_context}

Each candidate in the array should have: file_path, line_number, function_name, code_snippet, potential_issue, severity (critical/high/medium/low/info).

Only include real security issues, skip false positives. Return valid JSON only."""

        messages = [
            {"role": "system", "content": "You are a security code auditor. Analyze code candidates for real vulnerabilities. Return only valid JSON."},
            {"role": "user", "content": prompt},
        ]

        try:
            result, tokens, duration = await self.client.chat_json(messages, AuditResult)
            self._log(db, project_id, "INFO", f"Audit complete: {len(result.candidates)} issues found ({duration:.0f}ms)")
        except Exception as e:
            self._log(db, project_id, "ERROR", f"Audit failed: {str(e)[:200]}")
            return {
                "success": False,
                "error": str(e),
                "audit_candidates": [],
                "summary": f"Audit failed: {str(e)[:100]}",
                "candidates_analyzed": len(candidates),
                "issues_found": 0,
            }

        # Store candidates in context for vulnerability analyst
        return {
            "success": True,
            "audit_candidates": [c.model_dump() for c in result.candidates],
            "summary": result.summary,
            "candidates_analyzed": len(candidates),
            "issues_found": len(result.candidates),
        }
