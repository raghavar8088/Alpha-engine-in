"""YouTube 50 (gold), 4 Dec 2026 - scalping / intraday / smc strategies XS-08, XS-09, XI-04, XM-05. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the
A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, YI, TICK, PIP, T, XExits, sig, _cached, _last_done, _atr, _swings, _same
from yt_engine import Limits

RECORDS = []


# === XS-08  Transparent Fx Academy: 5-minute New York open fade, short only (video PSbjFBGT42U, strategy 0) ===========

def xs08(m, B, p, cache):
    b = B[5]
    ema = _cached(cache, ("g50_xs08_ema", 5, p["ema"]), lambda: I.ema(b.c, p["ema"]))
    atr = _atr(b, cache, 5, p["atr"])
    out = []
    open0 = p["open_min"]
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 3:
            continue
        ref = None                                   # the 3-hours-before-the-open price: close of the bar ending then
        for j in range(a, z):
            if int(b.ny0[j]) == open0 - p["ref_hours"] * 60 - 5:
                ref = float(b.c[j])
                break
        if ref is None:
            continue
        for j in range(a, z - 1):
            ny = int(b.ny0[j])
            if not (open0 <= ny < open0 + p["window_bars"] * 5):
                continue
            if not (np.isfinite(ema[j]) and np.isfinite(atr[j])):
                continue
            if b.c[j] < b.o[j] and b.c[j] < ema[j] and b.c[j] > ref:
                stop = float(b.c[j] + p["atr_mult"] * atr[j])
                out.append(sig(b, j, -1, stop, "XS08_SHORT", info={"atr": float(atr[j])}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs08_x(m, B, p, cache):
    return XExits(target_r=p["tp_atr"] / p["atr_mult"])


RECORDS.append(dict(
    sid="XS-08", name="Gold 5-minute New York open fade, short only: price above its level 3 hours before the open yet "
    "below the EMA 150, red close below the EMA in the first 15 minutes; stop and target 3 ATR",
    fn=xs08, ex=xs08_x, tfs=(5,), limits=Limits(99, False, False), chan="Transparent Fx Academy", video="PSbjFBGT42U",
    strategy=0, category="scalping",
    params={"ema": 150, "atr": 14, "atr_mult": 3.0, "tp_atr": 3.0, "open_min": T(9, 30), "window_bars": 3,
            "ref_hours": 3},
    assume=[
        "Short only, as the video trades it; no long side is coded.",
        "'Where it was three hours ago' is the close of the 5-minute candle that ends exactly 3 hours before the 09:30 "
        "New York open (06:30 New York), compared with the signal candle's close.",
        "The three candles are those starting 09:30, 09:35 and 09:40 New York; 'red below the EMA 150' means close below "
        "open and close below the EMA 150 (the open is not tested).",
        "The sell is a market order at the next 1-minute open after the red candle closes; the ATR (14) is read on the signal "
        "candle, and the stop and target sit 3 ATR from that candle's close.",
        "The video gives no daily limit: no cap and one position at a time (a second red close in the window is taken only "
        "if the first trade has ended); no time exit, trail or break-even, the trade ends at the stop, the target or "
        "the 16:55 New York flat.",
    ]))


# === XS-09  The Simplified Trader: smart-money 1-minute session sweep, CISD close, 50% limit (video 1r0serRLr2A, 0) ====

def _utc5(b):
    return ((np.asarray(b.t0, np.int64) // 60) - 300) % 1440     # minute of the day on a fixed UTC-5 chart


def xs09(m, B, p, cache):
    b = B[1]
    u5 = _cached(cache, ("g50_xs09_u5",), lambda: _utc5(b))
    o, h, l, c = b.o, b.h, b.l, b.c
    sess = [(p["asia"], p["london"]), (p["london"], p["ny"])]     # (range session, trading session)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 10:
            continue
        u = u5[a:z]
        for (r0, r1), (s0, s1) in sess:
            rs = np.flatnonzero((u >= r0) & (u < r1))
            ts = np.flatnonzero((u >= s0) & (u < s1))
            if len(rs) < 5 or len(ts) < 3:
                continue
            hi_lvl = float(h[a + rs].max())
            lo_lvl = float(l[a + rs].min())
            last = a + int(ts[-1])
            side = 0
            ext, ext_i, lvl, low_leg = np.nan, -1, np.nan, np.nan
            for j in range(a + int(ts[0]), last):             # last: an order needs a next row inside the session
                if side == 0:
                    sh, sl = h[j] > hi_lvl, l[j] < lo_lvl
                    if sh == sl:
                        continue
                    side = -1 if sh else 1                    # high swept: bearish bias; low swept: bullish
                    ext, ext_i = (h[j], j) if side < 0 else (l[j], j)
                    low_leg = ext
                    lvl = np.nan
                else:
                    if (side < 0 and h[j] >= ext) or (side > 0 and l[j] <= ext):
                        ext, ext_i = (h[j], j) if side < 0 else (l[j], j)
                # the run of same-direction candles that made the extreme: ends at the extreme bar if it has that
                # colour, otherwise at the bar just before it
                if ext_i == j or not np.isfinite(lvl):
                    e = ext_i if ((side < 0 and c[ext_i] > o[ext_i]) or (side > 0 and c[ext_i] < o[ext_i])) else ext_i - 1
                    q = e
                    while q >= a and ((side < 0 and c[q] > o[q]) or (side > 0 and c[q] < o[q])):
                        q -= 1
                    lvl = float(o[q + 1]) if q + 1 <= e else float(o[ext_i])
                if j == ext_i:
                    low_leg = ext
                else:
                    low_leg = min(low_leg, l[j]) if side < 0 else max(low_leg, h[j])
                if j > ext_i and ((side < 0 and c[j] < lvl) or (side > 0 and c[j] > lvl)):
                    leg_far = float(low_leg)
                    lim = (float(ext) + leg_far) / 2.0
                    if (side < 0 and lim <= c[j]) or (side > 0 and lim >= c[j]):
                        break                                 # already past the 50% level: no resting order
                    stop = float(ext) + p["buffer_pips"] * PIP if side < 0 else float(ext) - p["buffer_pips"] * PIP
                    out.append(sig(b, j, side, stop, "XS09_" + ("SHORT" if side < 0 else "LONG"),
                                   entry_limit=lim, expire_k=int(b.i1[last]),
                                   info={"session": s0, "leg_extreme": float(ext)}))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def xs09_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-09", name="Gold 1-minute smart-money session sweep: London sweeps the Asia high (low), New York sweeps "
    "London's; close back beyond the last candle run of the extreme (CISD), limit at 50% of the leg, stop past the extreme, 1:2",
    fn=xs09, ex=xs09_x, tfs=(1,), limits=Limits(2, False, False), chan="The Simplified Trader", video="1r0serRLr2A",
    strategy=0, category="scalping",
    params={"rr": 2.0, "asia": (18 * 60, 24 * 60), "london": (0, 6 * 60), "ny": (6 * 60, 12 * 60), "buffer_pips": 1.0},
    assume=[
        "Sessions are on the video's fixed UTC-5 chart clock (Asia 18:00-24:00, London 00:00-06:00, New York 06:00-12:00), "
        "taken from the UTC time of each bar (no daylight saving); London trades against Asia's range, New York against London's.",
        "The first bar to break only one side of the range sets the bias (a bar breaking both is skipped); after that only "
        "that side is traded in that session, and the first valid setup per session is taken (two trades a day at most).",
        "'The last run of opposite-coloured candles that made the extreme' is the consecutive candles of that colour ending "
        "at the extreme bar (or just before it if the extreme bar has the other colour); CISD is a 1-minute close beyond the "
        "first open of that run, and the level moves to the latest run when a new extreme is made first (as the video says).",
        "The leg for the 50% limit runs from the extreme to the furthest point the price reached on the other side before "
        "the CISD close; if the close is already beyond the 50% level no order is placed.",
        "The stop buffer ('slightly past') is 1 pip ($0.10, PIP of the package); the limit order expires at the end of the "
        "session window it was set in; the target is 2R with no partial (the optional partial and runner is not coded).",
        "The CISD level is re-based to the newest run only while no close beyond it has occurred; no time window inside the "
        "session is applied (the video gives none).",
    ]))


# === XI-04  TradeIQ: 15-minute Supertrend (10,3) flip with Supertrend (20,5) agreeing, swing stop, 1.5R (G-gSmebdahE) ===

def xi04(m, B, p, cache):
    b = B[15]
    f = _cached(cache, ("g50_xi04_st", 15, p["fast_n"], p["fast_m"]), lambda: YI.supertrend(b, p["fast_n"], p["fast_m"]))
    s = _cached(cache, ("g50_xi04_st", 15, p["slow_n"], p["slow_m"]), lambda: YI.supertrend(b, p["slow_n"], p["slow_m"]))
    fd, sd = f[1], s[1]
    fl, sl = f[0], s[0]
    S = _swings(b, cache, 15, p["swing_n"])
    out = []
    N = len(b.c)
    for j in range(1, N - 1):
        if not (np.isfinite(fl[j]) and np.isfinite(fl[j - 1]) and np.isfinite(sl[j])):
            continue
        if not _same(b, j, j + 1) or not _same(b, j, j - 1):
            continue
        if fd[j] == 1 and fd[j - 1] == -1 and sd[j] == 1:
            sw = S[2][j]
            if np.isfinite(sw) and sw < b.c[j]:
                out.append(sig(b, j, 1, float(sw), "XI04_LONG"))
        elif fd[j] == -1 and fd[j - 1] == 1 and sd[j] == -1:
            sw = S[0][j]
            if np.isfinite(sw) and sw > b.c[j]:
                out.append(sig(b, j, -1, float(sw), "XI04_SHORT"))
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def xi04_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-04", name="Gold 15-minute Supertrend (10, 3) buy/sell flip with Supertrend (20, 5) already agreeing; stop at "
    "the recent swing, 1:1.5",
    fn=xi04, ex=xi04_x, tfs=(15,), limits=Limits(99, False, False), chan="TradeIQ", video="G-gSmebdahE", strategy=0,
    category="intraday",
    params={"fast_n": 10, "fast_m": 3.0, "slow_n": 20, "slow_m": 5.0, "rr": 1.5, "swing_n": 2},
    assume=[
        "A new signal is the fast Supertrend flipping direction on a bar's close; the slow Supertrend must point the same way "
        "on that same bar (a slow line that agrees only later is skipped, as the video says).",
        "The recent swing is the last confirmed 2-bar fractal low (high for a short) on the 15-minute chart; a trade whose "
        "swing lies on the wrong side of the close is skipped.",
        "The stop sits exactly at the swing (no buffer); entry is a market order at the next 1-minute open after the signal bar closes.",
        "Both Supertrends are the TradingView ATR-based Supertrend (yt_ind.supertrend), run on the 15-minute bars.",
        "The video gives no session, no trade limit and no choppy-market rule that can be measured: no cap, one position at a "
        "time, no filter (the 'avoid choppy price' advice is a judgement and is not coded).",
    ]))


# === XM-05  Tom Crown: 15-minute fair value gap short after a high is taken and the low broken (zwvtv0gBSdc, 0) ======

def xm05(m, B, p, cache):
    b = B[15]
    S = _swings(b, cache, 15, p["swing_n"])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 6:
            continue
        for side in (-1, 1):                              # -1: the video's short; +1: its mirror
            sw_i, ref = -1, np.nan                        # the bar that took the high (low) and the swing it broke
            for j in range(a + 1, z - 1):
                if sw_i < 0:
                    if side < 0:
                        hv, lv = S[0][j - 1], S[2][j - 1]
                        if np.isfinite(hv) and np.isfinite(lv) and h[j] > hv and lv < c[j]:
                            sw_i, ref = j, float(lv)
                    else:
                        hv, lv = S[0][j - 1], S[2][j - 1]
                        if np.isfinite(hv) and np.isfinite(lv) and l[j] < lv and hv > c[j]:
                            sw_i, ref = j, float(hv)
                    if sw_i < 0:
                        continue
                # the low (high) broken by a close, after the bar that took the high (low)
                broke = j > sw_i and ((side < 0 and c[j] < ref) or (side > 0 and c[j] > ref))
                if not broke:
                    continue
                gap = None
                for k in range(j, sw_i + 1, -1):          # the latest gap formed since the sweep, up to this close
                    if k - 2 < sw_i:
                        break
                    if side < 0 and l[k - 2] > h[k]:
                        gap = (float(h[k]), float(l[k - 2]), k)     # near edge (touched first), far edge
                        break
                    if side > 0 and h[k - 2] < l[k]:
                        gap = (float(l[k]), float(h[k - 2]), k)
                        break
                if gap is not None:
                    near, far, k = gap
                    stop = far + TICK if side < 0 else far - TICK
                    seg = slice(sw_i, j + 1)
                    tgt = float(np.min(l[seg])) if side < 0 else float(np.max(h[seg]))
                    if (side < 0 and tgt < near < stop) or (side > 0 and stop < near < tgt):
                        out.append(sig(b, j, side, stop, "XM05_" + ("SHORT" if side < 0 else "LONG"),
                                       entry_limit=near, expire_k=int(b.i1[z - 1]), target_px=tgt,
                                       info={"gap_far": far}))
                sw_i, ref = -1, np.nan
    return sorted(out, key=lambda s: (s.k, s.side))


def xm05_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XM-05", name="Gold 15-minute fair value gap short after a swing high is taken and the swing low broken: limit "
    "at the first touch of the gap, stop above the gap, target the swing low (long side mirrored)",
    fn=xm05, ex=xm05_x, tfs=(15,), limits=Limits(99, False, False), chan="Tom Crown", video="zwvtv0gBSdc", strategy=0,
    category="smc",
    params={"swing_n": 2},
    assume=[
        "Only the short side is spoken in the video: the long side is coded as its exact mirror (a low taken, a high broken, "
        "a bullish gap, buy at the first touch, stop below the gap, target the swing high).",
        "'A high is taken' is a bar trading above the last confirmed 2-bar fractal high; 'the low broken' is a later 15-minute "
        "close below the swing low that was confirmed when the high was taken (it must lie below the sweep bar's close).",
        "The bearish gap is the three-candle gap (candle 1's low above candle 3's high) formed since the sweep bar, the latest "
        "one by the close that breaks the low; the order is a limit sell at the gap's lower edge, i.e. the first touch.",
        "The stop is one tick above candle 1's low (the gap's top edge); the target is the lowest low reached since the "
        "sweep (the swing low to the downside), and a setup whose target is not below the entry is dropped.",
        "The video gives no time limit, daily cap or session: the order rests until the end of the gold day; no cap, one "
        "position at a time.",
    ]))
