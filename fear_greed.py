"""Owl Fear & Greed (5.1.21, CEO Dec 11 2026): a CNN-style 0-100 market mood score, rebuilt every 30 min by Quinn.

Six inputs (CNN uses seven; the put/call ratio has no free feed, so it is left out and said so). Each input is ranked
against its own last 252 trading days (0 = most fearful reading of the year, 100 = most greedy), then averaged:
  momentum     SPY vs its 125-day average
  strength     where SPY sits between its 52-week low and high
  breadth      equal-weight S&P (RSP) vs SPY, 20-day return gap (broad rally = greed)
  junk bonds   high-yield (HYG) vs Treasuries (IEF), 20-day return gap (demand for risk = greed)
  volatility   VIX vs its 50-day average (higher = fear, so it is inverted)
  safe haven   stocks (SPY) vs long bonds (TLT), 20-day return gap (bonds winning = fear)
Yahoo daily bars include today's live bar, so the score moves during the session. Bands: 0-25 Extreme Fear, 25-45 Fear,
45-55 Neutral, 55-75 Greed, 75-100 Extreme Greed. Educational, not a trade signal.
"""
import json, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

SYMS = {"SPY": "SPY", "RSP": "RSP", "HYG": "HYG", "IEF": "IEF", "TLT": "TLT", "VIX": "^VIX"}
LOOK = 252


def closes(sym, opener=urllib.request.urlopen):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=2y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours Quinn)"})
    r = json.loads(opener(req, timeout=20).read())["chart"]["result"][0]
    ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
    return {datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"): c for t, c in zip(ts, cl) if c is not None}


def rank(series, last):
    """Percentile of the latest value within the trailing window (0-100)."""
    w = series[-LOOK:]
    if len(w) < 60:
        return None
    return round(100 * sum(1 for x in w if x <= last) / len(w))


def build(opener=urllib.request.urlopen, data=None):
    data = data or {k: closes(s, opener) for k, s in SYMS.items()}
    days = sorted(set.intersection(*(set(v) for v in data.values())))
    if len(days) < 200:
        return None
    px = {k: [data[k][d] for d in days] for k in data}

    def ret(k, i, n=20):
        return px[k][i] / px[k][i - n] - 1

    series = {"momentum": [], "strength": [], "breadth": [], "junk": [], "volatility": [], "safe_haven": []}
    for i in range(252, len(days)):
        s = px["SPY"]
        series["momentum"].append(s[i] / (sum(s[i - 124:i + 1]) / 125) - 1)
        lo, hi = min(s[i - 251:i + 1]), max(s[i - 251:i + 1])
        series["strength"].append((s[i] - lo) / (hi - lo) if hi > lo else 0.5)
        series["breadth"].append(ret("RSP", i) - ret("SPY", i))
        series["junk"].append(ret("HYG", i) - ret("IEF", i))
        v = px["VIX"]
        series["volatility"].append(-(v[i] / (sum(v[i - 49:i + 1]) / 50) - 1))   # inverted: high VIX = fear
        series["safe_haven"].append(ret("SPY", i) - ret("TLT", i))
    if not series["momentum"]:
        return None
    parts = {k: rank(v, v[-1]) for k, v in series.items()}
    got = [x for x in parts.values() if x is not None]
    score = round(sum(got) / len(got)) if got else None
    band = None if score is None else ("Extreme Fear" if score < 25 else "Fear" if score < 45 else "Neutral" if score <= 55
                                       else "Greed" if score <= 75 else "Extreme Greed")
    return {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "date": days[-1], "score": score, "band": band,
            "parts": parts, "vix": round(px["VIX"][-1], 2),
            "note": "6 of CNN's 7 inputs (no free put/call feed); each ranked vs its last 252 days. Educational."}


def selftest():
    import math, random
    random.seed(1)
    days = [f"2025-{(i // 28) % 12 + 1:02d}-{i % 28 + 1:02d}" for i in range(400)]
    days = sorted(set(days))
    mk = lambda base, drift: {d: base * math.exp(drift * i + random.gauss(0, 0.01)) for i, d in enumerate(days)}
    data = {"SPY": mk(500, 0.0005), "RSP": mk(170, 0.0004), "HYG": mk(80, 0.0001), "IEF": mk(95, 0), "TLT": mk(90, -0.0002),
            "VIX": {d: 15 + 5 * math.sin(i / 20) for i, d in enumerate(days)}}
    r = build(data=data)
    assert r and 0 <= r["score"] <= 100 and len(r["parts"]) == 6, r
    print("selftest ok:", r["score"], r["band"], r["parts"])


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        print(json.dumps(build(), indent=1))
