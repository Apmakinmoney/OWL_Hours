"""ARCOS Portable Rulebook (4.9.6, CEO Dec 2 2026: "make the ARCOS rules portable so I can hand them to Grok").

Reads the live rulebook and writes two files any AI or person can use on its own:
  arcos/ARCOS_RULEBOOK.md    plain English, paste straight into Grok (or any chat)
  arcos/ARCOS_RULEBOOK.json  the same rules as data

Sources (nothing is typed in by hand, so the copy never goes stale):
  arcos/registry.json         live version params + paper candidates + promotion gates
  arcos/universe.json         what ARCOS may trade, never-list, option contract rules
  arcos/creator_playbook.json the CEO's 'eye' rules
  vol_regime.py               the VIX regime table

Runs from .github/workflows/rulebook.yml whenever any source changes. Read-only: it changes no trading logic.
Usage: python arcos_rulebook.py [--check]   (--check exits 1 if the committed files are out of date)
"""
import json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from vol_regime import REGIME_RULES  # noqa: E402

TRIGGERS = {
    "opening_range_breakout_15_30": "Opening-range break: price breaks the first 15-30 minute high (calls) or low (puts) on volume",
    "vwap_reclaim_reject": "VWAP reclaim (calls) or VWAP rejection (puts)",
    "prior_day_hi_lo_break": "Break of the prior day's high (calls) or low (puts)",
}
CONFIRMS = {
    "vwap_trend_and_owl_lean_agree": "VWAP trend and the Owl clock's lean point the same way",
    "ncp_npp_flow": "Options flow agrees: net call premium rising for calls (net put premium for puts), ask-side buying",
    "price_volume": "Price and volume rise together",
    "trigger": "One of the entry triggers has fired",
}
SIT_OUT = {
    "fed_day_before_1pm": "Fed decision day: no new trades before 1:00 pm CT",
    "cpi_jobs_before_0930": "CPI or jobs report day: no new trades before 9:30 am CT",
    "owl_clarity_below_15": "Owl clock clarity under 15%: no clear lean, sit out",
    "earnings_hold": "Never hold an option through that company's earnings release",
}
SETUPS = {
    "pullback_20_50dma_uptrend": "Pullback to the 20- or 50-day moving average in an uptrend",
    "breakout_on_volume": "Breakout on above-average volume",
}
CORE_SIGNAL = ("Calls bought at the ask + puts sold, while volume and net call premium rise together = likely UP. "
               "The mirror (puts bought + calls sold, volume and net put premium rising) = likely DOWN. "
               "Most trades should come from this pattern.")
HEAVY_LEVEL = ("Enter just above a heavy support level (dealer gamma / heavy options levels, prior day high/low, VWAP) "
               "for calls, or just below heavy resistance for puts. Log the level as proof on every trade.")
MANDATE = ("ARCOS is a rules-based options desk. Goal: a steady, repeatable edge. Long calls and long puts only - "
           "never spreads, never selling options, no crypto. Every trade is logged with entry, exit, P&L and the reason.")


def load(rel):
    with open(os.path.join(ROOT, rel)) as f:
        return json.load(f)


