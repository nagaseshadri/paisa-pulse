#!/usr/bin/env python3
"""Value one person's CAS holdings at public closing prices; print that day's log document.

The morning task embeds this file in its prompt, so keep it standard-library only and short.

  python3 value.py plan holdings_me.json [holdings_ravi.json ...]
      writes isins.txt (every ISIN held, for the direct request) and prints the short-code
      addresses to read with WebFetch when the direct request isn't allowed

  python3 value.py holdings.json prices.txt --date 2026-12-11 --now 2026-12-11T08:40:00+05:30 \
      [--manual manual.json] [--prev prev_day.json] > day.json

holdings.json  the data of the dashboard's holdings/<member> document (from cas_holdings.py)
prices.txt     the text returned by /networth-log/prices (lines "ISIN price date source" or "ISIN -");
               several responses can be concatenated; anything else in the file is ignored
manual.json    optional data of manual/<member>: other assets and loans the user entered
prev_day.json  optional: the previous logged day, to keep yesterday's price when a price looks wrong

The output has the same fields as the INDmoney net worth log, so the shared dashboard reads it.
A summary for the task's message goes to stderr.
"""
import argparse, datetime, json, re, sys

VERSION = "0.1.2"
BUCKET = {"equity": "stock", "etf": "stock", "reit": "stock", "demat_mf": "mf", "mf": "mf",
          "bond": "bond", "sgb": "bond", "gsec": "bond", "nps": "nps"}
MANUAL = {"bank": "sa", "nps": "nps", "vehicle": "vehicle"}   # every other manual kind counts as "other"
# One price per ISIN. WebFetch sometimes rewords the response ("- ISIN: price (NSE, date)", "ISIN at price"),
# so read any ISIN followed closely by a number; date and source are optional.
PRICE = re.compile(r"\b(IN[A-Z0-9]{10})\b[^0-9A-Z\n]{0,8}?(?:(-)(?![\d])|(\d+(?:,\d{2,3})*(?:\.\d+)?))((?:(?!IN[A-Z0-9]{10})[^\n;]){0,40})")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SRC = re.compile(r"\b(nse|bse|amfi)\b", re.I)
JUMP = 0.5   # a market price more than 50% away from the statement / last price is not trusted


PRICES_URL = "https://nagarajanseshadri.com/networth-log/prices"
CODES_PER_PARAM = 20   # WebFetch refuses a query parameter longer than about 100 characters
PARAMS_PER_URL = 2     # and a whole address longer than about 250 (with room for &d=<date>)


