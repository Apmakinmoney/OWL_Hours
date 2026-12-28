"""ARCOS Scalp book (4.9.7, CEO Dec 2 2026): fast momentum paper trades on SPY and QQQ, 8:45-9:30 CT, every minute.

PAPER ONLY. Never places orders. Separate $500 book (arcos/virtual_scalp.json) so the strict and explore records stay clean.
"Let's go for frequency so you can get in and out using that momentum from about 8:45 all the way to 9:30."

How it trades (rules v1.4 where they apply):
  Data      Yahoo 1-minute bars for SPY and QQQ (free), VIX1D for implied vol. Analysis starts at the 8:30 open.
  Entry     8:45-9:30 CT, on a completed 1-min bar, CALL when: close above VWAP, above the 8:30-8:45 opening-range high,
            higher than 3 bars ago, and bar volume >= 1.2x the prior 10-bar average. PUT = the mirror.
  Contract  0DTE, delta ~0.35 (drops to 0.30/0.25/0.20 only if 25% of the book can't buy one contract).
  Size      max 25% of book value per trade; max 2 open (one per symbol); max 30 entries a day; 2-minute cooldown per symbol.
  2nd trade If the open trade is losing, the 2nd may only be the OPPOSITE direction (a hedge). If it's winning, same direction only.
  Exits     +50% take profit (half with 2+ contracts, the rest trail) / -40% stop (v1.5 ladder; -20% on jobs/CPI mornings) /
            floors (v1.7): +20% -> breakeven, +35% -> +15%; runners floor +35%, cap +100% /
            thesis exit after TWO 1-min closes back through VWAP / everything closed at 9:30 CT.
  Kill      book -50% from its high stops new entries. control.json shutdown or trading_paused = no new entries.

FILLS ARE ESTIMATES (marked "est": true): there is no free real-time option quote, so each contract is priced with
Black-Scholes from the live underlying (IV = VIX1D, QQQ x1.25), buying at model mid + half the spread + fee and
selling at mid - half spread - fee (same cost model as the Quant lab engine). Cash settlement is ignored (this tests the
signal, not a cash account).

Usage: python scalp_job.py            (waits for 8:45 CT, runs to 9:30, commits via .github/push.sh)
       python scalp_job.py --selftest (synthetic market, no network, no git)
"""
import json, math, os, random, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(ROOT, "arcos", "virtual_scalp.json")
CT = ZoneInfo("America/Chicago")
SYMS = ("SPY", "QQQ")
OPEN, START, END, CLOSE = "08:30", "08:45", "09:30", "15:00"
# CEO Dec 8 2026: retest entries only + level-based stops (two 5-min closes back through the level); the option %
# stop is only the -50% kill line (jobs/CPI mornings keep -20%). Trades against ARCOS's daily thesis go half size.
TP, STOP, TRAIL_AT, TRAIL_FLOOR = 50.0, -35.0, 20.0, 0.0   # CEO Dec 12 2026: -35% option stop + the level stop
# v1.7 profit management (CEO Dec 3 2026): floors +20%->breakeven, +35%->+15%, TP +50%;
# after the first sale (2+ contracts) runners' floor +35%, runners capped at +100%; exits fill at the level minus $0.05.
FLOOR_STEPS = [(35.0, 15.0), (20.0, 0.0)]
RUNNER_FLOOR, RUNNER_CAP, EXIT_GIVE = 35.0, 100.0, 0.05


def floor_pct(pos, e):
    if pos.get("scaled"):
        return RUNNER_FLOOR
    for at, fl in FLOOR_STEPS:
        if pos["peak"] >= e * (1 + at / 100):
            return fl
    return None
EVENT_STOP = -20.0   # jobs/CPI mornings (CEO Dec 3 2026): -20% stop, half size
MAX_PCT, MAX_OPEN, MAX_ENTRIES, COOLDOWN_MIN = 25.0, 2, 30, 2
SPREAD = {"SPY": 0.02, "QQQ": 0.03}   # assumed bid-ask, $/share (engine)
FEE = 0.03 / 100                       # $0.03 per contract per side, in $/share
KILL_PCT = -50.0


