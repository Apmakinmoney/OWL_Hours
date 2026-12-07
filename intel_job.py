"""Intel robots (5.1, CEO Dec 7 2026): free data that used to need Claude. GitHub (or the PC) collects; the PC's
Ollama writes the words. Stdlib only.

  python intel_job.py news       every 30 min, 6:30 AM-3:30 PM CT weekdays: free headline feeds (CNBC, Yahoo Finance per
                                 ticker, SEC 8-K) for SPY/QQQ + the 46-name universe -> arcos/news/raw/<date>.json with a
                                 rule-based cause tag (earnings, guidance, deal, analyst, legal, macro, product, other).
                                 The PC's Ollama rewrites each into a one-line paraphrase + refined cause and merges it into
                                 arcos/news/<date>.json (the file the ARCOS executor and the robot read).
  python intel_job.py earnings   7:00 AM + 4:30 PM CT weekdays: SEC 8-K Item 2.02 earnings releases filed today/yesterday for
                                 the universe -> arcos/earnings/raw/<date>.json (first part of the press release text).
                                 The PC's Ollama writes "revenue / EPS / guidance" lines (no consensus data: free sources
                                 don't have estimates, so it never says beat/miss unless the release itself says so).
  python intel_job.py cot        Fridays after the 2:30 PM CT CFTC release (+ Saturday backup): Commitments of Traders for
                                 gold, silver, crude, S&P 500, Nasdaq 100, US dollar index -> arcos/cot.json + arcos/cot.csv
                                 (opens in Excel / Google Sheets) + a report for the PC's Ollama to write the read.
Headlines are stored as title + link only (never article text).
"""
import csv, html, json, os, re, subprocess, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone, date
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
CT = ZoneInfo("America/Chicago")
NOW = datetime.now(CT)
TODAY = NOW.date().isoformat()
P = lambda *a: os.path.join(ROOT, *a)
UA = {"User-Agent": "OwlHours research bot (github.com/Apmakinmoney/OWL_Hours) owl-bot@users.noreply.github.com"}
SEC_UA = {"User-Agent": os.environ.get("SEC_UA") or "OwlHours Research owl-bot@users.noreply.github.com",
          "Accept-Encoding": "identity", "Host": None}


def load(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)


def get(url, timeout=20):
    h = UA
    if "sec.gov" in url:
        h = {k: v for k, v in SEC_UA.items() if v}
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read()


def universe():
    u = load(P("arcos", "universe.json"), {}) or {}
    return ["SPY", "QQQ"] + [s for s in u.get("core", []) if s not in ("HOOD",)]


# ------------------------------------------------------------------ news
CAUSES = [("earnings", r"\b(earnings|quarter|q[1-4]\b|eps|revenue|results|profit|sales)\b"),
          ("guidance", r"\b(guidance|outlook|forecast|raises|cuts|lowers|sees)\b"),
          ("deal", r"\b(acquir|merger|deal|buyout|stake|takeover|partnership|contract|agreement)\w*"),
          ("analyst", r"\b(upgrade|downgrade|price target|initiat|overweight|underweight|outperform|rating)\w*"),
          ("legal", r"\b(lawsuit|probe|sec |doj|antitrust|investigation|settle|fine|ruling|court)\w*"),
          ("macro", r"\b(fed|powell|cpi|inflation|jobs|payroll|tariff|treasury|yield|gdp|rate cut|rate hike|recession)\w*"),
          ("product", r"\b(launch|unveil|chip|model|ai |approval|fda|recall)\w*")]


def cause_of(title):
    t = title.lower()
    for c, rx in CAUSES:
        if re.search(rx, t):
            return c
    return "other"


def rss_items(xml_bytes):
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        out.append({"title": html.unescape((it.findtext("title") or "").strip()), "url": (it.findtext("link") or "").strip(),
                    "pub": (it.findtext("pubDate") or "").strip()})
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for it in root.findall("a:entry", ns):
        ln = it.find("a:link", ns)
        out.append({"title": html.unescape((it.findtext("a:title", default="", namespaces=ns) or "").strip()),
                    "url": ln.get("href") if ln is not None else "", "pub": it.findtext("a:updated", default="", namespaces=ns)})
    return out


