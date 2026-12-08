"""Rotation robot (4.5): where money is flowing across the S&P 500, sector by sector. Free (GitHub Actions + Yahoo).

Every ~30 minutes in market hours and once after the close it:
  1. pulls a month of daily bars for all ~500 S&P 500 stocks (sp500.json, GICS mapped to the clock's 14 sectors) + SPY;
  2. scores each stock: today's move vs SPY (rs1), 5-day move vs SPY (rs5), and relative dollar volume (rvol:
     today's dollar volume vs its 20-day average, adjusted for how much of the session has passed);
  3. rolls them up by sector: money-in score = median rs1 x volume confirmation, weekly trend = median rs5,
     acceleration = today vs the week's daily pace, breadth = share of stocks beating SPY;
  4. adds Unusual Whales sector options flow from rotation_flow.json when fresh (written by the Claude evening
     report; GitHub robots have no Unusual Whales feed) and marks sectors where price + volume + flow agree;
  5. picks the NEXT sector (fastest-accelerating sector with money and volume behind it), top 3 in / top 3 out;
  6. computes the live needle from Quinn's sector-ETF prices and, when it crosses into a new phase vs the last
     close, drops one alert in hq/outbox for Discord #ceo-desk (once per phase per day).
Writes rotation.json (and the alert). Standard library only.
"""
import json, os, statistics as st, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import clockmath as cm

HERE = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
OUT = os.path.join(HERE, "rotation.json")
UA = {"User-Agent": "Mozilla/5.0 (OwlHours rotation robot)"}


def load(name, default=None):
    try:
        return json.load(open(os.path.join(HERE, name)))
    except Exception:
        return default


def bars(sym):
    y = sym.replace(".", "-")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{y}?range=1mo&interval=1d"
    for attempt in range(3):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            rows = [(c, v) for c, v in zip(q["close"], q["volume"]) if c is not None and v is not None]
            return rows if len(rows) >= 7 else None
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def session_fraction(now):
    if now.weekday() >= 5: return 1.0
    m = now.hour * 60 + now.minute - (8 * 60 + 30)
    return 1.0 if m >= 390 or m < 0 else max(0.08, m / 390)


def stock_stats(rows, frac, spy):
    c = [x[0] for x in rows]; dv = [x[0] * x[1] for x in rows]
    p1 = 100 * (c[-1] / c[-2] - 1); p5 = 100 * (c[-1] / c[-6] - 1)
    base = st.mean(dv[-21:-1]) if len(dv) > 2 else None
    rvol = (dv[-1] / frac) / base if base else None
    return {"p1": p1, "rs1": p1 - spy[0], "rs5": p5 - spy[1], "rvol": rvol}


def live_needle(quotes, latest, cfg):
    q = (quotes or {}).get("quotes", {}); spy = (q.get("SPY") or {}).get("pct")
    if spy is None: return None
    secs = {}
    for k, etf in cfg.get("sectors", {}).items():
        p = (q.get(etf) or {}).get("pct")
        r20 = ((latest or {}).get("sectors", {}).get(k) or {}).get("rel20")
        if p is not None: secs[k] = {"rel1": p - spy, "rel20": r20}
    z, m = cm.from_latest({"sectors": secs})
    a, c = cm.needle(m)
    if a is None: return None
    ph = cm.phase(a)
    return {"angle": round(a, 1), "clarity": round(c, 3), "phase": ph[0], "hour": ph[1], "word": cm.clarity_word(c)}


# ---------- Gold Compass (5.1.16, 5.1.18, 5.1.19). CEO grill, Dec 7 2026, all 20 answers ----------
# Internal only (owner/engineering/creator); never client-facing (Q20). Always names a leader, never "stand aside" (Q9).
# Horizons shown separately: Today, Swing 1-5 days, Wave 2-4 weeks (Q1). Right = the sector ETF goes UP (Q3).
# Signals (each ranked across sectors so one wild number can't dominate):
#   flow     big call buying (Unusual Whales sector tide, net call premium). The CEO's most-trusted signal (Q5): heaviest weight.
#   money    today's move vs SPY x volume      accel   today vs 5-day pace     trend / trend20  5- and 20-day trend
#   breadth  share of stocks up                rvol    volume vs normal         clock   just ahead of the live needle
#   catalyst big earnings in the sector this week (Q6)
# Extended sectors are NOT penalised: strength stays strong (Q8). Market selloff (SPY <= -1% today, or Kronos SPY leaning down)
# switches on defensive mode: Staples, Utilities and Gold get a boost (Q10). Names next IN and next OUT (Q11). No stop line (Q12).
# Stocks: 3 per pick, a blend of strength vs SPY, today's move and volume (Q13/14). Dark pool (Q7) is not in our data yet.
# Weights live in compass_weights.json so the daily learner can tune them (Q17).
WORDS = {"flow": "big call buying", "money": "money flowing in", "accel": "speeding up", "trend": "5-day trend", "trend20": "20-day trend",
         "breadth": "broad buying", "rvol": "more volume than other sectors", "clock": "next on the clock", "catalyst": "earnings catalyst this week"}
