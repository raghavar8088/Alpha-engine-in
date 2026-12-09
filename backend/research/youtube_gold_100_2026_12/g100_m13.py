"""YouTube 100 (gold), 6 Dec 2026 - scalping / intraday strategies YS-12, YS-13, YI-06, YI-07. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows),
the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (I, TICK, T, XExits, sig, _cached, _daily, _swings, _pivot_lists, _nearest_beyond, _bb, _same)
from yt_engine import Limits

RECORDS = []


def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, lo_val): the last 2-bar-fractal pivot high / low confirmed by each bar (a short: mirrored)."""
    hv, hi, lv, li, _, _ = _swings(b, cache, ("g100m13", tag), n)
    return (hv, lv) if s > 0 else (-lv, -hv)


# === YS-12  Trading Journal: 5-minute Heikin Ashi pullback in the EMA 200 trend, Parabolic SAR stop, 2R
#     (video kfOOr5oQkBk, strategy 0) ==================================================================================

def ys12(m, B, p, cache):
    b = B[5]
    ho, hh, hl, hc = _cached(cache, ("g100_ys12_ha", 5), lambda: I.ha_ohlc(b))
    sar, tr = _cached(cache, ("g100_ys12_sar", 5), lambda: I.psar(b, p["sar_step"], p["sar_max"]))
    ema = _cached(cache, ("g100_ys12_ema", 5, p["ema"]), lambda: I.ema(b.c, p["ema"]))
    col = hc - ho
    lo_body, hi_body = np.minimum(ho, hc), np.maximum(ho, hc)
    out = []
    for j in range(max(p["ema"], 5), len(b.c)):
        if not (np.isfinite(sar[j]) and np.isfinite(ema[j])):
            continue
        if not _same(b, j, j - 4):
            continue
        for s in (1, -1):
            if not (s * (b.c[j] - ema[j]) > 0 and tr[j] == s):
                continue
            if not (s * col[j] > 0 and s * col[j - 1] > 0 and s * col[j - 2] < 0 and s * col[j - 3] < 0
                    and s * col[j - 4] < 0):
                continue
            if s > 0 and not hl[j] >= lo_body[j] - 1e-9:        # no lower shadow
                continue
            if s < 0 and not hh[j] <= hi_body[j] + 1e-9:        # no upper shadow
                continue
            stop = float(sar[j]) - s * p["buffer_usd"]
            if not (b.c[j] - stop) * s > 0:
                continue
            out.append(sig(b, j, s, stop, "YS12_" + ("LONG" if s > 0 else "SHORT")))
    return sorted(out, key=lambda x: (x.k, x.side))


def ys12_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-12", name="Gold 5-minute Heikin Ashi pullback in the EMA 200 trend: 3+ counter candles, then the second trend-colour "
    "candle with no shadow on the stop side and the SAR on the stop side; stop just beyond the SAR, 2R",
    fn=ys12, ex=ys12_x, tfs=(5,), limits=Limits(99, False, False), chan="Trading Journal", video="kfOOr5oQkBk", strategy=0,
    category="scalping", params={"ema": 200, "sar_step": 0.02, "sar_max": 0.2, "buffer_usd": 0.15, "rr": 2.0},
    assume=[
        "Parabolic SAR settings are not stated: the standard 0.02 step and 0.2 maximum are used, on the real (not Heikin Ashi) candles; 'SAR on the stop side' means the SAR trend is the trade's direction (dots below price for a long).",
        "The EMA 200 and 'price above / below' use the real 5-minute closes; the pullback, shadow and colour tests use Heikin Ashi candles (the video's chart), with the HA series running from the start of the data.",
        "Pattern: at least three counter-trend HA candles in a row, then two trend-colour HA candles in a row; the entry is the close of the second one (the video's 'second green candle', tagged inferred), which must have no shadow on the stop side. Counting three before the first reversal candle also serves the short side (the video says 'a couple' there; the long's 'at least three' is used for both).",
        "Fills are at real prices: the order is the next minute's open after the signal candle closes (the video does not discuss it).",
        "The '1 or 2 pips beyond the SAR' stop buffer is 1.5 pips with gold's pip = 0.10 dollars, i.e. $0.15, on the SAR value of the signal candle.",
        "No session, trade limit or breakeven is stated: one position at a time, no daily cap; a trade is held to its stop, 2R target or the end of the gold day.",
    ]))


# === YS-13  EMZZTRADEs: 5-minute London kill zone, Asian range sweep, structure shift with displacement, FVG entry,
#     stop past the FVG's first candle, 1:3 (video AD0S7OpJuhM, strategy 0) =========================================

