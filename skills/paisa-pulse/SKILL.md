---
name: paisa-pulse
description: Your net worth, every morning, without INDmoney. Reads holdings from the monthly NSDL/CDSL CAS statement, values them each morning at public NSE/BSE closing prices and AMFI NAVs, and logs the result to a private dashboard. Use when someone wants to track net worth from their CAS statement, says "set up Paisa Pulse", or attaches a new CAS to update their holdings.
---

# Paisa Pulse

Your net worth, every morning. Holdings come from the user's own CAS (Consolidated Account
Statement) from NSDL / CDSL. Mutual fund folios and NPS are included. Every morning a scheduled task values them at public closing prices and
saves one snapshot per person to a private dashboard. No broker or aggregator login is needed.
Pairs with **Paisa Trail** (spending from bank statements).

**Current version: 0.1.1** (task version 0.1.1, holdings version 0.1). If the user already has a
Paisa Pulse dashboard, follow **Update** instead of building a second one. INDmoney users get daily
figures straight from INDmoney with the separate `indmoney-networth-log` skill; point them there
if they ask.

This is a tracking tool, not financial advice; say so once at hand-over.

## How the pieces fit

- **Holdings**: one `holdings/<member id>` document per person, imported in chat from their CAS. See `references/cas-import.md`. It is refreshed when a new statement arrives, about monthly.
- **Prices**: `https://nagarajanseshadri.com/networth-log/prices` serves public end-of-day prices by ISIN, shared with the INDmoney log:
  - NSE and BSE bhavcopy for stocks, ETFs, REITs, SGBs and listed bonds
  - AMFI NAVs for mutual funds
  - It is refreshed at 19:00, 00:00 and 07:00 IST, and it receives only ISINs or 4-character codes of them.
  - The morning task first sends every ISIN in one direct request. That works only if the user has allowed `nagarajanseshadri.com` under network access in their Claude settings, which is optional; never ask them to.
  - Otherwise it reads a few short-code addresses with WebFetch, 44 holdings per address. WebFetch refuses any query parameter over about 100 characters (8 full ISINs) and any address over about 250, which is why the codes exist.
- **Morning task**: a scheduled task, by default at 8:40 am IST, built from `references/daily-task-prompt.md`. It fetches prices and runs `scripts/value.py` on each person's holdings, so the arithmetic is done in code. It then saves `days/<date>` (or `days_<id>/<date>`) in the same format as the INDmoney net worth log, plus a `holdings` list and a `pricing` block.
- **Prices that can't be trusted.** If a price is missing, the task keeps yesterday's market price, or else the statement's price, and says so. If an exchange price is more than 50% away from the statement price, it is set aside the same way; thinly traded bonds often do this.
- **Manual items (optional)**: `manual/<member id>` holds assets and loans the CAS doesn't show: bank balances, FDs, EPF, PPF, NPS, real estate, home loan and credit card dues. The user gives them in chat; they are added to each day as entered and never estimated.
- **Dashboard**: the shared Net Worth Log dashboard (`assets/shell.html` loads the `indmoney-networth-log@1` npm package). `config/setup.source = "cas"` tells it the figures come from CAS × prices, not INDmoney.

## What is stored, and what never is

| Stored | Never stored |
|---|---|
| ISIN, name, symbol, kind, quantity, statement price/value, prices used | PAN, CAS passwords |
| an account label such as "NSDL · <DP> ••1234" | full DP ID, client ID or folio numbers |
| | investor name, address, email, mobile, nominees |

`cas_holdings.py` drops all of these before writing; keep it that way. Delete the PDF after import.

## What you need in this session

Check silently before starting. If something is missing, say what in one line and stop.

- **Artifact tool with a database**: publish a page, declare capabilities, and use `db_get` / `db_write` / `db_list` / `list_artifacts`.
- **Scheduling tool**: `create_trigger` / `update_trigger` / `list_triggers`. Without it, build the dashboard and log today, then say the daily run can't be scheduled from here.
- **A shell with pip**, to read the PDF with pypdf.
- **WebFetch**, to get the prices.

## Setup

