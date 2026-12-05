"""YouTube 50 (gold), 4 Dec 2026 - scalping / price-action / intraday strategies XS-10, XP-03, XI-05, XI-06, XI-07, XI-08.
Each block codes one video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults
the app shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (I, TICK, PIP, T, XExits, _atr, _cached, _last_done, _nearest_beyond, _ny_end, _pivot_lists,
                        _swings, sig)
from yt_engine import Limits

RECORDS = []


def _ok_next(b, j) -> bool:
    """An order placed after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


# === XS-10  The Trading Tiger: "Diamond Bullet" - a 5-minute swing swept and rejected, then a 1-minute structure shift
#     leaving a fair value gap, entry at the gap, 10:00-11:00 New York; swing stop, 1:2, 75% off at 0.75R
#     (video guNBHgLPGyw, strategy 0) ================================================================================

def xs10(m, B, p, cache):
    b1, b5 = B[1], B[5]
    n = p["swing_n"]
    hl5, ll5 = _pivot_lists(b5, cache, ("xs10", 5), n)
    hv1, hi1, lv1, li1 = _swings(b1, cache, "xs10", n)[:4]
    o5, h5, l5, c5 = b5.o, b5.h, b5.l, b5.c
    h1, l1, c1 = b1.h, b1.l, b1.c
    room = p["room_pips"] * PIP
    out = []
    for d in range(len(b5.b0)):
        a5, z5 = int(b5.b0[d]), int(b5.b1[d])
        a1, z1 = int(b1.b0[d]), int(b1.b1[d])
        if z5 - a5 < 10 or z1 - a1 < 10:
            continue
        q9 = next((q for q in range(a5, z5) if int(b5.ny0[q]) == p["mark_ny"]), None)
        if q9 is None:
            continue
        # the swings marked at 9:30: pivots of this gold day's 5-minute chart confirmed by the last bar before 9:30
        hi_lv = [v for k, v in hl5 if k <= q9 - 1 and k - n >= a5]
        lo_lv = [v for k, v in ll5 if k <= q9 - 1 and k - n >= a5]
        events = []                                         # (5-minute bar of the sweep, side to trade)
        for q in range(q9, z5):
            if int(b5.ny0[q]) >= p["to_ny"]:
                break
            for lv in list(hi_lv):
                if h5[q] > lv:
                    hi_lv.remove(lv)
                    if max(o5[q], c5[q]) <= lv:             # wick beyond, no body closed beyond: a swept, rejected high
                        events.append((q, -1))
            for lv in list(lo_lv):
                if l5[q] < lv:
                    lo_lv.remove(lv)
                    if min(o5[q], c5[q]) >= lv:
                        events.append((q, 1))
        if not events:
            continue
        win = [j for j in range(a1, z1) if p["from_ny"] <= int(b1.ny0[j]) < p["to_ny"]]
        if not win:
            continue
        expire = int(b1.i1[win[-1]])
        for q, side in sorted(set(events)):
            j0 = int(np.searchsorted(b1.i1, b5.i1[q], "right"))   # the sweep bar is complete from this 1-minute bar on
            pend = -1
            for j in win:
                if j < max(j0, a1 + 3):
                    continue
                if int(b1.ny0[j]) + 1 >= p["to_ny"]:
                    break
                if j + 1 >= z1:
                    break
                if side > 0:
                    sv, si = hv1[j], hi1[j]
                    if pend < 0 and np.isfinite(sv) and si >= 0 and b1.t0[si] >= b5.t0[q] and c1[j] > sv \
                            and c1[j - 1] <= sv:
                        pend = j
                else:
                    sv, si = lv1[j], li1[j]
                    if pend < 0 and np.isfinite(sv) and si >= 0 and b1.t0[si] >= b5.t0[q] and c1[j] < sv and c1[j - 1] >= sv:
                        pend = j
                if pend < 0 or j > pend + 1:
                    if pend >= 0 and j > pend + 1:
                        break
                    continue
                if side > 0 and l1[j] > h1[j - 2]:          # the displacement left a bullish gap: (h[j-2], l[j])
                    lim = float(l1[j])
                    lo = float(min(l1[j - 2:j + 1]))
                    if np.isfinite(lv1[j]):
                        lo = min(lo, float(lv1[j]))
                    stop = lo - room
                    if stop < lim:
                        out.append(sig(b1, j, 1, stop, "XS10_LONG", entry_limit=lim, expire_k=expire,
                                       info={"gap_lo": float(h1[j - 2]), "gap_hi": lim}))
                    break
                if side < 0 and h1[j] < l1[j - 2]:
                    lim = float(h1[j])
                    hi = float(max(h1[j - 2:j + 1]))
                    if np.isfinite(hv1[j]):
                        hi = max(hi, float(hv1[j]))
                    stop = hi + room
                    if stop > lim:
                        out.append(sig(b1, j, -1, stop, "XS10_SHORT", entry_limit=lim, expire_k=expire,
                                       info={"gap_lo": lim, "gap_hi": float(l1[j - 2])}))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def xs10_x(m, B, p, cache):
    return XExits(target_r=p["rr"], partial_at_r=p["partial_r"])


