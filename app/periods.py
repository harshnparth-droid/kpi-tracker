"""Calendar periods in America/New_York. Weeks run Monday through Sunday."""

from __future__ import annotations

from datetime import date, timedelta

PERIODS = ("today", "week", "month", "year", "all")


def week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def month_bounds(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    if day.month == 12:
        next_month = date(day.year + 1, 1, 1)
    else:
        next_month = date(day.year, day.month + 1, 1)
    return start, next_month - timedelta(days=1)


def year_bounds(day: date) -> tuple[date, date]:
    return date(day.year, 1, 1), date(day.year, 12, 31)


def month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def format_month(day: date) -> str:
    return f"{day.strftime('%B')} {day.year}"


def parse_month_key(value: str | None) -> date | None:
    if not value or len(value) != 7 or value[4] != "-":
        return None
    year_text, month_text = value.split("-", 1)
    if not year_text.isdigit() or not month_text.isdigit():
        return None
    year, month = int(year_text), int(month_text)
    if month < 1 or month > 12:
        return None
    return date(year, month, 1)


def months_through(first: date, last: date) -> list[date]:
    """Every calendar month from first through last, inclusive. Nothing is dropped."""
    start = first.replace(day=1)
    end = last.replace(day=1)
    if start > end:
        start, end = end, start
    months = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(date(year, month, 1))
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return months


def period_bounds(period: str, today: date) -> tuple[date | None, date | None]:
    if period == "today":
        return today, today
    if period == "week":
        return week_bounds(today)
    if period == "month":
        return month_bounds(today)
    if period == "year":
        return year_bounds(today)
    if period == "all":
        return None, None
    raise ValueError(f"unknown period: {period}")
