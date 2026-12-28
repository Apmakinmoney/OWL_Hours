"""Plain-number reports (5.0, CEO Dec 7 2026): the Claude reports, rebuilt as free robots so they never miss.

  python reports_job.py brief      7:22 CT weekdays   -> #ceo-desk        (CEO's Morning Brief, numbers only)
  python reports_job.py evening    4:45 CT weekdays   -> #morgan-reports  (Morgan's evening report, 3 P&L buckets)
  python reports_job.py watchlist  8 PM CT Sun + Wed  -> #arcos-trading   (night watchlist, price-only screen)
  python reports_job.py exec       5:10 CT Fridays    -> #exec-meeting    (executive meeting numbers)
  python reports_job.py cio        6:37 CT Sundays    -> #cio-cfo-sunday  (CIO memo + CFO report numbers)
  add --dry to print without saving or posting.

Each report is posted to Discord AND saved as hq/reports/<mode>-<date>.json with "ai_take": null. When the CEO's PC is
on, pc/owl_pc.py (Ollama, qwen3.5:4b) reads it, writes a short AI take and posts that as a follow-up.
What these robots can NOT see (Claude-only connectors): Unusual Whales flow and gamma, Robinhood account data, CNBC
news. They say so on the page. Stdlib only, runs on GitHub or the PC.
"""
import json, math, os, subprocess, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
CT = ZoneInfo("America/Chicago")
NOW = datetime.now(CT)
TODAY = NOW.date()
P = lambda *a: os.path.join(ROOT, *a)
FOOT = "Robot report: plain numbers. No UW flow, no account data beyond the repo files, no news. Educational, not advice."
SECTORS = {"XLK": "Tech", "SMH": "Semis", "XLC": "Comm", "XLY": "Discretionary", "XLF": "Financials", "XLI": "Industrials",
           "XLB": "Materials", "XLE": "Energy", "XLP": "Staples", "XLV": "Health", "XLU": "Utilities", "XLRE": "Real estate",
           "CIBR": "Cyber", "GDX": "Gold miners"}
MACRO = ["SPY", "QQQ", "IWM", "UUP", "GLD", "SLV", "TLT", "BTC-USD"]


def load(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)


# ------------------------------------------------------------------ data
def chart(sym, rng="1y", interval="1d", prepost=False):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval={interval}"
           + ("&includePrePost=true" if prepost else ""))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours reports)"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read())["chart"]["result"][0]


_D = {}


def daily(sym):
    """Completed daily bars (today's bar dropped while the market is open)."""
    if sym not in _D:
        try:
            r = chart(sym, "1y", "1d"); q = r["indicators"]["quote"][0]; out = []
            for i, ts in enumerate(r.get("timestamp") or []):
                if q["close"][i] is None:
                    continue
                d = datetime.fromtimestamp(ts, CT).date()
                out.append({"d": d, "o": q["open"][i], "h": q["high"][i], "l": q["low"][i], "c": q["close"][i], "v": q["volume"][i] or 0})
            _D[sym] = out
        except Exception as e:
            print(f"daily {sym}: {e}", file=sys.stderr); _D[sym] = []
    return _D[sym]


def last_price(sym):
    """Latest trade incl. pre/post market, prior regular close."""
    try:
        r = chart(sym, "1d", "1m", prepost=True)
        m = r["meta"]; closes = [c for c in r["indicators"]["quote"][0]["close"] if c is not None]
        px = closes[-1] if closes else m.get("regularMarketPrice")
        b = done_bars(sym)       # prior REGULAR close (chartPreviousClose with pre/post data can be two sessions back)
        return px, (b[-1]["c"] if b else m.get("previousClose"))
    except Exception as e:
        print(f"quote {sym}: {e}", file=sys.stderr)
        return None, None


def pct(a, b):
    return (a / b - 1) * 100 if a and b else None


def f(x, nd=2, sign=False):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if sign else f"{x:,.{nd}f}"


def sma(bars, n):
    c = [b["c"] for b in bars[-n:]]
    return sum(c) / n if len(c) == n else None


