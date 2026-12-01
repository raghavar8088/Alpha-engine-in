"""Version 2 (the owner's 100-channel list, 29 Nov 2026): Indian index, NSE stock and NSE daily strategies. The 'A'
rules of each card (cards/<video>.txt) are this code; the 'E' rules are quoted on the card.

Markets: NIFTY / BANKNIFTY (one-minute index rows from 09:15, bars anchored at 09:15, a placeholder volume), NSE5 /
NSE15 (the 5-minute stock pool on 5- or 15-minute bars, real volume), NSED (daily stock bars, long only, overnight).
Every intraday book is out at 15:10 (the records set the clock); nothing here reads a bar beyond the one it signals on."""

from __future__ import annotations

import math

import numpy as np

import yc_ind as I
import yt_ind as YI
from yc_common import bars_of_day, body, ctx, green, red, rng, sig
from yc_engine import XExits
from yt_markets import ema, rsi, sma

import zd_common as Z
import ze_common as E
from ze_common import T, sorted_out


def _days(b, d):
    return list(bars_of_day(b, d))


def _name(m) -> str:
    return str(getattr(m, "name", "") or "")


def _daily(m, cache):
    """Each session's open, high, low and close from the market's rows (index of the session = m's day index)."""
    key = ("v2_daily",)
    if key not in cache:
        n = m.n_days
        o, h, l, c = (np.full(n, np.nan) for _ in range(4))
        for d in range(n):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z > a:
                o[d], h[d], l[d], c[d] = m.o[a], np.max(m.h[a:z]), np.min(m.l[a:z]), m.c[z - 1]
        cache[key] = (o, h, l, c)
    return cache[key]


def _expire(b, j, n, js):
    """The last row a stop-entry placed after bar j may fill: n bars later, within the same session."""
    last = js[-1]
    return int(b.i1[min(j + n, last)])


def _pct(m, nifty_pts: float, px: float) -> float:
    """A NIFTY point distance as the same share of price for any index (NIFTY ~26,000)."""
    return nifty_pts / 26000.0 * px


def _wma(x, n):
    out = np.full(len(x), np.nan)
    w = np.arange(1, n + 1, dtype=float)
    for i in range(n - 1, len(x)):
        seg = x[i - n + 1:i + 1]
        if np.all(np.isfinite(seg)):
            out[i] = float(np.dot(seg, w) / w.sum())
    return out