def ys13(m, B, p, cache):
    b = B[5]
    n = p["swing_n"]
    ny = b.ny0
    out = []
    for s in (1, -1):               # signed long = the Asian LOW swept, buy the shift up
        O, H, L, C = _S(b, s)
        hv, lv = _SW(b, cache, 5, n, s)
        body = C - O
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            idx_as = [j for j in range(a, z) if ny[j] >= p["asia_from_ny"] or ny[j] < p["asia_to_ny"]]
            if len(idx_as) < 6 or ny[idx_as[0]] != p["asia_from_ny"]:
                continue                                              # the range must start at its own open
            idx = [j for j in range(a, z) if p["from_ny"] <= ny[j] < p["to_ny"]]
            if len(idx) < 4:
                continue
            last = idx[-1]
            ah = float(np.max(b.h[idx_as]))
            al = float(np.min(b.l[idx_as]))
            low_lvl = al if s > 0 else -ah                            # signed: the Asian extreme swept (below)
            hi_lvl = ah if s > 0 else -al                             # (signed) the other side
            # the side swept FIRST decides the day's side: a bar touching both sides first skips the day
            first = 0
            for j in idx:
                up, dn = b.h[j] > ah, b.l[j] < al
                if up and dn:
                    first = 2
                    break
                if up or dn:
                    first = -1 if up else 1                           # high swept -> short, low swept -> long
                    break
            if first != s:
                continue
            sw = -1
            for j in idx:
                if L[j] < low_lvl:
                    sw = j
                    continue
                if sw < 0 or not np.isfinite(hv[sw]):
                    continue
                if not (C[j] > hv[sw] and C[j] > O[j]):
                    continue                                          # structure shift (signed)
                prior = body[max(a, j - p["disp_lookback_bars"]):j]
                if len(prior) < 5 or body[j] <= np.mean(np.abs(prior)):
                    continue                                          # displacement
                k = -1
                for t in range(j, sw, -1):
                    if t - 1 >= sw and t - 2 >= a and L[t] > H[t - 2]:
                        k = t
                        break
                if k < 0:
                    continue
                entry = (float(L[k]) + float(H[k - 2])) / 2.0
                stop = float(L[k - 2]) - TICK
                if not entry > stop:
                    sw = -1
                    continue
                out.append(sig(b, j, s, s * stop, "YS13_" + ("LONG" if s > 0 else "SHORT"),
                               entry_limit=s * entry, expire_k=int(b.i1[last]), info={"gap_bar": int(k)}))
                sw = -1
    return sorted(out, key=lambda x: (x.k, x.side))


def ys13_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-13", name="Gold 5-minute London kill zone: one side of the Asian range swept first, structure shift with displacement the "
    "other way, limit into the fair value gap's midpoint, stop past the gap's first candle, 1:3 (smart-money method on 5-minute entries)",
    fn=ys13, ex=ys13_x, tfs=(5,), limits=Limits(99, False, False), chan="EMZZTRADEs", video="AD0S7OpJuhM", strategy=0,
    category="scalping", params={"from_ny": T(2, 0), "to_ny": T(6, 0), "asia_from_ny": T(19, 0), "asia_to_ny": T(2, 0),
                                 "rr": 3.0, "swing_n": 2, "disp_lookback_bars": 14},
    assume=[
        "Time zone: '7 to 11' is read as London local time, the usual London kill zone clock, which is 02:00-06:00 New York (the one-hour difference in the few weeks when the clocks differ is ignored).",
        "The Asian range is 19:00 to 02:00 New York, ending where the kill zone begins so it is complete before any trade (the usual 19:00-03:00 would overlap the zone); a day without its 19:00 start bar is skipped.",
        "A sweep is a 5-minute bar whose wick trades beyond the Asian high or low inside the kill zone; the side swept first decides the day's direction (high swept: short, low swept: long); a single bar sweeping both sides first skips the day (the video does not say).",
        "The structure shift is the first close beyond the last 2-bar-fractal swing confirmed when the latest sweeping bar printed, on a candle in the trade direction, later in the zone; displacement is a shifting candle whose body exceeds the average body of the previous 14 candles (neither is defined in the video).",
        "The fair value gap is the latest standard three-candle gap whose middle candle is the sweep bar or later and which is complete by the shifting candle; entry is a limit at its midpoint (the video's example enters 'throughout 50%'), resting to the end of the kill zone ('do not enter after this time').",
        "Stop one tick beyond the gap's first candle (the video shows it for a short; the long is its mirror); target is exactly 1:3 ('at least 1:3'); one trade per sweep, no daily cap (none stated).",
    ]))


