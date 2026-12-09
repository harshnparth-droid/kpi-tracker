"""Activity ratios. A zero denominator yields None so the UI can show a blank."""

from __future__ import annotations


def ratio(numerator: int, denominator: int) -> float | None:
    if not denominator:
        return None
    return numerator / denominator


def activity_ratios(dials: int, pickups: int, appointments: int, sits: int, closes: int) -> dict[str, float | None]:
    return {
        "pickup": ratio(pickups, dials),
        "appt": ratio(appointments, pickups),
        "sit": ratio(sits, appointments),
        "close": ratio(closes, sits),
    }
