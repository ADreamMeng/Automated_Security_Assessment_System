from helpers import auth_header, make_malicious_zip, make_zip


def test_create_project_upload(client, user_token):
    zip_buf = make_zip({"app.py": "print('hi')"})
    resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "Test Proj", "source_type": "upload", "task_content": "scan me"},
        files={"source_archive": ("test.zip", zip_buf, "application/zip")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["project_name"] == "Test Proj"
    assert data["status"] == "created"


def test_create_project_requires_name(client, user_token):
    resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "", "source_type": "upload"},
    )
    assert resp.status_code == 422  # validation error


def test_create_project_upload_requires_zip(client, user_token):
    resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "NoZip", "source_type": "upload"},
    )
    assert resp.status_code == 400
    assert "ZIP" in resp.json()["detail"]


def test_create_project_rejects_malicious_zip(client, user_token):
    zip_buf = make_malicious_zip()
    resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "Evil", "source_type": "upload"},
        files={"source_archive": ("evil.zip", zip_buf, "application/zip")},
    )
    assert resp.status_code == 400
    assert "Unsafe path" in resp.json()["detail"]


def test_list_projects_only_own(client, user_token, admin_token):
    zip_buf = make_zip()
    client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "UserProj", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    resp = client.get("/api/projects", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["project_name"] == "UserProj"
    # admin sees all projects (by design)
    resp = client.get("/api/projects", headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_admin_sees_all_projects(client, user_token, admin_token):
    zip_buf = make_zip()
    client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "UserProj", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    resp = client.get("/api/projects", headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_get_project_detail(client, user_token):
    zip_buf = make_zip()
    create_resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "Detail", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    pid = create_resp.json()["id"]
    resp = client.get(f"/api/projects/{pid}", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json()["project_name"] == "Detail"
    assert "summary" in resp.json()


def test_get_project_not_found(client, user_token):
    resp = client.get("/api/projects/9999", headers=auth_header(user_token))
    assert resp.status_code == 404


def test_delete_project(client, user_token):
    zip_buf = make_zip()
    create_resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "Del", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    pid = create_resp.json()["id"]
    resp = client.delete(f"/api/projects/{pid}", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True
    resp = client.get(f"/api/projects/{pid}", headers=auth_header(user_token))
    assert resp.status_code == 404


def test_delete_project_preserves_audit(client, user_token):
    zip_buf = make_zip()
    create_resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "AuditDel", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    pid = create_resp.json()["id"]
    client.delete(f"/api/projects/{pid}", headers=auth_header(user_token))
    from app.core.database import SessionLocal
    from app.models import AuditLog
    db = SessionLocal()
    try:
        logs = db.query(AuditLog).filter(AuditLog.action == "project_delete").all()
        assert len(logs) == 1
        assert logs[0].project_id_snapshot == pid
        assert logs[0].project_name_snapshot == "AuditDel"
    finally:
        db.close()


def test_start_stop_project(client, user_token):
    from app.core.config import settings
    from unittest.mock import patch, AsyncMock, MagicMock

    original_key = settings.DEEPSEEK_API_KEY
    settings.DEEPSEEK_API_KEY = "test-fake-key"
    try:
        zip_buf = make_zip()
        create_resp = client.post(
            "/api/projects",
            headers=auth_header(user_token),
            data={"project_name": "SS", "source_type": "upload"},
            files={"source_archive": ("t.zip", zip_buf, "application/zip")},
        )
        pid = create_resp.json()["id"]

        # Mock the scheduler to avoid running the real pipeline and verify that
        # stop signals the same instance that owns the started task.
        scheduler = MagicMock()
        scheduler.start = AsyncMock()
        with patch("app.services.scheduler.ProjectScheduler", return_value=scheduler):
            resp = client.post(f"/api/projects/{pid}/start", headers=auth_header(user_token))
            assert resp.status_code == 200
            assert resp.json()["status"] == "running"

            resp = client.post(f"/api/projects/{pid}/stop", headers=auth_header(user_token))
            assert resp.status_code == 200
            assert resp.json()["status"] == "stopped"
            scheduler.stop.assert_called_once_with(pid)
    finally:
        settings.DEEPSEEK_API_KEY = original_key


def test_double_start_rejected(client, user_token):
    zip_buf = make_zip()
    create_resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "DS", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    pid = create_resp.json()["id"]
    client.post(f"/api/projects/{pid}/start", headers=auth_header(user_token))
    resp = client.post(f"/api/projects/{pid}/start", headers=auth_header(user_token))
    assert resp.status_code == 400


def test_stop_not_running_rejected(client, user_token):
    zip_buf = make_zip()
    create_resp = client.post(
        "/api/projects",
        headers=auth_header(user_token),
        data={"project_name": "SNR", "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    pid = create_resp.json()["id"]
    resp = client.post(f"/api/projects/{pid}/stop", headers=auth_header(user_token))
    assert resp.status_code == 400


def test_unauthorized_access_other_project(client, user_token):
    resp = client.get("/api/projects/99999", headers=auth_header(user_token))
    assert resp.status_code == 404
