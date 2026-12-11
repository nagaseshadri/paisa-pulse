#!/usr/bin/env python3
"""Valuation checks with made-up holdings and prices (no personal data)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "skills" / "paisa-pulse" / "scripts"))
import value  # noqa: E402

H = {"statement": {"to": "2026-11-30"}, "items": [
    {"isin": "INE000A01011", "name": "Example Steel", "kind": "equity", "qty": 10, "cas_price": 100.0, "cas_value": 1000.0},
    {"isin": "INF000B01022", "name": "Example Index Fund", "kind": "mf", "qty": 50.5, "cas_price": 20.0, "cas_value": 1010.0},
    {"isin": "IN0020000033", "name": "SGB Example", "kind": "sgb", "qty": 2, "cas_price": 6000.0, "cas_value": 12000.0},
    {"isin": "INE000C07044", "name": "Example NCD", "kind": "bond", "qty": 5, "cas_price": 1000.0, "cas_value": 5000.0},
]}
PRICES = """# Net Worth Log prices · updated 2026-12-11T01:30Z
INE000A01011 110 2026-12-10 nse
INF000B01022 21.5 2026-12-10 amfi
IN0020000033 6200 2026-12-10 bse
INE000C07044 10500 2026-12-09 bse
# 4 of 4 found
"""


def test_basic():
    d = value.build(H, value.read_prices(PRICES), "2026-12-11", "2026-12-11T08:40:00+05:30")
    assert d["stock"] == 1100.0, d["stock"]
    assert d["mf"] == round(50.5 * 21.5, 2)
    # the NCD price is 10x the statement price: not trusted, statement price kept
    assert d["bond"] == 2 * 6200 + 5 * 1000, d["bond"]
    assert d["pricing"]["suspect"] == ["Example NCD"]
    assert d["net_worth"] == d["assets"] and d["liabilities"] == 0
    assert d["pricing"]["latest_price_date"] == "2026-12-10"


def test_missing_uses_yesterday_then_statement():
    prev = {"holdings": [{"isin": "INE000A01011", "price": 105.0, "date": "2026-12-09", "src": "nse"}]}
    d = value.build(H, value.read_prices("INE000A01011 -\n"), "2026-12-11", "x", prev=prev)
    rows = {r["isin"]: r for r in d["holdings"]}
    assert rows["INE000A01011"]["src"] == "nse-held" and rows["INE000A01011"]["value"] == 1050.0
    assert rows["INF000B01022"]["src"] == "cas" and rows["INF000B01022"]["value"] == 1010.0
    assert d["pricing"]["held"] == 1 and d["pricing"]["statement_price"] == 3


def test_manual_and_loans():
    m = {"updated": "2026-12-01", "assets": [{"name": "Example Bank", "kind": "bank", "value": 50000}, {"name": "PPF", "kind": "ppf", "value": 20000}],
         "loans": [{"lender": "Example Bank", "type": "Home Loan", "balance": 30000}]}
    d = value.build({"items": []}, {}, "2026-12-11", "x", manual=m)
    assert d["sa"] == 50000 and d["other"] == 20000 and d["home_loan"] == 30000
    assert d["net_worth"] == 40000 and d["sa_accounts"] == [{"name": "Example Bank", "balance": 50000}]


def test_tolerant_price_lines():
    p = value.read_prices("```\nINE000A01011 110 2026-12-10 nse\n```\n- INE999Z01099 -\nnoise\n")
    assert p == {"INE000A01011": (110.0, "2026-12-10", "nse")}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
