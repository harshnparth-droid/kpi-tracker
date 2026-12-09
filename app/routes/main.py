from __future__ import annotations

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from app.db import Session
from app.forms import GOAL_METRICS, GOAL_PERIODS, parse_activity
from app.http import login_required, target_user
from app.models import ActivityEntry, Goal, User
from app.months import month_choices, resolve_month
from app.pay import format_money
from app.periods import format_month, month_bounds, month_key, period_bounds
from app.stats import metric_value, sales_lookup, sum_totals, totals_map
from app.tally import apply_action, parse_day, snapshot
from app.timeutil import now, today_et, to_naive_utc

bp = Blueprint("main", __name__)

BOARD_PERIODS = (
    ("today", "Today", True),
    ("week", "This Week", True),
    ("month", "This Month", True),
    ("year", "This Year", False),
    ("all", "All Time", False),
)
BOARD_METRICS = (
    ("dials", "Dials"),
    ("pickups", "Pick Ups"),
    ("appointments", "Appts"),
    ("sits", "Sits"),
    ("closes", "Closes"),
    ("ap", "AP"),
)


def _stat_label(totals, key: str) -> str:
    value = metric_value(totals, key)
    if key == "ap":
        return format_money(value)
    return f"{value:,}"


def _stamp():
    return to_naive_utc(now())


def _goals_for(user_id: int) -> dict[tuple[str, str], Goal]:
    rows = Session.query(Goal).filter_by(user_id=user_id).all()
    return {(row.period, row.metric): row for row in rows}


def _render_tally(user, day, today):
    state = snapshot(user.id, day)
    return render_template(
        "tally.html",
        user=user,
        day=day,
        today=today,
        values=state,
        cards=(
            ("pickups", "Pick Ups"),
            ("appointments", "Appointments"),
            ("sits", "Sits"),
            ("closes", "Closes"),
        ),
    )


@bp.get("/")
@login_required
def home():
    today = today_et()
    day = parse_day(request.args.get("date"), today) or today
    return _render_tally(g.user, day, today)


@bp.post("/tally")
@login_required
def tally():
    user = target_user()
    today = today_et()
    day = parse_day(request.form.get("entry_date"), today)
    wants_json = "application/json" in (request.headers.get("Accept") or "")
    if day is None:
        message = "That date is not available."
        if wants_json:
            return jsonify({"ok": False, "error": message}), 400
        flash(message, "error")
        return redirect(url_for("main.home"))
    error = apply_action(user.id, day, request.form.get("action") or "", request.form.get("ap"))
    if error:
        Session.rollback()
        if wants_json:
            return jsonify({"ok": False, "error": error}), 400
        flash(error, "error")
        return redirect(url_for("main.home", date=day.isoformat()))
    Session.commit()
    state = snapshot(user.id, day)
    if wants_json:
        return jsonify({"ok": True, **state})
    return redirect(url_for("main.home", date=day.isoformat()))


@bp.route("/activity", methods=["GET", "POST"])
@login_required
def activity():
    user = target_user()
    if request.method == "POST":
        data, errors = parse_activity(request.form)
        if errors:
            for error in errors:
                flash(error, "error")
        else:
            entry = (
                Session.query(ActivityEntry)
                .filter_by(user_id=user.id, entry_date=data["entry_date"])
                .one_or_none()
            )
            if entry is None:
                entry = ActivityEntry(user_id=user.id, created_at=_stamp(), updated_at=_stamp(), **data)
                Session.add(entry)
            else:
                for key, value in data.items():
                    setattr(entry, key, value)
                entry.updated_at = _stamp()
            Session.commit()
            flash("Activity saved.", "ok")
            if request.form.get("return_to") == "home" and user.id == g.user.id:
                return redirect(url_for("main.home"))
            return redirect(url_for("main.activity", date=data["entry_date"].isoformat(), user_id=user.id))
    raw_date = request.values.get("date") or request.form.get("entry_date") or today_et().isoformat()
    try:
        entry_date = __import__("datetime").date.fromisoformat(raw_date)
    except ValueError:
        entry_date = today_et()
    if entry_date > today_et():
        entry_date = today_et()
    return _render_tally(user, entry_date, today_et())


@bp.get("/history")
@login_required
def history():
    user = target_user()
    entries = (
        Session.query(ActivityEntry)
        .filter_by(user_id=user.id)
        .order_by(ActivityEntry.entry_date.desc())
        .all()
    )
    by_day = sales_lookup(user.id)
    rows = []
    for entry in entries:
        closes, ap_cents = by_day.get(entry.entry_date, (0, 0))
        rows.append({"entry": entry, "closes": closes, "ap_cents": ap_cents})
    return render_template("history.html", user=user, rows=rows)


