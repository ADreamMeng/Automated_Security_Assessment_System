from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user, get_project_or_404
from ..models import (
    AttackPath,
    ChatMessage,
    Project,
    Report,
    ResourceUsage,
    RuntimeLog,
    RuntimeStage,
    User,
    Vulnerability,
    WorkerTask,
)

router = APIRouter(prefix="/api/projects", tags=["results"])


def _project(pid: int, user: User, db: Session) -> Project:
    return get_project_or_404(pid, user, db)


# ── stages ─────────────────────────────────────────────────────────
@router.get("/{project_id}/stages")
def get_stages(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _project(project_id, user, db)
    stages = db.query(RuntimeStage).filter(RuntimeStage.project_id == project_id).all()
    return [
        {
            "id": s.id,
            "stage_name": s.stage_name,
            "status": s.status,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "finished_at": s.finished_at.isoformat() if s.finished_at else None,
        }
        for s in stages
    ]


# ── workers ────────────────────────────────────────────────────────
@router.get("/{project_id}/workers")
def get_workers(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _project(project_id, user, db)
    workers = db.query(WorkerTask).filter(WorkerTask.project_id == project_id).all()
    return [
        {
            "id": w.id,
            "worker_role": w.worker_role,
            "status": w.status,
            "started_at": w.started_at.isoformat() if w.started_at else None,
            "finished_at": w.finished_at.isoformat() if w.finished_at else None,
            "error_message": w.error_message,
            "token_count": w.token_count,
        }
        for w in workers
    ]


# ── vulnerabilities ────────────────────────────────────────────────
@router.get("/{project_id}/vulnerabilities")
def get_vulnerabilities(
    project_id: int,
    risk_level: str | None = Query(None),
    verify_status: str | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _project(project_id, user, db)
    q = db.query(Vulnerability).filter(Vulnerability.project_id == project_id)
    if risk_level:
        q = q.filter(Vulnerability.risk_level == risk_level)
    if verify_status:
        q = q.filter(Vulnerability.verify_status == verify_status)
    vulns = q.all()
    return [
        {
            "id": v.id,
            "vuln_type": v.vuln_type,
            "title": v.title,
            "risk_level": v.risk_level,
            "file_path": v.file_path,
            "line_number": v.line_number,
            "verify_status": v.verify_status,
            "confidence": v.confidence,
        }
        for v in vulns
    ]


@router.get("/{project_id}/vulnerabilities/{vuln_id}")
def get_vulnerability(
    project_id: int, vuln_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _project(project_id, user, db)
    v = db.query(Vulnerability).filter(
        Vulnerability.id == vuln_id, Vulnerability.project_id == project_id
    ).first()
    if v is None:
        raise HTTPException(status_code=404, detail="Vulnerability not found")
    return {
        "id": v.id,
        "vuln_type": v.vuln_type,
        "title": v.title,
        "risk_level": v.risk_level,
        "description": v.description,
        "file_path": v.file_path,
        "line_number": v.line_number,
        "code_snippet": v.code_snippet,
        "impact_text": v.impact_text,
        "remediation_text": v.remediation_text,
        "confidence": v.confidence,
        "verify_status": v.verify_status,
        "evidence": v.evidence,
    }


# ── attack paths ───────────────────────────────────────────────────
@router.get("/{project_id}/attack-paths")
def get_attack_paths(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _project(project_id, user, db)
    paths = db.query(AttackPath).filter(AttackPath.project_id == project_id).all()
    return [
        {
            "id": ap.id,
            "path_name": ap.path_name,
            "description": ap.description,
            "risk_score": ap.risk_score,
            "items_count": len(ap.items),
        }
        for ap in paths
    ]


@router.get("/{project_id}/attack-paths/{path_id}")
def get_attack_path(
    project_id: int, path_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _project(project_id, user, db)
    ap = db.query(AttackPath).filter(
        AttackPath.id == path_id, AttackPath.project_id == project_id
    ).first()
    if ap is None:
        raise HTTPException(status_code=404, detail="Attack path not found")
    return {
        "id": ap.id,
        "path_name": ap.path_name,
        "description": ap.description,
        "risk_score": ap.risk_score,
        "items": [
            {
                "step_order": it.step_order,
                "vuln_id": it.vuln_id,
                "description": it.description,
            }
            for it in sorted(ap.items, key=lambda x: x.step_order)
        ],
    }


# ── report ─────────────────────────────────────────────────────────
@router.get("/{project_id}/report")
def get_report(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _project(project_id, user, db)
    report = db.query(Report).filter(Report.project_id == project_id).order_by(Report.id.desc()).first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return {
        "id": report.id,
        "content_html": report.content_html,
        "content_md": report.content_md,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


@router.get("/{project_id}/report/download")
def download_report(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from fastapi.responses import Response
    _project(project_id, user, db)
    report = db.query(Report).filter(Report.project_id == project_id).order_by(Report.id.desc()).first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    filename = f"report_project_{project_id}.md"
    return Response(
        content=report.content_md,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── logs ───────────────────────────────────────────────────────────
@router.get("/{project_id}/logs")
def get_logs(
    project_id: int,
    after_id: int | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _project(project_id, user, db)
    q = db.query(RuntimeLog).filter(RuntimeLog.project_id == project_id)
    if after_id is not None:
        q = q.filter(RuntimeLog.id > after_id)
    logs = q.order_by(RuntimeLog.id).limit(500).all()
    return [
        {"id": l.id, "level": l.level, "message": l.message, "created_at": l.created_at.isoformat() if l.created_at else None}
        for l in logs
    ]


# ── messages ───────────────────────────────────────────────────────
@router.get("/{project_id}/messages")
def get_messages(
    project_id: int,
    after_id: int | None = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _project(project_id, user, db)
    q = db.query(ChatMessage).filter(ChatMessage.project_id == project_id)
    if after_id is not None:
        q = q.filter(ChatMessage.id > after_id)
    msgs = q.order_by(ChatMessage.id).limit(500).all()
    return [
        {"id": m.id, "sender": m.sender, "content": m.content, "created_at": m.created_at.isoformat() if m.created_at else None}
        for m in msgs
    ]


# ── resources ──────────────────────────────────────────────────────
@router.get("/{project_id}/resources")
def get_resources(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _project(project_id, user, db)
    resources = (
        db.query(ResourceUsage)
        .filter(ResourceUsage.project_id == project_id)
        .order_by(ResourceUsage.id.desc())
        .limit(100)
        .all()
    )
    return [
        {"id": r.id, "cpu_percent": r.cpu_percent, "memory_mb": r.memory_mb, "disk_mb": r.disk_mb, "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in reversed(resources)
    ]