# ------------------------------------------------------------------ pricing
def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, iv, kind):
    T = max(T, 1e-6); sd = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * iv * iv * T) / sd; d2 = d1 - sd
    if kind == "C":
        return S * ncdf(d1) - K * ncdf(d2), ncdf(d1)
    return K * ncdf(-d2) - S * ncdf(-d1), ncdf(d1) - 1


def t_years(now_ct):
    close = now_ct.replace(hour=15, minute=0, second=0, microsecond=0)
    return max((close - now_ct).total_seconds() / 60, 1) / (390 * 252)


def pick_strike(S, T, iv, kind, target):
    best = None
    for k in range(round(S) - 30, round(S) + 31):
        p, d = bs(S, k, T, iv, kind)
        if p < 0.05:
            continue
        err = abs(abs(d) - target)
        if best is None or err < best[0]:
            best = (err, k, p)
    return (best[1], best[2]) if best else (None, None)


def ask(sym, mid): return round(mid + SPREAD[sym] / 2 + FEE, 2)
def bid(sym, mid): return max(round(mid - SPREAD[sym] / 2 - FEE, 2), 0.0)


# ------------------------------------------------------------------ data
def yahoo_bars(sym, opener=urllib.request.urlopen):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=1d&interval=1m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours ARCOS scalp)"})
    res = json.loads(opener(req, timeout=15).read())["chart"]["result"][0]
    q = res["indicators"]["quote"][0]; out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        t = datetime.fromtimestamp(ts, CT)
        out.append({"t": t.strftime("%H:%M"), "o": q["open"][i] or c, "h": q["high"][i] or c, "l": q["low"][i] or c,
                    "c": c, "v": q["volume"][i] or 0})
    return out


def yahoo_price(sym, opener=urllib.request.urlopen):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=1d&interval=5m"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours ARCOS scalp)"})
    return json.loads(opener(req, timeout=15).read())["chart"]["result"][0]["meta"].get("regularMarketPrice")


# ------------------------------------------------------------------ book
def new_book():
    return {"name": "ARCOS Scalp book (paper, $500)",
            "note": "CEO Dec 2 2026: separate $500 paper book for 8:45-9:30 CT momentum scalps on SPY/QQQ, ~30 trades a day target. "
                    "Fills are ESTIMATES (Black-Scholes from live prices; no free real-time option quotes). Never real money. scalp_job.py.",
            "start": 500.0, "started": "2026-12-03", "cash": 500.0, "value": 500.0, "high": 500.0, "asOf": None,
            "lastRun": None, "open": [], "closed": [], "days": {},
            "stats": {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "pnl": 0.0, "pnl_pct": 0.0}}


def load_book():
    try:
        return json.load(open(BOOK))
    except Exception:
        return new_book()


def save_book(b):
    with open(BOOK, "w") as f:
        json.dump(b, f, indent=1, ensure_ascii=False)


def control():
    try:
        return json.load(open(os.path.join(ROOT, "control.json")))
    except Exception:
        return {}