def done_bars(sym):
    b = daily(sym)
    return [x for x in b if x["d"] < TODAY] if NOW.hour < 15 or (NOW.hour == 15 and NOW.minute < 10) else b


def chg(sym, days):
    b = done_bars(sym)
    return pct(b[-1]["c"], b[-1 - days]["c"]) if len(b) > days else None


# ------------------------------------------------------------------ shared pieces
def clock_line():
    import clockmath as cm
    try:
        z, m = cm.from_latest(load(P("latest.json"), {}))
        ang, cl = cm.needle(m)
        ph = cm.phase(ang)
        prev = None
        hist = load(P("history.json"), [])
        if isinstance(hist, dict):
            hist = hist.get("days") or hist.get("history") or []
        if hist and isinstance(hist[-1], dict):
            prev = hist[-1].get("angle")
        mv = f" · needle {ang - prev:+.0f}° vs last" if prev is not None else ""
        return f"Owl clock: {ph[1]} ({ph[0]}) · angle {ang:.0f}° · clarity {cl * 100:.0f}% ({cm.clarity_word(cl)}){mv}", cl
    except Exception as e:
        return f"Owl clock: — ({e})", None


def vol_line():
    import vol_regime
    try:
        v = vol_regime.build() or {}
    except Exception:
        v = {}
    g = lambda k: ((v.get("readings") or {}).get(k) or {}).get("price")
    reg = (v.get("regime") or {}).get("name", "UNKNOWN")
    return f"Vol: {reg} · 1D {f(g('VIX1D'), 1)} · 9D {f(g('VIX9D'), 1)} · VIX {f(g('VIX'), 1)} · 3M {f(g('VIX3M'), 1)} · curve {v.get('curve') or '—'}", reg, v


def levels(sym):
    b = done_bars(sym)
    if len(b) < 2:
        return None
    pd = b[-1]
    return {"priorHigh": round(pd["h"], 2), "priorLow": round(pd["l"], 2), "priorClose": round(pd["c"], 2),
            "sma20": round(sma(b, 20) or 0, 2), "sma50": round(sma(b, 50) or 0, 2), "sma200": round(sma(b, 200) or 0, 2)}


def level_line(sym):
    lv = levels(sym)
    px, prev = last_price(sym)
    if not lv:
        return f"{sym}: —"
    pos = ("above" if px and px > lv["sma50"] else "below") + " 50d, " + ("above" if px and px > lv["sma200"] else "below") + " 200d"
    return (f"{sym} {f(px)} ({f(pct(px, prev), 2, True)}%) · PDH {lv['priorHigh']} · PDL {lv['priorLow']} · PDC {lv['priorClose']} · "
            f"50d {lv['sma50']} · 200d {lv['sma200']} · {pos}")


def events(days=7):
    cal = load(P("calendar.json"), {})
    end = (TODAY + timedelta(days=days)).isoformat()
    return [e for e in cal.get("events", []) if TODAY.isoformat() <= e.get("date", "") <= end]


def ev_line(e):
    d = date.fromisoformat(e["date"])
    return f"{d:%a %m/%d} {e.get('title')}" + (f" ({e['time']})" if e.get("time") else "")


def book_line(name, path):
    b = load(P(path))
    if not b:
        return f"{name}: —"
    st = b.get("stats", {}); v, s = b.get("value", 0), b.get("start", 0) or 1
    return (f"{name}: ${v:,.0f} ({(v / s - 1) * 100:+.1f}% since {b.get('started', '?')}) · {st.get('trades', 0)} trades · "
            f"win {st.get('win_rate', 0)}% · open {len(b.get('open', []))}")


