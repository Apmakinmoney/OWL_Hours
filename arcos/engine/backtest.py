"""ARCOS engine backtest (Quant lab: Pavel codes, Tara reviews).

Simulates the LIVE rulebook and ONE-CHANGE candidates on the same days,
0DTE SPY/QQQ, entries/exits on 5-minute bars (arcos/data/*_5m.csv).

Option P&L: NO real option history is used. Each trade is priced with
Black-Scholes from the underlying: strike picked at |delta| ~0.35 at entry,
IV = 0.58 x trailing 5-day intraday realized vol
(prior days only; 0.58 calibrated to the implied vol of two real Dec 2 fills), T = minutes to
the 15:00 CT close. Gamma and theta decay come from the repricing.
Costs (registry gates.costs): half the bid-ask spread each side, $0.03 per
contract per side, 1-tick ($0.01) extra slippage on stop/trail exits.

What is NOT modelled (no history for it): NCP/NPP flow confirm, Owl lean
(clock filter is off per CEO, Dec 2), CPI/jobs-morning sit-outs,
Level-2 book. Results are a price-only proxy of the live rules.

Run: python3 arcos/engine/backtest.py  -> writes arcos/engine/results.json
"""
import csv, json, math, os, random, sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, "arcos", "data")
CT = ZoneInfo("America/Chicago")

SPREAD = {"SPY": 0.02, "QQQ": 0.03}      # assumed 0DTE bid-ask, $/share
FEE = 0.03 / 100                          # $0.03/contract/side in $/share
TICK = 0.01
FOMC_2026 = {"2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
             "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09"}

LIVE = {  # v1.7 (live since 2026-12-03, CEO). Price-testable params from registry.versions["v1.7"].
    # TP +50 (limit); stop ladder: -35 arms a -40 stop order, gap through -50 = market out;
    # floor ladder +20 -> breakeven, +35 -> +15; green 0DTE sold at 12:00; 12:50 close-out;
    # ORB = retest only (v1.3 promoted); after a +50% winner later trades that day use a -20% stop.
    "id": "v1.7", "tp": 50, "stop": -40, "emergency": -50,
    "floors": [(20, 0), (35, 15)], "noon_green": "12:00",
    "after_big_win_stop": -20,
    "entry_start": "08:45", "entry_end": "12:00", "force_close": "12:50",
    "max_trades": 2, "day_stop": -50, "or_minutes": 15, "orb_mode": "retest",
    "delta": 0.35,
}


def variant(**kw):
    v = dict(LIVE); v.update(kw); return v


CANDIDATES = {   # one change per candidate vs LIVE
    "v1.8": variant(id="v1.8", pd_mode="retest"),   # Dec 7 2026: prior-day high/low entries on a retest only
    "v1.9": variant(id="v1.9", entry_start="09:00"),  # Dec 9 2026: no entries before 09:00 CT (first decision on the 08:55-09:00 bar close)
    "v1.10": variant(id="v1.10", vwap_closes=2),  # Dec 11 2026: VWAP reclaim/reject needs 2 straight 5-min closes beyond VWAP
    "v1.11": variant(id="v1.11", vwap_skip_first=True),  # Dec 14 2026: ignore the FIRST VWAP cross of the session (after entry_start); later crosses trade as live
    "v1.12": variant(id="v1.12", delta=0.50),
    "v1.13": variant(id="v1.13", entry_end="11:00"),
    "v1.14": variant(id="v1.14", rvol_min=1.0),
    "v1.17": variant(id="v1.17", trend_sma=20),  # Dec 30 2026: daily-trend alignment (free robot-side flow stand-in): calls only when the prior close > 20-day SMA of prior closes, puts only when below; pre-stated, no tuning
    "v1.15": variant(id="v1.15", or_atr_min=0.25),  # Dec 28 2026: skip a symbol's 0DTE entries for the day when its 15-min opening range < 0.25 x 14-day ATR (prior days only); OR is complete at 08:45 CT = first entry time, so no look-ahead  # Dec 23 2026: skip entries when session relative volume at the signal bar < 1.0x (cum. volume to that bar vs 20 prior sessions' avg to the same bar); free robot-side stand-in for the flow check  # Dec 18 2026: no new 0DTE entries after 11:00 CT (last decision on the 10:55-11:00 bar close); exits unchanged  # Dec 16 2026: buy ~0.50-delta (ATM) 0DTE instead of ~0.35 so one noisy 5-min bar is less likely to hit the -40% stop
}