DEFAULT_W = {
    "day":   {"flow": 0.28, "money": 0.22, "accel": 0.22, "rvol": 0.12, "breadth": 0.08, "catalyst": 0.08},
    "swing": {"flow": 0.24, "money": 0.17, "accel": 0.17, "trend": 0.11, "breadth": 0.08, "rvol": 0.07, "clock": 0.08, "catalyst": 0.08},
    "wave":  {"flow": 0.18, "trend": 0.22, "trend20": 0.22, "clock": 0.16, "breadth": 0.12, "catalyst": 0.05, "money": 0.05},
}
LABELS = {"day": "Today", "swing": "Swing (1-5 days)", "wave": "Wave (2-4 weeks)"}
WEIGHTS_PATH = "compass_weights.json"


def iso(): return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(name, d): json.dump(d, open(os.path.join(HERE, name), "w"), indent=1)
DEFENSIVE = ("STPL", "UTIL", "GOLD")


def compass_weights():
    w = load(WEIGHTS_PATH, {}) or {}
    return {h: (w.get("weights", {}).get(h) or DEFAULT_W[h]) for h in DEFAULT_W}


def market_state():
    q = ((load("quotes.json", {}) or {}).get("quotes") or {}).get("SPY") or {}
    k = ((load("prime/forecast.json", {}) or {}).get("symbols") or {}).get("SPY") or {}
    spy = q.get("pct"); up, dn = k.get("up_paths") or 0, k.get("down_paths") or 0
    kron = "down" if dn >= up + 6 else "up" if up >= dn + 6 else "flat"
    sell = (spy is not None and spy <= -1.0) or kron == "down"
    return {"spy": spy, "kronos": kron, "kronosRegime": k.get("regime"), "defensive": bool(sell)}


def catalysts(stocks, today, days=5):
    ev = (load("calendar.json", {}) or {}).get("events") or []
    sec = {r[0]: r[1] for r in (stocks or [])}
    lim = (today + timedelta(days=days)).isoformat(); t = today.isoformat()
    out = {}
    for e in ev:
        if e.get("kind") == "earnings" and t <= e.get("date", "") <= lim and e.get("symbol") in sec:
            out.setdefault(sec[e["symbol"]], []).append(e["symbol"])
    return out


def compass(sectors, big, live, rel20=None, stocks=None, flow=None, today=None):
    ks = [k for k in big if k in sectors]
    if len(ks) < 3: return None
    mk = market_state()
    if mk["defensive"]:
        ks += [k for k in DEFENSIVE if k in sectors and k not in ks]
    def rank(vals):
        order = sorted(ks, key=lambda k: vals[k]); n = len(order) - 1 or 1
        return {k: i / n for i, k in enumerate(order)}
    S, rel20 = sectors, rel20 or {}
    fs = (flow or {}).get("sectors") or {}
    ncp = {k: (fs.get(k) or {}).get("ncp") for k in ks}
    cats = catalysts(stocks, today or datetime.now(timezone.utc).date())
    feats = {"money": rank({k: S[k]["money"] for k in ks}), "accel": rank({k: S[k]["accel"] for k in ks}),
             "trend": rank({k: S[k]["rs5"] for k in ks}), "breadth": rank({k: S[k]["breadth"] for k in ks}),
             "rvol": rank({k: S[k]["rvol"] for k in ks}),
             "trend20": rank({k: rel20.get(k) if rel20.get(k) is not None else 0 for k in ks}),
             "flow": rank({k: ncp[k] if ncp[k] is not None else 0 for k in ks}) if any(v is not None for v in ncp.values()) else {k: 0.5 for k in ks},
             "catalyst": {k: 1.0 if cats.get(k) else 0.0 for k in ks}}
    na = (live or {}).get("angle")
    def ahead(k):
        if na is None: return 0.5
        d = (cm.ANG[k] - na) % 360
        return 1.0 if 0 < d <= 60 else 0.7 if 60 < d <= 100 else 0.4 if d <= 0 or d > 330 else 0.2
    feats["clock"] = {k: ahead(k) for k in ks}
    def picks_in(k):
        xs = [r for r in (stocks or []) if r[1] == k]
        if not xs: return []
        def rk(i):
            o = sorted(xs, key=lambda r: r[i] or 0); n = len(o) - 1 or 1
            return {r[0]: j / n for j, r in enumerate(o)}
        a, b, c = rk(3), rk(2), rk(4)
        best = sorted(xs, key=lambda r: a[r[0]] + b[r[0]] + 0.5 * c[r[0]], reverse=True)[:3]
        return [{"sym": r[0], "p1": r[2], "rs5": r[3], "rvol": r[4], "earnings": r[0] in cats.get(k, [])} for r in best]
    W_all, out = compass_weights(), {}
    for hz, W in W_all.items():
        rows = []
        for k in ks:
            sc = sum(W.get(f, 0) * feats[f][k] for f in W)
            if mk["defensive"] and k in DEFENSIVE: sc = min(1.0, sc + 0.25)
            top = sorted(W, key=lambda f: W[f] * feats[f][k], reverse=True)[:3]
            why = ", ".join(WORDS[f] for f in top) + (", defensive mode" if mk["defensive"] and k in DEFENSIVE else "")
            rows.append({"sector": k, "name": S[k]["name"], "score": round(100 * sc), "why": why, "top": top})
        rows.sort(key=lambda r: r["score"], reverse=True)
        lead, gap, last = rows[0], rows[0]["score"] - rows[1]["score"], rows[-1]
        out[hz] = {"label": LABELS[hz], "lead": lead["sector"], "name": lead["name"], "score": lead["score"], "gap": gap,
                   "conviction": "high" if lead["score"] >= 75 and gap >= 8 else "medium" if lead["score"] >= 62 else "low",
                   "why": lead["why"], "top": lead["top"], "top3": rows[:3], "stocks": picks_in(lead["sector"]),
                   "out": {"sector": last["sector"], "name": last["name"], "score": last["score"]}, "weights": W}
    sw = out["swing"]
    return {"lead": sw["lead"], "name": sw["name"], "score": sw["score"], "gap": sw["gap"], "conviction": sw["conviction"],
            "why": sw["why"], "top3": sw["top3"], "stocks": sw["stocks"], "horizons": out, "needle": na, "market": mk,
            "catalysts": cats, "flowAsOf": (flow or {}).get("asOf"),
            "winRule": "sector ETF closes higher than at the pick (Today: next close, Swing: 5 trading days, Wave: 20 trading days)"}


