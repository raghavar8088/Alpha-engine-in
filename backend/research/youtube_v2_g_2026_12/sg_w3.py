"""List G block G3 (channels 51-75 of the owner's first 100-channel Indian list: IT Jegan - CapitalZone, AlgoBaba, Theta
Gainers, The Option School, Options Oracle, Quantsapp, Sensibull Kannada, SquareOff, TradeWithPython, Unofficed, LearnApp,
Upsurge Club, Trading QnA, A Digital Blogger, Josh Talks Stock Market, DAY TRADER Telugu, Sahasra, Trading Secrets Telugu,
Money Purse, Sharique Samsudheen, marketfeed, Arunish, Tamil Share, Trading Panthulu, Learn With Mishan): the coded methods.
The A-rules of each card (cards/<video>.txt) are this code; sg_spec_w3.py lists every video picked and every method not
coded. Markets: NSE5 / NSE15 (the desk's NSE stock pool on 5- or 15-minute rows), NSED (NSE daily bars, long only,
overnight), NIFTY / BANKNIFTY (index points on one-minute rows). Intraday books are out at 15:10 unless a record says
otherwise; nothing reads a candle beyond the one it signals on."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "youtube_v2_stocks_2026_12"))

import numpy as np  # noqa: E402

import sj_lib as L  # noqa: E402
from sj_lib import T, Limits, XExits, ctx, ema, green, red, rsi, sig, sma, sorted_out, body, rng, I, YI, Z  # noqa: E402,F401


# ═══ helpers ═════════════════════════════════════════════════════════════════════════════════════════════════════════

def _g_weeks(m, b):
    """Calendar weeks (Monday to Sunday) of daily bars b: a list of (first bar, last bar, high, low, close) per week, in
    order, and the week number of each bar. A week's values are complete only after its last bar."""
    n = len(b.c)
    dn = np.asarray(m.date, "datetime64[D]").astype(np.int64)
    wk = (dn[np.asarray(b.day, np.int64)] + 3) // 7
    h, lo, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    starts = [0] + [j for j in range(1, n) if wk[j] != wk[j - 1]] if n else []
    out = []
    for i, a in enumerate(starts):
        z = starts[i + 1] if i + 1 < len(starts) else n
        out.append((a, z - 1, float(np.max(h[a:z])), float(np.min(lo[a:z])), float(c[z - 1])))
    return out


# ═══ G53-01 Theta Gainers: three weekly inside bars after a rise, a green daily close above the mother's high, 1:3 ═════

def g53_01(m, B, p, cache):
    """A mother week M and at least two later completed weeks inside its range (the earliest such M within 12 weeks), M's
    close above the weekly close 10 weeks before it; in the following week (or a later one while each completed week
    stays inside M) the first green daily close above M's high buys at the next open; a daily close below M's low first
    cancels the setup. Stop: out on a daily close below M's low (sig.info close_stop), protective stop 2% under it;
    target three times (close - M's low) above the signal close."""
    b = B[1]
    o, c = np.asarray(b.o, float), np.asarray(b.c, float)
    n = len(c)
    W = _g_weeks(m, b)
    if n < 80 or len(W) < 16:
        return []
    liq = getattr(m, "liquid", np.ones(n, bool))
    out = []
    for w in range(13, len(W)):
        best = None
        for mm in range(w - 3, max(w - 13, 10) - 1, -1):          # the weeks M+1 .. w-1 are complete before week w
            Hm, Lm = W[mm][2], W[mm][3]
            if all(W[k][2] <= Hm and W[k][3] >= Lm for k in range(mm + 1, w)):
                best = mm                                         # keep the earliest (widest) mother
        if best is None:
            continue
        Hm, Lm, Cm = W[best][2], W[best][3], W[best][4]
        if not (Hm > Lm > 0 and Cm > W[best - 10][4]):           # a rise before the range
            continue
        a, z = W[w][0], W[w][1]
        for j in range(a, z + 1):
            if c[j] < Lm:
                break                                             # broken downward first: no long setup
            if c[j] > Hm and c[j] > o[j] and liq[j]:
                tgt = float(c[j] + 3.0 * (c[j] - Lm))
                out.append(sig(b, j, 1, Lm * 0.98, "G5301_WEEKLY_3INSIDE_BREAKOUT_LONG", target_px=tgt,
                               info={"close_stop": Lm}))
                break
    return sorted_out(out)


def g53_01_x(m, B, p, cache):
    return XExits(target_r=None, close_stop=(B[1],))


# ═══ G56-03 / G56-04 Quantsapp: triple Supertrend (10, 3), (11, 2), (12, 1) on 15 minutes ═══════════════════════════

def _g_row_step(m, d) -> int:
    """Minutes between the rows of session d (5 for the stock pool, 1 for the index rows)."""
    a, z = int(m.d0[d]), int(m.d1[d])
    return int(m.ist[a + 1]) - int(m.ist[a]) if z - a >= 2 else 5


