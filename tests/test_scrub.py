from app.security import scrub


def test_scrub_redacts_secrets():
    assert "super" not in scrub("login failed password=super")
    assert "[redacted]" in scrub("token: abcdef")
