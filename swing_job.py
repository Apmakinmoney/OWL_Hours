"""ARCOS SWING book (paper only). CEO, Dec 28 2026: "start doing 2 weeks out rather than the 3-day swing, to get a
gauge on how you trade swing trading rather than just intraday."

Runs once a day after the close (GitHub Actions, free). It trades the CEO's swing style (playbook rule 12):
  - Idea: the Golden Compass SWING pick (rotation.json compass.horizons.swing), medium or high conviction, score >= 60.
    The stock = the pick's strongest name (5-day vs SPY) that has no earnings soon, isn't HOOD/DIS/avoid-listed,
    isn't already held, and closed ABOVE its 20-day average (price confirms the money).
  - Contract: a CALL about 2 weeks out (the Friday 8+ trading days ahead; Thursday if Friday is a holiday),
    strike about $2 out of the money. Paper fill = estimated ask (Black-Scholes, IV = 20-day realized vol x 1.15).
  - Size: about $1,000 of premium per trade (at least 1 contract), max 3 open. Book starts at $10,000.
  - Exits, checked every close: +100% take profit (the high-upside target), -50% stop, trend stop (stock closes
    below its 20-day average or below the entry-day low), time exit 2 trading days before expiry.
Swing trades hold overnight on purpose: this book is the CEO's explicit swing test, separate from the intraday robot.
Estimated prices only; no orders, ever.
"""
import json, math, os, sys, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
P = lambda *a: os.path.join(ROOT, *a)
BOOK = P("arcos", "virtual_swing.json")
START_CASH = 10000.0
PER_TRADE = 1000.0
MAX_OPEN = 3
OTM_DOLLARS = 2.0
TP_PCT, STOP_PCT = 100.0, -50.0
NEVER = {"HOOD", "DIS"}


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_call(S, K, T, iv):
    T = max(T, 1e-6); iv = max(iv, 0.05); sd = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * iv * iv * T) / sd
    return S * ncdf(d1) - K * ncdf(d1 - sd), ncdf(d1)


def holidays():
    return set(load(P("arcos", "holidays.json"), {}).get("closed", []))


def is_trading(d, hol):
    return d.weekday() < 5 and d.isoformat() not in hol


def trading_days_between(a, b, hol):
    """Trading days after a, up to and including b."""
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        if is_trading(d, hol):
            n += 1
    return n


def pick_expiry(today, hol):
    """The Friday at least 8 trading days ahead (about 2 weeks); Thursday if that Friday is closed."""
    d = today
    while True:
        d += timedelta(days=1)
        if d.weekday() == 4 and trading_days_between(today, d, hol) >= 8:
            return d if is_trading(d, hol) else d - timedelta(days=1)


def years_to(today, expiry, hol):
    return max(trading_days_between(today, expiry, hol), 0.25) / 252


def strike_step(S):
    return 0.5 if S < 25 else 1.0 if S < 200 else 2.5 if S < 500 else 5.0


def otm_strike(S):
    step = strike_step(S)
    return round(math.ceil((S + OTM_DOLLARS) / step) * step, 2)


def spread(mid):
    return max(0.05, round(mid * 0.04, 2))


def ask(mid):
    return round(mid + spread(mid) / 2, 2)


def bid(mid):
    return max(round(mid - spread(mid) / 2, 2), 0.01)


def realized_vol(closes, n=20):
    c = closes[-(n + 1):]
    if len(c) < 6:
        return 0.35
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / max(len(r) - 1, 1)) * math.sqrt(252)


def yahoo_daily(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=3mo&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours ARCOS swing)"})
    res = json.loads(urllib.request.urlopen(req, timeout=20).read())["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        out.append({"d": datetime.fromtimestamp(ts, CT).date().isoformat(), "h": q["high"][i] or c,
                    "l": q["low"][i] or c, "c": c})
    return out


def new_book(today):
    return {"name": "ARCOS SWING book (paper, CEO swing style: ~2 weeks out, ~$2 OTM)", "start": today,
            "cash": START_CASH, "value": START_CASH, "high": START_CASH, "open": [], "closed": [],
            "stats": {}, "note": "CEO Dec 28 2026 swing test. Estimated prices (Black-Scholes, IV = 20-day realized "
                                 "vol x 1.15, 4% spread). Paper only; no orders. Holds overnight by design."}