def _g_st3(m, B, cache):
    """The three Supertrends of the 15-minute candles: (lines, directions), each a list of three arrays."""
    key = ("g_st3",)
    if key not in cache:
        cx = ctx(m, B, 15, cache)
        lines, dirs = [], []
        for n_, k_ in ((10, 3.0), (11, 2.0), (12, 1.0)):
            ln, dr = cx.supertrend(n_, k_)
            lines.append(np.asarray(ln, float))
            dirs.append(np.asarray(dr, int))
        cache[key] = (lines, dirs)
    return cache[key]


def _g_triple_st(m, B, cache, tag):
    """A completed 15-minute candle (ending by 14:45) on which the three Supertrends all point its way while they did not
    all at the previous candle - green for a long, red for a short: a stop-entry 0.05% beyond its high (low), valid for
    the next three candles of the session; protective stop at the farthest of the three lines at that candle."""
    b = B[15]
    lines, dirs = _g_st3(m, B, cache)
    ok = np.isfinite(lines[0]) & np.isfinite(lines[1]) & np.isfinite(lines[2])
    up = ok & (dirs[0] == 1) & (dirs[1] == 1) & (dirs[2] == 1)
    dn = ok & (dirs[0] == -1) & (dirs[1] == -1) & (dirs[2] == -1)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if len(js) < 2 or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        step = _g_row_step(m, d)
        for j in js:
            t0 = int(b.ist0[j])
            if t0 + 15 > L.LAST_ENTRY:
                break
            if j < 1 or int(m.ist[int(b.i1[j])]) + step != t0 + 15:
                continue                                          # not a complete 15-minute candle
            if up[j] and not up[j - 1] and b.c[j] > b.o[j]:
                stop = float(min(lines[0][j], lines[1][j], lines[2][j]))
                out.append(sig(b, j, 1, stop, tag + "_LONG", entry_stop=float(b.h[j]) * 1.0005,
                               expire_k=L.expire(b, j, 3, js)))
            elif dn[j] and not dn[j - 1] and b.c[j] < b.o[j]:
                stop = float(max(lines[0][j], lines[1][j], lines[2][j]))
                out.append(sig(b, j, -1, stop, tag + "_SHORT", entry_stop=float(b.l[j]) * 0.9995,
                               expire_k=L.expire(b, j, 3, js)))
    return sorted_out(out)


def _g_triple_st_x(m, B, p, cache):
    """Out at the next open after a 15-minute close beyond any one of the three Supertrends (any turning against)."""
    b = B[15]
    _, dirs = _g_st3(m, B, cache)
    xlong = (dirs[0] == -1) | (dirs[1] == -1) | (dirs[2] == -1)
    xshort = (dirs[0] == 1) | (dirs[1] == 1) | (dirs[2] == 1)
    return XExits(target_r=None, xbars=b, xlong=xlong, xshort=xshort)


def g56_03(m, B, p, cache):
    return _g_triple_st(m, B, cache, "G5603_TRIPLE_SUPERTREND_STOCK")


def g56_04(m, B, p, cache):
    return _g_triple_st(m, B, cache, "G5604_TRIPLE_SUPERTREND_INDEX")


g56_03_x = g56_04_x = _g_triple_st_x


# ═══ G60-01 Unofficed: Bank Nifty golden-ratio breakout ════════════════════════════════════════════════════════════════

def g60_01(m, B, p, cache):
    """The golden number = 0.618 x (the previous session's high - low + the 09:15-09:25 range); at 09:25 a stop-buy at
    the previous close + the golden number and a stop-sell at the previous close - it (the first to trigger cancels the
    other), valid until 14:45; a side only while the 09:24 close is still inside its line. Stop 0.5% and target 2% from
    the fill; one trade a day."""
    b = B[1]
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        orr = L.opening_range(b, d, 10)
        if pd is None or orr is None:
            continue
        PH, PL, PC = (float(x) for x in pd)
        hi, lo, j = orr
        if not (PH > PL > 0 and PC > 0 and hi >= lo):
            continue
        g = 0.618 * ((PH - PL) + (hi - lo))
        up, dn = PC + g, PC - g
        js = L.days(b, d)
        ends = [k for k in js if int(b.ist0[k]) < L.LAST_ENTRY]
        if not ends or ends[-1] <= j:
            continue
        k_exp = int(b.i1[ends[-1]])
        c = float(b.c[j])
        info = {"stop_frac": 0.005, "target_frac": 0.02}
        s_short = (sig(b, j, -1, dn * 1.005, "G6001_GOLDEN_RATIO_SHORT", entry_stop=dn, expire_k=k_exp, info=dict(info))
                   if c > dn else None)
        if c < up:                                          # both lines still ahead: one order cancels the other
            out.append(sig(b, j, 1, up * 0.995, "G6001_GOLDEN_RATIO_LONG", entry_stop=up, expire_k=k_exp,
                           info=dict(info), alt=s_short))
        elif s_short is not None:
            out.append(s_short)
    return sorted_out(out)


def g60_01_x(m, B, p, cache):
    return XExits(target_r=None)                            # stop 0.5% and target 2% from the fill (sig.info)


# ═══ G61-03 LearnApp (built with ChatGPT): RSI above 70 and a close above the upper Bollinger band, 2R (daily) ═══════

