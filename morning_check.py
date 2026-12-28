"""Morning readiness check (CEO, Dec 28 2026): "make sure all data is updated, and let me know in advance if it's not."

Run by the 6:40 CT data starter (after it starts the morning robots), by the 7:30 morning brief, and by the 8:02 robot
starter (with --brief, to confirm the brief landed by 8:00). Read-only: prints one line per data source and exits 1 if
anything the morning brief / ARCOS needs is stale.

  python3 morning_check.py            data check (exit 0 = all fresh)
  python3 morning_check.py --brief    also require today's Claude morning brief
  python3 morning_check.py --json     machine-readable
"""
import json, os, subprocess, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")


def load(path, default=None):
    try:
        with open(os.path.join(HERE, path)) as f:
            return json.load(f)
    except Exception:
        return default


def closed_days():
    return set((load("arcos/holidays.json", {}) or {}).get("closed") or [])


def last_session(today):
    d, closed = today - timedelta(days=1), closed_days()
    while d.weekday() >= 5 or d.isoformat() in closed:
        d -= timedelta(days=1)
    return d


def ct_date(stamp):
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).astimezone(CT).date()
    except Exception:
        return None


def quotes_branch():
    try:
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "quotes"], cwd=HERE, capture_output=True, timeout=60)
        out = subprocess.run(["git", "show", "FETCH_HEAD:quotes.json"], cwd=HERE, capture_output=True, text=True, timeout=30)
        return json.loads(out.stdout) if out.returncode == 0 else {}
    except Exception:
        return {}


def checks(now, want_brief=False):
    today, prev = now.date(), last_session(now.date())
    t = today.isoformat()
    res = []

    def since_prev(name, stamp, why):
        d = ct_date(stamp)
        res.append((name, d is not None and d >= prev, f"as of {d or 'never'} (need {prev} close or later)", why))

    since_prev("Clock data (latest.json)", (load("latest.json", {}) or {}).get("asOf"), "Owl clock, sectors, macro")
    since_prev("Calendar (calendar.json)", (load("calendar.json", {}) or {}).get("asOf"), "Fed/CPI/jobs, earnings")
    since_prev("Rotation (rotation.json)", (load("rotation.json", {}) or {}).get("asOf"), "next sector, money in/out")
    since_prev("Flow ring (rotation_flow.json)", (load("rotation_flow.json", {}) or {}).get("asOf"), "sector options flow")
    q = quotes_branch()
    since_prev("Prices + vol regime (quotes branch)", q.get("asOf"), "VIX curve and regime")
    ov = load("arcos/overnight.json", {}) or {}
    res.append(("Overnight read (6:40)", ov.get("date") == t, f"dated {ov.get('date') or 'never'}", "futures gap + robot thesis score"))
    res.append(("SPY/QQQ levels for today", os.path.exists(os.path.join(HERE, "arcos", "levels", f"{t}.json")),
                f"arcos/levels/{t}.json", "prior-day high/low, gamma levels"))
    bt = ct_date((load("backtest.json", {}) or {}).get("asOf"))
    res.append(("Weekly backtest (Sage)", bt is not None and (today - bt).days <= 8, f"as of {bt or 'never'}", "clock backtest"))
    if want_brief:
        th = load("arcos/thesis.json", {}) or {}
        ok = os.path.exists(os.path.join(HERE, "arcos", "news", f"{t}.json")) or \
            (th.get("date") == t and "brief" in str(th.get("src", "")))
        res.append(("Claude morning brief (7:30)", ok, f"thesis src '{th.get('src')}' dated {th.get('date')}", "PDF brief + today's thesis"))
    return res


def main():
    now = datetime.now(CT)
    if now.weekday() >= 5 or now.date().isoformat() in closed_days():
        print("Market closed today: nothing to check."); return 0
    res = checks(now, "--brief" in sys.argv)
    bad = [r for r in res if not r[1]]
    if "--json" in sys.argv:
        print(json.dumps({"asOf": now.isoformat(timespec="seconds"), "ok": not bad,
                          "items": [{"name": n, "ok": o, "detail": d, "feeds": w} for n, o, d, w in res]}, indent=1))
    else:
        for n, o, d, w in res:
            print(f"{'✅' if o else '⚠️ STALE'} {n} · {d}" + ("" if o else f" · affects: {w}"))
        print("ALL FRESH" if not bad else f"{len(bad)} STALE")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
