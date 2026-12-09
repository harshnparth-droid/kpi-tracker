from __future__ import annotations

import re

RESERVED_USERNAMES = {"harsh"}


def collapse_spaces(value: str) -> str:
    return " ".join((value or "").split())


def username_from_first(first: str) -> str:
    cleaned = collapse_spaces(first).lower().replace("’", "'").replace("`", "'")
    cleaned = re.sub(r"\s+", "", cleaned)
    if not re.fullmatch(r"[a-z][a-z'-]{0,31}", cleaned):
        return ""
    return cleaned


def normalize_username(value: str) -> str:
    cleaned = (value or "").strip().lower().replace("’", "'")
    if not re.fullmatch(r"[a-z][a-z0-9._'-]{0,31}", cleaned):
        return ""
    return cleaned


def display_name_from(first: str, last: str = "") -> str:
    parts = [collapse_spaces(first)]
    if last and collapse_spaces(last):
        parts.append(collapse_spaces(last))
    return " ".join(part for part in parts if part)[:120]


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return slug[:60]