# ---------------------------------------------------------------- data
def load_bars(sym):
    days = {}
    with open(os.path.join(DATA, f"{sym}_5m.csv")) as f:
        for r in csv.DictReader(f):
            t = datetime.strptime(r["t_utc"], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc).astimezone(CT)
            d = t.strftime("%Y-%m-%d")
            days.setdefault(d, []).append({
                "hm": t.strftime("%H:%M"), "o": float(r["o"]), "h": float(r["h"]),
                "l": float(r["l"]), "c": float(r["c"]), "v": float(r["v"])})
    return days


def load_daily(sym):
    out = []
    with open(os.path.join(DATA, f"{sym}_1d.csv")) as f:
        for r in csv.DictReader(f):
            out.append((r["date"], float(r["h"]), float(r["l"]), float(r["c"])))
    return out


def hm_add(hm, mins):
    h, m = map(int, hm.split(":")); t = h * 60 + m + mins
    return f"{t // 60:02d}:{t % 60:02d}"


def mins_between(a, b):
    ha, ma = map(int, a.split(":")); hb, mb = map(int, b.split(":"))
    return (hb * 60 + mb) - (ha * 60 + ma)


# ---------------------------------------------------------------- pricing
def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, iv, kind):
    T = max(T, 1e-6)
    sd = iv * math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * iv * iv * T) / sd
    d2 = d1 - sd
    if kind == "C":
        return S * ncdf(d1) - K * ncdf(d2), ncdf(d1)
    return K * ncdf(-d2) - S * ncdf(-d1), ncdf(d1) - 1


def t_years(hm_now):
    left = max(mins_between(hm_now, "15:00"), 1)
    return left / (390 * 252)


def pick_strike(S, T, iv, kind, target):
    best = None
    base = round(S)
    for k in range(base - 25, base + 26):
        p, d = bs(S, k, T, iv, kind)
        if p < 0.05:
            continue
        err = abs(abs(d) - target)
        if best is None or err < best[0]:
            best = (err, k)
    return best[1] if best else base


# ---------------------------------------------------------------- signals
def rvol_profile(intraday_sym, date, n=20):
    """Avg cumulative volume by bar index over the n prior FULL sessions (prior days only: no look-ahead)."""
    prior = [d for d in sorted(intraday_sym) if d < date and len(intraday_sym[d]) >= 70][-n:]
    if len(prior) < 10:
        return None
    m = min(len(intraday_sym[d]) for d in prior)
    prof = [0.0] * m
    for d in prior:
        cv = 0.0
        for k in range(m):
            cv += intraday_sym[d][k]["v"]; prof[k] += cv / len(prior)
    return prof


