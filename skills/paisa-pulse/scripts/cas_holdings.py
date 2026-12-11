#!/usr/bin/env python3
"""Turn an NSDL / CDSL e-CAS PDF into Paisa Pulse's holdings/<member> document.

  pip install --break-system-packages -q casparser      # also installs pdfminer.six
  CAS_PASSWORD='<password>' python3 cas_holdings.py CAS.pdf --member me --out holdings_me.json
  unset CAS_PASSWORD; rm CAS.pdf
  (leave CAS_PASSWORD unset if the user attached a copy with the password already removed)

Demat holdings (stocks, ETFs, REITs, demat MF units, bonds, SGBs, G-secs) come from nsdl_demat.py;
mutual fund folios (statement-of-account units) come from casparser. Every demat section is checked
against the statement's own "Sub Total" lines; mismatches are printed as STOP lines.

Kept: ISIN, name, symbol, kind, quantity, statement price and value, and an account label like
"NSDL · <DP name> ••1234". Never kept: PAN, full DP or client ID, folio numbers, investor name,
address, email, mobile, nominees. The extracted text stays in memory and is never written to disk
(unless --dump-text is given for debugging on the author's machine).
"""
import argparse, datetime as dt, io, json, os, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import nsdl_demat  # noqa: E402

DOC_VERSION = "0.1"
DATE = r"(\d{2}-[A-Za-z]{3}-\d{4})"
TOL = 1.0   # rupees of rounding allowed per subtotal


def extract_text(pdf, pw):
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer
    pages = []
    for n, page in enumerate(extract_pages(pdf, password=pw or ""), 1):
        parts = [el.get_text() for el in page if isinstance(el, LTTextContainer)]
        pages.append(f"=====PAGE {n}=====\n" + "".join(parts))
    return "\n".join(pages)