@bp.route("/goals", methods=["GET", "POST"])
@login_required
def goals():
    user = g.user
    error = None
    if request.method == "POST":
        parsed = []
        for period in GOAL_PERIODS:
            for key, _label, is_money in GOAL_METRICS:
                raw = (request.form.get(f"{period}_{key}") or "").strip()
                if raw == "":
                    parsed.append((period, key, None))
                    continue
                if is_money:
                    from app.pay import parse_dollars

                    cents = parse_dollars(raw)
                    if cents is None or cents <= 0:
                        error = "Enter goal amounts as positive numbers, or leave them blank."
                        break
                    parsed.append((period, key, cents))
                else:
                    if not raw.isdigit() or int(raw) <= 0 or int(raw) > 100000:
                        error = "Enter goal counts as positive whole numbers, or leave them blank."
                        break
                    parsed.append((period, key, int(raw)))
            if error:
                break
        if error is None:
            existing = _goals_for(user.id)
            for period, key, target in parsed:
                row = existing.get((period, key))
                if target is None:
                    if row is not None:
                        Session.delete(row)
                    continue
                if row is None:
                    Session.add(Goal(user_id=user.id, period=period, metric=key, target=target))
                else:
                    row.target = target
            Session.commit()
            flash("Goals saved.", "ok")
            return redirect(url_for("main.goals"))
    existing = _goals_for(user.id)
    fields = []
    for period in GOAL_PERIODS:
        for key, label, is_money in GOAL_METRICS:
            row = existing.get((period, key))
            value = ""
            if row is not None:
                if is_money:
                    dollars, rem = divmod(row.target, 100)
                    value = str(dollars) if rem == 0 else f"{dollars}.{rem:02d}"
                else:
                    value = str(row.target)
            fields.append(
                {"period": period, "key": key, "label": label, "money": is_money, "value": value}
            )
    return render_template("goals.html", fields=fields, error=error, periods=GOAL_PERIODS)


@bp.get("/more")
@login_required
def more():
    return render_template("more.html")


@bp.get("/leaderboard")
@login_required
def leaderboard():
    period = request.args.get("period", "today")
    metric = request.args.get("metric", "ap")
    view = request.args.get("view", "stats")
    if period not in {item[0] for item in BOARD_PERIODS}:
        period = "today"
    if metric not in {item[0] for item in BOARD_METRICS}:
        metric = "ap"
    if view not in {"stats", "dials"}:
        view = "stats"
    today = today_et()
    explicit_month = (request.args.get("month") or "").strip()
    selected_month = ""
    if explicit_month:
        chosen = resolve_month(explicit_month, today)
        start, end = month_bounds(chosen)
        period = "month"
        selected_month = month_key(chosen)
    else:
        start, end = period_bounds(period, today)
        if period == "month":
            selected_month = month_key(today)
    agents = (
        Session.query(User)
        .filter(User.role == "agent", User.is_active.is_(True))
        .order_by(User.display_name.asc())
        .all()
    )
    totals = totals_map([agent.id for agent in agents], start, end)
    if view == "dials":
        ranked = sorted(
            agents,
            key=lambda agent: (-totals[agent.id].dials, agent.display_name.lower()),
        )
    else:
        ranked = sorted(
            agents,
            key=lambda agent: (
                -metric_value(totals[agent.id], metric),
                -totals[agent.id].closes,
                -totals[agent.id].dials,
                agent.display_name.lower(),
            ),
        )
    rows = []
    for index, agent in enumerate(ranked):
        agent_totals = totals[agent.id]
        rows.append(
            {
                "username": agent.username,
                "name": agent.display_name,
                "value": agent_totals.dials if view == "dials" else metric_value(agent_totals, metric),
                "label": f"{agent_totals.dials:,}",
                "cells": {key: _stat_label(agent_totals, key) for key, _label in BOARD_METRICS},
                "place": index + 1,
                "highlight": index < 3,
            }
        )
    team = sum_totals(totals)
    team_cells = {key: _stat_label(team, key) for key, _label in BOARD_METRICS}
    bounds = None
    if start is not None:
        bounds = f"{start.strftime('%b')} {start.day} – {end.strftime('%b')} {end.day}"
    return render_template(
        "leaderboard.html",
        rows=rows,
        team_cells=team_cells,
        period=period,
        metric=metric,
        view=view,
        metric_label=dict(BOARD_METRICS)[metric],
        periods=BOARD_PERIODS,
        metrics=BOARD_METRICS,
        bounds=bounds,
        months=month_choices(today),
        selected_month=selected_month,
        tab_period="" if explicit_month and selected_month != month_key(today) else period,
    )


@bp.get("/months")
@login_required
def monthly_history():
    today = today_et()
    choices = month_choices(today)
    agents = (
        Session.query(User).filter(User.role == "agent").order_by(User.display_name.asc()).all()
    )
    ids = [agent.id for agent in agents]
    current = month_key(today)
    blocks = []
    for choice in choices:
        start, end = month_bounds(choice["start"])
        per_agent = totals_map(ids, start, end)
        blocks.append(
            {
                "label": choice["label"],
                "value": choice["value"],
                "open": choice["value"] == current,
                "team": sum_totals(per_agent),
                "agents": [{"agent": agent, "totals": per_agent[agent.id]} for agent in agents],
            }
        )
    return render_template("monthly_history.html", blocks=blocks)
