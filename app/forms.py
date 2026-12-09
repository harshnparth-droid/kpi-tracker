from __future__ import annotations

from datetime import date, timedelta

from app.timeutil import today_et

GOAL_PERIODS = ("week", "month", "year")
GOAL_METRICS = (
    ("dials", "Dials", False),
    ("pickups", "Pick Ups", False),
    ("appointments", "Appointments", False),
    ("sits", "Sits", False),
    ("closes", "Closes", False),
    ("ap", "AP $", True),
)


def parse_count(raw: str) -> int | None:
    text = (raw or "").strip() or "0"
    if not text.isdigit():
        return None
    value = int(text)
    if value > 100_000:
        return None
    return value


def parse_activity(form):
    errors = []
    try:
        entry_date = date.fromisoformat((form.get("entry_date") or "").strip())
    except ValueError:
        return None, ["Enter a valid date."]
    if entry_date < date(2020, 1, 1) or entry_date > today_et() + timedelta(days=1):
        errors.append("That date is outside the range you can log.")
    counts = {}
    labels = {
        "dials": "Dials",
        "pickups": "Pick Ups",
        "appointments": "Appointments Set",
        "sits": "Sits",
    }
    for field, label in labels.items():
        value = parse_count(form.get(field, "0"))
        if value is None:
            errors.append(f"{label} must be a whole number.")
            counts[field] = 0
        else:
            counts[field] = value
    notes = (form.get("notes") or "").strip()
    if len(notes) > 2000:
        errors.append("Notes are too long.")
    if errors:
        return None, errors
    return {**counts, "entry_date": entry_date, "notes": notes}, []


def parse_sale(form):
    from app.pay import parse_dollars
    from app.timeutil import ET, parse_wall_et, to_naive_utc, wall_et

    errors = []
    try:
        submitted = parse_wall_et(form.get("submitted_at", ""))
    except Exception:
        return None, ["Enter a valid submission date and time."]
    earliest = wall_et(date(2020, 1, 1), 0, 0)
    latest = wall_et(today_et() + timedelta(days=2), 23, 59)
    if submitted < earliest or submitted > latest:
        errors.append("Submission time is out of range.")
    client = (form.get("client_name") or "").strip()[:80]
    carrier = (form.get("carrier") or "").strip()[:80]
    product = (form.get("product") or "").strip()[:80]
    notes = (form.get("notes") or "").strip()
    if not carrier:
        errors.append("Carrier is required.")
    if not product:
        errors.append("Product is required.")
    if len(notes) > 2000:
        errors.append("Notes are too long.")
    ap_cents = parse_dollars(form.get("ap", ""))
    if ap_cents is None or ap_cents <= 0:
        errors.append("Enter an annual premium greater than zero.")
    if errors:
        return None, errors
    return {
        "submitted_at": to_naive_utc(submitted),
        "submitted_on": submitted.astimezone(ET).date(),
        "client_name": client or None,
        "carrier": carrier,
        "product": product,
        "ap_cents": ap_cents,
        "notes": notes or None,
    }, []