def hma(x, n):
    half, root = max(1, n // 2), max(1, int(round(math.sqrt(n))))
    return _wma(2 * _wma(x, half) - _wma(x, n), root)


def _swing_lows(lo, left=1, right=1):
    """Pivot lows of (left, right) bars: a flag at the pivot bar, known only `right` bars later."""
    n = len(lo)
    f = np.zeros(n, bool)
    for i in range(left, n - right):
        if all(lo[i] < lo[i - k] for k in range(1, left + 1)) and all(lo[i] <= lo[i + k] for k in range(1, right + 1)):
            f[i] = True
    return f


def _swing_highs(hi, left=1, right=1):
    n = len(hi)
    f = np.zeros(n, bool)
    for i in range(left, n - right):
        if all(hi[i] > hi[i - k] for k in range(1, left + 1)) and all(hi[i] >= hi[i + k] for k in range(1, right + 1)):
            f[i] = True
    return f


# ═══ EL2-01 Yashraj Rana: daily-close trend, continuation through the previous day's high (low) after two closes ═════

def el201(m, B, p, cache):
    b = B[3]
    o, H, L, C = _daily(m, cache)
    trend = np.zeros(m.n_days, int)
    state = 0
    for d in range(1, m.n_days):
        trend[d] = state                      # the trend known at day d's open (from days before d)
        if np.isfinite(C[d]) and np.isfinite(H[d - 1]):
            if C[d] > H[d - 1]:
                state = 1
            elif C[d] < L[d - 1]:
                state = -1
    out = []
    for d in range(2, m.n_days):
        if trend[d] == 0 or not np.isfinite(H[d - 1]):
            continue
        lvl = H[d - 1] if trend[d] > 0 else L[d - 1]
        js = _days(b, d)
        for jj, j in enumerate(js[1:], 1):
            t0 = int(b.ist0[j])
            if t0 < T(9, 30) or t0 + 3 > T(11, 0):
                continue
            pj = js[jj - 1]
            if trend[d] > 0 and b.c[j] > lvl and b.c[pj] > lvl:
                stop = min(float(np.min(b.l[max(js[0], j - 4):j + 1])), lvl * (1 - 0.0005))
                if b.c[j] - stop <= 0.0014 * b.c[j]:
                    out.append(sig(b, j, 1, stop, "EL201_PDH_CONTINUATION_LONG"))
                break
            if trend[d] < 0 and b.c[j] < lvl and b.c[pj] < lvl:
                stop = max(float(np.max(b.h[max(js[0], j - 4):j + 1])), lvl * (1 + 0.0005))
                if stop - b.c[j] <= 0.0014 * b.c[j]:
                    out.append(sig(b, j, -1, stop, "EL201_PDL_CONTINUATION_SHORT"))
                break
    return sorted_out(out)


def el201_x(m, B, p, cache):
    return XExits(target_r=2.0, partial_at_r=1.0, partial_be=True)


# ═══ EL2-02 Yashraj Rana: trend, a 2-hour consolidation, continuation breakout of the range ═══════════════════════════

def el202(m, B, p, cache):
    b = B[3]
    need = 0.008 if "BANK" in _name(m) else 0.006
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        if len(js) < 30 or int(b.ist0[js[0]]) != T(9, 15):
            continue
        first = [j for j in js if int(b.ist0[j]) < T(10, 15)]
        rest = [j for j in js if int(b.ist0[j]) >= T(10, 15)]
        if len(first) < 15 or len(rest) < 41:
            continue
        op = float(b.o[js[0]])
        move = float(b.c[first[-1]]) - op
        if abs(move) < need * op:
            continue
        side = 1 if move > 0 else -1
        hi, lo = -np.inf, np.inf
        for n_in, j in enumerate(rest):
            if n_in >= 40 and int(b.ist0[j]) + 3 <= T(14, 30) and (hi - lo) <= abs(move):
                if side > 0 and b.c[j] > hi:
                    out.append(sig(b, j, 1, (hi + lo) / 2, "EL202_TCC_BREAK_LONG"))
                    break
                if side < 0 and b.c[j] < lo:
                    out.append(sig(b, j, -1, (hi + lo) / 2, "EL202_TCC_BREAK_SHORT"))
                    break
            if side > 0 and n_in >= 40 and b.c[j] < lo:
                break                                    # the range broke against the move: no continuation
            if side < 0 and n_in >= 40 and b.c[j] > hi:
                break
            hi, lo = max(hi, float(b.h[j])), min(lo, float(b.l[j]))
    return sorted_out(out)


def el202_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ DE2-04 Brijesh Bhatia: RSI divergence at the 1.27-1.618 extension, a reversal candle, 1:2 (60-minute, 2 days) ═══

def de204(m, B, p, cache):
    b = B[60]
    r = ctx(m, B, 60, cache).rsi(14)
    n = len(b.c)
    sl, sh = _swing_lows(b.l), _swing_highs(b.h)
    out = []
    lows, highs, pending = [], [], []                      # pending: (side, last bar the reversal candle may come)
    for j in range(2, n):
        piv = j - 1                                        # a 1-1 pivot at j-1 is known once bar j closes
        if sl[piv]:
            lows.append(piv)
        if sh[piv]:
            highs.append(piv)
        for side, sw, other, px in ((1, lows, highs, b.l), (-1, highs, lows, b.h)):
            if len(sw) < 2 or sw[-1] != piv:
                continue
            s1, s2 = sw[-2], sw[-1]
            if s2 - s1 > 40 or not (np.isfinite(r[s1]) and np.isfinite(r[s2])):
                continue
            mid = [k for k in other if s1 < k < s2]
            if not mid:
                continue
            x = mid[-1]
            if side > 0:
                ok = px[s2] < px[s1] and r[s2] > r[s1]
                leg1, leg2 = b.h[x] - b.l[s1], b.h[x] - b.l[s2]
            else:
                ok = px[s2] > px[s1] and r[s2] < r[s1]
                leg1, leg2 = b.h[s1] - b.l[x], b.h[s2] - b.l[x]
            if ok and leg1 > 0 and 1.2 <= leg2 / leg1 <= 1.7:
                pending.append((side, j + 2))
        keep = []
        for side, until in pending:                        # a reversal candle at bar j (within 3 bars of the swing)
            if j > until:
                continue
            engulf = (side > 0 and green(b, j) and red(b, j - 1) and b.c[j] >= b.o[j - 1] and b.o[j] <= b.c[j - 1]) or                      (side < 0 and red(b, j) and green(b, j - 1) and b.c[j] <= b.o[j - 1] and b.o[j] >= b.c[j - 1])
            lw, uw = min(b.o[j], b.c[j]) - b.l[j], b.h[j] - max(b.o[j], b.c[j])
            hammer = (side > 0 and lw >= 2 * body(b, j) and uw <= body(b, j)) or                      (side < 0 and uw >= 2 * body(b, j) and lw <= body(b, j))
            if engulf or hammer:
                trig = float(b.h[j]) + _pct(m, 1, b.c[j]) if side > 0 else float(b.l[j]) - _pct(m, 1, b.c[j])
                stop = float(b.l[j]) if side > 0 else float(b.h[j])
                out.append(sig(b, j, side, stop, "DE204_DIV_EXT_" + ("LONG" if side > 0 else "SHORT"),
                               entry_stop=trig, expire_k=int(b.i1[min(j + 3, n - 1)])))
            else:
                keep.append((side, until))
        pending = keep
    return sorted_out(out)


def de204_x(m, B, p, cache):
    return XExits(target_r=2.0, max_hold=14 * 60)


# ═══ PS2-01 Subasish Pani: RSI 70/40 M top / W bottom, the turning candle's break, 20-50 point stop, out at RSI 40/70 ═

def ps201(m, B, p, cache):
    b = B[5]
    r = ctx(m, B, 5, cache).rsi(14)
    sh, sl = _swing_highs(b.h, 2, 2), _swing_lows(b.l, 2, 2)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 20) or t0 + 5 > T(14, 45) or j < 30:
                continue
            for side in (-1, 1):
                ext_bars = [k for k in range(j - 20, j - 1) if (sh[k] if side < 0 else sl[k]) and k + 2 <= j - 1]
                if len(ext_bars) < 2:
                    continue
                a, z = ext_bars[-2], ext_bars[-1]
                pa, pz = (b.h[a], b.h[z]) if side < 0 else (b.l[a], b.l[z])
                if abs(pz - pa) > 0.0015 * pa:
                    continue
                mids = [k for k in range(a + 1, z) if (sl[k] if side < 0 else sh[k])]
                if not mids:
                    continue
                if side < 0 and not (np.nanmax(r[max(0, j - 12):j + 1]) > 70):
                    continue
                if side > 0 and not (np.nanmin(r[max(0, j - 12):j + 1]) < 40):
                    continue
                turn = (red(b, j) if side < 0 else green(b, j)) and all(
                    not (red(b, k) if side < 0 else green(b, k)) for k in range(z + 1, j))
                if not turn:
                    continue
                trig = float(b.l[j]) - _pct(m, 1, b.c[j]) if side < 0 else float(b.h[j]) + _pct(m, 1, b.c[j])
                raw = float(b.h[j]) if side < 0 else float(b.l[j])
                dist = min(max(abs(raw - trig), _pct(m, 20, b.c[j])), _pct(m, 50, b.c[j]))
                stop = trig + dist if side < 0 else trig - dist
                out.append(sig(b, j, side, stop, "PS201_RSI_" + ("M_SHORT" if side < 0 else "W_LONG"),
                               entry_stop=trig, expire_k=_expire(b, j, 2, js)))
    return sorted_out(out)