def g61_03(m, B, p, cache):
    """A daily candle closing above the upper Bollinger band (20, 2) while RSI (14) is above 70 buys at the next open
    (04:02-04:22 and the prompt at 04:56-05:02; the bar shown at 04:08 is green, but no rule names the colour); stop at
    that candle's low (05:07); target twice the risk (05:09-05:17: entry 100, stop 90, target 120)."""
    b = B[1]
    n = len(b.c)
    c, lo = (np.asarray(x, float) for x in (b.c, b.l))
    cx = ctx(m, B, 1, cache)
    _, upper, _ = cx.bollinger(20, 2.0)
    r14 = cx.rsi(14)
    liq = getattr(m, "liquid", np.ones(n, bool))
    out = []
    for j in range(21, n):
        if not (liq[j] and np.isfinite(upper[j]) and np.isfinite(r14[j])):
            continue
        if c[j] > upper[j] and r14[j] > 70 and lo[j] < c[j]:
            out.append(sig(b, j, 1, float(lo[j]), "G6103_RSI70_UPPER_BAND_LONG"))
    return sorted_out(out)


def g61_03_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ G61-04 LearnApp: hidden bullish divergence (RSI 3 of the closes) in a 5 / 13 EMA uptrend, daily and weekly (long) ═══

_G61_04_FROM = 130                                           # daily bars before a signal counts (the weekly 13 EMA's warm-up)


def _g61_weekly(m, b):
    """Per daily bar: the weekly 5 EMA of the closes and the weekly 13 EMA of the highs as the weekly chart shows them
    that evening (Monday-to-Friday weeks; the current week with its close and its high so far)."""
    n = len(b.c)
    c, h = np.asarray(b.c, float), np.asarray(b.h, float)
    dn = np.asarray(m.date, "datetime64[D]").astype(np.int64)
    wk = (dn[np.asarray(b.day, np.int64)] + 3) // 7
    a5, a13 = 2.0 / 6.0, 2.0 / 14.0
    w5, w13h = np.full(n, np.nan), np.full(n, np.nan)
    e5 = e13 = None                                           # the two EMAs at the end of the last completed week
    hi = -np.inf
    for j in range(n):
        if j > 0 and wk[j] != wk[j - 1]:                      # the week of j-1 is complete: fold in its close and high
            e5 = c[j - 1] if e5 is None else a5 * c[j - 1] + (1.0 - a5) * e5
            e13 = hi if e13 is None else a13 * hi + (1.0 - a13) * e13
            hi = -np.inf
        hi = max(hi, h[j])
        w5[j] = c[j] if e5 is None else a5 * c[j] + (1.0 - a5) * e5
        w13h[j] = hi if e13 is None else a13 * hi + (1.0 - a13) * e13
    return w5, w13h


def g61_04(m, B, p, cache):
    """A divergence candle (02:58-04:42, 09:14-10:36): a daily close below the close before it and above the close of the
    latest swing low of the closes known by then (a close below the two before and the two after it, known two sessions
    later), with RSI (3) below its value at that swing low; on the candle the 5 EMA and the close above the 13 EMA of the
    highs, and the weekly 5 EMA above the weekly 13 EMA of the highs. A stop-buy 0.1% above its high for the next
    session, renewed up to the third session while unfilled, while no later close is below the candle's close and no
    newer divergence candle has appeared; stop 0.1% below its low (04:52-05:00)."""
    b = B[1]
    h, lo, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    n = len(c)
    if n < _G61_04_FROM + 2:
        return []
    r3 = rsi(c, 3)
    e5, e13h = ema(c, 5), ema(h, 13)
    w5, w13h = _g61_weekly(m, b)
    liq = getattr(m, "liquid", np.ones(n, bool))
    cand = np.zeros(n, bool)
    ref = -1                                                  # the latest swing low of the closes known so far
    for j in range(4, n):
        i = j - 2                                             # a swing low at i is known at the close of i + 2
        if c[i] < c[i - 1] and c[i] < c[i - 2] and c[i] < c[i + 1] and c[i] < c[i + 2]:
            ref = i
        if j < _G61_04_FROM or ref < 0 or not liq[j]:
            continue
        if (c[j] < c[j - 1] and c[j] > c[ref] and r3[j] < r3[ref]
                and e5[j] > e13h[j] and c[j] > e13h[j] and w5[j] > w13h[j]):
            cand[j] = True
    out = []
    for k in range(_G61_04_FROM, n):
        js = [x for x in (k, k - 1, k - 2) if cand[x]]
        if not js:
            continue
        j = js[0]                                             # the newest divergence candle of the last three sessions
        trig, stop = h[j] * 1.001, lo[j] * 0.999
        if j < k and (np.max(h[j + 1:k + 1]) >= trig or np.min(c[j + 1:k + 1]) < c[j]):
            continue                                          # filled already, or a lower close since: not renewed
        out.append(sig(b, k, 1, float(stop), "G6104_HIDDEN_DIVERGENCE_LONG", entry_stop=float(trig),
                       expire_k=int(b.i1[min(k + 1, n - 1)])))
    return sorted_out(out)


def g61_04_x(m, B, p, cache):
    return XExits(target_r=2.0, be_at_r=1.0)                  # 1:2, the stop to the entry at 1:1 (05:07-05:11)


