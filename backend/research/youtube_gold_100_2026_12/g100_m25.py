"""YouTube 100 (gold), 7 Dec 2026 - price action and intraday strategies YP-05, YP-06, YI-17 and YI-18. Each block codes
one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows),
the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import CATASTROPHE, TICK, T, XExits, sig
from yt_engine import Limits

RECORDS = []


# === YP-05  Ross Cameron - Warrior Trading: bull flag, first candle to a new high after the pullback, stop at the
#     pullback low, target the high of the day (video UNoPqBWuLC0, strategy 0) ====================================

def yp05(m, B, p, cache):
    b = B[1]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    gr, rd = c > o, c < o
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        g = r = 0                                   # green run length, red (pullback) run length
        ph, pl, pbl = -np.inf, np.inf, np.inf       # pole high / low, pullback low
        hod = -np.inf
        for j in range(a, z - 1):                   # a signal needs a next row in the same day
            if r > 0 and h[j] > h[j - 1]:           # the first candle to make a new high after the pullback: it is spent
                g = r = 0
            hod = max(hod, h[j])
            if gr[j]:
                if r > 0 or g == 0:                 # a new run (a green candle after a pullback that did not break out)
                    g, r, ph, pl = 1, 0, h[j], l[j]
                else:
                    g += 1
                    ph, pl = max(ph, h[j]), min(pl, l[j])
            elif rd[j]:
                if g < p["pole_bars"]:
                    g = r = 0
                    continue
                r += 1
                pbl = l[j] if r == 1 else min(pbl, l[j])
                if r > p["pull_max_bars"] or (ph - pbl) > p["retrace_max"] * (ph - pl):
                    g = r = 0                       # a longer or deeper pullback breaks the pattern
                    continue
                if r >= p["pull_min_bars"] and hod > h[j] + TICK:
                    out.append(sig(b, j, 1, float(pbl), "YP05_LONG", entry_stop=float(h[j] + TICK),
                                   expire_k=int(b.i1[j + 1]), target_px=float(hod)))
            else:
                g = r = 0
    return sorted(out, key=lambda s: (s.k, s.side))


def yp05_x(m, B, p, cache):
    return XExits(target_r=None)                    # the target is the high of the day (target_px)


RECORDS.append(dict(
    sid="YP-05", name="Gold 1-minute bull flag, long only: three or more green candles, then two to four red pullback "
    "candles holding half the move, buy the first candle trading above the pullback's last high; stop at the pullback low, "
    "target the day's high",
    fn=yp05, ex=yp05_x, tfs=(1,), limits=Limits(99, False, False), chan="Ross Cameron - Warrior Trading",
    video="UNoPqBWuLC0", strategy=0, category="price_action",
    params={"pole_bars": 3, "pull_min_bars": 2, "pull_max_bars": 4, "retrace_max": 0.5},
    assume=[
        "The pole is a run of consecutive green candles (close above open) and its length is at least 3, the video's 'generally three green candles'; 'one huge green candle' is not coded, and the pole may be longer than 3 (the video's examples show 5 and 7).",
        "The pullback is the run of red candles (close below open) right after the pole, at least 2 and at most 4 ('at most maybe four'); a doji or a green candle that does not break out ends the pattern, and a pullback is checked at every red candle from the second to the fourth.",
        "The retracement is measured from the pole's lowest low to its highest high: the pullback's lowest low must stay at or above the half of that range (50%, stated); a deeper pullback breaks the pattern.",
        "The entry is a buy stop one tick above the high of the last red candle ('trading above the previous candle's high'), valid for the next candle only; the first candle that trades through it is the entry, and the pattern is then spent. A red candle that does so also counts (the video says 'the first candle to make a new high').",
        "The video's no-upper-wick remark at 04:18 is a warning about the breakout candle after it has formed ('that formed a false breakout'); a buy stop fills while that candle is still open and its wick is not known, so it cannot be a filter without look-ahead and is not coded.",
        "The stop is exactly the lowest low of the red pullback candles (wick, no buffer: the video states none).",
        "The target is the gold day's high up to and including the last pullback candle (the day's high before the entry), as an exact price; if that high is not above the entry price there is no trade for that pattern.",
        "The stock-selection filters (news, relative volume, leading gainer, price) cannot apply to gold and the 9 EMA perfect-flag pullback and the volume profile are an ideal, not a rule: all are left out. The early entry that anticipates the break is not coded.",
        "The timeframe is 1 minute: the video says any timeframe works, and the first worked example that states one (the 15:02 micro pullback on the one-minute chart) is the 1-minute chart; 5 minutes is also shown but not used.",
        "The video gives no session, no maximum trades and no re-entry rule: any hour of the gold day, one position at a time, no daily cap.",
    ]))


# === YP-06  Behind The Candle: the sandwich pattern - three same-colour candles, a long-wick middle, an engulfing third,
#     a limit at the middle candle's near extreme, stop at the first candle, 1:1 (video g9L6hfsf0e8, strategy 0) =====

def yp06(m, B, p, cache):
    b = B[5]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day)
    n = len(c)
    out = []
    if n < 3:
        return out
    bl, bh = np.minimum(o, c), np.maximum(o, c)
    body = bh - bl
    wick = (h - l) - body
    g, rd, dj = c > o, c < o, c == o
    ok = np.zeros(n, bool)
    ok[2:] = (day[2:] == day[:-2])
    mid_ok = np.zeros(n, bool)
    mid_ok[1:] = wick[:-1] > body[:-1]                         # the candle before j has wicks longer than its body
    cover = np.zeros(n, bool)
    cover[1:] = (bl[1:] <= bl[:-1]) & (bh[1:] >= bh[:-1])      # j's body covers the body of j - 1
    for side in (1, -1):
        col = g if side > 0 else rd
        a3 = np.zeros(n, bool)
        a3[2:] = col[2:] & col[:-2] & (col[1:-1] | dj[1:-1])
        sel = np.flatnonzero(ok & a3 & mid_ok & cover)
        for j in sel:
            j = int(j)
            d = int(day[j])
            z = int(b.b1[d])
            if j + 1 >= z:
                continue
            stop = float(l[j - 2]) if side > 0 else float(h[j - 2])
            lim = float(h[j - 1]) if side > 0 else float(l[j - 1])
            if (lim - stop) * side <= 0:
                continue
            exp = int(b.i1[min(j + p["wait_bars"], z - 1)])
            out.append(sig(b, j, side, stop, "YP06_" + ("LONG" if side > 0 else "SHORT"), entry_limit=lim, expire_k=exp))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp06_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YP-06", name="Gold 5-minute sandwich pattern: three same-colour candles, the middle one with wicks longer than its "
    "body, the third engulfing it; limit at the middle candle's near extreme, stop at the first candle's far end, 1:1",
    fn=yp06, ex=yp06_x, tfs=(5,), limits=Limits(99, False, False), chan="Behind The Candle", video="g9L6hfsf0e8",
    strategy=0, category="price_action", params={"wait_bars": 3, "rr": 1.0},
    assume=[
        "The three candles are consecutive 5-minute candles of one colour (green for a buy, red for a sell); the middle one may also be a doji (open equal to close), as the video's third example and its description ('a doji works too') show; the three lie in one gold day.",
        "'Wicks longer than the body' is read as the upper wick plus the lower wick of the second candle being greater than its body.",
        "'Closes as an engulfing candle' is read as the third candle's body covering the second candle's body (its open at or beyond the second's open side and its close at or beyond the second's close side, in the pattern's direction); the third candle's wicks are not constrained ('small wicks' has no measure).",
        "The entry is a limit order at the middle candle's nearest extreme: its high for a buy, its low for a sell (the video's examples start 'from the wick of the middle candle'); it rests from the candle after the pattern and is cancelled after 3 candles ('on the next candle or two or three candles later'); a limit already at or beyond the market fills at once at the engine's limit rules.",
        "The stop is exactly the first candle's low for a buy and its high for a sell (wick, no buffer, as stated); a pattern whose entry price is not beyond the stop is skipped.",
        "The target is 1:1, the first take profit the video states; its 'move to break-even and take some profit' and the runner need a second position, so they are not coded and the whole position exits at 1:1 or at the stop.",
        "The timeframe is 5 minutes, the first the video names ('five minute and 15 minute'); the video's three gold examples do not show a timeframe in the captions, so 15 minutes is not used.",
        "The trend filter is optional ('works best') and undefined, so it is left out.",
        "The video gives no session, no maximum trades and no re-entry rule: any hour of the gold day, one position at a time, no daily cap.",
    ]))


# === YI-17  Alpha Unpacked: the New York gap rule - sell at 09:30 after a gap down of 0.2% or more from yesterday's
#     16:00 price, close at 16:00 New York, no stop (video 1PKr8nHpmt0, strategy 0) ===============================

def yi17(m, B, p, cache):
    b = B[1]
    ny = np.asarray(b.ny0, np.int64)
    c = np.asarray(b.c, float)
    ref_last = p["ref_ny"] - 1                                  # the last bar that closes at or before 16:00 starts 15:59
    o_in = p["open_ny"]
    out = []
    for d in range(1, len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        pa, pz = int(b.b0[d - 1]), int(b.b1[d - 1])
        if z - a < 2 or pz - pa < 1:
            continue
        nyd = ny[a:z]
        sel = np.flatnonzero(nyd == o_in - 1)                   # the 09:29 bar
        if len(sel) != 1:
            continue
        j = a + int(sel[0])
        if j + 1 >= z or ny[j + 1] != o_in:                     # the 09:30 open must exist (the entry row)
            continue
        ny_p = ny[pa:pz]
        morn = np.flatnonzero(ny_p <= ref_last)                 # yesterday's rows at or before 16:00 (the after-midnight part)
        if not len(morn):
            continue
        ref = float(c[pa + int(morn[-1])])
        px = float(c[j])
        if not (ref > 0 and px > 0):
            continue
        if px <= ref * (1.0 - p["gap_pct"] / 100.0):
            k_last = int(b.i1[j]) + (p["exit_ny"] - o_in)       # the 15:59 row (one row a minute): closes at 16:00
            out.append(sig(b, j, -1, px * (1.0 + CATASTROPHE), "YI17_SHORT", info={"k_last": k_last}))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi17_x(m, B, p, cache):
    return XExits(target_r=None)                                # no target (stated)


RECORDS.append(dict(
    sid="YI-17", name="Gold New York gap rule: sell at the 09:30 New York open when price is 0.2% or more below yesterday's "
    "16:00 New York price, close at 16:00 New York, no stop, no target (sell side only)",
    fn=yi17, ex=yi17_x, tfs=(1,), limits=Limits(1), chan="Alpha Unpacked", video="1PKr8nHpmt0", strategy=0,
    category="intraday", params={"gap_pct": 0.2, "open_ny": T(9, 30), "exit_ny": T(16, 0), "ref_ny": T(16, 0)},
    assume=[
        "Only the sell side is coded: the title and its 475-trade backtest are about selling, and the video calls the buy side (gap up 0.2% or more) weak and leaves the choice to the viewer.",
        "'The 9:30 price' is the last close before 09:30 (the close of the 09:29 bar), so no price of the 09:30 candle is used before the entry; the entry is a market order at the 09:30 open, and a day whose 09:29 bar or 09:30 bar is missing has no trade.",
        "Yesterday's 16:00 price is the close of the last 1-minute bar of the previous trading day (the previous gold day in the data, so a Monday uses Friday) that closes at or before 16:00 New York, the 15:59 bar; a day with no such bar has no trade.",
        "A gap down is the 09:29 close at or below yesterday's 16:00 price times (1 - 0.2%); the video's 0.2% is used exactly, the other thresholds it tested are not.",
        "There is no stop in the video: the engine needs one, so the package's catastrophe stop (CATASTROPHE, 2% of the 09:29 close above the entry) is the only protection; it is a guard, not a trading rule, and no target is set (stated).",
        "The trade closes at 16:00 New York: the exit is at the close of the 15:59 bar (k_last), counted as one row a minute from the 09:30 entry row; the book is flat by 16:55 anyway.",
        "One trade a day (stated). New York time follows daylight saving through the package's New York clock.",
        "The video is a clock rule held through the New York session with no chart timeframe: it runs on 1-minute data and is counted as intraday.",
    ]))


# === YI-18  The Simplified Trader: the 02:00 New York 4-hour candle sweeps the previous candle's extreme and closes back,
#     then a 15-minute CISD in 06:00-10:00, stop beyond it, 2R (video WHsuTfWZ_bc, strategy 0) =====================

def yi18(m, B, p, cache):
    b = B[15]
    ny = np.asarray(b.ny0, np.int64)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    i_lo, i_hi = p["info_from_ny"], p["info_to_ny"]
    pv_lo = p["prev_from_ny"]
    w_lo, w_hi = p["win_from_ny"], p["win_to_ny"]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        nd = ny[a:z]
        info = np.flatnonzero((nd >= i_lo) & (nd < i_hi)) + a
        prev = np.flatnonzero((nd >= pv_lo) | (nd < i_lo)) + a      # 22:00-02:00 of the same gold day
        win = np.flatnonzero((nd >= w_lo) & (nd < w_hi)) + a
        if len(info) < 1 or len(prev) < 1 or len(win) < 2:
            continue
        ih, il, ic = float(h[info].max()), float(l[info].min()), float(c[info[-1]])
        ph, pl = float(h[prev].max()), float(l[prev].min())
        up, dn = ih > ph, il < pl
        if up and dn:
            continue                                                # sweeps both sides: skipped
        if up and ic < ph:
            side = -1                                               # swept the high, closed back below: expect the low
        elif dn and ic > pl:
            side = 1
        else:
            continue
        s = float(side)
        red = (c < o) if side > 0 else (c > o)                      # the series' candles: down-close for a buy
        ext = (l if side > 0 else h)                                # the low (buy) / high (sell) a series makes
        for q in range(1, len(win)):
            j = int(win[q])
            if j + 1 >= z:
                break
            seg = win[:q]                                           # the window's bars before j
            e = s * ext[seg]
            ix = int(seg[int(np.flatnonzero(e == e.min())[-1])])    # the latest bar at the window's extreme so far
            if not red[ix]:
                continue
            f = ix
            while f - 1 >= int(win[0]) and red[f - 1]:
                f -= 1
            t_ = ix
            while t_ + 1 < j and red[t_ + 1]:
                t_ += 1
            first_open = float(o[f])
            stop = float(ext[f:t_ + 1].min() if side > 0 else ext[f:t_ + 1].max())
            if s * c[j] > s * first_open and (c[j] - stop) * side > 0:
                out.append(sig(b, j, side, stop, "YI18_" + ("LONG" if side > 0 else "SHORT")))
                break
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def yi18_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-18", name="Gold 4-hour 02:00 New York candle sweeping the previous 4-hour candle's high (low) and closing back, "
    "15-minute CISD close in the 06:00-10:00 New York window; stop at the CISD series' extreme, 2R "
    "(smart-money method on 15-minute entries)",
    fn=yi18, ex=yi18_x, tfs=(15,), limits=Limits(1), chan="The Simplified Trader", video="WHsuTfWZ_bc", strategy=0,
    category="intraday",
    params={"info_from_ny": T(2, 0), "info_to_ny": T(6, 0), "prev_from_ny": T(22, 0), "win_from_ny": T(6, 0),
            "win_to_ny": T(10, 0), "candle_min": 240, "rr": 2.0},
    assume=[
        "The 4-hour candles are aligned to the 18:00 New York gold session: 18:00-22:00, 22:00-02:00, 02:00-06:00, 06:00-10:00; each is built from the 15-minute bars of the gold day, so the package's UTC-grid 4-hour bars (cut at the 17:00 roll) are not used.",
        "The information candle is the 02:00-06:00 candle and the previous candle is the 22:00-02:00 candle of the same gold day; the context is used only once the 06:00 candle has begun (the information candle has closed).",
        "A bearish context is the information candle's high above the previous candle's high with its close back below that high; the bullish context is the mirror (low below the previous low, close back above it); no distance beyond the extreme is required (not stated).",
        "A candle that trades beyond both the previous high and the previous low is skipped: the quotes only describe a sweep of one side.",
        "The 06:00-10:00 New York window is on 15-minute bars: a bar counts when it starts from 06:00 and closes by 10:00; no trade is taken after the window (stated) and the context is known before it opens.",
        "The CISD for a buy: the 'most recent low' is the lowest low of the window's 15-minute bars before the signal bar (the latest bar at that low); the 'series of down-close candles that made it' is the unbroken run of down-close candles (close below open) containing that bar (if that bar is not itself down-close there is no series yet); the CISD is a 15-minute close above the open of the first candle of that series. The sell is the mirror (up-close series that made the window's high, close below the open of its first candle).",
        "The signal bar must come after the series; the entry is a market order at the next open after that close (the video's market execution; the order-block retest is not coded).",
        "The stop is the series' extreme itself (its lowest low for a buy, highest high for a sell: the wick, no buffer, as the video's examples show 'at the wick or at the body'); if the signal close is not beyond it there is no trade.",
        "The target is 2R (stated).",
        "One trade per window and one window a day (not stated otherwise); the 'aggressive' CISD before the window, the continuation block and the swing, fair value gap and order block contexts are not coded.",
        "New York time follows daylight saving through the package's New York clock (the video's times are New York for gold).",
    ]))
