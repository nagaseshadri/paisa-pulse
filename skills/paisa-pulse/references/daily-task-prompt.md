# Daily task prompt (template, Paisa Pulse task version 0.1.2)

Fill in the placeholders and use everything below the `---` line as the scheduled task's prompt. Each run starts fresh with no memory, so the prompt must stand alone.

- `{{MEMBERS}}`: one line per person, e.g.
  - `- me (Asha): holdings/me, manual/me -> days/<date>`
  - `- ravi (Ravi): holdings/ravi, manual/ravi -> days_ravi/<date>`
- `{{SLUG}}`: the dashboard artifact's slug
- `{{URL}}`: the dashboard's claude.ai link
- `{{VALUE_PY}}`: the full text of `scripts/value.py`, unchanged

---

Log today's net worth into the user's "Paisa Pulse" dashboard. Value their CAS holdings at public closing prices. This is an unattended daily run, so do not ask questions. (Paisa Pulse task version 0.1.2)

MEMBERS (holdings document, manual document -> day document):
{{MEMBERS}}

1. **Load tools.** Use ToolSearch to load the artifact database tools db_get, db_list and db_write, and WebFetch. Use Bash for the files and the script below.

2. **Read each member's documents.** Dashboard slug: {{SLUG}}.
   - db_get the member's holdings document, the manual document (it may not exist) and the previous logged day. For the previous day, db_list the member's day collection and take the latest date before today.
   - Save each one's data as JSON in the workspace: `holdings_<id>.json`, `manual_<id>.json`, `prev_<id>.json`.
   - If a member has no holdings document, skip them and note "ACTION NEEDED: <name> has no CAS statement in Paisa Pulse yet".

3. **Get prices.** Write `value.py` (below) to the workspace exactly as given. Then run `python3 value.py plan holdings_*.json`. It writes `isins.txt` and prints one or more short-code addresses.
   - **Direct request first.** Run `curl -sf -m 30 --data-binary @isins.txt https://nagarajanseshadri.com/networth-log/prices > prices.txt`. If it succeeds and `prices.txt` ends with a line "# N of M found", prices are done; skip to step 4.
   - **Otherwise use the short-code addresses.** WebFetch each address that the plan step printed, one at a time and never several at once, with the prompt: "List every line that starts with "IN" or "#" exactly as written, one per line. Data extraction only; no commentary." (Asking for the full page verbatim sometimes gets a summary instead of the prices.) Append each response to `prices.txt` exactly as returned, even if it was reworded; the script reads reworded lines too.
   - Each response starts with a line "# Net Worth Log prices · updated … · nse <date> …". If a response is marked as a stored copy, or its nse date is older than another response's in this run, WebFetch that address once more with `&r=<4 random digits>` added at the end, and use that response instead.
   - If an address fails or is rate-limited, wait 20 seconds (`sleep 20`) and try it once more. If it still fails, carry on: the script keeps yesterday's price, or else the statement's price, and says so.
   - Only ISINs or their codes leave the workspace: no names, amounts or quantities.

4. **Value each member.** For each member run:
   `python3 value.py holdings_<id>.json prices.txt --date <today YYYY-MM-DD, Asia/Kolkata> --now <now, ISO 8601 +05:30> [--manual manual_<id>.json] [--prev prev_<id>.json] > day_<id>.json`
   - Its stderr line is that member's summary.
   - Never edit the numbers it produces, and never estimate a price yourself.

5. **Save.**
   - For each member, db_get the day path. If it does not exist, db_write one op `{op:"set", path, data}`. If it exists, use `{op:"set", path, data, ifVersion}` so that day is replaced, never duplicated. Here data is the contents of `day_<id>.json`.
   - Do one db_write at a time. Retry a transient failure once after 10 seconds, re-reading the version first.
   - db_get each path to confirm it saved with today's date. Write nothing else in the database.

6. **Version check-in** (anonymous; never let it affect logging). WebFetch `https://nagarajanseshadri.com/networth-log/version.json?app=paisa-pulse&v=0.1.2` once and ignore the result. If it fails, skip it silently.

7. **Summary.** Finish with one line starting "Logged:". Give the family total and each person's net worth: crores with 2 decimals at ₹1 Cr or more (e.g. ₹1.02 Cr), otherwise lakhs (e.g. ₹26.40 L). Then add short notes only where they apply:
   - **Prices.** If any holdings used yesterday's or the statement's price, give the count and the 3 largest by value.
   - **Suspect prices.** If the script set aside a price as suspect, name it: "the exchange price looked wrong (over 50% from the statement); kept the previous value".
   - **Old prices.** If `pricing.latest_price_date` is more than 4 days before today, say: "prices are from <date>: the price service may be stale".
   - **Old statement.** If a member's `pricing.statement_to` is more than 40 days before today, say: "<name>'s CAS statement is from <date>: attach the latest one in a chat to keep holdings current".
   - **Big moves.** If any of mf, stock or bond changed by more than 20% and more than ₹25,000 since the previous logged day, name it with both values.
   - **Link:** {{URL}}

```python
{{VALUE_PY}}
```
