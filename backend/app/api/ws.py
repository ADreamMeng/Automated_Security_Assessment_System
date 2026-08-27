"""WebSocket endpoint for project real-time streaming.

WS /api/projects/{project_id}/stream?token={jwt}
"""

from __future__ import annotations

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from ..core.database import SessionLocal
from ..core.deps import get_project_or_404
from ..core.security import decode_access_token
from ..core.websocket_manager import manager

router = APIRouter(tags=["websocket"])


@router.websocket("/api/projects/{project_id}/stream")
async def project_stream(
    websocket: WebSocket,
    project_id: int,
    token: str = Query(...),
):
    # Authenticate via query-param token
    payload = decode_access_token(token)
    if payload is None:
        await websocket.close(code=4001, reason="Invalid token")
        return

    user_id = int(payload["sub"])

    # Verify project access
    db: Session = SessionLocal()
    try:
        from ..models import Project
        project = db.query(Project).filter(Project.id == project_id).first()
        if project is None:
            await websocket.close(code=4004, reason="Project not found")
            return
        if payload.get("role") != "admin" and project.created_by != user_id:
            await websocket.close(code=4003, reason="Forbidden")
            return
    finally:
        db.close()

    await manager.connect(project_id, websocket)
    try:
        # Keep connection alive until client disconnects
        while True:
            # We only receive pings/close frames; data flows server→client
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        manager.disconnect(project_id, websocket)
