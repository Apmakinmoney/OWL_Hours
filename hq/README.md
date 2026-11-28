# Owl Hours HQ bridge

- `outbox/` — any run drops a report here as `<channel>__<anything>.md`; the **Owl HQ Discord bridge** workflow posts it to that Discord channel and removes the file.
- `inbox.json` — the CEO's Discord messages and task assignments ("Assign Kenji: ..."), queued for the department runs. Runs mark items `"status": "done"` when they answer.
- `discord.json` — channel IDs (no secrets).

Channels: ceo-desk, ask-the-office, exec-meeting, morgan-reports, alerts, pre-market-brief, arcos-trading, research-bench, compliance, quant-lab, data-security, engineering, product-growth, ops-wrap, cio-cfo-sunday.
