"""List G block G4 (channels 76-100 of the owner's first 100-channel Indian list: brokers, exchanges and algo platforms):
the coded methods. The A-rules of each card (cards/<video>.txt) are this code; the E-rules are quoted on the card. Not
backtested (the owner's instruction): every function reads only candles completed by its signal candle (and pool fields
known by then).

Markets: NSE5 / NSE15 = the desk's stock pool (5- or 15-minute candles, real volume); NIFTY / BANKNIFTY = index points
on one-minute rows (bars anchored at 09:15, no volume); NSED = NSE daily bars, long only, held overnight. Intraday books
are flat at 15:10 unless the record sets another clock."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "youtube_v2_stocks_2026_12"))

import numpy as np  # noqa: E402

import sj_lib as L  # noqa: E402
from sj_lib import T, Limits, XExits, ctx, ema, green, red, rsi, sig, sma, sorted_out, body, rng, I, YI, Z  # noqa: E402,F401

_ONE = Limits(1)
_IDX = ("NIFTY", "BANKNIFTY")


def _MANY(n: int) -> Limits:
    """n trades per stock a day, a new one after any exit (not only after a stop)."""
    return Limits(n, False, False)


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────

def _starts_open(b, js) -> bool:
    return bool(js) and int(b.ist0[js[0]]) == L.NSE_OPEN


def _ohlc(b):
    return np.asarray(b.o, float), np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)


def _fin(*xs) -> bool:
    return all(np.isfinite(x) for x in xs)


# ═══ G76-01 Dhan (Mukul Chaudhary): EMA 200 / EMA 20 trend pullback, a candle of the trend's colour back beyond the 20
# EMA after a close at or below it, stop 2 ATR (14), 1:2 (5-minute stocks) ══════════════════════════════════════════════

def g76_01(m, B, p, cache):
    b = B[5]
    cx = ctx(m, B, 5, cache)
    e20, e200, atr = cx.ema(20), cx.ema(200), cx.atr(14)
    o, h, l, c = _ohlc(b)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        for j in js[1:]:
            t0 = int(b.ist0[j])
            if t0 < T(9, 20):
                continue
            if t0 + 5 > T(14, 0):                       # 04:40: no trading after 2 PM
                break
            if j < 12 or not _fin(e20[j], e200[j], e20[j - 1], atr[j], e200[j - 12]) or atr[j] <= 0:
                continue
            sd = 2.0 * float(atr[j])                    # 05:04-05:45: the stop two ATR (14) away
            # 06:50-07:25: never a trade on a mere cross while the 200 EMA points the other way (its slope over the hour)
            up200, dn200 = e200[j] > e200[j - 12], e200[j] < e200[j - 12]
            if up200 and e20[j] > e200[j] and c[j] > e200[j] and c[j - 1] <= e20[j - 1] and c[j] > o[j] and c[j] > e20[j]:
                out.append(sig(b, j, 1, float(c[j]) - sd, "G7601_EMA20_200_PULLBACK_LONG", info={"stop_dist": sd}))
            elif dn200 and e20[j] < e200[j] and c[j] < e200[j] and c[j - 1] >= e20[j - 1] and c[j] < o[j] and c[j] < e20[j]:
                out.append(sig(b, j, -1, float(c[j]) + sd, "G7601_EMA20_200_PULLBACK_SHORT", info={"stop_dist": sd}))
    return sorted_out(out)


def g76_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ G76-04 Dhan masterclass (Mukul Choudhary): NIFTY 50 stock above R1 and the previous day's high, a 5-minute pullback's
# red candle, a green close above its body; stop 0.1% under the red candle, 1:2, cost at 1:1 (mirror below S1 / the low) ═

def g76_04(m, B, p, cache):
    if m.name not in L.NIFTY50:                         # 34:30: NIFTY 50 stocks
        return []
    b = B[5]
    o, h, l, c = _ohlc(b)
    dO = L.daily(m, cache)[0]
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        js = L.days(b, d)
        if not pd or not _starts_open(b, js):
            continue
        PH, PL, PC = (float(x) for x in pd)
        po = float(dO[d - 1])
        if not (np.isfinite(po) and po > 0 and abs(PC - po) / po <= 0.01):
            continue                                    # 51:10-51:39: a contraction the day before (body ~0.5-1%), never
        fp = L.floor_pivots(PH, PL, PC)                 # a stock that moved a lot the day before
        up_lvl, dn_lvl = max(fp["R1"], PH), min(fp["S1"], PL)
        j0 = js[0]
        doji = abs(c[j0] - o[j0]) <= 0.25 * (h[j0] - l[j0])   # 55:33: a doji first candle - the stop under it too
        armed_up = armed_dn = False                     # a close of the day beyond both levels so far (to the candle before)
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if t0 + 5 > T(13, 30):                      # 31:37: until about 1:30 PM
                break
            if jj >= 1 and t0 >= T(9, 20):
                k = js[jj - 1]                          # the pullback candle
                if armed_up and c[k] < o[k] and c[j] > o[j] and c[j] > o[k] and c[j] > up_lvl:
                    stop = (min(float(l[k]), float(l[j0])) if doji else float(l[k])) * (1 - 0.001)
                    if stop < c[j]:
                        out.append(sig(b, j, 1, stop, "G7604_R1_PDH_PULLBACK_LONG"))
                        break
                if armed_dn and c[k] > o[k] and c[j] < o[j] and c[j] < o[k] and c[j] < dn_lvl:
                    stop = (max(float(h[k]), float(h[j0])) if doji else float(h[k])) * (1 + 0.001)
                    if stop > c[j]:
                        out.append(sig(b, j, -1, stop, "G7604_S1_PDL_PULLBACK_SHORT"))
                        break
            armed_up = armed_up or c[j] > up_lvl
            armed_dn = armed_dn or c[j] < dn_lvl
    return sorted_out(out)


def g76_04_x(m, B, p, cache):
    return XExits(target_r=2.0, be_at_r=1.0)


# ═══ G78-04 Zerodha Varsity: EMA 50 / 100 crossover on daily bars, long, out on the cross back (no price stop in the
# video: a 15% protective stop for the desk's sizing) ════════════════════════════════════════════════════════════════════

def _g78_04_emas(b):
    c = np.asarray(b.c, float)
    return ema(c, 50), ema(c, 100)


def g78_04(m, B, p, cache):
    b = B[1]
    c = np.asarray(b.c, float)
    e50, e100 = _g78_04_emas(b)
    out = []
    for j in range(1, len(c)):
        if not _fin(e50[j], e100[j], e50[j - 1], e100[j - 1]):
            continue
        if e50[j] > e100[j] and not e50[j - 1] > e100[j - 1]:          # 01:28: the 50 above the 100 (a fresh cross)
            out.append(sig(b, j, 1, float(c[j]) * 0.85, "G7804_EMA50_100_CROSS_LONG"))
    return sorted_out(out)


def g78_04_x(m, B, p, cache):
    b = B[1]
    e50, e100 = _g78_04_emas(b)
    with np.errstate(invalid="ignore"):
        below = np.nan_to_num(e50, nan=np.inf) < np.nan_to_num(e100, nan=-np.inf)   # 01:42: out when the 50 is below
    return XExits(target_r=None, xbars=b, xlong=below, xshort=np.zeros(len(b.c), bool))


# ═══ G80-01 Upstox: intraday RSI divergence on 5 minutes - a new low under the last swing low with a higher RSI (one of the
# two at or below 30), the next candle crossing its high; stop under its low, 1:1 (mirror at 70) ═════════════════════════

def _swing_flags(h, l):
    """Two-candle swing points: a low below the two lows before and not above the two after (a high the mirror); the flag
    at i is known after candle i + 2 closes."""
    n = len(l)
    pl, ph = np.zeros(n, bool), np.zeros(n, bool)
    if n >= 5:
        m_ = slice(2, n - 2)
        pl[m_] = (l[m_] < l[1:n - 3]) & (l[m_] < l[0:n - 4]) & (l[m_] <= l[3:n - 1]) & (l[m_] <= l[4:n])
        ph[m_] = (h[m_] > h[1:n - 3]) & (h[m_] > h[0:n - 4]) & (h[m_] >= h[3:n - 1]) & (h[m_] >= h[4:n])
    return pl, ph


def g80_01(m, B, p, cache):
    b = B[5]
    o, h, l, c = _ohlc(b)
    r = np.asarray(ctx(m, B, 5, cache).rsi(14), float)
    pl, ph = _swing_flags(h, l)
    day = np.asarray(b.day)
    last_pl = last_ph = -1
    out = []
    for j in range(len(c)):
        k = j - 3                                       # a swing point at k is confirmed by candle k + 2 <= j - 1
        if k >= 0:
            if pl[k]:
                last_pl = k
            if ph[k]:
                last_ph = k
        t0 = int(b.ist0[j])
        if t0 < T(9, 30) or t0 + 5 > T(14, 45) or j + 1 >= len(c) or day[j + 1] != day[j] or not np.isfinite(r[j]):
            continue
        exp = int(b.i1[j + 1])                          # 10:18: the next candle only
        P = last_pl                                     # 27:32: a lower low, or the same low (within 0.1%)
        if P >= 0 and 3 <= j - P <= 30 and np.isfinite(r[P]) and l[j] <= l[P] * 1.001 and r[j] > r[P] and min(r[P], r[j]) <= 30:
            out.append(sig(b, j, 1, float(l[j]) * 0.998, "G8001_RSI_BULL_DIVERGENCE_LONG",
                           entry_stop=float(h[j]) * 1.002, expire_k=exp))
        Q = last_ph
        if Q >= 0 and 3 <= j - Q <= 30 and np.isfinite(r[Q]) and h[j] >= h[Q] * 0.999 and r[j] < r[Q] and max(r[Q], r[j]) >= 70:
            out.append(sig(b, j, -1, float(h[j]) * 1.002, "G8001_RSI_BEAR_DIVERGENCE_SHORT",
                           entry_stop=float(l[j]) * 0.998, expire_k=exp))
    return sorted_out(out)


def g80_01_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ G81-02 Angel One: EMA 3 / 30 cross on 5-minute index bars, a confirming big candle or hammer (shooting star), the
# stop-entry beyond it, out on the opposite cross (no price stop in the video: 1% protective stop for sizing) ═══════════

def _g81_02_emas(b):
    c = np.asarray(b.c, float)
    return ema(c, 3), ema(c, 30)


def g81_02(m, B, p, cache):
    b = B[5]
    o, h, l, c = _ohlc(b)
    e3, e30 = _g81_02_emas(b)
    rg = h - l
    ravg = I.mean_prev(rg, 10)                          # the mean range of the 10 candles before
    bod = np.abs(c - o)
    upw, low_w = h - np.maximum(o, c), np.minimum(o, c) - l
    day = np.asarray(b.day)
    n = len(c)
    armed = 0                                           # +1 after a cross up, -1 after a cross down, until a fill
    pend = None                                         # (side, trigger, row of the candle it may fill on)
    out = []
    for j in range(1, n):
        if not _fin(e3[j], e30[j], e3[j - 1], e30[j - 1]):
            continue
        if pend is not None and pend[2] == j:           # the stop-entry placed after candle j - 1 lived on candle j
            if (pend[0] > 0 and h[j] >= pend[1]) or (pend[0] < 0 and l[j] <= pend[1]):
                armed = 0                               # it filled: one trade per cross
            pend = None
        if e3[j] > e30[j] and not e3[j - 1] > e30[j - 1]:
            armed, pend = 1, None                       # 01:57: the 3 EMA crosses the 30 EMA from below
        elif e3[j] < e30[j] and not e3[j - 1] < e30[j - 1]:
            armed, pend = -1, None                      # 02:08: the cross from above
        t0 = int(b.ist0[j])
        if armed == 0 or t0 < T(9, 20) or t0 + 5 > T(14, 45) or j + 1 >= n or day[j + 1] != day[j]:
            continue
        if not (rg[j] > 0 and np.isfinite(ravg[j])):
            continue
        big = bod[j] >= 0.6 * rg[j] and rg[j] >= ravg[j]
        if armed > 0 and e3[j] > e30[j] and ((c[j] > o[j] and big) or (low_w[j] >= 2 * bod[j] and upw[j] <= bod[j])):
            trig = float(h[j]) * 1.0001                 # 04:35: buy above that candle
            out.append(sig(b, j, 1, trig * 0.99, "G8102_EMA3_30_CONFIRM_LONG", entry_stop=trig,
                           expire_k=int(b.i1[j + 1]), info={"stop_frac": 0.01}))
            pend = (1, trig, j + 1)
        elif armed < 0 and e3[j] < e30[j] and ((c[j] < o[j] and big) or (upw[j] >= 2 * bod[j] and low_w[j] <= bod[j])):
            trig = float(l[j]) * 0.9999
            out.append(sig(b, j, -1, trig * 1.01, "G8102_EMA3_30_CONFIRM_SHORT", entry_stop=trig,
                           expire_k=int(b.i1[j + 1]), info={"stop_frac": 0.01}))
            pend = (-1, trig, j + 1)
    return sorted_out(out)


def _cnc_x(m, B, p, cache):
    """Exits set per signal: the stop and target as fractions of the fill (info stop_frac / target_frac) or an explicit target_px; no time exit (intraday books still close at their clock)."""
    return XExits(target_r=None)


# ═══ G82-03 ICICI Direct with Streak: bullish engulfing at the 21 EMA on one-hour candles (CNC), stop 4%, target 12% ═══

def g82_03(m, B, p, cache):
    if m.name not in L.NIFTY50:                         # 11:02: the NIFTY 100 (the package's NIFTY 50 is its larger half)
        return []
    b = L.sbars(m, 60, cache)
    o, h, l, c = _ohlc(b)
    e21 = ema(c, 21)
    out = []
    for j in range(1, len(c)):
        if int(b.ist0[j]) >= T(15, 15) or not _fin(e21[j]):          # the 15:15 part-hour's fill would be the next day
            continue
        if c[j - 1] < o[j - 1] and o[j] < c[j - 1] and c[j] > o[j - 1] and c[j] > o[j] and l[j] < e21[j] < c[j]:
            out.append(sig(b, j, 1, float(c[j]) * 0.96, "G8203_ENGULF_EMA21_CNC_LONG",
                           info={"stop_frac": 0.04, "target_frac": 0.12}))
    return sorted_out(out)


def g81_02_x(m, B, p, cache):
    b = B[5]
    e3, e30 = _g81_02_emas(b)
    a, z = np.nan_to_num(e3, nan=0.0), np.nan_to_num(e30, nan=0.0)
    return XExits(target_r=None, xbars=b, xlong=a < z, xshort=a > z)    # 03:12: hold until the opposite cross


# ═══ G82-01 ICICI Direct (Dinesh Nagpal): Ichimoku on daily bars (long) - price sustaining above the base line (Kijun 26)
# with the future cloud bullish, in the uptrend order price > Tenkan > Kijun with a slanting-up Tenkan; the stop at the
# Kijun and trailed up with it; no target ══════════════════════════════════════════════════════════════════════════════

def _g82_01_lines(b):
    """(Tenkan 9, Kijun 26, future span A, future span B): the future cloud is the spans computed today and plotted 26 days
    ahead (09:42-11:47), so its colour today is span A against span B of today's values."""
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    tk, kj, _, _ = I.ichimoku(h, l, c)
    return tk, kj, (tk + kj) / 2, (I.highest(h, 52) + I.lowest(l, 52)) / 2