def iso(d):
    try:
        return dt.datetime.strptime(d, "%d-%b-%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def period(text):
    m = re.search(r"period\s+(?:from\s+)?" + DATE + r"\s+to\s+" + DATE, text, re.I) or \
        re.search(DATE + r"\s+to\s+" + DATE, text[:4000])
    return (iso(m.group(1)), iso(m.group(2))) if m else (None, None)


def kind_of(r):
    s, n = r["section"], (r.get("name") or "").upper()
    if s == "equity" and re.search(r"\bREIT\b|INVIT|INFRASTRUCTURE INVESTMENT TRUST|REAL ESTATE INVESTMENT", n):
        return "reit"
    if s in ("equity", "demat_mf") and re.search(r"\bETF\b|BEES\b|EXCHANGE TRADED", n):
        return "etf"
    return s


def folios(pdf, pw, demat_isins, warnings):
    """Mutual fund folios via casparser; schema-tolerant. Units already counted in demat are skipped."""
    try:
        import casparser
        data = casparser.read_cas_pdf(pdf, pw or "")
        if hasattr(data, "model_dump"):
            data = data.model_dump(by_alias=True, mode="json")
        data = json.loads(json.dumps(data, default=str))
    except Exception as e:  # noqa: BLE001
        warnings.append(f"casparser could not read the mutual fund folios ({type(e).__name__}); folios left out")
        return []
    out, seen = [], set()

    def num(d, *keys):
        for k in keys:
            v = d.get(k)
            if isinstance(v, (int, float)) or (isinstance(v, str) and re.fullmatch(r"-?[\d.]+", v)):
                return float(v)
        return None

    def walk(x, in_demat=False):
        if isinstance(x, dict):
            t = str(x.get("type") or x.get("account_type") or "").upper()
            demat = in_demat or t in ("NSDL", "CDSL")
            isin = x.get("isin")
            units = num(x, "units", "balance", "close", "num_units", "closing_balance")
            if isinstance(isin, str) and re.fullmatch(r"INF[A-Z0-9]{9}", isin) and units and not demat:
                nav = num(x, "nav", "price")
                val = num(x, "value", "market_value", "valuation")
                if isinstance(x.get("valuation"), dict):
                    nav = nav or num(x["valuation"], "nav"); val = val or num(x["valuation"], "value")
                key = (isin, round(units, 3))
                if isin not in demat_isins and key not in seen:
                    seen.add(key)
                    out.append({"isin": isin, "name": str(x.get("scheme") or x.get("name") or "")[:120], "kind": "mf",
                                "qty": units, "cas_price": nav, "cas_value": val, "account": "Mutual fund folios"})
                return
            for v in x.values():
                walk(v, demat)
        elif isinstance(x, list):
            for v in x:
                walk(v, in_demat)
    walk(data)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf"); ap.add_argument("--member", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--no-folios", action="store_true", help="skip casparser (demat only)")
    ap.add_argument("--dump-text", help="debug only: write the extracted text here")
    a = ap.parse_args()
    pw = os.environ.get("CAS_PASSWORD")
    try:
        text = extract_text(a.pdf, pw)
    except Exception as e:  # noqa: BLE001
        msg = str(e).lower()
        sys.exit("STOP: incorrect password" if "password" in msg or "encrypt" in msg else f"STOP: could not read the PDF ({type(e).__name__})")
    if a.dump_text:
        Path(a.dump_text).write_text(text)
    warnings = []
    recs, subs, tots = nsdl_demat.parse(text)
    if not recs and not re.search(r"NSDL|CDSL", text):
        warnings.append("this does not look like an NSDL / CDSL e-CAS; only mutual fund folios (if any) were read")

    # check each depository + section against the statement's own subtotals
    got, want = defaultdict(float), defaultdict(float)
    for r in recs:
        got[(r["depository"], r["section"])] += r["value"] or 0
    for dep, sec, v in subs:
        want[(dep, sec)] += v
    checks = []
    for k in sorted(set(got) | set(want), key=str):
        ok = abs(got[k] - want[k]) <= TOL * max(1, sum(1 for s in subs if (s[0], s[1]) == k))
        checks.append({"depository": k[0], "section": k[1], "parsed": round(got[k], 2), "statement": round(want[k], 2), "ok": ok})
        if not ok:
            print(f"STOP: {k[0]} {k[1]} parsed ₹{got[k]:,.2f} but the statement's subtotal is ₹{want[k]:,.2f}")
    bad = [r for r in recs if r["qty"] is None or r["value"] is None]
    for r in bad:
        warnings.append(f"incomplete row for {r['isin']} ({r.get('name') or '?'}); kept at statement value")

    f, t = period(text)
    items = []
    for r in recs:
        acct = f"{r['depository']} · {r['dp']}" + (f" ••{r['client_last4']}" if r.get("client_last4") else "")
        it = {"isin": r["isin"], "name": r.get("name") or "", "kind": kind_of(r), "qty": r["qty"],
              "cas_price": r["price"], "cas_value": r["value"], "account": acct}
        if r.get("symbol"):
            it["symbol"], it["exchange"] = r["symbol"], r["exchange"]
        items.append(it)
    if not a.no_folios:
        items += folios(a.pdf, pw, {r["isin"] for r in recs}, warnings)
    for it in items:
        it["cas_date"] = t

    deps = sorted({r["depository"] for r in recs}) or ["CAMS/KFintech"]
    doc = {"member": a.member, "version": DOC_VERSION,
           "statement": {"source": "+".join(deps), "from": f, "to": t},
           "imported": dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds"),
           "accounts": sorted({it["account"] for it in items}),
           "items": items, "checks": checks, "warnings": warnings}
    Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))

    # plain summary for the chat
    by = defaultdict(lambda: [0, 0.0])
    for it in items:
        by[(it["account"], it["kind"])][0] += 1
        by[(it["account"], it["kind"])][1] += it["cas_value"] or 0
    print(f"Statement {f} to {t} · {len(items)} holdings · total ₹{sum(v for _, v in by.values()):,.2f}")
    for (acct, kind), (n, v) in sorted(by.items()):
        print(f"  {acct:<48} {kind:<9} {n:>3}  ₹{v:,.2f}")
    print("Subtotals: " + ("all match" if all(c["ok"] for c in checks) else "MISMATCH, see STOP lines") if checks else "Subtotals: none found")
    for w in warnings:
        print("WARNING:", w)
    if any(not c["ok"] for c in checks):
        sys.exit(2)


if __name__ == "__main__":
    main()