RECORDS.append(dict(
    sid="XS-10", name="Gold smart-money 1-minute entry after a 5-minute swing sweep: structure shift with a fair value gap, "
    "entry at the gap, 10:00-11:00 New York; stop beyond the swing, 1:2, half off at 0.75R",
    fn=xs10, ex=xs10_x, tfs=(1, 5), limits=Limits(99, False, False), chan="The Trading Tiger", video="guNBHgLPGyw",
    strategy=0, category="scalping",
    params={"mark_ny": T(9, 30), "from_ny": T(10, 0), "to_ny": T(11, 0), "rr": 2.0, "partial_r": 0.75, "swing_n": 2,
            "room_pips": 2},
    assume=[
        "Times are New York (the video states New York); the swings are marked at 09:30 and an entry order must start inside 10:00-11:00.",
        "Swing highs and lows are 2-bar fractals (two bars each side) on the 5-minute chart (marked) and the 1-minute chart (structure); "
        "the marked swings are those of the current gold day (from 17:00 New York) confirmed by 09:30, since the video gives no look-back.",
        "A sweep is a 5-minute candle from 09:30 on whose wick trades beyond a marked swing while its body (open and close) stays inside; "
        "a body closing beyond it kills that level. The sweep may come before 10:00; only the entry is bound to the window.",
        "After a swing low is swept (long), the structure shift is the first 1-minute close above the last 1-minute swing high formed since the sweep "
        "(mirrored for shorts), with a three-candle fair value gap formed by the breaking candle and the next one (displacement).",
        "Entry is the fair value gap, the first of the options stated: a limit order at the gap's near edge (the gap's top for a long), resting until 11:00; "
        "the order-block and market-order entries are not coded.",
        "The stop is beyond the recent swing point: below the lowest of the last 1-minute swing low and the three displacement candles' lows "
        "(above the highest for a short), plus 2 pips ($0.20) 'room for spread' (a pip is $0.10).",
        "Target is the first one stated, 1:2; half is booked at 0.75R (the engine books partials as half, the video says 75%, so 'half' is the A rule) and the "
        "stop goes to entry; the optional stop move to a protected swing is not coded.",
        "No trade cap is stated: one position at a time, no daily limit (Limits(99)), one signal per sweep; the book is flat by 16:55 New York.",
    ]))


# === XP-03  Asia Forex Mentor (Ezekiel Chew): 1-hour EMA 50 trend, at least two pullback candles, an engulfing candle
#     entered at its close, stop at its swing, at least 1:2, room to the next key level (video -Y26fS3DSB8, strategy 0) ==

