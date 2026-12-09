from __future__ import annotations

import csv
from collections import defaultdict
from io import StringIO

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from sqlalchemy import func

from app.db import Session
from app.http import admin_required
from app.models import ActivityEntry, ContentPage, Sale, ServerError, User
from app.names import RESERVED_USERNAMES, display_name_from, normalize_username, slugify, username_from_first
from app.months import month_choices, resolve_month
from app.pay import BONUS_NOTE, ESTIMATE_NOTE, cycle_totals, format_money, format_ratio, load_comp, month_pay, upfront_cents
from app.payday import next_payday, payday_for
from app.periods import format_month, month_bounds, month_key, parse_month_key, period_bounds
from app.security import hash_password
from app.ratios import activity_ratios
from app.stats import sum_totals, totals_map
from app.timeutil import et_day_bounds_naive, format_et, format_payday, from_naive_utc, now, today_et, to_naive_utc

bp = Blueprint("admin", __name__, url_prefix="/admin")

PERIODS = (
    ("today", "Today"),
    ("week", "This Week"),
    ("month", "This Month"),
    ("year", "This Year"),
    ("all", "All Time"),
)


def _stamp():
    return to_naive_utc(now())


def _protected(user: User) -> bool:
    return user.username == "harsh"


@bp.get("")
@admin_required
def dashboard():
    period = request.args.get("period", "today")
    if period not in {item[0] for item in PERIODS}:
        period = "today"
    today = today_et()
    moment = now()
    explicit_month = (request.args.get("month") or "").strip()
    selected_month = ""
    if explicit_month:
        chosen = resolve_month(explicit_month, today)
        start, end = month_bounds(chosen)
        period = "month"
        selected_month = month_key(chosen)
        bonus_start, bonus_end = start, end
    else:
        start, end = period_bounds(period, today)
        chosen = today.replace(day=1)
        bonus_start, bonus_end = month_bounds(chosen)
        if period == "month":
            selected_month = month_key(chosen)
    agents = (
        Session.query(User)
        .filter(User.role == "agent", User.is_active.is_(True))
        .order_by(User.display_name.asc())
        .all()
    )
    ids = [agent.id for agent in agents]
    totals = totals_map(ids, start, end)
    team = sum_totals(totals)
    month_totals = totals_map(ids, bonus_start, bonus_end)
    comp = load_comp()
    payday = next_payday(moment)
    sales = Session.query(Sale).filter(Sale.user_id.in_(ids)).all() if ids else []
    by_user = defaultdict(list)
    for sale in sales:
        by_user[sale.user_id].append(sale)
    logged_activity = {
        row[0]
        for row in Session.query(ActivityEntry.user_id)
        .filter(ActivityEntry.entry_date == today, ActivityEntry.user_id.in_(ids or [0]))
        .all()
    }
    logged_sales = {
        row[0]
        for row in Session.query(Sale.user_id)
        .filter(Sale.submitted_on == today, Sale.user_id.in_(ids or [0]))
        .all()
    }
    missing = [agent for agent in agents if agent.id not in logged_activity and agent.id not in logged_sales]
    rows = []
    for agent in agents:
        row_totals = totals[agent.id]
        count, ap_cents, upfront = cycle_totals(by_user.get(agent.id, []), payday, comp)
        estimate = month_pay(month_totals[agent.id].ap_cents, comp)
        rows.append(
            {
                "agent": agent,
                "totals": row_totals,
                "paycheck_upfront": format_money(upfront),
                "paycheck_count": count,
                "month": estimate,
            }
        )
    return render_template(
        "admin/dashboard.html",
        period=period,
        periods=PERIODS,
        team=team,
        rows=rows,
        missing=missing,
        payday_label=format_payday(payday),
        bonus_note=BONUS_NOTE,
        estimate_note=ESTIMATE_NOTE,
        months=month_choices(today),
        selected_month=selected_month,
        month_label=format_month(chosen),
    )


@bp.route("/agents", methods=["GET", "POST"])
@admin_required
def agents():
    error = None
    if request.method == "POST":
        first = request.form.get("first_name") or ""
        last = request.form.get("last_name") or ""
        username = normalize_username(request.form.get("username") or "") or username_from_first(first)
        password = request.form.get("password") or ""
        if not password:
            from flask import current_app

            password = current_app.config.get("TEAM_PASSWORD") or ""
        if not username:
            error = "Enter a username using letters or numbers."
        elif username in RESERVED_USERNAMES:
            error = "That username is reserved for the admin account."
        elif Session.query(User).filter_by(username=username).one_or_none() is not None:
            error = "That username is already taken."
        elif len(password) < 4:
            error = "Password must be at least 4 characters."
        else:
            stamp = _stamp()
            Session.add(
                User(
                    username=username,
                    display_name=display_name_from(first, last) or username,
                    password_hash=hash_password(password),
                    role="agent",
                    is_active=True,
                    created_at=stamp,
                    updated_at=stamp,
                )
            )
            Session.commit()
            flash(f"Agent {username} added.", "ok")
            return redirect(url_for("admin.agents"))
    people = Session.query(User).filter(User.role == "agent").order_by(User.display_name.asc()).all()
    from flask import current_app

    return render_template(
        "admin/agents.html",
        people=people,
        error=error,
        team_password=current_app.config.get("TEAM_PASSWORD") or "",
    )