def g82_01(m, B, p, cache):
    """Armed by a daily close at or under the Kijun; then the first day with two closes in a row above the Kijun (20:26
    'sustaining above this base line'), the future cloud bullish (span A over span B, 10:46, 20:48), the close over the
    Tenkan over the Kijun (09:08), the Tenkan above its value 5 sessions before (05:26 'a slanting conversion line') and the
    close not below the plotted cloud (35:18 'below the cloud nothing ... no buy from any angle'; inside it is allowed, as
    his NIFTY daily entry, 20:11-20:32) buys at the next open; the stop at that day's Kijun (06:45, 39:02)."""
    b = B[1]
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    tk, kj, fa, fb = _g82_01_lines(b)
    _, _, ca, cb = I.ichimoku(h, l, c)                    # the cloud as plotted: the spans of 26 sessions before
    out = []
    armed = False
    for j in range(5, len(c)):
        if not _fin(c[j], tk[j], kj[j], fa[j], fb[j], c[j - 1], kj[j - 1], tk[j - 5]):
            continue
        if c[j] <= kj[j]:
            armed = True
            continue
        if (armed and c[j - 1] > kj[j - 1] and c[j] > tk[j] > kj[j] and tk[j] > tk[j - 5] and fa[j] > fb[j]
                and _fin(ca[j], cb[j]) and c[j] >= min(ca[j], cb[j])):
            out.append(sig(b, j, 1, float(kj[j]), "G8201_KIJUN_SUSTAIN_BULL_CLOUD_LONG"))
            armed = False
    return sorted_out(out)


def g82_01_x(m, B, p, cache):
    """06:45-07:28, 37:22: the base line is the trailing stop - after each completed day the stop moves up to the Kijun when
    that is higher; while the Kijun is flat (ours: not above its value 3 sessions before) the stop moves up to the higher of
    the Kijun and the Tenkan, his tight line (37:26 'if it goes flat I'll exit or put a tight stop', 38:28, 45:36; 08:24
    the tight traders take the Tenkan); no target (19:40 'learn to run your winners')."""
    b = B[1]
    tk, kj, _, _ = _g82_01_lines(b)
    n = len(kj)
    flat = np.zeros(n, bool)
    if n > 3:
        with np.errstate(invalid="ignore"):
            flat[3:] = np.isfinite(kj[3:]) & np.isfinite(kj[:-3]) & (kj[3:] <= kj[:-3])
    lvl = np.where(flat, np.fmax(kj, tk), kj)
    return XExits(target_r=None, trail=("level", b, lvl, np.full(n, np.nan)))


# ═══ G83-02 Kotak Stockshaala (Jyoti Budhia): the 15-minute opening range, her cash practice version - a fresh close
# beyond it on volume, a stop-entry at that candle's high (low), stop at its other end, half at 1R then cost, the rest
# out on a close beyond the previous candle ═══════════════════════════════════════════════════════════════════════════

def g83_02(m, B, p, cache):
    b = B[15]
    o, h, l, c = _ohlc(b)
    vol = np.asarray(L.bar_vol(m, b, cache), float)
    vm = I.mean_prev(vol, 10)                                 # 05:13 'with volume': at least the 10 candles' mean
    t0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        r = L.opening_range(b, d, 15)                         # 00:34: the first 15-minute candle's high and low
        if r is None:
            continue
        hi, lo, j0 = r
        js = L.days(b, d)
        for j in js:
            if j <= j0:
                continue
            fill = [k for k in (j + 1, j + 2) if k <= js[-1] and t0[k] < L.LAST_ENTRY]   # the trigger's two candles
            if not fill:
                break
            if not (np.isfinite(vm[j]) and vol[j] >= vm[j]) or not h[j] > l[j]:
                continue
            exp = int(b.i1[fill[-1]])
            if c[j] > hi >= c[j - 1]:                          # 10:17 / 06:37: the close beyond, then its high breaks
                out.append(sig(b, j, 1, float(l[j]), "G8302_ORB15_HIGH_BREAK_LONG", entry_stop=float(h[j]),
                               expire_k=exp))                  # 02:53: stop at the breakout candle's low
            elif c[j] < lo <= c[j - 1]:
                out.append(sig(b, j, -1, float(h[j]), "G8302_ORB15_LOW_BREAK_SHORT", entry_stop=float(l[j]),
                               expire_k=exp))                  # 04:19: the breakdown candle's high
    return sorted_out(out)


def g83_02_x(m, B, p, cache):
    """Half at 1R and the stop to cost (07:42, 08:41); from 1R on the rest leaves at the next open after a 15-minute close
    0.05% beyond the previous candle's low (long) or high (short) (09:10 'a little buffer', 09:36 'crosses and sustains')."""
    b = B[15]
    o, h, l, c = _ohlc(b)
    day = np.asarray(b.day, np.int64)
    pos = np.arange(len(c)) - np.asarray(b.b0, np.int64)[day]
    pl, ph = np.r_[np.nan, l[:-1]], np.r_[np.nan, h[:-1]]
    with np.errstate(invalid="ignore"):
        xl = (pos >= 1) & (c < pl * (1 - 0.0005))
        xs = (pos >= 1) & (c > ph * (1 + 0.0005))
    return XExits(target_r=None, partial_at_r=1.0, partial_be=True, xbars=b, xlong=xl, xshort=xs, x_from_r=1.0)


# ═══ G84-01 HDFC Securities (Sonali Palande): SMA 50 / 200 positive crossover on daily bars, long, the stop trailed on
# the SMA 200 ════════════════════════════════════════════════════════════════════════════════════════════════════════

def _g84_01_smas(b):
    c = np.asarray(b.c, float)
    return sma(c, 50), sma(c, 200)


def g84_01(m, B, p, cache):
    b = B[1]
    c = np.asarray(b.c, float)
    s50, s200 = _g84_01_smas(b)
    out = []
    for j in range(1, len(c)):
        if not _fin(s50[j], s200[j], s50[j - 1], s200[j - 1]):
            continue
        if s50[j] > s200[j] and not s50[j - 1] > s200[j - 1] and c[j] > s200[j]:   # 16:44 / 17:53: the cross, long
            out.append(sig(b, j, 1, float(s200[j]), "G8401_SMA50_200_CROSS_LONG"))
    return sorted_out(out)


def g84_01_x(m, B, p, cache):
    b = B[1]
    _, s200 = _g84_01_smas(b)
    return XExits(target_r=None, trail=("level", b, s200, np.full(len(b.c), np.nan)))   # 18:09: trail on the 200 MA


# ═══ G88-01 / G88-02 / G88-03 Alice Blue (Navneet Pujari): the break of an older high, classed by the high's age and
# confirmed by a daily (3-12 months), weekly (1-5 years) or monthly (5+ years) close; only above the 200 and 400 SMAs on
# the daily and the weekly chart with the 200 over the 400; bought on the retest of the broken high (a GTT left for a
# year); stop 5% / 15% / 25%, target three times the stop ═════════════════════════════════════════════════════════════

_G88 = {"D": (0.05, "G8801_3_12M_HIGH_DAILY_RETEST"), "W": (0.15, "G8802_1_5Y_HIGH_WEEKLY_RETEST"),
        "M": (0.25, "G8803_5Y_HIGH_MONTHLY_RETEST")}                    # stop fraction, setup
_G88_AGE = {"D": (91, 364), "W": (365, 1825), "M": (1826, 10 ** 9)}     # the broken high's age in calendar days
_G88_GTT_DAYS = 365                                                     # 34:21: the GTT stays for the next one year


def _g88_first_close_above(h, c, ends):
    """Per session i: the first period-end session >= i (ends = True on a period's last session) whose close is above
    h[i]; len(h) when none (sessions taken by high, highest first, against the period closes above it)."""
    import bisect
    n = len(h)
    out = np.full(n, n, np.int64)
    pe = np.flatnonzero(ends)
    pe = pe[np.isfinite(c[pe])]
    by_close = pe[np.argsort(-c[pe], kind="stable")]
    live: list = []
    p = 0
    for i in np.argsort(-np.nan_to_num(h, nan=-np.inf), kind="stable"):
        if not np.isfinite(h[i]):
            continue
        while p < len(by_close) and c[by_close[p]] > h[i]:
            bisect.insort(live, int(by_close[p]))
            p += 1
        q = bisect.bisect_left(live, int(i))
        if q < len(live):
            out[i] = live[q]
    return out


def _g88_weekly_sma(c, wk, wend, n_):
    """Per session e: the SMA n_ of the weekly closes of the completed weeks before e's week (wend = each week's closing
    session) and c[e] as the running week's close (the weekly chart on that day)."""
    last = np.flatnonzero(wend)
    cs = np.r_[0.0, np.cumsum(c[last])]
    q = np.searchsorted(wk[last], wk, "left")                          # completed weeks before each session's week
    out = np.full(len(c), np.nan)
    ok = q - n_ + 1 >= 0
    out[ok] = (cs[q[ok]] - cs[(q - n_ + 1)[ok]] + c[ok]) / n_
    return out


