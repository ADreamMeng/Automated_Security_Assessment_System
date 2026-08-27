from helpers import auth_header, make_zip


def _create_project(client, token, name="ResTest"):
    zip_buf = make_zip()
    resp = client.post(
        "/api/projects",
        headers=auth_header(token),
        data={"project_name": name, "source_type": "upload"},
        files={"source_archive": ("t.zip", zip_buf, "application/zip")},
    )
    return resp.json()["id"]


def test_stages_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/stages", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_workers_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/workers", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_vulnerabilities_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/vulnerabilities", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_vulnerabilities_with_filter(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(
        f"/api/projects/{pid}/vulnerabilities?risk_level=critical",
        headers=auth_header(user_token),
    )
    assert resp.status_code == 200


def test_attack_paths_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/attack-paths", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_report_not_found(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/report", headers=auth_header(user_token))
    assert resp.status_code == 404


def test_report_download_not_found(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/report/download", headers=auth_header(user_token))
    assert resp.status_code == 404


def test_logs_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/logs", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_messages_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/messages", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_resources_empty(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/resources", headers=auth_header(user_token))
    assert resp.status_code == 200
    assert resp.json() == []


def test_logs_after_id(client, user_token):
    pid = _create_project(client, user_token)
    resp = client.get(f"/api/projects/{pid}/logs?after_id=0", headers=auth_header(user_token))
    assert resp.status_code == 200
