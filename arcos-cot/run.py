"""ARCOS COT Intelligence Engine: weekly update. Run: python run.py   (no AI, no API key needed)

1. For each of the 6 markets, checks the official CFTC dataset for new weekly reports (first run pulls full history).
2. Verifies the contract mapping against the official market name.
3. Validates fields, de-duplicates, stores new rows, logs revisions (a changed number in an already-stored week).
4. Recomputes positioning indicators and research signals.
5. Writes data/cot_latest.json (for the app/ARCOS), data/signal_log.csv and the 9-tab workbook data/ARCOS_COT.xlsx.
Never invents a week: if the CFTC has nothing new, nothing new is written (the run log says so).
"""
import csv, json, os, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cot import cftc, indicators, signals
from cot.registry import DATASETS, MARKETS

DATA = os.path.join(HERE, "data")
FIELDS = ["market", "code", "official_name", "family", "scope", "dataset_id", "source_record_id", "report_date",
          "published_at", "published_basis", "first_seen_at", "retrieved_at", "category", "long", "short", "spread",
          "open_interest", "net"]
NUM = {"long", "short", "spread", "open_interest", "net"}


def load_records(m):
    p = os.path.join(DATA, f"records_{m}.csv")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [{k: (float(v) if k in NUM and v not in ("", None) else (None if k in NUM else v)) for k, v in r.items()} for r in csv.DictReader(f)]


def save_records(m, recs):
    with open(os.path.join(DATA, f"records_{m}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for r in sorted(recs, key=lambda r: (r["report_date"], r["category"])):
            w.writerow({k: r.get(k) for k in FIELDS})


def weekly_prices(sym):
    """Weekly closes from Yahoo (free, delayed). Used only for trend/divergence context, labeled as delayed."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=5y&interval=1wk"
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())["chart"]["result"][0]
        return [{"date": datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), "close": c}
                for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c is not None]
    except Exception as e:
        print(f"  prices {sym}: unavailable ({e})")
        return []


def main():
    os.makedirs(DATA, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    log = {"run_at": now, "markets": {}, "new_weeks": 0, "revisions": 0, "errors": []}
    latest, revisions = {"asOf": now, "markets": {}, "signals": []}, []
    for m, spec in MARKETS.items():
        dk = spec["primary"]
        recs = load_records(m)
        have = {(r["report_date"], r["category"]): r for r in recs}
        last_date = max((r["report_date"] for r in recs), default=None)
        try:
            # re-pull the last ~8 weeks too, to catch CFTC revisions
            since = datetime.fromordinal(datetime.strptime(last_date, "%Y-%m-%d").toordinal() - 56).strftime("%Y-%m-%d") if last_date else None
            rows = cftc.fetch(dk, spec["code"], since=since)
        except Exception as e:
            log["errors"].append(f"{m}: fetch failed: {e}")
            print(f"{m}: fetch failed: {e}")
            rows = []
        ver = cftc.verify(m, rows) if rows else {"market": m, "code": spec["code"], "status": "NO NEW ROWS" if recs else "NO DATA"}
        if rows and ver["status"] == "MISMATCH":
            log["errors"].append(f"{m}: mapping mismatch {ver['official_names']}, rows not stored")
            rows = []
        new = 0
        for row in rows:
            norm, missing = cftc.normalize(row, m, dk, now)
            if missing:
                log["errors"].append(f"{m} {row.get('report_date_as_yyyy_mm_dd','')[:10]}: missing fields for {missing}")
            for r in norm:
                key = (r["report_date"], r["category"])
                old = have.get(key)
                if old is None:
                    r["first_seen_at"] = now if last_date else ""   # history pulled on the first run has no observed time
                    have[key] = r; new += 1
                elif any((old.get(k) or 0) != (r.get(k) or 0) for k in ("long", "short", "spread", "open_interest")):
                    revisions.append({"market": m, "report_date": r["report_date"], "category": r["category"], "seen_at": now,
                                      "old": json.dumps({k: old.get(k) for k in ("long", "short", "spread", "open_interest")}),
                                      "new": json.dumps({k: r.get(k) for k in ("long", "short", "spread", "open_interest")})})
                    r["first_seen_at"] = old.get("first_seen_at", "")
                    have[key] = r
        recs = list(have.values())
        if recs:
            save_records(m, recs)
        weeks = len({r["report_date"] for r in recs})
        fam = DATASETS[dk]["family"]
        by_cat = {c: indicators.series(recs, c) for c in {r["category"] for r in recs}}
        px = weekly_prices(spec["yahoo"])
        sig = signals.build(m, fam, by_cat, px)
        latest["markets"][m] = {"name": spec["name"], "code": spec["code"], "family": fam, "dataset_id": DATASETS[dk]["id"],
                                "verification": ver, "weeks_stored": weeks,
                                "latest": {c: s[-1] for c, s in by_cat.items() if s}, "signal": sig}
        latest["signals"].append(sig)
        log["markets"][m] = {"new_rows": new, "weeks": weeks, "status": ver["status"]}
        log["new_weeks"] += new
        print(f"{m}: {ver['status']}, {weeks} weeks stored, {new} new rows -> {sig.get('classification')} ({sig.get('evidence_score')})")
    log["revisions"] = len(revisions)
    if revisions:
        p = os.path.join(DATA, "revisions.csv"); exists = os.path.exists(p)
        with open(p, "a", newline="") as f:
            w = csv.DictWriter(f, list(revisions[0].keys()))
            if not exists: w.writeheader()
            w.writerows(revisions)
    if log["new_weeks"] or revisions or not os.path.exists(os.path.join(DATA, "cot_latest.json")):
        json.dump(latest, open(os.path.join(DATA, "cot_latest.json"), "w"), indent=1, default=str)
        p = os.path.join(DATA, "signal_log.csv"); exists = os.path.exists(p)
        with open(p, "a", newline="") as f:
            cols = ["logged_at", "market", "direction", "classification", "evidence_score", "cot_report_date", "cot_published_at",
                    "market_timestamp", "positioning_evidence", "technical_evidence", "volume_evidence", "conflicting_evidence", "invalidation"]
            w = csv.DictWriter(f, cols, extrasaction="ignore")
            if not exists: w.writeheader()
            for s in latest["signals"]:
                w.writerow(dict(s, logged_at=now, conflicting_evidence="; ".join(s.get("conflicting_evidence", []))))
        from export import build_workbook
        build_workbook(DATA)
    else:
        print("No new CFTC report since the last run; nothing new written.")
    runs = os.path.join(DATA, "run_log.jsonl")
    with open(runs, "a") as f:
        f.write(json.dumps(log) + "\n")
    return 1 if log["errors"] and not log["new_weeks"] and not any(r["weeks"] for r in log["markets"].values()) else 0


if __name__ == "__main__":
    sys.exit(main())
