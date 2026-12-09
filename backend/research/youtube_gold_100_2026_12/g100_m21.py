"""YouTube 100 (gold), 6 Dec 2026 - scalping strategies YS-30..YS-32. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, sig, _cached, _swings
from yt_engine import Limits

RECORDS = []


# === YS-30  Bull Barbie: New York open 15-minute ORB from the first three 5-minute candles, stop orders both ways,
#     stop and target a couple of ticks short of the range, break-even at half the range (video iLmF1DSP2Ls, strategy 0) ==

def _sim_orb(m, r, side, level, stop, target, k12, be_frac):
    """Shadow of the engine's walk (no costs) from fill row r: returns the exit row, or -1 when the trade is void."""
    h, l, o = m.h, m.l, m.o
    entry = max(level, float(o[r])) if side > 0 else min(level, float(o[r]))
    risk = (entry - stop) * side
    if not risk > 0 or (target - entry) * side <= 0:
        return -1
    cur = stop
    be = False
    for rr in range(r, k12 + 1):
        if side > 0:
            if l[rr] <= cur or h[rr] >= target:
                return rr
            fav = h[rr] - entry
        else:
            if h[rr] >= cur or l[rr] <= target:
                return rr
            fav = entry - l[rr]
        if not be and fav >= be_frac * risk:
            be = True
            cur = entry
    return k12


def ys30(m, B, p, cache):
    b = B[5]
    ny0 = np.asarray(b.ny0, np.int64)
    ny = np.asarray(m.ny, np.int64)
    hi_, lo_, cl_ = np.asarray(m.h, float), np.asarray(m.l, float), np.asarray(m.c, float)
    vol = np.asarray(m.vol, float)
    tp = (hi_ + lo_ + cl_) / 3.0
    tick = p["tick"]
    nrange = (p["range_to_ny"] - p["range_from_ny"]) // 5
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        qs = np.flatnonzero(ny0[a:z] == p["range_from_ny"])
        if len(qs) == 0:
            continue
        q = a + int(qs[0])
        if q + nrange > z or ny0[q + nrange - 1] != p["range_to_ny"] - 5:
            continue
        hi = float(np.max(b.h[q:q + nrange]))
        lo = float(np.min(b.l[q:q + nrange]))
        W = hi - lo
        if not W > 0:
            continue
        r0, z1 = int(b.i0[q]), int(m.d1[d])
        late = np.flatnonzero(ny[r0:z1] >= p["close_ny"])
        k12 = (r0 + int(late[0]) - 1) if len(late) else z1 - 1   # last minute row before 12:00 New York
        cv = np.cumsum(vol[r0:z1])
        cs = np.cumsum(tp[r0:z1] * vol[r0:z1])

        def vwap(row):
            return cs[row - r0] / cv[row - r0] if cv[row - r0] > 0 else np.nan

        buy_px, sell_px = hi + p["hair_ticks"] * tick, lo - p["hair_ticks"] * tick
        cnt = {1: 0, -1: 0}
        busy = -1
        j = q + nrange - 1
        while j < z and ny0[j] + 10 <= p["close_ny"]:
            if int(b.i1[j]) <= busy or not (lo <= b.c[j] <= hi):
                j += 1
                continue
            slope = vwap(int(b.i1[j])) - vwap(int(b.i1[j - 1]))
            if not np.isfinite(slope):
                j += 1
                continue
            exp = int(b.i1[j]) + 5                                   # the next 5 minute rows
            made = {}
            for side in (1, -1):
                if cnt[side] >= p["tries_per_side"] or slope * side <= 0:
                    continue
                if side > 0:
                    made[1] = sig(b, j, 1, lo - p["stop_ticks"] * tick, "YS30_LONG", entry_stop=buy_px, expire_k=exp,
                                  target_px=hi + W - p["short_ticks"] * tick, info={"k_last": k12})
                else:
                    made[-1] = sig(b, j, -1, hi + p["stop_ticks"] * tick, "YS30_SHORT", entry_stop=sell_px, expire_k=exp,
                                   target_px=lo - W + p["short_ticks"] * tick, info={"k_last": k12})
            if not made:
                j += 1
                continue
            if len(made) == 2:
                made[1].alt = made[-1]
            out.append(made[1] if 1 in made else made[-1])
            # shadow fill: which order trades first in the next 5-minute bar
            rows = np.arange(int(b.i1[j]) + 1, min(exp, z1 - 1) + 1)
            hit = {}
            if 1 in made:
                x = np.flatnonzero(m.h[rows] >= buy_px)
                if len(x):
                    hit[1] = int(rows[x[0]])
            if -1 in made:
                x = np.flatnonzero(m.l[rows] <= sell_px)
                if len(x):
                    hit[-1] = int(rows[x[0]])
            if hit:
                side = min(hit, key=lambda s: hit[s])
                if len(hit) == 2 and hit[1] == hit[-1]:
                    j += 1
                    continue
                s = made[side]
                ex = _sim_orb(m, hit[side], side, buy_px if side > 0 else sell_px, s.stop, s.target_px, k12,
                              p["be_range_frac"])
                if ex >= 0:
                    cnt[side] += 1
                    busy = ex
            j += 1
    return sorted(out, key=lambda s: (s.k, s.side))