# === YI-06  FxScouts: Bollinger (30, 2) + RSI 14 extreme with divergence; entry on the middle-line and RSI 50 close,
#     stop at the recent swing, target the opposite band, 1-hour (video --jF8fTYN5o, strategy 0) =====================

def yi06(m, B, p, cache):
    b = B[60]
    mid, up, dn = _bb(b, cache, ("g100_yi06", 60), p["bb_n"], p["bb_k"])
    rsi = _cached(cache, ("g100_yi06_rsi", 60, p["rsi_n"]), lambda: I.rsi(b.c, p["rsi_n"]))
    bull, bear = _cached(cache, ("g100_yi06_div", 60, p["rsi_n"]),
                         lambda: I.rsi_divergences(b, p["rsi_n"], p["div_left"], p["div_right"]))
    right = p["div_right"]
    out = []
    for s in (1, -1):
        piv = bull if s > 0 else bear
        pk = np.array([q[0] for q in piv], int)           # pivot bars; each is known at bar pivot + right
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            e = -1                                        # latest extreme bar of the day (close outside the band, RSI beyond)
            for j in range(a, z):
                if not (np.isfinite(mid[j]) and np.isfinite(rsi[j])):
                    continue
                if s > 0 and b.c[j] < dn[j] and rsi[j] < p["rsi_lo"]:
                    e = j
                elif s < 0 and b.c[j] > up[j] and rsi[j] > p["rsi_hi"]:
                    e = j
                if e < 0:
                    continue
                ok_now = (s * (b.c[j] - mid[j]) > 0 and s * (rsi[j] - 50.0) > 0)
                if not ok_now or j == e:
                    continue
                # divergence confirmed by now with its pivot near or after the extreme
                if not len(pk) or not np.any((pk >= e - right) & (pk <= j - right)):
                    continue
                pv = int(pk[(pk >= e - right) & (pk <= j - right)][0])
                st = min(e, pv)
                stop = (float(np.min(b.l[st:j + 1])) - TICK) if s > 0 else (float(np.max(b.h[st:j + 1])) + TICK)
                tgt = float(up[j]) if s > 0 else float(dn[j])
                if not ((b.c[j] - stop) * s > 0 and (tgt - b.c[j]) * s > 0):
                    continue
                out.append(sig(b, j, s, stop, "YI06_" + ("LONG" if s > 0 else "SHORT"), target_px=tgt))
                e = -1                                    # one entry per extreme
    return sorted(out, key=lambda x: (x.k, x.side))


def yi06_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YI-06", name="Gold 1-hour Bollinger (30, 2) + RSI 14 extreme with divergence: in after a close back across the middle line "
    "and RSI 50; stop beyond the swing, target the opposite band",
    fn=yi06, ex=yi06_x, tfs=(60,), limits=Limits(99, False, False), chan="FxScouts", video="--jF8fTYN5o", strategy=0,
    category="intraday", params={"bb_n": 30, "bb_k": 2.0, "rsi_n": 14, "rsi_lo": 30, "rsi_hi": 70, "div_left": 5, "div_right": 5},
    assume=[
        "The middle line is the 30-period SMA of the Bollinger Bands (the video says '50 SMA' but also that the bands' own 30 SMA is meant); standard deviation is the population one.",
        "The refined version (wait for the middle-line and RSI 50 close) is the entry, not the basic band-touch entry (the video calls it the refined one).",
        "Setup: a 1-hour close outside the band with RSI beyond 30 / 70 (the extreme); the setup lasts to the end of that gold day and a later extreme replaces it; the entry is the first close past the middle line with RSI past 50 after the extreme bar.",
        "Divergence is TradingView's regular RSI divergence (pivots with 5 bars left and right, RSI 14, pivots 5 to 60 bars apart), counted when its pivot lies within 5 bars before the extreme bar or after it, and is confirmed (5 bars after the pivot) by the entry bar; the video gives no method.",
        "Stop is one tick beyond the lowest low (highest high) from the divergence pivot or extreme bar, whichever is earlier, to the entry bar; the video gives no buffer or lookback.",
        "The opposite band is a moving target; the target is a fixed price, the opposite band's value at the entry bar. No session or trade limit is stated: one position at a time, no daily cap.",
    ]))


# === YI-07  Forex Trader USA: 15-minute gold sweep, body-close BOS, pullback into the FVG, confirmation close inside,
#     stop under the pullback low, nearest buy-side high, skip under 1:2 (video p3AYIx704WI, strategy 0) ================

