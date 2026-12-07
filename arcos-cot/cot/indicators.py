"""Positioning math. Pure Python, no AI.

net            = long - short
weekly_change  = net - previous week's net
net_pct_oi     = net / open interest x 100
cot_index      = 100 x (net - rolling min) / (rolling max - rolling min), over the last 156 weeks (or all history if shorter,
                 flagged by window_weeks < 156)
extreme        = "HIGH" (90-100), "LOW" (0-10), else "MID". Research thresholds, not trade signals.
divergence     = positioning moved one way while price moved the other over the same week (needs weekly prices)
"""
WINDOW = 156


def series(records, category):
    rows = sorted((r for r in records if r["category"] == category and r["net"] is not None), key=lambda r: r["report_date"])
    out, prev = [], None
    for i, r in enumerate(rows):
        win = [x["net"] for x in rows[max(0, i - WINDOW + 1): i + 1]]
        lo, hi = min(win), max(win)
        idx = round(100 * (r["net"] - lo) / (hi - lo), 1) if hi > lo else None
        out.append({
            "report_date": r["report_date"], "published_at": r["published_at"], "category": category,
            "long": r["long"], "short": r["short"], "spread": r["spread"], "open_interest": r["open_interest"], "net": r["net"],
            "weekly_change": (r["net"] - prev) if prev is not None else None,
            "net_pct_oi": round(100 * r["net"] / r["open_interest"], 2) if r["open_interest"] else None,
            "cot_index": idx, "window_weeks": len(win),
            "extreme": None if idx is None else "HIGH" if idx >= 90 else "LOW" if idx <= 10 else "MID",
        })
        prev = r["net"]
    return out


def divergence(pos_change, price_change):
    """Positioning and price moved in opposite directions this week (either sign). None if data is missing."""
    if pos_change is None or price_change is None or pos_change == 0 or price_change == 0:
        return None
    if pos_change > 0 and price_change < 0:
        return "bullish divergence (positioning up, price down)"
    if pos_change < 0 and price_change > 0:
        return "bearish divergence (positioning down, price up)"
    return None