# ═══ G62-03 Upsurge Club (Jyoti Budhia): a top-10 gainer with open = low on a rising morning, the first 15-minute high
# broken, stop its low, trailed under 15-minute swing lows, out by 15:20 (long) ═══════════════════════════════════════

def _g_gainer(r) -> bool:
    return r["chg0930"] > 0


def g62_03(m, B, p, cache):
    """At 09:30, with NIFTY above its previous close: a stock among the pool's 10 largest gainers at 09:30 whose day's
    low so far is within 0.5% of its open (open = low) gets a stop-buy 0.05% above the 09:15-09:30 candle's high, valid
    until 14:45; stop at that candle's low; one trade a day."""
    b = B[15]
    ctxs = p.get("ctx") or {}
    cxn, cxm = ctxs.get("sj_nifty"), ctxs.get("sj_morning") or {}
    out = []
    for d in range(m.n_days):
        orr = L.opening_range(b, d, 15)                    # the 09:15-09:30 candle, complete at 09:30
        if orr is None:
            continue
        hi, lo, f = orr
        date = str(m.date[d])
        nf = L.nifty_at(cxn, date, T(9, 30))               # 01:31: the market opened rising after the first 15 minutes
        if nf is None or nf[2] is None or not np.isfinite(nf[2]) or not nf[0] > nf[2]:
            continue
        day = cxm.get(date) or {}
        row = day.get(m.name)
        if not row or m.name not in L.ranked(day, "chg0930", 10, top=True, cond=_g_gainer):
            continue
        op, low = float(row.get("open", np.nan)), float(row.get("l0930", np.nan))
        if not (op > 0 and np.isfinite(low) and op - low <= 0.005 * op and hi > lo):
            continue                                       # 13:38: open and low within about half a percent
        js = L.days(b, d)
        ends = [k for k in js if int(b.ist0[k]) < L.LAST_ENTRY]
        if not ends or ends[-1] <= f:
            continue
        out.append(sig(b, f, 1, lo, "G6203_TOP_GAINER_OPEN_LOW_FIRST15_LONG", entry_stop=hi * 1.0005,
                       expire_k=int(b.i1[ends[-1]])))
    return sorted_out(out)


def g62_03_x(m, B, p, cache):
    """The stop trails up to each confirmed 15-minute swing low (a pivot of two candles each side); once the trade's high
    has reached 2R (R = the entry minus the first candle's low), the stop moves up to the entry + 2R from the next row
    (18:27, her 2:1 lock: 'vah meraa stop los rahegaa'); the trail can only raise it further."""
    b = B[15]
    lo_val = ctx(m, B, 15, cache).pivots(2)[2]
    return XExits(target_r=None, trail=("level", b, lo_val, np.full(len(b.c), np.nan)), lock_at_r=2.0, lock_to_r=2.0)


# ═══ G65-01 Josh Talks (Pooja Wadhwa): the 09:30-09:45 candle broken either way in futures, stop its other end, 100 points ═

def g65_01(m, B, p, cache):
    """The 09:30-09:45 candle (its 15 one-minute rows): from 09:45 a stop-buy a tick above its high and a stop-sell a tick
    below its low, the first to trigger cancelling the other, valid until 14:45; stop at the candle's other end; target
    100 points; one trade a day."""
    b = B[1]
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        cnd = [j for j in js if T(9, 30) <= int(b.ist0[j]) < T(9, 45)]
        if len(cnd) != 15 or int(b.ist0[cnd[-1]]) != T(9, 44):
            continue                                       # the candle must be complete at 09:45
        hi, lo = float(np.max(b.h[cnd])), float(np.min(b.l[cnd]))
        j = cnd[-1]
        ends = [k for k in js if int(b.ist0[k]) < L.LAST_ENTRY]
        if not hi > lo or not ends or ends[-1] <= j:
            continue
        k_exp = int(b.i1[ends[-1]])
        s_short = sig(b, j, -1, hi, "G6501_0930_CANDLE_BREAK_SHORT", entry_stop=lo - 0.05, expire_k=k_exp)
        out.append(sig(b, j, 1, lo, "G6501_0930_CANDLE_BREAK_LONG", entry_stop=hi + 0.05, expire_k=k_exp, alt=s_short))
    return sorted_out(out)


def g65_01_x(m, B, p, cache):
    return XExits(target_r=None, target_abs=100.0)


# ═══ G71-01 marketfeed (Ajay Ajith): OHL - open = high (low) within 0.06% at 09:45 and still so, the day's low (high)
# broken, 1.5R ═══════════════════════════════════════════════════════════════════════════════════════════════════════

