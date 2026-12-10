"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 1 - strategies GS04-1, GS14-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import math

import numpy as np

from g50_common import I, TICK, YI, XExits, _cached, _swings, sig
from yt_engine import Limits

RECORDS = []


def _prev_beyond(x, side: int) -> np.ndarray:
    """Per bar i: the last bar k < i with x[k] > x[i] (side +1) or x[k] < x[i] (side -1); -1 if none. Reads bars <= i."""
    xs = np.asarray(x, float).tolist()
    out = [-1] * len(xs)
    st: list = []
    for i, v in enumerate(xs):
        if side > 0:
            while st and xs[st[-1]] <= v:
                st.pop()
        else:
            while st and xs[st[-1]] >= v:
                st.pop()
        out[i] = st[-1] if st else -1
        st.append(i)
    return np.asarray(out, np.int64)


def _next_same_day(b) -> list:
    """Per bar: the next bar is in the same gold day (an order placed at this bar's close has a row to fill on)."""
    day = np.asarray(b.day)
    return np.r_[day[1:] == day[:-1], False].tolist()


# === GS04-1  AM Trading Tips: 5-minute 50 MA pullback - in a lower-high / lower-low downtrend below the 50 MA, a
#     pullback up into a broken swing low or the MA, one or two bearish candles closing back below it; stop above the
#     level (and the MA when tested), target the low the pullback started from (mirror for buys)
#     (list row 4, video kVBgzGtYWbc, strategy 0) =====================================================================

def gs04_1(m, B, p, cache):
    tf = p["tf"]
    b = B[tf]
    n = p["swing_n"]
    N = len(b.c)
    if N < 4:
        return []
    o = np.asarray(b.o, float).tolist()
    h = np.asarray(b.h, float)
    l = np.asarray(b.l, float)
    c = np.asarray(b.c, float).tolist()
    ma = _cached(cache, ("gsc_gs04_1_sma", tf, p["ma_len"]), lambda: I.sma(np.asarray(b.c, float), p["ma_len"])).tolist()
    hv, _hi, lv, _li, phv, plv = (np.asarray(x).tolist() for x in _swings(b, cache, ("gsc_gs04_1", tf), n))
    pg = _cached(cache, ("gsc_gs04_1_prevhi", tf), lambda: _prev_beyond(h, 1))      # last earlier bar with a higher high
    ps = _cached(cache, ("gsc_gs04_1_prevlo", tf), lambda: _prev_beyond(l, -1))     # last earlier bar with a lower low
    hl, ll = h.tolist(), l.tolist()
    nxt = _next_same_day(b)
    isfin = math.isfinite
    out = []
    last = {1: -1, -1: -1}                    # the last signal bar per side: a new signal needs a new touch after it
    for j in range(2, N - 1):
        if not nxt[j]:
            continue
        mj = ma[j]
        if not isfin(mj):
            continue
        for side in (-1, 1):
            if side < 0:
                # condition 1: a lower high and a lower low (confirmed swings); 2: below the 50 MA; a bearish close
                if not (hv[j] < phv[j] and lv[j] < plv[j]) or not (c[j] < o[j] and c[j] < mj):
                    continue
            else:
                if not (hv[j] > phv[j] and lv[j] > plv[j]) or not (c[j] > o[j] and c[j] > mj):
                    continue
            ref = math.nan                    # the highest (lowest) broken level the confirming close rejected
            ma_hit = False
            for t in (j - 1, j):              # the touching candle: the confirming candle itself or the one before it
                if t <= last[side]:
                    continue
                if side < 0:
                    for L in (lv[t - 1], plv[t - 1]):          # the last two swing lows known before the touch
                        if c[t - 1] < L <= hl[t] and c[j] < L and (not isfin(ref) or L > ref):
                            ref = L
                    if c[t - 1] < ma[t - 1] and hl[t] >= ma[t]:
                        ma_hit = True
                else:
                    for L in (hv[t - 1], phv[t - 1]):
                        if c[t - 1] > L >= ll[t] and c[j] > L and (not isfin(ref) or L < ref):
                            ref = L
                    if c[t - 1] > ma[t - 1] and ll[t] <= ma[t]:
                        ma_hit = True
            if ma_hit:
                ref = mj if not isfin(ref) else (max(ref, mj) if side < 0 else min(ref, mj))
            if not isfin(ref):
                continue
            stop = ref + TICK if side < 0 else ref - TICK
            # target: the low (high) the pullback started from - the extreme since price was last beyond the pullback's top
            if side < 0:
                top = j if hl[j] > hl[j - 1] else j - 1
                a = int(pg[top])
                if a < 0 or a + 1 >= top:
                    continue
                tgt = float(l[a + 1:top].min())
                if not tgt < c[j]:
                    continue
            else:
                top = j if ll[j] < ll[j - 1] else j - 1
                a = int(ps[top])
                if a < 0 or a + 1 >= top:
                    continue
                tgt = float(h[a + 1:top].max())
                if not tgt > c[j]:
                    continue
            out.append(sig(b, j, side, float(stop), "GS041_" + ("LONG" if side > 0 else "SHORT"), target_px=tgt,
                           info={"level": float(ref), "ma_tested": ma_hit}))
            last[side] = j
    return sorted(out, key=lambda s: (s.k, s.side))


