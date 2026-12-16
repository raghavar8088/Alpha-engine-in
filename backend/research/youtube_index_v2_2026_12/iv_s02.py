"""Index option buying, Version 2, set 02 of the 20-set plan (13 Dec 2026): the methods batches 1-3 read but filed
"incomplete" because one piece was missing, vague or unreadable (the stop, the exit, a time, the strike, a setting),
re-read in full and completed with the plan's fixed defaults; coded on the recorded NIFTY option chain exactly as
batches 2-3 and set 01: index-chart rules decided minute by minute on the recorder's own NIFTY prints with the candles
known closed at that minute; every order decided at minute t fills at the next recorded minute, buys at the ask, sales
at the bid. Rules are in iv_spec_s02.json (E = stated in the video, I = inferred, A = our assumption). Each record says
where its rules come from: "creator", "completed" (a real method whose missing or eyeballed piece WE completed with the
plan's fixed defaults, the owner's ask) or "moved" (shown on stocks, Bank Nifty or crypto, moved to NIFTY). Each
strategy replaces the earlier not-coded record it completes (iv_spec_s02.json "supersedes"). This file is the code of
those rules, version v1.

iv_opt.context_fns imports this file's CTX_FN (iv_opt.set_modules); iv_strategies registers its SET_META. The helpers
below repeat set 01's (iv_s01.py) on purpose, so each set file loads on its own.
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

SET_ID = "S02"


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


# ── set 02's added defaults (READ_BRIEF.md "NEW in set 02"), the same in every later set ──────────────────────────────

def _big(o, h, l, c, n: int = 10):
    """A 'big / strong / momentum' candle with no stated measure: body >= 2x the average body of the previous n candles
    and body >= 60% of its own range. The first n candles of the series are never one."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    out = np.zeros(len(c), bool)
    for j in range(n, len(c)):
        out[j] = b[j] >= 2.0 * float(b[j - n:j].mean()) and b[j] >= 0.6 * float(_rng(o[j], h[j], l[j], c[j]))
    return out


def _small(o, c, n: int = 10):
    """'Small candles' with no stated measure: body under the average body of the previous n candles."""
    b = _body(o, c)
    out = np.zeros(len(b), bool)
    for j in range(n, len(b)):
        out[j] = b[j] < float(b[j - n:j].mean())
    return out


def _sideways(b, n: int = 14):
    """'Avoid a sideways / range-bound market' with no measure: True while ADX (n) on this chart is under 20 (or still
    warming up), i.e. no new trade."""
    adx, _p, _m = I.adx(b, n)
    return ~(np.isfinite(adx) & (adx >= 20))


def _trail1r(day, b, bars, n, side, s_in, stop0, R):
    """The plan's "trail it" (set 01's NJO-17): the first NIFTY print at or through the stop (None: none yet). The first
    stop stays until a close of the chart b reaches 1R beyond the entry; from that close on, after each close the stop is
    the best close since the entry less 1R, never loosened (so at the entry or better). Each print is tested against
    the stop set by the closes before it. bars = _closed_today(b); n = the signal candle's index in bars."""
    stop, best, on = float(stop0), None, False
    i_from = bars[n][1]
    for jj, dd in bars[n + 1:]:
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0)
        if x is not None:
            return x
        c = float(b.c[jj])
        best = c if best is None else (max(best, c) if side > 0 else min(best, c))
        if side * (best - s_in) >= R:
            on = True
        if on:
            lvl = best - side * R
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
        i_from = dd
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)


# ── ANG-05 Angel One: the 5-minute Donchian (20) middle line crossed on a close, armed by an RSI (10) extreme, 1:1 ──
META_ANG05 = dict(sid="ANG-05", name="RSI (10) arms the Donchian (20) middle line on NIFTY 5 minutes: after RSI under 30, a close crossing "
                  "above it buys the ATM call (after RSI over 70, below it, the put); stop the signal candle's other end, 1R target",
                  chan="Angel One", video="S9SRhe6fdtI", tfs=(1,), limits="L3", origin="completed")

ANG05_WARM = 60                         # at least 60 earlier 5-minute candles before the day, for the channel and the RSI (A)


