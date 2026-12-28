# ARCOS rulebook - v1.7 (live)

Live since 2026-12-03, approved by the CEO. Built automatically from the live rules; do not edit by hand. All times are US Central (CT).

> **How to use:** paste this whole file into Grok (or any AI) and say: "Trade only by these rules. For every idea, show which rules it passes and fails before suggesting it."

## Mandate
ARCOS is a rules-based options desk. Goal: a steady, repeatable edge. Long calls and long puts only - never spreads, never selling options, no crypto. Every trade is logged with entry, exit, P&L and the reason.

## What ARCOS may trade
- ETFs: SPY, QQQ
- Stocks (505): A, AAPL, ABBV, ABNB, ABT, ACGL, ACN, ADBE, ADI, ADM, ADP, ADSK, AEE, AEP, AES, AFL, AIG, AIZ, AJG, AKAM, ALB, ALGN, ALL, ALLE, AMAT, AMCR, AMD, AME, AMGN, AMP, AMT, AMZN, ANET, AON, AOS, APA, APD, APH, APO, APP, APTV, ARE, ARES, ASML, ATO, AVGO, AVY, AWK, AXON, AXP, AZO, BA, BAC, BALL, BAX, BBY, BDX, BE, BEN, BF.B, BG, BIIB, BKNG, BKR, BLK, BMY, BNY, BR, BRK.B, BRO, BSX, BX, BXP, C, CAH, CARR, CASY, CAT, CB, CBOE, CBRE, CCI, CCL, CDNS, CDW, CEG, CF, CFG, CHD, CHRW, CHTR, CI, CIEN, CINF, CL, CLX, CMCSA, CME, CMG, CMI, CMS, CNC, CNP, COF, COHR, COIN, COO, COP, COR, COST, CPAY, CPRT, CPT, CRH, CRL, CRM, CRWD, CSCO, CSGP, CSX, CTAS, CTSH, CVNA, CVS, CVX, D, DAL, DASH, DD, DDOG, DE, DECK, DELL, DG, DGX, DHI, DHR, DLR, DLTR, DOC, DOV, DOW, DPZ, DRI, DTE, DUK, DVA, DVN, DXCM, EBAY, ECHO, ECL, ED, EFX, EG, EIX, EL, ELV, EME, EMR, EOG, EQIX, EQT, ERIE, ES, ESS, ETN, ETR, EVRG, EW, EXC, EXE, EXPD, EXPE, EXR, F, FANG, FAST, FCX, FDS, FDX, FDXF, FE, FERG, FFIV, FICO, FIS, FISV, FITB, FIX, FLEX, FOX, FOXA, FRT, FSLR, FTNT, FTV, GD, GDDY, GE, GEHC, GEN, GEV, GILD, GIS, GL, GLW, GM, GNRC, GOOG, GOOGL, GPC, GPN, GRMN, GS, GWW, HAL, HAS, HBAN, HCA, HD, HIG, HII, HLT, HON, HONA, HPE, HPQ, HRL, HSIC, HST, HSY, HUBB, HUM, HWM, IBKR, IBM, ICE, IDXX, IEX, IFF, ILMN, INCY, INTC, INTU, INVH, IP, IQV, IR, IRM, ISRG, IT, ITW, IVZ, J, JBHT, JBL, JCI, JKHY, JNJ, JPM, KDP, KEY, KEYS, KHC, KIM, KKR, KLAC, KMB, KMI, KO, KR, L, LDOS, LEN, LH, LHX, LII, LIN, LITE, LLY, LMT, LNT, LOW, LRCX, LULU, LUV, LVS, LYB, LYV, MA, MAA, MAR, MAS, MCD, MCHP, MCK, MCO, MDLZ, MDT, MET, META, MGM, MKC, MLM, MMM, MNST, MO, MOS, MPC, MPWR, MRK, MRNA, MRSH, MRVL, MS, MSCI, MSFT, MSI, MTB, MTD, MU, NBIS, NCLH, NDAQ, NDSN, NEE, NEM, NFLX, NI, NKE, NOC, NOW, NRG, NSC, NTAP, NTRS, NUE, NVDA, NVR, NWS, NWSA, NXPI, O, ODFL, OKE, OKTA, OMC, ON, ORCL, ORLY, OTIS, OXY, P, PANW, PAYX, PCAR, PCG, PEG, PEP, PFE, PFG, PG, PGR, PH, PHM, PKG, PLD, PLTR, PM, PNC, PNR, PNW, PODD, PPG, PPL, PRU, PSA, PSX, PTC, PWR, PYPL, Q, QCOM, RCL, RDDT, REG, REGN, RF, RJF, RL, RMD, ROK, ROL, ROP, ROST, RSG, RTX, RVTY, SBAC, SBUX, SCHW, SHW, SJM, SKYD, SLB, SMCI, SNA, SNDK, SNPS, SO, SOLV, SPCX, SPG, SPGI, SRE, STE, STLD, STT, STX, STZ, SW, SWK, SWKS, SYF, SYK, SYY, T, TDG, TDY, TECH, TEL, TER, TFC, TGT, TJX, TKO, TMO, TMUS, TPL, TPR, TRGP, TRMB, TROW, TRV, TSCO, TSLA, TSM, TSN, TT, TTWO, TWLO, TXN, TXT, TYL, UAL, UBER, UDR, UHS, ULTA, UNH, UNP, UPS, URI, USB, V, VEEV, VICI, VLO, VLTO, VMC, VMRK, VRSK, VRSN, VRT, VRTX, VST, VTR, VTRS, VYLR, VZ, WAB, WAT, WDAY, WDC, WEC, WELL, WFC, WM, WMB, WMT, WRB, WSM, WST, WTW, WY, WYNN, XEL, XOM, XYL, XYZ, YUM, ZBH, ZBRA, ZTS
- 0DTE allowed only on: SPY, QQQ
- Never: HOOD