def ys30_x(m, B, p, cache):
    return XExits(target_r=None, be_at_r=p["be_range_frac"])


RECORDS.append(dict(
    sid="YS-30", name="Gold New York open 15-minute ORB from the first three 5-minute candles: stop orders just outside "
    "the range, stop a couple of ticks past the other side, target just under 1:1, break-even at half the range "
    "(breakout method on 5-minute entries)",
    fn=ys30, ex=ys30_x, tfs=(5,), limits=Limits(4, False, False), chan="Bull Barbie", video="iLmF1DSP2Ls", strategy=0,
    category="scalping",
    params={"range_from_ny": T(9, 30), "range_to_ny": T(9, 45), "close_ny": T(12, 0), "tick": TICK, "hair_ticks": 1,
            "stop_ticks": 2, "short_ticks": 2, "be_range_frac": 0.5, "tries_per_side": 2},
    assume=[
        "The tick is the package's gold constant (0.01 US dollars, Delta XAUTUSD's price step); no futures dollar or point size is converted.",
        "'A hair' outside the range is 1 tick, 'a couple of ticks' is 2 ticks (the video gives no numbers): buy stop 1 tick above the range high, sell stop 1 tick below the low, stop 2 ticks beyond the opposite side, target one range width from the broken edge less 2 ticks.",
        "The range is the high and low of the New York 5-minute candles starting 09:30, 09:35 and 09:40 (09:30-09:45 New York); orders are armed only once the third candle has closed, and nothing is placed on a day without all three candles.",
        "The video's 'VWAP should not be flat and should slope toward the breakout' has no threshold, so the most neutral reading is used: the New York session VWAP (anchored at 09:30 New York, typical price weighted by volume, a proxy in backtests) must be rising for a buy order and falling for a sell order, i.e. its value at the last closed 5-minute bar is above (below) its value one bar earlier; a flat VWAP arms neither side.",
        "A resting order cannot test the VWAP at the moment it triggers, so the slope is read when the order is armed: a fresh buy/sell pair is placed at every 5-minute close (from 09:45) and each order lives for the next 5-minute bar only, so the slope is re-read every 5 minutes.",
        "Orders are only (re)armed while the last 5-minute candle closed inside the range, so a break that was not traded (flat VWAP, or a try already used) is not chased after the fact and a trade is not re-entered on the same move.",
        "A try is a filled entry: each direction may fill at most 2 times a day, counted by a shadow walk of the trades (stop, target, break-even, no costs) inside the signal function; the book's own cap is 4 trades a day (2 per direction), and a try is not counted when the shadow walk finds the order void.",
        "The volume-on-break A-trade upgrade is optional in the video and is not coded; sizing (four failures a week) and the discretionary trail are not rules and are not coded.",
        "Break-even: the stop moves to the exact entry price (the video says 'just above' to cover commissions, no number) once price is 0.5 of the stop distance in favour; the stop distance is the range width plus 3 ticks, so this is half the range to within 3 ticks (the engine's break-even is a multiple of the stop distance).",
        "'Morning only': unfilled orders are cancelled at 12:00 New York (each order only lives to the next 5-minute bar, none after 11:55 start) and an open trade is closed at the close of the last minute before 12:00 New York; the video gives no time.",
        "When both orders trade in the same minute the pair is void (the engine's rule); the opposite order is cancelled once one fills because the pair is OCO.",
    ]))


# === YS-31  Forex Strategy Explorer: EMA 10/20 trend with an RSI (8) pullback re-cross of 40 (60), 1:2 ===============

