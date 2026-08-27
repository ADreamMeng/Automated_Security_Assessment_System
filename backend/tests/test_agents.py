"""Comprehensive tests for DeepSeek Agent evaluation pipeline.

Uses Mock DeepSeek responses - no real API calls.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ── Test: Code Scanner ────────────────────────────────────────────

class TestCodeScanner:
    def test_scan_python_files(self, sample_project_dir):
        from app.services.code_scanner import scan_python_files
        files = scan_python_files(sample_project_dir)
        # Should find app.py and utils.py, not venv/ or __pycache__/
        assert len(files) == 2
        paths = {f.path for f in files}
        assert "app.py" in paths
        assert "utils.py" in paths
        assert "venv/bad.py" not in paths
        assert "__pycache__/cached.py" not in paths

    def test_find_candidates(self, sample_project_dir):
        from app.services.code_scanner import scan_python_files, find_candidates
        files = scan_python_files(sample_project_dir)
        candidates = find_candidates(files)
        # Should find dangerous patterns
        assert len(candidates) > 0
        reasons = {c.reason for c in candidates}
        assert any("os.system" in r or "execute" in r or "open" in r for r in reasons)

    def test_build_context(self, sample_project_dir):
        from app.services.code_scanner import scan_python_files, find_candidates, build_context
        files = scan_python_files(sample_project_dir)
        candidates = find_candidates(files)
        context = build_context(candidates, max_chars=5000)
        assert len(context) > 0
        assert "File:" in context

    def test_max_files_limit(self, sample_project_dir):
        from app.services.code_scanner import scan_python_files, MAX_PYTHON_FILES
        # The fixture only has 2 files, so limit isn't hit
        files = scan_python_files(sample_project_dir)
        assert len(files) <= MAX_PYTHON_FILES


# ── Test: Validators ──────────────────────────────────────────────

class TestValidators:
    def test_check_eval_usage_found(self):
        from app.services.validators import run_validator
        content = "result = eval(user_input)"
        result = run_validator("check_eval_usage", content, {"vuln_type": "code_injection"})
        assert result is not None
        assert result.verified is True
        assert "eval" in result.evidence

    def test_check_eval_usage_not_found(self):
        from app.services.validators import run_validator
        content = "x = 42"
        result = run_validator("check_eval_usage", content, {"vuln_type": "code_injection"})
        assert result is not None
        assert result.verified is False

    def test_check_shell_command_found(self):
        from app.services.validators import run_validator
        content = "os.system(user_input)"
        result = run_validator("check_shell_command", content, {"vuln_type": "command_injection"})
        assert result is not None
        assert result.verified is True

    def test_check_sql_concat_found(self):
        from app.services.validators import run_validator
        content = 'cursor.execute("SELECT * FROM users WHERE name = \'" + user_input + "\'")'
        result = run_validator("check_sql_concat", content, {"vuln_type": "sql_injection"})
        assert result is not None
        assert result.verified is True

    def test_check_pickle_usage_found(self):
        from app.services.validators import run_validator
        content = "data = pickle.loads(raw_data)"
        result = run_validator("check_pickle_usage", content, {"vuln_type": "deserialization"})
        assert result is not None
        assert result.verified is True

    def test_check_hardcoded_secret_found(self):
        from app.services.validators import run_validator
        content = 'password = "super_secret_123"'
        result = run_validator("check_hardcoded_secret", content, {"vuln_type": "hardcoded_secret"})
        assert result is not None
        assert result.verified is True

    def test_get_available_validators(self):
        from app.services.validators import get_available_validators
        validators = get_available_validators()
        assert len(validators) == 7
        assert "check_eval_usage" in validators
        assert "check_shell_command" in validators


# ── Test: DeepSeek Client ─────────────────────────────────────────

class TestDeepSeekClient:
    def test_sanitize_error(self):
        from app.services.deepseek_client import _sanitize_error
        error = Exception("API key sk-abc123def456ghi789jkl012mno is invalid")
        sanitized = _sanitize_error(error)
        assert "sk-abc123" not in sanitized
        assert "REDACTED" in sanitized

    def test_sanitize_error_none(self):
        from app.services.deepseek_client import _sanitize_error
        assert _sanitize_error(None) == "unknown error"


# ── Test: Environment Analyst Agent ───────────────────────────────

class TestEnvironmentAnalyst:
    @pytest.mark.asyncio
    async def test_environment_analyst_success(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.environment_analyst import EnvironmentAnalyst
        import asyncio

        agent = EnvironmentAnalyst(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True
        assert "environment" in result
        assert result["files_count"] == 2
        assert mock_client.call_count >= 1

    @pytest.mark.asyncio
    async def test_environment_analyst_stop(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.environment_analyst import EnvironmentAnalyst
        import asyncio

        agent = EnvironmentAnalyst(mock_client)
        stop_event = asyncio.Event()
        stop_event.set()  # Pre-set stop

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is False
        assert result.get("stopped") is True


# ── Test: Code Auditor Agent ──────────────────────────────────────

class TestCodeAuditor:
    @pytest.mark.asyncio
    async def test_code_auditor_success(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.code_auditor import CodeAuditor
        import asyncio

        agent = CodeAuditor(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True
        assert "audit_candidates" in result
        assert result["issues_found"] == 1


# ── Test: Vulnerability Analyst Agent ─────────────────────────────

class TestVulnerabilityAnalyst:
    @pytest.mark.asyncio
    async def test_vulnerability_analyst_saves_to_db(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.vulnerability_analyst import VulnerabilityAnalyst
        from app.models import Vulnerability
        import asyncio

        agent = VulnerabilityAnalyst(mock_client)
        stop_event = asyncio.Event()

        context = {
            "audit_candidates": [
                {
                    "file_path": "app.py",
                    "line_number": 10,
                    "function_name": "run_command",
                    "code_snippet": "os.system(cmd)",
                    "potential_issue": "Command injection",
                    "severity": "critical",
                }
            ],
        }

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
            context,
        )

        assert result["success"] is True
        assert result["vulnerabilities_saved"] == 1

        # Verify saved to DB
        vulns = db_session.query(Vulnerability).filter(
            Vulnerability.project_id == test_project.id
        ).all()
        assert len(vulns) == 1
        assert vulns[0].title == "Command Injection in run_command"
        assert vulns[0].risk_level == "critical"
        assert vulns[0].verify_status == "pending"
        prompt = "\n".join(message["content"] for message in mock_client.last_messages)
        assert "All human-readable explanatory fields MUST use Simplified Chinese" in prompt

    @pytest.mark.asyncio
    async def test_vulnerability_analyst_dedup(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.vulnerability_analyst import VulnerabilityAnalyst
        from app.models import Vulnerability
        import asyncio

        # Pre-insert a vulnerability
        existing = Vulnerability(
            project_id=test_project.id,
            vuln_type="command_injection",
            title="Command Injection in run_command",
            risk_level="critical",
            file_path="app.py",
            line_number=10,
            verify_status="pending",
        )
        db_session.add(existing)
        db_session.commit()

        agent = VulnerabilityAnalyst(mock_client)
        stop_event = asyncio.Event()

        context = {
            "audit_candidates": [
                {
                    "file_path": "app.py",
                    "line_number": 10,
                    "function_name": "run_command",
                    "code_snippet": "os.system(cmd)",
                    "potential_issue": "Command injection",
                    "severity": "critical",
                }
            ],
        }

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
            context,
        )

        # Should not duplicate
        vulns = db_session.query(Vulnerability).filter(
            Vulnerability.project_id == test_project.id
        ).all()
        assert len(vulns) == 1


# ── Test: Vulnerability Verifier Agent ────────────────────────────

class TestVulnerabilityVerifier:
    @pytest.mark.asyncio
    async def test_verifier_marks_vulns(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.vulnerability_verifier import VulnerabilityVerifier
        from app.models import Vulnerability
        import asyncio

        # Insert a pending vulnerability
        vuln = Vulnerability(
            project_id=test_project.id,
            vuln_type="command_injection",
            title="Test Vuln",
            risk_level="high",
            file_path="app.py",
            line_number=10,
            verify_status="pending",
        )
        db_session.add(vuln)
        db_session.commit()

        agent = VulnerabilityVerifier(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True
        assert result["verified_count"] == 1

        # Verify status updated in DB
        db_session.refresh(vuln)
        assert vuln.verify_status == "verified"


# ── Test: Attack Path Analyst Agent ───────────────────────────────

class TestAttackPathAnalyst:
    @pytest.mark.asyncio
    async def test_attack_path_uses_verified_only(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.attack_path_analyst import AttackPathAnalyst
        from app.models import AttackPath, Vulnerability
        import asyncio

        # Insert verified vulnerability
        vuln = Vulnerability(
            project_id=test_project.id,
            vuln_type="command_injection",
            title="Verified Vuln",
            risk_level="critical",
            file_path="app.py",
            line_number=10,
            verify_status="verified",
        )
        db_session.add(vuln)
        db_session.commit()
        db_session.refresh(vuln)

        # Mock response referencing this vuln ID
        mock_client.set_response("attack_path_analyst", {
            "paths": [
                {
                    "path_name": "Test Path",
                    "description": "Test attack path",
                    "risk_score": 8.0,
                    "steps": [{"vuln_id": vuln.id, "description": "Step 1"}],
                }
            ],
        })

        agent = AttackPathAnalyst(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True, f"Agent failed: {result}"
        assert result["paths_created"] == 1

        # Verify attack path saved
        paths = db_session.query(AttackPath).filter(
            AttackPath.project_id == test_project.id
        ).all()
        assert len(paths) == 1, f"Expected 1 path, got {len(paths)}: {[p.path_name for p in paths]}"
        assert paths[0].path_name == "Test Path"

    @pytest.mark.asyncio
    async def test_attack_path_rejects_invalid_vuln_id(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.attack_path_analyst import AttackPathAnalyst
        from app.models import AttackPath, Vulnerability
        import asyncio

        # Mock response referencing non-existent vuln
        mock_client.set_response("attack_path_analyst", {
            "paths": [
                {
                    "path_name": "Bad Path",
                    "description": "References fake vuln",
                    "risk_score": 8.0,
                    "steps": [{"vuln_id": 99999, "description": "Step 1"}],
                }
            ],
        })

        agent = AttackPathAnalyst(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True
        assert result["paths_created"] == 0  # No valid paths

        # Verify no attack paths saved
        paths = db_session.query(AttackPath).filter(
            AttackPath.project_id == test_project.id
        ).all()
        assert len(paths) == 0


# ── Test: Report Writer Agent ─────────────────────────────────────

class TestReportWriter:
    @pytest.mark.asyncio
    async def test_report_writer_uses_database_facts_not_model_report(self, mock_client, sample_project_dir, db_session, test_project):
        from app.models import Report, Vulnerability
        from app.services.agents.report_writer import ReportWriter

        db_session.add(Vulnerability(
            project_id=test_project.id,
            vuln_type="sql_injection",
            title="Database Fact",
            risk_level="high",
            file_path="app.py",
            line_number=7,
            verify_status="verified",
            remediation_text="Use parameterized queries",
        ))
        db_session.commit()
        mock_client.set_response("report_writer", {
            "content_md": "# Invented Report\n\nInvented vulnerability",
        })

        agent = ReportWriter(mock_client)
        await agent.run(test_project.id, sample_project_dir, asyncio.Event(), db_session)

        report = db_session.query(Report).filter(Report.project_id == test_project.id).one()
        assert "Database Fact" in report.content_md
        assert "修复建议：Use parameterized queries" in report.content_md
        assert "# 安全评估报告" in report.content_md
        assert "Invented vulnerability" not in report.content_md

    @pytest.mark.asyncio
    async def test_report_writer_creates_report(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.report_writer import ReportWriter
        from app.models import Report
        import asyncio

        agent = ReportWriter(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        assert result["success"] is True
        assert result["report_length"] > 0

        # Verify report saved
        reports = db_session.query(Report).filter(
            Report.project_id == test_project.id
        ).all()
        assert len(reports) == 1
        assert "# 安全评估报告" in reports[0].content_md

    @pytest.mark.asyncio
    async def test_report_writer_replaces_existing(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.agents.report_writer import ReportWriter
        from app.models import Report
        import asyncio

        # Pre-insert a report
        existing = Report(
            project_id=test_project.id,
            content_md="# Old Report",
        )
        db_session.add(existing)
        db_session.commit()

        agent = ReportWriter(mock_client)
        stop_event = asyncio.Event()

        result = await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        # Should replace, not duplicate
        reports = db_session.query(Report).filter(
            Report.project_id == test_project.id
        ).all()
        assert len(reports) == 1
        assert "Old Report" not in reports[0].content_md


# ── Test: Scheduler ───────────────────────────────────────────────

class TestScheduler:
    @pytest.mark.asyncio
    async def test_scheduler_runs_all_stages(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.scheduler import ProjectScheduler, STAGE_ORDER
        import asyncio

        scheduler = ProjectScheduler(mock_client)
        stop_event = asyncio.Event()

        # Run pipeline
        await scheduler._run_pipeline(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        # Verify all stages completed
        from app.models import RuntimeStage
        stages = db_session.query(RuntimeStage).filter(
            RuntimeStage.project_id == test_project.id
        ).all()

        stage_names = {s.stage_name for s in stages}
        for name in STAGE_ORDER:
            if name != "done":
                assert name in stage_names, f"Stage {name} not found"

        # Verify project status
        db_session.refresh(test_project)
        assert test_project.status == "completed"

    @pytest.mark.asyncio
    async def test_scheduler_stop(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.scheduler import ProjectScheduler
        import asyncio

        scheduler = ProjectScheduler(mock_client)
        stop_event = asyncio.Event()
        stop_event.set()  # Pre-set stop

        await scheduler._run_pipeline(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        db_session.refresh(test_project)
        assert test_project.status == "stopped"

    @pytest.mark.asyncio
    async def test_scheduler_find_resume_point(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.scheduler import ProjectScheduler, STAGE_ORDER
        from app.models import RuntimeStage
        import asyncio

        scheduler = ProjectScheduler(mock_client)

        # Mark first stage as success
        stage = RuntimeStage(
            project_id=test_project.id,
            stage_name=STAGE_ORDER[0],
            status="success",
        )
        db_session.add(stage)
        db_session.commit()

        resume_idx = scheduler._find_resume_point(test_project.id, db_session)
        assert resume_idx == 1  # Should start from second stage

    @pytest.mark.asyncio
    async def test_scheduler_failure_marks_project_failed(self, mock_client, sample_project_dir, db_session, test_project):
        from app.services.scheduler import ProjectScheduler
        import asyncio

        # Make client fail
        async def fail_chat_json(*args, **kwargs):
            from app.services.deepseek_client import DeepSeekError
            raise DeepSeekError("Mock failure")

        mock_client.chat_json = fail_chat_json

        scheduler = ProjectScheduler(mock_client)
        stop_event = asyncio.Event()

        await scheduler._run_pipeline(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        db_session.refresh(test_project)
        assert test_project.status == "failed"


# ── Test: Full Pipeline Integration ───────────────────────────────

class TestFullPipeline:
    @pytest.mark.asyncio
    async def test_full_pipeline_e2e(self, mock_client, sample_project_dir, db_session, test_project):
        """End-to-end test of the full pipeline with mock DeepSeek."""
        from app.services.scheduler import ProjectScheduler
        from app.models import (
            RuntimeStage, WorkerTask, Vulnerability, AttackPath, Report,
            ChatMessage, RuntimeLog, ResourceUsage,
        )
        import asyncio

        scheduler = ProjectScheduler(mock_client)
        stop_event = asyncio.Event()

        # Run the full pipeline
        await scheduler._run_pipeline(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        # Verify all data created
        stages = db_session.query(RuntimeStage).filter(RuntimeStage.project_id == test_project.id).all()
        workers = db_session.query(WorkerTask).filter(WorkerTask.project_id == test_project.id).all()
        vulns = db_session.query(Vulnerability).filter(Vulnerability.project_id == test_project.id).all()
        paths = db_session.query(AttackPath).filter(AttackPath.project_id == test_project.id).all()
        reports = db_session.query(Report).filter(Report.project_id == test_project.id).all()
        messages = db_session.query(ChatMessage).filter(ChatMessage.project_id == test_project.id).all()
        logs = db_session.query(RuntimeLog).filter(RuntimeLog.project_id == test_project.id).all()
        resources = db_session.query(ResourceUsage).filter(ResourceUsage.project_id == test_project.id).all()

        assert len(stages) >= 4  # At least environment_scan, code_analysis, vulnerability_verify, report_generate
        assert len(workers) >= 6  # One per agent role
        assert len(vulns) >= 1
        assert len(reports) >= 1
        assert len(messages) > 0
        assert len(logs) > 0
        assert len(resources) > 0

        # Verify project completed
        db_session.refresh(test_project)
        assert test_project.status == "completed"

    @pytest.mark.asyncio
    async def test_pipeline_with_stop_midway(self, mock_client, sample_project_dir, db_session, test_project):
        """Test pipeline stops gracefully when stop event is set."""
        from app.services.scheduler import ProjectScheduler
        import asyncio

        stop_called = asyncio.Event()

        original_run_stage = ProjectScheduler._run_stage

        async def intercepted_run_stage(self, stage_name, *args, **kwargs):
            if stage_name == "code_analysis":
                stop_called.set()
                args[2].set()  # Set stop_event
            return await original_run_stage(self, stage_name, *args, **kwargs)

        ProjectScheduler._run_stage = intercepted_run_stage

        scheduler = ProjectScheduler(mock_client)
        stop_event = asyncio.Event()

        await scheduler._run_pipeline(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        ProjectScheduler._run_stage = original_run_stage

        db_session.refresh(test_project)
        assert test_project.status == "stopped"


# ── Test: API Start/Stop ──────────────────────────────────────────

class TestAPIStartStop:
    def test_start_requires_deepseek_config(self, client, admin_token):
        """Start endpoint should fail if DeepSeek not configured."""
        from tests.helpers import auth_header
        # Create a project
        from io import BytesIO
        import zipfile
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("app.py", "print('hello')")
        buf.seek(0)

        resp = client.post(
            "/api/projects",
            headers=auth_header(admin_token),
            data={"project_name": "Test", "source_type": "upload"},
            files={"source_archive": ("test.zip", buf, "application/zip")},
        )
        project_id = resp.json()["id"]

        # Ensure DeepSeek is not configured
        from app.core.config import settings
        original_key = settings.DEEPSEEK_API_KEY
        settings.DEEPSEEK_API_KEY = ""

        try:
            resp = client.post(f"/api/projects/{project_id}/start", headers=auth_header(admin_token))
            assert resp.status_code == 400
            assert "not configured" in resp.json()["detail"]
        finally:
            settings.DEEPSEEK_API_KEY = original_key

    def test_stop_project(self, client, admin_token):
        """Stop endpoint should update project status."""
        from tests.helpers import auth_header
        from io import BytesIO
        import zipfile
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("app.py", "print('hello')")
        buf.seek(0)

        resp = client.post(
            "/api/projects",
            headers=auth_header(admin_token),
            data={"project_name": "Test", "source_type": "upload"},
            files={"source_archive": ("test.zip", buf, "application/zip")},
        )
        project_id = resp.json()["id"]

        # Manually set to running
        from app.core.database import SessionLocal
        from app.models import Project
        db = SessionLocal()
        p = db.query(Project).filter(Project.id == project_id).first()
        p.status = "running"
        db.commit()
        db.close()

        # Stop
        resp = client.post(f"/api/projects/{project_id}/stop", headers=auth_header(admin_token))
        assert resp.status_code == 200
        assert resp.json()["status"] == "stopped"
