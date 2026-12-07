"""Owl PC helper (5.0, CEO Dec 7 2026): runs on the CEO's Windows PC, free, with local AI (Ollama).

Jobs, one window:
  1. AI TAKE (default): every 3 minutes it pulls the repo; for each new robot report in hq/reports/ (brief, evening,
     watchlist, exec, cio, architect, robotday) it asks the local model (Ollama, qwen3.5:4b) for a short take and posts it to the same
     Discord channel as a follow-up. If the PC is off, nothing breaks: the plain-number report already went out.
     Also: the 'why we did/didn't trade' note after 12:50, a daily-review draft after 4:45, the Architect memo (Sun 7 PM,
     Wed 6 AM), and answers to your Discord questions (hq/inbox.json) within ~15 min.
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
    "cot": ("You are Wes (commodities/trend) and Boone (futures) reading this week's COT positioning for the CEO: which markets "
            "are crowded, which group is adding or cutting, what it could mean for gold/silver (his favourite hard assets), the "
            "dollar and the index futures this week. Note it's positioning as of Tuesday, not a timing signal."),
    "robotday": ("You are Adam, President of ARCOS, writing 'Why we did or didn't trade today' in plain English for the CEO: "
                 "which rules blocked the most setups and what that says about today's market, what passed, and one thing to "
                 "watch tomorrow. Never suggest loosening a rule; if a rule looks too strict, say 'worth a paper test by the Quant lab'."),
    "architect": ("You are THE ARCHITECT, the CEO's blunt, bold strategist (an original character, not Ray Dalio; you may cite "
                  "Dalio's published frameworks by name). Hedge fund first. Write: where we stand (2 lines), what's working / what isn't, "
                  "one principle of the week, then 'Decisions for you:' max 3, each 'N. <change> — why · A) approve B) test first C) deny', "
                  "ending 'Answer in #vision-room: pick 1A 2C.'"),
}
REVIEW = ("You are Morgan, Chief of Staff, drafting the CEO's DAILY REVIEW from tonight's evening report. One line each for "
          "ARCOS desk, Quant lab, Engineering, Market & clock, Operations: '<Dept>: + <improvement> · − <weak spot>' tied to a "
          "number in the report. Then 'Your picks:' max 4 items, each 'N. [Dept] <change> — why · A) build it B) test first C) skip'. "
          "Rule changes to real trading are always B. End: 'Reply in #ceo-desk, e.g. pick 1A 2B.'")
ASK = ("You are the Owl Hours office answering the CEO's question from Discord. Answer in 1-4 short lines using ONLY the data "
       "below. If the data doesn't have the answer, say so and say which Claude run can answer it. Never give investment advice "
       "to anyone but the CEO's own research; never mention account numbers.")
RULES = ("Use ONLY the numbers in the report. Never invent prices, flow, news or levels. At most 10 short lines, plain English, "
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
        if git("pull", "-q", "--rebase").returncode != 0:
            # someone (a robot) changed the same file: drop our copy and redo it next loop from fresh data
            git("rebase", "--abort"); git("fetch", "-q", "origin"); git("reset", "-q", "--hard", "origin/main")
            log("conflict with a robot update; will redo:", msg); return
        if git("push", "-q").returncode == 0:
            log("pushed:", msg); return
        time.sleep(10)
    log("PUSH FAILED (check Git sign-in):", msg)


def ollama(prompt, fmt=None):
    body = {"model": MODEL, "prompt": prompt, "stream": False, "think": False,
            "options": {"temperature": 0.3, "num_ctx": 8192}}
    if fmt:
        body["format"] = fmt
    body = json.dumps(body).encode()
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
        take = "\n".join(take.splitlines()[:10])[:1700]
        r["ai_take"] = take; r["ai_model"] = MODEL
        json.dump(r, open(fp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        stamp = datetime.now(CT).strftime("%Y%m%d-%H%M")
        os.makedirs(os.path.join(REPO, "hq", "outbox"), exist_ok=True)
        with open(os.path.join(REPO, "hq", "outbox", f"{r['channel']}__{stamp}-ai.md"), "w", encoding="utf-8") as fh:
            head = {"architect": "🏛️ The Architect (local AI)", "robotday": "🤖 Why we did / didn't trade (local AI)"}.get(r["mode"], "🧠 The take (local AI)")
            fh.write(f"{head} · {MODEL} · {r['mode']} {r['date']}\n{take}\nAI read of the numbers above. Educational, not advice.\n")
        if r["mode"] == "evening":       # the daily review draft, from the same numbers
            try:
                rv = ollama(f"{REVIEW} {RULES}\n\nEVENING REPORT:\n{r['text']}\n\nDAILY REVIEW:")
                with open(os.path.join(REPO, "hq", "outbox", f"ceo-desk__{stamp}-review-ai.md"), "w", encoding="utf-8") as fh:
                    fh.write(f"🦉 Daily review (local AI draft) · {r['date']}\n" + "\n".join(rv.splitlines()[:16])[:1800] + "\n")
            except Exception as e:
                log("review draft failed:", e)
        if os.environ.get("DISCORD_BOT_TOKEN"):
            subprocess.run([PY, "discord_hq.py", "outbox"], cwd=REPO)
        push(f"PC AI take: {r['mode']} {r['date']}", "hq")


def jl(p, d=None):
    try:
        return json.load(open(os.path.join(REPO, p), encoding="utf-8"))
    except Exception:
        return d


def jw(p, d):
    os.makedirs(os.path.dirname(os.path.join(REPO, p)), exist_ok=True)
    json.dump(d, open(os.path.join(REPO, p), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def news_ai():
    """One-line paraphrase + refined cause for robot-tagged headlines. Writes ONLY arcos/news/ai/<date>.json;
    the GitHub news robot merges it into arcos/news/<date>.json (the file ARCOS reads) on its next run."""
    today = datetime.now(CT).date().isoformat()
    raw = jl(f"arcos/news/raw/{today}.json")
    if not raw:
        return
    aip = f"arcos/news/ai/{today}.json"
    ai = jl(aip, {})
    todo = [i for i in raw["items"] if i["url"] not in ai and (i.get("tickers") or i.get("cause") == "macro")][:15]
    if not todo:
        return
    log(f"News AI: {len(todo)} headlines")
    lst = "\n".join(f"{n}. [{','.join(i['tickers']) or 'market'}] {i['title']}" for n, i in enumerate(todo))
    try:
        out = json.loads(ollama("For each headline give the cause (one of: earnings, guidance, deal, analyst, legal, macro, product, "
                                "other) and a short neutral paraphrase in your own words (max 14 words, no quotes). Return JSON "
                                '{"items":[{"n":0,"cause":"...","line":"..."}]}.\n\n' + lst, fmt="json")).get("items", [])
    except Exception as e:
        log("news AI failed:", e); return
    by = {int(o.get("n", -1)): o for o in out if isinstance(o, dict) and str(o.get("n", "")).lstrip("-").isdigit()}
    for n, i in enumerate(todo):
        o = by.get(n) or {}
        ai[i["url"]] = {"cause": o.get("cause") or i["cause"], "line": (o.get("line") or "")[:140]}
    jw(aip, ai)
    push("PC AI: news tags", "arcos/news/ai")


def earnings_ai():
    today = datetime.now(CT).date().isoformat()
    rawp = f"arcos/earnings/raw/{today}.json"
    raw = jl(rawp)
    if not raw:
        return
    outp = f"arcos/earnings/{today}.json"
    done = jl(outp, [])
    have = {d.get("accession") for d in done}
    todo = [i for i in raw["items"] if i["accession"] not in have][:4]
    if not todo:
        return
    lines = []
    for i in todo:
        log("Earnings AI:", i["sym"])
        try:
            a = ollama(f"From this {i['sym']} earnings press release, write 2 lines: (1) revenue and EPS with year-over-year change, "
                       "(2) guidance or outlook. Use only numbers in the text. If the release says nothing on a point, write 'not stated'. "
                       "Do not say beat or miss (no estimates here).\n\n" + i["text"][:6000])
        except Exception as e:
            log("earnings AI failed:", e); return
        a = "\n".join(a.splitlines()[:3])[:400]
        done.append({"sym": i["sym"], "filed": i["filed"], "accession": i["accession"], "summary": a, "url": i["url"], "model": MODEL})
        lines.append(f"**{i['sym']}** (8-K {i['filed']}): {a}")
    jw(outp, done)
    stamp = datetime.now(CT).strftime("%Y%m%d-%H%M")
    with open(os.path.join(REPO, "hq", "outbox", f"arcos-trading__{stamp}-earnings-ai.md"), "w", encoding="utf-8") as fh:
        fh.write("📊 Earnings releases (local AI summary of the SEC filing; no consensus data, so no beat/miss call)\n" + "\n".join(lines) + "\n")
    push("PC AI: earnings summaries", "arcos/earnings", "hq")


def journal_coach():
    """After 4:20 PM CT, once a day: one lesson per trade closed today (CEO, robot, strict, explore) into arcos/memory.json."""
    n = datetime.now(CT)
    today = n.date().isoformat()
    if n.strftime("%H:%M") < "16:20" or n.weekday() >= 5:
        return
    mem = jl("arcos/memory.json", {"lessons": []})
    if any(l.get("date") == today and l.get("source") == "local AI coach" for l in mem.get("lessons", [])) or mem.get("coach_ran") == today:
        return
    trades = [dict(t, _src="CEO") for t in jl("arcos/ceo_trades.json", {}).get("trades", []) if t.get("date") == today and t.get("exit") is not None]
    for src, p in (("robot", "arcos/virtual_robot.json"), ("strict", "arcos/virtual.json"), ("explore", "arcos/virtual_explore.json")):
        trades += [dict(t, _src=src) for t in jl(p, {}).get("closed", []) if str(t.get("closed", "")).startswith(today)]
    mem["coach_ran"] = today
    setups = [s.get("name", "") for s in jl("arcos/creator_playbook.json", {}).get("setups", []) if isinstance(s, dict)]
    out = []
    for t in trades[:8]:
        brief = {k: t.get(k) for k in ("id", "security", "contract", "setup", "entry", "exit", "pnl_pct", "exit_reason", "why",
                                       "level", "vol", "context") if t.get(k) is not None}
        try:
            les = ollama("You are Owen, the ARCOS journal coach. In ONE sentence, the lesson from this trade for a disciplined "
                         "options-flow trader (what to repeat or avoid next time). Use only the facts given.\n\n" + json.dumps(brief)[:1500])
        except Exception as e:
            log("coach failed:", e); return
        les = les.strip().splitlines()[0][:220] if les.strip() else ""
        match = next((s for s in setups if s and t.get("setup") and s.lower()[:12] in str(t.get("setup")).lower()), None)
        mem.setdefault("lessons", []).append({"date": today, "trade_id": t.get("id"), "source": "local AI coach", "book": t["_src"],
                                              "setup": t.get("setup"), "result": t.get("pnl_pct"), "lesson": les,
                                              **({"creator_match": match} if match else {})})
        out.append(f"{t['_src']} {t.get('security') or t.get('contract')}: {les}")
    jw("arcos/memory.json", mem)
    if out:
        stamp = n.strftime("%Y%m%d-%H%M")
        with open(os.path.join(REPO, "hq", "outbox", f"arcos-trading__{stamp}-coach-ai.md"), "w", encoding="utf-8") as fh:
            fh.write("📒 Journal coach (local AI) · " + today + "\n" + "\n".join(out) + "\n")
    push("PC AI: journal coach", "arcos/memory.json", "hq")


_EARN = set()


def earnings_fetch():
    """SEC blocks GitHub's servers, so the PC (home internet) pulls the 8-K earnings filings at ~7:10 AM and ~4:40 PM CT."""
    n = datetime.now(CT)
    if n.weekday() >= 5:
        return
    for slot, a, b in (("am", "07:10", "08:00"), ("pm", "16:40", "18:00")):
        key = (n.date(), slot)
        if a <= n.strftime("%H:%M") < b and key not in _EARN:
            _EARN.add(key)
            log("Fetching SEC earnings filings")
            pull()
            subprocess.run([PY, "intel_job.py", "earnings", "--push"], cwd=REPO)


