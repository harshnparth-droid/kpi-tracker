from datetime import date, datetime, timezone

from app.db import Session
from app.models import ActivityEntry, Goal, Sale, User
from app.stats import day_sales
from app.timeutil import now, today_et, to_naive_utc
from tests.conftest import csrf, signup


def _token(client):
    token, _response = csrf(client, "/")
    return token


def _post(client, token, action, day="2026-12-09", **extra):
    data = {"csrf_token": token, "entry_date": day, "action": action, **extra}
    return client.post("/tally", data=data, follow_redirects=True)


def test_tally_saves_each_tap_and_stops_at_zero(app, client):
    signup(client, "Ada", "Test")
    token = _token(client)
    page = _post(client, token, "dials:add:5").get_data(as_text=True)
    assert 'data-count="dials">5' in page
    page = _post(client, token, "dials:inc").get_data(as_text=True)
    assert 'data-count="dials">6' in page
    page = _post(client, token, "pickups:dec").get_data(as_text=True)
    assert 'data-count="pickups">0' in page
    assert 'data-dec="pickups"' in page
    assert "disabled" in page
    _post(client, token, "appointments:inc")
    _post(client, token, "sits:add:3")
    with app.app_context():
        user = Session.query(User).filter_by(username="ada").one()
        entry = Session.query(ActivityEntry).filter_by(user_id=user.id).one()
        assert entry.entry_date.isoformat() == "2026-12-09"
        assert (entry.dials, entry.pickups, entry.appointments, entry.sits) == (6, 0, 1, 0)
    refused = _post(client, token, "dials:inc", day="2026-12-10")
    assert "not available" in refused.get_data(as_text=True).lower()
    with app.app_context():
        user = Session.query(User).filter_by(username="ada").one()
        assert Session.query(ActivityEntry).filter_by(user_id=user.id).count() == 1


def test_tally_closes_and_ap_update_sales_and_leaderboard(app, client):
    signup(client, "Bea", "Test")
    with app.app_context():
        user = Session.query(User).filter_by(username="bea").one()
        stamp = to_naive_utc(now())
        Session.add(
            Sale(
                user_id=user.id,
                submitted_at=stamp,
                submitted_on=date(2026, 12, 9),
                carrier="Existing",
                product="Term",
                ap_cents=400_000,
                created_at=stamp,
                updated_at=stamp,
            )
        )
        Session.commit()
    first = client.get("/?date=2026-12-09").get_data(as_text=True)
    assert 'data-count="closes">1' in first
    assert 'value="4,000"' in first
    token = _token(client)
    bumped = _post(client, token, "closes:inc").get_data(as_text=True)
    assert 'data-count="closes">2' in bumped
    saved = _post(client, token, "ap:set", ap="2500").get_data(as_text=True)
    assert 'value="2,500"' in saved
    with app.app_context():
        user = Session.query(User).filter_by(username="bea").one()
        assert day_sales(user.id, date(2026, 12, 9)) == (2, 250_000)
    board = client.get("/leaderboard?period=today&metric=ap").get_data(as_text=True)
    assert 'data-user="bea"' in board
    assert "$2,500" in board
    _post(client, token, "closes:dec")
    with app.app_context():
        user = Session.query(User).filter_by(username="bea").one()
        assert day_sales(user.id, date(2026, 12, 9))[0] == 1


def test_week_goal_draws_a_thin_bar(app, client):
    signup(client, "Cy", "Test")
    with app.app_context():
        user = Session.query(User).filter_by(username="cy").one()
        Session.add(Goal(user_id=user.id, period="week", metric="dials", target=10))
        Session.commit()
    token = _token(client)
    page = _post(client, token, "dials:add:5").get_data(as_text=True)
    assert 'data-bar="dials"' in page
    assert 'style="width: 50%"' in page


def test_upgrade_does_not_drop_rows(app):
    from app.migrate import upgrade

    with app.app_context():
        stamp = to_naive_utc(now())
        user = User(
            username="keepme",
            display_name="Keep Me",
            password_hash="stored-hash",
            role="agent",
            is_active=True,
            created_at=stamp,
            updated_at=stamp,
        )
        Session.add(user)
        Session.commit()
        user_id = user.id
        upgrade()
        kept = Session.get(User, user_id)
        assert kept is not None
        assert kept.display_name == "Keep Me"


def test_tally_day_resets_at_midnight_eastern_and_keeps_history(app, client):
    app.config["NOW"] = lambda: datetime(2026, 12, 10, 4, 30, tzinfo=timezone.utc)
    with app.app_context():
        assert today_et().isoformat() == "2026-12-09"
    signup(client, "Ada", "Test")
    page = client.get("/").get_data(as_text=True)
    assert 'value="2026-12-09"' in page
    assert 'max="2026-12-09"' in page
    token = _token(client)
    _post(client, token, "dials:add:10", day="2026-12-09")
    _post(client, token, "closes:inc", day="2026-12-09")

    app.config["NOW"] = lambda: datetime(2026, 12, 10, 4, 59, tzinfo=timezone.utc)
    with app.app_context():
        assert today_et().isoformat() == "2026-12-09"
    late = client.get("/").get_data(as_text=True)
    assert 'value="2026-12-09"' in late
    assert 'data-count="dials">10' in late

    app.config["NOW"] = lambda: datetime(2026, 12, 10, 5, 0, tzinfo=timezone.utc)
    with app.app_context():
        assert today_et().isoformat() == "2026-12-10"
    fresh = client.get("/").get_data(as_text=True)
    assert 'value="2026-12-10"' in fresh
    assert 'max="2026-12-10"' in fresh
    assert 'data-count="dials">0' in fresh
    assert 'data-count="closes">0' in fresh
    _post(client, token, "dials:inc", day="2026-12-11")
    kept = client.get("/?date=2026-12-09").get_data(as_text=True)
    assert 'data-count="dials">10' in kept
    assert 'data-count="closes">1' in kept
    _post(client, token, "dials:add:3", day="2026-12-10")
    with app.app_context():
        user = Session.query(User).filter_by(username="ada").one()
        rows = (
            Session.query(ActivityEntry)
            .filter_by(user_id=user.id)
            .order_by(ActivityEntry.entry_date.asc())
            .all()
        )
        assert [(row.entry_date.isoformat(), row.dials) for row in rows] == [
            ("2026-12-09", 10),
            ("2026-12-10", 3),
        ]
        assert day_sales(user.id, date(2026, 12, 9))[0] == 1
        assert day_sales(user.id, date(2026, 12, 10))[0] == 0

    app.config["NOW"] = lambda: datetime(2026, 7, 10, 3, 59, tzinfo=timezone.utc)
    with app.app_context():
        assert today_et().isoformat() == "2026-07-09"
    app.config["NOW"] = lambda: datetime(2026, 7, 10, 4, 0, tzinfo=timezone.utc)
    with app.app_context():
        assert today_et().isoformat() == "2026-07-10"
