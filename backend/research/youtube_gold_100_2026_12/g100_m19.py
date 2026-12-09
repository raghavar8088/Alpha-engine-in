"""YouTube 100 (gold), 6 Dec 2026 - scalping / intraday strategies YS-27, YS-28, YI-10. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (I, TICK, T, XExits, sig, _cached, _swings)
from yt_engine import Limits

RECORDS = []

DAY_ROLL_NY = T(17, 0)          # gold's day rolls at 17:00 New York


def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, lo_val, prev_hi_val, prev_lo_val): the last n-bar-fractal pivots confirmed by each bar (short: mirrored)."""
    hv, hi, lv, li, phv, plv = _swings(b, cache, ("g100m19", tag), n)
    if s > 0:
        return hv, lv, phv, plv
    return -lv, -hv, -plv, -phv


# === YS-27  RBI FOREX: Asian session (19:00-23:00 New York) fresh 5-minute order block / fair value gap tapped, reaction
#     candle in, stop past it, 1:3; fallback the 15:30-20:00 range swept (a close beyond) and reclaimed (video Hr2KGPNZ3iU, strategy 0) ====

def _zones(b, win, p):
    """Fresh-candidate points of interest formed by the close of the window's bars before 20:00 New York, as
    (formed bar, side, bottom, top, kind). A fair value gap is the three-candle gap; an order block the last opposite
    candle before the unbroken run of candles in the move's direction that leaves such a gap with the block as its first candle or later."""
    o, h, l, c, day = b.o, b.h, b.l, b.c, b.day
    out, seen = [], set()
    pos = {int(i): q for q, i in enumerate(win)}
    for q in range(2, len(win)):
        t = int(win[q])
        if int(win[q - 2]) != t - 2 or day[t] != day[t - 2]:
            continue
        if int(b.ny0[t]) >= p["poi_before_ny"]:
            continue
        if l[t] > h[t - 2]:                                  # a bullish gap
            out.append((t, 1, float(h[t - 2]), float(l[t]), "FVG"))
            k = t
            while k - 1 in pos and day[k - 1] == day[t] and c[k] > o[k]:
                k -= 1
            if k <= t - 2 and k in pos and c[k] < o[k] and ("ob", 1, k) not in seen:
                seen.add(("ob", 1, k))
                out.append((t, 1, float(l[k]), float(h[k]), "OB"))
        if h[t] < l[t - 2]:                                  # a bearish gap
            out.append((t, -1, float(h[t]), float(l[t - 2]), "FVG"))
            k = t
            while k - 1 in pos and day[k - 1] == day[t] and c[k] < o[k]:
                k -= 1
            if k <= t - 2 and k in pos and c[k] > o[k] and ("ob", -1, k) not in seen:
                seen.add(("ob", -1, k))
                out.append((t, -1, float(l[k]), float(h[k]), "OB"))
    return out