def news():
    uni = universe()
    raw_p = P("arcos", "news", "raw", f"{TODAY}.json")
    raw = load(raw_p, {"date": TODAY, "items": []})
    seen = {i["url"] for i in raw["items"]}
    found = []
    feeds = [("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),      # top news
             ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),       # markets
             ("CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html")]       # finance
    for i in range(0, len(uni), 10):
        feeds.append(("Yahoo", "https://feeds.finance.yahoo.com/rss/2.0/headline?region=US&lang=en-US&s=" + ",".join(uni[i:i + 10])))
    names = load(P("arcos", "names.json"), {}) or {}
    for src, url in feeds:
        try:
            items = rss_items(get(url))
        except Exception as e:
            print(f"feed {src} failed: {str(e)[:80]}", file=sys.stderr); continue
        for it in items:
            if not it["title"] or it["url"] in seen:
                continue
            t = it["title"]
            tick = [s for s in uni if re.search(rf"\b{s}\b", t) or (names.get(s) and re.search(names[s], t, re.I))]
            found.append({"seen": NOW.strftime("%H:%M"), "source": src, "title": t[:200], "url": it["url"], "pub": it["pub"],
                          "tickers": tick, "cause": cause_of(t), "ai": None})
            seen.add(it["url"])
    raw["items"] = (raw["items"] + found)[-600:]
    raw["asOf"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save(raw_p, raw)
    # the rule-tagged version goes straight into the file ARCOS reads; the PC's Ollama upgrades each line later
    np_ = P("arcos", "news", f"{TODAY}.json")
    cur = load(np_, [])
    cur = cur if isinstance(cur, list) else cur.get("items", [])
    ai = load(P("arcos", "news", "ai", f"{TODAY}.json"), {}) or {}
    for x in cur:   # apply the PC's local-AI paraphrases to earlier robot lines
        a = ai.get(x.get("url"))
        if a and x.get("source", "").startswith("robot") and "AI" not in x["source"]:
            x.update(headline=a.get("line") or x["headline"], cause=a.get("cause") or x["cause"], source=x["source"] + " + local AI")
    have = {x.get("url") for x in cur}
    for it in found:
        if (it["tickers"] or it["cause"] == "macro") and it["url"] not in have:
            cur.append({"time": it["seen"], "headline": it["title"], "tickers": it["tickers"], "cause": it["cause"],
                        "url": it["url"], "source": f"robot ({it['source']})"})
    save(np_, cur)
    print(f"news: {len(found)} new headlines, {sum(1 for x in found if x['tickers'])} on our names")
    return ["arcos/news"]


# ------------------------------------------------------------------ earnings (SEC 8-K item 2.02)
def cik_map():
    p = P("arcos", "cik.json")
    m = load(p)
    if m:
        return m
    d = json.loads(get("https://www.sec.gov/files/company_tickers.json"))
    m = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in d.values()}
    keep = {k: m[k] for k in universe() if k in m}
    save(p, keep)
    return keep


def strip_html(b):
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", b.decode("utf-8", "ignore"))
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def earnings():
    ciks = cik_map()
    since = (NOW.date() - timedelta(days=1)).isoformat()
    out_p = P("arcos", "earnings", "raw", f"{TODAY}.json")
    out = load(out_p, {"date": TODAY, "items": []})
    have = {i["accession"] for i in out["items"]}
    for sym, cik in ciks.items():
        try:
            sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
        except Exception as e:
            print(f"sec {sym}: {str(e)[:60]}", file=sys.stderr); continue
        r = sub.get("filings", {}).get("recent", {})
        for i, form in enumerate(r.get("form", [])):
            if form != "8-K" or r["filingDate"][i] < since or "2.02" not in (r.get("items", [""] * 999)[i] or ""):
                continue
            acc = r["accessionNumber"][i]
            if acc in have:
                continue
            base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/"
            text = ""
            try:
                idx = json.loads(get(base + "index.json"))
                docs = [x["name"] for x in idx["directory"]["item"] if x["name"].lower().endswith((".htm", ".html"))]
                ex = [d for d in docs if "99" in d.lower() and "ex" in d.lower()] or docs
                text = strip_html(get(base + ex[0]))[:7000]
            except Exception as e:
                text = f"(could not read the release: {str(e)[:60]})"
            out["items"].append({"sym": sym, "filed": r["filingDate"][i], "accession": acc, "url": base, "text": text, "ai": None})
            have.add(acc)
    save(out_p, out)
    print(f"earnings: {len(out['items'])} releases on file for {TODAY}")
    return ["arcos/earnings", "arcos/cik.json"]


