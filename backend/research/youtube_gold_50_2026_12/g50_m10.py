"""YouTube 50 (gold), 5 Dec 2026 - mixed strategies XS-14, XI-10, XI-11, XP-04. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, _atr, _cached, _daily, bear_engulf, bull_engulf, green, lw, red, rng, sig, uw
from yt_engine import Limits

RECORDS = []


def _piv(b, cache, key, n):
    """Vectorised n-bar fractals (the same rule as yt_ind.fractals): pivot high / low flags per bar; a pivot at bar i
    is known only at bar i + n."""
    def calc():
        N = len(b.h)
        up = np.zeros(N, bool)
        dn = np.zeros(N, bool)
        if N > 2 * n + 1:
            c0 = slice(n, N - n)
            lmax = np.max([b.h[n - k:N - n - k] for k in range(1, n + 1)], axis=0)
            rmax = np.max([b.h[n + k:N - n + k] for k in range(1, n + 1)], axis=0)
            lmin = np.min([b.l[n - k:N - n - k] for k in range(1, n + 1)], axis=0)
            rmin = np.min([b.l[n + k:N - n + k] for k in range(1, n + 1)], axis=0)
            up[c0] = (b.h[c0] > lmax) & (b.h[c0] >= rmax)
            dn[c0] = (b.l[c0] < lmin) & (b.l[c0] <= rmin)
        return up, dn
    return _cached(cache, ("g50_m10_piv", key, n), calc)


def _next_ok(b, j) -> bool:
    """An order after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


# === XS-14  Dhan: 1-minute Bollinger (30, 2) close beyond the band + engulfing / 60% reversal bar + RSI (14) through
#     25 / 80, stop 2 ATR, target 4 ATR, 3 trades a day, 10:15-14:00 IST (video r4jFwxqAKrA, strategy 0) =============

