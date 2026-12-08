"""Gold Compass backtest (5.1.19). Writes compass_backtest.json and a Discord summary to #quant-lab.

Question: which weights would have picked sector ETFs that went UP (the CEO's win rule), at +1, +5 and +20 trading days?
Data: 2 years of Yahoo daily bars for the 14 clock-sector ETFs and SPY. Every signal is rebuilt each day from prices that
existed on that day only (no look-ahead). Signals that have no history here (big call buying, breadth, catalysts, clock fit)
are held neutral, so this tests the price/volume half of the compass; the flow half can only be judged live.
Method: walk-forward. Weights are chosen on the first half of the days and judged on the second half (out of sample).
Base rates for comparison: how often SPY went up, and how often a random sector went up, over the same days.
"""
import itertools, json, os, random, statistics as st, sys, time, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ETF = json.load(open(os.path.join(HERE, "config.json")))["sectors"]
UA = {"User-Agent": "Mozilla/5.0 (OwlHours compass backtest)"}
H = {"day": 1, "swing": 5, "wave": 20}
FEATS = ("money", "accel", "trend", "trend20", "rvol")


def bars(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2y&interval=1d"
    for a in range(3):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            return {datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"): (c, v) for t, c, v in zip(r["timestamp"], q["close"], q["volume"]) if c}
        except Exception as e:
            print(f"retry {sym}: {e}", file=sys.stderr); time.sleep(2 + 3 * a)
    return {}


def main():
    data = {k: bars(e) for k, e in ETF.items()}; spy = bars("SPY")
    days = sorted(spy)
    ks = [k for k in ETF if len(data[k]) > 200]
    rows = []  # per day: features per sector and forward returns
    for i in range(25, len(days) - 1):
        d = days[i]; ok = [k for k in ks if all(days[j] in data[k] for j in range(i - 21, i + 1))]
        if len(ok) < 8 or any(days[j] not in spy for j in range(i - 21, i + 1)): continue
        c = lambda k, j: data[k][days[j]][0]; v = lambda k, j: data[k][days[j]][1] or 0
        sp = lambda j: spy[days[j]][0]
        f = {}
        for k in ok:
            rs1 = (c(k, i) / c(k, i - 1) - sp(i) / sp(i - 1)) * 100
            rs5 = (c(k, i) / c(k, i - 5) - sp(i) / sp(i - 5)) * 100
            rs20 = (c(k, i) / c(k, i - 20) - sp(i) / sp(i - 20)) * 100
            avg = st.mean(v(k, j) for j in range(i - 20, i)) or 1
            rv = (v(k, i) or 0) / avg
            f[k] = {"money": rs1 * min(max(rv, 0.5), 2), "accel": rs1 - rs5 / 5, "trend": rs5, "trend20": rs20, "rvol": rv}
        fwd = {h: {k: (data[k][days[i + n]][0] / c(k, i) - 1) for k in ok if i + n < len(days) and days[i + n] in data[k]} for h, n in H.items()}
        spyf = {h: (spy[days[i + n]][0] / sp(i) - 1) if i + n < len(days) else None for h, n in H.items()}
        rows.append({"d": d, "f": f, "fwd": fwd, "spy": spyf})

    def ranks(f):
        out = {}
        for x in FEATS:
            o = sorted(f, key=lambda k: f[k][x]); n = len(o) - 1 or 1
            out[x] = {k: j / n for j, k in enumerate(o)}
        return out
    R = [ranks(r["f"]) for r in rows]

    def evaluate(w, h, idx):
        wins = n = 0; rets = []
        for i in idx:
            r = rows[i]; fw = r["fwd"][h]
            if not fw: continue
            lead = max(fw, key=lambda k: sum(w.get(x, 0) * R[i][x][k] for x in FEATS))
            n += 1; wins += fw[lead] > 0; rets.append(fw[lead] * 100)
        return {"n": n, "rate": round(wins / n, 3) if n else None, "avg": round(st.mean(rets), 3) if rets else None}

    def base(h, idx):
        sp = [rows[i]["spy"][h] for i in idx if rows[i]["spy"][h] is not None]
        rnd = [st.mean(1 if v > 0 else 0 for v in rows[i]["fwd"][h].values()) for i in idx if rows[i]["fwd"][h]]
        return {"spyUp": round(sum(1 for x in sp if x > 0) / len(sp), 3) if sp else None, "randomSectorUp": round(st.mean(rnd), 3) if rnd else None}

    live = {"day": {"money": 0.22, "accel": 0.22, "rvol": 0.12},
            "swing": {"money": 0.17, "accel": 0.17, "trend": 0.11, "rvol": 0.07},
            "wave": {"trend": 0.22, "trend20": 0.22, "money": 0.05}}
    grid = [dict(zip(FEATS, c)) for c in itertools.product((0, 1, 2), repeat=len(FEATS)) if any(c)]
    out = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "days": len(rows),
           "from": rows[0]["d"] if rows else None, "to": rows[-1]["d"] if rows else None, "horizons": {},
           "note": "Price/volume signals only; big call buying, breadth, catalysts and clock fit have no history here. Walk-forward: tuned on the first half, judged on the second."}
    half = len(rows) // 2; train, test = range(0, half), range(half, len(rows))
    for h in H:
        best = sorted(grid, key=lambda w: (evaluate(w, h, train)["rate"] or 0), reverse=True)[:5]
        singles = {x: evaluate({x: 1}, h, test) for x in FEATS}
        out["horizons"][h] = {"liveWeights": {"weights": live[h], "test": evaluate(live[h], h, test), "train": evaluate(live[h], h, train)},
                              "bestOnTrain": [{"weights": w, "train": evaluate(w, h, train), "test": evaluate(w, h, test)} for w in best],
                              "singleSignalTest": singles, "baseTest": base(h, test)}
    json.dump(out, open(os.path.join(HERE, "compass_backtest.json"), "w"), indent=1)
    ob = os.path.join(HERE, "hq", "outbox"); os.makedirs(ob, exist_ok=True)
    L = [f"🧭 Gold Compass backtest · {out['from']} to {out['to']} · {out['days']} days (price/volume signals only)"]
    for h, v in out["horizons"].items():
        lw, b, bt = v["liveWeights"]["test"], v["baseTest"], v["bestOnTrain"][0]
        L.append(f"**{h}**: live weights {lw['rate']} right (avg {lw['avg']}%) · best tuned {bt['test']['rate']} out of sample · SPY up {b['spyUp']} · random sector up {b['randomSectorUp']}")
    L.append("Research only. Flow, breadth and catalysts are judged live, not here.")
    open(os.path.join(ob, f"quant-lab__{datetime.now():%Y%m%d}-compass-backtest.md"), "w").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
