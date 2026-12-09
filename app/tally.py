"""Immediate daily tally. Activity counts stay on the day's activity row.

Closes and AP stay on that day's sales, which is what the leaderboard already totals.
"""

from __future__ import annotations

from datetime import date

from app.db import Session
from app.models import ActivityEntry, Goal, Sale
from app.pay import format_money, parse_dollars
from app.stats import day_sales
from app.timeutil import now, to_naive_utc, wall_et

COUNTERS = ("dials", "pickups", "appointments", "sits")
QUICK_ADDS = (3, 5, 10, 25)
MAX_COUNT = 100_000
EARLIEST = date(2020, 1, 1)


def parse_day(raw: str | None, today: date) -> date | None:
    text = (raw or "").strip()
    if not text:
        return today
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return None
    if day < EARLIEST or day > today:
        return None
    return day


def _stamp():
    return to_naive_utc(now())


def _goals(user_id: int) -> dict[tuple[str, str], Goal]:
    rows = Session.query(Goal).filter_by(user_id=user_id).all()
    return {(row.period, row.metric): row for row in rows}


def _entry(user_id: int, day: date) -> ActivityEntry | None:
    return Session.query(ActivityEntry).filter_by(user_id=user_id, entry_date=day).one_or_none()


def _ensure_entry(user_id: int, day: date) -> ActivityEntry:
    entry = _entry(user_id, day)
    if entry is not None:
        return entry
    stamp = _stamp()
    entry = ActivityEntry(
        user_id=user_id,
        entry_date=day,
        dials=0,
        pickups=0,
        appointments=0,
        sits=0,
        notes="",
        created_at=stamp,
        updated_at=stamp,
    )
    Session.add(entry)
    return entry


def _sales(user_id: int, day: date) -> list[Sale]:
    return (
        Session.query(Sale)
        .filter_by(user_id=user_id, submitted_on=day)
        .order_by(Sale.id.asc())
        .all()
    )


def _add_close(user_id: int, day: date, ap_cents: int = 0) -> None:
    stamp = _stamp()
    Session.add(
        Sale(
            user_id=user_id,
            submitted_at=to_naive_utc(wall_et(day, 12, 0)),
            submitted_on=day,
            client_name=None,
            carrier="Tally",
            product="Daily",
            ap_cents=ap_cents,
            notes=None,
            created_at=stamp,
            updated_at=stamp,
        )
    )


def _bump(user_id: int, day: date, field: str, delta: int) -> None:
    entry = _ensure_entry(user_id, day)
    current = int(getattr(entry, field) or 0)
    setattr(entry, field, min(MAX_COUNT, max(0, current + delta)))
    entry.updated_at = _stamp()


def _set_ap(user_id: int, day: date, cents: int) -> None:
    sales = _sales(user_id, day)
    if not sales:
        if cents <= 0:
            return
        _add_close(user_id, day, cents)
        return
    stamp = _stamp()
    sales[0].ap_cents = cents
    sales[0].updated_at = stamp
    for sale in sales[1:]:
        sale.ap_cents = 0
        sale.updated_at = stamp


def apply_action(user_id: int, day: date, action: str, ap_raw: str | None) -> str | None:
    parts = (action or "").split(":")
    if len(parts) < 2:
        return "Choose a tally button."
    field, op = parts[0], parts[1]
    if field in COUNTERS and op in {"inc", "dec"}:
        _bump(user_id, day, field, 1 if op == "inc" else -1)
        return None
    if field == "dials" and op == "add" and len(parts) == 3 and parts[2].isdigit() and int(parts[2]) in QUICK_ADDS:
        _bump(user_id, day, "dials", int(parts[2]))
        return None
    if field == "closes" and op == "inc":
        _add_close(user_id, day)
        return None
    if field == "closes" and op == "dec":
        sale = (
            Session.query(Sale)
            .filter_by(user_id=user_id, submitted_on=day)
            .order_by(Sale.id.desc())
            .first()
        )
        if sale is not None:
            Session.delete(sale)
        return None
    if field == "ap" and op == "set":
        text = "" if ap_raw is None else str(ap_raw)
        if text.strip() == "":
            cents = 0
        else:
            cents = parse_dollars(text)
            if cents is None:
                return "Enter AP as a dollar amount."
        _set_ap(user_id, day, cents)
        return None
    return "That tally action is not available."


def ap_input(cents: int) -> str:
    dollars, rem = divmod(abs(int(cents)), 100)
    if rem == 0:
        return f"{dollars:,}"
    return f"{dollars:,}.{rem:02d}"


def snapshot(user_id: int, day: date) -> dict:
    entry = _entry(user_id, day)
    closes, ap_cents = day_sales(user_id, day)
    values = {
        "dials": int(entry.dials) if entry else 0,
        "pickups": int(entry.pickups) if entry else 0,
        "appointments": int(entry.appointments) if entry else 0,
        "sits": int(entry.sits) if entry else 0,
        "closes": closes,
        "ap_cents": ap_cents,
    }
    goals = _goals(user_id)
    bars = {}
    actuals = {**values, "ap": ap_cents}
    for key in ("dials", "pickups", "appointments", "sits", "closes", "ap"):
        goal = goals.get(("week", key))
        if goal is None or goal.target <= 0:
            bars[key] = None
        else:
            bars[key] = min(100, round(100 * actuals[key] / goal.target))
    values["ap"] = format_money(ap_cents)
    values["ap_input"] = ap_input(ap_cents)
    values["bars"] = bars
    return values
