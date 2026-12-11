# Paisa Pulse

**Your net worth, every morning.** A Claude skill for anyone in India with a demat account or
mutual funds. It reads holdings from your monthly NSDL/CDSL CAS statement and values them every
morning at public closing prices (NSE/BSE for stocks, ETFs, REITs, SGBs and bonds; AMFI for mutual
fund NAVs). The result is logged to a private dashboard in your own Claude account. No broker or
aggregator login is needed.

> Status: v0.1.0, in development. Pairs with [Paisa Trail](https://github.com/nagaseshadri/paisa-trail) (where your money goes).
> INDmoney users: see [indmoney-networth-log](https://github.com/nagaseshadri/indmoney-networth-log).

## How it works
1. **Attach your CAS.** It arrives by email from NSDL or CDSL every month your holdings change. Claude reads it, checks every section against the statement's own subtotals, and shows you a summary before saving.
2. **Every morning** a scheduled task:
   - fetches closing prices for your ISINs from a small public price service
   - values each holding in code
   - saves the day to your dashboard: per person and a family total, with the trend and what moved
3. **When holdings change**, attach the new statement. If it's over 40 days old, the morning summary reminds you.

## Privacy
| Stored | Never stored |
|---|---|
| ISIN, name, quantity, prices used, and an account label with the last 4 digits only | PAN, statement passwords, full DP or client IDs, folio numbers, name, address, email, mobile |

- Only ISINs are sent to the price service. It doesn't log requests.
- You can remove the PDF password yourself before attaching the statement, so it never enters the chat.

## Repo layout
```
skills/paisa-pulse/
  SKILL.md                     instructions Claude follows
  references/cas-import.md     getting and importing the statement
  references/daily-task-prompt.md  the morning task (value.py is embedded at setup)
  scripts/cas_holdings.py      CAS PDF → holdings document (demat, MF folios, NPS), subtotal checks
  scripts/nsdl_demat.py        NSDL / CDSL demat section parser
  scripts/value.py             holdings × prices → one day's log document
  assets/shell.html            dashboard page (loads the shared indmoney-networth-log@1 package)
tests/test_value.py            valuation checks with made-up numbers
build.py                       tests, then dist/paisa-pulse.zip
```

## Build
```
python3 build.py
```

Not financial advice. MIT licence.