def buckets():
    acct = load(P("arcos", "account.json"), {})
    asof = (acct.get("asOf") or "")[:10]
    lines = [f"REAL ••7123: ${f(acct.get('value'))} · cash ${f(acct.get('cash'))} · open {acct.get('open', 0)} "
             f"(as of {asof}; Claude updates this, robots can't read Robinhood)"]
    lines.append("PAPER:")
    for n, p in (("  strict", "arcos/virtual.json"), ("  explore", "arcos/virtual_explore.json"),
                 ("  robot", "arcos/virtual_robot.json"), ("  scalp (est.)", "arcos/virtual_scalp.json")):
        lines.append(book_line(n, p))
    wb = (load(P("arcos", "watchbook.json"), {}) or {}).get("summary") or {}
    if wb:
        lines.append("  watchlist: " + " · ".join(f"{k} {v.get('wins', 0)}/{v.get('closed', 0)} avg {v.get('avgRet', 0):+.1f}%" for k, v in wb.items()))
    ct = (load(P("arcos", "ceo_trades.json"), {}) or {}).get("trades", [])
    closed = [t for t in ct if t.get("pnl") is not None]
    lines.append(f"CREATOR: {len(ct)} trades · {sum(t['pnl'] > 0 for t in closed)}W/{sum(t['pnl'] <= 0 for t in closed)}L · "
                 f"${sum(t['pnl'] for t in closed):+,.2f}")
    return lines


def actions_health():
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not tok:
        return "Robots: (no GitHub token here; skipped)"
    try:
        req = urllib.request.Request("https://api.github.com/repos/Apmakinmoney/OWL_Hours/actions/runs?per_page=100",
                                     headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
                                              "User-Agent": "owl-reports"})
        runs = json.loads(urllib.request.urlopen(req, timeout=20).read())["workflow_runs"]
        today = [r for r in runs if r["created_at"][:10] == datetime.now(timezone.utc).date().isoformat()]
        bad = sorted({r["name"] for r in today if r["conclusion"] == "failure"})
        return f"Robots: {len(today)} runs today · " + ("✅ no failures" if not bad else "⚠️ failed: " + ", ".join(bad))
    except Exception as e:
        return f"Robots: — ({str(e)[:80]})"


# ------------------------------------------------------------------ reports
def brief():
    cl, clarity = clock_line()
    vl, reg, _ = vol_line()
    rot = load(P("rotation.json"), {})
    nxt = (rot.get("next") or {})
    moves = []
    for s in MACRO:
        px, prev = last_price(s)
        moves.append(f"{s.replace('-USD', '')} {f(pct(px, prev), 2, True)}%")
    watch = (load(P("arcos", "ceo_watch.json"), {}) or {}).get("pattern_watch", {}).get("symbols", [])
    wm = []
    for s in watch:
        if s in ("SPY", "QQQ"):
            continue
        px, prev = last_price(s)
        p = pct(px, prev)
        if p is not None:
            wm.append((abs(p), f"{s} {p:+.1f}%"))
    ev = events(7)
    td = [e for e in ev if e["date"] == TODAY.isoformat()]
    uup = pct(*last_price("UUP"))
    spy_pre = pct(*last_price("SPY"))
    lines = [f"☀️ CEO's Morning Brief (robot) · {TODAY:%a %b %-d}", cl, vl,
             f"Creator read: $ {'up' if (uup or 0) > 0 else 'down'} {f(uup, 2, True)}% · VIX regime {reg} · news: see Claude/CNBC · "
             f"pre: SPY {f(spy_pre, 2, True)}% → lean {'bull' if (spy_pre or 0) > 0.2 and (uup or 0) <= 0 else 'bear' if (spy_pre or 0) < -0.2 else 'neutral'}",
             "Pre-market: " + " · ".join(moves),
             level_line("SPY"), level_line("QQQ"),
             f"Rotation: next {nxt.get('name') or nxt.get('sector') or 'none'} · in {', '.join(rot.get('in') or []) or '—'} · out {', '.join(rot.get('out') or []) or '—'}",
             "Watch names: " + (" · ".join(x for _, x in sorted(wm, reverse=True)[:6]) or "—"),
             "Today: " + (" · ".join(ev_line(e) for e in td) or "no scheduled releases"),
             "This week: " + (" · ".join(ev_line(e) for e in ev if e["date"] != TODAY.isoformat())[:600] or "—"),
             "8:45 window: ARCOS robot scans every 3 min; Claude wakes only on a flag.", FOOT]
    if clarity is not None and clarity < 0.15:
        lines.insert(3, "⚠️ Owl clarity under 15%: ARCOS sits out (rulebook).")
    return "ceo-desk", lines