# ---------- Compass learner (5.1.19, CEO Q17/Q18): learns daily, proposes weekly ----------
# Daily: for every graded pick, credit or debit the signals that drove it. Once a horizon has 20+ graded picks, nudge its
# weights toward the signals that were right (at most 0.01 per signal per day; weights renormalised to 1). Fewer than 20
# picks: learn only, change nothing (too small a sample). Weekly (Friday after the close): a proposal to the CEO in Discord.
# Trust bar (Q18): 20+ picks and 60%+ right.
def learn(log):
    W = compass_weights(); st = load(WEIGHTS_PATH, {}) or {}
    stats = {h: {} for h in W}
    for p in log.get("official", []):
        for h, key, d in (("day", "compassDayTop", "d1"), ("swing", "compassTop", "d5"), ("wave", "compassWaveTop", "d20")):
            r = p.get(d) if isinstance(p.get(d), dict) else None
            if not r or "cmpWin" not in r or not p.get(key): continue
            for f in p[key]:
                x = stats[h].setdefault(f, {"n": 0, "wins": 0}); x["n"] += 1; x["wins"] += 1 if r["cmpWin"] else 0
    trust, changed = {}, []
    for h in W:
        n = sum(1 for p in log.get("official", []) if isinstance(p.get({"day": "d1", "swing": "d5", "wave": "d20"}[h]), dict)
                and "cmpWin" in p[{"day": "d1", "swing": "d5", "wave": "d20"}[h]])
        w = sum(1 for p in log.get("official", []) if (p.get({"day": "d1", "swing": "d5", "wave": "d20"}[h]) or {}).get("cmpWin") is True)
        trust[h] = {"n": n, "wins": w, "rate": round(w / n, 3) if n else None, "ready": n >= 20 and n and w / n >= 0.6}
        if n >= 20:
            base = trust[h]["rate"] or 0.5; new = dict(W[h])
            for f, x in stats[h].items():
                if f in new and x["n"] >= 5:
                    new[f] = max(0.02, new[f] + max(-0.01, min(0.01, (x["wins"] / x["n"] - base) * 0.05)))
            tot = sum(new.values()); new = {f: round(v / tot, 3) for f, v in new.items()}
            if new != W[h]: changed.append(h); W[h] = new
    st.update({"weights": W, "stats": stats, "trust": trust, "learnedAt": iso(), "rule": "auto-nudge only after 20 graded picks; max 0.01 per signal per day"})
    if changed: st.setdefault("history", []).append({"at": iso(), "changed": changed, "weights": {h: W[h] for h in changed}})
    st["history"] = st.get("history", [])[-60:]
    save(WEIGHTS_PATH, st)
    return st

# ---------- Compass alerts to Discord #arcos-trading (5.1.19, CEO Q15/Q16): conviction jumps to HIGH + daily summary ----------
def compass_discord(prev, doc, now, frac):
    C = doc.get("compass") or {}; H = C.get("horizons") or {}
    if not H: return
    P = ((prev.get("compass") or {}).get("horizons") or {})
    ob = os.path.join(HERE, "hq", "outbox"); os.makedirs(ob, exist_ok=True)
    stk = lambda h: ", ".join(x["sym"] for x in (h.get("stocks") or []))
    jumps = [k for k in ("day", "swing", "wave") if (H.get(k) or {}).get("conviction") == "high"
             and ((P.get(k) or {}).get("conviction") != "high" or (P.get(k) or {}).get("lead") != H[k]["lead"])]
    if jumps and frac < 1:
        lines = [f"🧭 Gold Compass · HIGH conviction · {now:%a %b %-d, %-I:%M %p} CT"]
        for k in jumps:
            h = H[k]; lines.append(f"**{h['label']}: {h['name']} {h['score']}** ({h['why']}). Stocks: {stk(h)}. Out: {h['out']['name']}.")
        lines.append("Internal only. Research, not advice.")
        open(os.path.join(ob, f"arcos-trading__{now:%Y%m%d-%H%M}-compass.md"), "w").write("\n".join(lines))
    if frac >= 1:
        mk = C.get("market") or {}
        lines = [f"🧭 Gold Compass daily summary · {now:%a %b %-d}" + (" · DEFENSIVE MODE" if mk.get("defensive") else "")]
        for k in ("day", "swing", "wave"):
            h = H.get(k)
            if h: lines.append(f"**{h['label']}:** IN {h['name']} {h['score']} ({h['conviction']}) · stocks {stk(h)} · OUT {h['out']['name']}")
        tr = (load(WEIGHTS_PATH, {}) or {}).get("trust") or {}
        if tr: lines.append("Trust bar (20+ picks, 60%+ ETF up): " + " · ".join(f"{k} {v['wins']}/{v['n']}" for k, v in tr.items()))
        lines.append(f"SPY {mk.get('spy')}% today · Kronos lean {mk.get('kronos')}. Internal only. Research, not advice.")
        open(os.path.join(ob, f"arcos-trading__{now:%Y%m%d}-compass-daily.md"), "w").write("\n".join(lines))
        if now.weekday() == 4:
            st_ = load(WEIGHTS_PATH, {}) or {}
            lines = [f"🧭 Gold Compass weekly proposal · week of {now:%b %-d}",
                     "What the learner saw (signals behind right vs wrong picks):"]
            for k, sig in (st_.get("stats") or {}).items():
                if sig: lines.append(f"{k}: " + ", ".join(f"{f} {x['wins']}/{x['n']}" for f, x in sorted(sig.items(), key=lambda z: -z[1]["n"])))
            lines.append("Current weights: " + json.dumps(st_.get("weights") or DEFAULT_W))
            lines.append("Open Claude and say 'weekly compass grill' for the 25-question review: what to add, what to cut, where to lower exposure.")
            open(os.path.join(ob, f"ceo-desk__{now:%Y%m%d}-compass-weekly.md"), "w").write("\n".join(lines))

