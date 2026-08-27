"""WebSocket connection manager and safe broadcast helper."""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Per-project WebSocket connection pool.

    Thread-safe via asyncio (single event loop). Broadcast failures
    are logged and swallowed so they never interrupt background tasks.
    """

    def __init__(self) -> None:
        # project_id -> set of active WebSocket connections
        self._connections: dict[int, set[WebSocket]] = {}

    async def connect(self, project_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.setdefault(project_id, set()).add(ws)

    def disconnect(self, project_id: int, ws: WebSocket) -> None:
        conns = self._connections.get(project_id)
        if conns:
            conns.discard(ws)
            if not conns:
                del self._connections[project_id]

    def subscriber_count(self, project_id: int) -> int:
        return len(self._connections.get(project_id, set()))

    async def broadcast(self, project_id: int, event_type: str, data: dict[str, Any]) -> None:
        """Send a typed event to all subscribers of a project.

        Never raises — failed sends are logged and the connection removed.
        """
        conns = self._connections.get(project_id)
        if not conns:
            return

        payload = json.dumps({
            "type": event_type,
            "timestamp": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "data": data,
        }, ensure_ascii=False, default=str)

        dead: list[WebSocket] = []
        for ws in list(conns):
            try:
                await ws.send_text(payload)
            except Exception as exc:
                logger.debug("WebSocket send failed for project %d: %s", project_id, exc)
                dead.append(ws)

        for ws in dead:
            conns.discard(ws)
        if not conns:
            self._connections.pop(project_id, None)


# Module-level singleton shared across the app
manager = ConnectionManager()


async def safe_broadcast(project_id: int, event_type: str, data: dict[str, Any]) -> None:
    """Broadcast that never raises — for use inside background tasks."""
    try:
        await manager.broadcast(project_id, event_type, data)
    except Exception:
        logger.debug("safe_broadcast failed for project %d type=%s", project_id, event_type)
