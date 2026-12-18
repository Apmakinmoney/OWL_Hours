# ARCOS paper (shadow) decisions

One file per trading day: `YYYY-MM-DD.json` with the candidate in "paper" (see registry.json),
each live entry ARCOS took and what the candidate would have done on the same trade.
No orders are ever placed from here.

Current paper candidate: **v1.8** (prior-day high/low entries on a retest only; parent live v1.7), paper_start 2026-12-08.
Needs 10 trading days AND 30 paper trades before it can be ready-for-CEO.
Shadow rule: whenever a live book takes a PDH/PDL first-break entry, log what v1.8 would do (wait for a 5-min bar within 30 min that tags the level and closes back beyond it, else no trade).
History: v1.2 (TP +35%) superseded; v1.3 (retest-only ORB) promoted to live in v1.6 by the CEO on Dec 3.
Status Dec 18: 9/10 paper days, 12/30 paper trades (Dec 15 worse, Dec 16 same, Dec 17 worse, Dec 18 better by 116 pts). Trade count, not days, is now the binding gate.
Queued for paper after v1.8: v1.9 (no entries before 09:00) and v1.12 (ATM 0.50 delta), both PASS every backtest gate.
