def test_health_without_auth(client):
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert set(payload) == {"ok", "db", "version"}
    assert payload["ok"] is True
    assert payload["db"] == "ok"
    assert isinstance(payload["version"], str)
    assert "password" not in response.get_data(as_text=True).lower()


def test_health_hides_db_errors(client, monkeypatch):
    def explode(*_args, **_kwargs):
        raise RuntimeError("password=super-secret host=db.internal")

    monkeypatch.setattr("app.routes.health.Session.execute", explode)
    response = client.get("/health")
    assert response.status_code == 503
    payload = response.get_json()
    assert payload == {"ok": False, "db": "error", "version": payload["version"]}
    body = response.get_data(as_text=True)
    assert "super-secret" not in body
    assert "db.internal" not in body
