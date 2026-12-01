"""Owl Hours HQ <-> Discord bridge (one bot, every department gets a channel).

  python discord_hq.py setup    -> make sure every channel exists (category OWL HOURS HQ)
  python discord_hq.py outbox   -> post every report waiting in hq/outbox/ to its channel, then remove it
  python discord_hq.py inbox    -> read the CEO's new messages, answer quick ones, queue the rest in hq/inbox.json
  python discord_hq.py all      -> setup + outbox + inbox

How reports get here: any run (GitHub robot or a scheduled Claude run) writes a file
hq/outbox/<channel>__<anything>.md  (e.g. hq/outbox/pre-market-brief__2026-11-30.md) and pushes it.
The hq workflow fires on that push and posts it. Only the server owner (the CEO) is answered.
"""
from zoneinfo import ZoneInfo
import glob, hashlib, json, os, re, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://discord.com/api/v10"
STATE = os.path.join(HERE, "hq", "discord.json")
INBOX = os.path.join(HERE, "hq", "inbox.json")
CHANNELS = [
    ("ceo-desk", "Your desk. Decisions waiting on you, and anything you want to tell the whole firm."),
    ("ask-the-office", "Text the office: status, watchlist, metals, clock, risk, website, engineering, or a ticker. Anything else is routed to the right team."),
    ("exec-meeting", "Friday 5:10 pm CT executive meeting + advisory board. Reply with decisions."),
    ("morgan-reports", "Morgan, Chief of Staff: 7:00 am and 4:30/4:45 pm reports."),
    ("alerts", "Robot failures, site/data problems, drawdown warnings, Owl clock phase changes."),
    ("pre-market-brief", "Rhea + specialists, 7:45 am."),
    ("arcos-trading", "Reply approve v1.x / deny v1.x to promote an engine upgrade. Log your own trade: 'log SPCX 11/30 134C x1 in 2.76 out 2.79 why: ...'. ARCOS 2.0: Adam's runs 8:45/11:45, fills, 12:50 close-out."),
    ("research-bench", "Elias + CFAs, CFPs, CTAs, 10:05 am."),
    ("compliance", "Diane + risk analysts, 1:10 pm."),
    ("quant-lab", "Iris + quants, 3:25 pm."),
    ("data-security", "Darius + Kenji, 6:40 am."),
    ("engineering", "Atlas 7:20 am check-in, change requests. Reply APPROVED or DENIED."),
    ("product-growth", "Maya, Jordan, Brooke, Simone, Celeste: Tue/Thu 2:05 pm."),
    ("ops-wrap", "Calvin, COO: 5:05 pm Mon–Thu."),
    ("cio-cfo-sunday", "Grant + Nia, Sunday 6:37 pm."),
    ("vision-room", "The Architect: Sunday 7 pm big-picture plan, Wednesday 6 am midweek check + macro. Answer his list with: pick 1A 2B."),
]
LISTEN = ("ask-the-office", "ceo-desk", "exec-meeting", "engineering", "arcos-trading", "vision-room")
NOW = datetime.now(timezone.utc)


def iso(): return NOW.isoformat(timespec="seconds")


def load(p, d):
    try: return json.load(open(p))
    except Exception: return d


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(d, open(p, "w"), indent=1)


def api(method, path, body=None):
    tok = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not tok: raise SystemExit("No DISCORD_BOT_TOKEN secret; nothing to do.")
    for _ in range(5):
        req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": "Bot " + tok, "Content-Type": "application/json",
                                              "User-Agent": "DiscordBot (https://github.com/Apmakinmoney/OWL_Hours, 2.0)"})
        try:
            r = urllib.request.urlopen(req, timeout=30).read()
            return json.loads(r) if r else None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(json.loads(e.read() or b"{}").get("retry_after", 2)) + .5); continue
            raise RuntimeError(f"Discord {method} {path}: {e.code} {e.read()[:300]}")
    raise RuntimeError("Discord rate limit")


