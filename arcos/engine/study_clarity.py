"""Inbox ceo-20261130-1705 (2): ARCOS clarity sit-out bar 10% / 15% / 25% vs none.
Uses history.json clarity from the PRIOR session (no look-ahead), live v1.1 rules
from backtest.py, only days that have a prior clarity reading."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backtest as B

hist = sorted(json.load(open(os.path.join(B.ROOT, "history.json"))), key=lambda x: x["date"])
intr = {s: B.load_bars(s) for s in ("SPY", "QQQ")}
dly = {s: B.load_daily(s) for s in ("SPY", "QQQ")}
dates = sorted(set(intr["SPY"]) & set(intr["QQQ"]))[1:]


def prior_clarity(d):
    p = [h["clarity"] for h in hist if h["date"] < d]
    return p[-1] if p else None


dates = [d for d in dates if prior_clarity(d) is not None]
out = {"days": len(dates), "from": dates[0], "to": dates[-1], "rows": {}}
for bar in (0.0, 0.10, 0.15, 0.25):
    ds = [d for d in dates if prior_clarity(d) >= bar]
    tr = B.run(B.LIVE, intr, dly, ds)
    out["rows"][f"{int(bar*100)}%"] = dict(B.metrics(tr, dates), days_traded_allowed=len(ds))
json.dump(out, open(os.path.join(B.HERE, "study_clarity.json"), "w"), indent=1)
for k, v in out["rows"].items():
    print(k, v["days_traded_allowed"], v["trades"], v.get("win_rate"), v.get("expectancy_pct"), v.get("profit_factor"), v.get("max_dd_pct"))