def gs04_1_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="GS04-1", name="Gold 5-minute pullback in a lower-high / lower-low trend below the 50 MA into a broken swing low "
    "or the MA, one or two bearish candles closing back below it; stop above the level and the MA, target the low the "
    "pullback started from (mirror for buys)",
    fn=gs04_1, ex=gs04_1_x, tfs=(5,), limits=Limits(99, False, False), chan="AM Trading Tips", video="kVBgzGtYWbc",
    strategy=0, category="scalping",
    params={"tf": 5, "ma_len": 50, "swing_n": 2},
    assume=[
        "The '50 moving average' has no stated type or source: a simple moving average of the 5-minute closes (TradingView's default 'MA').",
        "His support / resistance zone indicator's formula is not given, so levels and swings come from confirmed 2-bar fractals (Williams' default: a high above the two candles on each side, a low below them), each known two candles after it.",
        "Downtrend = the last two confirmed swing highs falling and the last two confirmed swing lows falling (a lower high and a lower low) at the confirming candle; uptrend mirrored. It holds until a higher swing high is confirmed (the reading's 'until price makes a higher high', in confirmed swings), so a rally above the MA inside it is still a pullback.",
        "The levels are the last two confirmed swing lows known before the touching candle (the lows the trend reads); one is a broken support turned resistance when the candle before the touch closed below it (a role flip: a later close back above turns it into support again). Buys use the last two swing highs, closed above. His verified / weak / untested labels are not modelled.",
        "'Pulls back up into' a level or the MA = a candle whose high reaches it (high at or above it, no tolerance) after the candle before it closed below it.",
        "'One or two bearish candles rejecting it with a close' = the confirming candle is bearish (close below open) and closes below the touched level or MA (and below the 50 MA); it is the touching candle itself (one candle) or the candle right after it (two candles - which also takes trade 1's shape, one candle closing above and the next closing back below). One signal per touch; later retests of the same level may trade again (the reading's re-entry note).",
        "Sell (buy) at the next 5-minute candle's open (the next minute row) after the confirming close; no session is stated, so any hour of the gold day, but never on the day's last candle (no row left to fill). Swings, levels and the MA run over the continuous 5-minute series across the 17:00 New York day roll.",
        "Stop one tick above the highest broken level the confirming close rejected; when the MA was touched, one tick above the higher of that level and the MA's value at the confirming candle ('above the level and above the moving average' in the worked trades). 'With room' is not measured, so the buffer is one tick.",
        "Target (an I rule from the worked trades): the low the pullback started from = the lowest low between the last earlier candle whose high exceeded the pullback's top (the higher of the confirming candle and the candle before it) and that top. The video says 'the next verified support below', which its trades put at that low ('the low price just came from'); no trade when the confirming close is already at or below it or no such low exists.",
        "No minimum reward (he takes about 1:1 setups and never stretches the target); no trailing and no break-even - stop and target are left alone (stated).",
        "His loss lesson (a pullback reaching only the level while the MA is untested) is a note, not a filter: the stated rule says either the level or the MA works.",
        "No maximum trades or daily stop is stated: Limits(99) - one position at a time, no daily cap.",
    ]))


# === GS14-1  RSI Pro: 5-minute Fibonacci 50 / 61.8 pullback of the larger swing, RSI 14 turning back, a strong
#     large-body candle; stop past the pullback low, target the previous swing high, at least 1:1.5 (mirror for sells)
#     (list row 14, video s8WMKCBMH4I, strategy 0) ====================================================================

