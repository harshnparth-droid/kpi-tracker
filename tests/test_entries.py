from datetime import datetime
from zoneinfo import ZoneInfo

from app.db import Session
from app.models import ActivityEntry, Sale, User
from app.stats import day_sales
from tests.conftest import csrf, signup

ET = ZoneInfo("America/New_York")


def _token(client, path):
    token, _response = csrf(client, path)
    return token


def test_activity_upsert_and_derived_closes(app, client):
    signup(client, "Maya", "Shah")
    token = _token(client, "/activity")
    first = client.post(
        "/activity",
        data={
            "csrf_token": token,
            "entry_date": "2026-12-09",
            "dials": "20",
            "pickups": "8",
            "appointments": "3",
            "sits": "2",
            "closes": "99",
            "ap": "99999",
            "notes": "morning",
        },
        follow_redirects=True,
    )
    assert first.status_code == 200
    token = _token(client, "/activity?date=2026-12-09")
    client.post(
        "/activity",
        data={
            "csrf_token": token,
            "entry_date": "2026-12-09",
            "dials": "25",
            "pickups": "9",
            "appointments": "4",
            "sits": "2",
            "notes": "updated",
        },
        follow_redirects=True,
    )
    token = _token(client, "/sales/new")
    client.post(
        "/sales/new",
        data={
            "csrf_token": token,
            "submitted_at": "2026-12-09T10:15",
            "carrier": "Globe",
            "product": "Term",
            "ap": "4000",
            "client_name": "A",
        },
        follow_redirects=True,
    )
    token = _token(client, "/sales/new")
    saved = client.post(
        "/sales/new",
        data={
            "csrf_token": token,
            "submitted_at": "2026-12-09T11:00",
            "carrier": "Globe",
            "product": "Whole",
            "ap": "6000",
        },
        follow_redirects=True,
    )
    assert "3,900" not in saved.get_data(as_text=True) or "upfront" in saved.get_data(as_text=True).lower()
    page = client.get("/activity?date=2026-12-09")
    text = page.get_data(as_text=True)
    assert ">2<" in text or 'data-count="sits">2' in text
    assert 'value="10,000"' in text
    with app.app_context():
        user = Session.query(User).filter_by(username="maya").one()
        rows = Session.query(ActivityEntry).filter_by(user_id=user.id).all()
        assert len(rows) == 1
        assert rows[0].dials == 25
        assert not hasattr(rows[0], "closes") or "closes" not in rows[0].__table__.columns
        assert day_sales(user.id, rows[0].entry_date) == (2, 1_000_000)


def test_agent_cannot_log_for_someone_else(app, client):
    signup(client, "Maya", "Shah")
    with app.app_context():
        from app.security import hash_password
        from app.timeutil import to_naive_utc, now

        stamp = to_naive_utc(now())
        other = User(
            username="leo",
            display_name="Leo Park",
            password_hash=hash_password("team-test-password"),
            role="agent",
            is_active=True,
            created_at=stamp,
            updated_at=stamp,
        )
        Session.add(other)
        Session.commit()
        other_id = other.id
    token = _token(client, "/activity")
    denied = client.post(
        "/activity",
        data={
            "csrf_token": token,
            "user_id": other_id,
            "entry_date": "2026-12-09",
            "dials": "5",
            "pickups": "1",
            "appointments": "1",
            "sits": "1",
        },
    )
    assert denied.status_code == 403
    token = _token(client, "/sales/new")
    denied_sale = client.post(
        "/sales/new",
        data={
            "csrf_token": token,
            "user_id": other_id,
            "submitted_at": "2026-12-09T09:00",
            "carrier": "X",
            "product": "Y",
            "ap": "1000",
        },
    )
    assert denied_sale.status_code == 403
    with app.app_context():
        assert Session.query(ActivityEntry).filter_by(user_id=other_id).count() == 0
        assert Session.query(Sale).filter_by(user_id=other_id).count() == 0


def test_sale_payday_follows_submitted_at(app, client):
    signup(client, "Maya", "Shah")
    token = _token(client, "/sales/new")
    response = client.post(
        "/sales/new",
        data={
            "csrf_token": token,
            "submitted_at": "2026-12-09T16:00",
            "carrier": "Globe",
            "product": "Term",
            "ap": "10000",
        },
        follow_redirects=True,
    )
    text = response.get_data(as_text=True)
    assert "You just earned about $3,900 upfront" in text
    assert "Fri Dec 18, 2026" in text
    with app.app_context():
        sale = Session.query(Sale).one()
        submitted = sale.submitted_at.replace(tzinfo=datetime.now().astimezone().tzinfo)
        # stored naive UTC: 16:00 EST is 21:00 UTC
        assert sale.submitted_at.hour == 21
        assert sale.submitted_on.isoformat() == "2026-12-09"
    home = client.get("/").get_data(as_text=True)
    assert "Daily Tracker" in home
    assert 'value="10,000"' in home


def test_early_wednesday_sale_pays_this_friday(client):
    signup(client, "Maya", "Shah")
    token = _token(client, "/sales/new")
    client.post(
        "/sales/new",
        data={
            "csrf_token": token,
            "submitted_at": "2026-12-09T15:59",
            "carrier": "Globe",
            "product": "Term",
            "ap": "1000",
        },
        follow_redirects=True,
    )
    text = client.get("/sales").get_data(as_text=True)
    assert "Fri Dec 11, 2026" in text
