from __future__ import annotations

import hmac
import secrets
from functools import wraps

from flask import abort, g, redirect, request, session, url_for

from app.db import Session
from app.models import User


def ensure_csrf() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def csrf_ok() -> bool:
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not sent or not expected:
        return False
    return hmac.compare_digest(sent, expected)


def safe_next(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return url_for("main.home")
    return value


def load_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    try:
        user = Session.get(User, user_id)
    except Exception:
        Session.rollback()
        return None
    if user is None or not user.is_active:
        session.pop("user_id", None)
        return None
    return user


def login_user(user: User) -> None:
    session.clear()
    session["user_id"] = user.id
    session["csrf_token"] = secrets.token_urlsafe(32)
    session.permanent = True


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            target = request.path
            if request.query_string:
                target = f"{request.path}?{request.query_string.decode()}"
            return redirect(url_for("auth.login", next=target))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.path))
        if g.user.role != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def target_user() -> User:
    """Agents can only act as themselves. Admin may pass user_id."""
    raw = request.values.get("user_id")
    if g.user.role != "admin":
        if raw not in (None, "", str(g.user.id)):
            abort(403)
        return g.user
    if raw in (None, ""):
        return g.user
    try:
        user_id = int(raw)
    except (TypeError, ValueError):
        abort(404)
    user = Session.get(User, user_id)
    if user is None:
        abort(404)
    return user