def day_signals(bars, prev, cfg, prof=None):
    """Yield (bar_index, kind, trigger) using ONLY bars[0..i] and prior-day data.
    Entry happens at bars[i+1].open (decision on the close of bar i)."""
    n_or = cfg["or_minutes"] // 5
    if len(bars) < n_or + 2:
        return []
    orh = max(b["h"] for b in bars[:n_or]); orl = min(b["l"] for b in bars[:n_or])
    pdh, pdl = prev
    sigs = []
    cum_pv = cum_v = 0.0
    vwaps = []
    for i, b in enumerate(bars):
        tp_ = (b["h"] + b["l"] + b["c"]) / 3
        cum_pv += tp_ * b["v"]; cum_v += b["v"]
        vwaps.append(cum_pv / cum_v if cum_v else b["c"])
    vwap_crosses = 0
    pending = {}  # retest mode: level -> (kind, trigger, bar of break)
    first_eligible = None
    for i in range(n_or, len(bars) - 1):
        b = bars[i]
        end_hm = hm_add(b["hm"], 5)          # bar i closes at end_hm
        if end_hm < cfg["entry_start"]:
            continue
        if end_hm > cfg["entry_end"]:
            break
        if first_eligible is None:
            first_eligible = i
        pc = bars[i - 1]["c"]; c = b["c"]; vw = vwaps[i]; pvw = vwaps[i - 1]
        vol_ok = b["v"] >= sum(x["v"] for x in bars[max(0, i - 6):i]) / max(1, min(6, i))
        cands = []
        def crossed_up(lv): return c > lv and (pc <= lv or i == first_eligible)
        def crossed_dn(lv): return c < lv and (pc >= lv or i == first_eligible)
        # ORB
        if cfg["orb_mode"] == "break":
            if crossed_up(orh): cands.append(("C", "orb"))
            if crossed_dn(orl): cands.append(("P", "orb"))
        else:  # retest: break first, then enter on a bar that tags the level and closes back beyond it
            if crossed_up(orh) and "orh" not in pending: pending["orh"] = ("C", i)
            if crossed_dn(orl) and "orl" not in pending: pending["orl"] = ("P", i)
            band = 0.0005
            if "orh" in pending:
                k, i0 = pending["orh"]
                if i > i0 and i - i0 <= 6 and b["l"] <= orh * (1 + band) and c > orh:
                    cands.append(("C", "orb_retest")); pending["orh"] = ("done", 10**9)
            if "orl" in pending:
                k, i0 = pending["orl"]
                if i > i0 and i - i0 <= 6 and b["h"] >= orl * (1 - band) and c < orl:
                    cands.append(("P", "orb_retest")); pending["orl"] = ("done", 10**9)
        # prior-day high/low break
        if cfg.get("pd_mode", "break") == "break":
            if crossed_up(pdh): cands.append(("C", "pdh"))
            if crossed_dn(pdl): cands.append(("P", "pdl"))
        else:  # retest (v1.8 candidate): break first, then a bar within 30 min tags the level and closes back beyond it
            if crossed_up(pdh) and "pdh" not in pending: pending["pdh"] = ("C", i)
            if crossed_dn(pdl) and "pdl" not in pending: pending["pdl"] = ("P", i)
            band = 0.0005
            if "pdh" in pending:
                k, i0 = pending["pdh"]
                if i > i0 and i - i0 <= 6 and b["l"] <= pdh * (1 + band) and c > pdh:
                    cands.append(("C", "pdh_retest")); pending["pdh"] = ("done", 10**9)
            if "pdl" in pending:
                k, i0 = pending["pdl"]
                if i > i0 and i - i0 <= 6 and b["h"] >= pdl * (1 - band) and c < pdl:
                    cands.append(("P", "pdl_retest")); pending["pdl"] = ("done", 10**9)
        # VWAP reclaim / reject
        if cfg.get("vwap_closes", 1) == 1:
            vc = []
            if c > vw and pc <= pvw: vc.append(("C", "vwap_reclaim"))
            if c < vw and pc >= pvw: vc.append(("P", "vwap_reject"))
            if vc and cfg.get("vwap_skip_first"):   # v1.11: first cross since entry_start is skipped (uses only bars <= i)
                vwap_crosses += 1
                if vwap_crosses == 1: vc = []
            cands += vc
        elif i >= 2:  # v1.10 candidate: need 2 straight 5-min closes beyond VWAP (skip the first-bar cross)
            ppc = bars[i - 2]["c"]; ppvw = vwaps[i - 2]
            if c > vw and pc > pvw and ppc <= ppvw: cands.append(("C", "vwap_reclaim2"))
            if c < vw and pc < pvw and ppc >= ppvw: cands.append(("P", "vwap_reject2"))
        if cfg.get("rvol_min") and prof and i < len(prof) and prof[i] > 0:   # v1.14: relative-volume gate (bars <= i only)
            if sum(x["v"] for x in bars[:i + 1]) / prof[i] < cfg["rvol_min"]:
                cands = []
        for kind, trig in cands:
            trend_ok = (c > vw) if kind == "C" else (c < vw)
            if trend_ok and vol_ok:
                sigs.append((i, kind, trig))
                break
    return sigs