def _ang05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY, 5 minutes (00:52); three earlier sessions warm both indicators (A)
    if int((b.off < 0).sum()) < ANG05_WARM:
        return
    mid_ = (I.highest(b.h, 20) + I.lowest(b.l, 20)) / 2.0   # length 20 (01:23): the average of the last 20 candles' high and low
    r = I.rsi(b.c, 10)                                 # (02:33, 02:44), as drawn at each candle; RSI length 10 (05:30)
    ist = _ist_min(day)
    trades, busy, last, arm = 0, -1, None, 0           # no side is armed at the open: today's candles only (A)
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        side = 0                                       # the middle line broken (07:04, 07:24): a close across it (A)
        if j >= 1 and _fin(mid_[j], mid_[j - 1]):
            side = 1 if (b.c[j] > mid_[j] and b.c[j - 1] <= mid_[j - 1]) else \
                -1 if (b.c[j] < mid_[j] and b.c[j - 1] >= mid_[j - 1]) else 0
        if side and side == arm and d > busy:          # the alert first, then the break (06:19, 06:51); one position at a time (A)
            s_in = float(b.c[j])
            stop = float(b.l[j]) if side > 0 else float(b.h[j])   # no stop is given: the signal candle's other end (A)
            risk = side * (s_in - stop)                # the stop not beyond the entry: no trade (A)
            again = last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last
            if risk > 0 and not again:                 # the desk cannot buy back a contract in the minute its sale fills
                i_out = _spot_exit(day, d, side, stop, s_in + side * risk)   # 1:1 (06:24) on NIFTY; else the desk's 15:14 (A)
                k = _atm_leg(ctx_, picks, "ANG-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last, arm = (i_out if i_out is not None else len(day.t)), k, 0   # the alert is used up (A)
        if np.isfinite(r[j]):                          # no entry from inside 30-70 alone (05:44): a close under 30 arms the call,
            arm = 1 if r[j] < 30 else -1 if r[j] > 70 else arm   # over 70 the put (06:07); it lasts until used or replaced (A)


ang05, ang05_x = _place2("ANG-05")


# ── AZT-01 A2Z Trading School: the 09:15-09:30 range broken from 09:30 to 10:30 with 5-minute ADX 20+, range-end stop, 2R ─
META_AZT01 = dict(sid="AZT-01", name="First 15-minute candle break, 9:30-10:30: a NIFTY print above the 9:15-9:30 high buys the ATM call "
                  "(below the low, the put) while 5-minute ADX (14) is 20+; stop the range's other end, target 2R; 2 a day",
                  chan="A2Z Trading School", video="BWlLUdcXQ4Q", tfs=(1,), limits="L3", origin="completed")

AZT01_WARM = 60                         # at least 60 earlier 5-minute candles before the day, for the ADX (A)
AZT01_MAX = 2                           # "two or three trades" a day (02:41): the first value (A)
AZT01_LAST = T(10, 30)                  # trades only from 9:30 to 10:30 (02:10): the last deciding print is 10:30's


def _azt01_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the first 15-minute candle's high and low (00:51, 01:02); his one-hour
    ist = _ist_min(day)                                # range (04:20) is the second variant: not coded (A)
    if rng is None or int(ist[0]) != T(9, 15):         # a day whose first print is not at 09:15 is not traded (A)
        return
    H, L, d0 = rng
    if not H > L:
        return
    b = _series(days, di, 5, n_prev=3)                 # 5-minute candles (01:12), three earlier sessions warm the ADX (A)
    if int((b.off < 0).sum()) < AZT01_WARM:
        return
    flat = _sideways(b)                                # "avoid a range-bound market" (04:20): ADX (14) under 20 = no trade (A)
    bars = _closed_today(b)
    trades, busy, n = 0, -1, -1
    armed = {1: True, -1: True}                        # a side that has traded waits for a print back inside the range (A)
    for i in range(d0, len(day.t)):
        t = int(ist[i])
        if t > AZT01_LAST or trades >= AZT01_MAX:
            break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # the last 5-minute candle closed at this print
            n += 1
        s = float(day.spot[i])
        if not np.isfinite(s) or i <= busy:            # one position at a time; checks resume the minute after an exit (A)
            continue
        if L <= s <= H:
            armed = {1: True, -1: True}
            continue
        if t < T(9, 30) or n < 0 or bool(flat[bars[n][0]]):
            continue
        side = 1 if s > H else -1                      # the break itself (01:22, 01:29; at once, 03:01): a print beyond (A)
        if not armed[side]:
            continue
        stop = L if side > 0 else H                    # the range's other end (01:37, 01:46)
        risk = side * (s - stop)
        i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # "minimum 1:2" (01:58): 2R on NIFTY (A); else 15:14
        if _atm_leg(ctx_, picks, "AZT-01", day, i, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        armed[side] = False
        busy = i_out if i_out is not None else len(day.t)


azt01, azt01_x = _place2("AZT-01")


# ── BBT-01 Bulls and Brains Trading Academy: the hourly DMI side (ADX over 20) and the 5-minute MACD cross, a 50-point scalp ──
META_BBT01 = dict(sid="BBT-01", name="5-minute MACD cross with the hourly DMI side on NIFTY: 60-minute ADX (14) over 20 and +DI over -DI, a MACD "
                  "cross up buys the ATM call (-DI over, down, the put); stop the last 5 candles' low (high), target 50 points",
                  chan="Bulls and Brains Trading Academy", video="wqHoKfMqPNg", tfs=(1,), limits="L3", origin="completed")

BBT01_WARM5 = 60                        # at least 60 earlier 5-minute candles before the day, for the MACD (A)
BBT01_WARM60 = 28                       # at least 28 earlier hourly candles (four sessions), for the ADX (A)
BBT01_TGT = 50.0                        # "a 50-60 point move" (08:28): the first value, in NIFTY points (A)


def _bbt01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # the entry chart is 5 minutes (01:15); three earlier sessions (A)
    hr = _series(days, di, 60, n_prev=6)               # his daily DMI read on NIFTY's hourly candles (A: the set's daily-filter default)
    n60 = int((hr.off < 0).sum())
    if int((b.off < 0).sum()) < BBT01_WARM5 or n60 < BBT01_WARM60:
        return
    adx, pdi, mdi = I.adx(hr, 14)                      # both indicators on their default settings (02:45; A: 14 and 12 / 26 / 9)
    ml, sg, _hist = I.macd(b.c, 12, 26, 9)
    ist = _ist_min(day)
    hours = _closed_today(hr)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    trades, busy, last, jh, nh = 0, -1, None, n60 - 1, 0   # before 10:15: the previous session's last hourly candle (A)
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        while nh < len(hours) and hours[nh][1] <= d:   # only hourly candles closed at this decision
            jh, nh = hours[nh][0], nh + 1
        if d <= busy or j < 1 or not _fin(adx[jh], pdi[jh], mdi[jh]):   # one position at a time (A)
            continue
        if not adx[jh] > 20:                           # ADX above 20 (01:00, 01:53)
            continue
        up = ml[j] > sg[j] and ml[j - 1] <= sg[j - 1]   # the fast line crosses the slow line from below (03:06)
        dn = ml[j] < sg[j] and ml[j - 1] >= sg[j - 1]
        side = 1 if (up and pdi[jh] > mdi[jh]) else -1 if (dn and mdi[jh] > pdi[jh]) else 0   # 01:18; 01:56, 02:08
        if not side:
            continue
        s_in = float(b.c[j])
        j0 = max(j_day, j - 4)                         # today's last 5 closed candles, this one included (A: no usable stop stated)
        stop = float(b.l[j0:j + 1].min()) if side > 0 else float(b.h[j0:j + 1].max())
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + side * BBT01_TGT)   # scalp and get out (08:28); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BBT-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bbt01, bbt01_x = _place2("BBT-01")


# ── CSP-03 CashParency Tv: AlgoTest opening-range breakout on the ATM call's and put's own premium, both legs at once ─────
META_CSP03 = dict(sid="CSP-03", name="Premium ORB on the 9:15 ATM call and put: from 9:20 a print above an option's own 9:15-9:20 high buys it "
                  "(both may run); target +25, stop 20 points raised 5 per 10 gained; day over at -6.67 points",
                  chan="CashParency Tv", video="-1LMileWPF0", tfs=(1,), limits="L3", origin="completed")

CSP03_TGT, CSP03_STOP = 25.0, 20.0              # target 25 points (03:06); stop 20 points (03:53; A: under the price paid)
CSP03_STEP, CSP03_RAISE = 10.0, 5.0             # for every 10 points gained the stop is raised by 5 (04:21)
CSP03_DAY = 1000.0 / (2 * 75)                   # Rs 1,000 a day on two lots (04:37, 05:19) = 6.67 points a unit (A: lots of 75)


def _csp03_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _csp03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if int(ist[0]) != T(9, 15):                 # the 09:15 print fixes the strike and opens the range: without it no trade (A)
        return
    legs = []
    for cp in "CP":                             # the same for the call and the put, each on its own chart (04:12)
        key = _key(day, _atm(day, 0), cp)       # weekly expiry, ATM (02:53), fixed at the 09:15 print (A)
        if key is None:
            continue
        m = _mids(day, key)
        rng = m[(ist < T(9, 20)) & np.isfinite(m)]          # its first five minutes, 9:15 to 9:20 (03:41)
        if len(rng):
            legs.append(dict(key=key, m=m, hi=float(rng.max()), armed=True, pos=None, free=-1))
    out, trades, closed = [], 0, 0.0            # closed: today's finished trades, premium points per unit, both legs
    for i in range(len(day.t)):
        if int(ist[i]) < T(9, 20):
            continue
        for L in legs:                          # sales decided earlier fill at this minute's bid
            p = L["pos"]
            if p is not None and p["out"] is not None and p["z"] is not None and i >= p["z"]:
                closed += float(bid(day, p["key"], p["z"])) - p["E"]
                L["pos"], L["free"] = None, p["z"]
        total = closed
        for L in legs:
            p, s = L["pos"], float(L["m"][i])
            if p is None:
                if np.isfinite(s) and s <= L["hi"]:
                    L["armed"] = True           # a print back at or under the high: the next one above it is a fresh break (A)
                continue
            if p["x"] is None or i < p["x"]:    # bought, not filled yet
                continue
            if p["E"] is None:
                p["E"] = p["best"] = float(ask(day, p["key"], p["x"]))     # the price paid
            if np.isfinite(s):
                p["last"] = s
                if p["out"] is None:
                    stop = p["E"] - CSP03_STOP + CSP03_RAISE * np.floor((p["best"] - p["E"]) / CSP03_STEP + 1e-9)
                    if s <= stop or s >= p["E"] + CSP03_TGT:               # tested against the stop set by the prints before (A)
                        p["out"], p["z"] = i, _csp03_next(ist, L["m"], i)
                        L["armed"] = s <= L["hi"]
                    p["best"] = max(p["best"], s)
            total += p.get("last", p["E"]) - p["E"]
        if total <= -CSP03_DAY:                 # the day's loss limit, closed and open trades of both legs together (05:19):
            for L in legs:                      # everything out and "after that we do no trade"
                if L["pos"] is not None and L["pos"]["out"] is None:
                    L["pos"]["out"] = i
            break
        if int(ist[i]) >= B2_LAST_ENTRY:        # entries 09:20 to 15:00 (A); open trades are still managed
            continue
        for L in legs:
            s = float(L["m"][i])
            if trades >= 3:                     # at most 3 entries a day over both legs (A)
                break
            if L["pos"] is not None or not L["armed"] or i <= L["free"] or not np.isfinite(s) or s <= L["hi"]:
                continue                        # one position a leg; never in the minute its own sale fills
            L["pos"] = dict(key=L["key"], d=i, x=_csp03_next(ist, L["m"], i), E=None, best=None, out=None, z=None, s=s)
            L["armed"] = False                  # the option's own high broken (03:41, 04:12): buy that option
            out.append(L["pos"])
            trades += 1
    for p in out:                               # sized on the leg's 20-point stop; held to 15:14 when nothing sold it (A)
        _leg(ctx_, picks, "CSP-03", day, p["key"], day.t[p["d"]], None if p["out"] is None else day.t[p["out"]], frac=0.95,
             risk_frac=min(max(CSP03_STOP / p["s"], MIN_RISK_FRAC), 1.0))


csp03, csp03_x = _place2("CSP-03")


# ── CSP-04 CashParency Tv: the viewer's AlgoTest premium-range breakout on both legs, with his lock and trail ────────────
META_CSP04 = dict(sid="CSP-04", name="ATM call and put, each on its own 9:16-9:20 premium range: a print above its high buys it; stop the range "
                  "low, target 2R, one re-entry before 12:45; a 5.33-point day profit locks 4.80, then trails 1:1",
                  chan="CashParency Tv", video="0Fc3xbeYNjk", tfs=(1,), limits="FREE", origin="completed")   # 2 entries a leg, below

CSP04_UNITS = 5 * 75                            # 5 lots of 75 (06:10): Rs 1 for each point (06:23), so his rupees / 375 = points a unit
CSP04_AT, CSP04_LOCK, CSP04_STEP = 2000 / CSP04_UNITS, 1800 / CSP04_UNITS, 375 / CSP04_UNITS       # 5.33, 4.80 and 1.00 points
CSP04_AGAIN = T(12, 45)                         # "after 12:45 PM no re-entry" (03:03)


def _csp04_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _csp04_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    i0 = _idx(day, T(9, 16))                    # the setup starts at 9:16 (03:03): the ATM strike of that print, for the day (A)
    if i0 < 0:
        return
    legs = []
    for cp in "CP":                             # a call leg and a put leg, each read on the option itself (05:16, 05:24)
        key = _key(day, _atm(day, i0), cp)      # current weekly expiry (A)
        if key is None:
            continue
        m = _mids(day, key)
        rng = m[(ist >= T(9, 16)) & (ist <= T(9, 20)) & np.isfinite(m)]    # its range to 9:20 (05:16), 9:20 included (A)
        if len(rng) and rng.max() > rng.min():  # a flat range gives that leg no trade (A)
            legs.append(dict(key=key, m=m, hi=float(rng.max()), lo=float(rng.min()), n=0, again=False, pos=None, free=-1))
    out, closed, peak = [], 0.0, -np.inf        # closed: today's finished trades; peak: the best total so far (points a unit, both legs)
    for i in range(len(day.t)):
        if int(ist[i]) <= T(9, 20):
            continue
        for L in legs:                          # sales decided earlier fill at this minute's bid
            p = L["pos"]
            if p is not None and p["out"] is not None and p["z"] is not None and i >= p["z"]:
                closed += float(bid(day, p["key"], p["z"])) - p["E"]
                L["pos"], L["free"] = None, p["z"]
        total = closed
        for L in legs:
            p, s = L["pos"], float(L["m"][i])
            if p is None or p["x"] is None or i < p["x"]:
                continue                        # flat, or bought and not filled yet
            if p["E"] is None:
                p["E"] = float(ask(day, p["key"], p["x"]))                 # the price paid
            if np.isfinite(s):
                p["last"] = s
                if p["out"] is None:
                    stopped = s <= L["lo"]      # stop: the range's other end, its low (A: his '1.5' cannot be read)
                    if stopped or s >= p["E"] + 2 * (p["E"] - L["lo"]):    # target twice that risk on the premium (A: 1:2)
                        p["out"], p["z"] = i, _csp04_next(ist, L["m"], i)
                        L["again"] = stopped and L["n"] < 2                # one re-entry, after a stop only (05:03; A)
            total += p.get("last", p["E"]) - p["E"]
        if peak >= CSP04_AT - 1e-9:             # at Rs 2,000 lock Rs 1,800 (05:43); each further Rs 375 lifts the lock Rs 375 (05:46)
            lock = CSP04_LOCK + CSP04_STEP * np.floor((peak - CSP04_AT) / CSP04_STEP + 1e-9)
            if total <= lock:                   # back at the lock set by the minutes before: everything out, the day is over
                for L in legs:
                    if L["pos"] is not None and L["pos"]["out"] is None:
                        L["pos"]["out"] = i
                break
        peak = max(peak, total)
        for L in legs:
            s = float(L["m"][i])
            if L["pos"] is not None or i <= L["free"] or not np.isfinite(s) or s <= L["hi"]:
                continue                        # one position a leg; never in the minute its own sale fills
            if not (L["n"] == 0 and int(ist[i]) < B2_LAST_ENTRY or L["again"] and int(ist[i]) < CSP04_AGAIN):
                continue                        # the first entry to 15:00 (A), the re-entry before 12:45 (03:03)
            L["pos"] = dict(key=L["key"], d=i, x=_csp04_next(ist, L["m"], i), E=None, out=None, z=None, s=s, lo=L["lo"])
            L["n"], L["again"] = L["n"] + 1, False                         # "in both, buy when the high breaks" (05:32)
            out.append(L["pos"])
    for p in out:                               # sized on the premium risk to the range low; held to 15:14 when nothing sold it (A)
        _leg(ctx_, picks, "CSP-04", day, p["key"], day.t[p["d"]], None if p["out"] is None else day.t[p["out"]], frac=0.95,
             risk_frac=min(max((p["s"] - p["lo"]) / p["s"], MIN_RISK_FRAC), 0.95))


csp04, csp04_x = _place2("CSP-04")


# ── DHN-03 Dhan: EMA 10 / EMA 20 / DEMA 100 stack on NIFTY 5 minutes, bought on a pullback W (sold on an M), 10 / 20 points ──
META_DHN03 = dict(sid="DHN-03", name="EMA 10 / 20 / DEMA 100 pullback on NIFTY 5 minutes: with close > EMA 10 > EMA 20 > DEMA 100, a W off "
                  "EMA 10 closing above its neckline buys the ATM call (mirror M: put); stop 10, target 20 points; to 14:00",
                  chan="Dhan", video="9PZ80V3L59I", tfs=(1,), limits="L3", origin="completed")

DHN03_WARM = 200                        # at least 200 earlier 5-minute candles before the day, for the DEMA 100 (A)
DHN03_TOL = 0.0015                      # the W's two lows within 0.15% of each other (A: the plan's double bottom)
DHN03_STOP, DHN03_TGT = 10.0, 20.0      # stop "10 to 15 points" (06:57): the first value (A); "practise 20 points" (11:44)
DHN03_LAST = T(14, 0)                   # he works until 2 PM at most (09:56)


def _dhn03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # the 5-minute chart only (08:03); six earlier sessions warm the averages (A)
    if int((b.off < 0).sum()) < DHN03_WARM or not (b.off == 0).any():
        return
    e10, e20, e100 = I.ema(b.c, 10), I.ema(b.c, 20), I.ema(b.c, 100)   # EMA 10 and EMA 20 (01:16)
    dema = 2 * e100 - I.ema(e100, 100)                 # the double exponential average, length 100 (01:51)
    first = int(np.flatnonzero(b.off == 0)[0])
    ist = _ist_min(day)
    lows, highs = [], []                               # today's confirmed fractals in order: (candle, value)
    done = set()                                       # each pattern is judged once, at its neckline close (A)
    for j, d in _closed_today(b):
        if int(ist[d]) >= DHN03_LAST:                  # entry closes to 14:00 (09:56)
            return
        if j - 4 >= first:                             # the W / M points: 5-bar fractals of today's candles, the one two
            fh, fl = _fractals(b.h[j - 4:j + 1], b.l[j - 4:j + 1])   # candles back known at this close (A)
            if np.isfinite(fl[-1]):
                lows.append((j - 2, float(fl[-1])))
            if np.isfinite(fh[-1]):
                highs.append((j - 2, float(fh[-1])))
        for side, pts in ((1, lows), (-1, highs)):
            if len(pts) < 2:
                continue
            (q1, v1), (q2, v2) = pts[-2], pts[-1]      # a W (06:46, 10:52, 13:12): the two latest lows; an M (10:15): highs
            key = (side, q1, q2)
            if key in done or abs(v2 - v1) > DHN03_TOL * v1:
                continue
            ext, qx = min((v1, q1), (v2, q2)) if side > 0 else max((v1, q1), (v2, q2))
            if side * (ext - float(e10[qx])) > 0:      # price comes back to the average (06:46): the lower low at or below
                continue                               # EMA 10 on its own candle (the M: the higher high at or above it) (A)
            since = b.l[q2 + 1:j + 1] if side > 0 else b.h[q2 + 1:j + 1]
            if (side * (since - ext) < 0).any():       # a later candle beyond the W's low (the M's high): dropped (A)
                done.add(key)
                continue
            neck = float(b.h[q1 + 1:q2].max()) if side > 0 else float(b.l[q1 + 1:q2].min())
            c = float(b.c[j])
            if not side * (c - neck) > 0:              # as the W forms he buys (10:52): the first close above its neckline,
                continue                               # at or after the second low is known (A)
            done.add(key)                              # no chasing (07:31): a W completed without the stack is not used later (A)
            # long only with price above EMA 10, EMA 10 above EMA 20, all above the DEMA (03:45, 03:56); short the mirror (04:17)
            if not (side * (c - e10[j]) > 0 and side * (e10[j] - e20[j]) > 0 and side * (e20[j] - dema[j]) > 0):
                continue
            i_out = _spot_exit(day, d, side, c - side * DHN03_STOP, c + side * DHN03_TGT)   # else the desk's 15:14 close (A)
            if _atm_leg(ctx_, picks, "DHN-03", day, d, side, i_out, DHN03_STOP) is not None:   # the weekly ATM option (A)
                return                                 # "one to two trades a day" (04:43): one (A)


dhn03, dhn03_x = _place2("DHN-03")


# ── DHN-04 Dhan: a ten-times-slowed Stochastic RSI (140, 140, 30, 30) arms each side, the Supertrend (10, 3) on 5 minutes trades it ──
META_DHN04 = dict(sid="DHN-04", name="Stochastic RSI (140, 140, 30, 30) + Supertrend (10, 3), NIFTY 5 minutes: a %K cross up under 20, then a "
                  "close above the line: the ATM call; after 80, the first green candle below it broken: the put; out on a flip",
                  chan="Dhan", video="R4KmCIubaYE", tfs=(1,), limits="L3", origin="completed")

DHN04_N, DHN04_S = 140, 30              # RSI 140 and Stochastic 140 (03:06); %K and %D smoothing ten times 3 (03:12)
DHN04_WARM = 340                        # at least 340 earlier 5-minute candles: the first %D comes after 338 (A)


def _dhn04_stochrsi(c):
    """%K and %D of the slowed Stochastic RSI: RSI 140 of the closes, its place in its own 140-candle range (0-100), averaged
    over 30 candles (%K) and again over 30 (%D). NaN until each step has its full length (as on a chart)."""
    r = I.rsi(c, DHN04_N)
    r[:DHN04_N] = np.nan
    lo, hi = I.lowest(r, DHN04_N), I.highest(r, DHN04_N)
    k, d = np.full(len(r), np.nan), np.full(len(r), np.nan)
    a = 2 * DHN04_N - 1                                # the first candle with a full Stochastic range
    if len(r) >= a + 2 * DHN04_S:
        with np.errstate(invalid="ignore", divide="ignore"):
            raw = np.where(hi[a:] > lo[a:], 100.0 * (r[a:] - lo[a:]) / (hi[a:] - lo[a:]), 50.0)
        k[a:] = I.sma(raw, DHN04_S)
        d[a + DHN04_S - 1:] = I.sma(k[a + DHN04_S - 1:], DHN04_S)
    return k, d


def _dhn04_step(s, b, k, d, sd, j):
    """The armed state s after candle j closes: a pure function of the window's candles (A). call: %K crossed above %D under
    20 (04:53, 04:59), until a cross back under or %K above 80. zone: %K went above 80 (03:43), until it is under 20. While
    the zone is armed, each leg of closes below the Supertrend (03:53) has one g: the low of the first green candle after
    the leg's first such close (03:53, 04:04); a close above the Supertrend ends the leg."""
    if not _fin(k[j - 1], d[j - 1], k[j], d[j]):
        return
    if k[j] > d[j] and k[j - 1] <= d[j - 1] and k[j] < 20:
        s["call"] = True
    elif k[j] > 80 or (k[j] < d[j] and k[j - 1] >= d[j - 1]):
        s["call"] = False
    s["zone"] = bool(k[j] > 80 or (s["zone"] and not k[j] < 20))
    if sd[j] > 0:
        s.update(below=False, g=None, used=False)
    elif not s["zone"]:
        s.update(below=False, g=None)
    elif not s["below"]:
        s["below"] = True
    elif s["g"] is None and not s["used"] and b.c[j] > b.o[j]:
        s["g"] = float(b.l[j])


def _dhn04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # 5 minutes, the chart he names first (03:00); six earlier sessions (A)
    n0 = int((b.off < 0).sum())
    if n0 < DHN04_WARM:
        return
    k, dd = _dhn04_stochrsi(b.c)
    st, sd = I.supertrend(b, 10, 3.0)                  # the Supertrend on its default 10, 3 (03:18)
    fhi, _flo = _fractals(b.h, b.l)
    ist = _ist_min(day)
    bars = _closed_today(b)
    s = dict(call=False, zone=False, below=False, g=None, used=False)
    for j in range(1, n0):                             # the earlier sessions' candles set today's starting state: an arm whose
        t = int(b.start[j])                            # trigger came between 09:20 and 15:00 of its day is used up (A)
        if s["g"] is not None and T(9, 20) <= t <= T(14, 55) and b.l[j] < s["g"]:
            s.update(zone=False, g=None, used=True)
        _dhn04_step(s, b, k, dd, sd, j)
        if s["call"] and sd[j] > 0 and t <= T(14, 55):
            s["call"] = False
    trades, busy, n = 0, -1, 0
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries 09:20-15:00, 3 trades a day (A)
            break
        x = float(day.spot[i])
        if s["g"] is not None and i > busy and int(ist[i]) >= T(9, 20) and np.isfinite(x) and x < s["g"]:
            # the sell is placed below that candle's low (04:04): a print below it buys the put (A)
            jl = bars[n - 1][0] if n else n0 - 1       # the last closed candle
            stop = float(fhi[jl])                      # "a recent swing high" (04:11): the last 5-bar fractal high (A), else
            if not stop > x:                           # the highest high of today's last 5 closed candles (A)
                stop = max((float(b.h[q]) for q, _d in bars[max(0, n - 5):n]), default=np.nan)
            s.update(g=None, used=True)
            if stop > x:
                outs = [_spot_exit(day, i, -1, stop),  # or the Supertrend's reversal (04:11): a close above it
                        next((e for q, e in bars[n:] if e > i and sd[q] > 0), None)]
                outs = [e for e in outs if e is not None]
                i_out = min(outs) if outs else None    # whichever comes first; else the desk's 15:14 close (A)
                if _atm_leg(ctx_, picks, "DHN-04", day, i, -1, i_out, stop - x) is not None:   # the weekly ATM put (A)
                    trades += 1
                    busy = i_out if i_out is not None else len(day.t)
                    s["zone"] = False                  # each arm gives one trade (A)
        while n < len(bars) and bars[n][1] <= i:       # the candle closing at this print
            j = bars[n][0]
            _dhn04_step(s, b, k, dd, sd, j)
            risk = float(b.c[j]) - float(st[j])
            if s["call"] and sd[j] > 0 and i > busy and trades < 3 and risk > 0:
                # price already above the Supertrend: bought at once (05:10); else at the first close above it (A); the stop
                # trails at the Supertrend (05:10): out on a close below it
                i_out = _next_close(bars, n, lambda q: sd[q] < 0)
                if _atm_leg(ctx_, picks, "DHN-04", day, i, 1, i_out, risk) is not None:   # the weekly ATM call (A)
                    trades += 1
                    busy = i_out if i_out is not None else len(day.t)
                    s["call"] = False
            n += 1


dhn04, dhn04_x = _place2("DHN-04")


# ── DTS-01 Day Trader Shubham: an EMA 5 / 20 cross on 1 minute arms the side, the break of a swing made after it trades; stop <= 30 points ──
META_DTS01 = dict(sid="DTS-01", name="EMA 5 / 20 cross, then a swing break on NIFTY 1 minute: after a cross up, a print above the latest "
                  "fractal high since buys the ATM call (cross down: put); stop the pullback's end, max 30 points; target 1.5R, max 40",
                  chan="Day Trader Shubham", video="U3_aSvNEk1Q", tfs=(1,), limits="L3", origin="completed")

DTS01_STOP, DTS01_TGT = 30.0, 40.0      # NIFTY points: the largest stop (05:38) and the largest target (04:56)
DTS01_WARM = 100                        # at least 100 earlier one-minute prints for the two EMAs (A)


def _dts01_ctx(ctx_, picks, days, di):
    day = days[di]
    past = [np.asarray(days[k].spot, float) for k in range(max(0, di - 2), di)]   # two earlier sessions warm the EMAs (A)
    past = np.concatenate(past) if past else np.zeros(0)
    past = past[np.isfinite(past)]
    if len(past) < DTS01_WARM:
        return
    p = np.asarray(day.spot, float)
    at = np.flatnonzero(np.isfinite(p))                # the 1-minute chart (02:40): each recorded print is that minute's close (A)
    p = p[at]
    x = np.r_[past, p]
    gap = (I.ema(x, 5) - I.ema(x, 20))[len(past) - 1:]   # EMA 5 and 20 (02:31); gap[n + 1] belongs to today's print n
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    side, n_x, q, wait = 0, -1, None, None             # the active side, its cross, its latest unbroken swing, a pullback's stop
    for n, i in enumerate(int(v) for v in at):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries up to 15:00 (A), 3 trades a day (A)
            break
        s, stop = float(p[n]), None
        turn = 1 if gap[n + 1] > 0 >= gap[n] else -1 if gap[n + 1] < 0 <= gap[n] else 0
        if turn:                                       # a cross only makes him active, it is no trade (07:23); today's crosses
            side, n_x, q, wait = turn, n, None, None   # only (A); a cross back ends the old side's swing and waiting order (A)
        if not side:
            continue
        if wait is not None:                           # the pullback he waits for (10:39, 15:52): bought at the first print that
            if side * (s - wait) <= 0:                 # brings the stop within 30 points (A), dropped if the stop trades first (A)
                wait = None
            elif side * (s - wait) <= DTS01_STOP:
                stop, wait = wait, None
        if q is not None and side * (s - p[q]) > 0:    # the swing is broken by a close beyond it (18:52), taken at once (13:16)
            z = float(p[q + 1:n].min() if side > 0 else p[q + 1:n].max())   # the nearest swing (08:13): the pullback's end (A)
            if i > busy and side * (p[q] - z) <= DTS01_STOP:   # a swing that needs a wider stop is skipped (17:51)
                if side * (s - z) <= DTS01_STOP:
                    stop = z
                else:                                  # the breakout overshot: no FOMO, wait for a pullback (10:39)
                    wait = z
            q = None                                   # a swing counts once, also when it breaks during an open trade (A)
        m = n - 2                                      # a swing = a print beyond the 2 before and the 2 after it (A), known now;
        if m - 2 >= 0 and m > n_x and all(side * (p[m] - p[v]) > 0 for v in (m - 2, m - 1, m + 1, m + 2)):
            q = m                                      # made after the cross (08:02); the latest one counts (A)
        if stop is None:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        risk = side * (s - stop)
        i_out = _spot_exit(day, i, side, stop, s + side * min(1.5 * risk, DTS01_TGT))   # 1:1.5 (08:13), out at 40 points
        k = _atm_leg(ctx_, picks, "DTS-01", day, i, side, i_out, risk)   # (04:56, 13:49); ATM (03:53), weekly (A); 15:14 (A)
        if k is not None:
            trades += 1
            busy, last, wait = (i_out if i_out is not None else len(day.t)), k, None


dts01, dts01_x = _place2("DTS-01")


# ── HTI-01 How to invest: the previous day's high broken on NIFTY 15 minutes and held by two more closes, 2R, calls only ─
META_HTI01 = dict(sid="HTI-01", name="Previous-day-high breakout on NIFTY 15 minutes, calls only: a 15-minute close above the previous day's "
                  "high, then two more closes above it, buys the ATM call; stop below the breakout candle's low, target 2R",
                  chan="How to invest", video="TlEv5kTEDNU", tfs=(1,), limits="L3", origin="completed")

HTI01_HOLD = 2                          # "two or three" (04:32), later "one or two" (13:11), more candles above the level (A: 2)


def _hti01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    pdh = prev[0]                                      # the previous day's high; its low's break is another video's (01:33)
    o, h, l, c, dec, start = _ibars(day, 15)           # the breakout strategy's timeframe is 15 minutes (17:02)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes up to 15:00, 3 trades a day (A)
            break
        k = j - HTI01_HOLD                             # the breakout candle: a proper close above the high (04:14) after a close
        if k < 0 or not (c[k:j + 1] > pdh).all():      # at or under it today, or the 09:15 candle itself on a gap up (A); the
            continue                                   # next two candles must close above it too (04:32, 05:12, 13:06): else void
        if not ((k == 0 and int(start[0]) == T(9, 15)) or (k > 0 and c[k - 1] <= pdh)):
            continue
        if d <= busy:                                  # one position at a time; that breakout is then used up (A)
            continue
        s_in, stop = float(c[j]), float(l[k])          # bought once they have formed (13:15), at the second one's close (A);
        risk = s_in - stop                             # stop below the breakout candle's low (15:54)
        if not risk > 0:                               # the close already at or under that low: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + 2 * risk                          # 1:2 (18:30) on NIFTY
        i_out = _first(day, d, len(day.t) - 1, lambda s, st=stop, tg=tgt: s < st or s >= tg)   # else the desk's 15:14 close (A)
        key = _atm_leg(ctx_, picks, "HTI-01", day, d, 1, i_out, risk)   # the current weekly ATM call (A)
        if key is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), key