def ys27(m, B, p, cache):
    b = B[5]
    tf = int(b.tf)
    o, h, l, c, ny0 = b.o, b.h, b.l, b.c, b.ny0
    out = []
    for d in range(1, len(b.b0)):
        a0, z0 = int(b.b0[d - 1]), int(b.b1[d - 1])
        a1, z1 = int(b.b0[d]), int(b.b1[d])
        if z1 - a1 < 3:
            continue
        prev = [i for i in range(a0, z0) if p["range_from_ny"] <= ny0[i] < DAY_ROLL_NY]
        today = [i for i in range(a1, z1) if DAY_ROLL_NY <= ny0[i] < p["range_to_ny"]]
        sess = [i for i in range(a1, z1) if p["range_to_ny"] <= ny0[i] and ny0[i] + tf < p["to_ny"]]
        win = prev + today
        if len(today) < 3:
            continue
        zones = _zones(b, win, p)
        scan = win + sess
        spos = {i: q for q, i in enumerate(scan)}
        cands = []
        fresh_any = False
        for (t, s, bot, top, kind) in zones:
            q = spos[t] + 1
            tap = -1
            while q < len(scan):
                i = scan[q]
                if (s > 0 and l[i] <= top) or (s < 0 and h[i] >= bot):
                    tap = i
                    break
                q += 1
            if tap >= 0 and ny0[tap] < p["from_ny"]:
                continue                                      # tapped before the session starts: ignored
            fresh_any = True
            if tap < 0 or ny0[tap] + tf >= p["to_ny"]:
                continue
            for q in range(spos[tap], len(scan)):
                i = scan[q]
                if ny0[i] + tf >= p["to_ny"]:
                    break
                if (s > 0 and c[i] < bot) or (s < 0 and c[i] > top):
                    break                                     # closed through the zone: no reaction, dropped
                if (s > 0 and c[i] > o[i]) or (s < 0 and c[i] < o[i]):
                    stop = float(l[i]) - TICK if s > 0 else float(h[i]) + TICK
                    cands.append((i, s, stop, "YS27_POI_" + ("LONG" if s > 0 else "SHORT")))
                    break
        if not fresh_any:                                     # fallback: the 15:30-20:00 range swept and reclaimed
            hi_r, lo_r = float(max(h[i] for i in win)), float(min(l[i] for i in win))
            for s in (1, -1):
                swept = False
                ext = np.nan
                for i in sess:
                    if ny0[i] + tf >= p["to_ny"]:
                        break
                    beyond = c[i] < lo_r if s > 0 else c[i] > hi_r
                    inside = (c[i] > lo_r) if s > 0 else (c[i] < hi_r)
                    if swept:
                        ext = min(ext, float(l[i])) if s > 0 else max(ext, float(h[i]))
                        if inside:
                            stop = ext - TICK if s > 0 else ext + TICK
                            cands.append((i, s, stop, "YS27_SWEEP_" + ("LONG" if s > 0 else "SHORT")))
                            break
                    elif beyond:
                        swept = True
                        ext = float(l[i]) if s > 0 else float(h[i])
        cands = [x for x in cands if x[0] < z1 - 1 and int(b.i1[x[0]]) + 1 < int(m.d1[d])]
        if cands:
            i, s, stop, tag = min(cands, key=lambda x: (x[0], -x[1]))
            out.append(sig(b, i, s, stop, tag))
    return sorted(out, key=lambda s: (s.k, s.side))


def ys27_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-27", name="Gold 5-minute Asian session (19:00-23:00 New York): a fresh order block / fair value gap tapped, the first "
    "candle closing in the trade direction in, stop past it, 1:3; with none, the 15:30-20:00 range swept by a close and reclaimed "
    "(smart-money method on 5-minute entries)",
    fn=ys27, ex=ys27_x, tfs=(5,), limits=Limits(1), chan="RBI FOREX", video="Hr2KGPNZ3iU", strategy=0,
    category="scalping", params={"from_ny": T(19, 0), "to_ny": T(23, 0), "poi_before_ny": T(20, 0),
                                 "range_from_ny": T(15, 30), "range_to_ny": T(20, 0), "rr": 3.0},
    assume=[
        "The clock is New York time as the video states (19:00-23:00, range 15:30-20:00); it follows the DST shift of New York.",
        "A fair value gap is the standard three-candle gap on the 5-minute chart (the third candle's low above the first candle's high for a bullish one; mirrored); any size counts.",
        "An order block is the last opposite-colour candle before the unbroken run of candles in the move's direction that leaves such a gap with the block as its first candle or later; its zone is that candle's high to low, wicks included.",
        "Points of interest are those that finished forming on 5-minute candles inside the marked 15:30-20:00 window (the video marks them while marking that range) and before 20:00; the daily break 17:00-18:00 is skipped and no candle trio crosses it.",
        "A point of interest is tapped when a later candle trades into the zone (low at or under a bullish zone's top, high at or over a bearish zone's bottom); one tapped before 19:00 is ignored, as the video states.",
        "'Strong' reaction candle is not measured: the reaction is the first candle, from the tap candle itself onwards, that closes in the trade direction (green for longs); a candle closing through the zone's far edge first drops that zone (the video drops a zone with no reaction).",
        "The stop is one tick beyond the reaction candle's extreme (the video gives no buffer); the target is a fixed 1:3 and the whole position is closed there, as stated.",
        "Fallback applies only on a day with no fresh point of interest at all (none untapped before 19:00); it is evaluated from 20:00, when the range is complete: any 5-minute candle closing beyond the range low (high), then a later candle closing back inside the range; its colour is not required; a wick-only sweep does not count, as stated.",
        "The fallback stop is one tick beyond the lowest low (highest high) from the first candle that closed beyond the range to the reclaiming candle; the mirrored short fallback is the implied reading.",
        "'No forcing, wait for the next day' is coded as one trade a day (the first qualifying entry, whichever method); entries only on candles that close before 23:00 New York (the order goes in at the next open).",
    ]))