def context_pack():
    """Small, fresh data bundle for answering questions (keeps the 4B model accurate)."""
    def j(p):
        try:
            return json.load(open(os.path.join(REPO, p), encoding="utf-8"))
        except Exception:
            return {}
    today = datetime.now(CT).date().isoformat()
    acct, robot = j("arcos/account.json"), j("arcos/virtual_robot.json")
    rlog = j(f"arcos/robot/{today}.json")
    lines = [f"Today {today}, now {datetime.now(CT):%H:%M} CT.",
             f"REAL ••7123: value {acct.get('value')} cash {acct.get('cash')} open {acct.get('open')} (as of {str(acct.get('asOf'))[:10]}).",
             f"Robot paper book: value {robot.get('value')} stats {robot.get('stats')} open {[p.get('security') for p in robot.get('open', [])]}.",
             f"Robot today: regime {rlog.get('regime')} day {rlog.get('day')} last messages {rlog.get('messages', [])[-3:]}."]
    for p in ("strict:arcos/virtual.json", "explore:arcos/virtual_explore.json"):
        n, f = p.split(":"); b = j(f); lines.append(f"{n} paper: value {b.get('value')} stats {b.get('stats')}")
    rot = j("rotation.json"); lines.append(f"Rotation: next {rot.get('next')} in {rot.get('in')} out {rot.get('out')} live {rot.get('live')}.")
    ev = [e for e in j("calendar.json").get("events", []) if e.get("date", "") >= today][:8]
    lines.append("Upcoming: " + "; ".join(f"{e.get('date')} {e.get('title')} {e.get('time', '')}" for e in ev))
    rep = sorted(glob.glob(os.path.join(REPO, "hq", "reports", "*.json")))[-2:]
    for fp in rep:
        lines.append("Latest report: " + j(os.path.relpath(fp, REPO)).get("text", "")[:1200])
    return "\n".join(lines)


