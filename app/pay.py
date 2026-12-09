"""Commission, upfront advance, and monthly producer bonus.

Rates live in data/comp.json. Displays use upfront advance and the monthly
bonus only. The unpaid remainder of commission is not shown.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from app.payday import next_payday, payday_for
from app.timeutil import from_naive_utc

ROOT = Path(__file__).resolve().parents[1]
COMP_PATH = ROOT / "data" / "comp.json"

ESTIMATE_NOTE = (
    "Estimate based on AP logged here, not official Net ALP. "
    "Actual pay depends on issued and net ALP, chargebacks, and carrier statements."
)
BONUS_NOTE = "Producer bonus is monthly and is not included in the Friday paycheck."


def load_comp(path: Path | None = None) -> dict:
    raw = json.loads((path or COMP_PATH).read_text(encoding="utf-8"))
    tiers = []
    for tier in raw["tiers"]:
        tiers.append(
            {
                "min": Decimal(str(tier["min"])),
                "max": None if tier["max"] is None else Decimal(str(tier["max"])),
                "rate": Decimal(str(tier["rate"])),
                "label": tier["label"],
            }
        )
    return {
        "commission_rate": Decimal(str(raw["commission_rate"])),
        "advance_rate": Decimal(str(raw["advance_rate"])),
        "tiers": tiers,
    }


def apply_rates(ap_cents: int, *rates: Decimal) -> int:
    value = Decimal(int(ap_cents))
    for rate in rates:
        value *= rate
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def upfront_cents(ap_cents: int, comp: dict) -> int:
    return apply_rates(ap_cents, comp["commission_rate"], comp["advance_rate"])


def dollars_to_cents(amount: Decimal) -> int:
    return int((amount * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    dollars, rem = divmod(cents, 100)
    if rem == 0:
        return f"{sign}${dollars:,}"
    return f"{sign}${dollars:,}.{rem:02d}"


def format_ratio(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def format_percent(rate: Decimal) -> str:
    number = (rate * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return f"{int(number)}%"


def parse_dollars(text: str) -> int | None:
    cleaned = (text or "").strip().replace("$", "").replace(",", "")
    if not cleaned:
        return None
    try:
        amount = Decimal(cleaned)
    except Exception:
        return None
    if amount < 0 or amount > Decimal("10000000"):
        return None
    return dollars_to_cents(amount)


def tier_for(ap_cents: int, comp: dict) -> tuple[dict, dict | None]:
    tiers = comp["tiers"]
    for index, tier in enumerate(tiers):
        minimum = dollars_to_cents(tier["min"])
        maximum = None if tier["max"] is None else dollars_to_cents(tier["max"])
        if ap_cents < minimum:
            previous = tiers[index - 1] if index else tier
            return previous, tier
        if maximum is None or ap_cents <= maximum:
            nxt = tiers[index + 1] if index + 1 < len(tiers) else None
            return tier, nxt
    return tiers[-1], None


def gap_to_next(ap_cents: int, nxt: dict | None) -> int | None:
    if nxt is None:
        return None
    return max(0, dollars_to_cents(nxt["min"]) - ap_cents)


@dataclass
class MonthPay:
    ap_cents: int
    upfront_cents: int
    bonus_cents: int
    total_cents: int
    tier_label: str
    tier_rate: Decimal
    next_label: str | None
    gap_cents: int | None


def month_pay(ap_cents: int, comp: dict | None = None) -> MonthPay:
    comp = comp or load_comp()
    tier, nxt = tier_for(ap_cents, comp)
    upfront = upfront_cents(ap_cents, comp)
    bonus = apply_rates(ap_cents, tier["rate"])
    return MonthPay(
        ap_cents=ap_cents,
        upfront_cents=upfront,
        bonus_cents=bonus,
        total_cents=upfront + bonus,
        tier_label=tier["label"],
        tier_rate=tier["rate"],
        next_label=None if nxt is None else nxt["label"],
        gap_cents=gap_to_next(ap_cents, nxt),
    )


def bar_height(rate: Decimal) -> int:
    if rate <= 0:
        return 12
    scaled = int((rate / Decimal("0.29") * Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return max(18, min(100, scaled))


def chart_tiers(comp: dict, current_label: str | None) -> list[dict]:
    rows = []
    for tier in comp["tiers"]:
        rows.append(
            {
                "label": tier["label"],
                "pct": format_percent(tier["rate"]),
                "height": bar_height(tier["rate"]),
                "current": tier["label"] == current_label,
            }
        )
    return rows


def cycle_totals(sales, payday, comp: dict) -> tuple[int, int, int]:
    """Count, AP cents, and upfront cents for sales paid on this Friday."""
    matched = []
    for sale in sales:
        if payday_for(from_naive_utc(sale.submitted_at)) == payday:
            matched.append(sale)
    ap = sum(int(sale.ap_cents) for sale in matched)
    return len(matched), ap, upfront_cents(ap, comp)


def upcoming_paychecks(sales, now, comp: dict, limit: int = 8) -> list[dict]:
    first = next_payday(now)
    days = {first}
    for sale in sales:
        day = payday_for(from_naive_utc(sale.submitted_at))
        if day >= first:
            days.add(day)
    rows = []
    for day in sorted(days)[:limit]:
        count, ap, upfront = cycle_totals(sales, day, comp)
        rows.append(
            {
                "payday": day,
                "count": count,
                "ap_cents": ap,
                "upfront_cents": upfront,
            }
        )
    return rows

