import re
from datetime import datetime, timezone

import pytest

FROZEN = datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-test-password")
    monkeypatch.setenv("TEAM_PASSWORD", "team-test-password")
    monkeypatch.setenv("HASH_TIME_COST", "1")
    monkeypatch.setenv("HASH_MEMORY_COST", "8192")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    from app import create_app

    application = create_app(testing=True)
    application.config["NOW"] = lambda: FROZEN
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, path):
    response = client.get(path)
    text = response.get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', text)
    assert match, text
    return match.group(1), response


def login(client, username, password):
    token, _response = csrf(client, "/login")
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=True,
    )


def signup(client, first, last="", password="team-test-password"):
    token, _response = csrf(client, "/signup")
    return client.post(
        "/signup",
        data={
            "first_name": first,
            "last_name": last,
            "team_password": password,
            "csrf_token": token,
        },
        follow_redirects=True,
    )
