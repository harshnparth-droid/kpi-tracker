from __future__ import annotations

from sqlalchemy import text

from app.db import Base
from app.models import ActivityEntry, ContentPage, Goal, LoginAttempt, Sale, ServerError, User  # noqa: F401


def upgrade() -> None:
    from flask import current_app

    engine = current_app.extensions["engine"]
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(64) PRIMARY KEY
                )
                """
            )
        )
        applied = {row[0] for row in conn.execute(text("SELECT version FROM schema_migrations"))}
        if "001_initial" not in applied:
            Base.metadata.create_all(bind=conn)
            conn.execute(text("INSERT INTO schema_migrations (version) VALUES ('001_initial')"))