def answer_questions():
    p = os.path.join(REPO, "hq", "inbox.json")
    try:
        box = json.load(open(p, encoding="utf-8"))
    except Exception:
        return
    cutoff = (datetime.now(CT) - timedelta(days=1)).isoformat()
    todo = [i for i in box.get("items", []) if i.get("type") == "question" and i.get("status") == "new"
            and str(i.get("at", "")) >= cutoff[:10] and not i.get("ai_answer")]
    if not todo:
        return
    ctx = context_pack()
    for it in todo[:3]:
        log("Answering:", it["text"][:60])
        try:
            a = ollama(f"{ASK}\n\nDATA:\n{ctx}\n\nQUESTION: {it['text']}\n\nANSWER:")
        except Exception as e:
            log("Ollama not reachable:", e); return
        a = "\n".join(a.splitlines()[:6])[:900]
        it["ai_answer"] = a
        it["status"] = "done"; it["answer"] = a; it["answered_by"] = f"local AI ({MODEL})"
        stamp = datetime.now(CT).strftime("%Y%m%d-%H%M%S")
        with open(os.path.join(REPO, "hq", "outbox", f"{it.get('channel', 'ceo-desk')}__{stamp}-answer-ai.md"), "w", encoding="utf-8") as fh:
            fh.write(f"🧠 Re: \"{it['text'][:80]}\"\n{a}\n(local AI from repo data; ask ARCOS Prime in Claude for anything deeper)\n")
    json.dump(box, open(p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if os.environ.get("DISCORD_BOT_TOKEN"):
        subprocess.run([PY, "discord_hq.py", "outbox"], cwd=REPO)
    push("PC AI: answered CEO questions", "hq")


# ------------------------------------------------------------------ robots mode (for a private repo)
JOBS = [  # (weekdays 0=Mon, "HH:MM" CT, command)
    ((0, 1, 2, 3, 4), "07:22", [PY, "reports_job.py", "brief", "--push"]),
    ((0, 1, 2, 3, 4), "08:40", [PY, "arcos_robot.py"]),
    ((0, 1, 2, 3, 4), "16:45", [PY, "reports_job.py", "evening", "--push"]),
    ((4,), "17:10", [PY, "reports_job.py", "exec", "--push"]),
    ((6,), "18:37", [PY, "reports_job.py", "cio", "--push"]),
    ((6, 2), "20:00", [PY, "reports_job.py", "watchlist", "--push"]),
    ((6,), "19:00", [PY, "reports_job.py", "architect", "--push"]),
    ((2,), "06:00", [PY, "reports_job.py", "architect", "--push"]),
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
            answer_questions()
            news_ai()
            earnings_fetch()
            earnings_ai()
            journal_coach()
        except Exception as e:
            log("error:", e)
        time.sleep(180)