@bp.post("/agents/<int:user_id>/update")
@admin_required
def update_agent(user_id: int):
    user = Session.get(User, user_id)
    if user is None or user.role != "agent":
        flash("Agent not found.", "error")
        return redirect(url_for("admin.agents"))
    username = normalize_username(request.form.get("username") or "")
    display = (request.form.get("display_name") or "").strip()
    if _protected(user) and username != user.username:
        flash("The admin username cannot be changed.", "error")
        return redirect(url_for("admin.agents"))
    if not username or not display:
        flash("Name and username are required.", "error")
        return redirect(url_for("admin.agents"))
    if username in RESERVED_USERNAMES and user.username != username:
        flash("That username is reserved.", "error")
        return redirect(url_for("admin.agents"))
    taken = Session.query(User).filter(User.username == username, User.id != user.id).one_or_none()
    if taken is not None:
        flash("That username is already taken.", "error")
        return redirect(url_for("admin.agents"))
    user.username = username
    user.display_name = display[:120]
    user.updated_at = _stamp()
    Session.commit()
    flash("Agent updated.", "ok")
    return redirect(url_for("admin.agents"))


@bp.post("/agents/<int:user_id>/active")
@admin_required
def set_active(user_id: int):
    user = Session.get(User, user_id)
    if user is None or user.role != "agent":
        flash("Agent not found.", "error")
        return redirect(url_for("admin.agents"))
    if _protected(user):
        flash("The admin account stays active.", "error")
        return redirect(url_for("admin.agents"))
    user.is_active = request.form.get("active") == "1"
    user.updated_at = _stamp()
    Session.commit()
    flash("Agent updated.", "ok")
    return redirect(url_for("admin.agents"))


@bp.post("/agents/<int:user_id>/reset-password")
@admin_required
def reset_password(user_id: int):
    from flask import current_app

    user = Session.get(User, user_id)
    if user is None or user.role != "agent":
        flash("Agent not found.", "error")
        return redirect(url_for("admin.agents"))
    if _protected(user):
        flash("Change the admin password from the password page. It is not reset to the team password.", "error")
        return redirect(url_for("admin.agents"))
    team_password = current_app.config.get("TEAM_PASSWORD")
    if not team_password:
        flash("Password reset is unavailable. TEAM_PASSWORD is not set.", "error")
        return redirect(url_for("admin.agents"))
    user.password_hash = hash_password(team_password)
    user.updated_at = _stamp()
    Session.commit()
    flash("Password reset to the team password.", "ok")
    return redirect(url_for("admin.agents"))


@bp.post("/agents/<int:user_id>/delete")
@admin_required
def delete_agent(user_id: int):
    user = Session.get(User, user_id)
    if user is None or user.role != "agent":
        flash("Agent not found.", "error")
        return redirect(url_for("admin.agents"))
    if _protected(user):
        flash("The admin account cannot be removed.", "error")
        return redirect(url_for("admin.agents"))
    if request.form.get("confirm") != "yes":
        flash("Check the box to remove this agent.", "error")
        return redirect(url_for("admin.agents"))
    Session.delete(user)
    Session.commit()
    flash("Agent removed.", "ok")
    return redirect(url_for("admin.agents"))


def _export_bounds():
    raw = (request.args.get("month") or "").strip()
    parsed = parse_month_key(raw)
    if parsed is None:
        return None
    allowed = {choice["value"] for choice in month_choices(today_et())}
    if month_key(parsed) not in allowed:
        return None
    return month_bounds(parsed)