def ps201_x(m, B, p, cache):
    b = B[5]
    r = ctx(m, B, 5, cache).rsi(14)
    return XExits(target_r=None, xbars=b, xlong=np.nan_to_num(r) >= 70, xshort=(np.nan_to_num(r, nan=100.0) <= 40))


# ═══ PS2-02 Subasish Pani: daily + last-5-days hourly levels, a 5-minute W (M) there, 2R ═══════════════════════════

def ps202(m, B, p, cache):
    b, bh, bd = B[5], B[60], B[1440]
    shd, sld = _swing_highs(bd.h, 1, 1), _swing_lows(bd.l, 1, 1)
    shh, slh = _swing_highs(bh.h, 1, 1), _swing_lows(bh.l, 1, 1)
    sh, sl = _swing_highs(b.h, 2, 2), _swing_lows(b.l, 2, 2)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        if not js:
            continue
        k_day = int(np.searchsorted(bd.i1, int(b.i1[js[0]]), "left"))   # daily bars that closed before today
        lv = [float(bd.l[k]) for k in range(max(1, k_day - 60), k_day - 1) if sld[k]] + \
             [float(bd.h[k]) for k in range(max(1, k_day - 60), k_day - 1) if shd[k]]
        k_h = int(np.searchsorted(bh.i1, int(b.i1[js[0]]), "left"))
        lv += [float(bh.l[k]) for k in range(max(1, k_h - 35), k_h - 1) if slh[k]] + \
              [float(bh.h[k]) for k in range(max(1, k_h - 35), k_h - 1) if shh[k]]
        if not lv:
            continue
        lv = np.array(lv)
        done = False
        for j in js:
            if done:
                break
            t0 = int(b.ist0[j])
            if t0 < T(9, 30) or t0 + 5 > T(14, 30):
                continue
            for side, ext, mid_f, px, mid_px in ((1, sl, sh, b.l, b.h), (-1, sh, sl, b.h, b.l)):
                e = [k for k in range(max(js[0], j - 30), j - 1) if ext[k] and k + 2 <= j]
                if len(e) < 2:
                    continue
                a, z = e[-2], e[-1]
                if abs(px[z] - px[a]) > 0.0015 * px[a]:
                    continue
                if not (np.min(np.abs(lv - px[a])) <= 0.002 * px[a] and np.min(np.abs(lv - px[z])) <= 0.002 * px[z]):
                    continue
                mids = [k for k in range(a + 1, z) if mid_f[k]]
                if not mids or z + 2 != j:
                    continue
                mp = float(mid_px[mids[-1]])
                if side > 0:
                    stop = min(px[a], px[z]) * (1 - 0.0005)
                    out.append(sig(b, j, 1, float(stop), "PS202_W_AT_SUPPORT", entry_stop=mp + _pct(m, 1, mp),
                                   expire_k=_expire(b, j, 6, js)))
                else:
                    stop = max(px[a], px[z]) * (1 + 0.0005)
                    out.append(sig(b, j, -1, float(stop), "PS202_M_AT_RESISTANCE", entry_stop=mp - _pct(m, 1, mp),
                                   expire_k=_expire(b, j, 6, js)))
                done = True
                break
    return sorted_out(out)


def ps202_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ PC2-01 Pivot Call: wide first-hour initial balance on a sideways day, fade its edges, 2R ═════════════════════════