## Picking the contract
- Expiry: 1-10 days for day/short swings (SPY/QQQ default 1DTE)
- 0DTE: 0DTE and 1DTE both allowed; faster, more frequent trades within the rules
- Delta: 0.35-0.50 for single stocks, 0.30-0.40 for SPY/QQQ
- Liquidity: bid-ask spread <= 10% of mid and open interest >= 500 on the contract

## Entry
- Start reading the market at 08:30 CT (the open); no entries before 08:45 CT.
- 08:45-09:30 CT is the momentum window (fast in-and-out trades). After 09:30 CT, full-thesis trades only.
- Triggers (one must fire):
  - opening_range_retest_15_30
  - VWAP reclaim (calls) or VWAP rejection (puts)
  - Break of the prior day's high (calls) or low (puts)
- Confirmations (all must agree):
  - VWAP trend and the Owl clock's lean point the same way
  - Options flow agrees: net call premium rising for calls (net put premium for puts), ask-side buying
  - Price and volume rise together
  - One of the entry triggers has fired
- **Core flow signal:** Calls bought at the ask + puts sold, while volume and net call premium rise together = likely UP. The mirror (puts bought + calls sold, volume and net put premium rising) = likely DOWN. Most trades should come from this pattern.
- **Heavy-level rule:** Enter just above a heavy support level (dealer gamma / heavy options levels, prior day high/low, VWAP) for calls, or just below heavy resistance for puts. Log the level as proof on every trade.
- **Thesis first:** before any order, write down catalysts, major_level, news_or_catalyst, risks, horizon, invalidation, why_this_trade. No thesis = no trade. If the invalidation hits, exit (it must close past the level 2 bars in a row on the 5-minute chart).

## Exits
- Take profit: +50%
- Stop: -40%
- Trailing stop: Floors: once up +20% the floor is breakeven; once up +35% it is +15%; after the first +50% sale, runners keep a +35% floor (cap +100%)
- Scale out: 2+ contracts: sell half at +50%, runners' floor +35%, runners capped at +100%
- Force close every day trade by 12:50 CT.
- Orders: When the CEO says 'get me out': market order. When ARCOS sets the price itself: limit order.
- Stop ladder: At -35% ARCOS cancels the resting +50% take-profit order and places a stop sell at -40%. If the contract trades through to -50%, it cancels that order and sells at market. Robinhood allows one sell order per contract, so between runs a red trade rests the -40% stop and a green trade rests the +50% take-profit limit.
- Take-profit order: limit sell at +50% placed right after the fill
- Entry orders: limit only (never market to get in): limit at the mid, at most ONE reprice, never more than 5% above the first limit, then cancel

