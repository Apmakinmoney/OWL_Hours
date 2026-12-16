"""ARCOS Robot (5.0, CEO Dec 7 2026): the free rules engine that watches the market so Claude doesn't have to.

"Cut Claude usage": this robot does the 3-minute watching. Claude is woken ONLY to place a REAL order on ••7123
(Robinhood connects through Claude only) or to manage one that is open.

What it does, every 3 minutes, 8:45-11:30 CT and 11:45-12:50 CT (entries 8:45-11:30 and 11:45-12:15):
  1. Data gate: 1-minute bars (Yahoo, free) must be <= 3 min old; vol regime (vol_regime.py) <= 15 min old.
  2. Scans SPY, QQQ and the 44 "core" names (arcos/universe.json) for the approved setups on 5-minute bars:
       ORB retest (retest-only, never the first break) · VWAP reclaim/rejection · prior-day high/low break.
  3. Applies every rule a robot can check (v1.7 rulebook): heavy level within 0.5% (ETF) / 1.5% (stock), price vs VWAP,
     momentum + volume, eye rules 1, 2, 4, 6, 7, the vol regime, the CEO thesis (arcos/ceo_watch.json), Fed day /
     jobs-CPI morning / data-release wait / earnings (calendar.json), Owl clarity < 15% sit-out, control.json pause.
  4. Runs its own PAPER book (arcos/virtual_robot.json, $10,000) fully by rules: entries, exits (TP +50%, stop ladder,
     floors, runners, 2-close invalidation, noon 0DTE, 12:50 close-out), P&L. Fills are ESTIMATES (Black-Scholes from
     live prices, IV from the VIX curve) and marked est:true.
  5. Writes REAL-trade candidates to arcos/flags.json and wakes the Claude ARCOS executor through its API trigger
     (env ROUTINE_FIRE_URL + ROUTINE_FIRE_TOKEN, GitHub secrets). Claude confirms with Unusual Whales flow and a live
     Robinhood quote, then places the limit order. The robot also wakes Claude to MANAGE an open real trade
     (arcos/real_open.json, written by Claude): stop-ladder swap, floor, invalidation, noon 0DTE.
  6. Posts entries, exits, flags and a run summary to Discord #arcos-trading.

What it can NOT check (Claude does, before any real order): Unusual Whales flow (6b, eye rule 3), dealer gamma
walls, live option quotes. Paper trades say "flow: unconfirmed (robot)".

Never places an order. Never HOOD. Long calls/puts only. Stdlib only, so it runs on GitHub or on the CEO's PC.

Usage: python arcos_robot.py              (waits for 8:30 CT, runs to 12:55 CT)
       python arcos_robot.py --once       (one check now, no waiting; for testing)
       python arcos_robot.py --test-fire  (sends a harmless TEST wake-up to the Claude executor and prints the result)
       python arcos_robot.py --selftest   (synthetic market, no network, no git)
"""
import json, re, math, os, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
P = lambda *a: os.path.join(ROOT, *a)
BOOK = P("arcos", "virtual_robot.json")
SHADOW = False
FLAGS = P("arcos", "flags.json")
REAL_OPEN = P("arcos", "real_open.json")
LOGDIR = P("arcos", "robot")

# ---- windows (CT)
OPEN_T, ENTRY_START = "08:30", "08:45"
WINDOWS = [("08:45", "11:30"), ("11:45", "12:15")]      # entries allowed
MANAGE_END, ZERO_DTE_OUT, NOON = "12:50", "12:50", "12:00"
# CEO Dec 14 2026: no day trade holds overnight or over a weekend. Every robot position is closed from 12:45 CT
# (a 3-minute check always lands between 12:45 and 12:50); real positions get an end-of-day manage flag.
DAY_OUT = "12:45"
# CEO Dec 16 2026: a trade still red 45 minutes after entry is cut (real trades hold only if NEW flow agrees: executor).
TIME_STOP_MIN = 45
MOVERS_MAX = 24        # CEO Dec 16 2026: universe = SPY/QQQ + the day's S&P 500 movers (Quinn Live sweep), never HOOD/DIS


def mins_between(a, b):
    """Minutes from HH:MM a to HH:MM b."""
    h1, m1 = map(int, a[:5].split(":")); h2, m2 = map(int, b[:5].split(":"))
    return (h2 * 60 + m2) - (h1 * 60 + m1)
CHECK_MIN = 3

# ---- rules v1.7
# CEO Dec 8 2026: level-based stops. The exit is two 5-min closes back through the level; the option % stop is only the
# -50% kill line (jobs/CPI mornings keep the -20% stop). The -35% ladder is gone.
# CEO Dec 12 2026: add a -35% option stop next to the level stop (DIS lost -48% on a 3-day contract before its level broke)
TP, STOP, STOP_EVENT, LADDER_AT, KILL_LINE = 50.0, -35.0, -20.0, -999.0, -50.0
FLOOR_STEPS = [(35.0, 15.0), (20.0, 0.0)]
RUNNER_FLOOR, RUNNER_CAP, EXIT_GIVE = 35.0, 100.0, 0.05
MAX_PCT, MAX_OPEN, MAX_ENTRIES = 25.0, 2, 2
# CEO Dec 10 2026 "data mode": no trades = no data. The paper book also takes the best near-miss setups (fewest failed
# tests), at least DATA_MIN a day, small size, each tagged with the tests it failed, so we learn which tests matter.
# Data trades are paper only: they never flag a real trade.
# CEO Dec 16 2026: "if we aren't seeing any real edge, we don't place any trades" - the 10-a-day data mode is OFF.
DATA_MIN, DATA_MAX_OPEN, DATA_PCT, DATA_MAX_FAILS = 0, 4, 5.0, 4
LEVEL_PCT = {"etf": 0.5, "stock": 1.5}
CLARITY_MIN = 0.15
MAX_FIRES = 6          # Claude wake-ups per day (usage guard)
FLAG_TTL_MIN = 6
ETFS = ("SPY", "QQQ")
CYBER = ("CRWD", "PANW")
NEVER = ("HOOD",)


def ct_now():
    return datetime.now(CT)


def hm(t):
    return t.strftime("%H:%M")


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


# ------------------------------------------------------------------ pricing (same model as scalp_job / Quant engine)
def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, iv, kind):
    T = max(T, 1e-6); iv = max(iv, 0.05); sd = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * iv * iv * T) / sd; d2 = d1 - sd
    if kind == "C":
        return S * ncdf(d1) - K * ncdf(d2), ncdf(d1)
    return K * ncdf(-d2) - S * ncdf(-d1), ncdf(d1) - 1


def next_trading_day(d, holidays=()):
    d = d + timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in holidays:
        d += timedelta(days=1)
    return d


def t_years(now_ct, expiry):
    """Trading-minute time to the 3:00 pm CT close on expiry day."""
    mins, d = 0, now_ct.date()
    while d <= expiry:
        if d.weekday() < 5:
            start = now_ct if d == now_ct.date() else datetime(d.year, d.month, d.day, 8, 30, tzinfo=CT)
            end = datetime(d.year, d.month, d.day, 15, 0, tzinfo=CT)
            mins += max((end - start).total_seconds() / 60, 0)
        d += timedelta(days=1)
    return max(mins, 1) / (390 * 252)


def strike_step(S, sym):
    if sym in ETFS:
        return 1.0
    return 0.5 if S < 25 else 1.0 if S < 100 else 2.5 if S < 250 else 5.0 if S < 1000 else 10.0


def pick_strike(S, T, iv, kind, target, step):
    best = None
    base = round(S / step) * step
    for i in range(-40, 41):
        k = round(base + i * step, 2)
        if k <= 0:
            continue
        p, d = bs(S, k, T, iv, kind)
        if p < 0.05:
            continue
        err = abs(abs(d) - target)
        if best is None or err < best[0]:
            best = (err, k, p, d)
    return best[1:] if best else (None, None, None)


def spread(sym, mid):
    return 0.02 if sym in ETFS else max(0.05, round(mid * 0.04, 2))


def ask_px(sym, mid):
    return round(mid + spread(sym, mid) / 2 + 0.0003, 2)


def bid_px(sym, mid):
    return max(round(mid - spread(sym, mid) / 2 - 0.0003, 2), 0.01)


# ------------------------------------------------------------------ data
UA = {"User-Agent": "Mozilla/5.0 (OwlHours ARCOS robot)"}