def code(isin):
    """4-character code for an ISIN: FNV-1a (32-bit) mod 36^4, base 36. Same as the price service's code()."""
    h = 0x811C9DC5
    for ch in isin.encode():
        h = ((h ^ ch) * 0x01000193) & 0xFFFFFFFF
    h %= 36 ** 4
    out = ""
    for _ in range(4):
        h, r = divmod(h, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
    return out


def plan(paths):
    isins = sorted({it["isin"] for p in paths for it in json.load(open(p)).get("items", [])
                    if it.get("isin") and re.fullmatch(r"IN[A-Z0-9]{10}", it["isin"])})
    open("isins.txt", "w").write("\n".join(isins) + "\n")
    codes = sorted({code(i) for i in isins})
    params = ["".join(codes[k:k + CODES_PER_PARAM]) for k in range(0, len(codes), CODES_PER_PARAM)]
    # distinct names (c, c2): WebFetch passes on only the first of several parameters with the same name
    # &d=<today>: the page reader can return a stored copy of an address it read before, so each day's addresses
    # are new ones (the price service ignores d)
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime("%Y%m%d")
    urls = [PRICES_URL + "?" + "&".join(f"c{j + 1 if j else ''}={p}" for j, p in enumerate(params[k:k + PARAMS_PER_URL])) + f"&d={day}"
            for k in range(0, len(params), PARAMS_PER_URL)]
    for u in urls:
        print(u)
    print(f"# {len(isins)} ISINs in isins.txt; {len(codes)} codes in {len(urls)} addresses", file=sys.stderr)


def read_prices(text):
    out = {}
    for m in PRICE.finditer(text):
        isin, dash, num, tail = m.groups()
        if dash or not num or isin in out:
            continue
        d, src = DATE.search(tail), SRC.search(tail)
        out[isin] = (float(num.replace(",", "")), d.group(0) if d else None, src.group(1).lower() if src else "web")
    return out


def value_items(items, prices, prev):
    rows, notes = [], {"missing": [], "suspect": []}
    last = {r["isin"]: r for r in (prev or {}).get("holdings", [])}
    for it in items:
        isin, qty = it.get("isin"), it.get("qty") or 0
        ref = it.get("cas_price")
        p = prices.get(isin)
        price, date, src = (p if p else (None, None, None))
        if price is not None and ref and abs(price / ref - 1) > JUMP and not (isin in last and last[isin].get("src") in ("nse", "bse", "amfi", "web") and abs(price / last[isin]["price"] - 1) <= JUMP):
            notes["suspect"].append(it.get("name") or isin)
            price = None
        if price is None:
            if isin in last and last[isin].get("price") and last[isin].get("src") != "cas":
                price, date, src = last[isin]["price"], last[isin].get("date"), last[isin]["src"] + "-held"
            else:
                price, date, src = ref, it.get("cas_date"), "cas"
            if p is None and isin:
                notes["missing"].append(it.get("name") or isin)
        val = round(qty * price, 2) if price is not None else (it.get("cas_value") or 0)
        rows.append({"isin": isin, "name": (it.get("name") or "")[:60], "kind": it["kind"], "qty": qty,
                     "price": price, "date": date, "src": src, "value": val,
                     "acct": (it.get("account") or "")[:48]})
    return rows, notes


def build(h, prices, date, now, manual=None, prev=None):
    rows, notes = value_items(h.get("items", []), prices, prev)
    b = {k: 0.0 for k in ("mf", "bond", "stock", "us_stock", "nps", "sa", "vehicle", "other")}
    for r in rows:
        b[BUCKET.get(r["kind"], "other")] += r["value"]
    m = manual or {}
    sa_accounts = []
    for a in m.get("assets", []):
        k = MANUAL.get(a.get("kind"), "other")
        b[k] += a.get("value") or 0
        if k == "sa":
            sa_accounts.append({"name": a.get("name"), "balance": a.get("value") or 0})
    loans = [{"lender": l.get("lender"), "type": l.get("type"), "balance": l.get("balance") or 0} for l in m.get("loans", [])]
    cards = [{"name": c.get("name"), "due": c.get("due") or 0} for c in m.get("cards", [])]
    home = sum(l["balance"] for l in loans if "home" in (l["type"] or "").lower() or "housing" in (l["type"] or "").lower())
    liab = sum(l["balance"] for l in loans) + sum(c["due"] for c in cards)
    assets = round(sum(b.values()), 2)
    dates = sorted(r["date"] for r in rows if r["date"] and r["src"] in ("nse", "bse", "amfi", "web"))
    doc = {"date": date, "captured_at": now, "source": "Paisa Pulse: CAS holdings x public prices",
           "net_worth": round(assets - liab, 2), "assets": assets, "invested": None,
           "liabilities": round(liab, 2), "home_loan": round(home, 2), "credit_card_due": round(sum(c["due"] for c in cards), 2),
           "loans": loans, "cards": cards, **{k: round(v, 2) for k, v in b.items()}, "sa_accounts": sa_accounts,
           "holdings": rows,
           "pricing": {"version": VERSION, "statement_to": (h.get("statement") or {}).get("to"),
                       "latest_price_date": dates[-1] if dates else None, "priced": sum(r["src"] in ("nse", "bse", "amfi", "web") for r in rows),
                       "held": sum(r["src"].endswith("-held") for r in rows), "statement_price": sum(r["src"] == "cas" for r in rows),
                       "missing": notes["missing"][:20], "suspect": notes["suspect"][:20]}}
    if m:
        doc["manual_as_of"] = m.get("updated")
    return doc


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "plan":
        return plan(sys.argv[2:])
    ap = argparse.ArgumentParser()
    ap.add_argument("holdings"); ap.add_argument("prices")
    ap.add_argument("--date", required=True); ap.add_argument("--now", required=True)
    ap.add_argument("--manual"); ap.add_argument("--prev")
    a = ap.parse_args()
    load = lambda p: json.load(open(p)) if p else None
    doc = build(load(a.holdings), read_prices(open(a.prices).read()), a.date, a.now, load(a.manual), load(a.prev))
    json.dump(doc, sys.stdout, separators=(",", ":"))
    p = doc["pricing"]
    print(f"net_worth {doc['net_worth']} | priced {p['priced']}, held from yesterday {p['held']}, statement price {p['statement_price']}"
          f" | latest price {p['latest_price_date']} | statement to {p['statement_to']}"
          + (f" | suspect: {', '.join(p['suspect'])}" if p["suspect"] else ""), file=sys.stderr)


if __name__ == "__main__":
    main()
