"""Report Writer Agent - generates structured Markdown report from database facts."""

from __future__ import annotations

import asyncio
import html
import datetime as _dt
from typing import Any

from sqlalchemy.orm import Session

from ...core.websocket_manager import safe_broadcast
from ...models import AttackPath, Project, Report, Vulnerability, WorkerTask
from .base import BaseAgent


class ReportWriter(BaseAgent):
    agent_name = "report_writer"

    async def execute(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        # Gather all facts from database
        vulns = db.query(Vulnerability).filter(
            Vulnerability.project_id == project_id,
        ).all()
        verified_vulns = [v for v in vulns if v.verify_status == "verified"]
        rejected_vulns = [v for v in vulns if v.verify_status == "rejected"]
        pending_vulns = [v for v in vulns if v.verify_status == "pending"]

        attack_paths = db.query(AttackPath).filter(
            AttackPath.project_id == project_id,
        ).all()

        # Gather stage statuses
        from ...models import RuntimeStage
        stages = db.query(RuntimeStage).filter(
            RuntimeStage.project_id == project_id,
        ).all()
        stage_summary = "\n".join(
            f"| {s.stage_name} | {s.status} |" for s in stages
        )

        # Worker task summary
        workers = db.query(WorkerTask).filter(
            WorkerTask.project_id == project_id,
        ).all()

        project = db.query(Project).filter(Project.id == project_id).first()
        generated_at = _dt.datetime.now(_dt.timezone.utc)
        content_md = _build_report(
            project=project,
            generated_at=generated_at,
            vulns=vulns,
            verified_vulns=verified_vulns,
            rejected_vulns=rejected_vulns,
            pending_vulns=pending_vulns,
            attack_paths=attack_paths,
            stage_summary=stage_summary,
        )

        # Generate safe HTML preview: escape Markdown and wrap in <pre>
        content_html = f"<pre>{html.escape(content_md)}</pre>"

        # Save or update report (one per project, replace on re-run)
        existing = db.query(Report).filter(Report.project_id == project_id).first()
        if existing:
            existing.content_md = content_md
            existing.content_html = content_html
        else:
            db.add(Report(project_id=project_id, content_md=content_md, content_html=content_html))
        db.commit()

        self._chat(db, project_id, "system", "📄 安全评估报告已生成")
        self._log(db, project_id, "INFO", f"Report generated ({len(content_md)} chars)")
        await safe_broadcast(project_id, "report_ready", {
            "project_id": project_id,
            "chars": len(content_md),
        })

        return {
            "success": True,
            "report_length": len(content_md),
            "verified_vulns": len(verified_vulns),
            "attack_paths": len(attack_paths),
        }


def _build_report(
    *,
    project: Project | None,
    generated_at: _dt.datetime,
    vulns: list[Vulnerability],
    verified_vulns: list[Vulnerability],
    rejected_vulns: list[Vulnerability],
    pending_vulns: list[Vulnerability],
    attack_paths: list[AttackPath],
    stage_summary: str,
) -> str:
    risk_counts = {
        level: sum(1 for vuln in verified_vulns if vuln.risk_level == level)
        for level in ("critical", "high", "medium", "low", "info")
    }
    project_name = project.project_name if project else "Unknown"
    project_status = project.status if project else "unknown"
    return f"""# 安全评估报告

## 项目信息

- 项目 ID：{project.id if project else "-"}
- 项目名称：{project_name}
- 项目状态：{project_status}
- 生成时间：{generated_at.isoformat()}

## 执行摘要

- 数据库漏洞总数：{len(vulns)}
- 已验证：{len(verified_vulns)}
- 已拒绝：{len(rejected_vulns)}
- 待验证：{len(pending_vulns)}
- 攻击路径：{len(attack_paths)}

## 风险概览（已验证漏洞）

| 严重程度 | 数量 |
| --- | ---: |
| critical | {risk_counts["critical"]} |
| high | {risk_counts["high"]} |
| medium | {risk_counts["medium"]} |
| low | {risk_counts["low"]} |
| info | {risk_counts["info"]} |

## 阶段结果

| 阶段 | 状态 |
| --- | --- |
{stage_summary or "| 无阶段记录 | - |"}

## 已验证漏洞

{_format_vulns(verified_vulns)}

## 攻击路径

{_format_paths(attack_paths)}

## 附录：已拒绝漏洞

{_format_vulns(rejected_vulns)}

## 附录：待验证漏洞

{_format_vulns(pending_vulns)}
"""


def _format_vulns(vulns: list) -> str:
    if not vulns:
        return "无"
    parts = []
    for v in vulns:
        parts.append(
            f"- **{v.title}** ({v.risk_level})\n"
            f"  文件：{v.file_path}，行号：{v.line_number}\n"
            f"  类型：{v.vuln_type}\n"
            f"  描述：{v.description}\n"
            f"  影响：{v.impact_text}\n"
            f"  修复建议：{v.remediation_text or '未提供'}\n"
        )
    return "\n".join(parts)


def _format_paths(paths: list) -> str:
    if not paths:
        return "None"
    parts = []
    for p in paths:
        items = sorted(p.items, key=lambda x: x.step_order) if p.items else []
        steps = "\n".join(f"  {i.step_order}. {i.description}" for i in items)
        parts.append(
            f"- **{p.path_name}** (Risk: {p.risk_score})\n"
            f"  {p.description}\n"
            f"  Steps:\n{steps}\n"
        )
    return "\n".join(parts)