# === YS-28  SimplySafeFx: 1-hour qualified order block (sweep, fair value gap, unmitigated, structure break), a 1-minute
#     change of character, limit at the 1-minute order block, swing stop, 2R (video Fohs0XaAue0, strategy 0) ==========

def _hour_zones(b, cache, p, s):
    """Qualified 1-hour order blocks (signed): (shift bar, block bar, bottom, top)."""
    n = p["swing_n"]
    O, H, L, C = _S(b, s)
    hv, lv, phv, plv = _SW(b, cache, 60, n, s)
    out, seen = [], set()
    for j in range(4, len(C)):
        h0 = hv[j - 1]
        if not np.isfinite(h0):
            continue
        if not (C[j] > h0 and C[j - 1] <= h0 and C[j] > O[j]):
            continue                                         # the structure break: the first close through the last swing high
        r = j
        while r - 1 > 1 and C[r - 1] > O[r - 1]:
            r -= 1
        ob = r - 1
        if ob < 1 or not C[ob] < O[ob] or ob in seen:
            continue
        if not L[ob] < L[ob - 1]:
            continue                                         # no sweep of the previous candle's low
        if ob + 2 > j or not any(L[t] > H[t - 2] for t in range(ob + 2, j + 1)):
            continue                                         # no fair value gap on the move away
        top, bot = float(H[ob]), float(L[ob])
        if float(L[ob + 2:j + 1].min()) <= top:
            continue                                         # mitigated before the shift closed
        seen.add(ob)
        out.append((j, ob, bot, top))
    return out


def ys28(m, B, p, cache):
    b, b1 = B[60], B[1]
    n1 = p["swing_n"]
    out = []
    for s in (1, -1):
        zones = _hour_zones(b, cache, p, s)
        if not zones:
            continue
        O1, H1, L1, C1 = _S(b1, s)
        hv1, lv1, phv1, plv1 = _SW(b1, cache, 1, n1, s)

        def calc():
            ch = np.zeros(len(C1), bool)
            ok = np.isfinite(hv1) & np.isfinite(phv1) & np.isfinite(lv1) & np.isfinite(plv1)
            ch[1:] = (ok[:-1] & (hv1[:-1] < phv1[:-1]) & (lv1[:-1] < plv1[:-1])
                      & (C1[1:] > hv1[:-1]) & (C1[:-1] <= hv1[:-1]))
            return ch
        choch = _cached(cache, ("g100_ys28_choch", 1, s), calc)
        nb1 = len(C1)
        for (j, ob, bot, top) in zones:
            q = int(np.searchsorted(b1.i1, b.i1[j], "right"))        # first 1-minute bar after the shift candle closed
            q0 = -1
            step = 4000
            lo = q
            while lo < nb1 and q0 < 0:
                seg = L1[lo:lo + step] <= top
                if seg.any():
                    q0 = lo + int(np.argmax(seg))
                lo += step
            if q0 < 0:
                continue                                          # never returned: nothing to trade
            d = int(b1.day[q0])
            z = int(b1.b1[d])
            if q0 >= z - 2:
                continue
            cand = np.flatnonzero(choch[q0:z - 1]) + q0
            dead = np.flatnonzero(C1[q0:z - 1] < bot)
            dead_at = q0 + int(dead[0]) if len(dead) else z
            for qq in cand:
                qq = int(qq)
                if qq >= dead_at:
                    break
                r = qq
                while r - 1 >= 0 and C1[r - 1] > O1[r - 1]:
                    r -= 1
                ob1 = r - 1
                if ob1 < q0 or not C1[ob1] < O1[ob1]:
                    continue                                      # the 1-minute block must lie inside the move from the zone
                stop = float(L1[q0:qq + 1].min()) - TICK
                ent = float(H1[ob1])
                if not ent > stop:
                    continue
                out.append(sig(b1, qq, s, s * stop, "YS28_" + ("LONG" if s > 0 else "SHORT"),
                               entry_limit=s * ent, expire_k=int(b1.i1[z - 1])))
                break
    return sorted(out, key=lambda x: (x.k, x.side))


