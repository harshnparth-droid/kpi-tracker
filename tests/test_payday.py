from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.payday import cycle_window, next_cutoff, payday_for

ET = ZoneInfo("America/New_York")


def et(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=ET)


def test_wednesday_before_cutoff_pays_same_friday():
    assert payday_for(et(2026, 12, 9, 15, 59)) == date(2026, 12, 11)


def test_wednesday_at_cutoff_pays_next_friday():
    assert payday_for(et(2026, 12, 9, 16, 0)) == date(2026, 12, 18)


def test_thursday_pays_next_friday():
    assert payday_for(et(2026, 12, 10, 9, 0)) == date(2026, 12, 18)


def test_monday_pays_that_weeks_friday():
    assert payday_for(et(2026, 12, 7, 8, 30)) == date(2026, 12, 11)


def test_dst_cutoff_keeps_four_pm_wall_time():
    start, end = cycle_window(date(2026, 3, 13))
    assert start == et(2026, 3, 4, 16, 0)
    assert end == et(2026, 3, 11, 16, 0)
    assert start.utcoffset() == timedelta(hours=-5)
    assert end.utcoffset() == timedelta(hours=-4)
    assert payday_for(et(2026, 3, 11, 15, 59)) == date(2026, 3, 13)
    assert payday_for(et(2026, 3, 11, 16, 0)) == date(2026, 3, 20)
    assert next_cutoff(et(2026, 3, 11, 15, 59)) == et(2026, 3, 11, 16, 0)
    assert next_cutoff(et(2026, 3, 11, 16, 0)) == et(2026, 3, 18, 16, 0)


def test_december_cutoff_is_standard_time():
    cutoff = et(2026, 12, 9, 16, 0)
    assert cutoff.utcoffset() == timedelta(hours=-5)
    assert cutoff.astimezone(ZoneInfo("UTC")).hour == 21