def _g88_breaks(m, B, cache):
    """[(signal bar, kind, broken high)]. The confirming close: 'D' every daily close (09:49, 11:22), 'W' a week's close
    (its last session; 12:50, 15:24), 'M' a month's close (14:27, 15:49); a week (month) ends on its calendar last
    weekday, and when that is a holiday the confirmation is read at the next session with the period's last close. The
    broken high is the highest high of its age class (D 91-364 days before the confirming close, W 365-1825, M 1826+)
    that is under the confirming close and that no close of the same timeframe has passed since it was made (daily
    closes for D, the completed weeks' closes for W, the completed months' closes for M): an intraday poke above it
    that did not close above it does not count, and the confirming close is the first close above it (16:00). D only:
    the broken high is the highest high of the year before the confirming close apart from those pokes (the 52-week-high
    scan, 59:42). An older class wins: no D while the daily close is above a standing W or M high (one no weekly /
    monthly close has passed), no W while the weekly close is above a standing M high. The filter (39:12-39:58,
    01:00:16): the confirming close above the SMA 200 and SMA 400 of the daily closes and of the weekly closes (the
    running week's close = that close), and on each chart the SMA 200 above the SMA 400."""
    key = ("g88_breaks", id(B[1]), len(B[1].c))
    if key in cache:
        return cache[key]
    b = B[1]
    h, c = np.asarray(b.h, float), np.asarray(b.c, float)
    n = len(c)
    out = []
    if n < 3:
        cache[key] = out
        return out
    di = np.asarray(m.date, "datetime64[D]").astype(np.int64)[np.asarray(b.day, np.int64)]
    wd = (di + 3) % 7                                                   # Monday 0 ... Friday 4
    wk = (di + 3) // 7
    mo = di.astype("datetime64[D]").astype("datetime64[M]").astype(np.int64)
    nxt = di + np.where(wd >= 4, 7 - wd, 1)                             # the next calendar weekday
    nxt_mo = nxt.astype("datetime64[D]").astype("datetime64[M]").astype(np.int64)
    a = np.flatnonzero(wd <= 4)                                         # weekday sessions (a weekend special session
    wend, mend = np.zeros(n, bool), np.zeros(n, bool)                   # is never a week's or a month's close)
    if len(a):
        wend[a[:-1]], mend[a[:-1]] = wk[a[1:]] != wk[a[:-1]], mo[a[1:]] != mo[a[:-1]]
        wend[a[-1]] = mend[a[-1]] = True                                # the last weekday session (never before a later start)
    prev_wd = np.full(n, -1, np.int64)                                  # the weekday session before each session
    if len(a):
        q_ = np.searchsorted(a, np.arange(n), "left") - 1
        prev_wd[q_ >= 0] = a[q_[q_ >= 0]]
    nd = _g88_first_close_above(h, c, np.ones(n, bool))
    nw = _g88_first_close_above(h, c, wend)
    nm = _g88_first_close_above(h, c, mend)
    wstart = np.r_[0, np.flatnonzero(wk[1:] != wk[:-1]) + 1]
    mstart = np.r_[0, np.flatnonzero(mo[1:] != mo[:-1]) + 1]
    ws = wstart[np.searchsorted(wstart, np.arange(n), "right") - 1]     # the first session of each session's week
    ms = mstart[np.searchsorted(mstart, np.arange(n), "right") - 1]
    s200, s400 = sma(c, 200), sma(c, 400)
    w200, w400 = _g88_weekly_sma(c, wk, wend, 200), _g88_weekly_sma(c, wk, wend, 400)
    with np.errstate(invalid="ignore"):
        strong = (c > s200) & (c > s400) & (s200 > s400) & (c > w200) & (c > w400) & (w200 > w400)

    def level(e, kind, nxt_close, s):
        """(broken high, its session) of class `kind` for the close of bar e and the period starting at bar s, or None."""
        lo_d, hi_d = _G88_AGE[kind]
        lo = int(np.searchsorted(di, di[e] - hi_d, "left"))
        hi = int(np.searchsorted(di, di[e] - lo_d, "right"))
        if hi <= lo:
            return None
        hv = h[lo:hi]
        ok = (nxt_close[lo:hi] >= s) & (hv < c[e])
        if not ok.any():
            return None
        kh = lo + int(np.argmax(np.where(ok, hv, -np.inf)))
        return float(h[kh]), kh

    def standing(e, kind, nxt_close, s) -> bool:
        """Is the close of bar e above a high of class `kind` that no close of that class's timeframe has passed?"""
        lo_d, hi_d = _G88_AGE[kind]
        lo = int(np.searchsorted(di, di[e] - hi_d, "left"))
        hi = int(np.searchsorted(di, di[e] - lo_d, "right"))
        return hi > lo and bool(((nxt_close[lo:hi] >= s) & (h[lo:hi] < c[e])).any())

    for j in range(1, n):
        if strong[j] and np.isfinite(c[j]):
            r = level(j, "D", nd, j)
            if r is not None:
                L, kh = r
                lo = int(np.searchsorted(di, di[j] - 364, "left"))
                if not (lo < kh and np.max(h[lo:kh]) > L) and not standing(j, "W", nw, ws[j]) \
                        and not standing(j, "M", nm, ms[j]):
                    out.append((j, "D", L))
        if wd[j] > 4:
            continue                                                    # a weekend special session confirms no week or month
        pe = int(prev_wd[j])
        for per, ends_here, kind, nxt_close, st in ((wk, wd[j] == 4, "W", nw, ws), (mo, nxt_mo[j] != mo[j], "M", nm, ms)):
            e = None
            if ends_here:
                e = j                                                   # the period's calendar last weekday
            elif pe >= 0 and per[j] != per[pe]:                         # the period ended on a session before a holiday:
                if not ((wd[pe] == 4) if kind == "W" else (nxt_mo[pe] != mo[pe])):
                    e = pe                                              # read at the next session with that close
            if e is None or not strong[e] or not np.isfinite(c[e]):
                continue
            r = level(e, kind, nxt_close, st[e])
            if r is None or (kind == "W" and standing(e, "M", nm, ms[e])):
                continue
            out.append((j, kind, r[0]))
    cache[key] = out
    return out


def _g88(m, B, cache, kinds):
    b = B[1]
    n = len(b.c)
    di = np.asarray(m.date, "datetime64[D]").astype(np.int64)[np.asarray(b.day, np.int64)]
    out = []
    for j, kind, hh in _g88_breaks(m, B, cache):
        if kind not in kinds or j + 1 >= n:
            continue
        sf, setup = _G88[kind]
        last = int(np.searchsorted(di, di[j] + _G88_GTT_DAYS, "right")) - 1        # the GTT's year
        out.append(sig(b, j, 1, hh * (1 - sf), setup, entry_limit=hh, expire_k=int(b.i1[min(max(last, j + 1), n - 1)]),
                       info={"stop_frac": sf, "target_frac": 3 * sf}))  # 29:43 the retest; 29:48-30:12 stops; 30:29 3x
    return sorted_out(out)


def g88_01(m, B, p, cache):
    return _g88(m, B, cache, ("D",))


def g88_02(m, B, p, cache):
    return _g88(m, B, cache, ("W",))


def g88_03(m, B, p, cache):
    return _g88(m, B, cache, ("M",))


# ═══ G89-02 / G89-03 TradeSmart: daily 40 SMA pullback - above the SMA 40 with higher swing lows, a touch of the SMA,
# then the next swing high crossed buys; stop the latest swing low, trailed up under each red day followed by a green
# day; target 2 x (risk + Rs 2), or 6% ═════════════════════════════════════════════════════════════════════════════════

def _g89(m, B, six: bool):
    b = B[1]
    o, h, l, c = _ohlc(b)
    n = len(c)
    s40 = sma(c, 40)                                       # 27:27: the 40-period moving average
    out = []
    lows = []                                              # confirmed swing lows (value), oldest first
    touched, t_day, trig, pend = False, -1, None, None
    for j in range(2, n - 1):
        k = j - 1                                          # 20:56: up, up, then one bar down - a swing point at k is
        if trig is None and touched and k >= t_day and h[k] > h[k - 1] and h[k + 1] < h[k]:   # known when k + 1 closes
            trig = float(h[k])                             # 31:20-31:32: the next swing high after the touch (the first)
        if l[k] < l[k - 1] and l[k + 1] > l[k]:
            lows.append(float(l[k]))
        if pend is not None and h[j] >= pend:              # yesterday's stop-buy filled today: one trade per touch
            touched, trig = False, None
        pend = None
        if not np.isfinite(s40[j]):
            continue
        if c[j] <= s40[j]:                                 # 23:42: the stock must stay above the 40 MA
            touched, trig = False, None
            continue
        if l[j] <= s40[j]:                                 # 31:08: it must touch the moving average
            touched, t_day, trig = True, j, None
            continue
        if not touched or trig is None or c[j] >= trig or len(lows) < 2 or not lows[-1] > lows[-2]:
            continue                                       # 26:04: an uptrend has higher swing lows
        stop = lows[-1]                                    # 32:27: the stop at the latest swing low
        if not stop < trig:
            continue
        if six:
            out.append(sig(b, j, 1, stop, "G8903_SMA40_TOUCH_SWING_HIGH_6PCT", entry_stop=trig,
                           expire_k=int(b.i1[j + 1]), info={"target_frac": 0.06}))       # 33:18: exit at 6%
        else:
            out.append(sig(b, j, 1, stop, "G8902_SMA40_TOUCH_SWING_HIGH_2R", entry_stop=trig,
                           expire_k=int(b.i1[j + 1]), target_px=trig + 2 * ((trig - stop) + 2.0)))   # 32:47
        pend = trig
    return sorted_out(out)


def g89_02(m, B, p, cache):
    return _g89(m, B, False)


def g89_03(m, B, p, cache):
    return _g89(m, B, True)


def _g89_trail_x(m, B, p, cache):
    """39:09-39:49: after the entry the stop moves up to the low of each red day followed by a green day (the latest
    swing low), from the session after that green day; the signal's target (2 x (risk + Rs 2), or 6%) stays."""
    b = B[1]
    o, h, l, c = _ohlc(b)
    n = len(c)
    lvl = np.full(n, np.nan)
    if n >= 2:
        rg = (c[:-1] < o[:-1]) & (c[1:] > o[1:])
        lvl[1:][rg] = l[:-1][rg]
    return XExits(target_r=None, trail=("level", b, lvl, np.full(n, np.nan)))


# ═══ G89-04 / G89-05 TradeSmart: a daily low piercing the lower Bollinger Band (20, 2), then the next swing high crossed
# buys; stop 0.1% under the latest swing low; out at 6%, or the stop trailed to each new swing low ═════════════════════

def _g89_bb(m, B, cache):
    """([(signal bar, trigger, stop)], trail level per bar): the pierce (13:28 'price must pierce a band'), the latest
    swing high from it on (15:40 'you buy the swing high'; 22:28 the first or the next one, 'both are correct'), the stop
    at the latest swing low less the 0.1% filter (18:05-19:28); swing points of one bar the other way, known when that
    bar closes (15:15-16:03 'one more bar went up and then the next bar went down', 28:44)."""
    key = ("g89_bb", id(B[1]), len(B[1].c))
    if key in cache:
        return cache[key]
    b = B[1]
    o, h, l, c = _ohlc(b)
    n = len(c)
    _, _, lo = ctx(m, B, 1, cache).bollinger(20, 2.0)
    out, trail = [], np.full(n, np.nan)
    last_low = float("nan")
    pierced, p_day, trig, pend = False, -1, None, None
    for j in range(2, n - 1):
        k = j - 1
        if h[k] > h[k - 1] and h[k + 1] < h[k] and pierced and k >= p_day:
            trig = float(h[k])
        if l[k] < l[k - 1] and l[k + 1] > l[k]:
            last_low = float(l[k])
        trail[j] = last_low * 0.999
        if pend is not None and h[j] >= pend:              # filled today: a new pierce is needed
            pierced, trig = False, None
        pend = None
        if not np.isfinite(lo[j]):
            continue
        if l[j] < lo[j]:
            pierced, p_day, trig = True, j, None
            continue
        if not pierced or trig is None or c[j] >= trig or not np.isfinite(last_low):
            continue
        stop = last_low * 0.999
        if stop < trig:
            out.append((j, trig, stop))
            pend = trig
    cache[key] = (out, trail)
    return cache[key]


def g89_04(m, B, p, cache):
    b = B[1]
    return sorted_out([sig(b, j, 1, stop, "G8904_LOWER_BB_SWING_HIGH_6PCT", entry_stop=trig, expire_k=int(b.i1[j + 1]),
                           info={"target_frac": 0.06}) for j, trig, stop in _g89_bb(m, B, cache)[0]])   # 27:51: 6%


