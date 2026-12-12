"""Owl Hours: hq/reports/index.json, the list the app's Reports sheet reads (CEO Dec 10 2026).
Called after any report is saved. Lists the newest reports (mode, date, file), newest first."""
import json, os, re

ROOT = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(ROOT, "hq", "reports")
NAMES = {"evening": "Evening report", "robotday": "ARCOS robot day", "watchlist": "Night watchlist", "cot": "COT positioning",
         "brief": "Morning brief", "morning": "Morning brief", "review": "Daily review", "exec": "Executive meeting", "overnight": "Overnight read"}


def update(keep=90):
    if not os.path.isdir(DIR):
        return
    rows = []
    for f in os.listdir(DIR):
        m = re.match(r"^([a-z_]+)-(\d{4}-\d{2}-\d{2})\.json$", f)
        if m:
            rows.append({"file": f, "mode": m.group(1), "date": m.group(2), "name": NAMES.get(m.group(1), m.group(1).title())})
    rows.sort(key=lambda r: (r["date"], r["mode"]), reverse=True)
    with open(os.path.join(DIR, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"reports": rows[:keep]}, fh, indent=1)


if __name__ == "__main__":
    update(); print("index.json written")
