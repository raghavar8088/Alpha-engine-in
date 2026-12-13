"""List J block J1 (channels 1-25 of the owner's 100-channel list: Upsurge Club, Trading with Groww, Dhan, Trader For Tomorrow, Samco Securities, Trading Cafe India, VB Capital, Lemonn, A&A Trading Blog, Stock Investment Academy - Amar Bhatia, Streak, Definedge, The Madras Trader, Gomathi Shankar - CPR BY KGS, Stock Niti, Vivek Bajaj, Face2Face / Elearnmarkets, StockEdge, Booming Bulls, Siddharth Bhanushali, Nitin Bhatia, Trading Chanakya, Pushkar Raj Thakur, Neeraj Joshi, Stock Pro): the coded stock-intraday methods. The
A-rules of each card (cards/<video>.txt) are this code; sj_spec_w1.py lists every video picked and every method not coded.
Markets: NSE5 / NSE15 (the desk's NSE stock pool on 5- or 15-minute rows, 30- / 60-minute candles from sj_lib.sbars on the
NSE grid), NSED (NSE daily bars, long only, overnight), NIFTY / BANKNIFTY (index points on one-minute rows). Intraday books
are out at 15:10 unless a record says otherwise; nothing reads a candle beyond the one it signals on."""

from __future__ import annotations

import numpy as np

import sj_lib as L
from sj_lib import T, Limits, XExits, ctx, ema, green, red, rsi, sig, sma, sorted_out, body, rng, I, YI, Z


# RSI (14) Wilder step and the MACD (12, 26, 9) EMA steps, with the shared rsi() / ema() conventions (both start at the
# first close): a state is [up average, down average, EMA 12, EMA 26, signal EMA, last close, closes seen].
_A_R, _A_F, _A_S, _A_G = 1.0 / 14, 2.0 / 13, 2.0 / 27, 2.0 / 10
_A_EMPTY = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0]


def _a_osc_add(st, x):
    """The state st with one more close x (a new list; st is not changed)."""
    su, sd, e12, e26, sg, last, cnt = st
    if cnt == 0:
        return [0.0, 0.0, x, x, 0.0, x, 1]
    dlt = x - last
    su = (1 - _A_R) * su + _A_R * max(dlt, 0.0)
    sd = (1 - _A_R) * sd + _A_R * max(-dlt, 0.0)
    e12 = _A_F * x + (1 - _A_F) * e12
    e26 = _A_S * x + (1 - _A_S) * e26
    sg = _A_G * (e12 - e26) + (1 - _A_G) * sg
    return [su, sd, e12, e26, sg, x, cnt + 1]


def _a_osc_val(st):
    """(RSI, MACD line, MACD signal line) of a state."""
    su, sd, e12, e26, sg, _, _ = st
    r = 100.0 if sd == 0 else 100.0 - 100.0 / (1.0 + su / sd)
    return r, e12 - e26, sg


# ═══ J01-01 Upsurge Club: daily + 30-minute RSI above 50 and MACD crossed above zero, open = low, 30-minute high break ═══

def _a_daily_states(m, cache):
    """Per session d: the daily RSI / MACD state after session d's close (sessions without rows are skipped)."""
    key = ("a_dstate",)
    if key not in cache:
        closes = L.daily(m, cache)[3]
        st, out = _A_EMPTY, []
        for d in range(m.n_days):
            if np.isfinite(closes[d]):
                st = _a_osc_add(st, float(closes[d]))
            out.append(st)
        cache[key] = out
    return cache[key]


def _a_osc30(m, b, cache):
    """30-minute RSI (14), MACD line and signal line (12, 26, 9) at each 30-minute candle."""
    key = ("a_osc30",)
    if key not in cache:
        c = np.asarray(b.c, float)
        ml, ms, _ = I.macd(c, 12, 26, 9)
        cache[key] = (rsi(c, 14), ml, ms)
    return cache[key]


def j01_01(m, B, p, cache):
    b = L.sbars(m, 30, cache)
    cxn = (p.get("ctx") or {}).get("sj_nifty")
    sts = _a_daily_states(m, cache)
    r30, ml30, ms30 = _a_osc30(m, b, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d) or sts[d - 1][6] < 20:
            continue
        nf = L.nifty_at(cxn, str(m.date[d]), T(9, 30))          # NIFTY's side of its previous close at 09:30
        if nf is None or not nf[2] > 0 or nf[0] == nf[2]:
            continue
        side = 1 if nf[0] > nf[2] else -1
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        op = float(b.o[js[0]])
        lo, hi = np.inf, -np.inf
        for j in js:
            t0 = int(b.ist0[j])
            if t0 > T(13, 45):                                    # the last signal candle is 13:45-14:15
                break
            lo, hi = min(lo, float(b.l[j])), max(hi, float(b.h[j]))
            if (side > 0 and lo < op * (1 - 0.0075)) or (side < 0 and hi > op * (1 + 0.01)):
                break                                             # open = low (0.75%) / open = high (1%) is gone for the day
            if int(m.ist[int(b.i1[j])]) != t0 + 25:
                continue                                          # the candle is not complete
            rd, ld, gd = _a_osc_val(_a_osc_add(sts[d - 1], float(b.c[j])))   # the daily chart with today's close so far
            if side > 0 and rd > 50 and ld > gd > 0 and r30[j] > 50 and ml30[j] > ms30[j] > 0:
                out.append(sig(b, j, 1, lo * (1 - 0.003), "J0101_MACD_RSI_OPEN_LOW_LONG",
                               entry_stop=float(b.h[j]) * 1.0005, expire_k=L.expire(b, j, 1, js)))
            elif side < 0 and rd < 50 and ld < gd < 0 and r30[j] < 50 and ml30[j] < ms30[j] < 0:
                out.append(sig(b, j, -1, hi * (1 + 0.003), "J0101_MACD_RSI_OPEN_HIGH_SHORT",
                               entry_stop=float(b.l[j]) * 0.9995, expire_k=L.expire(b, j, 1, js)))
    return sorted_out(out)


def j01_01_x(m, B, p, cache):
    """Half at 1R (the stop stays); once 2R is reached the other half's stop moves up to +1R (the video's quarter at 2R
    plus a quarter at cost, for a fall back after 2R); the rest to 15:10."""
    return XExits(target_r=None, partial_at_r=1.0, partial_be=False, lock_at_r=2.0, lock_to_r=1.0)


# ═══ J01-02 Upsurge Club: weekly + daily RSI above 70 with MACD crossed above zero, Supertrend trail (daily, long) ═══

def j01_02(m, B, p, cache):
    b = B[1]
    c = np.asarray(b.c, float)
    n = len(c)
    if n < 60:
        return []
    cx = ctx(m, B, 1, cache)
    rd = cx.rsi(14)
    ml, ms, _ = cx.macd(12, 26, 9)
    stl, std = cx.supertrend(10, 3.0)
    dn = np.asarray(m.date, "datetime64[D]").astype(np.int64)
    wk = (dn[np.asarray(b.day, np.int64)] + 3) // 7            # calendar weeks, Monday to Sunday
    st = _A_EMPTY
    ok_prev = elig_prev = False
    out = []
    for j in range(n):
        if j > 0 and wk[j] != wk[j - 1] and np.isfinite(c[j - 1]):
            st = _a_osc_add(st, float(c[j - 1]))               # the week before closed with the previous session
        elig = st[6] >= 30 and np.isfinite(c[j])
        ok = False
        if elig:
            rw, lw, gw = _a_osc_val(_a_osc_add(st, float(c[j])))   # the weekly candle in progress closes at today's close
            ok = rw > 70 and lw > gw > 0 and rd[j] > 70 and ml[j] > ms[j] > 0
        if ok and elig_prev and not ok_prev and std[j] == 1 and np.isfinite(stl[j]) and stl[j] < c[j]:
            out.append(sig(b, j, 1, float(stl[j]), "J0102_WEEKLY_DAILY_RSI70_MACD_LONG",
                           info={"partial_px": float(c[j]) * 1.02, "target_frac": 0.04}))
        ok_prev, elig_prev = ok, elig
    return sorted_out(out)


def j01_02_x(m, B, p, cache):
    b = B[1]
    stl, std = ctx(m, B, 1, cache).supertrend(10, 3.0)
    up = np.where(std == 1, stl, np.nan)
    return XExits(target_r=None, partial_px=True, trail=("level", b, up, np.full(len(up), np.nan)), max_hold=5)


# ═══ J01-03 / J01-04 / J01-05 Upsurge Club (Jyoti Karande): opening range breakout on a close, 15 / 5 / 30 minutes ═══

def _a_orb(m, b, tf, setup, vol=None):
    """The first candle of b after the opening range (its first tf minutes) that closes beyond it, ending by 14:45:
    a market entry at the next row's open; stop beyond the range's far end by a quarter of the distance from the close.
    With vol (the volume of each candle of b), a close beyond counts only when its candle's volume is above the mean
    volume of the session's earlier candles (past candles only); one without it is skipped and the next close beyond
    is looked at."""
    out = []
    for d in range(m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, tf)                          # complete once its last candle has closed
        if orr is None:
            continue
        hi, lo, last = orr
        js = L.days(b, d)
        for j in js:
            if j <= last:
                continue
            t0 = int(b.ist0[j])
            if t0 + tf > T(14, 45):
                break
            if int(m.ist[int(b.i1[j])]) != t0 + tf - 5:
                continue                                          # the candle is not complete
            c = float(b.c[j])
            if vol is not None and (c > hi or c < lo):
                past = np.asarray(vol[js[0]:j], float)            # the session's earlier candles
                if not (len(past) and np.all(np.isfinite(past)) and float(vol[j]) > float(np.mean(past))):
                    continue                                      # a breakout without volume (22:04): skipped
            if c > hi:
                out.append(sig(b, j, 1, lo - 0.25 * (c - lo), setup + "_LONG"))
                break
            if c < lo:
                out.append(sig(b, j, -1, hi + 0.25 * (hi - c), setup + "_SHORT"))
                break
    return sorted_out(out)


def j01_03(m, B, p, cache):
    return _a_orb(m, B[15], 15, "J0103_ORB15_CLOSE", vol=L.bar_vol(m, B[15], cache))


def j01_04(m, B, p, cache):
    return _a_orb(m, B[5], 5, "J0104_ORB5_CLOSE", vol=L.bar_vol(m, B[5], cache))


def j01_05(m, B, p, cache):
    b = L.sbars(m, 30, cache)
    return _a_orb(m, b, 30, "J0105_ORB30_CLOSE", vol=L.bar_vol(m, b, cache))


def j01_03_x(m, B, p, cache):
    return XExits(target_r=2.0, partial_at_r=1.0, partial_be=True)


j01_04_x = j01_05_x = j01_03_x


# ═══ J01-06 Upsurge Club (Sahil Punjwani): previous day's high / low closed through on 5 minutes, Rs 900+ stocks ═══

