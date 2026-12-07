"""List J block J4 (channels 76-100 of the owner's list, 4 Dec 2026): the coded stock- and index-intraday methods. The
A-rules of each card (cards/<video>.txt) are this code; the E-rules are quoted on the card. Not backtested (the owner's
instruction): every function reads only candles completed by its signal candle (and pool fields known by then).

Markets: NSE5 = the desk's 5-minute stock pool (5- or 15-minute candles, real volume); NIFTY / BANKNIFTY = index points on
1-minute rows (1-, 3-, 5- and 15-minute bars anchored at 09:15, no volume). Intraday books are flat at 15:10 unless the
record sets an earlier clock."""

from __future__ import annotations

import numpy as np

import sj_lib as L
from sj_lib import T, I, YI, Limits, XExits, ctx, ema, green, red, rsi, sig, sorted_out

# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────


def _morning(p, m, d):
    """This stock's sj_morning row on session d (or None) and the whole day's rows."""
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    day = cx.get(str(m.date[d])) or {}
    return day.get(m.name), day


def _starts_open(b, js) -> bool:
    return bool(js) and int(b.ist0[js[0]]) == L.NSE_OPEN


def _layout(b, cache):
    """Per candle of b: its position in its session (0 = the session's first candle), whether its session starts at
    09:15, its start minute IST, and the last candle of its session in the data (as L.expire's js[-1])."""
    key = ("j4_layout", int(b.tf), id(b), len(b.c))
    if key not in cache:
        day = np.asarray(b.day, np.int64)
        first = np.asarray(b.b0, np.int64)[day]
        t0 = np.asarray(b.ist0, np.int64)
        cache[key] = (np.arange(len(day)) - first, t0[first] == L.NSE_OPEN, t0, np.asarray(b.b1, np.int64)[day] - 1)
    return cache[key]


def _exp(b, j, n, lastbar) -> int:
    """L.expire(b, j, n, js) from _layout's last candles: the last row a stop-entry placed after candle j may fill."""
    return int(b.i1[min(j + n, int(lastbar[j]))])


def _ohlc(b):
    return np.asarray(b.o, float), np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)


def _prev(x):
    """x one candle later: the value at j is x[j - 1] (NaN at 0)."""
    return np.r_[np.nan, np.asarray(x, float)[:-1]]


def _first_per_day(b, idx):
    """The first of the sorted candle indices idx in each session."""
    idx = np.asarray(idx, np.int64)
    if len(idx) < 2:
        return idx
    d = np.asarray(b.day)[idx]
    return idx[np.r_[True, d[1:] != d[:-1]]]


def _orb(m, b, cache, minutes):
    """Per candle of b: its session's opening range (high, low, last candle index) from L.opening_range (NaN / -1 when
    the session did not start at 09:15 or the range is not complete)."""
    key = ("j4_orb", int(b.tf), id(b), len(b.c), minutes)
    if key not in cache:
        nd = m.n_days
        hi, lo, last = np.full(nd, np.nan), np.full(nd, np.nan), np.full(nd, -1, np.int64)
        for d in range(nd):
            r = L.opening_range(b, d, minutes)
            if r is not None:
                hi[d], lo[d], last[d] = r
        day = np.asarray(b.day, np.int64)
        cache[key] = (hi[day], lo[day], last[day])
    return cache[key]


def _supertrend(m, B, cache, tf=5, n=10, mult=3.0):
    """Supertrend (ATR n, factor mult) of B[tf], (line, direction +1 / -1): yt_ind.supertrend's arithmetic step for step
    (TradingView's), on plain Python floats so the pass over about 275 stocks stays quick; kept in the stock's cache."""
    key = ("j4_st", tf, n, mult)
    if key not in cache:
        b = B[tf]
        a = np.asarray(YI.atr(b, n), float)
        hl2 = (np.asarray(b.h, float) + np.asarray(b.l, float)) / 2
        up, dn, A = (hl2 - mult * a).tolist(), (hl2 + mult * a).tolist(), a.tolist()
        C = np.asarray(b.c, float).tolist()
        N = len(C)
        fu, fd = list(up), list(dn)
        dirn = [1] * N
        line = [float("nan")] * N
        for i in range(1, N):
            if A[i] != A[i]:                                   # ATR not known yet
                continue
            f1, g1, c1 = fu[i - 1], fd[i - 1], C[i - 1]
            if c1 > f1 and f1 == f1:
                fu[i] = max(up[i], f1)
            if c1 < g1 and g1 == g1:
                fd[i] = min(dn[i], g1)
            if dirn[i - 1] == 1:
                dirn[i] = -1 if C[i] < fu[i] else 1
            else:
                dirn[i] = 1 if C[i] > fd[i] else -1
            line[i] = fu[i] if dirn[i] == 1 else fd[i]
        cache[key] = (np.asarray(line, float), np.asarray(dirn, np.int64))
    return cache[key]


# ═══ J76-02 Abhishek Kar: day-high breakout on a volume spurt above the VWAP, half at 1R, rest 2R (5-minute stocks) ═══