def g71_01(m, B, p, cache):
    """NIFTY 50 stocks. At 09:45: the day's high within 0.06% of the open (open = high, bearish) with NIFTY below its own
    open selects the short; the mirror (open = low, NIFTY above its open) the long. From then on, after each completed
    5-minute candle while the setup is still relevant (the day's high so far still within 0.06% of the open; for the
    long the day's low), a stop-sell 0.05% under the day's low so far, valid for the next candle only, stop 0.05% over
    the day's high so far; the mirror buys over the day's high. Once the day's high (low) is more than 0.06% from the
    open the setup has failed: no order follows that day. The last order covers the candle starting 14:40; target 1.5R;
    one trade a day."""
    if m.name not in L.NIFTY50:                            # 03:34: the NIFTY 50 stocks of the F&O screener
        return []
    b = B[5]
    cxn = (p.get("ctx") or {}).get("sj_nifty")
    out = []
    for d in range(m.n_days):
        orr = L.opening_range(b, d, 30)                    # 09:15-09:45, complete at 09:45
        if orr is None:
            continue
        hi, lo, j = orr
        js = L.days(b, d)
        op = float(b.o[js[0]])
        nf = L.nifty_at(cxn, str(m.date[d]), T(9, 45))
        if not (op > 0 and hi > lo) or nf is None:
            continue
        oh, ol = hi - op <= 0.0006 * op, op - lo <= 0.0006 * op
        if oh and not ol and nf[0] < nf[1]:
            side = -1
        elif ol and not oh and nf[0] > nf[1]:
            side = 1
        else:
            continue
        for k in range(j, js[-1]):                         # the order placed after candle k may fill in candle k + 1
            if int(b.ist0[k + 1]) >= L.LAST_ENTRY:
                break
            if k > j:
                hi, lo = max(hi, float(b.h[k])), min(lo, float(b.l[k]))     # the day's high and low so far
            if (hi - op if side < 0 else op - lo) > 0.0006 * op:
                break                                      # 05:24: the open is no longer the day's high (low)
            k_exp = L.expire(b, k, 1, js)
            if side < 0:
                out.append(sig(b, k, -1, hi * 1.0005, "G7101_OHL_OPEN_HIGH_SHORT", entry_stop=lo * 0.9995,
                               expire_k=k_exp))
            else:
                out.append(sig(b, k, 1, lo * 0.9995, "G7101_OHL_OPEN_LOW_LONG", entry_stop=hi * 1.0005,
                               expire_k=k_exp))
    return sorted_out(out)


def g71_01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ G71-02 marketfeed (Darshan Rathod): NIFTY's third 15-minute candle broken 5 points either way, out at 15:15 ═══════

def g71_02(m, B, p, cache):
    """The 09:45-10:00 candle (its 15 one-minute rows): a stop-buy 5 points over its high and a stop-sell 5 points under
    its low, the first to trigger cancelling the other, valid until 14:45; the other order's level is the stop; the stop
    moves to the entry once the trade is 1R in profit; out at 15:15."""
    b = B[1]
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        cnd = [j for j in js if T(9, 45) <= int(b.ist0[j]) < T(10, 0)]
        if len(cnd) != 15 or int(b.ist0[cnd[-1]]) != T(9, 59):
            continue                                       # the candle must be complete at 10:00
        hi, lo = float(np.max(b.h[cnd])), float(np.min(b.l[cnd]))
        j = cnd[-1]
        ends = [k for k in js if int(b.ist0[k]) < L.LAST_ENTRY]
        if not hi > lo or not ends or ends[-1] <= j:
            continue
        k_exp = int(b.i1[ends[-1]])
        s_short = sig(b, j, -1, hi + 5.0, "G7102_THIRD_15MIN_SHORT", entry_stop=lo - 5.0, expire_k=k_exp)
        out.append(sig(b, j, 1, lo - 5.0, "G7102_THIRD_15MIN_LONG", entry_stop=hi + 5.0, expire_k=k_exp, alt=s_short))
    return sorted_out(out)


def g71_02_x(m, B, p, cache):
    return XExits(target_r=None, be_at_r=1.0)


# ═══ G71-04 marketfeed (Ajay Ajith): EMA 5 crossing EMA 20 on 5 minutes, stop at the cross candle 0.5-1% away, 1% target ═

def g71_04(m, B, p, cache):
    """A completed 5-minute candle (ending by 14:45) on which the EMA 5 closes above the EMA 20 after being at or below it
    on the previous candle buys at the next open, stop at that candle's low; the mirror cross sells, stop at its high.
    The cross is traded only when that low (high) lies 0.5% to 1% below (above) the cross candle's close (07:48: the stop
    'somewhere around 0.5 to 1%'; the close stands for the next open's fill, unknown at the signal). Target 1% from the
    fill; at most two trades a day, none after a target."""
    b = B[5]
    cx = ctx(m, B, 5, cache)
    e5, e20 = np.asarray(cx.ema(5), float), np.asarray(cx.ema(20), float)
    ok = np.isfinite(e5) & np.isfinite(e20)
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        for j in js:
            if int(b.ist0[j]) + 5 > L.LAST_ENTRY:
                break
            if j < 1 or not (ok[j] and ok[j - 1]) or not b.c[j] > 0:
                continue
            c = float(b.c[j])
            if e5[j] > e20[j] and e5[j - 1] <= e20[j - 1]:
                if 0.005 <= (c - float(b.l[j])) / c <= 0.01:
                    out.append(sig(b, j, 1, float(b.l[j]), "G7104_EMA5_20_CROSS_LONG", info={"target_frac": 0.01}))
            elif e5[j] < e20[j] and e5[j - 1] >= e20[j - 1]:
                if 0.005 <= (float(b.h[j]) - c) / c <= 0.01:
                    out.append(sig(b, j, -1, float(b.h[j]), "G7104_EMA5_20_CROSS_SHORT", info={"target_frac": 0.01}))
    return sorted_out(out)


