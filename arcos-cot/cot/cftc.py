"""CFTC Commitments of Traders client + normalization.

Source: CFTC Public Reporting Environment (Socrata SODA API), https://publicreporting.cftc.gov/resource/<dataset>.json
Free, no key needed (an optional Socrata app token raises rate limits: set SOCRATA_APP_TOKEN).

Timing (why it matters): COT positions are as of TUESDAY and are normally published FRIDAY 3:30 pm Eastern (later when a
federal holiday falls in the week). The API does not carry the publication time, so every row keeps:
  report_date     the Tuesday observation date (official)
  published_at    the scheduled public release time (Friday 15:30 ET after report_date; marked basis="schedule")
  first_seen_at   when this engine first retrieved the row (basis="observed"), the conservative availability time
Backtests must only use a row from max(published_at, first_seen_at) onward to avoid look-ahead bias.
"""
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .registry import CATEGORIES, DATASETS, MARKETS

BASE = "https://publicreporting.cftc.gov/resource/{}.json"
ET = ZoneInfo("America/New_York")


def fetch(dataset_key, code, since=None, opener=urllib.request.urlopen, page=5000):
    """All rows for one contract code from one dataset, oldest first. Retries 3 times; raises on a bad response."""
    ds = DATASETS[dataset_key]["id"]
    where = f"cftc_contract_market_code='{code}'" + (f" AND report_date_as_yyyy_mm_dd > '{since}'" if since else "")
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"$where": where, "$order": "report_date_as_yyyy_mm_dd ASC", "$limit": page, "$offset": offset})
        req = urllib.request.Request(BASE.format(ds) + "?" + q, headers={"User-Agent": "ARCOS-COT/1.0"})
        tok = os.environ.get("SOCRATA_APP_TOKEN")
        if tok:
            req.add_header("X-App-Token", tok)
        for attempt in range(3):
            try:
                batch = json.loads(opener(req, timeout=60).read())
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        if not isinstance(batch, list):
            raise ValueError(f"{ds}: unexpected response")
        rows += batch
        if len(batch) < page:
            return rows
        offset += page


def scheduled_publication(report_date):
    """Friday 15:30 ET after the Tuesday report date (the standard schedule; holiday weeks publish later)."""
    d = datetime.strptime(report_date[:10], "%Y-%m-%d")
    fri = d + timedelta(days=(4 - d.weekday()) % 7 or 7)
    return fri.replace(hour=15, minute=30, tzinfo=ET).astimezone(timezone.utc).isoformat(timespec="minutes")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _field(row, pattern):
    for k in (pattern + "_all", pattern):
        if k in row:
            return _num(row[k]), k
    return None, None


def normalize(row, market, dataset_key, retrieved_at):
    """One official row -> one record per trader category, official category names kept, missing fields flagged."""
    fam = DATASETS[dataset_key]["family"]
    out, missing = [], []
    rd = (row.get("report_date_as_yyyy_mm_dd") or "")[:10]
    oi, _ = _field(row, "open_interest")
    for cat, (lp, sp, spp) in CATEGORIES[fam].items():
        lo, lk = _field(row, lp)
        sh, sk = _field(row, sp)
        spr, _ = _field(row, spp) if spp else (None, None)
        if lk is None or sk is None:
            missing.append(cat)
            continue
        out.append({
            "market": market, "code": row.get("cftc_contract_market_code"), "official_name": row.get("market_and_exchange_names"),
            "family": fam, "scope": DATASETS[dataset_key]["scope"], "dataset_id": DATASETS[dataset_key]["id"],
            "source_record_id": row.get("id"), "report_date": rd, "published_at": scheduled_publication(rd),
            "published_basis": "schedule", "retrieved_at": retrieved_at, "category": cat,
            "long": lo, "short": sh, "spread": spr, "open_interest": oi,
            "net": (lo - sh) if lo is not None and sh is not None else None,
        })
    return out, missing


def verify(market, rows):
    """The official name must contain every expected word; otherwise the mapping is not trusted."""
    names = {r.get("market_and_exchange_names", "") for r in rows[-5:]}
    exp = MARKETS[market]["expect"]
    ok = bool(names) and all(all(any(w.upper() in n.upper() for w in grp) for grp in exp) for n in names)
    return {"market": market, "code": MARKETS[market]["code"], "official_names": sorted(names), "expected_words": exp,
            "status": "VERIFIED" if ok else ("NO DATA" if not names else "MISMATCH")}
