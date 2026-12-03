"""Quinn Live: 1-minute prices for ARCOS during its trading windows. Free (GitHub Actions + Finnhub free plan).

Runs inside one GitHub Actions job per window and loops once a minute:
  morning window  8:20-10:50 CT (ARCOS momentum window + 10:30 re-check)
  midday window  11:10-12:55 CT (ARCOS 11:15 manage run + 12:50 close-out)
Each minute it fetches Finnhub quotes for SPY, QQQ, the CEO's pattern-watch names and the top 3 names in the
rotation robot's NEXT sector; every 5th minute it also sweeps all S&P 500 stocks (Yahoo, batched) and flags the
movers (top up/down, fastest 15-min moves, new highs/lows of the day, beating their sector) for ARCOS; keeps a 1-minute price
path since the window opened, and force-pushes ONE file (live/quotes_live.json) to the separate `live` branch as a
single commit with no history. Nothing lands on main, so the website, Tess and the Discord bridge are not triggered.

ARCOS reads it with:  git fetch origin live && git show origin/live:live/quotes_live.json
Needs FINNHUB_API_KEY. Standard library only.
"""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = os.environ.get("FINNHUB_API_KEY", "")
WINDOWS = [((8, 20), (10, 50)), ((11, 10), (12, 55))]   # 4.9.9: midday from 11:10 (ARCOS midday run is 11:15)
MAX_LEAD_MIN = 45          # a run that fires up to 30 min early waits for its window; earlier than that it exits
PATH_MAX = 160             # minutes of path kept per symbol


def symbols():
    syms = ["SPY", "QQQ"]
    try:
        w = json.load(open(os.path.join(HERE, "arcos", "ceo_watch.json")))
        syms += w.get("pattern_watch", {}).get("symbols", [])
    except Exception as e:
        print(f"warning: no pattern_watch list ({e})", file=sys.stderr)
    try:   # follow the rotation pick: the 3 strongest names (vs SPY, on volume) in today's NEXT sector
        r = json.load(open(os.path.join(HERE, "rotation.json")))
        nx = (r.get("next") or {}).get("sector")
        if nx:
            st = sorted([x for x in r.get("stocks", []) if x[1] == nx], key=lambda x: (x[2], x[4] or 0), reverse=True)
            syms += [x[0] for x in st[:3]]
    except Exception as e:
        print(f"warning: no rotation pick ({e})", file=sys.stderr)
    return list(dict.fromkeys(s.upper() for s in syms))[:14]   # cap: stays far under 60 calls a minute


def fetch(sym):
    with urllib.request.urlopen(f"https://finnhub.io/api/v1/quote?symbol={sym}&token={KEY}", timeout=15) as r:
        d = json.load(r)
    if not isinstance(d.get("c"), (int, float)) or d["c"] <= 0:
        raise ValueError(f"no price: {d}")
    return d


UA = {"User-Agent": "Mozilla/5.0 (OwlHours Quinn Live)"}