def xp03(m, B, p, cache):
    b, b4 = B[60], B[240]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    ema = _cached(cache, ("g50_xp03_ema", p["ema"]), lambda: I.ema(c, p["ema"]))
    hs4, ls4 = _pivot_lists(b4, cache, ("xp03", 4), 2)
    nh = p["new_high_bars"]

    def trend():
        bull = np.zeros(N, bool)
        bear = np.zeros(N, bool)
        mh_u = mh_d = False
        for j in range(nh + 1, N):
            if not np.isfinite(ema[j]):
                continue
            if c[j] > ema[j]:
                if c[j - 1] <= ema[j - 1]:
                    mh_u = False
                if h[j] > np.max(h[j - nh:j]):
                    mh_u = True
                mh_d = False
            elif c[j] < ema[j]:
                if c[j - 1] >= ema[j - 1]:
                    mh_d = False
                if l[j] < np.min(l[j - nh:j]):
                    mh_d = True
                mh_u = False
            else:
                mh_u = mh_d = False
            bull[j], bear[j] = mh_u and c[j] > ema[j], mh_d and c[j] < ema[j]
        return bull, bear
    bull, bear = _cached(cache, ("g50_xp03_trend", p["ema"], nh), trend)
    body_ = np.abs(c - o)
    out = []
    for j in range(nh + 3, N - 1):
        if not _ok_next(b, j):
            continue
        for side in (1, -1):
            if side > 0:
                if not (c[j] > o[j] and c[j - 1] < o[j - 1] and body_[j] > body_[j - 1]):
                    continue
                if not (l[j] < l[j - 1] or l[j - 1] < l[j - 2]):
                    continue
                n_pb = 0
                while c[j - 1 - n_pb] < o[j - 1 - n_pb] and n_pb < 50:
                    n_pb += 1
                stop = float(min(l[j - 1], l[j])) - TICK
            else:
                if not (c[j] < o[j] and c[j - 1] > o[j - 1] and body_[j] > body_[j - 1]):
                    continue
                if not (h[j] > h[j - 1] or h[j - 1] > h[j - 2]):
                    continue
                n_pb = 0
                while c[j - 1 - n_pb] > o[j - 1 - n_pb] and n_pb < 50:
                    n_pb += 1
                stop = float(max(h[j - 1], h[j])) + TICK
            if n_pb < p["pullback"]:
                continue
            r = j - 1 - n_pb                                # the last candle before the pullback
            if not ((bull[r] if side > 0 else bear[r])):
                continue
            risk = (c[j] - stop) * side
            if not risk > 0:
                continue
            q = _last_done(b4, b, j)                        # room to the next key level on the 4-hour chart
            if q >= 0:
                lvl = _nearest_beyond(hs4 if side > 0 else ls4, q, float(c[j]), side, 0.0)
                if np.isfinite(lvl) and (lvl - c[j]) * side < p["rr"] * risk:
                    continue
            out.append(sig(b, j, side, stop, "XP03_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def xp03_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XP-03", name="Gold 1-hour EMA 50 trend, two or more pullback candles, engulfing swing candle entered at its close; "
    "stop beyond its swing, 1:2, only with room to the next 4-hour level",
    fn=xp03, ex=xp03_x, tfs=(60, 240), limits=Limits(99, False, False), chan="Asia Forex Mentor - Ezekiel Chew",
    video="-Y26fS3DSB8", strategy=0, category="price_action",
    params={"ema": 50, "pullback": 2, "rr": 2.0, "new_high_bars": 20},
    assume=[
        "The 1-hour chart is coded (the first of the two stated, 1 hour or 4 hours); the target is the minimum stated, 1:2.",
        "'Breaks above the EMA 50 and forms a new high' is: a close above the EMA 50 (the EMA of closes) and, since the last close below it, "
        "a bar whose high exceeds the previous 20 bars' highs (20 is the assumed size of 'new high'); mirrored for sells.",
        "The pullback is at least two consecutive opposite-coloured candles (red for a buy) immediately before the engulfing candle, and the trend must hold "
        "on the candle before the pullback began.",
        "The entry candle has the opposite colour to the previous one, a larger body than it and either a lower low than the previous candle (a swing low) "
        "or the previous candle made a lower low than the one before it (the second pattern); for sells the mirror, higher highs.",
        "The stop is one tick beyond the swing: the lower of the entry candle's and the previous candle's lows (the higher of the highs for a sell).",
        "'Room to the next key higher-time-frame level' is the nearest 4-hour 2-bar fractal beyond the entry in the trade's direction being at least "
        "the 1:2 target away; no such level means room.",
        "Entry is a market order at the next open after the engulfing candle's close; no trade cap is stated (Limits(99), one position at a time); "
        "the optional trailing and the 'previous low or next rejection level' target are not coded.",
    ]))


# === XI-05  Soheil PKO: EMA 9/30 re-cross in the EMA 200 trend, first close beyond the pullback's last swing, stop at
#     EMA 30, 1.5R (video OwQfHirmYrg, strategy 0) ===================================================================