def evening():
    cl, _ = clock_line()
    vl, reg, _ = vol_line()
    rot = load(P("rotation.json"), {})
    wl = ["NVDA", "SPCX", "TSLA", "LLY", "MSFT", "GOOGL", "AAPL", "AMZN", "GLD", "SLV", "UUP", "MRVL", "NBIS", "QCOM", "CRWD"]
    mv = []
    for s in wl:
        b = done_bars(s)
        if len(b) >= 2:
            p = pct(b[-1]["c"], b[-2]["c"]); hi = max(x["h"] for x in b[-252:]); lo = min(x["l"] for x in b[-252:])
            tag = " (near 52w high)" if b[-1]["c"] >= hi * 0.97 else " (near 52w low)" if b[-1]["c"] <= lo * 1.05 else ""
            mv.append((abs(p), f"{s} {p:+.1f}%{tag}"))
    sec = []
    for s, n in SECTORS.items():
        p = chg(s, 1)
        if p is not None:
            sec.append((p, f"{n} {p:+.1f}%"))
    sec.sort(reverse=True)
    uni = set((load(P("arcos", "universe.json"), {}) or {}).get("core", [])) | {"SPY", "QQQ"}
    earn = [e for e in events(7) if e.get("kind") == "earnings" and e.get("symbol") in uni]
    rb = load(P("arcos", "robot", f"{TODAY}.json"), {}) or {}
    flags = [x for x in (load(P("arcos", "flags.json"), {}) or {}).get("flags", []) if x.get("date") == TODAY.isoformat()]
    rday = (load(P("arcos", "virtual_robot.json"), {}) or {}).get("days", {}).get(TODAY.isoformat(), {})
    lines = [f"🦉 Owl HQ evening report (robot) · {TODAY:%a %b %-d}", cl, vl,
             f"SPY {f(chg('SPY', 1), 2, True)}% · QQQ {f(chg('QQQ', 1), 2, True)}% · IWM {f(chg('IWM', 1), 2, True)}%",
             "Sectors: best " + ", ".join(x for _, x in sec[:3]) + " · worst " + ", ".join(x for _, x in sec[-3:]),
             f"Rotation: next {(rot.get('next') or {}).get('name') or 'none'} · in {', '.join(rot.get('in') or []) or '—'} · out {', '.join(rot.get('out') or []) or '—'}",
             "Watchlist: " + " · ".join(x for _, x in sorted(mv, reverse=True)[:10]),
             "Earnings next 7d (blocks ARCOS options): " + (", ".join(f"{e['symbol']} {e['date'][5:]}" for e in earn) or "none"),
             f"ARCOS robot today: setups {len(rb.get('signals', []))} · flags {len(flags)} · Claude wake-ups {rday.get('fires', 0)} · "
             f"paper trades {rday.get('trades', 0)} (${rday.get('pnl', 0):+.0f})",
             *buckets(), actions_health(), FOOT]
    # tomorrow's price levels for the robot + Claude (no gamma: Claude adds that if it runs)
    nd = TODAY + timedelta(days=1)
    while nd.weekday() >= 5:
        nd += timedelta(days=1)
    lp = P("arcos", "levels", f"{nd}.json")
    if not os.path.exists(lp):
        save(lp, {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "reports_job.py (price levels only; no gamma)",
                  "SPY": levels("SPY"), "QQQ": levels("QQQ")})
    # P&L snapshot (paper side only; real comes from Claude's account.json)
    ph = load(P("arcos", "pnl_history.json"), {"days": []})
    if not any(d.get("date") == TODAY.isoformat() for d in ph["days"]):
        vb = lambda p: (load(P("arcos", p), {}) or {}).get("value")
        ph["days"].append({"date": TODAY.isoformat(), "real_value": (load(P("arcos", "account.json"), {}) or {}).get("value"),
                           "paper_value": round((vb("virtual.json") or 0) + (vb("virtual_explore.json") or 0), 2),
                           "robot_value": vb("virtual_robot.json"), "robot_day": rday.get("pnl", 0),
                           "scalp_value": vb("virtual_scalp.json"), "source": "reports_job.py"})
        save(P("arcos", "pnl_history.json"), ph)
    return "morgan-reports", lines