def ys28_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YS-28", name="Gold 1-hour qualified order block (sweep, fair value gap, unmitigated, structure break), 1-minute "
    "change of character, limit at the 1-minute order block, stop beyond the reversal swing, 2R "
    "(smart-money method on 1-minute entries)",
    fn=ys28, ex=ys28_x, tfs=(1, 60), limits=Limits(99, False, False), chan="SimplySafeFx", video="Fohs0XaAue0", strategy=0,
    category="scalping", params={"rr": 2.0, "swing_n": 2},
    assume=[
        "Swing points are 2-bar fractals (the video marks them by eye), used only once confirmed.",
        "The 1-hour structure break is the first 1-hour up (down) close above the last confirmed swing high (below the last swing low); break of structure and change of character both count, so no separate trend filter is coded.",
        "The order block is the last down (up) candle before the unbroken run of up (down) candles that ends at the break candle; its zone is that candle's high to low, wicks included.",
        "The sweep is the block candle's low trading below the previous 1-hour candle's low (high above, for shorts), as the video words it.",
        "The fair value gap is a three-candle gap inside the move away, the first of its three candles being the block or later; any size counts.",
        "Unmitigated: no candle from two after the block to the break candle trades back to the block's high (low for shorts), and only the first return to the block after the break counts; a block never returned to, or one whose watch ends, is never traded; the zone lives across gold days until first touched.",
        "The 1-minute change of character is the first 1-minute close above the last confirmed 1-minute swing high while the last two swing highs and the last two swing lows were falling (the downtrend); it is watched from the first touch of the block to the end of that gold day, and the block is abandoned if a 1-minute close falls below its low (above its high for shorts).",
        "The 1-minute order block is the last down (up) 1-minute candle before the unbroken run of up (down) candles ending at the break candle, and it must lie at or after the touch of the 1-hour block; the limit sits at its high (low for shorts).",
        "The stop is one tick beyond the lowest low (highest high) from the first touch of the 1-hour block to the break candle, the 'reversal swing' that would invalidate the setup.",
        "The limit is placed once per block; its expiry is not stated, so it rests to the end of the gold day; 'cancelled if price reaches the stop first' needs no code because a buy limit below the market fills before price can reach a lower stop.",
        "The share closed at 2R is not stated, so the whole position exits at 2R, the first stated target; the liquidity target, the structure trail and the reduced-risk continuation entries (unquantified) are not coded.",
        "No session and no daily cap is stated: one position at a time and Limits 99; shorts are the stated mirror.",
    ]))


# === YI-10  Soheil PKO: Hull Suite colour flip, price and EMA 5/8 beyond the SMA 200, the first pullback ends when
#     EMA 5 re-crosses EMA 8; stop past the pullback, 2R (video 0Vz7IHwOU2A, strategy 0) ==============================

def _wma(x, n):
    """Weighted moving average (weights n .. 1, newest heaviest); NaN until n values exist."""
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    w = np.arange(n, 0, -1, dtype=float)
    ok = np.isfinite(x)
    xs = np.where(ok, x, 0.0)
    num = np.convolve(xs, w, mode="full")[:len(x)]
    out[n - 1:] = num[n - 1:] / w.sum()
    bad = np.convolve((~ok).astype(float), np.ones(n), mode="full")[:len(x)] > 0
    out[bad] = np.nan
    return out


def _hull(c, n):
    """Hull Suite's HMA: WMA(2 x WMA(c, int(n/2)) - WMA(c, n), round(sqrt(n)))."""
    return _wma(2.0 * _wma(c, int(n / 2)) - _wma(c, n), int(round(np.sqrt(n))))


