from __future__ import annotations

import hmac

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from app.db import Session
from app.http import login_required, login_user, safe_next
from app.models import User
from app.names import RESERVED_USERNAMES, display_name_from, username_from_first
from app.security import (
    clear_failures,
    dummy_hash,
    hash_password,
    is_locked,
    record_failure,
    verify_password,
)
from app.timeutil import now, to_naive_utc

bp = Blueprint("auth", __name__)


def _configured_team_password() -> str | None:
    value = current_app.config.get("TEAM_PASSWORD")
    if isinstance(value, str) and value:
        return value
    return None


def _team_password_ok(value: str) -> bool:
    expected = _configured_team_password()
    if expected is None:
        return False
    given = value or ""
    if len(given) != len(expected):
        return False
    return hmac.compare_digest(given, expected)


def _client_ip() -> str:
    return request.remote_addr or "unknown"


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(safe_next(request.args.get("next")))
    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        bucket = f"user:{username}"
        nxt = request.form.get("next") or request.args.get("next")
        if not username or not password:
            error = "Username or password is incorrect."
        elif is_locked(bucket):
            error = "Too many failed attempts. Try again in 15 minutes."
        else:
            user = Session.query(User).filter_by(username=username).one_or_none()
            if user is None:
                verify_password(dummy_hash(), password)
                record_failure(bucket)
                error = "Username or password is incorrect."
            elif not user.is_active:
                error = "This account is inactive. Contact Harsh."
            elif not verify_password(user.password_hash, password):
                record_failure(bucket)
                if is_locked(bucket):
                    error = "Too many failed attempts. Try again in 15 minutes."
                else:
                    error = "Username or password is incorrect."
            else:
                clear_failures(bucket)
                login_user(user)
                return redirect(safe_next(nxt))
    return render_template("login.html", error=error, next=request.args.get("next", ""))


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user is not None:
        return redirect(url_for("main.home"))
    error = None
    form = {
        "first_name": request.form.get("first_name", ""),
        "last_name": request.form.get("last_name", ""),
    }
    if _configured_team_password() is None:
        error = "Agent sign-up is disabled. Set TEAM_PASSWORD before creating logins."
    elif request.method == "POST":
        bucket = f"signup:{_client_ip()}"
        first = request.form.get("first_name") or ""
        last = request.form.get("last_name") or ""
        team_password = request.form.get("team_password") or ""
        username = username_from_first(first)
        if is_locked(bucket):
            error = "Too many attempts. Try again in 15 minutes."
        elif not username:
            error = "Enter a first name using letters. Ask Harsh if you need a different username."
        elif username in RESERVED_USERNAMES:
            error = "That username is reserved. Ask Harsh."
        elif not _team_password_ok(team_password):
            record_failure(bucket)
            error = "Team password is incorrect."
        elif Session.query(User).filter_by(username=username).one_or_none() is not None:
            error = "That first name is already taken. Ask Harsh to set a different username for you."
        else:
            stamp = to_naive_utc(now())
            user = User(
                username=username,
                display_name=display_name_from(first, last),
                password_hash=hash_password(team_password),
                role="agent",
                is_active=True,
                created_at=stamp,
                updated_at=stamp,
            )
            Session.add(user)
            Session.commit()
            clear_failures(bucket)
            login_user(user)
            flash("Login created. You are on the leaderboard.", "ok")
            return redirect(url_for("main.home"))
    return render_template("signup.html", error=error, form=form)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/account/password", methods=["GET", "POST"])
@login_required
def password():
    error = None
    if request.method == "POST":
        current = request.form.get("current_password") or ""
        new = request.form.get("new_password") or ""
        confirm = request.form.get("confirm_password") or ""
        if not verify_password(g.user.password_hash, current):
            error = "Current password is incorrect."
        elif len(new) < 4 or len(new) > 128:
            error = "New password must be 4 to 128 characters."
        elif new != confirm:
            error = "New passwords do not match."
        else:
            g.user.password_hash = hash_password(new)
            g.user.updated_at = to_naive_utc(now())
            Session.commit()
            flash("Password updated.", "ok")
            return redirect(url_for("main.home"))
    return render_template("password.html", error=error)