def watchlist():
    uni = (load(P("arcos", "universe.json"), {}) or {}).get("core", [])
    cal = load(P("calendar.json"), {})
    earn = {e["symbol"]: e["date"] for e in cal.get("events", []) if e.get("kind") == "earnings" and e.get("symbol")}
    nd = TODAY + timedelta(days=1)
    while nd.weekday() >= 5:
        nd += timedelta(days=1)
    spy = done_bars("SPY")
    if len(spy) < 60:
        return "arcos-trading", ["ARCOS night watchlist (robot): SPY history unavailable, no list."]
    s5, s60 = pct(spy[-1]["c"], spy[-6]["c"]), pct(spy[-1]["c"], spy[-61]["c"])
    rows = []
    for s in uni:
        b = done_bars(s)
        if len(b) < 210 or s == "HOOD":
            continue
        c = b[-1]["c"]; m20, m50, m200 = sma(b, 20), sma(b, 50), sma(b, 200)
        atr = sum(max(x["h"] - x["l"], abs(x["h"] - y["c"]), abs(x["l"] - y["c"])) for x, y in zip(b[-14:], b[-15:-1])) / 14
        rows.append({"sym": s, "c": c, "m20": m20, "m50": m50, "m200": m200, "atr": atr, "pdh": b[-1]["h"], "pdl": b[-1]["l"],
                     "r5": pct(c, b[-6]["c"]) - s5, "r60": pct(c, b[-61]["c"]) - s60,
                     "earn": earn.get(s), "volx": b[-1]["v"] / max(sum(x["v"] for x in b[-21:-1]) / 20, 1)})
    def no_earn(r, days):
        return not r["earn"] or not (TODAY.isoformat() <= r["earn"] <= (TODAY + timedelta(days=days)).isoformat())
    day = sorted([r for r in rows if r["c"] > r["m20"] > r["m50"] and r["r5"] > 0 and abs(r["pdh"] / r["c"] - 1) <= 0.01 and no_earn(r, 2)],
                 key=lambda r: -r["r5"])[:3]
    swing = sorted([r for r in rows if r["c"] > r["m50"] > r["m200"] and abs(r["c"] / r["m20"] - 1) <= 0.015 and no_earn(r, 14)],
                   key=lambda r: -r["r60"])[:3]
    lng = sorted([r for r in rows if r["c"] > r["m200"] and r["m50"] > r["m200"]], key=lambda r: -r["r60"])[:3]
    picks, out = [], [f"🌙 ARCOS night watchlist (robot) · for {nd:%a %b %-d}", "Price/trend screen of the 44 core names. Flow + gamma NOT checked (Claude-only); treat as candidates."]
    out.append("DAY (retest of prior-day high):")
    for r in day:
        x = r["pdh"]; stop = round(x - 0.5 * r["atr"], 2); tgt = round(x + 1.0 * r["atr"], 2)
        out.append(f"  {r['sym']} long · retest {x:.2f} → {tgt} / stop {stop} · 5d vs SPY {r['r5']:+.1f} · vol {r['volx']:.1f}x")
        picks.append({"sym": r["sym"], "type": "day", "side": "long", "setup": "retest", "entry": round(x, 2), "stop": stop, "target": tgt})
    out.append("SWING (pullback to 20d in an uptrend):")
    for r in swing:
        stop = round(r["m50"] * 0.99, 2); tgt = round(r["c"] + 2 * (r["c"] - stop), 2)
        out.append(f"  {r['sym']} long · next open ~{r['c']:.2f} · 20d {r['m20']:.2f} · stop {stop} → {tgt} · 60d vs SPY {r['r60']:+.1f}")
        picks.append({"sym": r["sym"], "type": "swing", "side": "long", "setup": "open", "entry": "next open", "stop": stop, "target": tgt})
    out.append("LONG-TERM (leaders above a rising 200d):")
    for r in lng:
        stop = round(r["m200"] * 0.97, 2)
        out.append(f"  {r['sym']} · 60d vs SPY {r['r60']:+.1f} · 200d {r['m200']:.2f} · review below {stop}" + (f" · earnings {r['earn']}" if r["earn"] else ""))
        picks.append({"sym": r["sym"], "type": "long", "side": "long", "setup": "open", "entry": "next open", "stop": stop})
    out.append("Shorts: none (the clean-short rule needs UW put/call premium; Claude-only).")
    wb = load(P("arcos", "watchbook_robot.json"), {"note": "Robot night-watchlist picks (test week, scored separately from the Claude watchbook).", "picks": []})
    for i, p in enumerate(picks, 1):
        wb["picks"].append({"id": f"RW{TODAY:%y%m%d}-{i}", "made": TODAY.isoformat(), "forDate": nd.isoformat(), "status": "new", **p})
    save(P("arcos", "watchbook_robot.json"), wb)
    out.append("Paper research list. Not advice.")
    return "arcos-trading", out


