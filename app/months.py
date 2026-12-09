"""Month catalog from stored activity and sales. Rows are never rolled up or deleted here."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func

from app.db import Session
from app.models import ActivityEntry, Sale
from app.periods import format_month, month_bounds, month_key, months_through, parse_month_key


def earliest_entry_date() -> date | None:
    first_activity = Session.query(func.min(ActivityEntry.entry_date)).scalar()
    first_sale = Session.query(func.min(Sale.submitted_on)).scalar()
    found = [day for day in (first_activity, first_sale) if day is not None]
    return min(found) if found else None


def month_choices(today: date) -> list[dict]:
    first = earliest_entry_date() or today
    months = months_through(first, today)
    return [
        {"value": month_key(month), "label": format_month(month), "start": month}
        for month in reversed(months)
    ]


def resolve_month(raw: str | None, today: date) -> date:
    """A requested month inside the stored range, otherwise the current month."""
    current = today.replace(day=1)
    parsed = parse_month_key(raw)
    if parsed is None:
        return current
    allowed = {choice["value"] for choice in month_choices(today)}
    if month_key(parsed) in allowed:
        return parsed
    return current


def month_is_open(month_start: date, today: date) -> bool:
    return month_start == today.replace(day=1)
