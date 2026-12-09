from tests.conftest import signup


def test_home_is_a_simple_tally(client):
    signup(client, "Amy", "Cole")
    home = client.get("/").get_data(as_text=True)
    assert "Daily Tracker" in home
    assert "KPI Tracker" in home
    assert 'name="date"' in home
    assert 'max="2026-12-09"' in home
    assert 'aria-label="Increase dials"' in home
    assert 'aria-label="Decrease dials"' in home
    assert "+3" in home and "+5" in home and "+10" in home and "+25" in home
    assert "Pick Ups" in home
    assert "Appointments" in home
    assert "Sits" in home
    assert "Closes" in home
    assert 'aria-label="Annual premium"' in home
    assert "Tally" in home
    assert "Leaderboard" in home
    assert "Bonus" not in home
    assert "Setup" not in home
    assert "All Star" not in home
    assert "Five Star" not in home


def test_sale_form_puts_premium_first(client):
    signup(client, "Ben", "Ortiz")
    page = client.get("/sales/new").get_data(as_text=True)
    assert page.find("Annual premium") < page.find("Carrier")
    assert 'class="money-input"' in page
    assert 'name="ap"' in page
    assert 'name="submitted_at"' in page
