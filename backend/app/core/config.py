from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


class Settings:
    SECRET_KEY: str = _env("APP_SECRET_KEY", "changeme")
    DEEPSEEK_API_KEY: str = _env("DEEPSEEK_API_KEY")
    DEEPSEEK_BASE_URL: str = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL: str = _env("DEEPSEEK_MODEL", "deepseek-chat")
    DATABASE_URL: str = _env("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")
    WORKSPACE_ROOT: str = _env("WORKSPACE_ROOT", str(BASE_DIR.parent / "workspace"))
    LOG_ROOT: str = _env("LOG_ROOT", str(BASE_DIR.parent / "runtime_logs"))
    REPORT_ROOT: str = _env("REPORT_ROOT", str(BASE_DIR.parent / "reports"))

    @property
    def deepseek_configured(self) -> bool:
        return bool(self.DEEPSEEK_API_KEY)


settings = Settings()
