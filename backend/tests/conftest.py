from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Ensure tests/ is on sys.path so helpers module is importable
sys.path.insert(0, str(Path(__file__).parent))

import pytest
from fastapi.testclient import TestClient

# Override settings BEFORE importing app
_tmpdir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmpdir) / 'test.db'}"
os.environ["WORKSPACE_ROOT"] = str(Path(_tmpdir) / "workspace")
os.environ["LOG_ROOT"] = str(Path(_tmpdir) / "logs")
os.environ["REPORT_ROOT"] = str(Path(_tmpdir) / "reports")
os.environ["APP_SECRET_KEY"] = "test-secret-key-for-jwt-32bytes-long!!"

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _setup_db(tmp_path):
    """Create tables before each test, drop after."""
    from app.core.config import settings
    settings.WORKSPACE_ROOT = str(tmp_path / "workspace")
    settings.LOG_ROOT = str(tmp_path / "logs")
    settings.REPORT_ROOT = str(tmp_path / "reports")
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture()
def admin_token(client) -> str:
    """Initialize system and login as admin, return JWT."""
    client.post("/api/system/init")
    resp = client.post("/api/system/login", json={"username": "admin", "password": "Admin@123"})
    return resp.json()["access_token"]


@pytest.fixture()
def user_token(client) -> str:
    """Initialize system and login as demo user, return JWT."""
    client.post("/api/system/init")
    resp = client.post("/api/system/login", json={"username": "demo", "password": "Demo@123"})
    return resp.json()["access_token"]


# ── Shared fixtures for agent/websocket tests ────────────────────

class MockDeepSeekClient:
    """Mock DeepSeek client that returns predefined JSON responses."""

    def __init__(self):
        self.responses: dict = {}
        self.call_count = 0
        self.last_messages = None
        from unittest.mock import MagicMock
        self._total_tokens = MagicMock(prompt_tokens=100, completion_tokens=50, total_tokens=150)

    def set_response(self, agent_type: str, response_data: dict):
        self.responses[agent_type] = response_data

    @property
    def configured(self) -> bool:
        return True

    @property
    def total_tokens(self):
        return self._total_tokens

    async def chat(self, messages, **kwargs):
        self.call_count += 1
        self.last_messages = messages
        from app.services.deepseek_client import ChatResult, TokenUsage
        return ChatResult(
            content='{"ok": true}',
            token_usage=TokenUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
            duration_ms=50.0,
        )

    async def chat_json(self, messages, response_model, **kwargs):
        self.call_count += 1
        self.last_messages = messages
        import json
        model_name = response_model.__name__
        response_data = self._get_response_for_model(model_name)
        validated = response_model.model_validate(response_data)
        from app.services.deepseek_client import TokenUsage
        return (
            validated,
            TokenUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
            50.0,
        )

    def _get_response_for_model(self, model_name: str) -> dict:
        import json as _json
        if model_name == "EnvironmentSummary":
            return self.responses.get("environment_analyst", {
                "total_files": 5, "total_lines": 200, "entry_points": ["app.py"],
                "dependencies": ["flask"], "summary": "A simple Flask app", "risk_indicators": ["uses eval()"],
            })
        elif model_name == "AuditResult":
            return self.responses.get("code_auditor", {
                "candidates": [{"file_path": "app.py", "line_number": 10, "function_name": "run_command",
                    "code_snippet": "os.system(cmd)", "potential_issue": "Command injection", "severity": "critical"}],
                "summary": "Found 1 critical issue",
            })
        elif model_name == "VulnerabilityReport":
            return self.responses.get("vulnerability_analyst", {
                "vulnerabilities": [{"title": "Command Injection in run_command", "vuln_type": "command_injection",
                    "risk_level": "critical", "file_path": "app.py", "line_number": 10,
                    "description": "User input passed to os.system", "impact": "Remote code execution",
                    "condition": "User controls cmd", "evidence": "os.system(cmd)", "confidence": 0.95,
                    "reproduce_steps": ["Send malicious command"], "verify_code": "import os; os.system('echo test')",
                    "remediation": "Use subprocess.run with shell=False"}],
            })
        elif model_name == "VerifyReport":
            return self.responses.get("vulnerability_verifier", {
                "decisions": [{"vuln_index": 0, "verify_status": "verified",
                    "evidence": "Code confirmed: os.system() with user input",
                    "validator_used": "check_shell_command", "validator_result": "Shell command found"}],
            })
        elif model_name == "AttackPathReport":
            return self.responses.get("attack_path_analyst", {
                "paths": [{"path_name": "Remote Code Execution Chain",
                    "description": "Attacker exploits command injection", "risk_score": 9.5,
                    "steps": [{"vuln_id": 1, "description": "Inject command"}]}],
            })
        elif model_name == "ReportOutput":
            return self.responses.get("report_writer", {
                "content_md": "# Security Assessment Report\n\n## Summary\nFound 1 critical vulnerability.\n",
            })
        return {}


@pytest.fixture
def mock_client():
    return MockDeepSeekClient()


@pytest.fixture
def sample_project_dir():
    """Create a temporary project directory with sample Python files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        app_py = Path(tmpdir) / "app.py"
        app_py.write_text("""import os
import subprocess

def run_command(cmd):
    os.system(cmd)

def query_db(user_input):
    cursor.execute("SELECT * FROM users WHERE name = '" + user_input + "'")

def read_file(filename):
    with open(filename) as f:
        return f.read()

if __name__ == "__main__":
    run_command("echo hello")
""", encoding="utf-8")

        utils_py = Path(tmpdir) / "utils.py"
        utils_py.write_text("""def helper():
    return "safe"
""", encoding="utf-8")

        venv_dir = Path(tmpdir) / "venv"
        venv_dir.mkdir()
        (venv_dir / "bad.py").write_text("import os; os.system('evil')")

        pycache_dir = Path(tmpdir) / "__pycache__"
        pycache_dir.mkdir()
        (pycache_dir / "cached.py").write_text("import pickle; pickle.loads(b'evil')")

        yield tmpdir


@pytest.fixture
def db_session():
    """Create a test database session."""
    from app.core.database import SessionLocal
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def test_project(db_session):
    """Create a test user and project in the database."""
    from app.models import Project, User
    from app.core.security import hash_password

    user = User(
        username="testuser",
        password_hash=hash_password("Test@123"),
        role="admin",
        status="active",
    )
    db_session.add(user)
    db_session.flush()

    project = Project(
        project_name="Test Project",
        source_type="upload",
        source_path="/tmp/test",
        status="created",
        created_by=user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project