## Risk limits
- Max open positions: 2
- Max 0DTE trades per day: 2
- Day stop: stop trading for the day at -50%
- Kill switch: stop everything at -50% from the account high
- Sizing: Max 25% of the account per trade, from day one
- Second position: If the first open trade is losing, no second trade in the same direction (e.g. no QQQ call while a SPY call is red); only an opposite-direction hedge is allowed, then both are managed on their own. If the first trade is green, a second same-direction trade is allowed.
- Small real account: If 25% of ••7123 can't buy one qualifying contract, ARCOS may buy ONE contract that costs no more than the account's settled cash (CEO Dec 3 2026: 'it's at 100 now so you can trade')
- Jobs/CPI mornings: trade from 08:45 CT, limit only entries, stop -20%, half size, max 1 entry before 9:30.

## Sit out
- Fed decision day: no new trades before 1:00 pm CT
- Owl clock clarity under 15%: no clear lean, sit out
- Never hold an option through that company's earnings release

## Volatility regime (read VIX1D / VIX9D / VIX / VIX3M first)
| Regime | When | What changes |
|---|---|---|
| CALM | VIX under 16, curve upward (VIX9D < VIX < VIX3M) | Normal rules; trend and pullback setups favored. |
| NORMAL | VIX 16-22, curve upward | Normal rules. |
| EVENT | VIX1D at least 20% above VIX9D | A big move is priced for TODAY: no 0DTE before the event; demand a flow surge. |
| ELEVATED | VIX 22-30, or VIX9D above VIX (front end inverted) | One extra confirmation; half size with 2+ contracts; 0DTE off unless very strong; prefer 2-5 DTE. |
| STRESS | VIX above 30, or VIX above VIX3M (whole curve inverted) | No 0DTE; half size; calls only after a reclaim of a heavy level; puts favored on breakdowns. |

## Swing trades
- Setups: Pullback to the 20- or 50-day moving average in an uptrend; Breakout on above-average volume
- Options flow must confirm.
- Expiry 2-6 weeks, delta 0.4-0.6
- Target 2R; sell half at 1R

## CEO directives (live)
- Retest only: after the first 15-min opening-range break, enter on the first 5-min bar within 30 minutes that tags the OR level and closes back beyond it; never on the first break (was v1.3 paper candidate).
- Exits only by the rulebook (TP +50%, stop ladder -35/-40/-50, floors +20->breakeven / +35->+15, runners +35% floor and +100% cap, wall exit, flow-flip floor, green 0DTE sold at 12:00, 2-close invalidation, 12:50 0DTE close-out, CEO). No invented exits; any other exit needs CEO approval.
- Explore never copies a strict trade. No rule is relaxed on its own: when a setup needs flexibility on a rule, ARCOS proposes it to the CEO as a multiple-choice question in the run session and only takes it on his answer.
- Kronos: Cross-check source: read the Kronos forecast each run, log agree/disagree with ARCOS's read, and flag disagreements; systems check each other.
- Read every inbox item routed to ARCOS/Adam each run; when a CEO thesis/tilt is active, report supported or challenged in every summary.
- Every trade needs a strong written reason the CEO can check: the major level behind it, the news or catalyst, the flow, and why now. No thesis, no trade.
- Profit management - floor ladder: Once a trade is up +20% at any check its floor is breakeven; once up +35% the floor is +15%; +50% is the take-profit (1 contract: sell all, even if it gets there fast).
- Profit management - scale out: 2+ contracts: sell half at +50%, then the runners' floor is +35% right away; runners are capped at +100% (sell the rest there).
- Profit management - wall exit: Up +35% or more and stalling within 0.2% under a call wall / heavy resistance (calls) or above a put wall / heavy support (puts): sell before the wall.
- Profit management - flow flip: Green trade and the flow flips against it (big opposite sweeps) before price breaks the level: raise the floor to the current gain minus 5 points (e.g. +35% -> floor +30%), never below breakeven.
- Profit management - after big win: After a winner of +50% or more today, later trades that day use a -20% stop AND total stop risk on them is capped at half of the day's realized win.
- Profit management - add to winner: Add once only when a retest of the level holds AND fresh flow confirms AND the thesis and technicals line up, only while the trade is green but not more than +25%, all within the 25% max per trade.
- Profit management - exit fills: Exits are limit orders priced to fill: at the bid minus $0.05 per contract (bid 3.00 -> limit 2.95). In a fast tape a market sell is allowed for the exit only (entries stay limit only).
- Profit management - noon 0dte: Any green 0DTE still open at 12:00 CT is sold at 12:00; red 0DTE stay on their stop ladder until the 12:50 close-out.
- Profit management - events: Green trades are held through jobs/CPI/Fed by the normal rules (floors and take-profit handle them).
- Profit management - swing stop: Swings: stop -35% (not -50%). At or below -35% for 2 sessions = cut; after 1 session ARCOS flags it to the CEO and holds (he manages it).
- Profit management - hot streak stop: If a book wins 3 trading days in a row with +50% winners and is up 100% or more over those days, it stops trading for the rest of the week. Mixed win/loss weeks keep trading; no weekly % lock otherwise.
- Profit management - sizing: Standard risk check on current account value (25% max per trade, compounding).
- Profit management - goal: Balance: win rate 55%+ with average win at least 1.5x average loss; reported weekly.
- Profit management - review: Owen scores every closed trade 1-5 for entry (vs the level, thesis) and 1-5 for exit (kept vs the best price).
- No entry until 15 minutes after any data release.

## The CEO's eye rules (judgment checks on every idea)
1. **One day isn't a trend** - A weak-all-week sector that jumps today is a bounce until it closes above yesterday's high and holds the next morning. Don't flip the long-term read on one morning.
2. **Compare to SPY** - A move only matters relative to the market. Up 2% with SPY up 0.1% = real buyers; up 2% with SPY up 2% = beta.
3. **Price needs money behind it** - A move counts only if options flow confirms: ask-side calls (or puts), rising premium, volume building. Big move, no flow = expect a fade.
4. **Opening range** - Mark the first 15-30 minute high and low. A break on volume is the signal; a break that snaps back inside the range is a trap: lean the other way.
5. **VWAP is the line** - Above VWAP buyers control, below sellers do. The first pullback to VWAP that holds is the cleanest entry; losing VWAP on volume = exit.
6. **Behaviour at the level** - At heavy support/resistance watch the reaction: a fast bounce on volume = take it; a slow grind through = stand aside. The reaction tells more than the level.
7. **Time of day** - First hour sets direction; 11:00-1:30 CT is chop where most false breakouts happen; the last hour shows the big players. Fewer, stricter trades midday.
8. **Flow for bias, not timing** - The net premium chart is cumulative and lags turns. Use it only for direction (calls or puts winning today). Time entries off net volume, price structure and SPY Level 2 / time & sales (SPX has no order book; use SPY or /ES).
9. **Buy the retest, not the bounce top** - After a double bottom (or any level break), wait for price to pull back to the level (the 'plate') and hold it. Entering at the top of the first bounce puts the stop too close and gets shaken out before the move.
10. **Stop under the level, by price** - Place the stop just under the double-bottom / retest level on the underlying (SPX/SPY price), not at a fixed option price. 0DTE option prices whip; the level is what proves you wrong.
11. **Big volume plus catalyst: buy time** - When heavy volume lines up with a catalyst or seasonal play (e.g. the Santa rally window), skip 0DTE and use a 1–2 week expiry, so time decay doesn't eat the trade and it can catch the whole move.
12. **CEO swing contract** - A CEO swing is about 2 weeks to expiry, a little out of the money (about $2 OTM on a stock or sector ETF): low premium on the way in, high upside, and enough time that decay doesn't drain it. ARCOS's 2-4 day 'swings' are not the same trade.

## Scalp book (paper only)
Separate $500 paper book. SPY/QQQ 0DTE momentum scalps every minute 8:45-9:30 CT, up to 30 entries a day: call when the 1-min close is above VWAP and the 8:30-8:45 opening-range high, higher than 3 bars ago, on 1.2x volume (put = mirror). Same exits (+50% / -40% stop, -20% and half size on jobs/CPI mornings, floors +20%->breakeven, +35%->+15%, runners +35% floor / +100% cap, 25% max), thesis exit after two 1-min closes back through VWAP, all closed by 9:30. Fills are estimates (model-priced). Code: scalp_job.py.

## Paper tests (NOT live - do not trade these)
- v1.8: Prior-day high/low entries only on a retest (break first, then a 5-min bar within 30 min tags the PDH/PDL and closes back beyond it); never on the first break (paper since 2026-12-08)

## How rules change
One change per version. A candidate must pass backtest, walk-forward and Monte Carlo gates, then 10 paper days, then the CEO approves it. Only the CEO promotes a version to live.

---
Educational tool. Not investment advice or a recommendation.