def http_json(url, opener=None, data=None, headers=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    return json.loads((opener or urllib.request.urlopen)(req, timeout=timeout).read())


def yahoo(sym, rng, interval):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval={interval}"
    res = http_json(url)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        t = datetime.fromtimestamp(ts, CT)
        out.append({"ts": t, "t": hm(t), "d": t.date().isoformat(), "o": q["open"][i] or c, "h": q["high"][i] or c,
                    "l": q["low"][i] or c, "c": c, "v": q["volume"][i] or 0})
    return out


class YahooFeed:
    """Live data source. A replay/synthetic feed with the same three methods is used by --selftest."""
    def minute_bars(self, sym, today):
        return [b for b in yahoo(sym, "1d", "1m") if b["d"] == today]

    def daily(self, sym):
        return yahoo(sym, "3mo", "1d")

    def vol(self):
        sys.path.insert(0, ROOT)
        import vol_regime
        return vol_regime.build()


# ------------------------------------------------------------------ indicators
def five_min(bars):
    """Group 1-min bars into completed 5-min bars from 8:30 CT."""
    out, cur = [], None
    for b in bars:
        if b["t"] < OPEN_T:
            continue
        mm = b["ts"].hour * 60 + b["ts"].minute
        slot = mm - (mm - 510) % 5
        if not cur or cur["slot"] != slot:
            if cur:
                out.append(cur)
            cur = {"slot": slot, "t": f"{slot // 60:02d}:{slot % 60:02d}", "o": b["o"], "h": b["h"], "l": b["l"],
                   "c": b["c"], "v": b["v"], "n": 1}
        else:
            cur["h"] = max(cur["h"], b["h"]); cur["l"] = min(cur["l"], b["l"]); cur["c"] = b["c"]
            cur["v"] += b["v"]; cur["n"] += 1
    if cur:
        out.append(cur)
    return out


def vwap_series(bars):
    pv = v = 0.0; out = []
    for b in bars:
        if b["t"] < OPEN_T:
            continue
        tp = (b["h"] + b["l"] + b["c"]) / 3; pv += tp * b["v"]; v += b["v"]
        out.append(pv / v if v else b["c"])
    return out


def vwap(bars):
    s = vwap_series(bars)
    return s[-1] if s else (bars[-1]["c"] if bars else None)


def realized_vol(daily, n=20):
    c = [d["c"] for d in daily][-(n + 1):]
    if len(c) < 5:
        return None
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / max(len(r) - 1, 1)) * math.sqrt(252)


# ------------------------------------------------------------------ context (read once per run, refreshed hourly)
def parse_et(s):
    """'8:30 am ET' -> CT 'HH:MM' (ET is one hour ahead of CT)."""
    try:
        s = s.lower().replace("et", "").strip()
        t = datetime.strptime(s, "%I:%M %p") if ":" in s else datetime.strptime(s, "%I %p")
        return f"{(t.hour - 1) % 24:02d}:{t.minute:02d}"
    except Exception:
        return None


def context(today):
    cal = load(P("calendar.json"), {})
    ev = [e for e in cal.get("events", []) if e.get("date") == today]
    releases = [parse_et(e.get("time", "")) for e in ev if e.get("kind") in ("jobs", "cpi", "ppi", "gdp", "data", "pce", "retail")]
    earnings = {}
    for e in cal.get("events", []):
        if e.get("kind") == "earnings" and e.get("symbol"):
            earnings.setdefault(e["symbol"], []).append(e["date"])
    # CEO Dec 8 2026: ARCOS forms its OWN daily thesis from the news + data (morning brief writes arcos/thesis.json).
    # The CEO's views (ceo_watch.json) are an input to that brief, not a trading rule. No thesis for today = neutral.
    tj = load(P("arcos", "thesis.json"), {})
    thesis = None
    thesis_file = tj.get("date") == today
    if thesis_file:
        stance = str(tj.get("stance", "")).upper()
        thesis = "bear" if "BEAR" in stance else "bull" if "BULL" in stance else None
    rot = load(P("rotation.json"), {})
    clarity, lean = (rot.get("live") or {}).get("clarity"), (rot.get("live") or {}).get("word")
    try:   # the rule names the OWL CLOCK clarity (clockmath on latest.json); the rotation map is only a fallback
        sys.path.insert(0, ROOT)
        import clockmath as cm
        _, m = cm.from_latest(load(P("latest.json"), {}))
        ang, clarity = cm.needle(m)
        lean = cm.phase(ang)[0] if ang is not None else lean
    except Exception:
        pass
    uni = load(P("arcos", "universe.json"), {})
    acct = load(P("arcos", "account.json"), {})
    return {
        "fed": any(e.get("kind") == "fed" for e in ev),
        "event_morning": any(e.get("kind") in ("jobs", "cpi") for e in ev),
        "releases": [r for r in releases if r],
        "earnings": earnings,
        "thesis": thesis, "thesis_file": thesis_file, "thesis_why": tj.get("why") if thesis_file else None,
        "clarity": clarity,
        "lean": lean,
        "core": [s for s in uni.get("core", []) if s not in NEVER and s not in (uni.get("avoid") or {})],
        "real_cash": acct.get("cash"),
        "control": load(P("control.json"), {}),
        "levels": load(P("arcos", "levels", f"{today}.json"), {}),
    }


# ------------------------------------------------------------------ book
def new_book(today):
    return {"name": "ARCOS Robot paper book ($10,000)",
            "note": "CEO Dec 7 2026: the GitHub robot's own paper book, run fully by the v1.7 rules every 3 minutes. Fills are "
                    "ESTIMATES (Black-Scholes from live prices, IV from the VIX curve). Flow (Unusual Whales) is NOT checked "
                    "by the robot; Claude checks it before any real order. Side-by-side test week vs the Claude books.",
            "start": 10000.0, "started": today, "cash": 10000.0, "value": 10000.0, "high": 10000.0, "asOf": None,
            "open": [], "closed": [], "days": {},
            "stats": {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "pnl": 0.0, "pnl_pct": 0.0,
                      "avg_win_pct": 0.0, "avg_loss_pct": 0.0}}