# ------------------------------------------------------------------ COT (CFTC public reporting API, free)
COT = {  # name: (dataset, contract code, who to watch)
    "Gold": ("72hh-3qpy", "088691", "managed money"),
    "Silver": ("72hh-3qpy", "084691", "managed money"),
    "Crude oil (WTI)": ("72hh-3qpy", "067651", "managed money"),
    "S&P 500 (E-mini)": ("gpe5-46if", "13874A", "leveraged funds"),
    "Nasdaq 100 (E-mini)": ("gpe5-46if", "209742", "leveraged funds"),
    "US dollar index": ("gpe5-46if", "098662", "leveraged funds"),
}
FIELDS = {"managed money": ("m_money_positions_long_all", "m_money_positions_short_all"),
          "leveraged funds": ("lev_money_positions_long", "lev_money_positions_short"),
          "commercials": ("prod_merc_positions_long", "prod_merc_positions_short")}


def cot():
    rows, out = [], {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "source": "CFTC Commitments of Traders (public reporting API), weekly, positions as of Tuesday", "markets": {}}
    for name, (ds, code, who) in COT.items():
        q = urllib.parse.urlencode({"cftc_contract_market_code": code, "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 160})
        try:
            data = json.loads(get(f"https://publicreporting.cftc.gov/resource/{ds}.json?{q}"))
        except Exception as e:
            print(f"cot {name}: {str(e)[:80]}", file=sys.stderr); continue
        lf, sf = FIELDS[who]
        hist = []
        for d in data:
            try:
                hist.append((d["report_date_as_yyyy_mm_dd"][:10], float(d[lf]) - float(d[sf]), float(d.get("open_interest_all") or 0)))
            except Exception:
                continue
        if len(hist) < 10:
            continue
        nets = [h[1] for h in hist]
        lo, hi = min(nets), max(nets)
        idx = round((nets[0] - lo) / (hi - lo) * 100) if hi > lo else 50
        ch = nets[0] - nets[1]
        extreme = "crowded LONG" if idx >= 90 else "crowded SHORT" if idx <= 10 else ""
        out["markets"][name] = {"date": hist[0][0], "who": who, "net": int(nets[0]), "week_change": int(ch),
                                "cot_index_3y": idx, "open_interest": int(hist[0][2]), "extreme": extreme}
        rows.append([hist[0][0], name, who, int(nets[0]), int(ch), idx, extreme])
    if not out["markets"]:
        print("cot: no data"); return []
    save(P("arcos", "cot.json"), out)
    hist_p = P("arcos", "cot.csv")
    old = []
    if os.path.exists(hist_p):
        with open(hist_p, encoding="utf-8") as f:
            old = list(csv.reader(f))[1:]
    keys = {(r[0], r[1]) for r in old}
    with open(hist_p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["report_date", "market", "group", "net_contracts", "week_change", "cot_index_3y", "extreme"])
        for r in old + [r for r in rows if (r[0], r[1]) not in keys]:
            w.writerow(r)
    lines = [f"📦 COT weekly (CFTC, positions as of {rows[0][0]})",
             *[f"{n}: {m['who']} net {m['net']:+,} ({m['week_change']:+,} wk) · 3-yr index {m['cot_index_3y']}" + (f" · ⚠️ {m['extreme']}" if m["extreme"] else "")
               for n, m in out["markets"].items()],
             "COT index: 0 = most short in 3 years, 100 = most long. Extremes often precede turns; not a timing tool alone.",
             "History: arcos/cot.csv (open in Excel / Google Sheets). Educational, not advice."]
    text = "\n".join(lines)
    os.makedirs(P("hq", "outbox"), exist_ok=True)
    with open(P("hq", "outbox", f"ceo-desk__{NOW:%Y%m%d-%H%M}-cot.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    save(P("hq", "reports", f"cot-{TODAY}.json"), {"mode": "cot", "date": TODAY, "channel": "ceo-desk", "text": text, "ai_take": None,
                                                    "asOf": out["asOf"]})
    print(text)
    return ["arcos/cot.json", "arcos/cot.csv", "hq"]


def main(mode):
    if (load(P("control.json"), {}) or {}).get("shutdown"):
        print("Shutdown switch on."); return
    paths = {"news": news, "earnings": earnings, "cot": cot}[mode]()
    if not paths or "--dry" in sys.argv:
        return
    if os.environ.get("DISCORD_BOT_TOKEN") and mode == "cot":
        subprocess.run([sys.executable, "discord_hq.py", "outbox"], cwd=ROOT, check=False)
    if os.environ.get("GITHUB_ACTIONS") or "--push" in sys.argv:
        import owlgit
        owlgit.push(f"Intel robot: {mode}", *paths)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if not a or a[0] not in ("news", "earnings", "cot"):
        sys.exit("usage: python intel_job.py news|earnings|cot [--dry] [--push]")
    main(a[0])