hti01, hti01_x = _place2("HTI-01")


# ── JBD-01 Jyoti Budhia: EMA 21, RSI and MACD turning up together on the ATM call's or put's own 5-minute chart ──────────
META_JBD01 = dict(sid="JBD-01", name="EMA 21, RSI (14) and MACD on the ATM option's own 5-minute chart: the first close above EMA 21 with RSI over "
                  "70 and MACD above its signal buys that call or put; stop the previous candle's low; 1R trail",
                  chan="Jyoti Budhia", video="BbajVr2Mms4", tfs=(1,), limits="L3", origin="completed")

JBD01_MIN = 35                                  # candles needed first: MACD (12, 26, 9) warms up over 26 + 9 (A)


def _jbd01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _jbd01_chart(days, di, key):
    """The option's own 5-minute premium chart (03:08, 04:39), mid quotes: up to two earlier sessions of the same contract to
    warm the indicators up (A), then today's candles. D: the snapshot a candle of today is known closed at (-2: an earlier one)."""
    parts, k, today = [], di, None
    for _n in range(3):
        s = days[k]
        if key not in s.q:
            break
        m = _mids(s, key)
        today = m if today is None else today
        _o, _h, l, c, dec, start = _bars(s.t, m, 5)
        ok = start < T(15, 30)                  # the recorder's lone 15:30 snapshot is not a candle (A)
        parts.insert(0, (c[ok], l[ok], dec[ok] if k == di else np.full(int(ok.sum()), -2, np.int64)))
        if O.previous_session(days, k) is None:
            break
        k -= 1
    C, L, D = (np.concatenate([p[n] for p in parts]) for n in range(3))
    if not len(C):
        return None
    r = I.rsi(C, 14)
    line, sg, _hist = I.macd(C)                 # RSI 14 and MACD 12, 26, 9: the standard settings (A)
    on = (C > I.ema(C, 21)) & (r > 70) & (line > sg)    # above the 21 EMA (04:57), RSI above 70 (05:06), MACD over its signal (05:10)
    return dict(m=today, C=C, L=L, D=D, r=r, on=on, at={int(x): j for j, x in enumerate(D) if int(x) >= 0})


def _jbd01_trail(ch, n, x, E, stop0):
    """The plan's "trail it" on the option's own chart (A): the first mid at or under the stop (None: none yet). The first stop
    stays until a 5-minute close is 1R over the price paid E; from then on it is the best close since the entry less 1R, never
    lowered. Each mid is tested against the stop set by the closes before it. n = the signal candle, x = the fill minute."""
    m, R, stop, best, i_from = ch["m"], E - stop0, float(stop0), -np.inf, x - 1

    def hit(a, z):
        return next((y for y in range(a + 1, z + 1) if np.isfinite(m[y]) and m[y] <= stop), None)
    for j in range(n + 1, len(ch["C"])):
        dd = int(ch["D"][j])
        if dd < 0:
            break
        if dd < x:
            continue
        y = hit(i_from, dd)
        if y is not None:
            return y
        best = max(best, float(ch["C"][j]))
        if best >= E + R:
            stop = max(stop, E, best - R)
        i_from = dd
    return hit(i_from, len(m) - 1)


def _jbd01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, charts = _ist_min(day), {}
    trades, busy, last, sold = 0, -1, None, -1
    for d in (int(v) for v in _ibars(day, 5)[4]):          # at each 5-minute close, from 09:20 to 15:00 (A)
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:     # at most 3 trades a day (A)
            break
        if d <= busy:                           # one position at a time (A)
            continue
        best = None
        for cp in "CP":                         # a call or a put, the crossover on that option's own chart (02:13, 02:20)
            key = _key(day, _atm(day, d), cp)   # the current weekly ATM strike at this close (A)
            if key is None or (key == last and d <= sold):           # never back into a contract in the minute its sale fills
                continue
            if key not in charts:
                charts[key] = _jbd01_chart(days, di, key)
            ch = charts[key]
            j = ch["at"].get(d) if ch else None
            if j is None or j + 1 < JBD01_MIN or not np.isfinite(ch["m"][d]):
                continue
            if not ch["on"][j] or ch["on"][j - 1]:         # "when the three come together" (05:13): the first close with all three (A)
                continue
            s, stop = float(ch["C"][j]), float(ch["L"][j - 1])       # stop: the low of the candle before the breakout candle (06:18)
            if stop < s and (best is None or ch["r"][j] > best[0]):  # both options at once: the one with the higher RSI (A)
                best = (float(ch["r"][j]), key, ch, j, s, stop)
        if best is None:
            continue
        _r, key, ch, j, s, stop = best
        x = _jbd01_next(ist, ch["m"], d)        # filled at the next recorded minute's ask
        y = None if x is None else _jbd01_trail(ch, j, x, float(ask(day, key, x)), stop)    # one lot: trail the stop (06:56)
        z = None if y is None else _jbd01_next(ist, ch["m"], y)
        _leg(ctx_, picks, "JBD-01", day, key, day.t[d], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max((s - stop) / s, MIN_RISK_FRAC), 0.95))
        trades += 1
        busy, last, sold = (len(day.t) if y is None else y), key, (len(day.t) if z is None else z)


jbd01, jbd01_x = _place2("JBD-01")


# ── KKH-01 CA Keval Khimsariya: a QuantMan call template on 3 minutes - Supertrend, upper Bollinger band, R1 and RSI on one close ──
META_KKH01 = dict(sid="KKH-01", name="One NIFTY 3-minute close over the Supertrend (15, 2.5), the upper Bollinger band (20, 2) and the daily "
                  "R1 with RSI (14) over 70 buys the weekly call near Rs 135; out on a close under the Supertrend or middle band",
                  chan="CA Keval Khimsariya", video="CjNfVlmLbh4", tfs=(1,), limits="FREE", origin="completed")

KKH01_AIM = 135.0                       # his call near Rs 300 on Bank Nifty (05:25) x 0.45 (A)


def _kkh01_ctx(ctx_, picks, days, di):
    day = days[di]
    piv = _pivot_levels(days, di)                      # the traditional daily pivot (03:28): R1 of the previous session
    b = _series(days, di, 3, n_prev=1)                 # 3-minute candles (00:41); he names NIFTY too (00:44); spot for futures (A)
    if piv is None or int((b.off < 0).sum()) < 60:     # at least 60 earlier candles for the indicators (A)
        return
    st, dirn = I.supertrend(b, 15, 2.5)                # his favourite setting (02:50)
    mb, ub, _lb = I.bollinger(b.c, 20, 2.0)            # the standard Bollinger Bands (02:57)
    r = I.rsi(b.c, 14)                                 # RSI left on its default 14 (06:42)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= T(14, 30) or trades >= 10:   # no entry after 14:30 (04:51), at most 10 trades a day (05:10)
            break
        if int(b.start[j]) + 3 <= T(9, 25) or d <= busy:   # only closes after 09:25 (04:51); one position at a time (A)
            continue
        if not _fin(st[j], ub[j], mb[j], r[j]):
            continue
        c = float(b.c[j])
        if not (dirn[j] > 0 and c > st[j] and c > ub[j] and c > piv["R1"] and r[j] > 70):   # all four at once (03:32-04:08)
            continue
        k = _prem_key(day, d, 1, KKH01_AIM)            # whichever call is priced nearest, at the decision minute (05:25)
        if k is None or (d == busy + 1 and k == last):   # the desk cannot buy back a contract in the minute its sale fills
            continue
        # out on a 3-minute close below the Supertrend or below the middle band (04:22; either one: A), else the desk's 15:14 (A)
        i_out = _next_close(bars, n, lambda q: b.c[q] < st[q] or b.c[q] < mb[q])
        if _leg_key(ctx_, picks, "KKH-01", day, k, d, i_out, c - max(float(st[j]), float(mb[j]))) is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


kkh01, kkh01_x = _place2("KKH-01")


# ── KRA-01 King Research Academy: the 9:45 ATM call bought once its own premium is 14% up, stop 77%, target 49%, out at 15:00 ────
META_KRA01 = dict(sid="KRA-01", name="9:45 ATM call with wait-and-trade on NIFTY: bought once its own premium is 14% above its 9:45 price; stop 77% "
                  "under, target 49% over the price paid, else out at 15:00; one trade a day, calls only",
                  chan="King Research Academy", video="cB55KRJ6-zg", tfs=(1,), limits="L3", origin="completed")

KRA01_WAIT, KRA01_STOP, KRA01_TGT = 0.14, 0.77, 0.49   # his AI search's "combination one" (21:05-21:51, again 22:09): wait and
#                                                        trade up 14%, stop 77%, target 49%; his own in-sample numbers, never tuned here


def _kra01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _kra01_ctx(ctx_, picks, days, di):
    day = days[di]
    i0 = _idx(day, T(9, 45))                    # "exactly at 9:45" the premium is held in memory (11:17, 35:52)
    key = _key(day, _atm(day, i0), "C") if i0 >= 0 else None   # buying the call, at the money (05:14), calls only (41:36): the
    if key is None:                             # strike nearest NIFTY at 9:45, the current weekly expiry, fixed for the day (A)
        return
    ist, m = _ist_min(day), _mids(day, key)     # the call's own one-minute mid quotes (A)
    if not np.isfinite(m[i0]):
        return
    trig = float(m[i0]) * (1 + KRA01_WAIT)      # 14% above: 100 -> 114 (35:39); on the touch (36:20), at any time (36:23)
    d = next((y for y in range(i0 + 1, len(m)) if int(ist[y]) < T(15, 0) and np.isfinite(m[y]) and m[y] >= trig), None)
    if d is None:                               # never 14% up before 15:00: no trade
        return
    x, i_out = _kra01_next(ist, m, d), None
    if x is not None:                           # bought at the next recorded minute's ask E; the stop and the target count from E (A)
        E = float(ask(day, key, x))
        i_px = next((y for y in range(x + 1, len(m)) if np.isfinite(m[y])
                     and (m[y] <= E * (1 - KRA01_STOP) or m[y] >= E * (1 + KRA01_TGT))), None)
        late = np.flatnonzero(ist >= T(15, 0))  # cut at 3:00 whatever the result (16:35, 37:14): decided at the 15:00 print (A)
        outs = [y for y in (i_px, int(late[0]) if len(late) else None) if y is not None]
        i_out = min(outs) if outs else None
    _leg(ctx_, picks, "KRA-01", day, key, day.t[d], None if i_out is None else day.t[i_out], frac=0.95, risk_frac=KRA01_STOP)
    # ^ one trade a day, nothing else in his logic (37:14); sized on the 77% stop, the engine's backstop (95%) far below it (A)


kra01, kra01_x = _place2("KRA-01")


# ── MWM-05 Markets With Mack: first-hour fake-out at the previous day's high / low, the rejection candle's other end broken ─
META_MWM05 = dict(sid="MWM-05", name="First-hour fake-out at the previous day's high (low) on NIFTY 15 minutes: a big-wick candle through it "
                  "that closes back, its low (high) broken by 10:15 buys the ATM put (call); stop its other end, target 2R",
                  chan="Markets With Mack", video="--yOaQl4NLg", tfs=(1,), limits="L3", origin="completed")

MWM05_END = T(10, 15)                   # the first hour, 9:15 to 10:15 (02:15, 10:45)


def _mwm05_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # fake-outs at the previous day's high and low (10:57); its open and close,
    if prev is None:                                   # which he adds later (29:44), are not used (A)
        return
    ph, pl = prev[0], prev[1]
    o, h, l, c, dec, start = _ibars(day, 15)           # 15-minute candles, his chart (16:15, 30:17; A: for this setup)
    ist = _ist_min(day)
    if not len(c) or int(ist[0]) != T(9, 15):          # a day whose first print is not at 09:15 is not traded (A)
        return
    star, ham = _star(o, h, l, c), _hammer(o, h, l, c)   # "a big wick", any colour (25:45, 26:25; A: the standard shapes)
    setups = {int(dec[j]): (1 if l[j] < pl < c[j] and ham[j] else -1, j) for j in range(len(c))
              if int(dec[j]) >= 0 and int(start[j]) <= T(9, 45)   # the candles of 09:15, 09:30 and 09:45 (A: the first hour)
              and ((h[j] > ph > c[j] and star[j])      # looks like a break of the high but closes back below it (11:17): sell
                   or (l[j] < pl < c[j] and ham[j]))}  # the mirror at the low (11:29): buy
    live = {}                                          # each side's latest rejection candle, not yet triggered (A)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if int(ist[i]) > MWM05_END or trades >= 3:     # entries to 10:15; 3 trades a day (A)
            break
        s = float(day.spot[i])
        if np.isfinite(s) and int(ist[i]) >= T(9, 30):   # never in the first 15 minutes (33:13)
            for side in (-1, 1):
                j = live.get(side)
                if j is None or side * (s - (h[j] if side > 0 else l[j])) <= 0:
                    continue
                del live[side]                         # its low (high) broken (27:42, 26:54, 29:23): a print beyond it (A); that
                if i <= busy:                          # candle is used up, even when a position is open (A)
                    continue
                stop = float(l[j]) if side > 0 else float(h[j])   # the candle's other end (29:30; A: no extra margin)
                risk = side * (s - stop)
                if not risk > 0:
                    continue
                if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # double the stop (29:30); else 15:14 (A)
                k = _atm_leg(ctx_, picks, "MWM-05", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
                if k is None:
                    continue
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        if i in setups:                                # a candle closing at this print can be triggered from the next one
            side, j = setups[i]
            live[side] = j


mwm05, mwm05_x = _place2("MWM-05")


# ── MYT-01 Market Yaatra: the 9:15-9:30 candle's break with a clear path (hourly EMA 20 / 50, previous day's high / low) ─
META_MYT01 = dict(sid="MYT-01", name="First 15-minute candle break on a clear path: a NIFTY print beyond it, past any hourly EMA 20/50 or "
                  "previous-day level close by, buys the call (put); stop the candle's other end, target twice its size",
                  chan="Market Yaatra", video="PreUHNtMAPs", tfs=(1,), limits="L3", origin="completed")

MYT01_BIG = 150.0                       # "150-200 points" (24:05): a first candle this big, no trade that day (A: the first value)
MYT01_N20, MYT01_N50 = 20, 40           # earlier hourly candles the EMA 20 / EMA 50 need (A: six sessions hold 42)
MYT01_STEP = 100.0                      # never a 50-multiple strike (12:11): 100-multiples


def _myt01_last(bars, n, i):
    """The position in bars (a _closed_today list) of the last bar closed at snapshot i, searching on from n."""
    while n + 1 < len(bars) and bars[n + 1][1] <= i:
        n += 1
    return n


def _myt01_ctx(ctx_, picks, days, di):
    day = days[di]
    rng, prev = _orb(day, 15), _prev_hlc(days, di)     # the first 15-minute candle, any colour (01:40, 03:17-03:45)
    ist = _ist_min(day)
    if rng is None or prev is None or int(ist[0]) != T(9, 15):   # no day without a 09:15 print or the previous session (A)
        return
    H, L, d0 = rng
    R = H - L
    if not 0 < R < MYT01_BIG:                          # "a very big first candle" (24:05)
        return
    b60 = _series(days, di, 60, n_prev=6)              # his 20- and 50-day averages (03:03), read on the hourly chart (A)
    n0 = int((b60.off < 0).sum())
    if n0 < MYT01_N20:
        return
    e20, e50 = I.ema(b60.c, 20), I.ema(b60.c, 50)
    b15 = _series(days, di, 15, n_prev=6)
    flat = _sideways(b15)                              # "not in a sideways market" (16:05): ADX (14) under 20 (A)
    hours, quarters = _closed_today(b60), _closed_today(b15)
    nh = nq = -1
    armed, pos, trades, busy = {1: True, -1: True}, 0, 0, -1
    for i in range(d0 + 1, len(day.t)):                # any time after 9:30 (00:13), to 15:00 (A)
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # 3 trades a day (A)
            break
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        nh, nq = _myt01_last(hours, nh, i), _myt01_last(quarters, nq, i)
        jh = hours[nh][0] if nh >= 0 else n0 - 1       # the last 60-minute candle closed at this print
        obs = [prev[0], prev[1], float(e20[jh])] + ([float(e50[jh])] if n0 >= MYT01_N50 else [])   # what can stand in the path
        for side in (1, -1):
            lvl = H if side > 0 else L
            block = [x for x in obs if 0 < side * (x - lvl) <= R]   # no average, resistance or support in the way (17:50-18:04):
            tl = side * max([side * x for x in block] + [side * lvl])   # one within R (A) must break first, all of them (24:42,
            if side * (s - tl) <= 0:                   # 25:50)
                if i > busy or side != pos:
                    armed[side] = True                 # back on the near side: a new break can trigger (A)
                continue
            if i <= busy or not armed[side]:           # one position at a time (A)
                continue
            armed[side] = False                        # the break itself (04:26; A: the first variant): a print beyond; with ADX
            if nq < 0 or bool(flat[quarters[nq][0]]):  # under 20 it is skipped and the side waits for a new one (A)
                continue
            tgt = lvl + 2 * side * R                   # twice the first candle's size (05:53) on a clear path (29:02); an average
            near = [x for x in obs if 0 < side * (x - s) and side * (tgt - x) > 0]   # or level on the way is the target (21:35)
            if near:
                tgt = side * min(side * x for x in near)
            if not side * (tgt - s) > 0:               # already at the target: no trade (A)
                continue
            stop = L if side > 0 else H                # the candle's other end (05:16; A: at it, no margin)
            i_out = _spot_exit(day, i, side, stop, tgt)   # else the desk's 15:14 close (A)
            key = _key(day, _atm(day, i, MYT01_STEP), "C" if side > 0 else "P")   # the nearest 100-multiple, current weekly (A)
            if _leg_key(ctx_, picks, "MYT-01", day, key, i, i_out, side * (s - stop)) is None:
                continue
            trades += 1
            pos, busy = side, (i_out if i_out is not None else len(day.t))


myt01, myt01_x = _place2("MYT-01")


# ── OMJ-01 Options Money Jain: the 14:55 candle at the day's high or low, broken by the 15:00 candle, 10-point stop cap ─
META_OMJ01 = dict(sid="OMJ-01", name="3 PM break on NIFTY 5 minutes: if the 14:55 candle holds the day's high or low, a 15:00-15:04 print above "
                  "its high buys the ATM call (below its low: put); stop its other end, 10 points at most; out 15:14",
                  chan="Options Money Jain", video="iUGa13m-yXw", tfs=(1,), limits="L3", origin="completed")

OMJ01_CAP = 10.0                        # "not more than 10 points" (05:02), then "minimum 10" (05:08): his example keeps 8 (09:36; A)


def _omj01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY only, 5 minutes only (00:55)
    q = np.flatnonzero(start == T(14, 55))             # the candle that opens at 2:55 (01:33)
    if not len(q) or int(dec[q[0]]) < 0:
        return
    j = int(q[0])
    ist = _ist_min(day)
    if int(np.isfinite(np.asarray(day.spot, float)[ist < T(15, 0)]).sum()) < 200:   # a day with big recording gaps: its high and
        return                                         # low are not known (A)
    H, L = float(h[j]), float(l[j])                    # only its high and low matter (01:49)
    if H < float(h[:j + 1].max()) and L > float(l[:j + 1].min()):   # only at the day's high or low (05:46), not in a range (06:10;
        return                                         # A: this candle holds the day's high or low so far)
    armed, trades, busy, last = {1: True, -1: True}, 0, -1, None
    for i in range(int(dec[j]), len(day.t)):
        t = int(ist[i])
        if t > T(15, 4) or trades >= 3:                # only the 3:00 candle's break counts (06:49); 3 trades a day (A)
            break
        s = float(day.spot[i])
        if t < T(15, 0) or not np.isfinite(s) or i < busy:   # one position at a time (A)
            continue
        side = 1 if s > H else -1 if s < L else 0      # the side the 3:00 candle breaks (02:09, 02:14): the high a call (04:44),
        for k in (1, -1):                              # the low a put (02:36); A: a print beyond the level
            if k != side:
                armed[k] = True                        # on the level's near side: a new break of it can enter (A)
        if i == busy or not side or not armed[side]:   # (the print that closed a trade counts for this, not for an entry)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            armed[side] = False                        # the desk cannot buy back a contract in the minute its sale fills:
            continue                                   # that break is skipped
        stop = max(L, s - OMJ01_CAP) if side > 0 else min(H, s + OMJ01_CAP)   # its other end (03:17), made smaller if big (05:02)
        risk = side * (s - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, i, side, stop)         # no target; his 3:25 exit at any price (03:47) is the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "OMJ-01", day, i, side, i_out, risk)   # ATM, never OTM (03:00); the current weekly (A)
        if k is None:
            continue
        trades += 1
        armed = {1: False, -1: False}                  # after an exit either side needs a new break (A)
        busy, last = (i_out if i_out is not None else len(day.t)), k


omj01, omj01_x = _place2("OMJ-01")


# ── OP2-03 Options 2.0: a MACD cross away from zero and a Supertrend flip within 4 candles of each other, on 3 minutes ──
META_OP203 = dict(sid="OP2-03", name="MACD (12, 26, 9) + Supertrend (10, 3), NIFTY 3 minutes: a cross up at -5 or lower within 4 candles of a "
                  "flip up buys the ATM call (cross down at +5 or higher, flip down: put); stop 5-candle low (high), target 45",
                  chan="Options 2.0", video="okGzwXAUZ7c", tfs=(1,), limits="L3", origin="moved+completed")

OP203_LVL = 5.0                         # his 15 Bank Nifty points from zero (06:06, 06:23) x 0.45 = 6.75, to the nearest 5 (A)
OP203_TGT = 45.0                        # his 100 Bank Nifty points (09:47) x 0.45 (A)
OP203_GAP = 4                           # "four-five candles" before or after (04:51): the first value (A)


def _op203_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)                 # 3 minutes (00:12), on NIFTY for his Bank Nifty (A); two sessions of history (A)
    if int((b.off < 0).sum()) < 60:
        return
    line, sg, _h = I.macd(b.c, 12, 26, 9)              # both indicators on their default settings (03:11)
    _st, dirn = I.supertrend(b, 10, 3.0)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    cross, flip = {1: None, -1: None}, {1: None, -1: None}   # each side's latest MACD cross and Supertrend flip, today's only (A)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:18 to 15:00, 3 trades a day (A)
            break
        if not _fin(line[j], sg[j], line[j - 1], sg[j - 1]):
            continue
        for s in (1, -1):                              # a cross up counts at -5 or lower, a cross down at +5 or higher; nearer
            if s * (line[j] - sg[j]) > 0 >= s * (line[j - 1] - sg[j - 1]) and s * line[j] <= -OP203_LVL:
                cross[s] = j                           # zero it is a range and no trade (06:06, 06:23, 07:28)
            if dirn[j] == s and dirn[j - 1] == -s:
                flip[s] = j                            # the Supertrend's signal (04:43)
        side = int(dirn[j])
        x, f = cross[side], flip[side]                 # both, the same way (04:02, 04:43): the later one makes the trade
        if x is None or f is None or j not in (x, f) or abs(x - f) > OP203_GAP or not side * (line[j] - sg[j]) > 0:
            continue
        cross[side] = flip[side] = None                # each cross and each flip counts for one pair (A)
        if d <= busy:                                  # one position at a time (A)
            continue
        s_in = float(b.c[j])
        five = [q for q, _d in bars[max(0, n - 4):n + 1]]   # only "very small" is said of the stop (10:15): the low (high) of
        stop = float(min(b.l[q] for q in five) if side > 0 else max(b.h[q] for q in five))   # today's last 5 candles (A)
        risk = side * (s_in - stop)
        if risk < 1.0:                                 # the stop less than a point away: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + side * OP203_TGT)   # the target (09:47) or the stop; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "OP2-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