def pc201(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        ib = [j for j in js if int(b.ist0[j]) < T(10, 15)]
        if len(ib) < 12 or int(b.ist0[js[0]]) != T(9, 15):
            continue
        H, L = float(np.max(b.h[ib])), float(np.min(b.l[ib]))
        if H - L < 0.0045 * float(b.o[js[0]]):
            continue
        used = set()
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(10, 15) or t0 + 5 > T(14, 30):
                continue
            if b.c[j] > H * 1.001 or b.c[j] < L * 0.999:
                break                                            # the day left the balance: trending, no fades
            px = float(b.c[j])
            if "S" not in used and b.h[j] >= H * (1 - 0.0005) and red(b, j) and b.c[j] < H:
                out.append(sig(b, j, -1, max(float(b.h[j]), px * 1.001), "PC201_IBH_FADE_SHORT"))
                used.add("S")
            elif "L" not in used and b.l[j] <= L * (1 + 0.0005) and green(b, j) and b.c[j] > L:
                out.append(sig(b, j, 1, min(float(b.l[j]), px * 0.999), "PC201_IBL_FADE_LONG"))
                used.add("L")
    return sorted_out(out)


def pc201_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ PC2-02 Pivot Call: counter bull trap on 1-minute candles (short only), 2R ═════════════════════════════════════

def pc202(m, B, p, cache):
    b = B[1]
    s20 = sma(b.c, 20)
    bodies = np.abs(b.c - b.o)
    mb = sma(bodies, 20)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        trap = None
        for j in js:
            t0 = int(b.ist0[j])
            if j < 30 or not np.isfinite(s20[j]) or not np.isfinite(s20[j - 10]):
                continue
            down = s20[j] < s20[j - 10]
            if down and green(b, j) and b.c[j] > s20[j] and b.c[j - 1] < s20[j - 1]:
                trap = (j, float(b.c[j]))
                continue
            if trap is None or j - trap[0] > 5:
                continue
            if not (T(9, 20) <= t0 <= T(14, 45)):
                continue
            if red(b, j) and np.isfinite(mb[j - 1]) and bodies[j] >= 1.5 * mb[j - 1] and b.c[j] < trap[1]:
                out.append(sig(b, j, -1, float(b.h[j]) + _pct(m, 1, b.c[j]), "PC202_COUNTER_BULL_TRAP_SHORT"))
                trap = None
    return sorted_out(out)


def pc202_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ PC2-03 Pivot Call: pivot to pivot, a 5-minute close through a level (the whole CPR), target the next level ══════

def pc203(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        pd = Z.prev_day_hl(m, d)
        if not pd:
            continue
        H, L, C = pd[0], pd[1], pd[2]
        P = (H + L + C) / 3
        BC = (H + L) / 2
        TC = 2 * P - BC
        BC, TC = min(BC, TC), max(BC, TC)
        R1, S1 = 2 * P - L, 2 * P - H
        R2, S2 = P + (H - L), P - (H - L)
        R3, S3 = H + 2 * (P - L), L - 2 * (H - P)
        up_lv = sorted([S3, S2, S1, TC, R1, R2, R3])
        dn_lv = sorted([S3, S2, S1, BC, R1, R2, R3])
        n_tr = 0
        js = _days(b, d)
        for j in js[1:]:
            t0 = int(b.ist0[j])
            if t0 < T(9, 25) or t0 + 5 > T(14, 30) or n_tr >= 2:
                continue
            c0, c1 = float(b.c[j - 1]), float(b.c[j])
            for lvl in up_lv:
                if c0 <= lvl < c1:
                    nxt = [x for x in up_lv if x > c1]
                    stop = float(b.l[j]) - _pct(m, 1, c1)
                    if nxt and (nxt[0] - c1) >= (c1 - stop) > 0:
                        out.append(sig(b, j, 1, stop, "PC203_PIVOT_BREAK_LONG", target_px=float(nxt[0])))
                        n_tr += 1
                    break
            else:
                for lvl in reversed(dn_lv):
                    if c0 >= lvl > c1:
                        nxt = [x for x in dn_lv if x < c1]
                        stop = float(b.h[j]) + _pct(m, 1, c1)
                        if nxt and (c1 - nxt[-1]) >= (stop - c1) > 0:
                            out.append(sig(b, j, -1, stop, "PC203_PIVOT_BREAK_SHORT", target_px=float(nxt[-1])))
                            n_tr += 1
                        break
    return sorted_out(out)


def pc203_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ BJ2-02 Bharat Jhunjhunwala: Parabolic SAR flip + SMA 20/40 cross, price above both; half at 2R, rest on the flip ═

def bj202(m, B, p, cache):
    b = B[15]
    s20, s40 = sma(b.c, 20), sma(b.c, 40)
    sar, tr = I.psar(b)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        n_tr = 0
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 45) or t0 + 15 > T(14, 30) or j < 45 or n_tr >= 2:
                continue
            if not (np.isfinite(s20[j]) and np.isfinite(s40[j])):
                continue
            up_cross = any(s20[k] > s40[k] and s20[k - 1] <= s40[k - 1] for k in range(j - 2, j + 1))
            dn_cross = any(s20[k] < s40[k] and s20[k - 1] >= s40[k - 1] for k in range(j - 2, j + 1))
            up_flip = any(tr[k] > 0 and tr[k - 1] <= 0 for k in range(j - 2, j + 1))
            dn_flip = any(tr[k] < 0 and tr[k - 1] >= 0 for k in range(j - 2, j + 1))
            if s20[j] > s40[j] and up_cross and tr[j] > 0 and up_flip and b.c[j] > max(s20[j], s40[j]):
                px = float(b.h[j]) + _pct(m, 1, b.c[j])
                out.append(sig(b, j, 1, float(b.l[j]) - _pct(m, 1, b.c[j]), "BJ202_PSAR_MA_LONG", entry_stop=px,
                               expire_k=_expire(b, j, 2, js)))
                n_tr += 1
            elif s20[j] < s40[j] and dn_cross and tr[j] < 0 and dn_flip and b.c[j] < min(s20[j], s40[j]):
                px = float(b.l[j]) - _pct(m, 1, b.c[j])
                out.append(sig(b, j, -1, float(b.h[j]) + _pct(m, 1, b.c[j]), "BJ202_PSAR_MA_SHORT", entry_stop=px,
                               expire_k=_expire(b, j, 2, js)))
                n_tr += 1
    return sorted_out(out)


def bj202_x(m, B, p, cache):
    b = B[15]
    _, tr = I.psar(b)
    return XExits(target_r=None, partial_at_r=2.0, partial_be=True, xbars=b, xlong=tr < 0, xshort=tr > 0)


# ═══ GT2-01 Ghanshyam Tech: a 1%+ gap, 45 minutes inside the first 15-minute candle, a 5-minute close beyond it ════════

def gt201(m, B, p, cache):
    b = B[5]
    o, H, L, C = _daily(m, cache)
    out = []
    for d in range(1, m.n_days):
        js = _days(b, d)
        if len(js) < 12 or int(b.ist0[js[0]]) != T(9, 15) or not np.isfinite(C[d - 1]):
            continue
        if abs(float(b.o[js[0]]) - C[d - 1]) < 0.01 * C[d - 1]:
            continue
        first = [j for j in js if int(b.ist0[j]) < T(9, 30)]
        hi, lo = float(np.max(b.h[first])), float(np.min(b.l[first]))
        inside = [j for j in js if T(9, 30) <= int(b.ist0[j]) < T(10, 15)]
        if len(inside) < 9 or any(b.c[j] > hi or b.c[j] < lo for j in inside):
            continue
        size, mid = hi - lo, (hi + lo) / 2
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(10, 15):
                continue
            if t0 + 5 > T(13, 0):
                break
            if b.c[j] > hi:
                out.append(sig(b, j, 1, mid, "GT201_GAP_RANGE_BREAK_LONG", target_px=hi + size))
                break
            if b.c[j] < lo:
                out.append(sig(b, j, -1, mid, "GT201_GAP_RANGE_BREAK_SHORT", target_px=lo - size))
                break
    return sorted_out(out)


def gt201_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ GT2-02 Ghanshyam Tech: after 4 falling days and a 0.5% gap down, the first 15-minute inside candle broken up ═════

def gt202(m, B, p, cache):
    b = B[15]
    o, H, L, C = _daily(m, cache)
    out = []
    for d in range(5, m.n_days):
        js = _days(b, d)
        if len(js) < 4 or int(b.ist0[js[0]]) != T(9, 15) or not np.isfinite(C[d - 1]):
            continue
        reds = sum(1 for k in range(d - 5, d) if np.isfinite(C[k]) and C[k] < o[k])
        if reds < 4 or float(b.o[js[0]]) > C[d - 1] * (1 - 0.005):
            continue
        mo = js[0]
        for j in js[1:3]:                                  # the 09:30 or 09:45 candle
            if b.h[j] <= b.h[mo] and b.l[j] >= b.l[mo]:
                px = float(b.h[j]) + _pct(m, 1, b.c[j])
                k_end = [k for k in js if int(b.ist0[k]) < T(11, 30)]
                out.append(sig(b, j, 1, float(b.l[j]) - _pct(m, 1, b.c[j]), "GT202_INSIDE_AFTER_FALL_LONG",
                               entry_stop=px, expire_k=int(b.i1[k_end[-1]]) if k_end else int(b.i1[j])))
                break
    return sorted_out(out)


def gt202_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ CH2-02 Trading Chanakya: 1-hour RSI zone + 5-minute RSI mean reversion across its 21 smoothing ══════════════════

def _rsi_sm(c, n=14, k=21):
    r = rsi(c, n)
    return r, sma(np.where(np.isfinite(r), r, 50.0), k)


def ch202(m, B, p, cache):
    b, bh = B[5], B[60]
    r5, s5 = _rsi_sm(b.c)
    rh, shh = _rsi_sm(bh.c)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        n_tr = 0
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 30) or t0 + 5 > T(14, 30) or j < 40 or n_tr >= 2:
                continue
            kh = int(np.searchsorted(bh.i1, int(b.i1[j]), "right")) - 1     # the last 60-minute bar closed by now
            if kh < 25 or not (np.isfinite(rh[kh]) and np.isfinite(shh[kh])):
                continue
            up_zone, dn_zone = rh[kh] > shh[kh], rh[kh] < shh[kh]
            lo6, hi6 = np.nanmin(r5[j - 6:j + 1]), np.nanmax(r5[j - 6:j + 1])
            if up_zone and lo6 <= 25 and r5[j] > s5[j] and r5[j - 1] <= s5[j - 1]:
                out.append(sig(b, j, 1, float(np.min(b.l[j - 6:j + 1])), "CH202_DUAL_RSI_LONG"))
                n_tr += 1
            elif dn_zone and hi6 >= 75 and r5[j] < s5[j] and r5[j - 1] >= s5[j - 1]:
                out.append(sig(b, j, -1, float(np.max(b.h[j - 6:j + 1])), "CH202_DUAL_RSI_SHORT"))
                n_tr += 1
    return sorted_out(out)


