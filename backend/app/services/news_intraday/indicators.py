"""Indicators on 5-minute bars - pure functions, no I/O, computed ONCE per symbol per closed bar.

Bars are tuples (start_epoch, open, high, low, close, volume), oldest first, CLOSED bars only,
several sessions deep (the shared 5-minute store keeps ten). Every indicator returns a list
aligned with the input, None where it is not yet defined: a value that cannot be computed is
reported as missing, never filled in.

`snapshot()` reads the last bar: trend (EMA 9/20/50/200, session VWAP, Supertrend, ADX/DI, the
15-minute trend), momentum (RSI 14, MACD, ROC, StochRSI), volume (relative volume against the
same time of day in earlier sessions, volume against its 20-bar mean, OBV), price action
(opening range, previous day's high/low/close, gap, candle body, structure, consolidation) and
volatility (ATR 14, Bollinger bands).
"""
from __future__ import annotations

import math
from typing import Sequence

IST_OFFSET = 19800
OPEN_MIN = 9 * 60 + 15
CLOSE_MIN = 15 * 60 + 30


def day_key(epoch: int) -> int:
    return (int(epoch) + IST_OFFSET) // 86400


def minute_of_day(epoch: int) -> int:
    return ((int(epoch) + IST_OFFSET) % 86400) // 60


# ── building blocks ─────────────────────────────────────────────────────────────────

