import json
from pathlib import Path


def test_license_fee_sheet():
    payload = json.loads(Path("data/license_fees.json").read_text(encoding="utf-8"))
    states = payload["states"]
    names = [row["state"] for row in states]
    assert len(names) == 50
    assert len(set(names)) == 50
    hawaii = next(row for row in states if row["state"] == "Hawaii")
    assert hawaii["fee"] is None
    carolina = next(row for row in states if row["state"] == "South Carolina")
    assert carolina["fee"] == "36.60"
    vermont = next(row for row in states if row["state"] == "Vermont")
    assert vermont["fee"] == "65.60"
    assert "moontac" not in json.dumps(payload).lower()
    assert "confirm" in payload["disclaimer"].lower()


def test_templates_do_not_show_removed_pay_or_brand():
    text = "\n".join(path.read_text(encoding="utf-8").lower() for path in Path("app/templates").rglob("*.html"))
    for banned in ("as-earned", "paid later", "moontac", "35% of the commission", "moon/crosshair"):
        assert banned not in text