def g71_04_x(m, B, p, cache):
    return XExits(target_r=None)                            # the target is 1% from the fill (sig.info target_frac)


# ═══ G71-05 / G71-07 marketfeed (Ajay Ajith): previous day's range breakout (PRB), and on NR7 stocks only ═════════════

def _g_prb(m, B, cache, tag, nr7: bool):
    """After each completed 5-minute candle ending 09:30-14:55 that closes inside the previous session's range: a stop-buy
    0.05% over the previous day's high and a stop-sell 0.05% under its low for the next candle only (one cancelling the
    other), the stop 0.05% beyond that candle (the one before the breakout candle); 1.5R; one trade a day. With nr7, only
    when the previous session had the narrowest range of the last seven."""
    b = B[5]
    nr = L.nr_days(m, cache, 7) if nr7 else None
    out = []
    for d in range(1, m.n_days):
        if nr is not None and not nr[d]:
            continue
        pd = L.prev_hlc(m, d)
        js = L.days(b, d)
        if pd is None or not js or int(b.ist0[js[0]]) != L.NSE_OPEN:
            continue
        PH, PL = float(pd[0]), float(pd[1])
        if not PH > PL > 0:
            continue
        for j in js:
            end = int(b.ist0[j]) + 5
            if end < T(9, 30):                             # 12:21: the first 15 minutes are avoided
                continue
            if end >= T(15, 0):                            # 12:21: no entry in the last 30 minutes
                break
            c = float(b.c[j])
            if not PL < c < PH:
                continue
            k = L.expire(b, j, 1, js)                      # the next candle only; re-placed after each close
            s_short = sig(b, j, -1, float(b.h[j]) * 1.0005, tag + "_SHORT", entry_stop=PL * 0.9995, expire_k=k)
            out.append(sig(b, j, 1, float(b.l[j]) * 0.9995, tag + "_LONG", entry_stop=PH * 1.0005, expire_k=k,
                           alt=s_short))
    return sorted_out(out)


def g71_05(m, B, p, cache):
    return _g_prb(m, B, cache, "G7105_PREV_RANGE_BREAKOUT", nr7=False)


def g71_07(m, B, p, cache):
    return _g_prb(m, B, cache, "G7107_NR7_PREV_RANGE_BREAKOUT", nr7=True)


def g71_05_x(m, B, p, cache):
    return XExits(target_r=1.5)


g71_07_x = g71_05_x


# ═══ G71-08 marketfeed (Ajay Ajith): Parabolic SAR (0.01, 0.01) flip confirmed by a close beyond the previous candle,
# stop at the SAR, 2R ═════════════════════════════════════════════════════════════════════════════════════════════════

def _g_psar5(m, B, cache):
    """Parabolic SAR of the 5-minute candles, start 0.01, increment 0.01, maximum 0.2 (07:17-07:23: start and increment
    lowered to 0.01, the maximum left at TradingView's 0.2): (value, trend +1 / -1) per candle, each from candles <= it."""
    key = ("g_psar5", 0.01, 0.2)
    if key not in cache:
        sar, tr = I.psar(B[5], 0.01, 0.2)
        cache[key] = (np.asarray(sar, float), np.asarray(tr, int))
    return cache[key]


def _g_psar_prev(m, B, cache, tag: str, minute_rows: bool):
    """In a Parabolic SAR phase that began today (the SAR flipped below price for a long, above it for a short, on a
    candle of this session, the opening one included; 07:54-08:23), each completed 5-minute candle from the session's
    second to the one ending 14:45 whose close is above the previous candle's high (long) or below its low (short) is an
    entry at the next open (11:42-12:18: the previous high taken out - on a cross at the opening too - and the candle's
    close awaited); one entry per phase (sig.info group = the phase's flip candle: the engine takes the first of them
    placed while the book is flat, so a confirmation that comes while the previous phase's trade is still open, or on the
    candle that stopped it, gives way to the next one). First stop at the SAR's value at that candle (09:14); on the flip candle
    itself the lower of that value and the candle's low (the higher of it and the high for a short): yc_ind.psar gives a
    reversal candle the old extreme point, while the video's stop is 'always going to be the nearby swing low' (09:26),
    which TradingView's SAR sets to min(low, extreme point). The stop then trails the SAR (_g_psar_x). minute_rows: the
    market's rows are one minute long (NIFTY), so a 5-minute candle counts only once its fifth minute is in (the stock
    pool's rows are whole 5-minute candles)."""
    b = B[5]
    sar, tr = _g_psar5(m, B, cache)
    c, h, lo = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    out = []
    for d in range(m.n_days):
        js = L.days(b, d)
        if not js or int(b.ist0[js[0]]) != L.NSE_OPEN or js[0] < 2:
            continue
        phase = -1                                         # the candle on which the current SAR phase began (today)
        for j in js:
            if int(b.ist0[j]) + 5 > L.LAST_ENTRY:
                break
            if tr[j] == 0 or tr[j - 1] == 0 or not np.isfinite(sar[j]):
                continue
            if tr[j] != tr[j - 1]:
                phase = j                                  # a flip on this candle of today's session
            if phase < 0 or j == js[0]:
                continue                                   # no phase begun today, or no previous candle of this session
            if minute_rows and int(m.ist[int(b.i1[j])]) != int(b.ist0[j]) + 4:
                continue                                   # the 5-minute candle is not complete yet
            side = int(tr[j])
            if side > 0 and c[j] > h[j - 1] and sar[j] < c[j]:
                stop = min(float(sar[j]), float(lo[j])) if j == phase else float(sar[j])
                out.append(sig(b, j, 1, stop, tag + "_PREV_HIGH_LONG", info={"group": int(phase)}))
            elif side < 0 and c[j] < lo[j - 1] and sar[j] > c[j]:
                stop = max(float(sar[j]), float(h[j])) if j == phase else float(sar[j])
                out.append(sig(b, j, -1, stop, tag + "_PREV_LOW_SHORT", info={"group": int(phase)}))
    return sorted_out(out)