@bp.get("/export.csv")
@admin_required
def export_activity():
    bounds = _export_bounds()
    entries = Session.query(ActivityEntry, User).join(User, User.id == ActivityEntry.user_id)
    grouped = Session.query(
        Sale.user_id,
        Sale.submitted_on,
        func.count(Sale.id),
        func.coalesce(func.sum(Sale.ap_cents), 0),
    )
    if bounds is not None:
        start, end = bounds
        entries = entries.filter(ActivityEntry.entry_date >= start, ActivityEntry.entry_date <= end)
        grouped = grouped.filter(Sale.submitted_on >= start, Sale.submitted_on <= end)
    entries = entries.order_by(ActivityEntry.entry_date.desc(), User.display_name.asc()).all()
    grouped = grouped.group_by(Sale.user_id, Sale.submitted_on).all()
    lookup = {(uid, day): (int(count), int(ap or 0)) for uid, day, count, ap in grouped}
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "date",
            "username",
            "display_name",
            "dials",
            "pickups",
            "appointments",
            "sits",
            "closes",
            "ap",
            "pickup_pct",
            "appt_pct",
            "sit_pct",
            "close_pct",
            "notes",
        ]
    )
    for entry, user in entries:
        closes, ap_cents = lookup.get((entry.user_id, entry.entry_date), (0, 0))
        ratios = activity_ratios(entry.dials, entry.pickups, entry.appointments, entry.sits, closes)
        writer.writerow(
            [
                entry.entry_date.isoformat(),
                user.username,
                user.display_name,
                entry.dials,
                entry.pickups,
                entry.appointments,
                entry.sits,
                closes,
                f"{ap_cents / 100:.2f}",
                format_ratio(ratios["pickup"]),
                format_ratio(ratios["appt"]),
                format_ratio(ratios["sit"]),
                format_ratio(ratios["close"]),
                entry.notes or "",
            ]
        )
    filename = "activity.csv" if bounds is None else f"activity-{request.args.get('month')}.csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@bp.get("/sales.csv")
@admin_required
def export_sales():
    comp = load_comp()
    bounds = _export_bounds()
    rows = Session.query(Sale, User).join(User, User.id == Sale.user_id)
    if bounds is not None:
        start, end = bounds
        rows = rows.filter(Sale.submitted_on >= start, Sale.submitted_on <= end)
    rows = rows.order_by(Sale.submitted_at.desc()).all()
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "submitted_at_et",
            "payday",
            "username",
            "display_name",
            "client",
            "carrier",
            "product",
            "ap",
            "upfront_estimate",
            "notes",
        ]
    )
    for sale, user in rows:
        submitted = from_naive_utc(sale.submitted_at)
        writer.writerow(
            [
                format_et(submitted),
                format_payday(payday_for(submitted)),
                user.username,
                user.display_name,
                sale.client_name or "",
                sale.carrier,
                sale.product,
                f"{sale.ap_cents / 100:.2f}",
                f"{upfront_cents(sale.ap_cents, comp) / 100:.2f}",
                sale.notes or "",
            ]
        )
    filename = "sales.csv" if bounds is None else f"sales-{request.args.get('month')}.csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@bp.get("/status")
@admin_required
def status():
    today = today_et()
    start, end = et_day_bounds_naive(today)
    signups = (
        Session.query(User)
        .filter(User.role == "agent", User.created_at >= start, User.created_at < end)
        .count()
    )
    activity_count = Session.query(ActivityEntry).filter(ActivityEntry.entry_date == today).count()
    sales_count = Session.query(Sale).filter(Sale.submitted_on == today).count()
    errors = Session.query(ServerError).order_by(ServerError.id.desc()).limit(50).all()
    return render_template(
        "admin/status.html",
        signups=signups,
        activity_count=activity_count,
        sales_count=sales_count,
        errors=errors,
        format_et=format_et,
        from_naive_utc=from_naive_utc,
    )


@bp.route("/pages", methods=["GET", "POST"])
@admin_required
def pages():
    from app.content import file_page

    error = None
    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        body = (request.form.get("body") or "").strip()
        slug = slugify(title)
        if not title or not body:
            error = "Title and text are required."
        elif not slug:
            error = "Use a title with letters or numbers."
        elif file_page(slug) is not None or Session.query(ContentPage).filter_by(slug=slug).one_or_none():
            error = "A page with that title already exists."
        else:
            stamp = _stamp()
            Session.add(
                ContentPage(
                    slug=slug,
                    section="new-agent-setup",
                    title=title[:160],
                    body=body,
                    published=True,
                    sort_order=100,
                    created_at=stamp,
                    updated_at=stamp,
                )
            )
            Session.commit()
            flash("Setup page added.", "ok")
            return redirect(url_for("admin.pages"))
    rows = Session.query(ContentPage).order_by(ContentPage.title.asc()).all()
    return render_template("admin/pages.html", rows=rows, error=error)


@bp.post("/pages/<int:page_id>/delete")
@admin_required
def delete_page(page_id: int):
    row = Session.get(ContentPage, page_id)
    if row is not None:
        Session.delete(row)
        Session.commit()
        flash("Setup page removed.", "ok")
    return redirect(url_for("admin.pages"))
