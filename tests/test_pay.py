from decimal import Decimal

from app.pay import load_comp, month_pay, tier_for, upfront_cents


def test_ten_thousand_example():
    comp = load_comp()
    estimate = month_pay(1_000_000, comp)
    assert estimate.upfront_cents == 390_000
    assert estimate.bonus_cents == 190_000
    assert estimate.total_cents == 580_000
    assert estimate.tier_rate == Decimal("0.19")


def test_upfront_is_commission_times_advance():
    comp = load_comp()
    assert comp["commission_rate"] == Decimal("0.60")
    assert comp["advance_rate"] == Decimal("0.65")
    assert upfront_cents(1_000_000, comp) == 390_000


def test_tier_edges():
    comp = load_comp()
    cases = [
        (249_999, Decimal("0")),
        (250_000, Decimal("0.10")),
        (424_999, Decimal("0.10")),
        (425_000, Decimal("0.19")),
        (1_024_999, Decimal("0.19")),
        (1_025_000, Decimal("0.21")),
        (2_024_999, Decimal("0.21")),
        (2_025_000, Decimal("0.23")),
        (3_024_999, Decimal("0.23")),
        (3_025_000, Decimal("0.29")),
        (5_000_000, Decimal("0.29")),
    ]
    for cents, rate in cases:
        tier, _nxt = tier_for(cents, comp)
        assert tier["rate"] == rate


def test_gap_to_next_tier():
    estimate = month_pay(1_000_000)
    assert estimate.gap_cents == 25_000
    top = month_pay(3_025_000)
    assert top.gap_cents is None