def _swing_stop(b, cache, side, j, key):
    sw = _swings(b, cache, key, 2)
    if side > 0:
        v, i = sw[2][j], sw[3][j]
    else:
        v, i = sw[0][j], sw[1][j]
    if i < 0 or not np.isfinite(v) or b.day[int(i)] != b.day[j]:
        return np.nan
    return float(v)


def ys31(m, B, p, cache):
    b = B[p["tf_min"]]
    o, c = np.asarray(b.o, float), np.asarray(b.c, float)
    day = np.asarray(b.day)
    ef = I.ema(b.c, p["ema_fast"])
    es = I.ema(b.c, p["ema_slow"])
    r = I.rsi(b.c, p["rsi_len"])
    N = len(c)
    lo_hi, lo_lo = p["buy_zone_hi"], p["buy_zone_lo"]
    out = []
    for side in (1, -1):
        # work in the buy frame: x = rsi for buys, 100 - rsi for sells (zones 26-39, 25, cross 40 mirror to 74-61, 75, 60)
        x = r if side > 0 else 100.0 - r
        seen = bad = False
        for j in range(1, N):
            if day[j] != day[j - 1] or not np.isfinite(x[j]) or not np.isfinite(x[j - 1]):
                seen = bad = False
                continue
            if x[j] < p["cross"]:
                if x[j] <= p["cancel"]:
                    bad = True
                elif lo_lo <= x[j] <= lo_hi:
                    seen = True
                continue
            crossed = x[j - 1] < p["cross"] and seen and not bad
            seen = bad = False
            if not crossed:
                continue
            if side * (ef[j] - es[j]) <= 0 or side * (c[j] - o[j]) <= 0:
                continue
            sv = _swing_stop(b, cache, side, j, "g100_ys31")
            if not np.isfinite(sv):
                continue
            stop = sv - side * p["buffer_ticks"] * TICK
            if (c[j] - stop) * side <= 0:
                continue
            out.append(sig(b, j, side, stop, "YS31_LONG" if side > 0 else "YS31_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys31_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-31", name="Gold 1-minute EMA 10/20 trend, RSI (8) pullback into 26-39 and back above 40 (mirror 61-74, 60) "
    "with a trend-coloured candle close; stop below the last swing, 1:2",
    fn=ys31, ex=ys31_x, tfs=(1,), limits=Limits(99, False, False), chan="Forex Strategy Explorer", video="yksbmOyDvro",
    strategy=0, category="scalping",
    params={"tf_min": 1, "ema_fast": 10, "ema_slow": 20, "rsi_len": 8, "buy_zone_lo": 26, "buy_zone_hi": 39,
            "cancel": 25, "cross": 40, "buffer_ticks": 1, "rr": 2.0},
    assume=[
        "The video names the 1, 5 and 15-minute charts with no differences and no worked example fixes one, so the first stated, 1 minute, is used.",
        "The EMA 10/20 trend is the plain order of the two EMAs on the signal candle's close (10 above 20 for buys, below for sells), not a fresh cross.",
        "The mirrored sell levels are the video's: RSI enters 61-74, never reaches 75, and crosses back below 60; the buy zone is 26 to 39 inclusive, the cross is the RSI closing at or above 40 after closing below it, and 'touching 25' means closing at or below 25.",
        "A pullback is the run of closes with RSI below 40 (above 60 for sells) inside one gold day: it counts only if RSI closed inside 26-39 at some point and never at or below 25 during it; the run is spent once RSI closes back across 40.",
        "The signal candle is the candle whose close makes the RSI cross 40 (60); it must close bullish (bearish) as close above (below) open and the EMA trend must hold on it; if it is not trend-coloured the setup is spent and nothing is traded on later candles.",
        "Entry is a market order at the next minute's open after the signal candle closes (the video does not say stop or market).",
        "'The last low (high) point' is the last confirmed 2-bar fractal swing low (high) of the same gold day; the stop is 1 tick beyond it (the video says 'slightly' with no number); with no swing below (above) the close the signal is skipped.",
        "The reading's strategy 1 is the same trigger with an ATR-band stop; same creator, same trigger, so it is not a separate strategy and is not coded.",
        "The video gives no session, trade cap or trailing, so the book takes every signal, one position at a time with no daily cap (Limits 99).",
    ]))


