"""Register, login, /auth/me, tokens, roles."""
import psycopg


def test_register_creates_a_driver(client):
    r = client.post("/auth/register", json={"email": "ravi@demo.in", "password": "secret123", "name": "Ravi"})
    assert r.status_code == 201, f"register should return 201, got {r.status_code}: {r.text}"
    body = r.json()
    assert body["role"] == "driver", f"self-register must always make a driver, got {body}"
    assert body["email"] == "ravi@demo.in" and "password_hash" not in body, f"bad user body: {body}"


def test_register_ignores_role_sent_in_body(client):
    r = client.post("/auth/register",
                    json={"email": "sneaky@demo.in", "password": "secret123", "name": "S", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "driver", f"role in body must be ignored, got {r.text}"


def test_register_duplicate_email_returns_409(client):
    body = {"email": "dup@demo.in", "password": "secret123", "name": "A"}
    client.post("/auth/register", json=body)
    r = client.post("/auth/register", json={**body, "email": "DUP@demo.in"})
    assert r.status_code == 409, f"same email (any case) twice should be 409, got {r.status_code}: {r.text}"
    assert "error" in r.json(), f"errors must be {{'error': ...}}, got {r.json()}"


def test_register_bad_email_returns_422(client):
    r = client.post("/auth/register", json={"email": "not-an-email", "password": "secret123", "name": "A"})
    assert r.status_code == 422, f"bad email should be 422, got {r.status_code}"
    assert "error" in r.json(), f"422 must also be {{'error': ...}}, got {r.json()}"


def test_register_weak_password_returns_422(client):
    r = client.post("/auth/register", json={"email": "weak@demo.in", "password": "123", "name": "A"})
    assert r.status_code == 422, f"password shorter than 8 should be 422, got {r.status_code}"


def test_login_wrong_password_returns_401(client, make_user):
    u = make_user()
    r = client.post("/auth/login", json={"email": u["email"], "password": "wrong-pass"})
    assert r.status_code == 401, f"wrong password should be 401, got {r.status_code}"
    assert "error" in r.json()


def test_login_unknown_email_returns_401(client):
    r = client.post("/auth/login", json={"email": "nobody@demo.in", "password": "secret123"})
    assert r.status_code == 401, f"unknown email should be 401, got {r.status_code}"


def test_login_right_password_returns_token_and_user(client, make_user):
    u = make_user(role="inspector")
    r = client.post("/auth/login", json={"email": u["email"], "password": u["password"]})
    assert r.status_code == 200, f"right password should log in, got {r.status_code}: {r.text}"
    body = r.json()
    assert body["access_token"] and body["token_type"] == "bearer", f"no token in {body}"
    assert body["user"]["role"] == "inspector" and body["user"]["id"] == u["id"], f"wrong user: {body}"


def test_me_with_token_returns_user(client, make_user, auth_header):
    u = make_user()
    r = client.get("/auth/me", headers=auth_header(u))
    assert r.status_code == 200, f"/auth/me with token should be 200, got {r.status_code}: {r.text}"
    assert r.json()["email"] == u["email"], f"/auth/me returned the wrong user: {r.json()}"


def test_no_token_returns_401(client):
    r = client.get("/auth/me")
    assert r.status_code == 401, f"no token should be 401 (not 403), got {r.status_code}"
    assert "error" in r.json()


def test_bad_token_returns_401(client):
    r = client.get("/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401, f"garbage token should be 401, got {r.status_code}"


def test_inactive_user_with_old_token_returns_401(client, make_user, auth_header, db):
    u = make_user()
    h = auth_header(u)
    db.execute("UPDATE users SET is_active = false WHERE id = %s", (u["id"],))
    r = client.get("/auth/me", headers=h)
    assert r.status_code == 401, f"deactivated user's token must stop working, got {r.status_code}"


def test_inactive_user_cannot_log_in(client, make_user):
    u = make_user(is_active=False)
    r = client.post("/auth/login", json={"email": u["email"], "password": u["password"]})
    assert r.status_code == 401, f"inactive user login should be 401, got {r.status_code}"


def test_password_is_stored_hashed(client, test_db):
    client.post("/auth/register", json={"email": "hash@demo.in", "password": "secret123", "name": "H"})
    with psycopg.connect(test_db) as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE email = 'hash@demo.in'").fetchone()[0]
    assert stored != "secret123" and "secret123" not in stored, "password must never be stored as plain text"
    assert stored.startswith("$2"), f"expected a bcrypt hash, got {stored[:10]}..."


def test_server_error_is_json_500(monkeypatch):
    """A crash must still answer {"error": ...} (here: JWT_SECRET missing -> login cannot sign a token)."""
    from fastapi.testclient import TestClient

    from app.config import settings
    from main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        c.post("/auth/register", json={"email": "e500@demo.in", "password": "secret123", "name": "E"})
        monkeypatch.setattr(settings, "jwt_secret", "")
        r = c.post("/auth/login", json={"email": "e500@demo.in", "password": "secret123"})
    assert r.status_code == 500 and r.json() == {"error": "internal error"}, f"got {r.status_code} {r.text}"
