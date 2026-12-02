# ARCOS

Platform family: **ARCOS Prime** (framework and command layer), **ARCOS Alpha** (research and intelligence: briefs, research bench, quant engine), **ARCOS Investment Analysis** (measurement: Owen's binder with trade log, options stats and thesis records).

## Self-improving engine

The loop runs every trading day after the close (Quant lab, 3:25 pm CT):

1. **Market data**: Robinhood intraday + daily bars, option chains, flow (Unusual Whales when connected), the Owl clock.
2. **Research agents** (Iris's lab): Felix researches, Noor writes the hypothesis, Pavel codes the backtest, Tara reviews it. They propose **one change at a time** (e.g. "add an ATR filter").
3. **Backtest** with costs, slippage and fills (`gates.costs` in registry.json).
4. **Evaluate**: expectancy, Sharpe, profit factor, max drawdown, win rate.
5. **Validate**: out-of-sample hold-out, walk-forward, Monte Carlo (`gates`).
6. **Paper**: a passing candidate is shadow-traded by the live ARCOS runs for `paper_days` (decisions logged in `arcos/paper/`, no orders).
7. **Promote**: Soren + Nathan + Hana (risk) + Diane (compliance) sign off, Adam presents it, and **only the CEO** approves it to live in #arcos-trading.

Files: `registry.json` (live version, candidates, gates), `memory.json` (trade lessons), `paper/` (shadow decisions). Nothing here can place an order.

## Portable rulebook (4.9.6)

`arcos/ARCOS_RULEBOOK.md` (and `.json`) is the live rulebook in plain English, rebuilt by `arcos_rulebook.py` whenever the rules change. Paste it into Grok or any AI. Creator-only **Copy rulebook** button on the Prime ARCOS Desk.
