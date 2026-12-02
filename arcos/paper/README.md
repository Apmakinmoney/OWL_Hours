# ARCOS paper (shadow) decisions

One file per trading day: `YYYY-MM-DD.json` with the candidate in "paper" (see registry.json),
each live entry ARCOS took and what the candidate would have done on the same trade.
No orders are ever placed from here.

Current paper candidate: **v1.2** (take profit +35% vs live +30%), paper_start 2026-12-03, 10 trading days.
Queued: **v1.3** (retest-only ORB entries) passed backtest gates on 2026-12-02; waits for the paper slot.