def j76_02(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    vol = L.bar_vol(m, b, cache)
    vavg = I.mean_prev(vol, 10)
    pos, ok, t0, _ = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    stop = vw * (1 - 0.0005)
    with np.errstate(invalid="ignore"):
        base = ok & (t0 >= T(9, 45)) & (t0 + 5 <= T(14, 45)) & (c > vw) & (vavg > 0) & (vol >= 2.0 * vavg) \
            & (c - stop >= 0.002 * c)
    out = []
    for d in np.unique(np.asarray(b.day)[base]):
        a0, a1 = int(b.b0[d]), int(b.b1[d])
        above = np.r_[False, c[a0 + 1:a1] > np.maximum.accumulate(h[a0:a1])[:-1]]   # above every earlier high
        hit = np.flatnonzero(base[a0:a1] & above)
        if len(hit):
            j = a0 + int(hit[0])
            out.append(sig(b, j, 1, float(stop[j]), "J7602_DAYHIGH_VOLUME_VWAP_LONG"))
    return sorted_out(out)


def j76_02_x(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    below = np.asarray(b.c, float) < np.nan_to_num(vw, nan=-np.inf)
    return XExits(target_r=2.0, partial_at_r=1.0, partial_be=True, xbars=b, xlong=below,
                  xshort=np.zeros(len(b.c), bool))


# ═══ J77-02 Booming Bulls (Strategic Stocks): Fibonacci pivot crossed with Supertrend (10, 3) and 15-minute ADX > 20,
# stop the two candles' extreme (Bank Nifty) ═══════════════════════════════════════════════════════════════════════════

def _fib_levels(H, L_, C):
    P = (H + L_ + C) / 3
    r = H - L_
    return sorted([P - r, P - 0.618 * r, P - 0.382 * r, P, P + 0.382 * r, P + 0.618 * r, P + r])


def j77_02(m, B, p, cache):
    b, b15 = B[5], B[15]
    adx15 = I.adx(b15, 14)[0]
    _, dirn = _supertrend(m, B, cache, 5)
    cap, near = 0.0043, 0.0036                     # 150 and 125 Bank Nifty points at 35,000, as shares of price
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        js = L.days(b, d)
        if not pd or not _starts_open(b, js):
            continue
        lv = _fib_levels(*pd)
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if jj < 1 or t0 < T(9, 20):
                continue
            if t0 + 5 > T(14, 45):
                break
            k = int(np.searchsorted(b15.i1, int(b.i1[j]), "right")) - 1     # last 15-minute bar complete by now
            if k < 0 or not np.isfinite(adx15[k]) or adx15[k] <= 20:
                continue
            o, c = float(b.o[j]), float(b.c[j])
            if dirn[j] > 0:
                crossed = [x for x in lv if o < x < c]
                if crossed:
                    two_low = float(min(b.l[j], b.l[js[jj - 1]]))   # 08:27: generally the two candles' low,
                    stop = max(two_low, c * (1 - cap))                # never more than 150 points (0.43%)
                    up = [x for x in lv if x > c]
                    tgt = up[0] if up and up[0] - c >= near * c else c * (1 + cap)
                    if stop < c:
                        out.append(sig(b, j, 1, float(stop), "J7702_FIB_PIVOT_ST_ADX_LONG", target_px=float(tgt)))
            elif dirn[j] < 0:
                crossed = [x for x in lv if c < x < o]
                if crossed:
                    two_high = float(max(b.h[j], b.h[js[jj - 1]]))
                    stop = min(two_high, c * (1 + cap))
                    dn = [x for x in lv if x < c]
                    tgt = dn[-1] if dn and c - dn[-1] >= near * c else c * (1 - cap)
                    if stop > c:
                        out.append(sig(b, j, -1, float(stop), "J7702_FIB_PIVOT_ST_ADX_SHORT", target_px=float(tgt)))
    return sorted_out(out)


def j77_02_x(m, B, p, cache):
    return XExits(target_r=None, be_at_frac=0.5)


# ═══ J77-04 Strategic Stocks: gap-day 10-minute opening range, a close beyond it on the gap's side, 2.25R ══════════════

def j77_04(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        orr = L.opening_range(b, d, 10)
        if not pd or orr is None:
            continue
        PH, PL, PC = pd
        hi, lo, last = orr
        js = L.days(b, d)
        op = float(b.o[js[0]])
        side = 1 if op > PH else (-1 if op < PL else 0)
        if side == 0 or (side > 0 and not lo > PC) or (side < 0 and not hi < PC):
            continue
        for j in js:
            if j <= last:
                continue
            if int(b.ist0[j]) + 5 > T(14, 45):
                break
            if side > 0 and b.c[j] > hi:
                out.append(sig(b, j, 1, lo, "J7704_GAP_ORB10_LONG"))
                break
            if side < 0 and b.c[j] < lo:
                out.append(sig(b, j, -1, hi, "J7704_GAP_ORB10_SHORT"))
                break
    return sorted_out(out)


def j77_04_x(m, B, p, cache):
    return XExits(target_r=2.25)


# ═══ J78-02 Fun Techni: open = low first 5-minute candle (solid, under 2%, no gap down), its high broken, 1R ═══════════

def j78_02(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        js = L.days(b, d)
        pd = L.prev_hlc(m, d)
        if not pd or not _starts_open(b, js) or not (100 <= pd[2] <= 10000):
            continue
        f = js[0]
        o, h, l, c = float(b.o[f]), float(b.h[f]), float(b.l[f]), float(b.c[f])
        rg = h - l
        if rg <= 0 or l < o * (1 - 0.0002) or abs(c - o) < 0.6 * rg or h >= 1.02 * l:
            continue
        prev_last = int(m.d1[d - 1]) - 1                 # the previous session's last 5-minute row
        if prev_last < 0 or not h > float(m.l[prev_last]):
            continue
        # the stop-buy lives for the 09:20 and 09:25 candles only: a stock whose high does not break at once is ignored
        # (16:07-16:37, "10 minutes")
        out.append(sig(b, f, 1, l, "J7802_OPEN_EQ_LOW_LONG", entry_stop=h * 1.0005,
                       expire_k=int(b.i1[js[min(2, len(js) - 1)]]), info={"close_stop": h}))
    return sorted_out(out)


def j78_02_x(m, B, p, cache):
    return XExits(target_r=1.0, close_stop=(B[5],))


# ═══ J78-03 Fun Techni: gap up / gap down scanner (an open 2.5% beyond the close and beyond the previous day's high / low, a
# 2.5% average range, a record first-candle volume); the third 5-minute candle: its gap-fill side on a touch, its
# gap-direction side after a 5-minute close beyond; stop its other end; no target until 13:00, then booked at the morning's
# high (low) when broken, else 15:10; after that stop, the other side at 1:2 ════════════════════════════════════════════

def _j7803_days(m, B, cache):
    """Per qualifying session (the scanner, 09:12-13:28): the 09:25 candle's levels and the first trade, walked on the
    5-minute candles with the engine's touch tests - the gap-fill side (a sell under the candle on a gap up, a buy over it
    on a gap down) on a touch of its 0.2% trigger, the gap-direction side after a 5-minute close beyond its trigger (his
    1-2 minute hold, 26:43), entered at the next open; a candle that touches the gap-fill trigger counts as that first.
    Read by the signals and by the exits (the after-1 PM target)."""
    b = B[5]
    key = ("j7803_days", int(b.tf), len(b.c))
    if key in cache:
        return cache[key]
    _, h, l, c = _ohlc(b)
    vol = L.bar_vol(m, b, cache)
    _, DH, DL, _, _, _ = L.daily(m, cache)
    half = getattr(m, "half", None)
    out = []
    for d in range(10, m.n_days):
        pd = L.prev_hlc(m, d)
        js = L.days(b, d)
        if pd is None or len(js) < 4 or not _starts_open(b, js) or int(b.ist0[js[2]]) != T(9, 25):
            continue
        hi1, lo1, c1 = pd
        j0, j1, j2 = js[0], js[1], js[2]
        op = float(b.o[j0])
        if not (c1 > 0 and op > 0):
            continue
        if op / c1 > 1.025 and op > hi1:                    # gap up: 2.5% over the close (31:56) and above its high (12:58)
            gap = 1
        elif c1 / op > 1.025 and op < lo1:                  # gap down: close / open over 1.025 and under its low (09:30-10:31)
            gap = -1
        else:
            continue
        hl = DH[d - 10:d] / DL[d - 10:d]                    # the 10 sessions before: average high / low over 1.025 (10:40)
        if not (np.all(np.isfinite(hl)) and float(np.mean(hl)) > 1.025):
            continue
        if j0 < 75 or not vol[j0] > float(np.max(vol[j0 - 75:j0])):    # the first candle over the 75 before (11:10-11:52)
            continue
        if (min(l[j0], l[j1]) <= c1) if gap > 0 else (max(h[j0], h[j1]) >= c1):
            continue                                        # the gap filled in the first two candles: ignored (32:06-32:36)
        H3, L3 = float(h[j2]), float(l[j2])                 # the third candle, 09:25-09:30 (24:35-24:39)
        up, dn = H3 * 1.002, L3 * 0.998                     # his 302.7 over a 302 high (39:37)
        ends = [k for k in js if int(b.ist0[k]) < L.LAST_ENTRY]
        if not ends or ends[-1] <= j2:
            continue
        fside = -gap                                        # the gap-fill side: taken at once (25:36-25:44, 39:11)
        ftrig, dtrig = (dn, up) if gap > 0 else (up, dn)
        first, first_jj, entry_jj = 0, None, None
        for jj in range(j2 + 1, ends[-1] + 1):
            hf = float(half[int(b.i1[jj])]) if half is not None else 0.0
            h_, l_ = float(h[jj]) + hf, float(l[jj]) - hf
            if (l_ <= ftrig) if fside < 0 else (h_ >= ftrig):
                first, first_jj, entry_jj = fside, jj, jj   # the gap-fill trigger touched (counts first in its candle)
                break
            if (c[jj] > dtrig) if gap > 0 else (c[jj] < dtrig):
                if jj < ends[-1]:
                    first, first_jj, entry_jj = gap, jj, jj + 1   # held beyond: the gap-direction side, next open
                break
        out.append(dict(d=d, js=js, gap=gap, j2=j2, H3=H3, L3=L3, up=up, dn=dn, last=ends[-1], first=first,
                        first_jj=first_jj, entry_jj=entry_jj))
    cache[key] = out
    return out


def j78_03(m, B, p, cache):
    b = B[5]
    _, h, l, _ = _ohlc(b)
    half = getattr(m, "half", None)
    out = []
    for s in _j7803_days(m, B, cache):
        gap, j2, H3, L3, up, dn, last = s["gap"], s["j2"], s["H3"], s["L3"], s["up"], s["dn"], s["last"]
        exp = int(b.i1[last])
        # the gap-fill side's stop-entry rests from 09:30 (40:19-40:33) until 14:45, or until the gap-direction side starts
        f_exp = int(b.i1[s["first_jj"]]) if s["first"] == gap else exp
        if gap > 0:
            out.append(sig(b, j2, -1, H3, "J7803_GAP_FILL_SHORT", entry_stop=dn, expire_k=f_exp))
        else:
            out.append(sig(b, j2, 1, L3, "J7803_GAP_FILL_LONG", entry_stop=up, expire_k=f_exp))
        if s["first"] == 0:
            continue
        if s["first"] == gap:                               # the gap-direction side held: a market order at the next open
            out.append(sig(b, s["first_jj"], gap, L3 if gap > 0 else H3,
                           "J7803_GAP_DIRECTION_" + ("LONG" if gap > 0 else "SHORT")))
        # the second trade (26:14, 35:12-35:23): when the first trade's stop (the candle's other end) is touched, on its
        # entry candle or later, the other side's stop-entry is placed after the next candle (the engine takes a new order
        # only after the exit row), stop at the third candle's far end, target 2R from its trigger
        side = s["first"]
        for jj in range(s["entry_jj"], last + 1):
            hf = float(half[int(b.i1[jj])]) if half is not None else 0.0
            h_, l_ = float(h[jj]) + hf, float(l[jj]) - hf
            if (l_ <= L3) if side > 0 else (h_ >= H3):
                if jj + 1 < last:
                    if side > 0:
                        out.append(sig(b, jj + 1, -1, H3, "J7803_GAP_SECOND_SHORT", entry_stop=dn, expire_k=exp,
                                       target_px=dn - 2 * (H3 - dn)))
                    else:
                        out.append(sig(b, jj + 1, 1, L3, "J7803_GAP_SECOND_LONG", entry_stop=up, expire_k=exp,
                                       target_px=up + 2 * (up - L3)))
                break
    return sorted_out(out)


def j78_03_x(m, B, p, cache):
    """No fixed target for the first trade. From 13:00 a first trade entered before 13:00 is booked at the session's high
    (long) / low (short) of the 09:15-12:55 candles once price breaks it (21:35-21:46, 28:20, 33:58): a moving target set
    on the 12:55 candle, live from the 13:00 row. Only the first trade's side gets the level, so the second trade (always
    the other side) keeps its 1:2 (sig.target_px)."""
    b = B[5]
    _, h, l, _ = _ohlc(b)
    lv = {1: np.full(len(b.c), np.nan), -1: np.full(len(b.c), np.nan)}
    for s in _j7803_days(m, B, cache):
        if s["first"] == 0 or int(b.ist0[s["entry_jj"]]) >= T(13, 0):
            continue
        js = s["js"]
        noon = [i for i, j in enumerate(js) if int(b.ist0[j]) == T(12, 55)]
        if not noon:
            continue
        morning = js[:noon[0] + 1]                          # the 09:15-12:55 candles
        level = float(np.max(h[morning])) if s["first"] > 0 else float(np.min(l[morning]))
        lv[s["first"]][js[noon[0]:]] = level
    return XExits(target_r=None, tgt_level=(b, lv[1], lv[-1]))


# ═══ J79-01 King Research: NIFTY's first 5-minute candle green; among NIFTY's top 10 gainers at 09:20, a green first
# candle under 2%: its high broken by 10:30, stop its low, out at 13:00 ═══════════════════════════════════════════════

def _j7901_top(day: dict, n: int = 10) -> set:
    """The n NIFTY 50 stocks of the pool with the largest gain at 09:20 (chg0920 > 0: gainers), ties by name."""
    rows = [(r["chg0920"], nm) for nm, r in day.items()
            if nm in L.NIFTY50 and "chg0920" in r and np.isfinite(r["chg0920"]) and r["chg0920"] > 0]
    rows.sort(key=lambda x: (-x[0], x[1]))
    return {nm for _, nm in rows[:n]}


def j79_01(m, B, p, cache):
    if m.name not in L.NIFTY50:                         # 11:03: NIFTY's top gainers
        return []
    b = B[5]
    cxn = (p.get("ctx") or {}).get("sj_nifty")
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        nf = L.nifty_at(cxn, str(m.date[d]), T(9, 20))  # 04:11: NIFTY's own first 5-minute candle green
        if nf is None or not nf[0] > nf[1]:
            continue
        row, day = _morning(p, m, d)
        if not row or m.name not in _j7901_top(day):    # known at 09:20, when the stock's 09:15 candle closes
            continue
        f = js[0]
        o, h, l = float(b.o[f]), float(b.h[f]), float(b.l[f])
        if not green(b, f) or h - l > 0.02 * o or h <= l:
            continue
        last_ok = [j for j in js if int(b.ist0[j]) < T(10, 30)]
        if not last_ok:
            continue
        out.append(sig(b, f, 1, l, "J7901_GREEN_FIRST_CANDLE_LONG", entry_stop=h * 1.0001,
                       expire_k=int(b.i1[last_ok[-1]])))
    return sorted_out(out)


def j79_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J79-03 King Research (the pointer): the 9:25 setup - NIFTY's first 5-minute candle green, a stock's first candle red
# by 0.5%+ and the second green, the day's high crossed by 10:45, stop the setup's low, 2% (the mirror short) ══════════

def j79_03(m, B, p, cache):
    b = B[5]
    cxn = (p.get("ctx") or {}).get("sj_nifty")
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 3 or not _starts_open(b, js) or int(b.ist0[js[1]]) != T(9, 20):
            continue
        nf = L.nifty_at(cxn, str(m.date[d]), T(9, 20))          # NIFTY's own first 5-minute candle (03:06, 03:37)
        if nf is None or nf[0] == nf[1]:
            continue
        side = 1 if nf[0] > nf[1] else -1
        f, g = js[0], js[1]                                     # the 09:15 and the 09:20 candle
        o1, c1, o2, c2 = float(b.o[f]), float(b.c[f]), float(b.o[g]), float(b.c[g])
        hi, lo = max(float(b.h[f]), float(b.h[g])), min(float(b.l[f]), float(b.l[g]))
        last_ok = [j for j in js if int(b.ist0[j]) + 5 <= T(10, 45)]
        if not last_ok or last_ok[-1] <= g or not hi > lo:
            continue
        exp = int(b.i1[last_ok[-1]])                            # the high must be crossed before 10:45 (20:20)
        if side > 0 and o1 - c1 >= 0.005 * o1 and c2 > o2:       # first candle red by 0.5%+, the second green
            out.append(sig(b, g, 1, lo, "J7903_925_RED_GREEN_DAYHIGH_LONG", entry_stop=hi * 1.0005, expire_k=exp,
                           info={"target_frac": 0.02}))
        elif side < 0 and c1 - o1 >= 0.005 * o1 and c2 < o2:     # the mirror: green by 0.5%+, then red
            out.append(sig(b, g, -1, hi, "J7903_925_GREEN_RED_DAYLOW_SHORT", entry_stop=lo * 0.9995, expire_k=exp,
                           info={"target_frac": 0.02}))
    return sorted_out(out)


def j79_03_x(m, B, p, cache):
    return XExits(target_r=None)                            # the target is 2% from the fill (sig.info target_frac)


# ═══ J79-05 / J79-06 / J79-07 King Research (Harry Sir): ULTA-PULTA - after a 5% day, a next-day open beyond its high
# (low) sold back at that high (bought back at its low), stop the session's high (low) so far; target the 5% day's
# midpoint (J79-05), none (J79-06) or 1:2.5 (J79-07); out at 15:15 ═════════════════════════════════════════════════════

def _j79_ulta(m, B, tag, mid_target):
    """The ULTA-PULTA entry. Session d - 1 closed 5% or more above (below) session d - 2's close (NSE's top gainers /
    losers, 08:45, 23:29) and session d opens above d - 1's high (below its low) by any amount (09:50, 11:05, 16:46).
    After each 5-minute candle a sell-stop at d - 1's high (a buy-stop at its low) is placed for the next candle, its
    stop the session's high (low) through that candle ("the same day's high", 10:19), until a candle reaches the level
    or 09:30 - fills on the 09:20 and 09:25 candles only ("within hardly 5-10 minutes of the morning", 28:32, 12:55);
    one trade a day (the record's limits). A 09:15 candle that closes beyond the level gives no trade that day: the
    video's entry is at the level (10:09, 11:12, 12:16), and that touch came before the desk could act."""
    b = B[5]
    _, h, l, _ = _ohlc(b)
    out = []
    for d in range(2, m.n_days):
        pd, pp = L.prev_hlc(m, d), L.prev_hlc(m, d - 1)
        if pd is None or pp is None or not pp[2] > 0:
            continue
        hi1, lo1, c1 = pd
        chg = c1 / pp[2] - 1
        js = L.days(b, d)
        if len(js) < 2 or not _starts_open(b, js):
            continue
        op = float(b.o[js[0]])
        if chg >= 0.05 and op > hi1:                        # a 5% up day, then an open above its high: sell back
            side, lvl = -1, float(hi1)
        elif chg <= -0.05 and op < lo1:                     # a 5% down day, then an open below its low: buy back
            side, lvl = 1, float(lo1)
        else:
            continue
        c0 = float(b.c[js[0]])
        if (c0 < lvl) if side < 0 else (c0 > lvl):          # the 09:15 candle closed through the level: no trade
            continue
        tgt = (hi1 + lo1) / 2 if mid_target else None       # the 5% day's (high + low) / 2 (10:26, 12:22)
        ext = None
        for i in range(len(js) - 1):
            j, nxt = js[i], js[i + 1]
            if int(b.ist0[nxt]) >= T(9, 30):                 # fills on the 09:20 and 09:25 candles only (28:32)
                break
            if side < 0:
                ext = float(h[j]) if ext is None else max(ext, float(h[j]))
            else:
                ext = float(l[j]) if ext is None else min(ext, float(l[j]))
            out.append(sig(b, j, side, ext, tag + ("_SHORT" if side < 0 else "_LONG"), entry_stop=lvl,
                           expire_k=int(b.i1[nxt]), target_px=tgt))
            if (l[nxt] <= lvl) if side < 0 else (h[nxt] >= lvl):
                break                                       # this order fills on the next candle: no later order
    return sorted_out(out)


def j79_05(m, B, p, cache):
    return _j79_ulta(m, B, "J7905_ULTA_PULTA_MID", True)


def j79_05_x(m, B, p, cache):
    return XExits(target_r=None)                            # the target is the 5% day's midpoint (sig.target_px)


def j79_06(m, B, p, cache):
    return _j79_ulta(m, B, "J7906_ULTA_PULTA_OPEN", False)


def j79_06_x(m, B, p, cache):
    return XExits(target_r=None)                            # target open (11:21): the stop or 15:15


def j79_07(m, B, p, cache):
    return _j79_ulta(m, B, "J7907_ULTA_PULTA_2R5", False)


def j79_07_x(m, B, p, cache):
    return XExits(target_r=2.5)                             # his 1:2.5 (26:14)


# ═══ J84-01 Prabhat Sir: NIFTY 50 stock's previous-day 2%+ move, the 15-minute doji broken by a close, out on a 15-minute
# close back beyond the doji's other end, half at 1:1, rest trailed ═════════════════════════════════════════════════════

def j84_01(m, B, p, cache):
    if m.name not in L.NIFTY50:                         # 23:53: today's lesson is NIFTY 50 companies only
        return []
    b = B[15]
    _, _, _, C, _, _ = L.daily(m, cache)
    out = []
    for d in range(2, m.n_days):
        if L.prev_hlc(m, d) is None or not (np.isfinite(C[d - 1]) and np.isfinite(C[d - 2]) and C[d - 2] > 0):
            continue
        chg = C[d - 1] / C[d - 2] - 1
        side = 1 if chg >= 0.02 else (-1 if chg <= -0.02 else 0)
        js = L.days(b, d)
        if side == 0 or not _starts_open(b, js):
            continue
        doji = None
        for j in js:
            t0 = int(b.ist0[j])
            if t0 + 15 > T(14, 30):
                break
            if doji is not None and t0 + 15 >= T(9, 45):
                # the video's stop is a 15-minute close beyond the doji's other end (close_stop, out at the next open);
                # the resting stop twice as far from the signal close is for the desk's sizing / protection only, so
                # the video's 1:1 (partial_px) and the trail are measured in half-R steps of it
                if side > 0 and green(b, j) and b.c[j] > b.h[doji]:
                    lv, c = float(b.l[doji]), float(b.c[j])
                    out.append(sig(b, j, 1, c - 2 * (c - lv), "J8401_DOJI_BREAK_LONG",
                                   info={"close_stop": lv, "partial_px": c + (c - lv)}))
                    break
                if side < 0 and red(b, j) and b.c[j] < b.l[doji]:
                    lv, c = float(b.h[doji]), float(b.c[j])
                    out.append(sig(b, j, -1, c + 2 * (lv - c), "J8401_DOJI_BREAK_SHORT",
                                   info={"close_stop": lv, "partial_px": c - (lv - c)}))
                    break
            rg = float(b.h[j] - b.l[j])
            if rg > 0 and abs(float(b.c[j] - b.o[j])) <= 0.3 * rg:
                doji = j
    return sorted_out(out)


def j84_01_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True, partial_be=True, trail=("dist_r", 0.5, 0.5), close_stop=(B[15],))


# ═══ J85-01 Groww Telugu: Traditional pivots crossed on 5 minutes (breaks away from the pivot and reclaims of S1 / S2,
# R1 / R2), the cross candle broken; half at 1:1, the rest to R3 (S3) or the next level, trailed at the previous swing ═

def j85_01(m, B, p, cache):
    b = B[5]
    pos, ok, t0, lastbar = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    out = []
    for d in range(1, m.n_days):
        a0, a1 = int(b.b0[d]), int(b.b1[d])
        if a1 - a0 < 2 or not ok[a0]:
            continue
        pd = L.prev_hlc(m, d)
        if not pd:
            continue
        fp = L.floor_pivots(*pd)
        allv = sorted(fp[k] for k in ("S3", "S2", "S1", "P", "R1", "R2", "R3"))
        ups = [("S2", True), ("S1", True), ("P", False), ("R1", False), ("R2", False)]      # (level, a reclaim?)
        dns = [("R2", True), ("R1", True), ("P", False), ("S1", False), ("S2", False)]
        for j in range(a0 + 1, a1):
            if t0[j] < T(9, 20):
                continue
            if t0[j] + 5 > T(14, 30):
                break
            pc, cc = float(c[j - 1]), float(c[j])
            up = [(fp[k], rc) for k, rc in ups if pc < fp[k] <= cc]
            dn = [(fp[k], rc) for k, rc in dns if pc > fp[k] >= cc]
            a = max(a0, j - 4)                                   # the 5 candles up to the signal candle
            if up:
                lvl, reclaim = max(up)                           # the highest level crossed
                trig = float(h[j])
                stop = float(l[j]) if reclaim else float(np.min(l[a:j + 1]))
                nxt = [x for x in allv if x > trig]
                if not nxt:                                      # the trigger is above every level: no target
                    continue
                tgt = nxt[0] if reclaim else fp["R3"]            # a reclaim aims at the next level (S1 -> the pivot)
                if stop < trig < tgt:
                    out.append(sig(b, j, 1, stop, "J8501_PIVOT_" + ("RECLAIM" if reclaim else "CROSS") + "_LONG",
                                   entry_stop=trig, expire_k=_exp(b, j, 3, lastbar), target_px=float(tgt)))
            elif dn:
                lvl, reclaim = min(dn)
                trig = float(l[j])
                stop = float(h[j]) if reclaim else float(np.max(h[a:j + 1]))
                nxt = [x for x in allv if x < trig]
                if not nxt:                                      # the trigger is below every level: no target
                    continue
                tgt = nxt[-1] if reclaim else fp["S3"]
                if stop > trig > tgt:
                    out.append(sig(b, j, -1, stop, "J8501_PIVOT_" + ("RECLAIM" if reclaim else "CROSS") + "_SHORT",
                                   entry_stop=trig, expire_k=_exp(b, j, 3, lastbar), target_px=float(tgt)))
    return sorted_out(out)


def j85_01_x(m, B, p, cache):
    """Half at 1:1 (07:23), the stop then to the entry; from 1:1 on, the rest leaves at the next open after a 5-minute
    close beyond the previous swing (the extreme of the 5 candles of the session before it: 05:38); else the target."""
    b = B[5]
    pos = _layout(b, cache)[0]
    o, h, l, c = _ohlc(b)
    n = len(c)
    lo5, hi5 = np.full(n, np.inf), np.full(n, -np.inf)
    for k in range(1, 6):
        mk = pos >= k
        lo5[mk] = np.minimum(lo5[mk], l[np.flatnonzero(mk) - k])
        hi5[mk] = np.maximum(hi5[mk], h[np.flatnonzero(mk) - k])
    xl = (pos >= 1) & (c < lo5)
    xs = (pos >= 1) & (c > hi5)
    return XExits(target_r=None, partial_at_r=1.0, partial_be=True, xbars=b, xlong=xl, xshort=xs, x_from_r=1.0)


# ═══ J86-01 Groww Malayalam: 3-minute Heikin Ashi, EMA 50 + RSI 50 + Parabolic SAR agree, out on the SAR's flip ══════

def _ha_psar_state(B, cache):
    key = ("j8601",)
    if key not in cache:
        b = B[3]
        hb = I.HABars(b)
        hc = np.asarray(hb.c, float)
        e50 = ema(hc, 50)
        r = rsi(hc, 14)
        sar, tr = I.psar(hb)
        up = np.nan_to_num(hc > e50, nan=False) & (np.nan_to_num(r, nan=50.0) > 50) & (tr > 0)
        dn = np.nan_to_num(hc < e50, nan=False) & (np.nan_to_num(r, nan=50.0) < 50) & (tr < 0)
        cache[key] = (b, sar, tr, up & np.isfinite(e50), dn & np.isfinite(e50))
    return cache[key]


def j86_01(m, B, p, cache):
    b, sar, tr, up, dn = _ha_psar_state(B, cache)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        for jj, j in enumerate(js):
            if jj < 1:
                continue
            if int(b.ist0[j]) + 3 > T(14, 45):
                break
            if up[j] and not up[j - 1] and np.isfinite(sar[j]) and sar[j] < b.c[j]:
                out.append(sig(b, j, 1, float(sar[j]), "J8601_HA_EMA_RSI_SAR_LONG"))
            elif dn[j] and not dn[j - 1] and np.isfinite(sar[j]) and sar[j] > b.c[j]:
                out.append(sig(b, j, -1, float(sar[j]), "J8601_HA_EMA_RSI_SAR_SHORT"))
    return sorted_out(out)


def j86_01_x(m, B, p, cache):
    b, sar, tr, up, dn = _ha_psar_state(B, cache)
    long_lvl = np.where(tr > 0, sar, np.nan)
    short_lvl = np.where(tr < 0, sar, np.nan)
    return XExits(target_r=None, trail=("level", b, long_lvl, short_lvl), xbars=b, xlong=tr < 0, xshort=tr > 0)


# ═══ J87-02 Dhan Kannada: 3% movers through the previous day's extreme, a 5-minute close beyond the first 15 minutes ═══

def j87_02(m, B, p, cache):
    b, b15 = B[5], B[15]
    out = []
    for d in range(1, m.n_days):
        row, _ = _morning(p, m, d)
        if not row or "chg0930" not in row:
            continue
        if row["chg0930"] >= 0.03 and row["h0930"] > row["prev_high"]:
            side = 1
        elif row["chg0930"] <= -0.03 and row["l0930"] < row["prev_low"]:
            side = -1
        else:
            continue
        orr = L.opening_range(b, d, 15)
        if orr is None:
            continue
        hi, lo, last = orr
        for j in L.days(b, d):
            if j <= last:
                continue
            if int(b.ist0[j]) + 5 > T(11, 30):
                break
            o, c = float(b.o[j]), float(b.c[j])
            top, bot = max(o, c), min(o, c)
            body = top - bot
            if body <= 0:
                continue
            slot = int(np.searchsorted(b15.i0, int(b.i0[j]), "right")) - 1   # the 15-minute candle holding this one
            prev = slot - 1
            if prev < 0 or int(b15.day[prev]) != int(b.day[j]):
                continue
            if side > 0 and c > hi and top - max(hi, bot) >= 0.5 * body:
                stop = float(b15.l[prev])
                if stop < c:
                    out.append(sig(b, j, 1, stop, "J8702_MOVER_ORB15_LONG"))
                break
            if side < 0 and c < lo and min(lo, top) - bot >= 0.5 * body:
                stop = float(b15.h[prev])
                if stop > c:
                    out.append(sig(b, j, -1, stop, "J8702_MOVER_ORB15_SHORT"))
                break
    return sorted_out(out)


def j87_02_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J87-03 Dhan Kannada: 20 EMA crossed above the rising VWAP, buy the pullback to the EMA, stop under the VWAP, target
# the previous swing high when it is at least 2R ═════════════════════════════════════════════════════════════════════

def j87_03(m, B, p, cache):
    b = B[5]
    e20 = np.asarray(ctx(m, B, 5, cache).ema(20), float)
    vw = L.vwap(m, b, cache)
    pos, ok, t0, _ = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    n = len(c)
    fin = np.isfinite(vw)
    e1, v1 = _prev(e20), _prev(vw)
    both = (pos >= 1) & fin & np.r_[False, fin[:-1]]
    with np.errstate(invalid="ignore"):
        ev = np.where(both & (e1 <= v1) & (e20 > vw), 1, np.where(both & (e1 >= v1) & (e20 < vw), -1, 0))
    # the session's latest cross BEFORE each candle (a cross on the candle itself counts from the next candle)
    last = np.maximum.accumulate(np.where(ev != 0, np.arange(n), -1))
    before = np.r_[-1, last[:-1]]
    state = np.where(before >= np.arange(n) - pos, ev[np.maximum(before, 0)], 0)
    v6 = np.full(n, np.nan)
    v6[6:] = vw[:-6]
    win = ok & (pos >= 6) & (t0 >= T(9, 45)) & (t0 + 5 <= T(14, 30)) & fin
    with np.errstate(invalid="ignore"):
        lo = win & (state > 0) & (e20 > vw) & (vw >= v6 * 1.001) & (l <= e20) & (e20 < c) & (vw * (1 - 0.001) < c)
        sh = win & (state < 0) & (e20 < vw) & (vw <= v6 * 0.999) & (h >= e20) & (e20 > c) & (vw * (1 + 0.001) > c)
    out = []
    for j in np.flatnonzero(lo | sh):
        j = int(j)
        x = int(before[j])                     # the session's cross candle; the swing runs from it to the candle before
        if lo[j]:
            stop = float(vw[j]) * (1 - 0.001)
            tgt = float(np.max(h[x:j]))        # the previous swing high (09:12, 12:01)
            if tgt - c[j] >= 2.0 * (c[j] - stop):           # at least 1:2 from the signal close (09:42, 12:07)
                out.append(sig(b, j, 1, stop, "J8703_EMA20_VWAP_PULLBACK_LONG", target_px=tgt))
        else:
            stop = float(vw[j]) * (1 + 0.001)
            tgt = float(np.min(l[x:j]))        # the previous swing low
            if c[j] - tgt >= 2.0 * (stop - c[j]):
                out.append(sig(b, j, -1, stop, "J8703_EMA20_VWAP_PULLBACK_SHORT", target_px=tgt))
    return sorted_out(out)


def j87_03_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J90-02 Sahi: lines from the 9:15-9:20 range and one range beyond, 1-minute closes through them inside the outer
# lines, 20 NIFTY / 35 Bank Nifty points 1:1 ══════════════════════════════════════════════════════════════════════════

def j90_02(m, B, p, cache):
    b = B[1]
    pts = 35.0 if "BANK" in str(m.name).upper() else 20.0     # 09:16: Bank Nifty 30 or 40 points; NIFTY 20 (05:12)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        first = [j for j in js[:6] if int(b.ist0[j]) < T(9, 20)]
        if len(first) < 5:
            continue
        H, Lo = float(np.max(b.h[first])), float(np.min(b.l[first]))
        R = H - Lo
        if R <= 0:
            continue
        lines = (Lo - R, Lo, H, H + R)
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if t0 < T(9, 20) or jj < 1:
                continue
            if t0 + 1 > T(14, 45):
                break
            pc, o, c, h, l = float(b.c[j - 1]), float(b.o[j]), float(b.c[j]), float(b.h[j]), float(b.l[j])
            side = 0
            for ln in lines:
                if pc <= ln < c or (o > ln and l <= ln < c and pc > ln):
                    side = 1
                    break
                if pc >= ln > c or (o < ln and h >= ln > c and pc < ln):
                    side = -1
                    break
            if (side > 0 and c > H + R) or (side < 0 and c < Lo - R):
                side = 0                                       # 00:52, 07:29-07:51: no trade beyond the outer lines
            if side:
                out.append(sig(b, j, side, c - side * pts, "J9002_FIRST5_LINES_" + ("LONG" if side > 0 else "SHORT"),
                               info={"stop_dist": pts}))
    return sorted_out(out)


def j90_02_x(m, B, p, cache):
    return XExits(target_r=1.0)                                # the target as far as the stop (stop_dist from the fill)


# ═══ J90-04 Sahi: 9:15-9:30 range broken by a strong candle (the breakout candle) above the VWAP with RSI 70+, 1R ═══

def j90_04(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    r = np.asarray(ctx(m, B, 5, cache).rsi(14), float)
    o, h, l, c = _ohlc(b)
    pos, ok, t0, _ = _layout(b, cache)
    hi, lo, last = _orb(m, b, cache, 15)
    rg = h - l
    with np.errstate(invalid="ignore"):
        win = (last >= 0) & (np.arange(len(c)) > last) & (t0 + 5 <= T(11, 30)) & (rg > 0) & (np.abs(c - o) >= 0.6 * rg)
        pc = _prev(c)                                            # the candle before closed inside the range: this
        lg = win & (c > o) & (c > hi) & (pc <= hi) & (c > vw) & (r >= 70)      # candle is the breakout (05:33)
        sh = win & (c < o) & (c < lo) & (pc >= lo) & (c < vw) & (r <= 30)
    out = []
    for j in _first_per_day(b, np.flatnonzero(lg | sh)):          # the day's first such candle, either side
        j = int(j)
        if lg[j]:
            out.append(sig(b, j, 1, float(l[j]), "J9004_ORB_VWAP_RSI_LONG"))
        else:
            out.append(sig(b, j, -1, float(h[j]), "J9004_ORB_VWAP_RSI_SHORT"))
    return sorted_out(out)


def j90_04_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J90-05 Sahi: VWAP side + MACD cross + Supertrend turn in any order, stop the previous candle, out on the Supertrend's flip

def _st_macd(B, m, cache):
    key = ("j9005",)
    if key not in cache:
        cx = ctx(m, B, 5, cache)
        line, sl, _ = cx.macd(12, 26, 9)
        _, dirn = _supertrend(m, B, cache, 5)
        line, sl, dirn = np.asarray(line, float), np.asarray(sl, float), np.asarray(dirn)
        n = len(line)
        okm = np.isfinite(line) & np.isfinite(sl)
        mu, md, su, sd = (np.zeros(n, bool) for _ in range(4))
        mu[1:] = okm[1:] & okm[:-1] & (line[1:] > sl[1:]) & (line[:-1] <= sl[:-1])
        md[1:] = okm[1:] & okm[:-1] & (line[1:] < sl[1:]) & (line[:-1] >= sl[:-1])
        su[1:] = (dirn[1:] > 0) & (dirn[:-1] < 0)
        sd[1:] = (dirn[1:] < 0) & (dirn[:-1] > 0)
        cache[key] = (line, sl, dirn, mu, md, su, sd)
    return cache[key]


def _today(ev, pos):
    """True where the event ev has happened on this candle or earlier in the same session."""
    n = len(ev)
    last = np.maximum.accumulate(np.where(ev, np.arange(n), -1))
    return last >= np.arange(n) - pos


def j90_05(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    line, sl, dirn, mu, md, su, sd = _st_macd(B, m, cache)
    pos, ok, t0, _ = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    with np.errstate(invalid="ignore"):
        win = ok & (pos >= 3) & (t0 >= T(9, 30)) & (t0 + 5 <= T(14, 30)) & np.isfinite(vw)
        # the three conditions in any order (08:13-08:35): price above the VWAP, the MACD line above its signal after a
        # cross up today, the Supertrend green after a turn today; the candle on which the last of them comes true
        up3 = (c > vw) & (dirn > 0) & (line > sl) & _today(mu, pos) & _today(su, pos)
        dn3 = (c < vw) & (dirn < 0) & (line < sl) & _today(md, pos) & _today(sd, pos)
        # the candle before counts only inside the window: when all three already hold at 09:30, the 09:30 candle signals
        lg = win & up3 & ~np.r_[False, (up3 & win)[:-1]]
        sh = win & ~lg & dn3 & ~np.r_[False, (dn3 & win)[:-1]]
    out = []
    for j in np.flatnonzero(lg | sh):
        j = int(j)
        if lg[j]:
            out.append(sig(b, j, 1, float(l[j - 1]), "J9005_VWAP_MACD_ST_LONG"))
        else:
            out.append(sig(b, j, -1, float(h[j - 1]), "J9005_VWAP_MACD_ST_SHORT"))
    return sorted_out(out)


def j90_05_x(m, B, p, cache):
    b = B[5]
    _, _, dirn, _, _, _, _ = _st_macd(B, m, cache)
    return XExits(target_r=None, xbars=b, xlong=dirn < 0, xshort=dirn > 0)


# ═══ J93-01 Spider Software: breadth sets the side at 9:20, the first-hour candle of that colour broken, 3R ═══════════

def j93_01(m, B, p, cache):
    b = B[5]
    lo_band, hi_band = (0.0010, 0.0020) if "BANK" in str(m.name).upper() else (0.0011, 0.0017)
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(m.n_days):
        day = cx.get(str(m.date[d])) or {}
        ch = [r["chg0920"] for r in day.values() if "chg0920" in r and np.isfinite(r["chg0920"])]
        adv = sum(1 for x in ch if x > 0)
        dec = sum(1 for x in ch if x < 0)
        n = adv + dec
        if n < 20:
            continue
        side = 1 if adv - dec >= 0.10 * n else (-1 if dec - adv >= 0.10 * n else 0)
        js = L.days(b, d)
        if side == 0 or not _starts_open(b, js):
            continue
        cand = None
        for j in js:
            if int(b.ist0[j]) > T(9, 55):
                break
            rg = float(b.h[j] - b.l[j]) / float(b.c[j])
            if (green(b, j) if side > 0 else red(b, j)) and lo_band <= rg <= hi_band:
                cand = j
                break
        if cand is None:
            continue
        trig = float(b.h[cand]) if side > 0 else float(b.l[cand])
        stop = float(b.l[cand]) if side > 0 else float(b.h[cand])
        setup = "J9301_BREADTH_CANDLE_" + ("LONG" if side > 0 else "SHORT")
        for j in js:
            if j < cand:
                continue
            if int(b.ist0[j]) + 10 > T(11, 0):         # each order lives one candle: the last one ends at 11:00
                break
            if j == cand or (side > 0 and b.c[j] < trig) or (side < 0 and b.c[j] > trig):
                out.append(sig(b, j, side, stop, setup, entry_stop=trig, expire_k=L.expire(b, j, 1, js)))
    return sorted_out(out)


def j93_01_x(m, B, p, cache):
    return XExits(target_r=3.0)


# ═══ J93-03 Voice of Traders: elephant (Marubozu) candle at RSI 80 / 20 on 1-minute Bank Nifty ══════════════════════

def _elephant(B, cache):
    key = ("j9303",)
    if key not in cache:
        b = B[1]
        r = rsi(b.c, 14)
        rg = np.asarray(b.h - b.l, float)
        bd = np.abs(np.asarray(b.c - b.o, float))
        rm = I.mean_prev(rg, 20)
        el = (bd >= 0.85 * rg) & (rg >= 1.5 * np.nan_to_num(rm, nan=np.inf)) & (rg > 0)
        gr = np.asarray(b.c > b.o)
        cache[key] = (r, el & gr, el & ~gr & (np.asarray(b.c < b.o)))
    return cache[key]


def j93_03(m, B, p, cache):
    b = B[1]
    r, eg, er = _elephant(B, cache)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if jj < 1:
                continue
            if t0 >= T(10, 15):
                break
            if float(b.h[j] - b.l[j]) > 0.004 * float(b.c[j]):
                continue
            rr = (r[j], r[j - 1])
            if er[j] and np.nanmax(rr) > 80:
                out.append(sig(b, j, -1, float(b.h[j]), "J9303_ELEPHANT_RSI80_SHORT", entry_stop=float(b.l[j]),
                               expire_k=L.expire(b, j, 3, js)))
            elif eg[j] and np.nanmin(rr) < 20:
                out.append(sig(b, j, 1, float(b.l[j]), "J9303_ELEPHANT_RSI20_LONG", entry_stop=float(b.h[j]),
                               expire_k=L.expire(b, j, 3, js)))
    return sorted_out(out)


def j93_03_x(m, B, p, cache):
    b = B[1]
    r, eg, er = _elephant(B, cache)
    rr = np.nan_to_num(r, nan=50.0)
    return XExits(target_r=None, xbars=b, xlong=(rr > 80) | er, xshort=(rr < 20) | eg, max_hold=30)


# ═══ J96-01 Scientific Investor: first two hourly candles one colour beyond the VWAP, the 15-minute VWAP touch after 11:15

def j96_01(m, B, p, cache):
    b15 = B[15]
    b60 = L.sbars(m, 60, cache)
    vw15 = L.vwap(m, b15, cache)
    vw60 = L.vwap(m, b60, cache)
    out = []
    for d in range(m.n_days):
        h = L.days(b60, d)
        if len(h) < 2 or int(b60.ist0[h[0]]) != L.NSE_OPEN or int(b60.ist0[h[1]]) != T(10, 15):
            continue
        k1, k2 = h[0], h[1]
        if green(b60, k1) and green(b60, k2) and b60.c[k1] > vw60[k1] and b60.c[k2] > vw60[k2]:
            side = 1
        elif red(b60, k1) and red(b60, k2) and b60.c[k1] < vw60[k1] and b60.c[k2] < vw60[k2]:
            side = -1
        else:
            continue
        for j in L.days(b15, d):
            t0 = int(b15.ist0[j])
            if t0 < T(11, 15) or not np.isfinite(vw15[j]):
                continue
            if t0 + 15 > T(14, 30):
                break
            # the video's stop is the 15-minute close back across the VWAP (j96_01_x); the resting stop 1% from the fill
            # is for the desk's sizing and protection only (the video gives no price stop)
            if side > 0 and b15.l[j] <= vw15[j] < b15.c[j]:
                out.append(sig(b15, j, 1, float(b15.c[j]) * (1 - 0.01), "J9601_HOURLY_VWAP_TOUCH_LONG",
                               info={"stop_frac": 0.01}))
                break
            if side < 0 and b15.h[j] >= vw15[j] > b15.c[j]:
                out.append(sig(b15, j, -1, float(b15.c[j]) * (1 + 0.01), "J9601_HOURLY_VWAP_TOUCH_SHORT",
                               info={"stop_frac": 0.01}))
                break
    return sorted_out(out)


def j96_01_x(m, B, p, cache):
    b15 = B[15]
    vw15 = L.vwap(m, b15, cache)
    c = np.asarray(b15.c, float)
    return XExits(target_r=None, xbars=b15, xlong=c < np.nan_to_num(vw15, nan=-np.inf),
                  xshort=c > np.nan_to_num(vw15, nan=np.inf))


# ═══ J96-04 Scientific Investor: hammer after a steep 5-minute fall, its body's high crossed, stop its low, 2R ══════════

def j96_04(m, B, p, cache):
    b = B[5]
    pos, ok, t0, lastbar = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    n = len(c)
    if n < 8:
        return []
    cs = np.r_[0, np.cumsum(c < o)]
    nred6 = np.zeros(n, np.int64)
    nred6[6:] = cs[6:n] - cs[:n - 6]                              # red candles among the 6 before
    hi6 = np.full(n, np.nan)
    hi6[6:] = np.lib.stride_tricks.sliding_window_view(h, 6).max(axis=1)[:n - 6]   # highest high of the 6 before
    top, bot = np.maximum(o, c), np.minimum(o, c)
    bd, rg = top - bot, h - l
    stop = np.where((rg > 0.01 * c) & (bd > 0), (top + bot) / 2, l)
    with np.errstate(invalid="ignore"):
        hammer = (rg > 0) & (bot - l >= 2 * np.maximum(bd, 1e-9)) & (h - top <= bd)
        fall = (nred6 >= 5) & (_prev(c) <= 0.99 * hi6)
        cand = ok & (pos >= 6) & (t0 >= T(9, 45)) & (t0 + 5 <= T(14, 30)) & hammer & fall & (stop < top)
    out = []
    for j in np.flatnonzero(cand):
        j = int(j)
        out.append(sig(b, j, 1, float(stop[j]), "J9604_HAMMER_AFTER_FALL_LONG", entry_stop=float(top[j]),
                       expire_k=_exp(b, j, 2, lastbar)))
    return sorted_out(out)


def j96_04_x(m, B, p, cache):
    return XExits(target_r=2.0, be_at_r=1.0)


# ═══ J97-04 Malkansview: RSI holding 60 on 15-minute index bars, the green candle's low as stop, out after 5 candles ══

def j97_04(m, B, p, cache):
    b = B[15]
    r = rsi(b.c, 14)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if t0 + 15 < T(9, 45) or j < 4:
                continue
            if t0 + 15 > T(14, 0):
                break
            dip = j if (60 <= r[j] <= 63) else (j - 1 if 60 <= r[j - 1] <= 63 else None)
            if dip is None or not all(np.isfinite(r[k]) and r[k] > 60 for k in range(dip - 3, dip)):
                continue
            if green(b, j) and (dip == j or not green(b, dip)):
                out.append(sig(b, j, 1, float(b.l[j]), "J9704_RSI60_SUPPORT_LONG"))
                break
    return sorted_out(out)


def j97_04_x(m, B, p, cache):
    return XExits(target_r=None, max_hold=75)


# ═══ J98-01 Anant Ladha / Abhishek Kar: gap up on heavy volume rejected at the VWAP, short the breakdown, 2R / 30 min ═

def j98_01(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    out = []
    for d in range(1, m.n_days):
        row, day = _morning(p, m, d)
        if not row or "v0920" not in row or not row.get("v1avg10"):
            continue
        if row["gap"] < 0.01 or row["v0920"] < 3.0 * row["v1avg10"] or m.name not in L.ranked(day, "value_prev", 50):
            continue
        js = L.days(b, d)
        if not _starts_open(b, js):
            continue
        f = js[0]
        for jj, j in enumerate(js):
            if jj < 1:
                continue
            t0 = int(b.ist0[j])
            if t0 + 5 > T(10, 30) or not np.isfinite(vw[j]) or b.c[j] > vw[j]:
                break                                     # a close above the VWAP: the rejection failed
            if t0 >= T(9, 25) and red(b, j) and b.c[j] < vw[j] and b.c[j] < b.l[j - 1]:
                stop = float(b.h[f])
                if b.c[j] < stop <= 1.025 * float(b.c[j]):
                    out.append(sig(b, j, -1, stop, "J9801_GAPUP_VWAP_REJECT_SHORT"))
                break
    return sorted_out(out)


def j98_01_x(m, B, p, cache):
    return XExits(target_r=2.0, max_hold=6)


# ═══ J98-02 Anant Ladha: inside candle on 5-minute index bars, OCO break, trail 1R behind after 3R; a newer inside candle
# closes the old trade and replaces its orders ═══════════════════════════════════════════════════════════════════════

def _j9802_inside(b, cache):
    """Per candle of b: an inside candle of the same session (high and low within the candle before) whose body is not
    larger than that mother candle's body (10:52: a much bigger body than the mother's is avoided)."""
    key = ("j9802_ins", int(b.tf), id(b), len(b.c))
    if key not in cache:
        pos = _layout(b, cache)[0]
        o, h, l, c = _ohlc(b)
        ins = np.zeros(len(c), bool)
        ins[1:] = (h[1:] <= h[:-1]) & (l[1:] >= l[:-1]) & (np.abs(c[1:] - o[1:]) <= np.abs(c[:-1] - o[:-1]))
        cache[key] = ins & (pos >= 1)
    return cache[key]


def j98_02(m, B, p, cache):
    b = B[5]
    ins = _j9802_inside(b, cache)
    out = []
    for d in range(1, m.n_days):
        js = L.days(b, d)
        pd = L.prev_hlc(m, d)
        if not pd or not _starts_open(b, js) or not pd[2] > 0:
            continue
        g = float(b.o[js[0]]) / pd[2] - 1
        inside = [jj for jj in range(1, len(js)) if ins[js[jj]]]
        for n_i, jj in enumerate(inside):
            j = js[jj]
            t0 = int(b.ist0[j])
            if t0 < T(9, 20) or t0 + 5 > T(14, 30):
                continue
            late = t0 + 5 >= T(10, 45)                 # 1.5 hours after the open: trades against the gap are allowed
            allow_long, allow_short = g > -0.003 or late, g < 0.003 or late
            exp = L.expire(b, j, 3, js)
            if n_i + 1 < len(inside):
                exp = min(exp, int(b.i1[js[inside[n_i + 1]]]))          # a newer inside candle replaces the orders
            lo_, hi_ = float(b.l[j]), float(b.h[j])
            if hi_ <= lo_:
                continue
            short = sig(b, j, -1, hi_, "J9802_INSIDE_BREAK_SHORT", entry_stop=lo_, expire_k=exp)
            long_ = sig(b, j, 1, lo_, "J9802_INSIDE_BREAK_LONG", entry_stop=hi_, expire_k=exp,
                        alt=short if allow_short else None)
            if allow_long:
                out.append(long_)
            elif allow_short:
                out.append(short)
    return sorted_out(out)


def j98_02_x(m, B, p, cache):
    b = B[5]
    ins = _j9802_inside(b, cache)
    # a newer inside candle closes an open trade at the next open (08:49-09:20); the record's reverse=True lets that
    # candle's own orders fill from the same open
    return XExits(target_r=None, lock_at_r=3.0, lock_to_r=2.0, trail=("dist_r", 3.0, 1.0), xbars=b, xlong=ins, xshort=ins)


# ═══ J98-03 Anant Ladha: the previous day's high (low) reached, a red (green) candle, the next one closing beyond it, 2R ═

def j98_03(m, B, p, cache):
    b = B[5]
    pos, ok, t0, lastbar = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    out = []
    for d in range(1, m.n_days):
        a0, a1 = int(b.b0[d]), int(b.b1[d])
        if a1 <= a0 or not ok[a0]:
            continue
        pd = L.prev_hlc(m, d)
        if not pd:
            continue
        PH, PL = pd[0], pd[1]
        z = a0 + int(np.searchsorted(t0[a0:a1], T(14, 30) - 5, "right"))   # candles ending by 14:30
        if z <= a0:
            continue
        hh, ll, cc, oo = h[a0:z], l[a0:z], c[a0:z], o[a0:z]
        late = t0[a0:z] >= T(9, 30)
        th = np.flatnonzero(hh >= PH * (1 - 0.001))                # the first candle reaching the previous high
        if len(th):
            f = int(th[0])
            # a red candle back below the level, then the very next candle red and closing below its low (08:47)
            for i in f + np.flatnonzero((cc[f:] < oo[f:]) & (cc[f:] < PH) & late[f:]):
                q = int(i) + 1
                if q >= len(cc):
                    break
                if cc[q] < oo[q] and cc[q] < ll[i]:
                    hx = float(np.max(hh[f:q + 1]))                # the highest high since the level was reached
                    out.append(sig(b, a0 + q, -1, hx, "J9803_PDH_REJECT_SHORT"))
                    break
        tl = np.flatnonzero(ll <= PL * (1 + 0.001))
        if len(tl):
            f = int(tl[0])
            for i in f + np.flatnonzero((cc[f:] > oo[f:]) & (cc[f:] > PL) & late[f:]):
                q = int(i) + 1
                if q >= len(cc):
                    break
                if cc[q] > oo[q] and cc[q] > hh[i]:
                    lx = float(np.min(ll[f:q + 1]))
                    out.append(sig(b, a0 + q, 1, lx, "J9803_PDL_REJECT_LONG"))
                    break
    return sorted_out(out)


def j98_03_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J100-02 Stock Market Telugu: first 5-minute candle broken by a close; stop the breakout candle's other end when it
# is big (over 1.5x the first candle's range), else the first candle's other end; 2R ═══════════════════════════════════

def j100_02(m, B, p, cache):
    b = B[5]
    pos, ok, t0, _ = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    first = np.arange(len(c)) - pos
    H, Lo = h[first], l[first]
    R = H - Lo
    with np.errstate(invalid="ignore"):
        win = ok & (pos >= 1) & (t0 + 5 <= T(11, 0)) & (R > 0)
        big = (h - l) > 1.5 * R
        lg = win & (c > H)
        sh = win & (c < Lo)
    out = []
    for j in _first_per_day(b, np.flatnonzero(lg | sh)):          # the day's first close beyond, either side
        j = int(j)
        if lg[j]:
            out.append(sig(b, j, 1, float(l[j] if big[j] else Lo[j]), "J10002_FIRST5_BREAK_LONG"))
        else:
            out.append(sig(b, j, -1, float(h[j] if big[j] else H[j]), "J10002_FIRST5_BREAK_SHORT"))
    return sorted_out(out)


def j100_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J100-03 Stock Market Telugu: a green candle crossing up through the VWAP, its high broken, stop its low, 2R; a red
# candle closing down through the VWAP sells at once, stop the previous high, 2R ══════════════════════════════════════

def j100_03(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    pos, ok, t0, lastbar = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    with np.errstate(invalid="ignore"):
        win = ok & (t0 >= T(9, 30)) & (t0 + 5 <= T(14, 30)) & np.isfinite(vw)
        lg = win & (c > o) & (o < vw) & (vw < c)
        sh = win & (c < o) & (o > vw) & (vw > c)
    out = []
    for j in np.flatnonzero(lg | sh):
        j = int(j)
        if lg[j]:
            out.append(sig(b, j, 1, float(l[j]), "J10003_VWAP_CROSS_LONG", entry_stop=float(h[j]),
                           expire_k=_exp(b, j, 2, lastbar)))
        else:                    # sells at the next open; stop at "the previous high": the higher of this candle's and
            stop = float(max(h[j], h[j - 1])) if pos[j] >= 1 else float(h[j])        # the candle before's high
            out.append(sig(b, j, -1, stop, "J10003_VWAP_CROSS_SHORT"))
    return sorted_out(out)


def j100_03_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J100-04 Stock Market Telugu: Supertrend (10, 3) turning, stop the previous candle's extreme, 2R ═════════════════

def j100_04(m, B, p, cache):
    b = B[5]
    _, dirn = _supertrend(m, B, cache, 5)
    dirn = np.asarray(dirn)
    pos, ok, t0, _ = _layout(b, cache)
    o, h, l, c = _ohlc(b)
    d1 = np.r_[0, dirn[:-1]]
    with np.errstate(invalid="ignore"):
        win = ok & (pos >= 1) & (t0 >= T(9, 30)) & (t0 + 5 <= T(14, 30))
        lg = win & (dirn > 0) & (d1 < 0) & (_prev(l) < c)
        sh = win & (dirn < 0) & (d1 > 0) & (_prev(h) > c)
    out = []
    for j in np.flatnonzero(lg | sh):
        j = int(j)
        if lg[j]:
            out.append(sig(b, j, 1, float(l[j - 1]), "J10004_SUPERTREND_TURN_LONG"))
        else:
            out.append(sig(b, j, -1, float(h[j - 1]), "J10004_SUPERTREND_TURN_SHORT"))
    return sorted_out(out)


def j100_04_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ records ══════════════════════════════════════════════════════════════════════════════════════════════════════

_IDX = ("NIFTY", "BANKNIFTY")
_ONE = Limits(1)
_MANY = lambda n: Limits(n, False, False)  # noqa: E731

RECORDS = [
    dict(sid="J76-02", name="Day-high breakout on a 2x volume spurt above the VWAP from 09:45, stop under the VWAP, half at 1R, rest 2R, out on a close under the VWAP (5-minute stocks)",
         fn=j76_02, ex=j76_02_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Abhishek Kar", video="ViH9XBUVNo8",
         module="intraday-stocks"),
    dict(sid="J77-02", name="Fibonacci pivot crossed by a 5-minute candle with Supertrend (10, 3) and 15-minute ADX (14) > 20, stop the two candles' low (at most 0.43%), target the next pivot (or 0.43%), cost at halfway, two a day (Bank Nifty)",
         fn=j77_02, ex=j77_02_x, markets=("BANKNIFTY",), tfs=(5, 15), limits=_MANY(2), chan="Strategic Stocks (Booming Bulls)",
         video="6s2M61NbO2Q", module="index-intraday"),
    dict(sid="J78-02", name="Open = low first 5-minute candle (body 60%+, range under 2%, no gap down): stop-buy at its high for the next two candles (to 09:30), stop its low, 1R, out on a close back under its high",
         fn=j78_02, ex=j78_02_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Fun Techni By Adarsh", video="xZqMBPrdlbI",
         module="intraday-stocks"),
    dict(sid="J78-03", name="Gap scanner (an open 2.5% beyond the close and beyond the previous day's high / low, a 10-day average range over 2.5%, the first 5-minute candle's volume over the 75 before, the gap not filled in two candles): the 09:25 candle's gap-fill side on a 0.2% touch, its gap-direction side after a 5-minute close 0.2% beyond (next open), whichever first, stop its other end; no target until 13:00, then booked at the morning's high (low) when broken, else held to 15:10; after that stop the other side, 1:2",
         fn=j78_03, ex=j78_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(2), chan="Fun Techni By Adarsh", video="aNMzA8H7ehA",
         module="intraday-stocks"),
    dict(sid="J79-01", name="NIFTY's first 5-minute candle green; among NIFTY's 10 top gainers at 09:20, a green first 5-minute candle under 2%: stop-buy at its high until 10:30, stop its low, out at 13:00",
         fn=j79_01, ex=j79_01_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="King Research Academy", video="VirmTIz7Vjc",
         module="intraday-stocks", clock=("ist", 13 * 60 - 1), needs=("sj_morning", "sj_nifty")),
    dict(sid="J79-03", name="9:25 setup: NIFTY's first 5-minute candle green; a stock's 09:15 candle red by 0.5%+ and its 09:20 candle green: stop-buy 0.05% above the day's high until 10:45, stop the two candles' low, target 2% (mirror short on a red NIFTY candle)",
         fn=j79_03, ex=j79_03_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="King Research Academy", video="ATyrCCyJOhw",
         module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J79-05", name="ULTA-PULTA: after a 5%+ day (close to close), a next-day open above its high (below its low): sell-stop at that high (buy-stop at the low) re-placed each 5-minute candle until 09:30 (none when the 09:15 candle closes beyond it), stop the session's high (low) so far, target the 5% day's midpoint, out at 15:15",
         fn=j79_05, ex=j79_05_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="King Research Academy", video="ZMt6WRRgS9Y",
         module="intraday-stocks", clock=("ist", 15 * 60 + 14)),
    dict(sid="J79-06", name="ULTA-PULTA held open: the same 5%-day gap fade at the previous day's high (low), stop the session's high (low) so far, no target, out at 15:15",
         fn=j79_06, ex=j79_06_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="King Research Academy", video="ZMt6WRRgS9Y",
         module="intraday-stocks", clock=("ist", 15 * 60 + 14)),
    dict(sid="J84-01", name="NIFTY 50 stock's previous-day 2%+ move: the next day's 15-minute doji broken by a close, out on a 15-minute close back beyond its other end (protective stop twice as far), half at 1:1, rest trailed",
         fn=j84_01, ex=j84_01_x, markets=("NSE15",), tfs=(15,), limits=_ONE, chan="Nifty Trading by Prabhat Sir G",
         video="g1nvRSLjmSU", module="intraday-stocks"),
    dict(sid="J85-01", name="Traditional pivots on 5 minutes: a close through P, R1, R2 (down: P, S1, S2) or back above S1, S2 (below R1, R2), its high (low) broken; stop the 5-candle swing (a reclaim: the candle's other end); half at 1:1, the rest to R3 / S3 (a reclaim: the next level), out on a close beyond the previous swing",
         fn=j85_01, ex=j85_01_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Groww Telugu (Telugu Trader Shyam)",
         video="QxREGOR5StQ", module="intraday-stocks"),
    dict(sid="J86-01", name="3-minute Heikin Ashi: EMA 50, RSI 50 and Parabolic SAR agree; stop and trail at the SAR, out on its flip (index)",
         fn=j86_01, ex=j86_01_x, markets=_IDX, tfs=(3,), limits=_MANY(4), chan="Groww Malayalam", video="48hLwCExVJM",
         module="index-intraday"),
    dict(sid="J87-02", name="3% movers through the previous day's high (low) at 09:30: a 5-minute close beyond the first 15 minutes with half the body past it, stop the previous 15-minute candle, 1R",
         fn=j87_02, ex=j87_02_x, markets=("NSE5",), tfs=(5, 15), limits=_ONE, chan="Dhan Kannada", video="-v00FclwoZ0",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J87-03", name="20 EMA crossed above a rising VWAP: buy the pullback that touches the EMA, stop 0.1% under the VWAP, target the previous swing high when it is at least 2R away (mirror short), three a day (5-minute stocks)",
         fn=j87_03, ex=j87_03_x, markets=("NSE5",), tfs=(5,), limits=_MANY(3), chan="Dhan Kannada", video="g9qFrPtZbo8",
         module="intraday-stocks"),
    dict(sid="J90-02", name="Lines at the 09:15-09:20 high and low and one range beyond: 1-minute closes through them (and rejections) inside the outer lines, 20 NIFTY / 35 Bank Nifty points stop and target, no daily cap (index)",
         fn=j90_02, ex=j90_02_x, markets=_IDX, tfs=(1,), limits=_MANY(99), chan="SAHI", video="pJi3mrX3nn8",
         module="index-intraday"),
    dict(sid="J90-04", name="09:15-09:30 range broken by a strong 5-minute candle (the breakout candle itself) above the VWAP with RSI 70+ (mirror below / 30-), stop the candle's other end, 1R",
         fn=j90_04, ex=j90_04_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="SAHI", video="ZsIZCuyY2Sw",
         module="intraday-stocks"),
    dict(sid="J90-05", name="Price above the VWAP + MACD line above its signal + Supertrend (10, 3) green, each signal of today, in any order: in when the last comes true, stop the previous candle, out when the Supertrend flips (5-minute stocks)",
         fn=j90_05, ex=j90_05_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="SAHI", video="ZsIZCuyY2Sw",
         module="intraday-stocks"),
    dict(sid="J93-03", name="Elephant (Marubozu) candle with RSI over 80 (under 20) in the first hour of 1-minute Bank Nifty: its far end broken, stop its other end, out on the opposite extreme / elephant or after 30 minutes",
         fn=j93_03, ex=j93_03_x, markets=("BANKNIFTY",), tfs=(1,), limits=_MANY(2), chan="Voice of Traders (Spider Software)",
         video="Z-2TwZV7CDM", module="index-intraday"),
    dict(sid="J96-01", name="First two hourly candles green above the VWAP (red below): after 11:15 the 15-minute VWAP touch that holds, out on a 15-minute close across the VWAP (1% protective stop) or at 15:20",
         fn=j96_01, ex=j96_01_x, markets=("NSE15",), tfs=(15,), limits=_ONE, chan="Scientific Investor", video="M8kRr-6Uvv8",
         module="intraday-stocks", clock=("ist", 15 * 60 + 19)),
    dict(sid="J96-04", name="Hammer after a steep 5-minute fall: its body's high crossed within 2 candles, stop its low (half body when big), 2R, cost at 1R",
         fn=j96_04, ex=j96_04_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Scientific Investor", video="YNf5yRZ4e-4",
         module="intraday-stocks"),
    dict(sid="J97-04", name="RSI (14) holding 60 on 15-minute index bars: the green candle off the 60 line, stop its low, out after 5 candles",
         fn=j97_04, ex=j97_04_x, markets=_IDX, tfs=(15,), limits=_ONE, chan="Malkansview", video="Towyg2kYA64",
         module="index-intraday"),
    dict(sid="J98-01", name="Gap up 1%+ with a 3x first candle, rejected at the VWAP: short the red breakdown by 10:30, stop the first candle's high, 2R or out after 30 minutes (top-50 liquid stocks)",
         fn=j98_01, ex=j98_01_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Anant Ladha (with Abhishek Kar)",
         video="YhN4O3YVNYE", module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J98-02", name="Inside 5-minute candle (body not larger than the mother's): OCO break of its high / low (only the gap's side on a 0.3% gap until 10:45), stop its other end, trail 1R behind after 3R; a newer inside candle closes the trade and replaces the orders (index)",
         fn=j98_02, ex=j98_02_x, markets=_IDX, tfs=(5,), limits=_MANY(3), chan="Anant Ladha", video="UITJmOJIYjc",
         module="index-intraday", reverse=True),
    dict(sid="J98-03", name="Previous day's high (low) reached: a red (green) close back inside, the next candle red (green) closing beyond it confirms, in at the next open, stop at the extreme since the touch, 2R",
         fn=j98_03, ex=j98_03_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Anant Ladha", video="TC9gZ7MPUVg",
         module="intraday-stocks"),
    dict(sid="J100-02", name="First 5-minute candle broken by a close by 11:00: stop the breakout candle's other end when it is over 1.5x the first candle's range, else the first candle's other end, 2R",
         fn=j100_02, ex=j100_02_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Stock Market Telugu Tips", video="l0NzUgD8xKY",
         module="intraday-stocks"),
    dict(sid="J100-03", name="5-minute VWAP cross: a green candle crossing up, its high broken within 2 candles, stop its low; a red candle closing down through it sells at the next open, stop the previous high; 2R",
         fn=j100_03, ex=j100_03_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Stock Market Telugu Tips",
         video="rsijfa4olb4", module="intraday-stocks"),
    dict(sid="J100-04", name="Supertrend (10, 3) turning on 5 minutes: in at the next open, stop the previous candle's extreme, 2R",
         fn=j100_04, ex=j100_04_x, markets=("NSE5",), tfs=(5,), limits=_MANY(2), chan="Stock Market Telugu Tips",
         video="rsijfa4olb4", module="intraday-stocks"),
]

# Not registered (no account), code kept (sj_spec_w4.NOT_CODED):
# - J93-01 (blocked): complete and checked, but an index book that reads the stock pool's 09:20 breadth (sj_morning); the
#   desk's index pass reads only NIFTY and Bank Nifty and gives its books no pool context, so on the desk it would never
#   trade. Kept for the day the index pass is given that context.
# - J77-04 (incomplete, the lead's review of 6 Dec): the captions are too garbled to read the trade's direction (the
#   fragments at 02:02 and 03:07-03:25 suggest a fade of the gap, while this code trades continuation); never guessed.
# - J79-07 (incomplete, the lead's decision of 6 Dec): the 2.5R exit is read off his November 2019 results sheet, not
#   stated as a rule; the method itself is coded as J79-05 / J79-06.
INACTIVE = [
    dict(sid="J93-01", name="Pool breadth sets the side at 09:20; the first 09:15-09:55 candle of that colour and size broken (renewed after stops, three tries to 11:00), stop its other end, 3R (index)",
         fn=j93_01, ex=j93_01_x, markets=_IDX, tfs=(5,), limits=Limits(3), chan="Voice of Traders (Spider Software)",
         video="HPC3M0jYwX4", module="index-intraday", needs=("sj_morning",)),
    dict(sid="J77-04", name="Gap beyond the previous day's range: a 5-minute close beyond the 10-minute opening range on the gap's side, the range clear of the previous close, stop its other side, 2.25R",
         fn=j77_04, ex=j77_04_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="Strategic Stocks", video="Ts28YPUYbPQ",
         module="intraday-stocks"),
    dict(sid="J79-07", name="ULTA-PULTA at 1:2.5: the same 5%-day gap fade at the previous day's high (low), stop the session's high (low) so far, target 2.5R, out at 15:15",
         fn=j79_07, ex=j79_07_x, markets=("NSE5",), tfs=(5,), limits=_ONE, chan="King Research Academy", video="ZMt6WRRgS9Y",
         module="intraday-stocks", clock=("ist", 15 * 60 + 14)),
]