# ---------------------------------------------------------------- simulation
def sim_trade(bars, i_sig, kind, sym, iv, cfg, stop_pct=None):
    e = bars[i_sig + 1]
    hm0 = e["hm"]; S0 = e["o"]; T0 = t_years(hm0)
    K = pick_strike(S0, T0, iv, kind, cfg["delta"])
    mark0, _ = bs(S0, K, T0, iv, kind)
    half = SPREAD[sym] / 2
    cost = mark0 + half + FEE
    stop_pct = cfg["stop"] if stop_pct is None else stop_pct
    tp_px = cost * (1 + cfg["tp"] / 100)
    st_px = cost * (1 + stop_pct / 100)
    emerg_px = cost * (1 + cfg.get("emergency", stop_pct) / 100)
    floors = cfg.get("floors") or [(cfg.get("trail_trigger", 20), cfg.get("trail_floor", 10))]
    floor_px = None
    exit_px = None; reason = None; exit_hm = None
    for j in range(i_sig + 1, len(bars)):
        b = bars[j]
        end_hm = hm_add(b["hm"], 5)
        T = t_years(end_hm)
        hi_S, lo_S = (b["h"], b["l"]) if kind == "C" else (b["l"], b["h"])
        fav, _ = bs(hi_S, K, T, iv, kind)
        adv, _ = bs(lo_S, K, T, iv, kind)
        if j == i_sig + 1:  # entry bar: only path after the open; be conservative
            fav = max(min(fav, bs(b["c"], K, T, iv, kind)[0]), 0)
        bid_fav = fav - half; bid_adv = adv - half
        stop_now = floor_px if floor_px is not None else st_px
        if bid_adv <= stop_now:   # adverse first (conservative)
            px = stop_now - TICK
            if floor_px is None and bid_adv < emerg_px:   # traded through -50: market out at the bar's worst bid
                px = max(bid_adv, 0.0)
            exit_px = px; reason = "floor" if floor_px is not None else "stop"; exit_hm = end_hm; break
        if bid_fav >= tp_px:
            exit_px = tp_px; reason = "tp"; exit_hm = end_hm; break
        for trig, fl in floors:   # floor ladder (checked on the bar's best bid)
            if bid_fav >= cost * (1 + trig / 100):
                fp = cost * (1 + fl / 100)
                floor_px = fp if floor_px is None else max(floor_px, fp)
        bid_c = bs(b["c"], K, T, iv, kind)[0] - half
        if cfg.get("noon_green") and end_hm >= cfg["noon_green"] and bid_c > cost:
            exit_px = bid_c; reason = "noon_green"; exit_hm = end_hm; break
        if end_hm >= cfg["force_close"]:
            exit_px = max(bid_c, 0.0); reason = "time"; exit_hm = end_hm; break
    if exit_px is None:
        b = bars[-1]; m, _ = bs(b["c"], K, t_years("15:00"), iv, kind)
        exit_px = max(m - half, 0.0); reason = "eod"; exit_hm = "15:00"
    proceeds = max(exit_px - FEE, 0.0)
    return {"sym": sym, "kind": kind, "K": K, "entry_hm": hm0, "exit_hm": exit_hm,
            "cost": round(cost, 3), "exit": round(proceeds, 3),
            "ret_pct": round((proceeds / cost - 1) * 100, 2), "reason": reason}


IV_CAL = 0.58  # calibrated: implied vol of real Dec 2 fills (SPY 735P 0.81, QQQ 663P 1.26) / 5-day intraday RV


def realized_iv(intraday_sym, date):
    """IV proxy = IV_CAL x trailing 5-day intraday (5-min) realized vol, prior days only."""
    prior = [d for d in sorted(intraday_sym) if d < date][-5:]
    r = []
    for d in prior:
        b = intraday_sym[d]
        r += [math.log(b[i]["c"] / b[i - 1]["c"]) for i in range(1, len(b))]
    if len(r) < 100:
        return 0.15
    sd = math.sqrt(sum(x * x for x in r) / len(r))
    return max(0.06, IV_CAL * sd * math.sqrt(78 * 252))


def atr14(daily, date, n=14):
    """14-day average true range from PRIOR daily bars only."""
    prior = [(h, l, c) for d, h, l, c in daily if d < date][-(n + 1):]
    if len(prior) < n + 1:
        return None
    trs = [max(h - l, abs(h - prior[k - 1][2]), abs(l - prior[k - 1][2])) for k, (h, l, c) in enumerate(prior) if k > 0]
    return sum(trs) / len(trs)


def or_atr_ratio(bars, daily, date, or_minutes=15):
    a = atr14(daily, date)
    n = or_minutes // 5
    if not a or len(bars) < n:
        return None
    return (max(b["h"] for b in bars[:n]) - min(b["l"] for b in bars[:n])) / a