def yi07(m, B, p, cache):
    b = B[15]
    n = p["swing_n"]
    hs, ls = _cached(cache, ("g100_yi07_piv", 15, p["target_swing_n"]), lambda: _pivot_lists(b, cache, ("g100m13", 15), p["target_swing_n"]))
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, lv = _SW(b, cache, 15, n, s)
        pts = hs if s > 0 else [(k, -v) for k, v in ls]       # signed liquidity above (buy-side highs; a short: sell-side lows)
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            sw = bos = -1
            lvl = zlo = zhi = np.nan
            for j in range(a + 1, z - 1):
                if bos < 0:
                    # a sweep: a poke beyond the last confirmed swing low that closes back inside
                    ref = lv[j - 1]
                    if np.isfinite(ref) and L[j] < ref and C[j] > ref:
                        sw, lvl = j, float(L[j])
                        continue
                    if sw < 0 or not np.isfinite(hv[sw]):
                        continue
                    if C[j] < lvl:
                        sw = -1                                  # a close beyond the sweep extreme: the idea is wrong
                        continue
                    if not (C[j] > hv[sw] and C[j] > O[j]):
                        continue                                 # body-close break of structure
                    k = -1
                    for t in range(j, sw, -1):
                        if t - 1 >= sw and t - 2 >= a and L[t] > H[t - 2]:
                            k = t
                            break
                    if k < 0:
                        continue                                 # no gap left by the push: no point of interest
                    bos, zlo, zhi = j, float(H[k - 2]), float(L[k])
                    continue
                # BOS done: wait for a bullish close back inside the zone
                if C[j] < lvl:
                    sw = bos = -1                                # a close beyond the sweep extreme: the idea is wrong
                    continue
                if not (C[j] > O[j] and zlo <= C[j] <= zhi):
                    continue
                top = bos + int(np.argmax(H[bos:j + 1]))
                stop = float(np.min(L[top:j + 1])) - TICK
                ent = float(C[j])
                tgt = _nearest_beyond(pts, j, ent, 1, 0.0)
                if not (ent > stop and np.isfinite(tgt)):
                    sw = bos = -1
                    continue
                if (tgt - ent) < p["min_rr"] * (ent - stop):
                    sw = bos = -1                                # ratio under 1:2: skip
                    continue
                out.append(sig(b, j, s, s * stop, "YI07_" + ("LONG" if s > 0 else "SHORT"), target_px=s * tgt))
                sw = bos = -1
    return sorted(out, key=lambda x: (x.k, x.side))


def yi07_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YI-07", name="Gold 15-minute sweep of a swing low, body-close BOS, pullback into the fair value gap, a bullish close inside "
    "it; stop under the pullback low, target the nearest swing high, skip under 1:2 (smart-money method on 15-minute entries)",
    fn=yi07, ex=yi07_x, tfs=(15,), limits=Limits(99, False, False), chan="Forex Trader USA", video="p3AYIx704WI", strategy=0,
    category="intraday", params={"min_rr": 2.0, "swing_n": 2, "target_swing_n": 5},
    assume=[
        "Shorts: the video walks through longs only; shorts are the exact mirror (a swing high swept, a body-close below the swing low, a bearish close inside the gap, stop over the pullback high, target the nearest swing low).",
        "The swept level is the last confirmed 2-bar-fractal swing low (swing high for a short) at the sweep bar; a sweep is a bar whose wick breaks it and closes back above it; the latest sweep counts and the setup lives only inside the gold day.",
        "BOS is the first body close, on a candle in the trade direction, beyond the swing high confirmed when the sweep happened; the gap is the latest standard three-candle gap whose middle candle is the sweep bar or later and which is complete by the BOS candle; no gap, no trade.",
        "'Strong bullish candle' has no numbers: any candle closing above its open counts, with its close inside the gap; the pullback low is the lowest low from the highest bar after the BOS up to the confirmation candle; the stop is one tick under it.",
        "'Nearest buy-side high' is the nearest confirmed swing high above the entry, a visible high of 5 bars each side (2-bar fractals are too small to be the video's liquidity highs, and the video gives no size) (the confirmation close; the order fills at the next open); a trade is skipped when no such high exists or the reward to it is under 2 times the risk; the target is that fixed price.",
        "A close beyond the sweep's extreme before entry cancels the setup (the video's invalidation); the break-even-after-new-structure advice (no rule given), the 1-hour / 4-hour bias check (advisory) and the news filter (needs a calendar) are left out.",
        "No trade limit is stated: one position at a time, no daily cap.",
    ]))
