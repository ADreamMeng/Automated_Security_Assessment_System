from __future__ import annotations

import datetime as _dt
import io
import ipaddress
import os
import stat
import shutil
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..core.deps import get_current_user, get_project_or_404
from ..models import AuditLog, Project, RuntimeStage, User

router = APIRouter(prefix="/api/projects", tags=["projects"])

# Keep the scheduler that owns each project's task and stop event. The stop
# endpoint must signal the same instance that was created by the start endpoint.
_project_schedulers: dict[int, object] = {}

# Upload limits
_MAX_ZIP_SIZE = 20 * 1024 * 1024  # 20 MB
_MAX_UNPACK_SIZE = 100 * 1024 * 1024  # 100 MB
_MAX_FILES = 5000
_IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__"}


def _workspace_path(project_id: int) -> Path:
    return Path(settings.WORKSPACE_ROOT) / str(project_id)


def _validate_zip_member(name: str) -> bool:
    """Reject absolute paths, .. traversal, and symlinks."""
    if os.path.isabs(name) or name.startswith("\\"):
        return False
    parts = Path(name).parts
    if ".." in parts:
        return False
    return True


def _safe_extract_zip(data: bytes, dest: Path) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            accepted = []
            total_size = 0
            file_count = 0
            for info in zf.infolist():
                parts = Path(info.filename).parts
                if not _validate_zip_member(info.filename):
                    raise HTTPException(status_code=400, detail=f"Unsafe path in ZIP: {info.filename}")
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise HTTPException(status_code=400, detail="Symbolic links are not allowed in ZIP")
                if any(part in _IGNORED_DIRS for part in parts):
                    continue
                if not info.is_dir():
                    file_count += 1
                    total_size += info.file_size
                if file_count > _MAX_FILES:
                    raise HTTPException(status_code=400, detail="Too many files in ZIP")
                if info.file_size > _MAX_UNPACK_SIZE or total_size > _MAX_UNPACK_SIZE:
                    raise HTTPException(status_code=400, detail="Unpacked ZIP exceeds size limit")
                accepted.append(info)
            dest.mkdir(parents=True, exist_ok=False)
            for info in accepted:
                zf.extract(info, dest)
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="Invalid ZIP archive") from exc


def _git_clone(url: str, dest: Path) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Only public HTTPS Git URLs are supported")
    if parsed.hostname.lower() == "localhost":
        raise HTTPException(status_code=400, detail="Git host must be public")
    try:
        if not ipaddress.ip_address(parsed.hostname).is_global:
            raise HTTPException(status_code=400, detail="Git host must be public")
    except ValueError:
        pass
    dest.mkdir(parents=True, exist_ok=False)
    try:
        subprocess.run(
            ["git", "clone", "--depth", "1", url, str(dest)],
            check=True,
            capture_output=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=400, detail="Git clone timed out")
    except subprocess.CalledProcessError:
        raise HTTPException(status_code=400, detail="Git clone failed")

# ── create ─────────────────────────────────────────────────────────
@router.post("")
def create_project(
    project_name: str = Form(...),
    source_type: str = Form(...),
    task_content: str = Form(""),
    source_archive: UploadFile | None = File(None),
    source_path: str = Form(""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if source_type not in ("upload", "git"):
        raise HTTPException(status_code=400, detail="source_type must be 'upload' or 'git'")
    project = Project(project_name=project_name, source_type=source_type, source_path=source_path or None,
                      task_content=task_content or None, created_by=user.id)
    db.add(project)
    db.flush()
    ws = _workspace_path(project.id)
    try:
        if source_type == "upload":
            if source_archive is None or not source_archive.filename or not source_archive.filename.lower().endswith(".zip"):
                raise HTTPException(status_code=400, detail="ZIP file required for upload")
            data = source_archive.file.read(_MAX_ZIP_SIZE + 1)
            if len(data) > _MAX_ZIP_SIZE:
                raise HTTPException(status_code=400, detail="ZIP exceeds 20 MB limit")
            _safe_extract_zip(data, ws)
        else:
            if not source_path:
                raise HTTPException(status_code=400, detail="source_path (Git URL) required")
            _git_clone(source_path, ws)
            project.source_url = source_path
        project.source_path = str(ws)
        db.add(AuditLog(user_id=user.id, username_snapshot=user.username, action="project_create",
                        project_id_snapshot=project.id, project_name_snapshot=project_name))
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(ws, ignore_errors=True)
        raise
    db.refresh(project)
    return {"id": project.id, "project_name": project.project_name, "status": project.status}

# ── list ───────────────────────────────────────────────────────────
@router.get("")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Project)
    if user.role != "admin":
        q = q.filter(Project.created_by == user.id)
    projects = q.order_by(Project.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "project_name": p.project_name,
            "source_type": p.source_type,
            "status": p.status,
            "created_by": p.created_by,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        }
        for p in projects
    ]