def gs14_1(m, B, p, cache):
    tf = p["tf"]
    b = B[tf]
    n = p["swing_n"]
    N = len(b.c)
    if N < n + 4:
        return []
    o = np.asarray(b.o, float)
    h = np.asarray(b.h, float)
    l = np.asarray(b.l, float)
    c = np.asarray(b.c, float)
    up, dn = _cached(cache, ("gsc_gs14_1_frac", tf, n), lambda: YI.fractals(b, n))
    r = _cached(cache, ("gsc_gs14_1_rsi", tf, p["rsi_len"]), lambda: I.rsi(c, p["rsi_len"]))
    # RSI turning: higher (lower) than on the previous bar right after a lower (higher) bar; latest turn bar per bar
    tu = np.zeros(N, bool)
    td = np.zeros(N, bool)
    tu[2:] = (r[2:] > r[1:-1]) & (r[1:-1] < r[:-2])
    td[2:] = (r[2:] < r[1:-1]) & (r[1:-1] > r[:-2])
    idx = np.arange(N)
    last_tu = np.maximum.accumulate(np.where(tu, idx, -1)).tolist()
    last_td = np.maximum.accumulate(np.where(td, idx, -1)).tolist()
    # a strong candle: body at least body_min of the range, the close within close_zone of the range from its extreme
    rg = h - l
    with np.errstate(invalid="ignore", divide="ignore"):
        bull = (rg > 0) & (c > o) & (c - o >= p["body_min"] * rg) & (h - c <= p["close_zone"] * rg)
        bear = (rg > 0) & (c < o) & (o - c >= p["body_min"] * rg) & (c - l <= p["close_zone"] * rg)
    bull, bear = bull.tolist(), bear.tolist()
    upl, dnl = up.tolist(), dn.tolist()
    hl, ll, cl = h.tolist(), l.tolist(), c.tolist()
    nxt = _next_same_day(b)
    f50, min_rr = p["fib_50"], p["min_rr"]
    out = []
    for side in (1, -1):
        mv = None                 # the active move: [anchor, extreme, extreme bar, 50% line, pullback extreme, its bar]
        anchors: list = []        # the last two confirmed opposite swings (bar, value): lows for buys, highs for sells
        for j in range(N):
            q = j - n
            if q >= 0:
                # pivots confirmed by this bar's close (a pivot of n is known n bars after it)
                if (dnl[q] if side > 0 else upl[q]):
                    anchors = (anchors + [(q, ll[q] if side > 0 else hl[q])])[-2:]
                if (upl[q] if side > 0 else dnl[q]):
                    ext = hl[q] if side > 0 else ll[q]
                    if mv is None or (ext - mv[1]) * side > 0:
                        anc = next((v for (k, v) in reversed(anchors) if k < q), None)
                        mv = None
                        if anc is not None and (ext - anc) * side > 0:
                            # the candles between the swing and its confirmation are already known: the pullback so far
                            seg_c = c[q + 1:j]
                            dead = bool(np.any(seg_c < anc)) if side > 0 else bool(np.any(seg_c > anc))
                            if not dead:
                                lvl = ext - f50 * (ext - anc)               # the 50% line of the move
                                seg = l[q + 1:j] if side > 0 else h[q + 1:j]
                                if len(seg):
                                    rev = seg[::-1]
                                    at = len(seg) - 1 - int(np.argmin(rev) if side > 0 else np.argmax(rev))
                                    pe, pk = float(seg[at]), q + 1 + at   # the extreme and the latest candle that made it
                                else:
                                    pe, pk = (math.inf if side > 0 else -math.inf), q
                                mv = [anc, ext, q, lvl, pe, pk]
            if mv is None or j <= mv[2]:
                continue
            anc, ext, _s, lvl, pe, pk = mv
            # the setup ends on a close beyond the anchoring swing, or on a new extreme beyond the move's (a new move)
            if (cl[j] < anc or hl[j] > ext) if side > 0 else (cl[j] > anc or ll[j] < ext):
                mv = None
                continue
            reached = pe <= lvl if side > 0 else pe >= lvl
            turned = (last_tu[j - 1] if side > 0 else last_td[j - 1]) >= pk
            if reached and turned and (bull[j] if side > 0 else bear[j]) and nxt[j]:
                stop = (min(pe, ll[j]) - TICK) if side > 0 else (max(pe, hl[j]) + TICK)
                entry_ref = cl[j]
                risk = (entry_ref - stop) * side
                reward = (ext - entry_ref) * side
                mv = None                                    # the setup is taken, or skipped under 1:1.5
                if risk > 0 and reward >= min_rr * risk:
                    out.append(sig(b, j, side, float(stop), "GS141_" + ("LONG" if side > 0 else "SHORT"),
                                   target_px=float(ext), info={"fib_50": float(lvl), "anchor": float(anc)}))
                continue
            # the pullback's extreme so far (the latest bar that made it)
            if (ll[j] <= pe) if side > 0 else (hl[j] >= pe):
                mv[4], mv[5] = (ll[j] if side > 0 else hl[j]), j
    return sorted(out, key=lambda s: (s.k, s.side))


