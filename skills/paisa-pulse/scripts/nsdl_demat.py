#!/usr/bin/env python3
"""Parse demat holdings (equities, demat MFs/ETFs/REITs, corporate bonds, SGBs) from NSDL e-CAS text.

Input: text extracted page by page from the (unlocked) NSDL CAS PDF. cas_holdings.py reads the mutual
fund folios and NPS; this reads the demat part. Checked against each "Sub Total".
Matched every subtotal of real October and November 2026 statements (NSDL and CDSL layouts),
with text from pypdf; pdfminer and pdftotext's default mode lay the rows out differently.

Usage: python3 nsdl_demat.py cas_text.txt [--out demat.json]
Normally called from cas_holdings.py, which extracts the text and never writes it to disk.
Keeps the client ID's last 4 digits only; never reads or keeps the PAN.
"""
import re, sys, json

ISIN = re.compile(r'^(IN[A-Z0-9]{10})\b\s*(.*)$')
DATE = re.compile(r'\d{2}-[A-Za-z]{3}-\d{4}')
NUM = re.compile(r'\d[\d,]*(?:\.\d+)?')
SECTIONS = [('Equities (E)', 'equity'), ('Mutual Funds (M)', 'demat_mf'), ('Corporate Bonds (C)', 'bond'),
            ('Sovereign Gold Bonds (SGB)', 'sgb'), ('Government Securities (G)', 'gsec')]


def nums(s):
    return [float(x.replace(',', '')) for x in NUM.findall(DATE.sub(' ', s))]


def ascii_line(s):
    return all(ord(c) < 128 for c in s.replace('`', '').replace('₹', ''))


def parse(text):
    lines = [l.strip() for l in text.splitlines()]
    acct, sec, out, subtotals, totals = None, None, [], [], []
    dps = [(a, b.strip()) for a, b in (re.match(r'^(NSDL|CDSL) Demat Account (.+)$', l).groups() for l in lines if re.match(r'^(NSDL|CDSL) Demat Account (?!ACCOUNT)[A-Z]', l))]
    i = 0
    while i < len(lines):
        l = lines[i]
        m = re.match(r'^(NSDL|CDSL) Demat Account ACCOUNT HOLDER$', l)
        if m:
            dp = lines[i + 1] if i + 1 < len(lines) else ''
            ids = re.search(r'DP ID\s*:\s*(\S+)\s+Client ID:\s*(\S+)', lines[i + 2] if i + 2 < len(lines) else '')
            known = [n for d, n in dps if d == m.group(1) and dp.startswith(n)]
            acct = {'depository': m.group(1), 'dp': known[0] if known else dp.split(' (PAN')[0][:40],
                    'client_last4': ids.group(2)[-4:] if ids else None}
            sec = None; i += 1; continue
        for key, name in SECTIONS:
            if key in l and not re.search(r'\d%?\s*$', l):
                sec = name
        if l.startswith('Sub Total') and NUM.search(l):
            subtotals.append((acct and acct['depository'], sec, nums(l)[-1]))
        if re.match(r'^Total [\d,]+\.\d+$', l) and acct:
            totals.append((acct['depository'], acct['dp'], nums(l)[-1]))
            acct = None; sec = None
        if re.match(r'^Mutual Fund Folios\b', l) and 'Folios (F)' not in l and acct:
            acct = None  # folio section (read by cas_holdings.py) follows the demat accounts
        mm = ISIN.match(l)
        if mm and acct and sec:
            isin, rest = mm.group(1), mm.group(2)
            block = [rest] if rest else []
            j = i + 1
            while j < len(lines) and not ISIN.match(lines[j]) and not lines[j].startswith(('Sub Total', 'ISIN', '=====PAGE')):
                if ascii_line(lines[j]) and lines[j]:
                    block.append(lines[j])
                j += 1
            numeric = [b for b in block if nums(b)]
            last = numeric[-1] if numeric else ''
            n = nums(last)
            rec = {'depository': acct['depository'], 'dp': acct['dp'], 'client_last4': acct['client_last4'],
                   'section': sec, 'isin': isin, 'value': n[-1] if n else None}
            if acct['depository'] == 'CDSL':
                pure = [b for b in block if re.fullmatch(r'[\d,]+\.\d+', b)]
                rec['qty'] = float(pure[0].replace(',', '')) if pure else None
                rec['price'] = n[-2] if len(n) >= 2 else None
                name_lines = [b for b in block if not re.fullmatch(r'[\d,.\s]+', b)]
            else:
                k = 4 if sec in ('bond', 'sgb', 'gsec') else 3
                rec['qty'] = n[-k] if len(n) >= k else None
                rec['price'] = n[-2] if len(n) >= 2 else None
                name_lines = [b for b in block if 'locked-in' not in b and not re.fullmatch(r'[\d,.\s]+', b)]
                if sec in ('bond', 'sgb', 'gsec'):
                    name_lines = [b for b in name_lines if b != last]
                if sec in ('bond', 'sgb'):
                    name_lines = [b for b in name_lines if not re.match(r'^(Fixed|Once|Twice|Floating|\d)', b)]
                    lead = re.sub(r'\s*' + NUM.pattern + r'.*$', '', DATE.sub('', last)).strip()
                    if lead and not lead.startswith(('Once', 'Twice')):
                        name_lines.append(lead)
            name = ' '.join(name_lines)
            sym = re.match(r'^([A-Z0-9&\-]+)\.(NSE|BSE)\s+(.*)$', name)
            if sym:
                rec['symbol'], rec['exchange'], name = sym.group(1), sym.group(2), sym.group(3)
            if sec in ('equity', 'demat_mf') and acct['depository'] == 'NSDL':
                name = re.sub(r'(\s+[\d,]+(?:\.\d+)?){%d}\s*$' % (4 if sec == 'equity' else 3), '', name)
            rec['name'] = re.sub(r'\s+', ' ', name).strip()[:120]
            out.append(rec)
            i = j; continue
        i += 1
    return out, subtotals, totals


if __name__ == '__main__':
    import argparse
    from collections import defaultdict
    ap = argparse.ArgumentParser()
    ap.add_argument('text')
    ap.add_argument('--out')
    a = ap.parse_args()
    recs, subs, tots = parse(open(a.text).read())
    agg = defaultdict(float)
    for r in recs:
        agg[(r['depository'], r['section'])] += r['value'] or 0
    print('records', len(recs))
    for k, v in agg.items():
        print(k, round(v, 2))
    print('sub totals in statement', subs)
    print('account totals', tots)
    print('incomplete', [r for r in recs if r['qty'] is None or r['value'] is None][:5])
    if a.out:
        json.dump(recs, open(a.out, 'w'), indent=1)