def build():
    reg, uni, play = load("arcos/registry.json"), load("arcos/universe.json"), load("arcos/creator_playbook.json")
    live_id = reg["live"]
    live = reg["versions"][live_id]
    p = live["params"]
    cands = reg["candidates"] if isinstance(reg["candidates"], list) else list(reg["candidates"].values())
    paper = [c for c in cands if c.get("status") == "paper"]
    o = uni.get("option_rules", {})
    sw = p.get("swing", {})

    data = {
        "name": "ARCOS rulebook",
        "version": live_id,
        "live_since": live.get("since"),
        "approved_by": live.get("approved_by"),
        "source_updated": max(filter(None, [live.get("since"), play.get("updated")] + [c.get("paper_start") for c in paper])),
        "mandate": MANDATE,
        "universe": {"etfs": uni["etfs"], "stocks": uni["stocks"], "never": uni["never"], "zero_dte_only": p["universe_0dte"]},
        "contracts": {
            "default_expiry": o.get("dte"),
            "zero_dte": p.get("contracts_spy_qqq") or f"Only on {', '.join(p['universe_0dte'])} with very strong momentum; otherwise {p['fallback_expiry_days'][0]}-{p['fallback_expiry_days'][1]} day expiry",
            "delta_spy_qqq": f"{p['delta'][0]}-{p['delta'][1]}",
            "delta_stocks": o.get("delta"),
            "liquidity": o.get("liquidity"),
        },
        "entry": {
            "not_before_ct": p["entry_after_ct"],
            "analysis_from_ct": p.get("analysis_from_ct"),
            "momentum_window_ct": p.get("momentum_window_ct"),
            "full_thesis_after_ct": p.get("full_thesis_after_ct"),
            "triggers": [TRIGGERS.get(t, t) for t in p["triggers"]],
            "all_must_confirm": [CONFIRMS.get(c, c) for c in p["confirm"]],
            "core_flow_signal": CORE_SIGNAL,
            "heavy_level_rule": HEAVY_LEVEL,
            "thesis_required": p.get("thesis_required", {}).get("fields", []),
            "exit_if_thesis_invalidated": p.get("thesis_required", {}).get("exit_on_invalidation", False),
            "invalidation_closes": p.get("invalidation_closes", 1),
        },
        "exits": {
            "take_profit_pct": p["take_profit_pct"],
            "stop_pct": p["stop_pct"],
            "trailing_stop": ("Floors: once up +20% the floor is breakeven; once up +35% it is +15%; after the first +50% sale, runners keep a +35% floor (cap +100%)" if p.get('profit_management') else f"Once up {p['trail_trigger_pct']}%, the stop moves to lock +{p['trail_floor_pct']}%"),
            "scale_out": p.get("scale_out"),
            "force_close_ct": p["force_close_ct"],
            "order_types": "When the CEO says 'get me out': market order. When ARCOS sets the price itself: limit order.",
            "stop_ladder": (p.get("stop_ladder") or {}).get("how"),
            "take_profit_order": p.get("take_profit_order"),
            "entry_orders": p.get("entry_orders"),
        },
        "risk": {
            "max_open_positions": p["max_open_positions"],
            "max_0dte_trades_per_day": p["max_0dte_trades_day"],
            "second_position": p.get("second_position"),
            "real_small_account": p.get("real_small_account"),
            "event_mornings": p.get("event_mornings"),
            "day_stop_pct": p["day_stop_pct"],
            "kill_switch_from_high_pct": p["kill_switch_from_high_pct"],
            "sizing": (f"Max {p['max_pct_per_trade']}% of the account per trade, from day one" if p.get("max_pct_per_trade") else
                       f"Whole account may be used until it reaches ${p.get('full_account_until', p['size_full_account_until']):,}; after that max {p.get('max_pct_per_trade_from_1000', p['size_pct_after'])}% of the account per trade"),
        },
        "sit_out": [SIT_OUT.get(s, s) for s in p["sit_out"]],
        "volatility_regimes": [{"regime": n, "when": w, "rules": r} for n, w, r in REGIME_RULES],
        "swing": {
            "setups": [SETUPS.get(s, s) for s in sw.get("setups", [])],
            "flow_must_confirm": sw.get("flow_confirm"),
            "expiry_weeks": sw.get("dte_weeks"),
            "delta": sw.get("delta"),
            "target_R": sw.get("target_r"),
            "sell_half_at_R": sw.get("scale_half_at_r"),
        },
        "ceo_directives": [p[k] for k in ("orb_entry", "thesis_required", "exits_rulebook_only", "explore_flex", "kronos", "ceo_thesis")
                           if k in p and isinstance(p[k], str)] + ([p["thesis_required"]["strong_thesis"]] if isinstance(p.get("thesis_required"), dict) and p["thesis_required"].get("strong_thesis") else [])
                          + [f"Profit management - {k.replace('_',' ')}: {v}" for k, v in (p.get("profit_management") or {}).items()]
                          + ([f"No entry until {p['data_release_wait_min']} minutes after any data release."] if p.get("data_release_wait_min") else []),
        "eye_rules": [{"n": e["n"], "name": e["name"], "rule": e["rule"]} for e in play.get("eye_rules", [])],
        "scalp_book": ("Separate $500 paper book. SPY/QQQ 0DTE momentum scalps every minute 8:45-9:30 CT, up to 30 entries a day: "
                       "call when the 1-min close is above VWAP and the 8:30-8:45 opening-range high, higher than 3 bars ago, on 1.2x volume (put = mirror). "
                       "Same exits (+50% / -40% stop, -20% and half size on jobs/CPI mornings, floors +20%->breakeven, +35%->+15%, runners +35% floor / +100% cap, 25% max), thesis exit after two 1-min closes back through VWAP, all closed by 9:30. "
                       "Fills are estimates (model-priced). Code: scalp_job.py.") if os.path.exists(os.path.join(ROOT, "scalp_job.py")) else None,
        "paper_tests_not_live": [{"id": c["id"], "change": c["change"], "status": c["status"], "since": c.get("paper_start")} for c in paper],
        "how_rules_change": "One change per version. A candidate must pass backtest, walk-forward and Monte Carlo gates, then "
                            f"{reg['gates'].get('paper_days', 10)} paper days, then the CEO approves it. Only the CEO promotes a version to live.",
    }
    return data, to_md(data)