def _g_psar_x(m, B, cache, minute_rows: bool):
    """The SAR as the moving stop (06:53 'similar to your super trend ... a common stop-loss point'; 09:14 'the next
    parabolic SAR which is formed'): after each completed 5-minute candle the stop moves to that candle's SAR when it is
    better (never loosened); out at the next open after a candle on which the SAR flips against the trade (03:24 'you
    took a stoploss now you have to take a fresh entry': the records' reverse=True lets a confirmed entry on that flip
    candle fill at the same open); target 2R from the first stop. minute_rows: only completed 5-minute candles count."""
    b = B[5]
    sar, tr = _g_psar5(m, B, cache)
    done = np.ones(len(b.c), bool)
    if minute_rows:
        done = np.asarray(m.ist, np.int64)[np.asarray(b.i1, np.int64)] == np.asarray(b.ist0, np.int64) + 4
    up, dn = done & (tr > 0), done & (tr < 0)
    return XExits(target_r=2.0, trail=("level", b, np.where(up, sar, np.nan), np.where(dn, sar, np.nan)),
                  xbars=b, xlong=dn, xshort=up)


def g71_08(m, B, p, cache):
    """The stock pool (NSE5): _g_psar_prev's entries and _g_psar_x's exits (the SAR trail, out at the next open after a
    flip against the trade, target 2R from the first stop, 10:04); at most two trades a day, none after a target."""
    return _g_psar_prev(m, B, cache, "G7108_PSAR", minute_rows=False)


def g71_09(m, B, p, cache):
    """G71-08's rules on NIFTY index points, the video's own chart (06:12): 5-minute candles from 09:15 built from the
    one-minute index rows, the same Parabolic SAR, confirmation, stop and 2R; no volume or VWAP rule (none in the video)."""
    return _g_psar_prev(m, B, cache, "G7109_PSAR", minute_rows=True)


def g71_08_x(m, B, p, cache):
    return _g_psar_x(m, B, cache, minute_rows=False)


def g71_09_x(m, B, p, cache):
    return _g_psar_x(m, B, cache, minute_rows=True)