def sma(values: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(values: Sequence[float], n: int) -> list[float | None]:
    """Seeded with the simple mean of the first n values (the usual convention)."""
    out: list[float | None] = [None] * len(values)
    if len(values) < n or n <= 0:
        return out
    k = 2.0 / (n + 1)
    e = sum(values[:n]) / n
    out[n - 1] = e
    for i in range(n, len(values)):
        e = values[i] * k + e * (1 - k)
        out[i] = e
    return out


def _ema_opt(values: Sequence[float | None], n: int) -> list[float | None]:
    """EMA over a series that starts with Nones (e.g. MACD's signal line)."""
    start = next((i for i, v in enumerate(values) if v is not None), None)
    out: list[float | None] = [None] * len(values)
    if start is None:
        return out
    tail = [float(v) for v in values[start:]]
    for j, v in enumerate(ema(tail, n)):
        out[start + j] = v
    return out


def wilder(values: Sequence[float], n: int) -> list[float | None]:
    """Wilder's smoothing, seeded with the simple mean of the first n values."""
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    s = sum(values[:n]) / n
    out[n - 1] = s
    for i in range(n, len(values)):
        s = (s * (n - 1) + values[i]) / n
        out[i] = s
    return out


def rsi(closes: Sequence[float], n: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [0.0] + [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [0.0] + [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag = sum(gains[1:n + 1]) / n
    al = sum(losses[1:n + 1]) / n
    out[n] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    for i in range(n + 1, len(closes)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    return out


def macd(closes: Sequence[float], fast: int = 12, slow: int = 26, sig: int = 9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [None if a is None or b is None else a - b for a, b in zip(ef, es)]
    signal = _ema_opt(line, sig)
    hist = [None if a is None or b is None else a - b for a, b in zip(line, signal)]
    return line, signal, hist


def roc(closes: Sequence[float], n: int = 5) -> list[float | None]:
    return [None if i < n or not closes[i - n] else (closes[i] / closes[i - n] - 1) * 100
            for i in range(len(closes))]


def stoch_rsi(closes: Sequence[float], n: int = 14, k: int = 3, d: int = 3):
    r = rsi(closes, n)
    raw: list[float | None] = [None] * len(r)
    for i in range(len(r)):
        win = [x for x in r[max(0, i - n + 1): i + 1] if x is not None]
        if r[i] is None or len(win) < n:
            continue
        lo, hi = min(win), max(win)
        raw[i] = 0.5 if hi == lo else (r[i] - lo) / (hi - lo)
    kline = _sma_opt(raw, k)
    dline = _sma_opt(kline, d)
    return kline, dline


def _sma_opt(values: Sequence[float | None], n: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    for i in range(len(values)):
        win = values[max(0, i - n + 1): i + 1]
        if len(win) == n and all(v is not None for v in win):
            out[i] = sum(win) / n          # type: ignore[arg-type]
    return out


def true_range(h, l, c) -> list[float]:
    return [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]


def atr(h, l, c, n: int = 14) -> list[float | None]:
    return wilder(true_range(h, l, c), n) if c else []


def adx(h, l, c, n: int = 14):
    """(ADX, +DI, -DI), Wilder."""
    size = len(c)
    none = [None] * size
    if size <= 2 * n:
        return none, none, none
    pdm = [0.0] + [max(h[i] - h[i - 1], 0.0) if h[i] - h[i - 1] > l[i - 1] - l[i] else 0.0 for i in range(1, size)]
    mdm = [0.0] + [max(l[i - 1] - l[i], 0.0) if l[i - 1] - l[i] > h[i] - h[i - 1] else 0.0 for i in range(1, size)]
    tr = true_range(h, l, c)
    str_, spdm, smdm = wilder(tr[1:], n), wilder(pdm[1:], n), wilder(mdm[1:], n)
    pdi: list[float | None] = [None] * size
    mdi: list[float | None] = [None] * size
    dx: list[float] = []
    dx_at: list[int] = []
    for j in range(len(str_)):
        if str_[j] is None or not str_[j]:
            continue
        p = 100 * spdm[j] / str_[j]       # type: ignore[operator]
        m = 100 * smdm[j] / str_[j]       # type: ignore[operator]
        pdi[j + 1], mdi[j + 1] = p, m
        dx.append(0.0 if p + m == 0 else 100 * abs(p - m) / (p + m))
        dx_at.append(j + 1)
    out: list[float | None] = [None] * size
    for j, v in enumerate(wilder(dx, n)):
        if v is not None:
            out[dx_at[j]] = v
    return out, pdi, mdi


def supertrend(h, l, c, n: int = 10, mult: float = 3.0):
    """(line, direction) - direction +1 up, -1 down, None before ATR exists."""
    a = atr(h, l, c, n)
    size = len(c)
    line: list[float | None] = [None] * size
    dirn: list[int | None] = [None] * size
    fu = fl = None
    d = 1
    for i in range(size):
        if a[i] is None:
            continue
        mid = (h[i] + l[i]) / 2
        bu, bl = mid + mult * a[i], mid - mult * a[i]
        if fu is None:
            fu, fl = bu, bl
        else:
            fu = bu if (bu < fu or c[i - 1] > fu) else fu
            fl = bl if (bl > fl or c[i - 1] < fl) else fl
        if d == 1 and c[i] < fl:
            d = -1
        elif d == -1 and c[i] > fu:
            d = 1
        dirn[i] = d
        line[i] = fl if d == 1 else fu
    return line, dirn


def bollinger(c, n: int = 20, k: float = 2.0):
    mid = sma(c, n)
    up: list[float | None] = [None] * len(c)
    lo: list[float | None] = [None] * len(c)
    for i in range(len(c)):
        if mid[i] is None:
            continue
        win = c[i - n + 1: i + 1]
        sd = math.sqrt(sum((x - mid[i]) ** 2 for x in win) / n)
        up[i], lo[i] = mid[i] + k * sd, mid[i] - k * sd
    return up, mid, lo


def obv(c, v) -> list[float]:
    out = [0.0] * len(c)
    for i in range(1, len(c)):
        out[i] = out[i - 1] + (v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0.0)
    return out


def session_vwap(t, h, l, c, v) -> list[float | None]:
    out: list[float | None] = [None] * len(c)
    pv = vol = 0.0
    day = None
    for i in range(len(c)):
        dk = day_key(t[i])
        if dk != day:
            day, pv, vol = dk, 0.0, 0.0
        tp = (h[i] + l[i] + c[i]) / 3
        pv += tp * v[i]
        vol += v[i]
        out[i] = pv / vol if vol > 0 else tp
    return out


def aggregate(bars: Sequence[tuple], minutes: int) -> list[tuple]:
    """Session-anchored aggregation of 5-minute bars into `minutes` bars (09:15-anchored)."""
    out: list[list] = []
    key = None
    for t, o, h, l, c, v in bars:
        m = minute_of_day(t)
        if not (OPEN_MIN <= m < CLOSE_MIN):
            continue
        k = (day_key(t), (m - OPEN_MIN) // minutes)
        if k != key:
            key = k
            start = t - ((m - OPEN_MIN) % minutes) * 60
            out.append([start, o, h, l, c, v])
        else:
            b = out[-1]
            b[2], b[3], b[4], b[5] = max(b[2], h), min(b[3], l), c, b[5] + v
    return [tuple(b) for b in out]


def _last(xs):
    return xs[-1] if xs else None


def _r(x, nd=4):
    return None if x is None else round(float(x), nd)


# ── the snapshot ────────────────────────────────────────────────────────────────────

def snapshot(bars: Sequence[tuple], news_epoch: int | None = None, rvol_sessions: int = 10) -> dict:
    """Everything a strategy reads about the LAST bar of `bars`. Missing pieces are None.

    `news_epoch`: when the news was disseminated - for the range of the three completed
    5-minute candles before it (the pre-news range) and the bars since it."""
    if not bars:
        return {"bars": 0}
    t = [int(b[0]) for b in bars]
    o = [float(b[1]) for b in bars]
    h = [float(b[2]) for b in bars]
    lo = [float(b[3]) for b in bars]
    c = [float(b[4]) for b in bars]
    v = [float(b[5]) for b in bars]
    n = len(c)
    i = n - 1
    today = day_key(t[i])
    day_idx = [k for k in range(n) if day_key(t[k]) == today]
    first = day_idx[0]

    e9, e20, e50, e200 = ema(c, 9), ema(c, 20), ema(c, 50), ema(c, 200)
    vw = session_vwap(t, h, lo, c, v)
    st_line, st_dir = supertrend(h, lo, c)
    ax, pdi, mdi = adx(h, lo, c)
    rs = rsi(c)
    ml, msig, mh = macd(c)
    rc = roc(c, 5)
    sk, sd = stoch_rsi(c)
    at = atr(h, lo, c)
    bu, bm, bl = bollinger(c)
    ob = obv(c, v)
    vma = sma(v, 20)

    # previous session
    prev = [k for k in range(first) if day_key(t[k]) == day_key(t[first - 1])] if first > 0 else []
    pdh = max(h[k] for k in prev) if prev else None
    pdl = min(lo[k] for k in prev) if prev else None
    pdc = c[prev[-1]] if prev else None
    day_open = o[first]
    gap_pct = (day_open / pdc - 1) * 100 if pdc else None

    # opening range: the 09:15, 09:20 and 09:25 bars
    or_bars = [k for k in day_idx if OPEN_MIN <= minute_of_day(t[k]) < OPEN_MIN + 15]
    or_complete = len(or_bars) == 3
    or_high = max(h[k] for k in or_bars) if or_complete else None
    or_low = min(lo[k] for k in or_bars) if or_complete else None
    or_close = c[or_bars[-1]] if or_complete else None

    # relative volume against the same time of day in earlier sessions
    slot = minute_of_day(t[i])
    cum_today = sum(v[k] for k in day_idx)
    sessions: dict[int, list[int]] = {}
    for k in range(first):
        sessions.setdefault(day_key(t[k]), []).append(k)
    past = sorted(sessions)[-rvol_sessions:]
    cums, slots = [], []
    for d in past:
        ks = sessions[d]
        if not ks or minute_of_day(t[ks[0]]) != OPEN_MIN:
            continue                       # a session missing its opening bars cannot be compared
        cums.append(sum(v[k] for k in ks if minute_of_day(t[k]) <= slot))
        same = [v[k] for k in ks if minute_of_day(t[k]) == slot]
        if same:
            slots.append(same[0])
    rvol = cum_today / (sum(cums) / len(cums)) if cums and sum(cums) > 0 else None
    rvol_bar = v[i] / (sum(slots) / len(slots)) if slots and sum(slots) > 0 else None

    rng = h[i] - lo[i]
    body = abs(c[i] - o[i])
    # candle structure is read inside TODAY's session only: an intraday level or stop must never
    # reach back across the overnight gap into the previous session's candles
    prev3 = list(range(max(first, i - 3), i))
    swing5 = list(range(max(first, i - 4), i + 1))
    hh_hl = (i - 2 >= first and h[i] > h[i - 1] > h[i - 2] and lo[i] > lo[i - 1] > lo[i - 2])
    lh_ll = (i - 2 >= first and h[i] < h[i - 1] < h[i - 2] and lo[i] < lo[i - 1] < lo[i - 2])

    # 15-minute trend from the same bars
    b15 = aggregate(bars, 15)
    c15 = [b[4] for b in b15]
    e20_15 = ema(c15, 20)
    trend15 = None
    if len(c15) >= 22 and e20_15[-1] is not None and e20_15[-2] is not None:
        up = c15[-1] > e20_15[-1] and e20_15[-1] >= e20_15[-2]
        dn = c15[-1] < e20_15[-1] and e20_15[-1] <= e20_15[-2]
        trend15 = 1 if up else -1 if dn else 0

    snap = {
        "bars": n, "t": t[i], "o": o[i], "h": h[i], "l": lo[i], "c": c[i], "v": v[i],
        "today_bars": len(day_idx), "day_open": day_open, "day_high": max(h[k] for k in day_idx),
        "day_low": min(lo[k] for k in day_idx),
        "ret_open_pct": _r((c[i] / day_open - 1) * 100 if day_open else None),
        "ema9": _r(e9[i]), "ema20": _r(e20[i]), "ema50": _r(e50[i]), "ema200": _r(e200[i]),
        "vwap": _r(vw[i]), "supertrend": _r(st_line[i]), "st_dir": st_dir[i],
        "adx": _r(ax[i], 2), "pdi": _r(pdi[i], 2), "mdi": _r(mdi[i], 2),
        "rsi": _r(rs[i], 2), "macd": _r(ml[i]), "macd_signal": _r(msig[i]), "macd_hist": _r(mh[i]),
        "macd_hist_prev": _r(mh[i - 1]) if i >= 1 else None,
        "roc5": _r(rc[i], 3), "stochrsi_k": _r(sk[i], 3), "stochrsi_d": _r(sd[i], 3),
        "atr": _r(at[i]), "bb_up": _r(bu[i]), "bb_mid": _r(bm[i]), "bb_low": _r(bl[i]),
        "obv_slope": _r(ob[i] - ob[i - 5]) if i >= 5 else None,
        "vol_ma20": _r(vma[i - 1]) if i >= 1 else None,
        "vol_ratio": _r(v[i] / vma[i - 1], 3) if i >= 1 and vma[i - 1] else None,
        "rvol": _r(rvol, 3), "rvol_bar": _r(rvol_bar, 3), "rvol_sessions": len(cums),
        "avg_bar_volume": _r(sum(v[max(0, i - 19): i + 1]) / len(v[max(0, i - 19): i + 1])),
        "body_pct": _r(body / rng, 3) if rng > 0 else 0.0,
        "close_pos": _r((c[i] - lo[i]) / rng, 3) if rng > 0 else 0.5,
        "hh_hl": hh_hl, "lh_ll": lh_ll,
        "prev3_high": max(h[k] for k in prev3) if prev3 else None,
        "prev3_low": min(lo[k] for k in prev3) if prev3 else None,
        "swing_high": max(h[k] for k in swing5), "swing_low": min(lo[k] for k in swing5),
        "pdh": pdh, "pdl": pdl, "pdc": pdc, "gap_pct": _r(gap_pct, 3),
        "or_complete": or_complete, "or_high": or_high, "or_low": or_low, "or_close": or_close,
        "trend15": trend15,
    }

    # bars since the opening range, for "no reversal" and "gap intact" checks
    after_or = [k for k in day_idx if minute_of_day(t[k]) >= OPEN_MIN + 15]
    snap["after_or_min_close"] = min(c[k] for k in after_or) if after_or else None
    snap["after_or_max_close"] = max(c[k] for k in after_or) if after_or else None
    snap["day_low_after_or"] = min(lo[k] for k in after_or) if after_or else None
    snap["day_high_after_or"] = max(h[k] for k in after_or) if after_or else None

    if news_epoch is not None:
        before = [k for k in range(n) if t[k] + 300 <= news_epoch][-3:]
        snap["pre_news_bars"] = len(before)
        snap["pre_news_high"] = max(h[k] for k in before) if len(before) == 3 else None
        snap["pre_news_low"] = min(lo[k] for k in before) if len(before) == 3 else None
        since = [k for k in range(n) if t[k] + 300 > news_epoch]
        snap["bars_since_news"] = len(since)
        snap["since_news_ret_pct"] = (_r((c[i] / c[before[-1]] - 1) * 100, 3) if before else None)
    return snap


def series_tail(bars: Sequence[tuple], k: int) -> dict:
    """The last k bars with VWAP and EMA20, for the pullback state machine (NEWS-04)."""
    if not bars:
        return {"t": [], "o": [], "h": [], "l": [], "c": [], "v": [], "vwap": [], "ema20": [], "ema9": []}
    t = [int(b[0]) for b in bars]
    h = [float(b[2]) for b in bars]
    lo = [float(b[3]) for b in bars]
    c = [float(b[4]) for b in bars]
    v = [float(b[5]) for b in bars]
    vw = session_vwap(t, h, lo, c, v)
    e20, e9 = ema(c, 20), ema(c, 9)
    s = slice(max(0, len(bars) - k), len(bars))
    return {"t": t[s], "o": [float(b[1]) for b in bars][s], "h": h[s], "l": lo[s], "c": c[s], "v": v[s],
            "vwap": vw[s], "ema20": e20[s], "ema9": e9[s]}
