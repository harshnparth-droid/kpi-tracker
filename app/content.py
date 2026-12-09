"""File-based pages plus optional admin-managed pages in the database."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.db import Session
from app.models import ContentPage

ROOT = Path(__file__).resolve().parents[1]
FEES_PATH = ROOT / "data" / "license_fees.json"


@dataclass(frozen=True)
class Page:
    slug: str
    title: str
    section: str
    nav_label: str
    template: str | None
    order: int
    source: str
    body: str = ""


FILE_PAGES = (
    Page(
        slug="license-fees",
        title="Life Insurance Non-Resident License Fees (U.S. States)",
        section="new-agent-setup",
        nav_label="License Fees",
        template="setup/license_fees.html",
        order=10,
        source="file",
    ),
)


def file_page(slug: str) -> Page | None:
    for page in FILE_PAGES:
        if page.slug == slug:
            return page
    return None


def pages_for(section: str) -> list[Page]:
    items = [page for page in FILE_PAGES if page.section == section]
    taken = {page.slug for page in items}
    rows = (
        Session.query(ContentPage)
        .filter(ContentPage.section == section, ContentPage.published.is_(True))
        .all()
    )
    for row in rows:
        if row.slug in taken:
            continue
        items.append(
            Page(
                slug=row.slug,
                title=row.title,
                section=row.section,
                nav_label=row.title,
                template=None,
                order=row.sort_order,
                source="db",
                body=row.body or "",
            )
        )
    items.sort(key=lambda page: (page.order, page.title.lower()))
    return items


def load_license_fees() -> dict:
    return json.loads(FEES_PATH.read_text(encoding="utf-8"))