def ch202_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ MC2-01 Marketcalls: Donchian (20) breakout from 9:30, 3 signals a day, 50-point stop, 100-point target ═══════════

def mc201(m, B, p, cache):
    b = B[5]
    hh, ll = I.prior_highest(b.h, 20), I.prior_lowest(b.l, 20)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        n_tr = 0
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 30) or t0 + 5 > T(14, 30) or n_tr >= 3 or not np.isfinite(hh[j]):
                continue
            px = float(b.c[j])
            if b.c[j] > hh[j]:
                out.append(sig(b, j, 1, px - _pct(m, 50, px), "MC201_DONCHIAN_LONG", target_px=px + _pct(m, 100, px)))
                n_tr += 1
            elif b.c[j] < ll[j]:
                out.append(sig(b, j, -1, px + _pct(m, 50, px), "MC201_DONCHIAN_SHORT", target_px=px - _pct(m, 100, px)))
                n_tr += 1
    return sorted_out(out)


def mc201_x(m, B, p, cache):
    b = B[5]
    hh, ll = I.prior_highest(b.h, 20), I.prior_lowest(b.l, 20)
    # the opposite breakout closes the position at the next open, where the new signal's order fills (stop and reverse)
    return XExits(target_r=None, xbars=b, xlong=b.c < np.nan_to_num(ll, nan=-np.inf),
                  xshort=b.c > np.nan_to_num(hh, nan=np.inf))