# ---------- 4.6 arrow scoring (CEO, Nov 30 2026) ----------
# Official pick = the after-close run's pick (one per trading day). Intraday picks are saved for the Quant lab.
# Win = the sector's fund beat SPY by any amount; scored 1 day and 5 trading days later (5-day = main score).
# Also: money-in (top 3) vs money-out (top 3), and whether the clock needle swung toward the arrow over 5 days.
# Kept separate from ARCOS; stored so the two records can validate each other later.
LOG = os.path.join(HERE, "rotation_log.json")


def etf_closes(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())["chart"]["result"][0]
        out = {}
        for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
            if c is not None:
                out[datetime.fromtimestamp(t, CT).strftime("%Y-%m-%d")] = c
        return out
    except Exception as e:
        print(f"warning: {sym} closes: {e}", file=sys.stderr); return {}


def ang_gap(a, b):
    return abs((a - b + 180) % 360 - 180)


def score_picks(log, etfmap, hist):
    need = {e for p in log["official"] for k in [p["next"], p.get("compass"), p.get("compassDay"), p.get("compassWave")] + p["in"] + p["out"] if k for e in [etfmap.get(k)] if e}
    if not log["official"]: return
    closes = {e: etf_closes(e) for e in need | {"SPY"}}
    days = sorted(closes["SPY"])
    hang = {h["date"]: h.get("angle") for h in hist if h.get("date")}
    ret = lambda e, d0, d1: (closes[e][d1] / closes[e][d0] - 1) * 100 if e in closes and d0 in closes[e] and d1 in closes[e] else None
    for p in log["official"]:
        if p["date"] not in days: continue
        i = days.index(p["date"])
        for h in (1, 5, 20):
            key = f"d{h}"
            if p.get(key) is not None or i + h >= len(days): continue
            d1 = days[i + h]; spy = ret("SPY", p["date"], d1)
            r = {"to": d1}
            if p["next"]:
                rn = ret(etfmap.get(p["next"]), p["date"], d1)
                if rn is not None and spy is not None: r["next"] = round(rn - spy, 2); r["win"] = rn > spy
            # 5.1.18 compass win rule (CEO): the sector ETF went UP. Day pick graded at +1, swing at +5, wave at +20; vs-SPY kept as info.
            hz = {1: "compassDay", 5: "compass", 20: "compassWave"}[h]
            if p.get(hz):
                rc = ret(etfmap.get(p[hz]), p["date"], d1)
                if rc is not None:
                    r["cmpRet"] = round(rc, 2); r["cmpWin"] = rc > 0
                    if spy is not None: r["cmpVsSpy"] = round(rc - spy, 2)
            ins = [ret(etfmap.get(k), p["date"], d1) for k in p["in"]]; outs = [ret(etfmap.get(k), p["date"], d1) for k in p["out"]]
            ins = [x for x in ins if x is not None]; outs = [x for x in outs if x is not None]
            if ins and outs:
                r["inOut"] = round(sum(ins) / len(ins) - sum(outs) / len(outs), 2); r["inWin"] = r["inOut"] > 0
            if h == 5 and p["next"] and hang.get(p["date"]) is not None and hang.get(d1) is not None:
                a = cm.ANG[p["next"]]
                r["needleToward"] = ang_gap(hang[d1], a) < ang_gap(hang[p["date"]], a)
            p[key] = r


# ---------- 4.9.6 rotation score (CEO, Dec 3 2026): judge the rotation call over the actual move, not day by day ----------
# A sector's call opens at the close of the first official pick that names it "next" or "money in", and closes when
# the clock puts it on the money-out list, leaves it off the money-in list for 3 straight official picks, or after
# 20 trading days. Win = its ETF beat SPY from entry to exit. Also kept: the biggest lead over SPY along the way.
MAX_DAYS, MISS_EXIT = 20, 3


