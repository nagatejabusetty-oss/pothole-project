def test_health_returns_ok(client):
    r = client.get("/health")
    assert r.status_code == 200, f"/health should return 200, got {r.status_code}: {r.text}"
    assert r.json() == {"status": "ok"}, f"/health body should be {{'status': 'ok'}}, got {r.json()}"
