"""YouTube 100 (gold), 7 Dec 2026 - scalping strategies YS-23..YS-26. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, XExits, _cached, _daily, _wr, sig
from yt_engine import Limits

RECORDS = []


# === YS-23  CEO Trades: New York 15-minute opening range, a 5-minute close outside it, stop beyond, 1:2
#     (video 6T5eHAvu1jo, strategy 0) =====================================================================

def ys23(m, B, p, cache):
    b = B[5]
    ny = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        if z - j0 < 5:
            continue
        sel = np.flatnonzero((ny[j0:z] >= p["open_ny"]) & (ny[j0:z] < p["open_ny"] + p["range_min"])) + j0
        need = p["range_min"] // 5
        if len(sel) != need or int(sel[-1]) - int(sel[0]) != need - 1:
            continue
        jr = int(sel[-1])
        hi, lo = float(np.max(b.h[sel])), float(np.min(b.l[sel]))
        for j in range(jr + 1, z - 1):                      # the range is known once its last bar has closed
            c = float(b.c[j])
            if c > hi:
                out.append(sig(b, j, 1, float(b.l[j]), "YS23_LONG"))
                break
            if c < lo:
                out.append(sig(b, j, -1, float(b.h[j]), "YS23_SHORT"))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def ys23_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-23", name="Gold 5-minute New York 15-minute opening range, a 5-minute full-body close outside it, stop at the "
    "breakout candle's far end, 1:2 (breakout method on 5-minute entries)",
    fn=ys23, ex=ys23_x, tfs=(5,), limits=Limits(1), chan="CEO Trades", video="6T5eHAvu1jo", strategy=0,
    category="scalping", params={"open_ny": T(9, 30), "range_min": 15, "rr": 2.0},
    assume=[
        "The New York open is 09:30 New York time (the video's 2:30 pm UK time is that open only while the UK and the US "
        "clocks agree; the New York clock is used all year).",
        "The range is the high and low of the three 5-minute bars starting 09:30, 09:35 and 09:40; it is used only after "
        "the 09:40 bar has closed, so the first breakout candle is the 09:45 bar or later.",
        "'A full-body close outside, a wick is only a sweep' is read as a 5-minute candle whose close is above the range "
        "high (below the low); the body size and the wick size are not measured (the video gives no limit).",
        "The entry is a market order at the next open after the breakout candle closes ('as soon as that candle closes').",
        "The stop is the breakout candle's own far end (its low for a long, its high for a short), the first stop the video "
        "states; the covering-the-whole-range option is not used and no buffer is added (none stated).",
        "Only the first breakout of each day is traded and the video gives no end time: the breakout may come at any time "
        "after 09:45 up to the gold day's end (the video states no re-entry and no maximum).",
        "The 1:2 target is used; the optional 1:3 is not coded.",
    ]))


# === YS-24  Trader Chitra: 5-minute Camarilla R3/S3 reversal, stop at the signal candle's extreme, R1/S1 target
#     (video kU8J4m9mSt4, strategy 0) ====================================================================

def ys24(m, B, p, cache):
    b = B[5]
    D = _daily(m, cache)
    kc = p["cam_mult"]
    out = []
    for d in range(1, len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        hp, lp, cp = float(D.h[d - 1]), float(D.l[d - 1]), float(D.c[d - 1])
        r = (hp - lp) * kc
        if not r > 0:
            continue
        r1, r3, r4 = cp + r / 12, cp + r / 4, cp + r / 2
        s1, s3, s4 = cp - r / 12, cp - r / 4, cp - r / 2
        for j in range(j0, z - 1):
            o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
            if c > o and l <= s3 < c and not (s4 <= c <= s3):          # green candle closes above S3 after trading at/below it
                out.append(sig(b, j, 1, l, "YS24_LONG", target_px=r1))
            elif c < o and h >= r3 > c and not (r3 <= l <= r4):        # red rejection candle at R3
                out.append(sig(b, j, -1, h, "YS24_SHORT", entry_stop=l, expire_k=int(b.i1[j + 1]), target_px=s1))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys24_x(m, B, p, cache):
    return XExits(target_r=None)                                       # the target is R1 / S1 (target_px)


RECORDS.append(dict(
    sid="YS-24", name="Gold 5-minute Camarilla R3/S3 reversal: a green candle closing back above S3, or a red rejection "
    "candle at R3 broken on its low; stop at the signal candle's extreme, target R1 (long) / S1 (short)",
    fn=ys24, ex=ys24_x, tfs=(5,), limits=Limits(99, False, False), chan="Trader Chitra", video="kU8J4m9mSt4", strategy=0,
    category="scalping", params={"cam_mult": 1.1},
    assume=[
        "The video does not give the formula: the standard Camarilla is used on the previous gold day's high, low and "
        "close, level n = close +/- range x 1.1 / (12, 6, 4, 2) for levels 1 to 4 (only R1, R3, R4, S1, S3, S4 are used).",
        "'A strong green candle' is not measured: the long signal is any green 5-minute candle whose low is at or below S3 "
        "and whose close is above S3 (price traded at or below S3, then closed above it).",
        "The long entry is a market order at the next open after that candle closes (the first trigger the video states, "
        "'wait for the candle to close above S3'; its 'enter above that candle' wording is not used).",
        "The short is a red candle whose high reached R3 and whose close is below R3; the entry is a stop order at that "
        "candle's low, valid for the next 5-minute bar only (the video gives no expiry).",
        "The stop is the signal candle's extreme (low for a long, high for a short), as stated, with no buffer.",
        "One position cannot scale out, so the first stated target is used: R1 for a long, S1 for a short; the S2, S3 and "
        "R2/R3 targets and the half-profit scale-out are not coded.",
        "The dead zones are kept as a check: no long when the candle closes between S4 and S3, no short when the candle's "
        "low sits between R3 and R4; the candle conditions make both almost always true.",
        "The R4/S4 extension trades (their R5/R6/S5/S6 targets come from a second indicator whose formula is not given) "
        "and the optional 5 EMA exit are left out.",
        "The video gives no session, no maximum trades and no re-entry rule: any hour of the gold day, one position at a "
        "time, no daily cap; the levels use the gold day (17:00 to 17:00 New York) as the previous day.",
    ]))


# === YS-25  RP Profits: the 08:00 New York 15-minute candle zone, a 1-minute break at or after 09:30, a limit entry at
#     the zone midpoint, trading 09:00-11:00 New York (video sXtmM_KQYiM, strategy 0) ==========================

def ys25(m, B, p, cache):
    b = B[1]
    b15 = B[15]
    ny1 = np.asarray(b.ny0, np.int64)
    ny15 = np.asarray(b15.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        a, e = int(b15.b0[d]), int(b15.b1[d])
        zs = np.flatnonzero(ny15[a:e] == p["zone_ny"]) + a
        if len(zs) != 1:
            continue
        zj = int(zs[0])
        hi, lo = float(b15.h[zj]), float(b15.l[zj])
        if not hi > lo:
            continue
        mid = 0.5 * (hi + lo)
        known = int(b15.i1[zj])                             # the zone candle is known after its last row
        for j in range(j0, z - 1):
            if int(b.i1[j]) <= known or ny1[j] < p["break_ny"] or ny1[j] >= p["to_ny"]:
                continue
            k_end = int(b.i1[j]) + (p["to_ny"] - int(ny1[j]) - 1)   # the 11:00 New York row (one row a minute)
            if p["to_ny"] - int(ny1[j]) <= 2:
                break
            c = float(b.c[j])
            if c > hi:
                out.append(sig(b, j, 1, lo, "YS25_LONG", entry_limit=mid, expire_k=k_end - 1, info={"k_last": k_end}))
                break
            if c < lo:
                out.append(sig(b, j, -1, hi, "YS25_SHORT", entry_limit=mid, expire_k=k_end - 1, info={"k_last": k_end}))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def ys25_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-25", name="Gold 08:00 New York 15-minute candle zone, a 1-minute close beyond it at or after 09:30, limit entry at "
    "the zone midpoint, stop at the zone's far edge, 3R, only until 11:00 New York "
    "(breakout method on 1-minute entries)",
    fn=ys25, ex=ys25_x, tfs=(1, 15), limits=Limits(1), chan="RP Profits", video="sXtmM_KQYiM", strategy=0,
    category="scalping",
    params={"zone_ny": T(8, 0), "break_ny": T(9, 30), "from_ny": T(9, 0), "to_ny": T(11, 0), "rr": 3.0},
    assume=[
        "The zone is the high and low (wick to wick) of the 15-minute candle starting 08:00 New York; it is used only after "
        "that candle has closed.",
        "A 'break' is a 1-minute candle close above the zone high (below the zone low); the worked examples give no wick "
        "or close definition, so the candle close is used. Only breaks of candles starting from 09:30 count; earlier "
        "breaks are ignored, and the 09:00-09:30 part of the 09:00-11:00 window therefore never trades.",
        "Only the first break of the day is traded (the video's examples show one trade a day); its direction sets the side.",
        "The entry is a limit order at the zone midpoint (the video shows a limit), resting from the next minute after the break.",
        "The stop is the zone's far edge for both sides (the zone low for a long, the zone high for a short), the structural "
        "stop the video states for shorts and shows in its examples; no buffer is added (none stated). The '5 points' stop "
        "is a futures-point size and is not converted into gold dollars.",
        "The target is 3R, the ratio of the video's 15-point target to its 5-point stop; the point sizes themselves are not used.",
        "A limit that has not filled by 11:00 New York is cancelled, and a trade still open at 11:00 New York is closed "
        "there (the video says 'only trade 9 to 11' and states no other exit); the 11:00 row is counted as one row a minute "
        "from the break candle.",
        "The 'nearby all-time high' target is left out (a judgement); the news-day risk reduction is not coded.",
    ]))


# === YS-26  Petko Aleksandrov: 5-minute +DI/-DI (9) cross, next-bar entry, Williams %R (50) exit, $30 stop, $25 target
#     (video vX9Rye-rdVA, strategy 0) ====================================================================

def _ys26_arr(b, cache, p):
    def calc():
        _a, pdi, mdi = I.adx(b, p["di_n"])
        return pdi, mdi, _wr(b, p["wr_n"])
    return _cached(cache, ("g100_ys26_ind", 5, p["di_n"], p["wr_n"]), calc)


def ys26(m, B, p, cache):
    b = B[5]
    pdi, mdi, _w = _ys26_arr(b, cache, p)
    out = []
    for d in range(len(b.b0)):
        j0, z = int(b.b0[d]), int(b.b1[d])
        for j in range(max(j0, 1), z - 1):
            if not (np.isfinite(pdi[j]) and np.isfinite(mdi[j]) and np.isfinite(pdi[j - 1]) and np.isfinite(mdi[j - 1])):
                continue
            side = 0
            if pdi[j] > mdi[j] and pdi[j - 1] <= mdi[j - 1]:
                side = 1
            elif mdi[j] > pdi[j] and mdi[j - 1] <= pdi[j - 1]:
                side = -1
            if side:
                c = float(b.c[j])
                out.append(sig(b, j, side, c - side * p["stop_usd"], "YS26_LONG" if side > 0 else "YS26_SHORT",
                               info={"stop_dist": p["stop_usd"]}))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys26_x(m, B, p, cache):
    b = B[5]
    _p, _m, w = _ys26_arr(b, cache, p)
    wp = np.r_[np.nan, w[:-1]]
    with np.errstate(invalid="ignore"):
        xl = (w > p["wr_long_x"]) & (wp <= p["wr_long_x"])          # %R crosses up through -70
        xs = (w < p["wr_short_x"]) & (wp >= p["wr_short_x"])        # %R crosses down through -30
    return XExits(target_abs=p["target_usd"], xbars=b, xlong=xl, xshort=xs)


RECORDS.append(dict(
    sid="YS-26", name="Gold 5-minute +DI/-DI (9) cross entered on the next bar, exit when Williams %R (50) crosses up "
    "through -70 (long) or down through -30 (short); stop $30, target $25",
    fn=ys26, ex=ys26_x, tfs=(5,), limits=Limits(99, False, False), chan="Petko Aleksandrov", video="vX9Rye-rdVA", strategy=0,
    category="scalping",
    params={"di_n": 9, "wr_n": 50, "wr_long_x": -70.0, "wr_short_x": -30.0, "stop_usd": 30.0, "target_usd": 25.0},
    assume=[
        "The video says the stop is $30 and the take profit $25 from the entry (3000 pips on a 2-digit broker): they are "
        "coded as gold dollars from the actual fill, exactly as stated.",
        "+DI and -DI are Wilder's (period 9, the ADX study's DI lines); a cross is +DI moving from at or below -DI to above "
        "it (long) or -DI from at or below +DI to above it (short), on a completed 5-minute bar; the order is a market "
        "order at the next bar's open.",
        "Williams %R is the standard (highest high - close) / (highest high - lowest low) x -100 over 50 bars; the exit is "
        "at the next open after a bar whose close crosses up through -70 (long) or down through -30 (short); the "
        "opposite levels are not used (the video states only these two).",
        "An opposite DI cross does not close a trade (the video does not say it does); a new cross while a position is open "
        "is skipped.",
        "The ADX line is not used as a filter (the video gives no threshold); no session filter, no daily cap, one "
        "position at a time, any hour of the gold day.",
    ]))