# ── detail ─────────────────────────────────────────────────────────
@router.get("/{project_id}")
def get_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_project_or_404(project_id, user, db)
    return {
        "id": p.id,
        "project_name": p.project_name,
        "source_type": p.source_type,
        "source_url": p.source_url,
        "task_content": p.task_content,
        "status": p.status,
        "environment_id": p.environment_id,
        "last_started_at": p.last_started_at.isoformat() if p.last_started_at else None,
        "last_finished_at": p.last_finished_at.isoformat() if p.last_finished_at else None,
        "created_by": p.created_by,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "summary": {
            "stages_count": len(p.stages),
            "workers_count": len(p.workers),
            "vulns_count": len(p.vulnerabilities),
        },
    }


# ── start ──────────────────────────────────────────────────────────
@router.post("/{project_id}/start")
async def start_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..services.deepseek_client import DeepSeekClient
    from ..services.scheduler import ProjectScheduler
    from ..core.config import settings
    from ..core.database import get_db

    p = get_project_or_404(project_id, user, db)
    if p.status == "running":
        raise HTTPException(status_code=400, detail="Project already running")

    if not settings.deepseek_configured:
        raise HTTPException(status_code=400, detail="DeepSeek API key not configured")

    p.status = "running"
    p.last_started_at = _dt.datetime.now(_dt.timezone.utc)
    db.add(AuditLog(
        user_id=user.id,
        username_snapshot=user.username,
        action="project_start",
        project_id_snapshot=p.id,
        project_name_snapshot=p.project_name,
    ))
    db.commit()

    # Create a new db session for the background task
    background_db = next(get_db())

    # Start the scheduler
    client = DeepSeekClient()
    scheduler = ProjectScheduler(client)
    _project_schedulers[project_id] = scheduler
    await scheduler.start(project_id, p, background_db)

    return {"id": p.id, "status": p.status}


# ── stop ───────────────────────────────────────────────────────────
@router.post("/{project_id}/stop")
async def stop_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_project_or_404(project_id, user, db)
    if p.status != "running":
        raise HTTPException(status_code=400, detail="Project is not running")

    # Signal stop to scheduler
    scheduler = _project_schedulers.get(project_id)
    if scheduler is not None:
        scheduler.stop(project_id)

    p.status = "stopped"
    p.last_finished_at = _dt.datetime.now(_dt.timezone.utc)
    db.add(AuditLog(
        user_id=user.id,
        username_snapshot=user.username,
        action="project_stop",
        project_id_snapshot=p.id,
        project_name_snapshot=p.project_name,
    ))
    db.commit()
    return {"id": p.id, "status": p.status}


# ── delete ─────────────────────────────────────────────────────────
@router.delete("/{project_id}")
def delete_project(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = get_project_or_404(project_id, user, db)
    if p.status == "running":
        p.status = "stopped"
        p.last_finished_at = _dt.datetime.now(_dt.timezone.utc)

    # Snapshot for audit before cascade delete
    proj_snapshot_id = p.id
    proj_snapshot_name = p.project_name

    db.delete(p)
    db.flush()

    # Audit log persists (no FK to projects)
    db.add(AuditLog(
        user_id=user.id,
        username_snapshot=user.username,
        action="project_delete",
        project_id_snapshot=proj_snapshot_id,
        project_name_snapshot=proj_snapshot_name,
    ))
    db.commit()

    # Remove directories (best-effort, log on failure)
    warnings = []
    for root_dir in [Path(settings.WORKSPACE_ROOT), Path(settings.LOG_ROOT), Path(settings.REPORT_ROOT)]:
        target = root_dir / str(proj_snapshot_id)
        if target.exists():
            try:
                shutil.rmtree(target)
            except Exception as e:
                warnings.append(f"Failed to remove {target}: {e}")

    return {"id": proj_snapshot_id, "deleted": True, "warnings": warnings}
