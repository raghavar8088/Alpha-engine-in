"""Version 2 gold strategies (cards/FtxgOtPYqVA.txt TW2-02, cards/9qqcKUL-7bU.txt BJ2-03) on the desk's gold market
(Delta Exchange XAUTUSD perpetual, the gold week only). Daily figures come from one bar per trading day built from the
market's own session rows (m.d0 / m.d1), so gold's 17:00 New York day is never split at midnight UTC."""

from __future__ import annotations

import numpy as np

import yc_ind as I
import yt_ind as YI
from yc_common import sig
from yc_engine import XExits
from yt_markets import sma

from ze_common import sorted_out


def _sessions(m, cache):
    key = ("v2_gold_sessions",)
    if key not in cache:
        n = m.n_days
        o, h, l, c, end = (np.full(n, np.nan) for _ in range(5))
        for d in range(n):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z > a:
                o[d], h[d], l[d], c[d], end[d] = m.o[a], np.max(m.h[a:z]), np.min(m.l[a:z]), m.c[z - 1], z - 1
        cache[key] = (o, h, l, c, end)
    return cache[key]


def _ha(o, h, l, c):
    hc = (o + h + l + c) / 4
    ho = np.empty(len(hc))
    ho[0] = (o[0] + c[0]) / 2 if np.isfinite(o[0]) else np.nan
    for i in range(1, len(hc)):
        ho[i] = (ho[i - 1] + hc[i - 1]) / 2 if np.isfinite(ho[i - 1]) else (o[i] + c[i]) / 2
    hh = np.maximum(h, np.maximum(ho, hc))
    hl = np.minimum(l, np.minimum(ho, hc))
    return ho, hc, hh, hl


# ═══ TW2-02 Raunak A: daily Heikin Ashi uptrend, a 60-minute narrow pullback with Stochastic below 30 ══════════════════

def tw202(m, B, p, cache):
    b = B[60]
    so, sh, sl, sc, send = _sessions(m, cache)
    dho, dhc, _, _ = _ha(so, sh, sl, sc)
    s20 = sma(np.where(np.isfinite(sc), sc, np.nan), 20)
    K, D = I.stochastic(b, 15, 3, 3)
    ho, hc = YI.heikin_ashi(b)
    rg = np.maximum(b.h, np.maximum(ho, hc)) - np.minimum(b.l, np.minimum(ho, hc))
    rgm = sma(rg, 20)
    out = []
    last_d = -1
    for j in range(30, len(b.c)):
        d = int(b.day[j])
        if d < 21 or d == last_d:
            continue
        up = (all(dhc[k] > dho[k] for k in range(d - 3, d)) or (np.isfinite(s20[d - 1]) and sc[d - 1] > s20[d - 1]))
        if not up or not (np.isfinite(K[j]) and np.isfinite(D[j]) and np.isfinite(rgm[j - 1])):
            continue
        narrow = all(rg[k] <= 1.5 * rgm[j - 1] for k in range(j - 3, j + 1))
        if K[j] < 30 and D[j] < 30 and narrow:
            out.append(sig(b, j, 1, float(np.min(b.l[j - 19:j + 1])), "TW202_GOLD_HA_PULLBACK_LONG"))
            last_d = d
    return sorted_out(out)


def tw202_x(m, B, p, cache):
    b = B[60]
    ho, hc = YI.heikin_ashi(b)
    rg = np.maximum(b.h, np.maximum(ho, hc)) - np.minimum(b.l, np.minimum(ho, hc))
    rgm = np.r_[np.nan, sma(rg, 20)[:-1]]
    wide_red = (hc < ho) & (rg > 1.5 * np.nan_to_num(rgm, nan=np.inf))
    return XExits(target_r=None, xbars=b, xlong=wide_red, xshort=np.zeros(len(b.c), bool))


# ═══ BJ2-03 Bharat Jhunjhunwala: 1-hour structure, a 15-minute FVG retest, a 5-minute inverse FVG trigger, 2R ══════════

