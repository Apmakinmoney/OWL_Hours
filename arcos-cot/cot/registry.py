"""Market registry: the six futures markets mapped to official CFTC records.

The code alone is not trusted: every fetch checks that the official market_and_exchange_names text returned by the CFTC
contains the expected words, and the result is written to the MARKET MAP tab as VERIFIED or MISMATCH.

Dataset IDs (CFTC Public Reporting Environment, Socrata SODA API, https://publicreporting.cftc.gov):
  72hh-3qpy  Disaggregated, futures only        (commodities: Producer/Merchant, Swap Dealer, Managed Money, Other, Nonreportable)
  kh3c-gbw2  Disaggregated, futures + options combined
  gpe5-46if  Traders in Financial Futures (TFF), futures only   (financials: Dealer, Asset Manager, Leveraged Funds, Other, Nonreportable)
  yw9f-hn96  TFF, futures + options combined
  6dca-aqww  Legacy, futures only                (Commercial, Non-commercial, Nonreportable)
  jun7-fc8e  Legacy, futures + options combined
Status of each ID: 72hh-3qpy verified by a live fetch on 2026-12-06 (COMEX gold, report 2026-12-01).
The others are confirmed at run time by the robot (a dataset that returns no rows for a known code is flagged).
"""

DATASETS = {
    "disagg_fut": {"id": "72hh-3qpy", "family": "Disaggregated", "scope": "Futures only"},
    "disagg_comb": {"id": "kh3c-gbw2", "family": "Disaggregated", "scope": "Futures and options combined"},
    "tff_fut": {"id": "gpe5-46if", "family": "Traders in Financial Futures", "scope": "Futures only"},
    "tff_comb": {"id": "yw9f-hn96", "family": "Traders in Financial Futures", "scope": "Futures and options combined"},
    "legacy_fut": {"id": "6dca-aqww", "family": "Legacy", "scope": "Futures only"},
    "legacy_comb": {"id": "jun7-fc8e", "family": "Legacy", "scope": "Futures and options combined"},
}

# code: CFTC contract market code. expect: groups of words; the official name must contain at least one word from EVERY group
# (the CFTC renames markets now and then, e.g. NYMEX crude is listed as "WTI-PHYSICAL"). primary: the report family used
# for the signals (Disaggregated for physical commodities, TFF for financials), legacy kept for long history.
MARKETS = {
    "GC": {"name": "Gold", "code": "088691", "expect": [["GOLD"], ["COMMODITY EXCHANGE"]], "primary": "disagg_fut",
           "spec": "COMEX Gold, 100 troy oz", "yahoo": "GC=F", "ib": {"symbol": "GC", "exchange": "COMEX"}},
    "SI": {"name": "Silver", "code": "084691", "expect": [["SILVER"], ["COMMODITY EXCHANGE"]], "primary": "disagg_fut",
           "spec": "COMEX Silver, 5,000 troy oz", "yahoo": "SI=F", "ib": {"symbol": "SI", "exchange": "COMEX"}},
    "CL": {"name": "Crude Oil (WTI)", "code": "067651", "expect": [["CRUDE", "WTI"], ["NEW YORK MERCANTILE"]], "primary": "disagg_fut",
           "spec": "NYMEX WTI Light Sweet Crude, 1,000 bbl", "yahoo": "CL=F", "ib": {"symbol": "CL", "exchange": "NYMEX"}},
    "ES": {"name": "S&P 500 (E-mini)", "code": "13874A", "expect": [["S&P 500"], ["CHICAGO MERCANTILE"]], "primary": "tff_fut",
           "spec": "CME E-mini S&P 500, $50 x index", "yahoo": "ES=F", "ib": {"symbol": "ES", "exchange": "CME"}},
    "NQ": {"name": "Nasdaq-100 (E-mini)", "code": "209742", "expect": [["NASDAQ"], ["CHICAGO MERCANTILE"]], "primary": "tff_fut",
           "spec": "CME E-mini Nasdaq-100, $20 x index", "yahoo": "NQ=F", "ib": {"symbol": "NQ", "exchange": "CME"}},
    "DX": {"name": "U.S. Dollar Index", "code": "098662", "expect": [["USD INDEX", "DOLLAR INDEX"], ["ICE"]], "primary": "tff_fut",
           "spec": "ICE US Dollar Index, $1,000 x index", "yahoo": "DX-Y.NYB", "ib": {"symbol": "DX", "exchange": "NYBOT"}},
}

# Trader categories per report family, matched to the official field names by pattern (the CFTC's names have quirks,
# e.g. a double underscore in some swap-dealer fields), so a renamed field is caught as "missing", never guessed.
CATEGORIES = {
    "Disaggregated": {
        "Producer/Merchant": ("prod_merc_positions_long", "prod_merc_positions_short", None),
        "Swap Dealer": ("swap_positions_long", "swap__positions_short", "swap__positions_spread"),
        "Managed Money": ("m_money_positions_long", "m_money_positions_short", "m_money_positions_spread"),
        "Other Reportables": ("other_rept_positions_long", "other_rept_positions_short", "other_rept_positions_spread"),
        "Nonreportable": ("nonrept_positions_long", "nonrept_positions_short", None),
    },
    "Traders in Financial Futures": {
        "Dealer": ("dealer_positions_long", "dealer_positions_short", "dealer_positions_spread"),
        "Asset Manager": ("asset_mgr_positions_long", "asset_mgr_positions_short", "asset_mgr_positions_spread"),
        "Leveraged Funds": ("lev_money_positions_long", "lev_money_positions_short", "lev_money_positions_spread"),
        "Other Reportables": ("other_rept_positions_long", "other_rept_positions_short", "other_rept_positions_spread"),
        "Nonreportable": ("nonrept_positions_long", "nonrept_positions_short", None),
    },
}

# "Fast money" vs "slow money", as the CEO asked: speculative funds vs long-horizon institutions and hedgers.
FAST_MONEY = {"Managed Money", "Leveraged Funds"}
SLOW_MONEY = {"Asset Manager", "Producer/Merchant", "Swap Dealer", "Dealer"}
