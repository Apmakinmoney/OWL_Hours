"""Quinn: keep quotes.json fresh all session (4.9.4).

GitHub drops most "every 5 minutes" schedules (runs were landing ~2 hours apart), so instead one run stays
alive and refreshes prices every 5 minutes from 8:15 am to 3:05 pm Central:
  - every 5 minutes: fetch_quotes.py writes quotes.json and it is force-pushed to the separate `quotes` branch
    (one file, no history, no website rebuild). The app reads it from there.
  - every 30 minutes (and at the end): quotes.json is also committed to main, for the robots and as the app's fallback.
A run lasts at most 5h45m (GitHub's job limit is 6h); the workflow's concurrency group queues the next run to take over.
"""
import os, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import fetch_quotes
import json
import vol_regime
import fear_greed

HERE = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
STEP = 300            # seconds between refreshes
MAIN_EVERY = 6        # commit to main every 6th refresh (30 minutes)
MAX_RUN = timedelta(hours=5, minutes=45)


def ct_now():
    return datetime.now(timezone.utc).astimezone(CT)


def window(d):
    return d.replace(hour=8, minute=15, second=0, microsecond=0), d.replace(hour=15, minute=5, second=0, microsecond=0)


def git(*a, env=None):
    return subprocess.run(["git", *a], cwd=HERE, env=env, check=True, capture_output=True, text=True).stdout.strip()


def push_branch():
    """Force-push quotes.json alone to the `quotes` branch (same trick as Quinn Live's `live` branch)."""
    env = dict(os.environ, GIT_INDEX_FILE="/tmp/quotes.index",
               GIT_AUTHOR_NAME="owl-bot", GIT_AUTHOR_EMAIL="owl-bot@users.noreply.github.com",
               GIT_COMMITTER_NAME="owl-bot", GIT_COMMITTER_EMAIL="owl-bot@users.noreply.github.com")
    if os.path.exists("/tmp/quotes.index"):
        os.remove("/tmp/quotes.index")
    git("add", "-f", "quotes.json", env=env)
    tree = git("write-tree", env=env)
    commit = git("commit-tree", tree, "-m", "Quinn quotes", env=env)
    git("push", "-f", "-q", "origin", f"{commit}:refs/heads/quotes", env=env)


def push_main():
    subprocess.run(["bash", ".github/push.sh", "Update quotes", "quotes.json"], cwd=HERE)


def main():
    start = ct_now()
    if start.weekday() >= 5:
        print("Weekend; nothing to do."); return
    w0, w1 = window(start)
    if start < w0:
        wait = (w0 - start).total_seconds()
        if wait > 80 * 60:
            print("Too early; a later run takes the session."); return
        print(f"Waiting {wait / 60:.0f} min for the 8:15 am window."); time.sleep(wait)
    elif start >= w1:
        print("Session over."); return
    elif start.hour < 11:   # morning run started after 8:15: tell the CEO desk (the midday relay run is expected later)
        try:
            import late_notice
            late_notice.notify("Quinn quotes (prices + VIX regime)", w0, "index/sector prices and the VIX regime")
        except Exception as e:
            print(f"warning: late notice failed: {e}", file=sys.stderr)
    FG = {}
    stop = min(w1, ct_now() + MAX_RUN)
    n = 0
    while True:
        t0 = time.time()
        try:
            fetch_quotes.main()
            try:   # 4.9.5: VIX term structure + regime ride along in quotes.json
                vr = vol_regime.build()
                if vr:
                    qp = os.path.join(HERE, "quotes.json"); q = json.load(open(qp)); q["vol"] = vr
                    json.dump(q, open(qp, "w"), indent=1)
            except Exception as e:
                print(f"warning: vol: {e}", file=sys.stderr)
            try:   # 5.1.21: Owl Fear & Greed 0-100, rebuilt every 30 min (6 Yahoo daily series), carried every round
                if n % MAIN_EVERY == 0 or not FG.get("score"):
                    FG.clear(); FG.update(fear_greed.build() or {})
                if FG:
                    qp = os.path.join(HERE, "quotes.json"); q = json.load(open(qp)); q["fg"] = FG
                    json.dump(q, open(qp, "w"), indent=1)
            except Exception as e:
                print(f"warning: fear/greed: {e}", file=sys.stderr)
            push_branch()
            n += 1
            if n % MAIN_EVERY == 1:
                push_main()
        except SystemExit:
            print("No quotes this round; trying again next round.", file=sys.stderr)
        except Exception as e:
            print(f"warning: round failed: {e}", file=sys.stderr)
        if ct_now() + timedelta(seconds=STEP) > stop:
            break
        time.sleep(max(5, STEP - (time.time() - t0)))
    push_main()
    print(f"Done: {n} refreshes, until {ct_now():%H:%M} CT.")


if __name__ == "__main__":
    main()
