from __future__ import annotations

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from app.db import Session
from app.forms import parse_sale
from app.http import login_required, target_user
from app.models import Sale, User
from app.pay import format_money, load_comp, parse_dollars, upfront_cents
from app.payday import payday_for
from app.timeutil import as_et, format_et, format_payday, from_naive_utc, now, parse_wall_et, to_naive_utc

bp = Blueprint("sales", __name__)


def _stamp():
    return to_naive_utc(now())


def _agents():
    if g.user.role != "admin":
        return []
    return Session.query(User).filter(User.role == "agent").order_by(User.display_name).all()


def _sale_rows(user):
    comp = load_comp()
    sales = (
        Session.query(Sale).filter_by(user_id=user.id).order_by(Sale.submitted_at.desc(), Sale.id.desc()).all()
    )
    rows = []
    for sale in sales:
        submitted = from_naive_utc(sale.submitted_at)
        rows.append(
            {
                "sale": sale,
                "when": format_et(submitted),
                "payday": format_payday(payday_for(submitted)),
                "upfront": format_money(upfront_cents(sale.ap_cents, comp)),
                "ap": format_money(sale.ap_cents),
            }
        )
    return rows


@bp.route("/sales/new", methods=["GET", "POST"])
@login_required
def new_sale():
    user = target_user()
    errors = []
    form = {
        "submitted_at": as_et(now()).strftime("%Y-%m-%dT%H:%M"),
        "client_name": "",
        "carrier": "",
        "product": "",
        "ap": "",
        "notes": "",
    }
    if request.method == "POST":
        form.update(
            {
                "submitted_at": request.form.get("submitted_at", ""),
                "client_name": request.form.get("client_name", ""),
                "carrier": request.form.get("carrier", ""),
                "product": request.form.get("product", ""),
                "ap": request.form.get("ap", ""),
                "notes": request.form.get("notes", ""),
            }
        )
        data, errors = parse_sale(request.form)
        if not errors:
            sale = Sale(user_id=user.id, created_at=_stamp(), updated_at=_stamp(), **data)
            Session.add(sale)
            Session.commit()
            comp = load_comp()
            upfront = format_money(upfront_cents(sale.ap_cents, comp))
            payday = format_payday(payday_for(from_naive_utc(sale.submitted_at)))
            if user.id == g.user.id:
                flash(f"You just earned about {upfront} upfront. Expected payday: {payday}.", "ok")
            else:
                flash(
                    f"Logged a sale for {user.display_name}. Estimated upfront {upfront}. Expected payday: {payday}.",
                    "ok",
                )
            return redirect(url_for("sales.sale_list", user_id=user.id))
    return render_template("sale_form.html", user=user, form=form, errors=errors, agents=_agents(), editing=False)


@bp.get("/sales/preview")
@login_required
def preview():
    comp = load_comp()
    try:
        submitted = parse_wall_et(request.args.get("submitted_at", ""))
    except Exception:
        return jsonify(ok=False), 400
    ap_cents = parse_dollars(request.args.get("ap", "")) or 0
    payday = format_payday(payday_for(submitted))
    upfront = format_money(upfront_cents(ap_cents, comp)) if ap_cents else "$0"
    summary = f"Expected payday {payday}"
    if ap_cents:
        summary += f" · about {upfront} upfront"
    return jsonify(ok=True, payday=payday, upfront=upfront, summary=summary)


@bp.get("/sales")
@login_required
def sale_list():
    user = target_user()
    return render_template("sales.html", user=user, rows=_sale_rows(user), agents=_agents())


@bp.route("/sales/<int:sale_id>/edit", methods=["GET", "POST"])
@login_required
def edit_sale(sale_id: int):
    sale = Session.get(Sale, sale_id)
    if sale is None:
        return redirect(url_for("sales.sale_list"))
    if g.user.role != "admin" and sale.user_id != g.user.id:
        from flask import abort

        abort(403)
    owner = Session.get(User, sale.user_id)
    errors = []
    submitted = from_naive_utc(sale.submitted_at)
    form = {
        "submitted_at": as_et(submitted).strftime("%Y-%m-%dT%H:%M"),
        "client_name": sale.client_name or "",
        "carrier": sale.carrier,
        "product": sale.product,
        "ap": f"{sale.ap_cents / 100:.2f}".rstrip("0").rstrip("."),
        "notes": sale.notes or "",
    }
    if request.method == "POST":
        form.update({key: request.form.get(key, "") for key in form})
        data, errors = parse_sale(request.form)
        if not errors:
            for key, value in data.items():
                setattr(sale, key, value)
            sale.updated_at = _stamp()
            Session.commit()
            payday = format_payday(payday_for(from_naive_utc(sale.submitted_at)))
            flash(f"Sale updated. Expected payday: {payday}.", "ok")
            return redirect(url_for("sales.sale_list", user_id=sale.user_id))
    payday = format_payday(payday_for(submitted))
    return render_template(
        "sale_form.html",
        user=owner,
        form=form,
        errors=errors,
        agents=_agents(),
        editing=True,
        sale=sale,
        payday=payday,
    )


@bp.post("/sales/<int:sale_id>/delete")
@login_required
def delete_sale(sale_id: int):
    sale = Session.get(Sale, sale_id)
    if sale is None:
        return redirect(url_for("sales.sale_list"))
    if g.user.role != "admin" and sale.user_id != g.user.id:
        from flask import abort

        abort(403)
    if request.form.get("confirm") != "yes":
        flash("Check the box to delete the sale.", "error")
        return redirect(url_for("sales.edit_sale", sale_id=sale.id))
    user_id = sale.user_id
    Session.delete(sale)
    Session.commit()
    flash("Sale deleted.", "ok")
    return redirect(url_for("sales.sale_list", user_id=user_id))
