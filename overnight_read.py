"""Owl overnight read (CEO Dec 12 2026): "with overnight stocks that could cause a large volatility event in the morning".

Runs Sunday 7:30 PM CT (futures and the 24-hour stock market are open) and every weekday 6:45 AM CT.
Reads index futures (ES, NQ, YM, RTY), oil, gold, silver, the dollar and bitcoin vs their last close (Yahoo), plus the
weekend/overnight headlines from the news robot. Writes:
  arcos/overnight.json            the numbers (the ARCOS robot's daily thesis reads es_pct)
  hq/reports/overnight-<date>.json  for the app's Reports list
  hq/outbox/arcos-trading__...md  Discord post
Gap rule of thumb: S&P futures +/-1% or more = big open, expect the first 15 minutes to be wild; ARCOS still only buys
retests, so a gap that holds its level is the trade. Read-only data; ARCOS never trades futures.
"""
import json, os, sys, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(ROOT, *a)
CT = timezone(timedelta(hours=-6))
SYMS = [("ES", "ES=F", "S&P 500 futures"), ("NQ", "NQ=F", "Nasdaq 100 futures"), ("YM", "YM=F", "Dow futures"),
        ("RTY", "RTY=F", "Russell 2000 futures"), ("CL", "CL=F", "Oil (WTI)"), ("GC", "GC=F", "Gold"), ("SI", "SI=F", "Silver"),
        ("DXY", "DX-Y.NYB", "Dollar index"), ("BTC", "BTC-USD", "Bitcoin"), ("VIX", "^VIX", "VIX (last close)")]


def quote(sym, opener=urllib.request.urlopen):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=5d&interval=15m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours overnight)"})
    m = json.loads(opener(req, timeout=15).read())["chart"]["result"][0]["meta"]
    p, prev = m.get("regularMarketPrice"), m.get("chartPreviousClose") or m.get("previousClose")
    if p is None:
        return None
    return {"price": round(p, 2), "prev": round(prev, 2) if prev else None, "pct": round((p / prev - 1) * 100, 2) if prev else None}


def headlines(today):
    """Newest news-robot items from the last ~2 days: top tickers and causes."""
    items = []
    for d in (today, (datetime.fromisoformat(today) - timedelta(days=1)).date().isoformat(),
              (datetime.fromisoformat(today) - timedelta(days=2)).date().isoformat()):
        try:
            items += json.load(open(P("arcos", "news", f"{d}.json"))) or []
        except Exception:
            pass
    tick = Counter(t for x in items if isinstance(x, dict) for t in (x.get("tickers") or []))
    seen, top = set(), []
    for x in reversed(items):
        h = x.get("headline") if isinstance(x, dict) else None
        if h and h not in seen and (x.get("tickers") or x.get("cause") in ("macro", "geopolitics")):
            seen.add(h); top.append(h)
        if len(top) >= 5:
            break
    return tick.most_common(6), top


def build(opener=urllib.request.urlopen, now=None):
    now = now or datetime.now(CT)
    today = now.date().isoformat()
    q = {}
    for k, s, name in SYMS:
        try:
            r = quote(s, opener)
            if r:
                q[k] = dict(r, name=name)
        except Exception as e:
            print(f"warning: {s}: {e}", file=sys.stderr)
    es = (q.get("ES") or {}).get("pct")
    gap = None if es is None else ("BIG GAP UP" if es >= 1 else "BIG GAP DOWN" if es <= -1 else
                                   "gap up" if es >= 0.4 else "gap down" if es <= -0.4 else "flat open")
    tick, top = headlines(today)
    sunday = now.weekday() == 6
    lines = [f"🌙 Overnight read · {'Sunday night' if sunday else now.strftime('%a %b %-d')} {now:%-I:%M %p} CT"]
    if es is not None:
        lines.append(f"S&P futures {es:+.2f}% → {gap}" + (" · expect a wild first 15 min; ARCOS buys only retests that hold" if abs(es) >= 1 else ""))
    for k in ("NQ", "YM", "RTY", "CL", "GC", "SI", "DXY", "BTC"):
        r = q.get(k)
        if r and r.get("pct") is not None:
            lines.append(f"{r['name']}: {r['price']:,} ({r['pct']:+.2f}%)")
    if q.get("VIX"):
        lines.append(f"VIX last close {q['VIX']['price']} (it doesn't update overnight)")
    if tick:
        lines.append("In the headlines: " + ", ".join(f"{t} ({n})" for t, n in tick))
    for h in top[:3]:
        lines.append(f"· {h}")
    lines.append("Read-only market data; ARCOS never trades futures. Educational, not advice.")
    data = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "date": today, "es_pct": es, "gap": gap,
            "quotes": q, "tickers": tick, "headlines": top}
    return data, "\n".join(lines)


def main():
    data, text = build()
    json.dump(data, open(P("arcos", "overnight.json"), "w"), indent=1)
    os.makedirs(P("hq", "reports"), exist_ok=True); os.makedirs(P("hq", "outbox"), exist_ok=True)
    json.dump({"mode": "overnight", "date": data["date"], "channel": "arcos-trading", "asOf": data["asOf"], "text": text,
               "ai_take": None}, open(P("hq", "reports", f"overnight-{data['date']}.json"), "w"), indent=1)
    stamp = datetime.now(CT).strftime("%Y%m%d-%H%M")
    open(P("hq", "outbox", f"arcos-trading__{stamp}-overnight.md"), "w").write(text + "\n")
    try:
        import reports_index; reports_index.update()
    except Exception as e:
        print("reports index:", e)
    print(text)
    if os.environ.get("GITHUB_ACTIONS"):
        import owlgit
        owlgit.push("Overnight read", "arcos/overnight.json", "hq")


def selftest():
    class R:
        def __init__(s, b): s.b = b
        def read(s): return s.b
    def op(req, timeout=0):
        sym = urllib.parse.unquote(req.full_url.split("/chart/")[1].split("?")[0])
        base = {"ES=F": (6650, 6720), "^VIX": (23.2, 23.2)}.get(sym, (100, 99))
        return R(json.dumps({"chart": {"result": [{"meta": {"regularMarketPrice": base[0], "chartPreviousClose": base[1]}}]}}).encode())
    data, text = build(op, now=datetime(2026, 12, 13, 19, 30, tzinfo=CT))
    assert data["gap"] == "BIG GAP DOWN" and "Sunday night" in text, text
    print(text); print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
