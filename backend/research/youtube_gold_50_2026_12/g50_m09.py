"""YouTube 50 (gold), 4 Dec 2026 - scalping / intraday strategies XS-13, XI-09. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, _cached, _daily, _swings, _tgt, sig
from yt_engine import Limits  # noqa: F401  (same import path as the other modules)

RECORDS = []


def _ok_next(b, j) -> bool:
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


# === XS-13  Trader Ralf: liquidity sweep (Asia in London, London in New York, or the previous day), 1-minute change of
#     character, retrace into a fair value gap with a rejection candle, stop beyond the sweep, target the next liquidity
#     (video wUc_ue9FzBY, strategy 0) ===============================================================================

def xs13(m, B, p, cache):
    b = B[1]
    o, h, l, c = b.o, b.h, b.l, b.c
    D = _daily(m, cache)
    hv1, _, lv1, _ = _swings(b, cache, "xs13", p["swing_n"])[:4]
    utc = ((np.asarray(b.t0, np.int64) % 86400) // 60).astype(np.int64)
    ny0 = np.asarray(b.ny0, np.int64)
    windows = [(p["lon_from"], p["lon_to"], "lon"), (p["ny_from"], p["ny_to"], "ny")]
    # the chart for each side, built once (the long side is the short side of the mirrored chart); rebuilding the
    # mirrored arrays inside the day loop gave the same values at a whole-array copy per day and window
    sides = {-1: (h, l, o, c, lv1), 1: (-l, -h, -o, -c, -hv1)}
    out = []
    for d in range(1, len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 30:
            continue
        sl = slice(a, z)
        asia = (ny0[sl] >= p["asia_from"]) | (ny0[sl] < p["asia_to"])
        lon = (utc[sl] >= p["lon_from"]) & (utc[sl] < p["lon_to"])
        a_hi = float(h[sl][asia].max()) if asia.any() else np.nan
        a_lo = float(l[sl][asia].min()) if asia.any() else np.nan
        l_hi = float(h[sl][lon].max()) if lon.any() else np.nan
        l_lo = float(l[sl][lon].min()) if lon.any() else np.nan
        p_hi, p_lo = float(D.h[d - 1]), float(D.l[d - 1])
        for w_from, w_to, w in windows:
            win = [j for j in range(a, z) if w_from <= utc[j] < w_to and (w == "lon" and ny0[j] >= p["asia_to"] or w == "ny")]
            if not win:
                continue
            for side in (-1, 1):                                   # -1: a high is swept (short); +1: a low (long)
                k = 1.0 if side < 0 else -1.0                     # mirrored space: every setup is a short
                H, L, O, C, SV = sides[side]                      # SV: the last swing low of the mirrored chart
                if w == "lon":
                    lv_sw = [a_hi, p_hi] if side < 0 else [a_lo, p_lo]
                else:
                    lv_sw = [l_hi, p_hi] if side < 0 else [l_lo, p_lo]
                lv_sw = [k * v for v in lv_sw if np.isfinite(v)]
                lv_tg = [a_lo, l_lo, p_lo] if side < 0 else [a_hi, l_hi, p_hi]
                events = []
                for i in win:
                    for v in list(lv_sw):
                        if H[i] > v:
                            lv_sw.remove(v)
                            events.append(i)
                for s in sorted(set(events)):
                    sv = SV[s]
                    if not np.isfinite(sv):
                        continue
                    ext, ext_i, st, gap = H[s], s, 0, None
                    for j in win:
                        if j <= s:
                            continue
                        if not _ok_next(b, j) or utc[j] + 1 >= w_to:
                            break
                        if st == 0:
                            if H[j] > ext:
                                ext, ext_i = H[j], j
                            if C[j] < sv:                          # change of character: a close under the swing low
                                g = [i for i in range(ext_i + 2, j + 1) if H[i] < L[i - 2]]
                                if not g:
                                    break
                                gap = (float(H[g[-1]]), float(L[g[-1] - 2]))   # the latest gap of the reversal leg
                                st = 1
                            continue
                        if C[j] > gap[1]:                          # closed through the gap: it failed
                            break
                        if H[j] >= gap[0]:
                            bd = abs(C[j] - O[j])
                            engulf = C[j] < O[j] and C[j - 1] > O[j - 1] and O[j] >= C[j - 1] and C[j] <= O[j - 1]
                            hammer = (H[j] - max(O[j], C[j])) >= p["hammer_wick"] * max(bd, TICK) and C[j] <= (H[j] + L[j]) / 2
                            if (engulf or hammer) and C[j] <= gap[1]:
                                stop = float(k * (ext + TICK))
                                if (c[j] - stop) * side > 0:
                                    cand = [v for v in lv_tg if np.isfinite(v) and (v < c[j] if side < 0 else v > c[j])
                                            and not (w == "lon" and v in (l_hi, l_lo))]
                                    if w == "lon":
                                        cand = [v for v in cand if v in (a_lo, a_hi, p_lo, p_hi)]
                                    lvl = (max(cand) if side < 0 else min(cand)) if cand else np.nan
                                    tp = _tgt(side, float(c[j]), stop, lvl, p["min_r"], p["default_r"])
                                    if tp is not None:
                                        out.append(sig(b, j, side, stop, "XS13_" + ("LONG" if side > 0 else "SHORT"),
                                                       target_px=tp))
                                break
    return sorted(out, key=lambda s: (s.k, s.side))


def xs13_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="XS-13", name="Gold smart-money method on 1-minute entries: Asia/London/previous-day liquidity swept, 1-minute change of "
    "character, retrace into the fair value gap with a rejection candle; stop beyond the sweep, target the next liquidity",
    fn=xs13, ex=xs13_x, tfs=(1,), limits=Limits(99, False, False), chan="Trader Ralf", video="wUc_ue9FzBY", strategy=0,
    category="scalping",
    params={"lon_from": 7 * 60, "lon_to": 11 * 60, "ny_from": 13 * 60 + 30, "ny_to": 17 * 60, "asia_from": T(19, 0),
            "asia_to": T(3, 0), "swing_n": 2, "hammer_wick": 2.0, "min_r": 1.0, "default_r": 2.0},
    assume=[
        "Session times are GMT as the video states: London 07:00-11:00, New York 13:30-17:00 (the video's 'about 5-6 pm' is coded as 17:00); the sweep and the entry must both fall in the same window.",
        "Liquidity: Asia (19:00-03:00 New York) high/low in London, London (07:00-11:00 GMT) high/low in New York, and the previous gold day's high/low in both; the 1-hour and 4-hour highs/lows are not coded (the video leaves the choice among them to judgement); in London a sweep counts only from 03:00 New York so the Asia range is complete.",
        "A sweep is a 1-minute bar whose wick trades beyond the level (a level is swept once); price that carries on as a breakout simply never produces the change of character.",
        "Change of character is the first 1-minute close beyond the last 1-minute swing (2-bar fractal) low (high for longs) known at the sweep bar, any number of bars after the sweep until the window ends.",
        "The continuation zone is the fair value gap (the first of the two zones stated; the order block is not coded): the latest three-candle gap formed in the reversal leg from the sweep extreme to the change of character; no gap, no trade; a close through the gap kills it.",
        "The rejection candle is a 1-minute bar that trades into the gap and closes back within or beyond its near edge as an engulfing candle (body engulfing the previous body) or a hammer (wick at least 2 times the body, close in the lower half; mirrored for longs); the 'big volume candle' is not coded (size not defined).",
        "Entry is a market order at the next open after the rejection candle closes; the stop is one tick beyond the sweep extreme (the highest high from the sweep to the entry for a short).",
        "The next major liquidity is the nearest of the Asia, London and previous-day lows (highs for longs) beyond the entry that is at least 1R away, else 2R (the video states no minimum); target is a fixed price.",
        "No trade cap is stated: one position at a time, no daily limit (Limits(99)); one signal per sweep; the book is flat by 16:55 New York.",
    ]))


# === XI-09  BKTraders (Boris Schlossberg): 15-minute close beyond the EMA 20 with a MACD turn within 5 bars, swing
#     stop, out on a close back through the EMA (video jmPCL3l08ss, strategy 0) ======================================

def xi09(m, B, p, cache):
    b = B[15]
    c = b.c
    N = len(c)
    ema = _cached(cache, ("g50_xi09_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    _, _, hist = _cached(cache, ("g50_xi09_macd",), lambda: I.macd(c, 12, 26, 9))
    hv, _, lv, _ = _swings(b, cache, "xi09", p["swing_n"])[:4]
    out = []
    for side in (1, -1):
        turn = np.zeros(N, bool)                                  # the MACD turned to this side on bar j
        turn[1:] = (hist[1:] * side > 0) & (hist[:-1] * side <= 0)
        last = np.maximum.accumulate(np.where(turn, np.arange(N), -10 ** 9))
        ok = np.isfinite(ema) & np.isfinite(hist) & ((c - ema) * side > 0) & (hist * side > 0) & \
            (np.arange(N) - last <= p["turn_bars"])
        for j in range(1, N - 1):
            if ok[j] and not ok[j - 1] and _ok_next(b, j):
                sv = lv[j] if side > 0 else hv[j]
                if not np.isfinite(sv):
                    continue
                stop = float(sv) - TICK if side > 0 else float(sv) + TICK
                if (c[j] - stop) * side > 0:
                    out.append(sig(b, j, side, stop, "XI09_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi09_x(m, B, p, cache):
    b = B[15]
    c = b.c
    ema = _cached(cache, ("g50_xi09_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    _, _, hist = _cached(cache, ("g50_xi09_macd",), lambda: I.macd(c, 12, 26, 9))
    return XExits(target_r=None, xbars=b, xlong=(c < ema) | (hist < 0), xshort=(c > ema) | (hist > 0))


RECORDS.append(dict(
    sid="XI-09", name="Gold 15-minute close beyond the EMA 20 with a MACD turn within 5 bars; stop beyond the recent swing, "
    "out on a close back through the EMA",
    fn=xi09, ex=xi09_x, tfs=(15,), limits=Limits(99, False, False), chan="BKTraders - Boris Schlossberg", video="jmPCL3l08ss",
    strategy=0, category="intraday", params={"ema": 20, "turn_bars": 5, "swing_n": 2},
    assume=[
        "MACD uses the default 12/26/9 (the video states none) on closes; 'turned' is the histogram (MACD line minus signal line) changing sign, which is also the stated signal-line cross; the histogram must still have the bias sign when entering.",
        "The entry is the first bar on which all hold together: close beyond the EMA 20, a turn within the last 5 bars (the stated 'five bars or less', six not coded), and the histogram on the bias side.",
        "The stop is one tick beyond the last confirmed 2-bar fractal swing low (high for shorts) at the entry bar; a signal whose swing lies on the wrong side of the entry is skipped.",
        "Entry is a market order at the next open; no fixed target; exits at the next open after a close back through the EMA 20, or after the histogram reverses sign ('MACD reverses'); 'MACD flattens' is not coded (flatness is not defined).",
        "The 1-2% risk is sizing, left to the desk; no session, trade cap, break-even or trailing is stated: one position at a time, no daily limit (Limits(99)).",
    ]))
