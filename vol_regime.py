"""Volatility regime (4.9.5, CEO Dec 2 2026: "always be adaptive"): the VIX term structure, read every 5 minutes by Quinn.

Cboe publishes VIX1D (1 day), VIX9D (9 days), VIX (30 days), VIX3M (3 months) and VIX6M (6 months). There is no 15-day VIX.
Prices come from Yahoo's chart API (works on GitHub's runners). The regime names what ARCOS must adapt to:
  CALM      VIX < 16, curve upward (VIX9D < VIX < VIX3M)           normal rules; trend and pullback setups favored
  NORMAL    VIX 16-22, curve upward                                 normal rules
  EVENT     VIX1D at least 20% above VIX9D                          a big move is priced for TODAY: no 0DTE before the event, demand a flow surge
  ELEVATED  VIX 22-30, or VIX9D above VIX (front end inverted)      one extra confirmation, half size with 2+ contracts, 0DTE off unless very strong, prefer 2-5 DTE
  STRESS    VIX above 30, or VIX above VIX3M (whole curve inverted) strict/real: no 0DTE, half size, calls only after a reclaim of a heavy level; puts favored on breakdowns
"""
import json, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

SYMS = {"VIX1D": "^VIX1D", "VIX9D": "^VIX9D", "VIX": "^VIX", "VIX3M": "^VIX3M", "VIX6M": "^VIX6M"}

# Same table as the docstring, as data, so the portable rulebook (arcos_rulebook.py) never drifts from it.
REGIME_RULES = [
    ("CALM", "VIX under 16, curve upward (VIX9D < VIX < VIX3M)", "Normal rules; trend and pullback setups favored."),
    ("NORMAL", "VIX 16-22, curve upward", "Normal rules."),
    ("EVENT", "VIX1D at least 20% above VIX9D", "A big move is priced for TODAY: no 0DTE before the event; demand a flow surge."),
    ("ELEVATED", "VIX 22-30, or VIX9D above VIX (front end inverted)", "One extra confirmation; half size with 2+ contracts; 0DTE off unless very strong; prefer 2-5 DTE."),
    ("STRESS", "VIX above 30, or VIX above VIX3M (whole curve inverted)", "No 0DTE; half size; calls only after a reclaim of a heavy level; puts favored on breakdowns."),
]


def fetch_one(sym, opener=urllib.request.urlopen):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=1d&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours Quinn)"})
    meta = json.loads(opener(req, timeout=15).read())["chart"]["result"][0]["meta"]
    p, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose") or meta.get("previousClose")
    if p is None:
        return None
    return {"price": round(p, 2), "prev": round(prev, 2) if prev else None,
            "pct": round((p / prev - 1) * 100, 2) if prev else None}


def regime(v):
    """Pick the regime from the readings; the most severe condition wins."""
    g = lambda k: (v.get(k) or {}).get("price")
    d1, d9, vx, m3 = g("VIX1D"), g("VIX9D"), g("VIX"), g("VIX3M")
    if vx is None:
        return {"name": "UNKNOWN", "why": "VIX unavailable"}
    if vx > 30 or (m3 and vx > m3):
        return {"name": "STRESS", "why": f"VIX {vx}" + (f" above VIX3M {m3}" if m3 and vx > m3 else " above 30")}
    if vx >= 22 or (d9 and d9 > vx):
        return {"name": "ELEVATED", "why": f"VIX {vx}" + (f", VIX9D {d9} above VIX" if d9 and d9 > vx else " in the 22-30 zone")}
    if d1 and d9 and d1 >= d9 * 1.2:
        return {"name": "EVENT", "why": f"VIX1D {d1} is {round((d1 / d9 - 1) * 100)}% above VIX9D {d9}: a big move is priced for today"}
    if vx < 16:
        return {"name": "CALM", "why": f"VIX {vx}, curve upward"}
    return {"name": "NORMAL", "why": f"VIX {vx}, curve upward"}


def build(opener=urllib.request.urlopen):
    out = {}
    for k, s in SYMS.items():
        try:
            r = fetch_one(s, opener)
            if r:
                out[k] = r
        except Exception as e:
            print(f"warning: {k}: {e}", file=sys.stderr)
    if not out:
        return None
    g = lambda k: (out.get(k) or {}).get("price")
    shape = None
    if g("VIX9D") and g("VIX") and g("VIX3M"):
        shape = "upward (normal)" if g("VIX9D") < g("VIX") < g("VIX3M") else "inverted" if g("VIX") > g("VIX3M") else "front end inverted" if g("VIX9D") > g("VIX") else "flat"
    return {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "readings": out, "curve": shape, "regime": regime(out)}


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
