"""Owl PC helper (5.0, CEO Dec 7 2026): runs on the CEO's Windows PC, free, with local AI (Ollama).

Two jobs, one window:
  1. AI TAKE (default): every 5 minutes it pulls the repo; for each new robot report in hq/reports/ (brief, evening,
     watchlist, exec, cio) it asks the local model (Ollama, qwen3.5:4b) for a short take and posts it to the same
     Discord channel as a follow-up. If the PC is off, nothing breaks: the plain-number report already went out.
  2. ROBOTS (--robots, for later when the repo goes private): runs the ARCOS robot (8:40-12:55 CT weekdays), the
     report robots on their times, and the Discord bridge every 10 minutes, so GitHub Actions minutes aren't needed.

Start it with pc\\start_owl_pc.bat (double-click). Leave the window open. Ctrl+C stops it.
Needs: Python 3.13, Git (signed in to GitHub once), Ollama running, `py -m pip install tzdata` (Windows time zones).
"""
import glob, json, os, re, subprocess, sys, threading, time, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CT = ZoneInfo("America/Chicago")
MODEL = os.environ.get("OWL_MODEL", "qwen3.5:4b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
PY = sys.executable

VOICES = {
    "brief": "You are ARCOS Prime writing 'The take' under the CEO's Morning Brief.",
    "evening": "You are Morgan, Chief of Staff, adding 'The take' under the evening report.",
    "watchlist": "You are Nathan, Head PM of ARCOS, adding 'The take' under the night watchlist.",
    "exec": "You chair the Friday executive meeting notes: give one line each for Grant (CIO), Adam (ARCOS), Nia (CFO), Hana (risk), then 'Decisions for the CEO' (max 3).",
    "cio": "You are Grant (CIO) and Nia (CFO) adding 'The take' under the Sunday report.",
}
RULES = ("Use ONLY the numbers in the report. Never invent prices, flow, news or levels. Max 6 short lines, plain English, "
         "for an iPhone. No preamble. Educational, not investment advice. Never mention account numbers.")


def log(*a):
    print(f"[{datetime.now(CT):%H:%M:%S}]", *a, flush=True)


def git(*a, check=False):
    r = subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True)
    if check and r.returncode:
        log("git", " ".join(a), "->", r.stderr.strip()[:200])
    return r


def pull():
    git("pull", "-q", "--rebase", "--autostash")


def push(msg, *paths):
    for p in paths:
        if os.path.exists(os.path.join(REPO, p)):
            git("add", "-A", "--", p)
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("-c", "user.name=Owl PC", "-c", "user.email=owl-pc@users.noreply.github.com", "commit", "-q", "-m", msg, check=True)
    for _ in range(3):
        if git("pull", "-q", "--rebase").returncode == 0 and git("push", "-q").returncode == 0:
            log("pushed:", msg); return
        time.sleep(10)
    log("PUSH FAILED (check Git sign-in):", msg)


def ollama(prompt):
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "think": False,
                       "options": {"temperature": 0.3, "num_ctx": 4096}}).encode()
    req = urllib.request.Request(OLLAMA + "/api/generate", data=body, headers={"Content-Type": "application/json"})
    out = json.loads(urllib.request.urlopen(req, timeout=300).read()).get("response", "")
    return re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()


def ai_takes():
    pull()
    for fp in sorted(glob.glob(os.path.join(REPO, "hq", "reports", "*.json"))):
        try:
            r = json.load(open(fp, encoding="utf-8"))
        except Exception:
            continue
        if r.get("ai_take") is not None or r.get("date", "") < (datetime.now(CT).date() - timedelta(days=1)).isoformat():
            continue
        log("AI take for", os.path.basename(fp))
        try:
            take = ollama(f"{VOICES.get(r['mode'], 'Add a short take.')} {RULES}\n\nREPORT:\n{r['text']}\n\nTHE TAKE:")
        except Exception as e:
            log("Ollama not reachable:", e); return
        take = "\n".join(take.splitlines()[:8])[:1500]
        r["ai_take"] = take; r["ai_model"] = MODEL
        json.dump(r, open(fp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        stamp = datetime.now(CT).strftime("%Y%m%d-%H%M")
        os.makedirs(os.path.join(REPO, "hq", "outbox"), exist_ok=True)
        with open(os.path.join(REPO, "hq", "outbox", f"{r['channel']}__{stamp}-ai.md"), "w", encoding="utf-8") as fh:
            fh.write(f"🧠 The take (local AI, {MODEL}) · {r['mode']} {r['date']}\n{take}\nAI read of the numbers above. Educational, not advice.\n")
        if os.environ.get("DISCORD_BOT_TOKEN"):
            subprocess.run([PY, "discord_hq.py", "outbox"], cwd=REPO)
        push(f"PC AI take: {r['mode']} {r['date']}", "hq")


# ------------------------------------------------------------------ robots mode (for a private repo)
JOBS = [  # (weekdays 0=Mon, "HH:MM" CT, command)
    ((0, 1, 2, 3, 4), "07:22", [PY, "reports_job.py", "brief", "--push"]),
    ((0, 1, 2, 3, 4), "08:40", [PY, "arcos_robot.py"]),
    ((0, 1, 2, 3, 4), "16:45", [PY, "reports_job.py", "evening", "--push"]),
    ((4,), "17:10", [PY, "reports_job.py", "exec", "--push"]),
    ((6,), "18:37", [PY, "reports_job.py", "cio", "--push"]),
    ((6, 2), "20:00", [PY, "reports_job.py", "watchlist", "--push"]),
]


def run_job(cmd):
    log("start:", " ".join(cmd[1:]))
    pull()
    subprocess.run(cmd, cwd=REPO)
    log("done:", " ".join(cmd[1:]))


def robots_loop():
    done = set()
    last_bridge = 0
    while True:
        n = datetime.now(CT)
        for days, at, cmd in JOBS:
            key = (n.date(), at, cmd[1])
            if n.weekday() in days and n.strftime("%H:%M") >= at and key not in done:
                hh, mm = map(int, at.split(":"))
                if (n - n.replace(hour=hh, minute=mm, second=0)).total_seconds() < 3600:   # catch up within an hour
                    threading.Thread(target=run_job, args=(cmd,), daemon=True).start()
                done.add(key)
        if os.environ.get("DISCORD_BOT_TOKEN") and time.time() - last_bridge > 600 and 6 <= n.hour <= 23:
            pull(); subprocess.run([PY, "discord_hq.py", "all"], cwd=REPO); push("PC: Discord sync", "hq", "approvals.json",
                                                                                   "arcos/ceo_trades.json", "control.json")
            last_bridge = time.time()
        time.sleep(30)


if __name__ == "__main__":
    log(f"Owl PC helper · repo {REPO} · model {MODEL}")
    if "--robots" in sys.argv:
        threading.Thread(target=robots_loop, daemon=True).start()
        log("Robots mode ON (ARCOS robot, report robots, Discord bridge).")
    while True:
        try:
            ai_takes()
        except Exception as e:
            log("error:", e)
        time.sleep(300)
