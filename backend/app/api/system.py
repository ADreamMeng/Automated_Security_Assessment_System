from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_admin_user, get_current_user
from ..core.security import create_access_token, hash_password, verify_password
from ..models import AuditLog, SystemConfig, User

router = APIRouter(prefix="/api/system", tags=["system"])


# ── init ───────────────────────────────────────────────────────────
class InitResponse(BaseModel):
    message: str
    admin_created: bool


@router.post("/init", response_model=InitResponse)
def system_init(db: Session = Depends(get_db)):
    exists = db.query(User).first()
    if exists:
        return InitResponse(message="Users already exist", admin_created=False)
    admin = User(
        username="admin",
        password_hash=hash_password("Admin@123"),
        role="admin",
        status="active",
    )
    demo = User(
        username="demo",
        password_hash=hash_password("Demo@123"),
        role="user",
        status="active",
    )
    db.add_all([admin, demo])
    db.flush()

    # default configs
    defaults = [
        ("timeout_seconds", "120", False),
        ("concurrency", "1", False),
        ("retain_days", "7", False),
        ("model_name", "deepseek-chat", False),
    ]
    for key, val, secret in defaults:
        db.add(SystemConfig(config_key=key, config_value=val, is_secret=secret))
    db.commit()
    return InitResponse(message="Admin and demo accounts created", admin_created=True)


# ── login ──────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(user.id, user.role)
    return LoginResponse(
        access_token=token,
        user={"id": user.id, "username": user.username, "role": user.role},
    )


# ── me ─────────────────────────────────────────────────────────────
class MeResponse(BaseModel):
    id: int
    username: str
    role: str


@router.get("/me", response_model=MeResponse)
def get_me(user: User = Depends(get_current_user)):
    return MeResponse(id=user.id, username=user.username, role=user.role)


# ── config ─────────────────────────────────────────────────────────
class ConfigOut(BaseModel):
    timeout_seconds: str
    concurrency: str
    retain_days: str
    model_name: str
    deepseek_configured: bool


def _read_configs(db: Session) -> dict[str, str]:
    rows = db.query(SystemConfig).all()
    return {r.config_key: r.config_value or "" for r in rows}


@router.get("/config", response_model=ConfigOut)
def get_config(user: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    from ..core.config import settings
    cfg = _read_configs(db)
    return ConfigOut(
        timeout_seconds=cfg.get("timeout_seconds", "120"),
        concurrency=cfg.get("concurrency", "1"),
        retain_days=cfg.get("retain_days", "7"),
        model_name=cfg.get("model_name", settings.DEEPSEEK_MODEL),
        deepseek_configured=settings.deepseek_configured,
    )


class ConfigUpdate(BaseModel):
    timeout_seconds: str | None = None
    concurrency: str | None = None
    retain_days: str | None = None
    model_name: str | None = None


@router.put("/config", response_model=ConfigOut)
def update_config(body: ConfigUpdate, user: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    from ..core.config import settings
    updates = body.model_dump(exclude_none=True)
    for key, val in updates.items():
        row = db.query(SystemConfig).filter(SystemConfig.config_key == key).first()
        if row:
            row.config_value = val
        else:
            db.add(SystemConfig(config_key=key, config_value=val))
    db.add(AuditLog(
        user_id=user.id,
        username_snapshot=user.username,
        action="config_update",
        detail_text=str(updates),
    ))
    db.commit()
    cfg = _read_configs(db)
    return ConfigOut(
        timeout_seconds=cfg.get("timeout_seconds", "120"),
        concurrency=cfg.get("concurrency", "1"),
        retain_days=cfg.get("retain_days", "7"),
        model_name=cfg.get("model_name", settings.DEEPSEEK_MODEL),
        deepseek_configured=settings.deepseek_configured,
    )


# ── config test ────────────────────────────────────────────────────
class TestResult(BaseModel):
    success: bool
    message: str


@router.post("/config/test", response_model=TestResult)
async def test_config(user: User = Depends(get_admin_user)):
    from ..core.config import settings
    from ..services.deepseek_client import DeepSeekClient

    if not settings.deepseek_configured:
        return TestResult(success=False, message="DEEPSEEK_API_KEY not configured")

    client = DeepSeekClient()
    try:
        result = await client.chat(
            [{"role": "user", "content": "Return a JSON object with a 'status' field set to 'ok'. This is a connection test."}],
            max_tokens=20,
            timeout=15.0,
        )
        return TestResult(success=True, message=f"Connection successful. Model responded: {result.content[:100]}")
    except Exception as e:
        from ..services.deepseek_client import _sanitize_error
        return TestResult(success=False, message=f"Connection failed: {_sanitize_error(e)}")
