"""Builds data/ARCOS_COT.xlsx: the 9-tab workbook (opens in Excel and imports into Google Sheets).
Only real CFTC rows go into the data tabs. Anything not yet connected (e.g. IBKR live prices) is labeled PLACEHOLDER.
"""
import csv, json, os
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from cot import indicators
from cot.registry import DATASETS, MARKETS

HEAD = PatternFill("solid", fgColor="1F2A44")
HFONT = Font(color="FFFFFF", bold=True)
WARN = PatternFill("solid", fgColor="FFF2CC")


def sheet(wb, title, header, rows, widths=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.fill, c.font = HEAD, HFONT
    for r in rows:
        ws.append(r)
    ws.freeze_panes = "A2"
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(h, max(12, min(45, len(str(h)) + 4)))
    return ws


def text_sheet(wb, title, lines, width=110):
    ws = wb.create_sheet(title)
    ws.column_dimensions["A"].width = width
    for ln in lines:
        ws.append([ln])
        c = ws.cell(ws.max_row, 1)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if ln and (ln.isupper() or ln.startswith("#")):
            c.font = Font(bold=True, size=12)
    return ws


def load(data, m):
    p = os.path.join(data, f"records_{m}.csv")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        out = []
        for r in csv.DictReader(f):
            for k in ("long", "short", "spread", "open_interest", "net"):
                r[k] = float(r[k]) if r[k] not in ("", None) else None
            out.append(r)
        return out


def build_workbook(data):
    latest = json.load(open(os.path.join(data, "cot_latest.json")))
    wb = Workbook(); wb.remove(wb.active)
    gen = latest.get("asOf", "")

    text_sheet(wb, "START HERE", [
        "ARCOS COT INTELLIGENCE",
        f"Generated {gen} UTC by the ARCOS COT engine (arcos-cot/run.py). Research and decision support only: it never places orders.",
        "",
        "WHAT IT IS",
        "Weekly CFTC Commitments of Traders positioning for six futures markets (Gold, Silver, Nasdaq-100, S&P 500, Crude Oil, U.S. Dollar Index),",
        "turned into net positions, COT Index (156-week), extremes, divergence and a transparent evidence score per market.",
        "",
        "DATA SOURCES",
        "CFTC Public Reporting Environment, Socrata API: https://publicreporting.cftc.gov (free, official). Dataset IDs on the MARKET MAP tab.",
        "Prices for trend context: Yahoo weekly closes (free, DELAYED/HISTORICAL). Live confirmation: Interactive Brokers adapter (not connected yet).",
        "",
        "UPDATE FREQUENCY",
        "Positions are as of Tuesday and normally published Friday 3:30 pm ET. The robot checks Friday evening and Saturday; holiday weeks publish later.",
        "",
        "HOW TO USE IN GOOGLE SHEETS",
        "Google Drive > New > File upload > choose ARCOS_COT.xlsx > open it > File > Save as Google Sheets.",
        "",
        "IMPORTANT LIMITATIONS",
        "COT is NOT live data: it is 3 days old when published and describes Tuesday.",
        "Publication time: the API does not give it, so published_at is the STANDARD SCHEDULE (Friday 15:30 ET); first_seen_at is when this engine first saw a row.",
        "Backtests must use max(published_at, first_seen_at) to avoid look-ahead bias.",
        "Evidence scores are a transparent tally, not probabilities. They are untested until the backtest tab is filled.",
        "Extremes (COT Index 90-100 / 0-10) are research thresholds, not trade signals. Not every divergence leads to a reversal.",
        "Nothing here is investment advice.",
    ])

    rows = []
    for m in MARKETS:
        for r in load(data, m):
            rows.append([r["market"], r["code"], r["family"], r["scope"], r["category"], r["report_date"], r["published_at"],
                         r.get("first_seen_at") or "", r["long"], r["short"], r["spread"], r["open_interest"], r["net"],
                         r["dataset_id"], r["source_record_id"]])
    sheet(wb, "COT RAW DATA", ["Market", "CFTC code", "Report family", "Trader category", "Scope", "Report date (Tue)",
                               "Published (schedule, UTC)", "First seen by engine", "Long", "Short", "Spreading",
                               "Open interest", "Net", "Dataset ID", "Source record ID"], [
        [r[0], r[1], r[2], r[4], r[3]] + r[5:] for r in rows])

    mm = []
    for m, s in MARKETS.items():
        v = latest["markets"].get(m, {}).get("verification", {})
        mm.append([m, s["name"], s["code"], "; ".join(v.get("official_names", [])) or "", v.get("status", ""),
                   DATASETS[s["primary"]]["family"], DATASETS[s["primary"]]["id"], DATASETS[s["primary"]]["scope"],
                   "Combined also available: " + DATASETS[s["primary"].replace("_fut", "_comb")]["id"],
                   latest["markets"].get(m, {}).get("weeks_stored", 0), s["spec"], s["yahoo"], f"{s['ib']['symbol']} @ {s['ib']['exchange']} (continuous)"])
    ws = sheet(wb, "MARKET MAP", ["Symbol", "Market", "CFTC code", "Official CFTC name (as returned)", "Mapping status",
                                  "Report family", "Dataset (futures only)", "Scope", "Futures+options", "Weeks stored",
                                  "Contract spec", "Yahoo symbol", "IBKR mapping"], mm, {"Official CFTC name (as returned)": 55, "Contract spec": 36})

    wa = []
    for m in MARKETS:
        recs = load(data, m)
        for c in sorted({r["category"] for r in recs}):
            for x in indicators.series(recs, c)[-260:]:
                wa.append([m, c, x["report_date"], x["net"], x["weekly_change"], x["net_pct_oi"], x["cot_index"], x["window_weeks"], x["extreme"]])
    sheet(wb, "WEEKLY ANALYSIS", ["Market", "Trader category", "Report date", "Net", "Weekly change", "Net % of OI",
                                  "COT Index (156w)", "Window weeks", "Extreme"], wa)

    lp = os.path.join(data, "live_confirmation.json")
    live = json.load(open(lp)) if os.path.exists(lp) else {}
    lrows = []
    for m in MARKETS:
        x = (live.get("markets") or {}).get(m)
        if x and "price" in x:
            lrows.append([m, x.get("price"), x.get("timestamp"), live.get("provider"), x.get("data_type"), x.get("volume"), "",
                          x.get("vwap"), x.get("atr14"), x.get("trend"), "", "", "from ibkr_live.py " + str(live.get("asOf", ""))])
        else:
            lrows.append([m, "", "", "Interactive Brokers", "real-time (when connected)", "", "", "", "", "", "", "",
                          "PLACEHOLDER: run ibkr_live.py on your computer with TWS/IB Gateway open"])
    ws = sheet(wb, "LIVE CONFIRMATION", ["Market", "Live price", "Timestamp", "Provider", "Data type", "Volume", "Open interest",
                                        "VWAP", "ATR (14d)", "Trend", "Momentum", "Volatility", "Status"], lrows)
    for row in ws.iter_rows(min_row=2):
        if str(row[-1].value).startswith("PLACEHOLDER"):
            for c in row: c.fill = WARN

    sl = []
    p = os.path.join(data, "signal_log.csv")
    if os.path.exists(p):
        with open(p) as f:
            for r in csv.DictReader(f):
                sl.append([r["logged_at"], r["market"], r["direction"], r["classification"], r["evidence_score"], r["cot_report_date"],
                           r["cot_published_at"], r["market_timestamp"], r["positioning_evidence"], r["technical_evidence"],
                           r["volume_evidence"], r["conflicting_evidence"], r["invalidation"]])
    sheet(wb, "SIGNAL LOG", ["Logged at", "Market", "Direction", "Classification", "Evidence score (0-100, not a probability)",
                             "COT report date", "COT published", "Market timestamp", "Positioning evidence", "Technical evidence",
                             "Volume evidence", "Conflicting evidence", "Invalidation"], sl, {"Positioning evidence": 60, "Invalidation": 50})

    sheet(wb, "DATA DICTIONARY", ["Field", "Meaning / calculation"], [
        ["Report date", "Tuesday the positions were measured (official CFTC field report_date_as_yyyy_mm_dd)."],
        ["Published", "Standard CFTC release time: Friday 15:30 ET after the report date (holiday weeks later). Schedule-based."],
        ["First seen by engine", "When this engine first downloaded the row. Blank for history loaded on the first run."],
        ["Long / Short / Spreading", "Official positions for the trader category, in contracts."],
        ["Net", "Long - Short."],
        ["Weekly change", "Net this week - net last week."],
        ["Net % of OI", "Net / total open interest x 100."],
        ["COT Index (156w)", "100 x (Net - lowest Net in last 156 weeks) / (highest - lowest). Window weeks < 156 means less history."],
        ["Extreme", "HIGH = index 90-100, LOW = 0-10, MID otherwise. Research thresholds only."],
        ["Fast money", "Managed Money (commodities) and Leveraged Funds (financials): speculative funds."],
        ["Slow money", "Producer/Merchant and Swap Dealer (commodities), Asset Manager and Dealer (financials): hedgers and long-horizon institutions."],
        ["Evidence score", "Starts at 50; each listed component adds/subtracts points. Audit trail in cot_latest.json. Not a probability."],
        ["Dataset ID", "CFTC Socrata dataset identifier (see MARKET MAP)."],
        ["Source record ID", "The CFTC row id, for tracing any number back to the official record."],
    ], {"Meaning / calculation": 110})

    sheet(wb, "BUILD PLAN", ["Phase", "Milestone", "Status", "Notes"], [
        [1, "Inspect existing ARCOS repo, document architecture", "Done", "COT built as a separate module: arcos-cot/"],
        [2, "Verify CFTC datasets and contract mappings", "Done (checked every run)", "See MARKET MAP mapping status"],
        [3, "Independent COT module + storage", "Done", "CSV files now (simple); PostgreSQL/FastAPI later if needed"],
        [4, "Historical CFTC ingestion", "Done", "Full history on first run"],
        [5, "Automated weekly updates", "Done", "GitHub robot Fri evening + Sat; free, no AI"],
        [6, "Positioning calculations", "Done", "Net, change, %OI, COT Index, extremes, divergence"],
        [7, "Live market-data adapter (IBKR)", "Built, NOT connected", "Needs TWS/IB Gateway + CME/COMEX/NYMEX/ICE data subscriptions on your account"],
        [8, "Signal engine", "First version", "Transparent evidence score; must be backtested"],
        [9, "Dashboard in ARCOS app", "Not started", ""],
        [10, "Backtesting and validation", "Not started", "Train / validation / out-of-sample; costs, slippage, roll method"],
        [11, "Security review and deployment", "Open", "Repo is PUBLIC today: code is visible. Private repo needs GitHub Pro"],
        [12, "Documentation and monitoring", "Started", "README + run_log.jsonl"],
    ], {"Milestone": 45, "Notes": 70})

    cp = os.path.join(os.path.dirname(data), "CLAUDE_PROMPT.md")
    text_sheet(wb, "CLAUDE PROMPT", open(cp).read().splitlines() if os.path.exists(cp) else ["See arcos-cot/CLAUDE_PROMPT.md"])

    out = os.path.join(data, "ARCOS_COT.xlsx")
    wb.save(out)
    return out
