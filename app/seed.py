"""Create the admin account. Never invents a password and never seeds agents."""

from __future__ import annotations

import os

from app.db import Session
from app.models import User
from app.security import hash_password
from app.timeutil import now, to_naive_utc


def seed_admin() -> User:
    password = os.environ.get("ADMIN_PASSWORD")
    if password is None or password == "":
        raise SystemExit(
            "ADMIN_PASSWORD is required to seed the admin account. There is no default password."
        )
    existing = Session.query(User).filter_by(username="harsh").one_or_none()
    if existing is not None:
        print("Admin account 'harsh' already exists. Password was not changed.")
        return existing
    stamp = to_naive_utc(now())
    user = User(
        username="harsh",
        display_name="Harsh Patel",
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
        created_at=stamp,
        updated_at=stamp,
    )
    Session.add(user)
    Session.commit()
    print("Admin account 'harsh' is ready.")
    return user