def xs14(m, B, p, cache):
    b = B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    n = p["bb_n"]

    def bands():
        mid = I.sma(c, n)
        sd = np.full(N, np.nan)
        if N >= n:
            sd[n - 1:] = np.lib.stride_tricks.sliding_window_view(c, n).std(axis=1)
        return mid + p["bb_k"] * sd, mid - p["bb_k"] * sd
    upper, lower = _cached(cache, ("g50_xs14_bb", n, p["bb_k"]), bands)
    rsi = _cached(cache, ("g50_xs14_rsi", p["rsi_n"]), lambda: I.rsi(c, p["rsi_n"]))
    atr = _atr(b, cache, 1, p["atr_n"])
    with np.errstate(invalid="ignore"):
        below = c < lower
        above = c > upper
        prev = np.r_[np.nan, rsi[:-1]]
        x_dn = (rsi < p["rsi_lo"]) & (prev >= p["rsi_lo"])
        x_up = (rsi > p["rsi_hi"]) & (prev <= p["rsi_hi"])
    pc = np.r_[np.nan, c[:-1]]
    po = np.r_[np.nan, o[:-1]]
    ph = np.r_[np.nan, h[:-1]]
    pl = np.r_[np.nan, l[:-1]]
    pr = ph - pl
    with np.errstate(invalid="ignore"):
        grn, rd = c > o, c < o
        pgrn, prd = pc > po, pc < po
        bull = grn & prd & (((o <= pc) & (c >= po)) | (c >= pl + p["rev_pct"] * pr))
        bear = rd & pgrn & (((o >= pc) & (c <= po)) | (c <= ph - p["rev_pct"] * pr))
    ist = np.asarray(b.ist0, np.int64)
    inwin = (ist >= p["from_ist"]) & (ist < p["to_ist"])
    day = np.asarray(b.day)
    cs_dn = np.cumsum(x_dn)
    cs_up = np.cumsum(x_up)
    cand = []
    for side, rev, band, cs in ((1, bull, below, cs_dn), (-1, bear, above, cs_up)):
        okL = []
        for L in range(1, p["wait"] + 1):
            k = np.arange(N) - L
            kk = np.clip(k, 0, N - 1)
            cross_any = (cs - np.where(k >= 1, cs[np.clip(k - 1, 0, N - 1)], 0)) > 0
            okL.append((k >= 0) & band[kk] & (day[kk] == day) & cross_any)
        anyok = rev & inwin & np.any(okL, axis=0)
        for r in np.flatnonzero(anyok):
            cand.append((int(r), side, [int(r) - L for L in range(1, p["wait"] + 1) if okL[L - 1][r]]))
    cand.sort()
    out = []
    last = {1: -1, -1: -1}
    for r, side, ks in cand:
        if not (np.isfinite(atr[r]) and atr[r] > 0) or not _next_ok(b, r):
            continue
        if max(ks) <= last[side]:                       # the same band close already gave a signal
            continue
        last[side] = r
        dist = p["stop_atr"] * float(atr[r])
        out.append(sig(b, r, side, float(c[r]) - side * dist, "XS14_" + ("LONG" if side > 0 else "SHORT"),
                       info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs14_x(m, B, p, cache):
    return XExits(target_r=p["tgt_atr"] / p["stop_atr"])


RECORDS.append(dict(
    sid="XS-14", name="Gold 1-minute Bollinger (30, 2) close beyond the band, then an engulfing or 60% reversal bar "
    "with RSI (14) crossing 25 / 80, against the move; stop 2 ATR, target 4 ATR, 3 trades a day from 10:15 to 14:00 IST",
    fn=xs14, ex=xs14_x, tfs=(1,), limits=Limits(3, False, False), chan="Dhan", video="r4jFwxqAKrA", strategy=0,
    category="scalping",
    params={"bb_n": 30, "bb_k": 2.0, "rsi_n": 14, "rsi_lo": 25, "rsi_hi": 80, "atr_n": 14, "stop_atr": 2.0,
            "tgt_atr": 4.0, "rev_pct": 0.6, "wait": 3, "from_ist": T(10, 15), "to_ist": T(14, 0)},
    assume=[
        "The captions' '280R' and '480R' are read as 2 ATR and 4 ATR: the video says the stop is a multiple of ATR, 'about 26' on its Sensex chart, and the target double it ('1:2').",
        "ATR length is 14 (the video says the default settings stay), measured at the reversal bar's close; the stop and target are measured from the actual entry fill, which is the next minute's open.",
        "The video's window 10:15 to 14:00 IST (set for Sensex hours) is kept as the same IST clock on gold: the reversal bar must start at or after 10:15 and end by 14:00 IST; the Indian clock has no daylight saving, so IST minutes are used.",
        "The reversal bar must come within 3 bars after the band-close bar (the video advises 2 to 3 bars); the band-close bar is the first bar of the same gold day that closes beyond the band, and each band close gives at most one signal.",
        "The reversal bar is a bar of the trade's colour that either engulfs the previous bar's body or closes at least 60% up (down) the previous opposite-coloured bar's high-low range, which is how the video's '60% of the red bar' is read.",
        "RSI 'crossing below 25' (above 80) is a close that moves from at or above 25 to below it (from at or below 80 to above it); the cross may fall on any bar from the band-close bar to the reversal bar, since the video does not say which.",
        "Entries are at the market on the next minute's open after the reversal bar closes; the video's optional extension of the target and the half exit are not coded (its backtest uses 1:2), and it sets no stop-after-loss rule beyond the 3 trades a day.",
    ]))


# === XI-10  Hitesh Thakran Unfiltered: smart-money sweep of the previous day's high (low), 1-hour close back inside,
#     stop just beyond the sweep, target the previous day's low (high) (video lSTHNrl-ZoM, strategy 0) =================

def xi10(m, B, p, cache):
    b = B[60]
    D = _daily(m, cache)
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(1, len(D.c)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 2:
            continue
        pdh, pdl = float(D.h[d - 1]), float(D.l[d - 1])
        ext_lo = ext_hi = np.nan
        for j in range(a, z - 1):                        # z - 1: an order needs a next row on the same day
            if l[j] < pdl:
                ext_lo = l[j] if not np.isfinite(ext_lo) else min(ext_lo, l[j])
            else:
                ext_lo = np.nan
            if h[j] > pdh:
                ext_hi = h[j] if not np.isfinite(ext_hi) else max(ext_hi, h[j])
            else:
                ext_hi = np.nan
            # a sweep below the previous low, the bar closes back above it (the bar itself, or the first close back
            # after bars that closed below), in the colour of the trade
            if np.isfinite(ext_lo) and c[j] > pdl and c[j] > o[j] and (j == a or c[j - 1] <= pdl or l[j] < pdl):
                if pdh > c[j]:
                    out.append(sig(b, j, 1, float(ext_lo) - p["buffer_ticks"] * TICK, "XI10_LONG", target_px=pdh,
                                   info={"level": pdl}))
                ext_lo = np.nan
            elif np.isfinite(ext_hi) and c[j] < pdh and c[j] < o[j] and (j == a or c[j - 1] >= pdh or h[j] > pdh):
                if pdl < c[j]:
                    out.append(sig(b, j, -1, float(ext_hi) + p["buffer_ticks"] * TICK, "XI10_SHORT", target_px=pdl,
                                   info={"level": pdh}))
                ext_hi = np.nan
    return sorted(out, key=lambda s: (s.k, s.side))


def xi10_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XI-10", name="Gold smart-money liquidity sweep of the previous day's high (low) on 1-hour closes: a 1-hour "
    "close back inside, stop just beyond the sweep, target the previous day's low (high)",
    fn=xi10, ex=xi10_x, tfs=(60,), limits=Limits(99, False, False), chan="Hitesh Thakran Unfiltered",
    video="lSTHNrl-ZoM", strategy=0, category="intraday", params={"buffer_ticks": 1},
    assume=[
        "The previous day is the previous gold day (17:00 to 17:00 New York), the daily candle the video marks; on day d its high and low are day d-1's.",
        "A sweep is a 1-hour bar trading beyond the previous day's high (low); the entry bar is the first 1-hour bar that closes back inside (the sweeping bar itself if it does, else the first close back after bars that closed outside).",
        "'A good red (green) candle' is read as a closing bar of the trade's colour (close below open for a sell, above for a buy); the video gives no size, and the extra confirming green candle of its live buy example is not required.",
        "The entry is a market order on the next minute after the 1-hour closing bar, filled at its open; the sweep must come on the same gold day as the entry bar.",
        "The stop sits one tick beyond the extreme of the sweep (the highest high or lowest low of the run of 1-hour bars that traded beyond the level, up to the entry bar), since the video's 'a little beyond' has no number; its 'adjust if wider' is not coded.",
        "The target is the previous day's opposite extreme as a fixed price; a setup whose entry close is already beyond that target is skipped. The video's optional trail and half-off are not coded.",
        "The video sets no daily limit, no session and no weekday rule beyond skipping Sunday, so there is no cap on trades (one position at a time) and no Sunday filter beyond gold's own week (the desk has no weekend minutes).",
    ]))


# === XI-11  The Forex Geek: gold RSI regular divergence + candlestick confirmation, stop beyond the recent high / low,
#     target the previous swing point (video gcISbgnD0lo, strategy 0) =================================================

def _pin(b, j, side, wick_mult, wick_frac) -> bool:
    """A pin bar: a long lower (upper) wick for a buy (sell)."""
    r = rng(b, j)
    if not r > 0:
        return False
    w = lw(b, j) if side > 0 else uw(b, j)
    return w >= wick_mult * max(abs(float(b.c[j] - b.o[j])), 1e-12) and w >= wick_frac * r


def xi11(m, B, p, cache):
    b = B[60]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    n = p["swing_n"]
    rsi = _cached(cache, ("g50_xi11_rsi", p["rsi_n"]), lambda: I.rsi(c, p["rsi_n"]))
    ph, pl = _piv(b, cache, 60, n)
    hi_idx, lo_idx = np.flatnonzero(ph), np.flatnonzero(pl)
    out = []
    for side, idx, other in ((-1, hi_idx, lo_idx), (1, lo_idx, hi_idx)):
        ext = h if side < 0 else l
        for k in range(1, len(idx)):
            q, qp = int(idx[k]), int(idx[k - 1])
            if q - qp > p["max_gap"] or not (np.isfinite(rsi[q]) and np.isfinite(rsi[qp])):
                continue
            new_ext = (ext[q] > ext[qp]) if side < 0 else (ext[q] < ext[qp])
            rsi_div = (rsi[q] < rsi[qp]) if side < 0 else (rsi[q] > rsi[qp])
            if not (new_ext and rsi_div):
                continue
            for j in range(q + n, min(q + n + p["confirm"], N - 1) + 1):
                if b.day[j] != b.day[q] or not _next_ok(b, j):
                    break
                if (side < 0 and h[q + 1:j + 1].max() > h[q]) or (side > 0 and l[q + 1:j + 1].min() < l[q]):
                    break                                        # price went beyond the divergence extreme
                eng = bear_engulf(b, j) if side < 0 else bull_engulf(b, j)
                if not (eng or _pin(b, j, side, p["pin_mult"], p["pin_frac"])):
                    continue
                # the target: the nearest earlier confirmed swing point beyond the entry close
                tgt = np.nan
                pos = int(np.searchsorted(other + n, j, "right")) - 1       # last pivot of the other kind known by j
                for t_i in range(pos, max(-1, pos - 60), -1):
                    v = float(l[other[t_i]] if side < 0 else h[other[t_i]])
                    if (v - c[j]) * side > 0:
                        tgt = v
                        break
                if not np.isfinite(tgt):
                    break
                stop = float(ext[q]) + (TICK if side < 0 else -TICK)
                out.append(sig(b, j, side, stop, "XI11_" + ("SHORT" if side < 0 else "LONG"), target_px=tgt,
                               info={"div_bar": q}))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def xi11_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XI-11", name="Gold 1-hour RSI (14) regular divergence (new high / low, RSI lower high / higher low) with an "
    "engulfing or pin-bar confirmation; stop just beyond the divergence high / low, target the previous swing point",
    fn=xi11, ex=xi11_x, tfs=(60,), limits=Limits(99, False, False), chan="The Forex Geek", video="gcISbgnD0lo",
    strategy=0, category="intraday",
    params={"rsi_n": 14, "swing_n": 2, "max_gap": 40, "confirm": 3, "pin_mult": 2.0, "pin_frac": 0.5},
    assume=[
        "The timeframe is 1 hour, the one its gold examples are drawn on (the video also names 15 minutes, 4 hours and daily).",
        "RSI length is 14, the first of the two lengths the video offers (14 or 21).",
        "Price highs and lows are 2-bar fractals on the 1-hour chart (a pivot is used only 2 bars after it), compared with the one before; a divergence is price's new pivot beyond the previous pivot while RSI at that pivot is lower (higher) at all, with the two pivots at most 40 bars apart.",
        "Confirmation is a bearish (bullish) engulfing bar or a pin bar (the wick on the trade's side at least twice the body and at least half the bar's range, the video names the pin bar for buys and 'any other pattern' for sells, so it is mirrored), on one of the 3 bars from the pivot's confirmation, while price has not gone beyond the divergence extreme.",
        "The stop is one tick beyond the divergence high (low), which is the recent high (low) of the video, since it gives no buffer.",
        "The target is the previous swing point: the nearest earlier confirmed pivot low (high), by time, lying beyond the entry bar's close; a setup with none is skipped. The measured-move and trail options are not coded, and no trend filter or fixed R is added.",
        "The entry is a market order at the next minute's open after the confirming bar closes; the video states no daily limit or session, so trades are not capped (one position at a time), and the supply / demand, Fibonacci and structure confluence it advises is not coded.",
    ]))


