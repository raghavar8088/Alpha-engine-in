"""Index option buying, Version 2, set 01 of the 20-set plan (13 Dec 2026): Neeraj Joshi's playlists "Options Trading
for Beginners (FREE COURSE)" and "Trading Strategies", coded on the recorded NIFTY option chain exactly as batches 2-3:
index-chart rules decided minute by minute on the recorder's own NIFTY prints with the candles known closed at that
minute; every order decided at minute t fills at the next recorded minute, buys at the ask, sales at the bid. Rules are
in iv_spec_s01.json (E = stated in the video, I = inferred, A = our assumption). Each record says where its rules come
from: "creator" (the video states entry, stop and exit), "completed" (a real method whose missing or eyeballed piece WE
completed with the plan's fixed defaults, the owner's ask) or "moved" (shown on stocks or Bank Nifty, moved to NIFTY).
This file is the code of those rules, version v1.

iv_opt.context_fns imports this file's CTX_FN (iv_opt.set_modules); iv_strategies registers its SET_META.
"""

from __future__ import annotations

import numpy as np

import yc_ind as I
import ze_more9 as X9
import ze_opt as O
from iv_b3 import (_atr_trail, _break_after, _camarilla, _cci, _classic, _cpr, _donchian, _leg_atm, _leg_key, _next_close,
                   _orb, _pivot_levels, _place2, _place3, _prem_exit, _prem_key, _prev_hlc, _willr, _wma)
from iv_opt import (B2_LAST_ENTRY, MIN_RISK_FRAC, OPT_STEP, T, _atm, _atm_leg, _bar_at, _bars, _closed_today, _first,
                    _ibars, _idx, _ist_min, _key, _leg, _legs_of, _mids, _minute_vol, _pick, _row_from, _series,
                    _session_vwap_bars, _spot_exit, _unit, ask, bid, mid)
from yc_common import ctx, sig
from yc_engine import XExits
from ze_common import sorted_out
from ze_more4 import _cached, _fin  # noqa: F401

SET_ID = "S01"


# ── candle patterns: the plan's standard definitions (READ_BRIEF.md DEFAULTS), the same in every set ───────────────────
# All take arrays (o, h, l, c) of CLOSED candles and return a boolean array; candles here are built from one NIFTY print
# a minute, so on 5 minutes and up a candle's high / low are the highest / lowest print, not the exchange's tick extremes.

def _rng(o, h, l, c):
    return np.maximum(np.asarray(h, float) - np.asarray(l, float), 1e-9)


def _body(o, c):
    return np.abs(np.asarray(c, float) - np.asarray(o, float))


def _hammer(o, h, l, c):
    """Lower wick >= 2x the body, upper wick <= 25% of the range (colour free)."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    lw = np.minimum(o, c) - l
    uw = h - np.maximum(o, c)
    return (lw >= 2 * np.maximum(b, 1e-9)) & (uw <= 0.25 * _rng(o, h, l, c))


def _star(o, h, l, c):
    """Shooting star / inverted hammer shape: upper wick >= 2x the body, lower wick <= 25% of the range."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    uw = h - np.maximum(o, c)
    lw = np.minimum(o, c) - l
    return (uw >= 2 * np.maximum(b, 1e-9)) & (lw <= 0.25 * _rng(o, h, l, c))


def _doji(o, h, l, c, frac: float = 0.10):
    """Body <= 10% of the range."""
    return _body(o, c) <= frac * _rng(o, h, l, c)


def _marubozu(o, h, l, c, frac: float = 0.10):
    """Both wicks <= 10% of the range."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    r = _rng(o, h, l, c)
    return ((h - np.maximum(o, c)) <= frac * r) & ((np.minimum(o, c) - l) <= frac * r)


def _engulf(o, h, l, c, side: int):
    """Bullish (side +1) / bearish (-1) engulfing at bar j: today's body covers the previous candle's body, colours
    opposite. Bar 0 is never one."""
    o, c = np.asarray(o, float), np.asarray(c, float)
    out = np.zeros(len(c), bool)
    if len(c) < 2:
        return out
    po, pc = o[:-1], c[:-1]
    co, cc = o[1:], c[1:]
    if side > 0:
        out[1:] = (pc < po) & (cc > co) & (co <= pc) & (cc >= po)
    else:
        out[1:] = (pc > po) & (cc < co) & (co >= pc) & (cc <= po)
    return out


def _inside(h, l):
    """Inside bar: high <= the previous high and low >= the previous low."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    out = np.zeros(len(h), bool)
    out[1:] = (h[1:] <= h[:-1]) & (l[1:] >= l[:-1])
    return out


