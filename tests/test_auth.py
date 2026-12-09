from app.models import User
from app.security import verify_password
from app.seed import seed_admin
from tests.conftest import login, signup


def test_seed_requires_admin_password(app, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with app.app_context():
        try:
            seed_admin()
        except SystemExit as exc:
            assert "ADMIN_PASSWORD" in str(exc)
        else:
            raise AssertionError("seed should require ADMIN_PASSWORD")


def test_admin_password_comes_from_env_not_team_password(app):
    with app.app_context():
        user = seed_admin()
        assert user.username == "harsh"
        assert user.display_name == "Harsh Patel"
        assert user.role == "admin"
        assert user.password_hash != "admin-test-password"
        assert verify_password(user.password_hash, "admin-test-password")
        assert not verify_password(user.password_hash, "team-test-password")


def test_login_is_case_insensitive(app, client):
    with app.app_context():
        seed_admin()
    response = login(client, "Harsh", "admin-test-password")
    assert response.status_code == 200
    assert "Daily Tracker" in response.get_data(as_text=True)


def test_bad_password_and_lockout(app, client):
    with app.app_context():
        seed_admin()
    for _ in range(4):
        response = login(client, "harsh", "wrong-password")
        assert "incorrect" in response.get_data(as_text=True).lower()
    response = login(client, "harsh", "wrong-password")
    assert "too many" in response.get_data(as_text=True).lower()
    locked = login(client, "harsh", "admin-test-password")
    assert "too many" in locked.get_data(as_text=True).lower()


def test_agent_cannot_open_admin_pages(app, client):
    signup(client, "Maria", "Lopez")
    for path in ("/admin", "/admin/status", "/admin/agents", "/admin/export.csv"):
        response = client.get(path)
        assert response.status_code == 403


def test_inactive_agent_cannot_login(app, client):
    signup(client, "Luis", "Ortega")
    client.post("/logout", data=_csrf(client), follow_redirects=True)
    with app.app_context():
        user = User.query if False else None
        from app.db import Session

        user = Session.query(User).filter_by(username="luis").one()
        user.is_active = False
        Session.commit()
    response = login(client, "luis", "team-test-password")
    assert "inactive" in response.get_data(as_text=True).lower()


def test_change_password(app, client):
    signup(client, "Nora", "Kim")
    token = _token(client, "/account/password")
    response = client.post(
        "/account/password",
        data={
            "csrf_token": token,
            "current_password": "team-test-password",
            "new_password": "NewPass1",
            "confirm_password": "NewPass1",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    client.post("/logout", data={"csrf_token": _token(client, "/")}, follow_redirects=True)
    denied = login(client, "nora", "team-test-password")
    assert "incorrect" in denied.get_data(as_text=True).lower()
    allowed = login(client, "NORA", "NewPass1")
    assert "Daily Tracker" in allowed.get_data(as_text=True)


def _token(client, path):
    from tests.conftest import csrf

    token, _response = csrf(client, path)
    return token


def _csrf(client):
    return {"csrf_token": _token(client, "/")}
