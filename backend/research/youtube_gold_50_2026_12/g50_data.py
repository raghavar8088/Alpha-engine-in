"""The gold minutes the YouTube 50 backtest runs on: spot XAUUSD (the instrument the videos trade), one row a minute,
mid prices, on the gold week, in the layout the desk's engine reads.

Sources (all Dukascopy's feed):
  base    the local XAUUSD minute cache (bb_markets.load: HistData M1 = Dukascopy BID, lifted to mid with Dukascopy's
          hourly spread), 2009-03 .. 2026-10-16;
  patch   Dukascopy's own 1-minute BID + ASK candles (g50_fetch_duka.py) for 2023-02-01 .. 2023-07-31, where HistData
          kept only about half of the minutes, and for the days after the cache's last one.
A patched span uses mid = (bid + ask) / 2 per minute (bid + the span's median half-spread where a minute has no ask).
Volume: the base rows carry Dukascopy's hourly tick volume spread evenly over the hour's minutes, the patched rows
their own minute volume (the same unit) - a proxy either way: the paper desk reads Delta Exchange's traded volume.

Costs: `desk` = what the paper books pay on Delta Exchange's XAUTUSD (half-spread $0.02, $0.10 slippage a fill, 0.0118%
of price a side: premium-paper-service/feeds.py); `spot` = the recorded Dukascopy spread per minute with the gold
study's $0.10 slippage and $0.035 commission (bb_markets.COSTS).

    python -I g50_data.py            build and describe (cached in data/xauusd_bt.npz)
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in (HERE, RESEARCH / "youtube_channels11_2026_11", RESEARCH / "youtube_top20_2026_11",
           RESEARCH / "booming_bulls_2026_11", RESEARCH / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402

import bb_markets as BM  # noqa: E402
import yt_markets as YM  # noqa: E402

import g50_fetch_duka as FD  # noqa: E402

FIRST = date(2020, 10, 1)            # warm-up from here; trades count from TEST_FROM
TEST_FROM = date(2021, 10, 18)       # five years before the base cache's last day (2026-10-16)
THIN = (date(2023, 2, 1), date(2023, 7, 31))
DESK_HALF, DESK_SLIP, DESK_FEE = 0.02, 0.10, 0.000118
CACHE = HERE / "data" / "xauusd_bt.npz"


def _duka(first: date, last: date):
    """(t, o, h, l, c, half, vol) of the cached Dukascopy minutes in [first, last] as mids; None when none are cached."""
    bid, ask = FD.load_side("BID", first, last), FD.load_side("ASK", first, last)
    if not len(bid["t"]):
        return None
    t = bid["t"].astype(np.int64)
    pos = np.searchsorted(ask["t"], t)
    pos_c = np.clip(pos, 0, max(len(ask["t"]) - 1, 0))
    has = (len(ask["t"]) > 0) & (ask["t"][pos_c] == t) if len(ask["t"]) else np.zeros(len(t), bool)
    sp = np.where(has, ask["c"][pos_c] - bid["c"], np.nan) if len(ask["t"]) else np.full(len(t), np.nan)
    med = float(np.nanmedian(sp)) if np.isfinite(sp).any() else 0.4
    out = {}
    for k in "ohlc":
        a = ask[k][pos_c] if len(ask["t"]) else bid[k]
        out[k] = np.where(has, (bid[k] + a) / 2, bid[k] + med / 2)
    half = np.where(has & (sp > 0), sp, med) / 2
    return t, out["o"], out["h"], out["l"], out["c"], half, bid["v"].astype(np.float32)


def _gold_week(t: np.ndarray) -> np.ndarray:
    """Rows inside the gold week (Sunday 17:00 to Friday 17:00 New York)."""
    import pandas as pd
    ny = pd.to_datetime(t, unit="s", utc=True).tz_convert("America/New_York")
    wd, hm = ny.weekday.to_numpy(), (ny.hour * 60 + ny.minute).to_numpy()
    weekend = (wd == 5) | ((wd == 4) & (hm >= 17 * 60)) | ((wd == 6) & (hm < 17 * 60))
    return ~weekend


def build(rebuild: bool = False) -> dict:
    if CACHE.exists() and not rebuild:
        z = np.load(CACHE, allow_pickle=False)
        return {k: z[k] for k in z.files}
    b = BM.load("XAUUSD")
    t0 = int(np.datetime64(FIRST).astype("datetime64[s]").astype(np.int64))
    keep = b.t >= t0
    cols = {k: np.asarray(getattr(b, k))[keep] for k in ("t", "o", "h", "l", "c", "half", "vol")}
    cols["t"] = cols["t"].astype(np.int64)
    notes = {"base_last": int(cols["t"][-1]), "thin_patched": 0, "tail_rows": 0}
    sec = lambda d: int(np.datetime64(d).astype("datetime64[s]").astype(np.int64))  # noqa: E731

    thin = _duka(*THIN)
    lo, hi = sec(THIN[0]), sec(THIN[1]) + 86400
    if thin is not None:
        n_base = int(((cols["t"] >= lo) & (cols["t"] < hi)).sum())
        tt = thin[0]
        ok = (tt >= lo) & (tt < hi) & _gold_week(tt)
        if ok.sum() > 1.5 * n_base:                       # the Dukascopy span is the fuller one: use it
            out = ~((cols["t"] >= lo) & (cols["t"] < hi))
            new = dict(zip(("t", "o", "h", "l", "c", "half", "vol"), (a[ok] for a in thin)))
            cols = {k: np.concatenate([cols[k][out], new[k]]) for k in cols}
            notes["thin_patched"] = int(ok.sum())
            notes["thin_base_rows"] = n_base
    tail = _duka(date(2026, 10, 12), date(2100, 1, 1))
    if tail is not None:
        tt = tail[0]
        ok = (tt > notes["base_last"]) & _gold_week(tt)
        if ok.any():
            new = dict(zip(("t", "o", "h", "l", "c", "half", "vol"), (a[ok] for a in tail)))
            cols = {k: np.concatenate([cols[k], new[k]]) for k in cols}
            notes["tail_rows"] = int(ok.sum())
        # the overlap (12-16 Oct 2026) checks that both sources are the same feed
        ov = (tt <= notes["base_last"])
        if ov.any():
            pos = np.searchsorted(b.t, tt[ov])
            pos = np.clip(pos, 0, len(b.t) - 1)
            same = b.t[pos] == tt[ov]
            if same.any():
                notes["overlap_rows"] = int(same.sum())
                notes["overlap_median_abs_diff"] = float(np.median(np.abs(np.asarray(b.c)[pos][same] - tail[4][ov][same])))
    order = np.argsort(cols["t"], kind="stable")
    cols = {k: v[order] for k, v in cols.items()}
    cols["notes"] = np.array([f"{k}={v}" for k, v in notes.items()])
    CACHE.parent.mkdir(exist_ok=True)
    np.savez(CACHE, **cols)
    return cols


def market(costs: str = "desk", rebuild: bool = False):
    """The backtest market (yt_markets.Mkt) with the chosen cost model."""
    z = build(rebuild)
    t = z["t"].astype(np.int64)
    notes = dict(s.split("=", 1) for s in z["notes"].tolist())
    patched = int(notes.get("thin_patched", "0")) > 0
    if costs == "desk":
        half = np.full(len(t), DESK_HALF)
        cost = YM.Cost(None, DESK_SLIP, 0.0, False, 1, pct_slip=0.0, pct_comm=DESK_FEE)
    else:
        half = z["half"].astype(float)
        cost = YM.COSTS["XAUUSD"]
    vol = np.where(np.isfinite(z["vol"]) & (z["vol"] > 0), z["vol"], 1.0).astype(np.float32)
    mm = BM._finish("XAUUSD", t, z["o"].astype(float), z["h"].astype(float), z["l"].astype(float), z["c"].astype(float),
                    half, vol, BM._ny_roll_key(t), not patched)
    m = YM._as_mkt(mm, "XAUUSD", "XAUUSD", cost)
    m.notes = notes
    return m


if __name__ == "__main__":
    m = market(rebuild="--rebuild" in sys.argv)
    d = np.asarray(m.date).astype("datetime64[D]")
    print("rows", len(m.t), "days", m.n_days, d[0], "..", d[-1], "excluded days", int(m.excluded.sum()))
    print("notes", m.notes)
    per = {}
    for i in range(m.n_days):
        y = str(d[i])[:4]
        per[y] = per.get(y, 0) + int(m.d1[i] - m.d0[i])
    print("rows per year", per)