def rotations(log, etfmap):
    offi = sorted(log.get("official", []), key=lambda p: p["date"])
    if not offi:
        return []
    secs = {k for p in offi for k in ([p["next"]] if p["next"] else []) + p["in"] + p["out"]}
    closes = {e: etf_closes(e) for e in {etfmap.get(k) for k in secs if etfmap.get(k)} | {"SPY"}}
    days = sorted(closes["SPY"])
    def lead(e, d0, d1):
        c = closes.get(e) or {}
        if d0 in c and d1 in c and d0 in closes["SPY"] and d1 in closes["SPY"]:
            return round((c[d1] / c[d0] - closes["SPY"][d1] / closes["SPY"][d0]) * 100, 2)
        return None
    events, open_ = [], {}
    def close_ev(ev, d, why):
        ev["exit"], ev["exitWhy"] = d, why
        events.append(ev); open_.pop(ev["sector"], None)
    for p in offi:
        d = p["date"]
        for k in secs:
            inn = k == p["next"] or k in p["in"]
            ev = open_.get(k)
            if ev:
                held = sum(1 for x in days if ev["entry"] < x <= d)
                if k in p["out"]:
                    close_ev(ev, d, "money out")
                elif held >= MAX_DAYS:
                    close_ev(ev, d, f"{MAX_DAYS}-day max")
                elif not inn:
                    ev["miss"] = ev.get("miss", 0) + 1
                    if ev["miss"] >= MISS_EXIT:
                        close_ev(ev, d, "left the money-in list")
                else:
                    ev["miss"] = 0
                    if k == p["next"]:
                        ev["calledNext"] = True
            elif inn and etfmap.get(k):
                open_[k] = {"sector": k, "etf": etfmap[k], "entry": d, "calledNext": k == p["next"], "miss": 0}
    events += list(open_.values())
    last = days[-1] if days else None
    for ev in events:
        end = ev.get("exit") or last
        ev["status"] = "closed" if ev.get("exit") else "open"
        path = [x for x in days if ev["entry"] <= x <= (end or ev["entry"])]
        leads = [l for l in (lead(ev["etf"], ev["entry"], x) for x in path[1:]) if l is not None]
        ev["days"] = max(0, len(path) - 1)
        ev["excess"] = lead(ev["etf"], ev["entry"], end) if end and end != ev["entry"] else None
        ev["peakLead"] = max(leads) if leads else None
        if ev["status"] == "closed" and ev["excess"] is not None:
            ev["win"] = ev["excess"] > 0
        ev.pop("miss", None)
    return sorted(events, key=lambda e: (e["entry"], e["sector"]))


def rotation_summary(events):
    done = [e for e in events if e["status"] == "closed" and "win" in e]
    w = sum(e["win"] for e in done)
    return {"closed": len(done), "wins": w, "rate": round(w / len(done), 3) if done else None,
            "avgExcess": round(sum(e["excess"] for e in done) / len(done), 2) if done else None,
            "avgDays": round(sum(e["days"] for e in done) / len(done), 1) if done else None,
            "open": [{k: e.get(k) for k in ("sector", "entry", "days", "excess", "peakLead", "calledNext")} for e in events if e["status"] == "open"]}


def summary(log):
    out = {}
    for h in ("d1", "d5", "d20"):
        xs = [p[h] for p in log["official"] if isinstance(p.get(h), dict)]
        w = [x["win"] for x in xs if "win" in x]; io = [x["inWin"] for x in xs if "inWin" in x]
        out[h] = {"n": len(w), "wins": sum(w), "rate": round(sum(w) / len(w), 3) if w else None,
                  "avgEdge": round(sum(x["next"] for x in xs if "next" in x) / len(w), 2) if w else None,
                  "inOutN": len(io), "inOutWins": sum(io)}
        cw = [x["cmpWin"] for x in xs if "cmpWin" in x]
        out[h]["compassN"] = len(cw); out[h]["compassWins"] = sum(cw)
        out[h]["compassAvg"] = round(sum(x["cmpRet"] for x in xs if "cmpRet" in x) / len(cw), 2) if cw else None
        if h == "d5":
            nt = [x["needleToward"] for x in xs if "needleToward" in x]
            out[h]["needleN"] = len(nt); out[h]["needleWins"] = sum(nt)
    out["since"] = log["official"][0]["date"] if log["official"] else None
    out["pending"] = sum(1 for p in log["official"] if p.get("d5") is None)
    return out


