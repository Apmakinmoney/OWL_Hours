"""Poll-mode helper for the Claude ARCOS executor (CEO Dec 7 2026: no API trigger on this account).

The executor session runs `python3 wait_flag.py` in a loop. Each call checks arcos/flags.json on GitHub every 60 s
for up to ~9 minutes and returns as soon as there is a live flag (cheap: one tiny tool call per ~9 min when quiet).

Prints one line of JSON and exits:
  {"flag": {...}}           a new entry/manage flag from today that hasn't expired (and wasn't handed out before)
  {"idle": "HH:MM"}         nothing yet; call again
  {"done": "HH:MM"}         past 12:50 CT and no open real positions: end the session
Run from inside the repo clone. Remembers handed-out flag ids in /tmp/arcos_seen_flags.
"""
import json, os, subprocess, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
SEEN = "/tmp/arcos_seen_flags"


def remote(path):
    subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "main"], capture_output=True)
    r = subprocess.run(["git", "show", f"FETCH_HEAD:{path}"], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {}


def main(max_wait=540):
    seen = set(open(SEEN).read().split()) if os.path.exists(SEEN) else set()
    t0 = time.time()
    while True:
        now = datetime.now(CT)
        today = now.date().isoformat()
        flags = remote("arcos/flags.json").get("flags", [])
        for f in flags:
            if f.get("date") != today or f.get("id") in seen or not str(f.get("status", "")).startswith(("new", "fired")):
                continue
            try:
                if datetime.fromisoformat(f["expires"]) < now:
                    continue
            except Exception:
                pass
            with open(SEEN, "a") as fh:
                fh.write(f["id"] + "\n")
            print(json.dumps({"flag": f}))
            return
        if now.strftime("%H:%M") >= "12:50":
            ro = remote("arcos/real_open.json").get("positions", [])
            if not any(p.get("status", "open") == "open" for p in ro) or now.strftime("%H:%M") >= "13:05":
                print(json.dumps({"done": now.strftime("%H:%M")}))
                return
        if time.time() - t0 > max_wait:
            print(json.dumps({"idle": now.strftime("%H:%M")}))
            return
        time.sleep(60)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 540)
