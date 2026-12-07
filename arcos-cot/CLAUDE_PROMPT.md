# ARCOS COT Intelligence Engine: Claude Code master prompt

Use this when continuing the build in a fresh Claude Code session (saves usage versus a long chat).

You are working in the GitHub repo Apmakinmoney/OWL_Hours, module `arcos-cot/` (separate from the Owl Hours app and the
ARCOS trading runs; do not change their code). Owner: Anthony (CEO), licensed securities professional, not a coder.
Ask for approval as "approved after completion"; ask questions as multiple choice.

What exists (Dec 2026):
- `cot/registry.py`: 6 markets (GC, SI, CL, ES, NQ, DX) mapped to CFTC contract codes and Socrata dataset IDs
  (Disaggregated 72hh-3qpy / kh3c-gbw2, TFF gpe5-46if / yw9f-hn96, Legacy 6dca-aqww / jun7-fc8e). Name check every run.
- `cot/cftc.py`: SODA client (publicreporting.cftc.gov), normalization per official trader category, schedule-based
  publication time + first-seen time (look-ahead protection), retries.
- `cot/indicators.py`: net, weekly change, net % OI, 156-week COT Index, extremes, divergence.
- `cot/signals.py`: transparent evidence score (fast money vs slow money vs price trend). Not a probability. Untested.
- `run.py`: weekly update -> `data/records_*.csv`, `revisions.csv`, `signal_log.csv`, `cot_latest.json`, `ARCOS_COT.xlsx`.
- `export.py`: 9-tab workbook. `ollama_summary.py`: local weekly brief. `ibkr_live.py`: IBKR live adapter (not yet connected).
- `.github/workflows/cot.yml`: runs `run.py` Friday evening + Saturday, commits `arcos-cot/data`.

Rules: official CFTC data only; never fabricate or fill a missing week; label verified vs assumed; no orders, ever;
no secrets in the repo; COT is weekly and lagged (Tuesday data, Friday release) and must never be presented as live.

Next phases (in order): backtesting with train / validation / out-of-sample splits, costs, slippage and a stated roll
method (use max(published_at, first_seen_at) as the availability time); combined futures+options variant; IBKR live
connection once the account and data subscriptions are confirmed; ARCOS app dashboard card; optional PostgreSQL + FastAPI
if the CSV store outgrows itself; private repository + protected main branch before any proprietary logic is added.