# ═══ MC2-02 Marketcalls: Hull (36) of RSI (14), stop and reverse on each turn (60-minute, overnight) ═════════════════

def mc202(m, B, p, cache):
    b = B[60]
    r = rsi(b.c, 14)
    h = hma(np.where(np.isfinite(r), r, np.nan), 36)
    atr = YI.atr(b, 14)
    out = []
    state = 0
    for j in range(60, len(b.c)):
        if not (np.isfinite(h[j]) and np.isfinite(h[j - 1]) and np.isfinite(atr[j])):
            continue
        want = 1 if h[j] > h[j - 1] else (-1 if h[j] < h[j - 1] else state)
        if want != state and want != 0:
            px = float(b.c[j])
            out.append(sig(b, j, want, px - 2 * atr[j] if want > 0 else px + 2 * atr[j],
                           "MC202_HULL_RSI_" + ("LONG" if want > 0 else "SHORT")))
            state = want
    return sorted_out(out)


def mc202_x(m, B, p, cache):
    b = B[60]
    r = rsi(b.c, 14)
    h = hma(np.where(np.isfinite(r), r, np.nan), 36)
    prev = np.r_[np.nan, h[:-1]]
    ok = np.isfinite(h) & np.isfinite(prev)
    # a turn of the Hull of RSI closes the position at the next open, where the reversed order fills
    return XExits(target_r=None, xbars=b, xlong=ok & (h < prev), xshort=ok & (h > prev))


# ═══ TW2-03 Raunak A: Kumo breakout on 5-minute stocks (long), stop at the 26-bar low, out on Chikou / Tenkan-Kijun ═══

def tw203(m, B, p, cache):
    b = B[5]
    tk, kj, ca, cb = I.ichimoku(b.h, b.l, b.c)
    vol = ctx(m, B, 5, cache).vol()
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 45) or t0 + 5 > T(14, 30) or j < 80:
                continue
            if not all(np.isfinite(x) for x in (tk[j], kj[j], ca[j], cb[j], tk[j - 3], kj[j - 3])):
                continue
            top = max(ca[j], cb[j])
            first = b.c[j] > top and b.c[j - 1] <= max(ca[j - 1], cb[j - 1])
            va = float(np.mean(vol[j - 10:j]))
            if first and tk[j] > tk[j - 3] and kj[j] > kj[j - 3] and b.c[j] > b.c[j - 26] and va > 0 and vol[j] >= 1.5 * va:
                stop = float(np.min(b.l[j - 26:j]))
                if b.c[j] - stop <= 0.02 * b.c[j]:
                    out.append(sig(b, j, 1, stop, "TW203_KUMO_BREAKOUT_LONG"))
                break
    return sorted_out(out)


def tw203_x(m, B, p, cache):
    b = B[5]
    tk, kj, _, _ = I.ichimoku(b.h, b.l, b.c)
    chikou_below = np.r_[np.zeros(26, bool), b.c[26:] < b.c[:-26]]
    below_tk = (b.c < np.nan_to_num(tk, nan=-np.inf)) & (b.c < np.nan_to_num(kj, nan=-np.inf))
    return XExits(target_r=None, partial_flag=(b, chikou_below, np.zeros(len(b.c), bool)),
                  xbars=b, xlong=below_tk, xshort=np.zeros(len(b.c), bool))


# ═══ BJ2-01 Bharat Jhunjhunwala: RSI (9) above 70 over the 50 EMA, the consolidation's breakout (15-minute stocks) ════

def bj201(m, B, p, cache):
    b = B[15]
    r = rsi(b.c, 9)
    e50 = ema(b.c, 50)
    rg = b.h - b.l
    bd = np.abs(b.c - b.o)
    mr, mb = sma(rg, 20), sma(bd, 20)
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 45) or t0 + 15 > T(14, 30) or j < 60 or not np.isfinite(e50[j]):
                continue
            done = False
            for side in (1, -1):
                hot = np.nanmax(r[j - 8:j]) > 70 if side > 0 else np.nanmin(r[j - 8:j]) < 30
                if not hot or (b.c[j] <= e50[j] if side > 0 else b.c[j] >= e50[j]):
                    continue
                for n in range(3, 9):
                    seg = slice(j - n, j)
                    width = float(np.max(b.h[seg]) - np.min(b.l[seg]))
                    if not np.isfinite(mr[j - 1]) or width > 1.5 * mr[j - 1]:
                        continue
                    if side > 0 and np.min(b.l[seg]) > e50[j - 1] and b.c[j] > np.max(b.h[seg]) and bd[j] >= mb[j - 1]:
                        out.append(sig(b, j, 1, float(np.min(b.l[seg])) * (1 - 0.0005), "BJ201_RSI_CONSOL_BREAK_LONG"))
                        done = True
                    elif side < 0 and np.max(b.h[seg]) < e50[j - 1] and b.c[j] < np.min(b.l[seg]) and bd[j] >= mb[j - 1]:
                        out.append(sig(b, j, -1, float(np.max(b.h[seg])) * (1 + 0.0005), "BJ201_RSI_CONSOL_BREAK_SHORT"))
                        done = True
                    break
                if done:
                    break
            if done:
                break
    return sorted_out(out)