op203, op203_x = _place2("OP2-03")


# ── P2D-02 Profit2day: two green 30-minute opening candles, a fall to their midpoint buys the call, stop their low, 2R ─
META_P2D02 = dict(sid="P2D-02", name="Two green 30-minute opening candles on NIFTY (9:15-10:15), bodies half their range, the second over the "
                  "first's high: a fall to their midpoint before 14:00 buys the ATM call; stop their low, target 1:2",
                  chan="Profit2day", video="YTpOS3uzMh0", tfs=(1,), limits="L3", origin="completed")

P2D02_BODY = 0.5                        # "full green" (10:21), "50%" (10:40): a body of at least half the candle's range (A)
P2D02_LAST = T(14, 0)                   # trades before 2:00 PM (06:36), then "before 2:30" (06:43): the first value (A)


def _p2d02_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 30)
    ist = _ist_min(day)
    if len(c) < 2 or int(ist[0]) != T(9, 15) or [int(x) for x in start[:2]] != [T(9, 15), T(9, 45)] or int(dec[1]) < 0:
        return                                         # the first two 30-minute candles (03:20), 9:15-10:15 (00:03), known closed
    body, rng = c[:2] - o[:2], h[:2] - l[:2]
    if not (body > 0).all() or not (body >= P2D02_BODY * rng).all():   # both green (03:23), bodies large for their size (09:57);
        return                                         # red and green together: no decision, no trade (08:22)
    if not h[1] > h[0]:                                # the second breaks the first's high (03:33) and is still green (03:38)
        return
    lo = float(l[:2].min())
    half = (float(h[:2].max()) + lo) / 2.0             # "the half point of these two" (05:35)
    tgt = half + 2 * (half - lo)                       # no target rule given: 1:2 from the half point (A)
    armed, trades, busy = True, 0, -1
    for i in range(int(dec[1]), len(day.t)):           # not at once (03:57): wait for the fall (04:17); straight up: no trade
        t = int(ist[i])                                # (04:29)
        if t >= P2D02_LAST or trades >= 3:             # 3 trades a day (A)
            break
        s = float(day.spot[i])
        if t < T(10, 15) or not np.isfinite(s) or i < busy:   # one position at a time (A)
            continue
        if s > half:
            armed = True                               # after an exit a new entry needs a print above the half point first (A)
            continue
        if not armed or i <= busy + 1:                 # (never in the minute the last sale fills: the desk cannot buy back a
            continue                                   # contract then)
        armed = False                                  # the first print at or below the half point (A: a touch is enough)
        if not s > lo:                                 # already at the stop: no trade (A)
            continue
        i_out = _spot_exit(day, i, 1, lo, tgt)         # stop the two candles' low (A); else the desk's 15:14 close (A)
        if _atm_leg(ctx_, picks, "P2D-02", day, i, 1, i_out, s - lo) is None:   # calls only, the current weekly ATM (A)
            continue
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


p2d02, p2d02_x = _place2("P2D-02")


# ── PHN-06 Trading Edge by PhonePe Invest: the 60-minute opening range broken on a close, only with RSI over 55 (under 45) ──
META_PHN06 = dict(sid="PHN-06", name="60-minute ORB with RSI on NIFTY: a fresh 60-minute close above the 9:15-10:15 high with RSI (14) over 55 buys "
                  "the ATM call (below the low, under 45, the put); stop the range's other side; out at 15:15",
                  chan="Trading Edge by PhonePe Invest", video="YdQOakZD9IA", tfs=(1,), limits="L3", origin="completed")

PHN06_UP, PHN06_DN = 55.0, 45.0         # "RSI 45 and 55" (24:51): above 55 for the long (18:27), under 45 for the short (19:04)
PHN06_WARM = 28                         # at least 28 earlier 60-minute candles (four sessions) before the day, for the RSI (A)


def _phn06_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 60)                                # the opening range: 9:15 to 10:15, once that candle is closed (02:02, 02:05)
    ist = _ist_min(day)
    b = _series(days, di, 60, n_prev=6)                # NIFTY's 60-minute candles; an earlier session's last one (15:15) holds its
    if rng is None or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < PHN06_WARM:   # 15:30 print; a late first print: no trade (A)
        return
    H, L, _d0 = rng
    r = I.rsi(b.c, 14)                                 # the RSI on the 60-minute chart (18:12); its period is never given: 14 (A)
    trades, busy = 0, -1
    for j, d in _closed_today(b)[1:]:                  # the closes of 11:15, 12:15, 13:15 and 14:15; no entry from 15:00, at
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # most 3 trades a day (A)
            break
        c, p = float(b.c[j]), float(b.c[j - 1])        # p: the candle before it, the range's own one at 11:15
        side = 1 if c > H and p <= H else -1 if c < L and p >= L else 0   # a close beyond the range (05:35), long or short
        if not side or d <= busy:                      # (08:13); later closes on that side are not new breaks; one position at
            continue                                   # a time (A)
        if not (r[j] > PHN06_UP if side > 0 else r[j] < PHN06_DN):   # read at the breakout (29:37); it fails: this break is
            continue                                   # not traded (A)
        stop = L if side > 0 else H                    # the range's other side (03:16), on a touch (A)
        i_out = _spot_exit(day, d, side, stop)         # no target: out at 15:15 (03:40, 07:33; the desk: 15:14)
        k = _atm_leg(ctx_, picks, "PHN-06", day, d, side, i_out, abs(c - stop))   # entered on the breakout (05:58); weekly ATM (A)
        if k is not None:
            trades, busy = trades + 1, (i_out if i_out is not None else len(day.t))


phn06, phn06_x = _place2("PHN-06")


# ── PHN-07 Trading Edge by PhonePe Invest: the 60-minute opening range's failed breakout, taken the other way ─────────
META_PHN07 = dict(sid="PHN-07", name="60-minute ORB reversal on NIFTY: after a 60-minute close above the 9:15-10:15 range, a print at its low buys the ATM "
                  "put (after a close below, at its high: the call); stop the other side; out at 15:15",
                  chan="Trading Edge by PhonePe Invest", video="YdQOakZD9IA", tfs=(1,), limits="L3", origin="completed")


