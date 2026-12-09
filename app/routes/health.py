from __future__ import annotations

from flask import Blueprint, jsonify
from sqlalchemy import text

from app import __version__
from app.db import Session

bp = Blueprint("health", __name__)


@bp.get("/health")
def health():
    ok = True
    db_status = "ok"
    try:
        Session.execute(text("SELECT 1"))
    except Exception:
        Session.rollback()
        ok = False
        db_status = "error"
    return jsonify(ok=ok, db=db_status, version=__version__), (200 if ok else 503)
