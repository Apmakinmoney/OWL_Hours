"""Claude-run watchdog (CEO, Dec 23 2026): Claude scheduled runs stopped firing Dec 21-23 with no alarm.
This free GitHub robot checks that each Claude report actually landed by its deadline. If not, it posts one
LATE notice per item per day to #ceo-desk (a push to hq/outbox starts the Discord bridge)."""
import glob, json, os, subprocess, sys
from datetime import datetime, time
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")


def load(p, d=None):
    try:
        with open(os.path.join(HERE, p)) as f: return json.load(f)
    except Exception: return d


def brief_ok(today):
    # Dec 28 2026: the brief's own files prove it landed (the thesis alone could be overwritten by a late robot)
    t = load("arcos/thesis.json", {}) or {}
    return (t.get("date") == today and "brief" in str(t.get("src", ""))) or \
        os.path.exists(os.path.join(HERE, "arcos", "news", f"{today}.json"))


def fills_ok(today):
    return os.path.exists(os.path.join(HERE, "arcos", "fills", f"{today}.json"))


def morgan_ok(today):
    days = (load("arcos/pnl_history.json", {}) or {}).get("days") or []
    return bool(days) and days[-1].get("date") == today


CHECKS = [  # name, deadline (CT), check, what the CEO is missing
    ("Morning brief (7:30)", time(8, 0), brief_ok, "today's PDF brief and the Claude thesis (robot uses the 6:45 overnight read instead)"),
    ("Fills pull (4:12)", time(16, 35), fills_ok, "today's Robinhood fills log"),
    ("Morgan report (4:45)", time(17, 10), morgan_ok, "the nightly P&L snapshot"),
]


def run(now=None, push=True):
    now = now or datetime.now(CT)
    today = now.date().isoformat()
    closed = (load("arcos/holidays.json", {}) or {}).get("closed") or []
    if now.weekday() >= 5 or today in closed:
        print("Market closed today; nothing to watch."); return []
    out = []
    os.makedirs(os.path.join(HERE, "hq", "outbox"), exist_ok=True)
    for name, due, ok, what in CHECKS:
        if now.time() < due or ok(today):
            continue
        tag = name.split(" (")[0].lower().replace(" ", "-")
        if glob.glob(os.path.join(HERE, "hq", "outbox", f"ceo-desk__{now:%Y%m%d}-*-watchdog-{tag}.md")):
            continue  # already told the CEO today
        msg = (f"⚠️ LATE: {name} hasn't landed by {due:%-I:%M} CT.\nMissing: {what}.\n"
               f"Likely cause: the Claude scheduled run didn't fire. Ask ARCOS Prime in the Claude app to start it.")
        path = os.path.join("hq", "outbox", f"ceo-desk__{now:%Y%m%d-%H%M}-watchdog-{tag}.md")
        with open(os.path.join(HERE, path), "w") as f: f.write(msg + "\n")
        print(msg); out.append(path)
    if out and push:
        subprocess.run(["bash", ".github/push.sh", "Watchdog: late Claude run"] + out, cwd=HERE, check=False)
    if not out: print("All Claude reports due so far have landed.")
    return out


if __name__ == "__main__":
    run(push="--dry" not in sys.argv)