def trend_side(daily, date, n=20):
    """v1.17: 'C' if the PRIOR close is above the n-day SMA of prior closes, 'P' if below (prior days only)."""
    closes = [c for d, h, l, c in daily if d < date][-n:]
    if len(closes) < n:
        return None
    return "C" if closes[-1] > sum(closes) / n else "P"


def prev_hl(daily, date):
    prior = [(h, l) for d, h, l, c in daily if d < date]
    return prior[-1] if prior else None


def run(cfg, intraday, daily, dates):
    trades = []
    for d in dates:
        if d in FOMC_2026:
            continue
        day_cands = []
        for sym in ("SPY", "QQQ"):
            bars = intraday[sym].get(d)
            if not bars or len(bars) < 70:      # skip half days / gaps
                continue
            prev = prev_hl(daily[sym], d)
            if not prev:
                continue
            prof = rvol_profile(intraday[sym], d) if cfg.get("rvol_min") else None
            if cfg.get("or_atr_min"):   # v1.15: opening-range quality gate (OR bars end 08:45 CT, before any entry)
                q = or_atr_ratio(bars, daily[sym], d, cfg["or_minutes"])
                if q is not None and q < cfg["or_atr_min"]:
                    continue
            side = trend_side(daily[sym], d, cfg["trend_sma"]) if cfg.get("trend_sma") else None
            for (i, kind, trig) in day_signals(bars, prev, cfg, prof):
                if side and kind != side:   # v1.17: trade only with the daily trend
                    continue
                day_cands.append((bars[i]["hm"], sym, i, kind, trig))
        day_cands.sort()
        n = 0; day_ret = 0.0; busy_until = "00:00"; big_win = False
        for hm, sym, i, kind, trig in day_cands:
            if n >= cfg["max_trades"] or day_ret <= cfg["day_stop"]:
                break
            if hm < busy_until:          # one position at a time
                continue
            bars = intraday[sym][d]
            iv = realized_iv(intraday[sym], d)
            sp = cfg["after_big_win_stop"] if (cfg.get("after_big_win_stop") and big_win) else None
            t = sim_trade(bars, i, kind, sym, iv, cfg, sp)
            t.update({"date": d, "trigger": trig})
            trades.append(t); n += 1; day_ret += t["ret_pct"]
            big_win = big_win or t["ret_pct"] >= 50
            busy_until = t["exit_hm"]
    return trades


# ---------------------------------------------------------------- metrics
UNIT = 100.0      # $ premium per trade
ACCOUNT = 1000.0  # DD = peak-to-trough $ as % pts of a $1,000 account, $100 premium/trade


def max_dd(rets):
    eq = ACCOUNT; pk = ACCOUNT; dd = 0.0
    for r in rets:
        eq += UNIT * r / 100; pk = max(pk, eq); dd = min(dd, (eq - pk) / ACCOUNT * 100)
    return dd


def metrics(trades, dates):
    rets = [t["ret_pct"] for t in trades]
    n = len(rets)
    if n == 0:
        return {"trades": 0}
    wins = [r for r in rets if r > 0]; losses = [r for r in rets if r <= 0]
    gp = sum(wins); gl = -sum(losses)
    by_day = {d: 0.0 for d in dates}
    for t in trades:
        by_day[t["date"]] = by_day.get(t["date"], 0) + UNIT * t["ret_pct"] / 100
    dv = list(by_day.values())
    mu = sum(dv) / len(dv); sd = math.sqrt(sum((x - mu) ** 2 for x in dv) / max(1, len(dv) - 1))
    return {
        "trades": n, "win_rate": round(100 * len(wins) / n, 1),
        "avg_win_pct": round(gp / len(wins), 1) if wins else 0.0,
        "avg_loss_pct": round(-gl / len(losses), 1) if losses else 0.0,
        "expectancy_pct": round(sum(rets) / n, 2),
        "expectancy_usd_per_100": round(sum(rets) / n, 2),
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "sharpe_daily_ann": round(mu / sd * math.sqrt(252), 2) if sd > 0 else None,
        "max_dd_pct": round(max_dd(rets), 1),
        "total_usd_per_100": round(sum(rets), 1),
    }


