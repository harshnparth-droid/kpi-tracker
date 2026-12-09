from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app.db import Session
from app.models import ActivityEntry, Sale, User
from app.security import hash_password
from app.timeutil import now, to_naive_utc
from tests.conftest import signup

ET = ZoneInfo("America/New_York")


def _add_sale(username, submitted_at, ap_cents):
    user = Session.query(User).filter_by(username=username).one()
    stamp = to_naive_utc(now())
    aware = submitted_at if submitted_at.tzinfo else submitted_at.replace(tzinfo=timezone.utc)
    Session.add(
        Sale(
            user_id=user.id,
            submitted_at=to_naive_utc(aware),
            submitted_on=aware.astimezone(ET).date(),
            carrier="Globe",
            product="Term",
            ap_cents=ap_cents,
            created_at=stamp,
            updated_at=stamp,
        )
    )
    Session.commit()


def test_leaderboard_ranks_sales_and_hides_inactive(app, client):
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
        Session.add(
            User(
                username="inactive",
                display_name="Inactive Agent",
                password_hash=hash_password("team-test-password"),
                role="agent",
                is_active=False,
                created_at=stamp,
                updated_at=stamp,
            )
        )
        Session.commit()
        monday = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
        late = datetime(2026, 12, 9, 21, 30, tzinfo=timezone.utc)
        _add_sale("amy", monday, 500_000)
        _add_sale("ben", monday, 100_000)
        _add_sale("ben", late, 100_000)
        _add_sale("inactive", monday, 9_000_000)
    closes = client.get("/leaderboard?period=week&metric=closes").get_data(as_text=True)
    assert closes.find('data-user="ben"') < closes.find('data-user="amy"')
    assert 'data-user="inactive"' not in closes
    assert "Team Total" in closes
    assert 'data-stat="closes"' in closes
    ap = client.get("/leaderboard?period=week&metric=ap").get_data(as_text=True)
    assert ap.find('data-user="amy"') < ap.find('data-user="ben"')
    assert "place-1" in ap
    assert "place-2" in ap
    assert "$5,000" in ap
    assert "$2,000" in ap
    assert "$7,000" in ap


def _activity(username, day, dials, pickups, appointments, sits):
    user = Session.query(User).filter_by(username=username).one()
    stamp = to_naive_utc(now())
    Session.add(
        ActivityEntry(
            user_id=user.id,
            entry_date=day,
            dials=dials,
            pickups=pickups,
            appointments=appointments,
            sits=sits,
            notes="",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    Session.commit()


def _agent(app, username, display_name, active=True):
    stamp = to_naive_utc(now())
    Session.add(
        User(
            username=username,
            display_name=display_name,
            password_hash=hash_password(app.config["TEAM_PASSWORD"]),
            role="agent",
            is_active=active,
            created_at=stamp,
            updated_at=stamp,
        )
    )
    Session.commit()


def test_all_stats_table_sorts_by_ap_then_closes_then_dials(app, client):
    signup(client, "Ada", "Test")
    day = date(2026, 12, 9)
    with app.app_context():
        _agent(app, "bea", "Bea Test")
        _agent(app, "cy", "Cy Test")
        _agent(app, "dee", "Dee Test")
        _agent(app, "hidden", "Hidden Test", active=False)
        _activity("ada", day, 5, 1, 1, 0)
        _activity("bea", day, 40, 8, 3, 2)
        _activity("cy", day, 12, 3, 1, 1)
        _add_sale("ada", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 10_000)
        _add_sale("ada", datetime(2026, 12, 9, 16, 0, tzinfo=timezone.utc), 10_000)
        _add_sale("bea", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 20_000)
        _add_sale("cy", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 20_000)
        _add_sale("hidden", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 90_000)

    page = client.get("/leaderboard").get_data(as_text=True)
    assert "All stats" in page
    assert page.find('data-user="ada"') < page.find('data-user="bea"')
    assert page.find('data-user="bea"') < page.find('data-user="cy"')
    assert page.find('data-user="cy"') < page.find('data-user="dee"')
    assert 'data-user="dee" data-value="0"' in page
    assert 'data-user="hidden"' not in page
    assert "place-1" in page and "place-2" in page and "place-3" in page
    assert page.find("Team Total") > page.find('data-user="dee"')
    assert "$600" in page
    assert "metric=dials" in page
    assert "metric=pickups" in page
    assert "metric=appointments" in page
    assert "metric=sits" in page
    assert "metric=closes" in page
    assert "metric=ap" in page
    assert 'aria-sort="descending"' in page

    by_dials = client.get("/leaderboard?metric=dials").get_data(as_text=True)
    assert by_dials.find('data-user="bea"') < by_dials.find('data-user="cy"')
    assert by_dials.find('data-user="cy"') < by_dials.find('data-user="ada"')
    by_pickups = client.get("/leaderboard?metric=pickups").get_data(as_text=True)
    assert by_pickups.find('data-user="bea"') < by_pickups.find('data-user="cy"')
    month = client.get("/leaderboard?month=2026-12&metric=ap").get_data(as_text=True)
    assert "All stats" in month
    assert 'data-user="ada" data-value="20000"' in month
    assert "December 2026" in month
    history = client.get("/months").get_data(as_text=True)
    assert "Monthly History" in history
    assert 'data-month="2026-12" data-user="ada"' in history


def test_dials_leaderboard_ranks_only_dials(app, client):
    signup(client, "Amy", "Cole")
    with app.app_context():
        _agent(app, "ben", "Ben Ortiz")
        _activity("amy", date(2026, 12, 9), 5, 0, 0, 0)
        _activity("ben", date(2026, 12, 9), 30, 0, 0, 0)
        _activity("amy", date(2026, 12, 1), 100, 0, 0, 0)
        _add_sale("amy", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 900_000)
        _add_sale("ben", datetime(2026, 12, 9, 15, 0, tzinfo=timezone.utc), 10_000)
    dials_today = client.get("/leaderboard?view=dials&period=today").get_data(as_text=True)
    assert 'data-board="dials"' in dials_today
    assert dials_today.find('data-user="ben"') < dials_today.find('data-user="amy"')
    assert 'data-user="ben" data-value="30"' in dials_today
    assert 'data-user="amy" data-value="5"' in dials_today
    assert 'data-stat="closes"' not in dials_today
    assert "Today" in dials_today
    assert "This Week" in dials_today
    assert "This Month" in dials_today
    assert "This Year" in dials_today
    dials_week = client.get("/leaderboard?view=dials&period=week").get_data(as_text=True)
    assert dials_week.find('data-user="ben"') < dials_week.find('data-user="amy"')
    dials_month = client.get("/leaderboard?view=dials&period=month").get_data(as_text=True)
    assert dials_month.find('data-user="amy"') < dials_month.find('data-user="ben"')
    assert 'data-user="amy" data-value="105"' in dials_month
    dials_year = client.get("/leaderboard?view=dials&period=year").get_data(as_text=True)
    assert 'data-user="amy" data-value="105"' in dials_year
    stats = client.get("/leaderboard?period=today").get_data(as_text=True)
    assert 'data-board="dials"' not in stats
    assert "All stats" in stats
    assert stats.find('data-user="amy"') < stats.find('data-user="ben"')