def _phn07_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 60)                                # the opening range: 9:15 to 10:15, once that candle is closed (02:02)
    ist = _ist_min(day)
    if rng is None or int(ist[0]) != T(9, 15):         # a late first print: no range, no trade (A)
        return
    H, L, d0 = rng
    _o, _h, _l, c, dec, _st = _ibars(day, 60)
    brk = {}                                           # the print that closes a fresh breakout candle -> its side: a 60-minute
    for j in range(1, len(c)):                         # close beyond the range (05:35) after one that was not beyond that side
        if int(dec[j]) < 0:                            # (A; the 11:15 close is the first that can be one)
            break
        side = 1 if c[j] > H and c[j - 1] <= H else -1 if c[j] < L and c[j - 1] >= L else 0
        if side:
            brk[int(dec[j])] = side
    armed, trades, busy = 0, 0, -1
    for i in range(d0 + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries before 15:00, at most 3 trades a day (A)
            break
        s = float(day.spot[i])
        if armed and np.isfinite(s) and armed * (s - (L if armed > 0 else H)) <= 0:   # the breakout traders' stop, the range's
            side, armed = -armed, 0                    # other side (03:16), is hit: in the opposite way (06:47, 10:09), on the
            if i > busy:                               # first print there; once for each breakout, one position at a time (A)
                stop = L if side > 0 else H            # his stop for any ORB entry (03:16): the range's other side (A), on a touch
                i_out = _spot_exit(day, i, side, stop)   # no target: out at 15:15 (07:33; the desk: 15:14)
                k = _atm_leg(ctx_, picks, "PHN-07", day, i, side, i_out, abs(s - stop))   # the current weekly ATM put / call (A)
                if k is not None:
                    trades, busy = trades + 1, (i_out if i_out is not None else len(day.t))
        armed = brk.get(i, armed)                      # the latest fresh breakout counts, from the print after its close (A)


phn07, phn07_x = _place2("PHN-07")


# ── PHN-09 Trading Edge by PhonePe Invest: with the trend, the Supertrend (10, 1) flipping back after a dip on 5 minutes, 1:1 ──
META_PHN09 = dict(sid="PHN-09", name="Trend pullback on NIFTY 5 minutes: with a close above the EMA 50, the Supertrend (10, 1) turning red to "
                  "green buys the ATM call (below it, green to red: the put); stop the last fractal swing low (high), target 1:1",
                  chan="Trading Edge by PhonePe Invest", video="BjfEAxRWz0w", tfs=(1,), limits="L3", origin="completed")

PHN09_WARM = 100                        # at least 100 earlier 5-minute candles before the day, twice the EMA 50 (A)


def _phn09_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY, 5 minutes, his "sweeter spot" (06:28); three earlier sessions (A)
    if int((b.off < 0).sum()) < PHN09_WARM:
        return
    trend = _trend50(b.c)                              # his trend script ("Structure Adaptive Trend", 01:40) gives no formula: a
    _st, dirn = I.supertrend(b, 10, 1.0)               # close above / below the EMA 50 stands in (A); Supertrend 10, 1 (04:54)
    fhi, flo = _fractals(b.h, b.l)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        side = int(dirn[j])
        if d <= busy or dirn[j - 1] != -side or trend[j] != side:
            continue                                   # red on the dip, then green: in (06:45); the put from green to red (07:50);
        s_in = float(b.c[j])                           # only with the trend (03:29, 03:41); one position at a time (A)
        sw = flo if side > 0 else fhi                  # below the swing low (06:58), near the high for the put (07:56): the latest
        stop = next((float(v) for v in sw[:j + 1][::-1] if side * (s_in - v) > 0), None)   # known 5-bar fractal beyond price (A)
        if stop is None or side * (s_in - stop) < 1.0:   # none, or less than a point away: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        risk = side * (s_in - stop)
        i_out = _spot_exit(day, d, side, stop, s_in + side * risk)   # "whatever 1:1 I get" (07:21) on NIFTY; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "PHN-09", day, d, side, i_out, risk)   # bought at the next candle's open (06:58); weekly ATM (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


phn09, phn09_x = _place2("PHN-09")


# ── PRB-09 Nifty Trading by Prabhat Sir: the previous day's 15:15-15:30 candle broken on 15 minutes, half at 1R, the rest trailed ─
META_PRB09 = dict(sid="PRB-09", name="Previous day's 15:15-15:30 candle on NIFTY 15 minutes: the first print above its high buys the ATM call "
                  "(below its low: put), a 9:15 break only past its own high (low); half at 1R, the rest trailed",
                  chan="Nifty Trading by Prabhat Sir", video="VMgd1_xxhac", tfs=(1,), limits="L3", origin="completed")

PRB09_GAP = 80.0                        # a gap of "80 to 100 points" (21:31) or more: no trade that day (22:13; A: the first value)


def _prb09_levels(days, di):
    """(high, low, close) of the previous recorded session's last 15-minute candle (08:30): its 15:15-15:29 prints and its
    15:30 print, the close (the recorder's NIFTY print stands still from 15:15 until then); None when that session is
    missing (more than 2 weekdays back) or has no 15:15 candle (A)."""
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    o, h, l, c, dec, start = _ibars(prev, 15)
    q = np.flatnonzero(start >= T(15, 15))
    if not len(q) or int(start[q[0]]) != T(15, 15):
        return None
    return float(h[q].max()), float(l[q].min()), float(c[q[-1]])


def _prb09_ctx(ctx_, picks, days, di):
    day = days[di]
    lv = _prb09_levels(days, di)
    b = _series(days, di, 15, n_prev=0)                # 15-minute candles of today (07:47)
    bars, ist = _closed_today(b), _ist_min(day)
    if lv is None or not bars or int(ist[0]) != T(9, 15):
        return
    PH, PL, PC = lv                                    # yesterday's last 15 minutes: the high and the low marked (08:44)
    if abs(float(b.o[0]) - PC) >= PRB09_GAP:           # the 9:15 print against yesterday's close (A)
        return
    up, dn = (b.c > b.o) & (b.c > PH), (b.c < b.o) & (b.c < PL)   # a high breaks only with a green candle (09:32), a low only
    first = 1 if up[0] else -1 if dn[0] else 0         # with a red one (09:34); by the 9:15 candle: no entry on it (10:35) but
    trig = float(b.h[0] if first > 0 else b.l[0])      # when its own high (11:17) or low (10:41) breaks
    ready, ended = {1: True, -1: True}, {1: -1, -1: -1}
    trades, busy, n = 0, -1, 0                         # n: the last candle closed
    fresh = {1: float(b.c[0]) <= PH, -1: float(b.c[0]) >= PL}   # the last close at or inside the level, and no print beyond it since
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # 09:30-15:00, 3 trades a day (A)
            break
        s, side, live = float(day.spot[i]), 0, False
        if first and np.isfinite(s) and first * (s - trig) > 0:
            side, s_in, stop = first, s, float(b.l[0] if first > 0 else b.h[0])   # its other end the stop (10:41, 11:17)
            first = 0                                  # used once, also when another trade is open (A)
        for k, lvl in ((1, PH), (-1, PL)):             # any later candle: "as soon as it breaks we enter right here" (13:26, 16:05): the first
            if np.isfinite(s) and fresh[k] and k * (s - lvl) > 0:   # print beyond the level since the last close at or inside it
                fresh[k] = False
                if not side and k != first and ready[k]:   # (not while the 9:15 candle's trigger on that side is waiting; A)
                    side, s_in, live = k, s, True
        while n + 1 < len(bars) and bars[n + 1][1] <= i:
            n += 1
            j = bars[n][0]
            for k, lvl in ((1, PH), (-1, PL)):         # after a side's trade it waits for a close back at or through its level
                fresh[k] = k * (float(b.c[j]) - lvl) <= 0
                if fresh[k] and i >= ended[k]:         # (A; the close that ends the trade counts)
                    ready[k] = True
            k = 1 if up[j] else -1 if dn[j] else 0
            if not side and k and k != first and ready[k]:   # the price was beyond the level already (a gap, or a trade was open): the first
                side, s_in, stop = k, float(b.c[j]), float(b.l[j] if k > 0 else b.h[j])   # candle of the right colour (16:53, 18:58), at its
        if not side or i <= busy:                      # close, which shows the colour (A); one position at a time (A)
            continue
        ok = lambda v: side * (s_in - v) > 0           # noqa: E731  a stop must lie behind the entry
        m = n if int(ist[i]) < int(b.start[bars[n][0]]) + 15 else n + 1   # live: the breakout candle; its low (put: high) is the stop (16:13)
        if live:
            jp = bars[m - 1][0]                        # if its first print is the break and stays its low: the candle before it (A)
            before = float(b.l[jp] if side > 0 else b.h[jp])
            x = [float(v) for v in day.spot[bars[m - 1][1] + 1:i + 1] if np.isfinite(v)]
            now = (min(x) if side > 0 else max(x)) if x else s_in
            size = side * (s_in - (now if ok(now) else before))   # sized on the candle so far
            if m < len(bars):
                stop = float(b.l[bars[m][0]] if side > 0 else b.h[bars[m][0]])
                stop = stop if ok(stop) else before
        i_out = i_half = None
        if not live or m < len(bars):                  # the stop and 1:1 are read from the breakout candle's close on, when its low is known (A)
            R = side * (s_in - stop)
            size = size if live else R
            rest = bars[m:] if live else bars[n + 1:]
            i_sl = next((d for q, d in rest[live:] if side * (b.c[q] - b.o[q]) < 0 and side * (b.c[q] - stop) < 0), None)
            # ^ the stop never on a touch (10:53): a red 15-minute close below it for a call (11:23), a green one above for a put (13:26)
            i_tr = _trail1r(day, b, [(-1, i)] + rest, 0, side, s_in, -side * np.inf, R)   # the rest trailed (14:08; A: the plan's trail),
            outs = [x for x in (i_sl, i_tr) if x is not None]                            # the stop then in profit (19:55)
            i_out = min(outs) if outs else None        # else the desk's 15:14 close (A)
            i_half = _first(day, max(i, bars[m][1] - 1) if live else i, i_out if i_out is not None else len(day.t) - 1,
                            lambda x: side * (x - s_in) >= R)
            # ^ half booked at 1:1 (14:08), his whole target with the trailed rest (14:16)
        if _atm_leg(ctx_, picks, "PRB-09", day, i, side, i_out, size, i_half=i_half) is None:   # a call for the up side (16:09)
            continue
        trades += 1
        ready[side] = False
        busy = ended[side] = i_out if i_out is not None else len(day.t)


prb09, prb09_x = _place2("PRB-09")


# ── PVC-02 Pivot Call: a green first 5-minute candle above the CPR, a hammer back at its low buys, calls only, stop below the CPR ──
META_PVC02 = dict(sid="PVC-02", name="First-candle low retest on NIFTY 5 minutes, calls only: the 9:15 candle green and wholly above the CPR, then a "
                  "hammer at its low that closes back above it buys the ATM call; stop the CPR's bottom line, target 2R",
                  chan="Pivot Call (Vikram Prabhu)", video="aY8HysR3YiA", tfs=(1,), limits="L3", origin="completed")


def _pvc02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the CPR comes from the previous session's high, low and close (A)
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY (07:00); no timeframe can be heard: 5 minutes (A)
    if prev is None or not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    _pivot, bottom, top = _cpr(*prev)
    if not (c[0] > o[0] and l[0] > top):               # the first candle green (03:29, 13:11), the CPR below it (08:12, 08:18; A: below
        return                                         # its low)
    first_low = float(l[0])
    pin = _hammer(o, h, l, c)                          # "pin bar" (13:17; A: the standard hammer, any colour)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:25 to 15:00, 3 trades a day (A)
            break
        if d <= busy or not (pin[j] and l[j] <= first_low < c[j]):   # wait for price to come back to the first candle's low (04:06,
            continue                                   # 04:35): a pin bar there is the entry (13:17; A: it trades at or under that low
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:   # and closes above it); one at a time (A)
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        s_in = float(c[j])
        R = s_in - bottom                              # the stop below the CPR (09:28; A: its bottom line, the first of the two stops
        i_out = _spot_exit(day, d, 1, bottom, s_in + 2 * R)   # he shows, 13:20); target 1:2 (A: his is garbled), else 15:14 (A)
        k = _atm_leg(ctx_, picks, "PVC-02", day, d, 1, i_out, R)   # the current weekly ATM call (A); no put side is heard
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


pvc02, pvc02_x = _place2("PVC-02")


# ── ROS-03 ROSHAN MISHRA 07: 15-minute closes beyond the 50 EMA with the MACD signal line beyond zero, the next candle's break ──
META_ROS03 = dict(sid="ROS-03", name="50 EMA + MACD signal line on NIFTY 15 minutes: a green close over the EMA, signal line and histogram over "
                  "zero, its high broken by the next candle: ATM call (mirror: put); stop a close back through the EMA, 1R trail",
                  chan="ROSHAN MISHRA 07", video="greoiEcI2xg", tfs=(1,), limits="L3", origin="completed")

ROS03_WARM = 75                         # at least 75 earlier 15-minute candles (three sessions) for the EMA 50 and the MACD (A)


def _ros03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # 15 minutes, his best timeframe (04:43), on NIFTY (A); six earlier sessions (A)
    if int((b.off < 0).sum()) < ROS03_WARM:
        return
    e50 = I.ema(b.c, 50)                               # the EMA's length set to 50 (01:55)
    _ml, sg, hist = I.macd(b.c, 12, 26, 9)             # the MACD left on its defaults (02:16); its own line is switched off (02:22)
    up = (b.c > b.o) & (b.c > e50) & (sg > 0) & (hist > 0)   # green (08:15), closed above the EMA (03:50), the signal line above
    dn = (b.c < b.o) & (b.c < e50) & (sg < 0)          # zero (04:08), the histogram green (04:24); sells: 08:40, 08:46, where he
    cond = np.where(up, 1, np.where(dn, -1, 0))        # names no histogram rule, so none is added (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries before 15:00, 3 trades a day (A)
            break
        side = int(cond[j])
        if not side or cond[j - 1] == side or int(b.start[j]) < T(9, 30):   # the candle on which the last condition comes true
            continue                                   # (05:03, 05:11); never in the opening (05:22; A: not the 09:15 candle)
        lvl = float(b.h[j]) if side > 0 else float(b.l[j])
        i_in = _break_after(day, d, side, lvl, until_ist=int(b.start[j]) + 29)   # the next candle breaks its high (05:20) or
        if i_in is None or i_in <= busy:               # low (09:01), else the setup lapses (A); one position at a time (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        s_in = float(day.spot[i_in])
        R = side * (s_in - float(e50[j]))              # from the entry print to the 50 EMA at the signal close (A)
        if not R > 0:
            continue
        i_ema = next((dd for jj, dd in bars[n + 1:] if dd > i_in and side * (b.c[jj] - e50[jj]) < 0), None)   # the intraday stop:
        i_tr = _trail1r(day, b, bars, n, side, s_in, -side * np.inf, R)   # a close back through the EMA (06:44-06:47, 07:36); his
        i_out = min((x for x in (i_ema, i_tr) if x is not None), default=None)   # own exit, trailing (07:12; A: the plan's 1R trail)
        k = _atm_leg(ctx_, picks, "ROS-03", day, i_in, side, i_out, R)   # the current weekly ATM call (05:35) / put (A); 15:14 (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ros03, ros03_x = _place2("ROS-03")


# ── ROS-04 ROSHAN MISHRA 07: the 50 EMA + MACD signal-line break as a 5-minute scalp, stop the signal candle's other end ──
META_ROS04 = dict(sid="ROS-04", name="50 EMA + MACD signal-line scalp on NIFTY 5 minutes: a green close over the EMA, signal line and "
                  "histogram over zero, its high broken by the next candle: ATM call (mirror: put); stop its low (high), 1R trail",
                  chan="ROSHAN MISHRA 07", video="greoiEcI2xg", tfs=(1,), limits="L3", origin="completed")

ROS04_WARM = 150                        # at least 150 earlier 5-minute candles (two sessions) for the EMA 50 and the MACD (A)


def _ros04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5 minutes for scalping (04:34), on NIFTY (A); three earlier sessions (A)
    if int((b.off < 0).sum()) < ROS04_WARM:
        return
    e50 = I.ema(b.c, 50)                               # the EMA's length set to 50 (01:55)
    _ml, sg, hist = I.macd(b.c, 12, 26, 9)             # the MACD left on its defaults (02:16); its own line is switched off (02:22)
    up = (b.c > b.o) & (b.c > e50) & (sg > 0) & (hist > 0)   # green (08:37), closed above the EMA (03:50), the signal line above
    dn = (b.c < b.o) & (b.c < e50) & (sg < 0)          # zero (04:08), the histogram green (04:24); sells: 08:40, 08:46, where he
    cond = np.where(up, 1, np.where(dn, -1, 0))        # names no histogram rule, so none is added (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries before 15:00, 3 trades a day (A)
            break
        side = int(cond[j])
        if not side or cond[j - 1] == side or int(b.start[j]) < T(9, 30):   # the candle on which the last condition comes true
            continue                                   # (05:03, 05:11); never in the opening (05:22; A: the first 15 minutes)
        hi, lo = float(b.h[j]), float(b.l[j])
        i_in = _break_after(day, d, side, hi if side > 0 else lo, until_ist=int(b.start[j]) + 9)   # the next candle breaks its
        if i_in is None or i_in <= busy:               # high (05:20) or low (09:01), else the setup lapses (A); one position at a
            continue                                   # time (A)
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        s_in = float(day.spot[i_in])
        stop = lo if side > 0 else hi                  # scalping: the candle's low is the stop (06:51; A: the signal candle's)
        R = side * (s_in - stop)
        i_out = _trail1r(day, b, [(j, i_in)] + bars[n + 1:], 0, side, s_in, stop, R)   # his own exit, trailing (07:12; A: the plan's
        k = _atm_leg(ctx_, picks, "ROS-04", day, i_in, side, i_out, R)   # 1R trail), else 15:14 (A); the weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ros04, ros04_x = _place2("ROS-04")


# ── SAH-02 SAHI: expiry-day opening-range breakout on the ATM call's own 5-minute chart, above its VWAP, EMA 9 over EMA 21 ─
META_SAH02 = dict(sid="SAH-02", name="Expiry-day ORB on the ATM call's own 5-minute chart: a close above its 9:15-9:30 high and VWAP with EMA 9 "
                  "over 21 buys the expiring call; stop 20%, target 20%; entries 9:35-10:25, out at 10:30",
                  chan="SAHI", video="ef63ihSDyeo", tfs=(1,), limits="L3", origin="completed")

SAH02_STOP, SAH02_TGT = 0.20, 0.20              # stop 20%, his worked example (10:00); target the first value of "20 to 25%" (08:50; A)
SAH02_OUT = T(10, 30)                           # "10:30 or 11:00" (10:30): the first value (A)


def _sah02_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _sah02_before(days, di, key):
    """The contract's 5-minute closes of up to two earlier sessions, oldest first: they warm the EMAs up (A)."""
    out, k = [], di
    while len(out) < 2 and O.previous_session(days, k) is not None and key in days[k - 1].q:
        k -= 1
        _o, _h, _l, c, _dec, start = _bars(days[k].t, _mids(days[k], key), 5)
        out.insert(0, c[start < T(15, 30)])     # the recorder's lone 15:30 snapshot is not a candle (A)
    return np.concatenate(out) if out else np.zeros(0)


def _sah02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not day.exp or day.exp[0] != day.date or int(ist[0]) != T(9, 15):   # expiry day only (08:05); recorded from the open (A)
        return
    i0 = _idx(day, T(9, 30))                    # wait from 9:15 to 9:30 (08:21)
    key = _key(day, _atm(day, i0), "C") if i0 >= 0 else None               # the expiring ATM call (08:47), fixed at 09:30 (A); calls
    if key is None:                             # only: below VWAP is just a "bearish bias" (08:32), no put entry is taught
        return
    m, v = _mids(day, key), _minute_vol(day, key)
    ok = np.isfinite(m)
    rng = m[ok & (ist < T(9, 30))]              # the opening range of the first 15 minutes (08:24), on the option's chart (09:16)
    if not len(rng):
        return
    hi = float(rng.max())
    pv, vv = np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0))      # its session VWAP: mid x minute volume (A)
    _o, _h, _l, c, dec, start = _bars(day.t, m, 5)         # 5-minute candles (A: no timeframe is spoken)
    pc = _sah02_before(days, di, key)
    C = np.r_[pc, c]
    e9, e21 = I.ema(C, 9)[len(pc):], I.ema(C, 21)[len(pc):]                # EMA 9 and EMA 21 (08:36)
    trades, armed, busy, sold = 0, True, -1, -1
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(10, 20) or trades >= 3:              # closes from 9:35 to 10:25; 3 trades a day (A)
            break
        if int(start[j]) < T(9, 30) or d <= busy:          # one position at a time (A)
            continue
        if c[j] <= hi:                          # after an exit a close back at or under the range high comes first (A)
            armed = True
            continue
        if not armed or d <= sold or not ok[d] or not vv[d] > 0 or not (c[j] > pv[d] / vv[d] and e9[j] > e21[j]):
            continue                            # the range broken upward (08:38), price above VWAP (08:32), EMA 9 above EMA 21 (08:38)
        x, y = _sah02_next(ist, m, d), None
        if x is not None:
            E = float(ask(day, key, x))         # the price paid: the next recorded minute's ask
            y = next((q for q in range(x, len(m)) if int(ist[q]) >= SAH02_OUT
                      or (ok[q] and (m[q] <= E * (1 - SAH02_STOP) or m[q] >= E * (1 + SAH02_TGT)))), None)   # all out (10:08)
        z = None if y is None else _sah02_next(ist, m, y)
        _leg(ctx_, picks, "SAH-02", day, key, day.t[d], None if y is None else day.t[y], frac=0.5, risk_frac=SAH02_STOP)
        trades, armed = trades + 1, False
        busy, sold = (len(day.t) if y is None else y), (len(day.t) if z is None else z)


sah02, sah02_x = _place2("SAH-02")


# ── SAM-01 Samco Securities (Rajesh Shrivastava): the ATM call's and put's own Supertrends, bought near the option's day high ─
META_SAM01 = dict(sid="SAM-01", name="Supertrend (10, 3) on the ATM call's and put's own charts: the one up on 15 and 5 minutes and within 10% of "
                  "its day high is bought while the other is down on 15; stop 15%; out on a 5-minute flip down",
                  chan="Samco Securities", video="AnIDGb5PgAw", tfs=(1,), limits="L3", origin="completed")

SAM01_STOP = 0.15                               # "15% or 20%" by India VIX (17:33), which the desk does not record: the first value (A)
SAM01_TOP = 0.90                                # the top 10%: with a day high of Rs 100 never buy below 90 (17:21, 17:27)


class _sam01_Bars:
    """A premium chart's closed candles, as the indicators read them."""
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c


def _sam01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _sam01_chart(days, di, key):
    """The option's own 5- and 15-minute candles from its one-minute mids, up to two earlier sessions of the same contract
    first (warm-up, A), each with Supertrend (10, 3): {5 / 15: (closes, the snapshot each candle of today is known closed at,
    -2 for an earlier session, mode +1 above the Supertrend / -1 below / 0 warming up)}, plus today's mids and running high."""
    sess, k = [di], di
    while len(sess) < 3 and O.previous_session(days, k) is not None and key in days[k - 1].q:
        k -= 1
        sess.insert(0, k)
    ms = [_mids(days[s], key) for s in sess]
    out = dict(m=ms[-1], hi=np.fmax.accumulate(ms[-1]))
    for tf in (5, 15):
        parts = []
        for s, m in zip(sess, ms):
            o, h, l, c, dec, start = _bars(days[s].t, m, tf)
            ok = start < T(15, 30)              # the recorder's lone 15:30 snapshot is not a candle (A)
            parts.append((o[ok], h[ok], l[ok], c[ok], dec[ok] if s == di else np.full(int(ok.sum()), -2, np.int64)))
        o, h, l, c, D = (np.concatenate([p[n] for p in parts]) for n in range(5))
        if not len(c):
            return None
        line, mode = I.supertrend(_sam01_Bars(o, h, l, c), 10, 3.0)        # the default Supertrend values (24:52; A: 10, 3)
        out[tf] = (c, D, np.where(np.isfinite(line), mode, 0))
    return out


def _sam01_now(ch, d):
    """(15-minute mode at the last closed candle, 5-minute mode and close of the candle closing at d), or None."""
    c5, D5, m5 = ch[5]
    j = np.flatnonzero(D5 == d)
    _c, D15, m15 = ch[15]
    q = np.flatnonzero((D15 == -2) | ((D15 >= 0) & (D15 <= d)))
    if not len(j) or not len(q) or not np.isfinite(ch["m"][d]):
        return None
    return int(m15[q[-1]]), int(m5[j[0]]), float(c5[j[0]])


def _sam01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, charts = _ist_min(day), {}
    if _idx(day, T(9, 15)) < 0:                 # the option's day high needs the day from its open (A)
        return
    trades, busy, last, sold = 0, -1, None, -1
    _o, _h, _l, _c, dec, start = _ibars(day, 5)
    for j in range(len(dec)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:           # entries to 15:00, at most 3 trades a day (A)
            break
        if int(start[j]) < T(9, 25) or d <= busy:          # from the 09:30 close, once the first 15 minutes are over (12:22)
            continue
        kc, kp = (_key(day, _atm(day, d), cp) for cp in "CP")              # the ATM call and put on screen (10:15), this week's (A)
        if kc is None or kp is None:
            continue
        for key in (kc, kp):
            if key not in charts:
                charts[key] = _sam01_chart(days, di, key)
        now = [_sam01_now(charts[key], d) if charts[key] else None for key in (kc, kp)]
        if None in now:
            continue
        for key, (t15, t5, s), (o15, _t, _s) in ((kc, now[0], now[1]), (kp, now[1], now[0])):
            ch = charts[key]                    # the option in an up-trend, the other one in a down-trend (27:25); both down, or both
            if not (t15 > 0 and t5 > 0 and o15 < 0 and s >= SAM01_TOP * ch["hi"][d]) or (key == last and d <= sold):
                continue                        # up: nothing (25:09); above both its 15- and 5-minute Supertrends (16:02), in its top 10%
            x, y = _sam01_next(ist, ch["m"], d), None
            if x is not None:
                E, m = float(ask(day, key, x)), ch["m"]    # the price paid: the next recorded minute's ask
                hit = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and m[q] <= E * (1 - SAM01_STOP)), None)
                flip = next((int(q) for q, up in zip(ch[5][1], ch[5][2]) if int(q) >= x and up < 0), None)
                if flip is not None:            # a 5-minute close below its 5-minute Supertrend (15:59, 28:43)
                    flip = next((q for q in range(flip, len(m)) if np.isfinite(m[q])), None)
                y = min((q for q in (hit, flip) if q is not None), default=None)     # neither: held to 15:14 (A)
            z = None if y is None else _sam01_next(ist, ch["m"], y)
            _leg(ctx_, picks, "SAM-01", day, key, day.t[d], None if y is None else day.t[y], frac=0.5, risk_frac=SAM01_STOP)
            trades += 1
            busy, last, sold = (len(day.t) if y is None else y), key, (len(day.t) if z is None else z)


