"""Tests for WebSocket connection manager, broadcast, and report generation."""

from __future__ import annotations

import asyncio
import html
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from starlette.websockets import WebSocketDisconnect

from helpers import auth_header, make_zip


# ── Connection Manager ────────────────────────────────────────────

class TestConnectionManager:
    @pytest.mark.asyncio
    async def test_broadcast_no_subscribers_continues(self):
        """Broadcast to a project with no subscribers should not raise."""
        from app.core.websocket_manager import manager
        await manager.broadcast(999999, "test_event", {"key": "value"})

    @pytest.mark.asyncio
    async def test_subscriber_count(self):
        from app.core.websocket_manager import ConnectionManager
        mgr = ConnectionManager()
        assert mgr.subscriber_count(1) == 0

    @pytest.mark.asyncio
    async def test_safe_broadcast_never_raises(self):
        from app.core.websocket_manager import safe_broadcast
        await safe_broadcast(999999, "test", {"x": 1})


# ── WebSocket Auth ────────────────────────────────────────────────

class TestWebSocketAuth:
    def test_ws_invalid_token_rejected(self, client):
        """WebSocket with invalid token should be rejected (close code 4001)."""
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/api/projects/1/stream?token=invalid") as ws:
                pass
        assert exc_info.value.code == 4001

    def test_ws_valid_token_nonexistent_project(self, client, admin_token):
        """WebSocket with valid token but nonexistent project should get 4004."""
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/api/projects/99999/stream?token={admin_token}") as ws:
                pass
        assert exc_info.value.code == 4004

    def test_ws_forbidden_other_user_project(self, client, admin_token, user_token):
        """User should not connect to another user's project (close code 4003)."""
        resp = client.post(
            "/api/projects",
            headers=auth_header(admin_token),
            data={"project_name": "WS Test", "source_type": "upload"},
            files={"source_archive": ("t.zip", make_zip(), "application/zip")},
        )
        project_id = resp.json()["id"]

        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/api/projects/{project_id}/stream?token={user_token}") as ws:
                pass
        assert exc_info.value.code == 4003

    def test_ws_admin_can_connect_to_any_project(self, client, admin_token, user_token):
        """Admin should be able to connect to any project."""
        resp = client.post(
            "/api/projects",
            headers=auth_header(user_token),
            data={"project_name": "WS Test 2", "source_type": "upload"},
            files={"source_archive": ("t.zip", make_zip(), "application/zip")},
        )
        project_id = resp.json()["id"]

        with client.websocket_connect(f"/api/projects/{project_id}/stream?token={admin_token}") as ws:
            pass  # Connection accepted


# ── Report HTML Generation ───────────────────────────────────────

class TestReportHTML:
    @pytest.mark.asyncio
    async def test_report_writer_generates_html(self, mock_client, sample_project_dir, db_session, test_project):
        """Report writer should generate both content_md and content_html."""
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

        report = db_session.query(Report).filter(
            Report.project_id == test_project.id
        ).first()
        assert report is not None
        assert report.content_md is not None
        assert report.content_html is not None
        assert report.content_html.startswith("<pre>")
        assert report.content_html.endswith("</pre>")
        assert "<script>" not in report.content_html

    @pytest.mark.asyncio
    async def test_report_html_escapes_markdown(self, mock_client, sample_project_dir, db_session, test_project):
        """HTML output should properly escape any HTML characters in Markdown."""
        from app.services.agents.report_writer import ReportWriter
        from app.models import Report, Vulnerability
        import asyncio

        db_session.add(Vulnerability(
            project_id=test_project.id,
            vuln_type="xss",
            title="<script>alert('xss')</script>",
            risk_level="high",
            verify_status="verified",
        ))
        db_session.commit()

        agent = ReportWriter(mock_client)
        stop_event = asyncio.Event()

        await agent.run(
            test_project.id,
            sample_project_dir,
            stop_event,
            db_session,
        )

        report = db_session.query(Report).filter(
            Report.project_id == test_project.id
        ).first()
        assert "<script>" not in report.content_html
        assert "&lt;script&gt;" in report.content_html


# ── Report Download ──────────────────────────────────────────────

class TestReportDownload:
    def test_report_download_returns_md(self, client, user_token):
        """Report download should return .md content with correct headers."""
        # Create project via API
        resp = client.post(
            "/api/projects",
            headers=auth_header(user_token),
            data={"project_name": "Report DL Test", "source_type": "upload"},
            files={"source_archive": ("t.zip", make_zip(), "application/zip")},
        )
        project_id = resp.json()["id"]

        # Insert report directly via a fresh session
        from app.core.database import SessionLocal
        from app.models import Report
        db = SessionLocal()
        report = Report(
            project_id=project_id,
            content_md="# Test Report\n\nThis is a test.",
            content_html="<pre># Test Report\n\nThis is a test.</pre>",
        )
        db.add(report)
        db.commit()
        db.close()

        resp = client.get(
            f"/api/projects/{project_id}/report/download",
            headers=auth_header(user_token),
        )
        assert resp.status_code == 200
        assert "text/markdown" in resp.headers["content-type"]
        assert "attachment" in resp.headers.get("content-disposition", "")
        assert ".md" in resp.headers.get("content-disposition", "")
        assert "# Test Report" in resp.text