def _fractals(h, l, k: int = 2):
    """5-bar fractals (k = 2 each side) known WITHOUT look-ahead: (hi_val, lo_val) arrays where index j holds the most
    recent fractal high / low confirmed by the close of bar j (a fractal at q is known at q + k)."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    n = len(h)
    hv, lv = np.full(n, np.nan), np.full(n, np.nan)
    last_h = last_l = np.nan
    for j in range(n):
        q = j - k
        if q - k >= 0:
            if h[q] > h[q - k:q].max() and h[q] >= h[q + 1:j + 1].max():
                last_h = h[q]
            if l[q] < l[q - k:q].min() and l[q] <= l[q + 1:j + 1].min():
                last_l = l[q]
        hv[j], lv[j] = last_h, last_l
    return hv, lv


def _trend50(c, n: int = 50):
    """+1 above its 50 EMA, -1 below (the plan's default for a 'trend' judged by eye); 0 while the EMA warms up."""
    c = np.asarray(c, float)
    e = I.ema(c, n)
    out = np.where(c > e, 1, np.where(c < e, -1, 0))
    out[:n] = 0
    return out


# ── NJO-01 Neeraj joshi: the PCR band of NIFTY's weekly chain at each 5-minute close, call at 1.00-1.30, put at 0.70-1.00 ─
META_NJO01 = dict(sid="NJO-01", name="PCR band of NIFTY's weekly chain on 5 minutes: put OI / call OI (strikes ATM +-600) of 1.00-1.30 "
                  "buys the ATM call, 0.70 to under 1.00 the ATM put; stop the last 5 candles' low (high), target 1:2, 3 a day",
                  chan="Neeraj joshi", video="u8uv0h44O6A", tfs=(1,), limits="L3", origin="completed")

NJO01_BULL = (1.00, 1.30)          # "between 1 to 1.3": the market moving up, may continue (15:30) - calls
NJO01_BEAR = (0.70, 1.00)          # "between 0.7 to 1": the market moving down (15:57) - puts; 1.00 itself is bullish (A)
NJO01_WIDTH = 12                   # strikes ATM-600 .. ATM+600 in steps of 50 (A: the desk's chain, not NSE's whole chain)
NJO01_MIN_STRIKES = 20             # at least 20 strikes with OI on each side, else no decision at that close (A)


def _njo01_pcr(day, d):
    """The put-call ratio at snapshot d: the sum of put OI over the sum of call OI (14:57) of the current weekly expiry's
    strikes ATM-600 .. ATM+600 (ATM at d), each OI read at d (NaN skipped); None when either side has fewer than 20
    strikes with OI or the call OI is not positive."""
    if not day.exp:
        return None
    atm = _atm(day, d)
    if not np.isfinite(atm):
        return None
    exp0 = day.exp[0]                                  # the current weekly expiry, expiry day included (A)
    tot = {"C": 0.0, "P": 0.0}
    cnt = {"C": 0, "P": 0}
    for k in range(-NJO01_WIDTH, NJO01_WIDTH + 1):
        strike = float(atm + k * OPT_STEP)
        for cp in ("C", "P"):
            a = day.q.get((exp0, strike, cp))
            if a is None or d >= len(a):
                continue
            v = float(a[d, 3])                         # open interest, column 3
            if not np.isfinite(v):
                continue
            tot[cp] += v
            cnt[cp] += 1
    if cnt["C"] < NJO01_MIN_STRIKES or cnt["P"] < NJO01_MIN_STRIKES or not tot["C"] > 0:
        return None
    return tot["P"] / tot["C"]


def _njo01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5-minute candles (A: the plan's default timeframe)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes 09:20-15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        pcr = _njo01_pcr(day, d)                       # read at each 5-minute close (A)
        if pcr is None:
            continue
        # a state, not an event: while flat, a close inside a band buys its side (15:30, 15:57); above 1.30 (15:46) and
        # below 0.70 (16:06) only a chance of reversal with no timing: no trade (A)
        side = 1 if NJO01_BULL[0] <= pcr <= NJO01_BULL[1] else -1 if NJO01_BEAR[0] <= pcr < NJO01_BEAR[1] else 0
        if not side:
            continue
        j0 = max(0, j - 4)                             # today's last 5 closed candles, this one included (A)
        stop = float(l[j0:j + 1].min()) if side > 0 else float(h[j0:j + 1].max())
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo01, njo01_x = _place2("NJO-01")


# ── NJO-02 Neeraj joshi: Ichimoku (9, 26, 52, 26) three confirmations on NIFTY 5 minutes, the close where all three agree ─
META_NJO02 = dict(sid="NJO-02", name="Ichimoku 9/26/52/26 on NIFTY 5 minutes: the first close with conversion > base, close > the close 26 "
                  "back and a green cloud buys the ATM call (mirror: the put); stop the last 5 candles' low (high), target 1:2",
                  chan="Neeraj joshi", video="Za8V9ZsnL2Y", tfs=(1,), limits="L3", origin="completed")

NJO02_CONV, NJO02_BASE, NJO02_SPANB, NJO02_DISP = 9, 26, 52, 26   # lagging span 26 (12:24); the rest TradingView's defaults (A)
NJO02_WARM = NJO02_SPANB + NJO02_DISP                             # span B plotted 26 ahead needs 78 earlier candles (A)


def _njo02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A), the two earlier sessions warm the lines up
    if int((b.off < 0).sum()) < NJO02_WARM:            # the warm-up from earlier sessions only (A)
        return
    # conversion / base = the mid of the last 9 / 26 candles; the cloud at a candle = span A ((conv + base) / 2) and span B
    # (the mid of 52) computed 26 candles earlier (yc_ind.ichimoku)
    conv, base, span_a, span_b = I.ichimoku(b.h, b.l, b.c, NJO02_CONV, NJO02_BASE, NJO02_SPANB, NJO02_DISP)
    n = len(b.c)
    lag = np.full(n, np.nan)
    lag[NJO02_DISP:] = b.c[NJO02_DISP:] - b.c[:-NJO02_DISP]   # lagging span above price = this close above the close 26 back (A)
    with np.errstate(invalid="ignore"):
        bull = (conv > base) & (lag > 0) & (span_a > span_b)   # conversion over base (13:18), lagging span above (13:57), green cloud (14:30)
        bear = (conv < base) & (lag < 0) & (span_a < span_b)   # the bearish mirror (15:00)
    first = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else n
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes 09:20-15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        if not _fin(conv[j], base[j], span_a[j], span_b[j], lag[j], conv[j - 1], base[j - 1], span_a[j - 1], span_b[j - 1],
                    lag[j - 1]):
            continue
        # the close at which all three agree after at least one did not at the previous close, across sessions too: a
        # cross under a red cloud is no buy (14:45) until the green cloud forms (14:51) (A: the event)
        side = 1 if (bull[j] and not bull[j - 1]) else -1 if (bear[j] and not bear[j - 1]) else 0
        if not side:
            continue
        j0 = max(first, j - 4)                         # today's last 5 closed candles, the signal candle included (A)
        stop = float(b.l[j0:j + 1].min()) if side > 0 else float(b.h[j0:j + 1].max())
        s_in = float(b.c[j])
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo02, njo02_x = _place2("NJO-02")


# ── NJO-03 Neeraj joshi: Parabolic SAR (0.02, 0.02, 0.2) flip on NIFTY 5 minutes, out on the SAR, stop and reverse ────────
META_NJO03 = dict(sid="NJO-03", name="Parabolic SAR (0.02, 0.02, 0.2) on NIFTY 5 minutes: the close of a candle whose dots flip below "
                  "price buys the ATM call (above: the put); stop on the SAR, moved each candle; out when hit, then the reverse",
                  chan="Neeraj joshi", video="Za8V9ZsnL2Y", tfs=(1,), limits="L3", origin="completed")

NJO03_STEP, NJO03_MAX = 0.02, 0.2       # start 0.02, increment 0.02, maximum 0.2 (A: TradingView's defaults; he gives none)
NJO03_WARM = 60                         # at least 60 earlier 5-minute candles before the day (A)


def _njo03_sar(b, step: float = NJO03_STEP, cap: float = NJO03_MAX):
    """Wilder's Parabolic SAR computed bar by bar exactly as yc_ind.psar (the same flips), returning per bar i (nxt,
    trend): the trend after bar i's close (+1 dots below price, -1 above) and the SAR in force during bar i + 1 from the
    state after bar i - the level a print must cross during the next candle (yc_ind.psar stores the value AFTER each bar,
    which on a flip bar is the new side's starting value, not that level)."""
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    n = len(c)
    nxt, trend = np.full(n, np.nan), np.zeros(n, int)
    if n < 2:
        return nxt, trend
    up = c[1] >= c[0]
    ep = h[1] if up else l[1]
    s = l[0] if up else h[0]
    af = step
    for i in range(1, n):
        s = s + af * (ep - s)
        if up:
            s = min(s, l[i - 1], l[i - 2] if i >= 2 else l[i - 1])
            if l[i] < s:                               # a low through the SAR: the dots flip above price
                up, s, ep, af = False, ep, l[i], step
            elif h[i] > ep:
                ep, af = h[i], min(af + step, cap)
        else:
            s = max(s, h[i - 1], h[i - 2] if i >= 2 else h[i - 1])
            if h[i] > s:                               # a high through the SAR: the dots flip below price
                up, s, ep, af = True, ep, h[i], step
            elif l[i] < ep:
                ep, af = l[i], min(af + step, cap)
        trend[i] = 1 if up else -1
        x = s + af * (ep - s)                          # the next bar's SAR, limited by this bar's and the previous bar's extreme
        nxt[i] = min(x, l[i], l[i - 1]) if up else max(x, h[i], h[i - 1])
    return nxt, trend


def _njo03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A), the SAR run on through the two earlier sessions
    if int((b.off < 0).sum()) < NJO03_WARM:            # the warm-up from earlier sessions only (A)
        return
    nxt, trend = _njo03_sar(b)
    pos = {int(b.start[j]): int(j) for j in np.flatnonzero(b.off == 0)}
    ist = _ist_min(day)
    bar_of = lambda x: pos.get(T(9, 15) + (int(ist[x]) - T(9, 15)) // 5 * 5)   # noqa: E731  (the candle holding print x)
    trades, busy = 0, -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes 09:20-15:00, 3 trades a day (A)
            break
        if d < busy or j < 1:                          # one position at a time; the close that stops a trade out may
            continue                                   # reverse it (its exit print can be that very close)
        if trend[j] == 0 or trend[j] == trend[j - 1]:
            continue
        side = int(trend[j])                           # dots now below price: up, calls (03:53); above: down, puts (04:02)
        s_in, stop0 = float(b.c[j]), float(nxt[j])     # entry at the flip candle's close (A)
        risk = side * (s_in - stop0)
        if not (np.isfinite(risk) and risk > 0):       # the stop not beyond the entry: no trade (A)
            continue
        kd = bar_of(d)                                 # a close known only at the next candle's first print (its last
        if kd is not None and kd > j and side * (float(day.spot[d]) - stop0) < 0:   # minute unrecorded) already through
            continue                                   # the new SAR: the stop is hit at the decision minute, no trade (A)
        # out at the first print through the SAR in force for its candle: set at each 5-minute close from the candles
        # closed before that print (a trade runs from one switch of the dots to the next, 04:15, 04:56); no target (A)
        i_out = None
        for x in range(d + 1, len(day.t)):
            s = float(day.spot[x])
            k = bar_of(x)
            if not np.isfinite(s) or k is None or k < 1 or k <= j:
                continue
            lvl = float(nxt[k - 1])
            if np.isfinite(lvl) and side * (s - lvl) < 0:   # the same test that flips the SAR on that candle
                i_out = x
                break
        if _atm_leg(ctx_, picks, "NJO-03", day, d, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo03, njo03_x = _place2("NJO-03")


# ── NJO-04 Neeraj joshi: the standard floor pivot P's side on NIFTY 5 minutes, the 09:20 close then a close across P ───────
META_NJO04 = dict(sid="NJO-04", name="Floor pivot P = (prev H + L + C) / 3 on NIFTY 5 minutes: the 09:20 close above P, or a later close "
                  "crossing above it, buys the ATM call (below: the put); stop the candle's other end, target 1:2, 3 a day",
                  chan="Neeraj joshi", video="Za8V9ZsnL2Y", tfs=(1,), limits="L3", origin="moved+completed")


def _njo04_ctx(ctx_, picks, days, di):
    day = days[di]
    hlc = _prev_hlc(days, di)                          # the previous session's NIFTY high, low and close (A)
    if hlc is None:                                    # that session missing or short: no pivot, no trading (A)
        return
    P = _classic(*hlc)["P"]                            # Pivot Points Standard (08:55): P = (H + L + C) / 3
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5-minute candles (A: the plan's default timeframe)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes 09:20-15:00, 3 trades a day (A)
            break
        if j == 0:                                     # opening below the pivot is bearish (09:58), above bullish (09:44):
            side = (1 if c[0] > P else -1 if c[0] < P else 0) if int(start[0]) == T(9, 15) else 0   # the 09:20 close (A)
        else:                                          # price below / above the pivot line (09:39, 09:44): a later close
            side = 1 if (c[j] > P >= c[j - 1]) else -1 if (c[j] < P <= c[j - 1]) else 0           # across P (A)
        if not side or d <= busy:                      # one position at a time; a signal while in a trade is dropped (A)
            continue
        stop = float(l[j]) if side > 0 else float(h[j])   # the signal candle's other end (A)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo04, njo04_x = _place2("NJO-04")


# ── NJO-05 Neeraj joshi: a level broken on a 5-minute close, entered in the next candle beyond it, 10% buffer stop, 2R ──
META_NJO05 = dict(sid="NJO-05", name="NIFTY 5-minute level breakout: a close across the previous day's or 9:15-9:30 "
                  "high/low, then a print beyond that candle in the next one buys the ATM call (put); 10% buffer "
                  "stop; 2R if no level is in the way", chan="Neeraj joshi",
                  video="pG_kH1TbT6w", tfs=(1,), limits="L3", origin="moved+completed")

NJO05_BUF = 0.10                       # "a little below" the low (06:20): his 90-100 candle, stop at 89 (06:29) = 10% of the range


def _njo05_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5-minute candles (A: his 1- or 5-minute examples, 08:32)
    if not len(c):
        return
    pd_ = _prev_hlc(days, di)                          # levels by eye -> the previous session's high and low (A) ...
    base = [] if pd_ is None else [pd_[0], pd_[1]]
    rng = _orb(day, 15)                                # ... and today's 09:15-09:30 high and low, known from the 09:30 close (A)
    busy, trades = -1, 0
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or trades >= 3 or int(start[j]) + 5 > T(14, 55):   # breakout candles closing 09:20-14:55, 3 a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        lv = base + ([rng[0], rng[1]] if rng is not None and d >= rng[2] else [])
        prev = float(o[j]) if j == 0 else float(c[j - 1])           # the day's first candle: its open stands in (A)
        up = any(prev <= x < c[j] for x in lv)         # a candle closing above resistance (01:22)
        dn = any(prev >= x > c[j] for x in lv)         # or below support, for puts (08:25)
        if up == dn:
            continue
        side = 1 if up else -1
        span = float(h[j]) - float(l[j])
        trig = float(h[j]) if side > 0 else float(l[j])            # above the candle (02:33; A: its high); below its low (08:55)
        stop = float(l[j]) - NJO05_BUF * span if side > 0 else float(h[j]) + NJO05_BUF * span   # below the low, not at it (06:44); above the high (09:30)
        risk = side * (trig - stop)
        if not risk > 0:
            continue
        tgt = trig + 2 * side * risk                   # at least twice the stop (07:08; A: exactly 2R from the trigger)
        if any(min(trig, tgt) < x < max(trig, tgt) for x in lv):  # no 2x available -> no trade (07:13; A: a level inside 2R)
            continue
        i_in = _break_after(day, d, side, trig, int(start[j]) + 9)   # only in the next candle, after the close (02:10), by 15:00
        if i_in is None:
            continue
        i_out = _spot_exit(day, i_in, side, stop, tgt)  # NIFTY's print at the stop or the target; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "NJO-05", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop))   # ATM weekly (A)
        if k is None:
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo05, njo05_x = _place2("NJO-05")


# ── NJO-06 Neeraj joshi: a 5-minute close across the SMA 50, entered in the next candle beyond it, out on a close back ──
META_NJO06 = dict(sid="NJO-06", name="SMA 50 cross on NIFTY 5 minutes: a close across it, then a print beyond that "
                  "candle in the next one buys the ATM call (put); stop 10% of its range beyond its other end; out on"
                  " a close back across", chan="Neeraj joshi",
                  video="pG_kH1TbT6w", tfs=(1,), limits="L3", origin="moved+completed")

NJO06_BUF = 0.10                       # "a little below" the candle (12:26): 10% of its range, from his 90-100 / 89 example (06:29)


def _njo06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: his demo is a share's 1-minute chart, 10:31)
    if int((b.off < 0).sum()) < 50:                    # the SMA warmed on earlier sessions only (A)
        return
    sma = I.sma(b.c, 50)                               # the 50-period moving average (11:43; A: simple)
    bars = _closed_today(b)
    busy, trades = -1, 0
    for n, (j, d) in enumerate(bars):
        if trades >= 3 or int(b.start[j]) + 5 > T(14, 55):        # cross candles closing 09:20-14:55, 3 a day (A)
            break
        if d <= busy or j < 1 or not _fin(sma[j], sma[j - 1]):    # one position at a time (A)
            continue
        if b.c[j - 1] <= sma[j - 1] and b.c[j] > sma[j]:
            side = 1                                   # crosses above the average: buy (11:08)
        elif b.c[j - 1] >= sma[j - 1] and b.c[j] < sma[j]:
            side = -1                                  # the candle closing below it: the put (14:04)
        else:
            continue
        span = float(b.h[j]) - float(b.l[j])
        trig = float(b.h[j]) if side > 0 else float(b.l[j])        # in the next candle, beyond this one (12:12, 14:04; A: its high / low)
        stop = float(b.l[j]) - NJO06_BUF * span if side > 0 else float(b.h[j]) + NJO06_BUF * span   # a little below (12:26); puts above the high (09:30)
        if not side * (trig - stop) > 0:
            continue
        i_in = _break_after(day, d, side, trig, int(b.start[j]) + 9)   # the next candle only, by 15:00 (A)
        if i_in is None:
            continue
        i_stop = _spot_exit(day, i_in, side, stop)     # NIFTY's print at the stop
        i_ma = next((dd for jj, dd in bars[n + 1:] if dd > i_in and side * (b.c[jj] - sma[jj]) < 0), None)   # breaks back (12:32; A: a close)
        outs = [x for x in (i_stop, i_ma) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "NJO-06", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop))   # ATM weekly (A)
        if k is None:
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo06, njo06_x = _place2("NJO-06")


# ── NJO-07 Neeraj joshi: EMA 50 / 100 side plus a Stochastic (14, 3, 3) cross on NIFTY's 1-minute prints, 1R, 10 minutes ─
META_NJO07 = dict(sid="NJO-07", name="EMA 50/100 + Stochastic (14, 3, 3) scalp on NIFTY 1-minute prints: %K crossing"
                  " %D on the EMAs' side buys the ATM call (put); stop the last 5 prints' extreme, skipped at 0.14%+;"
                  " 1R; out after 10 minutes", chan="Neeraj joshi", video="nUDd5YKXvpE",
                  tfs=(1,), limits="L3", origin="moved+completed")

NJO07_BIG = 0.0014                     # his 65-70-point "big" Bank Nifty stop (11:55) at about 45,700 = 0.14% of the index (A)
NJO07_HOLD = 600                       # no momentum for 10 minutes: out (11:33), timed from the entry fill (A)


def _njo07_stoch(c, k=14, sk=3, dd=3):
    """yc_ind.stochastic with the highest and lowest of the last k CLOSES (the desk has one NIFTY print a minute, so a
    1-minute candle has no high or low of its own): %K = SMA sk of the raw value, %D = SMA dd of %K."""
    c = np.asarray(c, float)
    lo, hi = I.lowest(c, k), I.highest(c, k)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = np.where(hi > lo, 100 * (c - lo) / (hi - lo), 50.0)
    raw = np.where(np.isfinite(raw), raw, 50.0)
    K = I.sma(raw, sk)
    D = I.sma(np.where(np.isfinite(K), K, 50.0), dd)
    return K, D


def _njo07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 1, n_prev=1)                 # 1-minute candles (07:51) = NIFTY's prints; the previous session warms up (A)
    if int((b.off < 0).sum()) < 200:                   # history from the earlier session only (A: twice the EMA 100)
        return
    e50, e100 = I.ema(b.c, 50), I.ema(b.c, 100)        # exponential 50 and 100 (07:11, 08:07)
    K, D = _njo07_stoch(b.c)                           # Stochastic, blue %K over orange %D (07:26; A: 14, 3, 3 on closes)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    j0 = bars[0][0]                                    # today's first candle: the stop looks at today's prints only (A)
    busy, trades, last = -1, 0, None
    for j, d in bars:
        if trades >= 3 or int(ist[d]) >= B2_LAST_ENTRY:   # entries to 15:00, 3 a day (A)
            break
        if d <= busy or j < 1 or not _fin(e50[j], e100[j], K[j], D[j], K[j - 1], D[j - 1]):   # one at a time (A)
            continue
        if e50[j] > e100[j] and K[j - 1] <= D[j - 1] and K[j] > D[j]:
            side = 1                                   # EMA 50 over EMA 100: calls only (07:19), on the cross up (07:26)
        elif e50[j] < e100[j] and K[j - 1] >= D[j - 1] and K[j] < D[j]:
            side = -1                                  # the mirror for puts (I)
        else:
            continue
        s_in = float(b.c[j])
        w = slice(max(j0, j - 4), j + 1)               # the stop-loss candle (09:59; A: the last 5 prints of today)
        stop = float(b.l[w].min()) if side > 0 else float(b.h[w].max())
        risk = side * (s_in - stop)
        if not risk > 0 or risk >= NJO07_BIG * s_in:   # avoid a big stop candle (12:20)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills (A)
        if d + 1 < len(day.t):                         # 10 minutes after the fill (the next recorded minute) (11:33)
            q = int(np.searchsorted(day.t, int(day.t[d + 1]) + NJO07_HOLD, "left"))
            i_time = q if q < len(day.t) else None
        else:
            i_time = None
        i_px = _spot_exit(day, d, side, stop, s_in + side * risk, upto=i_time)   # stop, or the 1:1 target (08:40; A: exactly 1R)
        outs = [x for x in (i_px, i_time) if x is not None]
        i_out = min(outs) if outs else None
        k = _atm_leg(ctx_, picks, "NJO-07", day, d, side, i_out, risk)   # the ATM option, delta 0.5 (10:06); weekly (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo07, njo07_x = _place2("NJO-07")


# ── NJO-08 Neeraj joshi: a hammer with above-average volume on the ATM option's own 5-minute premium chart, 2R ──────────
META_NJO08 = dict(sid="NJO-08", name="Hammer with volume on the ATM option's own 5-minute chart: after a close below"
                  " the premium's EMA 50, a hammer whose volume beats its 20-candle average buys that option; stop "
                  "the hammer's low; 2R", chan="Neeraj joshi", video="IRBrPbPrKME", tfs=(1,),
                  limits="L3", origin="moved+completed")


def _njo08_chart(sessions, key, minutes):
    """The contract's own `minutes` candles from its 1-minute mid quotes over `sessions` (oldest first, today last):
    arrays (o, h, l, c, dec, start, vol, off); off -1 / -2 = an earlier session (dec -2: no decision today); a candle's
    volume is the contract's traded volume over its minutes (_minute_vol summed by candle)."""
    parts = []
    for off, sess in enumerate(sessions, start=1 - len(sessions)):
        o, h, l, c, dec, start = _bars(sess.t, _mids(sess, key), minutes)
        slot = (_ist_min(sess) - T(9, 15)) // minutes
        mv = _minute_vol(sess, key)
        vol = np.array([float(mv[slot == (int(s0) - T(9, 15)) // minutes].sum()) for s0 in start])
        if off < 0:
            dec = np.full(len(c), -2, np.int64)
        parts.append((o, h, l, c, dec, start, vol, np.full(len(c), off, np.int64)))
    return [np.concatenate([p_[n] for p_ in parts]) for n in range(8)]


def _njo08_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    prev = O.previous_session(days, di)
    o, h, l, c, dec, start = _ibars(day, 5)            # each 5-minute close (A: 5 minutes, no timeframe named)
    ist = _ist_min(day)
    charts = {}

    def chart(key):                                    # the option's chart, its EMA 50, volume SMA 20 and hammers (A)
        if key not in charts:
            ss = ([prev] if prev is not None and key in prev.q else []) + [day]   # the previous session warms it up (A)
            co, ch_, cl, cc, cd, cs, cv, cf = _njo08_chart(ss, key, 5)
            charts[key] = None if not len(cc) else (co, ch_, cl, cc, cd, cs, cv, cf, I.ema(cc, 50), I.sma(cv, 20),
                                                    _hammer(co, ch_, cl, cc))
        return charts[key]

    busy, trades, last = -1, 0, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or trades >= 3 or int(start[j]) + 5 > T(15, 0) or int(ist[d]) >= B2_LAST_ENTRY:
            break                                      # hammer candles closing 09:20-15:00, 3 a day (A)
        if d <= busy:                                  # one position at a time (A)
            continue
        atm = _atm(day, d)                             # the ATM re-chosen at every close (A)
        best = None
        for cp in ("C", "P"):                          # the call's chart for calls, the put's for puts (A)
            key = _key(day, atm, cp)
            if key is None or chart(key) is None or (key == last and d == busy + 1):
                continue                               # (A) no buying back a contract in the minute its sale fills
            co, ch_, cl, cc, cd, cs, cv, cf, ema, sv, ham = chart(key)
            q = np.flatnonzero((cf == 0) & (cs == int(start[j])))
            if not len(q):
                continue
            q = int(q[0])
            if int(cd[q]) != d or q < 50:              # the candle closing now; 50 candles of history before it (A)
                continue
            if not (ham[q] and cc[q - 1] < ema[q - 1]):   # a hammer (11:29) after a fall (10:33; A: below EMA 50)
                continue
            if not (np.isfinite(sv[q]) and sv[q] > 0 and cv[q] > sv[q]):   # volume above its average line (06:12, 11:48)
                continue
            ratio = float(cv[q] / sv[q])
            if best is None or ratio > best[0]:        # both charts at once: the larger volume multiple (A)
                best = (ratio, key, float(cl[q]))
        if best is None:
            continue
        _, key, stop = best                            # stop: the hammer's low on the premium (A)
        m_d, a_d = mid(day, key, d), ask(day, key, d)
        if not (np.isfinite(m_d) and np.isfinite(a_d) and m_d > stop):
            continue
        x = next((y for y in range(d + 1, len(day.t)) if np.isfinite(mid(day, key, y))), None)   # the fill minute
        i_out = None
        if x is not None:
            fill = ask(day, key, x)                    # bought at the next recorded minute's ask (11:59)
            if not fill > stop:                        # the entry ask at or below the stop: no trade (A)
                continue
            tgt = fill + 2.0 * (fill - stop)           # 2R on the premium (A); else the desk's 15:14
            i_out = next((y for y in range(x + 1, len(day.t)) if np.isfinite(mid(day, key, y))
                          and (mid(day, key, y) <= stop or mid(day, key, y) >= tgt)), None)
        # sized on the premium risk: risk_frac = (mid - stop) / mid at the decision (never under 10% of the premium) (A)
        k = _leg_key(ctx_, picks, "NJO-08", day, key, d, i_out, 2.0 * a_d * (m_d - stop) / m_d)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo08, njo08_x = _place2("NJO-08")


# ── NJO-09 Neeraj joshi: five bullish patterns with volume and a green confirmation candle on the ATM option's own 15-minute
#    premium chart, 2R ────────────────────────────────────────────────────────────────────────────────────────────────
META_NJO09 = dict(sid="NJO-09", name="Five bullish patterns on the ATM option's own 15-minute chart: under its EMA "
                  "50, a hammer, inverted hammer, engulfing, harami or 3 soldiers on high volume, then a green "
                  "candle, buys it; lowest-low stop; 2R",
                  chan="Neeraj joshi", video="mb4vCz_9g0w", tfs=(1,), limits="L3", origin="moved+completed")

NJO09_BIG = 1.2                        # "big" candles (05:34, 07:35; A): a body >= 1.2 x the 20 candles' average body


def _njo09_chart(sessions, key, minutes):
    """The contract's own `minutes` candles from its 1-minute mid quotes over `sessions` (oldest first, today last):
    arrays (o, h, l, c, dec, start, vol, off); off < 0 = an earlier session (dec -2: no decision today); a candle's
    volume is the contract's traded volume over its minutes (_minute_vol summed by candle)."""
    parts = []
    for off, sess in enumerate(sessions, start=1 - len(sessions)):
        o, h, l, c, dec, start = _bars(sess.t, _mids(sess, key), minutes)
        slot = (_ist_min(sess) - T(9, 15)) // minutes
        mv = _minute_vol(sess, key)
        vol = np.array([float(mv[slot == (int(s0) - T(9, 15)) // minutes].sum()) for s0 in start])
        if off < 0:
            dec = np.full(len(c), -2, np.int64)
        parts.append((o, h, l, c, dec, start, vol, np.full(len(c), off, np.int64)))
    return [np.concatenate([p_[n] for p_ in parts]) for n in range(8)]


def _njo09_first(co, ch_, cl, cc, cf, ema, p):
    """The first candle of the bullish patterns ending at candle p (today's candles only), each after a fall (the close
    before its first candle under the premium's EMA 50); several at once are one signal and the earliest first candle
    counts; None if none. Hammer / inverted hammer: one candle; engulfing / harami: two; three white soldiers: three."""
    body = np.abs(cc - co)
    green, red = cc > co, cc < co

    def big(k, f):                                     # (A) "big": body >= 1.2 x the average body of the 20 candles before f
        return f >= 20 and body[k] >= NJO09_BIG * float(body[f - 20:f].mean())

    firsts = []
    if _hammer(co[p:p + 1], ch_[p:p + 1], cl[p:p + 1], cc[p:p + 1])[0]:     # the hammer, colour free (00:48)
        firsts.append(p)
    if _star(co[p:p + 1], ch_[p:p + 1], cl[p:p + 1], cc[p:p + 1])[0]:       # the inverted hammer (08:49, 09:07)
        firsts.append(p)
    if cf[p - 1] == 0:
        if _engulf(co[p - 1:p + 1], ch_[p - 1:p + 1], cl[p - 1:p + 1], cc[p - 1:p + 1], 1)[1] and body[p] > body[p - 1]:
            firsts.append(p - 1)                       # a green candle engulfing the red one (03:36)
        if red[p - 1] and green[p] and co[p] >= cc[p - 1] and cc[p] <= co[p - 1] and big(p - 1, p - 1):
            firsts.append(p - 1)                       # harami: a green body inside the big red body (05:34)
    if cf[p - 2] == 0 and green[p - 2] and green[p - 1] and green[p] and cc[p - 1] > cc[p - 2] and cc[p] > cc[p - 1] \
            and all(big(k, p - 2) for k in (p - 2, p - 1, p)):
        firsts.append(p - 2)                           # three big green candles (07:35)
    ok = [f for f in firsts if cc[f - 1] < ema[f - 1]]   # the market in a downtrend first (00:34; A: below EMA 50)
    return min(ok) if ok else None


def _njo09_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    prev1 = O.previous_session(days, di)
    prev2 = O.previous_session(days, di - 1) if prev1 is not None else None
    o, h, l, c, dec, start = _ibars(day, 15)           # each 15-minute close (01:01)
    ist = _ist_min(day)
    charts = {}

    def chart(key):                                    # the option's chart (A), its EMA 50 and volume SMA 20 (12:32; A: 20)
        if key not in charts:
            ss = [day]                                 # two earlier sessions of the same contract warm it up (A)
            for pv in (prev1, prev2):
                if pv is None or key not in pv.q:
                    break
                ss.insert(0, pv)
            co, ch_, cl, cc, cd, cs, cv, cf = _njo09_chart(ss, key, 15)
            charts[key] = None if not len(cc) else (co, ch_, cl, cc, cd, cs, cv, cf, I.ema(cc, 50), I.sma(cv, 20))
        return charts[key]

    busy, trades, last = -1, 0, None
    for j in range(1, len(c)):
        d, dp = int(dec[j]), int(dec[j - 1])
        if d < 0 or trades >= 3 or int(start[j]) + 15 > T(14, 45) or int(ist[d]) >= B2_LAST_ENTRY:
            break                                      # patterns closing 09:30-14:30, confirmations by 14:45, 3 a day (A)
        if d <= busy or int(start[j]) != int(start[j - 1]) + 15:   # one position at a time (A)
            continue
        atm = _atm(day, dp)                            # the ATM at the pattern's close (A)
        best = None
        for cp in ("C", "P"):                          # the call's chart for calls, the put's for puts (A)
            key = _key(day, atm, cp)
            if key is None or chart(key) is None or (key == last and d == busy + 1):
                continue                               # (A) no buying back a contract in the minute its sale fills
            co, ch_, cl, cc, cd, cs, cv, cf, ema, sv = chart(key)
            q = np.flatnonzero((cf == 0) & (cs == int(start[j - 1])))
            if not len(q):
                continue
            p = int(q[0])                              # the pattern's last candle, then the next candle
            if p < 50 or p + 1 >= len(cc) or int(cd[p]) != dp or int(cd[p + 1]) != d or int(cs[p + 1]) != int(start[j]):
                continue                               # 50 candles of history before the pattern (A)
            if not (np.isfinite(sv[p]) and sv[p] > 0 and cv[p] > sv[p]):   # volume rising with the pattern (12:47; A: above SMA 20)
                continue
            f = _njo09_first(co, ch_, cl, cc, cf, ema, p)
            if f is None or not cc[p + 1] > co[p + 1]:     # wait for the next candle: bullish (13:07; A: a green close)
                continue
            ratio = float(cv[p] / sv[p])
            if best is None or ratio > best[0]:        # both charts at once: the larger volume multiple (A)
                best = (ratio, key, float(cl[f:p + 2].min()))
        if best is None:
            continue
        _, key, stop = best                            # stop: the lowest premium low, pattern through confirmation (A)
        m_d, a_d = mid(day, key, d), ask(day, key, d)
        if not (np.isfinite(m_d) and np.isfinite(a_d) and m_d > stop):
            continue
        x = next((y for y in range(d + 1, len(day.t)) if np.isfinite(mid(day, key, y))), None)   # the fill minute
        i_out = None
        if x is not None:
            fill = ask(day, key, x)                    # all checks seen: take the trade (13:30), at the next minute's ask
            if not fill > stop:                        # the entry ask at or below the stop: no trade (A)
                continue
            tgt = fill + 2.0 * (fill - stop)           # 2R on the premium (A); else the desk's 15:14
            i_out = next((y for y in range(x + 1, len(day.t)) if np.isfinite(mid(day, key, y))
                          and (mid(day, key, y) <= stop or mid(day, key, y) >= tgt)), None)
        # sized on the premium risk: risk_frac = (mid - stop) / mid at the decision (never under 10% of the premium) (A)
        k = _leg_key(ctx_, picks, "NJO-09", day, key, d, i_out, 2.0 * a_d * (m_d - stop) / m_d)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo09, njo09_x = _place2("NJO-09")


# ── NJO-10 Neeraj joshi: EMA 50 price cross on NIFTY 15 minutes, stop at the crossing candle's other end, 2R ──────────────
META_NJO10 = dict(sid="NJO-10", name="EMA 50 cross on NIFTY 15 minutes: a close above EMA 50 after one at or below it buys the ATM call "
                  "(the mirror, the ATM put); stop at that candle's low (high); target 2R; 3 trades a day",
                  chan="Neeraj joshi", video="9jr0uX4KPfI", tfs=(1,), limits="L3", origin="moved+completed")

NJO10_WARM = 50                         # at least 50 earlier 15-minute candles (two sessions) before the day (A)


def _njo10_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # the 15-minute chart (05:49) of NIFTY (A: moved from Bank Nifty); up to
    if int((b.off < 0).sum()) < NJO10_WARM:            # six earlier sessions warm the EMA, never today's later candles (A)
        return
    e50 = I.ema(b.c, 50)                               # EMA length 50 (05:18), 50 recommended over 21 (05:43)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:30 to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        up = b.c[j] > e50[j] and b.c[j - 1] <= e50[j - 1]   # a candle cutting the EMA from below closes above it (07:32)
        dn = b.c[j] < e50[j] and b.c[j - 1] >= e50[j - 1]   # from above, closing below: buy a put (08:39)
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # entered at the crossing candle's close (A: 'about here', 07:25)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the crossing candle's lowest point (07:42) / highest (08:56)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-10", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo10, njo10_x = _place2("NJO-10")


# ── NJO-11 Neeraj joshi: EMA 7 / 21 cross on NIFTY 5 minutes, stop at the cross candle, out on a close back across EMA 7 or 2R ─
META_NJO11 = dict(sid="NJO-11", name="EMA 7 / 21 cross on NIFTY 5 minutes: EMA 7 crossing above EMA 21 buys the ATM call at that close "
                  "(below, the ATM put); stop at the cross candle's low (high); out on a close back across EMA 7 or at 2R",
                  chan="Neeraj joshi", video="9jr0uX4KPfI", tfs=(1,), limits="L3", origin="moved+completed")

NJO11_WARM = 60                         # at least 60 earlier 5-minute candles before the day (A)


def _njo11_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # 5-minute candles for intraday (10:09) on NIFTY (A: moved from Bank Nifty);
    if int((b.off < 0).sum()) < NJO11_WARM:            # two earlier sessions warm the EMAs (A)
        return
    e7, e21 = I.ema(b.c, 7), I.ema(b.c, 21)            # the 7 and 21 EMA pair for intraday (10:26)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A); no trade until the cross is clear (12:17)
            continue
        up = e7[j] > e21[j] and e7[j - 1] <= e21[j - 1]    # EMA 7 cutting EMA 21 upward: a buying opportunity (12:05)
        dn = e7[j] < e21[j] and e7[j - 1] >= e21[j - 1]    # the opposite: the put (15:20)
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # bought where the cross happens (13:30): the cross candle's close (A)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the crossing candle's lowest point (13:33); the put's high (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_px = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # the stop, or 1:2 on NIFTY for 'enough profit' (A)
        i_ema = _next_close(bars, n, lambda k: side * (b.c[k] - e7[k]) < 0)   # a close back below EMA 7 (13:48; the put: above, A)
        outs = [x for x in (i_px, i_ema) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "NJO-11", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo11, njo11_x = _place2("NJO-11")


# ── NJO-12 Neeraj joshi: EMA 200 broken on a NIFTY 5-minute close, stop at the signal candle's other end, 2R ───────────────
META_NJO12 = dict(sid="NJO-12", name="EMA 200 break on NIFTY 5 minutes: a close below EMA 200 after one at or above it buys the ATM put "
                  "(the mirror, the ATM call); stop at that candle's high (low); target 2R; 3 trades a day",
                  chan="Neeraj joshi", video="UlrrJqZsPxg", tfs=(1,), limits="L3", origin="moved+completed")

NJO12_WARM = 200                        # at least 200 earlier 5-minute candles (three sessions) before the day (A)


def _njo12_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # NIFTY 5 minutes, as he says trades come on 5 minutes too (09:13; A: moved
    if int((b.off < 0).sum()) < NJO12_WARM:            # from daily stocks); up to six earlier sessions warm the EMA (A)
        return
    e200 = I.ema(b.c, 200)                             # the EMA (03:25) with its length changed to 200 (04:50)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        dn = b.c[j] < e200[j] and b.c[j - 1] >= e200[j - 1]   # the support (05:10) broken (05:47): a short there (06:06) - a put
        up = b.c[j] > e200[j] and b.c[j - 1] <= e200[j - 1]   # cut upward, it then acts as support (06:16, I): a call
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # entered at the breaking candle's close (A)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the signal candle's other end (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-12", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo12, njo12_x = _place2("NJO-12")


# ── NJO-13 Neeraj joshi: MACD (12, 26, 9) cross on NIFTY 5 minutes, taken once its histogram is big, out at 2R or the opposite cross ─
META_NJO13 = dict(sid="NJO-13", name="MACD (12, 26, 9) on NIFTY 5 minutes: after a cross up, the first close with the histogram at least "
                  "its 20-candle mean buys the ATM call (mirror: put); stop the 5-candle low (high); 2R or the opposite cross",
                  chan="Neeraj joshi", video="UlrrJqZsPxg", tfs=(1,),
                  limits="L3", origin="moved+completed")

NJO13_WARM = 75                         # at least 75 earlier 5-minute candles (one session) before the day (A)


def _njo13_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: moved from daily stocks; he names no timeframe);
    if int((b.off < 0).sum()) < NJO13_WARM:            # two earlier sessions warm the MACD (A)
        return
    ml, sg, hist = I.macd(b.c, 12, 26, 9)              # two EMAs and a histogram (18:58); 12 / 26 / 9 (A: his numbers are garbled)
    big = I.mean_prev(np.abs(hist), 20)                # 'big': at least the mean size of the previous 20 candles' histogram (A)
    first = np.zeros(len(hist), int)                   # +1 / -1 on the first big-histogram close of each cross leg (A: one a leg)
    leg, used = 0, True
    for j in range(1, len(hist)):
        if hist[j] > 0 >= hist[j - 1]:
            leg, used = 1, False                       # the MACD line crossing up through the signal line: a bull signal (21:04)
        elif hist[j] < 0 <= hist[j - 1]:
            leg, used = -1, False                      # crossing down: a bear signal (20:57)
        if leg and not used and np.isfinite(big[j]) and leg * hist[j] >= big[j]:
            first[j], used = leg, True                 # a small histogram is avoided (23:07); trade once it is big (23:13, 25:02)
    ist = _ist_min(day)
    bars = _closed_today(b)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, at most 3 trades a day (A)
            break
        side = int(first[j])
        if not side or d <= busy:                      # one position at a time: a leg whose big close comes while a trade is
            continue                                   # open (or before today) gives no trade (A)
        j0 = max(j_day, j - 4)                         # today's last 5 closed candles, this one included (A)
        stop = float(b.l[j0:j + 1].min()) if side > 0 else float(b.h[j0:j + 1].max())
        s_in = float(b.c[j])                           # entered at that candle's close (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_px = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # the stop or 1:2 on NIFTY (A)
        i_x = _next_close(bars, n, lambda k: side * hist[k] < 0)        # the opposite cross on a 5-minute close (A)
        outs = [x for x in (i_px, i_x) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "NJO-13", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo13, njo13_x = _place2("NJO-13")


# ── NJO-14 Neeraj joshi: the MACD line crossing zero on NIFTY 5 minutes, out at 2R or on the opposite zero cross ──────────
META_NJO14 = dict(sid="NJO-14", name="MACD (12, 26) line zero cross on NIFTY 5 minutes: the MACD line closing above zero buys the ATM "
                  "call (below zero, the ATM put); stop the last 5 candles' low (high); out at 2R or on the opposite zero cross",
                  chan="Neeraj joshi", video="UlrrJqZsPxg", tfs=(1,), limits="L3", origin="moved+completed")

NJO14_WARM = 75                         # at least 75 earlier 5-minute candles (one session) before the day (A)


def _njo14_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: moved from daily stocks; he names no timeframe);
    if int((b.off < 0).sum()) < NJO14_WARM:            # two earlier sessions warm the MACD (A)
        return
    ml, _sg, _hist = I.macd(b.c, 12, 26, 9)            # the MACD line alone (24:23): EMA 12 - EMA 26 (A: the platform default)
    ist = _ist_min(day)
    bars = _closed_today(b)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        up = ml[j] > 0 >= ml[j - 1]                    # the line crossing the base line is a signal (24:18, 24:28): up buys
        dn = ml[j] < 0 <= ml[j - 1]                    # a call, down a put (A: the sides as his signal-line cross, 20:57)
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        j0 = max(j_day, j - 4)                         # today's last 5 closed candles, this one included (A)
        stop = float(b.l[j0:j + 1].min()) if side > 0 else float(b.h[j0:j + 1].max())
        s_in = float(b.c[j])                           # entered at the crossing candle's close (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_px = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # the stop or 1:2 on NIFTY (A)
        i_x = _next_close(bars, n, lambda k: side * ml[k] < 0)          # the line back across zero on a 5-minute close (A)
        outs = [x for x in (i_px, i_x) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "NJO-14", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo14, njo14_x = _place2("NJO-14")


# ── NJO-15 Neeraj joshi: Bollinger (20, 2) band turn on NIFTY 5 minutes - a touch, a close back inside, a confirming close ───
META_NJO15 = dict(sid="NJO-15", name="Bollinger (20, 2) turn on NIFTY 5 minutes: a lower-band touch, a close back inside, then a green "
                  "close inside buys the ATM call (mirror: put); target the other band; stop the 3 candles' low (high)",
                  chan="Neeraj joshi", video="X-cXuxvSg0c", tfs=(1,), limits="L3",
                  origin="moved+completed")

NJO15_WARM = 40                         # at least 40 earlier 5-minute candles before the day (A)


def _njo15_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # 5-minute candles for intraday (02:10, 05:47) on NIFTY (A: moved from
    if int((b.off < 0).sum()) < NJO15_WARM:            # stocks); the previous session warms the bands (A)
        return
    _mid, upb, lob = I.bollinger(b.c, 20, 2.0)         # middle band SMA 20 (00:52), 2 standard deviations (03:21), unchanged
    ist = _ist_min(day)
    bars = _closed_today(b)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes to 15:00, at most 3 trades a day (A)
            break
        T0, T1 = j - 2, j - 1                          # the touch candle T and the next one, all three from today (A)
        if d <= busy or T0 < j_day or not _fin(upb[T0], lob[T0], upb[T1], lob[T1], upb[j], lob[j]):
            continue                                   # one position at a time (A)
        # a touch of the lower band (03:44), then let the second candle come before trading (06:40): T+1 closes back
        # inside the bands and T+2 closes inside them in the trade's colour (04:12, 04:52, 06:05; A: our reading)
        inside = lob[T1] < b.c[T1] < upb[T1] and lob[j] < b.c[j] < upb[j]
        call = inside and b.l[T0] <= lob[T0] and b.c[j] > b.o[j]
        put = inside and b.h[T0] >= upb[T0] and b.c[j] < b.o[j]   # the short side at the upper band (05:15)
        side = 1 if call else -1 if put else 0
        if not side:
            continue
        stop = float(b.l[T0:j + 1].min()) if side > 0 else float(b.h[T0:j + 1].max())   # the 3 candles' extreme (A)
        s_in = float(b.c[j])                           # bought at the confirming candle's close (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        # out at the first print at the stop, or at or beyond the other band (sold at the upper band, 04:34) of the last
        # 5-minute candle closed before that print (A); else the desk's 15:14 close
        i_out, k_n = None, n
        for x in range(d + 1, len(day.t)):
            while k_n + 1 < len(bars) and bars[k_n + 1][1] < x:
                k_n += 1
            s = float(day.spot[x])
            if not np.isfinite(s):
                continue
            band = float(upb[bars[k_n][0]]) if side > 0 else float(lob[bars[k_n][0]])
            if side * (s - stop) <= 0 or (np.isfinite(band) and side * (s - band) >= 0):
                i_out = x
                break
        k = _atm_leg(ctx_, picks, "NJO-15", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo15, njo15_x = _place2("NJO-15")


# ── NJO-16 Neeraj joshi: Bollinger (20, 2) squeeze breakout on NIFTY 15 minutes, out on the first close back inside ──────────
META_NJO16 = dict(sid="NJO-16", name="Bollinger (20, 2) squeeze on NIFTY 15 minutes: after the narrowest width of 20 candles, a close "
                  "above the upper band buys the ATM call (below the lower: put); stop its low (high); out on a close back inside",
                  chan="Neeraj joshi", video="X-cXuxvSg0c", tfs=(1,), limits="L3",
                  origin="moved+completed")

NJO16_WARM = 40                         # at least 40 earlier 15-minute candles before the day: the bands of the 20 candles
                                        # before the breakout need 39 candles of history (A)


def _njo16_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # 15-minute candles (07:31) of NIFTY (A: moved from his stock screener);
    if int((b.off < 0).sum()) < NJO16_WARM:            # three earlier sessions warm the bands (A)
        return
    _mid, upb, lob = I.bollinger(b.c, 20, 2.0)         # Bollinger 20, 2 (the same bands as his band strategy, 00:52, 03:21)
    w = upb - lob                                      # the distance between the bands (07:00)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:30 to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or j < 20:                        # one position at a time (A)
            continue
        prev = w[j - 20:j]                             # the widths of the 20 candles before this one
        if not (np.isfinite(prev).all() and _fin(upb[j], lob[j])):
            continue
        if not w[j - 1] <= prev.min():                 # a squeeze: the candle before at the narrowest of the 20 (06:54, 07:13; A)
            continue
        # the first candle breaking the upper band means up (08:40), the lower band down (08:53): entered at once (09:23),
        # here at its close (A)
        side = 1 if b.c[j] > upb[j] else -1 if b.c[j] < lob[j] else 0
        if not side:
            continue
        s_in = float(b.c[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the breakout candle's low (09:40); the put's high (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_px = _spot_exit(day, d, side, stop)          # the stop on NIFTY's prints
        i_in = _next_close(bars, n, lambda k: (b.c[k] < upb[k]) if side > 0 else (b.c[k] > lob[k]))   # a close back
        outs = [x for x in (i_px, i_in) if x is not None]   # inside the bands books the profit (09:42); the put's mirror (A)
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "NJO-16", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo16, njo16_x = _place2("NJO-16")


# ── NJO-17 Neeraj joshi: Heikin Ashi + EMA 20 + Stochastic (14, 3, 3) and (5, 3, 3) on NIFTY 5 minutes, the first candle of a run ─
META_NJO17 = dict(sid="NJO-17", name="Heikin Ashi on NIFTY 5 minutes: the first HA close over EMA 20 with Stochastic 14,3,3 and 5,3,3 "
                  "(all 4 lines) over 50 buys the ATM call (mirror: put); stop its HA low (high); out across EMA 20 or a 1R trail",
                  chan="Neeraj joshi", video="Ls70aUR6R0s", tfs=(1,), limits="L3",
                  origin="moved+completed")

NJO17_WARM = 60                         # at least 60 earlier 5-minute candles before the day (A)


def _njo17_stoch(h, l, c, k, sk, sd):
    """Stochastic of the Heikin Ashi series, as yc_ind.stochastic: raw %K = 100 x (close - lowest low of k) / (highest high
    of k - lowest low of k), %K = its SMA sk, %D = the SMA sd of %K."""
    lo, hi = I.lowest(l, k), I.highest(h, k)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = np.where(hi > lo, 100.0 * (c - lo) / (hi - lo), 50.0)
    raw = np.where(np.isfinite(raw), raw, 50.0)
    K = raw if sk <= 1 else I.sma(raw, sk)
    return K, I.sma(np.where(np.isfinite(K), K, 50.0), sd)


def _njo17_trail(day, b, bars, n, side, s_in, stop0, R):
    """The first NIFTY print at or through the stop (None: none yet): the signal candle's Heikin Ashi low (high) at first;
    once a 5-minute close has reached 1R beyond the entry, after each close the stop is the best close since the entry
    less 1R, never loosened (so at the entry or better). Each print is tested against the stop set by the closes before
    it (a close known at its decision snapshot moves the stop for the prints after that snapshot)."""
    stop, best, on = float(stop0), None, False
    i_from = bars[n][1]
    for jj, dd in bars[n + 1:]:
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0)
        if x is not None:
            return x
        c = float(b.c[jj])
        best = c if best is None else (max(best, c) if side > 0 else min(best, c))
        if side * (best - s_in) >= R:
            on = True                                  # break-even at +1R ...
        if on:
            lvl = best - side * R                      # ... then 1R behind the best close
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
        i_from = dd
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)


def _njo17_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # 5-minute candles for intraday options (03:14) on NIFTY (A: moved from
    if int((b.off < 0).sum()) < NJO17_WARM:            # Bank Nifty); two earlier sessions warm the indicators (A)
        return
    _ho, hh, hl, hc = I.ha_ohlc(b)                     # Heikin Ashi candles (03:40): every indicator reads them, as on his chart (A)
    e20 = I.ema(hc, 20)                                # the moving average set to 20 (05:01; A: EMA - EMA or SMA makes no difference)
    Ka, Da = _njo17_stoch(hh, hl, hc, 14, 3, 3)        # the first Stochastic set to 14, 3, 3 (06:52)
    Kb, Db = _njo17_stoch(hh, hl, hc, 5, 3, 3)         # the second set to 5, 3, 3 (06:57)
    up = (hc > e20) & (Ka > 50) & (Da > 50) & (Kb > 50) & (Db > 50)   # both lines of both above 50 (08:30) and a close above
    dn = (hc < e20) & (Ka < 50) & (Da < 50) & (Kb < 50) & (Db < 50)   # the MA (08:56); the put: all below, a close below (17:35)
    cond = np.where(up, 1, np.where(dn, -1, 0))
    ist = _ist_min(day)
    bars = _closed_today(b)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00 (he skips 15:10, 18:15), 3 trades a day (A)
            break
        side = int(cond[j])
        if not side or d <= busy:                      # one position at a time (A)
            continue
        if j > j_day and cond[j - 1] == side:          # only the first candle of a run (the session's first candle starts one);
            continue                                   # one entry a run, a new run after any exit (12:00; A)
        s_in = float(b.c[j])                           # bought in the next candle (08:56): NIFTY's close as the entry level (A)
        stop = float(hl[j]) if side > 0 else float(hh[j])   # the signal candle's lowest point (09:52); the put's highest (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_tr = _njo17_trail(day, b, bars, n, side, s_in, stop, risk)    # the trailing stop (10:26; A: the plan's 1R trail)
        i_ma = _next_close(bars, n, lambda k: side * (hc[k] - e20[k]) < 0)   # an HA close back below EMA 20 (10:32); the put:
        outs = [x for x in (i_tr, i_ma) if x is not None]                  # above it (20:42)
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "NJO-17", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo17, njo17_x = _place2("NJO-17")


# ── NJO-18 Neeraj joshi: a hammer after a fall on NIFTY 15 minutes, bought at its close, stop its low, 2R; calls only ────
META_NJO18 = dict(sid="NJO-18", name="Hammer after a fall on NIFTY 15 minutes: a hammer (lower wick >= 2x body, upper wick <= 25% of "
                  "range) after a close below EMA 50 buys the ATM call at its close; stop its low; target 2R; calls only",
                  chan="Neeraj joshi", video="QGXmyjwJ1aE", tfs=(1,), limits="L3", origin="moved+completed")

NJO18_TF = 15                           # 15-minute candles: his screener's (06:49) and his example's timeframe (A)
NJO18_WARM = 75                         # at least 75 earlier 15-minute candles (three sessions) before the day (A)


def _njo18_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO18_TF, n_prev=4)          # NIFTY (A: moved from his stocks and Bank Nifty), four earlier
    if int((b.off < 0).sum()) < NJO18_WARM:            # sessions warm the EMA 50 up, never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: 'after a fall')
    ham = _hammer(b.o, b.h, b.l, b.c)                  # long lower wick, short body (01:24), any colour (01:46), a small
    ist = _ist_min(day)                                # upper wick allowed (03:51): the plan's hammer (A)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes 09:45-15:00, 3 trades a day (A)
            break
        if d <= busy or int(b.off[j - 1]) != 0 or int(b.start[j]) - int(b.start[j - 1]) != NJO18_TF:
            continue                                   # one position at a time; the candle just before it, today (A)
        if not (ham[j] and tr[j - 1] < 0):             # the hammer after price has fallen (02:52): the candle before it
            continue                                   # closed below EMA 50 (A)
        s_in = float(b.c[j])                           # in once the hammer candle has closed (05:53)
        stop = float(b.l[j])                           # stop at the low of the hammer's wick (06:06)
        risk = s_in - stop
        if not risk > 0:                               # the stop not below the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, 1, stop, s_in + 2 * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-18", day, d, 1, i_out, risk)   # the current weekly ATM call (A); calls only
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo18, njo18_x = _place2("NJO-18")


# ── NJO-19 Neeraj joshi: hammer / shooting star on NIFTY 5 minutes, bought on a break of it during the next candle, 2R ──
META_NJO19 = dict(sid="NJO-19", name="Hammer / shooting star on NIFTY 5 minutes: after a close below EMA 50, a hammer's high broken in "
                  "the next candle buys the ATM call (mirror: a shooting star's low, the put); stop its other end; 2R",
                  chan="Neeraj joshi", video="lQpulkxLHe0", tfs=(1,), limits="L3", origin="completed")

NJO19_TF = 5                            # 5-minute candles (A: the plan's default; his lesson names no timeframe)
NJO19_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)


def _njo19_break(day, d, side, trig, stop, until_ist):
    """The stop order of the candle after the pattern: the first NIFTY print after snapshot d beyond trig (above for a
    call, below for a put) up to the IST minute until_ist and before 15:00; None if a print at or through the stop
    comes first, or the candle (or the window) ends without a break (or it is not recorded yet)."""
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) > until_ist or int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - trig) > 0:
            return i
        if side * (s - stop) <= 0:
            return None
    return None


def _njo19_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO19_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 up,
    if int((b.off < 0).sum()) < NJO19_WARM:            # never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    ham = _hammer(b.o, b.h, b.l, b.c)                  # lower wick over twice the body (01:48), the upper none or very small
    star = _star(b.o, b.h, b.l, b.c)                   # (01:40); the star: a long upper wick, a short lower one (06:56);
    ist = _ist_min(day)                                # either colour (02:00): the plan's shapes (A)
    trades, busy = 0, -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # pattern candles closing 09:25-15:00, 3 trades a day (A)
            break
        if d <= busy or int(b.off[j - 1]) != 0 or int(b.start[j]) - int(b.start[j - 1]) != NJO19_TF:
            continue                                   # one position at a time; the candle just before it, today (A)
        # a hammer in a down trend (01:24), a shooting star in an up trend (06:49): the candle before it closed below
        # (above) EMA 50 (A)
        side = 1 if (ham[j] and tr[j - 1] < 0) else -1 if (star[j] and tr[j - 1] > 0) else 0
        if not side:
            continue
        trig = float(b.h[j]) if side > 0 else float(b.l[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the hammer's lowest point (03:03), the star's highest (07:40)
        # the next candle must form above the hammer (02:15): in when it goes above it (02:54); below the star (07:20),
        # in during that next candle (07:40): a stop order at its high (low) for that candle only (A)
        i_in = _njo19_break(day, d, side, trig, stop, int(b.start[j]) + 2 * NJO19_TF - 1)
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14
        if _atm_leg(ctx_, picks, "NJO-19", day, i_in, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo19, njo19_x = _place2("NJO-19")


# ── NJO-20 Neeraj joshi: inverted hammer / hanging man on NIFTY 5 minutes, bought on a break of it during the next candle ─
META_NJO20 = dict(sid="NJO-20", name="Inverted hammer / hanging man on NIFTY 5 minutes: after a close below EMA 50, an inverted hammer's "
                  "high broken in the next candle buys the ATM call (a hanging man's low: the put); stop its other end; 2R",
                  chan="Neeraj joshi", video="lQpulkxLHe0", tfs=(1,), limits="L3", origin="completed")

NJO20_TF = 5                            # 5-minute candles (A: the plan's default; his lesson names no timeframe)
NJO20_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)


def _njo20_break(day, d, side, trig, stop, until_ist):
    """The stop order of the candle after the pattern: the first NIFTY print after snapshot d beyond trig (above for a
    call, below for a put) up to the IST minute until_ist and before 15:00; None if a print at or through the stop
    comes first, or the candle (or the window) ends without a break (or it is not recorded yet)."""
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) > until_ist or int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - trig) > 0:
            return i
        if side * (s - stop) <= 0:
            return None
    return None


def _njo20_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO20_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 up,
    if int((b.off < 0).sum()) < NJO20_WARM:            # never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    inv = _star(b.o, b.h, b.l, b.c)                    # inverted hammer: a long upper wick (05:05), little or no lower wick
    hang = _hammer(b.o, b.h, b.l, b.c)                 # hanging man: the hammer's shape (03:17); either colour (05:43):
    ist = _ist_min(day)                                # the plan's star and hammer shapes (A)
    trades, busy = 0, -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # pattern candles closing 09:25-15:00, 3 trades a day (A)
            break
        if d <= busy or int(b.off[j - 1]) != 0 or int(b.start[j]) - int(b.start[j - 1]) != NJO20_TF:
            continue                                   # one position at a time; the candle just before it, today (A)
        # the inverted hammer in a down trend, as the hammer (05:24); the hanging man in an up trend (03:30): the candle
        # before it closed below (above) EMA 50 (A)
        side = 1 if (inv[j] and tr[j - 1] < 0) else -1 if (hang[j] and tr[j - 1] > 0) else 0
        if not side:
            continue
        trig = float(b.h[j]) if side > 0 else float(b.l[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the inverted hammer's lowest point (06:17), the hanging
        # man's highest (04:23); the next candle must form higher (05:50) / below (04:06), in during it (06:17, 04:23):
        # a stop order at its high (low) for that candle only (A)
        i_in = _njo20_break(day, d, side, trig, stop, int(b.start[j]) + 2 * NJO20_TF - 1)
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14
        if _atm_leg(ctx_, picks, "NJO-20", day, i_in, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo20, njo20_x = _place2("NJO-20")


# ── NJO-21 Neeraj joshi: bullish / bearish engulfing on NIFTY 5 minutes, bought on a break of it during the next candle ──
META_NJO21 = dict(sid="NJO-21", name="Engulfing on NIFTY 5 minutes: a green candle engulfing a red one closed below EMA 50, its high "
                  "broken in the next candle, buys the ATM call; stop its low (mirror: the put, stop the green's high); 2R",
                  chan="Neeraj joshi", video="lQpulkxLHe0", tfs=(1,), limits="L3", origin="completed")

NJO21_TF = 5                            # 5-minute candles (A: the plan's default; his lesson names no timeframe)
NJO21_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)


def _njo21_engulf(o, c, side):
    """The record's engulfing at bar j over bar j - 1 (bodies only): bullish (side +1) = a red candle, then a green one
    opening at or below its close and closing above its open; bearish (-1) = a green candle, then a red one opening at
    or above its close and closing below its open. Bar 0 is never one."""
    o, c = np.asarray(o, float), np.asarray(c, float)
    out = np.zeros(len(c), bool)
    if len(c) < 2:
        return out
    po, pc, co, cc = o[:-1], c[:-1], o[1:], c[1:]
    if side > 0:
        out[1:] = (pc < po) & (cc > co) & (co <= pc) & (cc > po)
    else:
        out[1:] = (pc > po) & (cc < co) & (co >= pc) & (cc < po)
    return out


def _njo21_break(day, d, side, trig, stop, until_ist):
    """The stop order of the candle after the pattern: the first NIFTY print after snapshot d beyond trig (above for a
    call, below for a put) up to the IST minute until_ist and before 15:00; None if a print at or through the stop
    comes first, or the candle (or the window) ends without a break (or it is not recorded yet)."""
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) > until_ist or int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - trig) > 0:
            return i
        if side * (s - stop) <= 0:
            return None
    return None


def _njo21_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO21_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 up,
    if int((b.off < 0).sum()) < NJO21_WARM:            # never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    bull = _njo21_engulf(b.o, b.c, 1)                  # the green candle opens below the red one and closes above it
    bear = _njo21_engulf(b.o, b.c, -1)                 # (08:12); the red opens above the green, closes below it (09:26)
    ist = _ist_min(day)
    trades, busy = 0, -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # pattern candles closing 09:25-15:00, 3 trades a day (A)
            break
        if d <= busy or int(b.off[j - 1]) != 0 or int(b.start[j]) - int(b.start[j - 1]) != NJO21_TF:
            continue                                   # one position at a time; both candles today, back to back (A)
        # the red candle in a down trend (07:53), the green one in an up trend (08:57): it closed below (above) EMA 50 (A)
        side = 1 if (bull[j] and tr[j - 1] < 0) else -1 if (bear[j] and tr[j - 1] > 0) else 0
        if not side:
            continue
        trig = float(b.h[j]) if side > 0 else float(b.l[j])
        # stop at the green candle's lowest point (08:40); for the bearish one at the green candle's highest point
        # (09:54), as he says - the first candle's high, not the red candle's
        stop = float(b.l[j]) if side > 0 else float(b.h[j - 1])
        # buy in the next candle (08:34), which must form above the green candle (08:34); short in the next candle forming
        # below (09:45): a stop order at its high (low) for that candle only (A)
        i_in = _njo21_break(day, d, side, trig, stop, int(b.start[j]) + 2 * NJO21_TF - 1)
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14
        if _atm_leg(ctx_, picks, "NJO-21", day, i_in, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo21, njo21_x = _place2("NJO-21")


# ── NJO-22 Neeraj joshi: bullish / bearish harami on NIFTY 5 minutes, bought on a break of it during the next candle ─────
META_NJO22 = dict(sid="NJO-22", name="Harami on NIFTY 5 minutes: a big red candle closing below EMA 50, then a green one inside its body; "
                  "its high broken in the next candle buys the ATM call, stop the big candle's low (mirror: the put); 2R",
                  chan="Neeraj joshi", video="sCUmaT3QkjE", tfs=(1,), limits="L3", origin="completed")

NJO22_TF = 5                            # 5-minute candles (A: the plan's default, inside his 5, 10 or 15 minutes, 03:28)
NJO22_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)
NJO22_BIG = 20                          # 'big': a body at least the mean body of the 20 candles before it (A)


def _njo22_break(day, d, side, trig, stop, until_ist):
    """The stop order of the candle after the pattern: the first NIFTY print after snapshot d beyond trig (above for a
    call, below for a put) up to the IST minute until_ist and before 15:00; None if a print at or through the stop
    comes first, or the candle (or the window) ends without a break (or it is not recorded yet)."""
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) > until_ist or int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - trig) > 0:
            return i
        if side * (s - stop) <= 0:
            return None
    return None


def _njo22_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO22_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 and the
    if int((b.off < 0).sum()) < NJO22_WARM:            # 20-candle body average up, never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    body = _body(b.o, b.c)
    ist = _ist_min(day)
    trades, busy = 0, -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # pattern candles closing 09:25-15:00, 3 trades a day (A)
            break
        p = j - 1                                      # the big candle; j the small one inside its body
        if d <= busy or int(b.off[p]) != 0 or int(b.start[j]) - int(b.start[p]) != NJO22_TF or p < NJO22_BIG:
            continue                                   # one position at a time; both candles today, back to back (A)
        big = body[p] > 0 and body[p] >= float(body[p - NJO22_BIG:p].mean())   # a big candle (01:54; A: the average)
        if not big:
            continue
        # a down trend (01:39), a big red candle, then a green one (01:54) opening above the red close (02:02) and closing
        # below the red open (02:15); the mirror in an up trend (04:18): a small red inside the big green body (03:57).
        # The trend: the big candle closed below (above) EMA 50 (A); equal opens allowed (A: intraday candles open at
        # the previous close)
        up = (b.c[p] < b.o[p] and tr[p] < 0 and b.c[j] > b.o[j] and b.o[j] >= b.c[p] and b.c[j] < b.o[p])
        dn = (b.c[p] > b.o[p] and tr[p] > 0 and b.c[j] < b.o[j] and b.o[j] <= b.c[p] and b.c[j] > b.o[p])
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        trig = float(b.h[j]) if side > 0 else float(b.l[j])
        # stop at the first (big) candle's lowest point (02:43, garbled; A: the mirror of the bearish rule), the big
        # green candle's highest point (05:07)
        stop = float(b.l[p]) if side > 0 else float(b.h[p])
        # the next candle forming above the green candle: in there (02:36); below the red one: short (04:58) - a stop
        # order at its high (low) for that candle only (A)
        i_in = _njo22_break(day, d, side, trig, stop, int(b.start[j]) + 2 * NJO22_TF - 1)
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14
        if _atm_leg(ctx_, picks, "NJO-22", day, i_in, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


njo22, njo22_x = _place2("NJO-22")


# ── NJO-23 Neeraj joshi: piercing line / dark cloud cover on NIFTY 5 minutes, bought at the next candle's open, 2R ────────
META_NJO23 = dict(sid="NJO-23", name="Piercing line / dark cloud on NIFTY 5 minutes: a big red candle below EMA 50, then a green one "
                  "opening at or under its close and closing above its middle buys the ATM call (mirror: put); stop its low; 2R",
                  chan="Neeraj joshi", video="sCUmaT3QkjE", tfs=(1,), limits="L3", origin="completed")

NJO23_TF = 5                            # 5-minute candles (A: the plan's default, inside his 5, 10 or 15 minutes)
NJO23_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)
NJO23_BIG = 20                          # 'big': a body at least the mean body of the 20 candles before it (A)


def _njo23_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO23_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 and the
    if int((b.off < 0).sum()) < NJO23_WARM:            # 20-candle body average up, never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    body = _body(b.o, b.c)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # second candles closing 09:25-15:00, 3 trades a day (A)
            break
        p = j - 1                                      # the big first candle; j the second
        if d <= busy or int(b.off[p]) != 0 or int(b.start[j]) - int(b.start[p]) != NJO23_TF or p < NJO23_BIG:
            continue                                   # one position at a time; both candles today, back to back (A)
        big = body[p] > 0 and body[p] >= float(body[p - NJO23_BIG:p].mean())   # a big red (06:47) / green candle (A: the average)
        if not big:
            continue
        mid_p = (float(b.o[p]) + float(b.c[p])) / 2.0  # half, i.e. 50%, of the first candle's body (07:01, 07:46)
        # a down trend (06:44), a big red candle, a green one opening below it (06:05; A: at or under its close) and
        # closing above half its body (07:01); the dark cloud in an up trend (08:11): a red one opening above the green
        # (07:38) and closing below half its body (07:46). The trend: the big candle closed below (above) EMA 50 (A)
        up = (b.c[p] < b.o[p] and tr[p] < 0 and b.c[j] > b.o[j] and b.o[j] <= b.c[p] and b.c[j] > mid_p)
        dn = (b.c[p] > b.o[p] and tr[p] > 0 and b.c[j] < b.o[j] and b.o[j] >= b.c[p] and b.c[j] < mid_p)
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # in in the candle after the pattern (07:14, 08:43): bought at the
        # second candle's close, filled at the next minute, the next candle's open (A)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # below the green candle's lowest point (07:14), above the
        risk = side * (s_in - stop)                            # red candle's highest (08:43; A: at it, no buffer)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-23", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo23, njo23_x = _place2("NJO-23")


# ── NJO-24 Neeraj joshi: morning / evening star on NIFTY 5 minutes, bought at the next candle's open, 2R ──────────────────
META_NJO24 = dict(sid="NJO-24", name="Morning / evening star on NIFTY 5 minutes: a big red candle below EMA 50, an even-wicked doji, then "
                  "a green candle at least as big buys the ATM call at its close (mirror: put); stop the doji's low; 2R",
                  chan="Neeraj joshi", video="sCUmaT3QkjE", tfs=(1,), limits="L3", origin="completed")

NJO24_TF = 5                            # 5-minute candles (A: the plan's default, inside his 5, 10 or 15 minutes)
NJO24_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)
NJO24_BIG = 20                          # 'big': a body at least the mean body of the 20 candles before it (A)
NJO24_EVEN = 0.5                        # 'both wicks equal': the shorter at least half the longer (A)


def _njo24_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO24_TF, n_prev=2)          # NIFTY 5 minutes (A), two earlier sessions warm the EMA 50 and the
    if int((b.off < 0).sum()) < NJO24_WARM:            # 20-candle body average up, never today's later candles (A)
        return
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    body = _body(b.o, b.c)
    doji = _doji(b.o, b.h, b.l, b.c)                   # a small body (09:26): at most 10% of the range, the plan's doji (A)
    uw = b.h - np.maximum(b.o, b.c)
    lw = np.minimum(b.o, b.c) - b.l
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # third candles closing 09:30-15:00, 3 trades a day (A)
            break
        a, m = j - 2, j - 1                            # the three candles: a (big), m (small), j (big, the other colour)
        if d <= busy or int(b.off[a]) != 0 or int(b.start[j]) - int(b.start[a]) != 2 * NJO24_TF or a < NJO24_BIG:
            continue                                   # one position at a time; all three candles today, back to back (A)
        big = body[a] > 0 and body[a] >= float(body[a - NJO24_BIG:a].mean())   # a big first candle (09:32; A: the average)
        # the small candle of any colour (09:26) with both wicks equal (09:32): a doji with range, its shorter wick at
        # least half its longer one (A)
        small = (b.h[m] > b.l[m] and doji[m] and min(uw[m], lw[m]) >= NJO24_EVEN * max(uw[m], lw[m]))
        if not (big and small):
            continue
        # a down trend (10:03), a big red candle, the small one, then a big green candle equal to or bigger than the first
        # (09:32); the evening star in an up trend: a big green, a small one, a big red as big or bigger (11:16, 11:26).
        # The trend: the first candle closed below (above) EMA 50 (A)
        up = b.c[a] < b.o[a] and tr[a] < 0 and b.c[j] > b.o[j] and body[j] >= body[a]
        dn = b.c[a] > b.o[a] and tr[a] > 0 and b.c[j] < b.o[j] and body[j] >= body[a]
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # in in the candle after the big third one (10:57, 12:25): bought at
        # its close, filled at the next minute, the next candle's open (A)
        stop = float(b.l[m]) if side > 0 else float(b.h[m])   # the second candle's low (10:57); a little above the small
        risk = side * (s_in - stop)                            # candle's highest point (12:25; A: at it, no buffer)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-24", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo24, njo24_x = _place2("NJO-24")


# ── NJO-25 Neeraj joshi: double bottom / top from today's 5-bar fractals on NIFTY 5 minutes, a close through the neckline ─
META_NJO25 = dict(sid="NJO-25", name="Double bottom / top on NIFTY 5 minutes: today's two latest fractal lows within 0.15%, the first below "
                  "EMA 50; a close above the high between them buys the ATM call (mirror: put); stop its low; target the height",
                  chan="Neeraj joshi", video="OzIt1SEisBY", tfs=(1,), limits="L3", origin="moved+completed")

NJO25_TF = 5                            # 5-minute candles (A: the plan's default; any timeframe works, 02:44)
NJO25_WARM = 75                         # at least 75 earlier 5-minute candles (a session) before the day (A)
NJO25_TOL = 0.0015                      # the second bottom at or close to the first (02:18): within 0.15% (A: the plan's default)


def _njo25_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO25_TF, n_prev=2)          # NIFTY 5 minutes (A: moved from Bank Nifty), two earlier sessions
    if int((b.off < 0).sum()) < NJO25_WARM or not (b.off == 0).any():   # warm the EMA 50 up, never today's later
        return                                                           # candles (A)
    tr = _trend50(b.c)                                 # +1 / -1: a close above / below its EMA 50 (A: the trend by eye)
    first = int(np.flatnonzero(b.off == 0)[0])
    ist = _ist_min(day)
    lows, highs = [], []                               # today's confirmed fractals in order: (candle, value)
    done = set()                                       # patterns already broken out, dropped or traded: each used once (A)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # breakout closes 09:20-15:00, 3 trades a day (A)
            break
        if j - 4 >= first:                             # the bottoms and tops: the head's 5-bar fractals of today's candles,
            fh, fl = _fractals(b.h[j - 4:j + 1], b.l[j - 4:j + 1])   # the one two candles back known at this close (A)
            if np.isfinite(fl[-1]):
                lows.append((j - 2, float(fl[-1])))
            if np.isfinite(fh[-1]):
                highs.append((j - 2, float(fh[-1])))
        fire = []
        for side, pts in ((1, lows), (-1, highs)):
            if len(pts) < 2:
                continue
            (q1, v1), (q2, v2) = pts[-2], pts[-1]      # the two latest: the first and second bottom (top)
            key = (side, q1, q2)
            # a W after a fall (01:19), the second bottom at or near the first (02:18); the M after a rise (07:47): the
            # first bottom's candle closed below EMA 50, the first top's above (A)
            if key in done or abs(v2 - v1) > NJO25_TOL * v1 or int(tr[q1]) != -side:
                continue
            seg = b.h[q1 + 1:q2] if side > 0 else b.l[q1 + 1:q2]
            neck = float(seg.max()) if side > 0 else float(seg.min())   # the neckline at the resistance between them (03:30)
            ext = min(v1, v2) if side > 0 else max(v1, v2)              # the support line under the bottoms (A: the lower)
            if side * (float(b.c[j]) - ext) < 0:       # a close beyond the bottoms (tops) before the break: dropped (A)
                done.add(key)
                continue
            if side * (float(b.c[j]) - neck) > 0:      # a candle closing above the neckline (03:37) / below the support
                fire.append((side, key, neck, ext))    # line of the M (08:40)
        if len(fire) != 1:                             # (both at one close: neither, A)
            done.update(f[1] for f in fire)
            continue
        side, key, neck, ext = fire[0]
        if d <= busy:                                  # one position at a time: a breakout during a trade uses it up (A)
            done.add(key)
            continue
        s_in = float(b.c[j])                           # in on the next candle (03:43, 08:40): bought at the breakout close,
        # filled at the next minute (A); stop at that candle's lowest point (03:49) / highest point (08:56)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            done.add(key)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills:
            #                                            the pattern waits for the next close beyond its neckline
        done.add(key)
        # target: the support-to-neckline distance (04:00, 09:04) added to the entry (05:59); else the desk's 15:14 close
        i_out = _spot_exit(day, d, side, stop, s_in + side * abs(neck - ext))
        k = _atm_leg(ctx_, picks, "NJO-25", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo25, njo25_x = _place2("NJO-25")


# ── NJO-26 Neeraj joshi: support bounce / resistance rejection at live 5-bar fractal levels on NIFTY 5 minutes ──────────
META_NJO26 = dict(sid="NJO-26", name="Support bounce on NIFTY 5 minutes: a candle touching the latest unbroken fractal low and closing "
                  "above it buys the ATM call (mirror at the fractal high: put); stop its low (high); target the other level or 2R",
                  chan="Neeraj joshi", video="WsCUyzrkss0", tfs=(1,), limits="L3", origin="moved+completed")

NJO26_TF = 5                            # 5-minute candles (A: the plan's default; he draws by eye)
NJO26_PREV = 2                          # levels from today's candles and the two earlier recorded sessions' (A)


def _njo26_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO26_TF, n_prev=NJO26_PREV)   # NIFTY (A: moved from Bank Nifty), earlier sessions first
    if not (b.off == 0).any():
        return
    ist = _ist_min(day)
    lows, highs = [], []                               # live levels in order of confirmation: [candle, value, traded]
    trades, busy, last = 0, -1, None
    for j in range(len(b.c)):
        today = int(b.off[j]) == 0
        d = int(b.dec[j])
        if today and (d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3):   # closes 09:20-15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        side, lvl = 0, None
        if today and d > busy:                         # one position at a time (A)
            # the levels known before this candle closed: S = the latest live fractal low under its close, R = the
            # latest live fractal high over it; buy at the support, sell at the resistance (06:28), intraday too (06:44)
            S = next((x for x in reversed(lows) if x[1] < c), None)
            R = next((x for x in reversed(highs) if x[1] > c), None)
            call = S is not None and not S[2] and float(b.l[j]) <= S[1]   # its low reaches the support, the close back
            put = R is not None and not R[2] and float(b.h[j]) >= R[1]    # above it; the mirror at the resistance (A)
            if call != put:                            # (a candle doing both: neither, A)
                side, lvl = (1, S) if call else (-1, R)
        # a support stays live until a candle closes below it, a resistance until one closes above it (A)
        lows = [x for x in lows if not c < x[1]]
        highs = [x for x in highs if not c > x[1]]
        if j >= 4:                                     # where a fall stopped (02:03) / a rise stopped (01:56): the head's
            fh, fl = _fractals(b.h[j - 4:j + 1], b.l[j - 4:j + 1])   # 5-bar fractals, known at the second candle after (A)
            if np.isfinite(fl[-1]):
                lows.append([j - 2, float(fl[-1]), False])
            if np.isfinite(fh[-1]):
                highs.append([j - 2, float(fh[-1]), False])
        if not side:
            continue
        s_in = c                                       # bought at the touching candle's close, filled at the next minute (A)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # a little below the support (09:22): the candle's low (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        # target: the resistance (09:35) - the latest live fractal high above the entry (the support for a put), else 1:2
        opp = next((x[1] for x in reversed(highs if side > 0 else lows) if side * (x[1] - s_in) > 0), None)
        tgt = opp if opp is not None else s_in + 2 * side * risk
        i_out = _spot_exit(day, d, side, stop, tgt)    # NIFTY's print at the stop or the target; else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-26", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        lvl[2] = True                                  # each level trades once (A)
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo26, njo26_x = _place2("NJO-26")


# ── NJO-27 Neeraj joshi: live 5-bar fractal levels broken on NIFTY 5 minutes, puts at once, calls after a second close ───
META_NJO27 = dict(sid="NJO-27", name="Level break on NIFTY 5 minutes: a close below the latest unbroken fractal low buys the ATM put; two "
                  "closes above the latest unbroken fractal high, the ATM call; stop the signal's other end; next level or 2R",
                  chan="Neeraj joshi", video="WsCUyzrkss0", tfs=(1,), limits="L3", origin="moved+completed")

NJO27_TF = 5                            # 5-minute candles (A: the plan's default; he draws by eye)
NJO27_PREV = 2                          # levels from today's candles and the two earlier recorded sessions' (A)


def _njo27_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, NJO27_TF, n_prev=NJO27_PREV)   # NIFTY (A: moved from Bank Nifty), earlier sessions first
    if not (b.off == 0).any():
        return
    ist = _ist_min(day)
    lows, highs = [], []                               # live levels in order of confirmation: (candle, value)
    pend = None                                        # a resistance broken by a close, waiting for one more: (value, candle)
    trades, busy, last = 0, -1, None
    for j in range(len(b.c)):
        today = int(b.off[j]) == 0
        d = int(b.dec[j])
        if today and (d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3):   # closes 09:20-15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        # the levels known before this candle closed. Put: a close below the latest live fractal low - the support broken,
        # buy the put (08:37). Call: the close after a close above the latest live fractal high also above that level -
        # after the break wait a little, then buy (08:10; A: one more 5-minute close); both candles today, back to back (A)
        put = today and bool(lows) and c < lows[-1][1]
        call = (today and pend is not None and pend[1] == j - 1 and int(b.off[j - 1]) == 0
                and int(b.start[j]) - int(b.start[j - 1]) == NJO27_TF and c > pend[0])
        pend = (highs[-1][1], j) if (highs and c > highs[-1][1]) else None   # this close breaks the latest resistance
        # a support stays live until a candle closes below it, a resistance until one closes above it (A)
        lows = [x for x in lows if not c < x[1]]
        highs = [x for x in highs if not c > x[1]]
        if j >= 4:                                     # where a fall stopped / a rise stopped: the head's 5-bar fractals,
            fh, fl = _fractals(b.h[j - 4:j + 1], b.l[j - 4:j + 1])   # known at the second candle after (A)
            if np.isfinite(fl[-1]):
                lows.append((j - 2, float(fl[-1])))
            if np.isfinite(fh[-1]):
                highs.append((j - 2, float(fh[-1])))
        if put == call or d <= busy:                   # one position at a time (A); a close doing both: neither (A)
            continue
        side = 1 if call else -1
        s_in = c                                       # bought at the signal close, filled at the next minute (A)
        # stop: the breakdown candle's high; for the call the lower low of the breakout and the waiting candle (A)
        stop = float(min(b.l[j - 1], b.l[j])) if side > 0 else float(b.h[j])
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        # target: the next level - after the first support broke, price came straight to the second (08:31): the nearest
        # live fractal low below the entry (high above it for the call), else 1:2 (A)
        nxt = [x[1] for x in (highs if side > 0 else lows) if side * (x[1] - s_in) > 0]
        tgt = (min(nxt) if side > 0 else max(nxt)) if nxt else s_in + 2 * side * risk
        i_out = _spot_exit(day, d, side, stop, tgt)    # NIFTY's print at the stop or the target; else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NJO-27", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo27, njo27_x = _place2("NJO-27")


# ── NJO-28 Neeraj joshi: Day Sniper on NIFTY 15 minutes - a gap day's limit at the first candle's close, 09:30-09:44, 2R ─
META_NJO28 = dict(sid="NJO-28", name="Day Sniper on NIFTY 15 minutes: on a gap-up day (9:15 candle wholly above the prior 15:15 one) "
                  "a print at or below the 9:15 close by 9:44 buys the ATM call (gap down: the put); stop its low (high); 2R",
                  chan="Neeraj joshi", video="5G7l_rDrnlo", tfs=(1,), limits="L3", origin="moved+completed")


def _njo28_gap(days, di):
    """The gap reading shared by the gap methods (A): (side, F = (o, h, l, c) of today's first 15-minute candle, its
    decision snapshot) - side +1 when F's low is above the high of L, the previous recorded session's last 15-minute
    candle (its 15:15-15:29 prints and the 15:30 close), -1 when F's high is below L's low, 0 otherwise; None when the day's first print is not
    at 09:15, F is not closed yet, or there is no previous session (at most 2 weekdays back) with a 15:15 candle."""
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    o, h, l, c, dec, start = _ibars(day, 15)
    ist = _ist_min(day)
    if not len(c) or int(ist[0]) != T(9, 15) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    po, ph, pl, pc, pdec, pst = _ibars(prev, 15)
    q = np.flatnonzero(pst == T(15, 15))
    if not len(q):
        return None
    LH, LL = float(ph[q[0]]), float(pl[q[0]])
    q30 = np.flatnonzero(pst == T(15, 30))             # the session's 15:30 print is L's close, as on a chart (A): the
    if len(q30):                                       # recorder's NIFTY print stands still from 15:15 until that close
        LH, LL = max(LH, float(ph[q30[0]])), min(LL, float(pl[q30[0]]))
    F = (float(o[0]), float(h[0]), float(l[0]), float(c[0]))
    side = 1 if F[2] > LH else -1 if F[1] < LL else 0   # a space between the two candles (01:51, 02:08)
    return side, F, int(dec[0])


def _njo28_ctx(ctx_, picks, days, di):
    day = days[di]
    g = _njo28_gap(days, di)                           # a gap-up (00:55; A: F wholly above L) buys; the mirror sells (09:51)
    if g is None or not g[0]:
        return
    side, (fo, fh, fl, fc), d0 = g
    ist = _ist_min(day)
    stop = fl if side > 0 else fh                      # just below the first candle's low (08:07), at its high for the short
    i_in = None                                        # side (11:00; A: at the level, his 50-paise buffer dropped)
    for i in range(d0, len(day.t)):                    # the limit at F's close (08:00) lives for the next 15 minutes (03:32)
        t = int(ist[i])
        if t > T(9, 44):                               # not filled by 09:44: no trade that day (09:42)
            break
        s = float(day.spot[i])
        if t >= T(9, 30) and np.isfinite(s) and side * (s - fc) <= 0:   # a print at or below the close (A: on NIFTY's prints)
            i_in = i
            break
    if i_in is None:
        return
    s_in = float(day.spot[i_in])                       # the NIFTY entry level: the print that fills the limit (A)
    risk = side * (s_in - stop)
    if not risk > 0:                                   # that print already at or through the stop: no trade (A)
        return
    i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14
    _atm_leg(ctx_, picks, "NJO-28", day, i_in, side, i_out, risk)      # the current weekly ATM call / put (A); one a day


njo28, njo28_x = _place2("NJO-28")


# ── NJO-29 Neeraj joshi: gap day first 15-minute range breakout (2023) on NIFTY 15 minutes, out on a reversal pattern ────
META_NJO29 = dict(sid="NJO-29", name="Gap-day 9:15 candle breakout on NIFTY 15 minutes: on a gap-up day a close above the 9:15 "
                  "candle's high buys the ATM call (gap down: below its low, the put); stop its other end; out on a reversal "
                  "pattern", chan="Neeraj joshi", video="Br8-ipCt4mg", tfs=(1,), limits="L3", origin="moved+completed")

NJO29_AVG = 20                          # "big" = a body at least the average body of the previous 20 candles (A)


def _njo29_gap(days, di):
    """The gap reading shared by the gap methods (A): (side, F = (o, h, l, c) of today's first 15-minute candle, its
    decision snapshot) - side +1 when F's low is above the high of L, the previous recorded session's last 15-minute
    candle (its 15:15-15:29 prints and the 15:30 close), -1 when F's high is below L's low, 0 otherwise; None when the day's first print is not
    at 09:15, F is not closed yet, or there is no previous session (at most 2 weekdays back) with a 15:15 candle."""
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    o, h, l, c, dec, start = _ibars(day, 15)
    ist = _ist_min(day)
    if not len(c) or int(ist[0]) != T(9, 15) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    po, ph, pl, pc, pdec, pst = _ibars(prev, 15)
    q = np.flatnonzero(pst == T(15, 15))
    if not len(q):
        return None
    LH, LL = float(ph[q[0]]), float(pl[q[0]])
    q30 = np.flatnonzero(pst == T(15, 30))             # the session's 15:30 print is L's close, as on a chart (A): the
    if len(q30):                                       # recorder's NIFTY print stands still from 15:15 until that close
        LH, LL = max(LH, float(ph[q30[0]])), min(LL, float(pl[q30[0]]))
    F = (float(o[0]), float(h[0]), float(l[0]), float(c[0]))
    side = 1 if F[2] > LH else -1 if F[1] < LL else 0   # the open far above the previous close, a gap between (01:00; A)
    return side, F, int(dec[0])


def _njo29_rev(o, h, l, c, avg, q, side):
    """Candle q completes one of the record's reversal patterns against a `side` position (+1: a call, the bearish ones;
    -1: a put, the bullish mirrors) - shapes from his candlestick lessons, no trend filter, no confirming candle (A).
    avg[k] = the mean body of the 20 candles before k; a 'big' candle has a body at least that."""
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-9)
    uw, lw = h - np.maximum(o, c), np.minimum(o, c) - l
    green, red = c > o, c < o
    hammer = lw[q] >= 2 * max(body[q], 1e-9) and uw[q] <= 0.25 * rng[q]     # hanging man (call) / hammer (put)
    star = uw[q] >= 2 * max(body[q], 1e-9) and lw[q] <= 0.25 * rng[q]       # shooting star (call) / inverted hammer (put)
    if hammer or star:
        return True
    p, a = q - 1, q - 2

    def big(k):
        return np.isfinite(avg[k]) and body[k] >= avg[k]

    def doji(k):                                       # the star's middle candle: a small body, wicks on both sides
        return body[k] <= 0.10 * rng[k] and min(uw[k], lw[k]) >= 0.5 * max(uw[k], lw[k])
    if side > 0:
        return bool((green[p] and red[q] and o[q] >= c[p] and c[q] < o[p])                          # bearish engulfing
                    or (green[p] and big(p) and red[q] and o[q] <= c[p] and c[q] > o[p])            # bearish harami
                    or (green[p] and big(p) and red[q] and o[q] >= c[p] and c[q] < (o[p] + c[p]) / 2)   # dark cloud
                    or (green[a] and big(a) and doji(p) and red[q] and body[q] >= body[a]))       # evening star
    return bool((red[p] and green[q] and o[q] <= c[p] and c[q] > o[p])                              # bullish engulfing
                or (red[p] and big(p) and green[q] and o[q] >= c[p] and c[q] < o[p])                # bullish harami
                or (red[p] and big(p) and green[q] and o[q] <= c[p] and c[q] > (o[p] + c[p]) / 2)   # piercing line
                or (red[a] and big(a) and doji(p) and green[q] and body[q] >= body[a]))           # morning star


def _njo29_ctx(ctx_, picks, days, di):
    day = days[di]
    g = _njo29_gap(days, di)                           # a gap-up stock buys, a gap-down one sells (00:18, 00:34)
    if g is None or not g[0]:
        return
    side, (fo, fh, fl, fc), d0 = g
    b = _series(days, di, 15, n_prev=2)                # 15-minute candles (01:30); two earlier sessions for the body average (A)
    keep = b.start < T(15, 30)                         # the recorder's lone 15:30 print is not a candle (A)
    o, h, l, c, dec, off = (np.asarray(x)[keep] for x in (b.o, b.h, b.l, b.c, b.dec, b.off))
    if int((off < 0).sum()) < NJO29_AVG or not (off == 0).any():
        return
    body = np.abs(c - o)
    avg = np.full(len(c), np.nan)
    for k in range(NJO29_AVG, len(c)):
        avg[k] = float(body[k - NJO29_AVG:k].mean())
    today = [int(j) for j in np.flatnonzero(off == 0)]
    first = today[0]
    ist = _ist_min(day)
    lvl = fh if side > 0 else fl                       # lines at the first candle's high and low (02:20)
    stop = fl if side > 0 else fh                      # stop at its lowest point (02:32); the short's at its high (05:36; A)
    for n, j in enumerate(today):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY:      # closes to 15:00 (A)
            break
        if j == first or side * (float(c[j]) - lvl) <= 0:
            continue
        # a candle closing above the high line buys (04:10); below the low line, the short (05:36)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_x = None                                     # no fixed target: out on the close of the first later candle that
        for jj in today[n + 1:]:                       # completes a reversal pattern (02:50, 05:52); else 15:14 (A)
            dd = int(dec[jj])
            if dd < 0:
                break
            if _njo29_rev(o, h, l, c, avg, jj, side):
                i_x = dd
                break
        i_st = _spot_exit(day, d, side, stop)          # a NIFTY print at or through the stop
        outs = [x for x in (i_x, i_st) if x is not None]
        i_out = min(outs) if outs else None
        if _atm_leg(ctx_, picks, "NJO-29", day, d, side, i_out, risk) is not None:   # the current weekly ATM call / put (A)
            return                                     # only one trade a day (07:26)


njo29, njo29_x = _place2("NJO-29")


# ── NJO-30 Neeraj joshi: gap day first 15-minute range breakout (2024) on NIFTY - the first print beyond it, 2R ──────────
META_NJO30 = dict(sid="NJO-30", name="Gap-day 9:15 candle break on NIFTY 15 minutes: on a gap-up day the first print above the 9:15 "
                  "candle's high buys the ATM call (gap down: below its low, the put); stop its other end; target 2R; one a "
                  "day", chan="Neeraj joshi", video="CdXPfxB08_o", tfs=(1,), limits="L3", origin="moved+completed")


def _njo30_gap(days, di):
    """The gap reading shared by the gap methods (A): (side, F = (o, h, l, c) of today's first 15-minute candle, its
    decision snapshot) - side +1 when F's low is above the high of L, the previous recorded session's last 15-minute
    candle (its 15:15-15:29 prints and the 15:30 close), -1 when F's high is below L's low, 0 otherwise; None when the day's first print is not
    at 09:15, F is not closed yet, or there is no previous session (at most 2 weekdays back) with a 15:15 candle."""
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    o, h, l, c, dec, start = _ibars(day, 15)
    ist = _ist_min(day)
    if not len(c) or int(ist[0]) != T(9, 15) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    po, ph, pl, pc, pdec, pst = _ibars(prev, 15)
    q = np.flatnonzero(pst == T(15, 15))
    if not len(q):
        return None
    LH, LL = float(ph[q[0]]), float(pl[q[0]])
    q30 = np.flatnonzero(pst == T(15, 30))             # the session's 15:30 print is L's close, as on a chart (A): the
    if len(q30):                                       # recorder's NIFTY print stands still from 15:15 until that close
        LH, LL = max(LH, float(ph[q30[0]])), min(LL, float(pl[q30[0]]))
    F = (float(o[0]), float(h[0]), float(l[0]), float(c[0]))
    side = 1 if F[2] > LH else -1 if F[1] < LL else 0   # closed near 715, opened 725: a gap seen between (15:46; A)
    return side, F, int(dec[0])


def _njo30_ctx(ctx_, picks, days, di):
    day = days[di]
    g = _njo30_gap(days, di)                           # a gap-up opening (15:05), the gap-down mirror (17:08)
    if g is None or not g[0]:
        return
    side, (fo, fh, fl, fc), d0 = g
    ist = _ist_min(day)
    lvl = fh if side > 0 else fl                       # lines at the first 15-minute candle's high and low (16:10)
    i_in = None
    for i in range(d0, len(day.t)):                    # a candle breaking the high: entry in that candle (16:17); the low (18:06)
        t = int(ist[i])
        if t >= B2_LAST_ENTRY:                         # breaks from 09:30 to 15:00 (A)
            break
        s = float(day.spot[i])
        if t >= T(9, 30) and np.isfinite(s) and side * (s - lvl) > 0:   # the first print beyond the line (A)
            i_in = i
            break
    if i_in is None:
        return
    stop = fl if side > 0 else fh                      # below the first candle's lowest point (16:26); a little above its high
    s_in = float(day.spot[i_in])                       # for the short (18:15; A: at the level, no buffer); the break print is
    risk = side * (s_in - stop)                        # the NIFTY entry level (A)
    if not risk > 0:
        return
    i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # 2 x the stop (16:33; A: on NIFTY); else 15:14
    _atm_leg(ctx_, picks, "NJO-30", day, i_in, side, i_out, risk)      # the current weekly ATM call / put (A); one a day (15:13)


njo30, njo30_x = _place2("NJO-30")


# ── NJO-31 Neeraj joshi: sideways range breakout on NIFTY 5 minutes - today's fractal tops and bottoms, option volume, 2R ─
META_NJO31 = dict(sid="NJO-31", name="Range breakout on NIFTY 5 minutes: 2 fractal tops and 2 bottoms within 0.15% each; a close "
                  "above (below), no taller than the range, on ATM call (put) volume over its 20-bar mean buys; stop the "
                  "candle's other end; 2R", chan="Neeraj joshi", video="CdXPfxB08_o", tfs=(1,), limits="L3",
                  origin="moved+completed")

NJO31_TOL = 0.0015                      # two tops (bottoms) within 0.15% of each other (A: the plan's equal-level default)
NJO31_AVG = 20                          # the option's average volume of its previous 20 five-minute candles (A)


def _njo31_vol(sessions, key):
    """The contract's own 5-minute volume chart over `sessions` (oldest first, today last): arrays (start, vol, off) of
    its candles (5-minute slots from 09:15 with at least one two-sided quote); a candle's volume is the contract's traded
    volume over its minutes (the rise in its recorded day volume, _minute_vol); off -1 = the previous session. The
    recorder's lone 15:30 snapshot is not a candle (A)."""
    S, V, F = [], [], []
    for off, sess in enumerate(sessions, start=1 - len(sessions)):
        start = _bars(sess.t, _mids(sess, key), 5)[5]
        slot = (_ist_min(sess) - T(9, 15)) // 5
        mv = _minute_vol(sess, key)
        for s0 in start:
            if int(s0) >= T(15, 30):
                continue
            S.append(int(s0))
            V.append(float(mv[slot == (int(s0) - T(9, 15)) // 5].sum()))
            F.append(off)
    return np.array(S, np.int64), np.array(V, float), np.array(F, np.int64)


def _njo31_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5 minutes (06:54); today's candles only (A)
    ist = _ist_min(day)
    prev = O.previous_session(days, di)
    charts = {}

    def vol_ok(key, s0):                               # the breakout candle's volume above the volume MA (09:24, 10:05): the
        if key not in charts:                          # option's own, above the mean of its previous 20 candles (A)
            ss = ([prev] if prev is not None and key in prev.q else []) + [day]
            charts[key] = _njo31_vol(ss, key)
        S, V, F = charts[key]
        q = np.flatnonzero((F == 0) & (S == s0))
        if not len(q) or int(q[0]) < NJO31_AVG:        # fewer than 20 earlier candles of that option: no trade (A)
            return False
        q = int(q[0])
        return bool(V[q] > float(V[q - NJO31_AVG:q].mean()))

    highs, lows = [], []                               # today's confirmed 5-bar fractals in order: (candle, value) (A)
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # breakout closes to 15:00, 3 trades a day (A)
            break
        side, top, bot = 0, np.nan, np.nan
        if len(highs) >= 2 and len(lows) >= 2:         # lines along the tops and the bottoms (07:18): the two latest fractal
            (qa, ha), (qb, hb) = highs[-2], highs[-1]  # highs within 0.15% and the two latest fractal lows within 0.15%;
            (ra, la), (rb, lb) = lows[-2], lows[-1]    # top = the higher high, bottom = the lower low (A)
            top, bot = max(ha, hb), min(la, lb)
            q0 = min(qa, ra)
            if abs(hb - ha) <= NJO31_TOL * ha and abs(lb - la) <= NJO31_TOL * la and top > bot and \
                    bool(((c[q0:j] >= bot) & (c[q0:j] <= top)).all()):   # sideways: no close outside since the earliest (A)
                side = 1 if c[j] > top else -1 if c[j] < bot else 0      # a close above the top line buys (08:09), below
        if j >= 4:                                     # the bottom line shorts (08:22); fractals confirmed by this close
            fh, fl = _fractals(h[j - 4:j + 1], l[j - 4:j + 1])           # count from the next candle (A)
            if np.isfinite(fh[-1]):
                highs.append((j - 2, float(fh[-1])))
            if np.isfinite(fl[-1]):
                lows.append((j - 2, float(fl[-1])))
        if not side or d <= busy:                      # one position at a time: a breakout during a trade is dropped (A)
            continue
        if float(h[j] - l[j]) > top - bot:             # a very big breakout candle: avoid (11:41, 11:57; A: taller than the range)
            continue
        key = _key(day, _atm(day, d), "C" if side > 0 else "P")
        if key is None or not vol_ok(key, int(start[j])):   # volume decides (09:09, 09:24); moved to the option's own (A)
            continue
        s_in = float(c[j])                             # in in the candle after the breakout candle (11:26): bought at its
        stop = float(l[j]) if side > 0 else float(h[j])   # close, filled at the next minute; stop beyond the breakout candle
        risk = side * (s_in - stop)                    # (08:39, 10:47; A: at its other end, no buffer)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 2 x the stop (09:09) on NIFTY; else 15:14
        k = _atm_leg(ctx_, picks, "NJO-31", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


njo31, njo31_x = _place2("NJO-31")


# ── NJO-32 Neeraj joshi: the 9:20 VWAP + EMA 7 setup (2022) on the gap side's 09:15 ATM option's own premium chart, trail ─
META_NJO32 = dict(sid="NJO-32", name="9:20 VWAP + EMA 7 on the option's 5-minute chart: a NIFTY gap up (down) picks the 09:15 ATM "
                  "call (put); its green first candle rises through its VWAP, EMA 7 below it: a high break buys; stop its low; "
                  "1R trail", chan="Neeraj joshi", video="GXSNSC3LHZY", tfs=(1,), limits="L3", origin="moved+completed")

NJO32_EMA = 7                           # the EMA changed from 9 to 7 (02:40, 03:26)


def _njo32_first(day, prev, key, m):
    """The contract's first 5-minute premium candle from its 09:15-09:19 one-minute mids and what the 9:20 setup reads on
    it: (O1, H1, L1, C1, decision snapshot, VWAP, EMA 7), or None. The VWAP is the desk's own premium VWAP (each mid
    weighted by the minute's traded volume) over those minutes only; the EMA 7 runs over the same contract's previous-
    session 5-minute closes, then C1 (no previous-session candle: None) (A)."""
    o, h, l, c, dec, start = _bars(day.t, m, 5)
    ist = _ist_min(day)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or not np.isfinite(m[0]) or int(ist[0]) != T(9, 15):
        return None                                    # the candle opens with the 09:15 mid and is closed (A)
    v = _minute_vol(day, key)
    w = (ist >= T(9, 15)) & (ist <= T(9, 19)) & np.isfinite(m) & (v > 0)
    if not float(v[w].sum()) > 0:
        return None                                    # no volume traded in the first candle: no VWAP (A)
    vw = float((m[w] * v[w]).sum() / v[w].sum())
    po, ph, pl, pc, pdec, pstart = _bars(prev.t, _mids(prev, key), 5)
    pc = pc[pstart < T(15, 30)]                        # the recorder's lone 15:30 snapshot is not a candle (A)
    if not len(pc):
        return None
    ema = float(I.ema(np.r_[pc, c[0]], NJO32_EMA)[-1])
    return float(o[0]), float(h[0]), float(l[0]), float(c[0]), int(dec[0]), vw, ema


def _njo32_trail(day, m, x, stop0, e_in, R):
    """The first snapshot after the fill x whose premium mid is at or below the stop (None: none by the close): the first
    candle's low until a 5-minute premium close (a candle known closed at or after the fill) reaches the entry + 1R; from
    that close on, the best close since the entry less 1R (so the entry or better), never lowered. Each mid is tested
    against the stop set by the closes known before it (a close known at its decision snapshot moves the stop for the
    mids after that snapshot)."""
    o, h, l, c, dec, start = _bars(day.t, m, 5)
    stop, best, on = float(stop0), None, False

    def hit(a, b):
        for y in range(a + 1, min(b, len(m) - 1) + 1):
            if np.isfinite(m[y]) and m[y] <= stop:
                return y
        return None

    i_from = x
    for j in range(len(c)):
        dd = int(dec[j])
        if dd < 0:
            break
        if dd < x:                                     # closed before the fill: not a close since the entry
            continue
        y = hit(i_from, dd)
        if y is not None:
            return y
        best = float(c[j]) if best is None else max(best, float(c[j]))
        if best >= e_in + R:
            on = True                                  # break-even once a close is 1R up ...
        if on:
            stop = max(stop, e_in, best - R)           # ... then 1R behind the best close, never lowered
        i_from = dd
    return hit(i_from, len(m) - 1)


def _njo32_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or not len(day.t):
        return
    ist = _ist_min(day)
    prev = O.previous_session(days, di)
    if prev is None or int(ist[0]) != T(9, 15) or not np.isfinite(float(day.spot[0])):
        return                                         # the day's first NIFTY print must be the 09:15 open (A)
    pv = np.asarray(prev.spot, float)
    pi = np.flatnonzero(np.isfinite(pv))
    if not len(pi) or int(_ist_min(prev)[pi[-1]]) < T(15, 30):
        return                                         # the previous close: that session's 15:30 print; none recorded: no trade (A)
    s0, pcl = float(day.spot[0]), float(pv[pi[-1]])
    side = 1 if s0 > pcl else -1 if s0 < pcl else 0    # NIFTY gap up: buys only; gap down: (puts) only (00:28, 00:37); equal: none (A)
    if not side:
        return
    key = _key(day, _atm(day, 0), "C" if side > 0 else "P")   # the current weekly strike nearest the 09:15 print, all day (A)
    if key is None or key not in prev.q:
        return                                         # no previous-session candles of that contract: no trade (A)
    m = _mids(day, key)
    f = _njo32_first(day, prev, key, m)                # the first 5-minute candle (00:46, 06:36) on the option's chart (A)
    if f is None:
        return
    o1, h1, l1, c1, dc, vw, ema = f
    if not (c1 > o1 and o1 < vw < c1 and ema < vw):    # green (03:49), opens below and closes above the VWAP (13:32, 13:38),
        return                                         # EMA 7 below the VWAP (06:10)
    xd = None
    for x in range(dc, len(day.t)):                    # any later break of the first candle's high (09:51; A: the first one-minute
        if int(ist[x]) >= B2_LAST_ENTRY:               # mid above it, 09:20-15:00)
            break
        if int(ist[x]) >= T(9, 20) and np.isfinite(m[x]) and m[x] > h1:
            xd = x
            break
    if xd is None:
        return
    x = next((y for y in range(xd + 1, len(day.t)) if np.isfinite(m[y])), None)   # the fill minute
    if x is None:
        return
    fill = ask(day, key, x)                            # bought at the next recorded minute's ask
    if not fill > l1:                                  # the entry ask at or below the stop: no trade (A)
        return
    i_out = _njo32_trail(day, m, x, l1, fill, fill - l1)   # stop at the first candle's low (07:03), no fixed target (07:19):
    m_d, a_d = float(m[xd]), ask(day, key, xd)         # the trailing stop (07:27; A: the plan's 1R trail); else the desk's 15:14
    # sized on the premium risk: risk_frac = (mid - stop) / mid at the decision (never under 10% of the premium) (A)
    _leg_key(ctx_, picks, "NJO-32", day, key, xd, i_out, 2.0 * a_d * (m_d - l1) / m_d)   # one trade a day (14:29)


njo32, njo32_x = _place2("NJO-32")


# ── NJO-33 Neeraj joshi: the 9:20 VWAP + EMA 7 setup (2024) on the 09:15 ATM call's and put's own premium charts, 2R ─────
META_NJO33 = dict(sid="NJO-33", name="9:20 VWAP + EMA 7 (2024) on the 09:15 ATM call's and put's 5-minute charts: a green first "
                  "candle rising through its VWAP, EMA 7 below its close: the first high break buys; stop its low; 2R; one a "
                  "day", chan="Neeraj joshi", video="CdXPfxB08_o", tfs=(1,), limits="L3", origin="moved+completed")

NJO33_EMA = 7                           # the EMA changed from 9 to 7 periods (00:35)


def _njo33_first(day, prev, key, m):
    """The contract's first 5-minute premium candle from its 09:15-09:19 one-minute mids and what the 9:20 setup reads on
    it: (O1, H1, L1, C1, decision snapshot, VWAP, EMA 7), or None. The VWAP is the desk's own premium VWAP (each mid
    weighted by the minute's traded volume) over those minutes only; the EMA 7 runs over the same contract's previous-
    session 5-minute closes, then C1 (no previous-session candle: None) (A)."""
    o, h, l, c, dec, start = _bars(day.t, m, 5)
    ist = _ist_min(day)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or not np.isfinite(m[0]) or int(ist[0]) != T(9, 15):
        return None                                    # the candle opens with the 09:15 mid and is closed (A)
    v = _minute_vol(day, key)
    w = (ist >= T(9, 15)) & (ist <= T(9, 19)) & np.isfinite(m) & (v > 0)
    if not float(v[w].sum()) > 0:
        return None                                    # no volume traded in the first candle: no VWAP (A)
    vw = float((m[w] * v[w]).sum() / v[w].sum())
    po, ph, pl, pc, pdec, pstart = _bars(prev.t, _mids(prev, key), 5)
    pc = pc[pstart < T(15, 30)]                        # the recorder's lone 15:30 snapshot is not a candle (A)
    if not len(pc):
        return None
    ema = float(I.ema(np.r_[pc, c[0]], NJO33_EMA)[-1])
    return float(o[0]), float(h[0]), float(l[0]), float(c[0]), int(dec[0]), vw, ema


def _njo33_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or not len(day.t):
        return
    ist = _ist_min(day)
    prev = O.previous_session(days, di)
    if prev is None or int(ist[0]) != T(9, 15):
        return                                         # the day's first NIFTY print must be the 09:15 open (A)
    atm = _atm(day, 0)                                 # the current weekly strike nearest the 09:15 print, all day (A)
    cands = []
    for cp in ("C", "P"):                              # the call's chart; the put's chart for his bearish mirror (05:06; A)
        key = _key(day, atm, cp)
        if key is None or key not in prev.q:
            continue                                   # no previous-session candles of that contract: it is skipped (A)
        m = _mids(day, key)
        f = _njo33_first(day, prev, key, m)            # the first 5-minute candle (01:41, 01:58) on the option's chart (A)
        if f is None:
            continue
        o1, h1, l1, c1, dc, vw, ema = f
        if not (c1 > o1 and o1 < vw < c1 and ema < c1):   # green (01:58), the VWAP through it (02:17; A: opens below, closes
            continue                                   # above), EMA 7 below the price (03:05; A: below the candle's close)
        for x in range(dc, len(day.t)):                # the high breaks (03:34; A: the first one-minute mid above it, 09:20-15:00)
            if int(ist[x]) >= B2_LAST_ENTRY:
                break
            if int(ist[x]) >= T(9, 20) and np.isfinite(m[x]) and m[x] > h1:
                cands.append((x, 0 if cp == "C" else 1, key, m, l1))
                break
    if not cands:
        return
    xd, _, key, m, l1 = min(cands, key=lambda t_: (t_[0], t_[1]))   # one trade a day (05:50): the first option to break; the
    x = next((y for y in range(xd + 1, len(day.t)) if np.isfinite(m[y])), None)   # call if both in one minute (A); the fill minute
    if x is None:
        return
    fill = ask(day, key, x)                            # bought at the next recorded minute's ask
    if not fill > l1:                                  # the entry ask at or below the stop: no trade (A)
        return
    tgt = fill + 2.0 * (fill - l1)                     # stop at the candle's low (03:41; A: no buffer), target 2 x the stop (03:51)
    i_out = next((y for y in range(x + 1, len(day.t)) if np.isfinite(m[y]) and (m[y] <= l1 or m[y] >= tgt)), None)
    m_d, a_d = float(m[xd]), ask(day, key, xd)         # on the premium (A); else the desk's 15:14
    # sized on the premium risk: risk_frac = (mid - stop) / mid at the decision (never under 10% of the premium) (A)
    _leg_key(ctx_, picks, "NJO-33", day, key, xd, i_out, 2.0 * a_d * (m_d - l1) / m_d)


njo33, njo33_x = _place2("NJO-33")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "NJO-01": _njo01_ctx,
    "NJO-02": _njo02_ctx,
    "NJO-03": _njo03_ctx,
    "NJO-04": _njo04_ctx,
    "NJO-05": _njo05_ctx,
    "NJO-06": _njo06_ctx,
    "NJO-07": _njo07_ctx,
    "NJO-08": _njo08_ctx,
    "NJO-09": _njo09_ctx,
    "NJO-10": _njo10_ctx,
    "NJO-11": _njo11_ctx,
    "NJO-12": _njo12_ctx,
    "NJO-13": _njo13_ctx,
    "NJO-14": _njo14_ctx,
    "NJO-15": _njo15_ctx,
    "NJO-16": _njo16_ctx,
    "NJO-17": _njo17_ctx,
    "NJO-18": _njo18_ctx,
    "NJO-19": _njo19_ctx,
    "NJO-20": _njo20_ctx,
    "NJO-21": _njo21_ctx,
    "NJO-22": _njo22_ctx,
    "NJO-23": _njo23_ctx,
    "NJO-24": _njo24_ctx,
    "NJO-25": _njo25_ctx,
    "NJO-26": _njo26_ctx,
    "NJO-27": _njo27_ctx,
    "NJO-28": _njo28_ctx,
    "NJO-29": _njo29_ctx,
    "NJO-30": _njo30_ctx,
    "NJO-31": _njo31_ctx,
    "NJO-32": _njo32_ctx,
    "NJO-33": _njo33_ctx,
}
SET_META = [META_NJO01, META_NJO02, META_NJO03, META_NJO04, META_NJO05, META_NJO06, META_NJO07, META_NJO08,
            META_NJO09, META_NJO10, META_NJO11, META_NJO12, META_NJO13, META_NJO14, META_NJO15, META_NJO16,
            META_NJO17, META_NJO18, META_NJO19, META_NJO20, META_NJO21, META_NJO22, META_NJO23, META_NJO24,
            META_NJO25, META_NJO26, META_NJO27, META_NJO28, META_NJO29, META_NJO30, META_NJO31, META_NJO32,
            META_NJO33]
SIDS = tuple(m["sid"] for m in SET_META)