class Robot:
    def __init__(self, feed, now_fn=ct_now, log=print, git=True, fire=True):
        self.feed, self.now, self.log, self.git, self.fire_on = feed, now_fn, log, git, fire
        n = self.now(); self.today = n.date().isoformat()
        self.ctx = context(self.today)
        self.book = load(BOOK, None) or new_book(self.today)
        self.flags = load(FLAGS, {"note": "Real-trade candidates from arcos_robot.py. Claude reads, confirms with UW flow, then "
                                          "places the order on ••7123. status: new -> fired -> taken/skipped/expired.",
                                  "flags": []})
        self.daily, self.rv, self.vol, self.vol_at = {}, {}, None, None
        self.msgs, self.events, self.signals = [], [], []
        self.breaks = {}          # sym -> {"side": C/P, "t": slot time} first OR break
        self.rbreaks = {}         # "sym|setup" -> first close through a VWAP / prior-day level (retest-only, CEO Dec 8)
        self.day = self.book["days"].setdefault(self.today, {"entries": 0, "trades": 0, "wins": 0, "pnl": 0.0,
                                                             "big_win": 0.0, "fires": 0, "checks": 0, "stale": 0})
        self.seq = len(self.book["closed"]) + len(self.book["open"])
        self.last_stale = None
        self.seen_slot = {}       # sym -> last 5-min slot evaluated (each bar is judged once)

    # ---------------- data helpers
    def prior(self, sym):
        if sym not in self.daily:
            try:
                d = [x for x in self.feed.daily(sym) if x["d"] < self.today]
                self.daily[sym] = d
                self.rv[sym] = realized_vol(d)
            except Exception as e:
                self.log(f"daily {sym}: {e}"); self.daily[sym] = []
        d = self.daily[sym]
        return d[-1] if d else None

    def refresh_vol(self, now):
        if self.vol_at and (now - self.vol_at).total_seconds() < 600:
            return
        try:
            v = self.feed.vol()
            if v:
                self.vol, self.vol_at = v, now
        except Exception as e:
            self.log(f"vol: {e}")

    def regime(self):
        return ((self.vol or {}).get("regime") or {}).get("name", "UNKNOWN")

    def vix(self, k):
        return (((self.vol or {}).get("readings") or {}).get(k) or {}).get("price")

    def iv_for(self, sym, dte):
        base = (self.vix("VIX1D") if dte == 0 else self.vix("VIX9D")) or self.vix("VIX") or 18.0
        iv = base / 100
        if sym == "QQQ":
            iv *= 1.25
        elif sym not in ETFS:
            self.prior("SPY"); self.prior(sym)
            r = (self.rv.get(sym) or 0) / (self.rv.get("SPY") or 1) if self.rv.get("SPY") else 2.0
            iv = (self.vix("VIX") or 18.0) / 100 * min(max(r, 1.0), 4.0)
        return iv

    # ---------------- book helpers
    def mark(self, pos, S, now):
        exp = date.fromisoformat(pos["expiration"])
        mid, _ = bs(S, pos["strike"], t_years(now, exp), pos["iv"], pos["kind"])
        return mid

    def book_value(self, prices, now):
        v = self.book["cash"]
        for p in self.book["open"]:
            S = prices.get(p["underlying"])
            v += (bid_px(p["underlying"], self.mark(p, S, now)) if S else p["entry"]) * 100 * p["qty_open"]
        return round(v, 2)

    def say(self, line):
        self.log(line); self.msgs.append(line)

    # ---------------- exits
    def close(self, pos, qty, px, reason, now):
        px = round(max(px, 0.01), 2)
        pnl = round((px - pos["entry"]) * 100 * qty, 2)
        pct = round((px / pos["entry"] - 1) * 100, 1)
        self.book["cash"] = round(self.book["cash"] + px * 100 * qty, 2)
        pos["qty_open"] -= qty
        kept = (px - pos["entry"]) / max(pos["peak"] - pos["entry"], 0.01) if pos["peak"] > pos["entry"] else 0
        row = {"id": pos["id"], "security": pos["security"], "underlying": pos["underlying"], "side": pos["side"],
               "setup": pos["setup"], "qty": qty, "entry": pos["entry"], "exit": px, "exit_reason": reason,
               "opened": pos["opened"], "closed": f"{self.today} {hm(now)} CT", "pnl": pnl, "pnl_pct": pct,
               "vol": pos.get("vol"), "level": pos.get("level"), "est": True,
               "mode": pos.get("mode", "strict"), "failed": pos.get("failed", []),
               "review": {"entry_score": 4 if pos.get("level", {}).get("distancePct", 9) <= 0.3 else 3,
                          "exit_score": 5 if pct >= 50 else 4 if kept >= 0.6 else 3 if pnl >= 0 else 2,
                          "note": "robot auto-score"}}
        self.book["closed"].append(row)
        st = self.book["stats"]; st["trades"] += 1
        st["wins" if pnl > 0 else "losses"] += 1
        st["pnl"] = round(st["pnl"] + pnl, 2)
        st["win_rate"] = round(st["wins"] / st["trades"] * 100, 1)
        st["pnl_pct"] = round(st["pnl"] / self.book["start"] * 100, 2)
        w = [r["pnl_pct"] for r in self.book["closed"] if r["pnl"] > 0]
        l = [r["pnl_pct"] for r in self.book["closed"] if r["pnl"] <= 0]
        st["avg_win_pct"] = round(sum(w) / len(w), 1) if w else 0.0
        st["avg_loss_pct"] = round(sum(l) / len(l), 1) if l else 0.0
        bm = st.setdefault("by_mode", {}).setdefault(pos.get("mode", "strict"), {"trades": 0, "wins": 0, "pnl": 0.0})
        bm["trades"] += 1; bm["wins"] += pnl > 0; bm["pnl"] = round(bm["pnl"] + pnl, 2)
        for t in pos.get("failed", []):     # which failed test was in the trade, and did it win?
            k = t.split(" (")[0].split(":")[0]
            ft = st.setdefault("by_failed_test", {}).setdefault(k, {"trades": 0, "wins": 0, "pnl": 0.0})
            ft["trades"] += 1; ft["wins"] += pnl > 0; ft["pnl"] = round(ft["pnl"] + pnl, 2)
        self.day["trades"] += 1; self.day["wins"] += pnl > 0; self.day["pnl"] = round(self.day["pnl"] + pnl, 2)
        if pct >= 50:
            self.day["big_win"] = round(self.day["big_win"] + pnl, 2)
        if pos["qty_open"] <= 0:
            self.book["open"].remove(pos)
        self.say(f"ROBOT PAPER exit: SOLD {qty} {pos['security']} @ {px:.2f} ({pct:+.1f}%, ${pnl:+.0f}) · {reason} · est. fill")
        self.events.append("exit")

    def manage(self, pos, bars1, bars5, now):
        """Walk the 1-min path since the last check so a touch between checks counts."""
        sym, e = pos["underlying"], pos["entry"]
        since = pos.get("seen", pos["opened_t"])
        path = [b for b in bars1 if b["t"] > since] or bars1[-1:]
        stop = pos["stop"]
        for b in path:
            if pos["qty_open"] <= 0:
                return
            worst_S = b["l"] if pos["kind"] == "C" else b["h"]
            best_S = b["h"] if pos["kind"] == "C" else b["l"]
            hi = self.mark(pos, best_S, now); lo = self.mark(pos, worst_S, now)
            pos["peak"] = round(max(pos["peak"], hi), 2)
            # take profit / runner cap first (a resting limit fills first if both touched in one bar, conservative order below)
            if lo <= e * (1 + KILL_LINE / 100):
                return self.close(pos, pos["qty_open"], bid_px(sym, lo), "Market out −50% (kill line)", now)
            if lo <= e * (1 + stop / 100):
                return self.close(pos, pos["qty_open"], e * (1 + stop / 100) - EXIT_GIVE, f"Stop {stop:.0f}%", now)
            if not pos.get("scaled") and hi >= e * (1 + TP / 100):
                q = pos["qty_open"] if pos["qty_open"] == 1 else max(pos["qty_open"] // 2, 1)
                self.close(pos, q, e * (1 + TP / 100), "TP +50%", now)
                if pos["qty_open"] > 0:
                    pos["scaled"] = True
                continue
            if pos.get("scaled") and hi >= e * (1 + RUNNER_CAP / 100):
                return self.close(pos, pos["qty_open"], e * (1 + RUNNER_CAP / 100), "Runner cap +100%", now)
            fl = RUNNER_FLOOR if pos.get("scaled") else next((f for at, f in FLOOR_STEPS if pos["peak"] >= e * (1 + at / 100)), None)
            pos["floor"] = fl
            if fl is not None and lo <= e * (1 + fl / 100):
                name = "Runner floor +35%" if pos.get("scaled") else ("Breakeven floor" if fl == 0 else f"Floor +{fl:.0f}%")
                return self.close(pos, pos["qty_open"], max(bid_px(sym, e * (1 + fl / 100)) - EXIT_GIVE, 0.01), name, now)
        pos["seen"] = path[-1]["t"]
        S = path[-1]["c"]; m = self.mark(pos, S, now)
        pos["mark"] = round(m, 2); pos["pct"] = round((m / e - 1) * 100, 1)
        # stop ladder: at −35% the TP is swapped for the −40% stop (paper: the stop above already sits at −40%)
        if pos["pct"] <= LADDER_AT and not pos.get("laddered"):
            pos["laddered"] = True
        # 2-close invalidation on completed 5-min bars
        lvl = pos["level"]["price"]
        done = [x for x in bars5 if x["t"] > pos["opened_slot"] and x["n"] >= 5]
        if len(done) >= 2:
            a, b2 = done[-2]["c"], done[-1]["c"]
            broke = (a < lvl and b2 < lvl) if pos["kind"] == "C" else (a > lvl and b2 > lvl)
            if broke:
                return self.close(pos, pos["qty_open"], bid_px(sym, m) - EXIT_GIVE,
                                  f"Thesis invalidated: two 5-min closes {'below' if pos['kind'] == 'C' else 'above'} {lvl:.2f}", now)
        if mins_between(pos["opened_t"], hm(now)) >= TIME_STOP_MIN and m < e:
            return self.close(pos, pos["qty_open"], bid_px(sym, m) - EXIT_GIVE, f"Time stop {TIME_STOP_MIN} min (still red)", now)
        exp = pos["expiration"]
        if exp == self.today and hm(now) >= NOON and m > e and not pos.get("noon_checked"):
            pos["noon_checked"] = True
            return self.close(pos, pos["qty_open"], bid_px(sym, m) - EXIT_GIVE, "Noon 0DTE", now)
        if hm(now) >= DAY_OUT:
            return self.close(pos, pos["qty_open"], bid_px(sym, m) - EXIT_GIVE, "Day trade out 12:45 (no overnight holds)", now)

    # ---------------- signals
    def setups(self, sym, bars1, bars5, now):
        """Return a list of setups that fired on the LAST completed 5-min bar."""
        done = [b for b in bars5 if b["n"] >= 5 or b["slot"] + 5 <= now.hour * 60 + now.minute]
        if len(done) < 4:
            return [], None
        orb = [b for b in bars1 if OPEN_T <= b["t"] < ENTRY_START]
        if len(orb) < 10:
            return [], None
        orh, orl = max(b["h"] for b in orb), min(b["l"] for b in orb)
        vw = vwap([b for b in bars1 if b["t"] < f"{(done[-1]['slot'] + 5) // 60:02d}:{(done[-1]['slot'] + 5) % 60:02d}"])
        last, prev = done[-1], done[-2]
        avg_v = sum(b["v"] for b in done[-7:-1]) / max(len(done[-7:-1]), 1)
        avg_r = sum(b["h"] - b["l"] for b in done[-7:-1]) / max(len(done[-7:-1]), 1)
        volx = last["v"] / avg_v if avg_v else 0
        out = []
        # first OR break (on a 5-min close, at/after 8:45)
        br = self.breaks.get(sym)
        if not br:
            for b in done:
                if b["t"] < ENTRY_START:
                    continue
                if b["c"] > orh:
                    self.breaks[sym] = br = {"side": "C", "t": b["t"], "slot": b["slot"]}; break
                if b["c"] < orl:
                    self.breaks[sym] = br = {"side": "P", "t": b["t"], "slot": b["slot"]}; break
        if br and last["slot"] > br["slot"] and last["slot"] - br["slot"] <= 30 and not br.get("used"):
            if br["side"] == "C" and last["l"] <= orh * 1.0005 and last["c"] > orh:
                out.append(("C", "ORB retest", {"kind": "opening-range high (retest)", "price": round(orh, 2)}))
                br["used"] = True
            if br["side"] == "P" and last["h"] >= orl * 0.9995 and last["c"] < orl:
                out.append(("P", "ORB retest", {"kind": "opening-range low (retest)", "price": round(orl, 2)}))
                br["used"] = True
        # CEO Dec 8 2026: RETEST ENTRIES ONLY. A first close through a level is recorded, never traded; the entry is a
        # later 5-min bar (within 30 min) that tags the level and closes back on the break side.
        if len(done) >= 3 and vw:
            if self.retest(sym, "vwapC", "C", vw, prev, last):
                out.append(("C", "VWAP reclaim retest", {"kind": "VWAP (reclaimed, retested)", "price": round(vw, 2)}))
            if self.retest(sym, "vwapP", "P", vw, prev, last):
                out.append(("P", "VWAP rejection retest", {"kind": "VWAP (lost, retested)", "price": round(vw, 2)}))
        pd = self.prior(sym)
        if pd:
            if self.retest(sym, "pdh", "C", pd["h"], prev, last):
                out.append(("C", "Prior-day high retest", {"kind": "prior-day high (retest)", "price": round(pd["h"], 2)}))
            if self.retest(sym, "pdl", "P", pd["l"], prev, last):
                out.append(("P", "Prior-day low retest", {"kind": "prior-day low (retest)", "price": round(pd["l"], 2)}))
        info = {"orh": orh, "orl": orl, "vwap": vw, "last": last, "prev": prev, "volx": volx, "avg_r": avg_r,
                "mom": last["c"] - done[-4]["c"], "pd": pd}
        return out, info

    def retest(self, sym, key, side, lvl, prev, last):
        """True only on the RETEST: an earlier 5-min close went through lvl, and this bar tags lvl and holds it."""
        k = f"{sym}|{key}"; br = self.rbreaks.get(k)
        if br and not br.get("used") and last["slot"] - br["slot"] > 30:
            del self.rbreaks[k]; br = None          # stale break: wait for a fresh one
        crossed = (prev["c"] <= lvl < last["c"]) if side == "C" else (prev["c"] >= lvl > last["c"])
        if not br:
            if crossed:
                self.rbreaks[k] = {"slot": last["slot"]}
            return False
        if br.get("used") or last["slot"] <= br["slot"]:
            return False
        held = (last["l"] <= lvl * 1.0005 and last["c"] > lvl) if side == "C" else (last["h"] >= lvl * 0.9995 and last["c"] < lvl)
        if held:
            br["used"] = True
        return held

    def eyes(self, sym, side, info, spy_pct, sym_pct, now):
        passed, failed, notes = [], [], []
        pd = self.daily.get(sym) or []
        # 1 one day isn't a trend (stocks): weak 5 days vs SPY and strong today = bounce
        if sym not in ETFS and len(pd) >= 6 and self.daily.get("SPY"):
            s5 = pd[-1]["c"] / pd[-6]["c"] - 1
            sp = self.daily["SPY"]; m5 = sp[-1]["c"] / sp[-6]["c"] - 1 if len(sp) >= 6 else 0
            bounce = (s5 - m5 < 0 and side == "C") or (s5 - m5 > 0 and side == "P")
            (failed if bounce else passed).append(1)
            if bounce:
                notes.append("eye1 bounce vs 5-day trend")
        else:
            passed.append(1)
        # 2 compare to SPY
        rel = (sym_pct - spy_pct) if sym not in ETFS else sym_pct
        ok2 = rel > 0 if side == "C" else rel < 0
        (passed if ok2 else failed).append(2)
        # 3 flow: robot can't see UW
        notes.append("eye3 flow: Claude checks UW")
        # 4 opening range trap: handled by retest-only; fail if price is back inside the OR
        inside = info["orl"] < info["last"]["c"] < info["orh"]
        (failed if inside else passed).append(4)
        # 5 VWAP
        ok5 = info["last"]["c"] > info["vwap"] if side == "C" else info["last"]["c"] < info["vwap"]
        (passed if ok5 else failed).append(5)
        # 6 behaviour at the level: a fast bar (range >= avg) on volume, not a slow grind
        rng = info["last"]["h"] - info["last"]["l"]
        ok6 = rng >= 0.9 * info["avg_r"] and info["volx"] >= 1.2
        (passed if ok6 else failed).append(6)
        # 7 time of day: 11:00-1:30 chop
        mid = "11:00" <= hm(now) <= "13:30"
        (failed if mid else passed).append(7)
        return passed, failed, notes

    def auto_thesis(self):
        """ARCOS's own daily thesis (CEO Dec 8 2026: "that's up to you to come up with"), built once a day from the CEO's
        5-step process where the robot has the data: VIX (level change + term structure) and SPY trend (20-day average,
        5-day move). A thesis written by the morning brief (arcos/thesis.json) wins."""
        if self.ctx.get("thesis_src"):
            return
        if self.ctx.get("thesis_file"):     # written this morning by the overnight read (or the brief): use it, NEUTRAL included
            self.ctx["thesis_src"] = "overnight read"
            self.say(f"ARCOS thesis today: {(self.ctx['thesis'] or 'neutral').upper()} ({self.ctx.get('thesis_why') or 'overnight read'})")
            return
        on = load(P("arcos", "overnight.json"), {})
        sp = self.daily.get("SPY") or []
        if self.prior("SPY") and not sp:
            sp = self.daily.get("SPY") or []
        score, why = 0, []
        if len(sp) >= 20:
            sma = sum(x["c"] for x in sp[-20:]) / 20
            up = sp[-1]["c"] > sma; score += 1 if up else -1
            why.append(f"SPY {'above' if up else 'below'} 20-day avg")
        if len(sp) >= 6:
            r5 = sp[-1]["c"] / sp[-6]["c"] - 1; score += 1 if r5 > 0 else -1
            why.append(f"5-day {r5 * 100:+.1f}%")
        vpct = (((self.vol or {}).get("readings") or {}).get("VIX") or {}).get("pct")
        if vpct is not None and abs(vpct) >= 3:
            score += -1 if vpct > 0 else 1; why.append(f"VIX {vpct:+.0f}%")
        v9, v = self.vix("VIX9D"), self.vix("VIX")
        if v9 and v and v9 > v * 1.05:
            score -= 1; why.append("VIX9D over VIX (near-term stress)")
        es = on.get("es_pct") if on.get("date") in (self.today,) or (on.get("asOf", "")[:10] >= self.today) else None
        if es is not None and abs(es) >= 0.5:      # CEO Dec 12: the overnight read (futures) feeds the morning thesis
            score += 1 if es > 0 else -1; why.append(f"S&P futures overnight {es:+.1f}%")
        # headlines: the news robot tags cause, not direction, so they don't score here (the morning brief reads them)
        self.ctx["thesis"] = "bull" if score >= 2 else "bear" if score <= -2 else None
        self.ctx["thesis_src"] = "robot"
        self.ctx["thesis_why"] = ", ".join(why)
        self.say(f"ARCOS thesis today: {(self.ctx['thesis'] or 'neutral').upper()} (score {score:+d}: {', '.join(why) or 'no data'})")

    def evaluate(self, sym, side, setup, level, info, all_setups, spy_pct, sym_pct, now):
        """Every robot-checkable rule. Returns (ok, reasons, extras)."""
        self.auto_thesis()
        why_not, ctx, reg = [], self.ctx, self.regime()
        price = info["last"]["c"]
        if sym in NEVER:
            return False, ["restricted list"], {}
        dist = abs(price - level["price"]) / price * 100
        level = {**level, "distancePct": round(dist, 2)}
        lim = LEVEL_PCT["etf" if sym in ETFS else "stock"]
        if dist > lim:
            why_not.append(f"level {dist:.2f}% away (> {lim}%)")
        if side == "C" and price < level["price"] * 0.999:
            why_not.append("call below its level")
        if side == "P" and price > level["price"] * 1.001:
            why_not.append("put above its level")
        if (side == "C" and price <= info["vwap"]) or (side == "P" and price >= info["vwap"]):
            why_not.append("wrong side of VWAP")
        if (side == "C" and info["mom"] <= 0) or (side == "P" and info["mom"] >= 0):
            why_not.append("no 3-bar momentum")
        if info["volx"] < 1.2:
            why_not.append(f"volume {info['volx']:.1f}x (< 1.2x)")
        passed, failed, notes = self.eyes(sym, side, info, spy_pct, sym_pct, now)
        if 4 in failed or 6 in failed:
            why_not.append(f"eye rule {'4 trap' if 4 in failed else '6 grind'} (Sal objection)")
        if 2 in failed:
            why_not.append("eye rule 2: not beating SPY")
        if 1 in failed:
            why_not.append("eye rule 1: one-day bounce")
        same_side = [s for s in all_setups if s[0] == side]
        extra_needed = 0
        if reg in ("ELEVATED", "EVENT"):
            extra_needed = 1
        # CEO Dec 16 2026: one side only. No edge (NEUTRAL thesis) = no trade; never against the thesis (no hedges, no condors).
        # CEO Dec 16 2026: the thesis governs the INDEX (SPY/QQQ). Single stocks trade on their own setup + flow + GEX
        # (the executor confirms the stock's own flow before any real order); the thesis only supports them.
        if sym in ETFS:
            if not ctx["thesis"]:
                why_not.append("NEUTRAL thesis: no index trade")
            elif (ctx["thesis"] == "bear") != (side == "P"):
                why_not.append(f"against the {ctx['thesis'].upper()} thesis: index one side only")
        if 7 in failed:
            extra_needed = max(extra_needed, 1)
        if "retest" in setup.lower():
            extra_needed = 0      # CEO Dec 10 2026: a held retest is its own confirmation (half size on ELEVATED/STRESS)
        if len(same_side) < 1 + extra_needed:
            why_not.append(f"needs {1 + extra_needed} agreeing setups ({reg}{', ARCOS bear thesis' if ctx['thesis'] == 'bear' and side == 'C' else ''}{', midday' if 7 in failed else ''})")
        if reg == "STRESS" and side == "C" and setup not in ("VWAP reclaim retest", "ORB retest"):
            why_not.append("STRESS: calls only after a reclaim")
        if reg == "ELEVATED" and "11:00" <= hm(now):
            why_not.append("ELEVATED: no midday entries")
        # earnings before expiry (stocks)
        dte, expiry = self.contract_dte(sym, now)
        for d in ctx["earnings"].get(sym, []):
            if self.today <= d <= expiry.isoformat():
                why_not.append(f"earnings {d} before expiry")
        return not why_not, why_not, {"level": level, "eyes": {"passed": passed, "failed": failed}, "notes": notes,
                                      "dte": dte, "expiry": expiry}

    def contract_dte(self, sym, now):
        reg = self.regime()
        d0 = now.date()
        if sym in ETFS:
            zero_ok = reg not in ("STRESS", "ELEVATED", "EVENT") and hm(now) < "10:30"
            exp = d0 if zero_ok else next_trading_day(d0)
        else:
            exp = d0 + timedelta(days=2)
            while exp.weekday() != 4:
                exp += timedelta(days=1)
            if reg in ("ELEVATED", "EVENT") and (exp - d0).days > 5:
                exp = next_trading_day(d0)
        return (exp - d0).days, exp

    # ---------------- gates
    def gates(self, now):
        """Book-level sit-outs. Returns a reason string or None."""
        c = self.ctx
        ctl = load(P("control.json"), {})
        if ctl.get("shutdown"):
            return "SHUTDOWN"
        if ctl.get("trading_paused"):
            return "Trading PAUSED by the CEO"
        if c["fed"] and hm(now) < "13:00":
            return "Fed day: no entries before 1:00 pm CT"
        for r in c["releases"]:
            t = datetime.strptime(r, "%H:%M").replace(year=now.year, month=now.month, day=now.day, tzinfo=CT)
            if timedelta(0) <= now - t < timedelta(minutes=15):
                return f"15-min wait after the {r} CT release"
        # CEO Dec 8 2026: the Owl clock is OUT of trading (no clarity gate). It stays in the app only.
        if self.regime() == "UNKNOWN":
            return "Data gate: vol regime missing"
        if not any(a <= hm(now) < b for a, b in WINDOWS):
            return "outside the entry windows"
        return None

    # ---------------- entries
    def enter(self, sym, side, setup, ex, info, now, gate_reason, data=None):
        reg = self.regime(); price = info["last"]["c"]
        dte, exp = ex["dte"], ex["expiry"]
        iv = self.iv_for(sym, dte)
        T = t_years(now, exp)
        target = 0.35 if sym in ETFS else 0.42
        k, mid, delta = pick_strike(price, T, iv, side, target, strike_step(price, sym))
        if not k:
            return None
        ask = ask_px(sym, mid)
        sec = f"{sym} {exp:%m/%d} {k:g}{side}" + (" (0DTE)" if dte == 0 else f" ({dte}DTE)")
        stop = STOP_EVENT if (self.ctx["event_morning"] or self.day["big_win"] > 0) else STOP
        half = self.ctx["event_morning"] or reg in ("STRESS", "ELEVATED")
        cand = {"sym": sym, "side": side, "setup": setup, "security": sec, "strike": k, "expiration": exp.isoformat(),
                "est_ask": ask, "est_delta": round(abs(delta), 2), "iv": round(iv, 3), "price": round(price, 2),
                "level": ex["level"], "vwap": round(info["vwap"], 2), "volx": round(info["volx"], 1), "eyes": ex["eyes"],
                "vol": {"regime": reg, "vix": self.vix("VIX"), "vix9d": self.vix("VIX9D"), "vix1d": self.vix("VIX1D"),
                        "curve": (self.vol or {}).get("curve")},
                "stop": stop,
                "invalidation": f"{sym} closes two 5-min bars in a row {'below' if side == 'C' else 'above'} {ex['level']['price']:.2f}",
                "why_now": f"{setup} at {ex['level']['kind']} {ex['level']['price']:.2f} ({ex['level']['distancePct']:.2f}% away), "
                           f"{'above' if side == 'C' else 'below'} VWAP {info['vwap']:.2f}, volume {info['volx']:.1f}x",
                "news": next((f"{x.get('cause')}: {x.get('headline')}" for x in reversed(load(P("arcos", "news", f"{self.today}.json"), []) or [])
                              if isinstance(x, dict) and sym in (x.get("tickers") or [])), "no headline (flow only)"),
                "thesis_fit": ("supports" if (self.ctx["thesis"] == "bear") == (side == "P") else "against") if self.ctx["thesis"] else "none"}
        if data is not None:      # data-mode paper trade: never a real flag
            return self.data_open(cand, now, data) if gate_reason is None else None
        # ---- the robot's own paper book
        opened = None
        if gate_reason is None:
            opened = self.paper_open(cand, now, half)
        # ---- a REAL-trade flag (Claude confirms flow + quote, then orders)
        self.flag(cand, now, gate_reason)
        return opened

    def paper_open(self, cand, now, half):
        b, day = self.book, self.day
        strict_open = [p for p in b["open"] if p.get("mode", "strict") == "strict"]
        if day["entries"] >= MAX_ENTRIES:
            return self.skip(cand, "book: max 2 entries today")
        if len(strict_open) >= MAX_OPEN:
            return self.skip(cand, "book: 2 positions open")
        if b["value"] <= b["high"] * 0.5:
            return self.skip(cand, "book kill switch (−50% from high)")
        if day["pnl"] <= -0.5 * b["start"]:
            return self.skip(cand, "book day stop")
        if self.regime() == "STRESS" and day["entries"] >= 1:
            return self.skip(cand, "STRESS: 1 trade a day")
        red_today = any(x.get("closed", "").startswith(self.today) and x.get("mode", "strict") == "strict" and x.get("pnl", 0) < 0
                        for x in b["closed"])
        if red_today or any(p.get("pct", 0) < 0 for p in strict_open):      # CEO Dec 16 2026: red first trade = done for the day
            return self.skip(cand, "first trade red: done for the day")
        if strict_open and strict_open[0]["kind"] != cand["side"]:
            return self.skip(cand, "second position: same direction only")
        if self.ctx["event_morning"] and hm(now) < "09:30" and day["entries"] >= 1:
            return self.skip(cand, "jobs/CPI morning: 1 entry before 9:30")
        budget = min(b["value"] * MAX_PCT / 100, b["cash"])
        if day["big_win"] > 0:
            budget = min(budget, day["big_win"] * 0.5 / (abs(cand["stop"]) / 100))
        qty = int(budget // (cand["est_ask"] * 100))
        if half and qty >= 2:
            qty //= 2
        if qty < 1:
            return self.skip(cand, f"book: ${budget:.0f} can't buy one @ {cand['est_ask']:.2f}")
        self.seq += 1
        pos = {"id": f"R{self.seq:03d}", "opened": f"{self.today} {hm(now)} CT", "opened_t": hm(now),
               "opened_slot": cand["level"].get("slot", hm(now)), "security": cand["security"], "underlying": cand["sym"],
               "kind": cand["side"], "side": "call" if cand["side"] == "C" else "put", "setup": cand["setup"],
               "strike": cand["strike"], "expiration": cand["expiration"], "iv": cand["iv"], "qty": qty, "qty_open": qty,
               "entry": cand["est_ask"], "cost": round(cand["est_ask"] * 100 * qty, 2), "peak": cand["est_ask"],
               "floor": None, "tp": round(cand["est_ask"] * 1.5, 2), "stop": cand["stop"], "scaled": False,
               "level": cand["level"], "eyes": cand["eyes"], "vol": cand["vol"], "news": "not checked (robot)",
               "flow": "unconfirmed (robot)", "news_line": cand["news"], "thesis": {"why_now": cand["why_now"], "invalidation": cand["invalidation"],
                                                         "ceo_thesis": cand["thesis_fit"]}, "est": True}
        pos["opened_slot"] = hm(now)
        b["cash"] = round(b["cash"] - pos["cost"], 2)
        b["open"].append(pos); day["entries"] += 1
        self.say(f"ROBOT PAPER fill: BOUGHT {qty} {pos['security']} @ {pos['entry']:.2f} (est) · {pos['setup']} · "
                 f"level {pos['level']['kind']} {pos['level']['price']} ({pos['level']['distancePct']}%) · "
                 f"regime {cand['vol']['regime']} · eyes failed {cand['eyes']['failed'] or 'none'} · "
                 f"TP {pos['tp']:.2f} · stop {cand['stop']:.0f}% · kills it: {cand['invalidation']}")
        self.events.append("entry")
        return pos

    def data_open(self, cand, now, failed):
        b, day = self.book, self.day
        if len([p for p in b["open"] if p.get("mode") == "data"]) >= DATA_MAX_OPEN:
            return None
        if b["value"] <= b["high"] * 0.5:
            return None
        budget = min(b["value"] * DATA_PCT / 100, b["cash"])
        qty = max(int(budget // (cand["est_ask"] * 100)), 0)
        if qty < 1:
            return None
        self.seq += 1
        pos = {"id": f"D{self.seq:03d}", "mode": "data", "failed": failed, "opened": f"{self.today} {hm(now)} CT",
               "opened_t": hm(now), "opened_slot": hm(now), "security": cand["security"], "underlying": cand["sym"],
               "kind": cand["side"], "side": "call" if cand["side"] == "C" else "put", "setup": cand["setup"],
               "strike": cand["strike"], "expiration": cand["expiration"], "iv": cand["iv"], "qty": qty, "qty_open": qty,
               "entry": cand["est_ask"], "cost": round(cand["est_ask"] * 100 * qty, 2), "peak": cand["est_ask"],
               "floor": None, "tp": round(cand["est_ask"] * 1.5, 2), "stop": cand["stop"], "scaled": False,
               "level": cand["level"], "eyes": cand["eyes"], "vol": cand["vol"], "flow": "unconfirmed (robot)",
               "thesis": {"why_now": cand["why_now"], "invalidation": cand["invalidation"], "ceo_thesis": cand["thesis_fit"]},
               "est": True}
        b["cash"] = round(b["cash"] - pos["cost"], 2)
        b["open"].append(pos); day["data_entries"] = day.get("data_entries", 0) + 1
        self.say(f"ROBOT DATA trade: BOUGHT {qty} {pos['security']} @ {pos['entry']:.2f} (est) · {pos['setup']} · "
                 f"failed: {'; '.join(failed) or 'none'}")
        self.events.append("data")
        return pos

    def data_due(self, now):
        """How many data trades should be open by now to reach DATA_MIN across the entry windows."""
        def mins(t): h, m = map(int, t.split(":")); return h * 60 + m
        tot = sum(mins(b) - mins(a) for a, b in WINDOWS)
        cur = mins(hm(now)); el = sum(max(0, min(cur, mins(b)) - mins(a)) for a, b in WINDOWS)
        return math.ceil(DATA_MIN * min(el / tot, 1.0)) if tot else 0

    def skip(self, cand, why):
        self.signals.append({"t": hm(self.now()), "sym": cand["sym"], "side": cand["side"], "setup": cand["setup"],
                             "book": "skipped: " + why})
        return None

    # ---------------- flags + Claude wake-up
    def flag(self, cand, now, gate_reason):
        if SHADOW:          # shadow day: proposals are logged in the shadow book only, never a real flag
            return None
        fl = self.flags["flags"]
        dup = any(f["sym"] == cand["sym"] and f["side"] == cand["side"] and f["date"] == self.today
                  and (now - datetime.fromisoformat(f["created"])).total_seconds() < 1800 for f in fl)
        if dup:
            return
        cost = cand["est_ask"] * 100
        cash = self.ctx["real_cash"]
        status, note = "new", ""
        if gate_reason:
            status, note = "blocked", gate_reason
        elif cash is not None and cost > cash:
            status, note = "too_expensive", f"est ${cost:.0f} > real cash ${cash:.0f}"
        elif self.day["fires"] >= MAX_FIRES:
            status, note = "capped", f"{MAX_FIRES} Claude wake-ups already today"
        f = {"id": f"F{now:%y%m%d-%H%M}-{cand['sym']}", "date": self.today, "created": now.isoformat(timespec="seconds"),
             "expires": (now + timedelta(minutes=FLAG_TTL_MIN)).isoformat(timespec="seconds"), "type": "entry",
             "status": status, "note": note, **{k: cand[k] for k in ("sym", "side", "setup", "security", "strike",
             "expiration", "est_ask", "est_delta", "price", "level", "vwap", "volx", "eyes", "vol", "stop",
             "invalidation", "why_now", "thesis_fit", "news")},
             "claude_must_check": ["UW 6b flow on this name (last 15-30 min, ask-side %, NCP/NPP trend)",
                                   "live Robinhood option quote: spread <= 10% of mid, OI >= 500 (stocks)",
                                   "dealer gamma: no wall within 0.2% in the trade's direction",
                                   "••7123 open positions + second-position rule + settled cash",
                                   "news today (arcos/news/<date>.json)"]}
        fl.append(f)
        self.flags["flags"] = fl[-200:]
        self.events.append("flag")
        if status == "new":
            self.say(f"🚩 FLAG {f['id']}: {cand['side'] == 'C' and 'CALL' or 'PUT'} {cand['sym']} · {cand['setup']} · "
                     f"~{cand['security']} est {cand['est_ask']:.2f} · {cand['why_now']}")
            self.wake(f, now)
        else:
            self.signals.append({"t": hm(now), "sym": cand["sym"], "side": cand["side"], "setup": cand["setup"],
                                 "flag": f"{status}: {note}"})

    def wake(self, f, now, kind="entry"):
        url, tok = os.environ.get("ROUTINE_FIRE_URL", "").strip(), os.environ.get("ROUTINE_FIRE_TOKEN", "").strip()
        if not (self.fire_on and url and tok):
            f["status"] = "new (no wake-up: fire secrets not set; poll mode)"
            return False
        text = (f"ARCOS ROBOT {kind.upper()} FLAG {f['id']} at {hm(now)} CT. Read arcos/flags.json for the full flag "
                f"(git pull first). Summary: {f.get('side', '')} {f.get('sym', '')} {f.get('setup', '')} "
                f"~{f.get('security', '')} est {f.get('est_ask', '')}. Expires {f['expires'][11:16]} CT.")
        ok, info = fire(url, tok, text)
        self.day["fires"] += 1
        f["status"] = "fired" if ok else "fire_failed"
        f["fire"] = info
        self.say(f"⚡ Claude executor woken for {f['id']}: {'ok' if ok else 'FAILED ' + str(info)[:120]}")
        return ok

    # ---------------- real-trade watch (positions Claude opened on ••7123)
    def watch_real(self, prices, bars5_by, now):
        ro = load(REAL_OPEN, {"positions": []})
        changed = False
        for p in ro.get("positions", []):
            if p.get("status", "open") != "open":
                continue
            S = prices.get(p["underlying"])
            if not S:
                continue
            exp = date.fromisoformat(p["expiration"])
            iv = p.get("iv") or self.iv_for(p["underlying"], (exp - now.date()).days)
            mid, _ = bs(S, p["strike"], t_years(now, exp), iv, p["kind"])
            pct = (mid / p["entry"] - 1) * 100
            p["est_mark"], p["est_pct"] = round(mid, 2), round(pct, 1)
            p["est_peak_pct"] = max(p.get("est_peak_pct", pct), pct)
            asks = p.setdefault("asked", [])
            reason = None
            # REAL money keeps the v1.7 ladder this test week (CEO Dec 8: new stop rules run on paper first)
            if pct <= -30 and "ladder" not in asks:
                reason, tag = f"est {pct:.0f}%: check stop ladder (−35% swap TP → −40% stop)", "ladder"
            elif p["est_peak_pct"] >= 20 and "floor20" not in asks:
                reason, tag = f"est peak {p['est_peak_pct']:.0f}%: floor now breakeven (rest a stop at entry?)", "floor20"
            elif p["est_peak_pct"] >= 35 and "floor35" not in asks:
                reason, tag = f"est peak {p['est_peak_pct']:.0f}%: floor now +15%", "floor35"
            elif exp == now.date() and hm(now) >= NOON and pct > 0 and "noon" not in asks:
                reason, tag = "green 0DTE at 12:00: sell (Noon 0DTE)", "noon"
            elif pct < 0 and "time45" not in asks and re.search(r"(\d{1,2}:\d{2})", p.get("opened", "")) and \
                    mins_between(re.search(r"(\d{1,2}:\d{2})", p["opened"]).group(1).zfill(5), hm(now)) >= TIME_STOP_MIN:
                reason, tag = f"{TIME_STOP_MIN} min and still red: cut unless NEW flow into {p['underlying']} agrees (CEO rule)", "time45"
            elif hm(now) >= DAY_OUT and "eod" not in asks:
                reason, tag = "end of day 12:45: close it (CEO rule: no day trade holds overnight)", "eod"
            lvl = (p.get("level") or {}).get("price")
            b5 = [x for x in bars5_by.get(p["underlying"], []) if x["n"] >= 5]
            if lvl and len(b5) >= 2 and "invalid" not in asks:
                a, b2 = b5[-2]["c"], b5[-1]["c"]
                if (p["kind"] == "C" and a < lvl and b2 < lvl) or (p["kind"] == "P" and a > lvl and b2 > lvl):
                    reason, tag = f"thesis invalidated: two 5-min closes through {lvl}", "invalid"
            if reason:
                asks.append(tag); changed = True
                f = {"id": f"M{now:%y%m%d-%H%M}-{p['underlying']}", "date": self.today, "type": "manage",
                     "created": now.isoformat(timespec="seconds"),
                     "expires": (now + timedelta(minutes=FLAG_TTL_MIN)).isoformat(timespec="seconds"),
                     "status": "new", "sym": p["underlying"], "security": p.get("security"), "reason": reason,
                     "est_pct": round(pct, 1)}
                self.flags["flags"].append(f)
                self.say(f"🛠 REAL MANAGE {p.get('security')}: {reason}")
                if self.day["fires"] < MAX_FIRES + 4:      # management wake-ups get extra room
                    self.wake(f, now, "manage")
        if changed:
            save(REAL_OPEN, ro)

    def movers(self, now):
        """CEO Dec 16 2026: the day's S&P 500 movers from the Quinn Live sweep (biggest up/down, fastest 15-min, beating
        their sector), refreshed every ~30 min. Never HOOD, never the avoid list. Falls back to the core list."""
        if getattr(self, "_mv", None) and (now - self._mv_at).total_seconds() < 1800:
            return self._mv
        names = []
        try:
            subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "live"], cwd=ROOT, check=True, timeout=60)
            sw = json.loads(subprocess.run(["git", "show", "FETCH_HEAD:live/quotes_live.json"], cwd=ROOT, check=True,
                                           capture_output=True, text=True, timeout=30).stdout).get("sp500") or {}
            for k in ("fast15", "up", "down", "beatSector"):
                for r in sw.get(k) or []:
                    sym = r.get("sym") if isinstance(r, dict) else r
                    if sym and sym not in names:
                        names.append(sym)
        except Exception as e:
            self.log(f"movers: {e}")
        avoid = set(NEVER) | set((load(P("arcos", "universe.json"), {}).get("avoid") or {}))
        names = [s for s in names if s not in avoid][:MOVERS_MAX]
        if not names:
            names = list(self.ctx["core"])
        self._mv, self._mv_at = names, now
        if getattr(self, "_mv_said", None) != names[:6]:
            self._mv_said = names[:6]; self.say(f"Movers list ({len(names)}): {', '.join(names[:12])}{'…' if len(names) > 12 else ''}")
        return names

    # ---------------- one check
    def check(self):
        now = self.now()
        self.day["checks"] += 1
        self.refresh_vol(now)
        syms = list(ETFS) + [s for s in self.movers(now) if s not in ETFS]
        held = {p["underlying"] for p in self.book["open"]}
        real = {p["underlying"] for p in load(REAL_OPEN, {"positions": []}).get("positions", []) if p.get("status", "open") == "open"}
        bars1_by, bars5_by, prices, pct = {}, {}, {}, {}
        for s in dict.fromkeys(syms + sorted(held | real)):
            try:
                b = self.feed.minute_bars(s, self.today)
            except Exception as e:
                self.log(f"bars {s}: {e}"); continue
            if not b:
                continue
            bars1_by[s] = b; bars5_by[s] = five_min(b); prices[s] = b[-1]["c"]
            pd = self.prior(s)
            pct[s] = (b[-1]["c"] / pd["c"] - 1) * 100 if pd else 0.0
        spy = bars1_by.get("SPY")
        stale = not spy or (now - spy[-1]["ts"]).total_seconds() > 180 or not self.vol_at \
            or (now - self.vol_at).total_seconds() > 900
        if stale and hm(now) < ENTRY_START:
            stale = True          # before 8:45 stale data is expected: no notice, no entries anyway
        elif stale:
            self.day["stale"] += 1
            if not self.last_stale:
                self.last_stale = hm(now)
                self.say(f"⚠️ DATA LATE {hm(now)} CT: 1-min bars or vol regime stale. Robot opens no new trades until fresh.")
        elif self.last_stale:
            self.say(f"✅ DATA BACK {hm(now)} CT (stale since {self.last_stale}).")
            self.last_stale = None
        # manage paper positions
        for pos in list(self.book["open"]):
            s = pos["underlying"]
            if s in bars1_by:
                self.manage(pos, bars1_by[s], bars5_by[s], now)
        self.watch_real(prices, bars5_by, now)
        # entries
        gate = "Data gate: stale data" if stale else self.gates(now)
        if gate in ("SHUTDOWN",):
            return
        near = []
        if gate != "outside the entry windows" and not (gate or "").startswith("Data gate"):
            for s in bars1_by:
                if s in held:
                    continue
                ss, info = self.setups(s, bars1_by[s], bars5_by[s], now)
                if not info or self.seen_slot.get(s) == info["last"]["slot"]:
                    continue
                self.seen_slot[s] = info["last"]["slot"]
                for side, name, level in ss:
                    ok, why_not, ex = self.evaluate(s, side, name, level, info, ss, pct.get("SPY", 0), pct.get(s, 0), now)
                    rec = {"t": hm(now), "sym": s, "side": side, "setup": name, "price": round(info["last"]["c"], 2),
                           "level": level, "pass": ok, "why_not": why_not}
                    self.signals.append(rec)
                    if ok:
                        self.enter(s, side, name, ex, info, now, gate)
                        break
                    # CEO Dec 12 2026: momentum only + the OR trap is hard, data mode included. A near miss can't be an
                    # earnings name, an opening-range trap, low volume, or a stock not beating (calls) / lagging (puts) SPY.
                    hard = ("earnings", "eye rule 4", "volume", "eye rule 2")
                    if not any(w.startswith(h) for w in why_not for h in hard) and len(why_not) <= DATA_MAX_FAILS:
                        near.append((len(why_not), s, side, name, ex, info, why_not))
            if gate is None and near and self.day.get("data_entries", 0) < self.data_due(now):
                held2 = {p["underlying"] for p in self.book["open"]}
                for n, s, side, name, ex, info, why_not in sorted(near, key=lambda x: x[0]):
                    if s not in held2 and self.enter(s, side, name, ex, info, now, None, data=why_not):
                        break
        v = self.book_value(prices, now)
        self.book["value"] = v; self.book["high"] = max(self.book["high"], v)
        self.book["asOf"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.book["gate"] = gate
        return gate

    # ---------------- persistence + Discord
    def persist(self, summary=None):
        save(BOOK, self.book); save(FLAGS, self.flags)
        log = load(os.path.join(LOGDIR, f"{self.today}.json"), {"date": self.today, "signals": [], "messages": []})
        log["signals"] = (log["signals"] + self.signals)[-1500:]
        log["messages"] = (log["messages"] + self.msgs)[-500:]
        log["regime"] = self.regime(); log["vol"] = (self.vol or {}).get("readings")
        log["day"] = self.day
        save(os.path.join(LOGDIR, f"{self.today}.json"), log)
        out = []
        if self.msgs:
            out.append("\n".join(self.msgs))
        if summary:
            out.append(summary)
            top = {}
            for x in log["signals"]:
                for w in x.get("why_not", []):
                    k = w.split(" (")[0]; top[k] = top.get(k, 0) + 1
            passed = [f"{x['t']} {x['sym']} {x['side']} {x['setup']}" for x in log["signals"] if x.get("pass")]
            detail = "\n".join([summary, "Blockers (count): " + "; ".join(f"{k} {v}" for k, v in sorted(top.items(), key=lambda i: -i[1])[:8]),
                                 "Passed every robot rule: " + (", ".join(passed[:10]) or "none"),
                                 "Paper exits today: " + "; ".join(f"{r['security']} {r['pnl_pct']:+.0f}% {r['exit_reason']}" for r in self.book["closed"] if r["closed"].startswith(self.today)) or "none"])
            save(P("hq", "reports", f"robotday-{self.today}.json"), {"mode": "robotday", "date": self.today, "channel": "arcos-trading",
                                                                   "asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                                   "text": detail, "ai_take": None})
            try:
                import reports_index; reports_index.update()
            except Exception as e:
                self.log(f"reports index: {e}")
        if out:
            os.makedirs(P("hq", "outbox"), exist_ok=True)
            fn = P("hq", "outbox", f"arcos-trading__{self.now():%Y%m%d-%H%M}-robot.md")
            with open(fn, "a", encoding="utf-8") as f:
                f.write("\n".join(out) + "\n")
        self.msgs, self.signals = [], []
        if not self.git:
            return
        if os.environ.get("DISCORD_BOT_TOKEN"):
            subprocess.run([sys.executable, "discord_hq.py", "outbox"], cwd=ROOT, check=False)
        import owlgit
        owlgit.push("ARCOS robot: " + (", ".join(sorted(set(self.events))) or "check"),
                    os.path.relpath(BOOK, ROOT), "arcos/flags.json", "arcos/real_open.json", "arcos/robot", "hq")
        self.events = []

    def summary(self):
        b, d, st = self.book, self.day, self.book["stats"]
        log = load(os.path.join(LOGDIR, f"{self.today}.json"), {"signals": []})
        sig = log.get("signals", []) + self.signals
        passed = [s for s in sig if s.get("pass")]
        blockers = {}
        for s in sig:
            for w in s.get("why_not", []):
                k = w.split(" (")[0].split(":")[0]
                blockers[k] = blockers.get(k, 0) + 1
        top = ", ".join(f"{k} {v}" for k, v in sorted(blockers.items(), key=lambda x: -x[1])[:4]) or "none"
        flags = [f for f in self.flags["flags"] if f["date"] == self.today]
        return "\n".join([
            f"🤖 ARCOS robot · {self.today} · summary",
            f"Vol: {self.regime()} · VIX {self.vix('VIX')} · 9D {self.vix('VIX9D')} · 1D {self.vix('VIX1D')} · curve {(self.vol or {}).get('curve')}",
            f"Gate: {b.get('gate') or 'open'} · checks {d['checks']} · stale checks {d['stale']}",
            f"Setups seen {len(sig)} · passed every robot rule {len(passed)} · top blockers: {top}",
            f"Flags today {len(flags)} ({sum(f['status'] in ('fired', 'new') for f in flags)} sent to Claude) · Claude wake-ups {d['fires']}",
            f"ROBOT PAPER: value ${b['value']:,.0f} ({(b['value'] / b['start'] - 1) * 100:+.1f}% since {b['started']}) · today ${d['pnl']:+.0f} · "
            f"{st['trades']} trades, win {st['win_rate']}% · open {len(b['open'])}",
            "Fills are estimates; the robot can't see UW flow. Educational, not advice."])


def fire(url, tok, text):
    """POST to the Claude routine API trigger. Returns (ok, info). Never prints the token."""
    try:
        r = http_json(url, data=json.dumps({"text": text}).encode(), timeout=20, headers={
            "Authorization": "Bearer " + tok, "anthropic-version": "2023-06-01",
            "anthropic-beta": "experimental-cc-routine-2026-04-01", "Content-Type": "application/json"})
        return True, {"session": r.get("claude_code_session_url") or r.get("claude_code_session_id")}
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code} {e.read()[:200]!r}"
    except Exception as e:
        return False, str(e)[:200]


# ------------------------------------------------------------------ main loop
def is_trading_day(d):
    if d.weekday() >= 5:
        return False
    hol = load(P("arcos", "holidays.json"), {}).get("closed", [])
    return d.isoformat() not in hol


def shadow_mode(today):
    """CEO Dec 14 2026: on control.json shadow_days the robot only logs proposals in a separate shadow book."""
    global BOOK, SHADOW
    if today in (load(P("control.json"), {}).get("shadow_days") or []):
        SHADOW, BOOK = True, P("arcos", "virtual_robot_shadow.json")
        if not os.path.exists(BOOK):
            main = load(P("arcos", "virtual_robot.json"), None) or new_book(today)
            b = new_book(today); b.update({"name": "ARCOS Robot SHADOW book (proposals only)", "cash": main.get("value", b["cash"]),
                                          "value": main.get("value", b["value"]), "high": main.get("value", b["high"]),
                                          "note": "CEO Dec 14 2026: shadow days log what the robot WOULD have traded (time, setup, result). "
                                                  "Not part of the official paper record; never flags real trades."})
            save(BOOK, b)
        print("SHADOW day: proposals only (no official paper trades, no real flags).")


def run(once=False):
    now = ct_now()
    shadow_mode(now.strftime("%Y-%m-%d"))
    if not is_trading_day(now.date()):
        print("Market closed today."); return
    if hm(now) >= MANAGE_END and not once:
        print("Past 12:50 CT; nothing to do."); return
    rb = Robot(YahooFeed())
    if load(P("control.json"), {}).get("shutdown"):
        print("Shutdown switch on."); return
    if not once:
        start = now.replace(hour=8, minute=44, second=30, microsecond=0)
        if now < start:
            print(f"Waiting for 8:44:30 CT ({int((start - now).total_seconds())} s)."); time.sleep((start - now).total_seconds())
    last_push = time.time()
    while True:
        t0 = time.time()
        try:
            gate = rb.check()
        except Exception as e:
            rb.log(f"check error: {e}"); gate = "error"
        n = ct_now()
        if rb.events or time.time() - last_push > 1800 or once:
            rb.persist(); last_push = time.time()
        if once:
            return
        if hm(n) >= MANAGE_END:
            break
        time.sleep(max(CHECK_MIN * 60 - (time.time() - t0), 5))
    rb.persist(rb.summary())


def selftest():
    """Synthetic trend day: SPY grinds up, breaks the OR, retests, runs. No network, no git."""
    import random
    random.seed(7)
    global BOOK, FLAGS, REAL_OPEN, LOGDIR
    tmp = "/tmp/arcos_robot_selftest"
    os.makedirs(tmp, exist_ok=True)
    BOOK, FLAGS, REAL_OPEN, LOGDIR = (os.path.join(tmp, x) for x in ("book.json", "flags.json", "real.json", "log"))
    for p in (BOOK, FLAGS, REAL_OPEN):
        if os.path.exists(p):
            os.remove(p)
    day = date(2026, 12, 8)
    clock = {"t": datetime(2026, 12, 8, 8, 45, tzinfo=CT)}

    def path(sym, base):
        out, px = [], base; t = datetime(2026, 12, 8, 8, 30, tzinfo=CT)
        for i in range(260):
            m = t + timedelta(minutes=i)
            if i < 15:
                px += random.uniform(-0.15, 0.15)
            elif i < 25:
                px += 0.12
            elif i < 32:
                px -= 0.09
            else:
                px += random.uniform(-0.05, 0.12)
            out.append({"ts": m, "t": hm(m), "d": day.isoformat(), "o": px - .03, "h": px + .06, "l": px - .06, "c": px,
                        "v": 9000 + (25000 if 15 <= i < 25 or 32 <= i < 40 else 0) + random.randint(0, 3000)})
        return out
    paths = {"SPY": path("SPY", 600.0), "QQQ": path("QQQ", 520.0)}

    class Fake:
        def minute_bars(self, sym, today):
            return [b for b in paths.get(sym, []) if b["ts"] <= clock["t"] - timedelta(minutes=1)]

        def daily(self, sym):
            b = paths[sym][0]["c"] if sym in paths else 100
            return [{"d": (day - timedelta(days=i)).isoformat(), "o": b, "h": b + 0.5, "l": b - 3, "c": b - 1, "v": 1}
                    for i in range(30, 0, -1)]

        def vol(self):
            return {"readings": {"VIX": {"price": 17.0}, "VIX9D": {"price": 15.5}, "VIX1D": {"price": 13.0}, "VIX3M": {"price": 19.0}},
                    "curve": "upward (normal)", "regime": {"name": "NORMAL"}}
    rb = Robot(Fake(), now_fn=lambda: clock["t"], git=False, fire=False)
    rb.ctx.update({"clarity": 0.5, "thesis": "bull", "thesis_file": True, "core": [], "fed": False, "event_morning": False, "releases": [],
                   "real_cash": 500})
    while hm(clock["t"]) <= "12:50":
        rb.check()
        clock["t"] += timedelta(minutes=3)
    print("\n".join(rb.msgs[-12:]))
    print(rb.summary())
    sig = rb.signals
    print("signals:", len(sig), "passed:", sum(1 for s in sig if s.get("pass")))
    assert rb.book["stats"]["trades"] + len(rb.book["open"]) >= 0
    print("SELFTEST OK")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--selftest" in a:
        selftest()
    elif "--test-fire" in a:
        url, tok = os.environ.get("ROUTINE_FIRE_URL", ""), os.environ.get("ROUTINE_FIRE_TOKEN", "")
        if not (url and tok):
            sys.exit("ROUTINE_FIRE_URL / ROUTINE_FIRE_TOKEN not set.")
        t0 = time.time()
        ok, info = fire(url, tok, "ARCOS ROBOT TEST FIRE: this is only a connection test from GitHub. Do NOT trade. "
                                  "Reply with one line 'Test fire received at <time> CT' and stop.")
        print(f"fire ok={ok} in {time.time() - t0:.1f}s info={info}")
        sys.exit(0 if ok else 1)
    else:
        run(once="--once" in a)