def setup():
    st = load(STATE, {})
    gs = api("GET", "/users/@me/guilds") or []
    if not gs: raise SystemExit("The bot isn't in a server yet. Use the invite link.")
    g = next((x for x in gs if x.get("name", "").lower().startswith("owl")), gs[0])["id"]
    if st.get("guild") == g and all(n in st.get("ch", {}) for n, _ in CHANNELS): return st
    guild = api("GET", f"/guilds/{g}")
    chans = api("GET", f"/guilds/{g}/channels") or []
    cat = next((c for c in chans if c["type"] == 4 and c["name"].lower() == "owl hours hq"), None) or \
        api("POST", f"/guilds/{g}/channels", {"name": "OWL HOURS HQ", "type": 4})
    ids, new = {}, []
    for n, topic in CHANNELS:
        c = next((c for c in chans if c["type"] == 0 and c["name"] == n), None)
        if not c:
            c = api("POST", f"/guilds/{g}/channels", {"name": n, "type": 0, "topic": topic, "parent_id": cat["id"]}); new.append(n)
        ids[n] = c["id"]
    st = {"guild": g, "owner": guild.get("owner_id"), "ch": ids, "last": st.get("last", {})}
    save(STATE, st)
    if new:
        say(st, "ceo-desk", "🦉 **Owl Hours HQ is wired up.** Every department now reports in its own channel. "
                            "Talk to the office in #ask-the-office, give orders here in #ceo-desk, and run the company in #exec-meeting on Fridays. — ARCOS Prime")
    print("Channels ready:", ", ".join(ids), flush=True)
    return st


def say(st, ch, text, ref=None, name=None):
    cid = st["ch"].get(ch) or st["ch"]["ceo-desk"]
    text = text.strip() or "(empty report)"
    for i in range(0, len(text), 1900):
        body = {"content": text[i:i + 1900], "allowed_mentions": {"parse": []}}
        if ref and i == 0: body["message_reference"] = {"message_id": ref, "fail_if_not_exists": False}
        api("POST", f"/channels/{cid}/messages", body); time.sleep(0.4)


def upload(st, ch, path, text=""):
    """Post a file (e.g. the CEO morning brief PDF) to a channel as an attachment."""
    tok = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    bnd = "----owlhq" + str(int(time.time() * 1000))
    name = os.path.basename(path)
    meta = json.dumps({"content": text[:1900]}).encode()
    data = open(path, "rb").read()
    body = (b"--" + bnd.encode() + b'\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n' + meta +
            b"\r\n--" + bnd.encode() + b'\r\nContent-Disposition: form-data; name="files[0]"; filename="' + name.encode() +
            b'"\r\nContent-Type: application/pdf\r\n\r\n' + data + b"\r\n--" + bnd.encode() + b"--\r\n")
    req = urllib.request.Request(API + f"/channels/{st['ch'][ch]}/messages", method="POST", data=body,
                                 headers={"Authorization": "Bot " + tok, "User-Agent": "DiscordBot (https://github.com/Apmakinmoney/OWL_Hours, 2.0)",
                                          "Content-Type": "multipart/form-data; boundary=" + bnd})
    urllib.request.urlopen(req, timeout=60).read()


def outbox(st):
    # PDFs (e.g. ceo-desk__20261130-0730.pdf) go up as attachments; a same-named .txt holds the caption.
    for f in sorted(glob.glob(os.path.join(HERE, "hq", "outbox", "*.pdf"))):
        base = os.path.basename(f)
        ch = base.split("__")[0] if "__" in base else "ceo-desk"
        if ch not in st["ch"]: ch = "ceo-desk"
        cap = f[:-4] + ".txt"
        try:
            upload(st, ch, f, open(cap, encoding="utf-8").read() if os.path.exists(cap) else base)
            os.remove(f)
            if os.path.exists(cap): os.remove(cap)
            print("Uploaded", base, "->", ch, flush=True)
        except Exception as e:
            print("Failed", base, e, flush=True)
    files = sorted(glob.glob(os.path.join(HERE, "hq", "outbox", "*.md")))
    for f in files:
        base = os.path.basename(f)
        ch = base.split("__")[0] if "__" in base else "ceo-desk"
        if ch not in st["ch"]: ch = "ceo-desk"
        try:
            say(st, ch, open(f, encoding="utf-8").read())
            os.remove(f); print("Posted", base, "->", ch, flush=True)
        except Exception as e:
            print("Failed", base, e, flush=True)


