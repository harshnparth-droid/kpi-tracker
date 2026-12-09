"""Friday paydays with a Wednesday 4:00 PM America/New_York cutoff.

A deal submitted before Wednesday 4:00 PM ET is paid that week's Friday.
A deal submitted at or after Wednesday 4:00 PM ET is paid the next Friday.
The window for a Friday is the half-open interval
[previous Wednesday 4:00 PM ET, that Wednesday 4:00 PM ET).

Wall-clock 4:00 PM is built in America/New_York so daylight saving time
changes the UTC instant and does not move the cutoff to 3:00 or 5:00 PM.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from app.timeutil import as_et, wall_et

CUTOFF_HOUR = 16


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def wednesday_of(day: date) -> date:
    return _monday(day) + timedelta(days=2)


def friday_of(day: date) -> date:
    return _monday(day) + timedelta(days=4)


def cutoff_on(wednesday: date) -> datetime:
    return wall_et(wednesday, CUTOFF_HOUR, 0)


def payday_for(submitted_at: datetime) -> date:
    local = as_et(submitted_at)
    friday = friday_of(local.date())
    cutoff = cutoff_on(wednesday_of(local.date()))
    if local < cutoff:
        return friday
    return friday + timedelta(days=7)


def next_cutoff(now: datetime) -> datetime:
    local = as_et(now)
    wednesday = wednesday_of(local.date())
    cutoff = cutoff_on(wednesday)
    if local < cutoff:
        return cutoff
    return cutoff_on(wednesday + timedelta(days=7))


def next_payday(now: datetime) -> date:
    local_date = as_et(now).date()
    friday = friday_of(local_date)
    if local_date <= friday:
        return friday
    return friday + timedelta(days=7)


def cycle_window(payday: date) -> tuple[datetime, datetime]:
    """Submissions in [start, end) are paid on this Friday."""
    this_wednesday = payday - timedelta(days=2)
    previous_wednesday = this_wednesday - timedelta(days=7)
    return cutoff_on(previous_wednesday), cutoff_on(this_wednesday)
