from __future__ import annotations

from decimal import Decimal

from flask import Blueprint, abort, render_template

from app.content import file_page, load_license_fees, pages_for
from app.http import login_required

bp = Blueprint("setup", __name__)


def _fee_text(value) -> str:
    if value is None:
        return "Not listed"
    amount = Decimal(str(value))
    return f"${amount:,.2f}"


@bp.get("/setup")
@login_required
def index():
    return render_template("setup/index.html", pages=pages_for("new-agent-setup"))


@bp.get("/setup/<slug>")
@login_required
def page(slug: str):
    file_item = file_page(slug)
    if file_item and file_item.slug == "license-fees":
        payload = load_license_fees()
        states = []
        for row in payload["states"]:
            fee = row.get("fee")
            states.append(
                {
                    "state": row["state"],
                    "fee": fee,
                    "fee_text": _fee_text(fee),
                    "note": row.get("note") or "",
                    "search": f"{row['state']} {row.get('note') or ''}".lower(),
                }
            )
        return render_template(
            "setup/license_fees.html",
            title=payload["title"],
            disclaimer=payload["disclaimer"],
            states=states,
        )
    pages = pages_for("new-agent-setup")
    match = next((item for item in pages if item.slug == slug), None)
    if match is None or match.source != "db":
        abort(404)
    return render_template("setup/page.html", page=match)
