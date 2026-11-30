"""Kira's robot: ARCOS Forecast Desk.

Runs Kronos-small (open-source candlestick foundation model, MIT, github.com/shiyu-coder/Kronos)
on SPY and QQQ 5-minute bars and writes prime/forecast.json for the Prime Suite Forecast page.
Each run samples many future paths for the next 6 bars (30 minutes of trading), then scores
earlier forecasts against what actually happened (prime/forecast_log.json).

Paper only: nothing here can place a trade. Real data only: if a feed fails, that symbol is skipped.
Usage: python forecast_job.py [kronos_dir]   (kronos_dir defaults to ./.kronos)
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "prime", "forecast.json")
LOG = os.path.join(HERE, "prime", "forecast_log.json")
SYMBOLS = ["SPY", "QQQ"]
HORIZON = 6           # bars ahead (5-min bars = 30 minutes; CEO, Nov 30 2026)
PATHS = 30            # sampled futures per symbol
LOOKBACK = 240        # bars of history fed to the model (~3 trading days; max context 512)
SHOW = 120            # bars of history sent to the page
try:
    from zoneinfo import ZoneInfo
    NY = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover
    NY = timezone(timedelta(hours=-5))


def bars(sym):
    """Last ~5 trading days of regular-session 5-minute bars from Yahoo's public chart API."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=5m&range=1mo&includePrePost=false"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (OwlHours forecast robot)"})
    for attempt in range(3):
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=30).read())["chart"]["result"][0]
            q = r["indicators"]["quote"][0]
            df = pd.DataFrame({"t": pd.to_datetime(r["timestamp"], unit="s", utc=True),
                               "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"], "volume": q["volume"]})
            df = df.dropna().reset_index(drop=True)
            df["t"] = df["t"].dt.tz_convert(NY)
            # Drop the still-forming bar (younger than 5 minutes)
            if len(df) and (datetime.now(NY) - df["t"].iloc[-1].to_pydatetime()).total_seconds() < 300:
                df = df.iloc[:-1]
            return df
        except Exception as e:
            print("bars", sym, "attempt", attempt + 1, e, flush=True); time.sleep(3)
    return None


def future_stamps(last, n):
    """Next n regular-session 5-minute timestamps (9:30–16:00 ET, weekdays)."""
    out, t = [], last
    while len(out) < n:
        t = t + timedelta(minutes=5)
        if t.weekday() >= 5 or t.hour * 60 + t.minute >= 16 * 60:
            d = t + timedelta(days=1)
            while d.weekday() >= 5:
                d += timedelta(days=1)
            t = d.replace(hour=9, minute=30, second=0, microsecond=0)
        if t.hour * 60 + t.minute < 9 * 60 + 30:
            t = t.replace(hour=9, minute=30)
        out.append(t)
    return out


