"""Quant lab study (Dec 28 2026, inbox: CEO eye rules 11/12). Report only, no rule change.
Same v1.7 index signals (SPY/QQQ 5-min proxy), same %-based TP/stop/floors, repriced with
Black-Scholes at 0DTE (live) vs ~7 and ~10 trading days to expiry. Split by session relative
volume at the signal bar (>=1.2x = 'net volume well above normal'; prior-session profile only).
Catalyst/season tagging is not available historically, so RVOL stands in. No real option history."""
import json, os
import backtest as B

def run_dte(extra_days, intr, dly, dates):
    orig = B.t_years
    B.t_years = lambda hm: orig(hm) + extra_days / 252.0
    try:
        return B.run(B.LIVE, intr, dly, dates)
    finally:
        B.t_years = orig

def rvol_at(intr, sym, d, hm):
    prof = B.rvol_profile(intr[sym], d); bars = intr[sym][d]
    i = next(k for k, b in enumerate(bars) if b["hm"] == hm) - 1   # signal bar = bar before entry
    return sum(b["v"] for b in bars[:i + 1]) / prof[i] if prof and i < len(prof) and prof[i] else None

intr = {s: B.load_bars(s) for s in ("SPY", "QQQ")}; dly = {s: B.load_daily(s) for s in ("SPY", "QQQ")}
dates = sorted(set(intr["SPY"]) & set(intr["QQQ"]))[1:]
out = {"note": __doc__, "sample": [dates[0], dates[-1], len(dates)], "results": {}}
for dte in (0, 7, 10):
    tr = run_dte(dte, intr, dly, dates)
    groups = {"all": [], "rvol>=1.2": [], "rvol<1.2": []}
    for t in tr:
        rv = rvol_at(intr, t["sym"], t["date"], t["entry_hm"])
        groups["all"].append(t)
        if rv is not None:
            groups["rvol>=1.2" if rv >= 1.2 else "rvol<1.2"].append(t)
    out["results"][f"{dte}DTE"] = {g: B.metrics(v, dates) for g, v in groups.items()}
json.dump(out, open(os.path.join(B.HERE, "expiry_study.json"), "w"), indent=1)
for k, v in out["results"].items():
    print(k, {g: (m.get("trades"), m.get("win_rate"), m.get("expectancy_pct"), m.get("profit_factor"), m.get("max_dd_pct")) for g, m in v.items()})