def xi05(m, B, p, cache):
    b = B[15]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    ef = _cached(cache, ("g50_xi05_ema", p["fast"]), lambda: I.ema(c, p["fast"]))
    es = _cached(cache, ("g50_xi05_ema", p["slow"]), lambda: I.ema(c, p["slow"]))
    et = _cached(cache, ("g50_xi05_ema", p["trend"]), lambda: I.ema(c, p["trend"]))
    hv, _, lv, _ = _swings(b, cache, "xi05", p["swing_n"])[:4]
    out = []
    for side in (1, -1):
        pb = armed = False
        level = np.nan
        for j in range(1, N - 1):
            if not (np.isfinite(ef[j]) and np.isfinite(es[j]) and np.isfinite(et[j])):
                continue
            below = ef[j] < es[j] if side > 0 else ef[j] > es[j]       # fast EMA on the pullback side of the slow one
            with_trend = c[j] > et[j] if side > 0 else c[j] < et[j]
            if below:
                armed = False
                if with_trend:
                    pb = True
            elif pb:                                                    # closed back: the pullback ended
                pb, armed = False, True
                level = hv[j] if side > 0 else lv[j]
            if armed and not below and with_trend and np.isfinite(level) and _ok_next(b, j):
                if (c[j] > level) if side > 0 else (c[j] < level):
                    stop = float(es[j]) - TICK if side > 0 else float(es[j]) + TICK
                    if (c[j] - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "XI05_" + ("LONG" if side > 0 else "SHORT")))
                    armed = False
    return sorted(out, key=lambda s: (s.k, s.side))


def xi05_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-05", name="Gold 15-minute EMA 9/30 re-cross with the EMA 200 trend, buy (sell) the first close beyond the "
    "pullback's last swing; stop at the EMA 30, 1.5R",
    fn=xi05, ex=xi05_x, tfs=(15,), limits=Limits(99, False, False), chan="Soheil PKO", video="OwQfHirmYrg", strategy=0,
    category="intraday", params={"fast": 9, "slow": 30, "trend": 200, "rr": 1.5, "swing_n": 2},
    assume=[
        "The video allows any time frame; the 15-minute chart is coded.",
        "EMAs are on closes. Long only with the close above the EMA 200, short only below it, tested on the pullback's bars and on the trigger bar.",
        "The pullback starts when the EMA 9 is under the EMA 30 (above, for shorts) while the close is on the trend side; it ends at the first bar the EMA 9 is back "
        "on the other side of the EMA 30.",
        "The 'last swing high of the pullback' is the last confirmed 2-bar fractal high as of the bar the EMA 9 closed back above the EMA 30; the trigger is the first "
        "bar from then on (that bar included) whose close is above it, while the EMA 9 stays above the EMA 30.",
        "The short trigger is the mirror: the last confirmed fractal low (not the 'support returned from several times', a judgement call in the video).",
        "Of the two stops stated (EMA 30 or the last swing) the EMA 30 is coded, as the worked examples use it: one tick beyond the EMA 30 at the trigger bar's close.",
        "No session, trade cap or sizing is stated: one position at a time, no daily limit (Limits(99)); one trigger per pullback.",
    ]))


# === XI-06  Trading Data: 1-hour EMA 9/20 cross with both lines sloping and separating, first pullback into the zone,
#     close beyond the minor swing's body, stop past the pullback, 2R (video b3QPY08kxOc, strategy 0) =====================