1. **Look for an existing dashboard.** Check for artifacts titled "Paisa Pulse" that have a `config/setup` document. If there is one, switch to **Update**.
2. **Who is included.** Ask once whose statements will be added. The user is `me`; others get a lowercase slug of their first name (`a-z0-9-`, never `family`). Each person has `collection` `days` (the user) or `days_<id>`.
3. **Publish the dashboard.** Publish `assets/shell.html` unchanged as a new artifact titled **Paisa Pulse** (icon: chart). Declare exactly:
   `{"db": {"rules": [{"path": "", "read": "view", "write": "owner"}]}, "user": {}}`
   Keep the slug and URL.
4. **Save the setup.** Write `config/setup`:
   ```json
   {"source": "cas", "app": "paisa-pulse", "members": [{"id": "me", "label": "<first name>", "collection": "days"}],
    "time": "08:40 Asia/Kolkata", "created": "<today>", "version": "0.1.1", "task_version": "0.1.1",
    "task_name": "Paisa Pulse morning log", "artifact_slug": "<slug>", "artifact_url": "<url>", "holdings": {}}
   ```
5. **Import each person's CAS.** Follow `references/cas-import.md`.
6. **Manual items (optional).** Ask once: "Add bank balances, FDs, EPF/PPF or loans the statement doesn't show? I'll add them as you give them; you can update them any time."
   - If yes, write `manual/<member id>` with this shape: `{"updated": "<today>", "assets": [{"name", "kind": "bank"|"fd"|"epf"|"ppf"|"nps"|"gold"|"real_estate"|"vehicle"|"other", "value"}], "loans": [{"lender", "type", "balance"}], "cards": [{"name": "<card> ••1234", "due"}]}`
   - Only the last 4 digits of a card or account number.
7. **Log today.** Run steps 2–5 of the morning task once in this chat, following the prompt in `references/daily-task-prompt.md`.
8. **Schedule.**
   - Create the task **Paisa Pulse morning log**: `CRON_TZ=Asia/Kolkata 40 8 * * *`, unless the user asks for another time.
   - Use the prompt below the `---` line in `references/daily-task-prompt.md`, filling `{{MEMBERS}}`, `{{SLUG}}` and `{{URL}}`, and `{{VALUE_PY}}` with the full text of `scripts/value.py`.
   - It runs in the cloud, so the user's devices can be off.
   - Only on the project author's own dashboard (`"owner": true` in `config/setup`; never set it for anyone else), add `&o=1` to the check-in address in step 6, so the stats page counts the author's runs apart from other users'.
9. **Hand over.** A few lines:
   - the dashboard, with today's figure per person and the family total
   - entries describe the previous trading day
   - holdings change only when they attach a new CAS, and the summary reminds them after 40 days
   - prices come from public exchange/AMFI files, and only ISINs are sent to the price service
   - turn on notifications for the task
   - not financial advice

## New statement (monthly)

When the user attaches a CAS or says the new one is in, find their dashboard, follow `references/cas-import.md` for that person, and confirm. Nothing else changes.

## Dashboard colours (optional)

When the user asks to change the dashboard's colours or theme: there are four themes, `paisa` (Paisa green, the default), `ocean`, `sunset` and `classic` (yellow), each with a light and a dark version. Merge `{"theme": "<name>"}` into `config/setup` (with `ifVersion`). For their own colours, merge `{"theme": {"accent": "#rrggbb", "accent_dark": "#rrggbb", "slab": "#rrggbb"}}`: `accent` for headings, lines and the chart in light mode, `accent_dark` (a lighter shade) in dark mode, and `slab` for the box behind the net worth figure (a light colour; its text is dark). Only `#rrggbb` values are used. To go back to the default, merge `{"theme": {"__delete__": true}}`. The Colours picker in the dashboard's footer overrides this in one browser.

## Update

Find the dashboard as in setup step 1. If `config/setup.task_version` is older than this skill's, replace only the prompt of the task named in `config/setup.task_name`, filled as in setup step 8. Keep its schedule, name, notifications and approval setting. Then merge the new `version` and `task_version` into `config/setup`.