# === XP-04  Stock Menthol: 1-minute three-drive stop hunt at support, buy the break of the earlier high, stop at the
#     support, target the previous high (video G5od4o3E9jU, strategy 0) =============================================

def xp04(m, B, p, cache):
    b = B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    n = p["swing_n"]
    ph, pl = _piv(b, cache, 1, n)
    atr = _atr(b, cache, 1, p["atr_n"])
    hi_idx, lo_idx = np.flatnonzero(ph), np.flatnonzero(pl)
    day = b.day
    out = []
    used_s = set()
    for ti in range(1, len(lo_idx)):
        t = int(lo_idx[ti])
        if not (np.isfinite(atr[t]) and atr[t] > 0):
            continue
        tol = p["tol_atr"] * float(atr[t])
        s = -1
        for si in range(ti - 1, max(-1, ti - 40), -1):
            sx = int(lo_idx[si])
            if t - sx > p["max_gap"] or day[sx] != day[t]:
                break
            S = float(l[sx])
            if not (S <= l[t] <= S + tol):
                continue
            if l[sx:t + 1].min() < S:
                continue
            if int(np.searchsorted(hi_idx, t)) - int(np.searchsorted(hi_idx, sx, "right")) <= 0:
                continue                                         # no rise from the support between the two touches
            s = sx
            break
        if s < 0 or s in used_s:
            continue
        S = float(l[s])
        # drive 2: a bullish bar at the touch (the pivot bar or the bar after it)
        if not (green(b, t) or (t + 1 < N and green(b, t + 1))):
            continue
        # drive 3: the stop hunt, a bar trading below the support within `wait` bars after the touch is known
        a0 = t + n + 1
        z0 = min(a0 + p["wait"], N)
        if a0 >= N or day[min(a0, N - 1)] != day[t]:
            continue
        seg = l[a0:z0] < S
        if not seg.any():
            continue
        k = a0 + int(np.argmax(seg))
        if day[k] != day[t]:
            continue
        H = float(h[t:k].max())                                   # the high the stop hunt was pushed down from
        z1 = min(k + p["brk"] + 1, N)
        br = c[k:z1] > H
        if not br.any():
            continue
        j = k + int(np.argmax(br))
        if day[j] != day[t] or not _next_ok(b, j):
            continue
        # the target: the nearest earlier confirmed swing high above the entry close
        pos = int(np.searchsorted(hi_idx + n, j, "right")) - 1
        tgt = np.nan
        for q in range(pos, max(-1, pos - 60), -1):
            v = float(h[hi_idx[q]])
            if v > c[j]:
                tgt = v
                break
        if not np.isfinite(tgt):
            continue
        used_s.add(s)
        out.append(sig(b, j, 1, S, "XP04_LONG", target_px=tgt, info={"support": S, "high": H}))
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def xp04_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XP-04", name="Gold 1-minute three-drive stop hunt at support: price sweeps below the support after a second "
    "bullish touch, then closes above the high it was pushed down from; stop at the support, target the previous high",
    fn=xp04, ex=xp04_x, tfs=(1,), limits=Limits(99, False, False), chan="Stock Menthol", video="G5od4o3E9jU",
    strategy=0, category="price_action",
    params={"swing_n": 5, "atr_n": 14, "tol_atr": 0.5, "max_gap": 120, "wait": 60, "brk": 30},
    assume=[
        "Support (drive 1) is a confirmed 1-minute swing low (the lowest of 5 bars each side, used 5 bars later) that price later returns to; the video draws it by eye.",
        "Drive 2 is a later swing low on the same gold day within 120 bars, at or above the support but no more than 0.5 ATR (14) above it, with a rise from the support between the two touches and no trade below the support in between, and a bullish bar (close above open) at the touch or the bar after it.",
        "Drive 3, the stop hunt, is the first bar to trade below the support within 60 bars after the second touch is confirmed; the 'previous high' it starts from is the highest high from the second touch to the bar before that sweep.",
        "The entry is the first 1-minute close above that high within 30 bars of the sweep, a market order at the next minute's open; each support gives at most one trade.",
        "The stop is exactly at the support level (no buffer, as the video says); the target is the previous high, read as the nearest earlier confirmed swing high above the entry close (a setup with none is skipped), the first of its two target options.",
        "Long only: the video walks through the support side alone and says only that the mirror at resistance is implied, so no sells are coded; the fair value gap variant is not coded as its entry and stop are not clearly stated.",
        "The video sets no session or daily limit (it sees the pattern 2 to 3 times a day), so trades are not capped (one position at a time) and any time of the gold day counts.",
    ]))
