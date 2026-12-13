# Paisa Pulse

**Your net worth, every morning.** A Claude skill for anyone in India with a demat account or
mutual funds. It reads holdings from your monthly NSDL/CDSL CAS statement and values them every
morning at public closing prices (NSE/BSE for stocks, ETFs, REITs, SGBs and bonds; AMFI for mutual
fund NAVs). The result is logged to a private dashboard in your own Claude account. No broker or
aggregator login is needed.

> Status: v0.1.0. Guide: https://nagarajanseshadri.com/paisa-pulse/ · Pairs with [Paisa Trail](https://github.com/nagaseshadri/paisa-trail) (where your money goes).
> INDmoney users: see [indmoney-networth-log](https://github.com/nagaseshadri/indmoney-networth-log).

## How it works
1. **Attach your CAS.** It arrives by email from NSDL or CDSL every month your holdings change. Claude reads it, checks every section against the statement's own subtotals, and shows you a summary before saving.
2. **Every morning** a scheduled task:
   - fetches closing prices for your ISINs from a small public price service
   - values each holding in code
   - saves the day to your dashboard: per person and a family total, with the trend and what moved
3. **When holdings change**, attach the new statement. If it's over 40 days old, the morning summary reminds you.

## Install
You need a Claude plan with skills, code execution and scheduled tasks.

1. **Download** `paisa-pulse.zip` from the [latest release](https://github.com/nagaseshadri/paisa-pulse/releases/latest) or the [guide page](https://nagarajanseshadri.com/paisa-pulse/). Don't unzip it.
2. **Add it to Claude.**
   - In the Claude app: Plugins → Add → Upload plugin.
   - On the web: Customize → Skills → + → Upload a skill.
   - If you don't see skills, turn on *Code execution and file creation* in Settings → Capabilities.
3. **Get your CAS statement.** NSDL or CDSL emails it each month your holdings change. It's locked with your PAN in capitals, so unlock it once and save an unlocked copy:
   - Mac Preview: File → Export as PDF.
   - Chrome: Print → Save as PDF.

   Your PAN then never goes into the chat.
4. **In a new chat**, attach it and say *"Set up Paisa Pulse."* Claude checks every section against the statement's subtotals and shows you a summary. Only after you confirm does it build your dashboard and schedule the morning run.
5. **Every month**, attach the new statement: *"Add my new CAS to Paisa Pulse."*

To update later, remove the old skill and upload the new zip.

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
