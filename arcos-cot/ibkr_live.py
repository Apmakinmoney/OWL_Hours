"""Live confirmation from Interactive Brokers (runs on YOUR computer; read-only, never places orders).

STATUS: built, NOT yet connected or tested against a live IBKR account.

Needs:
  1. IBKR account with market-data subscriptions for the exchanges used: CME (ES, NQ), COMEX (GC, SI), NYMEX (CL), ICE US (DX).
     Without them IBKR returns delayed data (marked "delayed" below) or nothing.
  2. Trader Workstation (TWS) or IB Gateway running and logged in, with API access enabled:
     TWS > Settings > API > Settings > "Enable ActiveX and Socket Clients" ON, "Read-Only API" ON, port 7497 (paper) / 7496 (live).
  3. pip install ib_async
Usage:  python ibkr_live.py            (writes data/live_confirmation.json; the workbook's LIVE CONFIRMATION tab reads it next run)
"""
import json, os, sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cot.registry import MARKETS


def main(port=7497):
    try:
        from ib_async import IB, ContFuture, util
    except ImportError:
        sys.exit("Install the IBKR library first:  pip install ib_async")
    ib = IB()
    ib.connect("127.0.0.1", port, clientId=17, readonly=True)
    ib.reqMarketDataType(3)  # 3 = use delayed data if you have no live subscription; live data is used when subscribed
    out = {"asOf": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": "Interactive Brokers", "markets": {}}
    for m, s in MARKETS.items():
        try:
            c = ContFuture(s["ib"]["symbol"], s["ib"]["exchange"])
            ib.qualifyContracts(c)
            t = ib.reqMktData(c, "", snapshot=True)
            ib.sleep(2)
            bars = ib.reqHistoricalData(c, "", "30 D", "1 day", "TRADES", useRTH=False)
            df = util.df(bars)
            atr = None
            if df is not None and len(df) > 15:
                tr = (df["high"] - df["low"]).tail(14)
                atr = round(float(tr.mean()), 4)
            last = t.last if t.last == t.last else t.close
            out["markets"][m] = {
                "price": last, "timestamp": str(t.time) if t.time else out["asOf"],
                "data_type": "live" if t.marketDataType == 1 else "delayed",
                "volume": t.volume, "vwap": t.vwap if t.vwap == t.vwap else None, "atr14": atr,
                "trend": None if df is None or len(df) < 20 else ("up" if df["close"].iloc[-1] > df["close"].tail(20).mean() else "down"),
                "contract": f"{c.localSymbol} {c.lastTradeDateOrContractMonth}",
            }
            print(m, out["markets"][m])
        except Exception as e:
            out["markets"][m] = {"error": str(e)}
            print(m, "error:", e)
    ib.disconnect()
    json.dump(out, open(os.path.join(HERE, "data", "live_confirmation.json"), "w"), indent=1, default=str)
    print("Saved data/live_confirmation.json")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 7497)