def xi06(m, B, p, cache):
    b = B[60]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    ef = _cached(cache, ("g50_xi06_ema", p["fast"]), lambda: I.ema(c, p["fast"]))
    es = _cached(cache, ("g50_xi06_ema", p["slow"]), lambda: I.ema(c, p["slow"]))
    hs, ls = _pivot_lists(b, cache, ("xi06", 60), p["swing_n"])
    sn = p["swing_n"]
    sl = p["slope_bars"]
    out = []
    for side in (1, -1):
        piv = hs if side > 0 else ls
        pk = np.array([k for k, _ in piv], np.int64)
        st, x, pst, ext = 0, -1, -1, np.nan
        for j in range(sl + 1, N - 1):
            if not (np.isfinite(ef[j]) and np.isfinite(es[j]) and np.isfinite(es[j - sl])):
                continue
            gap_ = (ef[j] - es[j]) * side
            gap_prev = (ef[j - 1] - es[j - 1]) * side
            if gap_ > 0 and gap_prev <= 0:
                st, x = 1, j                                # the cross
                continue
            if gap_ <= 0:
                st = 0
                continue
            if st == 1:
                touch = (l[j] <= ef[j]) if side > 0 else (h[j] >= ef[j])
                if not touch:
                    continue                                # still the extended run: skipped
                in_zone_ok = (c[j] >= es[j]) if side > 0 else (c[j] <= es[j])
                slope_ok = (ef[j - 1] - ef[j - 1 - sl]) * side > 0 and (es[j - 1] - es[j - 1 - sl]) * side > 0
                sep_ok = (ef[j - 1] - es[j - 1]) * side > (ef[x] - es[x]) * side
                if in_zone_ok and slope_ok and sep_ok:
                    st, pst = 2, j
                    ext = l[j] if side > 0 else h[j]
                else:
                    st = 0
            elif st == 2:
                if (c[j] < es[j]) if side > 0 else (c[j] > es[j]):
                    st = 0                                  # the zone did not hold
                    continue
                ext = min(ext, l[j]) if side > 0 else max(ext, h[j])
                pos = int(np.searchsorted(pk, j, "right")) - 1
                while pos >= 0 and pk[pos] - sn >= pst:
                    pos -= 1
                if pos < 0 or pk[pos] - sn < x:
                    continue
                pi = int(pk[pos]) - sn                      # the last minor swing before the pullback began
                level = max(o[pi], c[pi]) if side > 0 else min(o[pi], c[pi])    # drawn at the candle body
                if ((c[j] > level) if side > 0 else (c[j] < level)) and _ok_next(b, j):
                    stop = float(ext) - TICK if side > 0 else float(ext) + p["buffer_pips"] * PIP
                    if (c[j] - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "XI06_" + ("LONG" if side > 0 else "SHORT")))
                    st = 0
    return sorted(out, key=lambda s: (s.k, s.side))


def xi06_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-06", name="Gold 1-hour EMA 9/20 cross, sloping and separating, first pullback into the zone; enter the first "
    "close beyond the minor swing's body; stop past the pullback, 2R",
    fn=xi06, ex=xi06_x, tfs=(60,), limits=Limits(99, False, False), chan="Trading Data", video="b3QPY08kxOc", strategy=0,
    category="intraday", params={"fast": 9, "slow": 20, "rr": 2.0, "swing_n": 2, "slope_bars": 3, "buffer_pips": 1},
    assume=[
        "EMAs are on closes. 'Slope' is each EMA above (below) its value 3 bars earlier, checked on the bar before the pullback; "
        "'separate' is the EMA 9-20 distance there being wider than at the cross (the video quantifies neither).",
        "The run after the cross is the 'extended move' and is skipped completely; the first pullback starts at the first bar after the cross whose low "
        "touches the EMA 9 (high, for shorts), and it holds while closes stay on the right side of the EMA 20 ('holds in the zone').",
        "The 'nearest minor swing high before the pullback' is the last confirmed 2-bar fractal high formed after the cross and before the pullback's first bar; "
        "the level is that candle's body top, max(open, close) (the lower body edge, min(open, close), for shorts).",
        "Entry is a market order at the next open after the first close beyond the level (a pullback bar after the pullback's first).",
        "The stop is one tick beyond the pullback's low from its first bar through the entry candle (the high plus 1 pip ($0.10) 'small buffer' for a short, "
        "as only the short rule states a buffer; a pip is $0.10).",
        "Target 2R (the minimum 1:2 stated, 'measured twice'). The 1-hour chart is coded, so the 15-minute 'with the 1-hour trend' rule does not apply.",
        "No session, trade cap, break-even or trailing is stated: one position at a time, no daily limit (Limits(99)).",
    ]))


# === XI-07  QuantCrawler: Asia opening range - the first 30 minutes after 18:00 New York, a 5-minute close outside,
#     stop at the range midpoint, take profit 2.2, out at 01:00 (video jHEXI0JQtn0, strategy 0) ==========================