def load(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def score(log, frames):
    """Score earlier forecasts whose horizon has now passed, using the real bars."""
    for f in log["forecasts"]:
        if f.get("scored") or f["sym"] not in frames:
            continue
        df = frames[f["sym"]]
        tgt = pd.Timestamp(f["target_t"])
        hit = df[df["t"] >= tgt]
        if hit.empty:
            continue
        actual = float(hit["close"].iloc[0])
        f.update({"scored": True, "actual": round(actual, 2),
                  "dir_hit": (actual - f["start"]) * (f["median"] - f["start"]) > 0,
                  "in_band": f["p10"] <= actual <= f["p90"],
                  "err_pct": round((actual - f["median"]) / f["start"] * 100, 3)})
    done = [f for f in log["forecasts"] if f.get("scored")]
    by = {}
    for s in SYMBOLS + ["ALL"]:
        g = [f for f in done if s == "ALL" or f["sym"] == s]
        by[s] = {"n": len(g),
                 "dir_hit_rate": round(sum(f["dir_hit"] for f in g) / len(g), 3) if g else None,
                 "band_rate": round(sum(f["in_band"] for f in g) / len(g), 3) if g else None,
                 "mean_abs_err_pct": round(sum(abs(f["err_pct"]) for f in g) / len(g), 3) if g else None}
    log["summary"] = by
    log["forecasts"] = log["forecasts"][-600:]
    return log


def main():
    kdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, ".kronos")
    sys.path.insert(0, kdir)
    import torch
    from model import Kronos, KronosTokenizer, KronosPredictor
    torch.manual_seed(int(time.time())); torch.set_num_threads(os.cpu_count() or 2)
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
    mdl = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    pred = KronosPredictor(mdl, tok, device="cpu", max_context=LOOKBACK + HORIZON)

    now = datetime.now(timezone.utc)
    out = {"asOf": now.isoformat(timespec="seconds"), "model": "Kronos-small (NeoQuasar, MIT)", "interval": "5m",
           "horizon": HORIZON, "paths": PATHS, "note": "Paper only. Forecasts never place trades.", "symbols": {}}
    log = load(LOG, {"forecasts": []})
    frames = {}
    for sym in SYMBOLS:
        df = bars(sym)
        if df is None or len(df) < LOOKBACK:
            print(sym, "not enough bars", None if df is None else len(df), flush=True); continue
        frames[sym] = df
        x = df.iloc[-LOOKBACK:].reset_index(drop=True)
        xdf = x[["open", "high", "low", "close", "volume"]].astype(float)
        xdf["amount"] = xdf["volume"] * xdf[["open", "high", "low", "close"]].mean(axis=1)
        xt = pd.Series(x["t"].dt.tz_localize(None))
        yt = pd.Series(pd.DatetimeIndex([t.replace(tzinfo=None) for t in future_stamps(x["t"].iloc[-1].to_pydatetime(), HORIZON)]))
        t0 = time.time()
        res = pred.predict_batch([xdf] * PATHS, [xt] * PATHS, [yt] * PATHS, pred_len=HORIZON,
                                 T=1.0, top_p=0.9, sample_count=1, verbose=False)
        paths = np.array([r["close"].values for r in res])            # (PATHS, HORIZON)
        last = float(x["close"].iloc[-1])
        med, p10, p90 = (np.percentile(paths, q, axis=0) for q in (50, 10, 90))
        up = int((paths[:, -1] > last).sum())
        hist = df.iloc[-SHOW:]
        out["symbols"][sym] = {
            "last": round(last, 2), "last_t": x["t"].iloc[-1].isoformat(),
            "bars": [[t.isoformat(), round(o, 2), round(h, 2), round(l, 2), round(c, 2), int(v)]
                     for t, o, h, l, c, v in hist[["t", "open", "high", "low", "close", "volume"]].itertuples(index=False)],
            "future_t": [t.isoformat() for t in future_stamps(x["t"].iloc[-1].to_pydatetime(), HORIZON)],
            "paths": np.round(paths, 2).tolist(),
            "median": np.round(med, 2).tolist(), "p10": np.round(p10, 2).tolist(), "p90": np.round(p90, 2).tolist(),
            "up_paths": up, "down_paths": PATHS - up,
            "regime": "bullish lean" if up >= 0.6 * PATHS else "bearish lean" if up <= 0.4 * PATHS else "no clear lean",
            "seconds": round(time.time() - t0, 1),
        }
        log["forecasts"].append({"sym": sym, "made": now.isoformat(timespec="seconds"), "start": round(last, 2),
                                 "start_t": x["t"].iloc[-1].isoformat(),
                                 "target_t": future_stamps(x["t"].iloc[-1].to_pydatetime(), HORIZON)[-1].isoformat(),
                                 "median": round(float(med[-1]), 2), "p10": round(float(p10[-1]), 2), "p90": round(float(p90[-1]), 2),
                                 "up_paths": up})
        print(sym, "ok", out["symbols"][sym]["regime"], f'{out["symbols"][sym]["seconds"]}s', flush=True)
    log = score(log, frames)
    out["scoreboard"] = log.get("summary", {})
    out["recent"] = [f for f in log["forecasts"] if f.get("scored")][-12:]
    if not out["symbols"]:
        print("No symbols forecast; keeping the previous file.", flush=True); return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    json.dump(log, open(LOG, "w"), indent=0)
    print("wrote", OUT, flush=True)


if __name__ == "__main__":
    main()