# ------------------------------------------------------------------ engine
class Scalper:
    def __init__(self, book, today, log=print, event=False):
        self.b, self.today, self.log = book, today, log
        self.event = event
        self.stop = EVENT_STOP if event else STOP
        self.entries = book["days"].get(today, {}).get("entries", 0)
        self.last_exit = {}
        self.seq = len(book["closed"]) + len(book["open"])
        self.brk = {}             # sym -> {"kind", "lvl", "t"} first break of the OR (recorded, never traded)
        try:
            tj = json.load(open(os.path.join(ROOT, "arcos", "thesis.json")))
            st = str(tj.get("stance", "")).upper() if tj.get("date") == today else ""
            self.thesis = "P" if "BEAR" in st else "C" if "BULL" in st else None
        except Exception:
            self.thesis = None

    # --- indicators on completed bars
    @staticmethod
    def vwap(bars):
        pv = v = 0.0
        for x in bars:
            tp = (x["h"] + x["l"] + x["c"]) / 3; pv += tp * x["v"]; v += x["v"]
        return pv / v if v else bars[-1]["c"]

    def signal(self, bars, sym="SPY"):
        """RETEST ONLY (CEO Dec 8 2026): the first momentum break of the OR is recorded, not traded. The entry is a later
        bar (within 15 min) that pulls back to the OR level, holds it and closes back on the break side of VWAP."""
        orb = [x for x in bars if OPEN <= x["t"] < START]
        if len(orb) < 10 or len(bars) < len(orb) + 4:
            return None
        orh, orl = max(x["h"] for x in orb), min(x["l"] for x in orb)
        last, vw = bars[-1], self.vwap(bars)
        prior = bars[-11:-1]; avg_v = sum(x["v"] for x in prior) / max(len(prior), 1)
        vol_ok = last["v"] >= 1.2 * avg_v if avg_v else False
        b = self.brk.get(sym)
        if b and (len(bars) - b["i"] > 15 or b.get("used")):
            b = None if not b.get("used") else b
            if b is None:
                self.brk.pop(sym, None)
        if not b:
            if last["c"] > vw and last["c"] > orh and last["c"] > bars[-4]["c"] and vol_ok:
                self.brk[sym] = {"kind": "C", "lvl": orh, "i": len(bars)}
            elif last["c"] < vw and last["c"] < orl and last["c"] < bars[-4]["c"] and vol_ok:
                self.brk[sym] = {"kind": "P", "lvl": orl, "i": len(bars)}
            return None
        if b.get("used") or len(bars) <= b["i"]:
            return None
        lvl = b["lvl"]
        if b["kind"] == "C" and last["l"] <= lvl * 1.0003 and last["c"] > lvl and last["c"] > vw:
            b["used"] = True
            return ("C", f"retest of OR high {lvl:.2f} held, above VWAP {vw:.2f}", lvl)
        if b["kind"] == "P" and last["h"] >= lvl * 0.9997 and last["c"] < lvl and last["c"] < vw:
            b["used"] = True
            return ("P", f"retest of OR low {lvl:.2f} held, below VWAP {vw:.2f}", lvl)
        return None

    def mark(self, pos, S, now, iv):
        mid, _ = bs(S, pos["strike"], t_years(now), iv, pos["kind"])
        return bid(pos["sym"], mid)

    def value(self, prices, now, ivs):
        v = self.b["cash"]
        for p in self.b["open"]:
            if p["sym"] in prices:
                v += self.mark(p, prices[p["sym"]], now, ivs[p["sym"]]) * 100 * p["qty_open"]
            else:
                v += p["entry"] * 100 * p["qty_open"]
        return round(v, 2)

    def close(self, pos, qty, px, reason, now):
        pnl = round((px - pos["entry"]) * 100 * qty, 2)
        self.b["cash"] = round(self.b["cash"] + px * 100 * qty, 2)
        pos["qty_open"] -= qty
        row = {"id": pos["id"], "security": pos["security"], "kind": pos["kind"], "qty": qty, "entry": pos["entry"],
               "exit": round(px, 2), "exit_reason": reason, "opened": pos["opened"], "closed": f"{self.today} {now:%H:%M} CT",
               "pnl": pnl, "pnl_pct": round((px / pos["entry"] - 1) * 100, 1), "why": pos["why"], "est": True}
        self.b["closed"].append(row)
        st = self.b["stats"]; st["trades"] += 1
        st["wins" if pnl > 0 else "losses"] += 1
        st["pnl"] = round(st["pnl"] + pnl, 2)
        st["win_rate"] = round(st["wins"] / st["trades"] * 100, 1)
        st["pnl_pct"] = round(st["pnl"] / self.b["start"] * 100, 2)
        d = self.b["days"].setdefault(self.today, {"entries": 0, "trades": 0, "wins": 0, "pnl": 0.0})
        d["trades"] += 1; d["wins"] += pnl > 0; d["pnl"] = round(d["pnl"] + pnl, 2)
        self.log(f"EXIT {pos['security']} x{qty} @ {px:.2f} ({row['pnl_pct']:+.1f}%) {reason}")
        if pos["qty_open"] <= 0:
            self.b["open"].remove(pos); self.last_exit[pos["sym"]] = now

    def manage(self, sym, bars, now, iv, force=False):
        S = bars[-1]["c"]; vw = self.vwap(bars)
        for pos in [p for p in self.b["open"] if p["sym"] == sym]:
            e = pos["entry"]
            hi_px = self.mark(pos, bars[-1]["h"] if pos["kind"] == "C" else bars[-1]["l"], now, iv)
            lo_px = self.mark(pos, bars[-1]["l"] if pos["kind"] == "C" else bars[-1]["h"], now, iv)
            pos["peak"] = max(pos["peak"], hi_px)
            if force:
                self.close(pos, pos["qty_open"], self.mark(pos, S, now, iv), "Time stop 9:30", now); continue
            runner = pos.get("scaled", False)
            if not runner and lo_px <= e * (1 + self.stop / 100):     # stop first if both touched (conservative)
                self.close(pos, pos["qty_open"], round(e * (1 + self.stop / 100) - 0.01, 2), f"Stop {self.stop:.0f}%", now); continue
            if not runner and hi_px >= e * (1 + TP / 100):
                q = pos["qty_open"] // 2 if pos["qty_open"] >= 2 else pos["qty_open"]
                self.close(pos, q, round(e * (1 + TP / 100), 2), "TP +50%", now)
                if pos in self.b["open"]:
                    pos["scaled"] = True
                continue
            if runner and hi_px >= e * (1 + RUNNER_CAP / 100):
                self.close(pos, pos["qty_open"], round(e * (1 + RUNNER_CAP / 100), 2), "Runner cap +100%", now); continue
            fl = floor_pct(pos, e)
            if fl is not None and lo_px <= e * (1 + fl / 100):
                px = max(round(e * (1 + fl / 100) - EXIT_GIVE, 2), 0.01)
                self.close(pos, pos["qty_open"], px, "Breakeven floor" if fl == 0 else f"Floor +{fl:.0f}%", now); continue
            # level-based stop (CEO Dec 8 2026): two completed 5-min closes back through the entry level
            lvl = pos.get("level")
            if lvl:
                c5 = {}
                for x in bars:
                    if x["t"] > pos["opened"][-8:-3]:
                        hh, mm = map(int, x["t"].split(":")); c5[(hh * 60 + mm) // 5] = x["c"]
                slots = sorted(c5)[:-1]   # drop the 5-min bar still forming
                if len(slots) >= 2:
                    a, b2 = c5[slots[-2]], c5[slots[-1]]
                    if (pos["kind"] == "C" and a < lvl and b2 < lvl) or (pos["kind"] == "P" and a > lvl and b2 > lvl):
                        self.close(pos, pos["qty_open"], self.mark(pos, S, now, iv),
                                   f"Level stop: two 5-min closes through {lvl:.2f}", now)

    def allowed_kind(self, kind, prices, now, ivs):
        if not self.b["open"]:
            return True
        first = self.b["open"][0]
        losing = self.mark(first, prices[first["sym"]], now, ivs[first["sym"]]) < first["entry"]
        return kind != first["kind"] if losing else kind == first["kind"]

    def enter(self, sym, bars, now, iv, prices, ivs, paused):
        if paused or self.entries >= MAX_ENTRIES or len(self.b["open"]) >= MAX_OPEN:
            return
        if any(p["sym"] == sym for p in self.b["open"]):
            return
        le = self.last_exit.get(sym)
        if le and (now - le) < timedelta(minutes=COOLDOWN_MIN):
            return
        if self.b["value"] <= self.b["high"] * (1 + KILL_PCT / 100):
            return
        sig = self.signal(bars, sym)
        if not sig:
            return
        kind, why, lvl = sig
        # CEO Dec 16 2026: one side only. NEUTRAL thesis = no edge, no trade; never against the thesis; red trade = done today.
        if self.thesis is None:
            self.log(f"skip {sym} {kind}: NEUTRAL thesis, no edge"); return
        if kind != self.thesis:
            self.log(f"skip {sym} {kind}: against the thesis (one side only)"); return
        if any(x.get("closed", "").startswith(self.today) and x.get("pnl", 0) < 0 for x in self.b["closed"]):
            self.log(f"skip {sym} {kind}: red trade today, done for the day"); return
        if not self.allowed_kind(kind, prices, now, ivs):
            return
        S, T = bars[-1]["c"], t_years(now)
        against = self.thesis is not None and kind != self.thesis
        budget = self.b["value"] * MAX_PCT / 100 * (0.5 if (self.event or against) else 1)
        for target in (0.35, 0.30, 0.25, 0.20):
            K, mid = pick_strike(S, T, iv, kind, target)
            if K is None:
                continue
            px = ask(sym, mid); qty = int(min(budget, self.b["cash"]) // (px * 100))
            if qty >= 1:
                break
        else:
            # CEO Dec 10 2026 (same as the real executor): if 25% can't buy one, ONE contract that cash can cover
            K, mid = pick_strike(S, T, iv, kind, 0.30)
            px = ask(sym, mid) if K is not None else None
            if not px or px * 100 > self.b["cash"]:
                self.log(f"skip {sym} {kind}: cash can't buy one contract"); return
            qty, target = 1, 0.30
            self.log(f"{sym} {kind}: 25% too small, taking ONE contract @ {px:.2f} (cash ${self.b['cash']:.0f})")
        self.seq += 1; self.entries += 1
        self.b["days"].setdefault(self.today, {"entries": 0, "trades": 0, "wins": 0, "pnl": 0.0})["entries"] = self.entries
        self.b["cash"] = round(self.b["cash"] - px * 100 * qty, 2)
        pos = {"id": f"S{self.seq:04d}", "sym": sym, "kind": kind, "strike": K,
               "security": f"{sym} {now:%m/%d} {K}{kind} (0DTE)", "qty": qty, "qty_open": qty, "entry": px, "peak": px,
               "delta": target, "opened": f"{self.today} {now:%H:%M} CT", "why": why + (" · half size: against ARCOS thesis" if against else ""), "level": round(lvl, 2), "iv": round(iv, 4), "est": True}
        self.b["open"].append(pos)
        self.log(f"BUY {pos['security']} x{qty} @ {px:.2f} est · {why}")

    def step(self, bars_by_sym, now, ivs, paused=False, force=False):
        prices = {s: b[-1]["c"] for s, b in bars_by_sym.items() if b}
        for s, b in bars_by_sym.items():
            if b:
                self.manage(s, b, now, ivs[s], force=force)
        if not force and START <= now.strftime("%H:%M") < END:
            for s, b in bars_by_sym.items():
                if b:
                    self.enter(s, b, now, ivs[s], prices, ivs, paused)
        self.b["value"] = self.value(prices, now, ivs)
        self.b["high"] = max(self.b["high"], self.b["value"])
        self.b["asOf"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ run
def summary(b, today):
    d = b["days"].get(today, {}); rows = [r for r in b["closed"] if r["closed"].startswith(today)]
    lines = [f"ARCOS SCALP (paper, est. fills) · {today}",
             f"Trades {d.get('trades', 0)} · wins {d.get('wins', 0)} · day P&L ${d.get('pnl', 0):+.2f} · book ${b['value']:.2f} "
             f"(since start {b['stats']['pnl_pct']:+.1f}%, win rate {b['stats']['win_rate']}%)"]
    for r in rows[-12:]:
        lines.append(f"{r['security']} x{r['qty']} {r['entry']:.2f}→{r['exit']:.2f} {r['pnl_pct']:+.0f}% · {r['exit_reason']}")
    if len(rows) > 12:
        lines.append(f"…and {len(rows) - 12} more in arcos/virtual_scalp.json")
    lines.append("Paper research only. Rules v1.7: +50% / −40% stop (−20% jobs/CPI mornings), floors +20→BE, +35→+15, runners +35% floor / +100% cap, 25% max per trade, 8:45–9:30 CT.")
    return "\n".join(lines)


def commit(msg, today, final=False):
    paths = [os.path.relpath(BOOK, ROOT)]
    if final:
        os.makedirs(os.path.join(ROOT, "hq", "outbox"), exist_ok=True)
        p = os.path.join("hq", "outbox", f"arcos-trading__{datetime.now(CT):%Y%m%d-%H%M}-scalp.md")
        open(os.path.join(ROOT, p), "w").write(summary(load_book(), today) + "\n")
        paths.append(p)
    subprocess.run(["bash", ".github/push.sh", msg] + paths, cwd=ROOT, check=False)


def event_morning(today):
    try:
        cal = json.load(open(os.path.join(ROOT, "calendar.json")))
        return any(e.get("date") == today and e.get("kind") in ("jobs", "cpi") for e in cal.get("events", []))
    except Exception:
        return False


def run():
    global BOOK
    now = datetime.now(CT); today = now.strftime("%Y-%m-%d")
    if today in (control().get("shadow_days") or []):     # CEO Dec 14 2026: shadow day, proposals only
        main = BOOK; BOOK = os.path.join(ROOT, "arcos", "virtual_scalp_shadow.json")
        if not os.path.exists(BOOK):
            import shutil; shutil.copy(main, BOOK)
            b = load_book(); b.update({"name": "ARCOS Scalp SHADOW book (proposals only)", "open": [], "closed": [], "days": {}})
            if "stats" in b: b["stats"] = {k: 0 for k in b["stats"]} if isinstance(b["stats"], dict) else b["stats"]
            save_book(b)
        print("SHADOW day: scalp proposals only.")
    if now.weekday() >= 5:
        print("Weekend: no scalps."); return
    start = now.replace(hour=8, minute=45, second=5, microsecond=0)
    end = now.replace(hour=9, minute=30, second=5, microsecond=0)
    book = load_book()
    if book.get("lastRun") == today:
        print("Already ran today (a backup copy steps aside)."); return
    if now > end:
        try:  # Dec 28 2026 fix: a queued backup copy saw an old checkout; re-read the saved book before crying LATE
            subprocess.run(["git", "pull", "-q", "--rebase"], cwd=os.path.dirname(os.path.abspath(__file__)),
                           capture_output=True, timeout=60)
            fresh = load_book()
            if fresh.get("lastRun") == today or (fresh.get("days") or {}).get(today):
                print("Scalp window already ran today (backup copy steps aside)."); return
        except Exception as e:
            print(f"warning: re-check failed: {e}")
        try:
            import late_notice
            late_notice.notify("Scalp book", start.replace(second=0), "the whole 8:45-9:30 Scalp window (no scalps today)")
        except Exception as e:
            print(f"warning: late notice failed: {e}")
        print("After 9:30 CT: window closed."); return
    if (start - now) > timedelta(minutes=70):
        print("More than 70 minutes early: the other cron covers it."); return
    if control().get("shutdown"):
        print("Shutdown switch on."); return
    if now < start:
        print(f"Waiting for 8:45 CT ({(start - now).seconds // 60} min)."); time.sleep((start - now).total_seconds())
    else:
        try:
            import late_notice
            late_notice.notify("Scalp book", start.replace(second=0), "Scalp book trades")
        except Exception as e:
            print(f"warning: late notice failed: {e}")
    book["lastRun"] = today; save_book(book)
    sc = Scalper(book, today, event=event_morning(today)); last_commit = time.time(); misses = 0
    if sc.event:
        print("Jobs/CPI morning: -20% stop, half size.")
    while True:
        tick = time.time(); now = datetime.now(CT); done = now >= end
        try:
            vix1d = yahoo_price("^VIX1D") or yahoo_price("^VIX") or 16.0
        except Exception:
            vix1d = 16.0
        ivs = {"SPY": vix1d / 100, "QQQ": vix1d / 100 * 1.25}
        bars = {}
        for s in SYMS:
            try:
                bb = yahoo_bars(s)
                bars[s] = [x for x in bb if x["t"] < now.strftime("%H:%M")]  # completed bars only
            except Exception as e:
                print(f"{s} bars failed: {e}"); bars[s] = []
        if not any(bars.values()) or all(b and b[-1]["t"] < "08:30" for b in bars.values() if b):
            misses += 1
            if misses >= 5 and not book["open"]:
                print("No market data (holiday or feed down): stopping."); break
        else:
            misses = 0
            ctl = control()
            sc.step(bars, now, ivs, paused=bool(ctl.get("trading_paused") or ctl.get("shutdown")), force=done)
        save_book(book)
        if done:
            break
        if time.time() - last_commit > 900:
            commit("ARCOS scalp: mid-window save", today); last_commit = time.time()
        time.sleep(max(1, 60 - (time.time() - tick)))
    save_book(book)
    print(summary(book, today))
    commit("ARCOS scalp: 8:45-9:30 session", today, final=True)


def selftest():
    """Synthetic 1-min market: runs the engine end to end with no network and no git."""
    random.seed(11)
    book = new_book(); today = "2026-12-03"; sc = Scalper(book, today, log=lambda m: None)
    sc.thesis = "C"      # synthetic trend-up day under a BULL thesis (CEO Dec 16: one side only)
    base = {"SPY": 740.0, "QQQ": 665.0}; series = {s: [] for s in SYMS}
    t = datetime(2026, 12, 3, 8, 30, tzinfo=CT)
    for i in range(61):  # 8:30 .. 9:30
        for s in SYMS:
            drift = 0.0006 if (i // 12) % 2 == 0 else -0.0006
            p = base[s] * (1 + drift + random.gauss(0, 0.0007)); base[s] = p
            series[s].append({"t": (t + timedelta(minutes=i)).strftime("%H:%M"), "o": p, "h": p * 1.0006,
                              "l": p * 0.9994, "c": p, "v": random.randint(200_000, 600_000) * (2 if i % 5 == 0 else 1)})
        now = t + timedelta(minutes=i + 1)
        sc.step({s: series[s][: i + 1] for s in SYMS}, now, {"SPY": 0.16, "QQQ": 0.20},
                force=now.strftime("%H:%M") >= END)
    assert not book["open"], "positions left open after 9:30"
    assert book["stats"]["trades"] >= 1, "no trades in the synthetic session"
    total = round(sum(r["pnl"] for r in book["closed"]), 2)
    assert abs(total - book["stats"]["pnl"]) < 0.05 and abs(book["cash"] - (500 + total)) < 0.05, "cash/P&L mismatch"
    assert all(r["est"] for r in book["closed"]), "fills must be marked as estimates"
    entries = book["days"][today]["entries"]
    assert entries <= MAX_ENTRIES
    print(f"selftest ok: {entries} entries, {book['stats']['trades']} exits, P&L ${total}, "
          f"reasons {sorted(set(r['exit_reason'] for r in book['closed']))}")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else run()
