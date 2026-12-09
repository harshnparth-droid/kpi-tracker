from datetime import date, datetime, timezone

from app.db import Session
from app.models import ActivityEntry, Sale, User
from app.periods import months_through, parse_month_key
from app.security import hash_password
from app.seed import seed_admin
from app.timeutil import now, to_naive_utc
from tests.conftest import csrf, login, signup


def test_months_through_keeps_every_month():
    months = months_through(date(2026, 11, 20), date(2026, 12, 9))
    assert months == [date(2026, 11, 1), date(2026, 12, 1)]
    assert parse_month_key("2026-11") == date(2026, 11, 1)
    assert parse_month_key("2026-13") is None
    assert parse_month_key("nope") is None


def _sale(username, when, ap_cents):
    user = Session.query(User).filter_by(username=username).one()
    stamp = to_naive_utc(now())
    aware = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    from zoneinfo import ZoneInfo

    eastern = aware.astimezone(ZoneInfo("America/New_York"))
    Session.add(
        Sale(
            user_id=user.id,
            submitted_at=to_naive_utc(aware),
            submitted_on=eastern.date(),
            carrier="Carrier",
            product="Term",
            ap_cents=ap_cents,
            created_at=stamp,
            updated_at=stamp,
        )
    )
    Session.add(
        ActivityEntry(
            user_id=user.id,
            entry_date=eastern.date(),
            dials=10,
            pickups=4,
            appointments=2,
            sits=1,
            notes="",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    Session.commit()


def test_past_months_stay_viewable_and_are_not_rolled_up(app, client):
    signup(client, "Amy", "Cole")
    with app.app_context():
        stamp = to_naive_utc(now())
        Session.add(
            User(
                username="ben",
                display_name="Ben Ortiz",
                password_hash=hash_password("team-test-password"),
                role="agent",
                is_active=True,
                created_at=stamp,
                updated_at=stamp,
            )
        )
        Session.commit()
        _sale("amy", datetime(2026, 11, 15, 15, 0, tzinfo=timezone.utc), 1_000_000)
        _sale("ben", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 100_000)
        stored = Session.query(Sale).count()

    november = client.get("/leaderboard?month=2026-11&metric=ap").get_data(as_text=True)
    assert 'data-user="amy" data-value="1000000"' in november
    assert 'data-user="ben" data-value="0"' in november
    assert "November 2026" in november

    december = client.get("/leaderboard?month=2026-12&metric=ap").get_data(as_text=True)
    assert 'data-user="ben" data-value="100000"' in december
    assert 'data-user="amy" data-value="0"' in december

    home = client.get("/?month=2026-11").get_data(as_text=True)
    assert "November 2026" in home
    assert "$10,000" in home
    assert "Final for this month" in home

    bonus = client.get("/bonus?month=2026-11").get_data(as_text=True)
    assert "Final AP" in bonus
    assert "$10,000" in bonus
    assert "19%" in bonus
    assert "$1,900" in bonus

    history = client.get("/months").get_data(as_text=True)
    assert "Monthly History" in history
    assert "November 2026" in history
    assert "December 2026" in history
    assert 'data-month="2026-11" data-user="amy"' in history
    assert 'data-month="2026-12" data-user="ben"' in history

    with app.app_context():
        assert Session.query(Sale).count() == stored
        seed_admin()
    client.post("/logout", data={"csrf_token": _token(client, "/")}, follow_redirects=True)
    login(client, "harsh", "admin-test-password")
    activity = client.get("/admin/export.csv?month=2026-11")
    assert activity.status_code == 200
    activity_text = activity.get_data(as_text=True)
    assert "2026-11-15" in activity_text
    assert "2026-12-09" not in activity_text
    sales = client.get("/admin/sales.csv?month=2026-12").get_data(as_text=True)
    assert "Ben Ortiz" in sales
    assert "Amy Cole" not in sales
    everything = client.get("/admin/export.csv").get_data(as_text=True)
    assert "2026-11-15" in everything
    assert "2026-12-09" in everything

    dashboard = client.get("/admin?month=2026-11").get_data(as_text=True)
    assert "November 2026" in dashboard
    assert "$10,000" in dashboard


def test_titles_use_kpi_tracker():
    from pathlib import Path

    pages = "\n".join(path.read_text(encoding="utf-8") for path in Path("app/templates").rglob("*.html"))
    lowered = pages.lower()
    assert "globe life" not in lowered
    assert "kpi tracker" in lowered
    readme = Path("README.md").read_text(encoding="utf-8").lower()
    assert "globe life" not in readme
    assert "florida team" not in readme


def _token(client, path):
    token, _response = csrf(client, path)
    return token
