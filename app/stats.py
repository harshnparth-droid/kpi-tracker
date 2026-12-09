from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func

from app.db import Session
from app.models import ActivityEntry, Sale
from app.ratios import activity_ratios


@dataclass
class Totals:
    dials: int = 0
    pickups: int = 0
    appointments: int = 0
    sits: int = 0
    closes: int = 0
    ap_cents: int = 0

    @property
    def ratios(self) -> dict:
        return activity_ratios(self.dials, self.pickups, self.appointments, self.sits, self.closes)


def _empty(user_ids) -> dict[int, Totals]:
    return {int(uid): Totals() for uid in user_ids}


def totals_map(user_ids, start=None, end=None) -> dict[int, Totals]:
    result = _empty(user_ids)
    if not user_ids:
        return result
    activity = Session.query(
        ActivityEntry.user_id,
        func.coalesce(func.sum(ActivityEntry.dials), 0),
        func.coalesce(func.sum(ActivityEntry.pickups), 0),
        func.coalesce(func.sum(ActivityEntry.appointments), 0),
        func.coalesce(func.sum(ActivityEntry.sits), 0),
    ).filter(ActivityEntry.user_id.in_(user_ids))
    if start is not None:
        activity = activity.filter(ActivityEntry.entry_date >= start, ActivityEntry.entry_date <= end)
    for uid, dials, pickups, appointments, sits in activity.group_by(ActivityEntry.user_id):
        row = result[int(uid)]
        row.dials = int(dials)
        row.pickups = int(pickups)
        row.appointments = int(appointments)
        row.sits = int(sits)

    sales = Session.query(
        Sale.user_id,
        func.count(Sale.id),
        func.coalesce(func.sum(Sale.ap_cents), 0),
    ).filter(Sale.user_id.in_(user_ids))
    if start is not None:
        sales = sales.filter(Sale.submitted_on >= start, Sale.submitted_on <= end)
    for uid, closes, ap_cents in sales.group_by(Sale.user_id):
        row = result[int(uid)]
        row.closes = int(closes)
        row.ap_cents = int(ap_cents or 0)
    return result


def sum_totals(rows: dict[int, Totals]) -> Totals:
    total = Totals()
    for row in rows.values():
        total.dials += row.dials
        total.pickups += row.pickups
        total.appointments += row.appointments
        total.sits += row.sits
        total.closes += row.closes
        total.ap_cents += row.ap_cents
    return total


def sales_lookup(user_id: int) -> dict:
    rows = (
        Session.query(
            Sale.submitted_on,
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.ap_cents), 0),
        )
        .filter(Sale.user_id == user_id)
        .group_by(Sale.submitted_on)
        .all()
    )
    return {day: (int(count), int(ap or 0)) for day, count, ap in rows}


def day_sales(user_id: int, day) -> tuple[int, int]:
    closes, ap_cents = (
        Session.query(func.count(Sale.id), func.coalesce(func.sum(Sale.ap_cents), 0))
        .filter(Sale.user_id == user_id, Sale.submitted_on == day)
        .one()
    )
    return int(closes), int(ap_cents or 0)


def metric_value(totals: Totals, metric: str) -> int:
    if metric == "dials":
        return totals.dials
    if metric == "pickups":
        return totals.pickups
    if metric == "appointments":
        return totals.appointments
    if metric == "sits":
        return totals.sits
    if metric == "closes":
        return totals.closes
    if metric == "ap":
        return totals.ap_cents
    raise ValueError(metric)
