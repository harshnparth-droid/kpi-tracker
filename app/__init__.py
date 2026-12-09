from __future__ import annotations

import os
import uuid

from flask import Flask, abort, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import apply_config
from app.db import Session, init_engine
from app.http import csrf_ok, ensure_csrf, load_user
from app.logging_setup import configure_logging
from app.models import ServerError
from app.pay import format_money, format_ratio
from app.security import scrub
from app.timeutil import now, to_naive_utc

__version__ = "1.0.0"


def create_app(*, testing: bool = False) -> Flask:
    app = Flask(__name__)
    app.testing = testing
    apply_config(app)
    configure_logging(app)
    app.extensions["engine"] = init_engine(app.config["DATABASE_URL"])
    if os.environ.get("RENDER") == "true":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    @app.before_request
    def prepare_request():
        g.request_id = uuid.uuid4().hex[:12]
        g.user = load_user()
        ensure_csrf()
        if request.method == "POST" and not csrf_ok():
            abort(400)

    @app.teardown_appcontext
    def shutdown_session(_exc=None):
        Session.remove()

    @app.context_processor
    def inject_template_data():
        from app.content import FILE_PAGES, pages_for
        from app.timeutil import today_et

        pages = []
        if g.get("user") is not None:
            try:
                pages = pages_for("new-agent-setup")
            except Exception:
                Session.rollback()
                pages = [page for page in FILE_PAGES if page.section == "new-agent-setup"]
        return {
            "csrf_token": ensure_csrf,
            "current_user": g.get("user"),
            "setup_pages": pages,
            "today": today_et(),
            "version": __version__,
        }

    @app.template_filter("money")
    def money_filter(cents):
        return format_money(int(cents or 0))

    @app.template_filter("pct")
    def pct_filter(value):
        return format_ratio(value)

    @app.errorhandler(400)
    def bad_request(_err):
        return render_template("errors/400.html"), 400

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def missing(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(Exception)
    def unhandled(err):
        if isinstance(err, HTTPException):
            return err
        _record_server_error(err)
        app.logger.exception(
            "server error",
            extra={
                "path": request.path,
                "method": request.method,
                "status": 500,
                "request_id": getattr(g, "request_id", ""),
            },
        )
        return render_template("errors/500.html"), 500

    from app.routes import register_blueprints

    register_blueprints(app)

    with app.app_context():
        from app.migrate import upgrade

        upgrade()
    return app


def _record_server_error(err: BaseException) -> None:
    try:
        Session.add(
            ServerError(
                created_at=to_naive_utc(now()),
                method=(request.method or "")[:10],
                path=(request.path or "")[:200],
                status_code=500,
                message=scrub(f"{type(err).__name__}: {err}")[:500],
                request_id=(getattr(g, "request_id", "") or "")[:40],
            )
        )
        Session.commit()
    except Exception:
        Session.rollback()
