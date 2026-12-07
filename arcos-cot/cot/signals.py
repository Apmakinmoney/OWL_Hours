"""Research signal engine (decision support only: it never places orders).

Each market is read through two lenses, kept separate so each can be tested on its own:
  SLOW money (hedgers / long-horizon institutions): Producer/Merchant (commodities) or Asset Manager (financials)
  FAST money (speculative funds): Managed Money (commodities) or Leveraged Funds (financials)
plus the price trend (close vs 10-week average) and the week's divergence.

Evidence score (0-100) is a transparent tally, NOT a probability: it starts at 50 and each component adds or subtracts
the points listed in "components", so anyone can audit it. It must be backtested before it is trusted.
"""
from .indicators import divergence

LENS = {
    "Disaggregated": {"slow": "Producer/Merchant", "fast": "Managed Money"},
    "Traders in Financial Futures": {"slow": "Asset Manager", "fast": "Leveraged Funds"},
}


def last(xs):
    return xs[-1] if xs else None


def build(market, family, by_cat, prices):
    """by_cat: {category: series()}; prices: list of {date, close} weekly (may be empty)."""
    lens = LENS[family]
    slow, fast = last(by_cat.get(lens["slow"], [])), last(by_cat.get(lens["fast"], []))
    if not slow or not fast:
        return {"market": market, "classification": "No-trade condition", "direction": "neutral", "evidence_score": None,
                "why": "missing positioning data"}
    comp, score = [], 50
    def add(pts, text):
        nonlocal score
        score += pts
        comp.append(f"{'+' if pts >= 0 else ''}{pts} {text}")
    # slow money follows fundamentals: high index = bullish lean
    if slow["cot_index"] is not None:
        if slow["cot_index"] >= 90: add(15, f"{lens['slow']} COT index {slow['cot_index']} (historically high)")
        elif slow["cot_index"] <= 10: add(-15, f"{lens['slow']} COT index {slow['cot_index']} (historically low)")
    # fast money at an extreme is crowded: contrarian
    if fast["cot_index"] is not None:
        if fast["cot_index"] >= 90: add(-10, f"{lens['fast']} crowded long (index {fast['cot_index']}), contrarian risk")
        elif fast["cot_index"] <= 10: add(10, f"{lens['fast']} crowded short (index {fast['cot_index']}), squeeze risk")
    if fast["weekly_change"]:
        add(5 if fast["weekly_change"] > 0 else -5, f"{lens['fast']} net {'+' if fast['weekly_change'] > 0 else ''}{int(fast['weekly_change']):,} this week")
    trend, pchg, div = None, None, None
    if len(prices) >= 11:
        ma = sum(p["close"] for p in prices[-10:]) / 10
        trend = "up" if prices[-1]["close"] > ma else "down"
        add(10 if trend == "up" else -10, f"price {'above' if trend == 'up' else 'below'} its 10-week average")
        pchg = prices[-1]["close"] - prices[-2]["close"]
        div = divergence(fast["weekly_change"], pchg)
        if div: add(5 if div.startswith("bullish") else -5, div + f" ({lens['fast']})")
    score = max(0, min(100, score))
    conflicts = [c for c in comp if (c.startswith("+") and score < 50) or (c.startswith("-") and score > 50)]
    direction = "bullish" if score >= 60 else "bearish" if score <= 40 else "neutral"
    extreme = any(x["extreme"] in ("HIGH", "LOW") for x in (slow, fast))
    if score >= 75: cls = "Strong bullish alignment"
    elif score <= 25: cls = "Strong bearish alignment"
    elif div and div.startswith("bullish"): cls = "Bullish positioning divergence"
    elif div and div.startswith("bearish"): cls = "Bearish positioning divergence"
    elif extreme: cls = "Extreme positioning"
    elif conflicts and direction == "neutral": cls = "Conflicting evidence"
    elif direction != "neutral" and trend and ((direction == "bullish") == (trend == "up")): cls = "Momentum confirmation"
    else: cls = "No-trade condition"
    inval = ("weekly close back below the 10-week average, or "+lens['fast']+" net turns down two weeks running") if direction == "bullish" else \
            ("weekly close back above the 10-week average, or "+lens['fast']+" net turns up two weeks running") if direction == "bearish" else "n/a"
    return {
        "market": market, "direction": direction, "classification": cls, "evidence_score": score,
        "cot_report_date": slow["report_date"], "cot_published_at": slow["published_at"],
        "market_timestamp": prices[-1]["date"] if prices else None, "price_source": "weekly close (delayed/historical)" if prices else None,
        "positioning_evidence": f"{lens['slow']} net {int(slow['net']):,} (index {slow['cot_index']}); {lens['fast']} net {int(fast['net']):,} (index {fast['cot_index']}, wk chg {int(fast['weekly_change'] or 0):,})",
        "technical_evidence": f"trend {trend or 'n/a'}" + (f", weekly price chg {pchg:+.2f}" if pchg is not None else ""),
        "volume_evidence": f"open interest {int(slow['open_interest'] or 0):,}",
        "components": comp, "conflicting_evidence": conflicts or ["none"], "invalidation": inval,
    }
