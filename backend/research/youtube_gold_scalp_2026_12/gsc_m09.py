"""Gold scalping list, set 8 (a YouTube search for gold scalping videos, 13 Dec 2026: list rows 101-130) - strategies
GS101-1..GS127-1. Each block codes one video's rules (read/<video>.json); the numbers the video states are the record's
params (the defaults the app shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new
version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _atr, _cached, _cci, _daily, _day_vwap, _pivot_lists, bear_engulf, \
    bull_engulf, sig
from yt_engine import Limits

RECORDS = []


def _next_ok(b) -> np.ndarray:
    """Per bar: an order after bar j has a next bar on the same gold day."""
    day = np.asarray(b.day)
    return np.r_[day[1:] == day[:-1], False]


def _cross(fast: np.ndarray, slow: np.ndarray):
    """(up, down) per bar: fast closes above (below) slow at this bar after being at or below (at or above) it."""
    with np.errstate(invalid="ignore"):
        a = fast > slow
        bl = fast < slow
        up = np.r_[False, a[1:] & ~a[:-1] & np.isfinite(fast[:-1]) & np.isfinite(slow[:-1])]
        dn = np.r_[False, bl[1:] & ~bl[:-1] & np.isfinite(fast[:-1]) & np.isfinite(slow[:-1])]
    return up, dn


def _last_row_before(m, d: int, ny_end: int) -> int | None:
    """The last minute row of gold day d whose New York clock is before ny_end (a morning time), None if none."""
    a, z = int(m.d0[d]), int(m.d1[d])
    ny = np.asarray(m.ny[a:z], np.int64)
    idx = np.flatnonzero(ny < ny_end)
    return a + int(idx[-1]) if len(idx) else None


# === GS101-1  trader misterius: 5-minute EMA 35/65 trend, a retest of the EMA band, the Stochastic (24, 3, 3) signal
#     line in its 75-95 (5-25) zone with %K below (above) it, the Parabolic SAR flipping above (below) the candles and a
#     bearish (bullish) candle; in after it closes, stop at the SAR dot, half at 1.5R, the rest at 2R
#     (list row 101, video JQuNjniUUzk, strategy 0) ===================================================================

def _gs101_ind(b, p, cache):
    def calc():
        c = np.asarray(b.c, float)
        ef, es = I.ema(c, p["ema_fast"]), I.ema(c, p["ema_slow"])
        k, d = I.stochastic(b, p["st_k"], p["st_sk"], p["st_d"])
        sar, tr = I.psar(b, p["sar_step"], p["sar_cap"])
        return ef, es, k, d, sar, tr
    key = ("gsc_gs101_1_ind", 5, p["ema_fast"], p["ema_slow"], p["st_k"], p["st_sk"], p["st_d"], p["sar_step"],
           p["sar_cap"])
    return _cached(cache, key, calc)


def gs101_1(m, B, p, cache):
    b = B[5]
    N = len(b.c)
    if N < 3:
        return []
    ef, es, K, D, sar, tr = _gs101_ind(b, p, cache)
    o, h, l, c = (np.asarray(x, float).tolist() for x in (b.o, b.h, b.l, b.c))
    ef, es, K, D, sar = (np.asarray(x, float).tolist() for x in (ef, es, K, D, sar))
    tr = np.asarray(tr, np.int64).tolist()
    ok = _next_ok(b).tolist()
    fin = lambda *xs: all(x == x for x in xs)  # noqa: E731  (no NaN)
    out = []
    rl = rs = -1              # the bar of the retest that armed the long / short setup (-1: none)
    flip_up = flip_dn = -1    # the last bar on which the SAR moved below (above) the candles
    for j in range(1, N):
        if tr[j] == 1 and tr[j - 1] == -1:
            flip_up = j
        if tr[j] == -1 and tr[j - 1] == 1:
            flip_dn = j
        if not fin(ef[j], es[j], K[j], D[j], sar[j]):
            continue
        # buys: EMA 35 above EMA 65
        if ef[j] > es[j]:
            if D[j] < p["buy_lo"]:
                rl = -1                                    # the signal line below 5 cancels the buy setup
            else:
                if rl < 0 and l[j] <= ef[j]:
                    rl = j                                 # the retest of the EMA band arms the setup
                if (rl >= 0 and p["buy_lo"] <= D[j] <= p["buy_hi"] and K[j] >= D[j] and tr[j] == 1
                        and flip_up >= rl and c[j] > o[j] and ok[j]):
                    out.append(sig(b, j, 1, sar[j], "GS101_LONG", info={"d": D[j]}))
                    rl = -1
        else:
            rl = -1
        # sells: EMA 35 below EMA 65
        if ef[j] < es[j]:
            if D[j] > p["sell_hi"]:
                rs = -1                                    # the signal line above 95 cancels the sell setup
            else:
                if rs < 0 and h[j] >= ef[j]:
                    rs = j
                if (rs >= 0 and p["sell_lo"] <= D[j] <= p["sell_hi"] and K[j] <= D[j] and tr[j] == -1
                        and flip_dn >= rs and c[j] < o[j] and ok[j]):
                    out.append(sig(b, j, -1, sar[j], "GS101_SHORT", info={"d": D[j]}))
                    rs = -1
        else:
            rs = -1
    return out


def gs101_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"], partial_at_r=p["tp1_r"], partial_be=False)


RECORDS.append(dict(
    sid="GS101-1", name="Gold 5-minute EMA 35/65 trend, a retest of the EMA band, Stochastic (24, 3, 3) signal line in "
    "75-95 (5-25) with %K below (above) it, the Parabolic SAR flipping above (below) and a candle of that colour; in "
    "after it closes, stop at the SAR, half at 1.5R, rest at 2R",
    fn=gs101_1, ex=gs101_1_x, tfs=(5,), limits=Limits(99, False, False), chan="trader misterius", video="JQuNjniUUzk",
    strategy=0, category="scalping",
    params={"ema_fast": 35, "ema_slow": 65, "st_k": 24, "st_sk": 3, "st_d": 3, "sell_lo": 75, "sell_hi": 95,
            "buy_lo": 5, "buy_hi": 25, "sar_step": 0.02, "sar_cap": 0.2, "tp1_r": 1.5, "rr": 2.0},
    assume=[
        "The EMAs, the Stochastic and the Parabolic SAR run on the continuous 5-minute chart; the SAR is TradingView's "
        "default (start 0.02, increment 0.02, maximum 0.2), as the video keeps the default.",
        "The 'signal line' is the Stochastic's %D (the 3-bar average of %K, itself the 3-bar average of the 24-bar raw "
        "value); a sell needs %D between 75 and 95 with %K at or below it on the signal candle ('crosses or is below'), "
        "a buy %D between 5 and 25 with %K at or above it.",
        "'A retest of the EMA 35-65 area' is the first 5-minute candle that trades into the band while the trend holds - "
        "its high at or above the EMA 35 for sells (its low at or below it for buys); it arms the setup, and the setup "
        "ends when the trend flips (EMA 35 crosses EMA 65), when %D goes above 95 for sells (below 5 for buys, the "
        "video's cancel rule) or when it fires; the next one needs a new retest.",
        "'The SAR moves above the candles' is a flip of the SAR to above price on the retest candle or later; the SAR "
        "must still be above price on the signal candle (below it for buys).",
        "All steps may take any number of candles (the video gives no limit), the last of them on the signal candle: a "
        "bearish candle (close below its open) for sells, a bullish one for buys, with entry at the next minute's open "
        "after it closes.",
        "The stop is the SAR dot plotted on the signal candle, fixed for the trade (no trailing with the SAR is said).",
        "TP1 1:1.5 and TP2 1:2: half the position is booked at 1.5R and the rest at 2R from the actual fill (the video "
        "does not say how the position splits, half is the plain reading); the stop stays at the SAR after TP1, as the "
        "video moves nothing.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99, False, "
        "False)); a signal while a trade is open is skipped.",
    ]))


# === GS103-1  Forex Strategy Explorer: 1-minute CCI (20) divergence at a lower low (higher high), then EMA 5 and 8
#     crossing above (below) EMA 13 into a 5 > 8 > 13 stack and a candle of that colour; in after it closes, stop at the
#     last swing, 1:2 (list row 103, video 7oSP-o5fWaY, strategy 0) =================================================

def _gs103_ind(b, p, cache):
    def calc():
        c = np.asarray(b.c, float)
        e1, e2, e3 = I.ema(c, p["ema_a"]), I.ema(c, p["ema_b"]), I.ema(c, p["ema_c"])
        with np.errstate(invalid="ignore"):
            up = (e1 > e2) & (e2 > e3)
            dn = (e1 < e2) & (e2 < e3)
        return up, dn, _cci(b, p["cci"])
    return _cached(cache, ("gsc_gs103_1_ind", 1, p["ema_a"], p["ema_b"], p["ema_c"], p["cci"]), calc)


def _gs103_events(b, p, cache, cci):
    """Per bar: +1 when a swing low confirmed on it makes a bullish divergence with the swing low before it, 2 when it
    confirms a swing low without one (and the same, -1 / -2, for swing highs), as two int arrays (lows, highs)."""
    def calc():
        n = int(p["swing_n"])
        hs, ls = _pivot_lists(b, cache, "gsc_gs103_m1", n)
        N = len(b.c)
        ev_l = np.zeros(N, np.int8)
        ev_h = np.zeros(N, np.int8)
        for pts, ev, side in ((ls, ev_l, 1), (hs, ev_h, -1)):
            prev = None
            for k, v in pts:
                i = k - n
                div = False
                if prev is not None:
                    pk, pv = prev
                    pi = pk - n
                    a, z = cci[i], cci[pi]
                    if a == a and z == z:
                        div = (v < pv and a > z) if side > 0 else (v > pv and a < z)
                if k < N:
                    ev[k] = 1 if div else 2
                prev = (k, v)
        return ev_l, ev_h
    return _cached(cache, ("gsc_gs103_1_ev", 1, p["swing_n"], p["cci"]), calc)


def gs103_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 10:
        return []
    up, dn, cci = _gs103_ind(b, p, cache)
    ev_l, ev_h = _gs103_events(b, p, cache, cci)
    n = int(p["swing_n"])
    hs, ls = _pivot_lists(b, cache, "gsc_gs103_m1", n)
    lo_at = np.full(N, np.nan)                     # the last confirmed swing low / high value known at each bar
    hi_at = np.full(N, np.nan)
    for pts, arr in ((ls, lo_at), (hs, hi_at)):
        for k, v in pts:
            if k < N:
                arr[k] = v
    # carry the last value forward
    for arr in (lo_at, hi_at):
        idx = np.where(np.isfinite(arr), np.arange(N), 0)
        np.maximum.accumulate(idx, out=idx)
        arr[:] = np.where(np.isfinite(arr[idx]), arr[idx], np.nan)
    o, c = np.asarray(b.o, float), np.asarray(b.c, float)
    green = (c > o).tolist()
    redc = (c < o).tolist()
    up, dn = up.tolist(), dn.tolist()
    ok = _next_ok(b).tolist()
    evl, evh = ev_l.tolist(), ev_h.tolist()
    lo_l, hi_l = lo_at.tolist(), hi_at.tolist()
    out = []
    armed_l = armed_s = False      # a divergence seen, waiting for the EMA cross
    crossed_l = crossed_s = False  # the stack has formed after the divergence
    for j in range(1, N):
        if evl[j]:
            armed_l, crossed_l = evl[j] == 1, False    # a new swing low: a divergence re-arms, any other disarms
        if evh[j]:
            armed_s, crossed_s = evh[j] == 1, False
        if armed_l:
            if up[j] and not up[j - 1]:
                crossed_l = True
            elif not up[j]:
                crossed_l = False
            if crossed_l and up[j] and green[j] and ok[j] and lo_l[j] == lo_l[j]:
                out.append(sig(b, j, 1, lo_l[j], "GS103_LONG"))
                armed_l = crossed_l = False
        if armed_s:
            if dn[j] and not dn[j - 1]:
                crossed_s = True
            elif not dn[j]:
                crossed_s = False
            if crossed_s and dn[j] and redc[j] and ok[j] and hi_l[j] == hi_l[j]:
                out.append(sig(b, j, -1, hi_l[j], "GS103_SHORT"))
                armed_s = crossed_s = False
    return out


def gs103_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS103-1", name="Gold 1-minute CCI (20) divergence at a lower low (higher high), then EMA 5 and 8 crossing EMA 13 "
    "into a 5 > 8 > 13 stack (13 > 8 > 5) and a candle of that colour; in after it closes, stop at the last swing, 1:2",
    fn=gs103_1, ex=gs103_1_x, tfs=(1,), limits=Limits(99, False, False), chan="Forex Strategy Explorer",
    video="7oSP-o5fWaY", strategy=0, category="scalping",
    params={"ema_a": 5, "ema_b": 8, "ema_c": 13, "cci": 20, "rr": 2.0, "swing_n": 2},
    assume=[
        "Swing lows and highs - for the divergence and for the stop - are 2-bar fractals on the continuous 1-minute chart "
        "(a low below the two candles before it and not above the two after it, known two candles later), since the "
        "video marks them by eye.",
        "A bullish divergence is a newly confirmed swing low below the swing low before it while the CCI (20, typical "
        "price, TradingView's default) at the new low is above the CCI at the earlier one; a bearish one mirrors it on "
        "swing highs. The divergence arms the setup; the next confirmed swing low (high) replaces it - re-arming only if "
        "it makes a new divergence.",
        "'EMA 5 and EMA 8 cross above EMA 13' is the 5 > 8 > 13 stack forming on a candle after the divergence is known; "
        "the entry candle is the first bullish candle (close above its open) while that stack still holds - if the "
        "stack breaks first, the setup waits for it to form again. Sells mirror it (13 > 8 > 5, a bearish candle).",
        "Entry is at the next minute's open after that candle closes; the stop is the most recent confirmed swing low "
        "(high for sells) at that candle, exactly at it (the video adds no buffer).",
        "The sell side's target is cut off in the captions; it takes the buy side's 1:2 (an I rule of the reading): 2R "
        "from the actual fill for both sides.",
        "The 'strong trend' remark has no definition and is not coded; no session, trade cap or loss limit is stated: one "
        "position at a time, any number a day (Limits(99, False, False)).",
    ]))


# === GS104-1  Modern Scalping: 1-minute EMA 9 above EMA 21 and price above the session VWAP, a pullback to the EMA 9
#     that holds above the VWAP, a bullish candle; a buy stop above its high, stop below the pullback, 1:1.5 (mirrored)
#     (list row 104, video 6Os8adDzDU8, strategy 0) ==================================================================

def gs104_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 3:
        return []
    def ind():
        c = np.asarray(b.c, float)
        return I.ema(c, p["ema_fast"]), I.ema(c, p["ema_slow"])
    ef, es = _cached(cache, ("gsc_gs104_1_ema", 1, p["ema_fast"], p["ema_slow"]), ind)
    vw = _day_vwap(m, b, cache, 1)
    upx, dnx = _cross(ef, es)
    idx = np.arange(N)
    xu = np.maximum.accumulate(np.where(upx, idx, -1)).tolist()     # the last cross up (down) at each candle
    xd = np.maximum.accumulate(np.where(dnx, idx, -1)).tolist()
    t0 = np.asarray(b.t0, np.int64).tolist()
    o, h, l, c = (np.asarray(x, float).tolist() for x in (b.o, b.h, b.l, b.c))
    ef, es, vw = (np.asarray(x, float).tolist() for x in (ef, es, vw))
    ok = _next_ok(b).tolist()
    day = np.asarray(b.day, np.int64).tolist()
    out = []
    # the pullback run ending at the previous candle: [extreme, reached the EMA 9, held the VWAP, EMAs aligned]
    rl = rs = None           # buys: a run of red candles; sells: a run of green candles
    for j in range(N - 1):
        e9, e21, v = ef[j], es[j], vw[j]
        fin = e9 == e9 and e21 == e21 and v == v
        if j and day[j] != day[j - 1]:
            rl = rs = None                             # the session VWAP restarts with the gold day
        up, down = c[j] > o[j], c[j] < o[j]
        # buys: red pullback candles, then the first green candle
        if up and rl is not None and fin:
            ext, touched, held, aligned = rl
            if touched and held and aligned and e9 > e21 and l[j] > v and c[j] > v and ok[j] and xu[j] > xd[j]:
                out.append(sig(b, j, 1, min(ext, l[j]) - TICK, "GS104_LONG", entry_stop=h[j] + TICK,
                               expire_k=int(b.i1[j + 1]), info={"group": f"GS104L{t0[xu[j]]}"}))
        if down and fin:
            rl = ([l[j], l[j] <= e9, l[j] > v, e9 > e21] if rl is None else
                  [min(rl[0], l[j]), rl[1] or l[j] <= e9, rl[2] and l[j] > v, rl[3] and e9 > e21])
        else:
            rl = None
        # sells: green pullback candles, then the first red candle
        if down and rs is not None and fin:
            ext, touched, held, aligned = rs
            if touched and held and aligned and e9 < e21 and h[j] < v and c[j] < v and ok[j] and xd[j] > xu[j]:
                out.append(sig(b, j, -1, max(ext, h[j]) + TICK, "GS104_SHORT", entry_stop=l[j] - TICK,
                               expire_k=int(b.i1[j + 1]), info={"group": f"GS104S{t0[xd[j]]}"}))
        if up and fin:
            rs = ([h[j], h[j] >= e9, h[j] < v, e9 < e21] if rs is None else
                  [max(rs[0], h[j]), rs[1] or h[j] >= e9, rs[2] and h[j] < v, rs[3] and e9 < e21])
        else:
            rs = None
    return out


def gs104_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS104-1", name="Gold 1-minute EMA 9 above EMA 21 and price above the session VWAP, a pullback to the EMA 9 "
    "holding above the VWAP, a bullish candle; buy stop above its high, stop below the pullback, 1:1.5 (mirrored)",
    fn=gs104_1, ex=gs104_1_x, tfs=(1,), limits=Limits(99, False, False), chan="Modern Scalping", video="6Os8adDzDU8",
    strategy=0, category="scalping",
    params={"ema_fast": 9, "ema_slow": 21, "rr": 1.5},
    assume=[
        "The session VWAP is the gold day's VWAP from 17:00 New York (the video keeps the indicator's default reset, "
        "which it does not name), on the data's per-minute volume; the EMAs run on the continuous 1-minute chart.",
        "'Price pulled back toward the moving averages ... a bullish candle finally closed': the pullback is one or more "
        "consecutive red 1-minute candles (close below the open), with EMA 9 above EMA 21 on each, at least one of them "
        "with its low at or below the EMA 9 (reaching the moving averages) and every low above the VWAP (holding above "
        "it). Sells mirror it with green candles, a high at or above the EMA 9 and every high below the VWAP.",
        "A setup starts when EMA 9 crosses above EMA 21 ('I noticed EMA 9 moving above EMA 21 ... instead of entering "
        "immediately, I waited') and gives at most one trade until the EMAs cross back - the rule this channel's other "
        "video (YS-19) was coded with; a stop entry that does not trigger leaves the setup open for the next pullback.",
        "The confirmation candle is the first bullish candle (close above its open) right after the pullback, with EMA 9 "
        "still above EMA 21 and its low and close above the VWAP; the video gives no other test, so its other features "
        "are not coded.",
        "After it closes, a buy stop one tick ($0.01) above its high, good for the next minute only (the video gives no "
        "expiry), then cancelled; sells: a sell stop one tick below its low.",
        "The stop is one tick below the pullback's low - the lowest low of the pullback candles and the confirmation "
        "candle (the structure his example uses) - and above the highest high for sells.",
        "The target is 1.5R from the actual fill, with no break-even or trailing (none is stated).",
        "The 'sideways around VWAP' and 'tangled EMAs' filters are judged by eye with no numbers and are not coded.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99, False, "
        "False)).",
    ]))


# === GS105-1  Transparent Fx Academy: 15-minute sweep of the 07:00-08:30 New York range on the side the previous day's
#     13:30 price against its 20-day EMA allows, the sweep candle or one of the next two closing red (green); a stop
#     entry past that candle, stop past its other end, 6R with break-even at 2R
#     (list row 105, video wRkNeyYVGG8, strategy 0) ===================================================================

def _gs105_bias(m, p, cache):
    """Per gold day d: +1 (buys only), -1 (sells only) or 0 from the previous gold day's 13:30 New York price against
    the EMA of those daily prices (the last day that has one)."""
    def calc():
        n = int(m.n_days)
        s = np.full(n, np.nan)
        C = np.asarray(m.c, float)
        for d in range(n):
            r = _last_row_before(m, d, p["settle_ny"])
            if r is not None and int(m.ny[r]) >= p["settle_ny"] - 30:   # a price within the half hour before 13:30
                s[d] = C[r]
        idx = np.flatnonzero(np.isfinite(s))
        e = np.full(n, np.nan)
        if len(idx):
            e[idx] = I.ema(s[idx], p["ema_days"])
        bias = np.zeros(n, np.int8)
        last = -1
        for d in range(n):
            if last >= 0 and np.isfinite(e[last]):
                bias[d] = 1 if s[last] > e[last] else (-1 if s[last] < e[last] else 0)
            if np.isfinite(s[d]):
                last = d
        return bias
    return _cached(cache, ("gsc_gs105_1_bias", p["settle_ny"], p["ema_days"]), calc)


def gs105_1(m, B, p, cache):
    b = B[15]
    bias = _gs105_bias(m, p, cache)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ny = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(min(len(b.b0), len(bias))):
        side = int(bias[d])
        if side == 0:
            continue
        a, z = int(b.b0[d]), int(b.b1[d])
        rng = [j for j in range(a, z) if p["range_from_ny"] <= ny[j] < p["range_to_ny"]]
        if len(rng) < (p["range_to_ny"] - p["range_from_ny"]) // 15:
            continue                                  # the six range candles must all be there
        H, L = float(h[rng].max()), float(l[rng].min())
        k_exp = _last_row_before(m, d, p["last_ny"])
        if k_exp is None:
            continue
        cand = [j for j in range(rng[-1] + 1, z) if ny[j] >= p["range_to_ny"] and ny[j] + 15 <= p["last_ny"]]
        done = False
        for i, j in enumerate(cand):
            if done:
                break
            swept = (h[j] > H and c[j] < H) if side < 0 else (l[j] < L and c[j] > L)
            if not swept:
                continue
            for q in cand[i:i + int(p["confirm_bars"])]:
                if (c[q] < o[q]) if side < 0 else (c[q] > o[q]):
                    if int(b.i1[q]) < k_exp:
                        if side < 0:
                            out.append(sig(b, q, -1, float(h[q]) + TICK, "GS105_SHORT", entry_stop=float(l[q]) - TICK,
                                           expire_k=k_exp, info={"range_hi": H, "range_lo": L}))
                        else:
                            out.append(sig(b, q, 1, float(l[q]) - TICK, "GS105_LONG", entry_stop=float(h[q]) + TICK,
                                           expire_k=k_exp, info={"range_hi": H, "range_lo": L}))
                        done = True
                    break
    return out


def gs105_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="GS105-1", name="Gold 15-minute sweep of the 07:00-08:30 New York range on the side the previous 13:30 price vs "
    "its 20-day EMA allows, the sweep candle or one of the next two closing red (green); stop entry past it, stop past "
    "its other end, 6R, break-even at 2R",
    fn=gs105_1, ex=gs105_1_x, tfs=(1, 15), limits=Limits(1, False, False), chan="Transparent Fx Academy",
    video="wRkNeyYVGG8", strategy=0, category="intraday",
    params={"settle_ny": T(13, 30), "ema_days": 20, "range_from_ny": T(7, 0), "range_to_ny": T(8, 30),
            "confirm_bars": 3, "last_ny": T(12, 0), "rr": 6.0, "be_r": 2.0},
    assume=[
        "The 13:30 New York price is the close of the gold day's last minute before 13:30 New York (the 13:29 minute; a "
        "day with no minute in the half hour before 13:30 has none), and its 20-day EMA runs over the days that have one; "
        "a gold day uses the previous day's price and EMA (the last day that has them): above the EMA buys only, below "
        "it sells only, equal no trade.",
        "The range is the high and low of the six 15-minute candles from 07:00 to 08:30 New York; a day missing any of "
        "them is not traded.",
        "A sweep is a 15-minute candle starting from 08:30 that trades above the range high and closes back below it "
        "(below the low and back above it for buys); the signal candle is the first red (green) candle among the sweep "
        "candle and the next two, and a sweep without one is skipped while a later sweep may still set up.",
        "'One point below the signal candle' has no stated size: the entry is a sell stop one tick ($0.01) below its low "
        "(a buy stop one tick above its high), and 'just above its high' is one tick above it (one tick below the low "
        "for buys).",
        "The video gives no end for the morning: sweeps and signal candles must close by 12:00 New York and the stop "
        "entry rests until 12:00, then is cancelled; one setup a day, the first, and one trade a day (Limits(1)), as the "
        "video names one setup per morning and gives no cap.",
        "The target is 6R from the actual fill, and the stop moves to the entry once price has gone 2R in favour.",
    ]))


# === GS108-1  The Trading Pinnacle: 1-minute Heikin Ashi EMA 9/27 crossover box: after the cross, a candle forming
#     clear of the crossover candle's box (wick included), then a close beyond that candle; stop at that candle, 1:2
#     (list row 108, video VSGwjYyIR_U, strategy 0) ===================================================================

def gs108_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 3:
        return []
    ha = _cached(cache, ("gsc_gs108_1_ha", 1), lambda: I.HABars(b))
    ef, es = _cached(cache, ("gsc_gs108_1_ema", 1, p["ema_fast"], p["ema_slow"]),
                     lambda: (I.ema(np.asarray(ha.c, float), p["ema_fast"]), I.ema(np.asarray(ha.c, float), p["ema_slow"])))
    up, dn = _cross(ef, es)
    hh, hl, hc = np.asarray(ha.h, float), np.asarray(ha.l, float), np.asarray(ha.c, float)
    idx = np.arange(N)
    x_up = np.maximum.accumulate(np.where(up, idx, -1))
    x_dn = np.maximum.accumulate(np.where(dn, idx, -1))
    last_up = x_up > x_dn                       # the latest cross is up (EMA 9 above 27 since)
    x = np.where(last_up, x_up, x_dn)
    ok = _next_ok(b)
    with np.errstate(invalid="ignore"):
        prev_ok = np.r_[False, (idx[1:] - 1) > x[1:]]        # the candle before is after the cross candle
        box_hi = np.where(x >= 0, hh[np.maximum(x, 0)], np.nan)
        box_lo = np.where(x >= 0, hl[np.maximum(x, 0)], np.nan)
        clear_up = np.r_[False, hl[:-1] > box_hi[1:]]         # the candle before is wholly above the box
        clear_dn = np.r_[False, hh[:-1] < box_lo[1:]]
        brk_up = np.r_[False, hc[1:] > hh[:-1]]               # this candle closes above the one before
        brk_dn = np.r_[False, hc[1:] < hl[:-1]]
    longs = (x >= 0) & last_up & prev_ok & clear_up & brk_up & ok
    shorts = (x >= 0) & ~last_up & prev_ok & clear_dn & brk_dn & ok
    out = []
    used = set()
    for j in np.flatnonzero(longs | shorts):
        j = int(j)
        if int(x[j]) in used:
            continue                                # one trade per crossover
        used.add(int(x[j]))
        if longs[j]:
            out.append(sig(b, j, 1, float(hl[j - 1]), "GS108_LONG", info={"box": float(box_hi[j])}))
        else:
            out.append(sig(b, j, -1, float(hh[j - 1]), "GS108_SHORT", info={"box": float(box_lo[j])}))
    return out


def gs108_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS108-1", name="Gold 1-minute Heikin Ashi EMA 9/27 crossover box: a candle forming clear of the crossover "
    "candle's box, then a close beyond that candle; stop at that candle, 1:2",
    fn=gs108_1, ex=gs108_1_x, tfs=(1,), limits=Limits(99, False, False), chan="The Trading Pinnacle",
    video="VSGwjYyIR_U", strategy=0, category="scalping",
    params={"ema_fast": 9, "ema_slow": 27, "rr": 2.0},
    assume=[
        "The chart is Heikin Ashi, so the candles, the box and both EMAs (9 and 27 of the Heikin Ashi closes, as "
        "TradingView computes indicators on a Heikin Ashi chart) use Heikin Ashi values on the continuous 1-minute "
        "chart; orders fill at the real price.",
        "The crossover candle is the candle on which EMA 9 closes above (below) EMA 27; its box is that Heikin Ashi "
        "candle's high and low.",
        "Any later candle can be the one 'outside the box': for buys its whole Heikin Ashi range must be above the box "
        "(its low above the box high, so not even the wick touches), for sells below it; the entry comes when the very "
        "next candle closes above that candle's high (sells: below its low - the video's 'break of its low'), with entry "
        "at the next minute's open.",
        "A setup lives until the opposite crossover (the video gives no expiry), and each crossover gives at most one "
        "trade.",
        "The stop is at the previous candle - the clear candle's Heikin Ashi low for buys (high for sells) - the first "
        "of the video's two stops; the box alternative is not coded.",
        "The target is the stated 1:2 from the actual fill; the trail 'with the momentum' after it has no method and is "
        "not coded, nor is the '$23' stop remark made on one example.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99, False, "
        "False)).",
    ]))


# === GS112-1  Trade With Navtej: 15-minute price over a rising EMA 21 (above both EMAs), then on 5 minutes EMA 9
#     crossing above EMA 21, a pullback to the EMA 9 and a bullish engulfing there; stop below the pullback's swing low,
#     1:2 (mirrored) (list row 112, video MnLqSL9M0YQ, strategy 0) ==================================================

def gs112_1(m, B, p, cache):
    b, bq = B[5], B[15]
    N = len(b.c)
    if N < 3 or len(bq.c) < 3:
        return []
    def ind():
        c5, cq = np.asarray(b.c, float), np.asarray(bq.c, float)
        return (I.ema(c5, p["ema_fast"]), I.ema(c5, p["ema_slow"]), I.ema(cq, p["ema_fast"]),
                I.ema(cq, p["ema_slow"]))
    e9, e21, q9, q21 = _cached(cache, ("gsc_gs112_1_ema", 5, 15, p["ema_fast"], p["ema_slow"]), ind)
    cq = np.asarray(bq.c, float)
    q = np.searchsorted(np.asarray(bq.i1), np.asarray(b.i1), "right") - 1     # last 15-minute candle done by bar j
    with np.errstate(invalid="ignore"):
        qq = np.maximum(q, 1)
        rise = q21[qq] > q21[qq - 1]
        fall = q21[qq] < q21[qq - 1]
        bull15 = (q >= 1) & (cq[qq] > q9[qq]) & (cq[qq] > q21[qq]) & rise
        bear15 = (q >= 1) & (cq[qq] < q9[qq]) & (cq[qq] < q21[qq]) & fall
    up, dn = _cross(e9, e21)
    h, l = np.asarray(b.h, float).tolist(), np.asarray(b.l, float).tolist()
    e9l, e21l = e9.tolist(), e21.tolist()
    ok = _next_ok(b).tolist()
    b15, s15, upl, dnl = bull15.tolist(), bear15.tolist(), up.tolist(), dn.tolist()
    out = []
    xl = xs = False          # a cross up (down) is live and has not traded
    pl = ps = None           # the pullback's extreme once price has reached the EMA 9 after the cross
    for j in range(1, N):
        if upl[j]:
            xl, pl, xs, ps = True, None, False, None
            continue
        if dnl[j]:
            xs, ps, xl, pl = True, None, False, None
            continue
        if xl:
            if pl is None:
                if l[j] <= e9l[j]:
                    pl = l[j]
            else:
                pl = min(pl, l[j])
            if (pl is not None and bull_engulf(b, j) and (l[j] <= e9l[j] or l[j - 1] <= e9l[j - 1])
                    and b15[j] and ok[j]):
                out.append(sig(b, j, 1, pl - TICK, "GS112_LONG"))
                xl, pl = False, None
        if xs:
            if ps is None:
                if h[j] >= e9l[j]:
                    ps = h[j]
            else:
                ps = max(ps, h[j])
            if (ps is not None and bear_engulf(b, j) and (h[j] >= e9l[j] or h[j - 1] >= e9l[j - 1])
                    and s15[j] and ok[j]):
                out.append(sig(b, j, -1, ps + TICK, "GS112_SHORT"))
                xs, ps = False, None
    return out


def gs112_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS112-1", name="Gold 5-minute EMA 9 crossing EMA 21 with the 15-minute price over (under) a rising (falling) "
    "EMA 21, a pullback to the EMA 9 and a bullish (bearish) engulfing there; stop past the pullback's swing, 1:2",
    fn=gs112_1, ex=gs112_1_x, tfs=(5, 15), limits=Limits(99, False, False), chan="Trade With Navtej",
    video="MnLqSL9M0YQ", strategy=0, category="scalping",
    params={"ema_fast": 9, "ema_slow": 21, "rr": 2.0},
    assume=[
        "The 15-minute direction is read on the last completed 15-minute candle: for buys its close above both EMA 9 and "
        "EMA 21 (the checklist's 'price over the EMA zone') with the EMA 21 higher than on the candle before (the "
        "'upward slope'); for sells its close below both with the EMA 21 lower (the sell steps' 'both EMAs pointing "
        "down').",
        "On 5 minutes a cross of EMA 9 above (below) EMA 21 starts a setup that lasts until the opposite cross or its one "
        "trade; the cross candle itself is not traded ('do not buy at once').",
        "'Wait for a pullback to the EMA 9 or, better, the EMA 21' takes the first stated, the EMA 9: a later candle "
        "whose low reaches it (its high, for sells).",
        "'A bullish engulfing, a strong rejection or a break of the previous candle's high' takes the first stated, the "
        "bullish engulfing: a green candle whose body covers the previous red candle's body, with it or the candle before "
        "touching the EMA 9 ('at the EMA zone'); bearish engulfing for sells. Entry at the next minute's open after it "
        "closes.",
        "The stop is one tick ($0.01) below the pullback's swing low - the lowest low from the first touch of the EMA 9 "
        "through the engulfing candle - and one tick above the highest high for sells; the target is 2R ('at least "
        "1:2') from the actual fill.",
        "The no-trade rules (EMAs flat or crossing again and again, choppy markets, major news, abnormal volatility) are "
        "judged by eye or need a news calendar and are not coded.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99, False, "
        "False)).",
    ]))


# === GS117-1  A.C.T. Forex: 15-minute Asian range from the Tokyo open (00:00 UTC) to the Frankfurt open; after the first
#     close beyond its high (low), a limit back at that edge; stop past the candle that made it, 1:1; written off two
#     hours into the New York session (list row 117, video yVOSuUZqC1Q, strategy 0) =============================

def _eu_summer(t: np.ndarray) -> np.ndarray:
    """Per UTC second: Central European summer time (01:00 UTC on the last Sunday of March to 01:00 UTC on the last
    Sunday of October)."""
    t = np.asarray(t, np.int64)
    years = np.asarray(t, "datetime64[s]").astype("datetime64[Y]").astype(np.int64) + 1970
    out = np.zeros(len(t), bool)
    for y in np.unique(years):
        def last_sunday(month: int) -> int:
            nxt = np.datetime64(f"{int(y) + (month == 12):04d}-{month % 12 + 1:02d}-01", "D")
            last = nxt - np.timedelta64(1, "D")
            dow = (int(last.astype(np.int64)) + 3) % 7               # Monday 0 ... Sunday 6
            return int((last - np.timedelta64((dow - 6) % 7, "D")).astype("datetime64[s]").astype(np.int64))
        a, z = last_sunday(3) + 3600, last_sunday(10) + 3600
        sel = years == y
        out[sel] = (t[sel] >= a) & (t[sel] < z)
    return out


def gs117_1(m, B, p, cache):
    b = B[15]
    t0 = np.asarray(b.t0, np.int64)
    utc = (t0 // 60) % 1440
    summer = _cached(cache, ("gsc_gs117_1_summer", 15), lambda: _eu_summer(t0))
    fo = np.where(summer, p["frankfurt_summer_utc"], p["frankfurt_winter_utc"])
    ny = np.asarray(b.ny0, np.int64)
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 4:
            continue
        js = np.arange(a, z)
        rng = js[(utc[js] >= p["tokyo_open_utc"]) & (utc[js] < fo[js]) & (utc[js] < T(12, 0))]
        if len(rng) == 0:
            continue
        need = int(fo[rng[0]] - p["tokyo_open_utc"]) // 15
        if len(rng) < 0.8 * need:
            continue                                  # a range with a gap of more than a fifth of its candles
        hi_k = int(rng[np.argmax(h[rng])])            # the first candle that made the range high
        lo_k = int(rng[np.argmin(l[rng])])
        H, L = float(h[hi_k]), float(l[lo_k])
        k_exp = _last_row_before(m, d, p["cutoff_ny"])
        if k_exp is None:
            continue
        after = js[(utc[js] >= fo[js]) & (utc[js] < T(21, 0)) & (js > rng[-1])]
        for j in after:
            j = int(j)
            if not (ny[j] + 15 <= p["cutoff_ny"] and int(b.i1[j]) < k_exp):
                break
            if c[j] > H:
                out.append(sig(b, j, 1, float(l[hi_k]) - TICK, "GS117_LONG", entry_limit=H, expire_k=k_exp,
                               info={"range_hi": H, "range_lo": L}))
                break
            if c[j] < L:
                out.append(sig(b, j, -1, float(h[lo_k]) + TICK, "GS117_SHORT", entry_limit=L, expire_k=k_exp,
                               info={"range_hi": H, "range_lo": L}))
                break
    return out


def gs117_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS117-1", name="Gold 15-minute Asian range (Tokyo open to Frankfurt open): after the first close beyond its "
    "high (low), a limit back at that edge; stop past the candle that made it, 1:1; written off at 10:00 New York",
    fn=gs117_1, ex=gs117_1_x, tfs=(1, 15), limits=Limits(1, False, False), chan="A.C.T. Forex", video="yVOSuUZqC1Q",
    strategy=0, category="breakout",
    params={"tokyo_open_utc": T(0, 0), "frankfurt_winter_utc": T(7, 0), "frankfurt_summer_utc": T(6, 0),
            "cutoff_ny": T(10, 0), "rr": 1.0},
    assume=[
        "The Asian range runs from the Tokyo open, 09:00 Tokyo time = 00:00 UTC (Japan has no daylight saving), to the "
        "Frankfurt open, 08:00 Frankfurt time = 07:00 UTC in winter and 06:00 UTC during European summer time (from the "
        "last Sunday of March to the last Sunday of October): his '11:00 a.m.' and '6 p.m.' are the same two opens on "
        "his own clock. Its high and low are those of the 15-minute candles in it; a day missing more than a fifth of "
        "them is not traded.",
        "The trigger candle is the first 15-minute candle that made the range high (low).",
        "After the range ends, the first 15-minute close above the range high (below the low) decides the day: a buy "
        "limit at the range high (a sell limit at the low), with the stop one tick ($0.01) below the trigger candle's "
        "low (above its high for sells; the video gives no buffer); one setup and one trade a day (Limits(1)), as the "
        "video names one trade per Asian range.",
        "'Write it off about 2 hours into the New York session' takes the first stated cut-off (not the tighter 'maybe "
        "the first hour') with the New York session opening at 08:00 New York: closes must come by 10:00 New York and the "
        "limit rests until 10:00, then is cancelled.",
        "The target is 1:1 from the actual fill; the half-way break-even is offered only as an idea ('not saying to do "
        "it') and is not coded.",
    ]))


# === GS119-1  Shaw Trading Room: 15-minute EMA 9/21 cross, in at the next candle's open; stop 1 ATR, target 1.5 ATR,
#     else out when the EMAs cross back (list row 119, video NTsX5oLF40U, strategy 0) ================================

def _gs119_ind(b, p, cache):
    def calc():
        c = np.asarray(b.c, float)
        return I.ema(c, p["ema_fast"]), I.ema(c, p["ema_slow"])
    return _cached(cache, ("gsc_gs119_1_ema", 15, p["ema_fast"], p["ema_slow"]), calc)


def gs119_1(m, B, p, cache):
    b = B[15]
    if len(b.c) < 3:
        return []
    ef, es = _gs119_ind(b, p, cache)
    up, dn = _cross(ef, es)
    atr = _atr(b, cache, "gsc_gs119_m15", p["atr"])
    c = np.asarray(b.c, float)
    ok = _next_ok(b)
    out = []
    for side, flags in ((1, up), (-1, dn)):
        for j in np.flatnonzero(flags & ok & np.isfinite(atr)):
            j = int(j)
            dist = p["stop_atr"] * float(atr[j])
            if not dist > 0:
                continue
            out.append(sig(b, j, side, float(c[j]) - side * dist, "GS119_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs119_1_x(m, B, p, cache):
    b = B[15]
    ef, es = _gs119_ind(b, p, cache)
    up, dn = _cross(ef, es)
    return XExits(target_r=p["target_atr"] / p["stop_atr"], xbars=b, xlong=dn, xshort=up)


RECORDS.append(dict(
    sid="GS119-1", name="Gold 15-minute EMA 9/21 cross, in at the next candle's open; stop 1 ATR, target 1.5 ATR, else out "
    "when the EMAs cross back",
    fn=gs119_1, ex=gs119_1_x, tfs=(15,), limits=Limits(99, False, False), chan="Shaw Trading Room", video="NTsX5oLF40U",
    strategy=0, category="intraday",
    params={"ema_fast": 9, "ema_slow": 21, "atr": 14, "stop_atr": 1.0, "target_atr": 1.5},
    assume=[
        "The ATR's length is not stated: TradingView's default, 14 (Wilder's smoothing), of the 15-minute candles; the ATR "
        "of the cross candle sets the trade's stop and target.",
        "The cross is EMA 9 closing above (below) EMA 21 on a 15-minute candle after being at or below (above) it; entry "
        "at the next minute's open after that candle closes (the next candle's open).",
        "The stop is 1 ATR from the actual fill and the target 1.5 ATR from it (1.5R); a trade that hits neither exits "
        "at the next minute's open after a 15-minute close on which the EMAs cross back.",
        "One trade at a time, as stated; no session, trade cap or loss limit (Limits(99, False, False)); a cross while a "
        "trade is open is skipped. The book is flat by gold's day end (16:55 New York) like every book here.",
    ]))


# === GS120-1  Emanuele Calcina: New York 15-minute opening range (09:30-09:45); the first 5-minute close outside it, stop
#     on the far side, 2R; one trade a day, none after 12:00, out at 12:00 (list row 120, video dnNLX_1kBI8,
#     strategy 0) ========================================================================================================

def gs120_1(m, B, p, cache):
    b = B[5]
    ny = np.asarray(b.ny0, np.int64)
    c = np.asarray(b.c, float)
    H_all, L_all = np.asarray(m.h, float), np.asarray(m.l, float)
    ny_rows = np.asarray(m.ny, np.int64)
    out = []
    for d in range(len(b.b0)):
        ra, rz = int(m.d0[d]), int(m.d1[d])
        sel = np.flatnonzero((ny_rows[ra:rz] >= p["or_from_ny"]) & (ny_rows[ra:rz] < p["or_to_ny"]))
        if len(sel) < 10:
            continue                                  # a range with fewer than 10 of its 15 minutes of data
        H, L = float(H_all[ra + sel].max()), float(L_all[ra + sel].min())
        if not H > L:
            continue
        k_last = _last_row_before(m, d, p["last_ny"])
        if k_last is None:
            continue
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a, z):
            if not (p["or_to_ny"] <= ny[j] and ny[j] + 5 < p["last_ny"]):
                continue
            if int(b.i1[j]) >= k_last:
                break
            if c[j] > H:
                out.append(sig(b, j, 1, L, "GS120_LONG", info={"k_last": k_last, "or_hi": H, "or_lo": L}))
                break
            if c[j] < L:
                out.append(sig(b, j, -1, H, "GS120_SHORT", info={"k_last": k_last, "or_hi": H, "or_lo": L}))
                break
    return out


def gs120_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS120-1", name="Gold New York 15-minute opening range (09:30-09:45): the first 5-minute close outside it, stop on "
    "the far side, 2R; one trade a day, none after 12:00, out at 12:00",
    fn=gs120_1, ex=gs120_1_x, tfs=(1, 5), limits=Limits(1, False, False), chan="Emanuele Calcina", video="dnNLX_1kBI8",
    strategy=0, category="breakout",
    params={"or_from_ny": T(9, 30), "or_to_ny": T(9, 45), "last_ny": T(12, 0), "rr": 2.0},
    assume=[
        "The opening range is the high and low of the gold minutes from 09:30 to 09:44 New York (the first 15 minutes "
        "after the 09:30 stock open); a day with fewer than 10 of those minutes of data is not traded.",
        "The first 5-minute candle from 09:45 that closes above the range high (below the low) decides the day; the entry "
        "is at the next minute's open after that close (the video's example buys at the close), so the candle must end "
        "before 12:00 New York - a close at 12:00 or later is no trade.",
        "The stop is exactly the other side of the range (no buffer is stated) and the target 2R from the actual fill; a "
        "trade still open is closed at 12:00 New York (at the 11:59 minute's close).",
        "One trade a day, as stated (Limits(1)).",
    ]))


# === GS121-1  FX Playbook: 1-minute three candles of one colour each touching the outer Bollinger band, then a fourth
#     candle whose body engulfs all three; in at its close, stop just past it, 1:2 (list row 121, video CQzavwRc2Jk,
#     strategy 0) ========================================================================================================

def _rolling_std(x: np.ndarray, n: int) -> np.ndarray:
    """Population standard deviation of the last n values (NaN before n), in chunks to bound memory."""
    N = len(x)
    out = np.full(N, np.nan)
    if N < n:
        return out
    step = 200_000
    for s in range(n - 1, N, step):
        e = min(N, s + step)
        w = np.lib.stride_tricks.sliding_window_view(x[s - n + 1:e], n)
        out[s:e] = w.std(axis=1)
    return out


def _gs121_bb(b, p, cache):
    def calc():
        c = np.asarray(b.c, float)
        mid = I.sma(c, p["bb_n"])
        sd = _rolling_std(c, p["bb_n"])
        return mid + p["bb_k"] * sd, mid - p["bb_k"] * sd
    return _cached(cache, ("gsc_gs121_1_bb", 1, p["bb_n"], p["bb_k"]), calc)


def gs121_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 5:
        return []
    up_b, lo_b = _gs121_bb(b, p, cache)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day, np.int64)
    g, r = c > o, c < o
    with np.errstate(invalid="ignore"):
        t_lo = l <= lo_b                              # the candle touches the lower band
        t_hi = h >= up_b
    j = np.arange(3, N)
    same = (day[j - 3] == day[j])
    three_red = r[j - 3] & r[j - 2] & r[j - 1] & t_lo[j - 3] & t_lo[j - 2] & t_lo[j - 1]
    three_green = g[j - 3] & g[j - 2] & g[j - 1] & t_hi[j - 3] & t_hi[j - 2] & t_hi[j - 1]
    lo_close = np.minimum.reduce([c[j - 3], c[j - 2], c[j - 1]])
    hi_open = np.maximum.reduce([o[j - 3], o[j - 2], o[j - 1]])
    hi_close = np.maximum.reduce([c[j - 3], c[j - 2], c[j - 1]])
    lo_open = np.minimum.reduce([o[j - 3], o[j - 2], o[j - 1]])
    ok = _next_ok(b)[j] & same
    longs = ok & three_red & g[j] & (o[j] <= lo_close) & (c[j] >= hi_open)
    shorts = ok & three_green & r[j] & (o[j] >= hi_close) & (c[j] <= lo_open)
    out = []
    for k in np.flatnonzero(longs):
        k = int(j[k])
        out.append(sig(b, k, 1, float(l[k]) - TICK, "GS121_LONG"))
    for k in np.flatnonzero(shorts):
        k = int(j[k])
        out.append(sig(b, k, -1, float(h[k]) + TICK, "GS121_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs121_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS121-1", name="Gold 1-minute three red (green) candles each touching the lower (upper) Bollinger band, then a "
    "fourth candle whose body engulfs all three; in at its close, stop one tick past it, 1:2",
    fn=gs121_1, ex=gs121_1_x, tfs=(1,), limits=Limits(99, False, False), chan="FX Playbook", video="CQzavwRc2Jk",
    strategy=0, category="scalping",
    params={"bb_n": 20, "bb_k": 2.0, "rr": 2.0},
    assume=[
        "The Bollinger Bands' settings are not stated: TradingView's default, 20 closes and 2 standard deviations "
        "(population), on the continuous 1-minute chart.",
        "'Three candles in one direction touching or near the outer band' is three consecutive red candles (close below "
        "the open) each with its low at or below the lower band - 'near' has no size, so a touch is required of all "
        "three - for a buy; three green candles each reaching the upper band for a sell.",
        "'The fourth candle engulfs all three' is the next candle, of the other colour, whose body covers all three "
        "bodies: for a buy it opens at or below the lowest close of the three and closes at or above their highest open "
        "(mirrored for a sell); the four candles are on one gold day.",
        "Entry is at the next minute's open after the fourth candle closes; the stop is one tick ($0.01) past that candle "
        "(below its low for buys, above its high for sells; 'just beyond' has no size).",
        "'1:2 or 1:3' takes the first stated, 1:2 (he used it on every trade): 2R from the actual fill.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99, False, "
        "False)).",
    ]))


# === GS125-1  Trading Learners: 1-minute previous-day low (high) sweep - below the low, the first green candle, then a
#     green candle whose body closes above the earlier green(s); stop past the lower of the first green and the candle
#     before it; target the swing the fall came from; re-entries only past each new low by $20; two losses end the day
#     (list row 125, video Vcp6LYSA5oE, strategy 0) ===================================================================

def gs125_1(m, B, p, cache):
    b = B[1]
    D = _daily(m, cache)
    o, h, l, c = (np.asarray(x, float).tolist() for x in (b.o, b.h, b.l, b.c))
    ok = _next_ok(b).tolist()
    Dh, Dl = np.asarray(D.h, float), np.asarray(D.l, float)
    nmax = int(p["max_run_bars"])
    out = []
    for d in range(1, min(len(b.b0), len(Dh))):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 3 or not Dh[d - 1] > Dl[d - 1]:
            continue
        for side in (1, -1):
            level = float(Dl[d - 1] if side > 0 else Dh[d - 1])
            first = True             # the next pattern is the first of the day (at the previous day's level)
            armed = False            # price has traded beyond the level
            tgt_from = a             # where the search for the swing the move came from starts
            tgt = float("nan")
            run = []                 # the candles of the current run of the trade's colour
            ext = float("inf") if side > 0 else float("-inf")      # the day's lowest low (highest high) so far
            for j in range(a, z):
                ext = min(ext, l[j]) if side > 0 else max(ext, h[j])
                beyond = (l[j] < level) if side > 0 else (h[j] > level)
                if not armed and beyond:
                    armed, run = True, []
                    seg_h, seg_l = h[tgt_from:j], l[tgt_from:j]
                    tgt = (max(seg_h) if side > 0 else min(seg_l)) if j > tgt_from else float("nan")
                if not armed:
                    continue
                col = 1 if c[j] > o[j] else (-1 if c[j] < o[j] else 0)
                if col != side:
                    run = []                                   # an opposite (or flat) candle voids the run
                    continue
                if not run:
                    if beyond:
                        run = [j]                              # the first candle of the trade's colour, past the level
                    continue
                ref = max(h[k] for k in run) if side > 0 else min(l[k] for k in run)
                if (c[j] - ref) * side > 0:                    # the body closes past every earlier candle of the run
                    f = run[0]
                    if side > 0:
                        stop = (min(l[f - 1], l[f]) if f > a else l[f]) - TICK
                    else:
                        stop = (max(h[f - 1], h[f]) if f > a else h[f]) + TICK
                    far = first or (level - c[j]) * side >= p["reentry_min_usd"]
                    if far and ok[j] and tgt == tgt and (tgt - c[j]) * side > 0:
                        out.append(sig(b, j, side, stop, "GS125_" + ("LONG" if side > 0 else "SHORT"), target_px=tgt,
                                       info={"level": level, "first": first}))
                    level, first, armed, run, tgt_from = ext, False, False, [], j + 1
                elif len(run) + 1 < nmax:
                    run.append(j)
                else:
                    run = []                                   # three candles without a body break: void
    return sorted(out, key=lambda s: (s.k, s.side))


def gs125_1_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="GS125-1", name="Gold 1-minute previous-day low (high) sweep: two green (red) candles, the second's body closing "
    "past the first's high (low); stop past the lower (higher) of the first candle and the one before it; target the "
    "swing the move came from; two losses end the day",
    fn=gs125_1, ex=gs125_1_x, tfs=(1,), limits=Limits(99, False, False, 2), chan="Trading Learners", video="Vcp6LYSA5oE",
    strategy=0, category="scalping",
    params={"reentry_min_usd": 20.0, "max_run_bars": 3},
    assume=[
        "The previous day's high and low are those of the previous gold day (17:00 to 17:00 New York, the daily candle "
        "the data has), and the trades run on the gold day's 1-minute candles; buys and sells are followed separately.",
        "Buys: once price trades below the level, the first green candle (close above its open) whose low is below the "
        "level starts a run; when a later green candle of the run closes above the highest high of the earlier ones (the "
        "second candle, or a third when the second did not - the video's 'it must break both'), entry is at the next "
        "minute's open after that close. A red or flat candle voids the run, and three greens without such a close void "
        "it too; sells mirror it above the previous day's high with red candles.",
        "The stop is one tick ($0.01) below the lower of the first green candle and the candle before it (the video's "
        "'whichever of the two is lower'), one tick above the higher of the two for sells.",
        "The target is 'the swing high the fall started from', read as the highest high from the day's start (for a "
        "re-entry, from the last pattern) up to the candle that broke the level (the lowest low for sells), fixed at the "
        "entry; a pattern whose target is not beyond its entry is not traded, and an open trade that reaches neither stop "
        "nor target is closed at the gold day's end like every book here (the video just holds).",
        "After each completed pattern (traded or not) the level becomes the day's lowest low so far (highest high for "
        "sells) - 'the new low' - and the next trade needs price to break it again; such a re-entry needs its entry close "
        "at least $20 past that new low (the first figure of the video's '$20-25'; '$10-15 away' is avoided), while the "
        "first trade at the previous day's level has no distance rule, as the video says.",
        "Two losses end the day (Limits' max_stops_per_day = 2). The video allows a third loss after a winning or "
        "part-booked trade; the engine's daily limit cannot see that, so it is not modelled.",
        "Partial exits 'at a clear liquidity' are judged by eye and are not coded; no session is stated, so setups run "
        "all gold day, one position at a time.",
    ]))


# === GS127-1  Beyond the Markets: 1-minute $10 level breakaway - two closes outside the $1 box of a touched $10 level
#     with the 1/5/15/60-minute candles agreeing, a limit at the box edge for 15 candles (missed if $3 is reached first);
#     stop $3, stop to entry at $3, out at $6 (list row 127, video 8Cw9xspWygE, strategy 0) ======================

def gs127_1(m, B, p, cache):
    b = B[1]
    N = len(b.c)
    if N < 3:
        return []
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    k1 = np.asarray(b.i1, np.int64)
    up4 = c > o
    dn4 = c < o
    for tf in (5, 15, 60):
        bt = B[tf]
        q = np.searchsorted(np.asarray(bt.i0, np.int64), k1, "right") - 1      # the forming tf candle at each minute
        q = np.clip(q, 0, len(bt.o) - 1)
        topen = np.asarray(bt.o, float)[q]
        up4 &= c > topen
        dn4 &= c < topen
    ny = np.asarray(b.ny0, np.int64)
    news = np.zeros(N, bool)
    for t in (p["news1_ny"], p["news2_ny"]):
        news |= np.abs(ny - t) <= p["news_window_min"]
    ok = _next_ok(b)
    step, box = p["level_step_usd"], p["box_usd"]
    hl, ll, cl = h.tolist(), l.tolist(), c.tolist()
    day = np.asarray(b.day, np.int64).tolist()
    up4l, dn4l, newsl, okl = up4.tolist(), dn4.tolist(), news.tolist(), ok.tolist()
    out = []
    lvl = None               # the $10 level whose box is live
    first = 0                # +1 / -1: the previous candle closed above / below the box (the first close outside)
    idea = None              # (side, limit price, exit-one price, idea start bar, group) while orders are offered
    for j in range(N):
        if j and day[j] != day[j - 1]:
            lvl, first, idea = None, 0, None
        # the idea's resting limit: offered one minute at a time while it is neither filled nor missed
        if idea is not None:
            side, px, x1, j0, grp = idea
            if j > j0:
                if (ll[j] <= px) if side > 0 else (hl[j] >= px):
                    idea = None                                  # reached the limit: filled (or refused) here
                elif (hl[j] >= x1) if side > 0 else (ll[j] <= x1):
                    idea = None                                  # exit one reached before the fill: missed
            if idea is not None:
                if j - j0 < p["expire_bars"] and okl[j]:
                    out.append(sig(b, j, side, px - side * p["stop_usd"], "GS127_" + ("LONG" if side > 0 else "SHORT"),
                                   entry_limit=px, expire_k=int(k1[j + 1]),
                                   info={"stop_dist": p["stop_usd"], "group": grp, "level": px - side * box}))
                else:
                    idea = None
        # a touched $10 level draws its box (the one nearest the close when a candle spans several)
        lo_lv, hi_lv = np.ceil(ll[j] / step) * step, np.floor(hl[j] / step) * step
        if lo_lv <= hi_lv:
            near = round(cl[j] / step) * step
            lvl, first = float(min(max(near, lo_lv), hi_lv)), 0
        if lvl is None:
            continue
        out_side = 1 if cl[j] > lvl + box else (-1 if cl[j] < lvl - box else 0)
        if first and out_side == first:
            side = first
            first = 0
            agree = up4l[j] if side > 0 else dn4l[j]
            if idea is None and agree and not newsl[j] and okl[j]:
                px = lvl + side * box
                grp = f"GS127{int(b.t0[j])}{'L' if side > 0 else 'S'}"
                idea = (side, px, px + side * p["exit1_usd"], j, grp)
                out.append(sig(b, j, side, px - side * p["stop_usd"], "GS127_" + ("LONG" if side > 0 else "SHORT"),
                               entry_limit=px, expire_k=int(k1[j + 1]),
                               info={"stop_dist": p["stop_usd"], "group": grp, "level": lvl}))
                lvl = None                                   # the box is spent; a new touch draws the next one
        else:
            first = out_side
    return out


def gs127_1_x(m, B, p, cache):
    return XExits(target_r=None, target_abs=p["exit2_usd"], be_at_abs=p["exit1_usd"])


RECORDS.append(dict(
    sid="GS127-1", name="Gold 1-minute $10 level breakaway: two closes outside the $1 box of a touched $10 level with the "
    "1/5/15/60-minute candles agreeing, a limit at the box edge for 15 candles; stop $3, stop to entry at $3, out at $6",
    fn=gs127_1, ex=gs127_1_x, tfs=(1, 5, 15, 60), limits=Limits(99, False, False), chan="Beyond the Markets",
    video="8Cw9xspWygE", strategy=0, category="scalping",
    params={"level_step_usd": 10.0, "box_usd": 1.0, "stop_usd": 3.0, "exit1_usd": 3.0, "exit2_usd": 6.0,
            "expire_bars": 15, "news1_ny": T(8, 30), "news2_ny": T(9, 30), "news_window_min": 5},
    assume=[
        "A level is a multiple of $10; a 1-minute candle whose range touches it draws its box, $1 either side (when one "
        "candle spans several levels, the one nearest its close), and a later touch of a level replaces the box.",
        "The touching candle's own close counts as the first close outside the box; the idea comes when the very next "
        "candle also closes outside on the same side; a close back inside resets the count, a close on the other side "
        "starts a new count there.",
        "'All four timeframes agree' reads the candles as they stand at the second close ('as it stands right now'): the "
        "1-minute candle itself and the forming 5, 15 and 60-minute candles must all be up (price above their opens) for "
        "a buy, all down for a sell; any other mix is no trade.",
        "The entry is a limit at the box edge ($1 above the level for buys, $1 below for sells), offered for the next 15 "
        "one-minute candles, one minute at a time, and withdrawn once price reaches it or once exit one (the box edge + "
        "$3) is reached first - the video's 'missed' rule; one trade per idea and one idea at a time; a box is spent "
        "once it gives an idea.",
        "A pip is 10 cents on gold, as the video says: the stop is $3 from the actual fill, the stop moves to the entry "
        "when price is $3 in favour (exit one), and the trade exits at $6 (exit two); whether part is booked at exit one "
        "is 'up to you', so nothing is booked there.",
        "'No new idea around 08:30 and 09:30 New York' has no width: no idea from a 1-minute candle starting within 5 "
        "minutes of either time.",
        "One trade at a time, as stated; no daily cap (Limits(99, False, False)).",
    ]))
