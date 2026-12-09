"""America/New_York clock helpers. Pay and calendar dates use this zone."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


def as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def as_et(dt: datetime) -> datetime:
    return as_utc(dt).astimezone(ET)


def to_naive_utc(dt: datetime) -> datetime:
    return as_utc(dt).replace(tzinfo=None)


def from_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def now() -> datetime:
    """Current instant. Tests override this with app.config['NOW']."""
    try:
        from flask import current_app, has_app_context
    except ImportError:
        return datetime.now(UTC)
    if has_app_context():
        override = current_app.config.get("NOW")
        if override is not None:
            value = override() if callable(override) else override
            return as_utc(value)
    return datetime.now(UTC)


def today_et() -> date:
    """Calendar date in America/New_York. The day changes at midnight Eastern, not UTC."""
    return as_et(now()).date()


def wall_et(day: date, hour: int, minute: int = 0, second: int = 0) -> datetime:
    """A civil time in America/New_York, including the correct DST offset."""
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=ET)


def parse_wall_et(value: str) -> datetime:
    """Parse an HTML datetime-local value as Eastern wall time."""
    text = (value or "").strip()
    if not text:
        raise ValueError("empty")
    if text.endswith("Z"):
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(ET)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is not None:
        return parsed.astimezone(ET)
    return parsed.replace(tzinfo=ET)


def et_day_bounds_naive(day: date) -> tuple[datetime, datetime]:
    start = wall_et(day, 0, 0)
    end = wall_et(day + timedelta(days=1), 0, 0)
    return to_naive_utc(start), to_naive_utc(end)


def format_et(dt: datetime) -> str:
    local = as_et(dt)
    hour = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{local.strftime('%a %b')} {local.day}, {local.year}, {hour}:{local.minute:02d} {suffix} ET"


def format_payday(day: date) -> str:
    return f"Fri {day.strftime('%b')} {day.day}, {day.year}"


def format_countdown(delta: timedelta) -> str:
    seconds = max(0, int(delta.total_seconds()))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
