from helpers import auth_header


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_root(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "message" in resp.json()


def test_init_creates_admin_and_demo(client):
    resp = client.post("/api/system/init")
    assert resp.status_code == 200
    assert resp.json()["admin_created"] is True


def test_init_idempotent(client):
    client.post("/api/system/init")
    resp = client.post("/api/system/init")
    assert resp.json()["admin_created"] is False


def test_login_success(client):
    client.post("/api/system/init")
    resp = client.post("/api/system/login", json={"username": "admin", "password": "Admin@123"})
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["user"]["username"] == "admin"
    assert data["user"]["role"] == "admin"


def test_login_wrong_password(client):
    client.post("/api/system/init")
    resp = client.post("/api/system/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


def test_login_nonexistent_user(client):
    client.post("/api/system/init")
    resp = client.post("/api/system/login", json={"username": "nobody", "password": "x"})
    assert resp.status_code == 401


def test_me_returns_current_user(client, admin_token):
    resp = client.get("/api/system/me", headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["username"] == "admin"
    assert resp.json()["role"] == "admin"


def test_me_requires_auth(client):
    resp = client.get("/api/system/me")
    assert resp.status_code == 401


def test_me_invalid_token(client):
    resp = client.get("/api/system/me", headers={"Authorization": "Bearer invalid"})
    assert resp.status_code == 401


def test_admin_config_requires_admin(client, user_token):
    resp = client.get("/api/system/config", headers=auth_header(user_token))
    assert resp.status_code == 403


def test_admin_config_success(client, admin_token):
    resp = client.get("/api/system/config", headers=auth_header(admin_token))
    assert resp.status_code == 200
    data = resp.json()
    assert "timeout_seconds" in data
    assert "deepseek_configured" in data


def test_admin_config_update(client, admin_token):
    resp = client.put(
        "/api/system/config",
        headers=auth_header(admin_token),
        json={"timeout_seconds": "300"},
    )
    assert resp.status_code == 200
    assert resp.json()["timeout_seconds"] == "300"


def test_config_test_placeholder(client, admin_token):
    resp = client.post("/api/system/config/test", headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert "success" in resp.json()
