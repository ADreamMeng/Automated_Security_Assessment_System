"""Base agent class with shared infrastructure for all six agents."""

from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import traceback
from abc import ABC, abstractmethod
from typing import Any

import psutil
from sqlalchemy.orm import Session

from ...core.websocket_manager import safe_broadcast
from ...models import (
    ChatMessage, ResourceUsage, RuntimeLog, WorkerTask,
)
from ..deepseek_client import DeepSeekClient, DeepSeekError

logger = logging.getLogger(__name__)

# Agent role to worker_role mapping
ROLE_MAP = {
    "environment_analyst": "env_scanner",
    "code_auditor": "code_auditor",
    "vulnerability_analyst": "vuln_analyst",
    "vulnerability_verifier": "vuln_verifier",
    "attack_path_analyst": "path_planner",
    "report_writer": "report_writer",
}


class BaseAgent(ABC):
    """Base class for all assessment agents.

    Each agent:
    - Creates/updates a WorkerTask record
    - Writes chat messages and runtime logs
    - Collects resource usage
    - Uses DeepSeekClient for LLM calls
    """

    agent_name: str  # e.g. "environment_analyst"

    def __init__(self, client: DeepSeekClient):
        self.client = client

    @property
    def worker_role(self) -> str:
        return ROLE_MAP[self.agent_name]

    async def run(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute the agent, returning results dict.

        Handles WorkerTask lifecycle, logging, resource tracking, and error handling.
        """
        # Create worker task
        task = WorkerTask(project_id=project_id, worker_role=self.worker_role, status="running",
                          started_at=_dt.datetime.now(_dt.timezone.utc))
        db.add(task)
        db.commit()
        db.refresh(task)

        self._log(db, project_id, "INFO", f"{self.agent_name} started")
        self._chat(db, project_id, "system", f"▶ {self.agent_name.replace('_', ' ').title()} 开始执行")
        self._record_resource(db, project_id)
        await self._broadcast_worker(project_id, task, "running")

        try:
            # Check stop before starting
            if stop_event.is_set():
                return self._handle_stop(task, db, project_id)

            result = await self.execute(project_id, project_dir, stop_event, db, context or {})

            task.status = "success"
            task.finished_at = _dt.datetime.now(_dt.timezone.utc)
            task.token_count = self.client.total_tokens.total_tokens
            db.commit()
            db.refresh(task)

            self._log(db, project_id, "INFO", f"{self.agent_name} completed successfully")
            self._chat(db, project_id, "system", f"✅ {self.agent_name.replace('_', ' ').title()} 完成")
            self._record_resource(db, project_id)
            await self._broadcast_worker(project_id, task, "success")
            return result

        except DeepSeekError as e:
            return self._handle_failure(task, db, project_id, str(e))
        except asyncio.CancelledError:
            return self._handle_stop(task, db, project_id)
        except Exception as e:
            return self._handle_failure(task, db, project_id, f"{type(e).__name__}: {e}")

    @abstractmethod
    async def execute(
        self,
        project_id: int,
        project_dir: str,
        stop_event: asyncio.Event,
        db: Session,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """Implement agent-specific logic. Called by run()."""
        ...

    def _handle_failure(self, task: WorkerTask, db: Session, project_id: int, error: str) -> dict[str, Any]:
        task.status = "failed"
        task.error_message = error[:2000]
        task.finished_at = _dt.datetime.now(_dt.timezone.utc)
        db.commit()
        db.refresh(task)
        self._log(db, project_id, "ERROR", f"{self.agent_name} failed: {error[:500]}")
        self._chat(db, project_id, "system", f"❌ {self.agent_name.replace('_', ' ').title()} 失败: {error[:200]}")
        self._record_resource(db, project_id)
        asyncio.get_event_loop().create_task(self._broadcast_worker(project_id, task, "failed"))
        return {"success": False, "error": error}

    def _handle_stop(self, task: WorkerTask, db: Session, project_id: int) -> dict[str, Any]:
        task.status = "failed"
        task.error_message = "Stopped by user"
        task.finished_at = _dt.datetime.now(_dt.timezone.utc)
        db.commit()
        db.refresh(task)
        self._log(db, project_id, "INFO", f"{self.agent_name} stopped by user")
        self._chat(db, project_id, "system", f"⏹ {self.agent_name.replace('_', ' ').title()} 已停止")
        asyncio.get_event_loop().create_task(self._broadcast_worker(project_id, task, "failed"))
        return {"success": False, "stopped": True}

    def _chat(self, db: Session, project_id: int, sender: str, content: str) -> None:
        msg = ChatMessage(project_id=project_id, sender=sender, content=content)
        db.add(msg)
        db.commit()
        db.refresh(msg)
        asyncio.get_event_loop().create_task(safe_broadcast(project_id, "chat_message", {
            "id": msg.id,
            "sender": msg.sender,
            "content": msg.content,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }))

    def _log(self, db: Session, project_id: int, level: str, message: str) -> None:
        log = RuntimeLog(project_id=project_id, level=level, message=message)
        db.add(log)
        db.commit()
        db.refresh(log)
        asyncio.get_event_loop().create_task(safe_broadcast(project_id, "runtime_log", {
            "id": log.id,
            "level": log.level,
            "message": log.message,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }))

    def _record_resource(self, db: Session, project_id: int) -> None:
        try:
            proc = psutil.Process()
            cpu = proc.cpu_percent(interval=None)
            mem = proc.memory_info().rss / (1024 * 1024)
            disk = psutil.disk_usage("/").used / (1024 * 1024) if psutil.disk_usage("/").total else 0
            res = ResourceUsage(project_id=project_id, cpu_percent=cpu, memory_mb=mem, disk_mb=disk)
            db.add(res)
            db.commit()
            db.refresh(res)
            asyncio.get_event_loop().create_task(safe_broadcast(project_id, "resource_usage", {
                "id": res.id,
                "cpu_percent": res.cpu_percent,
                "memory_mb": res.memory_mb,
                "disk_mb": res.disk_mb,
                "created_at": res.created_at.isoformat() if res.created_at else None,
            }))
        except Exception:
            pass  # Resource tracking is best-effort

    async def _broadcast_worker(self, project_id: int, task: WorkerTask, status: str) -> None:
        await safe_broadcast(project_id, "worker_status", {
            "worker_role": task.worker_role,
            "status": status,
            "error_message": task.error_message,
            "token_count": task.token_count,
        })
