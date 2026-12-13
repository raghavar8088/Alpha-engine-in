"""List G block G2 (channels 26-50 of the owner's first 100-channel Indian list: Trading With Vivek, Siddharth Bhanushali,
Sunil Minglani, MarketGurukul, Neeraj Joshi, Pushkar Raj Thakur, Trade with Purab, Learning Markets With Manish, Stock
Burner, Gautam Jha, Harsh Bhagat, Apna Trader, Price Lesson Hindi, PKR Trading, Ayush Thakur, IITian Trader, P R Sundar,
Trend Trader Karan, Vijay Thakkar, Kunal Saraogi, Nooresh Merani, Ashish Kyal, Abhijit Paul, Malkansview, Vishal Mehta):
the coded methods. The A-rules of each card (cards/<video>.txt) are this code; sg_spec_w2.py lists every video picked
and every method not coded. Markets: NSE5 / NSE15 (the desk's NSE stock pool on 5- or 15-minute rows; 30- / 60-minute
candles from sj_lib.sbars on the NSE grid), NSED (NSE daily bars, long only, overnight), NIFTY / BANKNIFTY (index points
on one-minute rows). Intraday books are out at 15:10 unless a record says otherwise; nothing reads a candle beyond the
one it signals on."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "youtube_v2_stocks_2026_12"))

import numpy as np  # noqa: E402

import sj_lib as L  # noqa: E402
from sj_lib import T, Limits, XExits, ctx, ema, green, red, rsi, sig, sma, sorted_out, body, rng, I, YI, Z  # noqa: E402,F401


# ── daily (NSED) helpers ─────────────────────────────────────────────────────────────────────────────────────────

def _d_shares(m, b):
    """Shares traded per daily row, estimated as the row's traded value over its typical price (NSED rows carry the
    bhavcopy value; their vol is a placeholder), or None when the market has no value."""
    val = getattr(m, "value", None)
    if val is None:
        return None
    val = np.asarray(val, float)[np.asarray(b.i0, int)]
    with np.errstate(divide="ignore", invalid="ignore"):
        return val / ((np.asarray(b.h, float) + np.asarray(b.l, float) + np.asarray(b.c, float)) / 3.0)


def _d_liquid(m, n):
    return np.asarray(getattr(m, "liquid", np.ones(n, bool)), bool)


# ═══ G27-01 / G27-02 Siddharth Bhanushali: HVC (high-volume candle) - at the 44 SMA, or on a 20-session breakout ═══

def _g27_hvc(m, b, cache):
    """Per daily candle: green, with volume at least twice the mean volume of the 20 sessions before it."""
    key = ("g27_hvc",)
    if key not in cache:
        n = len(b.c)
        vol = _d_shares(m, b)
        out = np.zeros(n, bool)
        if vol is not None:
            for j in range(20, n):
                prior = vol[j - 20:j]
                if (np.all(np.isfinite(prior)) and np.isfinite(vol[j]) and np.mean(prior) > 0
                        and vol[j] >= 2.0 * float(np.mean(prior)) and b.c[j] > b.o[j]):
                    out[j] = True
        cache[key] = out
    return cache[key]


def _g27(m, B, cache, where, setup):
    """An HVC that passes where(j): a stop-buy at its high valid for the next 3 sessions, stop at its low; a new
    signal only once the previous order has filled or lapsed (its 3 sessions are over)."""
    b = B[1]
    n = len(b.c)
    hvc = _g27_hvc(m, b, cache)
    liq = _d_liquid(m, n)
    out = []
    last = -10
    for j in range(45, n):
        if j - last <= 3 or not (hvc[j] and liq[j]) or not where(j):
            continue
        if not b.h[j] > b.l[j]:
            continue
        out.append(sig(b, j, 1, float(b.l[j]), setup, entry_stop=float(b.h[j]), expire_k=int(b.i1[min(j + 3, n - 1)])))
        last = j
    return sorted_out(out)


def g27_01(m, B, p, cache):
    b = B[1]
    c = np.asarray(b.c, float)
    s44 = sma(c, 44)

    def near(j):
        return bool(np.isfinite(s44[j]) and b.l[j] <= 1.01 * s44[j] and c[j] > s44[j])
    return _g27(m, B, cache, near, "G27_01_HVC_44SMA_LONG")


def g27_02(m, B, p, cache):
    b = B[1]
    hi = np.asarray(b.h, float)

    def brk(j):
        return bool(j >= 20 and b.c[j] > float(np.max(hi[j - 20:j])))
    return _g27(m, B, cache, brk, "G27_02_HVC_BREAKOUT20_LONG")


def g27_01_x(m, B, p, cache):
    return XExits(target_r=2.0, max_hold=10)


g27_02_x = g27_01_x


# ═══ G27-04 Siddharth Bhanushali: 2MA - after the 44 SMA crosses above the 200 SMA, the first support on the 44 (daily) ═══

def g27_04(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    c = np.asarray(b.c, float)
    s44, s200 = sma(c, 44), sma(c, 200)
    liq = _d_liquid(m, n)
    out = []
    armed = False
    for j in range(206, n):
        if not (np.isfinite(s44[j]) and np.isfinite(s200[j]) and np.isfinite(s44[j - 1]) and np.isfinite(s200[j - 1])):
            continue
        if s44[j] <= s200[j]:
            armed = False                                  # back at or below the 200: the cross is gone
            continue
        if s44[j - 1] <= s200[j - 1]:
            armed = True                                   # the cross: the stock joins the watch list
            continue
        if not armed:
            continue
        if not (b.c[j] > b.o[j] and b.l[j] <= 1.01 * s44[j] and c[j] > s44[j]):
            continue                                       # not yet the first support on the 44
        armed = False                                      # the first support uses the cross up
        rising = s44[j] > s44[j - 5] and s200[j] > s200[j - 5]
        if rising and liq[j] and b.h[j] > b.l[j]:
            out.append(sig(b, j, 1, float(b.l[j]), "G27_04_2MA_FIRST_44_SUPPORT_LONG", entry_stop=float(b.h[j]),
                           expire_k=int(b.i1[min(j + 3, n - 1)])))
    return sorted_out(out)


def g27_04_x(m, B, p, cache):
    return XExits(target_r=5.0, partial_at_r=3.0, partial_be=False)


# ── intraday helpers ─────────────────────────────────────────────────────────────────────────────────────────────

def _rowlen(m) -> int:
    """Minutes per row: index markets (NIFTY, BANKNIFTY) have one-minute rows, the NSE stock pool five-minute rows."""
    return 1 if m.name in ("NIFTY", "BANKNIFTY") else 5


def _done(m, b, j) -> bool:
    """Candle j of b is complete (its last row is the candle's last)."""
    return int(m.ist[int(b.i1[j])]) == int(b.ist0[j]) + int(b.tf) - _rowlen(m)


def _last_row_by(m, b, js, minute):
    """The last row of the last candle of js (indices into b) that ends by `minute` IST, or None."""
    k = None
    for j in js:
        if int(b.ist0[j]) + int(b.tf) <= minute:
            k = int(b.i1[j])
        else:
            break
    return k


def _shooting_star(b, j) -> bool:
    """Upper wick at least twice the body, lower wick no longer than the body."""
    o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
    if not h > l:
        return False
    bd = abs(c - o)
    up, lo = h - max(o, c), min(o, c) - l
    return up > 0 and up >= 2.0 * bd and lo <= bd


# ═══ G29-01 MarketGurukul: R2 rejection - a failed close above R2, then a shooting star; short to the R1-R2 midpoint ═══

def g29_01(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        pv = L.floor_pivots(*(float(x) for x in ph))
        r1, r2 = float(pv["R1"]), float(pv["R2"])
        m4 = (r1 + r2) / 2.0
        js = L.days(b, d)
        for j in js[1:]:
            if int(b.ist0[j]) + 15 > L.LAST_ENTRY:
                break
            if not _done(m, b, j):
                continue
            k = j - 1
            if not (b.h[k] >= r2 and b.c[k] < r2):
                continue                                    # the candle before pierced R2 and failed to close above it
            if not (b.h[j] >= r2 * (1 - 0.0025) and b.c[j] < r2 and _shooting_star(b, j)):
                continue
            stop = max(float(b.h[k]), float(b.h[j]))
            out.append(sig(b, j, -1, stop, "G29_01_R2_FAIL_SHOOTING_STAR_SHORT", target_px=m4))
            break
    return sorted_out(out)


def g29_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ G31-02 Pushkar Raj Thakur (Anant Ladha): 10 EMA trigger candle - a red daily candle above the line, its high broken ═══

def g31_02(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    c = np.asarray(b.c, float)
    e10 = ema(c, 10)
    liq = _d_liquid(m, n)
    out = []
    for j in range(11, n):
        if not (liq[j] and np.isfinite(e10[j]) and np.isfinite(e10[j - 1])):
            continue
        if not (b.c[j] < b.o[j] and b.l[j] > e10[j] and c[j - 1] > e10[j - 1]):
            continue                                       # a red candle above the 10 EMA, not touching it, in an uptrend
        out.append(sig(b, j, 1, float(e10[j]), "G31_02_EMA10_RED_TRIGGER_LONG", entry_stop=float(b.h[j]),
                       expire_k=int(b.i1[min(j + 1, n - 1)])))
    return sorted_out(out)


def g31_02_x(m, B, p, cache):
    """The stop is the moving 10 EMA line (13:59, 14:35, 20:25): after each daily close it rises to that day's EMA value
    from the next session (never lowered), so a touch of the line exits; a close below the line has touched it too."""
    b = B[1]
    c = np.asarray(b.c, float)
    return XExits(target_r=3.0, trail=("level", b, ema(c, 10), np.full(len(c), np.nan)))


# ═══ G33-06 Learning Markets With Manish: the golden cross on daily stocks - the 50 EMA crossing above the 200 EMA, held
# until a daily close below the 50 EMA (no price stop in the video: a 10% protective stop for the desk's sizing) ═══════════

_G33_06_FROM = 200      # daily bars of history before a cross counts: the 200 EMA's previous 200 candles (25:15); the desk
                        # keeps ~383 daily sessions a stock (23 May 2025 on), so the earlier 400-bar warm-up never came (lead, 7 Dec)


def g33_06(m, B, p, cache):
    """24:39-25:57: the daily 50 EMA crossing above the 200 EMA (the first close with the 50 above the 200 after a close
    with it not above), any stock; bought at the next open when that close is at or above the 50 EMA (26:02: the trade is
    held only while the daily close is not below it)."""
    b = B[1]
    n = len(b.c)
    c = np.asarray(b.c, float)
    e50, e200 = ema(c, 50), ema(c, 200)
    liq = _d_liquid(m, n)
    out = []
    for j in range(_G33_06_FROM, n):
        if not all(np.isfinite(x) for x in (c[j], e50[j], e200[j], e50[j - 1], e200[j - 1])):
            continue
        if e50[j] > e200[j] and not e50[j - 1] > e200[j - 1] and c[j] >= e50[j] and liq[j]:
            out.append(sig(b, j, 1, float(c[j]) * 0.90, "G33_06_EMA50_200_GOLDEN_CROSS_LONG"))
    return sorted_out(out)


def g33_06_x(m, B, p, cache):
    """26:02-26:07: out at the next open after a daily close below the 50 EMA; no target."""
    b = B[1]
    c = np.asarray(b.c, float)
    e50 = ema(c, 50)
    with np.errstate(invalid="ignore"):
        below = np.isfinite(e50) & (c < e50)
    return XExits(target_r=None, xbars=b, xlong=below, xshort=np.zeros(len(c), bool))


# ═══ G36-01 Harsh Bhagat: VRS - the first three 5-minute candles outside the Bollinger Band, a reversion to the bands ═══

def g36_01(m, B, p, cache):
    b = B[5]
    mid, up, lo = ctx(m, B, 5, cache).bollinger(20, 2.0)
    cxn = (p.get("ctx") or {}).get("sj_nifty")
    out = []
    for d in range(1, m.n_days):
        js = L.days(b, d)
        if len(js) < 4 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        j0, j1, j2 = js[0], js[1], js[2]
        if int(b.ist0[j1]) != T(9, 20) or int(b.ist0[j2]) != T(9, 25) or not all(_done(m, b, j) for j in (j0, j1, j2)):
            continue
        if not all(np.isfinite(up[j]) and np.isfinite(lo[j]) for j in (j0, j1, j2)):
            continue
        H1, L1 = float(b.h[j0]), float(b.l[j0])            # the stop: the 9:15 candle's high / low (14:54)
        T1, B1 = max(float(b.o[j0]), float(b.c[j0])), min(float(b.o[j0]), float(b.c[j0]))   # its body (his examples)
        if not (T1 > B1 and all(max(b.o[j], b.c[j]) <= T1 and min(b.o[j], b.c[j]) >= B1 for j in (j1, j2))):
            continue                                       # the 9:20 and 9:25 bodies inside the 9:15 candle's body (17:51)
        above = all(b.c[j] > up[j] for j in (j0, j1, j2))
        below = all(b.c[j] < lo[j] for j in (j0, j1, j2))
        if not (above or below):
            continue
        thr = 35.0                                         # NIFTY points
        if m.name != "NIFTY":                              # Bank Nifty: the same size in NIFTY's points, scaled
            nf = L.nifty_at(cxn, str(m.date[d]), T(9, 16))
            if nf is None or not nf[1] > 0:
                continue
            thr = 35.0 * float(b.o[j0]) / nf[1]
        k_exp = _last_row_by(m, b, js, T(11, 0))
        if k_exp is None or k_exp <= int(b.i1[j2]):
            continue
        half = float(mid[j2])
        mid1 = (T1 + B1) / 2.0                             # the body's 50% (his 69-point body, not the 136-point candle)
        if above:
            info = {"partial_px": half}
            if T1 - B1 <= thr:                             # the body's size against 35 points; the body's low breaks (26:37)
                out.append(sig(b, j2, -1, H1, "G36_01_VRS_ABOVE_BAND_LOW_BREAK_SHORT", entry_stop=B1, expire_k=k_exp, info=info))
            elif b.c[j2] < mid1:
                out.append(sig(b, j2, -1, H1, "G36_01_VRS_ABOVE_BAND_HALF_SHORT", entry_limit=mid1, expire_k=k_exp, info=info))
        else:
            info = {"partial_px": half}
            if T1 - B1 <= thr:
                out.append(sig(b, j2, 1, L1, "G36_01_VRS_BELOW_BAND_HIGH_BREAK_LONG", entry_stop=T1, expire_k=k_exp, info=info))
            elif b.c[j2] > mid1:
                out.append(sig(b, j2, 1, L1, "G36_01_VRS_BELOW_BAND_HALF_LONG", entry_limit=mid1, expire_k=k_exp, info=info))
    return sorted_out(out)


def g36_01_x(m, B, p, cache):
    b = B[5]
    _, up, lo = ctx(m, B, 5, cache).bollinger(20, 2.0)
    return XExits(target_r=None, partial_px=True, partial_be=False, tgt_level=(b, up, lo))


# ═══ G36-02 Harsh Bhagat: BIG BOX - a Bollinger squeeze, a close outside the band with RSI not stretched, RSI/MA exit ═══

def _bb_squeeze(m, B, tf, cache):
    """Per candle of B[tf]: the Bollinger (20, 2) width over its middle at or below the 20th percentile of its last 100
    candles (the candle itself included)."""
    key = ("g_bbsq", tf)
    if key not in cache:
        mid, up, lo = ctx(m, B, tf, cache).bollinger(20, 2.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            w = (up - lo) / mid
        sq = np.zeros(len(w), bool)
        for j in range(119, len(w)):
            win = w[j - 99:j + 1]
            win = win[np.isfinite(win)]
            if len(win) >= 80 and np.isfinite(w[j]):
                sq[j] = w[j] <= np.percentile(win, 20)
        cache[key] = sq
    return cache[key]


def _rsi_ma(m, B, tf, cache, n=14, k=14):
    """RSI (n) of B[tf]'s closes and its k-period simple average."""
    key = ("g_rsima", tf, n, k)
    if key not in cache:
        r = ctx(m, B, tf, cache).rsi(n)
        cache[key] = (r, sma(r, k))
    return cache[key]


def g36_02(m, B, p, cache):
    b = B[5]
    _, up, lo = ctx(m, B, 5, cache).bollinger(20, 2.0)
    r, _ = _rsi_ma(m, B, 5, cache)
    sq = _bb_squeeze(m, B, 5, cache)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        for j in js:
            if int(b.ist0[j]) + 5 > L.LAST_ENTRY:
                break
            if j < 125 or not _done(m, b, j) or not sq[j - 5:j + 1].any() or not np.isfinite(r[j]):
                continue
            if not (np.isfinite(up[j]) and np.isfinite(lo[j])):
                continue
            k = L.expire(b, j, 1, js)
            if k <= int(b.i1[j]):
                continue                                   # no next candle in the session
            if b.c[j] > b.o[j] and b.c[j] > up[j] and r[j] < 60:
                out.append(sig(b, j, 1, float(b.l[j]), "G36_02_BIGBOX_UP_LONG", entry_stop=float(b.h[j]), expire_k=k))
            elif b.c[j] < b.o[j] and b.c[j] < lo[j] and r[j] > 40:
                out.append(sig(b, j, -1, float(b.h[j]), "G36_02_BIGBOX_DOWN_SHORT", entry_stop=float(min(b.o[j], b.c[j])),
                               expire_k=k))
    return sorted_out(out)


def g36_02_x(m, B, p, cache):
    b = B[5]
    r, ma = _rsi_ma(m, B, 5, cache)
    n = len(r)
    dn = np.zeros(n, bool)
    upx = np.zeros(n, bool)
    ok = np.isfinite(r[1:]) & np.isfinite(ma[1:]) & np.isfinite(r[:-1]) & np.isfinite(ma[:-1])
    dn[1:] = ok & (r[1:] < ma[1:]) & (r[:-1] >= ma[:-1])     # the RSI cuts its average from above
    upx[1:] = ok & (r[1:] > ma[1:]) & (r[:-1] <= ma[:-1])    # ... from below
    return XExits(target_r=None, xbars=b, xlong=dn, xshort=upx)


# ═══ G37-01 Apna Trader: Heikin Ashi + EMA 9/20/50 - the 9 EMA crosses both, the next candle closes beyond the line ═══

def _ha(m, B, tf, cache):
    """Heikin Ashi (open, close, high, low) of B[tf]."""
    key = ("g_ha", tf)
    if key not in cache:
        b = B[tf]
        ho, hc = YI.heikin_ashi(b)
        hh = np.maximum(np.asarray(b.h, float), np.maximum(ho, hc))
        hl = np.minimum(np.asarray(b.l, float), np.minimum(ho, hc))
        cache[key] = (ho, hc, hh, hl)
    return cache[key]


def g37_01(m, B, p, cache):
    """Crossover candle j (the 9 EMA newly above both the 20 and the 50; below both for shorts): the line is its Heikin
    Ashi high (low). Only the next candle k is checked (07:14, his live short 12:15-13:02): a green (red) HA candle with
    no wick on its far side whose HA close is beyond the line is bought (sold) at its close - the next row's open; the
    stop is the crossover candle's HA low (high), the candle before the entry candle."""
    b = B[5]
    cx = ctx(m, B, 5, cache)
    e9, e20, e50 = cx.ema(9), cx.ema(20), cx.ema(50)
    ho, hc, hh, hl = _ha(m, B, 5, cache)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        for i in range(len(js) - 1):
            j, k = js[i], js[i + 1]                        # the crossover candle and the next one (the entry candle)
            if int(b.ist0[k]) + 5 > L.LAST_ENTRY:
                break
            if j < 60 or not (_done(m, b, j) and _done(m, b, k)):
                continue
            if not all(np.isfinite(x) for x in (e9[j], e20[j], e50[j], e9[j - 1], e20[j - 1], e50[j - 1])):
                continue
            up_now, up_before = e9[j] > max(e20[j], e50[j]), e9[j - 1] > max(e20[j - 1], e50[j - 1])
            dn_now, dn_before = e9[j] < min(e20[j], e50[j]), e9[j - 1] < min(e20[j - 1], e50[j - 1])
            if up_now and not up_before and hc[k] > ho[k] and hl[k] >= ho[k] and hc[k] > hh[j]:
                out.append(sig(b, k, 1, float(hl[j]), "G37_01_HA_EMA9_CROSS_NEXT_CLOSE_LONG"))
            elif dn_now and not dn_before and hc[k] < ho[k] and hh[k] <= ho[k] and hc[k] < hl[j]:
                out.append(sig(b, k, -1, float(hh[j]), "G37_01_HA_EMA9_CROSS_NEXT_CLOSE_SHORT"))
    return sorted_out(out)


def g37_01_x(m, B, p, cache):
    b = B[5]
    _, _, hh, hl = _ha(m, B, 5, cache)
    return XExits(target_r=None, trail=("level", b, hl, hh))


# ═══ G39-01 PKR Trading: a morning reversal candle at a level (previous close, day's open, Bank Nifty 500s), 40 points ═══

def _g39_shape(b, j, side) -> bool:
    """A reversal candle for `side`: a pin bar (the wick on the trade's far side at least twice the body, the other wick
    no longer than the body), a marubozu of the trade's colour (body at least 80% of the range) or an indecision candle
    (body at most 25% of the range)."""
    o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
    rg = h - l
    if not rg > 0:
        return False
    bd = abs(c - o)
    up, lo = h - max(o, c), min(o, c) - l
    if side > 0:
        pin = lo > 0 and lo >= 2 * bd and up <= bd
        maru = c > o and bd >= 0.8 * rg
    else:
        pin = up > 0 and up >= 2 * bd and lo <= bd
        maru = c < o and bd >= 0.8 * rg
    return pin or maru or bd <= 0.25 * rg


def g39_01(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        js = L.days(b, d)
        if len(js) < 3 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        pc, op = float(ph[2]), float(b.o[js[0]])
        for i in range(1, len(js) - 1):
            j, k = js[i], js[i + 1]                        # the reversal candle and its confirmation
            if int(b.ist0[k]) + 5 > T(12, 0):
                break
            if not (_done(m, b, j) and _done(m, b, k)):
                continue
            levels = [pc, op]
            if m.name == "BANKNIFTY":                     # his psychological 500 / 1000 levels
                base = np.floor(float(b.c[j]) / 500.0) * 500.0
                levels += [base, base + 500.0]
            got = None
            for lv in levels:
                if not lv > 0:
                    continue
                near_lo = lv * (1 - 0.0005) <= b.l[j] <= lv * (1 + 0.0005)
                near_hi = lv * (1 - 0.0005) <= b.h[j] <= lv * (1 + 0.0005)
                # price must come to the level from the trade's side: a candle crossing it is a breakout (03:33)
                if (near_lo and b.c[j] >= lv and min(float(b.o[j]), float(b.c[j - 1])) >= lv and _g39_shape(b, j, 1)
                        and b.c[k] > b.h[j] and (b.h[k] - max(b.o[k], b.c[k])) <= abs(b.c[k] - b.o[k])):
                    got = sig(b, k, 1, min(lv, float(b.l[j])) * (1 - 0.0005), "G39_01_SUPPORT_REVERSAL_LONG")
                    break
                if (near_hi and b.c[j] <= lv and max(float(b.o[j]), float(b.c[j - 1])) <= lv and _g39_shape(b, j, -1)
                        and b.c[k] < b.l[j] and (min(b.o[k], b.c[k]) - b.l[k]) <= abs(b.c[k] - b.o[k])):
                    got = sig(b, k, -1, max(lv, float(b.h[j])) * (1 + 0.0005), "G39_01_RESISTANCE_REVERSAL_SHORT")
                    break
            if got is not None:
                out.append(got)
                break                                      # one trade a day
    return sorted_out(out)


def g39_01_x(m, B, p, cache):
    return XExits(target_r=None, target_abs=40.0)


def _sess_fractals(h, l, k=2):
    """Swing points of one session's candles: a high above the highs of the k candles on each side of it (a low below
    their lows); the flag at s is known once candle s + k has closed, and is read only from there."""
    n = len(h)
    sh = np.zeros(n, bool)
    sl = np.zeros(n, bool)
    for s in range(k, n - k):
        sh[s] = h[s] > max(np.max(h[s - k:s]), np.max(h[s + 1:s + k + 1]))
        sl[s] = l[s] < min(np.min(l[s - k:s]), np.min(l[s + 1:s + k + 1]))
    return sh, sl


# ═══ G39-07 PKR Trading: the market-structure dual trap (5-minute index) - after a break of structure, a change of
# character that price undoes within a few candles, confirmed by a 30-minute long-wick rejection; stop beyond the trap's
# extreme, 2R ══════════════════════════════════════════════════════════════════════════════════════════════════════════

_G39_FEW = 6                                               # 'a few candles' after the change of character (A-rule)


def _g39_rejection(b30, q, side) -> bool:
    """30-minute candle q swept the candle before it and closed back inside that candle's range with a long wick (11:04-
    11:28): for a long, candle q - 1 red, q's low under its low, q's close within its high-low range and q's lower wick
    at least half of q's own range; for a short the mirror (q - 1 green, q's high over its high, a long upper wick)."""
    o, h, l, c = (float(x) for x in (b30.o[q], b30.h[q], b30.l[q], b30.c[q]))
    po, ph, pl, pc = (float(x) for x in (b30.o[q - 1], b30.h[q - 1], b30.l[q - 1], b30.c[q - 1]))
    rg = h - l
    if not (rg > 0 and pl <= c <= ph):
        return False
    if side > 0:
        return pc < po and l < pl and (min(o, c) - l) >= 0.5 * rg
    return pc > po and h > ph and (h - max(o, c)) >= 0.5 * rg


def g39_07(m, B, p, cache):
    """Per session, on 5-minute candles: a close above the latest swing high makes the structure bullish (a break of
    structure), a close below the latest swing low bearish. A close below the latest swing low while bullish is a change
    of character (CHoCH) down. If within 6 candles a candle closes back above that swing low (the CHoCH level) while the
    30-minute candle holding the trap's low (the lowest low from the CHoCH candle on) is complete and is a long lower-wick
    rejection that swept the red candle before it, buy at the next open; stop 0.05% under the trap's low; 2R (13:32-14:33).
    The short is the mirror (14:47-16:55)."""
    b = B[5]
    b30 = L.sbars(m, 30, cache)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 8 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        a, n = js[0], len(js)
        h = np.asarray(b.h[a:a + n], float)
        lw = np.asarray(b.l[a:a + n], float)
        c = np.asarray(b.c[a:a + n], float)
        sh, sl = _sess_fractals(h, lw, 2)
        last_sh = last_sl = np.nan
        sh_live = sl_live = False                          # the latest swing high / low not yet broken by a close
        trend = 0                                          # +1 after a close above a swing high, -1 after one below a swing low
        pend = None                                        # (the trade's side, the CHoCH level, the CHoCH candle)
        for i in range(n):
            j = a + i
            if not _done(m, b, j):
                break
            s = i - 2                                      # a swing point is known two candles after it
            if s >= 2:
                if sh[s]:
                    last_sh, sh_live = float(h[s]), True
                if sl[s]:
                    last_sl, sl_live = float(lw[s]), True
            if pend is not None:
                side, lvl, ic = pend
                if i - ic > _G39_FEW:
                    pend = None
                elif int(b.ist0[j]) + 5 <= L.LAST_ENTRY and (c[i] - lvl) * side > 0:
                    r = ic + int(np.argmin(lw[ic:i + 1]) if side > 0 else np.argmax(h[ic:i + 1]))
                    ext = float(lw[r] if side > 0 else h[r])   # the trap's extreme: its swing low (high)
                    q = int(np.searchsorted(b30.i1, int(b.i1[a + r]), "left"))   # the 30-minute candle holding it
                    if (1 <= q < len(b30.c) and int(b30.day[q]) == int(b30.day[q - 1]) == int(b.day[j])
                            and int(b30.i1[q]) <= int(b.i1[j]) and _done(m, b30, q) and _g39_rejection(b30, q, side)):
                        out.append(sig(b, j, side, ext * (1 - side * 0.0005),
                                       "G39_07_DUAL_TRAP_LONG" if side > 0 else "G39_07_DUAL_TRAP_SHORT"))
                        pend = None
            if sh_live and c[i] > last_sh:
                sh_live = False
                if trend < 0:
                    pend = (-1, last_sh, i)                # a CHoCH up after a bearish break: the buyers may be the trapped
                trend = 1
            elif sl_live and c[i] < last_sl:
                sl_live = False
                if trend > 0:
                    pend = (1, last_sl, i)                 # a CHoCH down after a bullish break: the sellers may be the trapped
                trend = -1
    return sorted_out(out)


def g39_07_x(m, B, p, cache):
    return XExits(target_r=2.0)                            # 'the nearest swing or twice the stop' (14:28): twice the stop


# ═══ G39-08 PKR Trading: the parabolic-break fade (5-minute index) - three strong same-colour candles close through a
# level (the previous close, the day's open, Bank Nifty's 500s); the first close back across it, on a strong candle of the
# other colour, is traded; stop 0.05% beyond the level, target the nearest swing ═════════════════════════════════════════

def _strong(b, j, side) -> bool:
    """A strong candle of the side's colour (12:06 'straang kaindals'): green (red for side -1), its body at least half
    of its high-low range."""
    o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
    rg = h - l
    return rg > 0 and (c - o) * side > 0 and abs(c - o) >= 0.5 * rg


def _g39_08_levels(m, pc, op, c0, c1) -> list:
    """The levels a close from c0 to c1 may have crossed: the previous close and the day's open (both indices), and for
    Bank Nifty every multiple of 500 between the two closes."""
    out = [pc, op]
    if m.name == "BANKNIFTY":
        k = float(np.ceil(min(c0, c1) / 500.0) * 500.0)
        while k <= max(c0, c1):
            out.append(k)
            k += 500.0
    return out


def g39_08(m, B, p, cache):
    """Per session on 5-minute candles: a parabolic break is a candle closing through a level after closing on the other
    side, it and the two candles before it all strong candles of the break's colour (09:37, 12:06). The breakout is not
    traded (09:46); the first later close back across the level is: if that candle is a strong candle of the other colour
    (10:56, 12:33), sell (buy) at the next open, stop 0.05% beyond the level (12:38), target the nearest swing low (high)
    (12:40): the session's latest swing low (high) beyond the fade candle's close known by then; none, no trade."""
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        js = L.days(b, d)
        if len(js) < 6 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        pc, op = float(ph[2]), float(b.o[js[0]])
        a, n = js[0], len(js)
        h = np.asarray(b.h[a:a + n], float)
        lw = np.asarray(b.l[a:a + n], float)
        c = np.asarray(b.c[a:a + n], float)
        sh, sl = _sess_fractals(h, lw, 2)
        brk = None                                         # the live parabolic break: (its side, the level)
        for i in range(n):
            j = a + i
            if not _done(m, b, j) or int(b.ist0[j]) + 5 > L.LAST_ENTRY:
                break
            if brk is not None:
                bs, lv = brk
                if (c[i] - lv) * bs < 0:                   # the first close back across the level
                    brk = None
                    side = -bs
                    if _strong(b, j, side):
                        tpx = None                         # the latest swing low (high) beyond the close, known by now
                        for s in range(i - 2, 1, -1):
                            if side < 0 and sl[s] and lw[s] < c[i]:
                                tpx = lw[s]
                                break
                            if side > 0 and sh[s] and h[s] > c[i]:
                                tpx = h[s]
                                break
                        if tpx is not None:
                            out.append(sig(b, j, side, lv * (1 - side * 0.0005),
                                           "G39_08_PARABOLIC_FADE_LONG" if side > 0 else "G39_08_PARABOLIC_FADE_SHORT",
                                           target_px=float(tpx)))
                    continue
            if i >= 2:
                for bs in (1, -1):
                    if not all(_strong(b, a + x, bs) for x in (i - 2, i - 1, i)):
                        continue
                    for lv in _g39_08_levels(m, pc, op, float(c[i - 1]), float(c[i])):
                        if lv > 0 and ((c[i - 1] <= lv < c[i]) if bs > 0 else (c[i - 1] >= lv > c[i])):
                            brk = (bs, float(lv))
                            break
    return sorted_out(out)


def g39_08_x(m, B, p, cache):
    return XExits(target_r=None)                           # the target is the nearest swing (each signal's target_px)


# ═══ G40-04 Ayush Thakur: the beginner trap system - in a daily buying trend, an intraday selling swing of lower lows, ═══
# ═══ then a higher low and a break of the swing high; the seller-trap candle's high bought, stop the recent swing low, 1:2 ═══

def g40_04(m, B, p, cache):
    """Long only, NSE stocks on 5-minute candles (the video's NIFTY futures need volume the desk's index rows lack). A session
    trades when the previous daily close is above the 9-session SMA of the daily closes (the daily buying trend). Swing
    points are session fractals (2 candles each side, known 2 candles later). The selling swing: a swing low that is the
    session's lowest so far (so below the 09:15 candle's low; SL1; a lower swing low replaces it and starts over). SH1: the
    first swing high after SL1. The break: a close above SH1. The higher low: a swing low after SL1 that is above it.
    After the break and the higher low, a red candle with more volume than the candle before is a seller trap: a stop-buy
    Rs 0.05 above its high, placed one candle at a time for up to the next 3 candles and only for candles starting before
    14:45, cancelled once a candle trades under its stop; the stop at the lowest low since the latest swing low (the recent
    swing low). A trap whose risk is above 3 ATR (14) of the 5-minute candles is skipped (the 'average-size' stop). After a
    skipped, expired or cancelled trap the setup re-arms: the next trap needs a new close above the highest high since the
    break (the market again in higher-high creation, 08:10). Review decisions of 13 Dec applied."""
    b = B[5]
    dc = L.daily(m, cache)[3]
    vol = L.bar_vol(m, b, cache)
    atr = ctx(m, B, 5, cache).atr(14)
    out = []
    for d in range(10, m.n_days):
        x = np.asarray(dc[d - 9:d], float)
        if not np.all(np.isfinite(x)) or not dc[d - 1] > float(np.mean(x)):
            continue
        js = L.days(b, d)
        if len(js) < 8 or int(b.ist0[js[0]]) != T(9, 15):
            continue
        a0, n = js[0], len(js)
        before = [k for k in range(n) if int(b.ist0[a0 + k]) < L.LAST_ENTRY]
        if not before:
            continue
        last = before[-1]                               # the last candle an order may fill in (starts before 14:45)
        h, l = np.asarray(b.h[a0:a0 + n], float), np.asarray(b.l[a0:a0 + n], float)
        fh, fl = _sess_fractals(h, l, 2)
        sl1 = sl1_i = sh1 = brk = None
        hl = False
        last_sl = None                                  # the latest confirmed swing low (session index)
        order = None                                    # (trigger, stop, setup, re-placements left), live for this candle
        for q in range(n):
            j = a0 + q
            if order is not None:                       # the order placed on the candle before was live for this one
                tp, stop, left = order
                if h[q] >= tp:                          # it filled: one trade a day
                    break
                order = None
                if l[q] >= stop and left > 0 and q + 1 <= last:
                    out.append(sig(b, j, 1, stop, "G4004_SELLER_TRAP_HIGH_BREAK", entry_stop=tp,
                                   expire_k=L.expire(b, j, 1, js)))
                    order = (tp, stop, left - 1)
                elif brk is not None:                   # expired or cancelled: re-arm on a new higher high
                    sh1, brk = float(np.max(h[brk:q + 1])), None
            s = q - 2                                   # the fractal at s is known now
            if s >= 2:
                if fl[s]:
                    last_sl = s
                    if l[s] < float(np.min(l[:s])):
                        sl1, sl1_i, sh1, brk, hl = float(l[s]), s, None, None, False
                    elif sl1 is not None and s > sl1_i and l[s] > sl1:
                        hl = True
                if fh[s] and sl1 is not None and s > sl1_i and sh1 is None:
                    sh1 = float(h[s])
            if sl1 is None or sh1 is None:
                continue
            if brk is None:
                if b.c[j] > sh1:
                    brk = q
                continue
            if order is not None or not hl or q <= brk or q >= last:
                continue
            if not (b.c[j] < b.o[j] and q >= 1 and vol[j] > vol[j - 1]):
                continue
            if last_sl is None:
                continue
            stop = float(np.min(l[last_sl:q + 1]))
            tp = float(h[q]) + 0.05
            if not (tp > stop and np.isfinite(atr[j]) and tp - stop <= 3.0 * float(atr[j])):
                sh1, brk = float(np.max(h[brk:q + 1])), None     # skipped: wait for a new higher high
                continue
            out.append(sig(b, j, 1, stop, "G4004_SELLER_TRAP_HIGH_BREAK", entry_stop=tp, expire_k=L.expire(b, j, 1, js)))
            order = (tp, stop, 2)
    return sorted_out(out)


def g40_04_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ G44-01 Vijay Thakkar: trend-following swing - a 52-week closing high, then each close above the last swing-high close ═══
# INACTIVE (lead's review, 6 Dec): the video pauses the whole strategy while NIFTY or the Sensex is below its nearest swing
# low (15:37-15:58); the desk's NSE daily pass serves its books no NIFTY daily closes, so that pause is not coded here and
# the record sits in INACTIVE (no account) until it can be.

def _close_swings(c, k=3):
    """Swing points of the daily closes: a close above (below) the closes of the k sessions on each side of it; known
    k sessions after it (at row s + k), and used only from there."""
    n = len(c)
    sh = np.zeros(n, bool)
    sl = np.zeros(n, bool)
    for s in range(k, n - k):
        w = np.r_[c[s - k:s], c[s + 1:s + k + 1]]
        if not (np.isfinite(c[s]) and np.all(np.isfinite(w))):
            continue
        if c[s] > np.max(w):
            sh[s] = True
        elif c[s] < np.min(w):
            sl[s] = True
    return sh, sl


def g44_01(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    c = np.asarray(b.c, float)
    liq = _d_liquid(m, n)
    sh, sl = _close_swings(c, 3)
    out = []
    watch = False
    line = support = np.nan
    for j in range(250, n):
        s = j - 3
        if sh[s]:
            line = float(c[s])                             # the latest swing high's close: the line he draws
        if sl[s]:
            support = float(c[s])                          # the latest swing low's close
        if not np.isfinite(c[j]):
            continue
        if c[j] >= np.nanmax(c[j - 249:j + 1]):
            watch = True                                   # a 52-week (250-session) closing high: the stock is selected
        if watch and np.isfinite(support) and c[j] < support:
            watch = False                                  # its nearest swing low broken: no more swing trades in it
            continue
        if watch and liq[j] and np.isfinite(line) and np.isfinite(c[j - 1]) and c[j - 1] <= line < c[j]:
            out.append(sig(b, j, 1, float(c[j]) * 0.98, "G44_01_SWING_HIGH_CLOSE_BREAK_LONG",
                           info={"stop_frac": 0.02, "target_frac": 0.04}))
    return sorted_out(out)


def g44_01_x(m, B, p, cache):
    return XExits(target_r=None)                           # the 2% stop and the 4% target are fractions of the fill


# ═══ G44-02 Vijay Thakkar: weekly runaway gap - after a multi-year breakout, a weekly gap-up of 3% that stays open ═══

def _weeks(m, b):
    """Monday-Friday weeks of the daily rows: each week's first and last row, and the row at which it is known to be
    complete (its Friday; else the next week's first row; -1 while that is not in the data)."""
    d = m.date[np.asarray(b.i0, int)].astype("datetime64[D]").astype(np.int64)
    n = len(d)
    if n == 0:
        z = np.zeros(0, np.int64)
        return z, z, z
    wk = (d + 3) // 7                                      # 1970-01-05 was a Monday: weeks start on Mondays
    wd = (d + 3) % 7                                       # 0 = Monday ... 4 = Friday
    starts = np.flatnonzero(np.r_[True, wk[1:] != wk[:-1]])
    ends = np.r_[starts[1:], n] - 1
    done = np.full(len(starts), -1, np.int64)
    for w in range(len(starts)):
        if wd[ends[w]] == 4:
            done[w] = ends[w]
        elif w + 1 < len(starts):
            done[w] = starts[w + 1]
    return starts, ends, done


def g44_02(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    liq = _d_liquid(m, n)
    starts, ends, done = _weeks(m, b)
    W = len(starts)
    if W < 160:
        return []
    o = np.asarray(b.o, float)[starts]
    c = np.asarray(b.c, float)[ends]
    h = np.maximum.reduceat(np.asarray(b.h, float), starts)
    lo = np.minimum.reduceat(np.asarray(b.l, float), starts)
    out = []
    active = None                                          # the live breakout: (level, target, its week)
    for w in range(1, W):
        r = int(done[w])
        if r < 0:
            break
        if not all(np.isfinite(x) for x in (o[w], c[w], h[w], lo[w], c[w - 1], lo[w - 1])):
            continue
        if active is not None:
            lvl, tgt, wb = active
            if w - wb > 52:
                active = None                              # a gap only within a year of the breakout
            elif o[w] >= 1.03 * c[w - 1] and lo[w] > c[w - 1] and o[w] > lvl and liq[r]:
                out.append(sig(b, r, 1, float(lo[w - 1]), "G44_02_WEEKLY_RUNAWAY_GAP_LONG", target_px=float(tgt)))
            if active is not None and c[w] < lvl:
                active = None                              # a weekly close back under the old resistance: no breakout
        a = max(0, w - 260)
        seg = c[a:w]
        if len(seg) < 156 or not np.all(np.isfinite(seg)):
            continue
        k = a + len(seg) - 1 - int(np.argmax(seg[::-1]))   # the week of the highest close (the latest one if tied)
        res = float(c[k])
        if w - k >= 104 and c[w] > res:                    # a weekly close above a close at least two years old
            base = float(np.nanmin(lo[k:w]))
            active = (res, res + (res - base), w)          # the range from that close down to the base, added on top
    return sorted_out(out)


def g44_02_x(m, B, p, cache):
    return XExits(target_r=None)                           # the target is the range projection (each signal's target_px)


# ═══ G44-04 Vijay Thakkar: box swing - the pause after a run to a 52-week high, a stop-buy at the box top ═══

def g44_04(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    h = np.asarray(b.h, float)
    lw = np.asarray(b.l, float)
    c = np.asarray(b.c, float)
    liq = _d_liquid(m, n)
    out = []
    s = -1                                                 # the session that made the box top (a 52-week high)
    top = low = np.nan
    retest = False
    for j in range(251, n):
        if not (np.isfinite(h[j]) and np.isfinite(lw[j]) and np.isfinite(c[j])):
            s = -1
            continue
        if h[j] > np.nanmax(h[j - 250:j]):
            s, top, low, retest = j, float(h[j]), float(lw[j]), False   # a new 52-week high: a new box from here
        elif s >= 0:
            if c[j] < low:
                s = -1                                     # a close under the box's support: the trend is over
                continue
            low = min(low, float(lw[j]))
            if h[j] >= 0.99 * top:
                retest = True                              # the top tested again: a second resistance
        if s < 0:
            continue
        k = j - s + 1                                      # the box's sessions so far, the top's own included
        if k >= 4 and retest and liq[j]:
            out.append(sig(b, j, 1, float(lw[j]), "G44_04_BOX_TOP_BREAK_LONG", entry_stop=top * 1.0005,
                           expire_k=int(b.i1[min(j + 1, n - 1)]), target_px=top + (top - low)))
        if k >= 20:
            s = -1                                         # 20 sessions without a break: no longer the box
    return sorted_out(out)


def g44_04_x(m, B, p, cache):
    return XExits(target_r=None)                           # the target is the box's range above its top (target_px)


# ═══ G45-02 Kunal Saraogi: 3 Aces - a daily close 1% above the 15-day SMA, a 15-minute breakout above yesterday's VWAP;
# out on a 15-minute close below the previous day's VWAP ═══

def _g45_days(m, b, cache):
    """Per session d: the close and the session VWAP of its last 15-minute candle (NaN when it has none). Only earlier
    sessions than the one being traded are read."""
    key = ("g45_days", int(b.tf))
    if key not in cache:
        vw = L.vwap(m, b, cache)
        dc = np.full(m.n_days, np.nan)
        dv = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            js = L.days(b, d)
            if js:
                dc[d] = float(b.c[js[-1]])
                dv[d] = float(vw[js[-1]])
        cache[key] = (dc, dv)
    return cache[key]


def _g45_level(m, b, cache):
    """Per 15-minute candle of session d: the previous day's VWAP, i.e. session d - 1's VWAP at its last candle (06:42-
    07:23); NaN when unknown."""
    key = ("g45_level", int(b.tf))
    if key not in cache:
        _, dv = _g45_days(m, b, cache)
        lv = np.full(len(b.c), np.nan)
        for d in range(1, m.n_days):
            js = L.days(b, d)
            if js:
                lv[np.asarray(js, int)] = dv[d - 1]
        cache[key] = lv
    return cache[key]


def g45_02(m, B, p, cache):
    b = B[15]
    dc, dv = _g45_days(m, b, cache)
    h = np.asarray(b.h, float)
    out = []
    for d in range(16, m.n_days):
        prior = dc[d - 15:d]
        if not (np.all(np.isfinite(prior)) and np.isfinite(dv[d - 1])):
            continue
        pc, pv = float(dc[d - 1]), float(dv[d - 1])
        if not pc > 1.01 * float(np.mean(prior)):
            continue                                       # ace 1
        for j in L.days(b, d):
            if int(b.ist0[j]) >= T(15, 15):
                break                                      # the last candle's fill would fall on the next day
            if j < 25 or not np.all(np.isfinite(h[j - 25:j])):
                continue
            if b.c[j] > pv and b.c[j] > float(np.max(h[j - 25:j])):   # ace 2 (above yesterday's VWAP), ace 3 (breakout)
                out.append(sig(b, j, 1, pv * 0.99, "G45_02_THREE_ACES_LONG"))   # protective stop 1% under that VWAP
                break                                      # one a day
    return sorted_out(out)


def g45_02_x(m, B, p, cache):
    """Out at the next open after a 15-minute close below the previous day's VWAP (08:30-08:40; his exit candle 08:51),
    the level changing each session; no price stop is given, so a protective stop 1% under the level (raised each
    session when higher) exists only for the desk's sizing."""
    b = B[15]
    lv = _g45_level(m, b, cache)
    c = np.asarray(b.c, float)
    with np.errstate(invalid="ignore"):
        xl = np.isfinite(lv) & (c < lv)
    return XExits(target_r=None, xbars=b, xlong=xl, xshort=np.zeros(len(c), bool),
                  trail=("level", b, lv * 0.99, np.full(len(lv), np.nan)))


# ═══ G47-02 Ashish Kyal: Bollinger Bands + the three-candle rule - a failure at the outer band, then the reversal candle ═══

def _g47_rev(b):
    """The three-candle rule per candle: +1 when its high is above the prior high, its low above the prior low and its
    close above the prior high; -1 for the mirror (high and low below the prior ones, close below the prior low)."""
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    out = np.zeros(len(c), np.int8)
    if len(c) > 1:
        up = (h[1:] > h[:-1]) & (l[1:] > l[:-1]) & (c[1:] > h[:-1])
        dn = (h[1:] < h[:-1]) & (l[1:] < l[:-1]) & (c[1:] < l[:-1])
        out[1:][up] = 1
        out[1:][dn] = -1
    return out


def g47_02(m, B, p, cache):
    b = B[15]
    mid, upb, lob = ctx(m, B, 15, cache).bollinger(20, 2.0)
    rev = _g47_rev(b)
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    out = []
    for d in range(m.n_days):
        for j in L.days(b, d):
            if int(b.ist0[j]) + 15 > L.LAST_ENTRY:
                break
            if j < 21 or not _done(m, b, j):
                continue
            if not (np.isfinite(mid[j]) and np.isfinite(upb[j - 1]) and np.isfinite(lob[j - 1])):
                continue
            if rev[j] < 0 and h[j - 1] >= upb[j - 1] and c[j - 1] <= upb[j - 1] and c[j] > mid[j]:
                out.append(sig(b, j, -1, float(h[j]), "G47_02_BB_UPPER_FAILURE_REVERSAL_SHORT",
                               info={"partial_px": float(mid[j])}))
            elif rev[j] > 0 and l[j - 1] <= lob[j - 1] and c[j - 1] >= lob[j - 1] and c[j] < mid[j]:
                out.append(sig(b, j, 1, float(l[j]), "G47_02_BB_LOWER_FAILURE_REVERSAL_LONG",
                               info={"partial_px": float(mid[j])}))
    return sorted_out(out)


def g47_02_x(m, B, p, cache):
    b = B[15]
    _, upb, lob = ctx(m, B, 15, cache).bollinger(20, 2.0)
    rev = _g47_rev(b)
    return XExits(target_r=None, partial_px=True, partial_be=False, tgt_level=(b, upb, lob), xbars=b, xlong=rev < 0,
                  xshort=rev > 0)


RECORDS = [
    dict(sid="G27-01", name="HVC at the 44 SMA (daily): a green candle with at least twice the 20-session mean volume, its low "
         "within 1% of the 44 SMA and its close above it; stop-buy at its high for 3 sessions, stop its low, 2R, out after "
         "10 sessions (long)", fn=g27_01, ex=g27_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Siddharth Bhanushali", video="U5wgFHxSAvY", module="premium-strategies"),
    dict(sid="G27-02", name="HVC breakout (daily): a green candle with at least twice the 20-session mean volume closing above "
         "the 20-session high; stop-buy at its high for 3 sessions, stop its low, 2R, out after 10 sessions (long)",
         fn=g27_02, ex=g27_02_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Siddharth Bhanushali",
         video="U5wgFHxSAvY", module="premium-strategies"),
    dict(sid="G27-04", name="2MA (daily): after the 44 SMA crosses above the 200 SMA, the first green candle supported on the "
         "44 (low within 1%, close above) with both SMAs rising; stop-buy at its high for 3 sessions, stop its low, half at "
         "3R, the rest at 5R (long)", fn=g27_04, ex=g27_04_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Siddharth Bhanushali", video="V9taHnO0lBU", module="premium-strategies"),
    dict(sid="G29-01", name="R2 rejection (15-minute): a candle pierces the floor-pivot R2 and closes below it, the next is a "
         "shooting star near R2; sell at the next open, stop at the two candles' high, target the R1-R2 midpoint, out "
         "15:10 (short)", fn=g29_01, ex=g29_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="MarketGurukul",
         video="NrcAiwQDsl8", module="intraday-stocks"),
    dict(sid="G31-02", name="Anant Ladha's 10 EMA trigger candle (daily stocks): above the 10 EMA, a red candle not touching "
         "it; stop-buy at its high next session, the stop on the moving 10 EMA line (raised to each day's value), 3R (long)",
         fn=g31_02, ex=g31_02_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Pushkar Raj Thakur",
         video="YTPpjxP2PdQ", module="premium-strategies"),
    dict(sid="G33-06", name="Golden cross (daily stocks): buy the next open after the 50 EMA closes above the 200 EMA with the "
         "close at or above the 50 EMA; out at the next open after a daily close below the 50 EMA; no target, 10% protective "
         "stop for sizing (long)", fn=g33_06, ex=g33_06_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Learning Markets With Manish", video="ucTHmo3rsm4", module="premium-strategies"),
    dict(sid="G36-01", name="VRS (5-minute index): the 9:15, 9:20 and 9:25 candles close outside the Bollinger Band (20, 2) on "
         "one side, the last two bodies inside the first's body; a first body of up to 35 NIFTY points traded on its far "
         "end's break, a bigger one at its midpoint (orders to 11:00); stop the first candle's other end; half at the middle "
         "band, the rest at the opposite band", fn=g36_01, ex=g36_01_x, markets=("NIFTY", "BANKNIFTY"), tfs=(5,),
         limits=Limits(1), chan="Harsh Bhagat", video="tvZLKu6p0ig", module="index-intraday", needs=("sj_nifty",)),
    dict(sid="G36-02", name="BIG BOX (NIFTY 5-minute): after a Bollinger squeeze, a green close above the upper band with RSI "
         "(14) below 60 (a red close below the lower band with RSI above 40); a stop-entry at its high (body low) for the "
         "next candle; stop its other end; out when the RSI cuts its 14-period average against the trade",
         fn=g36_02, ex=g36_02_x, markets=("NIFTY",), tfs=(5,), limits=Limits(1), chan="Harsh Bhagat",
         video="X2rFNMIq4OU", module="index-intraday"),
    dict(sid="G37-01", name="Heikin Ashi + EMA 9/20/50 (5-minute stocks): after the 9 EMA crosses above (below) both the 20 "
         "and the 50, the next HA candle closing green (red), without a wick on its far side, beyond the crossover candle's "
         "HA high (low) is bought (sold) at its close; stop at the crossover candle's HA low (high), trailed under each "
         "candle; no target, out 15:20", fn=g37_01, ex=g37_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1),
         chan="Apna Trader", video="5uCiro18Ln4", module="intraday-stocks", clock=("ist", 15 * 60 + 19)),
    dict(sid="G39-01", name="Morning reversal candle at a level (5-minute index, to 12:00): price comes to the previous close, "
         "the day's open or a Bank Nifty 500-point level from the trade's side and a pin bar, marubozu or indecision candle "
         "forms within 0.05% of it, confirmed by the next close beyond it; stop 0.05% beyond the level / candle, 40 points",
         fn=g39_01, ex=g39_01_x, markets=("BANKNIFTY", "NIFTY"), tfs=(5,), limits=Limits(1), chan="PKR Trading",
         video="EJA1jmgYKPQ", module="index-intraday"),
    dict(sid="G39-07", name="Market-structure dual trap (5-minute index): after a break of structure, a change of character "
         "undone within 6 candles by a close back beyond the CHoCH level, with the 30-minute candle of the trap's extreme a "
         "long-wick rejection that swept the candle before; in at the next open, stop 0.05% beyond the trap's extreme, 2R",
         fn=g39_07, ex=g39_07_x, markets=("BANKNIFTY", "NIFTY"), tfs=(5,), limits=Limits(1), chan="PKR Trading",
         video="1wpVmVBYfFY", module="index-intraday"),
    dict(sid="G39-08", name="Parabolic-break fade (5-minute index): three strong same-colour candles close through the previous "
         "close, the day's open or a Bank Nifty 500-point level; the first close back across it on a strong candle of the "
         "other colour is traded at the next open, stop 0.05% beyond the level, target the nearest swing",
         fn=g39_08, ex=g39_08_x, markets=("BANKNIFTY", "NIFTY"), tfs=(5,), limits=Limits(1), chan="PKR Trading",
         video="RS7iNXxWMxQ", module="index-intraday"),
    dict(sid="G40-04", name="Beginner trap system (5-minute stocks, long): the previous daily close above its 9-day SMA; an "
         "intraday selling swing to a swing low under the 09:15 candle's low, then a higher low and a close above the first "
         "swing high after it; the next red candle with more volume than the one before (a seller trap) is bought Rs 0.05 "
         "above its high within 3 candles (before 14:45, cancelled under its stop), stop at the recent swing low (skipped "
         "beyond 3 ATR; after a skipped or failed trap a new close above the high since the break first), target 1:2",
         fn=g40_04, ex=g40_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Ayush Thakur",
         video="gdVp948P6OY", module="intraday-stocks"),
    dict(sid="G44-04", name="Box swing (daily stocks): after a 52-week high, a box of 4-20 sessions whose top is tested again "
         "within 1% and whose support holds on closes; a stop-buy at the top each next session, stop the last box "
         "candle's low, target the box's height above the top (long)", fn=g44_04, ex=g44_04_x, markets=("NSED",),
         tfs=(1,), limits=Limits(1), chan="Vijay Thakkar", video="hmviFx7oPV0", module="premium-strategies"),
    dict(sid="G45-02", name="3 Aces (15-minute stocks, held overnight): yesterday's close above the 15-day SMA + 1%; the first "
         "15-minute close above yesterday's VWAP and the 25 candles' high is bought; out at the next open after a 15-minute "
         "close below the previous day's VWAP (it changes each session), a 1% protective stop under it for sizing; no "
         "target (long)", fn=g45_02, ex=g45_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Kunal Saraogi",
         video="ytqux5Rc9-c", module="intraday-stocks", overnight=True),
    dict(sid="G47-02", name="Bollinger Bands + three-candle rule (NIFTY 15-minute): a candle reaches the upper band and closes "
         "back inside, the next has a lower high, a lower low and a close below its low (mirror at the lower band); in at the "
         "next open, stop the reversal candle's extreme, half at the middle band, the rest at the opposite band or on an "
         "opposite reversal candle, out 15:10", fn=g47_02, ex=g47_02_x, markets=("NIFTY",), tfs=(15,), limits=Limits(1),
         chan="Ashish Kyal", video="Sru-0O1XrsA", module="index-intraday"),
]

# Blocked by the lead's review (6 Dec 2026): the code is kept, but these get no account (sg_spec_w2.NOT_CODED says why).
INACTIVE = [
    # G44-01: the video pauses the whole strategy while NIFTY or the Sensex is below its nearest swing low (15:37-15:58);
    # the desk's NSE daily pass gives its books no NIFTY daily closes (no context, no companion market), so the book
    # would trade without its stated pause. The stock rules below were reviewed as correct; the pause is not coded.
    dict(sid="G44-01", name="Trend-following swing (daily stocks): from a 52-week closing high until a close under the latest "
         "swing-low close, each close above the latest swing-high close (3 sessions each side) is bought next open; stop 2%, "
         "target 4% (long)", fn=g44_01, ex=g44_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Vijay Thakkar", video="52pdc4Jc3_4", module="premium-strategies"),
    # G44-02 (lead, 7 Dec): the paper desk's NSE daily pool keeps only ~383 sessions a stock (23 May 2025 on; at least 260),
    # and the multi-year breakout needs at least 160 weeks of weekly closes (a close at least two years old, looked for
    # over up to five years): a look-back beyond the desk's history. The rules are kept here (no account).
    dict(sid="G44-02", name="Weekly runaway gap (daily stocks): within a year of a weekly close above a close at least two "
         "years old, a week opening 3% above the last close and never filling it; bought after its Friday, stop the "
         "previous week's low, target the base's range added to the old close (long)", fn=g44_02, ex=g44_02_x,
         markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Vijay Thakkar", video="QeQ9JpLI4lY",
         module="premium-strategies"),
]
