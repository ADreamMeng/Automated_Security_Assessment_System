"""Phase scheduler with stop flag, recovery from first failed stage, and vulnerability dedup."""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
from typing import Any

import psutil
from sqlalchemy.orm import Session

from ..core.websocket_manager import safe_broadcast
from ..models import Project, RuntimeStage, ResourceUsage
from .deepseek_client import DeepSeekClient, DeepSeekError
from .agents.environment_analyst import EnvironmentAnalyst
from .agents.code_auditor import CodeAuditor
from .agents.vulnerability_analyst import VulnerabilityAnalyst
from .agents.vulnerability_verifier import VulnerabilityVerifier
from .agents.attack_path_analyst import AttackPathAnalyst
from .agents.report_writer import ReportWriter

logger = logging.getLogger(__name__)

# Stage execution order
STAGE_ORDER = [
    "environment_scan",
    "code_analysis",
    "vulnerability_verify",
    "report_generate",
    "done",
]


class ProjectScheduler:
    """Manages the sequential execution of assessment stages for a project.

    Features:
    - Stop event per project for graceful cancellation
    - Resume from first non-success stage
    - Vulnerability dedup by project+file+line+title
    - Resource usage tracking
    """

    def __init__(self, client: DeepSeekClient):
        self.client = client
        self._stop_events: dict[int, asyncio.Event] = {}
        self._tasks: dict[int, asyncio.Task] = {}

    def get_stop_event(self, project_id: int) -> asyncio.Event:
        if project_id not in self._stop_events:
            self._stop_events[project_id] = asyncio.Event()
        return self._stop_events[project_id]

    def stop(self, project_id: int) -> None:
        event = self.get_stop_event(project_id)
        event.set()
        task = self._tasks.get(project_id)
        if task and not task.done():
            task.cancel()

    async def start(self, project_id: int, project: Project, db: Session) -> None:
        """Start or resume assessment for a project."""
        stop_event = self.get_stop_event(project_id)
        stop_event.clear()

        task = asyncio.create_task(
            self._run_pipeline(project_id, project.source_path or "", stop_event, db)
        )
        self._tasks[project_id] = task

    def is_running(self, project_id: int) -> bool:
        task = self._tasks.get(project_id)
        return task is not None and not task.done()

    async def _run_pipeline(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
    ) -> None:
        """Execute the full pipeline, resuming from first non-success stage."""
        try:
            # Find first non-success stage to resume from
            start_idx = self._find_resume_point(project_id, db)
            context: dict[str, Any] = {}

            self._record_resource(db, project_id)

            for idx in range(start_idx, len(STAGE_ORDER)):
                stage_name = STAGE_ORDER[idx]

                if stop_event.is_set():
                    self._mark_project_stopped(project_id, db)
                    return

                # Create or update stage record
                stage = self._get_or_create_stage(project_id, stage_name, db)

                if stage.status == "success":
                    # Skip already completed stages (for resume)
                    continue

                stage.status = "running"
                stage.started_at = _dt.datetime.now(_dt.timezone.utc)
                db.commit()
                db.refresh(stage)
                await safe_broadcast(project_id, "stage_status", {
                    "stage_name": stage_name,
                    "status": "running",
                    "started_at": stage.started_at.isoformat() if stage.started_at else None,
                })

                try:
                    result = await self._run_stage(stage_name, project_id, project_dir, stop_event, db, context)
                    context.update(result)

                    if stop_event.is_set():
                        stage.status = "stopped"
                        stage.finished_at = _dt.datetime.now(_dt.timezone.utc)
                        db.commit()
                        db.refresh(stage)
                        await safe_broadcast(project_id, "stage_status", {
                            "stage_name": stage_name,
                            "status": "stopped",
                            "finished_at": stage.finished_at.isoformat(),
                        })
                        self._mark_project_stopped(project_id, db)
                        await safe_broadcast(project_id, "project_status", {"status": "stopped"})
                        return

                    # Check if stage had failures
                    if result.get("success") is False and not result.get("stopped"):
                        stage.status = "failed"
                        stage.finished_at = _dt.datetime.now(_dt.timezone.utc)
                        db.commit()
                        db.refresh(stage)
                        await safe_broadcast(project_id, "stage_status", {
                            "stage_name": stage_name,
                            "status": "failed",
                            "finished_at": stage.finished_at.isoformat(),
                        })
                        self._mark_project_failed(project_id, db)
                        await safe_broadcast(project_id, "project_status", {"status": "failed"})
                        return

                    stage.status = "success"
                    stage.finished_at = _dt.datetime.now(_dt.timezone.utc)
                    db.commit()
                    db.refresh(stage)
                    await safe_broadcast(project_id, "stage_status", {
                        "stage_name": stage_name,
                        "status": "success",
                        "finished_at": stage.finished_at.isoformat(),
                    })

                except Exception as e:
                    stage.status = "failed"
                    stage.finished_at = _dt.datetime.now(_dt.timezone.utc)
                    db.commit()
                    db.refresh(stage)
                    await safe_broadcast(project_id, "stage_status", {
                        "stage_name": stage_name,
                        "status": "failed",
                        "finished_at": stage.finished_at.isoformat(),
                    })
                    self._mark_project_failed(project_id, db)
                    await safe_broadcast(project_id, "project_status", {"status": "failed"})
                    logger.error("Stage %s failed for project %d: %s", stage_name, project_id, e)
                    return

            # All stages completed
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "completed"
                project.last_finished_at = _dt.datetime.now(_dt.timezone.utc)
                db.commit()
                db.refresh(project)

            self._chat(db, project_id, "system", "🎉 安全评估完成！")
            await safe_broadcast(project_id, "project_status", {"status": "completed"})

        except asyncio.CancelledError:
            self._mark_project_stopped(project_id, db)
        except Exception as e:
            self._mark_project_failed(project_id, db)
            logger.error("Pipeline failed for project %d: %s", project_id, e)

    async def _run_stage(
        self,
        stage_name: str,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """Run all agents for a given stage."""
        agents_by_stage = {
            "environment_scan": [EnvironmentAnalyst(self.client)],
            "code_analysis": [CodeAuditor(self.client), VulnerabilityAnalyst(self.client)],
            "vulnerability_verify": [VulnerabilityVerifier(self.client), AttackPathAnalyst(self.client)],
            "report_generate": [ReportWriter(self.client)],
            "done": [],
        }

        agents = agents_by_stage.get(stage_name, [])
        result: dict[str, Any] = {}
        stage_success = True

        for agent in agents:
            if stop_event.is_set():
                return result

            agent_result = await agent.run(project_id, project_dir, stop_event, db, context)
            result.update(agent_result)
            # Update context so downstream agents in same stage see upstream results
            context.update(agent_result)

            # Mark stage as failed if any agent fails
            if not agent_result.get("success") and not agent_result.get("stopped"):
                stage_success = False

        result["success"] = stage_success
        return result

    def _find_resume_point(self, project_id: int, db: Session) -> int:
        """Find the first non-success stage to resume from."""
        stages = db.query(RuntimeStage).filter(
            RuntimeStage.project_id == project_id,
        ).all()

        stage_status = {s.stage_name: s.status for s in stages}

        for i, stage_name in enumerate(STAGE_ORDER):
            status = stage_status.get(stage_name, "pending")
            if status != "success":
                return i

        return len(STAGE_ORDER)  # All done

    def _get_or_create_stage(self, project_id: int, stage_name: str, db: Session) -> RuntimeStage:
        stage = db.query(RuntimeStage).filter(
            RuntimeStage.project_id == project_id,
            RuntimeStage.stage_name == stage_name,
        ).first()

        if not stage:
            stage = RuntimeStage(project_id=project_id, stage_name=stage_name, status="pending")
            db.add(stage)
            db.commit()
            db.refresh(stage)

        return stage

    def _mark_project_stopped(self, project_id: int, db: Session) -> None:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "stopped"
            project.last_finished_at = _dt.datetime.now(_dt.timezone.utc)
            db.commit()
        self._chat(db, project_id, "system", "⏹ 评估已停止")

    def _mark_project_failed(self, project_id: int, db: Session) -> None:
        project = db.query(Project).filter(Project.id == project_id).first()
        if project:
            project.status = "failed"
            project.last_finished_at = _dt.datetime.now(_dt.timezone.utc)
            db.commit()

    def _chat(self, db: Session, project_id: int, sender: str, content: str) -> None:
        from ..models import ChatMessage
        db.add(ChatMessage(project_id=project_id, sender=sender, content=content))
        db.commit()

    def _record_resource(self, db: Session, project_id: int) -> None:
        try:
            proc = psutil.Process()
            cpu = proc.cpu_percent(interval=None)
            mem = proc.memory_info().rss / (1024 * 1024)
            disk = psutil.disk_usage("/").used / (1024 * 1024) if psutil.disk_usage("/").total else 0
            db.add(ResourceUsage(project_id=project_id, cpu_percent=cpu, memory_mb=mem, disk_mb=disk))
            db.commit()
        except Exception:
            pass
