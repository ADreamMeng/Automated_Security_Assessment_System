"""Attack Path Analyst Agent - generates attack paths using only verified vulnerabilities."""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...models import AttackPath, AttackPathItem, Vulnerability
from ..deepseek_client import DeepSeekClient
from .base import BaseAgent


class AttackPathStep(BaseModel):
    vuln_id: int  # must reference a verified vulnerability
    description: str


class AttackPathDraft(BaseModel):
    path_name: str
    description: str
    risk_score: float  # 0.0 - 10.0
    steps: list[AttackPathStep]


class AttackPathReport(BaseModel):
    paths: list[AttackPathDraft]


class AttackPathAnalyst(BaseAgent):
    agent_name = "attack_path_analyst"

    async def execute(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        # Get ONLY verified vulnerabilities
        verified_vulns = db.query(Vulnerability).filter(
            Vulnerability.project_id == project_id,
            Vulnerability.verify_status == "verified",
        ).all()

        if not verified_vulns:
            self._log(db, project_id, "INFO", "No verified vulnerabilities for attack paths")
            self._chat(db, project_id, "system", "ℹ️ 没有已验证漏洞，无法生成攻击路径")
            return {"success": True, "paths_created": 0}

        self._log(db, project_id, "INFO", f"Generating attack paths from {len(verified_vulns)} verified vulns")

        # Build vuln list for LLM
        vuln_list = []
        for v in verified_vulns:
            vuln_list.append(
                f"\n--- Vuln ID: {v.id} ---\n"
                f"Title: {v.title}\n"
                f"Type: {v.vuln_type}\n"
                f"Risk: {v.risk_level}\n"
                f"File: {v.file_path}\n"
                f"Line: {v.line_number}\n"
                f"Description: {v.description}\n"
                f"Impact: {v.impact_text}\n"
            )

        prompt = f"""You are an attack path analyst. Generate realistic attack paths using ONLY verified vulnerabilities.

Verified vulnerabilities ({len(verified_vulns)} total):
{"".join(vuln_list)}

Create attack paths that chain multiple vulnerabilities together. Each path must:
- Reference real vulnerability IDs from the list above
- Be ordered by execution sequence
- Have a realistic risk score (0-10)
- Describe how an attacker would chain these vulns

Return a JSON object with "paths" array. Each path has:
- path_name: descriptive name
- description: overall attack description
- risk_score: 0.0-10.0
- steps: array of {{vuln_id: int, description: string}}

IMPORTANT: vuln_id MUST reference a real verified vulnerability ID from the list.
Return ONLY valid JSON."""

        messages = [
            {"role": "system", "content": "You are an attack path analyst. Generate attack paths from verified vulnerabilities. Return only valid JSON."},
            {"role": "user", "content": prompt},
        ]

        result, tokens, duration = await self.client.chat_json(messages, AttackPathReport)

        # Save attack paths with validation
        paths_created = 0
        verified_ids = {v.id for v in verified_vulns}

        for path_draft in result.paths:
            if stop_event.is_set():
                break

            # Validate all vuln_ids reference real verified vulns
            valid_steps = []
            for step in path_draft.steps:
                if step.vuln_id in verified_ids:
                    valid_steps.append(step)
                else:
                    self._log(db, project_id, "WARNING",
                              f"Attack path references non-verified vuln {step.vuln_id}, skipping step")

            if not valid_steps:
                self._log(db, project_id, "WARNING", f"Attack path '{path_draft.path_name}' has no valid steps, skipping")
                continue

            # Create attack path
            ap = AttackPath(
                project_id=project_id,
                path_name=path_draft.path_name,
                description=path_draft.description,
                risk_score=min(max(path_draft.risk_score, 0.0), 10.0),
            )
            db.add(ap)
            db.flush()

            # Create ordered steps
            for i, step in enumerate(valid_steps, 1):
                db.add(AttackPathItem(
                    attack_path_id=ap.id,
                    vuln_id=step.vuln_id,
                    step_order=i,
                    description=step.description,
                ))

            db.commit()
            paths_created += 1

        self._chat(db, project_id, "system", f"🗺️ 生成 {paths_created} 条攻击路径")
        self._log(db, project_id, "INFO", f"Created {paths_created} attack paths ({duration:.0f}ms)")

        return {
            "success": True,
            "paths_created": paths_created,
            "verified_vulns_used": len(verified_vulns),
        }
