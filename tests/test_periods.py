from datetime import date

from app.periods import period_bounds, week_bounds
from app.timeutil import as_et
from datetime import datetime, timezone


def test_week_is_monday_through_sunday():
    assert week_bounds(date(2026, 12, 7)) == (date(2026, 12, 7), date(2026, 12, 13))
    assert week_bounds(date(2026, 12, 9)) == (date(2026, 12, 7), date(2026, 12, 13))
    assert week_bounds(date(2026, 12, 13)) == (date(2026, 12, 7), date(2026, 12, 13))
    assert week_bounds(date(2026, 12, 14)) == (date(2026, 12, 14), date(2026, 12, 20))


def test_month_and_year_bounds():
    assert period_bounds("month", date(2026, 12, 9)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert period_bounds("year", date(2026, 12, 9)) == (date(2026, 1, 1), date(2026, 12, 31))
    assert period_bounds("today", date(2026, 12, 9)) == (date(2026, 12, 9), date(2026, 12, 9))
    assert period_bounds("all", date(2026, 12, 9)) == (None, None)


def test_eastern_date_rolls_before_utc_midnight():
    instant = datetime(2026, 12, 9, 4, 30, tzinfo=timezone.utc)
    assert as_et(instant).date() == date(2026, 12, 8)


def test_eastern_date_uses_daylight_time_in_july():
    before = datetime(2026, 7, 1, 3, 59, tzinfo=timezone.utc)
    after = datetime(2026, 7, 1, 4, 0, tzinfo=timezone.utc)
    assert as_et(before).date() == date(2026, 6, 30)
    assert as_et(after).date() == date(2026, 7, 1)