def mc_dd(trades, n=1000, seed=7):
    rng = random.Random(seed); rets = [t["ret_pct"] for t in trades]; out = []
    for _ in range(n):
        rng.shuffle(rets); out.append(max_dd(rets))
    out.sort()
    return round(out[int(0.05 * n)], 1)  # 5th percentile (worst 5%)


def compare(live_tr, cand_tr, dates, gates):
    split = dates[int(len(dates) * 0.7)]
    ins = [d for d in dates if d < split]; oos = [d for d in dates if d >= split]
    sel = lambda tr, ds: [t for t in tr if t["date"] in set(ds)]
    full_l, full_c = metrics(live_tr, dates), metrics(cand_tr, dates)
    oos_l, oos_c = metrics(sel(live_tr, oos), oos), metrics(sel(cand_tr, oos), oos)
    k = 5; w = len(dates) // k; wins = 0; rows = []
    for x in range(k):
        ds = dates[x * w:(x + 1) * w if x < k - 1 else len(dates)]
        ml, mc = metrics(sel(live_tr, ds), ds), metrics(sel(cand_tr, ds), ds)
        el, ec = ml.get("expectancy_pct", 0), mc.get("expectancy_pct", 0)
        beat = ec > el; wins += beat
        rows.append({"from": ds[0], "to": ds[-1], "live_exp": el, "cand_exp": ec, "beat": beat})
    mc_l, mc_c = mc_dd(live_tr), mc_dd(cand_tr)
    pf = lambda m: m.get("profit_factor") or 0
    enough = full_c["trades"] >= gates["min_backtest_trades"]
    checks = {
        "min_trades": enough,
        "beats_expectancy": full_c.get("expectancy_pct", -1e9) > full_l.get("expectancy_pct", 0),
        "beats_pf": pf(full_c) > pf(full_l),
        "dd_ok": full_c.get("max_dd_pct", -1e9) >= full_l.get("max_dd_pct", 0) - gates["max_drawdown_not_worse_by_pts"],
        "oos": oos_c.get("expectancy_pct", -1e9) > oos_l.get("expectancy_pct", 0) and pf(oos_c) > pf(oos_l),
        "walk_forward": wins >= 3,
        "monte_carlo": mc_c >= mc_l - 5,
    }
    return {
        "metrics": {"live": full_l, "candidate": full_c},
        "validation": {
            "oos": {"split": split, "live": oos_l, "candidate": oos_c, "pass": checks["oos"]},
            "walk_forward": {"windows": rows, "candidate_wins": wins, "pass": checks["walk_forward"]},
            "monte_carlo": {"shuffles": 1000, "live_dd_p5": mc_l, "cand_dd_p5": mc_c, "pass": checks["monte_carlo"]},
        },
        "checks": checks,
        "passes_all": all(checks.values()),
        "verdict": ("insufficient data" if not enough else ("PASS" if all(checks.values()) else "FAIL")),
    }


def main(only_date=None):
    reg = json.load(open(os.path.join(ROOT, "arcos", "registry.json")))
    gates = reg["gates"]
    intraday = {s: load_bars(s) for s in ("SPY", "QQQ")}
    daily = {s: load_daily(s) for s in ("SPY", "QQQ")}
    dates = sorted(set(intraday["SPY"]) & set(intraday["QQQ"]))
    dates = dates[1:]  # need a prior day
    if only_date:
        for cfg in [LIVE] + list(CANDIDATES.values()):
            print(cfg["id"], json.dumps(run(cfg, intraday, daily, [only_date])))
        return
    live_tr = run(LIVE, intraday, daily, dates)
    out = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "sample": {"from": dates[0], "to": dates[-1], "days": len(dates)},
           "pricing": "Black-Scholes from underlying 5-min bars (no real option history); delta 0.35 strike, IV = 0.58x trailing 5-day intraday RV (calibrated to 2 real fills)",
           "live": LIVE["id"], "results": {}}
    for cid, cfg in CANDIDATES.items():
        cand_tr = run(cfg, intraday, daily, dates)
        res = compare(live_tr, cand_tr, dates, gates)
        res["change"] = {k: v for k, v in cfg.items() if LIVE.get(k) != v and k != "id"}
        out["results"][cid] = res
    out["live_trades_tail"] = live_tr[-10:]
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(json.dumps({c: {"m": r["metrics"], "checks": r["checks"], "verdict": r["verdict"]} for c, r in out["results"].items()}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