def bj201_x(m, B, p, cache):
    b = B[15]
    e50 = ema(b.c, 50)
    return XExits(target_r=2.0, be_at_r=1.0, xbars=b, xlong=b.c < np.nan_to_num(e50, nan=-np.inf),
                  xshort=b.c > np.nan_to_num(e50, nan=np.inf))


# ═══ IH2-01 Intraday Hunter: both Supertrends (13, 2) and (10, 4) turn together on the VWAP's side (5-minute stocks) ═══

def ih201(m, B, p, cache):
    b = B[5]
    l1, d1 = YI.supertrend(b, 13, 2.0)
    l2, d2 = YI.supertrend(b, 10, 4.0)
    vw = Z.vwap_of(m, b, cache, "5")
    out = []
    for d in range(m.n_days):
        js = _days(b, d)
        n_tr = 0
        for j in js:
            t0 = int(b.ist0[j])
            if t0 < T(9, 20) or t0 + 5 > T(13, 30) or j < 30 or n_tr >= 2 or not np.isfinite(vw[j]):
                continue
            flip = (d1[j] != d1[j - 1]) or (d2[j] != d2[j - 1])
            if not flip or d1[j] != d2[j]:
                continue
            side = int(d1[j])
            if (side > 0 and b.c[j] > vw[j]) or (side < 0 and b.c[j] < vw[j]):
                trig = float(b.h[j]) * 1.0005 if side > 0 else float(b.l[j]) * 0.9995
                stop = float(b.l[j]) if side > 0 else float(b.h[j])
                out.append(sig(b, j, side, stop, "IH201_TWIN_ST_" + ("LONG" if side > 0 else "SHORT"),
                               entry_stop=trig, expire_k=_expire(b, j, 2, js)))
                n_tr += 1
    return sorted_out(out)


def ih201_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ CH2-01 Trading Chanakya: RSI above its average (daily), a 15-minute pullback, buy the break of a candle's high, 3R ═

def ch201(m, B, p, cache):
    b = B[15]
    o, H, L, C = _daily(m, cache)
    rd = rsi(np.where(np.isfinite(C), C, np.nan), 14)
    sd = sma(np.where(np.isfinite(rd), rd, 50.0), 14)
    out = []
    for d in range(16, m.n_days):
        if not (np.isfinite(rd[d - 1]) and np.isfinite(sd[d - 1]) and rd[d - 1] > sd[d - 1]):
            continue                                      # the previous session's daily RSI above its average
        js = _days(b, d)
        for jj, j in enumerate(js):
            t0 = int(b.ist0[j])
            if t0 < T(9, 45) or t0 + 15 > T(14, 30) or jj < 3:
                continue
            if all(b.h[js[jj - k]] < b.h[js[jj - k - 1]] for k in range(0, 3)):
                out.append(sig(b, j, 1, float(b.l[j]) * (1 - 0.0005), "CH201_CONTRA_BREAK_LONG",
                               entry_stop=float(b.h[j]) * 1.0002, expire_k=_expire(b, j, 1, js)))
                break
    return sorted_out(out)


def ch201_x(m, B, p, cache):
    return XExits(target_r=3.0)


# ═══ NSE daily stocks (long only, overnight) ═════════════════════════════════════════════════════════════════════════

def _ema_band(x, n, k, src_dev=None):
    mid = ema(x, n)
    dev = np.full(len(x), np.nan)
    y = x if src_dev is None else src_dev
    for i in range(n - 1, len(x)):
        dev[i] = np.std(y[i - n + 1:i + 1])
    return mid, mid + k * dev, mid - k * dev


def de202(m, B, p, cache):
    b = B[1]
    m2, u2, l2 = _ema_band(b.c, 20, 2.0)
    m15, u15, _ = _ema_band(b.c, 20, 1.5)
    out = []
    for j in range(25, len(b.c)):
        if not all(np.isfinite(x) for x in (u2[j], u2[j - 1], m2[j - 1], l2[j - 1], u15[j - 1])):
            continue
        rising = u2[j] > u2[j - 1] and m2[j] > m2[j - 1] and l2[j] > l2[j - 1] and u15[j] > u15[j - 1]
        if rising and b.h[j] > u2[j]:
            lo_mid, _, lo_band = _band_on_lows(b, j)
            stop = lo_band if np.isfinite(lo_band) and lo_band < b.c[j] else float(b.c[j]) * 0.9
            out.append(sig(b, j, 1, float(stop), "DE202_BB_RISING_BREAKOUT"))
    return sorted_out(out)


def _band_on_lows(b, j, n=20, k=1.5):
    seg = b.l[j - n + 1:j + 1]
    mid = float(ema(b.l[:j + 1], n)[-1])
    return mid, mid + k * float(np.std(seg)), mid - k * float(np.std(seg))


