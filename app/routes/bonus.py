from __future__ import annotations

from flask import Blueprint, g, render_template, request

from app.db import Session
from app.http import login_required
from app.models import User
from app.months import month_choices, month_is_open, resolve_month
from app.pay import BONUS_NOTE, ESTIMATE_NOTE, chart_tiers, format_money, load_comp, month_pay
from app.periods import format_month, month_bounds, month_key
from app.stats import totals_map
from app.timeutil import today_et

bp = Blueprint("bonus", __name__)


@bp.get("/bonus")
@login_required
def show():
    comp = load_comp()
    today = today_et()
    chosen = resolve_month(request.args.get("month"), today)
    start, end = month_bounds(chosen)
    mine = totals_map([g.user.id], start, end)[g.user.id]
    pay = month_pay(mine.ap_cents, comp)
    team = []
    if g.user.role == "admin":
        agents = (
            Session.query(User)
            .filter(User.role == "agent", User.is_active.is_(True))
            .order_by(User.display_name.asc())
            .all()
        )
        totals = totals_map([agent.id for agent in agents], start, end)
        for agent in agents:
            estimate = month_pay(totals[agent.id].ap_cents, comp)
            team.append({"agent": agent, "pay": estimate})
    return render_template(
        "bonus.html",
        tiers=chart_tiers(comp, pay.tier_label),
        pay=pay,
        bonus_note=BONUS_NOTE,
        estimate_note=ESTIMATE_NOTE,
        team=team,
        money=format_money,
        months=month_choices(today),
        selected_month=month_key(chosen),
        month_label=format_month(chosen),
        month_open=month_is_open(chosen, today),
    )