def record(doc, now, frac):
    log = load("rotation_log.json", None) or {"note": "Arrow track record (owner only). official = after-close pick, scored vs SPY at +1 and +5 trading days; intraday = every 30-min pick, saved for the Quant lab.", "official": [], "intraday": []}
    pick = {"date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M"), "next": doc["next"]["sector"], "in": doc["in"], "out": doc["out"],
            "compass": (doc.get("compass") or {}).get("lead"),
            "compassDay": (((doc.get("compass") or {}).get("horizons") or {}).get("day") or {}).get("lead"),
            "compassWave": (((doc.get("compass") or {}).get("horizons") or {}).get("wave") or {}).get("lead")}
    H = ((doc.get("compass") or {}).get("horizons") or {})
    pick.update({"compassTop": (H.get("swing") or {}).get("top"), "compassDayTop": (H.get("day") or {}).get("top"),
                 "compassWaveTop": (H.get("wave") or {}).get("top"), "compassOut": (H.get("swing") or {}).get("out", {}).get("sector"),
                 "defensive": ((doc.get("compass") or {}).get("market") or {}).get("defensive")})
    if now.weekday() < 5:
        if frac >= 1 and now.hour >= 15:
            log["official"] = [p for p in log["official"] if p["date"] != pick["date"]] + [dict(pick, live=(doc.get("live") or {}).get("angle"))]
        elif frac < 1:
            log["intraday"].append(pick); log["intraday"] = log["intraday"][-60 * 14:]
    hist = load("history.json", [])
    hist = hist if isinstance(hist, list) else hist.get("days", [])
    if frac >= 1:
        etfmap = load("config.json", {}).get("sectors", {})
        score_picks(log, etfmap, hist)
        try:
            log["rotations"] = rotations(log, etfmap)
        except Exception as e:
            print(f"warning: rotation score: {e}", file=sys.stderr)
    log["summary"] = summary(log)
    if frac >= 1:
        try:
            lr = learn(log); log["summary"]["trust"] = lr.get("trust")
        except Exception as e:
            print(f"warning: compass learner: {e}", file=sys.stderr)
    if log.get("rotations") is not None:
        log["summary"]["rotation"] = rotation_summary(log["rotations"])
    json.dump(log, open(LOG, "w"), indent=1)
    return log["summary"]


# ---------- 4.7 night-before watchlist scoring (CEO, Dec 1 2026) ----------
# The 8 PM ARCOS watchlist run writes arcos/watchbook.json picks: 3 day trades, 3 swings, 3 long-term (stocks, months).
# Scored here on daily bars, free, after the close. Stop is checked before target on the same day (conservative).
WB = os.path.join(HERE, "arcos", "watchbook.json")


def bars_dated(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym.replace('.', '-')}?range=1y&interval=1d"
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())["chart"]["result"][0]
        q = r["indicators"]["quote"][0]; out = []
        for t, o, h, l, c in zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"]):
            if None not in (o, h, l, c): out.append((datetime.fromtimestamp(t, CT).strftime("%Y-%m-%d"), o, h, l, c))
        return out
    except Exception as e:
        print(f"warning: {sym} bars: {e}", file=sys.stderr); return []