def xi07(m, B, p, cache):
    b30, b5 = B[30], B[5]
    out = []
    t0 = np.asarray(m.t, np.int64)[np.asarray(m.d0, np.int64)]
    ny_rows = np.asarray(m.ny, np.int64)
    for d in range(1, len(b5.b0)):
        if t0[d] - t0[d - 1] > 2 * 86400:                  # the day after a weekend gap is the Sunday evening session
            continue
        a30, z30 = int(b30.b0[d]), int(b30.b1[d])
        q = next((i for i in range(a30, z30) if int(b30.ny0[i]) == p["start_ny"]), None)
        if q is None:
            continue
        H, L = float(b30.h[q]), float(b30.l[q])
        if not H > L:
            continue
        mid = (H + L) / 2.0
        a5, z5 = int(b5.b0[d]), int(b5.b1[d])
        ra, rz = int(m.d0[d]), int(m.d1[d])
        morning = np.flatnonzero((ny_rows[ra:rz] >= p["end_ny"]) & (ny_rows[ra:rz] < 12 * 60))
        k_last = ra + int(morning[0]) if len(morning) else rz - 1
        for j in range(a5, z5 - 1):
            ny = int(b5.ny0[j])
            if p["end_ny"] <= ny < 12 * 60:
                break
            if 12 * 60 <= ny < p["start_ny"] + p["range_min"]:
                continue
            if p["start_ny"] <= ny < p["start_ny"] + p["range_min"]:
                continue                                   # the range candle itself is still forming
            if not _ok_next(b5, j):
                break
            if b5.c[j] > H:
                out.append(sig(b5, j, 1, mid, "XI07_LONG", info={"k_last": k_last}))
                break
            if b5.c[j] < L:
                out.append(sig(b5, j, -1, mid, "XI07_SHORT", info={"k_last": k_last}))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def xi07_x(m, B, p, cache):
    return XExits(target_r=p["tp_r"])


RECORDS.append(dict(
    sid="XI-07", name="Gold Asia opening range: first 30 minutes after 18:00 New York, a 5-minute close outside it, stop at "
    "the range midpoint, take profit 2.2, closed at 01:00 New York; no Sundays",
    fn=xi07, ex=xi07_x, tfs=(30, 5), limits=Limits(1), chan="QuantCrawler", video="jHEXI0JQtn0", strategy=0,
    category="intraday", params={"start_ny": T(18, 0), "range_min": 30, "end_ny": T(1, 0), "tp_r": 2.2},
    assume=[
        "Times are New York (Eastern, daylight saving followed by the New York clock helpers): the range is the 30-minute candle starting 18:00, "
        "high to low wick to wick, and its midpoint is the stop.",
        "A 5-minute candle 'with part of its body outside the range at its close' is coded as a close above the range high (below the low): "
        "any close outside puts part of the body outside.",
        "The unit of the take profit '2.2' is never said: coded as 2.2 times the stop distance (R multiples), the common reading of a risk-based target.",
        "The first close outside after 18:30 is traded, in whichever direction; the video says nothing of a second signal or of both directions on a day, "
        "so one trade a day (Limits(1)).",
        "Sundays are excluded: the gold day that follows a weekend gap (the Sunday 17:00 reopening) is skipped; a trade still open at 01:00 is closed at that row.",
        "An order must start before 01:00 New York; the 5-minute closes are read from 18:30 (the range candle's close).",
    ]))


# === XI-08  Mulham Trading: a smart-money fresh range - structure break with displacement leaving a fair value gap, the
#     gap respected by wicks, then a close outside it; stop past the confirmation candle, 2:1, three New York windows
#     (video tD5apb1P55E, strategy 0) =================================================================================

