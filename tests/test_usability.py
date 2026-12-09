from tests.conftest import signup


def test_home_log_uses_large_numeric_controls(client):
    signup(client, "Amy", "Cole")
    home = client.get("/").get_data(as_text=True)
    assert "My day" in home
    assert "This week" in home
    assert "Log today" in home
    assert 'name="dials"' in home
    assert 'inputmode="numeric"' in home
    assert 'data-step="-1"' in home
    assert "Save activity" in home
    activity = client.get("/activity").get_data(as_text=True)
    assert "Save activity" in activity
    assert 'aria-label="Increase dials"' in activity


def test_sale_form_puts_premium_first(client):
    signup(client, "Ben", "Ortiz")
    page = client.get("/sales/new").get_data(as_text=True)
    assert page.find("Annual premium") < page.find("Carrier")
    assert 'class="money-input"' in page
    assert 'name="ap"' in page
    assert 'name="submitted_at"' in page
