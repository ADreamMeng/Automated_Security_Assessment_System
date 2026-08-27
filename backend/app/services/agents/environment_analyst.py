"""Environment Analyst Agent - scans source code to identify Python files, entry points, dependencies."""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..code_scanner import scan_python_files, find_candidates, build_context
from ..deepseek_client import DeepSeekClient, DeepSeekError
from .base import BaseAgent


class EnvironmentSummary(BaseModel):
    total_files: int
    total_lines: int
    entry_points: list[str]
    dependencies: list[str]
    summary: str
    risk_indicators: list[str]


class EnvironmentAnalyst(BaseAgent):
    agent_name = "environment_analyst"

    async def execute(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        # Scan files
        files = scan_python_files(project_dir)
        self._log(db, project_id, "INFO", f"Found {len(files)} Python files")

        total_lines = sum(f.content.count("\n") + 1 for f in files)

        # Build context for LLM
        file_list = "\n".join(f"- {f.path} ({f.size} bytes)" for f in files[:50])
        candidates = find_candidates(files)
        candidate_context = build_context(candidates, max_chars=10000)

        prompt = f"""Analyze this Python project and return a JSON object with:
- total_files: number of Python files
- total_lines: approximate total lines of code
- entry_points: list of likely entry points (main scripts, app factories)
- dependencies: list of detected third-party dependencies
- summary: 2-3 sentence project summary
- risk_indicators: list of concerning patterns found

Project files ({len(files)} total):
{file_list}

Potentially dangerous patterns found ({len(candidates)} candidates):
{candidate_context[:5000]}

Return ONLY valid JSON matching the schema."""

        messages = [
            {"role": "system", "content": "You are a security code analyst. Analyze the project structure and identify risks. Return only valid JSON."},
            {"role": "user", "content": prompt},
        ]

        result, tokens, duration = await self.client.chat_json(messages, EnvironmentSummary)
        self._log(db, project_id, "INFO", f"LLM analysis complete ({duration:.0f}ms, {tokens.total_tokens} tokens)")

        # Store results in context for downstream agents
        return {
            "success": True,
            "environment": result.model_dump(),
            "files_count": len(files),
            "candidates_count": len(candidates),
            "file_paths": [f.path for f in files],
        }