def gs14_1_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="GS14-1", name="Gold 5-minute Fibonacci pullback: the larger swing's 50% / 61.8% reached, RSI 14 turning back, "
    "then a strong large-body candle; stop past the pullback low, target the previous swing high, at least 1:1.5 "
    "(mirror for sells)",
    fn=gs14_1, ex=gs14_1_x, tfs=(5,), limits=Limits(99, False, False), chan="RSI Pro", video="s8WMKCBMH4I", strategy=0,
    category="scalping",
    params={"tf": 5, "fib_50": 0.5, "fib_618": 0.618, "rsi_len": 14, "min_rr": 1.5, "swing_n": 5, "body_min": 0.5,
            "close_zone": 0.25},
    assume=[
        "The video allows the 3 or 5-minute chart; 5 minutes, its stated chart and its examples', is coded.",
        "Swings are confirmed 5-bar fractals (a high above the five candles on each side, a low below them), each known five candles after it; the video gives no swing size, and five bars a side (larger than the two-bar swings used elsewhere in this study) keeps the 'larger move' from being a two-candle wiggle; 'strong move' and 'important resistance area' are not measured, so any such swing counts.",
        "The larger move up = from the last confirmed swing low before the last confirmed swing high to that high (mirrored for sells). It starts when the swing high is confirmed; a lower swing high inside the pullback keeps the larger move, a higher one starts a new move. No bar-count window: the setup ends on a close below the anchoring swing low, a high above the move's high (a new high first), a trade, or a failed 1:1.5 check.",
        "'Reaches the 50-61.8% zone' = a pullback low at or below the 50% line (high - 0.5 x the move); any depth counts while no candle closes below the swing low, so 61.8% marks the zone on the chart but is not a limit. The 78.6% line is drawn in the video but given no rule, so it is not coded.",
        "RSI 14 (Wilder's smoothing, closes). 'Stops falling and turns up' = RSI higher than on the previous candle right after a lower one (the previous candle's RSI below the one before it), on or after the candle that made the pullback's lowest low so far and before the confirmation candle (the stated order: the candle comes after the Fibonacci and RSI conditions). No RSI level is required (stated).",
        "'Strong bullish candle, large body, closes near its high' = a green candle whose body is at least half its range (the 'strong body' of XS-05 and YS-19) and whose close is in the top quarter of its range (YP-04's 'closes in the top 25%'); it is not compared with the previous candle (the video's quiz leaves that open). Bearish mirrored.",
        "Entry at the next 5-minute candle's open (the next minute row) after the confirmation candle closes; never on the gold day's last candle. Swings, RSI and setups run over the continuous 5-minute series across the 17:00 New York day roll; no session is stated, so any hour.",
        "Stop one tick below the pullback's lowest low including the confirmation candle (the 'recent swing low' and the reaction area; the buffer 'room to breathe' is not measured).",
        "Target (an I rule): the previous swing high = the top of the measured move (the Fibonacci 100% line), a fixed price; no trailing or break-even (none stated).",
        "The 1:1.5 minimum is checked with the confirmation candle's close as the entry: no trade when (target - close) < 1.5 x (close - stop); a skipped setup is dropped ('we skip the setup').",
        "One trade per move (re-entry is not stated). No maximum trades or daily stop is stated: Limits(99) - one position at a time, no daily cap.",
    ]))