def week_change(path):
    ph = (load(P("arcos", "pnl_history.json"), {}) or {}).get("days", [])
    wk = [d for d in ph if d.get("date", "") >= (TODAY - timedelta(days=7)).isoformat()]
    return wk


def exec_meeting():
    cl, _ = clock_line()
    vl, _, _ = vol_line()
    flags = [x for x in (load(P("arcos", "flags.json"), {}) or {}).get("flags", [])
             if x.get("date", "") >= (TODAY - timedelta(days=6)).isoformat()]
    taken = sum(x.get("status") == "taken" for x in flags)
    inbox = load(P("hq", "inbox.json"), [])
    items = inbox if isinstance(inbox, list) else inbox.get("items", [])
    open_items = sum(1 for i in items if i.get("status") == "new")
    sec = sorted(((chg(s, 5) or 0, n) for s, n in SECTORS.items()), reverse=True)
    lines = [f"🦉 Executive meeting (robot numbers) · Friday {TODAY:%b %-d}", cl, vl,
             f"Week: SPY {f(chg('SPY', 5), 2, True)}% · QQQ {f(chg('QQQ', 5), 2, True)}% · best {sec[0][1]} {sec[0][0]:+.1f}% · worst {sec[-1][1]} {sec[-1][0]:+.1f}%",
             f"ARCOS robot week: flags {len(flags)} · taken by Claude {taken}",
             *buckets(), actions_health(),
             f"Open CEO inbox items: {open_items}",
             "Next week: " + (" · ".join(ev_line(e) for e in events(9) if e["date"] > TODAY.isoformat())[:500] or "—"),
             "Decisions for you, CEO: reply in #exec-meeting. (Department voices come from the PC AI take when it's on.)", FOOT]
    return "exec-meeting", lines


def cio():
    cl, _ = clock_line()
    vl, _, _ = vol_line()
    sec = sorted(((chg(s, 5) or 0, n) for s, n in SECTORS.items()), reverse=True)
    pj = load(P("paper.json"), {}) or {}
    plans = []
    for k, n in (("B", "Owl B"), ("t6", "Conservative"), ("t4", "Moderate"), ("t2", "Aggressive"), ("spy", "SPY")):
        m = (pj.get("models") or {}).get(k)
        if m:
            plans.append(f"{n} {m.get('ret', 0):+.2f}%")
    days_left = (date(2027, 5, 27) - TODAY).days
    lines = [f"📊 Sunday report (robot numbers) · {TODAY:%b %-d}", "CIO (Grant):", "  " + cl, "  " + vl,
             f"  Week: SPY {f(chg('SPY', 5), 2, True)}% · QQQ {f(chg('QQQ', 5), 2, True)}% · GLD {f(chg('GLD', 5), 2, True)}% · UUP {f(chg('UUP', 5), 2, True)}%",
             "  Sectors: " + ", ".join(f"{n} {p:+.1f}%" for p, n in sec[:3]) + " … " + ", ".join(f"{n} {p:+.1f}%" for p, n in sec[-3:]),
             "  Next week: " + (" · ".join(ev_line(e) for e in events(7))[:500] or "—"),
             "CFO (Nia):", *["  " + x for x in buckets()],
             "  Plans since 11/27: " + " · ".join(plans),
             f"  Costs: $0/mo app (GitHub free, free data). Proof date 2027-05-27: {days_left} days.", FOOT]
    return "cio-cfo-sunday", lines