def sweep_500():
    """All S&P 500 names in ~26 batched Yahoo spark requests (5-min bars, today). Flags movers for ARCOS."""
    try:
        sp = json.load(open(os.path.join(HERE, "sp500.json")))["stocks"]
    except Exception as e:
        print(f"warning: no sp500.json ({e})", file=sys.stderr); return None
    try:   # 4.8: the ARCOS universe adds non-S&P names (SPCX, NBIS, ASML, TSM) to the sweep
        u = json.load(open(os.path.join(HERE, "arcos", "universe.json")))
        have = {x[0] for x in sp}
        sp = sp + [[t, u.get("extra_sectors", {}).get(t, "TECH"), t] for t in u.get("stocks", []) if t not in have]
    except Exception:
        pass
    sec = {x[0]: x[1] for x in sp}
    rows = {}
    syms = [x[0] for x in sp] + ["SPY"]
    for i in range(0, len(syms), 20):
        chunk = ",".join(t.replace(".", "-") for t in syms[i:i + 20])
        url = f"https://query1.finance.yahoo.com/v7/finance/spark?symbols={chunk}&range=1d&interval=5m"
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())
            for res in (d.get("spark") or {}).get("result") or []:
                r = (res.get("response") or [{}])[0]
                c = [x for x in ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [] if x is not None]
                pc = (r.get("meta") or {}).get("chartPreviousClose") or (r.get("meta") or {}).get("previousClose")
                if len(c) >= 2 and pc:
                    rows[res["symbol"].replace("-", ".")] = (c, pc)
        except Exception as e:
            print(f"warning: spark batch {i // 20}: {e}", file=sys.stderr)
        time.sleep(0.25)
    if "SPY" not in rows or len(rows) < 100:
        return {"ok": False, "count": len(rows), "note": "S&P 500 sweep unavailable this round"}
    spy = 100 * (rows["SPY"][0][-1] / rows["SPY"][1] - 1)
    st = []
    for t, (c, pc) in rows.items():
        if t == "SPY": continue
        pct = 100 * (c[-1] / pc - 1)
        hod = c[-1] >= max(c) and len(c) > 3 and max(c[:-1]) < c[-1]
        lod = c[-1] <= min(c) and len(c) > 3 and min(c[:-1]) > c[-1]
        m15 = 100 * (c[-1] / c[-4] - 1) if len(c) >= 4 else 0
        st.append((t, sec.get(t), round(pct, 2), round(pct - spy, 2), round(m15, 2), hod, lod))
    secmed = {}
    for x in st:
        secmed.setdefault(x[1], []).append(x[2])
    secmed = {k: sorted(v)[len(v) // 2] for k, v in secmed.items()}
    pick = lambda xs: [{"sym": x[0], "sector": x[1], "pct": x[2], "vsSPY": x[3], "m15": x[4]} for x in xs]
    return {"ok": True, "count": len(st), "spy": round(spy, 2),
            "up": pick(sorted(st, key=lambda x: -x[2])[:10]), "down": pick(sorted(st, key=lambda x: x[2])[:10]),
            "fast15": pick(sorted(st, key=lambda x: -abs(x[4]))[:10]),
            "newHighs": [x[0] for x in st if x[5]][:25], "newLows": [x[0] for x in st if x[6]][:25],
            "beatSector": pick(sorted([x for x in st if x[1] in secmed], key=lambda x: -(x[2] - secmed[x[1]]))[:10])}


def window_for(now):
    for (sh, sm), (eh, em) in WINDOWS:
        start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
        end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
        lead = (start - now).total_seconds() / 60
        if now < end and lead <= MAX_LEAD_MIN:
            return start, end
    return None


def push(doc):
    os.makedirs(os.path.join(HERE, "live"), exist_ok=True)
    path = os.path.join(HERE, "live", "quotes_live.json")
    json.dump(doc, open(path, "w"), separators=(",", ":"))
    env = dict(os.environ, GIT_INDEX_FILE="/tmp/live.index",
               GIT_AUTHOR_NAME="owl-bot", GIT_AUTHOR_EMAIL="owl-bot@users.noreply.github.com",
               GIT_COMMITTER_NAME="owl-bot", GIT_COMMITTER_EMAIL="owl-bot@users.noreply.github.com")
    run = lambda *a: subprocess.run(["git", *a], cwd=HERE, env=env, check=True, capture_output=True, text=True).stdout.strip()
    if os.path.exists("/tmp/live.index"):
        os.remove("/tmp/live.index")
    run("add", "-f", "live/quotes_live.json")
    tree = run("write-tree")
    commit = run("commit-tree", tree, "-m", f"Quinn Live {doc['asOf']}")
    run("push", "-f", "-q", "origin", f"{commit}:refs/heads/live")


def summarize(sym, path, q):
    p = [x[1] for x in path]
    def chg(n):
        return round(100 * (p[-1] / p[-1 - n] - 1), 2) if len(p) > n else None
    return {"price": round(q["c"], 2), "pct": round(q.get("dp") or 0, 2), "open": q.get("o"), "high": q.get("h"),
            "low": q.get("l"), "prevClose": q.get("pc"), "chg1m": chg(1), "chg5m": chg(5), "chg15m": chg(15),
            "path": path}


def main():
    now = datetime.now(CT)
    if os.environ.get("FORCE_SWEEP"):   # test: one S&P 500 sweep now, push it, exit
        sp = sweep_500(); print(json.dumps(sp)[:600] if sp else "no sweep")
        if sp: push({"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "asOfCT": now.strftime("%H:%M:%S"), "test": True, "symbols": {}, "sp500": sp})
        return
    if now.weekday() >= 5:
        print("Weekend: nothing to do."); return
    w = window_for(now)
    if not w:
        print(f"{now:%H:%M} CT is outside the ARCOS windows: exiting."); return
    start, end = w
    if now < start:
        print(f"Waiting for the window to open at {start:%H:%M} CT."); time.sleep((start - now).total_seconds())
    else:
        try:
            import late_notice
            late_notice.notify("Quinn Live (1-minute prices)", start, "1-minute prices for ARCOS")
        except Exception as e:
            print(f"warning: late notice failed: {e}", file=sys.stderr)
    syms, paths, last, sp, n = symbols(), {}, {}, None, 0
    print(f"Quinn Live {start:%H:%M}-{end:%H:%M} CT: {', '.join(syms)}")
    while datetime.now(CT) < end:
        tick = time.time(); now = datetime.now(CT)
        for s in syms:
            try:
                q = fetch(s); last[s] = q
                paths.setdefault(s, []).append([now.strftime("%H:%M"), round(q["c"], 2)])
                paths[s] = paths[s][-PATH_MAX:]
            except Exception as e:
                print(f"warning: {s}: {e}", file=sys.stderr)
            time.sleep(0.5)
        if n % 5 == 0:
            sp = sweep_500()
            if sp: sp["asOfCT"] = now.strftime("%H:%M")
        n += 1
        doc = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "asOfCT": now.strftime("%H:%M:%S"),
               "window": f"{start:%H:%M}-{end:%H:%M} CT", "source": "Finnhub quote, every ~1 min (free)",
               "note": "Price only (no volume/flow). Confirm with a live Robinhood quote before any order.",
               "symbols": {s: summarize(s, paths[s], last[s]) for s in syms if s in last}, "sp500": sp}
        try:
            push(doc)
        except subprocess.CalledProcessError as e:
            print(f"warning: push failed: {e.stderr}", file=sys.stderr)
        time.sleep(max(1, 60 - (time.time() - tick)))
    print("Window closed.")


if __name__ == "__main__":
    main()