RECORDS = [
    dict(sid="G53-01", name="Theta Gainers: three weekly inside bars (a mother week and at least two weeks inside it) after a "
         "rise; a green daily close above the mother's high buys next open, out on a daily close below its low (protective "
         "stop 2% under), target 1:3 from the range's low (long, NSE daily)",
         fn=g53_01, ex=g53_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Theta Gainers",
         video="8OP3yrSsGoI", module="premium-strategies"),
    dict(sid="G56-03", name="Quantsapp triple Supertrend (10, 3), (11, 2), (12, 1) on 15 minutes: the candle on which all three "
         "turn to its side (green long, red short), a stop-entry past its high (low) for 3 candles, out on a 15-minute close "
         "beyond any one Supertrend (protective stop at the widest line); stocks",
         fn=g56_03, ex=g56_03_x, markets=("NSE15",), tfs=(15,), limits=Limits(2, True, False), chan="Quantsapp",
         video="8kDD9_wSBnA", module="intraday-stocks"),
    dict(sid="G56-04", name="Quantsapp triple Supertrend (10, 3), (11, 2), (12, 1) on 15 minutes: the candle on which all three "
         "turn to its side, a stop-entry past its high (low) for 3 candles, out on a 15-minute close beyond any one Supertrend "
         "(protective stop at the widest line); NIFTY / Bank Nifty points",
         fn=g56_04, ex=g56_04_x, markets=("NIFTY", "BANKNIFTY"), tfs=(15,), limits=Limits(2, True, False),
         chan="Quantsapp", video="8kDD9_wSBnA", module="index-intraday"),
    dict(sid="G60-01", name="Unofficed golden-ratio breakout: the previous close plus / minus 61.8% of (the previous day's "
         "range + the first 10-minute range) broken from 09:25, stop 0.5%, target 2%, one trade a day (Bank Nifty points)",
         fn=g60_01, ex=g60_01_x, markets=("BANKNIFTY",), tfs=(1,), limits=Limits(1), chan="Unofficed",
         video="jjrDpc2vnM4", module="index-intraday"),
    dict(sid="G61-03", name="LearnApp's ChatGPT-built momentum rule: a daily close above the upper Bollinger band (20, 2) "
         "with RSI (14) above 70 buys next open, stop at its low, target 2R (long, NSE daily)",
         fn=g61_03, ex=g61_03_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="LearnApp",
         video="pATnz1ZYfu4", module="premium-strategies"),
    dict(sid="G61-04", name="LearnApp hidden bullish divergence: a daily close dipping to a higher low than the last swing low "
         "of the closes while RSI (3) makes a lower low, the 5 EMA and the close above the 13 EMA of the highs (the weekly "
         "5 EMA above the weekly 13 EMA of the highs too); stop-buy 0.1% over the candle's high for up to 3 sessions, stop "
         "0.1% under its low, 2R, to cost at 1R (long, NSE daily)",
         fn=g61_04, ex=g61_04_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="LearnApp",
         video="k5hbyGW8E1Y", module="premium-strategies"),
    dict(sid="G62-03", name="Upsurge Club (Jyoti Budhia): on a morning with NIFTY up at 09:30, a top-10 gainer whose open is its "
         "low (within 0.5%): stop-buy over the first 15-minute candle's high, stop its low, locked at 2R once 2R is reached, "
         "trailed under 15-minute swing lows, out by 15:20 (long)",
         fn=g62_03, ex=g62_03_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Upsurge Club",
         video="8VTfxNXJ8bk", module="intraday-stocks", clock=("ist", 15 * 60 + 19), needs=("sj_morning", "sj_nifty")),
    dict(sid="G65-01", name="Josh Talks (Pooja Wadhwa): the 09:30-09:45 candle's high or low broken (one order cancels the other), "
         "stop at its other end, target 100 points, one trade a day (Bank Nifty points, her futures version)",
         fn=g65_01, ex=g65_01_x, markets=("BANKNIFTY",), tfs=(1,), limits=Limits(1), chan="Josh Talks Stock Market",
         video="7md7U8iC1vI", module="index-intraday"),
    dict(sid="G71-01", name="marketfeed OHL: NIFTY 50 stocks whose open is the day's high (low) within 0.06% at 09:45, NIFTY on "
         "the same side of its open; while the open is still the day's high (low), the day's low (high) broken, stop beyond "
         "the day's high (low), 1.5R (5-minute)",
         fn=g71_01, ex=g71_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="marketfeed",
         video="Im0H7SK_ZDw", module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="G71-02", name="marketfeed (Darshan Rathod): NIFTY's 09:45-10:00 candle broken by 5 points either way (one order "
         "cancels the other), stop at the other side, to cost after 1R, out at 15:15 (NIFTY points)",
         fn=g71_02, ex=g71_02_x, markets=("NIFTY",), tfs=(1,), limits=Limits(1), chan="marketfeed",
         video="wzCeHQknu5Q", module="index-intraday", clock=("ist", 15 * 60 + 14)),
    dict(sid="G71-04", name="marketfeed EMA crossover: EMA 5 crossing EMA 20 on a 5-minute close, next open, stop at the cross "
         "candle's low (high) when that is 0.5-1% away, target 1% (stocks)",
         fn=g71_04, ex=g71_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(2, True, False), chan="marketfeed",
         video="k22dBXDk980", module="intraday-stocks"),
    dict(sid="G71-05", name="marketfeed previous range breakout: the previous day's high (low) crossed between 09:30 and 15:00, "
         "stop beyond the candle before the breakout, 1.5R (5-minute stocks)",
         fn=g71_05, ex=g71_05_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="marketfeed",
         video="k22dBXDk980", module="intraday-stocks"),
    dict(sid="G71-07", name="marketfeed NR7 + previous range breakout: on a stock whose previous day was an NR7 day, the "
         "previous day's high (low) crossed between 09:30 and 15:00, stop beyond the candle before the breakout, 1.5R",
         fn=g71_07, ex=g71_07_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="marketfeed",
         video="k22dBXDk980", module="intraday-stocks"),
    dict(sid="G71-08", name="marketfeed Parabolic SAR (start 0.01, increment 0.01): in a SAR phase begun today, the first "
         "5-minute close beyond the previous candle's high (SAR below price) or low (SAR above) enters next open; stop on "
         "the SAR, trailed, out on a flip against the trade (a fresh entry may follow), 2R (stocks)",
         fn=g71_08, ex=g71_08_x, markets=("NSE5",), tfs=(5,), limits=Limits(2, True, False), chan="marketfeed",
         video="2m5Ugf0SOzc", module="intraday-stocks", reverse=True),
    dict(sid="G71-09", name="marketfeed Parabolic SAR (start 0.01, increment 0.01) on NIFTY, his own chart: in a SAR phase begun "
         "today, the first 5-minute close beyond the previous candle's high (SAR below price) or low (SAR above) enters next "
         "open; stop on the SAR, trailed, out on a flip against the trade (a fresh entry may follow), 2R (NIFTY points)",
         fn=g71_09, ex=g71_09_x, markets=("NIFTY",), tfs=(5,), limits=Limits(2, True, False), chan="marketfeed",
         video="2m5Ugf0SOzc", module="index-intraday", reverse=True),
]