def architect():
    """Numbers bundle for the Architect memo; the PC's Ollama writes the memo itself (Sun 7 PM + Wed 6 AM)."""
    cl, _ = clock_line()
    vl, _, _ = vol_line()
    road = ""
    try:
        road = open(P("hq", "vision", "roadmap.md"), encoding="utf-8").read()[:900]
    except Exception:
        pass
    dec = (load(P("hq", "vision", "decisions.json"), []) or [])
    dec = dec if isinstance(dec, list) else dec.get("decisions", [])
    waiting = [d.get("decision", "")[:90] for d in dec if d.get("status") == "awaiting CEO"][:5]
    kind = "Sunday plan" if TODAY.weekday() == 6 else "Midweek check"
    lines = [f"🏛️ The Architect · {kind} · {TODAY:%b %-d} (numbers)", cl, vl,
             f"Week: SPY {f(chg('SPY', 5), 2, True)}% · QQQ {f(chg('QQQ', 5), 2, True)}% · GLD {f(chg('GLD', 5), 2, True)}% · TLT {f(chg('TLT', 5), 2, True)}% · UUP {f(chg('UUP', 5), 2, True)}%",
             *buckets(), f"Days to the 2027-05-27 proof date: {(date(2027, 5, 27) - TODAY).days}",
             "Decisions still waiting on you: " + (" | ".join(waiting) or "none"), "Roadmap (excerpt): " + road.replace("\n", " ")[:700], FOOT]
    return "vision-room", lines


MODES = {"brief": brief, "architect": architect, "evening": evening, "watchlist": watchlist, "exec": exec_meeting, "cio": cio}


def is_trading_day(d):
    return d.weekday() < 5 and d.isoformat() not in (load(P("arcos", "holidays.json"), {}) or {}).get("closed", [])


def main(mode, dry=False):
    if mode in ("brief", "evening") and not is_trading_day(TODAY):
        print("Market closed today."); return
    if (load(P("control.json"), {}) or {}).get("shutdown"):
        print("Shutdown switch on."); return
    if mode == "brief" and os.path.exists(P("hq", "reports", f"brief-{TODAY}.json")) and not os.environ.get("FORCE"):
        print("Robot brief already posted today (the 6:40 data starter runs it on time; late backup copy steps aside).")
        return
    ch, lines = MODES[mode]()
    text = "\n".join(lines)
    print(text)
    if dry:
        return
    stamp = NOW.strftime("%Y%m%d-%H%M")
    os.makedirs(P("hq", "outbox"), exist_ok=True)
    with open(P("hq", "outbox", f"{ch}__{stamp}-robot.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    save(P("hq", "reports", f"{mode}-{TODAY}.json"), {"mode": mode, "date": TODAY.isoformat(), "channel": ch,
                                                      "asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                      "text": text, "ai_take": None})
    try:
        import reports_index; reports_index.update()
    except Exception as e:
        print("reports index:", e)
    if os.environ.get("DISCORD_BOT_TOKEN"):
        subprocess.run([sys.executable, "discord_hq.py", "outbox"], cwd=ROOT, check=False)
    if os.environ.get("GITHUB_ACTIONS") or "--push" in sys.argv:
        import owlgit
        owlgit.push(f"Report robot: {mode}", "hq", "arcos/levels", "arcos/pnl_history.json", "arcos/watchbook_robot.json")


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a or a[0] not in MODES:
        sys.exit("usage: python reports_job.py brief|evening|watchlist|exec|cio|architect [--dry]")
    main(a[0], dry="--dry" in sys.argv)