sam01, sam01_x = _place2("SAM-01")


# ── SBO-01 Stock Booster: one small 5-minute candle's body through the 9 EMA and a daily Fibonacci pivot, its end then broken ──
META_SBO01 = dict(sid="SBO-01", name="9 EMA + daily Fibonacci pivot on NIFTY 5 minutes: a small candle whose body crosses both, its high (low) "
                  "then broken, buys the ATM call (put); stop its other end, target 2R; one trade a day, a reversal after a stop-out",
                  chan="Stock Booster", video="31yn1ihCV44", tfs=(1,), limits="L3", origin="completed")

SBO01_FIB = (0.382, 0.618, 1.0)         # Fibonacci pivots (01:13): P and P -+ these shares of the previous day's range (A: TradingView's)
SBO01_WARM = 30                         # at least 30 earlier 5-minute candles for the EMA 9 and the body average (A)


def _sbo01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # daily pivots (01:13): the previous session's high, low and close, of NIFTY (A)
    b = _series(days, di, 5, n_prev=2)                 # 5 minutes (01:30); two earlier sessions (A)
    if prev is None or int((b.off < 0).sum()) < SBO01_WARM:
        return
    H, L, C = prev
    piv = np.array([(H + L + C) / 3.0] * 7) + (H - L) * np.array([0.0, *SBO01_FIB, *(-f for f in SBO01_FIB)])
    e9 = I.ema(b.c, 9)                                 # the 9 EMA (00:20)
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    small = np.zeros(len(b.c), bool)
    small[q] = _small(b.o[q], b.c[q])                  # very small candles only (06:15); his 30-40 points (08:14) are an unnamed
    cand = {}                                          # chart's, so: a body under the average of the 10 candles before (A)
    for j, d in _closed_today(b):
        if not small[j] or int(b.start[j]) < T(9, 30):   # not the first three candles after the open (03:50; A: three)
            continue
        o, c, lo, hi = float(b.o[j]), float(b.c[j]), np.minimum(e9[j], piv), np.maximum(e9[j], piv)
        side = 1 if ((o < lo) & (c > hi)).any() else -1 if ((o > hi) & (c < lo)).any() else 0   # one candle through both the EMA and
        if side:                                       # a pivot (01:43, 02:46) with its body, not a wick (02:25): it opens on one
            cand[d] = (side, j)                        # side of both and closes on the other (A)
    ist = _ist_min(day)
    live, want, free = None, 0, -1
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries before 15:00 (A)
            break
        s = float(day.spot[i])
        if live is not None and np.isfinite(s):
            side, j = live
            lvl, stop = (float(b.h[j]), float(b.l[j])) if side > 0 else (float(b.l[j]), float(b.h[j]))   # stop: its low (02:01), a
            if side * (s - stop) < 0:                  # sell's its high (03:02); a print beyond it first ends the order (A)
                live = None
            elif side * (s - lvl) > 0:                 # its high breaks after the close (01:49, 01:55); the mirror sells (02:46)
                live, risk = None, side * (s - stop)
                i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # target 1:2, the first he names (02:01); else 15:14 (A)
                if _atm_leg(ctx_, picks, "SBO-01", day, i, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
                    continue
                if want or i_out is None or side * (float(day.spot[i_out]) - stop) > 0:
                    return                             # one trade a day, a second only after a stop-out (04:20, 08:37)
                want, free = -side, i_out              # and that one the other way, the reversal trade (05:44, 03:20, 07:43)
        if i in cand and i >= free and (not want or cand[i][0] == want):   # a newer signal replaces an unfilled one (A); after a
            live = cand[i]                             # stop-out, a candle closing from then on (07:11; A)


sbo01, sbo01_x = _place2("SBO-01")


# ── STB-01 Stock Burner: the 9 / 20 EMA pullback on the option's own premium chart, bought at its EMA 20, out at its high ───
META_STB01 = dict(sid="STB-01", name="9 / 20 EMA pullback on the ATM option's own 5-minute chart: EMA 9 over 20, close above EMA 20, ADX 20+; a "
                  "print back at EMA 20 buys it; out on a close below EMA 20 or at the day's premium high; 3 a day",
                  chan="Stock Burner", video="utpVjURS8Mo", tfs=(1,), limits="L3", origin="moved+completed")


class _stb01_Bars:
    """A premium chart's candles, as the indicators read them."""
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c


def _stb01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _stb01_chart(days, di, key):
    """The option's own 5-minute candles (A: no timeframe is named) from its one-minute mids, up to two earlier sessions of the
    same contract first (warm-up, A): today's mids m and their running high, and today's closed candles only: the snapshot each
    is known closed at (D), its close, its EMA 20 and whether it arms the setup."""
    sess, k = [di], di
    while len(sess) < 3 and O.previous_session(days, k) is not None and key in days[k - 1].q:
        k -= 1
        sess.insert(0, k)
    parts = []
    for s in sess:
        m = _mids(days[s], key)
        o, h, l, c, dec, start = _bars(days[s].t, m, 5)
        ok = start < T(15, 30)                  # the recorder's lone 15:30 snapshot is not a candle (A)
        parts.append((o[ok], h[ok], l[ok], c[ok], dec[ok] if s == di else np.full(int(ok.sum()), -2, np.int64)))
    o, h, l, c, D = (np.concatenate([p[n] for p in parts]) for n in range(5))
    if not len(c):
        return None
    e9, e20 = I.ema(c, 9), I.ema(c, 20)
    on = (e9 > e20) & (c > e20) & ~_sideways(_stb01_Bars(o, h, l, c))      # the 9 over the 20, riding the trend (19:49), the two
    q = D >= 0                                  # not narrow (18:16, 18:21; A: no measure, so ADX 14 at 20 or more)
    return dict(m=m, hi=np.fmax.accumulate(m), D=D[q], c=c[q], e20=e20[q], on=on[q])


def _stb01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, charts, used = _ist_min(day), {}, {}
    if _idx(day, T(9, 15)) < 0:                 # the day's premium high needs the day from its open (A)
        return
    trades, busy, last, sold = 0, -1, None, -1
    for i in range(len(day.t)):
        if int(ist[i]) < T(9, 20) or i <= busy:            # one position at a time (A)
            continue
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries from 09:20 to 15:00, at most 3 trades a day (A)
            break
        hits = []
        for cp in "CP":                         # this minute's ATM call and ATM put, each on its own chart (A; never OTM, 08:44)
            key = _key(day, _atm(day, i), cp)
            if key is None:
                continue
            if key not in charts:
                charts[key] = _stb01_chart(days, di, key)
            ch = charts[key]
            j = int(np.searchsorted(ch["D"], i, "right")) - 1 if ch else -1            # its last closed candle
            if j < 0 or not ch["on"][j] or ch["D"][j] < busy or used.get(key) == j or (key == last and i <= sold):
                continue                        # after an exit the setup must arm on a later candle (A)
            if np.isfinite(ch["m"][i]) and ch["m"][i] <= ch["e20"][j]:     # back at its 20 EMA, where his orders rest (17:08, 15:08)
                used[key] = j
                hits.append((key, ch))
        if len(hits) != 1:                      # both in one minute: neither (A)
            continue
        key, ch = hits[0]
        m, D = ch["m"], ch["D"]
        x, y, top = _stb01_next(ist, m, i), None, float(ch["hi"][i])       # out near the day's high (15:26): its highest mid so far (A)
        if x is not None:
            up = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and m[q] >= top), None)
            dn = next((int(D[q]) for q in range(len(D)) if D[q] >= x and ch["c"][q] < ch["e20"][q]), None)     # a close below the 20 (11:24)
            if dn is not None:
                dn = next((q for q in range(dn, len(m)) if np.isfinite(m[q])), None)
            y = min((q for q in (up, dn) if q is not None), default=None)  # neither: held to 15:14 (A)
        z = None if y is None else _stb01_next(ist, m, y)
        _leg(ctx_, picks, "STB-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.5, risk_frac=MIN_RISK_FRAC)
        trades += 1                             # sized on 10% of the premium: a stop on a close has no fixed distance (A)
        busy, last, sold = (len(day.t) if y is None else y), key, (len(day.t) if z is None else z)


stb01, stb01_x = _place2("STB-01")


# ── STC-01 Strategy Coders: a 5-minute close beyond the previous candle's Donchian (20) band on the EMA 200 side, 1 ATR stop ──
META_STC01 = dict(sid="STC-01", name="Donchian (20) breakout on the EMA 200 side, NIFTY 5 minutes: a close over the previous upper band "
                  "and the EMA buys the ATM call (mirror: put); stop 1 ATR (14), then a 1R trail; opposite signal reverses; out 14:45",
                  chan="Strategy Coders", video="jZ_tM7yCVME", tfs=(1,), limits="L3", origin="completed")

STC01_WARM = 200                        # at least 200 earlier 5-minute candles for the EMA 200 (A)
STC01_FROM, STC01_LAST, STC01_END = T(9, 25), T(14, 35), T(14, 45)   # signal candles closing 09:30 (his description) to 14:40; out at
                                        # "about 2:45" (02:49, 02:53; A: 14:45 sharp, over his description's 3:00)


def _stc01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # NIFTY's index chart (10:13); no timeframe is named: 5 minutes (A)
    if int((b.off < 0).sum()) < STC01_WARM:
        return
    upper, lower = _donchian(b, 20)                    # length 20 (01:07), read on the previous candle (02:12, 06:26-06:45): the
    ema, atr = I.ema(b.c, 200), I.atr(b, 14)           # 20 candles before this one; the EMA 200 filter (02:22); ATR 14 (09:10)
    sd = np.where((b.c > ema) & (b.c > upper), 1, np.where((b.c < ema) & (b.c < lower), -1, 0))   # long (02:29, 06:12-06:32),
    ist = _ist_min(day)                                # short (06:32-06:45): closes beyond both, a level and not a cross (A)
    late = np.flatnonzero(ist >= STC01_END)
    i_end = int(late[0]) if len(late) else None        # the first print from 14:45, once it is recorded
    bars = _closed_today(b)
    trades, busy, last, was = 0, -1, None, 0
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) > STC01_LAST or int(ist[d]) >= STC01_END or trades >= 3:   # 3 trades a day (A)
            break
        side = int(sd[j])
        if not side or int(b.start[j]) < STC01_FROM or d < busy or (d == busy and side == was):   # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        s_in, R = float(b.c[j]), float(atr[j])         # the stop: 1 x ATR (14) from the close (09:10, his description; 02:35, 07:09)
        if not R > 0:
            continue
        i_tr = _trail1r(day, b, bars, n, side, s_in, s_in - side * R, R)   # his tool's trailing is never shown: the plan's (A)
        i_op = next((dd for jj, dd in bars[n + 1:] if dd > d and int(sd[jj]) == -side), None)   # an opposite signal closes the
        i_out = min((x for x in (i_tr, i_op, i_end) if x is not None), default=None)   # trade (his description); no target (07:55)
        k = _atm_leg(ctx_, picks, "STC-01", day, d, side, i_out, R)   # he tests the index only (10:13): the weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last, was = (i_out if i_out is not None else len(day.t)), k, side


stc01, stc01_x = _place2("STC-01")


# ── SWS-02 Switch Stats: Stochastic oversold, then the RSI over 50, then a MACD cross up (5 minutes), stop the last swing, 1.5R ──
META_SWS02 = dict(sid="SWS-02", name="Stochastic, RSI and MACD in turn on NIFTY 5 minutes: Stochastic (14, 3, 3) under 20, RSI (14) up through "
                  "50, then a MACD cross up before it passes 80 buys the ATM call (mirror: put); stop the last swing, target 1.5R",
                  chan="Switch Stats", video="Pb5SQll8mqk", tfs=(1,), limits="L3", origin="moved+completed")

SWS02_WARM = 75                         # at least 75 earlier 5-minute candles (one session) for the indicators and the swings (A)


def _sws02_signals(b):
    """Per 5-minute candle: +1 where the buy sequence completes, -1 the sell one, 0 otherwise. It runs through the earlier
    sessions too (his markets never close; A); each oversold / overbought reading gives at most one signal (A)."""
    K, D = I.stochastic(b, 14, 3, 3)                   # the regular Stochastic, its K smoothing 3 (01:37; A: 14 and 3, bands 20 / 80)
    r = I.rsi(b.c, 14)                                 # TradingView's RSI (00:32; A: 14)
    ml, sg, _hist = I.macd(b.c, 12, 26, 9)             # the MACD and its signal line, no histogram (01:45, 02:03; A: 12, 26, 9)
    out = np.zeros(len(b.c), int)
    armed, broke = {1: False, -1: False}, {1: False, -1: False}
    for j in range(1, len(b.c)):
        low, high = K[j] < 20 and D[j] < 20, K[j] > 80 and D[j] > 80   # both lines beyond the band (02:48, 04:02)
        for side, start, void in ((1, low, high), (-1, high, low)):
            if void:                                   # the other extreme first: the signal is no longer valid (03:13-03:19, 04:34)
                armed[side] = broke[side] = False
            elif start:                                # step 1, oversold (02:44) / overbought (03:59); a later reading starts anew (A)
                armed[side], broke[side] = True, False
            elif armed[side]:
                if side * (r[j] - 50) > 0 and side * (r[j - 1] - 50) <= 0:
                    broke[side] = True                 # step 2, after it: the RSI breaks above (below) 50 (02:58, 04:14)
                if broke[side] and side * (ml[j] - sg[j]) > 0 and side * (ml[j - 1] - sg[j - 1]) <= 0:
                    out[j] = side                      # step 3: the MACD line crosses its signal line (03:03-03:08, 04:28), on that
                    armed[side] = broke[side] = False   # candle or a later one (A)
    return out


def _sws02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart (00:22), of NIFTY (A: moved); three earlier sessions (A)
    if int((b.off < 0).sum()) < SWS02_WARM:
        return
    sd = _sws02_signals(b)
    hv, lv = _fractals(b.h, b.l)                       # the recent swing (03:36, 04:47): 5-bar fractals confirmed by then (A)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        side = int(sd[j])
        if not side or d <= busy:                      # bought at that close (03:32, 04:41); one position at a time (A)
            continue
        s_in = float(b.c[j])
        stop = next((float(x) for x in (lv if side > 0 else hv)[j::-1] if side * (s_in - x) > 0), None)   # the latest swing low
        if stop is None:                               # below the entry (high above it, for a put); none on the chart: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        R = side * (s_in - stop)
        i_out = _spot_exit(day, d, side, stop, s_in + 1.5 * side * R)   # 1.5 times the risk (03:40, 04:50); else 15:14 (A)
        k = _atm_leg(ctx_, picks, "SWS-02", day, d, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sws02, sws02_x = _place2("SWS-02")


# ── TCH-05 Trading Chanakya: the leading DI above the ADX line, the ADX above its own 7-period average, on 60 minutes ──
META_TCH05 = dict(sid="TCH-05", name="ADX / DMI on NIFTY 60 minutes: +DI above -DI and the ADX, with the ADX above its 7-period SMA, buys the "
                  "ATM call (-DI on top: the put); stop the day's low (high) so far; out once the ADX closes under its SMA",
                  chan="Trading Chanakya", video="MDHA5UxqBss", tfs=(1,), limits="L3", origin="completed")

TCH05_WARM = 35                         # at least 35 earlier hourly candles (five sessions): the ADX average needs 33 (A)


def _tch05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 60, n_prev=6)                # NIFTY's one-hour chart (02:32), candles from 09:15; six earlier sessions (A)
    if int((b.off < 0).sum()) < TCH05_WARM:
        return
    adx, pdi, mdi = I.adx(b, 14)                       # the ADX / DMI lines (08:29), length 14 (A)
    ma = np.full(len(adx), np.nan)                     # a simple average of period 7 on the ADX line itself (09:46-10:04)
    f = int(np.argmax(np.isfinite(adx)))
    ma[f:] = I.sma(adx[f:], 7)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) > T(13, 15) or trades >= 3:   # the hourly closes from 10:15 to 14:15, 3 trades a day (A)
            break
        if d <= busy or not _fin(adx[j], ma[j], pdi[j], mdi[j]):   # one position at a time (A)
            continue
        # bullish: green (+DI) above red (-DI) and above the ADX line (11:53); bearish: red above both (12:10); either way the ADX
        # above its average (12:29, 15:16); read as the state at the hourly close, not only the crossing candle (A)
        side = 1 if pdi[j] > mdi[j] and pdi[j] > adx[j] else -1 if mdi[j] > pdi[j] and mdi[j] > adx[j] else 0
        if not side or not adx[j] > ma[j]:
            continue
        five = [q for q, _d in bars[max(0, n - 4):n + 1]]   # no stop is given: the low (high) of today's closed hourly candles,
        stop = float(min(b.l[q] for q in five) if side > 0 else max(b.h[q] for q in five))   # the last 5 at most (A)
        risk = side * (float(b.c[j]) - stop)
        if risk < 1.0:                                 # the stop less than a point away: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        outs = [_spot_exit(day, d, side, stop),        # the stop, or the ADX back under its average at an hourly close (14:01-14:08)
                _next_close(bars, n, lambda q: adx[q] < ma[q])]
        outs = [x for x in outs if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; he holds two or three days, the desk to 15:14 (A)
        k = _atm_leg(ctx_, picks, "TCH-05", day, d, side, i_out, risk)   # the strike nearest to NIFTY (05:14), weekly (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


tch05, tch05_x = _place2("TCH-05")


# ── TCM-02 Trader CA Mohit: the 5-minute EMA 9 / 21 side, a 1-minute RSI touch of 70 (30), then the first red (green) minute, 5R ─
META_TCM02 = dict(sid="TCM-02", name="EMA 9/21 + RSI (14) on NIFTY: 5-minute EMA 9 under EMA 21, a 1-minute RSI touch of 70, then the first red "
                  "minute with EMA 9 under 21 buys the ATM put (mirror: call); stop that minute's open, target 5R",
                  chan="Trader CA Mohit", video="_okXB-LApYY", tfs=(1,), limits="L3", origin="completed")

TCM02_HI, TCM02_LO = 70.0, 30.0         # the RSI's upper and lower limit (02:29)
TCM02_RR = 5.0                          # 1:5 "at least" (05:57), "keep 1:5" (08:39): a fixed 5R target (A)
TCM02_WARM1, TCM02_WARM5 = 100, 60      # at least this many earlier one-minute prints and 5-minute candles before the day (A)


def _tcm02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # the trend's chart is 5 minutes (02:43); three earlier sessions (A)
    past = [np.asarray(days[k].spot, float) for k in range(max(0, di - 2), di)]   # the entry's chart is 1 minute (02:43) on the
    past = np.concatenate(past) if past else np.zeros(0)                          # same symbol (03:26); two earlier sessions (A)
    past = past[np.isfinite(past)]
    n5, n1 = int((b.off < 0).sum()), len(past)
    if n5 < TCM02_WARM5 or n1 < TCM02_WARM1:
        return
    p = np.asarray(day.spot, float)
    at = np.flatnonzero(np.isfinite(p))                # each recorded print is a 1-minute candle's close, its open the print
    x = np.r_[past, p[at]]                             # before it (A); x[n1 + n] is today's print n
    g5 = I.ema(b.c, 9) - I.ema(b.c, 21)                # EMA 9 and EMA 21 (01:43) on both charts
    g1, r = I.ema(x, 9) - I.ema(x, 21), I.rsi(x, 14)   # RSI 14 (01:50) on 1 minute
    ist, five = _ist_min(day), _closed_today(b)
    side = 1 if g5[n5 - 1] > 0 else -1                 # 9 under 21: sell (04:04, 04:15), 9 over 21: buy (07:26)
    q, armed, trades, busy, last = 0, False, 0, -1, None
    for n, i in enumerate(int(v) for v in at):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries 09:16 to 15:00, 3 trades a day (A)
            break
        line = False
        while q < len(five) and five[q][1] <= i:       # only 5-minute candles closed at this print
            now = 1 if g5[five[q][0]] > 0 else -1
            q += 1
            if now != side:                            # a 5-minute cross: his line (04:20, 07:39), only what comes after it
                side, armed, line = now, False, True   # counts (06:35); the other side's setup is void (A)
        k = n1 + n
        s, opened = float(x[k]), float(x[k - 1])
        if armed and n and side * (s - opened) > 0 and side * float(g1[k]) > 0:   # the first red candle with 9 under 21 on
            armed = False                              # 1 minute too (05:09), the buy's first green one with 9 over 21 (08:20,
            if i <= busy:                              # 08:31); used up, also when a trade is open (A)
                continue
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            risk = side * (s - opened)                 # a small stop on that very candle (05:57, 06:51, 08:31): its open, as a
            i_out = _spot_exit(day, i, side, opened, s + side * TCM02_RR * risk)   # 1-minute candle has no wick here (A); else
            key = _atm_leg(ctx_, picks, "TCM-02", day, i, side, i_out, risk)       # the desk's 15:14 close; ATM weekly (A)
            if key is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), key
        elif not line and (r[k] <= TCM02_LO if side > 0 else r[k] >= TCM02_HI):   # the sell waits for RSI at 70 or over (04:46),
            armed = True                               # the buy for 30 or under (08:04): today's touch, after the line (A)


