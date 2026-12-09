from app.ratios import activity_ratios, ratio


def test_ratios():
    values = activity_ratios(dials=10, pickups=4, appointments=2, sits=1, closes=1)
    assert values["pickup"] == 0.4
    assert values["appt"] == 0.5
    assert values["sit"] == 0.5
    assert values["close"] == 1


def test_zero_denominator_is_blank():
    assert ratio(3, 0) is None
    values = activity_ratios(0, 0, 0, 0, 0)
    assert all(value is None for value in values.values())


def test_zero_numerator_is_zero():
    assert ratio(0, 5) == 0