def yi10(m, B, p, cache):
    b = B[60]
    n = int(p["hull_len"] * p["hull_mult"])
    hull = _cached(cache, ("g100_yi10_hull", 60, n), lambda: _hull(b.c, n))
    e5 = _cached(cache, ("g100_yi10_ema", 60, p["ema_fast"]), lambda: I.ema(b.c, p["ema_fast"]))
    e8 = _cached(cache, ("g100_yi10_ema", 60, p["ema_slow"]), lambda: I.ema(b.c, p["ema_slow"]))
    sma = _cached(cache, ("g100_yi10_sma", 60, p["sma"]), lambda: I.sma(b.c, p["sma"]))
    out = []
    N = len(b.c)
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hu, f5, f8, sm = s * hull, s * e5, s * e8, s * sma
        up = np.zeros(N, bool)                                   # Hull colour: HULL > HULL[2] (in signed terms for a short)
        up[2:] = hu[2:] > hu[:-2]
        valid = np.isfinite(hu)
        valid[2:] &= np.isfinite(hu[:-2])
        valid[:2] = False
        state = 0                                                # 0 idle, 1 flipped, 2 setup complete, 3 pullback running, 4 done
        pb_low = np.nan
        for j in range(3, N):
            if not (valid[j] and valid[j - 1] and np.isfinite(sm[j]) and np.isfinite(f5[j]) and np.isfinite(f8[j])):
                state = 0
                continue
            if up[j] and not up[j - 1]:
                state = 1                                        # the colour flips to this side: a new setup
            elif not up[j]:
                state = 0                                        # the colour is not this side
                continue
            if state == 1 and C[j] > sm[j] and f5[j] > sm[j] and f8[j] > sm[j]:
                state = 2
                continue
            if state == 2 and f5[j] < f8[j] and f5[j - 1] >= f8[j - 1]:
                state = 3
                pb_low = float(L[j])
                continue
            if state == 3:
                pb_low = min(pb_low, float(L[j]))
                if f5[j] > f8[j] and f5[j - 1] <= f8[j - 1]:
                    state = 4
                    d = int(b.day[j])
                    if int(b.i1[j]) + 1 < int(m.d1[d]):
                        out.append(sig(b, j, s, s * pb_low, "YI10_" + ("LONG" if s > 0 else "SHORT")))
    return sorted(out, key=lambda x: (x.k, x.side))


def yi10_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YI-10", name="Gold 1-hour Hull Suite (55 x 3) colour flip, price and EMA 5/8 beyond the SMA 200, the first pullback "
    "ends when EMA 5 closes back across EMA 8; stop at the pullback's extreme, 2R",
    fn=yi10, ex=yi10_x, tfs=(60,), limits=Limits(99, False, False), chan="Soheil PKO", video="0Vz7IHwOU2A", strategy=0,
    category="intraday", params={"hull_len": 55, "hull_mult": 3, "ema_fast": 5, "ema_slow": 8, "sma": 200, "rr": 2.0},
    assume=[
        "The Hull line is the public Hull Suite's Hma mode: HULL = WMA(2 x WMA(close, int(L/2)) - WMA(close, L), round(sqrt(L))) with L = int(length x multiplier) = 165, on the chart's own 1-hour bars; it is green when HULL > HULL[2] and red otherwise.",
        "The video sets the script's 'Higher timeframe' input to its default 4 hours for a 1-hour chart (01:26-01:42) but never mentions the script's 'Show Hull from X timeframe' checkbox, which is off by default and without which that input has no effect; so the Hull is computed on the chart's own 1-hour bars (the video also calls it quick to respond), with the stated length 55 and multiplier 3.",
        "The setup is the sequence the video shows, latched: a colour flip to this side; then the first bar where the close and both EMAs are beyond the SMA 200 (the order price-then-EMAs is not enforced); then the first pullback = EMA 5 crossing below EMA 8 (above for shorts); the entry is the first close of EMA 5 back across EMA 8, at the next open.",
        "The setup is cancelled if the Hull colour turns back before the re-cross; only the first pullback after each flip is traded, as stated, and the SMA 200 is not re-checked at the re-cross.",
        "The pullback runs from the bar EMA 5 crossed EMA 8 to the re-cross bar; the stop sits exactly at its lowest low (highest high for shorts), with no buffer since none is stated.",
        "The chart is the 1-hour one the video shows; no session, break-even or trailing is stated, and no daily cap: one position at a time and Limits 99.",
    ]))