tcm02, tcm02_x = _place2("TCM-02")


# ── TGS-01 Telugu Trader Shyam: each option's own 9:15-9:30 premium high plus a buffer, a call and a put set out of the money ─
META_TGS01 = dict(sid="TGS-01", name="Option opening range: at 9:30 the call about 90 points above NIFTY and the put 90 below; the first print 5 "
                  "points over an option's own 9:15-9:30 high buys it; stop 25, target 50 premium points; 3 a day",
                  chan="Telugu Trader Shyam", video="yO2Ca7O5lVc", tfs=(1,), limits="L3", origin="completed")

TGS01_OUT = 90.0                                # strikes 200 Bank Nifty points from spot (01:37, 01:43) x 0.45 for NIFTY (A)
TGS01_BUF = 5.0                                 # "at least 10 and 15 points" over the high (02:52; 206 -> 216, 03:04): 10 x 0.45, rounded (A)
TGS01_STOP, TGS01_TGT = 25.0, 50.0              # NIFTY's stop of 25 points (09:58, 10:08); 1:2 (06:16), so 50 (A)


def _tgs01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _tgs01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, i0 = _ist_min(day), _idx(day, T(9, 30))           # set up at about 9:30 (01:09), from that print's NIFTY (A)
    if int(ist[0]) != T(9, 15) or i0 < 0 or not np.isfinite(float(day.spot[i0])):      # the first candle needs its 09:15 print (A)
        return
    legs = []
    for cp, away in (("C", TGS01_OUT), ("P", -TGS01_OUT)):                 # a call above and a put below spot (01:37, 01:43)
        key = _key(day, round((float(day.spot[i0]) + away) / OPT_STEP) * OPT_STEP, cp)     # this week's expiry (A)
        if key is None:
            continue
        m = _mids(day, key)
        rng = m[(ist < T(9, 30)) & np.isfinite(m)]         # that option's own first 15-minute candle, 9:15 to 9:30 (01:15, 02:28)
        if len(rng):
            legs.append(dict(key=key, m=m, at=float(rng.max()) + TGS01_BUF, on=True))
    trades, busy, last, sold = 0, -1, None, -1
    for i in range(i0, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # triggers from 09:30 to 15:00, at most 3 trades a day (A)
            break
        if i <= busy:                           # the first order filled, the other one is off (09:21): one position at a time
            continue
        hit = None
        for L in legs:
            s = float(L["m"][i])
            if np.isfinite(s) and s < L["at"]:
                L["on"] = True                  # below its trigger again since the last exit: the next rise through it counts (A)
            elif np.isfinite(s) and L["on"] and hit is None and not (L["key"] == last and i <= sold):
                hit = L                         # a mid at or above high + 5 (03:04); both in one minute: the call (A)
        if hit is None:
            continue
        m, s = hit["m"], float(hit["m"][i])
        x, y = _tgs01_next(ist, m, i), None
        if x is not None:
            E = float(ask(day, hit["key"], x))             # the price paid: the next recorded minute's ask
            y = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and (m[q] <= E - TGS01_STOP or m[q] >= E + TGS01_TGT)), None)
        z = None if y is None else _tgs01_next(ist, m, y)
        _leg(ctx_, picks, "TGS-01", day, hit["key"], day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(TGS01_STOP / s, MIN_RISK_FRAC), 1.0))       # neither reached: held to 15:14 (A)
        trades += 1
        busy, last, sold = (len(day.t) if y is None else y), hit["key"], (len(day.t) if z is None else z)
        if y is not None:
            for L in legs:
                L["on"] = bool(np.isfinite(L["m"][y]) and L["m"][y] < L["at"])


tgs01, tgs01_x = _place2("TGS-01")


# ── TMS-01 TamilStock: square numbers on each option's own premium, set from its previous day's close or high ─────────────
META_TMS01 = dict(sid="TMS-01", name="Square-number premium breakout: one option below its previous close, the other's 5-minute close above the "
                  "square nearest its own previous close (or high) buys it; stop 1 square down, target 2 up; 1 a day",
                  chan="TamilStock", video="MAtM4xqLzS4", tfs=(1,), limits="L3", origin="completed")

TMS01_FAR = 30.0                                # a previous close-to-high travel of 30 points or more: profit booking (02:12, 02:17)


def _tms01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _tms01_root(v):
    """k, the whole number whose square is nearest v (03:29); a tie goes to the lower square (A)."""
    k = int(np.floor(np.sqrt(v)))
    return k if v - k * k <= (k + 1) ** 2 - v else k + 1


def _tms01_ctx(ctx_, picks, days, di):
    day, prev, hlc = days[di], O.previous_session(days, di), _prev_hlc(days, di)
    if hlc is None:                             # no full session recorded just before: no levels, no trade (A)
        return
    ist, K, pair = _ist_min(day), round(hlc[2] / OPT_STEP) * OPT_STEP, {}  # the strike nearest NIFTY's previous close, set before the open (A)
    for cp in "CP":                             # its call and its put, this week's expiry (A)
        key = _key(day, K, cp)
        pm = _mids(prev, key) if key is not None and key in prev.q else np.zeros(0)
        pm = pm[np.isfinite(pm)]
        if not len(pm):
            return
        pc, ph, m = float(pm[-1]), float(pm.max()), _mids(day, key)        # that option's previous-day close and high, as mids (A)
        o, h, l, c, dec, start = _bars(day.t, m, 5)        # its own 5-minute candles (A: no timeframe is named)
        pair[cp] = dict(key=key, m=m, pc=pc, c={int(d): float(x) for d, x in zip(dec, c) if d >= 0},
                        k=_tms01_root(pc if ph - pc >= TMS01_FAR else ph))         # far: the close's square; near (panic): the high's (06:14)
    for i in sorted(set(pair["C"]["c"]) | set(pair["P"]["c"])):
        if int(ist[i]) >= B2_LAST_ENTRY:        # 5-minute closes from 09:20 to 15:00 (A)
            return
        hits = []
        for me, opp in (("C", "P"), ("P", "C")):           # whichever side it goes (07:39)
            a, b = pair[me], pair[opp]
            seen = b["m"][:i + 1][np.isfinite(b["m"][:i + 1])]
            if i in a["c"] and a["k"] >= 3 and len(seen) and seen[-1] < b["pc"] and a["k"] ** 2 < a["c"][i] < (a["k"] + 2) ** 2:
                hits.append(a)                  # the other one below its close (01:15, 01:26), this one above its square (03:31),
        if len(hits) != 1:                      # not yet at its target (A); both at one close: neither (A)
            continue
        a = hits[0]
        m, s, stop, tgt = a["m"], a["c"][i], float((a["k"] - 1) ** 2), float((a["k"] + 2) ** 2)    # 49: stop 36 (15:32), target 81 (15:50)
        x, y = _tms01_next(ist, m, i), None
        if x is not None:                       # both are tested on every minute's mid (A)
            y = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and (m[q] <= stop or m[q] >= tgt)), None)
        _leg(ctx_, picks, "TMS-01", day, a["key"], day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max((s - stop) / s, MIN_RISK_FRAC), 0.95))      # neither reached: held to 15:14 (A)
        return                                  # one trade a day (16:25)


tms01, tms01_x = _place2("TMS-01")


# ── TNT-01 Trading Notes: the opening 15-minute "manipulation" box, a push out of it, then a 5-minute engulfing back to its far side ──
META_TNT01 = dict(sid="TNT-01", name="9:15-9:30 box of 25% of the daily ATR or more: a big red 5-minute close under a red box, then a print at a red candle's "
                  "high buys the ATM call (mirror: put) by 10:45; stop the low, target the box top",
                  chan="Trading Notes", video="NMUd0oX_7Pg", tfs=(1,), limits="L3", origin="moved+completed")

TNT01_SHARE, TNT01_ATR = 0.25, 6        # the box against the daily ATR: 25%, his own threshold (10:32; "20 to 25% or more", 05:04);
TNT01_END = T(10, 45)                   # the ATR over six sessions, not 14 days (A); 90 minutes from the open (06:09, 11:06)


def _tnt01_atr(days, di):
    """The daily ATR (04:41) the desk can build: the mean true range of the six stored sessions before day di, each from its
    recorded prints (the last one is the 15:30 close), the oldest as its high less its low; None if fewer are stored (A)."""
    if di < TNT01_ATR:
        return None
    tr, pc = [], None
    for p in days[di - TNT01_ATR:di]:
        x = np.asarray(p.spot, float)
        x = x[np.isfinite(x)]
        if not len(x):
            return None
        hi, lo = float(x.max()), float(x.min())
        tr.append(hi - lo if pc is None else max(hi, pc) - min(lo, pc))
        pc = float(x[-1])
    return float(np.mean(tr))


def _tnt01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, atr, box = _ist_min(day), _tnt01_atr(days, di), _orb(day, 15)   # the box: the first 15-minute candle, 9:15-9:30 IST (A:
    if atr is None or box is None or int(ist[0]) != T(9, 15):            # moved from New York's 9:30), once it has closed (01:29)
        return
    BH, BL, _d0 = box
    o15, c15 = _ibars(day, 15)[0], _ibars(day, 15)[3]
    side = 1 if c15[0] < o15[0] else -1 if c15[0] > o15[0] else 0        # a red box: only a buy below it (11:06); a green one: the
    if not side or BH - BL < TNT01_SHARE * atr:        # mirror (07:37); under 25% of the ATR it is no manipulation candle (05:04)
        return
    near, far = (BL, BH) if side > 0 else (BH, BL)
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (05:42)
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    big = np.zeros(len(b.c), bool)
    big[q] = _big(b.o[q], b.h[q], b.l[q], b.c[q])
    pushed, trades, busy, last = False, 0, -1, None
    for j, d in _closed_today(b):
        st, o, c = int(b.start[j]), float(b.o[j]), float(b.c[j])
        if st + 5 >= TNT01_END or trades >= 3:         # the next candle would start after the 90 minutes; 3 trades a day (A)
            break
        if st < T(9, 30) or side * (c - o) >= 0:       # only candles after the box that go the box's way: red under a red box
            continue
        if big[j] and side * (c - near) < 0:           # "a clear directional push" (11:17): "a big red candle" breaks the range
            pushed = True                              # (11:29): the set's big candle, closing out of the box (A)
        lvl = float(b.h[j]) if side > 0 else float(b.l[j])
        if not pushed or side * (lvl - near) >= 0 or d <= busy:   # this candle wholly outside the box (11:17; A: its high too);
            continue                                   # one position at a time, a new candle after each exit (A)
        seen, i_in = [c], None                         # his order waits at the red candle's high (07:22, 11:40): for the next
        for i in range(d, len(day.t)):                 # 5-minute candle only, the one that would engulf it (A)
            t, s = int(ist[i]), float(day.spot[i])
            if t >= min(st + 10, TNT01_END):
                break
            if t < st + 5 or not np.isfinite(s):
                continue
            seen.append(s)
            if side * (s - lvl) >= 0:                  # "if price pushes up to that level, I'm in, and it confirms the engulfing"
                i_in = i                               # (11:44)
                break
        if i_in is None or side * (far - seen[-1]) <= 0:   # no print there, or it is already at the target: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop = min(seen) if side > 0 else max(seen)    # the engulfing candle's low (07:30): its lowest print so far, the red
        i_out = _first(day, i_in, len(day.t) - 1,      # candle's close included (A); out on a print below it (11:52) or at the
                       lambda s: side * (s - stop) < 0 or side * (s - far) >= 0)   # box's top (08:20, 11:52); else 15:14 (A)
        k = _atm_leg(ctx_, picks, "TNT-01", day, i_in, side, i_out, side * (seen[-1] - stop))   # the weekly ATM call / put (A)
        if k is not None:
            trades, last, busy = trades + 1, k, (i_out if i_out is not None else len(day.t))


tnt01, tnt01_x = _place2("TNT-01")


# ── TSC-01 Telugu Stock Channel: a narrow 5-minute candle as the opening range, its break, a retest, a close beyond (his method 2) ─
META_TSC01 = dict(sid="TSC-01", name="Narrow 5-minute opening range on NIFTY: first candle from 9:25 under 25 points and under the first two; "
                  "after its break and a retest, a green close above it buys the ATM call (mirror: put); stop the retest, 2R",
                  chan="Telugu Stock Channel", video="NCtuhOhyYc8", tfs=(1,), limits="L3", origin="completed")

TSC01_MAX = 25.0                        # the opening-range candle is under 25 points (07:04)