def score_watchbook():
    wb = load("arcos/watchbook.json", None)
    if not wb or not wb.get("picks"): return None
    cache = {}
    get = lambda s: cache.setdefault(s, bars_dated(s))
    spy = get("SPY"); spyc = {d: c for d, o, h, l, c in spy}
    for p in wb["picks"]:
        if p.get("status") in ("closed", "expired"): continue
        b = [x for x in get(p["sym"]) if x[0] > p["made"]]
        if not b: continue
        lg = p.get("side", "long") == "long"; stop, tgt, trig = p.get("stop"), p.get("target"), p.get("entry")
        def ret(px): return round(100 * ((px / p["fill"] - 1) if lg else (1 - px / p["fill"])), 2)
        if p["type"] == "day":
            d, o, h, l, c = b[0]
            hit = trig is None or (h >= trig if lg else l <= trig)
            if not hit:
                p.update(status="expired", result="entry never triggered", day=d); continue
            p["fill"] = (max(o, trig) if lg else min(o, trig)) if trig else o
            if stop is not None and (l <= stop if lg else h >= stop): px, why = stop, "stop"
            elif tgt is not None and (h >= tgt if lg else l <= tgt): px, why = tgt, "target"
            else: px, why = c, "close"
            p.update(status="closed", exit=round(px, 2), exit_reason=why, ret=ret(px), win=ret(px) > 0, day=d)
        elif p["type"] == "swing":
            p.setdefault("fill", b[0][1]); hz = int(p.get("horizon") or 10)
            for i, (d, o, h, l, c) in enumerate(b[:hz]):
                if stop is not None and (l <= stop if lg else h >= stop): px, why = stop, "stop"
                elif tgt is not None and (h >= tgt if lg else l <= tgt): px, why = tgt, "target"
                elif i == hz - 1: px, why = c, f"time ({hz} days)"
                else: continue
                p.update(status="closed", exit=round(px, 2), exit_reason=why, ret=ret(px), win=ret(px) > 0, closed=d); break
            else:
                p.update(status="open", mark=round(b[-1][4], 2), ret=ret(b[-1][4]))
        else:  # long-term: marked vs SPY at 30/90/180 trading days, closed at 180 or stop
            p.setdefault("fill", b[0][1]); d0 = b[0][0]
            for n in (30, 90, 180):
                if len(b) > n and f"d{n}" not in p and d0 in spyc and b[n][0] in spyc:
                    sp = 100 * (spyc[b[n][0]] / spyc[d0] - 1); p[f"d{n}"] = {"ret": ret(b[n][4]), "vsSPY": round(ret(b[n][4]) - sp, 2)}
            if stop is not None and any((x[3] <= stop if lg else x[2] >= stop) for x in b):
                p.update(status="closed", exit=stop, exit_reason="stop", ret=ret(stop), win=False)
            elif len(b) > 180: p.update(status="closed", exit=round(b[180][4], 2), exit_reason="180 days", ret=ret(b[180][4]), win=ret(b[180][4]) > 0)
            else: p.update(status="open", mark=round(b[-1][4], 2), ret=ret(b[-1][4]))
    summ = {}
    for t in ("day", "swing", "long"):
        cl = [p for p in wb["picks"] if p["type"] == t and p.get("status") == "closed"]
        op = [p for p in wb["picks"] if p["type"] == t and p.get("status") == "open"]
        summ[t] = {"closed": len(cl), "wins": sum(1 for p in cl if p.get("win")), "avgRet": round(sum(p["ret"] for p in cl) / len(cl), 2) if cl else None,
                   "open": len(op), "expired": sum(1 for p in wb["picks"] if p["type"] == t and p.get("status") == "expired")}
    wb["summary"] = summ; wb["scoredAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    json.dump(wb, open(WB, "w"), indent=1)
    return summ


# ---------- 4.9.8 morning-positioning scoring (CEO picked A, review 12/02 #3): free, after the close ----------
# The 7:22 morning brief appends short / mid / long ideas to arcos/positioning.json. Each is filled at the next open
# after its date and scored on daily bars: stop before target on the same day (conservative); short = 5 trading days,
# mid = 40, long = marked vs SPY at 30/90/180 and closed at 180. Non-numeric stops/targets are simply not checked.
POS = os.path.join(HERE, "arcos", "positioning.json")
HZ = {"short": 5, "mid": 40, "long": 180}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def score_positioning(cache=None):
    doc = load("arcos/positioning.json", None)
    ideas = (doc or {}).get("ideas") if isinstance(doc, dict) else None
    if not ideas: return None
    cache = cache if cache is not None else {}
    get = lambda sym: cache.setdefault(sym, bars_dated(sym))
    spyc = {d: c for d, o, h, l, c in get("SPY")}
    for p in ideas:
        if p.get("status") == "closed" or not p.get("sym") or not p.get("date"): continue
        b = [x for x in get(p["sym"]) if x[0] > p["date"]]
        if not b: continue
        lg = p.get("side", "long") == "long"; hz = HZ.get(p.get("horizon"), 40)
        stop, tgt = _num(p.get("stop")), _num(p.get("target"))
        p.setdefault("fill", round(b[0][1], 2)); d0 = b[0][0]
        def ret(px): return round(100 * ((px / p["fill"] - 1) if lg else (1 - px / p["fill"])), 2)
        def vs(px, d):
            return round(ret(px) - 100 * (spyc[d] / spyc[d0] - 1), 2) if d in spyc and d0 in spyc else None
        for i, (d, o, h, l, c) in enumerate(b[:hz]):
            if stop is not None and (l <= stop if lg else h >= stop): px, why = stop, "stop"
            elif tgt is not None and (h >= tgt if lg else l <= tgt): px, why = tgt, "target"
            elif i == hz - 1: px, why = c, f"time ({hz} days)"
            else: continue
            p.update(status="closed", exit=round(px, 2), exit_reason=why, ret=ret(px), vsSPY=vs(px, d), win=ret(px) > 0, closed=d); break
        else:
            p.update(status="open", mark=round(b[-1][4], 2), ret=ret(b[-1][4]), vsSPY=vs(b[-1][4], b[-1][0]))
    summ = {}
    for h in HZ:
        cl = [p for p in ideas if p.get("horizon") == h and p.get("status") == "closed"]
        op = [p for p in ideas if p.get("horizon") == h and p.get("status") == "open"]
        summ[h] = {"closed": len(cl), "wins": sum(1 for p in cl if p.get("win")),
                   "avgRet": round(sum(p["ret"] for p in cl) / len(cl), 2) if cl else None,
                   "avgVsSPY": round(sum(p["vsSPY"] for p in cl if p.get("vsSPY") is not None) / max(1, sum(1 for p in cl if p.get("vsSPY") is not None)), 2) if cl else None,
                   "open": len(op)}
    doc["summary"] = summ; doc["scoredAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    json.dump(doc, open(POS, "w"), indent=1, ensure_ascii=False)
    return summ


def main():
    now = datetime.now(CT)
    sp = load("sp500.json", {}).get("stocks", [])
    spy_rows = bars("SPY")
    if not sp or not spy_rows:
        print("No S&P 500 list or no SPY bars; keeping the old rotation.json.", file=sys.stderr); return
    frac = session_fraction(now)
    sc = [r[0] for r in spy_rows]
    spy = (100 * (sc[-1] / sc[-2] - 1), 100 * (sc[-1] / sc[-6] - 1))
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda s: (s, bars(s[0])), sp))
    stocks, by = [], {}
    for (sym, sec, name), rows in res:
        if not rows: continue
        s = stock_stats(rows, frac, spy)
        stocks.append([sym, sec, round(s["p1"], 2), round(s["rs5"], 2), round(s["rvol"], 2) if s["rvol"] else None])
        by.setdefault(sec, []).append(s)
    flow = load("rotation_flow.json", {}) or {}
    fresh = False
    try:
        fresh = (datetime.now(timezone.utc) - datetime.fromisoformat(flow["asOf"])).total_seconds() < 36 * 3600
    except Exception:
        pass
    sectors = {}
    for k in cm.ANG:
        xs = by.get(k, [])
        if not xs: continue
        rs1 = st.median(x["rs1"] for x in xs); rs5 = st.median(x["rs5"] for x in xs)
        rv = [min(x["rvol"], 5) for x in xs if x["rvol"]]
        rvol = st.median(rv) if rv else 1.0
        conf = min(max(rvol, 0.5), 2.0)
        f = (flow.get("sectors") or {}).get(k) if fresh else None
        net = f.get("net") if isinstance(f, dict) else None
        money = rs1 * conf
        agree = None
        if net is not None:
            agree = (money > 0 and rvol >= 1 and net > 0) or (money < 0 and rvol >= 1 and net < 0)
        sectors[k] = {"name": cm.NAMES[k], "n": len(xs), "rs1": round(rs1, 2), "rs5": round(rs5, 2), "rvol": round(rvol, 2),
                      "money": round(money, 2), "accel": round(rs1 - rs5 / 5, 2),
                      "breadth": round(sum(1 for x in xs if x["rs1"] > 0) / len(xs), 2),
                      "flow": net, "proof": agree}
    big = [k for k in sectors if sectors[k]["n"] >= 3]          # 1-stock sectors (gold) can't lead the ranking
    ranked = sorted(big, key=lambda k: sectors[k]["money"], reverse=True)
    m_in = [k for k in ranked if sectors[k]["money"] > 0][:3]
    m_out = [k for k in ranked[::-1] if sectors[k]["money"] < 0][:3]
    cand = [k for k in big if sectors[k]["money"] > 0 and sectors[k]["rvol"] >= 1 and sectors[k]["accel"] > 0]
    if cand:
        nxt = max(cand, key=lambda k: sectors[k]["accel"]); s = sectors[nxt]
        why = (f"{s['name']}: {s['rs1']:+.2f}% vs SPY today vs {s['rs5']:+.2f}% over 5 days, "
               f"{s['rvol']:.1f}x normal dollar volume, {int(s['breadth'] * 100)}% of its stocks beating SPY"
               + ("" if s["flow"] is None else f", options flow {'in' if s['flow'] > 0 else 'out'}") + ".")
        nxt_doc = {"sector": nxt, "name": s["name"], "why": why}
    else:
        nxt_doc = {"sector": None, "name": None, "why": "No sector is beating SPY on rising volume and speeding up right now."}
        why = nxt_doc["why"]
    live = live_needle(load("quotes.json"), load("latest.json"), load("config.json", {}))
    prev = load("rotation.json", {}) or {}
    alerts = prev.get("alerts", {}) if prev.get("alertsDate") == now.strftime("%Y-%m-%d") else {}
    hist = load("history.json", [])
    hist = hist if isinstance(hist, list) else hist.get("days", [])
    if live and hist and now.weekday() < 5 and 510 <= now.hour * 60 + now.minute <= 900:
        closed = cm.phase(hist[-1]["angle"])[0]
        if live["phase"] != closed and not alerts.get(live["phase"]):
            alerts[live["phase"]] = now.strftime("%H:%M")
            os.makedirs(os.path.join(HERE, "hq", "outbox"), exist_ok=True)
            msg = (f"🦉 Clock phase change · {now:%a %b %-d, %-I:%M %p} CT\n"
                   f"Live needle moved from {closed} (last close) into **{live['phase']}** ({live['hour']}, {live['angle']}°, clarity {live['word']}).\n"
                   f"Money in: {', '.join(sectors[k]['name'] for k in m_in) or 'none'} · out: {', '.join(sectors[k]['name'] for k in m_out) or 'none'}.\n"
                   f"Next: {why}\nMarket analysis, not advice.")
            open(os.path.join(HERE, "hq", "outbox", f"ceo-desk__{now:%Y%m%d-%H%M}-phase.md"), "w").write(msg)
    doc = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "session": "close" if frac >= 1 else f"{int(frac * 100)}% of the day",
           "source": "Yahoo daily bars, S&P 500 (GICS mapped to the 14 clock sectors); options flow from Unusual Whales via the Claude evening report",
           "spy": {"p1": round(spy[0], 2), "p5": round(spy[1], 2)}, "count": len(stocks), "live": live,
           "next": nxt_doc, "compass": compass(sectors, big, live, {k: ((load("latest.json", {}) or {}).get("sectors", {}).get(k) or {}).get("rel20") for k in sectors}, stocks, flow if fresh else None, now.date()), "in": m_in, "out": m_out, "flowAsOf": flow.get("asOf") if fresh else None,
           "sectors": sectors, "stocks": stocks, "alerts": alerts, "alertsDate": now.strftime("%Y-%m-%d")}
    if frac >= 1:
        try:
            doc["watchbook"] = score_watchbook()
        except Exception as e:
            print(f"warning: watchbook scoring failed: {e}", file=sys.stderr)
        try:
            doc["positioning"] = score_positioning()
        except Exception as e:
            print(f"warning: positioning scoring failed: {e}", file=sys.stderr)
    try:
        compass_discord(prev, doc, now, frac)
    except Exception as e:
        print(f"warning: compass discord: {e}", file=sys.stderr)
    try:
        doc["score"] = record(doc, now, frac)
    except Exception as e:
        print(f"warning: scoring failed: {e}", file=sys.stderr)
    json.dump(doc, open(OUT, "w"), separators=(",", ":"))
    print(f"rotation.json: {len(stocks)} stocks, next = {nxt_doc['sector']}, in {m_in}, out {m_out}")


if __name__ == "__main__":
    main()