def stats(book):
    c = book["closed"]; w = [t for t in c if t["pnl"] > 0]
    book["stats"] = {"trades": len(c), "wins": len(w), "losses": len(c) - len(w),
                     "win_rate": round(len(w) / len(c) * 100, 1) if c else None,
                     "pnl": round(sum(t["pnl"] for t in c), 2),
                     "avg_win_pct": round(sum(t["pnl_pct"] for t in w) / len(w), 1) if w else None,
                     "avg_loss_pct": round(sum(t["pnl_pct"] for t in c if t["pnl"] <= 0) / max(len(c) - len(w), 1), 1)
                     if len(c) > len(w) else None}


def run(today=None, feed=yahoo_daily, push=True):
    hol = holidays()
    today = today or datetime.now(CT).date()
    if not is_trading(today, hol):
        print("Market closed today; swing book idle."); return []
    if load(P("control.json"), {}).get("shutdown"):
        print("Shutdown switch on."); return []
    tstr = today.isoformat()
    book = load(BOOK, None) or new_book(tstr)
    notes, data = [], {}

    def bars(sym):
        if sym not in data:
            data[sym] = feed(sym)
        return data[sym]

    # 1) manage open positions at today's close
    still = []
    for p in book["open"]:
        b = [x for x in bars(p["sym"]) if x["d"] <= tstr]
        if not b:
            still.append(p); continue
        last = b[-1]; closes = [x["c"] for x in b]
        exp = date.fromisoformat(p["expiry"]); T = years_to(today, exp, hol)
        iv = p["iv"]
        hi_mark, _ = bs_call(last["h"], p["strike"], T, iv)
        mark, _ = bs_call(last["c"], p["strike"], T, iv)
        p["mark"] = round(mark, 2); p["peak"] = round(max(p.get("peak", p["entry"]), hi_mark), 2)
        sma20 = sum(closes[-20:]) / min(len(closes), 20)
        left = trading_days_between(today, exp, hol)
        reason, px = None, None
        if hi_mark >= p["entry"] * (1 + TP_PCT / 100):
            reason, px = "TP +100%", round(p["entry"] * (1 + TP_PCT / 100), 2)
        elif mark <= p["entry"] * (1 + STOP_PCT / 100):
            reason, px = "Stop -50%", bid(mark)
        elif last["c"] < sma20 or last["c"] < p["level"]:
            reason, px = ("Trend stop: closed below 20-day avg" if last["c"] < sma20 else
                          f"Trend stop: closed below entry-day low {p['level']}"), bid(mark)
        elif left <= 2:
            reason, px = "Time exit (2 days to expiry)", bid(mark)
        if reason:
            pnl = round((px - p["entry"]) * 100 * p["qty"], 2)
            book["cash"] = round(book["cash"] + px * 100 * p["qty"], 2)
            p.update({"closed": tstr, "exit": px, "exit_reason": reason, "pnl": pnl,
                      "pnl_pct": round((px / p["entry"] - 1) * 100, 1), "stock_exit": round(last["c"], 2)})
            book["closed"].append(p)
            notes.append(f"CLOSED {p['security']} x{p['qty']}: {p['entry']} → {px} ({p['pnl_pct']:+}%, ${pnl:+,.0f}) · {reason}")
        else:
            still.append(p)
    book["open"] = still

    # 2) one new entry per day from the Golden Compass swing pick
    sw = ((load(P("rotation.json"), {}).get("compass") or {}).get("horizons") or {}).get("swing") or {}
    avoid = set((load(P("arcos", "universe.json"), {}).get("avoid") or {}).keys()) | NEVER
    held = {p["sym"] for p in book["open"]} | {p["sym"] for p in book["closed"] if p.get("closed") == tstr}
    why_not = None
    if len(book["open"]) >= MAX_OPEN:
        why_not = "max 3 swings open"
    elif sw.get("conviction") not in ("medium", "high") or (sw.get("score") or 0) < 60:
        why_not = f"compass swing pick too weak ({sw.get('name')} {sw.get('score')}, {sw.get('conviction')})"
    else:
        cands = sorted([s for s in (sw.get("stocks") or []) if s.get("sym") and not s.get("earnings")
                        and s["sym"] not in avoid and s["sym"] not in held],
                       key=lambda s: -(s.get("rs5") or 0))
        for s in cands:
            b = [x for x in bars(s["sym"]) if x["d"] <= tstr]
            if len(b) < 21 or b[-1]["d"] != tstr:
                continue
            closes = [x["c"] for x in b]; S = closes[-1]; sma20 = sum(closes[-20:]) / 20
            if S <= sma20:
                continue
            exp = pick_expiry(today, hol); K = otm_strike(S); iv = round(realized_vol(closes) * 1.15, 3)
            mid, delta = bs_call(S, K, years_to(today, exp, hol), iv)
            if mid < 0.10:
                continue
            px = ask(mid); qty = max(1, int(PER_TRADE // (px * 100)))
            cost = px * 100 * qty
            if cost > book["cash"]:
                why_not = "not enough paper cash"; break
            book["cash"] = round(book["cash"] - cost, 2)
            pos = {"id": f"W{len(book['closed']) + len(book['open']) + 1:03d}", "opened": tstr, "sym": s["sym"],
                   "sector": sw.get("name"), "security": f"{s['sym']} {exp.strftime('%m/%d')} {K:g}C ({trading_days_between(today, exp, hol)} trading days)",
                   "strike": K, "expiry": exp.isoformat(), "qty": qty, "entry": px, "mark": px, "peak": px,
                   "iv": iv, "delta": round(delta, 2), "stock_entry": round(S, 2), "level": round(b[-1]["l"], 2),
                   "why": f"Golden Compass swing pick {sw.get('name')} (score {sw.get('score')}, {sw.get('conviction')}): "
                          f"{sw.get('why')}; {s['sym']} +{s.get('rs5')}% vs SPY over 5 days, above its 20-day avg",
                   "est": True}
            book["open"].append(pos)
            notes.append(f"OPENED {pos['security']} x{qty} @ {px} (est.) · stock {pos['stock_entry']} · "
                         f"stop: close < {pos['level']} or 20-day avg, -50%; target +100%")
            break
        else:
            why_not = why_not or "no compass name passed (trend/earnings/held)"

    # 3) value, stats, save
    book["value"] = round(book["cash"] + sum(p["mark"] * 100 * p["qty"] for p in book["open"]), 2)
    book["high"] = max(book.get("high", START_CASH), book["value"])
    book["asOf"] = datetime.now(CT).isoformat(timespec="minutes"); book["last_why_not"] = why_not
    stats(book); save(BOOK, book)
    st = book["stats"]
    head = (f"ARCOS swing book · {today:%b %-d} · value ${book['value']:,.0f} "
            f"({(book['value'] / START_CASH - 1) * 100:+.1f}%) · {len(book['open'])} open · "
            f"closed {st['trades']} ({st['wins']} wins)")
    print(head); [print(" ", n) for n in notes]; print("  no new entry:", why_not) if why_not else None
    if notes and push:
        os.makedirs(P("hq", "outbox"), exist_ok=True)
        f = os.path.join("hq", "outbox", f"arcos-trading__{datetime.now(CT):%Y%m%d-%H%M}-swing.md")
        with open(P(f), "w") as fh:
            fh.write(head + "\n" + "\n".join("• " + n for n in notes) + "\nPaper, estimated prices. Not advice.\n")
    return notes


def selftest():
    """Synthetic data: an uptrending stock gets bought, then a +100% day closes it."""
    import tempfile, shutil
    global BOOK
    tmp = tempfile.mkdtemp(); BOOK = os.path.join(tmp, "swing.json")
    days, d, hol = [], date(2026, 11, 2), holidays()
    while len(days) < 40:
        if is_trading(d, hol): days.append(d)
        d += timedelta(days=1)
    t0 = days[-2]
    def feed(sym, jump=False):
        out = []
        for i, dd in enumerate(days):
            c = 50 + i * 0.4 + (0.8 if i % 2 else -0.8)
            if jump and dd == days[-1]: c += 9
            out.append({"d": dd.isoformat(), "h": c + 0.5, "l": c - 0.5, "c": c})
        return out
    orig = load
    rot = {"compass": {"horizons": {"swing": {"name": "Energy", "score": 65, "conviction": "medium", "why": "test",
                                              "stocks": [{"sym": "TST", "rs5": 4, "earnings": False}]}}}}
    globals()["load"] = lambda p, dflt: rot if p.endswith("rotation.json") else orig(p, dflt)
    n1 = run(t0, feed=lambda s: feed(s)[:-1], push=False)
    assert n1 and n1[0].startswith("OPENED"), n1
    n2 = run(days[-1], feed=lambda s: feed(s, jump=True), push=False)
    assert any("TP +100%" in n for n in n2) and not any(n.startswith("OPENED") for n in n2), n2
    b = orig(BOOK, {}); assert b["stats"]["wins"] == 1 and b["value"] > START_CASH, b["stats"]
    globals()["load"] = orig; shutil.rmtree(tmp)
    print("swing selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        run()