ROUTE = [(r"\b(arcos|trade|0dte|spy|qqq|nathan|adam|fill|position)\b", "ARCOS (next run 8:45 / 11:45 CT)"),
         (r"\b(code|app|bug|build|feature|atlas|ravi|engineer)\b", "Engineering (Atlas, 7:20 am)"),
         (r"\b(compliance|legal|diane|gloria|wash)\b", "Compliance (Diane, 1:10 pm)"),
         (r"\b(quant|backtest|signal|iris)\b", "Quant lab (Iris, 3:25 pm)"),
         (r"\b(beta|launch|newsletter|market talks|product|growth|maya|simone)\b", "Product & growth (Tue/Thu 2:05 pm)"),
         (r"\b(cfa|cfp|cta|research|valuation|elias)\b", "Research bench (Elias, 10:05 am)"),
         (r"\b(security|secret|key|data|darius|kenji)\b", "Data & security (6:40 am)"),
         (r"\b(money|cost|p&l|pnl|revenue|cfo|nia)\b", "CFO (Nia, Sunday 6:37 pm)")]


def route(text):
    t = text.lower()
    for pat, who in ROUTE:
        if re.search(pat, t): return who
    return "Morgan / Calvin (next office run)"


def inbox(st):
    sys.path.insert(0, HERE)
    try:
        import office_job as oj
        office = load(os.path.join(HERE, "office.json"), {})
    except Exception:
        oj = None; office = {}
    box = load(INBOX, {"items": []})
    n = 0
    for ch in LISTEN:
        last = st["last"].get(ch)
        msgs = sorted(api("GET", f"/channels/{st['ch'][ch]}/messages?limit=50" + (f"&after={last}" if last else "")) or [], key=lambda m: int(m["id"]))
        for m in msgs:
            st["last"][ch] = m["id"]
            if m["author"].get("bot") or not last: continue
            if m["author"]["id"] != st.get("owner"):
                say(st, ch, "Only the CEO can give the office orders.", m["id"]); continue
            text = (m.get("content") or "").strip()
            if not text: continue
            w = text.lower().split()[0].strip(".,!*")
            assign = re.match(r"^assign\s+([A-Za-z]+)\s*[:,-]\s*(.+)$", text, re.I | re.S)
            if w in ("approved", "approve", "denied", "deny"):
                dec = "approved" if w.startswith("approv") else "denied"
                ver = re.search(r"\bv\d+\.\d+\b", text, re.I)
                pend = [c for c in (load(os.path.join(HERE, "changes.json"), {}).get("changes") or []) if c.get("status") == "pending"]
                if ver:  # ARCOS rulebook version from the self-improving engine
                    target = "arcos-" + ver.group(0).lower()
                else:
                    target = pend[0]["id"] if pend else (text.split()[1] if len(text.split()) > 1 else "latest")
                ap = load(os.path.join(HERE, "approvals.json"), {"decisions": []})
                ap["decisions"].insert(0, {"id": target, "decision": dec, "note": text[:300], "at": iso(), "via": "discord"})
                save(os.path.join(HERE, "approvals.json"), ap)
                if ver:
                    reply = f"Logged **ARCOS {ver.group(0).lower()} {dec.upper()}**. The engine applies it on its next run (3:25 pm CT); Adam confirms in #arcos-trading."
                    box["items"].append({"id": m["id"], "at": iso(), "channel": ch, "text": text, "type": "decision", "route": "ARCOS", "version": ver.group(0).lower(), "decision": dec, "status": "new"})
                else:
                    reply = f"Logged **{target} {dec.upper()}**. Atlas builds it on the next engineering run."
                    box["items"].append({"id": m["id"], "at": iso(), "channel": ch, "text": text, "type": "decision", "status": "new"})
            elif re.match(r"^inner\s+(hash|code)\s+\S+$", text, re.I):
                # 4.7: CEO changes the Inner Circle code. Prefer the scrambled hash from the app's Creator controls.
                kind, val = text.split()[1].lower(), text.split()[2]
                h = val.lower() if kind == "hash" else hashlib.sha256(val.strip().upper().encode()).hexdigest()
                if not re.fullmatch(r"[0-9a-f]{64}", h):
                    reply = "That doesn't look like a code hash. Use the Creator controls in the app to make the command."
                else:
                    ap_ = os.path.join(HERE, "access.json"); acc = load(ap_, {"inner_ver": 1})
                    acc.update(inner_hash=h, inner_ver=int(acc.get("inner_ver") or 1) + 1, changed=iso()); save(ap_, acc)
                    reply = "🔐 Inner Circle code changed (version " + str(acc["inner_ver"]) + "). Live in the app within ~10 min; anyone on the old code drops to Client view on their next open." + (" Delete your message above: it has the plain code." if kind == "code" else "")
            elif text.lower().strip(" .!") in ("pause trading", "resume trading", "shutdown all", "restore all"):
                t0 = text.lower().strip(" .!"); cp_ = os.path.join(HERE, "control.json"); ctl = load(cp_, {})
                if t0 == "pause trading": ctl["trading_paused"] = True; reply = "⏸️ ARCOS trading PAUSED: no new entries in any book from the next check. Open trades still follow their exit rules. Say 'resume trading' to restart."
                elif t0 == "resume trading": ctl["trading_paused"] = False; reply = "▶️ ARCOS trading RESUMED from the next check."
                elif t0 == "shutdown all": ctl["shutdown"] = True; reply = "🛑 Full shutdown: the app shows 'offline' to everyone but you, and the data robots stop. Nothing is deleted. Say 'restore all' to bring it back. (Claude report runs: tell ARCOS Prime to pause them.)"
                else: ctl["shutdown"] = False; reply = "✅ Restored: app back online, robots resume on their next schedule."
                ctl["changed"] = iso(); save(cp_, ctl)
            elif re.match(r"^(picks?\s*[:\-]?\s*)?(\d{1,2}\s*[abcABC]\b[\s,;]*)+$", text):
                # Daily 5 pm review: CEO answers the multiple choice, e.g. "pick 1A 2C 3B"
                picks = {n: l.upper() for n, l in re.findall(r"(\d{1,2})\s*([abcABC])\b", text)}
                day = datetime.now(timezone.utc).astimezone(ZoneInfo("America/Chicago")).strftime("%Y-%m-%d")
                ap = load(os.path.join(HERE, "approvals.json"), {"decisions": []})
                ap["decisions"].insert(0, {"id": f"{'vision' if ch == 'vision-room' else 'review'}-{day}", "decision": "picks", "picks": picks, "note": text[:300], "at": iso(), "via": "discord"})
                save(os.path.join(HERE, "approvals.json"), ap)
                box["items"].append({"id": m["id"], "at": iso(), "channel": ch, "text": text, "type": "review-picks", "route": "ARCOS Prime", "picks": picks, "status": "new"})
                lab = {"A": "build", "B": "test first", "C": "skip"}
                reply = "✅ Picks saved for " + ("the Architect's list: " if ch == "vision-room" else "today's review: ") + ", ".join(f"#{n} {lab[l]}" for n, l in sorted(picks.items(), key=lambda x: int(x[0]))) + ". A = built in your next ARCOS Prime chat (say \"build approved\"); B = sent to the Quant lab / paper books."
            elif w in ("log", "logged", "mytrade", "trade:") or text.lower().startswith(("my trade", "log:")):
                # CEO teaching trade (speedup #3): saved raw; the next ARCOS run turns it into a structured CEO-### entry
                ctp = os.path.join(HERE, "arcos", "ceo_trades.json")
                ct = load(ctp, {"trades": []})
                ct.setdefault("raw", []).append({"at": iso(), "channel": ch, "text": text[:600], "status": "new"})
                save(ctp, ct)
                reply = "📒 Logged your trade for ARCOS to study. Adam's next run (8:45 / 11:45) files it with the setup and lesson."
            elif assign:
                who, task = assign.group(1).title(), assign.group(2).strip()
                box["items"].append({"id": m["id"], "at": iso(), "channel": ch, "text": task, "type": "task", "assignee": who, "status": "new"})
                reply = f"✅ Assigned to **{who}**: {task}\nThey'll report back in their department channel on their next run."
            else:
                quick = None
                if oj and len(text.split()) <= 3:
                    try:
                        a = oj.answer(text, office)
                        if a and not a.startswith("I run on free rules"): quick = a
                    except Exception: quick = None
                if quick:
                    reply = "**Morgan:** " + quick
                else:
                    who = route(text)
                    box["items"].append({"id": m["id"], "at": iso(), "channel": ch, "text": text, "type": "question", "route": who, "status": "new"})
                    reply = f"📨 Got it, boss. Routed to **{who}**. The answer comes back here or in their channel on that run. (Need it now? Ask ARCOS Prime in the Claude app.)"
            say(st, ch, reply, m["id"]); n += 1
    box["items"] = box["items"][-200:]
    save(INBOX, box); save(STATE, st)
    print(f"Handled {n} message(s).", flush=True)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    st = setup()
    if mode in ("outbox", "all"): outbox(st)
    if mode in ("inbox", "all"): inbox(st)
