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


def test_account_kept():
    h = {"items": [{"isin": "INE000A01011", "name": "A", "kind": "equity", "qty": 1, "cas_price": 100, "cas_value": 100,
                    "account": "NSDL · Example Securities ••1234"},
                   {"isin": "INE000A01011", "name": "A", "kind": "equity", "qty": 2, "cas_price": 100, "cas_value": 200,
                    "account": "CDSL · Other Broker ••5678"}]}
    d = value.build(h, value.read_prices("INE000A01011 110 (NSE, 2026-12-10)\n"), "2026-12-11", "x")
    assert [r["acct"] for r in d["holdings"]] == ["NSDL · Example Securities ••1234", "CDSL · Other Broker ••5678"]
    assert d["stock"] == 330.0, d["stock"]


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


def test_reworded_price_lines():
    # WebFetch sometimes restates the response instead of returning it verbatim
    text = ("- INE000A01011: 1,872.60 (NSE, 2026-12-11)\n2. INF000B01022: 21.5\n"
            "It lists INE000C01033 at 3225, INE000D01044 at 118.49, and INE000E01055 -.")
    p = value.read_prices(text)
    assert p["INE000A01011"] == (1872.6, "2026-12-11", "nse")
    assert p["INF000B01022"] == (21.5, None, "web")
    assert p["INE000C01033"][0] == 3225.0 and p["INE000D01044"][0] == 118.49
    assert "INE000E01055" not in p


def test_items_without_isin_keep_statement_value():
    h = {"items": [{"isin": None, "name": "Example Pension Scheme E", "kind": "nps", "qty": 10, "cas_price": 50.0, "cas_value": 500.0}]}
    d = value.build(h, {}, "2026-12-11", "x")
    assert d["nps"] == 500.0 and d["pricing"]["missing"] == []


def test_codes_match_price_service():
    # same values as the JavaScript code() in the price service (mysite/netlify/lib/nwprices.mjs)
    assert [value.code(i) for i in ("INE742F01042", "IN0020190461", "INF846K01J46", "INE009A01021")] == ["p2nd", "73wr", "eq84", "eh59"]


def test_plan_uses_distinct_parameter_names(tmp=None):
    import io, json, os, tempfile, contextlib
    d = tempfile.mkdtemp()
    h = os.path.join(d, "h.json")
    json.dump({"items": [{"isin": f"INE{i:04d}A0101"} for i in range(50)]}, open(h, "w"))
    cwd = os.getcwd(); os.chdir(d)
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            value.plan([h])
    finally:
        os.chdir(cwd)
    urls = out.getvalue().split()
    assert len(urls) == 2 and "&c2=" in urls[0] and "&c=" not in urls[0]
    assert all(len(u) <= 240 for u in urls)


def test_code_reply_lines_are_read():
    text = "# Net Worth Log prices\nINE000A01011 110 2026-12-10 nse\nINE999Z01099 5 2026-12-10 nse\n# 2 of 2 codes found\n"
    p = value.read_prices(text)
    d = value.build(H, p, "2026-12-11", "x")   # INE999Z01099 shares a code with nothing held: ignored
    assert {r["isin"] for r in d["holdings"]} == {i["isin"] for i in H["items"]}


def test_addresses_are_dated_and_short(tmp=None):
    import contextlib, io, json, os, re, tempfile
    d = tempfile.mkdtemp(); cwd = os.getcwd(); os.chdir(d)
    try:
        isins = [f"INE{i:04d}A0101" for i in range(113)]
        json.dump({"items": [{"isin": i} for i in isins]}, open("h.json", "w"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            value.plan(["h.json"])
        urls = out.getvalue().split()
        assert urls and all(re.search(r"&d=\d{8}$", u) for u in urls), urls
        assert max(len(u) for u in urls) <= 240, max(len(u) for u in urls)
    finally:
        os.chdir(cwd)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
