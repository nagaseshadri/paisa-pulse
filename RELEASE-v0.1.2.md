## Paisa Pulse v0.1.2

Fix: the morning run sometimes logged an earlier day's prices. The page reader the task uses could hand back a stored copy of a price address it had read before, so on some days every holding kept the previous day's price and the dashboard's Change column showed 0. Each day's price addresses are now new ones, and the task re-reads any answer that is a stored copy or older than the rest.

With dashboard 1.17.2, Change in the Holdings table is also against the last trading day's close, so weekends and holidays show that day's move.

**To update:** the dashboard shows a "Copy update message" button. Paste that message into Claude.

Guide: https://nagarajanseshadri.com/paisa-pulse/
