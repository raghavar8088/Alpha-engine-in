"""List J block J3 (channels 51-75 of the owner's 100-channel Indian stock-intraday list): the coded methods. The
A-rules of each card (cards/<video>.txt) are this code; the E-rules are quoted on the card. Not backtested (the owner's
instruction): the desk paper-trades the records on real data.

Markets: NSE5 / NSE15 (the stock pool on 5- / 15-minute candles from 09:15 with real volume), NIFTY / BANKNIFTY (index
points on 5-minute candles built from one-minute rows; no real volume, so no VWAP there). Intraday books are out at 15:10
(the records' default clock). Nothing here reads a candle after the one it signals on: indicators run on completed
candles, previous-session values come from index d - 1, opening ranges are read only after their last candle and the
morning snapshot fields only at or after their time."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import sj_lib as L
from sj_lib import I, T, YI, Limits, XExits, ema, green, red, sig, sma, sorted_out
from yt_engine import Signal  # noqa: E402  (on the path sj_lib sets; J59-01's reverse is placed on a one-minute row)

NSE_OPEN = T(9, 15)
LAST = T(14, 45)                 # no new entry after this unless the card says otherwise


# ── shared pieces ────────────────────────────────────────────────────────────────────────────────────────────────

def _js(b, d):
    return L.days(b, d)


def _full(b, js) -> bool:
    return bool(js) and int(b.ist0[js[0]]) == NSE_OPEN


def _ok_time(b, j, lo, hi=LAST) -> bool:
    """The candle starts at or after `lo` and ends by `hi` (IST minutes)."""
    t0 = int(b.ist0[j])
    return t0 >= lo and t0 + int(b.tf) <= hi


def _ha(b, cache, key):
    """Heikin Ashi open / high / low / close of the candles of b, as a bars-like object (continuous across sessions)."""
    k = ("w3_ha", key)
    if k not in cache:
        ho, hc = YI.heikin_ashi(b)
        hh = np.maximum(b.h, np.maximum(ho, hc))
        hl = np.minimum(b.l, np.minimum(ho, hc))
        cache[k] = SimpleNamespace(o=ho, h=hh, l=hl, c=hc)
    return cache[k]


def _st(bars, n, mult, cache, key):
    """Supertrend (ATR n, factor mult) of bars -> (line, direction +1 / -1): yt_ind.supertrend's arithmetic step for step
    (TradingView's; the same numbers), on plain Python floats so a pass over the whole pool stays quick; cached."""
    k = ("w3_st", key, n, mult)
    if k not in cache:
        a = _atr(bars, n)
        hl2 = (np.asarray(bars.h, float) + np.asarray(bars.l, float)) / 2
        up, dn, A = (hl2 - mult * a).tolist(), (hl2 + mult * a).tolist(), a.tolist()
        C = np.asarray(bars.c, float).tolist()
        N = len(C)
        fu, fd = list(up), list(dn)
        dirn = [1] * N
        line = [float("nan")] * N
        for i in range(1, N):
            if A[i] != A[i]:                                   # the ATR is not known yet
                continue
            f1, g1, c1 = fu[i - 1], fd[i - 1], C[i - 1]
            if c1 > f1:                                        # False while f1 is NaN
                fu[i] = f1 if f1 > up[i] else up[i]            # = max(up[i], f1)
            if c1 < g1:
                fd[i] = g1 if g1 < dn[i] else dn[i]            # = min(dn[i], g1)
            if dirn[i - 1] == 1:
                dirn[i] = -1 if C[i] < fu[i] else 1
            else:
                dirn[i] = 1 if C[i] > fd[i] else -1
            line[i] = fu[i] if dirn[i] == 1 else fd[i]
        cache[k] = (np.asarray(line, float), np.asarray(dirn, int))
    return cache[k]


def _atr(bars, n):
    """yt_ind.atr (Wilder's RMA of the true range) step for step, on plain Python floats."""
    h, lw, c = np.asarray(bars.h, float), np.asarray(bars.l, float), np.asarray(bars.c, float)
    if not len(c):
        return np.zeros(0)
    pc = np.r_[c[0], c[:-1]]
    x = np.maximum(h, pc) - np.minimum(lw, pc)
    N, a = len(x), 1.0 / n
    s = float(np.nanmean(x[:n])) if N >= n else float(x[0])
    out = [float("nan")] * N
    if N >= n:
        out[n - 1] = s
    X = x.tolist()
    for i in range(n, N):
        s = s + a * (X[i] - s)
        out[i] = s
    return np.asarray(out, float)


def _rsi(x, n, cache, key):
    """sj_lib.rsi (bb_markets.rsi: Wilder-style smoothing from zero) step for step on plain Python floats; cached."""
    k = ("w3_rsi", key, n)
    if k not in cache:
        x = np.asarray(x, float)
        d = np.diff(x, prepend=x[0]) if len(x) else np.zeros(0)
        U, D = np.clip(d, 0, None).tolist(), np.clip(-d, 0, None).tolist()
        a = 1.0 / n
        ru, rd = [0.0] * len(U), [0.0] * len(U)
        su = sd = 0.0
        for i in range(len(U)):
            su = (1 - a) * su + a * U[i]
            sd = (1 - a) * sd + a * D[i]
            ru[i], rd[i] = su, sd
        ru, rd = np.asarray(ru, float), np.asarray(rd, float)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = 100 - 100 / (1 + ru / rd)
        cache[k] = np.where(rd == 0, 100.0, r)
    return cache[k]


def _psar(bars, cache, key, step=0.02, cap=0.2):
    """Parabolic SAR (Wilder) of bars -> (value, trend +1 / -1): yc_ind.psar's arithmetic step for step (the same
    numbers), on plain Python floats; cached, so the entry and exit functions share it."""
    k = ("w3_psar", key, step, cap)
    if k not in cache:
        H = np.asarray(bars.h, float).tolist()
        Lw = np.asarray(bars.l, float).tolist()
        C = np.asarray(bars.c, float).tolist()
        n = len(C)
        sar, trend = [float("nan")] * n, [0] * n
        if n >= 2:
            up = C[1] >= C[0]
            ep = H[1] if up else Lw[1]
            s = Lw[0] if up else H[0]
            af = step
            for i in range(1, n):
                s = s + af * (ep - s)
                if up:
                    s = min(s, Lw[i - 1], Lw[i - 2] if i >= 2 else Lw[i - 1])
                    if Lw[i] < s:
                        up, s, ep, af = False, ep, Lw[i], step
                    elif H[i] > ep:
                        ep, af = H[i], min(af + step, cap)
                else:
                    s = max(s, H[i - 1], H[i - 2] if i >= 2 else H[i - 1])
                    if H[i] > s:
                        up, s, ep, af = True, ep, H[i], step
                    elif Lw[i] < ep:
                        ep, af = Lw[i], min(af + step, cap)
                sar[i] = s
                trend[i] = 1 if up else -1
        cache[k] = (np.asarray(sar, float), np.asarray(trend, int))
    return cache[k]


def _tmask(b, lo, hi=LAST):
    """Per candle of b: it starts at or after `lo` and ends by `hi` (IST minutes) - _ok_time for every candle at once."""
    t0 = np.asarray(b.ist0, int)
    return (t0 >= lo) & (t0 + int(b.tf) <= hi)


def _fullmask(b, cache):
    """Per candle of b: its session's first candle starts at 09:15 (_full for every candle at once); cached."""
    k = ("w3_full", int(b.tf), id(b))
    if k not in cache:
        ok = np.zeros(len(b.c), bool)
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z > a and int(b.ist0[a]) == NSE_OPEN:
                ok[a:z] = True
        cache[k] = ok
    return cache[k]


def _vwap(m, b, cache):
    return L.vwap(m, b, cache)


def _vwap_sd(m, b, cache):
    """Session VWAP and the volume-weighted standard deviation of the rows' typical price, at each candle's last row."""
    k = ("w3_vwsd", int(b.tf), id(b))
    if k not in cache:
        tp = (np.asarray(m.h, float) + np.asarray(m.l, float) + np.asarray(m.c, float)) / 3
        v = np.asarray(m.vol, float)
        mid = np.full(len(b.c), np.nan)
        sd = np.full(len(b.c), np.nan)
        for d in range(m.n_days):
            a, z = int(m.d0[d]), int(m.d1[d])
            js = np.arange(int(b.b0[d]), int(b.b1[d]))
            if z <= a or not len(js):
                continue
            cv = np.cumsum(v[a:z])
            cpv = np.cumsum(tp[a:z] * v[a:z])
            cp2v = np.cumsum(tp[a:z] * tp[a:z] * v[a:z])
            r = np.asarray(b.i1, int)[js] - a                   # each candle's last row, within the session
            pos = cv[r] > 0
            jj, rr = js[pos], r[pos]
            mu = cpv[rr] / cv[rr]
            mid[jj] = mu
            sd[jj] = np.sqrt(np.maximum(cp2v[rr] / cv[rr] - mu * mu, 0.0))
        cache[k] = (mid, sd)
    return cache[k]


def _hammer(b, j) -> bool:
    bd = abs(float(b.c[j] - b.o[j]))
    lw = min(b.o[j], b.c[j]) - b.l[j]
    uw = b.h[j] - max(b.o[j], b.c[j])
    return bd > 0 and lw >= 2 * bd and uw <= bd


def _star(b, j) -> bool:
    """Shooting star: upper wick at least twice the body, lower wick at most the body."""
    bd = abs(float(b.c[j] - b.o[j]))
    lw = min(b.o[j], b.c[j]) - b.l[j]
    uw = b.h[j] - max(b.o[j], b.c[j])
    return bd > 0 and uw >= 2 * bd and lw <= bd


def _marubozu(b, j, side) -> bool:
    r = float(b.h[j] - b.l[j])
    bd = float(b.c[j] - b.o[j]) * side
    return r > 0 and bd >= 0.8 * r


def _bull_engulf(b, j) -> bool:
    return j >= 1 and green(b, j) and red(b, j - 1) and b.o[j] <= b.c[j - 1] and b.c[j] >= b.o[j - 1]


def _bear_engulf(b, j) -> bool:
    return j >= 1 and red(b, j) and green(b, j - 1) and b.o[j] >= b.c[j - 1] and b.c[j] <= b.o[j - 1]


def _pct(px, nifty_pts):
    """A NIFTY point distance as the same share of price (NIFTY ~26,000)."""
    return nifty_pts / 26000.0 * px


def _morning(p, m, d):
    return ((p.get("ctx") or {}).get("sj_morning") or {}).get(str(m.date[d]))


# ═══ J52-01 Groww Tamil: Heikin Ashi scalp, fresh Parabolic SAR flip + SMA 50 + RSI 50, stop at the candle, out on the next flip

def j52_01(m, B, p, cache):
    b = B[5]
    ha = _ha(b, cache, 5)
    s50 = sma(ha.c, 50)
    r = _rsi(ha.c, 14, cache, "ha5")
    sar, tr = _psar(ha, cache, 5)
    N = len(b.c)
    if N < 2:
        return []
    idx = np.arange(N)
    flip = np.zeros(N, bool)
    flip[1:] = (tr[1:] != 0) & (tr[1:] != tr[:-1])
    phase = np.maximum.accumulate(np.where(flip, idx, -1))   # the candle on which the current SAR phase began
    first = np.asarray(b.b0, int)[np.asarray(b.day, int)]   # each candle's session's first candle
    with np.errstate(invalid="ignore"):
        ok = (_fullmask(b, cache) & _tmask(b, T(9, 30)) & (phase >= first)
              & np.isfinite(s50) & np.isfinite(r) & np.isfinite(sar))
        lng = (tr > 0) & (ha.c > ha.o) & (ha.c > s50) & (r > 50) & (sar < b.c)
        sht = (tr < 0) & (ha.c < ha.o) & (ha.c < s50) & (r < 50) & (sar > b.c)
    cand = np.flatnonzero(ok & (lng | sht))
    out = []
    if len(cand):
        _, at = np.unique(phase[cand], return_index=True)    # the first qualifying candle of each phase begun today
        for j in cand[at]:
            j = int(j)
            side = int(tr[j])
            stop = float(ha.l[j]) if side > 0 else float(ha.h[j])   # the initial stop: the entry candle's low (high)
            if (float(b.c[j]) - stop) * side <= 0:
                continue
            out.append(sig(b, j, side, stop, "J5201_HA_PSAR_" + ("LONG" if side > 0 else "SHORT")))
    return sorted_out(out)


def j52_01_x(m, B, p, cache):
    b = B[5]
    ha = _ha(b, cache, 5)
    _, tr = _psar(ha, cache, 5)
    return XExits(target_r=None, xbars=b, xlong=tr < 0, xshort=tr > 0)


# ═══ J52-02 Groww Tamil: pin bar dipping through the Supertrend (10, 3) line, closing back on the trend side, 1:2 ═════

def j52_02(m, B, p, cache):
    b = B[5]
    line, dirn = _st(b, 10, 3.0, cache, 5)
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        if not _full(b, js):
            continue
        for j in js:
            if j < 1 or not _ok_time(b, j, T(9, 20)) or not np.isfinite(line[j - 1]):
                continue
            bd = abs(float(b.c[j] - b.o[j]))
            lw = min(b.o[j], b.c[j]) - b.l[j]
            uw = b.h[j] - max(b.o[j], b.c[j])
            lv = float(line[j - 1])
            if dirn[j] > 0 and dirn[j - 1] > 0 and b.l[j] < lv < b.c[j] and bd > 0 and lw >= 2 * bd:
                out.append(sig(b, j, 1, float(b.l[j]), "J5202_ST_PINBAR_LONG"))
                break
            if dirn[j] < 0 and dirn[j - 1] < 0 and b.h[j] > lv > b.c[j] and bd > 0 and uw >= 2 * bd:
                out.append(sig(b, j, -1, float(b.h[j]), "J5202_ST_PINBAR_SHORT"))
                break
    return sorted_out(out)


def j52_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J53-01 Zebu: gap beyond yesterday's range, the first 5 minutes hold beyond the open, stop at the open, 10 minutes ═

def j53_01(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        js = _js(b, d)
        if not _full(b, js):
            continue
        pd = L.prev_hlc(m, d)
        if not pd:
            continue
        H, Lo, _ = pd
        j0 = js[0]
        op = float(b.o[j0])
        k_last = int(b.i1[j0]) + 2                            # the 09:25 row (one row per 5 minutes): out at its close
        if op > H and b.l[j0] >= op and b.c[j0] > op:
            out.append(sig(b, j0, 1, op, "J5301_GAP_UP_HOLD_LONG", info={"k_last": k_last}))
        elif op < Lo and b.h[j0] <= op and b.c[j0] < op:
            out.append(sig(b, j0, -1, op, "J5301_GAP_DOWN_HOLD_SHORT", info={"k_last": k_last}))
    return sorted_out(out)


def j53_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J55-01/02/03 Groww Kannada: first 5-minute candle open = high / open = low ═════════════════════════════════════

def _ohol(m, B, p, cache, mode):
    b = B[5]
    st_dir = _st(b, 7, 3.0, cache, 5)[1] if mode == "st" else None
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        if len(js) < 2 or not _full(b, js):
            continue
        j0 = js[0]
        o, h, l, c = float(b.o[j0]), float(b.h[j0]), float(b.l[j0]), float(b.c[j0])
        side = 1 if (l >= o and c > o) else (-1 if (h <= o and c < o) else 0)
        if side == 0:
            continue
        tag = {"base": "J5501", "st": "J5502", "pct": "J5503"}[mode]
        name = tag + ("_OPEN_LOW_LONG" if side > 0 else "_OPEN_HIGH_SHORT")
        if mode == "pct":
            stop = c * (1 - 0.01 * side)
            out.append(sig(b, j0, side, stop, name, info={"stop_frac": 0.01}))
            continue
        stop = l * (1 - 0.001) if side > 0 else h * (1 + 0.001)     # her 2-3 point buffer (3182 under a 3185 low)
        if st_dir is None:
            out.append(sig(b, j0, side, stop, name))
            continue
        for j in js[:3]:                    # the Supertrend may agree on the 09:15 candle or confirm by the third
            if int(st_dir[j]) == side:
                if (stop - float(b.c[j])) * side < 0:
                    out.append(sig(b, j, side, stop, name))
                break
    return sorted_out(out)


def j55_01(m, B, p, cache):
    return _ohol(m, B, p, cache, "base")


def j55_02(m, B, p, cache):
    return _ohol(m, B, p, cache, "st")


def j55_03(m, B, p, cache):
    return _ohol(m, B, p, cache, "pct")


def j55_01_x(m, B, p, cache):
    return XExits(target_r=3.0)


def j55_03_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J55-04 Groww Kannada: triple SMA 10 / 20 / 42, the fast crossing both, morning gainers (losers) only ═══════════

def j55_04(m, B, p, cache):
    b = B[5]
    f, md, sl = sma(b.c, 10), sma(b.c, 20), sma(b.c, 42)
    out = []
    for d in range(1, m.n_days):
        day = _morning(p, m, d)
        if not day or m.name not in day:
            continue
        ups = L.ranked(day, "chg0920", 10, top=True, cond=lambda r: r["chg0920"] > 0)
        dns = L.ranked(day, "chg0920", 10, top=False, cond=lambda r: r["chg0920"] < 0)
        want = 1 if m.name in ups else (-1 if m.name in dns else 0)
        if want == 0:
            continue
        js = _js(b, d)
        if len(js) < 2 or not _full(b, js) or int(b.ist0[js[1]]) != T(9, 20):
            continue

        def fin(k):
            return k is not None and k >= 0 and all(np.isfinite(x) for x in (f[k], md[k], sl[k]))

        def beyond(k):                                           # the fast SMA beyond both others on the wanted side
            return (f[k] > md[k] and f[k] > sl[k]) if want > 0 else (f[k] < md[k] and f[k] < sl[k])

        def emit(j):
            if want > 0:
                out.append(sig(b, j, 1, float(b.l[j]), "J5504_TRIPLE_MA_LONG", entry_stop=float(b.h[j]) * 1.0005,
                               expire_k=L.expire(b, j, 2, js)))
            else:
                out.append(sig(b, j, -1, float(b.h[j]), "J5504_TRIPLE_MA_SHORT", entry_stop=float(b.l[j]) * 0.9995,
                               expire_k=L.expire(b, j, 2, js)))

        # the 09:20 candle is the confirmation candle for a cross on it, on the ignored 09:15 candle, or since the
        # previous session's last candle that could signal (a cross seen the previous day is traded next morning)
        j0, j1 = js[0], js[1]
        prev = [k for k in _js(b, d - 1) if int(b.ist0[k]) + int(b.tf) <= LAST]
        jp = prev[-1] if prev else None
        if fin(j0) and fin(j1) and beyond(j1) and (not beyond(j0) or (fin(jp) and not beyond(jp))):
            emit(j1)
            continue
        for j in js[2:]:
            if not _ok_time(b, j, T(9, 20)):
                continue
            if not (fin(j) and fin(j - 1)):
                continue
            if beyond(j) and not beyond(j - 1):
                emit(j)
                break
    return sorted_out(out)


def j55_04_x(m, B, p, cache):
    b = B[5]
    f, md = sma(b.c, 10), sma(b.c, 20)
    ok = np.isfinite(f) & np.isfinite(md)
    return XExits(target_r=None, xbars=b, xlong=ok & (f <= md), xshort=ok & (f >= md))


# ═══ J55-05 Groww Kannada: Heikin Ashi scalp, SMA 200 + Supertrend (10, 3) + RSI 50, out on the first breach ════════

def _j5505_state(m, B, cache):
    k = ("w3_j5505",)
    if k not in cache:
        b = B[5]
        ha = _ha(b, cache, 5)
        s200 = sma(ha.c, 200)
        r = _rsi(ha.c, 14, cache, "ha5")
        line, dirn = _st(ha, 10, 3.0, cache, "ha5")
        ok = np.isfinite(s200) & np.isfinite(r) & np.isfinite(line)
        up = ok & (ha.c > ha.o) & (ha.c > s200) & (dirn > 0) & (r > 50)
        dn = ok & (ha.c < ha.o) & (ha.c < s200) & (dirn < 0) & (r < 50)
        cache[k] = (line, up, dn)
    return cache[k]


def j55_05(m, B, p, cache):
    b = B[5]
    line, up, dn = _j5505_state(m, B, cache)
    N = len(b.c)
    if N < 2:
        return []
    ok = _fullmask(b, cache) & _tmask(b, T(9, 20))
    ok[0] = False
    with np.errstate(invalid="ignore"):
        lng = ok & up & ~np.r_[False, up[:-1]] & (line < b.c)    # a fresh alignment: not aligned on the candle before
        sht = ok & dn & ~np.r_[False, dn[:-1]] & (line > b.c)
    out = []
    for j in np.flatnonzero(lng | sht):
        j = int(j)
        if lng[j]:
            out.append(sig(b, j, 1, float(line[j]), "J5505_HA_ST_LONG"))
        else:
            out.append(sig(b, j, -1, float(line[j]), "J5505_HA_ST_SHORT"))
    return sorted_out(out)


def j55_05_x(m, B, p, cache):
    b = B[5]
    line, up, dn = _j5505_state(m, B, cache)
    lv = np.where(np.isfinite(line), line, np.nan)
    return XExits(target_r=None, trail=("level", b, lv, lv), xbars=b, xlong=~up, xshort=~dn)


# ═══ J57-02 / J57-03 PaisaToBanega: one 30-minute candle's high / low broken (one cancels the other), 5% stop, to 15:10 ═

def _j57(m, B, cache, nth, start, tag):
    """The nth 30-minute candle of the day (0-based, it must start at `start`): after it closes, a stop-buy at its high
    and a stop-sell at its low, one cancelling the other, valid to the 15:05 candle; a 5% stop from the fill (his Rs 500
    maximum loss on Rs 10,000 invested without margin); NIFTY 50 stocks only."""
    if m.name not in L.NIFTY50:                            # backtested on 'NIFTY stocks' (UOszMkOBgXA 01:58)
        return []
    b30 = L.sbars(m, 30, cache)
    b5 = B[5]
    out = []
    for d in range(m.n_days):
        js = L.days(b30, d)
        js5 = _js(b5, d)
        if len(js) <= nth + 1 or not _full(b30, js) or int(b30.ist0[js[nth]]) != start or not js5:
            continue
        j = js[nth]
        hi, lo = float(b30.h[j]), float(b30.l[j])
        if not hi > lo:
            continue
        ends = [k for k in js5 if int(b5.ist0[k]) + int(b5.tf) <= T(15, 10)]
        if not ends or int(b5.i1[ends[-1]]) <= int(b30.i1[j]):
            continue
        k_exp = int(b5.i1[ends[-1]])                       # the orders run the whole day
        s_short = sig(b30, j, -1, lo * 1.05, tag + "_SHORT", entry_stop=lo, expire_k=k_exp, info={"stop_frac": 0.05})
        out.append(sig(b30, j, 1, hi * 0.95, tag + "_LONG", entry_stop=hi, expire_k=k_exp, info={"stop_frac": 0.05},
                       alt=s_short))
    return sorted_out(out)


def j57_02(m, B, p, cache):
    return _j57(m, B, cache, 1, T(9, 45), "J5702_ORB30_SECOND")     # the second candle, 09:45-10:15


def j57_03(m, B, p, cache):
    return _j57(m, B, cache, 5, T(11, 45), "J5703_ORB30_SIXTH")     # the sixth candle, 11:45-12:15


def j57_02_x(m, B, p, cache):
    return XExits(target_r=None)                           # no target: the stop or the 15:10 square-off


# ═══ J57-04 PaisaToBanega: the 12 PM 15-minute candle broken either way, stop at the other side, the counter trade ══════

def j57_04(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        if not _full(b, js):
            continue
        noon = [j for j in js if int(b.ist0[j]) == T(12, 0)]
        if not noon:
            continue
        j = noon[0]                                        # the 12:00-12:15 candle
        up, dn = float(b.h[j]) * 1.0005, float(b.l[j]) * 0.9995    # his 1877 over a 1876 high, 1869 under 1870
        if not up > dn:
            continue
        ends = [k for k in js if int(b.ist0[k]) + int(b.tf) <= LAST]
        if not ends or int(b.i1[ends[-1]]) <= int(b.i1[j]):
            continue
        k_exp = int(b.i1[ends[-1]])                        # orders live to 14:45
        s_short = sig(b, j, -1, up, "J5704_NOON15_SHORT", entry_stop=dn, expire_k=k_exp)
        out.append(sig(b, j, 1, dn, "J5704_NOON15_LONG", entry_stop=up, expire_k=k_exp, alt=s_short))
        # the counter trade, walked on the stock's 5-minute rows: the first level touched is the first trade; when its
        # stop (the other order's level) is touched, the other side's stop-entry at that level is placed on the next
        # row (so it can never share the first trade's exit row), stop at the far level. Rows up to the stop only.
        side = 0
        half = getattr(m, "half", None)
        for r in range(int(b.i1[j]) + 1, k_exp + 1):
            hf = float(half[r]) if half is not None else 0.0     # the engine's touch tests include the half spread
            h_, l_ = float(m.h[r]) + hf, float(m.l[r]) - hf
            if side == 0:
                hit_up, hit_dn = h_ >= up, l_ <= dn
                if hit_up and hit_dn:
                    break                                  # both levels in one row: no first trade (one cancels the other)
                if hit_up or hit_dn:
                    side = 1 if hit_up else -1
                continue
            if (l_ <= dn) if side > 0 else (h_ >= up):
                rs = -side
                edge, far = (up, dn) if rs > 0 else (dn, up)
                if r + 1 < k_exp:
                    out.append(Signal(int(d), r + 1, rs, float(far), "J5704_NOON15_COUNTER_" + ("LONG" if rs > 0 else "SHORT"),
                                      entry_stop=float(edge), expire_k=k_exp))
                break
    return sorted_out(out)


# ═══ J58-01 Alice Blue: day opened below the pivot, a 5-minute close back above it; swing stop, half R1, rest R2 (long only)

def j58_01(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        js = _js(b, d)
        if not pd or len(js) < 3 or not _full(b, js):
            continue
        pv = L.floor_pivots(*pd)
        P, R1, R2, S1 = pv["P"], pv["R1"], pv["R2"], pv["S1"]
        op = float(b.o[js[0]])
        if not (S1 <= op < P):                    # long only: the video's system is for a day that opened below the pivot
            continue
        for jj, j in enumerate(js):
            if jj == 0 or not _ok_time(b, j, T(9, 20)):
                continue
            seg = js[max(0, jj - 5):jj + 1]
            if b.c[j] > P:
                trig = float(b.h[j]) * 1.0005
                stop = float(np.min(b.l[seg]))
                if R1 > trig and stop < trig:
                    out.append(sig(b, j, 1, stop, "J5801_PIVOT_RECLAIM_LONG", entry_stop=trig,
                                   expire_k=L.expire(b, j, 2, js), target_px=float(R2), info={"partial_px": float(R1)}))
                break
    return sorted_out(out)


def j58_01_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True, partial_be=True)


# ═══ J59-01 Alice Blue Telugu: 5 EMA untouched candle, OCO touch of its range, 1R, one reverse (2 boxes) after a stop ═

def j59_01(m, B, p, cache):
    b = B[5]
    e5 = ema(b.c, 5)
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        if not _full(b, js):
            continue
        alert = None
        for j in js:
            if not np.isfinite(e5[j]) or not _ok_time(b, j, NSE_OPEN):
                continue
            if b.h[j] < e5[j] or b.l[j] > e5[j]:
                alert = j
                break
        if alert is None:
            continue
        hi, lo = float(b.h[alert]), float(b.l[alert])
        ends = [k for k in js if int(b.ist0[k]) + int(b.tf) <= LAST]
        if not ends or int(b.i1[ends[-1]]) <= int(b.i1[alert]):
            continue
        k_exp = int(b.i1[ends[-1]])
        box = hi - lo
        if not box > 0:
            continue
        # the touch of the box's edge enters (no buffer); one cancels the other
        # the 1:1 target is one box beyond the edge as a price, so the engine's target is the walk's below (1R measured
        # from a slipped fill would sit a little farther out than the level the walk tests)
        s_short = sig(b, alert, -1, hi, "J5901_EMA5_BOX_SHORT", entry_stop=lo, expire_k=k_exp, target_px=lo - box)
        out.append(sig(b, alert, 1, lo, "J5901_EMA5_BOX_LONG", entry_stop=hi, expire_k=k_exp, target_px=hi + box,
                       alt=s_short))
        # the reverse trade, walked on the index's one-minute rows after the box candle: the first touch sets the side;
        # when its stop (the other edge) is touched before its 1:1 target, the reverse is a stop-entry at that edge,
        # placed on the next row (so it can never share the first trade's exit row), stop at the far edge, target the
        # lost plus the wanted points (twice the box). Only rows up to the stop's row are read.
        side, tgt = 0, None
        for r in range(int(b.i1[alert]) + 1, k_exp + 1):
            h_, l_ = float(m.h[r]), float(m.l[r])
            if side == 0:
                up_hit, dn_hit = h_ >= hi, l_ <= lo
                if up_hit and dn_hit:
                    break                                      # both edges in one minute: no trade
                if not (up_hit or dn_hit):
                    continue
                side = 1 if up_hit else -1
                tgt = hi + box if side > 0 else lo - box
                if ((l_ <= lo) if side > 0 else (h_ >= hi)) or ((h_ >= tgt) if side > 0 else (l_ <= tgt)):
                    break                                      # stop or target in the trigger minute: order unknown
                continue
            if (h_ >= tgt) if side > 0 else (l_ <= tgt):
                break                                          # the first trade made its target: the day is done
            if (l_ <= lo) if side > 0 else (h_ >= hi):
                rs = -side
                edge, far = (hi, lo) if rs > 0 else (lo, hi)
                if r + 1 < k_exp:
                    out.append(Signal(int(d), r + 1, rs, float(far), "J5901_EMA5_REVERSE_" + ("LONG" if rs > 0 else "SHORT"),
                                      entry_stop=float(edge), expire_k=k_exp, target_px=float(edge + rs * 2 * box)))
                break
    return sorted_out(out)


def j59_01_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J59-03 Alice Blue Telugu: CPR side + Supertrend side, a reversal candle retesting the Supertrend or the CPR, trailed ═

def j59_03(m, B, p, cache):
    b = B[5]
    line, dirn = _st(b, 10, 3.0, cache, 5)
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        js = _js(b, d)
        if not pd or not _full(b, js):
            continue
        _, bc, tc, _ = L.cpr(*pd)
        for j in js:
            if j < 1 or not _ok_time(b, j, T(9, 30), T(14, 30)) or not np.isfinite(line[j]):
                continue
            c = float(b.c[j])
            tol = 0.0002 * c
            # both sides already agreed on the candle before: a pull-back to the level, not the candle that breaks it
            if (c > tc and dirn[j] > 0 and b.c[j - 1] > tc and dirn[j - 1] > 0
                    and (_bull_engulf(b, j) or _hammer(b, j))):
                if b.l[j] <= line[j] + tol or b.l[j] <= tc + tol:
                    out.append(sig(b, j, 1, float(b.l[j]) * 0.9999, "J5903_CPR_ST_RETEST_LONG",
                                   entry_stop=float(b.h[j]) * 1.0001, expire_k=L.expire(b, j, 2, js)))
                    break
            if (c < bc and dirn[j] < 0 and b.c[j - 1] < bc and dirn[j - 1] < 0
                    and (_bear_engulf(b, j) or _star(b, j))):
                if b.h[j] >= line[j] - tol or b.h[j] >= bc - tol:
                    out.append(sig(b, j, -1, float(b.h[j]) * 1.0001, "J5903_CPR_ST_RETEST_SHORT",
                                   entry_stop=float(b.l[j]) * 0.9999, expire_k=L.expire(b, j, 2, js)))
                    break
    return sorted_out(out)


def j59_03_x(m, B, p, cache):
    b = B[5]                         # his candle-to-candle trail (29:09): the stop follows each completed candle's low (high)
    return XExits(target_r=None, trail=("level", b, np.asarray(b.l, float), np.asarray(b.h, float)))


# ═══ J60-02 Breakout with Motilal Oswal: first 15-minute range broken by a 15-minute close on the VWAP's side, 1:2, re-entry ═

def j60_02(m, B, p, cache):
    b = B[15]
    vw = _vwap(m, b, cache)
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        orr = L.opening_range(b, d, 15)
        if orr is None:
            continue
        hi, lo, last = orr
        first = 0                                    # the side of the first close beyond the 09:15 range
        day_hi, day_lo = -np.inf, np.inf             # the session's extremes over the candles before j
        for j in js:
            ok = j > last and _ok_time(b, j, T(9, 30), T(14, 45)) and np.isfinite(vw[j])
            c = float(b.c[j])
            side = 0
            if ok and first == 0:
                side = first = 1 if c > hi else (-1 if c < lo else 0)
            elif ok and ((first > 0 and c < day_lo) or (first < 0 and c > day_hi)):
                side = -first                        # later the day's opposite extreme breaks: once more the other way
            if side and (c - float(vw[j])) * side > 0:
                out.append(sig(b, j, side, float(b.l[j]) * 0.9995 if side > 0 else float(b.h[j]) * 1.0005,
                               "J6002_ORB15_VWAP_" + ("LONG" if side > 0 else "SHORT")
                               + ("_REENTRY" if side != first else "")))
            if side and side != first:
                break
            day_hi, day_lo = max(day_hi, float(b.h[j])), min(day_lo, float(b.l[j]))
    return sorted_out(out)


def j60_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J60-03 Breakout with Motilal Oswal: 09:15-09:35 range on NIFTY, a 5-minute close beyond, 30 points, 1.5R, a second trade

def j60_03(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        orr = L.opening_range(b, d, 20)
        o15 = L.opening_range(b, d, 15)
        if orr is None or o15 is None:
            continue
        hi, lo, last = orr
        big = o15[0] - o15[1]                         # the first 15-minute candle's range (known at 09:30)

        def emit(j, side, tag):
            c = float(b.c[j])
            # 30 NIFTY points; half the first 15-minute candle when that candle is very large (09:36: 50 points)
            dist = 0.5 * big if big >= _pct(c, 100) else _pct(c, 30)
            out.append(sig(b, j, side, c - side * dist, "J6003_ORB20_" + ("LONG" if side > 0 else "SHORT") + tag,
                           info={"stop_dist": dist}))
            return dist

        win = [j for j in js if j > last and _ok_time(b, j, T(9, 35), T(14, 50))]   # signal candles 09:35-14:45
        first = next((j for j in win if b.c[j] > hi or b.c[j] < lo), None)
        if first is None:
            continue
        side = 1 if b.c[first] > hi else -1
        dist = emit(first, side, "")
        # walk the first trade on the one-minute rows (entry at the next open, the stop from the fill, 1.5R) to learn
        # how it ended: after a target only the opposite side may follow; after a stop either side (a fresh close)
        r0, r_end = int(b.i1[first]) + 1, int(m.d1[d]) - 1
        if r0 > r_end:
            continue
        ent = float(m.o[r0])
        stp, tgt = ent - side * dist, ent + side * 1.5 * dist
        how, r_x = None, None
        for r in range(r0, r_end + 1):
            if (m.l[r] <= stp) if side > 0 else (m.h[r] >= stp):
                how, r_x = "stop", r
                break
            if (m.h[r] >= tgt) if side > 0 else (m.l[r] <= tgt):
                how, r_x = "target", r
                break
        if how is None:
            continue
        for j in win:
            if j <= first or int(b.i1[j]) <= r_x:
                continue
            c, cp = float(b.c[j]), float(b.c[j - 1])
            for s2 in (-side, side) if how == "stop" else (-side,):
                if (c > hi and cp <= hi) if s2 > 0 else (c < lo and cp >= lo):     # a fresh close beyond that side
                    emit(j, s2, "_AGAIN" if s2 == side else "_REVERSE")
    return sorted_out(out)


def j60_03_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ J67-01 Stock Market Telugu Tips: Supertrend turning up with VWAP, RSI 30-50 and a volume rise; out on the turn down ═

def j67_01(m, B, p, cache):
    b = B[5]
    line, dirn = _st(b, 10, 3.0, cache, 5)
    r = _rsi(b.c, 14, cache, 5)
    vw = _vwap(m, b, cache)
    vol = L.bar_vol(m, b, cache)
    dprev = np.r_[0, dirn[:-1]]
    out = []
    for j in np.flatnonzero((dirn > 0) & (dprev < 0)):
        j = int(j)
        t0 = int(b.ist0[j])
        if j < 11 or not (T(9, 20) <= t0 <= T(11, 25) or T(13, 30) <= t0 <= T(14, 55)):
            continue
        if not (np.isfinite(vw[j]) and np.isfinite(r[j])) or not _full(b, _js(b, int(b.day[j]))):
            continue
        va = float(np.mean(vol[j - 10:j]))
        if b.c[j] > vw[j] and 30 <= r[j] <= 50 and va > 0 and vol[j] > va and b.l[j] < b.c[j]:
            out.append(sig(b, j, 1, float(b.l[j]), "J6701_ST_VWAP_RSI_LONG"))
    return sorted_out(out)


def j67_01_x(m, B, p, cache):
    b = B[5]
    _, dirn = _st(b, 10, 3.0, cache, 5)
    return XExits(target_r=None, xbars=b, xlong=dirn < 0, xshort=np.zeros(len(b.c), bool))


# ═══ J69-01 Mallustocktrader: gap fade with NIFTY's side, 15-minute close beyond the first candle, target the gap fill ══

def j69_01(m, B, p, cache):
    b = B[15]
    cx = (p.get("ctx") or {})
    out = []
    for d in range(1, m.n_days):
        day = cx.get("sj_morning", {}).get(str(m.date[d]))
        nf = L.nifty_at(cx.get("sj_nifty"), str(m.date[d]), T(9, 30))
        if not day or m.name not in day or nf is None:
            continue
        last, _, pc = nf
        if not (pc > 0):
            continue
        if last < pc:
            names, side = L.ranked(day, "gap", 1, top=True, cond=lambda r: r["gap"] >= 0.005), -1    # the top gap only
        elif last > pc:
            names, side = L.ranked(day, "gap", 1, top=False, cond=lambda r: r["gap"] <= -0.005), 1
        else:
            continue
        if m.name not in names:
            continue
        orr = L.opening_range(b, d, 15)
        if orr is None:
            continue
        hi, lo, last_j = orr
        prev_c = float(day[m.name]["prev_close"])
        for j in _js(b, d):
            if j <= last_j or not _ok_time(b, j, T(9, 30), T(13, 30)):
                continue
            if side < 0 and red(b, j) and b.c[j] < lo:
                if prev_c < b.c[j]:
                    out.append(sig(b, j, -1, hi * 1.0005, "J6901_GAP_FADE_SHORT", target_px=prev_c))
                break
            if side > 0 and green(b, j) and b.c[j] > hi:
                if prev_c > b.c[j]:
                    out.append(sig(b, j, 1, lo * 0.9995, "J6901_GAP_FADE_LONG", target_px=prev_c))
                break
    return sorted_out(out)


def j69_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J69-02 Mallustocktrader: VWAP band reversion (1.28 SD), stop at the candle's other end, 1.5R, two stops a day ════

def j69_02(m, B, p, cache):
    b = B[5]
    mid, sd = _vwap_sd(m, b, cache)
    with np.errstate(invalid="ignore"):
        good = (np.isfinite(mid) & np.isfinite(sd) & (sd > 0)).tolist()
        LO, HI = (mid - 1.28 * sd).tolist(), (mid + 1.28 * sd).tolist()
    tok = _tmask(b, T(9, 30)).tolist()
    full = _fullmask(b, cache)
    C, Hh, Lw = b.c.tolist(), b.h.tolist(), b.l.tolist()
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z <= a or not full[a]:
            continue
        low_in = high_in = False
        for j in range(a, z):
            if not good[j]:
                continue
            c, lo_band, hi_band = C[j], LO[j], HI[j]
            back_up = low_in and c > lo_band                    # a close back out of the lower zone
            back_dn = high_in and c < hi_band                   # a close back out of the upper zone
            if tok[j] and back_up and Lw[j] < c:                # signals only inside the window
                out.append(sig(b, j, 1, float(Lw[j]), "J6902_VWAP_BAND_LONG"))
            elif tok[j] and back_dn and Hh[j] > c:
                out.append(sig(b, j, -1, float(Hh[j]), "J6902_VWAP_BAND_SHORT"))
            if back_up:                                         # any close back out clears the zone, in the window
                low_in = False                                  # or not (no stale flag from before 09:30)
            if back_dn:
                high_in = False
            if c <= lo_band:
                low_in = True                                   # a close inside the lower zone
            if c >= hi_band:
                high_in = True                                  # a close inside the upper zone
    return sorted_out(out)


def j69_02_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ J71-01 Dhan Marathi: 1st-4th ranked gainers (losers), pullback to the EMA 9 with a hammer / marubozu, stop EMA 20 ══

def j71_01(m, B, p, cache):
    b = B[5]
    e9, e20 = ema(b.c, 9), ema(b.c, 20)
    out = []
    for d in range(1, m.n_days):
        day = _morning(p, m, d)
        if not day or m.name not in day:
            continue
        ups = L.ranked(day, "chg0945", 4, top=True, cond=lambda r: r["chg0945"] >= 0.02)      # ranks 1-4 (06:30)
        dns = L.ranked(day, "chg0945", 4, top=False, cond=lambda r: r["chg0945"] <= -0.02)
        want = 1 if m.name in ups else (-1 if m.name in dns else 0)
        if want == 0:
            continue
        js = _js(b, d)
        for j in js:
            if not _ok_time(b, j, T(9, 45)) or not (np.isfinite(e9[j]) and np.isfinite(e20[j])):
                continue
            if want > 0 and b.l[j] <= e9[j] and b.c[j] > e20[j] and (_hammer(b, j) or _marubozu(b, j, 1)):
                if e20[j] < b.c[j]:
                    out.append(sig(b, j, 1, float(e20[j]), "J7101_EMA9_PULLBACK_LONG"))
                    break
            if want < 0 and b.h[j] >= e9[j] and b.c[j] < e20[j] and (_star(b, j) or _marubozu(b, j, -1)):
                if e20[j] > b.c[j]:
                    out.append(sig(b, j, -1, float(e20[j]), "J7101_EMA9_PULLBACK_SHORT"))
                    break
    return sorted_out(out)


def j71_01_x(m, B, p, cache):
    b = B[5]
    e20 = ema(b.c, 20)
    ok = np.isfinite(e20)
    return XExits(target_r=None, partial_at_r=2.0, partial_be=True, xbars=b,
                  xlong=ok & (b.c < e20), xshort=ok & (b.c > e20), x_from_r=2.0)


# ═══ J71-02 Dhan Marathi: first 5-minute candle range, a close beyond on a 1% mover, stop at the breakout candle, 1:2 ═══

def j71_02(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        js = _js(b, d)
        pc = L.prev_hlc(m, d)
        orr = L.opening_range(b, d, 5)
        if orr is None or not pc:
            continue
        hi, lo, last = orr
        prev_c = pc[2]
        for j in js:
            if j <= last or not _ok_time(b, j, T(9, 20)):
                continue
            c = float(b.c[j])
            if c > hi:
                if c >= prev_c * 1.01 and b.l[j] < c:
                    out.append(sig(b, j, 1, float(b.l[j]), "J7102_ORB5_MOVER_LONG"))
                break
            if c < lo:
                if c <= prev_c * 0.99 and b.h[j] > c:
                    out.append(sig(b, j, -1, float(b.h[j]), "J7102_ORB5_MOVER_SHORT"))
                break
    return sorted_out(out)


def j71_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J71-03 Dhan Marathi: inside candles after a mother candle, break of its low (high), half 1R, rest 2R ═════════════

def j71_03(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        if len(js) < 4 or not _full(b, js):
            continue
        mother, n_in, done = None, 0, False
        for j in js:
            if done:
                break
            if mother is not None and n_in >= 2 and _ok_time(b, j, T(9, 30)):
                mh, ml = float(b.h[mother]), float(b.l[mother])
                up, dn = b.h[j] > mh, b.l[j] < ml
                if up or dn:
                    if not (up and dn):
                        side = 1 if up else -1
                        stop = ml if side > 0 else mh
                        if (stop - b.c[j]) * side < 0:
                            out.append(sig(b, j, side, stop, "J7103_INSIDE_BREAK_" + ("LONG" if side > 0 else "SHORT")))
                            done = True
                            continue
                    mother, n_in = j, 0                          # a candle beyond the mother starts a new watch
                    continue
            if mother is not None and b.h[j] <= b.h[mother] and b.l[j] >= b.l[mother]:
                n_in += 1
            else:
                mother, n_in = j, 0
    return sorted_out(out)


def j71_03_x(m, B, p, cache):
    return XExits(target_r=2.0, partial_at_r=1.0, partial_be=True)


# ═══ J72-01 The Akshay Dutta: 09:15-09:30 range, break, retest of the broken edge with MACD agreeing, 1:2 ════════════

def j72_01(m, B, p, cache):
    b = B[5]
    line, sigl, _ = I.macd(b.c)
    out = []
    for d in range(m.n_days):
        js = _js(b, d)
        orr = L.opening_range(b, d, 15)
        if orr is None:
            continue
        hi, lo, last = orr
        side = 0
        for j in js:
            if j <= last or not _ok_time(b, j, T(9, 30), T(14, 30)):
                continue
            c = float(b.c[j])
            if side == 0:
                side = 1 if c > hi else (-1 if c < lo else 0)
                continue
            if (side > 0 and c < lo) or (side < 0 and c > hi):
                side = -side                             # whichever side breaks: the watch moves to the other edge
                continue
            if not (np.isfinite(line[j]) and np.isfinite(sigl[j])):
                continue
            if side > 0 and b.l[j] <= hi * 1.001 and c > hi and green(b, j) and line[j] > sigl[j]:
                out.append(sig(b, j, 1, float(b.l[j]) * 0.9995, "J7201_ORB15_RETEST_LONG"))
                break
            if side < 0 and b.h[j] >= lo * 0.999 and c < lo and red(b, j) and line[j] < sigl[j]:
                out.append(sig(b, j, -1, float(b.h[j]) * 1.0005, "J7201_ORB15_RETEST_SHORT"))
                break
    return sorted_out(out)


def j72_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J72-02 The Akshay Dutta: EMA 9 crossing EMA 21 (rising / falling), stop-entry beyond the cross candle, 1:2 ══════

def j72_02(m, B, p, cache):
    b = B[5]
    e9, e21 = ema(b.c, 9), ema(b.c, 21)
    n = len(b.c)
    e9p, e21p = np.r_[np.nan, e9[:-1]], np.r_[np.nan, e21[:-1]]
    e21_3 = np.r_[np.full(min(3, n), np.nan), e21[:-3]] if n > 3 else np.full(n, np.nan)
    with np.errstate(invalid="ignore"):
        up = (e9 > e21) & (e9p <= e21p) & (e21 > e21_3)
        dn = (e9 < e21) & (e9p >= e21p) & (e21 < e21_3)
    out, days = [], {}
    for j in np.flatnonzero(up | dn):
        j = int(j)
        d = int(b.day[j])
        if d not in days:
            days[d] = _js(b, d)
        js = days[d]
        if not _full(b, js) or not _ok_time(b, j, T(9, 20)):
            continue
        if up[j]:
            out.append(sig(b, j, 1, float(b.l[j]), "J7202_EMA9_21_LONG", entry_stop=float(b.h[j]) * 1.0005,
                           expire_k=L.expire(b, j, 2, js)))
        else:
            out.append(sig(b, j, -1, float(b.h[j]), "J7202_EMA9_21_SHORT", entry_stop=float(b.l[j]) * 0.9995,
                           expire_k=L.expire(b, j, 2, js)))
    return sorted_out(out)


def j72_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J73-02 Trading Barta: volume spike opening, the 2nd / 3rd candle closing beyond the first, stop beyond it, swing trail ═

def j73_02(m, B, p, cache):
    b = B[5]
    vol = L.bar_vol(m, b, cache)
    o, h, l, c, v, val = L.daily(m, cache)
    first2 = cache.get(("w3_first2",))
    if first2 is None:
        first2 = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            js = _js(b, d)
            if len(js) >= 2 and _full(b, js):
                first2[d] = float(vol[js[0]] + vol[js[1]])
        cache[("w3_first2",)] = first2
    out = []
    for d in range(6, m.n_days):
        js = _js(b, d)
        if len(js) < 3 or not _full(b, js) or not np.isfinite(first2[d]):
            continue
        prior = first2[d - 5:d]
        if not np.all(np.isfinite(prior)) or np.mean(prior) <= 0 or first2[d] < 2 * np.mean(prior):
            continue
        pd = L.prev_hlc(m, d)
        if not pd or not (np.isfinite(o[d - 1]) and o[d - 1] > 0):
            continue
        prev_move = c[d - 1] / o[d - 1] - 1
        j0, j1, j2 = js[0], js[1], js[2]
        op = float(b.o[j0])
        gp = op / pd[2] - 1
        if abs(gp) > 0.02:
            continue
        side = 1 if green(b, j0) else (-1 if red(b, j0) else 0)          # the first candle sets the side
        if side == 0:
            continue

        def beyond(j):                                   # a candle of the side's colour closing beyond the first
            return (green(b, j) and b.c[j] > b.h[j0]) if side > 0 else (red(b, j) and b.c[j] < b.l[j0])

        if beyond(j1):
            js_ = j1                                     # plan A: the second candle (best)
        elif ((b.c[j1] <= b.h[j0]) if side > 0 else (b.c[j1] >= b.l[j0])) and beyond(j2):
            js_ = j2                                     # or the third (15:45, 29:26)
        else:
            continue
        seg = [j for j in js if j <= js_]
        if max(b.h[seg]) - min(b.l[seg]) > 0.015 * op:  # huge candles before the entry
            continue
        if any(abs(float(b.c[j] - b.o[j])) < 0.5 * float(b.h[j] - b.l[j]) for j in seg):
            continue                                     # point 7: an indecisive / big-wick candle before the entry
        if prev_move * side > 0.03 or (gp > 0 and side < 0) or (gp < 0 and side > 0):
            continue
        stop = float(b.l[j0]) * 0.9995 if side > 0 else float(b.h[j0]) * 1.0005
        out.append(sig(b, js_, side, stop, "J7302_VOLUME_SPIKE_" + ("LONG" if side > 0 else "SHORT")))
    return sorted_out(out)


def _swing_levels(b, cache, n=2, buf=0.0005):
    """Per candle j of b: the latest confirmed swing low / high of its session as of j's close - a candle whose low is
    below the n lows before and the n lows after it (high above, for a swing high), known n candles later - less (plus)
    a buffer; NaN until the session has one. Past candles only; cached."""
    k = ("w3_swing", int(b.tf), id(b), n, buf)
    if k not in cache:
        lw, hg = np.asarray(b.l, float), np.asarray(b.h, float)
        day = np.asarray(b.day, int)
        N = len(lw)
        lo, hi = np.full(N, np.nan), np.full(N, np.nan)
        cl = ch = np.nan
        for j in range(N):
            if j == 0 or day[j] != day[j - 1]:
                cl = ch = np.nan                          # a new session: no swing yet
            i = j - n
            if i - n >= 0 and day[i - n] == day[j]:
                ol = np.r_[lw[i - n:i], lw[i + 1:j + 1]]
                oh = np.r_[hg[i - n:i], hg[i + 1:j + 1]]
                if lw[i] < ol.min():
                    cl = lw[i] * (1 - buf)
                if hg[i] > oh.max():
                    ch = hg[i] * (1 + buf)
            lo[j], hi[j] = cl, ch
        cache[k] = (lo, hi)
    return cache[k]


def j73_02_x(m, B, p, cache):
    b = B[5]
    lo, hi = _swing_levels(b, cache)                  # trail swing to swing (22:15, 23:14, 31:05); no fixed target
    return XExits(target_r=None, trail=("level", b, lo, hi))


# ═══ records ════════════════════════════════════════════════════════════════════════════════════════════════════════

_IDX = ("NIFTY", "BANKNIFTY")

RECORDS = [
    dict(sid="J52-01", name="Heikin Ashi scalp: a fresh Parabolic SAR flip with the candle's colour, SMA 50 and RSI 50 agreeing; stop at the signal candle's low (high), out on the next flip (5-minute)",
         fn=j52_01, ex=j52_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(4, False, False), chan="Groww Tamil",
         video="T4y2u7kOgow", module="intraday-stocks"),
    dict(sid="J52-02", name="Pin bar dipping through the Supertrend (10, 3) line and closing back on the trend side: enter next open, stop at its other end, 1:2 (index)",
         fn=j52_02, ex=j52_02_x, markets=_IDX, tfs=(5,), limits=Limits(1), chan="Groww Tamil", video="C_D52wI0Rwc",
         module="index-intraday"),
    dict(sid="J55-01", name="First 5-minute candle open = low (high): buy (sell) at 09:20, stop 0.1% beyond the candle, 3R",
         fn=j55_01, ex=j55_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Groww Kannada", video="czY_rkBuUOg",
         module="intraday-stocks"),
    dict(sid="J55-02", name="Open = low (high) first candle, entered when the Supertrend (7, 3) agrees within the first three candles, stop 0.1% beyond the first candle, 3R",
         fn=j55_02, ex=j55_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Groww Kannada", video="czY_rkBuUOg",
         module="intraday-stocks"),
    dict(sid="J55-03", name="Open = low (high) first candle with a fixed 1% stop and a 1:2 target",
         fn=j55_03, ex=j55_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Groww Kannada", video="czY_rkBuUOg",
         module="intraday-stocks"),
    dict(sid="J55-04", name="Triple SMA 10/20/42: the fast crossing both (a cross since the previous afternoon confirmed on the 09:20 candle), stop-entry beyond the candle, out when the fast meets the medium (09:20 gainers long, losers short)",
         fn=j55_04, ex=j55_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Groww Kannada", video="j_d_doROaGE",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J55-05", name="Heikin Ashi scalp: SMA 200 side, Supertrend (10, 3), RSI 50 and the candle's colour all agreeing; Supertrend stop, out on the first breach",
         fn=j55_05, ex=j55_05_x, markets=("NSE5",), tfs=(5,), limits=Limits(4, False, False), chan="Groww Kannada",
         video="9iHt-7gOisw", module="intraday-stocks"),
    dict(sid="J57-02", name="Second 30-minute candle (09:45-10:15): stop-buy at its high, stop-sell at its low (one cancels the other), 5% stop (Rs 500 on Rs 10,000), held to 15:10 (NIFTY 50 stocks)",
         fn=j57_02, ex=j57_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="PaisaToBanega", video="UOszMkOBgXA",
         module="intraday-stocks"),
    dict(sid="J57-03", name="Sixth 30-minute candle (11:45-12:15, the afternoon candle): stop-buy at its high, stop-sell at its low (one cancels the other), 5% stop (Rs 500 on Rs 10,000), held to 15:10 (NIFTY 50 stocks)",
         fn=j57_03, ex=j57_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="PaisaToBanega", video="VmuDdwpIPvI",
         module="intraday-stocks"),
    dict(sid="J57-04", name="The 12 PM 15-minute candle: stop-buy 0.05% above its high, stop-sell 0.05% below its low, each stopped at the other's level; after a stop the other side (the counter trade); held to 15:10",
         fn=j57_04, ex=j57_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(2, False, True), chan="PaisaToBanega",
         video="8-uJYdvZUag", module="intraday-stocks"),
    dict(sid="J58-01", name="Opened below the daily pivot (not below S1), a 5-minute close back above it: stop-buy above the candle, swing-low stop, half at R1, rest R2 (long only)",
         fn=j58_01, ex=j58_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Alice Blue", video="kF5rqFQeLq8",
         module="intraday-stocks"),
    dict(sid="J59-01", name="5 EMA untouched candle: OCO touch of its high / low, stop at the other end, 1:1; after a stop, the reverse at the other edge for twice the box (index)",
         fn=j59_01, ex=j59_01_x, markets=_IDX, tfs=(5,), limits=Limits(2, True, True), chan="Alice Blue Telugu",
         video="rseE1dmpg4U", module="index-intraday"),
    dict(sid="J59-03", name="CPR side and Supertrend (10, 3) side already agreeing, an engulfing / hammer retesting the Supertrend or the CPR: stop-entry beyond it, stop its other end, trailed candle to candle (index)",
         fn=j59_03, ex=j59_03_x, markets=_IDX, tfs=(5,), limits=Limits(1), chan="Alice Blue Telugu", video="7uZzxRMhdnQ",
         module="index-intraday"),
    dict(sid="J60-02", name="First 15-minute range broken by a 15-minute close on the VWAP's side: enter next candle, stop beyond the breakout candle, 2R; once more the other way when the day's opposite extreme later breaks",
         fn=j60_02, ex=j60_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(2, False, False), chan="Breakout with Motilal Oswal",
         video="xYJVKmOydOY", module="intraday-stocks"),
    dict(sid="J60-03", name="09:15-09:35 range, a 5-minute close beyond it, 30-point stop (half a very large first candle), 1.5R; then the reverse (after a target or a stop) or the same side again (after a stop) (index)",
         fn=j60_03, ex=j60_03_x, markets=_IDX, tfs=(5,), limits=Limits(2, False, False), chan="Breakout with Motilal Oswal",
         video="JeIzDQIHkj8", module="index-intraday"),
    dict(sid="J67-01", name="Supertrend (10, 3) turning up with price above VWAP, RSI 30-50 and a volume rise: buy, stop at the candle's low, out on the turn down (long only)",
         fn=j67_01, ex=j67_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(2, True, True), chan="Stock Market Telugu Tips",
         video="xf1QS4O-oRY", module="intraday-stocks"),
    dict(sid="J69-01", name="Gap fade with NIFTY's side: the pool's largest gap against the market, a 15-minute close beyond the first candle, stop beyond that candle, target the previous close",
         fn=j69_01, ex=j69_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Mallustocktrader",
         video="I-LZM-39d3g", module="intraday-stocks", needs=("sj_morning", "sj_nifty")),
    dict(sid="J71-01", name="Gainers (losers) ranked 1st-4th at 09:45: a pullback to the EMA 9 with a hammer / marubozu, stop at the EMA 20, half at 2R, rest out on an EMA 20 close",
         fn=j71_01, ex=j71_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Dhan Marathi", video="C25ze3KJn4Q",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J71-02", name="First 5-minute candle range broken by a close on a stock already 1% up (down), stop at the breakout candle, 2R",
         fn=j71_02, ex=j71_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Dhan Marathi", video="ALO4X8QgJE4",
         module="intraday-stocks"),
    dict(sid="J71-03", name="Two or more inside candles after a mother candle: its break enters at the next open, stop at its other end, half 1R, rest 2R",
         fn=j71_03, ex=j71_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Dhan Marathi", video="n8e_JFSaen8",
         module="intraday-stocks"),
    dict(sid="J72-01", name="09:15-09:30 range broken (whichever side breaks, the last break counts), a retest of the broken edge closing away with MACD agreeing: enter, stop beyond the retest candle, 2R",
         fn=j72_01, ex=j72_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="The Akshay Dutta", video="Q741gXPwNwI",
         module="intraday-stocks"),
    dict(sid="J72-02", name="EMA 9 crossing EMA 21 with the EMA 21 rising (falling), every cross a trade: stop-entry beyond the cross candle, stop at its other end, 2R",
         fn=j72_02, ex=j72_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(99, False, False), chan="The Akshay Dutta",
         video="SLsXevowV5Y", module="intraday-stocks"),
    dict(sid="J73-02", name="Volume spike opening: the first 5-minute candle's colour sets the side, the second (or third) candle of that colour closing beyond it enters, no big-wick candles, stop beyond the first, swing-to-swing trail, no fixed target",
         fn=j73_02, ex=j73_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Trading Barta", video="zLSFY-ka-2U",
         module="intraday-stocks"),
]

# Blocked by the lead's review (6 Dec 2026): the code is kept, but these get no account (sj_spec_w3.NOT_CODED says why).
INACTIVE = [
    dict(sid="J53-01", name="Gap beyond yesterday's high (low), the first 5 minutes holding beyond the open: enter 09:20, stop at the open, out 09:30",
         fn=j53_01, ex=j53_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Zebu", video="AEUG6aVdyoA",
         module="intraday-stocks"),
    # J69-02: taught only on NIFTY's index chart (3-minute candles); its VWAP bands need volume, and the desk's index
    # rows carry none (every row's volume is 1), so it cannot move to NIFTY, and the lead's review (6 Dec) does not
    # keep the stock-pool transfer. The zone-flag fix of that review is in j69_02.
    dict(sid="J69-02", name="VWAP band reversion: a close back inside the 1.28 SD band after a close beyond it, stop at the candle's other end, 1.5R, two stops end the day",
         fn=j69_02, ex=j69_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(4, False, False, 2), chan="Mallustocktrader",
         video="fN7JxTy0c5E", module="intraday-stocks"),
]
