"""Quinn Live: 1-minute prices for ARCOS during its trading windows. Free (GitHub Actions + Finnhub free plan).

Runs inside one GitHub Actions job per window and loops once a minute:
  morning window  8:20-10:50 CT (ARCOS momentum window + 10:30 re-check)
  midday window  11:35-12:55 CT (ARCOS 11:45 manage run + 12:50 close-out)
Each minute it fetches Finnhub quotes for SPY, QQQ and the CEO's pattern-watch names, keeps a 1-minute price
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
WINDOWS = [((8, 20), (10, 50)), ((11, 35), (12, 55))]
MAX_LEAD_MIN = 30          # a run that fires up to 30 min early waits for its window; earlier than that it exits
PATH_MAX = 160             # minutes of path kept per symbol


def symbols():
    syms = ["SPY", "QQQ"]
    try:
        w = json.load(open(os.path.join(HERE, "arcos", "ceo_watch.json")))
        syms += w.get("pattern_watch", {}).get("symbols", [])
    except Exception as e:
        print(f"warning: no pattern_watch list ({e})", file=sys.stderr)
    return list(dict.fromkeys(s.upper() for s in syms))[:14]   # cap: stays far under 60 calls a minute


def fetch(sym):
    with urllib.request.urlopen(f"https://finnhub.io/api/v1/quote?symbol={sym}&token={KEY}", timeout=15) as r:
        d = json.load(r)
    if not isinstance(d.get("c"), (int, float)) or d["c"] <= 0:
        raise ValueError(f"no price: {d}")
    return d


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
    if now.weekday() >= 5:
        print("Weekend: nothing to do."); return
    w = window_for(now)
    if not w:
        print(f"{now:%H:%M} CT is outside the ARCOS windows: exiting."); return
    start, end = w
    if now < start:
        print(f"Waiting for the window to open at {start:%H:%M} CT."); time.sleep((start - now).total_seconds())
    syms, paths, last = symbols(), {}, {}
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
        doc = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "asOfCT": now.strftime("%H:%M:%S"),
               "window": f"{start:%H:%M}-{end:%H:%M} CT", "source": "Finnhub quote, every ~1 min (free)",
               "note": "Price only (no volume/flow). Confirm with a live Robinhood quote before any order.",
               "symbols": {s: summarize(s, paths[s], last[s]) for s in syms if s in last}}
        try:
            push(doc)
        except subprocess.CalledProcessError as e:
            print(f"warning: push failed: {e.stderr}", file=sys.stderr)
        time.sleep(max(1, 60 - (time.time() - tick)))
    print("Window closed.")


if __name__ == "__main__":
    main()
