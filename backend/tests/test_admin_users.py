"""Admin user management + role checks."""


def test_driver_calling_admin_route_returns_403(client, make_user, auth_header):
    r = client.get("/admin/users", headers=auth_header(make_user("driver")))
    assert r.status_code == 403, f"driver on an admin route should be 403, got {r.status_code}"
    assert "error" in r.json()


def test_inspector_calling_admin_route_returns_403(client, make_user, auth_header):
    r = client.get("/admin/users", headers=auth_header(make_user("inspector")))
    assert r.status_code == 403, f"inspector on an admin route should be 403, got {r.status_code}"


def test_admin_creates_inspector(client, make_user, auth_header):
    h = auth_header(make_user("admin"))
    r = client.post("/admin/users", headers=h,
                    json={"email": "insp@demo.in", "password": "secret123", "name": "Meena", "role": "inspector"})
    assert r.status_code == 201, f"admin should create an inspector, got {r.status_code}: {r.text}"
    assert r.json()["role"] == "inspector"
    login = client.post("/auth/login", json={"email": "insp@demo.in", "password": "secret123"})
    assert login.status_code == 200, "the new inspector should be able to log in"


def test_admin_create_user_duplicate_email_returns_409(client, make_user, auth_header):
    admin = make_user("admin")
    r = client.post("/admin/users", headers=auth_header(admin),
                    json={"email": admin["email"], "password": "secret123", "name": "X", "role": "inspector"})
    assert r.status_code == 409, f"duplicate email should be 409, got {r.status_code}"


def test_admin_create_user_bad_role_returns_422(client, make_user, auth_header):
    r = client.post("/admin/users", headers=auth_header(make_user("admin")),
                    json={"email": "x@demo.in", "password": "secret123", "name": "X", "role": "superuser"})
    assert r.status_code == 422, f"unknown role should be 422, got {r.status_code}"


def test_driver_cannot_create_users(client, make_user, auth_header):
    r = client.post("/admin/users", headers=auth_header(make_user("driver")),
                    json={"email": "x@demo.in", "password": "secret123", "name": "X", "role": "admin"})
    assert r.status_code == 403, f"driver creating a user should be 403, got {r.status_code}"


def test_admin_lists_users(client, make_user, auth_header):
    admin = make_user("admin")
    make_user("driver")
    r = client.get("/admin/users", headers=auth_header(admin))
    assert r.status_code == 200
    roles = sorted(u["role"] for u in r.json())
    assert roles == ["admin", "driver"], f"expected both users, got {r.json()}"


def test_admin_deactivates_user_and_their_token_stops_working(client, make_user, auth_header):
    admin, driver = make_user("admin"), make_user("driver")
    dh = auth_header(driver)
    r = client.patch(f"/admin/users/{driver['id']}", headers=auth_header(admin), json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False, f"deactivate failed: {r.status_code} {r.text}"
    assert client.get("/auth/me", headers=dh).status_code == 401, "deactivated driver's token must stop working"


def test_admin_patch_unknown_user_returns_404(client, make_user, auth_header):
    r = client.patch("/admin/users/99999", headers=auth_header(make_user("admin")), json={"is_active": False})
    assert r.status_code == 404, f"unknown user should be 404, got {r.status_code}"
