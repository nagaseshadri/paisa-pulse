#!/usr/bin/env python3
"""Turn an NSDL / CDSL e-CAS PDF into Paisa Pulse's holdings/<member> document.

  pip install --break-system-packages -q pypdf
  CAS_PASSWORD='<password>' python3 cas_holdings.py CAS.pdf --member me --out holdings_me.json
  unset CAS_PASSWORD; rm CAS.pdf
  (leave CAS_PASSWORD unset if the user attached a copy with the password already removed)

Demat holdings (stocks, ETFs, REITs, demat MF units, bonds, SGBs, G-secs) come from nsdl_demat.py;
mutual fund folios (statement-of-account units) and NPS come from this file. Text is extracted with
pypdf, which the parser is tuned to (pdfminer and casparser 1.5 don't read this layout). Every
section is checked against the statement's own "Sub Total"; mismatches are printed as STOP lines.
Folios of the same scheme are merged, so folio numbers are never needed or kept.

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
    import pypdf
    r = pypdf.PdfReader(pdf)
    if r.is_encrypted and not r.decrypt(pw or ""):
        raise ValueError("incorrect password")
    return "\n".join(f"=====PAGE {n}=====\n" + (p.extract_text() or "") for n, p in enumerate(r.pages, 1))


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
    if s in ("equity", "demat_mf") and re.search(r"\bREIT\b|INVIT|INFRASTRUCTURE INVESTMENT TRUST|REAL ESTATE INVESTMENT", n):
        return "reit"
    if s in ("equity", "demat_mf") and re.search(r"\bETF\b|BEES\b|EXCHANGE TRADED", n):
        return "etf"
    return s


NUM = r"-?[\d,]+\.\d+"
FOLIO_ROW = re.compile(r"^(?P<name>.*?)\s*\S+\s+(?P<units>" + NUM + r")\s+" + NUM + r"\s+(?P<cost>" + NUM + r")\s+(?P<nav>" + NUM + r")\s+(?P<value>" + NUM + r")\s+" + NUM + r"$")
NPS_ROW = re.compile(r"^(?P<name>[A-Z].*?)\s+(?P<units>" + NUM + r")\s+(?P<nav>" + NUM + r")\s+(?P<value>" + NUM + r")$")
f_ = lambda x: float(x.replace(",", ""))


def section(text, start, stop="Sub Total"):
    """Lines from the first `start` heading up to its Sub Total; returns (lines, subtotal or None)."""
    i = text.find(start)
    if i < 0:
        return [], None
    out = []
    for l in text[i + len(start):].splitlines():
        l = l.strip()
        m = re.match(r"^Sub Total\s+(" + NUM + r")$", l)
        if m:
            return out, f_(m.group(1))
        out.append(l)
    return out, None


def parse_folios(text, warnings):
    """Mutual Fund Folios (F): one row per folio, merged per scheme. Folio numbers are dropped here."""
    lines, sub = section(text, "ISIN UCC ISIN Description Folio No.")
    if not lines:
        return [], None
    rows, cur = [], None
    for l in lines:
        if re.fullmatch(r"(IN[A-Z0-9]{10}|UNCLAIM\w*)", l):
            cur = {"isin": l, "parts": []}
            continue
        if cur is None or not l.isascii():
            continue
        if not cur["parts"] and re.fullmatch(r"[A-Z0-9 ]{6,}", l) and not re.search(r"[a-z]", l) and len(cur["parts"]) == 0 and (l == "NOT AVAILABLE" or re.fullmatch(r"[A-Z]{2,}\d+|[A-Z0-9]{6,12}", l)):
            continue  # UCC code
        m = FOLIO_ROW.match(l)
        if m:
            name = " ".join(cur["parts"] + [m.group("name")]).strip()
            rows.append({"isin": cur["isin"], "name": name, "units": f_(m.group("units")), "cost": f_(m.group("cost")),
                         "nav": f_(m.group("nav")), "value": f_(m.group("value"))})
            cur = None
        else:
            cur["parts"].append(l)
    merged = {}
    for r in rows:
        real = bool(re.fullmatch(r"IN[A-Z0-9]{10}", r["isin"]))
        key = r["isin"] if real else "UNCLAIMED:" + r["name"]
        m = merged.setdefault(key, {"isin": r["isin"] if real else None, "name": re.sub(r"\s+", " ", r["name"])[:120], "kind": "mf",
                                    "qty": 0.0, "cas_price": r["nav"], "cas_value": 0.0, "cas_cost": 0.0, "account": "Mutual fund folios"})
        m["qty"] = round(m["qty"] + r["units"], 4); m["cas_value"] = round(m["cas_value"] + r["value"], 2); m["cas_cost"] = round(m["cas_cost"] + r["cost"], 2)
        if not real:
            m["note"] = "no ISIN (unclaimed redemption plan); kept at statement value"
    items = list(merged.values())
    if any(not i["isin"] for i in items):
        warnings.append("unclaimed redemption plan(s) have no ISIN, so they stay at the statement value until the next statement")
    return items, sub


def parse_nps(text):
    lines, sub = section(text, "National Pension System (NPS) Holding Details")
    items = []
    for l in lines:
        m = NPS_ROW.match(l)
        if m and "PRAN" not in l:
            items.append({"isin": None, "name": m.group("name")[:120], "kind": "nps", "qty": f_(m.group("units")),
                          "cas_price": f_(m.group("nav")), "cas_value": f_(m.group("value")), "account": "NPS",
                          "note": "NPS NAVs aren't in the price service yet; kept at statement value"})
    return items, sub


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf"); ap.add_argument("--member", required=True); ap.add_argument("--out", required=True)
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
        if dep and sec:
            want[(dep, sec)] += v
    checks = []
    for k in sorted(set(got) | set(want), key=str):
        ok = abs(got[k] - want[k]) <= TOL * max(1, sum(1 for x in subs if (x[0], x[1]) == k))
        checks.append({"depository": k[0], "section": k[1], "parsed": round(got[k], 2), "statement": round(want[k], 2), "ok": ok})
        if not ok:
            print(f"STOP: {k[0]} {k[1]} parsed ₹{got[k]:,.2f} but the statement's subtotal is ₹{want[k]:,.2f}")
    for r in recs:
        if r["qty"] is None and r.get("price") and r.get("value"):
            r["qty"] = round(r["value"] / r["price"], 3)   # e.g. ELSS rows with a "locked-in" line
        if r["qty"] is None or r["value"] is None:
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
    for label, (extra, sub) in (("folios", parse_folios(text, warnings)), ("nps", parse_nps(text))):
        items += extra
        if extra or sub is not None:
            got_v = round(sum(i["cas_value"] for i in extra), 2)
            ok = sub is not None and abs(got_v - sub) <= TOL
            checks.append({"depository": "-", "section": label, "parsed": got_v, "statement": sub, "ok": ok})
            if not ok:
                print(f"STOP: {label} parsed ₹{got_v:,.2f} but the statement's subtotal is {sub}")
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