def to_md(d):
    L = []
    a = L.append
    a(f"# ARCOS rulebook - {d['version']} (live)")
    a("")
    a(f"Live since {d['live_since']}, approved by the {d['approved_by']}. Built automatically from the live rules; "
      "do not edit by hand. All times are US Central (CT).")
    a("")
    a("> **How to use:** paste this whole file into Grok (or any AI) and say: \"Trade only by these rules. "
      "For every idea, show which rules it passes and fails before suggesting it.\"")
    a("")
    a("## Mandate")
    a(d["mandate"])
    a("")
    u = d["universe"]
    a("## What ARCOS may trade")
    a(f"- ETFs: {', '.join(u['etfs'])}")
    a(f"- Stocks ({len(u['stocks'])}): {', '.join(u['stocks'])}")
    a(f"- 0DTE allowed only on: {', '.join(u['zero_dte_only'])}")
    a(f"- Never: {', '.join(u['never'])}")
    a("")
    c = d["contracts"]
    a("## Picking the contract")
    a(f"- Expiry: {c['default_expiry']}")
    a(f"- 0DTE: {c['zero_dte']}")
    a(f"- Delta: {c['delta_stocks']}")
    a(f"- Liquidity: {c['liquidity']}")
    a("")
    e = d["entry"]
    a("## Entry")
    if e.get("analysis_from_ct"):
        a(f"- Start reading the market at {e['analysis_from_ct']} CT (the open); no entries before {e['not_before_ct']} CT.")
    else:
        a(f"- No new trades before {e['not_before_ct']} CT.")
    if e.get("momentum_window_ct"):
        w = e["momentum_window_ct"]
        a(f"- {w[0]}-{w[1]} CT is the momentum window (fast in-and-out trades). After {e['full_thesis_after_ct']} CT, full-thesis trades only.")
    a("- Triggers (one must fire):")
    for t in e["triggers"]:
        a(f"  - {t}")
    a("- Confirmations (all must agree):")
    for t in e["all_must_confirm"]:
        a(f"  - {t}")
    a(f"- **Core flow signal:** {e['core_flow_signal']}")
    a(f"- **Heavy-level rule:** {e['heavy_level_rule']}")
    if e["thesis_required"]:
        a(f"- **Thesis first:** before any order, write down {', '.join(e['thesis_required'])}. No thesis = no trade."
          + ((" If the invalidation hits, exit" + (f" (it must close past the level {e['invalidation_closes']} bars in a row on the 5-minute chart)." if e.get("invalidation_closes", 1) > 1 else "."))
             if e["exit_if_thesis_invalidated"] else ""))
    a("")
    x = d["exits"]
    a("## Exits")
    a(f"- Take profit: +{x['take_profit_pct']}%")
    a(f"- Stop: {x['stop_pct']}%")
    a(f"- Trailing stop: {x['trailing_stop']}")
    if x["scale_out"]:
        a(f"- Scale out: {x['scale_out']}")
    a(f"- Force close every day trade by {x['force_close_ct']} CT.")
    a(f"- Orders: {x['order_types']}")
    if x.get("stop_ladder"):
        a(f"- Stop ladder: {x['stop_ladder']}")
    if x.get("take_profit_order"):
        a(f"- Take-profit order: {x['take_profit_order']}")
    if x.get("entry_orders"):
        a(f"- Entry orders: {x['entry_orders']}")
    a("")
    r = d["risk"]
    a("## Risk limits")
    a(f"- Max open positions: {r['max_open_positions']}")
    a(f"- Max 0DTE trades per day: {r['max_0dte_trades_per_day']}")
    a(f"- Day stop: stop trading for the day at {r['day_stop_pct']}%")
    a(f"- Kill switch: stop everything at {r['kill_switch_from_high_pct']}% from the account high")
    a(f"- Sizing: {r['sizing']}")
    if r.get("second_position"):
        a(f"- Second position: {r['second_position']}")
    if r.get("real_small_account"):
        a(f"- Small real account: {r['real_small_account']}")
    if r.get("event_mornings"):
        ev = r["event_mornings"]
        a(f"- Jobs/CPI mornings: trade from {ev['trade_from_ct']} CT, {ev['entries']} entries, stop {ev['stop_pct']}%, {ev['size']} size, "
          f"max {ev['max_entries_before_0930']} entry before 9:30.")
    a("")
    a("## Sit out")
    for s in d["sit_out"]:
        a(f"- {s}")
    a("")
    a("## Volatility regime (read VIX1D / VIX9D / VIX / VIX3M first)")
    a("| Regime | When | What changes |")
    a("|---|---|---|")
    for g in d["volatility_regimes"]:
        a(f"| {g['regime']} | {g['when']} | {g['rules']} |")
    a("")
    s = d["swing"]
    if s["setups"]:
        a("## Swing trades")
        a(f"- Setups: {'; '.join(s['setups'])}")
        if s["flow_must_confirm"]:
            a("- Options flow must confirm.")
        a(f"- Expiry {s['expiry_weeks'][0]}-{s['expiry_weeks'][1]} weeks, delta {s['delta'][0]}-{s['delta'][1]}")
        a(f"- Target {s['target_R']}R; sell half at {s['sell_half_at_R']}R")
        a("")
    if d.get("ceo_directives"):
        a("## CEO directives (live)")
        for x in d["ceo_directives"]:
            a(f"- {x}")
        a("")
    if d["eye_rules"]:
        a("## The CEO's eye rules (judgment checks on every idea)")
        for r_ in d["eye_rules"]:
            a(f"{r_['n']}. **{r_['name']}** - {r_['rule']}")
        a("")
    if d.get("scalp_book"):
        a("## Scalp book (paper only)")
        a(d["scalp_book"])
        a("")
    if d["paper_tests_not_live"]:
        a("## Paper tests (NOT live - do not trade these)")
        for t in d["paper_tests_not_live"]:
            a(f"- {t['id']}: {t['change']} (paper since {t['since']})")
        a("")
    a("## How rules change")
    a(d["how_rules_change"])
    a("")
    a("---")
    a("Educational tool. Not investment advice or a recommendation.")
    return "\n".join(L) + "\n"


def main():
    data, md = build()
    out_md, out_js = os.path.join(ROOT, "arcos/ARCOS_RULEBOOK.md"), os.path.join(ROOT, "arcos/ARCOS_RULEBOOK.json")
    js = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        same = all(os.path.exists(f) and open(f).read() == t for f, t in ((out_md, md), (out_js, js)))
        print("rulebook up to date" if same else "rulebook OUT OF DATE")
        sys.exit(0 if same else 1)
    for f, t in ((out_md, md), (out_js, js)):
        with open(f, "w") as fh:
            fh.write(t)
    print(f"wrote ARCOS_RULEBOOK.md + .json for {data['version']}")


if __name__ == "__main__":
    main()