def _swings_60(bh):
    """Confirmed 1-1 swing highs and lows of 60-minute bars: (confirming bar index, value), in order."""
    hs, ls = [], []
    for k in range(1, len(bh.c) - 1):                     # the pivot at k is known once bar k+1 has closed
        if bh.h[k] > bh.h[k - 1] and bh.h[k] >= bh.h[k + 1]:
            hs.append((k + 1, float(bh.h[k])))
        if bh.l[k] < bh.l[k - 1] and bh.l[k] <= bh.l[k + 1]:
            ls.append((k + 1, float(bh.l[k])))
    return hs, ls


def _trend_at(hs, ls, kh):
    """+1 / -1 / 0 from the last two swings confirmed by 60-minute bar kh."""
    h = [v for k, v in hs if k <= kh][-2:]
    l = [v for k, v in ls if k <= kh][-2:]
    if len(h) < 2 or len(l) < 2:
        return 0
    if h[1] > h[0] and l[1] > l[0]:
        return 1
    if h[1] < h[0] and l[1] < l[0]:
        return -1
    return 0


def bj203(m, B, p, cache):
    b, bq, bh = B[5], B[15], B[60]
    hs, ls = _swings_60(bh)
    out = []
    last_d = -1
    for j in range(5, len(b.c)):
        d = int(b.day[j])
        if d == last_d:
            continue
        utc = int((int(b.t0[j]) // 60) % 1440)
        if not (7 * 60 <= utc < 20 * 60):
            continue
        kh = int(np.searchsorted(bh.i1, int(b.i1[j]), "right")) - 1
        kq = int(np.searchsorted(bq.i1, int(b.i1[j]), "right")) - 1
        if kh < 30 or kq < 20:
            continue
        side = _trend_at(hs, ls, kh)
        if side == 0:
            continue
        zone = None                                         # the latest 15-minute FVG on the trend's side, still unfilled
        for q in range(kq - 1, max(kq - 40, 1), -1):
            if side > 0 and bq.l[q + 1] > bq.h[q - 1]:
                lo_z, hi_z = float(bq.h[q - 1]), float(bq.l[q + 1])
                if np.min(bq.l[q + 2:kq + 1]) > lo_z if q + 2 <= kq else True:
                    zone = (lo_z, hi_z, q + 1)
                break
            if side < 0 and bq.h[q + 1] < bq.l[q - 1]:
                lo_z, hi_z = float(bq.h[q + 1]), float(bq.l[q - 1])
                if np.max(bq.h[q + 2:kq + 1]) < hi_z if q + 2 <= kq else True:
                    zone = (lo_z, hi_z, q + 1)
                break
        if zone is None:
            continue
        lo_z, hi_z, zq = zone
        touched = any((bq.l[q] <= hi_z if side > 0 else bq.h[q] >= lo_z) for q in range(max(zq + 1, kq - 3), kq + 1))
        if not touched:
            continue
        # the 5-minute inverse FVG: the latest FVG against the trade (bars j-3..j-1) closed through at bar j
        a, c2 = j - 3, j - 1
        if side > 0 and b.h[c2] < b.l[a] and b.c[j] > b.l[a] and b.c[j - 1] <= b.l[a]:
            stop = float(np.min(b.l[a:c2 + 1])) - 1.0
            out.append(sig(b, j, 1, stop, "BJ203_GOLD_IFVG_LONG"))
            last_d = d
        elif side < 0 and b.l[c2] > b.h[a] and b.c[j] < b.h[a] and b.c[j - 1] >= b.h[a]:
            stop = float(np.max(b.h[a:c2 + 1])) + 1.0
            out.append(sig(b, j, -1, stop, "BJ203_GOLD_IFVG_SHORT"))
            last_d = d
    return sorted_out(out)


def bj203_x(m, B, p, cache):
    return XExits(target_r=2.0)