def j01_06(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        H, Lw, C = (float(x) for x in ph)
        g = L.gap(m, d)
        if not C >= 900 or not np.isfinite(g) or abs(g) > 0.02:
            continue                                              # Rs 900+ stocks; skip a gap of more than 2%
        up_ok = dn_ok = True                                      # a new signal on a level needs a close back inside first
        for j in L.days(b, d):
            if int(b.ist0[j]) + 5 > T(15, 5):                     # no time limit (38:58): the last signal candle ends
                break                                             # 15:05, its entry comes before the 15:10 flat time
            c = float(b.c[j])
            if c > H:
                if up_ok:
                    out.append(sig(b, j, 1, float(b.l[j]), "J0106_PREV_HIGH_CLOSE_LONG"))
                up_ok = False
            else:
                up_ok = True
            if c < Lw:
                if dn_ok:
                    out.append(sig(b, j, -1, float(b.h[j]), "J0106_PREV_LOW_CLOSE_SHORT"))
                dn_ok = False
            else:
                dn_ok = True
    return sorted_out(out)


def j01_06_x(m, B, p, cache):
    return XExits(target_r=3.0, partial_at_r=1.0, partial_be=True)


def _b_last_fill(b, js, minute):
    """The last row of the last candle of js that ends by `minute` (a stop-entry stays valid through it), or None."""
    ok = [j for j in js if int(b.ist0[j]) + int(b.tf) <= minute]
    return int(b.i1[ok[-1]]) if ok else None


_B_V3: dict = {}


def _b_top_v3(cx, date, n):
    """J02-01's pick for one session: among the stocks of the morning snapshot whose 09:15 5-minute candle volume
    (v0920, known at 09:20) is above its v0920 on each of the snapshot's 3 previous dates (all three present and
    positive), the n with the largest v0920 / max(those three); all of them when n or fewer qualify; ties by name.
    Computed once per snapshot and date (the entry holds the snapshot, so its id cannot be reused)."""
    hit = _B_V3.get(id(cx))
    if hit is None or hit[0] is not cx:
        dates = sorted(cx)
        hit = (cx, {dt: i for i, dt in enumerate(dates)}, dates, {})
        if len(_B_V3) > 64:
            _B_V3.clear()
        _B_V3[id(cx)] = hit
    _, pos, dates, memo = hit
    key = (date, n)
    if key in memo:
        return memo[key]
    out = frozenset()
    i = pos.get(date)
    if i is not None and i >= 3:
        prevs = [cx[dates[i - k]] for k in (1, 2, 3)]           # the 3 snapshot dates before (earlier sessions)
        rows = []
        for nm, r in cx[date].items():
            v = r.get("v0920")
            if v is None or not np.isfinite(v):
                continue
            pv = [(q.get(nm) or {}).get("v0920") for q in prevs]
            if any(x is None or not np.isfinite(x) or not x > 0 for x in pv):
                continue
            mx = max(pv)
            if v > mx:
                rows.append((-(v / mx), nm))
        rows.sort()
        out = frozenset(nm for _, nm in rows[:n])
    memo[key] = out
    return out


# ═══ J02-01 Trading with Groww: first-candle volume above the last 3 days', top 10 by that excess, 5-minute ORB, 2R ═══

def j02_01(m, B, p, cache):
    b = B[5]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        if m.name not in _b_top_v3(cx, str(m.date[d]), 10):   # v0920 of today and the 3 sessions before: known at 09:20
            continue
        js = L.days(b, d)
        j0 = js[0]
        if len(js) < 2 or int(b.ist0[j0]) != L.NSE_OPEN:
            continue
        k_exp = _b_last_fill(b, js, L.LAST_ENTRY)
        if k_exp is None or k_exp <= int(b.i1[j0]):
            continue
        hi, lo = float(b.h[j0]), float(b.l[j0])
        if not hi > lo:
            continue
        g = ("J0201", int(d))
        out.append(sig(b, j0, 1, lo, "J0201_VOL_ORB_LONG", entry_stop=hi + 0.05, expire_k=k_exp, info={"group": g}))
        out.append(sig(b, j0, -1, hi, "J0201_VOL_ORB_SHORT", entry_stop=lo - 0.05, expire_k=k_exp, info={"group": g}))
    return sorted_out(out)


def j02_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


def _b_inside(h, l, j):
    """Candle j is inside candle j - 1 (high <= its high, low >= its low, not both equal)."""
    return h[j] <= h[j - 1] and l[j] >= l[j - 1] and (h[j] < h[j - 1] or l[j] > l[j - 1])


def _b_trend_ok(e20, d, side, px) -> bool:
    """Vibhor Varshney's 'trending stock' (J02-09 / J02-10): the price px beyond the stock's 20-day EMA of daily closes
    and that EMA moving the same way over 5 sessions (above its value 5 sessions earlier for a long, below for a short),
    the EMA read from completed sessions only (index d - 1 and d - 6)."""
    if d < 6 or not (np.isfinite(e20[d - 1]) and np.isfinite(e20[d - 6])):
        return False
    if side > 0:
        return px > e20[d - 1] and e20[d - 1] > e20[d - 6]
    return px < e20[d - 1] and e20[d - 1] < e20[d - 6]


# ═══ J02-09 Trading with Groww (Vibhor Varshney): daily inside bar, bought near the close above the mother's high ═══

def j02_09(m, B, p, cache):
    """Mother day M = i - 1 and inside day i from completed sessions (index <= d - 1). On session d (1-5 sessions after
    i, with no daily close above M's high or below M's low in between), the 15:15-15:20 candle closing above M's high
    in a trending stock buys at the next row's open (15:20), held overnight; stop 1% under M's low."""
    b = B[5]
    _o, dh, dl, dc, _v, _val = L.daily(m, cache)
    e20, _ = _b_daily_trend(m, cache)
    out = []
    for d in range(2, m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        j = next((x for x in js if int(b.ist0[x]) == T(15, 15)), None)
        if j is None or int(b.i1[j]) + 1 >= int(m.d1[d]):
            continue                                        # no 15:15 candle, or no row after it in the session
        c = float(b.c[j])
        if not _b_trend_ok(e20, d, 1, c):
            continue
        for i in range(max(1, d - 5), d):                   # the earliest inside day whose setup is still open
            mh, ml, ih, il = dh[i - 1], dl[i - 1], dh[i], dl[i]
            if not (np.all(np.isfinite([mh, ml, ih, il])) and ih <= mh and il >= ml and (ih < mh or il > ml)):
                continue
            between = dc[i + 1:d]
            if np.any(~np.isfinite(between)) or np.any(between > mh) or np.any(between < ml):
                continue                                    # already broken out, or closed below the mother's low
            if c > mh:
                out.append(sig(b, j, 1, float(ml) * 0.99, "J0209_INSIDE_DAY_CLOSE_LONG"))
                break
    return sorted_out(out)


def j02_09_x(m, B, p, cache):
    return XExits(target_r=3.0, be_at_r=2.0)


# ═══ J02-10 Trading with Groww (Vibhor Varshney): the day's first 15-minute inside bar, a close beyond the mother ═══

def j02_10(m, B, p, cache):
    b = B[15]
    e20, _ = _b_daily_trend(m, cache)
    out = []
    for d in range(6, m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        if len(js) < 3 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        mo = None
        for q in range(1, len(js)):
            j = js[q]
            if int(b.ist0[j]) + int(b.tf) > L.LAST_ENTRY:
                break
            if mo is None:
                if _b_inside(b.h, b.l, j):
                    mo = (float(b.h[j - 1]), float(b.l[j - 1]))    # the mother candle (same session: q >= 1)
                continue
            hi, lo = mo
            c = float(b.c[j])
            if c > hi:
                if _b_trend_ok(e20, d, 1, c):                       # only on the stock's trend side
                    out.append(sig(b, j, 1, lo, "J0210_INSIDE15_LONG"))
                break
            if c < lo:
                if _b_trend_ok(e20, d, -1, c):
                    out.append(sig(b, j, -1, hi, "J0210_INSIDE15_SHORT"))
                break
    return sorted_out(out)


def j02_10_x(m, B, p, cache):
    return XExits(target_r=3.0, partial_at_r=2.0, partial_be=True)


def _b_daily_trend(m, cache):
    """Per session d, from the stock's daily bars through session d: the EMA 20 of daily closes (NaN until 20 closes)
    and the daily Supertrend (10, 3) line (Wilder ATR, NaN until 10 ranges). Read index d - 1 at session d."""
    key = ("_b_dtrend",)
    if key not in cache:
        _o, h, l, c, _v, _val = L.daily(m, cache)
        n = m.n_days
        e20 = np.full(n, np.nan)
        st = np.full(n, np.nan)
        a = 2.0 / 21
        e, cnt = None, 0
        atr, trs = None, []
        fub = flb = None
        up = True
        pc = None
        for d in range(n):
            if not (np.isfinite(c[d]) and np.isfinite(h[d]) and np.isfinite(l[d])):
                continue
            e = float(c[d]) if e is None else e + a * (float(c[d]) - e)
            cnt += 1
            if cnt >= 20:
                e20[d] = e
            tr = float(h[d] - l[d]) if pc is None else max(float(h[d] - l[d]), abs(float(h[d]) - pc), abs(float(l[d]) - pc))
            if atr is None:
                trs.append(tr)
                if len(trs) == 10:
                    atr = float(np.mean(trs))
            else:
                atr = (atr * 9 + tr) / 10
            if atr is not None:
                hl2 = (float(h[d]) + float(l[d])) / 2
                ub, lb = hl2 + 3 * atr, hl2 - 3 * atr
                if fub is None:
                    fub, flb = ub, lb
                else:
                    fub = ub if (ub < fub or pc > fub) else fub
                    flb = lb if (lb > flb or pc < flb) else flb
                    if up and c[d] < flb:
                        up = False
                    elif not up and c[d] > fub:
                        up = True
                st[d] = flb if up else fub
            pc = float(c[d])
        cache[key] = (e20, st)
    return cache[key]


# ═══ J03-01 Dhan: 9:45 alpha scanner (0.5-1.5% up, 10 lakh shares, above EMA 20 and Supertrend), 9:15-9:45 high broken ═══

def j03_01(m, B, p, cache):
    b = B[15]
    cv = L.cum_vol(m, b, cache)
    e20, st = _b_daily_trend(m, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, 30)                 # the 09:15-09:45 candle, complete at 09:45
        pd = L.prev_hlc(m, d)
        if orr is None or not pd or not (np.isfinite(e20[d - 1]) and np.isfinite(st[d - 1])):
            continue
        hi, lo, last = orr
        pc = float(pd[2])
        px = float(b.c[last])                           # the 09:45 price
        if not (pc > 0 and cv[last] > 1_000_000):
            continue
        chg = px / pc - 1
        if not (0.005 <= chg <= 0.015 and px > e20[d - 1] and px >= st[d - 1]):
            continue
        js = L.days(b, d)
        k_exp = _b_last_fill(b, js, L.LAST_ENTRY)
        if k_exp is None or k_exp <= int(b.i1[last]) or not hi > lo:
            continue
        out.append(sig(b, last, 1, lo, "J0301_ALPHA945_ORB30_LONG", entry_stop=hi + 0.05, expire_k=k_exp))
    return sorted_out(out)


def j03_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


def _b_gainer_orb15(m, B, tag, chg_lo, chg_hi, need_gap):
    """A long stop-entry above the 09:15 15-minute candle's high when its close is chg_lo..chg_hi over the previous
    close (and, with need_gap, the session opened above that close); stop at that candle's open when it is green, else
    at its low; valid through the candle ending 14:45. The first 30 minutes are skipped (03:39-03:48): the order is
    placed on the 09:30 15-minute candle, so it is live from 09:45 (a high already broken fills at the 09:45 open)."""
    b = B[15]
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, 15)                 # the 09:15 candle, complete at 09:30
        pd = L.prev_hlc(m, d)
        if orr is None or not pd:
            continue
        hi, lo, j0 = orr
        pc = float(pd[2])
        if not pc > 0:
            continue
        chg = float(b.c[j0]) / pc - 1
        if not (chg_lo <= chg <= chg_hi):
            continue
        if need_gap and not float(b.o[j0]) > pc:
            continue
        stop = float(b.o[j0]) if b.c[j0] > b.o[j0] else lo
        js = L.days(b, d)
        j1 = j0 + 1                                     # the 09:30-09:45 candle: the order goes live after it
        if j1 not in js or int(b.ist0[j1]) != T(9, 30):
            continue
        k_exp = _b_last_fill(b, js, L.LAST_ENTRY)
        if k_exp is None or k_exp <= int(b.i1[j1]) or not hi > stop:
            continue
        out.append(sig(b, j1, 1, stop, tag, entry_stop=hi + 0.05, expire_k=k_exp))
    return sorted_out(out)


# ═══ J03-02 Dhan: 9:30 gainers up 0.8-3%, the first 15-minute high broken, stop at its open (green) or low, 2R / 3R ═══

def j03_02(m, B, p, cache):
    return _b_gainer_orb15(m, B, "J0302_GAINER_ORB15_LONG", 0.008, 0.03, False)


def j03_02_x(m, B, p, cache):
    return XExits(target_r=3.0, partial_at_r=2.0, partial_be=False)


# ═══ J03-03 Dhan: NIFTY / Bank Nifty up after a gap-up open, the first 15-minute high broken, 2R / 3R ═══

def j03_03(m, B, p, cache):
    return _b_gainer_orb15(m, B, "J0303_INDEX_GAP_ORB15_LONG", 1e-9, float("inf"), True)


def j03_03_x(m, B, p, cache):
    return XExits(target_r=3.0, partial_at_r=2.0, partial_be=False)


def _f_last_ending_by(b, js, minute):
    """The last candle of js (indices into b) that ends by `minute` IST, or None."""
    k = None
    for j in js:
        if int(b.ist0[j]) + int(b.tf) <= minute:
            k = j
        else:
            break
    return k


# ═══ J04-06 Trader For Tomorrow: NIFTY first 1-minute range breakout, 1:1, one reverse trade after a stop ═══

def j04_06(m, B, p, cache):
    """The 09:15 minute's high / low: OCO stop-entries at both ends until 09:29 (stop at the other end, 1:1). When a later
    minute trades through the other end before the target, a reverse stop-entry at that end on the next minute (stop at
    the broken end, target the first minute's range from its own fill), valid 5 minutes and before 14:45. The break / stop / target tests use the rows' half spread
    as the engine does, so the reverse order follows the first trade's stop."""
    b = B[1]
    hf = np.asarray(m.half, float)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 3 or int(b.ist0[js[0]]) != T(9, 15):
            continue
        j0 = js[0]
        hi, lo = float(b.h[j0]), float(b.l[j0])
        if not hi > lo:
            continue
        k_open = _f_last_ending_by(b, js, T(9, 30))
        last_entry = _f_last_ending_by(b, js, T(14, 45))
        if k_open is None or k_open <= j0 or last_entry is None:
            continue
        exp = int(b.i1[k_open])
        alt = sig(b, j0, -1, hi, "J0406_RANGE1_SHORT", entry_stop=lo, expire_k=exp)
        out.append(sig(b, j0, 1, lo, "J0406_RANGE1_LONG", entry_stop=hi, expire_k=exp, alt=alt))
        # which end breaks first (the OCO takes no trade when one minute trades through both)
        side, jt = 0, None
        for j in js[1:]:
            if j > k_open:
                break
            r = int(b.i1[j])
            up, dn = b.h[j] + hf[r] >= hi, b.l[j] - hf[r] <= lo
            if up and dn:
                break
            if up or dn:
                side, jt = (1 if up else -1), j
                break
        if side == 0:
            continue
        rt = int(b.i1[jt])
        ent = max(hi, float(b.o[jt]) + hf[rt]) if side > 0 else min(lo, float(b.o[jt]) - hf[rt])
        risk = (ent - lo) if side > 0 else (hi - ent)
        if not risk > 0:
            continue
        tgt = ent + side * risk
        # walk the first trade from its entry minute: the stop first, then the target (the engine's order)
        jx = None
        for j in js:
            if j < jt:
                continue
            r = int(b.i1[j])
            if side > 0:
                stop_hit, tgt_hit = b.l[j] - hf[r] <= lo, b.h[j] - hf[r] >= tgt
            else:
                stop_hit, tgt_hit = b.h[j] + hf[r] >= hi, b.l[j] + hf[r] <= tgt
            if stop_hit:
                jx = j
                break
            if tgt_hit:
                break
        if jx is None:
            continue
        jr = jx + 1                       # orders are placed only while flat: the minute after the stop-out
        if jr > last_entry:
            continue
        side2 = -side
        lvl, stp = (hi, lo) if side2 > 0 else (lo, hi)
        k2 = min(L.expire(b, jr, 5, js), int(b.i1[last_entry]))
        # the reverse's target: the first candle's range from its own fill (09:59-10:08), not 1R of its wider risk
        out.append(sig(b, jr, side2, stp, "J0406_REVERSE_LONG" if side2 > 0 else "J0406_REVERSE_SHORT",
                       entry_stop=lvl, expire_k=k2, info={"target_frac": (hi - lo) / lvl}))
    return sorted_out(out)


def j04_06_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J04-14 / J04-16 Trader For Tomorrow: 30-minute opening range, a 15-minute close beyond it, stop past the other end ═══

def _f_orb30(m, B, tag):
    """The 09:15-09:45 range (two 15-minute candles, complete at 09:45); the first 15-minute candle after it (ending by
    14:45) that closes above its high buys at the next open, below its low sells; stop 0.05% beyond the range's other
    end; one trade a day."""
    b = B[15]
    out = []
    for d in range(m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, 30)
        if orr is None:
            continue
        hi, lo, last = orr
        if not hi > lo:
            continue
        for j in L.days(b, d):
            if j <= last:
                continue
            if int(b.ist0[j]) + 15 > L.LAST_ENTRY:
                break
            c = float(b.c[j])
            if c > hi:
                out.append(sig(b, j, 1, lo * (1 - 0.0005), tag + "_LONG"))
                break
            if c < lo:
                out.append(sig(b, j, -1, hi * (1 + 0.0005), tag + "_SHORT"))
                break
    return sorted_out(out)


def j04_14(m, B, p, cache):
    return _f_orb30(m, B, "J0414_ORB30_CLOSE15")


def j04_14_x(m, B, p, cache):
    return XExits(target_r=1.0)                       # the target is the stop's size (04:14)


def j04_16(m, B, p, cache):
    return _f_orb30(m, B, "J0416_ORB30_CLOSE15_DAYEND")


def j04_16_x(m, B, p, cache):
    return XExits(target_r=None)                      # no target: held to the day's end (04:44), the desk's 15:10


# ═══ J04-15 Trader For Tomorrow: open high / open low after 15 minutes, stop past the open, held to the day's end ═══

def j04_15(m, B, p, cache):
    """At 09:30 (15 minutes after the open): the open exactly the day's high so far (and the low below it) sells at the
    09:30 open; the open exactly the day's low so far (the high above it) buys; stop 0.05% beyond the open (the day's
    high / low so far); no target, out at 15:10."""
    b = B[5]
    out = []
    for d in range(m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        if len(js) < 4 or tuple(int(b.ist0[x]) for x in js[:3]) != (T(9, 15), T(9, 20), T(9, 25)):
            continue
        j = js[2]                                     # the 09:25 candle: the first 15 minutes are complete at 09:30
        op = float(b.o[js[0]])
        hi = float(np.max(b.h[js[0]:j + 1]))
        lo = float(np.min(b.l[js[0]:j + 1]))
        if op == hi and lo < op:
            out.append(sig(b, j, -1, op * (1 + 0.0005), "J0415_OPEN_HIGH_SHORT"))
        elif op == lo and hi > op:
            out.append(sig(b, j, 1, op * (1 - 0.0005), "J0415_OPEN_LOW_LONG"))
    return sorted_out(out)


def j04_15_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J05-01 Samco Securities: 30-minute hammer after a fall, stop-buy above its high, stop its low, +2% ═══

def j05_01(m, B, p, cache):
    """A 30-minute hammer (lower shadow >= 2 x body, upper shadow <= 1/4 of the range, either colour) whose low is the
    lowest of the last 10 30-minute candles; closing by 14:15: a stop-buy at its high for the next two candles (until
    14:45), stop at its low, target 2% above the fill (long only)."""
    b = L.sbars(m, 30, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        jl = _f_last_ending_by(b, js, T(14, 45))
        if len(js) < 2 or jl is None:
            continue
        for j in js:
            if int(b.ist0[j]) + 30 > T(14, 15):
                break
            if j < 9:
                continue
            hi, lo, op, cl = float(b.h[j]), float(b.l[j]), float(b.o[j]), float(b.c[j])
            r = hi - lo
            if not r > 0:
                continue
            bd = abs(cl - op)
            lower, upper = min(op, cl) - lo, hi - max(op, cl)
            if lower < 2 * bd or upper > 0.25 * r:
                continue
            if lo > float(np.min(b.l[j - 9:j + 1])):
                continue
            k = min(j + 2, jl)
            if k <= j:
                continue
            out.append(sig(b, j, 1, lo, "J0501_HAMMER30_LONG", entry_stop=hi, expire_k=int(b.i1[k]),
                           info={"target_frac": 0.02}))
    return sorted_out(out)


def j05_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J06-05 Trading Cafe India: the morning's strongest mover breaks its 09:15-10:00 low (high) after a pullback ═══
def _c_dn10(r):
    """A 10:00 loser for J06-05: down at least 2% from the previous close and below the day's open."""
    return r["chg1000"] <= -0.02 and r["c1000"] < r["open"]


def _c_up10(r):
    """A 10:00 gainer for J06-05: up at least 2% from the previous close and above the day's open."""
    return r["chg1000"] >= 0.02 and r["c1000"] > r["open"]


def j06_05(m, B, p, cache):
    b = B[5]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        day = cx.get(str(m.date[d]))
        row = (day or {}).get(m.name)
        if row is None or "chg1000" not in row:
            continue
        # the 10:00 snapshot is complete at 10:00: trade from the 10:00 candle on
        if m.name in L.ranked(day, "chg1000", 3, top=False, cond=_c_dn10):
            side, lvl = -1, float(row["l1000"])
        elif m.name in L.ranked(day, "chg1000", 3, top=True, cond=_c_up10):
            side, lvl = 1, float(row["h1000"])
        else:
            continue
        k_pb = None                                          # the latest pullback candle from 10:00 on
        for j in L.days(b, d):
            t0 = int(b.ist0[j])
            if t0 < T(10, 0):
                continue
            if t0 + 5 > L.LAST_ENTRY:
                break
            o, h, lo, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
            against = c > o if side < 0 else c < o
            if against:
                k_pb = j
                continue
            strong = (o - c if side < 0 else c - o) >= 0.5 * (h - lo) and h > lo
            beyond = c < lvl if side < 0 else c > lvl
            if k_pb is not None and strong and beyond:
                stop = float(np.max(b.h[k_pb:j + 1])) if side < 0 else float(np.min(b.l[k_pb:j + 1]))
                if (stop > c) if side < 0 else (stop < c):
                    out.append(sig(b, j, side, stop, "J06_05_SHORT" if side < 0 else "J06_05_LONG"))
                break
    return sorted_out(out)


def j06_05_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ── VB Capital's 60-minute candles (NSE grid) and their indicators, once per stock ──
def _c_h60(m, cache):
    """(60-minute NSE-grid bars, RSI 14, Supertrend (7, 3) direction, volume, inclusive 10-candle volume SMA)."""
    key = ("_c_h60",)
    if key not in cache:
        b = L.sbars(m, 60, cache)
        vol = np.asarray(L.bar_vol(m, b, cache), float)
        st_line, st_dir = YI.supertrend(b, 7, 3.0)
        st_dir = np.where(np.isfinite(st_line), st_dir, 0)                # 0 while the ATR warms up
        cs = np.r_[0.0, np.cumsum(vol)]
        vsma = np.full(len(vol), np.nan)
        if len(vol) >= 10:
            vsma[9:] = (cs[10:] - cs[:-10]) / 10.0
        cache[key] = (b, rsi(np.asarray(b.c, float), 14), np.asarray(st_dir), vol, vsma)
    return cache[key]


# ═══ J07-01 VB Capital: one-hour strength - a green 60-minute close above the previous day's high, RSI, Supertrend, volume ═══
def j07_01(m, B, p, cache):
    b, r, st_dir, vol, _ = _c_h60(m, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        pdh = float(ph[0])
        for j in L.days(b, d):
            if int(b.ist0[j]) + 60 > L.LAST_ENTRY:           # the candle must end (and the entry come) by 14:45
                break
            c = float(b.c[j])
            if (c > float(b.o[j]) and c > pdh and vol[j] >= 100_000 and np.isfinite(r[j]) and r[j] > 50
                    and st_dir[j] == 1):
                out.append(sig(b, j, 1, float(b.l[j]) * (1 - 0.0005), "J07_01_LONG"))   # below the low (05:47)
                break
    return sorted_out(out)


def j07_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J07-02 VB Capital: one-hour momentum candle - five-candle high, +1% close, RSI 60, volume, NIFTY rising ═══
def j07_02(m, B, p, cache):
    b, r, _, vol, vsma = _c_h60(m, cache)
    cxn = (p.get("ctx") or {}).get("sj_nifty") or {}
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        date = str(m.date[d])
        for j in L.days(b, d):
            end = int(b.ist0[j]) + 60
            if end > L.LAST_ENTRY:
                break
            if j < 5:
                continue
            c = float(b.c[j])
            if not (c > float(b.o[j]) and c > float(b.h[j - 1]) and c > float(np.max(b.h[j - 5:j]))
                    and c >= 1.01 * float(b.c[j - 1]) and np.isfinite(r[j]) and r[j] > 60
                    and vol[j] >= 300_000 and np.isfinite(vsma[j]) and vol[j] > vsma[j]):
                continue
            nf = L.nifty_at(cxn, date, end)
            if nf is None or not (nf[0] > nf[1] and nf[0] > nf[2]):
                continue
            out.append(sig(b, j, 1, float(b.l[j]) * (1 - 0.0005), "J07_02_LONG"))
            break
    return sorted_out(out)


def j07_02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J07-03 VB Capital: 10-minute momentum - three rising closes and volumes, Supertrend up, RSI above 40, break of the high ═══
def _c_m10(m, cache):
    """(10-minute NSE-grid bars, RSI 14, Supertrend (10, 3) direction, volume), once per stock."""
    key = ("_c_m10",)
    if key not in cache:
        b = L.sbars(m, 10, cache)
        vol = np.asarray(L.bar_vol(m, b, cache), float)
        st_line, st_dir = YI.supertrend(b, 10, 3.0)
        st_dir = np.where(np.isfinite(st_line), st_dir, 0)
        cache[key] = (b, rsi(np.asarray(b.c, float), 14), st_dir, vol)
    return cache[key]


def j07_03(m, B, p, cache):
    b, r, st_dir, vol = _c_m10(m, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        a, z = int(m.d0[d]), int(m.d1[d])
        k_end = a + int(np.searchsorted(np.asarray(m.ist[a:z]), L.LAST_ENTRY - 5, "right")) - 1   # last row starting by 14:40
        sigs = []
        for j in L.days(b, d):
            if int(b.ist0[j]) + 10 > L.LAST_ENTRY:
                break
            if j < 2:
                continue
            if (b.c[j] > b.c[j - 1] > b.c[j - 2] and st_dir[j] == 1 and vol[j] > vol[j - 1] > vol[j - 2]
                    and np.isfinite(r[j]) and r[j] > 40):
                sigs.append(j)
        # each stop-buy works until the next signal candle of the session closes (it is then replaced: a cancellation
        # made at that candle's end, so causal) or until 14:45
        for i, j in enumerate(sigs):
            last = int(b.i1[sigs[i + 1]]) if i + 1 < len(sigs) else k_end
            if last <= int(b.i1[j]):
                continue
            out.append(sig(b, j, 1, float(b.l[j]), "J07_03_LONG", entry_stop=float(b.h[j]), expire_k=last))
    return sorted_out(out)


def j07_03_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J07-04 VB Capital: 9:15 candle breakout - the conditions on the first 15-minute candle, NIFTY green, out at 15:10 ═══
def _c_m15(m, B, cache):
    """J07-04's 15-minute readings, once per stock: (RSI 14 of the 15-minute closes, 15-minute volumes, the inclusive
    10-candle SMA of the 15-minute volumes), each known at its candle's end."""
    key = ("_c_m15",)
    if key not in cache:
        b = B[15]
        vol = np.asarray(L.bar_vol(m, b, cache), float)
        cs = np.r_[0.0, np.cumsum(vol)]
        vsma = np.full(len(vol), np.nan)
        if len(vol) >= 10:
            vsma[9:] = (cs[10:] - cs[:-10]) / 10.0
        cache[key] = (rsi(np.asarray(b.c, float), 14), vol, vsma)
    return cache[key]


def j07_04(m, B, p, cache):
    b = B[15]
    r15, vol15, vsma15 = _c_m15(m, B, cache)
    _, dh, _, dc, _, _ = L.daily(m, cache)
    cxn = (p.get("ctx") or {}).get("sj_nifty") or {}
    out = []
    for d in range(6, m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        j = js[0]                                            # the 09:15-09:30 candle, known at 09:30
        o, c, v = float(b.o[j]), float(b.c[j]), float(vol15[j])
        ph, pc, h5 = float(dh[d - 1]), float(dc[d - 1]), dh[d - 5:d]
        if not (np.isfinite(ph) and pc > 0 and np.all(np.isfinite(h5))):
            continue
        if not (c > o and c > ph and c > float(np.max(h5)) and c >= 1.01 * pc):
            continue                                         # the price tests (the same on both charts)
        if not (np.isfinite(r15[j]) and r15[j] > 60):
            continue                                         # RSI (14) of the 15-minute closes on that candle (06:16)
        if not (v >= 100_000 and np.isfinite(vsma15[j]) and v > vsma15[j]):
            continue                                         # its volume above the 10-candle SMA on the chart (07:12)
        nf = L.nifty_at(cxn, str(m.date[d]), L.NSE_OPEN + 15)
        if nf is None or not (nf[0] > nf[1] and nf[0] > nf[2]):
            continue
        out.append(sig(b, j, 1, float(b.l[j]) * (1 - 0.0005), "J07_04_LONG"))
    return sorted_out(out)


def j07_04_x(m, B, p, cache):
    return XExits(target_r=None)


def _d_last_fill(b, js, minute):
    """The last row of the last candle of js that ends by `minute` (a stop-entry stays valid through it), or None."""
    ok = [j for j in js if int(b.ist0[j]) + int(b.tf) <= minute]
    return int(b.i1[ok[-1]]) if ok else None


def _d_levels(m, d):
    """Floor pivots of session d from the previous session: (entry levels P, R1, R2, S1, S2 sorted; target levels with
    R3 and S3 sorted), or None."""
    pd = L.prev_hlc(m, d)
    if not pd:
        return None
    H, Lo, C = float(pd[0]), float(pd[1]), float(pd[2])
    if not (H > 0 and Lo > 0 and C > 0):
        return None
    f = L.floor_pivots(H, Lo, C)
    ent = sorted([f["S2"], f["S1"], f["P"], f["R1"], f["R2"]])
    tgt = sorted([f["S3"], f["S2"], f["S1"], f["P"], f["R1"], f["R2"], f["R3"]])
    return ent, tgt


# ═══ J08-01 Lemonn: five 15-minute candles inside the first one, its high (low) broken, stop past the five ═══

_D_FIVE = (T(9, 30), T(9, 45), T(10, 0), T(10, 15), T(10, 30))


def j08_01(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        js = L.days(b, d)
        if len(js) < 7 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        five = js[1:6]
        if tuple(int(b.ist0[j]) for j in five) != _D_FIVE:
            continue
        hi, lo = float(b.h[js[0]]), float(b.l[js[0]])
        if float(np.max(b.h[five])) > hi or float(np.min(b.l[five])) < lo:
            continue                                   # one of the five left the first candle's range
        j5 = five[-1]                                  # the fifth closes at 10:45
        k_exp = _d_last_fill(b, js, L.LAST_ENTRY)
        if k_exp is None or k_exp <= int(b.i1[j5]):
            continue
        lo5, hi5 = float(np.min(b.l[five])), float(np.max(b.h[five]))
        g = ("J0801", int(d))
        out.append(sig(b, j5, 1, lo5, "J0801_FIVE_INSIDE_LONG", entry_stop=hi * 1.0005, expire_k=k_exp,
                       info={"group": g}))
        out.append(sig(b, j5, -1, hi5, "J0801_FIVE_INSIDE_SHORT", entry_stop=lo * 0.9995, expire_k=k_exp,
                       info={"group": g}))
    return sorted_out(out)


def j08_01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J08-02 Lemonn: VWAP side + a 5-minute close through a floor pivot, stop beyond the VWAP, next level ═══

# The video's own fixed watchlist (03:35-04:19) as the pool names it: Tata Motors = TMPV (the old TATAMOTORS listing,
# Tata Motors Passenger Vehicles since the 2025 demerger), M&M, Maruti, Titan, Bajaj Finance, Bajaj Finserv, Britannia,
# SBI, HDFC Bank, ICICI Bank, Reliance, Hindalco, JSW Steel, Tata Steel; IRCTC is not in the desk's pool.
_D_WATCH = frozenset({"TMPV", "M&M", "MARUTI", "IRCTC", "TITAN", "BAJFINANCE", "BAJAJFINSV", "BRITANNIA", "SBIN",
                      "HDFCBANK", "ICICIBANK", "RELIANCE", "HINDALCO", "JSWSTEEL", "TATASTEEL"})


def j08_02(m, B, p, cache):
    if m.name not in _D_WATCH:
        return []
    b = B[5]
    vw = L.vwap(m, b, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        lv = _d_levels(m, d)
        if lv is None:
            continue
        ent, tgt = lv
        js = L.days(b, d)
        a, z = js[0], js[-1] + 1
        c = np.asarray(b.c[a:z], float)
        c_prev = np.r_[np.nan, c[:-1]]                 # the previous candle of the same session (none for 09:15)
        t0 = np.asarray(b.ist0[a:z], np.int64)
        e = np.asarray(ent, float)[:, None]
        cross = np.any((c_prev[None, :] <= e) & (e < c[None, :]), axis=0) | \
            np.any((c[None, :] < e) & (e <= c_prev[None, :]), axis=0)
        for i in np.flatnonzero(cross & (t0 >= T(9, 20)) & (t0 + 5 <= L.LAST_ENTRY)):
            j = a + int(i)
            c0, c1, v = float(c_prev[i]), float(c[i]), float(vw[j])
            if not np.isfinite(v):
                continue
            if c1 > v:
                up = [x for x in ent if c0 <= x < c1]
                nxt = [x for x in tgt if x > c1]
                if up and nxt:
                    out.append(sig(b, j, 1, v * 0.9995, "J0802_VWAP_PIVOT_LONG", target_px=float(nxt[0])))
            elif c1 < v:
                dn = [x for x in ent if c1 < x <= c0]
                nxt = [x for x in tgt if x < c1]
                if dn and nxt:
                    out.append(sig(b, j, -1, v * 1.0005, "J0802_VWAP_PIVOT_SHORT", target_px=float(nxt[-1])))
    return sorted_out(out)


def j08_02_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J08-03 / J08-04 Lemonn: volume burst, the 09:15 candle out-trades the 3 sessions before; its high / low broken ═══

def _d_vburst(m, B, cache):
    """Per session d: True when its 09:15 5-minute candle's volume is larger than every 5-minute candle's volume of
    the 3 sessions before (known at 09:20)."""
    key = ("_d_vburst",)
    if key not in cache:
        b = B[5]
        vol = L.bar_vol(m, b, cache)
        dmax = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            js = L.days(b, d)
            if js:
                dmax[d] = float(np.max(vol[js[0]:js[-1] + 1]))
        q = np.zeros(m.n_days, bool)
        for d in range(3, m.n_days):
            w = dmax[d - 3:d]                          # the 3 sessions before only
            js = L.days(b, d)
            if js and int(b.ist0[js[0]]) == L.NSE_OPEN and np.all(np.isfinite(w)) and np.all(w > 0):
                q[d] = bool(vol[js[0]] > np.max(w))
        cache[key] = q
    return cache[key]


def _d_vr_ok(r):
    """A volume burst in the morning snapshot: the 09:15 candle's volume over the largest 5-minute candle volume of
    the 3 sessions before (vr0920, known at 09:20) above 1."""
    return r["vr0920"] > 1


def _d_burst(m, B, p, cache, tag):
    """The two-a-day pick (13:53-14:16): only the 2 stocks of the day with the largest vr0920 among the bursts may
    trade (ranked by the volume ratio, the first-named criterion); the stock's own burst test stays."""
    b = B[5]
    q = _d_vburst(m, B, cache)
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(3, m.n_days):
        if not q[d] or not L.full_day(m, d):
            continue
        day = cx.get(str(m.date[d]))
        if not day or m.name not in L.ranked(day, "vr0920", 2, top=True, cond=_d_vr_ok):
            continue                                   # vr0920 is known at 09:20, when the orders start
        js = L.days(b, d)
        j0 = js[0]                                     # the 09:15 candle, known at 09:20
        k_exp = _d_last_fill(b, js, L.LAST_ENTRY)
        if k_exp is None or k_exp <= int(b.i1[j0]):
            continue
        hi, lo = float(b.h[j0]), float(b.l[j0])
        if not hi > lo:
            continue
        g = (tag, int(d))
        out.append(sig(b, j0, 1, lo, tag + "_LONG", entry_stop=hi * 1.0005, expire_k=k_exp, info={"group": g}))
        out.append(sig(b, j0, -1, hi, tag + "_SHORT", entry_stop=lo * 0.9995, expire_k=k_exp, info={"group": g}))
    return sorted_out(out)


def j08_03(m, B, p, cache):
    return _d_burst(m, B, p, cache, "J0803_VOLUME_BURST")


def j08_03_x(m, B, p, cache):
    return XExits(target_r=None)


def j08_04(m, B, p, cache):
    return _d_burst(m, B, p, cache, "J0804_VOLUME_BURST_2R")


def j08_04_x(m, B, p, cache):
    return XExits(target_r=2.0, be_at_r=1.0)


# ═══ J08-05 Lemonn: long-only 45-minute opening range breakout on the index, 1% stop, carried until two red candles ═══

def _d_orb45(m, cache):
    """A causal replay of the book's own position (one at a time, long only): (45-minute bars, entry candles with their
    stops, exit flags per candle). Every step reads only candles and rows up to its own, so cutting the data never
    changes an earlier step; the flags matter only while the book holds the position the replay holds."""
    key = ("_d_orb45",)
    if key in cache:
        return cache[key]
    b = L.sbars(m, 45, cache)
    xl = np.zeros(len(b.c), bool)
    red = np.asarray(b.c, float) < np.asarray(b.o, float)
    bid_l = np.asarray(m.l, float) - np.asarray(m.half, float)   # a long's stop is hit at the bid, as the engine tests it
    ent = []
    pos, stop, k_in, d_in = False, 0.0, -1, -1
    pj, pd_ = -1, -1                                   # the previous candle and its session
    carry = False                                      # an exit flag on the last candle closes at the next session's open
    for d in range(m.n_days):
        js = L.days(b, d)
        if not js:
            continue
        ok = L.full_day(m, d) and len(js) > 1 and int(b.ist0[js[0]]) == L.NSE_OPEN
        orh = float(b.h[js[0]])
        done = carry                                   # a trade was entered or closed this session (05:43-05:51)
        carry = False
        for t, j in enumerate(js):
            if pos:
                a, z = max(int(b.i0[j]), k_in), int(b.i1[j])
                if z >= a and float(np.min(bid_l[a:z + 1])) <= stop:
                    pos, done = False, True            # the 1% stop
                elif d > d_in and pj >= 0 and pd_ > d_in and red[j] and red[pj]:
                    xl[j] = True                       # two red candles after the entry's session: out at the next open
                    pos, done = False, True
            if (not pos and not done and ok and t >= 1 and int(b.ist0[j]) + 45 <= L.LAST_ENTRY
                    and float(b.c[j]) > orh):
                stop = float(b.c[j]) * 0.99
                ent.append((j, stop))
                pos, k_in, d_in, done = True, int(b.i1[j]) + 1, d, True
            pj, pd_ = j, d
        carry = bool(xl[js[-1]])                       # that exit happens at the next session's open: no entry then
    cache[key] = (b, ent, xl)
    return cache[key]


def j08_05(m, B, p, cache):
    b, ent, _ = _d_orb45(m, cache)
    return sorted_out([sig(b, j, 1, st, "J0805_ORB45_LONG") for j, st in ent])


def j08_05_x(m, B, p, cache):
    b, _, xl = _d_orb45(m, cache)
    return XExits(target_r=None, xbars=b, xlong=xl)


# ═══ J09-01 A&A Trading Blog: R1 / S1 broken on a 5-minute close with NIFTY's side, small wick, volume, 1.5R ═══

def j09_01(m, B, p, cache):
    b = B[5]
    vol = L.bar_vol(m, b, cache)
    nx = (p.get("ctx") or {}).get("sj_nifty") or {}
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        pd = L.prev_hlc(m, d)
        if not pd:
            continue
        f = L.floor_pivots(float(pd[0]), float(pd[1]), float(pd[2]))
        r1, s1 = float(f["R1"]), float(f["S1"])
        js = L.days(b, d)
        a, z = js[0], js[-1] + 1
        o, h, lo, c = (np.asarray(x[a:z], float) for x in (b.o, b.h, b.l, b.c))
        c_prev = np.r_[o[0], c[:-1]]                   # the 09:15 candle compares its own open
        t_end = np.asarray(b.ist0[a:z], np.int64) + 5
        v, v_prev = vol[a:z], vol[a - 1:z - 1] if a >= 1 else np.r_[np.nan, vol[a:z - 1]]
        up = (np.minimum(o, c_prev) <= r1) & (c > r1) & (c > o) & (h - c <= c - o)
        dn = (np.maximum(o, c_prev) >= s1) & (c < s1) & (c < o) & (c - lo <= o - c)
        cand = (up | dn) & (v > v_prev) & (t_end <= T(13, 30))
        if not cand.any():
            continue
        k_cut = _d_last_fill(b, js, T(13, 30))
        dt = str(m.date[d])
        for i in np.flatnonzero(cand):
            j = a + int(i)
            k_exp = min(L.expire(b, j, 2, js), k_cut)
            if k_exp <= int(b.i1[j]):
                continue
            nf = L.nifty_at(nx, dt, int(t_end[i]))
            if nf is None or not (nf[2] > 0):
                continue
            if up[i] and nf[0] > nf[2]:
                out.append(sig(b, j, 1, float(lo[i]), "J0901_R1_BREAKOUT", entry_stop=float(h[i]), expire_k=k_exp))
            elif dn[i] and nf[0] < nf[2]:
                out.append(sig(b, j, -1, float(h[i]), "J0901_S1_BREAKDOWN", entry_stop=float(lo[i]), expire_k=k_exp))
    return sorted_out(out)


def j09_01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ J09-02 A&A Trading Blog: the 09:15 candle closes above the previous day's high, its high broken on candle 2 or 3, 1:1 ═══

def _d_prev_week_vol(m, cache):
    """Per session d: the total volume of the sessions of the calendar week (Monday to Friday) before d's week, NaN
    when none is in the data (known at d's open)."""
    key = ("_d_pwv",)
    if key not in cache:
        v = L.daily(m, cache)[4]
        wk = np.array([(int(np.datetime64(str(x)[:10], "D").astype(np.int64)) + 3) // 7 for x in m.date])
        out = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            prev = np.flatnonzero(wk[:d] == wk[d] - 1)
            if len(prev):
                out[d] = float(np.nansum(v[prev]))
        cache[key] = out
    return cache[key]


def j09_02(m, B, p, cache):
    b = B[5]
    pwv = _d_prev_week_vol(m, cache)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d) or not pwv[d] > 2_000_000:
            continue
        pd = L.prev_hlc(m, d)
        if not pd:
            continue
        js = L.days(b, d)
        j0 = js[0]
        if len(js) < 2 or not (85 < float(b.o[j0]) < 1000) or not float(b.c[j0]) > float(pd[0]):
            continue
        k_exp = L.expire(b, j0, 2, js)                 # the 2nd and 3rd candles (09:20-09:30)
        if k_exp <= int(b.i1[j0]):
            continue
        out.append(sig(b, j0, 1, float(b.l[j0]) - 0.10, "J0902_FIRST_CANDLE_ABOVE_PDH",
                       entry_stop=float(b.h[j0]) + 0.10, expire_k=k_exp))
    return sorted_out(out)


def j09_02_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J09-04 A&A Trading Blog: Heikin Ashi doji, then a no-wick candle on the EMA 50's side; out on the opposite doji ═══

def _d_ha15(m, B, cache):
    """Heikin Ashi of the 15-minute candles: (bars, HA high, HA low, EMA 50 of the HA close, green doji, red doji,
    bullish no-lower-wick candle, bearish no-upper-wick candle), each known at its candle's end."""
    key = ("_d_ha15",)
    if key not in cache:
        b = B[15]
        ho, hc = YI.heikin_ashi(b)
        ho, hc = np.asarray(ho, float), np.asarray(hc, float)
        hh = np.maximum(np.asarray(b.h, float), np.maximum(ho, hc))
        hl = np.minimum(np.asarray(b.l, float), np.minimum(ho, hc))
        e50 = ema(hc, 50)
        span, bod = hh - hl, np.abs(hc - ho)
        doji = (span > 0) & (bod <= 0.25 * span) & (hh > np.maximum(ho, hc)) & (hl < np.minimum(ho, hc))
        cache[key] = (b, hh, hl, e50, doji & (hc > ho), doji & (hc < ho), (hc > ho) & (ho <= hl), (hc < ho) & (ho >= hh))
    return cache[key]


def j09_04(m, B, p, cache):
    b, hh, hl, e50, gdoji, rdoji, bull, bear = _d_ha15(m, B, cache)
    n = len(hh)
    if n < 2:
        return []
    lng = np.zeros(n, bool)
    sht = np.zeros(n, bool)
    lng[1:] = bull[1:] & gdoji[:-1] & (hl[1:] > e50[1:])
    sht[1:] = bear[1:] & rdoji[:-1] & (hh[1:] < e50[1:])
    out = []
    for j in np.flatnonzero(lng | sht):
        j = int(j)
        d = int(b.day[j])
        if d < 1 or int(b.day[j - 1]) != d or not L.full_day(m, d):
            continue                                   # the doji and the signal candle in one session
        t0 = int(b.ist0[j])
        if t0 < T(9, 30) or t0 + 15 > L.LAST_ENTRY:
            continue
        if lng[j]:
            out.append(sig(b, j, 1, float(hl[j]) * 0.9995, "J0904_HA_DOJI_BULL"))
        else:
            out.append(sig(b, j, -1, float(hh[j]) * 1.0005, "J0904_HA_DOJI_BEAR"))
    return sorted_out(out)


def j09_04_x(m, B, p, cache):
    b, hh, hl, e50, gdoji, rdoji, bull, bear = _d_ha15(m, B, cache)
    return XExits(target_r=None, xbars=b, xlong=rdoji, xshort=gdoji)


# ═══ J10-03 Stock Investment Academy - Amar Bhatia: daily 5 EMA alert candle, RSI near 30, lower rejection, 1:1 ═══
def j10_03(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    e5 = ema(b.c, 5)
    r14 = rsi(b.c, 14)
    out = []
    for j in range(20, n):
        hi, lo = float(b.h[j]), float(b.l[j])
        if not (np.isfinite(e5[j]) and np.isfinite(r14[j]) and hi > lo):
            continue
        if hi >= e5[j] or r14[j] > 40:                      # alert candle: the whole candle below the EMA 5; RSI near 30
            continue
        lower = min(b.o[j], b.c[j]) - lo
        upper = hi - max(b.o[j], b.c[j])
        if lower <= upper:                                  # a lower rejection: the lower wick longer than the upper
            continue
        out.append(sig(b, j, 1, lo, "J10_03_EMA5_ALERT_RSI_LOWREJ_LONG", entry_stop=hi,
                       expire_k=int(b.i1[min(j + 1, n - 1)])))
    return sorted_out(out)


def j10_03_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J10-04 Stock Investment Academy - Amar Bhatia: first 15-minute candle broken by the next candle, 1:1 ═══
def j10_04(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, 15)                    # the 09:15-09:30 candle, complete at 09:30
        if orr is None:
            continue
        hi, lo, last = orr
        if not hi > lo:
            continue
        js = L.days(b, d)
        k = L.expire(b, last, 1, js)                       # valid during the next 15-minute candle only (09:30-09:45)
        out.append(sig(b, last, 1, lo, "J10_04_FIRST15_BREAK_LONG", entry_stop=hi, expire_k=k))
        out.append(sig(b, last, -1, hi, "J10_04_FIRST15_BREAK_SHORT", entry_stop=lo, expire_k=k))
    return sorted_out(out)


def j10_04_x(m, B, p, cache):
    return XExits(target_r=1.0)


def _e_inside(b, j) -> bool:
    """Candle j lies wholly within candle j - 1's high and low (the baby inside the mother), both with a range."""
    mh, ml = b.h[j - 1], b.l[j - 1]
    return bool(mh > ml and b.h[j] > b.l[j] and b.h[j] <= mh and b.l[j] >= ml)


# ═══ J10-05 Stock Investment Academy - Amar Bhatia: 15-minute inside bar on the 09:30 top gainers / losers, 1:1 ═══
def j10_05(m, B, p, cache):
    b = B[15]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        day = cx.get(str(m.date[d]))
        if not day:
            continue
        if (m.name not in L.ranked(day, "chg0930", 10, top=True, cond=lambda r: r["chg0930"] > 0)
                and m.name not in L.ranked(day, "chg0930", 10, top=False, cond=lambda r: r["chg0930"] < 0)):
            continue                                        # chg0930 is known at 09:30; the first baby closes at 09:45
        js = L.days(b, d)
        for i in range(1, len(js)):
            j = js[i]
            end = int(b.ist0[j]) + 15                       # the baby is known at its close
            if end < T(9, 45):
                continue
            if end > T(14, 30):                             # the third candle must end by 14:45
                break
            if not _e_inside(b, j):
                continue
            k = L.expire(b, j, 1, js)                       # valid during the next 15-minute candle only
            out.append(sig(b, j, 1, float(b.l[j - 1]), "J10_05_INSIDE15_LONG", entry_stop=float(b.h[j]), expire_k=k))
            out.append(sig(b, j, -1, float(b.h[j - 1]), "J10_05_INSIDE15_SHORT", entry_stop=float(b.l[j]), expire_k=k))
    return sorted_out(out)


def j10_05_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ J10-06 Stock Investment Academy - Amar Bhatia: daily inside bar, the baby's high broken next day, 1:1 (long) ═══
def j10_06(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    out = []
    for j in range(1, n):
        if not _e_inside(b, j):
            continue
        out.append(sig(b, j, 1, float(b.l[j - 1]), "J10_06_INSIDE_DAY_LONG", entry_stop=float(b.h[j]),
                       expire_k=int(b.i1[min(j + 1, n - 1)])))
    return sorted_out(out)


def j10_06_x(m, B, p, cache):
    return XExits(target_r=1.0)


def _e_cnc_x(m, B, p, cache):
    """Streak CNC exits: the stop and the target are fractions of the fill (each signal's info); no time exit."""
    return XExits(target_r=None)


# ═══ J11-05 Streak: Episode 6 ORB (CNC): a 5-minute close crossing above the first 15 minutes' high, 5% stop, 10% target ═══
def j11_05(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        if not L.full_day(m, d):
            continue
        orr = L.opening_range(b, d, 15)                    # 09:15-09:30 high, complete at 09:30
        if orr is None:
            continue
        hi, _, last = orr
        for j in L.days(b, d):
            if j <= last:
                continue
            if int(b.ist0[j]) >= T(15, 25):                # the last candle's fill would fall on the next day
                break
            if b.c[j] > hi and b.c[j - 1] <= hi:
                out.append(sig(b, j, 1, float(b.c[j]) * 0.95, "J11_05_ORB15_CROSS_CNC_LONG",
                               info={"stop_frac": 0.05, "target_frac": 0.10}))
    return sorted_out(out)


# ═══ J11-06 Streak: Episode 7 previous day high breakout (CNC): a 15-minute close crossing above it, 4% stop, 8% target ═══
def j11_06(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        ph = L.prev_hlc(m, d)
        if ph is None:
            continue
        pdh = float(ph[0])
        js = L.days(b, d)
        for j in js:
            if int(b.ist0[j]) >= T(15, 15):                # the last candle's fill would fall on the next day
                break
            if b.c[j] > pdh and (j == js[0] or b.c[j - 1] <= pdh):   # yesterday's last close is never above its high
                out.append(sig(b, j, 1, float(b.c[j]) * 0.96, "J11_06_PDH_CROSS_CNC_LONG",
                               info={"stop_frac": 0.04, "target_frac": 0.08}))
    return sorted_out(out)


# ═══ J11-07 Streak: Episode 14 price and volume breakout (CNC, daily): close crossing above the EMA 200 on a 10-day volume high ═══
def j11_07(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    e200 = ema(b.c, 200)
    val = getattr(m, "value", None)                         # NSED rows carry the day's traded value (their vol is a placeholder)
    if val is None:
        return []
    val = np.asarray(val, float)[np.asarray(b.i0, int)]
    with np.errstate(divide="ignore", invalid="ignore"):
        vol = val / ((b.h + b.l + b.c) / 3.0)               # shares traded, estimated as the value over the typical price
    out = []
    for j in range(201, n):
        if not (np.isfinite(e200[j]) and np.isfinite(e200[j - 1])):
            continue
        if not (b.c[j] > e200[j] and b.c[j - 1] <= e200[j - 1]):
            continue
        prior = vol[j - 10:j]                               # Period Max (10) of volume, offset -1: the 10 days before
        if not (np.all(np.isfinite(prior)) and np.isfinite(vol[j]) and vol[j] > np.max(prior)):
            continue
        out.append(sig(b, j, 1, float(b.c[j]) * 0.95, "J11_07_EMA200_VOL10_CNC_LONG",
                       info={"stop_frac": 0.05, "target_frac": 0.15}))
    return sorted_out(out)


# ═══ J12-03 Definedge: first 15-minute range break, third 5-minute candle beyond the second, VWAP + EMA (89) side ═══
def _g_ok_hour(end: int) -> bool:
    """J12-03 entry hours: the signal candle ends by 11:00, or between 13:00 and 14:45."""
    return end <= T(11, 0) or T(13, 0) <= end <= T(14, 45)


def j12_03(m, B, p, cache):
    b = B[5]
    tf = int(b.tf)
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    vw = L.vwap(m, b, cache)
    e89 = ctx(m, B, 5, cache).ema(89)
    out = []
    for d in range(1, m.n_days):
        if not L.full_day(m, d):
            continue
        day = cx.get(str(m.date[d]))
        if not day or m.name not in L.ranked(day, "value_prev", 25):    # known at the open (previous session)
            continue
        orr = L.opening_range(b, d, 15)                                   # 09:15-09:30, complete at 09:30
        if orr is None:
            continue
        hi, lo, last = orr
        js = L.days(b, d)
        for k in js:
            if k <= last or k + 2 > js[-1]:
                continue
            j = k + 2                                                     # the third candle (k = the break candle)
            if not _g_ok_hour(int(b.ist0[j]) + tf):
                continue
            c = b.c[j]
            if b.c[k] < lo <= b.c[k - 1]:                                 # a close below the range low after one inside
                if c < b.l[k + 1] and c < vw[j] and c < e89[j]:
                    st = float(max(hi, np.max(b.h[js[0]:j + 1])))       # above the day's high so far (06:37)
                    out.append(sig(b, j, -1, st, "J12_03_ORB15_SHORT"))
            elif b.c[k] > hi >= b.c[k - 1]:                               # a close above the range high after one inside
                if c > b.h[k + 1] and c > vw[j] and c > e89[j]:
                    out.append(sig(b, j, 1, lo, "J12_03_ORB15_LONG"))
    return sorted_out(out)


def j12_03_x(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    e89 = ctx(m, B, 5, cache).ema(89)
    with np.errstate(invalid="ignore"):
        xl = (b.c < vw) & (b.c < e89)                                     # a long is out below both
        xs = (b.c > vw) & (b.c > e89)                                     # a short is out above both
    return XExits(target_r=None, xbars=b, xlong=xl, xshort=xs)


# ═══ J16-04 Vivek Bajaj: morning top gainer (loser), first 15-minute high (low) broken on a 5-minute close before 12:00 ═══

def _h_movers(day):
    """(the 5 largest gainers, the 5 largest losers) of the pool at 09:30 by the change from the previous close;
    a gainer must be up, a loser down (chg0930 is known at 09:30)."""
    up = L.ranked(day, "chg0930", 5, top=True, cond=lambda r: r["chg0930"] > 0)
    dn = L.ranked(day, "chg0930", 5, top=False, cond=lambda r: r["chg0930"] < 0)
    return up, dn


def j16_04(m, B, p, cache):
    b = B[5]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        day = cx.get(str(m.date[d]))
        if not day or not L.full_day(m, d):
            continue
        up, dn = _h_movers(day)
        side = 1 if m.name in up else (-1 if m.name in dn else 0)
        if side == 0:
            continue
        orr = L.opening_range(b, d, 15)                     # 09:15-09:30 high / low, complete at 09:30
        if orr is None:
            continue
        hi, lo, last = orr
        for j in L.days(b, d):
            if j <= last:
                continue
            if int(b.ist0[j]) + 5 > T(12, 0):                # the signal candle must end by 12:00
                break
            if side > 0 and b.c[j] > hi:
                st = float(min(b.l[j], b.l[j - 1]))
                if st < b.c[j]:
                    out.append(sig(b, j, 1, st, "J1604_TOP_GAINER_15M_HIGH_BREAK"))
                break
            if side < 0 and b.c[j] < lo:
                st = float(max(b.h[j], b.h[j - 1]))
                if st > b.c[j]:
                    out.append(sig(b, j, -1, st, "J1604_TOP_LOSER_15M_LOW_BREAK"))
                break
    return sorted_out(out)


def j16_04_x(m, B, p, cache):
    return XExits(target_r=2.0, trail=("dist_r", 1.0, 0.5))


# ═══ J17-01 / J17-02 Face2Face (Chetan Panchamiya): ACRR - action, confirmation, retest, reconfirmation on 5 minutes ═══
# Entry rules from part 1 (dqDKZtWVO7w); trade management from part 1's worked trade (17:17-17:35) and part 2
# (a7W7_uix46U, its card's J17-03 section); review decisions of 13 Dec applied (trail, 1.75R / 4.75R, the retest window).

def _acrr_raw(m, B, cache):
    """ACRR's signals as (signal candle, side, stop), one setup a day, both sides (cached). Action: the 09:15 candle's body
    is at least 60% of its range and at least twice the 5-minute ATR (14) of the candle before it (the previous session's
    last); green = buying, red = selling; the line is its close. Confirmation: the next three candles (09:20, 09:25, 09:30)
    all close beyond the line on the action's side. Retest: the first later candle that trades back to the line (low at or
    below it for a long, high at or above it for a short). Reconfirmation: a close back beyond the line by the retest
    candle or one of the next three (at most three closes inside the level; a fourth voids the day's setup). The signal is
    that close (a market order at the next open); the stop 0.05% beyond the extreme of the candles from the retest to the
    signal; signal candles end by 14:45."""
    key = ("j17_acrr",)
    if key in cache:
        return cache[key]
    b = B[5]
    a = ctx(m, B, 5, cache).atr(14)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 6 or int(b.ist0[js[0]]) != T(9, 15):
            continue
        j0 = js[0]
        if j0 < 1 or not np.isfinite(a[j0 - 1]) or not a[j0 - 1] > 0:
            continue
        r, bd = rng(b, j0), body(b, j0)
        if not (r > 0 and bd >= 0.6 * r and bd >= 2.0 * a[j0 - 1]):
            continue
        side = 1 if green(b, j0) else (-1 if red(b, j0) else 0)
        if side == 0:
            continue
        line = float(b.c[j0])
        conf = js[1:4]
        if any(side * (b.c[j] - line) <= 0 for j in conf):
            continue
        rest = js[4:]
        rt = None
        for i, j in enumerate(rest):
            if int(b.ist0[j]) + int(b.tf) > L.LAST_ENTRY:
                break
            if (b.l[j] <= line) if side > 0 else (b.h[j] >= line):
                rt = i
                break
        if rt is None:
            continue
        for i in range(rt, min(rt + 4, len(rest))):
            j = rest[i]
            if int(b.ist0[j]) + int(b.tf) > L.LAST_ENTRY:
                break
            if side * (b.c[j] - line) > 0:
                seg = rest[rt:i + 1]
                if side > 0:
                    st = float(min(b.l[k] for k in seg)) * (1 - 0.0005)
                else:
                    st = float(max(b.h[k] for k in seg)) * (1 + 0.0005)
                out.append((int(j), side, st))
                break
    cache[key] = out
    return out


def _acrr_sigs(m, B, cache, tag):
    b = B[5]
    return sorted_out([sig(b, j, s, st, tag + ("_LONG" if s > 0 else "_SHORT")) for j, s, st in _acrr_raw(m, B, cache)])


def _acrr_cost_levels(b, raw):
    """Part 2's 'after half an hour in profit, out at cost' and the trail of both parts: per signal (candle j, side) the
    entry is the next candle's open; at the first candle t0 whose close and the five closes before it (all from the entry
    candle on) are beyond that price, the stop moves to it; at every later candle t of the day the stop trails at the
    last half hour's extreme - max(entry, the lowest low of candles t-5..t) for a long, min(entry, the highest high of
    t-5..t) for a short (part 1 17:35). A 'level' trail on the 5-minute candles (NaN elsewhere); the engine applies a
    level only when it tightens the stop, from the next row. Each level uses only candles up to its own."""
    lv, sv = np.full(len(b.c), np.nan), np.full(len(b.c), np.nan)
    for j, s, _ in raw:
        e = j + 1
        if e >= len(b.c) or b.day[e] != b.day[j]:
            continue
        px = float(b.o[e])
        out = lv if s > 0 else sv
        run, t, t0 = 0, e, None
        while t < len(b.c) and b.day[t] == b.day[j]:
            if t0 is None:
                run = run + 1 if s * (b.c[t] - px) > 0 else 0
                if run >= 6:
                    t0 = t
                    out[t] = px
            elif s > 0:
                out[t] = max(px, float(np.min(b.l[t - 5:t + 1])))
            else:
                out[t] = min(px, float(np.max(b.h[t - 5:t + 1])))
            t += 1
    return lv, sv


def _acrr_x(m, B, p, cache):
    """Part 1's worked trade (entry 1206, stop 1202: the stop to cost at 1213-14, half booked at 1225-1230) in R: the stop
    to the entry at 1.75R or after part 2's half hour in profit, whichever comes first; half booked at 4.75R, the stop
    then at the entry; from the half-hour cost move on the stop trails at the last half hour's low (high); no target;
    out at 15:10 at the latest."""
    b = B[5]
    lv, sv = _acrr_cost_levels(b, _acrr_raw(m, B, cache))
    return XExits(target_r=None, be_at_r=1.75, partial_at_r=4.75, partial_be=True, trail=("level", b, lv, sv))


def j17_01(m, B, p, cache):
    return _acrr_sigs(m, B, cache, "J1701_ACRR_BANKNIFTY")


def j17_01_x(m, B, p, cache):
    return _acrr_x(m, B, p, cache)


def j17_02(m, B, p, cache):
    return _acrr_sigs(m, B, cache, "J1702_ACRR_STOCK")


def j17_02_x(m, B, p, cache):
    return _acrr_x(m, B, p, cache)


# ═══ J17-04 Face2Face (Chetan Panchamiya): a stored top gainer (loser) back among the gainers (losers) after a rest day, ═══
# ═══ volatile top-100 stocks only; the first 10 minutes' high (low) broken, stop at the intraday low (high)          ═══
# Review decisions of 13 Dec applied: never on yesterday's list; the stop at the day's low (high) when the order fills;
# at most two buys and two sells a day (the strongest at 09:25); NSE's NIFTY Next 50 list has no local copy (stand-in kept).

_FF_LISTS: dict = {}                    # one entry: the last sj_morning context and its lists (the context is held)


def _ff_lists(cx):
    """The pool-wide lists of J17-04, once per sj_morning context, each from data known at its time:
    groups[date] = (the NIFTY 50 names that day, the Next-50 stand-in: the 50 other pool stocks with the largest mean
    traded value over the 10 sessions before - value_prev of the date and of the 9 dates before it);
    full[date] = (gainers, losers) of the whole session: the 10 largest rises (falls) from the previous close within each
    group, known at the next session's 09:15 (its prev_close is this session's close);
    early[date] = (gainers, losers) at 09:25: the 10 largest rises (falls) of chg0925 within each group;
    cand[date] = (buys, sells): the stocks on the early list of their side that were on the same side's full list two or
    three sessions before, are NOT on it for the session just before (a rest day), and whose daily volatility - the
    standard deviation of the 20 log returns of their 21 prev_close values on this date and the 20 dates before it (the
    closes of sessions D-21 .. D-1), in per cent - is above 2.22; at most two a side, the two largest moves at 09:25
    (|chg0925|, ties by name). Every field is known at 09:25.
    Returns (dates, {date: index}, cand)."""
    hit = _FF_LISTS.get(id(cx))
    if hit is not None and hit[0] is cx:
        return hit[1]
    dates = sorted(cx)
    groups, full, early, cand = {}, {}, {}, {}
    none = (frozenset(), frozenset())

    def _top(rows, up):
        rows = sorted(rows, key=lambda x: ((-x[0]) if up else x[0], x[1]))[:10]
        return {n for v, n in rows if (v > 0 if up else v < 0)}

    def _vol(nm, i):
        if i < 20:
            return float("nan")
        xs = [cx[w][nm]["prev_close"] if nm in cx[w] else np.nan for w in dates[i - 20:i + 1]]
        x = np.asarray(xs, float)
        if not np.all(np.isfinite(x)) or not np.all(x > 0):
            return float("nan")
        return float(np.std(np.diff(np.log(x)), ddof=1) * 100.0)

    for i, dt in enumerate(dates):
        day = cx[dt]
        win = dates[max(0, i - 9):i + 1]
        val = {}
        for nm in day:
            if nm in L.NIFTY50:
                continue
            xs = [cx[w][nm].get("value_prev", np.nan) for w in win if nm in cx[w]]
            xs = [x for x in xs if np.isfinite(x)]
            if xs:
                val[nm] = float(np.mean(xs))
        nxt = frozenset(sorted(val, key=lambda n: (-val[n], n))[:50])
        n50 = frozenset(n for n in day if n in L.NIFTY50)
        groups[dt] = (n50, nxt)
        eg, el = set(), set()
        for grp in (n50, nxt):
            rows = [(float(day[n]["chg0925"]), n) for n in grp if np.isfinite(day[n].get("chg0925", np.nan))]
            eg |= _top(rows, True)
            el |= _top(rows, False)
        early[dt] = (frozenset(eg), frozenset(el))
        if i >= 1:                                          # the previous session's full-day lists
            pdt = dates[i - 1]
            prev = cx[pdt]
            fg, fl = set(), set()
            for grp in groups[pdt]:
                rows = []
                for n in grp:
                    if n in day and n in prev:
                        c0, c1 = float(prev[n]["prev_close"]), float(day[n]["prev_close"])
                        if c0 > 0 and np.isfinite(c1):
                            rows.append((c1 / c0 - 1, n))
                fg |= _top(rows, True)
                fl |= _top(rows, False)
            full[pdt] = (frozenset(fg), frozenset(fl))
        if i >= 3:                                          # the day's candidates, at most two a side
            f1, f2, f3 = full.get(dates[i - 1], none), full.get(dates[i - 2], none), full.get(dates[i - 3], none)
            sides = []
            for sd, pool in ((0, eg), (1, el)):
                ok = [n for n in pool if n not in f1[sd] and (n in f2[sd] or n in f3[sd]) and _vol(n, i) > 2.22]
                ok.sort(key=lambda n: (-abs(float(day[n]["chg0925"])), n))
                sides.append(frozenset(ok[:2]))
            cand[dt] = (sides[0], sides[1])
    res = (dates, {dt: i for i, dt in enumerate(dates)}, cand)
    _FF_LISTS.clear()
    _FF_LISTS[id(cx)] = (cx, res)
    return res


def j17_04(m, B, p, cache):
    """On session D, a stock among the day's candidates (_ff_lists: on its group's 10 top gainers at 09:25 and on its
    group's 10 top gainers of the whole session two or three sessions before, not on that list for the session just
    before, daily volatility above 2.22%, one of the two strongest such buys of the pool): after every completed candle
    from the 09:20 one, a stop-buy Rs 0.05 above the 09:15-09:25 high valid for the next candle, with the stop at the day's
    low so far (the intraday low when it fills); the last order is for the candle ending 14:45. Top losers the same way
    with a stop-sell Rs 0.05 below the 09:15-09:25 low, stop at the day's high so far. One trade a day (Limits(1))."""
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    if not cx:
        return []
    dates, pos, cand = _ff_lists(cx)
    b = B[5]
    out = []
    for d in range(1, m.n_days):
        dt = str(m.date[d])
        if dt not in cand or not L.full_day(m, d):
            continue
        buys, sells = cand[dt]
        side = 1 if m.name in buys else (-1 if m.name in sells else 0)
        if side == 0:
            continue
        js = L.days(b, d)
        if len(js) < 3 or int(b.ist0[js[0]]) != T(9, 15) or int(b.ist0[js[1]]) != T(9, 20):
            continue
        hi, lo = float(max(b.h[js[0]], b.h[js[1]])), float(min(b.l[js[0]], b.l[js[1]]))
        if not hi > lo:
            continue
        for q in range(1, len(js) - 1):
            j = js[q]
            if int(b.ist0[j + 1]) + int(b.tf) > L.LAST_ENTRY:
                break
            if side > 0:
                out.append(sig(b, j, 1, float(np.min(b.l[js[0]:j + 1])), "J1704_STORED_GAINER_10M_HIGH",
                               entry_stop=hi + 0.05, expire_k=int(b.i1[j + 1])))
            else:
                out.append(sig(b, j, -1, float(np.max(b.h[js[0]:j + 1])), "J1704_STORED_LOSER_10M_LOW",
                               entry_stop=lo - 0.05, expire_k=int(b.i1[j + 1])))
    return sorted_out(out)


def j17_04_x(m, B, p, cache):
    """The stop to the entry once the trade is 1R in favour; no target: held to 15:10."""
    return XExits(target_r=None, be_at_r=1.0)


def _i_pivot_lows(lo, w: int = 3):
    """True at k when lo[k] is below the lows of the w candles on each side (known w candles after k)."""
    n = len(lo)
    piv = np.zeros(n, bool)
    if n > 2 * w:
        core = lo[w:n - w]
        ok = np.ones(n - 2 * w, bool)
        for s in range(1, w + 1):
            ok &= (core < lo[w - s:n - w - s]) & (core < lo[w + s:n - w + s])
        piv[w:n - w] = ok
    return piv


# ═══ J20-01 Siddharth Bhanushali: Blast - a rising 44 SMA and a double bottom, buy above the bullish candle (daily) ═══
def j20_01(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    lo = np.asarray(b.l, float)
    hi = np.asarray(b.h, float)
    s44 = sma(np.asarray(b.c, float), 44)
    liq = getattr(m, "liquid", np.ones(n, bool))
    piv = _i_pivot_lows(lo, 3)
    out = []
    last = -10
    for j in range(50, n):
        if j - last <= 3:                                    # the previous signal's stop-buy is still pending
            continue
        if not (liq[j] and green(b, j) and np.isfinite(s44[j]) and np.isfinite(s44[j - 5]) and s44[j] > s44[j - 5]):
            continue
        l2 = lo[j]
        if l2 > np.min(lo[j - 4:j]) or l2 < 0.97 * s44[j]:   # the lowest low of the last 5 sessions, at most 3% below the SMA
            continue
        for k in range(j - 5, max(j - 41, 2), -1):           # the latest first bottom 5-40 sessions back that fits
            if not piv[k]:                                    # the pivot needs lo[k+1..k+3]: all before j
                continue
            b1 = lo[k]
            if not (b1 > 0 and abs(l2 / b1 - 1) <= 0.015):
                continue
            mid_lo, mid_hi = np.min(lo[k + 1:j]), np.max(hi[k + 1:j])
            if mid_lo < min(b1, l2) or mid_hi < 1.03 * b1:
                continue
            out.append(sig(b, j, 1, float(l2), "J20_01_BLAST_DOUBLE_BOTTOM_44SMA_LONG", entry_stop=float(hi[j]),
                           expire_k=int(b.i1[min(j + 3, n - 1)]), info={"first_bottom": float(b1)}))
            last = j
            break
    return sorted_out(out)


def j20_01_x(m, B, p, cache):
    return XExits(target_r=3.0, partial_at_r=2.0, partial_be=False)


# ═══ J22-01 Trading Chanakya: 10-20 swing - above the 200 SMA, the close back above the 30 SMA, 10% stop, 20% target ═══
def j22_01(m, B, p, cache):
    b = B[1]
    n = len(b.c)
    c = np.asarray(b.c, float)
    s200, s30 = sma(c, 200), sma(c, 30)
    liq = getattr(m, "liquid", np.ones(n, bool))
    out = []
    for j in range(201, n):
        if not (liq[j] and np.isfinite(s200[j]) and np.isfinite(s30[j]) and np.isfinite(s30[j - 1])):
            continue
        if c[j] > s200[j] and c[j] > s30[j] and c[j - 1] <= s30[j - 1]:
            out.append(sig(b, j, 1, float(c[j] * 0.9), "J22_01_SMA200_SMA30_CROSS_LONG",
                           info={"stop_frac": 0.10, "target_frac": 0.20}))
    return sorted_out(out)


def j22_01_x(m, B, p, cache):
    return XExits(target_r=None)


def _j_ema_ff(x, n):
    """EMA of a per-session series, gaps carried forward (NaN before its first value); index d uses sessions <= d."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    ok = np.flatnonzero(np.isfinite(x))
    if not len(ok):
        return out
    f = int(ok[0])
    y = x[f:].copy()
    for i in range(1, len(y)):
        if not np.isfinite(y[i]):
            y[i] = y[i - 1]
    out[f:] = ema(y, n)
    return out


def _j_daily_state(m, cache):
    """Per session d, from the sessions before d only: the trend (+1 the previous close above a 10-day EMA that is above
    its value five sessions earlier, -1 the mirror, 0 neither), the range of the 20 sessions before d (highest high,
    lowest low; NaN with fewer than 15 known), and the previous session's close beyond the range of the 20 sessions
    before it (+1 above, -1 below, 0)."""
    key = ("_j_daily_state",)
    if key in cache:
        return cache[key]
    _, h, l, c, _, _ = L.daily(m, cache)
    e10 = _j_ema_ff(c, 10)
    n = m.n_days
    trend = np.zeros(n, int)
    hi20 = np.full(n, np.nan)
    lo20 = np.full(n, np.nan)
    prev_bo = np.zeros(n, int)
    for d in range(1, n):
        if d >= 6 and np.isfinite(c[d - 1]) and np.isfinite(e10[d - 1]) and np.isfinite(e10[d - 6]):
            if c[d - 1] > e10[d - 1] and e10[d - 1] > e10[d - 6]:
                trend[d] = 1
            elif c[d - 1] < e10[d - 1] and e10[d - 1] < e10[d - 6]:
                trend[d] = -1
        if d >= 20:
            wh, wl = h[d - 20:d], l[d - 20:d]
            if int(np.sum(np.isfinite(wh))) >= 15:
                hi20[d], lo20[d] = float(np.nanmax(wh)), float(np.nanmin(wl))
        if np.isfinite(hi20[d - 1]) and np.isfinite(c[d - 1]):
            if c[d - 1] > hi20[d - 1]:
                prev_bo[d] = 1
            elif c[d - 1] < lo20[d - 1]:
                prev_bo[d] = -1
    cache[key] = (trend, hi20, lo20, prev_bo)
    return cache[key]


# ═══ J25-01 Stock Pro: daily trend + daily range breakout, then a 5-minute VWAP pullback; stop at the VWAP, 2R ═══
def j25_01(m, B, p, cache):
    b = B[5]
    vw = L.vwap(m, b, cache)
    vol = L.bar_vol(m, b, cache)
    trend, hi20, lo20, prev_bo = _j_daily_state(m, cache)
    out = []
    for d in range(20, m.n_days):
        side = int(trend[d])
        if side == 0 or not L.full_day(m, d) or not np.isfinite(hi20[d]):
            continue
        js = L.days(b, d)
        if not js:
            continue
        level = float(hi20[d]) if side > 0 else float(lo20[d])
        armed = int(prev_bo[d]) == side          # the previous session closed beyond its range on the trend's side
        clear = False                            # a candle has stayed clear of the VWAP since the breakout / last touch
        next_ok = js[0]
        for j in js:
            t0 = int(b.ist0[j])
            if t0 + 5 > T(14, 45):
                break
            v = float(vw[j])
            if not np.isfinite(v):
                continue
            if not armed:                        # today's breakout: a 5-minute close beyond the 20-session range
                if (b.c[j] > level) if side > 0 else (b.c[j] < level):
                    armed = True
                    clear = bool(b.l[j] > v) if side > 0 else bool(b.h[j] < v)
                continue
            if (b.l[j] > v) if side > 0 else (b.h[j] < v):
                clear = True
                continue
            if clear and t0 >= T(9, 20) and j >= next_ok:        # the first candle back at the VWAP
                bounce = (b.c[j] > v) if side > 0 else (b.c[j] < v)
                k0 = max(js[0], j - 6)
                quiet = j > k0 and float(vol[j]) <= float(np.mean(vol[k0:j]))
                if bounce and quiet:
                    if side > 0:
                        trig = float(b.h[j]) * 1.0005
                        if trig > v:
                            out.append(sig(b, j, 1, v, "J25_01_VWAP_PULLBACK_LONG", entry_stop=trig,
                                           expire_k=L.expire(b, j, 3, js)))
                    else:
                        trig = float(b.l[j]) * 0.9995
                        if trig < v:
                            out.append(sig(b, j, -1, v, "J25_01_VWAP_PULLBACK_SHORT", entry_stop=trig,
                                           expire_k=L.expire(b, j, 3, js)))
                    next_ok = j + 4
            clear = False
    return sorted_out(out)


def j25_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


RECORDS = [
    dict(sid="J01-01", name="Daily and 30-minute RSI (14) above 50 with MACD (12, 26, 9) crossed above zero, open = low within "
         "0.75% (open = high within 1% for shorts), on NIFTY's side at 09:30; stop-buy over the 30-minute high, stop 0.3% "
         "under the day's low, half at 1R, the rest's stop locked at +1R after 2R, the rest to 15:10 (shorts mirrored)",
         fn=j01_01, ex=j01_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Upsurge Club",
         video="6hnNbxDIqps", module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J01-03", name="15-minute opening range: the first 15-minute close beyond the 09:15-09:30 high or low on volume "
         "above the session's earlier 15-minute candles' mean, next open, stop a quarter beyond the range's far end, half at "
         "1R then cost, rest 2R",
         fn=j01_03, ex=j01_03_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Upsurge Club",
         video="8EML7Qs7bUk", module="intraday-stocks"),
    dict(sid="J01-04", name="5-minute opening range: the first 5-minute close beyond the 09:15-09:20 high or low on volume "
         "above the session's earlier 5-minute candles' mean, next open, stop a quarter beyond the range's far end, half at "
         "1R then cost, rest 2R",
         fn=j01_04, ex=j01_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Upsurge Club",
         video="8EML7Qs7bUk", module="intraday-stocks"),
    dict(sid="J01-05", name="30-minute opening range: the first 30-minute close beyond the 09:15-09:45 high or low on volume "
         "above the session's earlier 30-minute candles' mean, next open, stop a quarter beyond the range's far end, half at "
         "1R then cost, rest 2R",
         fn=j01_05, ex=j01_05_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Upsurge Club",
         video="8EML7Qs7bUk", module="intraday-stocks"),
    dict(sid="J01-06", name="Previous day's high or low closed through on 5 minutes (stocks from Rs 900, gap within 2%, no "
         "entry cut-off before the 15:10 flat time), next open, stop at the breakout candle's far end, half at 1R then cost, "
         "rest 3R; one re-entry after a stop",
         fn=j01_06, ex=j01_06_x, markets=("NSE5",), tfs=(5,), limits=Limits(2), chan="Upsurge Club",
         video="DGhOPZHBE4I", module="intraday-stocks"),
    dict(sid="J02-01", name="09:15 candle volume above each of its last 3 sessions' first candles, the 10 such stocks with the "
                            "largest excess over the largest of the three, the 09:15 candle's high (low) broken, stop at its "
                            "other end, 2R",
         fn=j02_01, ex=j02_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Trading with Groww",
         video="UWC0PW7vEAg", module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J02-09", name="Vibhor Varshney (Groww): daily inside bar, bought at 15:20 when the 15:15 candle closes above the "
                            "mother day's high within 5 sessions in a trending stock (above a rising 20-day EMA), stop 1% under "
                            "the mother's low, cost stop at 2R, all out at 3R (long, held overnight)",
         fn=j02_09, ex=j02_09_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Trading with Groww",
         video="AZqudV39rMw", module="premium-strategies", overnight=True),
    dict(sid="J02-10", name="Vibhor Varshney (Groww): the day's first 15-minute inside candle, the first close beyond the "
                            "mother candle traded on the stock's trend side (20-day EMA), stop at its other end, half at 2R "
                            "with the stop to cost, the rest 3R",
         fn=j02_10, ex=j02_10_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Trading with Groww",
         video="AZqudV39rMw", module="intraday-stocks"),
    dict(sid="J03-01", name="Dhan 9:45 alpha scanner: up 0.5-1.5% at 9:45 on over 10 lakh shares, above the 20-day EMA and the "
                            "daily Supertrend (10, 3); stop-buy above the 9:15-9:45 high, stop at its low, 2R (long)",
         fn=j03_01, ex=j03_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Dhan",
         video="MfGUybW4O4c", module="intraday-stocks"),
    dict(sid="J03-02", name="Dhan top gainers: up 0.8-3% at 9:30, first 30 minutes skipped, stop-buy above the first "
                            "15-minute high from 9:45, stop at its open (green) or low, half at 2R, the rest 3R (long)",
         fn=j03_02, ex=j03_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Dhan",
         video="-xytbXPKjBM", module="intraday-stocks"),
    dict(sid="J03-03", name="Dhan index ORB: NIFTY / Bank Nifty up at 9:30 after a gap-up open, first 30 minutes skipped, "
                            "stop-buy above the first 15-minute high from 9:45, stop at its open (green) or low, half at 2R, "
                            "the rest 3R (long, index points)",
         fn=j03_03, ex=j03_03_x, markets=("NIFTY", "BANKNIFTY"), tfs=(15,), limits=Limits(1), chan="Dhan",
         video="-xytbXPKjBM", module="index-intraday"),
    dict(sid="J04-06", name="NIFTY first 1-minute range: OCO stop-entries at its high / low until 09:29, stop the other end, "
         "1:1; one reverse trade after a stop (from the second minute after it, target the range from its fill) "
         "(1-minute, index points)", fn=j04_06, ex=j04_06_x, markets=("NIFTY",),
         tfs=(1,), limits=Limits(2), chan="Trader For Tomorrow", video="sF8cKpOKvtI", module="index-intraday"),
    dict(sid="J04-14", name="30-minute opening range (09:15-09:45): the first 15-minute close beyond it, next open, stop 0.05% "
         "beyond the range's other end, target 1:1 (the stop's size)", fn=j04_14, ex=j04_14_x, markets=("NSE15",), tfs=(15,),
         limits=Limits(1), chan="Trader For Tomorrow", video="eGE3wDfcaFY", module="intraday-stocks"),
    dict(sid="J04-15", name="Open high / open low after 15 minutes: the open exactly the day's high (low) at 09:30, short (buy) "
         "at 09:30, stop 0.05% beyond the open, no target, out at 15:10", fn=j04_15, ex=j04_15_x, markets=("NSE5",), tfs=(5,),
         limits=Limits(1), chan="Trader For Tomorrow", video="eGE3wDfcaFY", module="intraday-stocks"),
    dict(sid="J04-16", name="30-minute opening range, the trend-day exit: the same 15-minute close entry and stop as J04-14, "
         "no target, out at 15:10", fn=j04_16, ex=j04_16_x, markets=("NSE15",), tfs=(15,), limits=Limits(1),
         chan="Trader For Tomorrow", video="eGE3wDfcaFY", module="intraday-stocks"),
    dict(sid="J05-01", name="30-minute hammer at a 10-candle low: stop-buy at its high for 2 candles, stop its low, "
         "+2% target (long)", fn=j05_01, ex=j05_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1),
         chan="Samco Securities", video="DRVu4SIsR34", module="intraday-stocks"),
    dict(sid="J07-01", name="One-hour strength: a green 60-minute close above the previous day's high, volume at least 1 lakh, "
         "RSI (14) above 50, Supertrend (7, 3) up; next open, stop 0.05% under the candle's low, 2R (long only)",
         fn=j07_01, ex=j07_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="VB Capital",
         video="U0DqQk1_MA4", module="intraday-stocks"),
    dict(sid="J07-02", name="One-hour momentum: a green 60-minute close above the previous candle's high and the 5-candle high, "
         "+1% on the previous close, RSI (14) above 60, volume at least 3 lakh and above its 10-candle SMA, NIFTY up; "
         "next open, stop 0.05% under the low, 2R (long only)",
         fn=j07_02, ex=j07_02_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="VB Capital",
         video="ShthL8ZhrBw", module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J07-03", name="10-minute momentum: three rising closes and three rising volumes, Supertrend (10, 3) up, RSI (14) "
         "above 40; stop-buy at the signal candle's high (replaced by a newer signal), stop at its low, 2R (long only)",
         fn=j07_03, ex=j07_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="VB Capital",
         video="ZIxPzd656xs", module="intraday-stocks"),
    dict(sid="J07-04", name="9:15 candle breakout: the 09:15-09:30 candle green, above the previous day's high, the 5-day high "
         "and +1% on the previous close, its 15-minute RSI (14) above 60, volume at least 1 lakh and above the 10-candle "
         "15-minute volume SMA, NIFTY green; buy 09:30, stop 0.05% under its low, out at 15:10 (long only)",
         fn=j07_04, ex=j07_04_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="VB Capital",
         video="MjWi5GKV8bU", module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J08-01", name="Five 15-minute candles inside the first 15-minute candle: a stop order 0.05% past its high (low) from 10:45, stop past the five candles, out 15:10",
         fn=j08_01, ex=j08_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Lemonn", video="FQBo90n8OJA",
         module="intraday-stocks"),
    dict(sid="J08-02", name="VWAP + floor pivots: a 5-minute close through P / R1 / R2 / S1 / S2 on the VWAP's side, stop 0.05% past the VWAP, the next pivot level as target (the video's own 15-stock watchlist)",
         fn=j08_02, ex=j08_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(2), chan="Lemonn", video="IdfLK-sLjsA",
         module="intraday-stocks"),
    dict(sid="J08-03", name="Volume burst: the 09:15 5-minute candle's volume above every 5-minute candle of the 3 sessions before, the day's 2 largest bursts only; stop orders 0.05% past its high / low, stop at its other end, held to 15:10",
         fn=j08_03, ex=j08_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Lemonn", video="U8XwObhnJf4",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J08-04", name="Volume burst, quick exit: the same entry, stop and two-a-day pick, stop to cost at 1R, the whole at 2R",
         fn=j08_04, ex=j08_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Lemonn", video="U8XwObhnJf4",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J08-05", name="Long-only 45-minute opening range breakout (index): a close above the 09:15-10:00 high, in at the next open, stop 1% under that close, carried until two red 45-minute candles after the entry's session",
         fn=j08_05, ex=j08_05_x, markets=("NIFTY", "BANKNIFTY"), tfs=(45,), limits=Limits(1), chan="Lemonn",
         video="JCXAFGJqvLU", module="index-intraday", overnight=True),
    dict(sid="J09-01", name="R1 / S1 broken on a 5-minute close (green / red, wick no longer than the body, more volume than the candle before) on NIFTY's side of its previous close: stop order at the candle's high (low), stop at its other end, 1.5R, entries by 13:30",
         fn=j09_01, ex=j09_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="A&A Trading Blog",
         video="wvFvpjyI67M", module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J09-02", name="The 09:15 5-minute candle closes above the previous day's high (open Rs 85-1000, last week's volume over 20 lakh): stop-buy 10 paise above its high on the 2nd or 3rd candle, stop 10 paise under its low, 1:1, long only",
         fn=j09_02, ex=j09_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="A&A Trading Blog",
         video="HskBzDwRONA", module="intraday-stocks"),
    dict(sid="J09-04", name="Heikin Ashi (15-minute): a green (red) doji, then a no-wick bullish (bearish) candle fully above (below) the EMA 50 of the HA close, in at the next open, stop 0.05% past its HA low (high), out on the opposite-colour doji",
         fn=j09_04, ex=j09_04_x, markets=("NSE15",), tfs=(15,), limits=Limits(2, second_only_after_stop=False),
         chan="A&A Trading Blog", video="7896wGFL1Zo", module="intraday-stocks"),
    dict(sid="J10-03", name="Daily 5 EMA alert candle (high below the EMA 5) with RSI (14) at most 40 and a lower wick longer than "
         "the upper, stop-buy at its high next session, stop its low, 1R", fn=j10_03, ex=j10_03_x, markets=("NSED",), tfs=(1,),
         limits=Limits(1), chan="Stock Investment Academy - Amar Bhatia", video="BWscwXpyL8Q", module="premium-strategies"),
    dict(sid="J10-04", name="First 15-minute candle's high / low broken during the next 15-minute candle (stop-entries both sides), "
         "stop its other end, 1R", fn=j10_04, ex=j10_04_x, markets=("NSE15",), tfs=(15,), limits=Limits(1),
         chan="Stock Investment Academy - Amar Bhatia", video="Zu3FG3Wy1ig", module="intraday-stocks"),
    dict(sid="J10-05", name="15-minute inside bar on the 10 top gainers / 10 top losers at 09:30: the next candle breaks the baby's "
         "high (low), stop the mother's low (high), 1R", fn=j10_05, ex=j10_05_x, markets=("NSE15",), tfs=(15,), limits=Limits(1),
         chan="Stock Investment Academy - Amar Bhatia", video="uP7sKil1fPU", module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J10-06", name="Daily inside bar: stop-buy at the baby's high next session, stop the mother's low, 1R (long)",
         fn=j10_06, ex=j10_06_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Stock Investment Academy - Amar Bhatia", video="uP7sKil1fPU", module="premium-strategies"),
    dict(sid="J11-05", name="Streak ORB (CNC): 5-minute close crossing above the 09:15-09:30 high, stop 5%, target 10% from the fill, "
         "held overnight (long)", fn=j11_05, ex=_e_cnc_x, markets=("NSE5",), tfs=(5,), limits=Limits(99, False, False),
         chan="Streak", video="RnfTokmFZhE", module="intraday-stocks", overnight=True),
    dict(sid="J11-06", name="Streak previous day high breakout (CNC): 15-minute close crossing above the previous day's high, "
         "stop 4%, target 8% from the fill, held overnight (long)", fn=j11_06, ex=_e_cnc_x, markets=("NSE15",), tfs=(15,),
         limits=Limits(99, False, False), chan="Streak", video="0nxfwXH5rFA", module="intraday-stocks", overnight=True),
    dict(sid="J11-07", name="Streak price and volume breakout (CNC): daily close crossing above the EMA 200 on volume above the "
         "10-day high, stop 5%, target 15% from the fill (long)", fn=j11_07, ex=_e_cnc_x, markets=("NSED",), tfs=(1,),
         limits=Limits(1), chan="Streak", video="hPyREUH1Rh8", module="premium-strategies"),
    dict(sid="J12-03", name="First 15-minute range broken, entry when the third 5-minute candle closes beyond the second on the "
         "VWAP and EMA (89) side (25 most liquid); stop above the day's high (short) or at the range's low (long); out on a "
         "close back across both",
         fn=j12_03, ex=j12_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(2), chan="Definedge", video="eXTFvlB8ROw",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J16-04", name="Morning top-5 gainer (loser) at 09:30, first 5-minute close above (below) the 09:15-09:30 high (low) "
         "before 12:00, stop beyond the signal candle and the one before, 0.5R trail from 1R, 2R",
         fn=j16_04, ex=j16_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Vivek Bajaj", video="zNR_MYrj8EA",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J17-01", name="ACRR on Bank Nifty (5 minutes): a strong 09:15 candle (body at least 60% of its range and twice "
         "the ATR 14) sets a line at its close; the next three candles close beyond it; the first retest of the line, a close "
         "back beyond it after at most three closes inside enters; stop 0.05% past the retest's extreme; the stop to cost at 1.75R "
         "or after half an hour in profit (six 5-minute closes beyond the entry), half at 4.75R, the rest trailed at the last "
         "half hour's low (high), out by 15:10 (both sides, index points)",
         fn=j17_01, ex=j17_01_x, markets=("BANKNIFTY",), tfs=(5,), limits=Limits(1), chan="Face2Face / Elearnmarkets",
         video="dqDKZtWVO7w", module="index-intraday"),
    dict(sid="J17-02", name="ACRR on NSE stocks (5 minutes): a strong 09:15 candle (body at least 60% of its range and twice "
         "the ATR 14) sets a line at its close; the next three candles close beyond it; the first retest of the line, a close "
         "back beyond it after at most three closes inside enters; stop 0.05% past the retest's extreme; the stop to cost at 1.75R "
         "or after half an hour in profit (six 5-minute closes beyond the entry), half at 4.75R, the rest trailed at the last "
         "half hour's low (high), out by 15:10 (both sides; part 2's at most two trades a day is not applied across the pool)",
         fn=j17_02, ex=j17_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Face2Face / Elearnmarkets",
         video="dqDKZtWVO7w", module="intraday-stocks"),
    dict(sid="J17-04", name="Stored top gainer (loser) back after a rest day: a top-100 stand-in stock (NIFTY 50 + 50 most traded "
         "others) with a 20-day daily volatility above 2.22%, among its group's 10 top gainers of a session two or three "
         "sessions back but not yesterday, and again among them at 09:25, at most the two strongest buys and two sells a "
         "day; stop-buy above the 09:15-09:25 high (stop-sell below the low) re-placed each candle, stop at the day's low "
         "(high) so far, the stop to cost at 1R, held to 15:10 (both sides)",
         fn=j17_04, ex=j17_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Face2Face / Elearnmarkets",
         video="ygiIB1e2ho4", module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J20-01", name="Blast (daily): a rising 44 SMA (above its value 5 sessions back) and a double bottom - a 3-candle pivot "
         "low 5-40 sessions back, the green signal candle's 5-session low within 1.5% of it, a 3% bounce and no lower low between, "
         "at most 3% below the SMA; stop-buy at its high for 3 sessions, stop its low, half at 2R, the rest at 3R",
         fn=j20_01, ex=j20_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Siddharth Bhanushali",
         video="wkuQAbLZnUw", module="premium-strategies"),
    dict(sid="J22-01", name="10-20 swing (daily): a close above the 200 SMA that is the first close above the 30 SMA; buy the next "
         "open, stop 10%, target 20%", fn=j22_01, ex=j22_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1),
         chan="Trading Chanakya", video="dywJQwVjSSs", module="premium-strategies"),
    dict(sid="J25-01", name="Daily trend (previous close beyond a rising / falling 10-day EMA) and a 20-session range breakout, "
         "then the first 5-minute pullback to the VWAP on no rise in volume: stop-entry past the pullback candle, stop at "
         "the VWAP, 2R", fn=j25_01, ex=j25_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Stock Pro",
         video="0DhNtcw84K8", module="intraday-stocks"),
]

# Blocked by the lead's review (6 Dec 2026): the code is kept, but these get no account (sj_spec_w1.NOT_CODED says why).
INACTIVE = [
    dict(sid="J01-02", name="Weekly and daily RSI (14) above 70 with MACD (12, 26, 9) crossed above zero, next open, "
         "Supertrend (10, 3) trailing stop, half at +2%, rest at +4%, at most five sessions (daily, long)",
         fn=j01_02, ex=j01_02_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Upsurge Club",
         video="GZKlOuuMP_8", module="premium-strategies"),
    dict(sid="J06-05", name="10:00 movers (3 each side, at least 2%, beyond the open; desk stand-in for the order-flow tool) break "
         "the 09:15-10:00 low/high on a strong 5-minute close after a pullback; stop at the pullback; 2R",
         fn=j06_05, ex=j06_05_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Trading Cafe India",
         video="I8vRZYH9IrQ", module="intraday-stocks", needs=("sj_morning",)),
]