def de202_x(m, B, p, cache):
    b = B[1]
    mid = ema(b.l, 20)
    dev = np.full(len(b.l), np.nan)
    for i in range(19, len(b.l)):
        dev[i] = np.std(b.l[i - 19:i + 1])
    lower = mid - 1.5 * dev
    return XExits(target_r=None, xbars=b, xlong=b.l < np.nan_to_num(lower, nan=-np.inf), xshort=np.zeros(len(b.c), bool))


def _weekly(b):
    """Weekly bars from daily bars: (last daily index of each week, o, h, l, c) by ISO week of the bar's date."""
    import datetime as _dt
    wk = []
    for j in range(len(b.c)):
        t = _dt.datetime.fromtimestamp(int(b.t0[j]) + 19800, _dt.timezone.utc)
        wk.append(t.isocalendar()[:2])
    idx, o, h, l, c = [], [], [], [], []
    start = 0
    for j in range(1, len(b.c) + 1):
        if j == len(b.c) or wk[j] != wk[start]:
            idx.append(j - 1)
            o.append(b.o[start]); h.append(np.max(b.h[start:j])); l.append(np.min(b.l[start:j])); c.append(b.c[j - 1])
            start = j
    return np.array(idx), np.array(o), np.array(h), np.array(l), np.array(c)


def de203(m, B, p, cache):
    b = B[1]
    idx, wo, wh, wl, wc = _weekly(b)
    mid = sma(wc, 50)
    dev = np.full(len(wc), np.nan)
    for i in range(49, len(wc)):
        dev[i] = np.std(wc[i - 49:i + 1])
    up, lo = mid + 1.65 * dev, mid - 1.65 * dev
    out = []
    for w in range(51, len(wc) - 1):                       # the last week may still be open: decide on completed weeks
        if not all(np.isfinite(x) for x in (up[w], up[w - 1], lo[w], lo[w - 1], mid[w - 1])):
            continue
        if up[w] > up[w - 1] and mid[w] > mid[w - 1] and lo[w] > lo[w - 1] and wh[w] > up[w]:
            j = int(idx[w])
            out.append(sig(b, j, 1, float(lo[w]), "DE203_WEEKLY_BB_BREAKOUT"))
    return sorted_out(out)


def de203_x(m, B, p, cache):
    b = B[1]
    idx, wo, wh, wl, wc = _weekly(b)
    mid = sma(wl, 50)
    dev = np.full(len(wl), np.nan)
    for i in range(49, len(wl)):
        dev[i] = np.std(wl[i - 49:i + 1])
    lower = mid - 1.65 * dev
    flag = np.zeros(len(b.c), bool)
    for w in range(len(wl) - 1):
        if np.isfinite(lower[w]) and wl[w] < lower[w]:
            flag[int(idx[w])] = True
    return XExits(target_r=None, xbars=b, xlong=flag, xshort=np.zeros(len(b.c), bool))


def de205(m, B, p, cache):
    b = B[1]
    up = I.prior_highest(b.h, 20)
    line, sigl, _ = I.macd(b.c)
    out = []
    for j in range(40, len(b.c)):
        if not (np.isfinite(up[j]) and np.isfinite(up[j - 1]) and np.isfinite(line[j]) and np.isfinite(sigl[j])):
            continue
        if up[j] > up[j - 1] and b.h[j] >= up[j] and line[j] > 0 and line[j] > sigl[j]:
            out.append(sig(b, j, 1, float(np.min(b.l[j - 19:j + 1])), "DE205_DONCHIAN_MACD_LONG"))
    return sorted_out(out)


def de205_x(m, B, p, cache):
    b = B[1]
    lo = I.prior_lowest(b.l, 20)
    return XExits(target_r=None, xbars=b, xlong=b.l <= np.nan_to_num(lo, nan=-np.inf), xshort=np.zeros(len(b.c), bool))


def _ha_parts(b):
    ho, hc = YI.heikin_ashi(b)
    hh = np.maximum(b.h, np.maximum(ho, hc))
    hl = np.minimum(b.l, np.minimum(ho, hc))
    return ho, hc, hh, hl


def tw201(m, B, p, cache):
    b = B[1]
    K, D = I.stochastic(b, 15, 3, 3)
    s100 = sma(b.c, 100)
    ho, hc, hh, hl = _ha_parts(b)
    rgm = sma(hh - hl, 20)
    wide_red = (hc < ho) & ((hh - hl) > 1.5 * np.r_[np.nan, rgm[:-1]])
    out = []
    for j in range(110, len(b.c)):
        if not (np.isfinite(s100[j]) and np.isfinite(K[j]) and np.isfinite(D[j])):
            continue
        if K[j] < 30 and D[j] < 30 and b.c[j] > s100[j] and int(np.sum(wide_red[j - 4:j + 1])) <= 1:
            out.append(sig(b, j, 1, float(np.min(b.l[j - 9:j + 1])), "TW201_HA_STOCH_PULLBACK"))
    return sorted_out(out)


def tw201_x(m, B, p, cache):
    b = B[1]
    s100 = sma(b.c, 100)
    ho, hc, hh, hl = _ha_parts(b)
    rgm = sma(hh - hl, 20)
    wide_red = (hc < ho) & ((hh - hl) > 1.5 * np.r_[np.nan, rgm[:-1]])
    return XExits(target_r=None, xbars=b, xlong=wide_red | (b.c < np.nan_to_num(s100, nan=-np.inf)),
                  xshort=np.zeros(len(b.c), bool))