def xi08(m, B, p, cache):
    b = B[15]
    o, h, l, c = b.o, b.h, b.l, b.c
    hv, _, lv, _ = _swings(b, cache, "xi08", p["swing_n"])[:4]
    atr = _atr(b, cache, "xi08", 14)
    wins = [(T(20, 0), 1440), (T(2, 0), T(5, 0)), (T(7, 0), T(10, 0))]
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        for side in (1, -1):
            leg = None
            for j in range(a + 3, z):
                if leg is None:
                    if side > 0:
                        s_, f_ = hv[j], lv[j]
                        brk = np.isfinite(s_) and np.isfinite(f_) and s_ > f_ and c[j] > s_ >= c[j - 1]
                    else:
                        s_, f_ = lv[j], hv[j]
                        brk = np.isfinite(s_) and np.isfinite(f_) and f_ > s_ and c[j] < s_ <= c[j - 1]
                    if not brk:
                        continue
                    leg = {"k": j, "S": float(s_), "F": float(f_), "gaps": [], "retr": False,
                           "ext": float(h[j] if side > 0 else l[j])}
                else:
                    if (c[j] < leg["F"]) if side > 0 else (c[j] > leg["F"]):
                        leg = None                           # direction changed: no longer a fresh range
                        continue
                    leg["ext"] = max(leg["ext"], float(h[j])) if side > 0 else min(leg["ext"], float(l[j]))
                    if leg["gaps"]:
                        g = max(leg["gaps"], key=lambda x: x[1]) if side > 0 else min(leg["gaps"], key=lambda x: x[0])
                        if (c[j] < g[0]) if side > 0 else (c[j] > g[1]):
                            leg["gaps"].remove(g)            # a body closed beyond the gap: not respected
                            continue
                        if (l[j] <= g[1]) if side > 0 else (h[j] >= g[0]):
                            leg["retr"] = True
                        if leg["retr"] and ((c[j] > g[1]) if side > 0 else (c[j] < g[0])):
                            height = abs(leg["S"] - leg["F"])
                            moved = (leg["ext"] - leg["S"]) * side
                            nxt = _ny_end(b, j)
                            if (moved >= p["disp_mult"] * height and any(lo <= nxt < hi for lo, hi in wins)
                                    and _ok_next(b, j)):
                                stop = float(l[j]) - TICK if side > 0 else float(h[j]) + TICK
                                if (c[j] - stop) * side > 0:
                                    out.append(sig(b, j, side, stop, "XI08_" + ("LONG" if side > 0 else "SHORT"),
                                                   info={"gap_lo": g[0], "gap_hi": g[1]}))
                            leg = None
                            continue
                # a three-candle gap formed by the leg (the third candle is the breaking candle or a later one)
                if not leg["retr"]:
                    if side > 0 and l[j] > h[j - 2] and (l[j] - h[j - 2]) <= atr[j]:
                        leg["gaps"].append((float(h[j - 2]), float(l[j])))
                    elif side < 0 and h[j] < l[j - 2] and (l[j - 2] - h[j]) <= atr[j]:
                        leg["gaps"].append((float(h[j]), float(l[j - 2])))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi08_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XI-08", name="Gold smart-money 15-minute fresh range: structure break leaving a fair value gap, the gap respected by "
    "wicks, enter the close outside it; stop past that candle, 2:1; Asia, London and New York windows",
    fn=xi08, ex=xi08_x, tfs=(15,), limits=Limits(99, False, False), chan="Mulham Trading", video="tD5apb1P55E", strategy=0,
    category="intraday", params={"rr": 2.0, "disp_mult": 2.0, "swing_n": 2},
    assume=[
        "Times are New York: entry orders may start only in 20:00-24:00, 02:00-05:00 or 07:00-10:00 (the windows stated); the structure may form at any time.",
        "Swings are 2-bar fractals on the 15-minute chart; the range is between the last confirmed swing high and low, and a break of structure is the first close "
        "beyond the swing on the trend side (above the swing high for a long).",
        "Real displacement ('a 20-pip range needs 40 pips beyond') is coded as the leg's extreme beyond the broken swing being at least 2 times the range's height "
        "(swing high minus swing low), checked when the entry candle closes.",
        "Fresh: the range stays valid until a close beyond its far swing (below the swing low for a long); the leg also ends at the gold day roll.",
        "The fair value gap is the three-candle gap whose third candle is the breaking candle or a later one before price first retraces into the extreme gap; "
        "'very large' gaps (the video gives no size) are those wider than the 15-minute ATR(14) and are skipped; with several gaps the extreme one is used "
        "(the highest for a long, the lowest for a short).",
        "'Respect' is a low (high) trading into the gap with no candle body closing beyond its far edge (below the gap for a long); the entry is the first close beyond "
        "its near edge on the trend side (above the gap for a long), which may be the same candle that touched it (the stronger version); a close inside the gap does not count.",
        "Entry is a market order at the next open; the stop is one tick beyond that confirmation candle; target 2:1. The optional 50%-of-gap preference and the "
        "moving average of the examples (type and length not stated) are not coded.",
        "No trade cap is stated: one position at a time, no daily limit (Limits(99)); the book is flat by 16:55 New York.",
    ]))
