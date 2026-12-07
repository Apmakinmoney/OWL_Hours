"""Economic and earnings calendar for Owl Hours. Runs after the daily job (see .github/workflows/daily.yml).

Writes calendar.json:
  events   upcoming CPI, jobs, PPI, GDP, PCE and retail-sales release dates (FRED, fact-checked against official schedules), Fed decision days, big-name earnings (Finnhub)
  prints   latest CPI inflation (year over year), unemployment rate and payroll change (FRED)
Keys: FRED_API_KEY and FINNHUB_API_KEY. If one source fails the rest still save, and the failure is listed under "warnings".
"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

FRED_KEY = os.environ.get("FRED_API_KEY", "").strip()
FH_KEY = os.environ.get("FINNHUB_API_KEY", "").strip()

# FRED release ids -> what we call them
RELEASES = {10: ("CPI inflation report", "cpi"), 50: ("Jobs report", "jobs"), 53: ("GDP", "gdp"),
            54: ("PCE inflation (Fed's favorite)", "pce"), 9: ("Retail sales", "retail")}

# Fed policy decision days (second day of each meeting, 2 pm ET). From federalreserve.gov, revised Nov 12, 2026.
# Oct 26-27, 2027 is a strategy-only meeting with no rate decision, so it is not listed.
FOMC = ["2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28",
        "2027-09-15", "2027-11-17", "2028-01-26"]

# Big names worth flagging on the earnings calendar
WATCH = set("""AAPL MSFT NVDA AMZN GOOGL GOOG META TSLA AVGO BRK.B JPM V MA UNH XOM CVX LLY JNJ WMT COST HD PG ORCL CRM ADBE
AMD NFLX INTC QCOM MU CSCO IBM TXN BAC WFC GS MS C KO PEP MCD NKE DIS BA CAT DE GE HON LMT RTX UPS FDX TGT LOW SBUX
PLTR CRWD PANW SNOW SHOP UBER ABNB COIN MSTR SMCI ARM TSM ASML NOW INTU AMAT LRCX KLAC MRVL DELL HPQ ADSK WDAY ZS NET
DDOG OKTA S FTNT CIBR""".split())


def log(m): print(m, flush=True)


def get_json(url, opener=urllib.request.urlopen, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "owl-hours/1.0 (personal research)"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read())


def fred_obs(series, start, opener):
    d = get_json(f"https://api.stlouisfed.org/fred/series/observations?series_id={series}&api_key={FRED_KEY}"
                 f"&file_type=json&observation_start={start}", opener)
    out = []
    for o in d.get("observations", []):
        try: out.append((o["date"], float(o["value"])))
        except (ValueError, KeyError, TypeError): continue
    if not out: raise ValueError(f"no data for {series}")
    return out


def release_dates(today, opener):
    out = []
    for rid, (name, kind) in RELEASES.items():
        d = get_json(f"https://api.stlouisfed.org/fred/release/dates?release_id={rid}&api_key={FRED_KEY}&file_type=json"
                     f"&realtime_start={today.isoformat()}&include_release_dates_with_no_data=true&sort_order=asc&limit=4", opener)
        for r in d.get("release_dates", []):
            if r.get("date", "") >= today.isoformat():
                log(f"  FRED release {rid} ({name}) on {r['date']}")
                out.append({"date": r["date"], "kind": kind, "title": name, "time": "8:30 am ET"})
    return out


def prints(opener):
    start = (datetime.now(timezone.utc) - timedelta(days=500)).strftime("%Y-%m-%d")
    p = {}
    cpi = fred_obs("CPIAUCSL", start, opener)
    if len(cpi) >= 13:
        last, prev = cpi[-1], cpi[-13]
        p["cpi"] = {"label": "CPI inflation, year over year", "value": round((last[1] / prev[1] - 1) * 100, 1), "unit": "%", "date": last[0]}
    u = fred_obs("UNRATE", start, opener)
    p["unrate"] = {"label": "Unemployment rate", "value": u[-1][1], "unit": "%", "date": u[-1][0],
                   "prev": u[-2][1] if len(u) > 1 else None}
    pay = fred_obs("PAYEMS", start, opener)
    if len(pay) >= 2:
        p["payrolls"] = {"label": "Jobs added last month", "value": int(round(pay[-1][1] - pay[-2][1])), "unit": "k", "date": pay[-1][0]}
    return p


def earnings(today, opener):
    end = (today + timedelta(days=14)).isoformat()
    d = get_json(f"https://finnhub.io/api/v1/calendar/earnings?from={today.isoformat()}&to={end}&token={FH_KEY}", opener)
    out = []
    for e in d.get("earningsCalendar", []) or []:
        sym = (e.get("symbol") or "").upper()
        if sym in WATCH and e.get("date"):
            hr = {"bmo": "before open", "amc": "after close"}.get(e.get("hour") or "", "")
            out.append({"date": e["date"], "kind": "earnings", "title": f"{sym} earnings", "symbol": sym, "time": hr,
                        "eps": e.get("epsEstimate")})
    return out


# 5.1.6 fact-check (CEO: accurate info). Official release dates, checked by hand against the publishers on 2026-12-07:
# BLS schedule (CPI, jobs, PPI), Census retail release schedule, BEA release schedule. Extend these lists when new
# schedules post. A FRED date that is not on the official list is kept but marked unconfirmed; an official date FRED
# missed is added. Kinds with no list here are passed through unchecked.
OFFICIAL = {
    "cpi":    ["2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10"],
    "jobs":   ["2026-12-04", "2027-01-08", "2027-02-05", "2027-03-05"],
    "ppi":    ["2026-12-15", "2027-01-14", "2027-02-12"],
    "retail": ["2026-12-16", "2027-01-15"],
    "gdp":    ["2026-12-23", "2027-01-28"],
    "pce":    ["2027-01-28"],  # Nov 2026 Personal Income and Outlays: BEA lists it as To Be Announced
}
OFFICIAL_THROUGH = "2027-03-10"   # past this date the lists above are incomplete, so nothing is flagged
TITLES = {k: v for v in RELEASES.values() for k in [v[1]]}
TITLES["ppi"] = ("PPI (wholesale inflation)", "ppi")
FIXES_PATH = "calendar_fixes.json"   # hand-checked earnings corrections: {"earnings": {"SYM": {"date","time","source"}}}


def fact_check(events, today, warnings, fixes=None, horizon=45):
    """Check macro dates against OFFICIAL and apply hand-checked earnings fixes. Returns events; adds notes to warnings."""
    t, h = today.isoformat(), (today + timedelta(days=horizon)).isoformat()
    macro = {k: set(e["date"] for e in events if e["kind"] == k) for k in OFFICIAL}
    out = []
    for e in events:
        k = e["kind"]
        if k in OFFICIAL and t <= e["date"] <= OFFICIAL_THROUGH:
            if e["date"] in OFFICIAL[k]: e["checked"] = True
            else:
                e["unconfirmed"] = True
                warnings.append(f"Fact-check: {e['title']} on {e['date']} is not on the official schedule (shown as unconfirmed)")
        out.append(e)
    for k, dates in OFFICIAL.items():
        for d in dates:
            if t <= d <= h and d not in macro[k]:
                out.append({"date": d, "kind": k, "title": TITLES[k][0], "time": "8:30 am ET", "checked": True})
                warnings.append(f"Fact-check: added {TITLES[k][0]} on {d} from the official schedule")
    for sym, f in ((fixes or {}).get("earnings") or {}).items():
        if not f.get("date") or f["date"] < t: continue
        for e in out:
            if e["kind"] == "earnings" and e.get("symbol") == sym:
                if e["date"] != f["date"]: warnings.append(f"Fact-check: {sym} earnings moved {e['date']} -> {f['date']} ({f.get('source','hand check')})")
                e["date"] = f["date"]
                if f.get("time"): e["time"] = f["time"]
                e["checked"] = True
    return out


def load_fixes(path=FIXES_PATH):
    try: return json.load(open(path))
    except Exception: return {}


def main(opener=urllib.request.urlopen, path="calendar.json", today=None):
    today = today or datetime.now(timezone.utc).date()
    events, warnings, pr = [], [], {}
    for d in FOMC:
        if d >= today.isoformat():
            events.append({"date": d, "kind": "fed", "title": "Fed rate decision", "time": "2:00 pm ET"})
    if FRED_KEY:
        try: events += release_dates(today, opener)
        except Exception as e: warnings.append(f"FRED calendar: {e}"); log(f"FRED calendar failed: {e}")
        try: pr = prints(opener)
        except Exception as e: warnings.append(f"FRED prints: {e}"); log(f"FRED prints failed: {e}")
    else:
        warnings.append("No FRED_API_KEY, so CPI and jobs dates were skipped")
    if FH_KEY:
        try: events += earnings(today, opener)
        except Exception as e: warnings.append(f"Earnings: {e}"); log(f"Earnings failed: {e}")
    else:
        warnings.append("No FINNHUB_API_KEY, so earnings were skipped")
    for e in events:
        if e["kind"] in ("cpi", "jobs", "pce", "retail", "gdp", "ppi"): e["time"] = "8:30 am ET"
        if e["kind"] == "fed": e["checked"] = True   # FOMC list is copied from federalreserve.gov
    events = fact_check(events, today, warnings, load_fixes())
    events.sort(key=lambda e: (e["date"], {"fed": 0, "cpi": 1, "jobs": 1, "ppi": 1, "pce": 2, "gdp": 2, "retail": 3}.get(e["kind"], 5), e["title"]))
    cutoff = (today + timedelta(days=45)).isoformat()
    events = [e for e in events if e["date"] <= cutoff]
    data = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "events": events, "prints": pr, "warnings": warnings}
    json.dump(data, open(path, "w"), indent=1)
    log(f"Saved {len(events)} events, {len(pr)} prints, {len(warnings)} warnings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
