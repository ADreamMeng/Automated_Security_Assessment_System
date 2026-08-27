from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def _load_env_file() -> None:
    """Load .env file from project root if it exists."""
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.exists():
        return
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            # Don't override existing env vars
            if key not in os.environ:
                os.environ[key] = value


# Load .env file before importing config
_load_env_file()

from .api.health import router as health_router
from .api.projects import router as projects_router
from .api.results import router as results_router
from .api.system import router as system_router
from .api.ws import router as ws_router
from .core.database import Base, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 建表（开发阶段用 create_all）
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="自动化安全评估系统",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(system_router)
app.include_router(projects_router)
app.include_router(results_router)
app.include_router(ws_router)


@app.get("/")
async def root():
    return {"message": "自动化安全评估系统 API"}