# === YS-32  Trade Snipe: 1-minute double Keltner (50; 3.75 / 2.75) fade with ADX (12) above 30, 1.5R ================

def ys32(m, B, p, cache):
    b = B[1]
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    day = np.asarray(b.day)
    basis = _cached(cache, ("g100_ys32_ema", p["kc_len"]), lambda: I.ema(b.c, p["kc_len"]))
    atr = _cached(cache, ("g100_ys32_atr", p["atr_len"]), lambda: I.atr(b, p["atr_len"]))
    adx = _cached(cache, ("g100_ys32_adx", p["adx_len"]), lambda: I.adx(b, p["adx_len"])[0])
    uo, lo_ = basis + p["outer_mult"] * atr, basis - p["outer_mult"] * atr
    ui, li = basis + p["inner_mult"] * atr, basis - p["inner_mult"] * atr
    ok = np.isfinite(uo) & np.isfinite(lo_) & np.isfinite(adx)
    hi_breach = ok & (h > uo)                                    # wick beyond the outer band
    lo_breach = ok & (l < lo_)
    inside = ok & (c <= ui) & (c >= li)                          # close back inside the inner channel
    out = []
    N = len(c)
    state = 0            # +1 = a downside push armed (a buy fade), -1 = an upside push armed (a sell fade)
    ext = 0.0
    for j in range(N):
        if j and day[j] != day[j - 1]:
            state = 0
        if not ok[j]:
            continue
        if state != 0 and inside[j]:
            if adx[j] > p["adx_min"]:
                stop = ext - p["buffer_ticks"] * TICK if state > 0 else ext + p["buffer_ticks"] * TICK
                if (c[j] - stop) * state > 0:
                    out.append(sig(b, j, state, stop, "YS32_LONG" if state > 0 else "YS32_SHORT"))
            state = 0
            continue
        if lo_breach[j] and not hi_breach[j]:
            ext = min(ext, l[j]) if state > 0 else l[j]
            state = 1
        elif hi_breach[j] and not lo_breach[j]:
            ext = max(ext, h[j]) if state < 0 else h[j]
            state = -1
        elif state > 0:
            ext = min(ext, l[j])
        elif state < 0:
            ext = max(ext, h[j])
    return sorted(out, key=lambda s: (s.k, s.side))


def ys32_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-32", name="Gold 1-minute double Keltner (50; 3.75 outer, 2.75 inner) fade: a push beyond the outer band, then "
    "a close back inside the inner channel with ADX (12) above 30, next-candle entry, stop beyond the swing, 1.5R",
    fn=ys32, ex=ys32_x, tfs=(1,), limits=Limits(99, False, False), chan="Trade Snipe", video="ad8PzBASh_s", strategy=0,
    category="scalping",
    params={"kc_len": 50, "outer_mult": 3.75, "inner_mult": 2.75, "atr_len": 10, "adx_len": 12, "adx_min": 30,
            "buffer_ticks": 1, "rr": 1.5},
    assume=[
        "The Keltner basis and ATR length are not stated (only length 50): TradingView's Keltner Channels defaults are used, an EMA basis of length 50 and bands of the multiplier times a 10-bar ATR; the same basis and ATR serve both multipliers.",
        "ADX (12, smoothing 12) is read as the DI length 12 and the ADX smoothing 12 (Wilder), the plain ADX line above 30 on the signal candle.",
        "The quotes say 'price pushes beyond' and 'dips below' the outer band without saying wick or close, so a wick counts: the candle's high above the upper outer band (low below the lower outer band) arms the setup.",
        "'Fully close a candle inside the inner channel' is read as the candle's close lying between the inner bands; the first such close after the push is the only candidate (the video gives no number of bars), and if ADX is not above 30 on it the setup is void.",
        "A push stays armed until that close, the gold day's end, or the opposite outer band is breached (then the setup flips side); a candle that breaches both bands arms nothing.",
        "The recent swing for the stop is the extreme of the push itself (lowest low since the breach for buys, highest high for sells), the first-named of the video's two stop options (swing or outer band), with 1 tick beyond it since 'slightly beyond' has no number.",
        "Entry is a market order at the next candle's open after the closing candle; the target is 1.5 times the stop distance as stated.",
        "The video gives no session, trade cap or trailing, so the book takes every signal, one position at a time with no daily cap (Limits 99); the 1% sizing is the desk's job.",
    ]))
