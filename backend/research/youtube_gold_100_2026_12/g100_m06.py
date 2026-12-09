"""YouTube 100 (gold), 6 Dec 2026 - intraday and breakout strategies YI-01, YI-02 and YB-04. Each block codes one video's
rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A
rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _cached, _daily, _rows_ny, sig
from yt_engine import Limits

RECORDS = []


# === YI-01  Trade Like Mishann: the Asian range swept and faded; a limit 10 points beyond the Asian high (low),
#     10-point stop, 10-point target (video O1HIMee8Vsg, strategy 0) ================================================

YI01_MIN_ROWS = 120                  # A: an Asian range needs at least 120 of its 480 minutes of data


def yi01(m, B, p, cache):
    b = B[1]
    pt = p["point_usd"]
    out = []
    for d in range(m.n_days):
        rows = _rows_ny(m, d, p["asia_from_ny"], p["asia_to_ny"])
        if rows is None or len(rows) < YI01_MIN_ROWS:
            continue
        hi, lo = float(np.max(m.h[rows])), float(np.min(m.l[rows]))
        j = int(np.searchsorted(b.i1, int(rows[-1])))          # the last minute of the Asian range: it is closed after it
        z = int(b.b1[d])
        if j >= z - 1 or int(b.i1[j]) != int(rows[-1]):
            continue
        expire = int(b.i1[z - 1])
        up = hi + p["offset_pts"] * pt
        dn = lo - p["offset_pts"] * pt
        out.append(sig(b, j, -1, up + p["stop_pts"] * pt, "YI01_SHORT", entry_limit=up, expire_k=expire,
                       target_px=up - p["target_pts"] * pt, info={"asia_hi": hi, "asia_lo": lo}))
        out.append(sig(b, j, 1, dn - p["stop_pts"] * pt, "YI01_LONG", entry_limit=dn, expire_k=expire,
                       target_px=dn + p["target_pts"] * pt, info={"asia_hi": hi, "asia_lo": lo}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi01_x(m, B, p, cache):
    return XExits(target_r=None)                                # the target is a fixed price (target_px)


RECORDS.append(dict(
    sid="YI-01", name="Gold Asian range fade: limit 10 points above the Asian high (below the low), 10-point stop, "
    "10-point target",
    fn=yi01, ex=yi01_x, tfs=(1,), limits=Limits(99, False, False), chan="Trade Like Mishann", video="O1HIMee8Vsg",
    strategy=0, category="intraday",
    params={"asia_from_ny": T(19, 0), "asia_to_ny": T(3, 0), "offset_pts": 10, "stop_pts": 10, "target_pts": 10,
            "point_usd": 1.0},
    assume=[
        "One point is $1.00 of gold's price, as the video's examples (4032 to 4042 for 10 points) show.",
        "The Asian session is 19:00 to 03:00 New York (the video names it without hours); the high and low are the "
        "wick extremes of the minutes, and the orders are placed only after 03:00, when the range has closed.",
        "The entry is a limit order resting at the level (the video says 'when the market comes here'), so it fills "
        "at the level price; each side has one order a day and the first touch fills it.",
        "The orders live from 03:00 New York (London) to the end of the gold day, which covers the London and New "
        "York sessions the video names.",
        "The video gives no daily trade limit, so there is none (one position at a time); the 1:1 target is used, "
        "not the optional 1.5, as the speaker's own default.",
        "The 5- and 15-minute charts are said to look the same; the levels come from the 1-minute data.",
    ]))


# === YI-02  Stock Pro: 1-hour Heikin Ashi with SMA 5 / 21, a rejection at the 21 SMA by a doji whose open equals its
#     high (low), stop at the rejection candle, 1:3 (video JF4PPcNnQfE, strategy 0) ==================================

YI02_EPS = 1e-9                      # A: float tolerance of 'open equals high'


def _yi02_arr(b, cache, p):
    def calc():
        ho, hh, hl, hc = I.ha_ohlc(b)
        return ho, hh, hl, hc, I.sma(hc, p["fast"]), I.sma(hc, p["slow"])
    return _cached(cache, ("g100_yi02_arr", 60, p["fast"], p["slow"]), calc)


def yi02(m, B, p, cache):
    b = B[60]
    ho, hh, hl, hc, f, s = _yi02_arr(b, cache, p)
    n = len(hc)
    out = []
    nd = len(b.b0)
    for d in range(nd):
        for j in range(int(b.b0[d]), int(b.b1[d]) - 1):        # an order needs a next row in the same day
            if not (np.isfinite(f[j]) and np.isfinite(s[j])):
                continue
            tol = YI02_EPS * abs(ho[j])
            if f[j] < s[j] and ho[j] >= hh[j] - tol and hc[j] <= ho[j] and ho[j] >= s[j] and hc[j] < s[j]:
                out.append(sig(b, j, -1, float(b.h[j]) + TICK, "YI02_SHORT", info={"sma_slow": float(s[j])}))
            elif f[j] > s[j] and ho[j] <= hl[j] + tol and hc[j] >= ho[j] and ho[j] <= s[j] and hc[j] > s[j]:
                out.append(sig(b, j, 1, float(b.l[j]) - TICK, "YI02_LONG", info={"sma_slow": float(s[j])}))
    return sorted(out, key=lambda x: (x.k, x.side))


def yi02_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-02", name="Gold 1-hour Heikin Ashi with SMA 5 / 21: a doji (open equal to its high) rejected at the 21 "
    "SMA under the 5/21 cross, short at the next open; stop above the candle, 1:3 (long mirrored)",
    fn=yi02, ex=yi02_x, tfs=(60,), limits=Limits(99, False, False), chan="Stock Pro", video="JF4PPcNnQfE", strategy=0,
    category="intraday", params={"fast": 5, "slow": 21, "rr": 3.0},
    assume=[
        "The two SMAs are computed on the Heikin Ashi closes, as on a Heikin Ashi chart.",
        "'After the cross' is read as the state: the 5 SMA is below the 21 SMA (above for a long), however many bars "
        "ago it crossed; the video sets no limit on that.",
        "The rejection candle is a Heikin Ashi candle with open equal to its high (no upper wick, within a float "
        "tolerance) and a close at or below its open, whose open reaches the 21 SMA and whose close is back under "
        "it; the long mirror has open equal to its low, close at or above its open, open at or below the 21 SMA and "
        "close above it.",
        "The entry is a market order at the next real open after the candle closes (the video's 'below the candle' "
        "is not a stop order); no trade is placed at a Heikin Ashi price.",
        "The stop is one tick beyond the real high (low) of the rejection candle's 1-hour bar, as a Heikin Ashi "
        "high is not a tradable price.",
        "The target is 1:3, the first of the two exits the video gives (the other is holding until a green candle "
        "closes above the 21 SMA).",
        "The video gives no session or trade limit: any hour of the gold day, one position at a time, no daily cap.",
    ]))


# === YB-04  Jdub Trades: the previous day's high (low) boxed wick-to-body, a 5-minute close beyond it, a retest, stop
#     just beyond the level, 1:2 (video pCzrmr0s8Zw, strategy 0) =====================================================

def yb04(m, B, p, cache):
    b5, b15 = B[5], B[15]
    D = _daily(m, cache)
    out = []
    for d in range(1, len(D.c)):
        a15, z15 = int(b15.b0[d - 1]), int(b15.b1[d - 1])
        if z15 - a15 < 4:
            continue
        pdh, pdl = float(D.h[d - 1]), float(D.l[d - 1])
        ih = a15 + int(np.argmax(np.asarray(b15.h[a15:z15]) >= pdh))     # the 15-minute candle that made the high
        il = a15 + int(np.argmax(np.asarray(b15.l[a15:z15]) <= pdl))
        body_hi = float(max(b15.o[ih], b15.c[ih]))                       # the box on the high: wick tip down to the body
        body_lo = float(min(b15.o[il], b15.c[il]))                       # the box on the low: wick tip up to the body
        a, z = int(b5.b0[d]), int(b5.b1[d])
        for side in (1, -1):
            lvl = pdh if side > 0 else pdl
            inner = body_hi if side > 0 else body_lo
            for j in range(a, z - 1):
                if (float(b5.c[j]) - lvl) * side > 0:                   # the first 5-minute close beyond the box
                    stop = inner - side * p["stop_buffer_usd"]
                    if (lvl - stop) * side > 0:
                        out.append(sig(b5, j, side, stop, "YB04_" + ("LONG" if side > 0 else "SHORT"),
                                       entry_limit=lvl, expire_k=int(b5.i1[min(j + p["retest_bars"], z - 1)]),
                                       info={"level": lvl, "box_inner": inner}))
                    break
    return sorted(out, key=lambda x: (x.k, x.side))


def yb04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-04", name="Gold previous day's high (low) boxed wick-to-body: a 5-minute close beyond it, a limit at the "
    "level on the retest; stop $1 past the box's body edge, 1:2",
    fn=yb04, ex=yb04_x, tfs=(5, 15), limits=Limits(99, False, False), chan="Jdub Trades", video="pCzrmr0s8Zw", strategy=0,
    category="breakout", params={"rr": 2.0, "retest_bars": 24, "stop_buffer_usd": 1.0},
    assume=[
        "The previous day is the previous gold day (17:00 to 17:00 New York); its high and low are the wick extremes.",
        "The box on the high runs from the high down to the body top of the 15-minute candle that made it (the low: "
        "from the low up to that candle's body bottom); the 5-minute close must be beyond the outer edge, the "
        "level itself.",
        "Only the first 5-minute close beyond the level each day counts, at any hour of the gold day, one setup per side.",
        "The retest is the first later 5-minute bar that trades back to the level, entered by a limit order at the "
        "level; the order lives retest_bars = 24 five-minute bars (two hours) after the close, then is cancelled.",
        "The 1-minute confirmation candle is optional in the video ('if you want extra confirmation'), so the "
        "simpler version without it is coded.",
        "'Stop just beyond the level' is one dollar past the box's inner (body) edge, so the stop sits outside the whole zone.",
        "The video gives no daily limit: one position at a time, no cap; the target is the fixed 1:2.",
    ]))
