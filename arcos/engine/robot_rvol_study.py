"""Robot-side relative-volume study (Quant lab, Dec 23 2026; Pavel codes, Tara reviews).

Question (CEO priority, Dec 23): the paper robot has no options-flow check. Would a free
robot-side relative-volume gate (session cumulative volume up to the signal vs the 20 prior
sessions' average cumulative volume to the same 5-min bar) have filtered its losers (RDDT Dec 21)?

Population: every signal the robot logged in arcos/robot/YYYY-MM-DD.json (passed AND rejected),
single names + SPY/QQQ. Bars: Robinhood 5-min RTH bars (free), cached outside the repo
(only SPY/QQQ bars are kept in arcos/data/). Pass the cache path as argv[1].

Option P&L proxy (no real option history): Black-Scholes, |delta| 0.35 strike, 4 calendar
days to expiry, IV = trailing 5-day intraday realized vol of the name (prior days only, no
calibration for single names). Robot-like exits on 5-min bars: TP +50%, stop -35% (filled at
the bar's worst price if it gaps), thesis invalidation = two 5-min closes back through the
signal level, time stop 45 min if red, else out at 14:45 CT. Costs: 2% of premium round trip
(spread + fees; single-name spreads are wider than SPY/QQQ).
No look-ahead: RVOL uses only bars that closed before the signal time; entry = next bar open.
"""
import json, math, sys, glob, os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ncdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, iv, kind):
    T = max(T, 1e-6); sd = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * iv * iv * T) / sd; d2 = d1 - sd
    if kind == "C": return S * ncdf(d1) - K * ncdf(d2), ncdf(d1)
    return K * ncdf(-d2) - S * ncdf(-d1), ncdf(d1) - 1


def strike_for(S, T, iv, kind, target=0.35):
    best = None
    for j in range(-60, 61):
        K = S * (1 + j * 0.0025)
        p, d = bs(S, K, T, iv, kind)
        e = abs(abs(d) - target)
        if best is None or e < best[0]: best = (e, K)
    return best[1]


def load(cache):
    raw = json.load(open(cache)); out = {}
    for s, bars in raw.items():
        days = {}
        for t, o, h, l, c, v in bars:
            ct = datetime.strptime(t, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc).astimezone(CT)
            days.setdefault(ct.strftime("%Y-%m-%d"), []).append((ct.strftime("%H:%M"), o, h, l, c, v))
        out[s] = days
    return out


def rvol(days, d, hm):
    """cum volume of bars that CLOSED by hm (bar start <= hm-5) vs 20 prior full sessions."""
    today = [b for b in days.get(d, []) if b[0] < hm and _mins(b[0]) + 5 <= _mins(hm)]
    if not today: return None
    k = len(today)
    prior = [x for x in sorted(days) if x < d and len(days[x]) >= 70][-20:]
    if len(prior) < 10: return None
    avg = sum(sum(b[5] for b in days[x][:k]) for x in prior) / len(prior)
    return sum(b[5] for b in today) / avg if avg else None


def _mins(hm): h, m = map(int, hm.split(":")); return h * 60 + m


def iv_of(days, d):
    prior = [x for x in sorted(days) if x < d][-5:]
    r = []
    for x in prior:
        b = days[x]; r += [math.log(b[i][4] / b[i - 1][4]) for i in range(1, len(b))]
    if len(r) < 100: return None
    sd = math.sqrt(sum(z * z for z in r) / len(r))
    return max(0.10, sd * math.sqrt(78 * 252))


def sim(days, d, hm, kind, level):
    bars = days.get(d, [])
    idx = [i for i, b in enumerate(bars) if _mins(b[0]) >= _mins(hm)]
    if not idx: return None
    i0 = idx[0]; iv = iv_of(days, d)
    if iv is None: return None
    S0 = bars[i0][1]; T0 = 4 / 365
    K = strike_for(S0, T0, iv, kind); p0, _ = bs(S0, K, T0, iv, kind)
    if p0 <= 0.05: return None
    t0 = _mins(bars[i0][0]); bad = 0
    for b in bars[i0:]:
        el = _mins(b[0]) + 5 - t0; T = max(T0 - el / (60 * 24 * 365), 1e-5)
        worst = b[3] if kind == "C" else b[2]; best = b[2] if kind == "C" else b[3]
        pw = bs(worst, K, T, iv, kind)[0] / p0 - 1; pb = bs(best, K, T, iv, kind)[0] / p0 - 1
        pc = bs(b[4], K, T, iv, kind)[0] / p0 - 1
        if pw <= -0.35: return min(-0.35, pw) * 100 - 2
        if pb >= 0.50: return 50 - 2
        bad = bad + 1 if ((b[4] < level) if kind == "C" else (b[4] > level)) else 0
        if bad >= 2: return pc * 100 - 2
        if el >= 45 and pc < 0: return pc * 100 - 2
        if _mins(b[0]) + 5 >= _mins("14:45"): return pc * 100 - 2
    return pc * 100 - 2


def stats(rs):
    if not rs: return {"n": 0}
    w = [r for r in rs if r > 0]; l = [r for r in rs if r <= 0]
    return {"n": len(rs), "win": round(100 * len(w) / len(rs), 1), "exp": round(sum(rs) / len(rs), 2),
            "pf": round(sum(w) / -sum(l), 2) if l and sum(l) < 0 else None}


def main(cache):
    days = load(cache); rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "arcos", "robot", "2026-*.json"))):
        j = json.load(open(f)); d = j["date"]
        seen = set()
        for s in j["signals"]:
            key = (s["sym"], s["side"], s["t"][:4])
            if s["sym"] not in days or key in seen: continue
            seen.add(key)
            kind = "C" if s["side"] == "C" else "P"
            rv = rvol(days[s["sym"]], d, s["t"]); r = sim(days[s["sym"]], d, s["t"], kind, s["level"]["price"])
            if rv is None or r is None: continue
            rows.append({"date": d, "t": s["t"], "sym": s["sym"], "side": kind, "setup": s["setup"],
                         "pass": s.get("pass", False), "rvol": round(rv, 2), "ret": round(r, 1)})
    dates = sorted({r["date"] for r in rows}); split = dates[int(len(dates) * 0.6)]
    out = {"population": len(rows), "dates": [dates[0], dates[-1], len(dates)]}
    for name, sub in [("all", rows), ("first_60pct_days", [r for r in rows if r["date"] < split]),
                      ("last_40pct_days", [r for r in rows if r["date"] >= split]),
                      ("robot_passed", [r for r in rows if r["pass"]])]:
        out[name] = {"base": stats([r["ret"] for r in sub]),
                     "rvol>=1.0": stats([r["ret"] for r in sub if r["rvol"] >= 1.0]),
                     "rvol<1.0": stats([r["ret"] for r in sub if r["rvol"] < 1.0]),
                     "rvol>=1.5": stats([r["ret"] for r in sub if r["rvol"] >= 1.5])}
    out["split"] = split
    out["passed_trades"] = [r for r in rows if r["pass"]]
    q = sorted(rows, key=lambda r: r["rvol"]); n = len(q)
    out["rvol_quintiles"] = [dict(stats([r["ret"] for r in q[k * n // 5:(k + 1) * n // 5]]),
                                  rvol_lo=q[k * n // 5]["rvol"], rvol_hi=q[(k + 1) * n // 5 - 1]["rvol"]) for k in range(5)]
    json.dump(out, open(os.path.join(ROOT, "arcos", "engine", "robot_rvol_study.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "passed_trades"}, indent=1))
    for r in out["passed_trades"]: print(r)


if __name__ == "__main__":
    main(sys.argv[1])