def _tsc01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # 5-minute candles (04:35)
    ist = _ist_min(day)
    if int(ist[0]) != T(9, 15) or [int(x) for x in start[:2]] != [T(9, 15), T(9, 20)]:
        return
    size = h - l                                       # the first two candles measured (06:02; A: high less low)
    small = min(TSC01_MAX, float(size[:2].min()))      # under 25 points and under the smaller of the two (07:28, 09:25)
    q = next((j for j in range(2, len(c)) if int(dec[j]) >= 0 and size[j] < small), None)
    if q is None:                                      # never on the first two candles (05:52): the first later one that small is
        return                                         # the opening range (06:10)
    H, L = float(h[q]), float(l[q])
    side, broke, rt, trades, ended = 0, False, None, 0, -1
    for j in range(q + 1, len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes to 15:00, 3 trades a day (A)
            break
        at = 1 if c[j] > H else -1 if c[j] < L else 0
        if at and side and at != side:                 # closed beyond both ends: the range is not respected, no new trade that
            break                                      # day (12:47; A: this measure of it)
        side = at or side
        go = bool(at) and side * (c[j] - o[j]) > 0     # a green close above the range, or a red one below it (14:07)
        if not broke:
            broke = go                                 # the break: not entered at once (10:51)
            continue
        if int(start[j]) <= ended:                     # one position at a time; after an exit a new retest by a candle that
            continue                                   # opens later (A)
        if rt is None:
            if side * (float(l[j]) - H if side > 0 else float(h[j]) - L) > 0:
                continue
            rt = j                                     # back at the range's edge or a little inside (11:09; A: a low at or under
        if not go:                                     # its high; for the put a high at or over its low)
            continue
        stop = float(l[rt:j + 1].min()) if side > 0 else float(h[rt:j + 1].max())   # the retest's lowest point (11:19)
        s_in = float(c[j])                             # the green close after it (11:09), the candle of the retest included (A)
        risk = side * (s_in - stop)
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # no target given: 1:2 (A); else the desk's 15:14 (A)
        if _atm_leg(ctx_, picks, "TSC-01", day, d, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        trades += 1
        rt, ended = None, (int(ist[i_out]) if i_out is not None else T(15, 30))


tsc01, tsc01_x = _place2("TSC-01")


# ── TST-03 The smart trader: the EMA 5 / 20 up-crossover on the option's own premium chart, the signal candle's high broken ──
META_TST03 = dict(sid="TST-03", name="EMA 5 / 20 cross on the ATM option's own 5-minute chart: the first candle closing above both, its high "
                  "broken, buys it (NIFTY on its side of EMA 50); stop its or the prior low; out on the reverse cross",
                  chan="The smart trader", video="egX-tKFLTOE", tfs=(1,), limits="L3", origin="moved+completed")


def _tst03_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _tst03_chart(days, di, key):
    """The strike's own premium chart (02:10): 5-minute candles (A) from its one-minute mids, up to two earlier sessions of the
    same contract first (A), with EMA 5 and EMA 20 (04:25). D: the snapshot a candle of today is known closed at (-2: earlier)."""
    sess, k = [di], di
    while len(sess) < 3 and O.previous_session(days, k) is not None and key in days[k - 1].q:
        k -= 1
        sess.insert(0, k)
    parts = []
    for s in sess:
        m = _mids(days[s], key)
        o, h, l, c, dec, start = _bars(days[s].t, m, 5)
        ok = start < T(15, 30)                  # the recorder's lone 15:30 snapshot is not a candle (A)
        parts.append((o[ok], h[ok], l[ok], c[ok], dec[ok] if s == di else np.full(int(ok.sum()), -2, np.int64)))
    o, h, l, c, D = (np.concatenate([p[n] for p in parts]) for n in range(5))
    if not len(c):
        return None
    return dict(m=m, h=h, l=l, c=c, D=D, e5=I.ema(c, 5), e20=I.ema(c, 20), big=_big(o, h, l, c),
                at={int(x): j for j, x in enumerate(D) if int(x) >= 0})


def _tst03_signal(ch, j):
    """Candle j is the first one closing above both averages since EMA 5 crossed above EMA 20 (02:41, 05:38) today."""
    up = ch["e5"] > ch["e20"]
    if j + 1 < 20 or not up[j]:                 # at least 20 candles (A)
        return False
    r = j
    while r > 0 and up[r - 1]:
        r -= 1                                  # the crossover candle
    over = ch["c"][r:j + 1] > np.maximum(ch["e5"], ch["e20"])[r:j + 1]
    return r > 0 and int(ch["D"][r]) >= 0 and bool(over[-1]) and not over[:-1].any()


def _tst03_exit(ch, x, stop):
    """The first mid at or under the stop, or under the low of the first candle closing below both averages once EMA 5 is back
    under EMA 20 (13:21, 14:07; a close with EMA 5 over EMA 20 cancels that candle, A); None: held to 15:14 (A)."""
    m, low = ch["m"], None
    for y in range(x, len(m)):
        if np.isfinite(m[y]) and (m[y] <= stop or (low is not None and m[y] < low)):
            return y
        j = ch["at"].get(y)
        if j is None:
            continue
        e5, e20 = ch["e5"][j], ch["e20"][j]
        if e5 > e20:
            low = None
        elif low is None and e5 < e20 and ch["c"][j] < e5:
            low = float(ch["l"][j])
    return None


def _tst03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)
    side = dict(zip((d for _j, d in _closed_today(b)), _trend50(b.c)[b.off == 0]))     # NIFTY's side of its EMA 50 at each 5-minute
    ist, charts, wait = _ist_min(day), {}, {}   # close: his "view" from the spot chart (02:30; A: the plan's trend default)
    trades, busy, last, sold = 0, -1, None, -1
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, at most 3 trades a day (A)
            break
        for cp in "CP":                         # the marked high breaks (05:45, 05:55): the first mid above it buys that option
            w = wait.get(cp)
            if w is None or not np.isfinite(w["ch"]["m"][i]) or not w["ch"]["m"][i] > w["ch"]["h"][w["j"]]:
                continue
            del wait[cp]                        # broken while another trade is open: used up (A)
            if i <= busy or (w["key"] == last and i <= sold):
                continue
            ch, j, s = w["ch"], w["j"], float(w["ch"]["m"][i])
            q = max(n for v, n in ch["at"].items() if v < i)                # the last candle closed before this minute
            if q == j:                          # broken in the very next candle: its own low if it is big (06:31, 06:53), else the low
                stop = float(ch["l"][j] if ch["big"][j] else ch["l"][j - 1])                    # of the candle before it (06:37, 07:08)
            else:                               # a late break: the low of the candle before the breaking one (10:13)
                stop = float(ch["l"][q])
            if not stop < s:
                continue
            x = _tst03_next(ist, ch["m"], i)
            y = None if x is None else _tst03_exit(ch, x, stop)
            z = None if y is None else _tst03_next(ist, ch["m"], y)
            _leg(ctx_, picks, "TST-03", day, w["key"], day.t[i], None if y is None else day.t[y], frac=0.95,
                 risk_frac=min(max((s - stop) / s, MIN_RISK_FRAC), 0.95))
            trades += 1
            busy, last, sold = (len(day.t) if y is None else y), w["key"], (len(day.t) if z is None else z)
        if i not in side:                       # not a 5-minute close
            continue
        for cp, want in (("C", 1), ("P", -1)):  # a rising market on the call's chart, a falling one on the put's (14:16)
            w = wait.get(cp)
            if w is not None:                   # the contract stays locked until its high breaks or the crossover is over (A)
                j = w["ch"]["at"].get(i)
                if j is None or not w["ch"]["e5"][j] < w["ch"]["e20"][j]:
                    continue
                del wait[cp]
            key = _key(day, _atm(day, i), cp)   # this close's ATM call / put, this week's expiry (A)
            if key is None or side[i] != want:
                continue
            if key not in charts:
                charts[key] = _tst03_chart(days, di, key)
            ch = charts[key]
            j = ch["at"].get(i) if ch else None
            if j is not None and _tst03_signal(ch, j):     # up-crossovers only, as a buyer (08:02)
                wait[cp] = dict(key=key, ch=ch, j=j)


tst03, tst03_x = _place2("TST-03")


# ── TTP-01 Train to Trade with Pinak: 15-minute Heikin Ashi - an indecision candle, a clean strong one, its close then crossed ──
META_TTP01 = dict(sid="TTP-01", name="15-minute Heikin Ashi: a doji, a flat-bottom green candle, then the next one over its close buys the ATM call "
                  "(flat-top red: the put); stop its low (high), 1R trail; out on the other colour or a doji",
                  chan="Train to Trade T2T with Pinak", video="oiQ4hcDbiOA", tfs=(1,), limits="L3", origin="completed")

TTP01_EPS = 0.05                        # "no shadow" = none over 0.05 point (A)
TTP01_WARM = 25                         # at least one earlier session of 15-minute candles, for the Heikin Ashi open (A)


def _ttp01_bars(days, di):
    """NIFTY's 15-minute candles of the six sessions before day di and of today (_series), each earlier session's 15:30 print
    joined to its 15:15 candle as that candle's close: the recorder's print stands still from 15:15 until then (A)."""
    b = _series(days, di, 15, n_prev=6)
    o, h, l, c, keep = b.o, b.h.copy(), b.l.copy(), b.c.copy(), np.ones(len(b.c), bool)
    for j in np.flatnonzero((b.off < 0) & (b.start == T(15, 30))):
        if j and b.off[j - 1] == b.off[j] and b.start[j - 1] == T(15, 15):
            h[j - 1], l[j - 1], c[j - 1], keep[j] = max(h[j - 1], h[j]), min(l[j - 1], l[j]), c[j], False
    return type(b)(o=o[keep], h=h[keep], l=l[keep], c=c[keep], dec=b.dec[keep], start=b.start[keep], off=b.off[keep])


def _ttp01_ctx(ctx_, picks, days, di):
    day, ist = days[di], _ist_min(days[di])
    b = _ttp01_bars(days, di)
    if int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < TTP01_WARM:   # a day whose first print is not at 09:15 is not
        return                                         # traded (A)
    ho, hh, hl, hc = I.ha_ohlc(b)                      # the 15-minute Heikin Ashi chart (00:22, 06:29)
    up, dn = hh - np.maximum(ho, hc), np.minimum(ho, hc) - hl   # each candle's shadows
    doji = (up > TTP01_EPS) & (dn > TTP01_EPS) & (np.abs(hc - ho) <= 0.10 * (hh - hl))   # indecision: a doji (02:50) with a shadow
    ref = np.where((hc > ho) & (dn <= TTP01_EPS), 1,   # above and below (12:35; A: body at most 10% of the range); the strong
                   np.where((hc < ho) & (up <= TTP01_EPS), -1, 0))   # candles: green, no lower shadow (03:20-03:34); red, no upper
    bars = _closed_today(b)                            # one (03:42, 05:39)
    armed, trades = False, 0
    for n, (j, d) in enumerate(bars):
        if trades >= 3:                                # at most 3 trades a day (A)
            break
        if doji[j]:                                    # first an indecision candle (02:41, 06:52), of today; each trade needs one
            armed = True                               # that closed after the entry before it, so no two trades overlap (A)
            continue
        side, st = int(ref[j]), int(b.start[j])
        if not armed or not side:                      # a candle with that shadow is passed over, he waits for a proper one
            continue                                   # (07:00, 07:07)
        seen, i_in, lvl = [], None, float(hc[j])       # the next candle (A: only that one) while it forms: its Heikin Ashi close
        for i in range(d, len(day.t)):                 # so far = (first + highest + lowest + latest print) / 4, known at each print
            t, s = int(ist[i]), float(day.spot[i])
            if t >= min(st + 30, B2_LAST_ENTRY):       # no entry from 15:00 (A)
                break
            if t < st + 15 or not np.isfinite(s):
                continue
            seen.append(s)
            if side * ((seen[0] + max(seen) + min(seen) + s) / 4.0 - lvl) > 0:   # it crosses the strong candle's close: in (07:46,
                i_in = i                               # 10:39, 12:56)
                break
        if i_in is None:                               # no cross: that candle is dropped, the next one is judged itself (A)
            continue
        stop = float(hl[j]) if side > 0 else float(hh[j])   # under the strong candle (04:33), over it for the put (09:52)
        R = side * (seen[-1] - stop)
        ends = [x for k, x in bars[n + 1:] if doji[k] or side * (hc[k] - ho[k]) < 0]   # held until an indecision candle or one of
        if not R > 0 or (ends and ends[0] <= i_in):    # the other colour has formed (04:47, 11:28), the entry candle included;
            continue                                   # already at the stop, or that candle ends so at this print: no trade (A)
        i_tr = _trail1r(day, b, [(j, i_in)] + [x for x in bars if x[1] > i_in], 0, side, seen[-1], stop, R)   # the stop, trailed as
        outs = [x for x in (i_tr, ends[0] if ends else None) if x is not None]   # profit comes (04:41; A: the set's 1R trail on
        k = _atm_leg(ctx_, picks, "TTP-01", day, i_in, side, min(outs) if outs else None, R)   # NIFTY's real closes); else 15:14;
        if k is not None:                              # the current weekly ATM call / put (A)
            trades, armed = trades + 1, False


ttp01, ttp01_x = _place2("TTP-01")


# ── TTS-01 Trading Techstreet: the big 15-minute bar that ends a pause of small candles at a level, half booked at 1:2 ──
META_TTS01 = dict(sid="TTS-01", name="Big bar on NIFTY 15 minutes: 4 or more small candles at the previous day's or the 9:15-9:30 high or low, "
                  "then a big candle closing out of them buys the ATM call (put); stop its other end, half off at 2R, rest at cost",
                  chan="Trading Techstreet", video="BrRa2-wE1PM", tfs=(1,), limits="L3", origin="moved+completed")

TTS01_MIN = 4                           # "I need four minimum" in his worked example (13:36; three to four at 10:48, four to five at 11:22)


def _tts01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev, rng = _prev_hlc(days, di), _orb(day, 15)     # never without support / resistance (14:30): the previous day's high and
    if prev is None or rng is None:                    # low and the 09:15-09:30 range's (A: the set's levels for lines drawn by
        return                                         # eye); a day that lacks one of the two sets is not traded (A)
    levels = (prev[0], prev[1], rng[0], rng[1])
    b = _series(days, di, 15, n_prev=2)                # only the 15-minute chart (10:36), of NIFTY (A: moved from crypto)
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    small, big = np.zeros(len(b.c), bool), np.zeros(len(b.c), bool)
    small[q], big[q] = _small(b.o[q], b.c[q]), _big(b.o[q], b.h[q], b.l[q], b.c[q])   # no measures given (A: the set's defaults)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes to 15:00, 3 trades a day (A)
            break
        if not big[j] or d <= busy:                    # the next candle after the pause is the big one (11:28); one position at a
            continue                                   # time (A)
        m = j                                          # the pause: every small candle in a row right before it (10:42), from the
        while m > 0 and b.off[m - 1] == 0 and small[m - 1] and T(9, 30) <= int(b.start[m - 1]) == int(b.start[m]) - 15:   # 09:30
            m -= 1                                     # candle on (A)
        if j - m < TTS01_MIN:
            continue
        hi, lo = float(b.h[m:j].max()), float(b.l[m:j].min())
        if not any(lo <= x <= hi for x in levels):     # the pause sits at a level (14:30; A: one of the four inside its range)
            continue
        o, c = float(b.o[j]), float(b.c[j])
        side = 1 if c > max(o, hi) else -1 if c < min(o, lo) else 0   # a green bar out of the top, a red one out of the bottom (11:08,
        if not side:                                   # 11:28), bought at its close (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the stop under the big bar (15:42), over a red one (14:59; A: at its end)
        R = side * (c - stop)
        if not R > 0:
            continue
        tgt = c + 2 * side * R                         # "a good target" (15:06): 1:2 (A)
        i_out, i_half = _spot_exit(day, d, side, stop, tgt), None
        if i_out is not None and side * (float(day.spot[i_out]) - tgt) >= 0:   # part booked there, the rest's stop to cost (15:25):
            i_half = i_out                             # he books 70-80%, the desk's engine can only book half (A); NIFTY back at the
            i_out = _spot_exit(day, i_half, side, c)   # entry close, or the option at its cost, ends the rest; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "TTS-01", day, d, side, i_out, R, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tts01, tts01_x = _place2("TTS-01")


# ── ZEB-01 Zebu: pivot + EMA 20 at the 9:35 and 9:40 closes, stop the signal candle, target the next pivot level, out at 9:45 ─
META_ZEB01 = dict(sid="ZEB-01", name="Pivot + EMA 20 on NIFTY 5 minutes: a 9:35 or 9:40 close above the floor pivot and EMA 20 (under R2) buys "
                  "the ATM call (mirror: put); stop the candle's low, target the next pivot level, out at 9:45",
                  chan="Zebu", video="b_mEcAjFTtg", tfs=(1,), limits="L3", origin="completed")

ZEB01_WARM = 60                         # at least 60 earlier 5-minute candles under the EMA 20 (A)


def _zeb01_ctx(ctx_, picks, days, di):
    day = days[di]
    pv = _pivot_levels(days, di)                       # (yesterday's high + low + close) / 3, with R1-R3 and S1-S3 (05:53)
    b = _series(days, di, 5, n_prev=3)                 # 5-minute candles (A)
    ist = _ist_min(day)
    if pv is None or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < ZEB01_WARM:
        return
    e20 = I.ema(b.c, 20)                               # the 20 EMA (11:41); his VWAP check (12:13) is dropped: NIFTY has no
    late = np.flatnonzero(ist >= T(9, 44))             # volume, and his "only formula" is the pivot and the 20 EMA (12:48; A)
    i_t = int(late[0]) if len(late) else None          # the trade finished by 9:45 (18:19): decided at the 9:44 print, the 9:45
    busy, last = -1, None                              # close, so that the sale fills at 9:45 (A)
    for j, d in _closed_today(b):
        if int(b.start[j]) > T(9, 35) or (i_t is not None and d >= i_t):
            break
        if int(b.start[j]) < T(9, 30) or d <= busy:    # out until 9:30 (15:50), entries after it (18:13): the candles that open at
            continue                                   # 9:30 and 9:35, at their closes (A); one position at a time (A)
        x, e = float(b.c[j]), float(e20[j])
        side = 1 if pv["P"] < x < pv["R2"] and x > e else -1 if pv["S2"] < x < pv["P"] and x < e else 0
        if not side:                                   # above the pivot only calls (07:42), above the 20 EMA the call (11:41),
            continue                                   # below both the put (11:44, 12:26); no buying at R2 (06:53; A: the put at S2)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # no stop given: the signal candle's other end (A)
        risk = side * (x - stop)
        if risk < 1.0:                                 # a stop under 1 point away: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        lv = (pv["R1"], pv["R2"]) if side > 0 else (pv["S1"], pv["S2"])
        tgt = next(v for v in lv if side * (v - x) > 0)   # wait at the next level (12:57): the first one beyond the close (A)
        outs = [z for z in (_spot_exit(day, d, side, stop, tgt), i_t) if z is not None]
        i_out = min(outs) if outs else None
        k = _atm_leg(ctx_, picks, "ZEB-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        busy, last = (i_out if i_out is not None else len(day.t)), k


zeb01, zeb01_x = _place2("ZEB-01")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "ANG-05": _ang05_ctx,
    "AZT-01": _azt01_ctx,
    "BBT-01": _bbt01_ctx,
    "CSP-03": _csp03_ctx,
    "CSP-04": _csp04_ctx,
    "DHN-03": _dhn03_ctx,
    "DHN-04": _dhn04_ctx,
    "DTS-01": _dts01_ctx,
    "HTI-01": _hti01_ctx,
    "JBD-01": _jbd01_ctx,
    "KKH-01": _kkh01_ctx,
    "KRA-01": _kra01_ctx,
    "MWM-05": _mwm05_ctx,
    "MYT-01": _myt01_ctx,
    "OMJ-01": _omj01_ctx,
    "OP2-03": _op203_ctx,
    "P2D-02": _p2d02_ctx,
    "PHN-06": _phn06_ctx,
    "PHN-07": _phn07_ctx,
    "PHN-09": _phn09_ctx,
    "PRB-09": _prb09_ctx,
    "PVC-02": _pvc02_ctx,
    "ROS-03": _ros03_ctx,
    "ROS-04": _ros04_ctx,
    "SAH-02": _sah02_ctx,
    "SAM-01": _sam01_ctx,
    "SBO-01": _sbo01_ctx,
    "STB-01": _stb01_ctx,
    "STC-01": _stc01_ctx,
    "SWS-02": _sws02_ctx,
    "TCH-05": _tch05_ctx,
    "TCM-02": _tcm02_ctx,
    "TGS-01": _tgs01_ctx,
    "TMS-01": _tms01_ctx,
    "TNT-01": _tnt01_ctx,
    "TSC-01": _tsc01_ctx,
    "TST-03": _tst03_ctx,
    "TTP-01": _ttp01_ctx,
    "TTS-01": _tts01_ctx,
    "ZEB-01": _zeb01_ctx,
}
SET_META = [META_ANG05, META_AZT01, META_BBT01, META_CSP03, META_CSP04, META_DHN03, META_DHN04, META_DTS01,
            META_HTI01, META_JBD01, META_KKH01, META_KRA01, META_MWM05, META_MYT01, META_OMJ01, META_OP203,
            META_P2D02, META_PHN06, META_PHN07, META_PHN09, META_PRB09, META_PVC02, META_ROS03, META_ROS04,
            META_SAH02, META_SAM01, META_SBO01, META_STB01, META_STC01, META_SWS02, META_TCH05, META_TCM02,
            META_TGS01, META_TMS01, META_TNT01, META_TSC01, META_TST03, META_TTP01, META_TTS01, META_ZEB01]
SIDS = tuple(m["sid"] for m in SET_META)