def g89_05(m, B, p, cache):
    b = B[1]
    return sorted_out([sig(b, j, 1, stop, "G8905_LOWER_BB_SWING_HIGH_TRAIL", entry_stop=trig,
                           expire_k=int(b.i1[j + 1])) for j, trig, stop in _g89_bb(m, B, cache)[0]])


# ═══ G90-02 Samco (Yogesh Nanda): monthly / weekly pivot momentum with the Supertrend on 15-minute candles (long, held
# overnight) - price above the previous month's and week's pivots, a fresh 15-minute close above the monthly R1 with the
# Supertrend up; out on a 15-minute close through the Supertrend; half at 1:2, then the rest's stop at cost (his shorts,
# the reverse below S1, are G90-06: blocked, a cash short cannot be carried overnight) ════════════════════════════════

def _g90_pivots(m, cache):
    """Per session: (monthly P, R1, S1 of the previous calendar month; weekly P of the previous calendar week), classic
    floor pivots of the stock's own sessions (20:41); NaN while that period is not complete in the data (the first
    month / week of the data is skipped)."""
    key = ("g90_pivots",)
    if key in cache:
        return cache[key]
    _, dh, dl, dc, _, _ = L.daily(m, cache)
    n = m.n_days
    dd = np.asarray(m.date, "datetime64[D]")
    out = np.full((n, 4), np.nan)
    for per, monthly in ((dd.astype("datetime64[M]").astype(np.int64), True), ((dd.astype(np.int64) + 3) // 7, False)):
        starts = np.r_[0, np.flatnonzero(per[1:] != per[:-1]) + 1] if n else np.zeros(0, np.int64)
        ends = np.r_[starts[1:], n]
        for q in range(2, len(starts)):                    # period q uses period q - 1 (never the data's first period)
            a, z = int(starts[q - 1]), int(ends[q - 1])
            H, Lw, C = float(np.nanmax(dh[a:z])), float(np.nanmin(dl[a:z])), float(dc[z - 1])
            if not (np.isfinite(H) and np.isfinite(Lw) and np.isfinite(C)):
                continue
            P = (H + Lw + C) / 3
            s0, s1 = int(starts[q]), int(ends[q])
            if monthly:
                out[s0:s1, 0], out[s0:s1, 1], out[s0:s1, 2] = P, 2 * P - Lw, 2 * P - H
            else:
                out[s0:s1, 3] = P
    cache[key] = out
    return out


def g90_02(m, B, p, cache):
    """47:55: a 15-minute candle closing above the breakout level (the monthly R1: 25:33, 31:36; the shorts' reverse
    'breaking down below monthly S1', 50:33) with the close above the monthly and the weekly pivot (48:42, 44:47 between
    them is sideways) and the 15-minute Supertrend (10, 3) up (49:54) buys at the next open (entries to 14:45). A
    protective stop 1% beyond the signal candle's Supertrend line (the video exits on a 15-minute close, 51:30); half
    booked at 1:2 of the distance to the Supertrend line (55:44). Longs only: the trades are short-term, held for days
    (13:24 targets in 6-7 days, 36:13, 47:55, 59:45), and a cash short cannot be carried (the shorts are G90-06, blocked)."""
    b = B[15]
    o, h, l, c = _ohlc(b)
    st, dirn = ctx(m, B, 15, cache).supertrend(10, 3.0)
    pv = _g90_pivots(m, cache)
    t0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js) or not np.isfinite(pv[d]).all():
            continue
        MP, R1, S1, WP = (float(x) for x in pv[d])
        for j in js:
            if j < 1 or t0[j] + 15 > L.LAST_ENTRY:
                continue
            if not _fin(c[j], c[j - 1], st[j]):
                continue
            if dirn[j] > 0 and c[j] > R1 >= c[j - 1] and c[j] > WP and c[j] > MP and st[j] < c[j]:
                out.append(sig(b, j, 1, float(st[j]) * 0.99, "G9002_MONTHLY_R1_SUPERTREND_LONG",
                               info={"partial_px": float(c[j]) + 2 * (float(c[j]) - float(st[j]))}))
    return sorted_out(out)


def g90_02_x(m, B, p, cache):
    """50:59, 51:30: the Supertrend is the stop and the trail - out at the next open after a 15-minute close through it
    (its direction turns), on any later session (held overnight); 55:44: half at the 1:2 level, then the rest's stop at
    cost; no other target."""
    b = B[15]
    st, dirn = ctx(m, B, 15, cache).supertrend(10, 3.0)
    ok = np.isfinite(st)
    return XExits(target_r=None, partial_px=True, partial_be=True, xbars=b, xlong=ok & (dirn < 0),
                  xshort=np.zeros(len(b.c), bool))


# ═══ G87-08 5paisa (Ashwani Gujral): the pivot trend's sell side on NIFTY 5-minute candles - the daily pivots falling, a
# red candle that rises to the pivot and closes back below it sells; stop R1, half at S1, the stop moved to S2 once S2 is
# reached (S2 becomes the trailing stop), out at 15:10 ═══════════════════════════════════════════════════════════════

def g87_08(m, B, p, cache):
    """14:49: in a downtrend the daily pivots form lower and lower (ours: today's pivot below yesterday's, below the day
    before's); 15:03-15:11 wait for the market to rise to the pivot and turn back; 18:44, 25:05, 25:45 a black / negative
    bar rejects the pivot (ours: a red 5-minute candle whose high is at or above the pivot and whose close is below it;
    an open above the pivot breaking it, 18:04, is one too) sells at the next open; stop R1 (15:37), half at S1 (25:05),
    the rest's stop moved to S2 once S2 is reached (18:07; no fixed target: 17:48 'not a hard and fast rule', a strong
    day goes beyond S2, Q&A 01:04:01); entries from the 09:15 candle to the one starting before 14:45."""
    b = B[5]
    o, h, l, c = _ohlc(b)
    _, dh, dl, dc, _, _ = L.daily(m, cache)
    out = []
    for d in range(3, m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        Ps = [(dh[k] + dl[k] + dc[k]) / 3 for k in (d - 1, d - 2, d - 3)]   # today's, yesterday's, the day before's
        if not (np.isfinite(Ps).all() and Ps[0] < Ps[1] < Ps[2]):
            continue
        fp = L.floor_pivots(float(dh[d - 1]), float(dl[d - 1]), float(dc[d - 1]))
        P, R1, S1, S2 = fp["P"], fp["R1"], fp["S1"], fp["S2"]
        for j in js:
            if int(b.ist0[j]) + 5 > L.LAST_ENTRY:
                break
            if c[j] < o[j] and h[j] >= P > c[j] and c[j] > S2:
                out.append(sig(b, j, -1, float(R1), "G8708_FALLING_PIVOT_REJECTION_SHORT", info={"partial_px": float(S1)}))
    return sorted_out(out)


def _g87_08_s2(m, B, cache):
    """Per 5-minute candle: that session's S2 (the floor pivots of the session before) when the candle's low is at or below
    it, else NaN (known when the candle closes)."""
    b = B[5]
    lo = np.asarray(b.l, float)
    _, dh, dl, dc, _, _ = L.daily(m, cache)
    out = np.full(len(lo), np.nan)
    for d in range(1, m.n_days):
        js = np.asarray(L.days(b, d), np.int64)
        if not len(js) or not _fin(dh[d - 1], dl[d - 1], dc[d - 1]):
            continue
        S2 = L.floor_pivots(float(dh[d - 1]), float(dl[d - 1]), float(dc[d - 1]))["S2"]
        out[js[lo[js] <= S2]] = S2
    return out


def g87_08_x(m, B, p, cache):
    """Half at S1 (the signal's partial_px); the stop starts at R1 (15:37) and moves to S2 after the first candle that
    reaches S2 (18:07 'once S2 is crossed, S2 becomes your trailing stop'), from the next row; no fixed target, out at
    15:10 at the latest."""
    b = B[5]
    return XExits(target_r=None, partial_px=True, partial_be=False,
                  trail=("level", b, np.full(len(b.c), np.nan), _g87_08_s2(m, B, cache)))


# ═══ G87-03 5paisa (Ashwani Gujral): the moving-average channel pullback on daily bars (long) - in a higher-high
# higher-low trend with the channel rising, a pullback closing below the channel, then a close back above it; a stop-buy
# at that candle's high (the second break); stop the pullback's low; target the low plus twice the peak-to-valley move ══

def g87_03(m, B, p, cache):
    """01:06 the channel = moving averages of the highs and of the lows (ours: SMA 20 of each); 03:36 trade in its
    direction (ours: the channel's midline above its value 10 sessions before); 04:14, 15:50, 17:32 only in the
    higher-low higher-high format (ours: the last two confirmed swing highs and lows rising, 2-bar swing points known two
    days later); a pullback that closes below the channel (16:30), still a higher low, then a close back above the
    channel (15:50, 16:38) sets a stop-buy at that day's high for the next 3 sessions (16:07 / 11:30: the second break is
    the confirmation); stop the pullback's low (16:43); target that low plus twice the peak-to-valley move (18:30-19:04).
    The structure is judged up to the peak (ours: the highest high of the 20 sessions up to the pullback's first close
    below the channel): the last two confirmed swing highs and lows at or before it rising, and the pullback fails only on
    a low at or below the last swing low before the peak."""
    b = B[1]
    o, h, l, c = _ohlc(b)
    n = len(c)
    up, dn = sma(h, 20), sma(l, 20)
    mid = (up + dn) / 2
    pl, ph = _swing_flags(h, l)
    lows, highs = [], []                                   # confirmed swing points (bar index), oldest first
    in_pb, pb_low, peak, prev_low = False, np.nan, np.nan, np.nan
    out = []
    for j in range(2, n):
        k = j - 2                                          # a swing point at k is known once k + 2 has closed
        if pl[k]:
            lows.append(k)
        if ph[k]:
            highs.append(k)
        if j < 10 or not _fin(up[j], dn[j], mid[j], mid[j - 10], c[j], l[j], h[j]):
            continue
        rising = mid[j] > mid[j - 10]
        if not in_pb:
            if c[j] < dn[j] and rising and j >= 19:
                pk = j - 19 + int(np.argmax(h[j - 19:j + 1]))   # the peak: the highest high of the 20 sessions up to j
                lows_b = [k_ for k_ in lows if k_ <= pk]         # the trend's swing points, up to the peak
                highs_b = [k_ for k_ in highs if k_ <= pk]
                if (len(lows_b) >= 2 and len(highs_b) >= 2 and h[highs_b[-1]] > h[highs_b[-2]]
                        and l[lows_b[-1]] > l[lows_b[-2]]):
                    in_pb, prev_low = True, float(l[lows_b[-1]])
                    peak, pb_low = float(h[pk]), float(np.min(l[pk:j + 1]))
                    if not pb_low > prev_low:
                        in_pb = False                      # already a lower low: the format is broken
            continue
        pb_low = min(pb_low, float(l[j]))
        if not pb_low > prev_low:
            in_pb = False                                  # 17:32: a lower low leaves the higher-low higher-high format
            continue
        if c[j] > up[j]:                                   # closed back above the channel
            in_pb = False
            if rising and j + 1 < n and pb_low < h[j] and peak > h[j]:
                out.append(sig(b, j, 1, pb_low, "G8703_MA_CHANNEL_PULLBACK_LONG", entry_stop=float(h[j]),
                               expire_k=int(b.i1[min(j + 3, n - 1)]), target_px=pb_low + 2 * (peak - pb_low)))
    return sorted_out(out)


def g87_03_x(m, B, p, cache):
    """09:21-09:44: once the channel breaks there should not be two closes on its other side ('early stops'): out at the
    next open after two daily closes in a row below the lower line (SMA 20 of the lows); the signal's stop (the pullback's
    low) and its target (twice the peak-to-valley move) stay."""
    b = B[1]
    c = np.asarray(b.c, float)
    dn = sma(np.asarray(b.l, float), 20)
    with np.errstate(invalid="ignore"):
        below = c < dn
    return XExits(target_r=None, xbars=b, xlong=below & np.r_[False, below[:-1]], xshort=np.zeros(len(c), bool))


def _g96_nr(m, B, cache, look: int, tag: str):
    """The session after a daily NR4 (look 4) / NR7 (look 7) day: a stop-buy at that day's high and a stop-sell at its low
    (one cancels the other), from the session's second 5-minute candle to the one starting before 14:45; stop at the
    other end (05:13); 2R (05:48); one trade per stock a day."""
    b = B[5]
    _, dh, dl, _, _, _ = L.daily(m, cache)
    rgd = dh - dl
    t0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(look, m.n_days):
        r, prev = rgd[d - 1], rgd[d - look:d - 1]
        if not (np.isfinite(r) and r > 0 and np.isfinite(prev).all() and bool((r < prev).all())):
            continue                                       # 00:48 / 02:20: yesterday the narrowest of `look` days
        js = L.days(b, d)
        if len(js) < 2 or int(t0[js[0]]) != L.NSE_OPEN:
            continue
        ok = [j for j in js[1:] if t0[j] < L.LAST_ENTRY]
        if not ok:
            continue
        exp = int(b.i1[ok[-1]])
        H, Lw = float(dh[d - 1]), float(dl[d - 1])
        a = js[0]
        sht = sig(b, a, -1, H, f"{tag}_LOW_BREAK_SHORT", entry_stop=Lw, expire_k=exp)      # 07:18: the short side
        out.append(sig(b, a, 1, Lw, f"{tag}_HIGH_BREAK_LONG", entry_stop=H, expire_k=exp, alt=sht))   # 03:30
    return sorted_out(out)


def g96_01(m, B, p, cache):
    """Tradetron open = high / open = low on the 09:15-09:20 candle (08:57) of NIFTY 50 stocks under Rs 10,000 (10:37):
    short (long) at 09:20 (03:02), Rs 100 stop and target on a Rs 10,000 position (16:33): 1% each way; out at 15:00."""
    if m.name not in L.NIFTY50:                            # 04:02: the NIFTY 50 stocks list
        return []
    b = B[5]
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 2 or int(b.ist0[js[0]]) != L.NSE_OPEN or int(b.ist0[js[1]]) != T(9, 20):
            continue
        j0 = js[0]
        o, h, l, c = float(b.o[j0]), float(b.h[j0]), float(b.l[j0]), float(b.c[j0])
        if not (np.isfinite(c) and c <= 10000) or h <= l:
            continue
        side = -1 if h <= o else (1 if l >= o else 0)      # 03:45 open = high sells; 18:04 open = low buys
        if side:
            out.append(sig(b, j0, side, c * (1 - 0.01 * side), "G9601_OPEN_HIGH_SHORT" if side < 0 else "G9601_OPEN_LOW_LONG",
                           info={"stop_frac": 0.01, "target_frac": 0.01}))
    return sorted_out(out)


def _g96_ib(m, B, tag: str, mult: float):
    """Tradetron inside bar (NIFTY 50 stocks): the 09:30-09:45 candle inside the 09:15-09:30 candle (02:06, 04:31). Two
    separate orders, as the video's two sets: a stop-buy at the first candle's high (05:20 'LTP crosses above') and a
    stop-sell at its low (15:03, 15:34), at most one long and one short a stock a day (15:51 'one entry per direction per
    stock'), so a stopped long reverses into the short and a stopped short into the long (34:33: set 2's entry is set 1's
    exit). Both are re-placed after every 5-minute row from 09:45 (the engine places orders only while flat, so the other
    side is live one row after an exit) while their direction has not traded, to the 15-minute candle starting before
    14:45; stop at the first candle's other end (09:31); target the first candle's high (low) plus (minus) `mult` times its
    range (10:13-11:38, the video's own level formula); out at 15:10 (19:31)."""
    if m.name not in L.NIFTY50:                            # 02:27: the NIFTY 50 stocks list
        return []
    b, b5 = B[15], B[5]
    t0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 3 or int(t0[js[0]]) != L.NSE_OPEN or int(t0[js[1]]) != T(9, 30):
            continue
        j0, j1 = js[0], js[1]
        H, Lw = float(b.h[j0]), float(b.l[j0])
        if not (H > float(b.h[j1]) and Lw < float(b.l[j1])):
            continue
        ok = [j for j in js[2:] if t0[j] < L.LAST_ENTRY]
        if not ok:
            continue
        exp = int(b.i1[ok[-1]])
        k1 = int(b.i1[j1])                                 # the inside bar is known when the 09:30 candle closes
        rg = H - Lw
        gl, gs = (tag, "L", int(d)), (tag, "S", int(d))    # one trade per direction a day
        for j in L.days(b5, d):
            k = int(b5.i1[j])
            if k < k1:
                continue
            if k >= exp:
                break
            out.append(sig(b5, j, 1, Lw, f"{tag}_INSIDE_BAR_HIGH_BREAK_LONG", entry_stop=H, expire_k=exp,
                           target_px=H + mult * rg, info={"group": gl}))
            out.append(sig(b5, j, -1, H, f"{tag}_INSIDE_BAR_LOW_BREAK_SHORT", entry_stop=Lw, expire_k=exp,
                           target_px=Lw - mult * rg, info={"group": gs}))
    return sorted_out(out)


def g96_05(m, B, p, cache):
    return _g96_ib(m, B, "G9605", 1.0)


def g96_06(m, B, p, cache):
    return _g96_ib(m, B, "G9606", 2.0)


def g98_04(m, B, p, cache):
    """AlgoBulls first-candle retest on the index (18:40-21:04, the mirror 28:23): the day's first 5-minute candle green
    (red); a later candle reaching within 10% of its range of its low (high) and closing green (red) beyond it buys
    (sells) at the next open; stop 0.02% beyond the lower (higher) of that low (high) and the signal candle's; target
    the first candle's high (low); one trade a day."""
    b = B[5]
    o, h, l, c = _ohlc(b)
    t0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 3 or int(t0[js[0]]) != L.NSE_OPEN:
            continue
        j0 = js[0]
        H1, L1 = float(h[j0]), float(l[j0])
        side = 1 if c[j0] > o[j0] else (-1 if c[j0] < o[j0] else 0)
        if not (H1 > L1 and side):
            continue
        near = 0.1 * (H1 - L1)
        for j in js[1:]:
            if t0[j] + 5 > L.LAST_ENTRY:
                break
            if side > 0 and l[j] <= L1 + near and c[j] > o[j] and L1 < c[j] < H1:
                out.append(sig(b, j, 1, min(L1, float(l[j])) * (1 - 0.0002), "G9804_FIRST_GREEN_RETEST_LONG",
                               target_px=H1))
                break
            if side < 0 and h[j] >= H1 - near and c[j] < o[j] and L1 < c[j] < H1:
                out.append(sig(b, j, -1, max(H1, float(h[j])) * (1 + 0.0002), "G9804_FIRST_RED_RETEST_SHORT",
                               target_px=L1))
                break
    return sorted_out(out)


# ═══ G99-01..04 Streak "How to Backtest" episodes (CNC, long): a Streak 'crosses above' condition, stop and target as
# fractions of the fill, held until one of them ═════════════════════════════════════════════════════════════════════

def _xup(a, b_):
    """True at j when a crosses above b_ (Streak's 'crosses above': a[j-1] <= b_[j-1] and a[j] > b_[j])."""
    a, b_ = np.asarray(a, float), np.asarray(b_, float)
    out = np.zeros(len(a), bool)
    with np.errstate(invalid="ignore"):
        out[1:] = (a[1:] > b_[1:]) & (a[:-1] <= b_[:-1])
    return out


def _streak(b, flags, setup, sf, tf_, skip_last_hour=False):
    c = np.asarray(b.c, float)
    out = []
    for j in np.flatnonzero(flags):
        j = int(j)
        if skip_last_hour and int(b.ist0[j]) >= T(15, 15):      # the 15:15 part-hour's fill would be the next day
            continue
        out.append(sig(b, j, 1, float(c[j]) * (1 - sf), setup, info={"stop_frac": sf, "target_frac": tf_}))
    return sorted_out(out)


def g99_01(m, B, p, cache):
    """Ep 4 swing high (00:26, 03:24, 03:48): the daily close crossing above the highest high of the 10 days before it;
    stop 6%, target 14% (04:14)."""
    b = B[1]
    h = np.asarray(b.h, float)
    hh = np.full(len(h), np.nan)
    for j in range(10, len(h)):
        hh[j] = np.max(h[j - 10:j])
    return _streak(b, _xup(b.c, hh), "G9901_10DAY_HIGH_CROSS_CNC", 0.06, 0.14)


def g99_02(m, B, p, cache):
    """Ep 9 (04:15-04:38): the daily close crossing above the upper Bollinger Band (Streak's default 20, 2); 5% / 10%."""
    b = B[1]
    _, up, _ = ctx(m, B, 1, cache).bollinger(20, 2.0)
    return _streak(b, _xup(b.c, up), "G9902_UPPER_BB_CROSS_CNC", 0.05, 0.10)


def g99_03(m, B, p, cache):
    """Ep 13 (01:59, 02:04, 03:47): +DI crossing above -DI with ADX above 25 on one-hour candles (NSE grid; Streak's
    default 14); 5% / 10% (05:15)."""
    b = L.sbars(m, 60, cache)
    adx, pdi, mdi = I.adx(b, 14)
    with np.errstate(invalid="ignore"):
        flags = _xup(pdi, mdi) & (np.nan_to_num(adx, nan=0.0) > 25)
    return _streak(b, flags, "G9903_DMI_CROSS_ADX25_CNC", 0.05, 0.10, skip_last_hour=True)


def _aroon(h, l, n=14):
    """Aroon up / down (0-100) over the n + 1 bars ending at each bar."""
    N = len(h)
    up, dn = np.full(N, np.nan), np.full(N, np.nan)
    for j in range(n, N):
        wh, wl = h[j - n:j + 1], l[j - n:j + 1]
        since_hi = int(np.argmax(wh[::-1]))                   # bars since the highest high (0 = this bar; latest on ties)
        since_lo = int(np.argmin(wl[::-1]))
        up[j] = 100.0 * (n - since_hi) / n
        dn[j] = 100.0 * (n - since_lo) / n
    return up, dn


def g99_04(m, B, p, cache):
    """Ep 15 (01:15, 03:20): Aroon Up crossing above Aroon Down on daily bars (Streak's default 14); 5% / 12% (03:42)."""
    b = B[1]
    up, dn = _aroon(np.asarray(b.h, float), np.asarray(b.l, float), 14)
    return _streak(b, _xup(up, dn), "G9904_AROON_UP_CROSS_CNC", 0.05, 0.12)


# ═══ G79-02 / G79-03 In The Money by Zerodha (Sandeep Rao, Ep 9): Donchian's two trend rules on daily bars (long) -
# the 20-day channel breakout with the lower band as the stop, and the 5 / 20 SMA crossover ═══════════════════════════

def _g79_bands(b):
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    up_prior = I.prior_highest(h, 20)                      # the 20 days before the bar (a close can exceed it)
    lo_incl = np.full(len(l), np.nan)
    if len(l) >= 20:
        lo_incl[19:] = np.lib.stride_tricks.sliding_window_view(l, 20).min(axis=1)   # the band at each close
    return up_prior, lo_incl


def g79_02(m, B, p, cache):
    """05:00: a close above the 20-day high goes long, the stop is the lower band (the 20-day low)."""
    b = B[1]
    c = np.asarray(b.c, float)
    up, lo = _g79_bands(b)
    out = []
    for j in np.flatnonzero(_xup(c, up)):
        j = int(j)
        if np.isfinite(lo[j]) and lo[j] < c[j]:
            out.append(sig(b, j, 1, float(lo[j]), "G7902_DONCHIAN20_BREAKOUT_LONG"))
    return sorted_out(out)


def g79_02_x(m, B, p, cache):
    b = B[1]
    _, lo = _g79_bands(b)
    return XExits(target_r=None, trail=("level", b, lo, np.full(len(b.c), np.nan)))     # the lower band rises


def _g79_smas(b):
    c = np.asarray(b.c, float)
    return sma(c, 5), sma(c, 20)


def g79_03(m, B, p, cache):
    """05:18: the 5-day SMA crossing above the 20-day SMA is an uptrend: long; 10% protective stop for sizing."""
    b = B[1]
    c = np.asarray(b.c, float)
    s5, s20 = _g79_smas(b)
    return sorted_out([sig(b, int(j), 1, float(c[j]) * 0.90, "G7903_SMA5_20_CROSS_LONG")
                       for j in np.flatnonzero(_xup(s5, s20))])


def g79_03_x(m, B, p, cache):
    b = B[1]
    s5, s20 = _g79_smas(b)
    with np.errstate(invalid="ignore"):
        below = np.nan_to_num(s5, nan=np.inf) < np.nan_to_num(s20, nan=-np.inf)
    return XExits(target_r=None, xbars=b, xlong=below, xshort=np.zeros(len(b.c), bool))   # out on the cross back


def g96_03(m, B, p, cache):
    return _g96_nr(m, B, cache, 4, "G9603_NR4")


def g96_04(m, B, p, cache):
    return _g96_nr(m, B, cache, 7, "G9604_NR7")


def _2r_x(m, B, p, cache):
    return XExits(target_r=2.0)


def g89_05_x(m, B, p, cache):
    b = B[1]
    trail = _g89_bb(m, B, cache)[1]
    return XExits(target_r=None, trail=("level", b, trail, np.full(len(b.c), np.nan)))   # 27:51: trail to the swing low


# ═══ G86-02 Motilal Oswal: the RSI (14) 50 line on daily bars (long) - in when RSI crosses 50 from below, out when it
# crosses 50 from above; no price stop in the video (a 10% protective stop for the desk's sizing) ══════════════════════

def g86_02(m, B, p, cache):
    """02:37: enter when RSI (14) crosses 50 from below (the daily close at which it does; buy at the next open)."""
    b = B[1]
    c = np.asarray(b.c, float)
    n = len(c)
    r = rsi(c, 14)
    liq = np.asarray(getattr(m, "liquid", np.ones(n, bool)), bool)
    return sorted_out([sig(b, int(j), 1, float(c[j]) * 0.90, "G8602_RSI14_CROSS_50_LONG")
                       for j in np.flatnonzero(_xup(r, np.full(n, 50.0))) if j >= 28 and liq[j]])


def g86_02_x(m, B, p, cache):
    """02:37: out at the next open after a daily close with RSI (14) below 50 (it has crossed 50 from above)."""
    b = B[1]
    r = rsi(np.asarray(b.c, float), 14)
    return XExits(target_r=None, xbars=b, xlong=r < 50.0, xshort=np.zeros(len(b.c), bool))


# ═══ G90-03 / G90-04 Samco (Vishal Malkan): the 5 Star RSI swing - monthly (grandfather) and weekly (father) RSI above 60,
# the daily RSI (son) near 40; a stop-buy over that daily candle, stop under it, out when the daily RSI reaches 60 (long) ═══

_G90_WARM_MONTHS = 15        # completed months before a G90-03 signal counts: the least a monthly RSI (14) needs (14 changes);
                             # the desk keeps ~383 daily sessions a stock (~18 months), so a longer warm-up would never come
_G90_WARM_WEEKS = 30         # completed weeks before a G90-04 signal counts (the weekly RSI (14)'s warm-up, ~150 sessions)


def _period_rsi(c, key, n: int = 14):
    """Per daily bar: RSI (n, Wilder's smoothing as sj_lib.rsi) of the period closes (weeks or months by key), the current
    period counted with its close so far (the chart as it stands that evening), and the number of completed periods."""
    N = len(c)
    out, done = np.full(N, np.nan), np.zeros(N, np.int64)
    a = 1.0 / n
    su = sd = 0.0
    prev = None                                             # the close of the last completed period
    k = 0
    for j in range(N):
        if j > 0 and key[j] != key[j - 1]:                  # the period of j-1 is complete: fold in its close
            x = float(c[j - 1])
            d = 0.0 if prev is None else x - prev
            su, sd = (1.0 - a) * su + a * max(d, 0.0), (1.0 - a) * sd + a * max(-d, 0.0)
            prev = x
            k += 1
        done[j] = k
        if prev is None:
            continue
        d = float(c[j]) - prev
        tu, td = (1.0 - a) * su + a * max(d, 0.0), (1.0 - a) * sd + a * max(-d, 0.0)
        out[j] = 100.0 if td == 0 else 100.0 - 100.0 / (1.0 + tu / td)
    return out, done


def _g90_gfs(m, B, cache, monthly: bool, setup: str):
    """03:09-03:36: the daily RSI (14) from 38 to 42 ('near 40') while the weekly RSI (14) - and for the grandfather
    version the monthly RSI (14) - is above 60: a stop-buy at that candle's high for the next session, stop at its low."""
    b = B[1]
    h, lo, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    n = len(c)
    dates = np.asarray(m.date, "datetime64[D]")[np.asarray(b.day, np.int64)]
    rw, nw = _period_rsi(c, (dates.astype(np.int64) + 3) // 7)
    rm, nmo = _period_rsi(c, dates.astype("datetime64[M]").astype(np.int64))
    rd = rsi(c, 14)
    liq = np.asarray(getattr(m, "liquid", np.ones(n, bool)), bool)
    out = []
    for j in range(n):
        if not liq[j] or (nmo[j] < _G90_WARM_MONTHS if monthly else nw[j] < _G90_WARM_WEEKS):
            continue
        if not (38.0 <= rd[j] <= 42.0 and rw[j] > 60.0 and (rm[j] > 60.0 or not monthly)):
            continue
        if h[j] > lo[j]:
            out.append(sig(b, j, 1, float(lo[j]), setup, entry_stop=float(h[j]), expire_k=int(b.i1[min(j + 1, n - 1)])))
    return sorted_out(out)


def g90_03(m, B, p, cache):
    return _g90_gfs(m, B, cache, True, "G9003_GFS_RSI_MONTHLY_WEEKLY_60_DAILY_40_LONG")


def g90_04(m, B, p, cache):
    return _g90_gfs(m, B, cache, False, "G9004_FS_RSI_WEEKLY_60_DAILY_40_LONG")


def g90_03_x(m, B, p, cache):
    """03:36: the target is the daily RSI back up to 60: out at the next open after the first daily close at 60 or above."""
    b = B[1]
    r = rsi(np.asarray(b.c, float), 14)
    return XExits(target_r=None, xbars=b, xlong=r >= 60.0, xshort=np.zeros(len(b.c), bool))


g90_04_x = g90_03_x


# ═══ G80-05 Upstox (Anish Singh Thakur): Supertrend (10, 3) with the 50 EMA on daily bars (long) - in when both agree, out
# on a daily close below the Supertrend line (a 2% protective stop under the line for the desk's sizing) ═══════════════

def _g80_05_lines(m, B, cache):
    b = B[1]
    line, dirn = ctx(m, B, 1, cache).supertrend(10, 3.0)
    return b, np.asarray(line, float), np.asarray(dirn, int), ema(np.asarray(b.c, float), 50)


def g80_05(m, B, p, cache):
    """08:35-08:43: buy only when the daily close is above the 50 EMA and the Supertrend (10, 3) is on buy - the first close
    with both after a close without both - at the next open (14:12-14:27: a closing indicator, no entry before the close);
    a protective stop 2% under that day's Supertrend line (the video's stop is the line on a closing basis, 10:59)."""
    b, line, dirn, e50 = _g80_05_lines(m, B, cache)
    c = np.asarray(b.c, float)
    n = len(c)
    liq = np.asarray(getattr(m, "liquid", np.ones(n, bool)), bool)
    both = np.isfinite(line) & np.isfinite(e50) & (dirn == 1) & (c > e50)
    return sorted_out([sig(b, j, 1, float(line[j]) * 0.98, "G8005_SUPERTREND_EMA50_DAILY_LONG")
                       for j in range(60, n) if both[j] and not both[j - 1] and liq[j] and line[j] < c[j]])


def g80_05_x(m, B, p, cache):
    """09:34-09:50, 10:59: held while the Supertrend stays green; out at the next open after a daily close below its line."""
    b, line, dirn, _ = _g80_05_lines(m, B, cache)
    return XExits(target_r=None, xbars=b, xlong=dirn == -1, xshort=np.zeros(len(b.c), bool))


# ═══ G80-06 Upstox (Anish Singh Thakur): Supertrend (10, 3) with the 200 EMA on 15-minute Bank Nifty candles (intraday,
# both sides) - in when both agree, the stop at the Supertrend line, 1:2 ═════════════════════════════════════════════════

def _g80_06_lines(m, B, cache):
    b = B[15]
    line, dirn = ctx(m, B, 15, cache).supertrend(10, 3.0)
    return b, np.asarray(line, float), np.asarray(dirn, int), ema(np.asarray(b.c, float), 200)


def g80_06(m, B, p, cache):
    """11:44-13:45 (his chart: Bank Nifty, 16:04): long when a 15-minute close is above the 200 EMA with the Supertrend
    (10, 3) on buy, short when it is below with the Supertrend on sell - the first complete candle with both after one
    without - at the next open; the stop at the Supertrend line (04:28); target 1:2 (12:30); candles ending by 14:45."""
    b, line, dirn, e200 = _g80_06_lines(m, B, cache)
    c = np.asarray(b.c, float)
    ok = np.isfinite(line) & np.isfinite(e200)
    up = ok & (dirn == 1) & (c > e200)
    dn = ok & (dirn == -1) & (c < e200)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        for j in js:
            t0 = int(b.ist0[j])
            if t0 + 15 > L.LAST_ENTRY:
                break
            if j < 200 or int(m.ist[int(b.i1[j])]) != t0 + 14:   # the 200 EMA's warm-up; a complete candle (one-minute rows)
                continue
            if up[j] and not up[j - 1] and line[j] < c[j]:
                out.append(sig(b, j, 1, float(line[j]), "G8006_SUPERTREND_EMA200_15M_LONG"))
            elif dn[j] and not dn[j - 1] and line[j] > c[j]:
                out.append(sig(b, j, -1, float(line[j]), "G8006_SUPERTREND_EMA200_15M_SHORT"))
    return sorted_out(out)


# ═══ G90-07 Samco (Vivek Gadodia): Bank Nifty hourly RSI (5) above 70 with RSI (14) above 50, out when RSI (5) falls
# under 55; long only, positional (held overnight); no price stop in the video (a 2% protective stop for sizing) ═══════

def _g90_07_hours(m, cache):
    """Bank Nifty's hourly candles on the NSE grid (09:15, 10:15 ... 15:15) and a flag for each complete one (its last
    one-minute row is the hour's last, or 15:29 for the 15:15 part-hour)."""
    b = L.sbars(m, 60, cache)
    t0 = np.asarray(b.ist0, np.int64)
    last = np.asarray(m.ist, np.int64)[np.asarray(b.i1, np.int64)]
    return b, last == np.minimum(t0 + 60, T(15, 30)) - 1


def g90_07(m, B, p, cache):
    """03:40-03:51, 09:05-09:14, 12:47-12:59: on a complete hourly candle, RSI (5) above 70 with RSI (14) above 50 buys
    at the next open (entries and exits only once the hourly candle closes, chapter 10:29); long only (08:12)."""
    b, done = _g90_07_hours(m, cache)
    c = np.asarray(b.c, float)
    r5, r14 = rsi(c, 5), rsi(c, 14)
    return sorted_out([sig(b, j, 1, float(c[j]) * 0.98, "G9007_RSI5_70_RSI14_50_HOURLY_LONG", info={"stop_frac": 0.02})
                       for j in range(28, len(c)) if done[j] and r5[j] > 70.0 and r14[j] > 50.0])


def g90_07_x(m, B, p, cache):
    """03:51, 18:14: out at the next open after a complete hourly candle closing with RSI (5) below 55; no target."""
    b, done = _g90_07_hours(m, cache)
    r5 = rsi(np.asarray(b.c, float), 5)
    return XExits(target_r=None, xbars=b, xlong=done & (r5 < 55.0), xshort=np.zeros(len(b.c), bool))


# ═══ G98-05 / 06 / 08 / 09 AlgoBulls with Alice Blue (Ajay Deokar): simple moving averages of 5, 13 and 27
# fifteen-minute closes - the 5 crossing up through the 13 and the 27 buys, crossing down through the 13 and the 27
# sells; out (and reversed) on the opposite signal. NIFTY with a 50-point trailing stop from the first profit:
# positional, both sides, as his NIFTY futures (G98-05), and his intraday allowance (G98-08); NSE stocks intraday, both
# sides (G98-06), and the stock long as a short-term swing held across sessions (G98-09). Changed on 13 Dec after the
# independent reviews (post_F; post_G: the sell needs both averages, as his 27 October 14:30 sell), before any deploy ═══

_G98_PROT_PTS = 250.0           # the NIFTY books' protective stop in points (about 1%): the video gives no starting stop


def _g98_states(m, B, cache):
    """The 15-minute candles and, at each one's close: up = the 5 above both the 13 and the 27, dn = the 5 below both the
    13 and the 27 (the mirror of the buy: his 27 October 14:30 sell, 17:18 / 18:27, is the first such close on NIFTY's
    data), ok = all three known. Simple averages of the closes (10:23: the 5-day line is the average of the last five
    days' prices), continuous across sessions as on his chart (09:53: 5, 13 and 27)."""
    key = ("g98_states",)
    if key not in cache:
        b = B[15]
        c = np.asarray(b.c, float)
        s5, s13, s27 = sma(c, 5), sma(c, 13), sma(c, 27)
        ok = np.isfinite(s5) & np.isfinite(s13) & np.isfinite(s27)
        with np.errstate(invalid="ignore"):
            up = ok & (s5 > s13) & (s5 > s27)
            dn = ok & (s5 < s13) & (s5 < s27)
        cache[key] = (b, up, dn, ok)
    return cache[key]


def _g98_signals(m, B, cache, tag, stop_of, info, last_entry=L.LAST_ENTRY, sides=(1, -1)):
    """14:01-14:18, 17:26-17:39: on a complete 15-minute candle (ending by last_entry; None = any candle, the 15:15
    candle's order filling at the next session's 09:15 open in an overnight book), the 5 above both the 13 and the 27
    when it was not at the candle before buys at the next open; 16:14-16:29 (and his 27 October 14:30 sell): the 5 below
    both when it was not sells short (only the sides named)."""
    b, up, dn, ok = _g98_states(m, B, cache)
    c = np.asarray(b.c, float)
    t0s = np.asarray(b.ist0, np.int64)
    ist = np.asarray(m.ist, np.int64)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        a, z = int(m.d0[d]), int(m.d1[d])
        step = int(ist[a + 1] - ist[a]) if z - a >= 2 else 5          # minutes between rows: 1 (index), 5 (stocks)
        for j in js:
            t0 = int(t0s[j])
            if last_entry is not None and t0 + 15 > last_entry:
                break
            if j < 1 or not ok[j - 1] or int(ist[int(b.i1[j])]) + step != t0 + 15:
                continue                                              # a complete candle, the averages known before it
            if up[j] and not up[j - 1] and 1 in sides:
                out.append(sig(b, j, 1, stop_of(c[j], 1), tag + "_LONG", info=dict(info)))
            elif dn[j] and not dn[j - 1] and -1 in sides:
                out.append(sig(b, j, -1, stop_of(c[j], -1), tag + "_SHORT", info=dict(info)))
    return sorted_out(out)


def g98_05(m, B, p, cache):
    """NIFTY, his chart (17:08 the 15-minute chart), positional as all his NIFTY trades (17:26-18:52: the 26 October
    13:15 buy held to the 27 October 14:30 sell, that short to 1 November): any complete candle may signal (the record is
    overnight, no square-off); a protective stop 250 points from the actual fill (it sizes the trade and closes it if
    reached before the trail takes over)."""
    return _g98_signals(m, B, cache, "G9805_SMA5_13_27_NIFTY15",
                        lambda px, s: float(px) - s * _G98_PROT_PTS, {"stop_dist": _G98_PROT_PTS}, last_entry=None)


def g98_05_x(m, B, p, cache):
    """18:14, 18:59: out at the next open after a 15-minute close with the opposite condition (the reversal's order fills
    there: the record's reverse=True); 17:56: from the first point of profit the stop trails 50 points behind the best
    price since entry (1 / 250 and 50 / 250 of the 250-point stop); no target (G98-05 is held across sessions, G98-08
    goes out at 15:10)."""
    b, up, dn, _ = _g98_states(m, B, cache)
    return XExits(target_r=None, xbars=b, xlong=dn, xshort=up,
                  trail=("dist_r", 1.0 / _G98_PROT_PTS, 50.0 / _G98_PROT_PTS))


def g98_08(m, B, p, cache):
    """His intraday allowance (17:39 'kept for intraday, it works too'): G98-05's signals on candles ending by 14:45, the
    same 250-point protective stop; the record squares off at 15:10."""
    return _g98_signals(m, B, cache, "G9808_SMA5_13_27_NIFTY15_INTRADAY",
                        lambda px, s: float(px) - s * _G98_PROT_PTS, {"stop_dist": _G98_PROT_PTS})


g98_08_x = g98_05_x


def g98_06(m, B, p, cache):
    """NSE stocks (his Reliance, SBI and ICICI Bank examples, 35:08-40:33): the same signals; a protective stop 2% from
    the fill (the video gives no stop for stocks; it sizes the trade and closes it if reached - wide, so the opposite
    signal stays the exit)."""
    return _g98_signals(m, B, cache, "G9806_SMA5_13_27_STOCK15",
                        lambda px, s: float(px) * (1 - s * 0.02), {"stop_frac": 0.02})


def g98_06_x(m, B, p, cache):
    """Out (and reversed) at the next open after a 15-minute close with the opposite condition; no target; out at 15:10."""
    b, up, dn, _ = _g98_states(m, B, cache)
    return XExits(target_r=None, xbars=b, xlong=dn, xshort=up)


def g98_09(m, B, p, cache):
    """The stock long as a short-term swing (36:45; his SBI buy of 1 November held two days, 37:55-38:12): the buy signal
    on any complete 15-minute candle (the 15:15 candle's order fills at the next session's 09:15 open), long only; a
    protective stop 2% from the fill (the video gives none; it sizes the trade and closes it if reached)."""
    return _g98_signals(m, B, cache, "G9809_SMA5_13_27_STOCK15_SWING_LONG",
                        lambda px, s: float(px) * (1 - s * 0.02), {"stop_frac": 0.02}, last_entry=None, sides=(1,))


def g98_09_x(m, B, p, cache):
    """18:59: out at the next open after a 15-minute close with the 5 below both the 13 and the 27 (the sell signal); no
    reversal (long only), no target; held across sessions."""
    b, up, dn, _ = _g98_states(m, B, cache)
    return XExits(target_r=None, xbars=b, xlong=dn, xshort=np.zeros(len(dn), bool))


RECORDS = [
    dict(sid="G76-01", name="EMA 200 / EMA 20 trend pullback on 5 minutes: after a close at or below the 20 EMA, a green candle back above it with EMA 20 over a rising EMA 200 (mirror short under a falling one), stop 2 ATR (14), 1:2, entries 09:20-14:00",
         fn=g76_01, ex=g76_01_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Dhan", video="FqKZ1-I2__4",
         module="intraday-stocks"),
    dict(sid="G76-04", name="NIFTY 50 stock after a contraction day (previous body at most 1%) closed above R1 and the previous day's high: a 5-minute red pullback candle, then a green close above its open; stop 0.1% under the red candle (under the 09:15 candle too when that is a doji), 1:2, cost at 1:1, entries to 13:30 (mirror below S1 and the previous low)",
         fn=g76_04, ex=g76_04_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Dhan (Mukul Choudhary masterclass)",
         video="-qcLABNY9sA", module="intraday-stocks"),
    dict(sid="G78-04", name="Varsity EMA 50 / 100 crossover on daily bars (long): buy the next open after the 50 EMA closes above the 100 EMA, sell the next open after it falls below; no target, 15% protective stop for sizing",
         fn=g78_04, ex=g78_04_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Zerodha Varsity", video="810jmf7drFw",
         module="premium-strategies"),
    dict(sid="G80-01", name="Intraday RSI (14) divergence on 5 minutes: a low under (or within 0.1% of) the last swing low with a higher RSI, one of the two at or below 30 (mirror at 70); stop-buy 0.2% over the candle's high for the next candle, stop 0.2% under its low, 1:1",
         fn=g80_01, ex=g80_01_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Upstox", video="Dpg3q-HX3EM",
         module="intraday-stocks"),
    dict(sid="G81-02", name="EMA 3 / 30 cross on 5-minute index bars: after the cross, the first big candle or hammer (shooting star) on its side sets a stop-entry beyond it for the next candle; out on the opposite cross; 1% protective stop for sizing; entries 09:20-14:45",
         fn=g81_02, ex=g81_02_x, markets=_IDX, tfs=(5,), limits=_MANY(3), chan="Angel One", video="QdmMGUwafMQ",
         module="index-intraday"),
    dict(sid="G82-01", name="Ichimoku on daily bars (long): after a close at or under the Kijun (26), two closes in a row above it with the future cloud bullish (span A over span B), the close over the Tenkan (9) over the Kijun, the Tenkan rising over 5 sessions and the close not below the plotted cloud; buy the next open, stop at the Kijun, trailed up with it (to the Tenkan while the Kijun is flat); no target",
         fn=g82_01, ex=g82_01_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="ICICI Direct (Dinesh Nagpal webinar)",
         video="SWAgEZo8rBM", module="premium-strategies"),
    dict(sid="G82-03", name="Streak bullish engulfing at the 21 EMA (CNC, one-hour candles, NIFTY 50 stocks): after a red hour, a green hour opening below its close and closing above its open, low under the EMA 21 and close above; buy, stop 4%, target 12%, held overnight",
         fn=g82_03, ex=_cnc_x, markets=("NSE15",), tfs=(15,), limits=Limits(99, False, False), chan="ICICI Direct (Streak webinar)",
         video="cWwgLD1sbFI", module="intraday-stocks", overnight=True),
    dict(sid="G83-02", name="Kotak opening range, cash version (15 minutes): a fresh close beyond the 09:15 candle's range on volume over the 10-candle mean, a stop-entry at that candle's high (low) for two candles, stop at its other end, half at 1R then cost, the rest out on a close 0.05% beyond the previous candle; two stops end the day",
         fn=g83_02, ex=g83_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(99, False, False, 2),
         chan="Kotak Stockshaala (Jyoti Budhia)", video="I11ndE7vh1I", module="intraday-stocks"),
    dict(sid="G84-01", name="SMA 50 / 200 positive crossover on daily bars (long): buy the next open after the 50 closes above the 200, the stop at the SMA 200 and trailed up with it; no target",
         fn=g84_01, ex=g84_01_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="HDFC Securities (Sonali Palande)",
         video="hI1HWDPtvro", module="premium-strategies"),
    dict(sid="G89-02", name="40 SMA pullback (daily, long): above the SMA 40 with higher swing lows, a day touching the SMA, then a stop-buy at the first swing high after it (one-bar swings); stop the latest swing low, trailed up under each red day followed by a green day; target 2 x (risk + Rs 2)",
         fn=g89_02, ex=_g89_trail_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="TradeSmart", video="e5-S4IhDCv4",
         module="premium-strategies"),
    dict(sid="G89-03", name="40 SMA pullback (daily, long), the beginners' exit: the same entry and trailed swing-low stop as G89-02, target 6%",
         fn=g89_03, ex=_g89_trail_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="TradeSmart", video="e5-S4IhDCv4",
         module="premium-strategies"),
    dict(sid="G89-04", name="Lower Bollinger Band (20, 2) pierce, then the latest swing high crossed (daily, long, one-bar swings): stop 0.1% under the latest swing low, target 6%",
         fn=g89_04, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="TradeSmart", video="-h04bjdenQg",
         module="premium-strategies"),
    dict(sid="G89-05", name="Lower Bollinger Band (20, 2) pierce, then the latest swing high crossed (daily, long, one-bar swings): stop 0.1% under the latest swing low, trailed to each new swing low; no target",
         fn=g89_05, ex=g89_05_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="TradeSmart", video="-h04bjdenQg",
         module="premium-strategies"),
    dict(sid="G87-03", name="Moving-average channel pullback (daily, long): channel = SMA 20 of the highs and of the lows, rising; in a higher-high higher-low trend (judged up to the 20-session peak) a pullback closing below the channel (still a higher low), then a close back above it; stop-buy at that day's high for 3 sessions, stop the pullback's low, target the low plus twice the peak-to-valley move, out after two closes below the channel",
         fn=g87_03, ex=g87_03_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="5paisa (Ashwani Gujral)",
         video="SoQi6HsL0Nw", module="premium-strategies"),
    dict(sid="G87-08", name="Pivot trend rejection, the sell side (NIFTY, 5 minutes): with the daily pivot below yesterday's and the day before's, a red candle reaching the pivot and closing below it sells at the next open; stop R1, half at S1, the stop moved to S2 once S2 is reached (no fixed target); at most two a day (the second only after a stop); out at 15:10",
         fn=g87_08, ex=g87_08_x, markets=("NIFTY",), tfs=(5,), limits=Limits(2), chan="5paisa (Ashwani Gujral)",
         video="WqFAlUw5e-Q", module="index-intraday"),
    dict(sid="G90-02", name="Monthly / weekly pivot momentum on 15 minutes (long, held overnight): above the previous month's and week's pivots, a fresh 15-minute close above the monthly R1 with the Supertrend (10, 3) up buys the next open (entries to 14:45); out on a 15-minute close through the Supertrend, half at 1:2 then cost; 1% protective stop beyond the Supertrend line",
         fn=g90_02, ex=g90_02_x, markets=("NSE15",), tfs=(15,), limits=_ONE, chan="Samco (Yogesh Nanda)", video="DvnJhyrtJrc",
         module="intraday-stocks", overnight=True),
    dict(sid="G96-01", name="Open = high / open = low (NIFTY 50 stocks under Rs 10,000): the 09:15-09:20 candle's open at its high sells, at its low buys, at 09:20; stop and target 1% each (Rs 100 on Rs 10,000); out at 15:00",
         fn=g96_01, ex=_cnc_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Tradetron", video="rBa3JaZ9VRE",
         module="intraday-stocks", clock=("ist", 15 * 60 - 1)),
    dict(sid="G96-05", name="Inside bar on 15 minutes (NIFTY 50 stocks): the 09:30 candle inside the 09:15 candle, a stop-buy at the first candle's high and a separate stop-sell at its low from 09:45, one long and one short a day (a stopped side reverses into the other), stop at the other end, target the high (low) plus (minus) the range (1:1); out at 15:10",
         fn=g96_05, ex=_cnc_x, markets=("NSE15",), tfs=(15,), limits=_MANY(2), chan="Tradetron", video="PCu_JwqWRrY",
         module="intraday-stocks"),
    dict(sid="G96-06", name="Inside bar on 15 minutes (NIFTY 50 stocks), the 1:2 variant: the entries, the one-per-direction rule and the stops of G96-05, target the high (low) plus (minus) twice the first candle's range",
         fn=g96_06, ex=_cnc_x, markets=("NSE15",), tfs=(15,), limits=_MANY(2), chan="Tradetron", video="PCu_JwqWRrY",
         module="intraday-stocks"),
    dict(sid="G98-04", name="First-candle retest on 5-minute index bars: a green (red) first candle, a later green (red) candle closing back from its low (high), buy (sell) at the next open, stop 0.02% beyond that level, target the first candle's high (low); one a day",
         fn=g98_04, ex=_cnc_x, markets=_IDX, tfs=(5,), limits=_ONE, chan="AlgoBulls (price action webinar)",
         video="Un4Xz1cvFH4", module="index-intraday"),
    dict(sid="G99-01", name="Streak swing high (CNC, daily): the close crossing above the highest high of the previous 10 days, stop 6%, target 14% from the fill (long)",
         fn=g99_01, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Streak", video="te7cuuLIZes",
         module="premium-strategies"),
    dict(sid="G99-02", name="Streak upper Bollinger Band breakout (CNC, daily): the close crossing above the upper band (20, 2), stop 5%, target 10% from the fill (long)",
         fn=g99_02, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Streak", video="oJxdcI18y3o",
         module="premium-strategies"),
    dict(sid="G99-03", name="Streak ADX (CNC, one-hour candles): +DI crossing above -DI with ADX (14) above 25, stop 5%, target 10% from the fill, held overnight (long)",
         fn=g99_03, ex=_cnc_x, markets=("NSE15",), tfs=(15,), limits=Limits(99, False, False), chan="Streak",
         video="7G-unB7dvsM", module="intraday-stocks", overnight=True),
    dict(sid="G99-04", name="Streak Aroon (CNC, daily): Aroon Up (14) crossing above Aroon Down, stop 5%, target 12% from the fill (long)",
         fn=g99_04, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Streak", video="kK4OguJJqpI",
         module="premium-strategies"),
    dict(sid="G79-02", name="Donchian 20-day channel breakout (daily, long): a close above the highest high of the 20 days before, the stop at the lower band (the 20-day low), trailed as it rises; no target",
         fn=g79_02, ex=g79_02_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="In The Money by Zerodha (Sandeep Rao)",
         video="6TfL7S8gmKk", module="premium-strategies"),
    dict(sid="G79-03", name="Donchian 5 / 20 SMA crossover (daily, long): buy the next open after the 5-day SMA crosses above the 20-day, sell after it crosses back below; 10% protective stop for sizing",
         fn=g79_03, ex=g79_03_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="In The Money by Zerodha (Sandeep Rao)",
         video="6TfL7S8gmKk", module="premium-strategies"),
    dict(sid="G96-03", name="NR4 breakout (cash stocks, intraday): the session after the day with the narrowest range of 4, a stop-buy at its high and a stop-sell at its low (one cancels the other), stop at the other end, 2R; out at 15:10",
         fn=g96_03, ex=_2r_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Tradetron", video="jTERs7D_Mok",
         module="intraday-stocks"),
    dict(sid="G96-04", name="NR7 breakout (cash stocks, intraday): the session after the day with the narrowest range of 7, a stop-buy at its high and a stop-sell at its low (one cancels the other), stop at the other end, 2R; out at 15:10",
         fn=g96_04, ex=_2r_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Tradetron", video="jTERs7D_Mok",
         module="intraday-stocks"),
    dict(sid="G86-02", name="RSI (14) 50 line (daily, long): buy the next open after RSI crosses above 50, sell the next open after a close with RSI back below 50; a 10% protective stop (it also closes the trade if reached); no target",
         fn=g86_02, ex=g86_02_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Motilal Oswal", video="k_El3ptcPg8",
         module="premium-strategies"),
    dict(sid="G90-04", name="Father-son RSI swing (daily, long): weekly RSI (14) above 60 (no monthly condition), a daily candle closing with RSI 38-42; stop-buy at its high for the next session, stop at its low, out the next open after a daily close with RSI at 60 or above",
         fn=g90_04, ex=g90_04_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Samco (Vishal Malkan)", video="bHiJHmt1Gek",
         module="premium-strategies"),
    # added 7 Dec, after list G's release (22:12): each needs its own deploy and start
    dict(sid="G80-05", name="Supertrend (10, 3) with the 50 EMA (daily, long): buy the next open after the first close above the 50 EMA with the Supertrend on buy; out the next open after a daily close below the Supertrend line; a protective stop 2% under the line (it sizes the trade and also closes it if reached); no target",
         fn=g80_05, ex=g80_05_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Upstox (Anish Singh Thakur)",
         video="UEa7HmzMXC4", module="premium-strategies"),
    dict(sid="G80-06", name="Supertrend (10, 3) with the 200 EMA on 15-minute Bank Nifty candles: the first close above (below) the 200 EMA with the Supertrend on buy (sell) enters at the next open, stop at the Supertrend line, 1:2; candles ending by 14:45, out at 15:10",
         fn=g80_06, ex=_2r_x, markets=("BANKNIFTY",), tfs=(15,), limits=_MANY(2), chan="Upstox (Anish Singh Thakur)",
         video="UEa7HmzMXC4", module="index-intraday"),
    dict(sid="G90-07", name="Bank Nifty hourly RSI (Vivek Gadodia): on a complete hourly candle RSI (5) above 70 with RSI (14) above 50 buys the next open; out the next open after an hourly close with RSI (5) under 55; long only, held overnight; a protective stop 2% under the fill (it sizes the trade and also closes it if reached)",
         fn=g90_07, ex=g90_07_x, markets=("BANKNIFTY",), tfs=(60,), limits=Limits(99, False, False), chan="Samco (Vivek Gadodia)",
         video="4KBfuVY8pok", module="index-intraday", overnight=True),
    # added 13 Dec, after list G's release (Whisper transcript of YR-wTKO7avk): each needs an independent review and its
    # own deploy and start
    dict(sid="G98-05", name="AlgoBulls moving averages (Ajay Deokar) on NIFTY's 15-minute candles, positional: simple averages of 5, 13 and 27 closes; the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, at the next open; out and reversed at the next open after the opposite signal; from the first point of profit the stop trails 50 points behind the best price, before that a 250-point protective stop; held across sessions to the opposite signal, the trail or the protective stop (no square-off)",
         fn=g98_05, ex=g98_05_x, markets=("NIFTY",), tfs=(15,), limits=_MANY(99),
         chan="AlgoBulls (moving average webinar, Ajay Deokar)", video="YR-wTKO7avk", module="index-intraday", reverse=True,
         overnight=True),
    dict(sid="G98-06", name="AlgoBulls moving averages (Ajay Deokar) on NSE stocks' 15-minute candles: simple averages of 5, 13 and 27 closes; the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, at the next open; out and reversed at the next open after the opposite signal; a 2% protective stop (it sizes the trade and closes it if reached); entries to 14:45, out at 15:10",
         fn=g98_06, ex=g98_06_x, markets=("NSE15",), tfs=(15,), limits=_MANY(99),
         chan="AlgoBulls (moving average webinar, Ajay Deokar)", video="YR-wTKO7avk", module="intraday-stocks", reverse=True),
    dict(sid="G98-08", name="AlgoBulls moving averages (Ajay Deokar) on NIFTY's 15-minute candles, intraday: G98-05's signals on candles ending by 14:45 (the 5 newly above both the 13 and the 27 buys, newly below both the 13 and the 27 sells short, next open); out and reversed on the opposite signal; from the first point of profit the stop trails 50 points behind the best price, before that a 250-point protective stop; out at 15:10",
         fn=g98_08, ex=g98_08_x, markets=("NIFTY",), tfs=(15,), limits=_MANY(99),
         chan="AlgoBulls (moving average webinar, Ajay Deokar)", video="YR-wTKO7avk", module="index-intraday", reverse=True),
    dict(sid="G98-09", name="AlgoBulls moving averages (Ajay Deokar) on NSE stocks' 15-minute candles, the long as a short-term swing: the 5 newly above both the 13 and the 27 buys at the next open (any candle; the 15:15 candle's order at the next 09:15 open); out at the next open after a close with the 5 below both the 13 and the 27; a 2% protective stop (it sizes the trade and closes it if reached); long only, held across sessions",
         fn=g98_09, ex=g98_09_x, markets=("NSE15",), tfs=(15,), limits=Limits(99, False, False),
         chan="AlgoBulls (moving average webinar, Ajay Deokar)", video="YR-wTKO7avk", module="intraday-stocks", overnight=True),
]

# INACTIVE (lead, 7 Dec): the paper desk's NSE daily pool holds only ~383 sessions a stock (23 May 2025 on; at least 260),
# so a look-back of years can never be computed there. G88-01..03 need the 200 / 400 SMAs of the daily and the weekly
# bars (~8 years of history): blocked, the records kept here (no account) until the desk keeps that much history.
INACTIVE = [
    dict(sid="G88-01", name="Short-term breakout (daily): the first daily close above a high made 3-12 months before (a 52-week high), above the daily and weekly SMA 200 / 400 with the 200 over the 400, bought on the retest of that high (a limit at it left for a year); stop 5%, target 15% (1:3)",
         fn=g88_01, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Alice Blue (Navneet Pujari)",
         video="eflLXIx2x8k", module="premium-strategies"),
    dict(sid="G88-02", name="Medium / long-term breakout (weekly): the first weekly close above a high made 1-5 years before, above the daily and weekly SMA 200 / 400 with the 200 over the 400, bought on the retest of that high (a limit at it left for a year); stop 15%, target 45% (1:3)",
         fn=g88_02, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Alice Blue (Navneet Pujari)",
         video="eflLXIx2x8k", module="premium-strategies"),
    dict(sid="G88-03", name="Multi-year breakout (monthly): the first monthly close above a high made 5+ years before, above the daily and weekly SMA 200 / 400 with the 200 over the 400, bought on the retest of that high (a limit at it left for a year); stop 25%, target 75% (1:3)",
         fn=g88_03, ex=_cnc_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Alice Blue (Navneet Pujari)",
         video="eflLXIx2x8k", module="premium-strategies"),
    # G90-03 (lead, 7 Dec): a monthly RSI (14) needs years of monthly closes; on the desk's ~18 months the value would not
    # be the chart's. The method runs as G90-04 (weekly-daily).
    dict(sid="G90-03", name="5 Star grandfather-father-son RSI swing (daily, long): monthly and weekly RSI (14) above 60, a daily candle closing with RSI 38-42; stop-buy at its high for the next session, stop at its low, out the next open after a daily close with RSI at 60 or above",
         fn=g90_03, ex=g90_03_x, markets=("NSED",), tfs=(1,), limits=_ONE, chan="Samco (Vishal Malkan)", video="bHiJHmt1Gek",
         module="premium-strategies"),
]
