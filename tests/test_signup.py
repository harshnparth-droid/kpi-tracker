from app.db import Session
from app.models import User
from app.security import verify_password
from tests.conftest import csrf, login, signup


def test_signup_creates_active_agent_on_leaderboard(client):
    response = signup(client, "Maria", "Lopez")
    assert response.status_code == 200
    page = client.get("/leaderboard")
    text = page.get_data(as_text=True)
    assert 'data-user="maria"' in text
    assert "Maria Lopez" in text
    with client.application.app_context():
        user = Session.query(User).filter_by(username="maria").one()
        assert user.role == "agent"
        assert user.is_active is True
        assert user.password_hash != "team-test-password"
        assert verify_password(user.password_hash, "team-test-password")


def test_signup_disabled_without_team_password(client):
    client.application.config["TEAM_PASSWORD"] = None
    page = client.get("/signup")
    assert page.status_code == 200
    assert "disabled" in page.get_data(as_text=True).lower()
    token, _response = csrf(client, "/signup")
    response = client.post(
        "/signup",
        data={
            "first_name": "Elena",
            "last_name": "Voss",
            "team_password": "team-test-password",
            "csrf_token": token,
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "disabled" in response.get_data(as_text=True).lower()
    with client.application.app_context():
        assert Session.query(User).filter_by(username="elena").one_or_none() is None


def test_app_starts_without_team_password(tmp_path, monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.delenv("TEAM_PASSWORD", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'none.db'}")
    from app import create_app

    application = create_app(testing=True)
    assert application.config["TEAM_PASSWORD"] is None
    client = application.test_client()
    response = client.get("/signup")
    assert response.status_code == 200
    assert "disabled" in response.get_data(as_text=True).lower()


def test_signup_rejects_wrong_team_password(client):
    response = signup(client, "Elena", password="nope")
    assert "team password" in response.get_data(as_text=True).lower()
    assert client.get("/leaderboard").status_code == 302


def test_signup_duplicate_asks_for_harsh(client):
    signup(client, "Maria", "Lopez")
    client.post("/logout", data={"csrf_token": _token(client, "/")}, follow_redirects=True)
    response = signup(client, "maria", "Other")
    text = response.get_data(as_text=True)
    assert "already taken" in text.lower()
    assert "Harsh" in text


def test_signup_cannot_create_harsh(client):
    response = signup(client, "Harsh", "Patel")
    assert "reserved" in response.get_data(as_text=True).lower()
    with client.application.app_context():
        assert Session.query(User).filter_by(username="harsh").one_or_none() is None


def test_signup_ignores_posted_admin_role(client):
    token, _response = csrf(client, "/signup")
    client.post(
        "/signup",
        data={
            "first_name": "Ivy",
            "last_name": "Ng",
            "team_password": "team-test-password",
            "role": "admin",
            "csrf_token": token,
        },
        follow_redirects=True,
    )
    with client.application.app_context():
        user = Session.query(User).filter_by(username="ivy").one()
        assert user.role == "agent"


def test_admin_reset_uses_team_password(app, client):
    from app.seed import seed_admin

    with app.app_context():
        seed_admin()
    signup(client, "Omar", "Diaz")
    client.post("/logout", data={"csrf_token": _token(client, "/")}, follow_redirects=True)
    login(client, "harsh", "admin-test-password")
    with app.app_context():
        omar = Session.query(User).filter_by(username="omar").one()
        omar_id = omar.id
        omar.password_hash = __import__("app.security", fromlist=["hash_password"]).hash_password("OldPass99")
        Session.commit()
    token, _response = csrf(client, "/admin/agents")
    client.post(f"/admin/agents/{omar_id}/reset-password", data={"csrf_token": token}, follow_redirects=True)
    client.post("/logout", data={"csrf_token": _token(client, "/admin")}, follow_redirects=True)
    response = login(client, "omar", "team-test-password")
    assert "Daily Tracker" in response.get_data(as_text=True)


def _token(client, path):
    token, _response = csrf(client, path)
    return token
