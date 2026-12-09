from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.db import Session
from app.models import Sale, User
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
    ap = client.get("/leaderboard?period=week&metric=ap").get_data(as_text=True)
    assert ap.find('data-user="amy"') < ap.find('data-user="ben"')
    assert "place-1" in ap
    assert "place-2" in ap
