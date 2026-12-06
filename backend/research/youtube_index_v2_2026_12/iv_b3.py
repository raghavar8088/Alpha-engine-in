"""Index option buying, Version 2, batch 3 (4-6 Dec 2026): the strategies found by the second, wider YouTube search
(registry/search_S6.json, picks in catalogue/picks_S6.tsv), coded on the recorded NIFTY option chain exactly as batch 2
(iv_opt.py): index-chart rules decided minute by minute on the recorder's own NIFTY prints with the candles known closed
at that minute, premium-chart rules on the contract's own quotes; every order decided at minute t fills at the next
recorded minute, buys at the ask, sales at the bid. Rules are in iv_spec_b3.json (E = stated in the video, I = inferred,
A = our assumption so the rule can run); this file is the code of those rules, version v1.

iv_opt.CONTEXT imports this file's CTX_FN; iv_strategies registers its records (B3_META).
"""

from __future__ import annotations

import numpy as np

import yc_ind as I
import ze_more9 as X9
import ze_opt as O
from iv_opt import (B2_LAST_ENTRY, MIN_RISK_FRAC, OPT_STEP, T, _atm, _atm_leg, _bar_at, _bars, _closed_today, _first,
                    _ibars, _idx, _ist_min, _key, _leg, _legs_of, _mids, _minute_vol, _pick, _row_from, _series,
                    _session_vwap_bars, _spot_exit, _unit, ask, bid, mid)
from yc_common import ctx, sig
from yc_engine import XExits
from ze_common import sorted_out
from ze_more4 import _cached, _fin  # noqa: F401


# ── shared helpers of batch 3 ────────────────────────────────────────────────────────────────────────────────────────

def _prev_hlc(days, di, min_prints: int = 200):
    """The previous recorded session's NIFTY (high, low, close) from its prints (the close = its last print), or None
    when that session is not the one just before (a recording gap) or has too few prints."""
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    sp = np.asarray(prev.spot, float)
    sp = sp[np.isfinite(sp)]
    if len(sp) < min_prints:
        return None
    return float(sp.max()), float(sp.min()), float(sp[-1])


def _classic(H, L, C) -> dict:
    """Classic floor pivots of a previous session's high, low and close."""
    P = (H + L + C) / 3.0
    return {"P": P, "R1": 2 * P - L, "S1": 2 * P - H, "R2": P + (H - L), "S2": P - (H - L),
            "R3": H + 2 * (P - L), "S3": L - 2 * (H - P)}


def _cpr(H, L, C):
    """Central pivot range: (pivot, bottom, top) - the bottom and top are BC = (H + L) / 2 and TC = 2P - BC, ordered."""
    P = (H + L + C) / 3.0
    bc = (H + L) / 2.0
    tc = 2 * P - bc
    return P, min(bc, tc), max(bc, tc)


def _camarilla(H, L, C) -> dict:
    """Camarilla levels R1-R4 / S1-S4 (C +- (H - L) x 1.1 / 12, 6, 4, 2) and R5 / S5 (R5 = H / L x C)."""
    r = H - L
    out = {}
    for n, k in ((1, 12.0), (2, 6.0), (3, 4.0), (4, 2.0)):
        out[f"R{n}"] = C + r * 1.1 / k
        out[f"S{n}"] = C - r * 1.1 / k
    if L > 0:
        out["R5"] = H / L * C
        out["S5"] = C - (out["R5"] - C)
    return out


def _wma(x, n: int) -> np.ndarray:
    """Weighted moving average (weights 1..n, the newest heaviest); NaN until n values."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    w = np.arange(1, n + 1, dtype=float)
    for i in range(n - 1, len(x)):
        seg = x[i - n + 1:i + 1]
        if np.isfinite(seg).all():
            out[i] = float(seg @ w / w.sum())
    return out


def _cci(b, n: int = 20) -> np.ndarray:
    """Commodity Channel Index of bars b: (typical price - its n SMA) / (0.015 x mean absolute deviation)."""
    tp = (np.asarray(b.h, float) + np.asarray(b.l, float) + np.asarray(b.c, float)) / 3.0
    out = np.full(len(tp), np.nan)
    for i in range(n - 1, len(tp)):
        seg = tp[i - n + 1:i + 1]
        m_ = seg.mean()
        md = np.abs(seg - m_).mean()
        if md > 0:
            out[i] = (tp[i] - m_) / (0.015 * md)
    return out


def _donchian(b, n: int):
    """Donchian channel of the n bars BEFORE each bar (upper, lower): a close above upper[j] is a new n-bar high."""
    return I.prior_highest(np.asarray(b.h, float), n), I.prior_lowest(np.asarray(b.l, float), n)


def _orb(day, minutes: int):
    """The opening range of the day's first `minutes` (from 09:15): (high, low, the snapshot at which it is known
    closed), or None (not yet closed, or the day's first bar does not start at 09:15)."""
    o, h, l, c, dec, start = _ibars(day, minutes)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    return float(h[0]), float(l[0]), int(dec[0])


def _break_after(day, d, side, lvl, until_ist: int | None = None):
    """The first snapshot after d whose NIFTY print is beyond lvl (above for side +1, below for -1), no later than the
    IST minute until_ist (inclusive) and before B2_LAST_ENTRY; None if none (yet)."""
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or (until_ist is not None and int(ist[i]) > until_ist):
            return None
        s = float(day.spot[i])
        if np.isfinite(s) and side * (s - lvl) > 0:
            return i
    return None


def _next_close(bars, n_from, cond):
    """The decision snapshot of the first closed bar after position n_from of a _closed_today list whose bar index j
    satisfies cond(j); None if none (yet)."""
    return next((d for j, d in bars[n_from + 1:] if cond(j)), None)


def _place2(sid):
    """iv_opt._place2 with the bar fix: a decision or exit minute without this contract's quote acts on its next quote;
    the minute's ROW is mapped to the 1-minute BAR that holds it (_bar_at - they differ after the recorder took two
    snapshots inside one minute); leg["stop_dist"]: a stop that many premium points under the fill (sized on it);
    leg["t_half"]: half booked after that minute, the rest's stop then at the entry. Otherwise _place2's disaster stop
    (leg["frac"] of the premium, default half) sized on leg["risk_frac"]."""
    def fn(m, B, p, cache):
        b = B[1]
        out = []
        for leg in _legs_of(p, sid, m):
            j = _row_from(m, leg["t"])
            if j < 0 or j + 1 >= len(m.t) or int(m.day[j]) != m.n_days - 1:
                continue
            jb = _bar_at(b, j)
            px = float(b.c[jb])
            if leg.get("stop_dist"):
                sd_ = float(leg["stop_dist"])
                stop, info = px - sd_, {"risk_unit": sd_, "stop_dist": sd_}
            else:
                stop = px * (1 - float(leg.get("frac") or 0.5))
                info = {"risk_unit": max(px * float(leg.get("risk_frac") or 0.3), 0.05)}
            out.append(sig(b, jb, 1, stop, sid.replace("-", "") + "_" + ("CE" if m.contract[2] == "C" else "PE"), info=info))
        return sorted_out(out)

    def ex(m, B, p, cache):
        b = B[1]
        flag = np.zeros(len(b.c), bool)
        half = np.zeros(len(b.c), bool)
        for leg in _legs_of(p, sid, m):
            for key, arr in (("t_out", flag), ("t_half", half)):
                if leg.get(key) is not None:
                    j = _row_from(m, leg[key])
                    if j >= 0:
                        arr[_bar_at(b, j)] = True
        kw = {"partial_flag": (b, half, np.zeros(len(b.c), bool))} if half.any() else {}
        return XExits(target_r=None, xbars=b, xlong=flag, xshort=np.zeros(len(b.c), bool), **kw)
    return fn, ex


def _place3(sid, target_abs=None, trail=None, partial_be=True, partial_at_r=None):
    """_place2 plus the rules a video states on the option's own price: per leg "stop_frac" (a stop that fraction of the
    fill below it), "target_frac" (a target that fraction above the fill), "stop_dist" (points below the fill); for the
    whole strategy target_abs (a target that many premium points above the fill) and trail (an engine trail on the
    premium, e.g. ("dist_frac", start, dist)) and partial_at_r (half booked that many risks above the fill, e.g. 2.0 with
    a 30% stop = +60%; partial_be then moves the rest's stop to the entry). Legs with neither stop key keep _place2's
    disaster stop (half the premium) and are sized on risk_frac."""
    def fn(m, B, p, cache):
        b = B[1]
        out = []
        for leg in _legs_of(p, sid, m):
            j = _row_from(m, leg["t"])
            if j < 0 or j + 1 >= len(m.t) or int(m.day[j]) != m.n_days - 1:
                continue
            jb = _bar_at(b, j)                         # the bar holding row j (rows and bars differ after a doubled minute)
            px = float(b.c[jb])
            if leg.get("stop_dist"):
                sd_ = float(leg["stop_dist"])
                stop, info = px - sd_, {"risk_unit": sd_, "stop_dist": sd_}
            elif leg.get("stop_frac"):
                sf = float(leg["stop_frac"])
                stop, info = px * (1 - sf), {"risk_unit": max(px * sf, 0.05), "stop_frac": sf}
            else:
                stop = px * (1 - float(leg.get("frac") or 0.5))
                info = {"risk_unit": max(px * float(leg.get("risk_frac") or 0.3), 0.05)}
            if leg.get("target_frac"):
                info["target_frac"] = float(leg["target_frac"])
            out.append(sig(b, jb, 1, stop, sid.replace("-", "") + "_" + ("CE" if m.contract[2] == "C" else "PE"), info=info))
        return sorted_out(out)

    def ex(m, B, p, cache):
        b = B[1]
        flag = np.zeros(len(b.c), bool)
        half = np.zeros(len(b.c), bool)
        lvl = np.full(len(b.c), np.nan)
        legs = _legs_of(p, sid, m)
        for leg in legs:
            for key, arr in (("t_out", flag), ("t_half", half)):
                if leg.get(key) is not None:
                    j = _row_from(m, leg[key])
                    if j >= 0:
                        arr[_bar_at(b, j)] = True
        for leg in legs:                               # a stepped premium trail (leg "step_trail" = (step, first stop fraction)):
            if not leg.get("step_trail"):              # each full step the premium has risen above the decision minute's price
                continue                               # lifts the stop by one step (stop at cost after one step, and so on)
            j = _row_from(m, leg["t"])
            if j < 0:
                continue
            j0 = _bar_at(b, j)
            r1 = _row_from(m, leg["t_out"]) if leg.get("t_out") is not None else -1
            j1 = _bar_at(b, r1) if r1 >= 0 else len(b.c) - 1
            step, sf = (float(x) for x in leg["step_trail"])
            base = float(b.c[j0])
            if not (base > 0):
                continue
            hi = -np.inf
            for jj in range(j0 + 1, min(j1, len(b.c) - 1) + 1):
                hi = max(hi, float(b.h[jj]))
                k = int(np.floor((hi / base - 1.0) / step + 1e-9))
                if k >= 1:
                    lvl[jj] = base * (1.0 - sf + step * k)
        kw = {"partial_flag": (b, half, np.zeros(len(b.c), bool))} if half.any() else {}
        tr = trail
        if tr is None and np.isfinite(lvl).any():
            tr = ("level", b, lvl, np.full(len(b.c), np.nan))
        return XExits(target_r=None, target_abs=target_abs, trail=tr, partial_be=partial_be, partial_at_r=partial_at_r,
                      xbars=b, xlong=flag, xshort=np.zeros(len(b.c), bool), **kw)
    return fn, ex


def _prem_key(day, i_in, side, aim, exp_i=0):
    """The call (side +1) or put (-1) of the exp_i weekly expiry whose mid at snapshot i_in is nearest `aim` rupees
    (among the recorded strikes, ATM +-12), or None."""
    if len(day.exp) <= exp_i:
        return None
    cp = "C" if side > 0 else "P"
    best, bd = None, np.inf
    for key in day.q:
        if key[0] != day.exp[exp_i] or key[2] != cp:
            continue
        mm = mid(day, key, i_in)
        if np.isfinite(mm) and mm > 0 and abs(mm - aim) < bd:
            best, bd = key, abs(mm - aim)
    return best


def _leg_key(ctx_, picks, sid, day, key, i_in, i_out, risk_pts, **extra):
    """Buys contract `key`, decided at snapshot i_in (it fills at the next recorded minute at the ask); sized as _atm_leg
    on risk_pts index points unless extra carries a premium stop for _place3."""
    if key is None:
        return None
    a = ask(day, key, i_in)
    if not np.isfinite(a) or a <= 0:
        return None
    rf = min(max(0.5 * float(risk_pts) / a, MIN_RISK_FRAC), 1.0)
    if extra.get("i_half") is not None:
        extra["t_half"] = int(day.t[extra.pop("i_half")])
    else:
        extra.pop("i_half", None)
    _leg(ctx_, picks, sid, day, key, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.5, risk_frac=rf, **extra)
    return key


def _prem_exit(day, key, i_in, sf, step=None):
    """The snapshot at which the option's mid first falls to its premium stop: sf below the fill (the ask a minute after
    the decision at i_in), lifted to (1 - sf + step x k) of the decision minute's mid once the mid has gained k full
    steps (step None: a fixed stop) - _place3's stop_frac and step_trail. Lets a strategy know it is flat again."""
    if key is None or i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    base = mid(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    stop, hi = fill * (1.0 - sf), -np.inf
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if not np.isfinite(mm):
            continue
        if mm <= stop:
            return x
        if step and np.isfinite(base) and base > 0:
            hi = max(hi, mm)
            k = int(np.floor((hi / base - 1.0) / step + 1e-9))
            if k >= 1:
                stop = max(stop, base * (1.0 - sf + step * k))
    return None


def _pivot_levels(days, di):
    """Classic pivots of the previous recorded session (None when that session is missing)."""
    prev = _prev_hlc(days, di)
    return None if prev is None else _classic(*prev)


def _atr_trail(b, n: int = 21, mult: float = 3.0):
    """ATR trailing stop line (Wilder ATR n x mult on closes) and its phase per bar (+1 green, below price; -1 red,
    above): it ratchets while closes stay on one side and jumps to the other side of price on a close through it."""
    a = I.atr(b, n)
    c = np.asarray(b.c, float)
    S, ph = np.full(len(c), np.nan), np.zeros(len(c), int)
    for t in range(1, len(c)):
        if not np.isfinite(a[t]):
            continue
        off, p = mult * float(a[t]), S[t - 1]
        if not np.isfinite(p):
            S[t] = c[t] - off
        elif c[t] > p and c[t - 1] > p:
            S[t] = max(p, c[t] - off)
        elif c[t] < p and c[t - 1] < p:
            S[t] = min(p, c[t] + off)
        elif c[t] > p:
            S[t] = c[t] - off
        else:
            S[t] = c[t] + off
        ph[t] = 1 if c[t] > S[t] else -1
    return S, ph


def _willr(b, n: int = 14) -> np.ndarray:
    """Williams %R: (highest high - close) / (highest high - lowest low) x -100 over n bars."""
    hh, ll = I.highest(np.asarray(b.h, float), n), I.lowest(np.asarray(b.l, float), n)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where(hh > ll, (hh - np.asarray(b.c, float)) / (hh - ll) * -100.0, -50.0)
    return np.where(np.isfinite(hh) & np.isfinite(ll), out, np.nan)


def _leg_atm(ctx_, picks, sid, day, i_in, side, i_out, risk_pts, itm=0, exp_i=0, **extra):
    """_atm_leg with a choice of expiry (exp_i 1 = the next weekly expiry) and of strike depth (itm > 0 in the money,
    itm < 0 out of the money, in strikes of 50): buys the option decided at snapshot i_in."""
    if exp_i == 0:
        return _atm_leg(ctx_, picks, sid, day, i_in, side, i_out, risk_pts, itm=itm, **extra)
    cp = "C" if side > 0 else "P"
    k = _key(day, _atm(day, i_in) - side * OPT_STEP * itm, cp, exp_i)
    if k is None:
        return None
    a = ask(day, k, i_in)
    if not np.isfinite(a) or a <= 0:
        return None
    rf = min(max(0.5 * float(risk_pts) / a, MIN_RISK_FRAC), 1.0)
    if extra.get("i_half") is not None:
        extra["t_half"] = int(day.t[extra.pop("i_half")])
    else:
        extra.pop("i_half", None)
    _leg(ctx_, picks, sid, day, k, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.5, risk_frac=rf, **extra)
    return k


# ── ALT-01 AlgoTRONN: a 15-minute close beyond the opening range plus 0.1%, out back inside or one range further ─────
META_ALT01 = dict(sid="ALT-01", name="15-minute opening range with a 0.1% buffer: a 15-minute close above the 9:15-9:30 high x 1.001 "
                  "buys the ATM call (below the low x 0.999, the ATM put); out on a 15-minute close back inside the range or once "
                  "NIFTY has run one range width; entries to 14:29, one at a time", chan="AlgoTRONN", video="8Nx4YuRe_60",
                  tfs=(1,), limits="L3")


def _alt01_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the opening range is the first 15-minute candle (01:04) of NIFTY spot (11:47)
    if rng is None:
        return
    H, L, d0 = rng
    W = H - L
    if not W > 0:
        return
    o, h, l, c, dec, start = _ibars(day, 15)
    busy = -1
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 15):         # completed candles only (10:04); entries 9:30-14:29 (08:07)
            break
        if d <= busy:                                  # one position at a time (23:01); a new entry after an exit (04:11)
            continue
        side = 1 if c[j] > H * 1.001 else -1 if c[j] < L * 0.999 else 0   # a close, not a touch (05:58), 0.1% beyond (15:01)
        if not side:
            continue
        E = float(c[j])                                # the entry's NIFTY level: the signal close (A)
        i_back = None
        for k in range(j + 1, len(c)):
            if int(dec[k]) < 0:
                break
            if c[k] < H if side > 0 else c[k] > L:     # a 15-minute close back inside the range (02:52)
                i_back = int(dec[k])
                break
        i_tgt = _first(day, d, len(day.t) - 1, lambda s: side * (s - E) >= W)   # one range width from the entry (19:14)
        outs = [x for x in (i_back, i_tgt) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "ALT-01", day, d, side, i_out, abs(E - (H if side > 0 else L)))   # ATM weekly (17:06; A: spot ATM)
        busy = i_out if i_out is not None else len(day.t)


alt01, alt01_x = _place2("ALT-01")


# ── ANG-01 Angel One: the 5-minute Donchian (20) outer band broken on a close, the middle line as the trailing exit ──
META_ANG01 = dict(sid="ANG-01", name="Donchian channel (20) on NIFTY 5 minutes: a close above the previous candle's upper band buys the "
                  "ATM call (a close below the lower band, the ATM put); the middle line is the stop and trails: out on a close back "
                  "across it", chan="Angel One", video="S9SRhe6fdtI", tfs=(1,), limits="L3")


def _ang01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY (00:52), 5-minute candles (A); the previous session seeds the channel
    if int((b.off < 0).sum()) < 25:
        return
    up, lo = _donchian(b, 20)                          # the 20-candle channel (01:23) of the candles before this one
    mid = (I.highest(b.h, 20) + I.lowest(b.l, 20)) / 2.0   # the middle line as drawn at each candle (A)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or int(b.start[j]) > T(14, 40):   # entries 09:20-14:45, one position at a time (A)
            continue
        if not (_fin(up[j]) and _fin(lo[j]) and _fin(mid[j])):
            continue
        side = 1 if b.c[j] > up[j] else -1 if b.c[j] < lo[j] else 0   # a close beyond the outer band (03:03; A: on the close)
        if not side:
            continue
        i_out = _next_close(bars, n, lambda k: _fin(mid[k]) and side * (b.c[k] - mid[k]) < 0)   # stop and trail at the middle
        _atm_leg(ctx_, picks, "ANG-01", day, d, side, i_out, abs(float(b.c[j]) - float(mid[j])))   # line (03:26, 03:38)
        busy = i_out if i_out is not None else len(day.t)


ang01, ang01_x = _place2("ANG-01")


# ── AWR-01 Analyse with Rajesh: VWAP + Supertrend (50, 1.5) + MACD (5, 20, 20) on the option's own 5-minute chart ────
META_AWR01 = dict(sid="AWR-01", name="VWAP, Supertrend (50, 1.5) and MACD (5, 20, 20) on the ATM call's and put's own 5-minute charts: "
                  "in a Supertrend up-leg, the first close above VWAP with the MACD line above zero and above its signal line buys "
                  "that option; out when the Supertrend turns down",
                  chan="Analyse with Rajesh", video="zBypFrG_x4A", tfs=(5,), limits="L3")


def _awr01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(9, 15))                            # the ATM strike from NIFTY's 09:15 open, fixed for the day (A)
    if i < 0:
        return
    atm = _atm(day, i)
    for cp in "CP":                                    # the call's and the put's own charts (05:18; A: a bullish setup on each buys it)
        k = _key(day, atm, cp)
        if k is not None:
            _pick(ctx_, picks, "AWR-01", day, k, cp=cp)


def awr01(m, B, p, cache):
    info = X9._info(p, "AWR-01", m)
    if info is None:
        return []
    last = m.n_days - 1
    b = B[5]                                           # the 5-minute chart (07:00)
    cx = ctx(m, B, 5, cache)
    line, dirn = cx.supertrend(50, 1.5)                # Supertrend period 50, multiplier 1.5 (09:19)
    ml, sg, _hist = cx.macd(5, 20, 20)                 # MACD fast 5, slow 20 (09:55), signal 20 (10:02)
    vw = _cached(cache, ("iv_vwap_5",), lambda: _session_vwap_bars(m, b))   # the session VWAP of the premium (A: minute volume)
    out = []
    leg, used = 0, -1                                  # Supertrend up-legs seen; the leg already traded (one entry per leg, A)
    for j in range(1, len(b.c) - 1):
        if not _fin(line[j], line[j - 1]):
            continue
        if dirn[j] == 1 and dirn[j - 1] == -1:
            leg += 1                                   # a flip from bearish to bullish starts a leg (04:12)
        if dirn[j] != 1 or leg == 0 or used == leg:
            continue
        if int(b.day[j]) != last or int(b.ist0[j]) + 5 < T(9, 30) or int(b.ist0[j]) + 5 > T(14, 45):
            continue                                   # entries 09:30-14:45 (A)
        if not _fin(vw[j], ml[j], sg[j]):
            continue
        c = float(b.c[j])
        if c > vw[j] and c > line[j] and ml[j] > 0 and ml[j] > sg[j]:   # above VWAP and Supertrend, MACD above zero and its signal (04:07, 07:54)
            used = leg
            out.append(sig(b, j, 1, c * 0.5, "AWR01_VWAP_ST_MACD_" + info["cp"] + "E",
                           info={"risk_unit": _unit(c, c - float(line[j]))}))   # no stated stop: the flip is the exit (06:38, I)
    return sorted_out(out)


def awr01_x(m, B, p, cache):
    b = B[5]
    cx = ctx(m, B, 5, cache)
    _line, dirn = cx.supertrend(50, 1.5)
    x = np.asarray(dirn) == -1                         # out when the Supertrend turns bearish on a 5-minute close (04:26)
    return XExits(target_r=None, xbars=b, xlong=x, xshort=np.zeros(len(x), bool))   # a MACD cross alone does not exit (04:28)


# ── BTM-01 BT Money Talks 2.O: a Donchian (20) breakout with both bands stepping the same way and ADX rising, 1:1 ─────
META_BTM01 = dict(sid="BTM-01", name="Donchian (20) breakout with ADX on NIFTY 5 minutes: a new 20-candle high while the lower band "
                  "also stepped up within the last two candles and ADX (14) is 20 or more and rising buys the ATM call at the close "
                  "(the mirror, the ATM put); stop beyond the breakout candle, target 1:1; entries 09:45-14:30",
                  chan="BT Money Talks 2.O", video="5x8p8_s9aC0", tfs=(1,), limits="L3")


def _btm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (02:13) of NIFTY 50 (11:00); earlier sessions warm it (A)
    if int((b.off < 0).sum()) < 60:
        return
    up, lo = I.highest(b.h, 20), I.lowest(b.l, 20)     # Donchian 20, default settings (03:39, 18:34)
    adx, _, _ = I.adx(b, 14)                           # ADX (11:18; A: 14)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or not (T(9, 45) <= int(b.start[j]) + 5 <= T(14, 30)):   # not the first 30 minutes nor the last hour (15:40)
            continue
        if not (_fin(up[j - 1], lo[j - 1], adx[j], adx[j - 1]) and adx[j] >= 20 and adx[j] > adx[j - 1]):   # ADX 20+ (12:20), rising (11:37)
            continue
        steps_up = any(lo[k] > lo[k - 1] for k in (j, j - 1, j - 2))     # the other band steps the same way (07:38),
        steps_dn = any(up[k] < up[k - 1] for k in (j, j - 1, j - 2))     # within two candles (16:24, 17:35)
        if b.h[j] > up[j - 1] and steps_up:
            side, stop = 1, float(b.l[j])              # a break of the 20-candle high (07:04); stop beyond the candle (08:44)
        elif b.l[j] < lo[j - 1] and steps_dn:
            side, stop = -1, float(b.h[j])
        else:
            continue
        s_in = float(b.c[j])                           # entered at that candle's close (A)
        R = side * (s_in - stop)
        if not R > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, s_in + side * R)   # target 1:1, the stop's distance (09:00, 14:19)
        _atm_leg(ctx_, picks, "BTM-01", day, d, side, i_out, R)   # ATM weekly (A)
        busy = i_out if i_out is not None else len(day.t)


btm01, btm01_x = _place2("BTM-01")


# ── DDN-02 Upsurge Club: DD Nifty's call setup on 3 minutes - five conditions, a 15% premium stop trailed 15/15 ─────────
META_DDN02 = dict(sid="DDN-02", name="DD Nifty call setup on NIFTY 3 minutes: a close above the Supertrend (10, 3) with RSI (14) above "
                  "75, above the daily R1, above the Bollinger (20, 3.5) upper band and Williams %R above -10 buys the call priced "
                  "nearest Rs 250; stop 15% under the premium, lifted 15% for each 15% gained; out on a 3-minute close below the "
                  "Supertrend; up to 10 trades a day", chan="Upsurge Club", video="3yQu1sGcH2E", tfs=(1,), limits="FREE")


def _ddn02_ctx(ctx_, picks, days, di):
    day = days[di]
    piv = _pivot_levels(days, di)                      # the classic daily pivot R1 of the previous session (05:19, 09:09)
    b = _series(days, di, 3, n_prev=1)                 # 3-minute candles (06:07); NIFTY spot for the futures chart (03:03; A)
    if piv is None or int((b.off < 0).sum()) < 60:
        return
    st, dirn = I.supertrend(b, 10, 3.0)                # the Supertrend (08:57; A: 10, 3)
    r = I.rsi(b.c, 14)                                 # RSI (24:20)
    _, up, _ = I.bollinger(b.c, 20, 3.5)               # Bollinger 20, 3.5 (15:00), a close above its upper band (10:08)
    wr = _willr(b, 14)                                 # Williams %R (21:43; A: 14)
    bars = _closed_today(b)
    busy, n_tr = -1, 0
    for n, (j, d) in enumerate(bars):
        if d <= busy or n_tr >= 10 or int(b.start[j]) + 3 > B2_LAST_ENTRY:   # up to 10 trades a day (10:51), one at a time (A)
            continue
        if not _fin(st[j], r[j], up[j], wr[j]):
            continue
        if not (dirn[j] == 1 and b.c[j] > st[j] and r[j] > 75 and b.c[j] > piv["R1"] and b.c[j] > up[j] and wr[j] > -10):
            continue
        key = _prem_key(day, d, 1, 250.0)              # the call priced near Rs 250 (10:29)
        if key is None:
            continue
        i_st = _next_close(bars, n, lambda k: b.c[k] < st[k])   # out on a close below the Supertrend (10:20)
        i_pr = _prem_exit(day, key, d, 0.15, 0.15)     # a 15% stop (18:53), trailed 15 / 15 (19:20)
        outs = [x for x in (i_st, i_pr) if x is not None]
        i_out = min(outs) if outs else None
        _leg_key(ctx_, picks, "DDN-02", day, key, d, i_out, 30.0, stop_frac=0.15, step_trail=(0.15, 0.15))
        n_tr += 1
        busy = i_out if i_out is not None else len(day.t)


ddn02, ddn02_x = _place3("DDN-02")


# ── DDN-03 Upsurge Club: DD Nifty's put setup on 3 minutes - five conditions, a 20% premium stop ──────────────────────
META_DDN03 = dict(sid="DDN-03", name="DD Nifty put setup on NIFTY 3 minutes: a close below the Bollinger (20, 3) lower band with RSI "
                  "(14) under 25, below the daily S1, ADX (14) under 30 and below the Supertrend (10, 4) buys the put priced nearest "
                  "Rs 250; stop 20% under the premium; out on a 3-minute close above the Supertrend; up to 10 trades a day",
                  chan="Upsurge Club", video="3yQu1sGcH2E", tfs=(1,), limits="FREE")


def _ddn03_ctx(ctx_, picks, days, di):
    day = days[di]
    piv = _pivot_levels(days, di)                      # the daily S1 of the previous session
    b = _series(days, di, 3, n_prev=1)                 # NIFTY spot (34:17), 3 minutes (36:46)
    if piv is None or int((b.off < 0).sum()) < 60:
        return
    st, dirn = I.supertrend(b, 10, 4.0)                # Supertrend 10, 4 (34:28)
    _, _, lo = I.bollinger(b.c, 20, 3.0)               # Bollinger 20, 3 (34:41)
    r = I.rsi(b.c, 14)                                 # RSI 14 (34:51)
    adx, _, _ = I.adx(b, 14)                           # ADX 14, 14 (34:57)
    bars = _closed_today(b)
    busy, n_tr = -1, 0
    for n, (j, d) in enumerate(bars):
        if d <= busy or n_tr >= 10 or int(b.start[j]) < T(9, 18) or int(b.start[j]) + 3 > B2_LAST_ENTRY:   # after 09:20 (36:32)
            continue
        if not _fin(st[j], lo[j], r[j], adx[j]):
            continue
        if not (b.c[j] < lo[j] and r[j] < 25 and b.c[j] < piv["S1"] and adx[j] < 30 and dirn[j] == -1 and b.c[j] < st[j]):
            continue                                   # below the lower band (35:30), RSI < 25 (35:36), below S1, ADX < 30 (35:43),
        key = _prem_key(day, d, -1, 250.0)             # below the Supertrend (36:32); the put near Rs 250 (10:29; A)
        if key is None:
            continue
        i_st = _next_close(bars, n, lambda k: b.c[k] > st[k])   # out on a close above the Supertrend (36:46, 38:12)
        i_pr = _prem_exit(day, key, d, 0.20)           # a 20% stop (37:17), not trailed (38:06)
        outs = [x for x in (i_st, i_pr) if x is not None]
        i_out = min(outs) if outs else None
        _leg_key(ctx_, picks, "DDN-03", day, key, d, i_out, 30.0, stop_frac=0.20)
        n_tr += 1
        busy = i_out if i_out is not None else len(day.t)


ddn03, ddn03_x = _place3("DDN-03")


# ── DML-01 Dhan Malayalam: EMA 21 / 50 side plus a Stochastic (5, 3, 3) cross on 3 minutes, out on a close across EMA 21 ─
META_DML01 = dict(sid="DML-01", name="EMA 21 / 50 with Stochastic (5, 3, 3) on NIFTY 3 minutes: with EMA 21 above EMA 50, %K above %D "
                  "(not overbought) and a close above both EMAs buys the ATM call (the mirror, the ATM put); a re-entry needs a new "
                  "%K / %D cross; stop at the last swing low (high); out on the first close back across EMA 21",
                  chan="Dhan Malayalam", video="jj0CoYAtzp8", tfs=(1,), limits="L3")


def _dml01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=1)                 # a 3- or 5-minute chart (00:06; A: 3); the previous session warms it (A)
    if int((b.off < 0).sum()) < 80:
        return
    e21, e50 = I.ema(b.c, 21), I.ema(b.c, 50)          # EMA 21 and EMA 50 (14:25)
    K, D = I.stochastic(b, 5, 3, 3)                    # %K length 5, smoothing 3 (05:46)
    n_all = len(b.c)
    st = np.zeros(n_all, int)
    for j in range(1, n_all):
        if not _fin(e21[j], e50[j], K[j], D[j]):
            continue
        if e21[j] > e50[j] and K[j] > D[j] and K[j] < 80 and b.c[j] > max(e21[j], e50[j]):
            st[j] = 1                                  # both agree (09:04), the buy cross from below (24:06), not at the top (17:05)
        elif e21[j] < e50[j] and K[j] < D[j] and K[j] > 20 and b.c[j] < min(e21[j], e50[j]):
            st[j] = -1                                 # the sell side: %K under %D, a candle below both EMAs (10:14, 24:18; A: 20)
    bars = _closed_today(b)
    busy, need = -1, {1: False, -1: False}
    for n, (j, d) in enumerate(bars):
        if e21[j] > e50[j]:
            need[-1] = False                           # a new EMA cross arms the other side afresh (09:30)
        elif e21[j] < e50[j]:
            need[1] = False
        if d <= busy or not (T(9, 30) <= int(b.start[j]) + 3 <= T(14, 45)):   # signals 09:30-14:45, one at a time (A)
            continue
        side = int(st[j])
        if not side or st[j - 1] == side:
            continue                                   # the first close on which all of them hold
        if need[side] and not (side * (K[j - 1] - D[j - 1]) <= 0 < side * (K[j] - D[j])):
            continue                                   # a re-entry while the EMAs stay crossed needs a new %K / %D cross (19:29)
        stop = None                                    # the immediately previous swing (10:41, 13:18; A: a 2-2 fractal)
        for f in range(j - 2, 2, -1):
            if side > 0 and b.l[f] < min(b.l[f - 1], b.l[f - 2], b.l[f + 1], b.l[f + 2]):
                stop = float(b.l[f])
                break
            if side < 0 and b.h[f] > max(b.h[f - 1], b.h[f - 2], b.h[f + 1], b.h[f + 2]):
                stop = float(b.h[f])
                break
        s_in = float(b.c[j])
        if stop is None or side * (s_in - stop) <= 0:
            stop = float(b.l[j - 9:j + 1].min()) if side > 0 else float(b.h[j - 9:j + 1].max())   # (A) the last 10 candles
        if not side * (s_in - stop) > 0:
            continue
        i_stop = _spot_exit(day, d, side, stop)
        i_ema = _next_close(bars, n, lambda k: side * (b.c[k] - e21[k]) < 0)   # out on the first close across EMA 21 (11:51, 12:07)
        outs = [x for x in (i_stop, i_ema) if x is not None]
        i_out = min(outs) if outs else None
        exp_i = 1 if day.exp and day.exp[0] == day.date else 0   # next week's contract on expiry day (A)
        _leg_atm(ctx_, picks, "DML-01", day, d, side, i_out, abs(s_in - stop), exp_i=exp_i)
        need[side] = True
        busy = i_out if i_out is not None else len(day.t)


dml01, dml01_x = _place2("DML-01")


# ── DTG-01 Dhan Telugu: the first 15-minute candle's colour picks the side, its high (low) broken, 1:1 of its range ────
META_DTG01 = dict(sid="DTG-01", name="First 15-minute candle colour: a green 9:15 candle's high broken buys the ATM call, a red one's low "
                  "broken buys the ATM put (a break the other way is ignored); stop at the candle's other end, target its range "
                  "again (1:1); one trade a day, entries to 14:30", chan="Dhan Telugu", video="9VWHq6Z5f-8", tfs=(1,), limits="L3")


def _dtg01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # NIFTY 50 on 15 minutes (00:44): the first candle's high and low (01:00)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or c[0] == o[0]:
        return
    H, L = float(h[0]), float(l[0])
    R = H - L
    if not R > 0:
        return
    side = 1 if c[0] > o[0] else -1                    # green = bullish trades only (01:14), red = bearish only (01:20)
    lvl = H if side > 0 else L
    i_in = _break_after(day, int(dec[0]), side, lvl, T(14, 30))   # its high broken buys a call (03:36, 03:56), its low a put (01:43);
    if i_in is None:                                   # a break the other way is no trade, keep waiting (02:24, 02:46); to 14:30 (A)
        return
    stop = L if side > 0 else H                        # stop at the candle's other end (05:04, 05:16)
    exp_i = 1 if day.exp and day.exp[0] == day.date else 0   # next week's contract on expiry day (A)
    i_out = _spot_exit(day, i_in, side, stop, lvl + side * R)   # target the same range again, 1:1 (05:27, 06:08)
    _leg_atm(ctx_, picks, "DTG-01", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop), exp_i=exp_i)   # one a day (A)


dtg01, dtg01_x = _place2("DTG-01")


# ── EQS-01 EQUITY STAR: the first 3-minute candle's colour decides the side, its break within three candles ──────────
META_EQS01 = dict(sid="EQS-01", name="First 3-minute candle colour: a green 9:15 candle's high broken by 9:27 buys the ATM call (a red "
                  "one's low, the ATM put); the other end broken first means no trade; stop at the candle's other end, target its "
                  "own range beyond the break (1:1)", chan="EQUITY STAR", video="a1jxM8ZA5I0", tfs=(1,), limits="L3")


def _eqs01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 3)            # the 3-minute chart (02:32), NIFTY 50 spot (07:14)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    H1, L1 = float(h[0]), float(l[0])                  # the first candle's high and low (03:30)
    R = H1 - L1
    if not (0 < R <= 100) or c[0] == o[0]:             # a big first candle is avoided (05:12; A: over 100 points)
        return
    side = 1 if c[0] > o[0] else -1                    # green = buy side (03:49), red = sell side (04:14)
    lvl, other = (H1, L1) if side > 0 else (L1, H1)
    ist = _ist_min(day)
    for i in range(int(dec[0]) + 1, len(day.t)):
        if int(ist[i]) > T(9, 27):                     # the trigger within 1-3 candles: 09:18-09:27 (17:12)
            return
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - lvl) > 0:                       # the break of the high buys the ATM call (03:55, 09:15); the low, the put (09:21)
            tgt = lvl + side * R                       # target 1:1 of the range, set and left (08:03, 14:13)
            i_out = _spot_exit(day, i, side, other, tgt)   # stop at the candle's other end (07:48, 04:21)
            _atm_leg(ctx_, picks, "EQS-01", day, i, side, i_out, abs(s - other))
            return                                     # one trade a day (A)
        if side * (s - other) < 0:
            return                                     # the wrong side broken first: no trade (15:09)


eqs01, eqs01_x = _place2("EQS-01")


# ── HPL-01 HOLD with Priyank Live: the first 15-minute candle's immediate fakeout, traded against the breakout ───────
META_HPL01 = dict(sid="HPL-01", name="First 15-minute candle fakeout: after a 15-minute close above the 9:15-9:30 high, a close back below "
                  "that breakout candle's low within the next two candles buys the ATM put at the next open (the mirror buys the ATM "
                  "call); stop at the fakeout extreme, target the breakout candle's range, no trade when the range's far side is "
                  "under 1:1", chan="HOLD with Priyank Live", video="1Y0j0-khWJ4", tfs=(1,), limits="L3")


def _hpl01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # range and signals on the 15-minute chart (44:28)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    RH, RL = float(h[0]), float(l[0])                  # the 09:15-09:30 candle's high and low (07:50)
    best = None                                        # the earliest known setup: (decision snapshot, side, B, confirming candle)
    for sb in (1, -1):                                 # sb: the breakout's direction; the trade goes the other way
        lvl = RH if sb > 0 else RL
        B = None
        for j in range(1, len(c)):
            if int(dec[j]) < 0:
                break
            if sb * (c[j] - lvl) > 0:
                B = j                                  # the first 15-minute close beyond the range (04:37, A)
                break
        if B is None:
            continue
        for k in (B + 1, B + 2):                       # the next candle or the one after (09:52, 10:50)
            if k >= len(c) or int(dec[k]) < 0:
                break                                  # not closed yet
            back = c[k] < l[B] if sb > 0 else c[k] > h[B]      # a close beyond the breakout candle's other end, not a wick (17:29)
            inside = sb * (c[k] - lvl) < 0             # and back inside the range (04:15, skeptic)
            if back and inside:
                if best is None or int(dec[k]) < best[0]:
                    best = (int(dec[k]), -sb, B, k)
                break
    if best is None:
        return
    d, side, B, k = best
    if int(_ist_min(day)[d]) > T(14, 30):              # no new entry after 14:30 (A)
        return
    E = float(c[k])                                    # the entry at the next candle's open (17:15): read as this close (A)
    S = float(h[B:k + 1].max()) if side < 0 else float(l[B:k + 1].min())   # stop at the fakeout extreme (10:57, 18:03, I)
    R = side * (E - S)
    far = RL if side < 0 else RH                       # the range's far side (11:25)
    if not R > 0 or side * (far - E) < R:              # under 1:1 to the far side: no trade that day (14:28)
        return
    t1 = E + side * float(h[B] - l[B])                 # target 1:1 = the breakout candle's range (11:10); all out there (A)
    i_out = _spot_exit(day, d, side, S, t1)
    _atm_leg(ctx_, picks, "HPL-01", day, d, side, i_out, R)   # ATM weekly (A); one trade a day (A: the second side not traded)


hpl01, hpl01_x = _place2("HPL-01")


# ── JRC-01 Jesse Rogers | Casper Trading: the first 5-minute candle broken on a close, retested, entered on the close ─
META_JRC01 = dict(sid="JRC-01", name="First 5-minute candle break and retest: after a 5-minute close beyond the 9:15 candle's high "
                  "(low), a later candle that trades back to that level but closes beyond it buys the ATM call (put) on its close; "
                  "stop just beyond the first candle's midpoint, target twice the risk; one trade a day",
                  chan="Jesse Rogers | Casper Trading", video="q0oAwBKDuFg", tfs=(1,), limits="L3")


def _jrc01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute chart only (00:46)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    H, L = float(h[0]), float(l[0])                    # the first candle's high and low at the open (00:34, 00:53, 01:09)
    M = (H + L) / 2.0                                  # its midpoint (02:04)
    brk = 0
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 25):         # entries to 14:30 (A)
            return
        if brk:
            if brk > 0 and l[j] <= H and c[j] > H or brk < 0 and h[j] >= L and c[j] < L:
                side = brk                             # the retest: back to the level, closing beyond it (01:26, 01:31)
                s_in = float(c[j])                     # entered at the retest candle's close (01:52, 03:02)
                stop = M - 2.0 if side > 0 else M + 2.0   # just beyond the midpoint (02:37; A: 2 points)
                R = side * (s_in - stop)
                if not R > 0:
                    return
                ek = 1 if day.exp and day.exp[0] == day.date and int(start[j]) + 5 > T(13, 0) else 0   # expiry day after 13:00: next week's (A)
                i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * R)   # a fixed 2:1 (02:42)
                _leg_atm(ctx_, picks, "JRC-01", day, d, side, i_out, R, exp_i=ek)
                return                                 # one trade a day (A)
            if L <= c[j] <= H:
                brk = 0                                # closed back inside before a retest: wait for a new break (A)
                continue
        if c[j] > H:
            brk = 1                                    # a close through a level (01:18)
        elif c[j] < L:
            brk = -1


jrc01, jrc01_x = _place2("JRC-01")


# ── LMN-01 Lemonn: the first 3-minute candle broken outside the 34 EMA band of highs and lows ─────────────────────────
META_LMN01 = dict(sid="LMN-01", name="First 3-minute candle with a 34 EMA band (EMA of highs, EMA of lows): its high broken while NIFTY "
                  "is above the upper band buys the ATM call (its low broken below the lower band, the ATM put); stop at the candle's "
                  "other end, to cost at 0.75 of the risk, target 1:2, out on a 3-minute close back across the band; 09:18-10:15",
                  chan="Lemonn", video="IizE8lSGDZc", tfs=(1,), limits="L3")


def _lmn01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=1)                 # NIFTY 3 minutes (04:08); the previous session seeds the band (A)
    if int((b.off < 0).sum()) < 60:
        return
    U, Lb = I.ema(b.h, 34), I.ema(b.l, 34)             # the upper band, EMA 34 of highs (04:23); the lower, EMA 34 of lows (04:39)
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return
    jF, dF = bars[0]                                   # the first candle, 09:15-09:18 (05:50)
    H, L = float(b.h[jF]), float(b.l[jF])
    R = H - L                                          # the risk is the candle's range (07:02), a big one still taken (10:18)
    if not R > 0:
        return
    ist = _ist_min(day)
    busy, done, k = -1, set(), 0
    for i in range(dF + 1, len(day.t)):
        if int(ist[i]) > T(10, 15):                    # the time slot 9:15-10:15 (12:06)
            return
        while k + 1 < len(bars) and bars[k + 1][1] <= i:
            k += 1                                     # the latest 3-minute candle known closed at this print
        s = float(day.spot[i])
        if i <= busy or not np.isfinite(s):
            continue
        j = bars[k][0]
        side = 1 if (s > H and s > U[j]) else -1 if (s < L and s < Lb[j]) else 0   # inside the band: no trade (05:32)
        if not side or side in done:                   # one long and one short a day at most (A)
            continue
        E = H if side > 0 else L                       # the break of the high buys a call (06:10), of the low a put (10:18)
        st, tgt, i_px = E - side * R, E + 2 * side * R, None   # stop at the candle's other end (06:23), 1:2 (06:41, 09:09)
        for x in range(i + 1, len(day.t)):
            sx = float(day.spot[x])
            if not np.isfinite(sx):
                continue
            if side * (sx - st) <= 0 or side * (sx - tgt) >= 0:
                i_px = x
                break
            if side * (sx - E) >= 0.75 * R:            # stop to cost (07:44, 07:47; A: at 0.75 of the risk)
                st = E
        i_band = next((d for jj, d in bars if d > i and (b.c[jj] < Lb[jj] if side > 0 else b.c[jj] > U[jj])), None)   # (10:54)
        outs = [x for x in (i_px, i_band) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "LMN-01", day, i, side, i_out, abs(s - (E - side * R)))   # ATM weekly (A)
        done.add(side)
        busy = i_out if i_out is not None else len(day.t)


lmn01, lmn01_x = _place2("LMN-01")


# ── LTB-01 The Live Trade Bull: Renko (box 20, on 5-minute closes) crossing its EMA 5 ─────────────────────────────────
META_LTB01 = dict(sid="LTB-01", name="Renko on NIFTY (traditional box of 20 points, built on 5-minute closes) with EMA 5: a green brick "
                  "closing above EMA 5 after a brick at or below it buys the ATM call (a red one closing below, the ATM put); stop "
                  "20 NIFTY points; out when a brick closes back across EMA 5", chan="The Live Trade Bull", video="TFyVBccbqiM",
                  tfs=(1,), limits="L3")


def _ltb01_bricks(closes, box: float):
    """Traditional Renko bricks of a close series: (position of the close that completed it, brick close, +1 / -1). The
    first close, rounded to the box, anchors the bricks (A); a reversal needs two boxes."""
    out = []
    lo = hi = None
    for i, x in enumerate(closes):
        x = float(x)
        if not np.isfinite(x):
            continue
        if lo is None:
            lo = hi = round(x / box) * box             # the anchor (A)
            continue
        while True:                                    # the last brick is [lo, hi]: a new one needs a close a full box beyond
            if x >= hi + box:                          # its top (up) or its bottom (down) - a reversal is two boxes
                lo, hi, up = hi, hi + box, 1
            elif x <= lo - box:
                lo, hi, up = lo - box, lo, -1
            else:
                break
            out.append((i, hi if up > 0 else lo, up))
    return out


def _ltb01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute timeframe (03:26); two earlier sessions build the bricks (A)
    if int((b.off < 0).sum()) < 60:
        return
    bars = _closed_today(b)
    known = int(np.flatnonzero(b.off == 0)[0]) + len(bars) if bars else int((b.off < 0).sum())
    bricks = _ltb01_bricks(b.c[:known], 20.0)          # a traditional Renko of box 20 on NIFTY (01:47, 02:10)
    if len(bricks) < 8:
        return
    bc = np.array([x[1] for x in bricks], float)
    e5 = I.ema(bc, 5)                                  # EMA 5 of the brick closes (03:13)
    dec_of = {j: d for j, d in bars}
    busy = -1
    for n in range(1, len(bricks)):
        j, close, dirn = bricks[n]
        d = dec_of.get(j)
        if d is None or d <= busy or not (_fin(e5[n]) and _fin(e5[n - 1])):
            continue
        if not (T(9, 20) <= int(b.start[j]) + 5 <= T(14, 30)):   # entries 09:20-14:30 (A)
            continue
        side = 0
        if dirn > 0 and close > e5[n] and bc[n - 1] <= e5[n - 1]:
            side = 1                                   # a green brick closing above EMA 5 (03:48, 04:58)
        elif dirn < 0 and close < e5[n] and bc[n - 1] >= e5[n - 1]:
            side = -1                                  # a red brick closing below it (07:09)
        if not side:
            continue
        E = float(b.c[j])                              # NIFTY at the brick's completion (A)
        i_stop = _spot_exit(day, d, side, E - 20.0 * side)   # stop 20 points (05:56)
        i_x = next((dec_of[bricks[m][0]] for m in range(n + 1, len(bricks))
                    if bricks[m][0] in dec_of and dec_of[bricks[m][0]] > d and _fin(e5[m])
                    and side * (bc[m] - e5[m]) < 0), None)   # a brick closing back across EMA 5 (04:05, 07:59)
        outs = [x for x in (i_stop, i_x) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "LTB-01", day, d, side, i_out, 20.0)   # ATM weekly (A)
        busy = i_out if i_out is not None else len(day.t)


ltb01, ltb01_x = _place2("LTB-01")


# ── MBL-01 Market Breakout Live: the expiry-day hero-zero - a Rs 20-30 call-and-put pair at 14:00, out at double ───────
META_MBL01 = dict(sid="MBL-01", name="Expiry-day hero-zero pair: on NIFTY's weekly expiry day from 14:00 buy a call and a put whose "
                  "premiums total Rs 20-30 (the ATM pair if it fits, else the pair 50, 100, ... points out of the money on each "
                  "side); no stop - the premium is the risk; both sold when their combined value doubles, else at the close; "
                  "one pair a day", chan="Market Breakout Live", video="PpkcgSNT1b8", tfs=(1,), limits="L3")


def _mbl01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # expiry day only (01:39), NIFTY's weekly expiry (05:26)
        return
    i0, i1 = _idx(day, T(14, 0)), _idx(day, T(14, 30))
    if i0 < 0:
        return
    i1 = i1 if i1 >= 0 else len(day.t) - 1
    for x in range(i0, i1 + 1):                        # from about 14:00 (01:44, 02:32); re-checked each minute to 14:30 (A)
        if x + 2 >= len(day.t):
            return
        K = _atm(day, x)
        pair = None
        for d in range(0, 1050, 50):                   # the ATM pair if the total fits (03:26), else 50 points out each side (03:51, 06:37)
            kc, kp = _key(day, K + d, "C"), _key(day, K - d, "P")
            if kc is None or kp is None:
                break
            S = mid(day, kc, x) + mid(day, kp, x)
            if not np.isfinite(S):
                break
            if 20.0 <= S <= 30.0 or (d == 0 and S < 20.0):   # Rs 20-30 in total (03:06); under 20 at the money: that pair (A)
                pair = (kc, kp)
                break
            if S < 20.0:                               # stepped past the band: none fits this minute (A)
                break
        if pair is None:
            continue
        kc, kp = pair
        C = ask(day, kc, x + 1) + ask(day, kp, x + 1)   # the cost: both bought at the next minute's ask
        if not (np.isfinite(C) and C > 0):
            continue
        i_out = None
        for y in range(x + 2, len(day.t)):             # both sold once their combined value is double the cost (10:08, 10:11, 12:10)
            V = bid(day, kc, y) + bid(day, kp, y)
            if np.isfinite(V) and V >= 2.0 * C:
                i_out = y
                break
        t_out = None if i_out is None else day.t[i_out]   # else held to the close (15:14 on the desk)
        for k in (kc, kp):                             # no stop, no averaging: the whole premium is the risk (07:04, 18:12)
            _leg(ctx_, picks, "MBL-01", day, k, day.t[x], t_out, frac=1.0, risk_frac=1.0)
        return                                         # one pair a day (A)


mbl01, mbl01_x = _place2("MBL-01")


# ── MKF-01 MANKUFIN: the ATR trailing stop (21, 3) turning green on a 5-minute close, held until it turns red ──────────
META_MKF01 = dict(sid="MKF-01", name="ATR Trailing Stop (ATR 21 x 3) on NIFTY 5 minutes: a candle closing above the red line (the line "
                  "turns green) buys the ATM call at that close; held until a candle closes below the green line; calls only",
                  chan="MANKUFIN", video="gk_QgG0mUY4", tfs=(1,), limits="L3")


def _mkf01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY (01:57), 5 minutes intraday (19:09); earlier sessions warm it (A)
    if int((b.off < 0).sum()) < 60:
        return
    S, ph = _atr_trail(b, 21, 3.0)                     # the study's settings: multiplier 3 (04:17; A: period 21, Kite's default)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or not (T(9, 20) <= int(b.start[j]) + 5 <= T(14, 45)):   # entries 09:20-14:45, one at a time (A)
            continue
        if not (ph[j] == 1 and ph[j - 1] == -1 and _fin(S[j - 1])):   # a close above the red line (08:23): the buy signal (08:35)
            continue
        i_out = _next_close(bars, n, lambda k: ph[k] == -1)   # held until a full candle closes below the green line (08:48, 10:03)
        _atm_leg(ctx_, picks, "MKF-01", day, d, 1, i_out, abs(float(b.c[j]) - float(S[j])))   # ATM weekly call (A)
        busy = i_out if i_out is not None else len(day.t)


mkf01, mkf01_x = _place2("MKF-01")


# ── MKF-02 MANKUFIN: in a green ATR-trailing-stop phase, a red candle touching the line, then the next green close ─────
META_MKF02 = dict(sid="MKF-02", name="ATR Trailing Stop (ATR 21 x 3) pullback on NIFTY 5 minutes: while the line is green, a red candle "
                  "touching it and closing above it, then the next green candle's close buys the ATM call; stop at the touching "
                  "candle's low; out on a close below the green line; calls only", chan="MANKUFIN", video="gk_QgG0mUY4", tfs=(1,),
                  limits="L3")


def _mkf02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # 5 minutes intraday (19:09); earlier sessions warm the line (A)
    if int((b.off < 0).sum()) < 60:
        return
    S, ph = _atr_trail(b, 21, 3.0)                     # the same line as MKF-01 (A: ATR 21 x 3)
    bars = _closed_today(b)
    busy, touch = -1, None
    for n, (j, d) in enumerate(bars):
        if d <= busy:                                  # one position at a time; after an exit a new touch is needed (A)
            touch = None
            continue
        if ph[j] != 1 or not _fin(S[j]):
            touch = None                               # a close below the line ends the setup (A)
            continue
        if touch is not None and b.c[j] > b.o[j] and int(b.start[j]) + 5 <= T(14, 45):   # the green candle after the touch
            stop = float(b.l[touch])                   # (15:01), bought on its close (15:14); stop at the touching low (14:24)
            if float(b.c[j]) > stop:
                i_stop = _spot_exit(day, d, 1, stop)
                i_line = _next_close(bars, n, lambda k: ph[k] == -1)   # ride above the line (15:57)
                outs = [x for x in (i_stop, i_line) if x is not None]
                i_out = min(outs) if outs else None
                _atm_leg(ctx_, picks, "MKF-02", day, d, 1, i_out, float(b.c[j]) - stop)   # ATM weekly call (A)
                busy = i_out if i_out is not None else len(day.t)
            touch = None
            continue
        if b.c[j] < b.o[j] and b.l[j] <= S[j] < b.c[j]:   # a red candle touching the green line and bouncing (14:00, 15:01)
            touch = j


mkf02, mkf02_x = _place2("MKF-02")


# ── MLN-01 Market Learners: the 09:35 premium-momentum buy - +14% from the 09:35 price, 20% stop trailed 0.75 per 1 ────
META_MLN01 = dict(sid="MLN-01", name="09:35 premium momentum: at 09:35 take the call and the put priced nearest above Rs 50; buy either "
                  "once its premium is 14% above its 09:35 price; stop 20% under the entry, raised 0.75% of the entry for each 1% "
                  "gained; after a stop, one re-entry on that side in the ATM option once it is 160% above its price at the stop "
                  "(stop 30%, raised 0.75% for each 2% gained); else out at the close", chan="Market Learners",
                  video="A47MKDm0ip4", tfs=(1,), limits="L3")


def _mln01_trail(day, key, x, sf, gain_step, raise_step):
    """Bought on the decision at snapshot x (filled at the next minute's ask E): the snapshot whose mid first falls to the
    stop - E x (1 - sf), raised raise_step x E for each full gain_step x E the highest mid since has gained - else None."""
    E = ask(day, key, x + 1)
    if not (np.isfinite(E) and E > 0):
        return None, None
    stop, hi = E * (1.0 - sf), -np.inf
    for y in range(x + 2, len(day.t)):
        m = mid(day, key, y)
        if not np.isfinite(m):
            continue
        if m <= stop:
            return y, E
        hi = max(hi, m)
        k = int(np.floor((hi / E - 1.0) / gain_step + 1e-9))
        if k >= 1:
            stop = max(stop, E * (1.0 - sf + raise_step * k))
    return None, E


def _mln01_ctx(ctx_, picks, days, di):
    day = days[di]
    i35 = _idx(day, T(9, 35))                          # the 09:35 reference on both sides (02:42)
    i_last = _idx(day, T(15, 0))
    if i35 < 0 or not day.exp:
        return
    i_last = i_last if i_last >= 0 else len(day.t) - 1
    for cp in ("C", "P"):                              # the put leg is the same (07:22); each side on its own (A)
        best, bm = None, np.inf
        for key in day.q:                              # the premium nearest above Rs 50 (03:40, 03:43), this week's expiry (A)
            if key[0] != day.exp[0] or key[2] != cp:
                continue
            m = mid(day, key, i35)
            if np.isfinite(m) and 50.0 < m < bm:
                best, bm = key, m
        if best is None:
            continue
        mm = _mids(day, best)
        trig = bm * 1.14                               # +14% from the 09:35 price, the level fixed (04:09, 04:58)
        x = next((y for y in range(i35 + 1, i_last + 1) if np.isfinite(mm[y]) and mm[y] >= trig), None)
        if x is None:                                  # never reached: no trade on that side (05:26)
            continue
        i_out, E = _mln01_trail(day, best, x, 0.20, 0.01, 0.0075)   # stop 20% (05:38, 05:55), 0.75% per 1% (06:18)
        if E is None:
            continue
        _leg(ctx_, picks, "MLN-01", day, best, day.t[x], None if i_out is None else day.t[i_out], frac=0.5, risk_frac=0.20)
        if i_out is None or i_out >= i_last:
            continue
        k2 = _key(day, _atm(day, i_out), cp)           # the re-entry: the ATM option when the stop hits (08:05, 08:20)
        if k2 is None:
            continue
        m2 = _mids(day, k2)
        if not np.isfinite(m2[i_out]) or m2[i_out] <= 0:
            continue
        trig2 = m2[i_out] * 2.60                       # +160% from its price at the stop (08:36, 08:45); once a side a day (A)
        x2 = next((y for y in range(i_out + 1, i_last + 1) if np.isfinite(m2[y]) and m2[y] >= trig2), None)
        if x2 is None:
            continue
        o2, E2 = _mln01_trail(day, k2, x2, 0.30, 0.02, 0.0075)      # stop 30% (08:45), 0.75% per 2% (09:15)
        if E2 is None:
            continue
        _leg(ctx_, picks, "MLN-01", day, k2, day.t[x2], None if o2 is None else day.t[o2], frac=0.5, risk_frac=0.30)


mln01, mln01_x = _place2("MLN-01")


# ── MMR-01 Market Maharathi: a 15-minute pullback to the 20 EMA, the close above the latest red candle's high ───────
META_MMR01 = dict(sid="MMR-01", name="5 / 20 EMA pullback on NIFTY 15 minutes: in an uptrend a candle touches the 20 EMA, then a green "
                  "candle closing above the latest red candle's high (and above the 20 EMA) buys the ATM call; stop 5 points below "
                  "the 20 EMA; out on the first red candle closing below the bull phase's reference low (puts: the mirror)",
                  chan="Market Maharathi - ( By Sujeet Singh )", video="kHXK6-cdoqY", tfs=(1,), limits="L3")


def _mmr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes (02:17); earlier sessions seed the EMAs (A)
    if int((b.off < 0).sum()) < 40:
        return
    e5, e20 = I.ema(b.c, 5), I.ema(b.c, 20)            # two EMAs, 5 and 20 (02:29)
    red, green = b.c < b.o, b.c > b.o
    bars = _closed_today(b)
    busy, armed, opp = -1, 0, None
    for n, (j, d) in enumerate(bars):
        if d <= busy:                                  # one position at a time; a new setup needs a fresh touch after an exit (A)
            armed, opp = 0, None
            continue
        if not (_fin(e5[j]) and _fin(e20[j])):
            continue
        prior = range(j - 3, j)                        # price ran above (below) both EMAs before the pullback (08:54; A: one of 3 closes)
        up = e5[j] > e20[j] and any(b.c[k] > max(e5[k], e20[k]) for k in prior)
        dn = e5[j] < e20[j] and any(b.c[k] < min(e5[k], e20[k]) for k in prior)
        if armed and armed * (e5[j] - e20[j]) < 0:
            armed, opp = 0, None                       # the trend turned before the trigger: setup cancelled (A)
        if armed > 0:
            if red[j]:
                opp = j                                # the latest red candle (07:18)
                continue
            if green[j] and opp is not None and b.c[j] > b.h[opp] and b.c[j] > e20[j]:
                side = 1                               # a close above the latest red candle's high buys the call (07:18)
            else:
                continue
        elif armed < 0:
            if green[j]:
                opp = j
                continue
            if red[j] and opp is not None and b.c[j] < b.l[opp] and b.c[j] < e20[j]:
                side = -1                              # the mirror buys the put (10:28, 10:34)
            else:
                continue
        else:
            if up and b.l[j] <= e20[j]:                # the pullback touches the 20 EMA (06:52)
                armed, opp = 1, (j if red[j] else None)
            elif dn and b.h[j] >= e20[j]:
                armed, opp = -1, (j if green[j] else None)
            continue
        armed, opp = 0, None
        if not (T(9, 30) <= int(b.start[j]) <= T(14, 15)):  # signal candles closing 09:45-14:30 (A)
            continue
        s_in = float(b.c[j])
        stop = float(e20[j]) - 5.0 * side              # stop below the 20 EMA (07:21; A: 5 points, fixed at entry)
        R = side * (s_in - stop)
        if not 0 < R <= 60:                            # a stop of 40-50 points (09:08; A: skip one over 60)
            continue
        i_stop = _spot_exit(day, d, side, stop)
        ref, i_shift = j, None                         # the bull phase lasts until its low breaks (03:29, 03:54)
        for k, dk in bars[n + 1:]:
            if side > 0 and b.c[k] > b.h[ref] or side < 0 and b.c[k] < b.l[ref]:
                ref = k                                # a new phase high (low) moves the reference candle (A)
            elif side > 0 and red[k] and b.c[k] < b.l[ref] or side < 0 and green[k] and b.c[k] > b.h[ref]:
                i_shift = dk                           # the bull-to-bear shift: out (06:46)
                break
        outs = [x for x in (i_stop, i_shift) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "MMR-01", day, d, side, i_out, R)   # ATM weekly (A)
        busy = i_out if i_out is not None else len(day.t)


mmr01, mmr01_x = _place2("MMR-01")


# ── MOS-01 Breakout with Motilal Oswal: the 60-minute opening range broken by a 1-minute close, range over 0.5% ─────
META_MOS01 = dict(sid="MOS-01", name="60-minute opening range: when the 9:15-10:15 range is over 0.5% of the open, the first 1-minute "
                  "close above it buys the ATM call (below it, the ATM put) before 12:00; stop at the range's other end, held to 15:14",
                  chan="Breakout with Motilal Oswal", video="SrXvl43XTSQ", tfs=(1,), limits="L3")


def _mos01_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 60)                                # the 9:15-10:15 range (09:28)
    if rng is None:
        return
    H, L, d0 = rng
    op = float(_ibars(day, 60)[0][0])                  # the day's opening print
    if not (op > 0 and (H - L) / op * 100 > 0.5):      # the range must be over 0.5% of the open (14:23, 15:31)
        return
    i_in = _first(day, d0, len(day.t) - 1, lambda s: s > H or s < L)   # a 1-minute close beyond the range (09:36)
    if i_in is None or int(_ist_min(day)[i_in]) > T(11, 59):           # the breakout before 12:00 (15:04)
        return
    s_in = float(day.spot[i_in])
    side = 1 if s_in > H else -1
    stop = L if side > 0 else H                        # stop at the range's other end (09:42)
    i_out = _spot_exit(day, i_in, side, stop)          # no target: held to the session's end (09:55; 15:14 on the desk)
    _atm_leg(ctx_, picks, "MOS-01", day, i_in, side, i_out, abs(s_in - stop))   # one trade a day (A)


mos01, mos01_x = _place2("MOS-01")


# ── MOS-02 Breakout with Motilal Oswal: the 30-minute opening range's retest, range at most 0.5% ──────────────────
META_MOS02 = dict(sid="MOS-02", name="30-minute opening range retest: when the 9:15-9:45 range is at most 0.5% of the open, the first "
                  "1-minute close beyond it is skipped; after a close back inside, the next close beyond the same side within 60 "
                  "minutes buys the ATM call (put); stop at the range's other end, held to 15:14",
                  chan="Breakout with Motilal Oswal", video="SrXvl43XTSQ", tfs=(1,), limits="L3")


def _mos02_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 30)                                # the 9:15-9:45 range (11:21)
    if rng is None:
        return
    H, L, d0 = rng
    op = float(_ibars(day, 30)[0][0])
    if not (op > 0 and (H - L) / op * 100 <= 0.5):     # the retest only on a range of 0.5% or less (16:17)
        return
    i1 = _first(day, d0, len(day.t) - 1, lambda s: s > H or s < L)     # the first breakout: no entry (11:50)
    if i1 is None:
        return
    side = 1 if float(day.spot[i1]) > H else -1
    lvl, opp = (H, L) if side > 0 else (L, H)
    t_lim = int(day.t[i1]) + 3600                      # the retest within 60 minutes of the first breakout (16:17)
    inside, i_in = False, None
    for i in range(i1 + 1, len(day.t)):
        if int(day.t[i]) > t_lim:
            return
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - opp) < 0:                       # a close beyond the opposite end first: no trade today (A)
            return
        if not inside:
            inside = side * (s - lvl) <= 0             # a close back inside the range (11:50, A)
            continue
        if side * (s - lvl) > 0:                       # the second close beyond the same side (11:56)
            i_in = i
            break
    if i_in is None or int(_ist_min(day)[i_in]) >= B2_LAST_ENTRY:
        return
    s_in = float(day.spot[i_in])
    i_out = _spot_exit(day, i_in, side, opp)           # stop at the range's other end; no target (09:42, 09:55)
    _atm_leg(ctx_, picks, "MOS-02", day, i_in, side, i_out, abs(s_in - opp))


mos02, mos02_x = _place2("MOS-02")


# ── MOS-03 Breakout with Motilal Oswal: the 5-minute opening range's failed breakout reversed, before 12:00 ─────────
META_MOS03 = dict(sid="MOS-03", name="5-minute opening range reversal: after a 1-minute close beyond one side of the 9:15-9:20 range, "
                  "a later close beyond the other side buys that way (a close below the low after an upside break buys the ATM "
                  "put) before 12:00; stop at the failed side's end of the range, held to 15:14",
                  chan="Breakout with Motilal Oswal", video="SrXvl43XTSQ", tfs=(1,), limits="L3")


def _mos03_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 5)                                 # the 9:15-9:20 range (12:28)
    if rng is None:
        return
    H, L, d0 = rng
    i1 = _first(day, d0, len(day.t) - 1, lambda s: s > H or s < L)     # the first breakout (12:28)
    if i1 is None:
        return
    first = 1 if float(day.spot[i1]) > H else -1
    side = -first                                      # the failed breakout is traded the other way (12:40)
    i_in = _first(day, i1, len(day.t) - 1, (lambda s: s < L) if first > 0 else (lambda s: s > H))
    if i_in is None or int(_ist_min(day)[i_in]) > T(11, 59):           # before 12:00 (16:58)
        return
    s_in = float(day.spot[i_in])
    stop = H if side < 0 else L                        # stop at the failed side's end of the range (12:40)
    i_out = _spot_exit(day, i_in, side, stop)          # no target: held to the session's end (15:14 on the desk)
    _atm_leg(ctx_, picks, "MOS-03", day, i_in, side, i_out, abs(s_in - stop))   # one trade a day (A)


mos03, mos03_x = _place2("MOS-03")


# ── MWM-01 Markets With Mack: the expiry-day 3 PM hero-zero, day high / day low leg ─────────────────────────────────
META_MWM01 = dict(sid="MWM-01", name="Expiry-day 3 PM hero-zero: from 15:00 to 15:10 a NIFTY print above the day's high (marked at 15:00) "
                  "buys the ATM call expiring that day (below the day's low, the ATM put); stop 30% under the premium, half booked "
                  "at +60% with the stop to cost, the rest at +150%",
                  chan="Markets With Mack", video="Yd9Kx78oej0", tfs=(1,), limits="L3")


def _mwm01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # only on an expiry day (12:16)
        return
    ist = _ist_min(day)
    sp = np.asarray(day.spot, float)
    pre = (ist >= T(9, 15)) & (ist < T(15, 0)) & np.isfinite(sp)
    if int(pre.sum()) < 200:
        return
    DH, DL = float(sp[pre].max()), float(sp[pre].min())   # the day's high and low made before 15:00 (13:16, 23:12)
    for i in range(len(day.t)):
        if int(ist[i]) < T(15, 0) or not np.isfinite(sp[i]):
            continue
        if int(ist[i]) > T(15, 10):                    # from 15:11 no trade (12:51)
            return
        side = 1 if sp[i] > DH else -1 if sp[i] < DL else 0   # a print through the day's high buys the call, the low the put (14:47, 15:22; A: no close needed)
        if side:
            # ATM of the contract expiring today (14:13, 26:02); stop 30% of the premium (18:06), target +150% (21:15, 24:53)
            _atm_leg(ctx_, picks, "MWM-01", day, i, side, None, 0.0, stop_frac=0.30, target_frac=1.50)
            return                                     # one trade a day (A)


# +60% = two risks of a 30% stop: book half there (the video books 30-40%; the desk's engine books half, A) and move the
# stop to cost (19:14, 19:30, 20:40)
mwm01, mwm01_x = _place3("MWM-01", partial_at_r=2.0)


# ── MWM-02 Markets With Mack: the gap day's 30-minute range, a 15-minute close beyond it, then that candle's break ───
META_MWM02 = dict(sid="MWM-02", name="Gap-day 30-minute opening range: only when NIFTY opens 0.4% or more from the previous close, the "
                  "first green (red) 15-minute candle closing above (below) the 9:15-9:45 range, then a print beyond its high (low), "
                  "buys the ATM call (put); stop 5 points beyond the range's other end; half out at 1:1 with the stop to cost, the "
                  "rest at 1:1.5; one trade a day", chan="Markets With Mack", video="--yOaQl4NLg", tfs=(1,), limits="L3")


def _mwm02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the previous day's close (19:46)
    o30, h30, l30, c30, dec30, st30 = _ibars(day, 30)
    if prev is None or not len(c30) or int(st30[0]) != T(9, 15) or int(dec30[0]) < 0:
        return
    if abs(float(o30[0]) / prev[2] - 1.0) < 0.004:     # only a gap of 0.4% or more, either way (13:22, 14:32)
        return
    RH, RL = float(h30[0]), float(l30[0])              # the 9:15-9:45 range, the first two 15-minute candles (15:44, 16:06)
    o, h, l, c, dec, start = _ibars(day, 15)
    ist = _ist_min(day)
    for j in range(len(c)):
        if int(dec[j]) < 0 or int(start[j]) > T(13, 45):   # setup candles closing 10:00-14:00 (A)
            return
        if int(start[j]) < T(9, 45):
            continue
        side = 1 if (c[j] > RH and c[j] > o[j]) else -1 if (c[j] < RL and c[j] < o[j]) else 0
        if not side:                                   # a green close above the range high (17:20), a red close below its low (18:23)
            continue
        lvl = float(h[j]) if side > 0 else float(l[j])
        i_in = _break_after(day, int(dec[j]), side, lvl, T(14, 30))   # that candle's high (low) broken (17:26, 20:36), by 14:30 (A)
        if i_in is None:
            return                                     # never broken: no trade (23:16); the first setup candle only (A)
        s_in = float(day.spot[i_in])
        stop = RL - 5.0 if side > 0 else RH + 5.0      # slightly beyond the range's other end (20:42; A: 5 points)
        R = side * (s_in - stop)
        if not R > 0:
            return
        i_h = _spot_exit(day, i_in, side, stop, s_in + side * R)      # 1:1 (22:03)
        if i_h is not None and side * (float(day.spot[i_h]) - s_in) >= R and int(ist[i_h]) < T(14, 0):
            i_out = _spot_exit(day, i_h, side, s_in, s_in + side * 1.5 * R)   # half booked, the rest's stop to cost (22:15),
            _atm_leg(ctx_, picks, "MWM-02", day, i_in, side, i_out, R, i_half=i_h)   # its target 1:1.5 (20:57; A: the low end)
        else:
            _atm_leg(ctx_, picks, "MWM-02", day, i_in, side, i_h, R)  # 1:1 only at 14:00 or later: all out there (22:36)
        return                                         # one trade a day (A)


mwm02, mwm02_x = _place2("MWM-02")


# ── PHN-02 Trading Edge by PhonePe Invest: an ADX / DMI signal candle on 5 minutes, its high (low) broken ──────────────
META_PHN02 = dict(sid="PHN-02", name="ADX / DMI signal candle on NIFTY 5 minutes: the first candle with ADX above 25, +DI above 25 and "
                  "-DI below 20 marks the signal; a print above its high buys the ATM call (the mirror, below its low, the ATM put); "
                  "stop at the candle's other end; held to the day's close", chan="Trading Edge by PhonePe Invest",
                  video="M75NerIXG8U", tfs=(1,), limits="L3")


def _phn02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute NIFTY chart (06:37, 08:34); earlier sessions warm ADX (A)
    if int((b.off < 0).sum()) < 60:
        return
    adx, pdi, mdi = I.adx(b, 14)                       # ADX with +DI and -DI (05:27; A: 14)
    ok = np.isfinite(adx) & np.isfinite(pdi) & np.isfinite(mdi)
    lng = ok & (adx > 25) & (pdi > 25) & (mdi < 20)    # the long condition (05:33)
    sht = ok & (adx > 25) & (mdi > 25) & (pdi < 20)    # the short condition (06:01); ADX under 25 = no trade (06:24)
    bars = _closed_today(b)
    ist = _ist_min(day)
    exp_i = 1 if day.exp and day.exp[0] == day.date else 0   # next week's contract on expiry day (A)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or int(b.start[j]) < T(9, 25) or int(b.start[j]) > T(14, 25):   # signals 09:30-14:30 (A)
            continue
        side = 1 if lng[j] and not lng[j - 1] else -1 if sht[j] and not sht[j - 1] else 0   # the signal candle (07:12, 07:32)
        if not side:
            continue
        lvl, stop = (float(b.h[j]), float(b.l[j])) if side > 0 else (float(b.l[j]), float(b.h[j]))
        life = int(b.start[j]) + 5 + 30               # the signal lapses after 6 candles (A)
        i_in = None
        for x in range(d + 1, len(day.t)):             # no entry before the break (11:26)
            if int(ist[x]) >= min(life, T(14, 31)):
                break
            s = float(day.spot[x])
            if np.isfinite(s) and side * (s - lvl) > 0:   # above its high buys the call (07:44), below its low the put (11:19)
                i_in = x
                break
        if i_in is None:
            continue
        i_out = _spot_exit(day, i_in, side, stop)      # the stop at the candle's other end (08:48, 12:14; the skeptic: no buffer),
        _leg_atm(ctx_, picks, "PHN-02", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop), exp_i=exp_i)   # else held to
        busy = i_out if i_out is not None else len(day.t)                                                         # the close (12:48)


phn02, phn02_x = _place2("PHN-02")


# ── PHN-03 Trading Edge by PhonePe Invest: the 15-minute opening range broken on a close, stop at its other side ──────
META_PHN03 = dict(sid="PHN-03", name="15-minute opening range direct breakout: the first 15-minute close above the 9:15-9:30 high buys "
                  "the ATM call (below the low, the ATM put); stop at the range's other side; out at 15:15; one trade a day",
                  chan="Trading Edge by PhonePe Invest", video="YdQOakZD9IA", tfs=(1,), limits="L3")


def _phn03_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the opening range is the first 15-minute candle, once complete (01:53, 02:05)
    if rng is None:
        return
    H, L, d0 = rng
    o, h, l, c, dec, start = _ibars(day, 15)
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 15):         # signals 09:45-14:30 (A)
            return
        side = 1 if c[j] > H else -1 if c[j] < L else 0   # a close above the range buys a call (02:41), below it a put (02:49, 08:13)
        if not side:
            continue
        stop = L if side > 0 else H                    # stop at the other side of the range (03:16)
        i_out = _spot_exit(day, d, side, stop)         # else out at 15:15 (03:40; the desk: 15:14)
        _atm_leg(ctx_, picks, "PHN-03", day, d, side, i_out, abs(float(c[j]) - stop))   # entered on the breakout close (05:58)
        return                                         # the first signal of the day only (A)


phn03, phn03_x = _place2("PHN-03")


# ── PHN-04 Trading Edge by PhonePe Invest: the 15-minute opening range broken on a close, bought on the retest ────────
META_PHN04 = dict(sid="PHN-04", name="15-minute opening range retest: after a 15-minute close above the 9:15-9:30 high, NIFTY coming "
                  "back to that high buys the ATM call (after a close below the low, back to the low buys the ATM put); stop at the "
                  "range's other side; out at 15:15; one trade a day", chan="Trading Edge by PhonePe Invest", video="YdQOakZD9IA",
                  tfs=(1,), limits="L3")


def _phn04_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)
    if rng is None:
        return
    H, L, d0 = rng
    o, h, l, c, dec, start = _ibars(day, 15)
    ist = _ist_min(day)
    arm = {}                                           # side -> the snapshot its breakout close was known
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0:
            break
        if c[j] > H and 1 not in arm:
            arm[1] = d                                 # the breakout close first (05:35)
        elif c[j] < L and -1 not in arm:
            arm[-1] = d                                # the short side is the mirror (A)
    if not arm:
        return
    i_in, side = None, 0
    for x in range(min(arm.values()) + 1, len(day.t)):
        if int(ist[x]) > T(14, 30):                    # retest fills until 14:30 (A)
            return
        s = float(day.spot[x])
        if not np.isfinite(s):
            continue
        if 1 in arm and x > arm[1] and s <= H:
            i_in, side = x, 1                          # wait for the retest (06:28); bought at the range high (06:17)
            break
        if -1 in arm and x > arm[-1] and s >= L:
            i_in, side = x, -1
            break
    if i_in is None:
        return
    stop = L if side > 0 else H                        # stop at the other side of the range (03:16)
    i_out = _spot_exit(day, i_in, side, stop)          # else out at 15:15 (03:40; the desk: 15:14)
    _atm_leg(ctx_, picks, "PHN-04", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop))   # one trade a day (A)


phn04, phn04_x = _place2("PHN-04")


# ── PHN-05 Trading Edge by PhonePe Invest: a narrow first 5-minute candle (under 0.5%) broken on a close ──────────────
META_PHN05 = dict(sid="PHN-05", name="5-minute opening range breakout on narrow days: only when the 9:15 5-minute candle spans under "
                  "0.5% of the open, the first 5-minute close above its high buys the ATM call (below its low, the ATM put); stop at "
                  "the range's other side; out at 15:15; one trade a day", chan="Trading Edge by PhonePe Invest", video="YdQOakZD9IA",
                  tfs=(1,), limits="L3")


def _phn05_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute range (27:55)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    H, L = float(h[0]), float(l[0])
    if not (H - L) / float(o[0]) < 0.005:              # trade only a range under 0.5% (11:51, 27:20)
        return
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 25):         # signals 09:25-14:30 (A)
            return
        side = 1 if c[j] > H else -1 if c[j] < L else 0   # a close beyond the range (02:41) after the first candle (29:05)
        if not side:
            continue
        stop = L if side > 0 else H                    # stop at the other side (03:16)
        i_out = _spot_exit(day, d, side, stop)         # else out at 15:15 (03:36; the desk: 15:14)
        _atm_leg(ctx_, picks, "PHN-05", day, d, side, i_out, abs(float(c[j]) - stop))
        return                                         # one trade a day (A)


phn05, phn05_x = _place2("PHN-05")


# ── PNT-01 Proof Not Tips: DD Nifty's four indicators on NIFTY 5 minutes, both sides, the Supertrend flip as the exit ──
META_PNT01 = dict(sid="PNT-01", name="DD Nifty's four indicators on NIFTY 5 minutes: Supertrend (10, 3) up, RSI (14) above 70, a close "
                  "above the daily R1 and above the upper Bollinger Band (20, 2) buys the call priced near 1% of NIFTY (the mirror, "
                  "RSI under 30 below S1 and the lower band, the put); out when the Supertrend flips", chan="Proof Not Tips",
                  video="c9pOra5kV6k", tfs=(1,), limits="L3")


def _pnt01_ctx(ctx_, picks, days, di):
    day = days[di]
    piv = _pivot_levels(days, di)                      # classic pivots from yesterday's high, low and close (07:05)
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute NIFTY chart (29:26)
    if piv is None or int((b.off < 0).sum()) < 40:
        return
    st, dirn = I.supertrend(b, 10, 3.0)                # Supertrend 10, 3 (05:03)
    r = I.rsi(b.c, 14)                                 # RSI 14 / 70, Bollinger 20 / 2 (11:43)
    _, up, lo = I.bollinger(b.c, 20, 2.0)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or int(b.start[j]) + 5 > B2_LAST_ENTRY:   # one trade at a time (09:28); entries to 15:00 (A)
            continue
        if not _fin(st[j], r[j], up[j], lo[j]):
            continue
        if dirn[j] == 1 and r[j] > 70 and b.c[j] > piv["R1"] and b.c[j] > up[j]:
            side = 1                                   # the call conditions (08:26, 08:31)
        elif dirn[j] == -1 and r[j] < 30 and b.c[j] < piv["S1"] and b.c[j] < lo[j]:
            side = -1                                  # puts mirrored (08:40), RSI under 30 (28:06)
        else:
            continue
        spot = float(b.c[j])
        key = _prem_key(day, d, side, 0.01 * spot)     # the premium about 1% of NIFTY (10:37)
        if key is None:
            continue
        i_out = _next_close(bars, n, lambda k: dirn[k] != side)   # the Supertrend is the stop (05:09): hold until it flips (08:40)
        _leg_key(ctx_, picks, "PNT-01", day, key, d, i_out, abs(spot - float(st[j])))   # bought at the next candle (08:34)
        busy = i_out if i_out is not None else len(day.t)


pnt01, pnt01_x = _place2("PNT-01")


# ── PRB-02 Nifty Trading by Prabhat Sir G: the 2 PM hero-zero box (the day's smallest 15-minute candle) ──────────────
META_PRB02 = dict(sid="PRB-02", name="2 PM box: the smallest-range 15-minute NIFTY candle before 14:00 is the box; from 14:05 a green "
                  "5-minute candle that touches the box high and closes above it buys the ATM call (a red one through the low, the "
                  "ATM put); stop at the box's other end, target twice the risk, one trade a day",
                  chan="Nifty Trading by Prabhat Sir", video="L3bDI4v_PrI", tfs=(1,), limits="L3")


def _prb02_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # the box on the 15-minute chart (00:53)
    last = [j for j in range(len(c)) if int(start[j]) == T(13, 45)]
    if not last or int(dec[last[0]]) < 0:
        return                                         # the 13:45-14:00 candle not closed yet
    box = None
    for j in range(last[0] + 1):                       # candles 09:15 to 13:45-14:00 (A); the smallest high minus low (04:50, 06:03)
        if box is None or h[j] - l[j] <= h[box] - l[box]:
            box = j                                    # a tie goes to the later candle (A)
    BH, BL = float(h[box]), float(l[box])
    o5, h5, l5, c5, dec5, st5 = _ibars(day, 5)         # the trade on the 5-minute chart (00:53)
    for j in range(len(c5)):
        if int(st5[j]) < T(14, 0):                     # nothing before 14:00, the first signal at 14:05 (07:04)
            continue
        d = int(dec5[j])
        if d < 0 or int(st5[j]) + 5 > T(15, 0):        # signal candles closing by 15:00 (20:53, A)
            return
        side = 0
        if c5[j] > o5[j] and l5[j] <= BH and c5[j] > BH:
            side = 1                                   # a green candle touching the high and closing above it (08:04, 14:03)
        elif c5[j] < o5[j] and h5[j] >= BL and c5[j] < BL:
            side = -1                                  # a red candle touching the low and closing below it (08:25, 15:00)
        if not side:
            continue
        stop = BL if side > 0 else BH                  # the stop at the box's other end (16:10)
        R = side * (float(c5[j]) - stop)
        if not R > 0:
            return
        i_out = _spot_exit(day, d, side, stop, float(c5[j]) + side * 2 * R)   # at least 2:1 (16:27): out at 2R (A)
        _atm_leg(ctx_, picks, "PRB-02", day, d, side, i_out, R)              # ATM, current weekly expiry (A)
        return                                         # one trade a day (A)


prb02, prb02_x = _place2("PRB-02")


# ── PRB-03 Nifty Trading by Prabhat Sir: the first 15-minute candle's 38% lines, a 5-minute close through them ─────────
META_PRB03 = dict(sid="PRB-03", name="First 15-minute candle 38% lines: up line = high - 38% of its range, down line = low + 38%; a "
                  "green 5-minute candle touching and closing above the up line buys an in-the-money call (red below the down line, "
                  "the put); stop on a close beyond the other line; half out at twice the risk, the rest trailed under the last "
                  "swing", chan="Nifty Trading by Prabhat Sir", video="dAbm4-6vwaQ", tfs=(1,), limits="L3")


def _prb03_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the opening 15-minute candle (08:48); no trade 09:15-09:30 (00:49)
    if rng is None:
        return
    H, L, d0 = rng
    R0 = H - L
    if not R0 > 0:
        return
    UP, DN = H - 0.38 * R0, L + 0.38 * R0              # the up line (11:05) and the down line (16:51)
    o, h, l, c, dec, start = _ibars(day, 5)            # signals on 5 minutes (14:29)
    busy = -1
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 25):         # signals 09:35-14:30 (A)
            break
        if int(start[j]) < T(9, 30) or d < busy:       # one position at a time; a stop-out may reverse at once (26:04)
            continue
        if c[j] > o[j] and l[j] <= UP < c[j]:
            side, other = 1, DN                         # a green candle closing through the up line (17:19, 24:00; A: touching it)
        elif c[j] < o[j] and h[j] >= DN > c[j]:
            side, other = -1, UP                        # a red candle closing through the down line (15:04), a put (15:17)
        else:
            continue
        s_in = float(c[j])
        R = side * (s_in - other)                      # the stop is the opposite line (15:58, 16:17)
        if not R > 0:
            continue
        i_opp = None
        for k in range(j + 1, len(c)):
            if int(dec[k]) < 0:
                break
            if side > 0 and c[k] < o[k] and c[k] < DN or side < 0 and c[k] > o[k] and c[k] > UP:
                i_opp = int(dec[k])                    # an opposite-colour close beyond the other line
                break
        upto = i_opp if i_opp is not None else len(day.t) - 1
        i_half = _first(day, d, upto, lambda s: side * (s - s_in) >= 2 * R)   # half out at 2R (18:13)
        i_trail = None
        if i_half is not None:                         # the other half trailed at the last swing (18:27, 18:37; A: a 2-2 fractal,
            sw = []                                    # known once the two candles after it have closed), ratcheting only
            for f in range(2, len(c) - 2):
                if int(dec[f + 2]) < 0:
                    break
                if side > 0 and l[f] < min(l[f - 1], l[f - 2], l[f + 1], l[f + 2]):
                    sw.append((int(dec[f + 2]), float(l[f])))
                elif side < 0 and h[f] > max(h[f - 1], h[f - 2], h[f + 1], h[f + 2]):
                    sw.append((int(dec[f + 2]), float(h[f])))
            trail, n_sw = None, 0
            while n_sw < len(sw) and sw[n_sw][0] <= i_half:
                trail, n_sw = sw[n_sw][1], n_sw + 1    # the last swing when the half is booked
            for x in range(i_half + 1, upto + 1):
                while n_sw < len(sw) and sw[n_sw][0] <= x:
                    v = sw[n_sw][1]
                    trail = v if trail is None else (max(trail, v) if side > 0 else min(trail, v))
                    n_sw += 1
                s = float(day.spot[x])
                if trail is not None and np.isfinite(s) and side * (s - trail) <= 0:
                    i_trail = x
                    break
        outs = [x for x in (i_opp, i_trail) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "PRB-03", day, d, side, i_out, R, i_half=i_half, itm=2)   # a fully in-the-money strike (26:19; A: 2 deep)
        busy = i_out if i_out is not None else len(day.t)


prb03, prb03_x = _place2("PRB-03")


# ── PRB-04 Nifty Trading by Prabhat Sir: the first 15-minute candle's 50% level touched, then its candle's end broken ─
META_PRB04 = dict(sid="PRB-04", name="First 15-minute candle 50% level: a 15-minute candle touching the midpoint and closing below it "
                  "marks its low, and a later red 15-minute close below that low buys the put two strikes in the money (closing "
                  "above it marks its high, a green close above that high buys the call); stop at the touching candle's other end "
                  "on a closing basis, target twice the risk; one trade a day", chan="Nifty Trading by Prabhat Sir",
                  video="yKfSKDoUCE0", tfs=(1,), limits="L3")


def _prb04_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # the 15-minute chart; the first candle is the setup candle (00:07)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    M = (float(h[0]) + float(l[0])) / 2.0              # its 50% level, whatever its colour (05:39, 03:37)
    exp_i = 1 if day.exp and day.exp[0] == day.date else 0   # expiry day: never the same-day expiry (23:02; the skeptic: next week's)
    armed = None                                       # (side, trigger, stop)
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 15):         # touch candles and entries 09:30-14:30 (A)
            return
        if armed is not None:
            side, trig, stop = armed
            if side < 0 and c[j] < o[j] and c[j] < trig or side > 0 and c[j] > o[j] and c[j] > trig:
                s_in = float(c[j])                     # a red close below the low buys the put (06:52, 07:09); a green close
                R = side * (s_in - stop)               # above the high, the call (09:01, 15:43)
                if not R > 0:
                    return
                i_stop = None                          # the stop on a closing basis (07:20, 07:27, 15:54)
                for k in range(j + 1, len(c)):
                    if int(dec[k]) < 0:
                        break
                    if side * (c[k] - stop) <= 0:
                        i_stop = int(dec[k])
                        break
                i_tgt = _first(day, d, len(day.t) - 1, lambda s: side * (s - s_in) >= 2 * R)   # target 2:1 (14:21)
                outs = [x for x in (i_stop, i_tgt) if x is not None]
                _leg_atm(ctx_, picks, "PRB-04", day, d, side, min(outs) if outs else None, R, itm=2, exp_i=exp_i)   # fully in the money (23:16, 23:25; A: 2 deep)
                return                                 # one trade a day (A)
        if l[j] <= M <= h[j] and c[j] != M:            # a candle touching the 50% level (08:01)
            armed = (-1, float(l[j]), float(h[j])) if c[j] < M else (1, float(h[j]), float(l[j]))   # (06:43, 11:22)


prb04, prb04_x = _place2("PRB-04")


# ── PTH-01 PRANAV TRADING HUB: the first flat-bottom (flat-top) Heikin Ashi candle with RSI 14 beyond 50, 15 minutes ─
META_PTH01 = dict(sid="PTH-01", name="Heikin Ashi on NIFTY 15 minutes: the first flat-bottom candle buys the ATM call once RSI (14) is above "
                  "50 (the first flat-top, the ATM put once RSI is below 50), entered on that real candle's close; stop at its low "
                  "(high), target twice the risk", chan="PRANAV TRADING HUB", video="SBSSOS7LX9o", tfs=(1,), limits="L3")


def _pth01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY spot, 15 minutes (02:55); earlier sessions seed RSI and HA (A)
    if int((b.off < 0).sum()) < 30:
        return
    n = len(b.c)
    r = I.rsi(b.c, 14)                                 # RSI 14 with a 50 line (03:07)
    hc = (b.o + b.h + b.l + b.c) / 4.0
    ho = np.empty(n)
    ho[0] = (b.o[0] + b.c[0]) / 2.0
    for j in range(1, n):
        ho[j] = (ho[j - 1] + hc[j - 1]) / 2.0
    bull = (hc > ho) & (b.l >= ho)                     # a bullish candle with no lower wick (01:24)
    bear = (hc < ho) & (b.h <= ho)                     # a bearish candle with no upper wick (01:42)
    busy, armed = -1, 0
    for j, d in _closed_today(b):
        if int(b.start[j]) > T(14, 30):                # signal candles closing 09:30-14:45 (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        new = 1 if (bull[j] and not bull[j - 1]) else -1 if (bear[j] and not bear[j - 1]) else 0
        if new:
            armed = new                                # only the first such candle (07:55); a newer opposite one replaces it (A)
        if not armed or not _fin(r[j]):
            continue
        if armed * (r[j] - 50) <= 0:
            continue                                   # wait for RSI to cross 50 (07:02, 07:10)
        side, armed = armed, 0
        s_in = float(b.c[j])                           # bought on the real signal candle (03:35, 04:45)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # SL at its low (07:16), the sell's at its high (08:14)
        R = side * (s_in - stop)
        if not R > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * R)   # target 1:2 (04:55, 05:14)
        _atm_leg(ctx_, picks, "PTH-01", day, d, side, i_out, R)       # ATM weekly (A)
        busy = i_out if i_out is not None else len(day.t)


pth01, pth01_x = _place2("PTH-01")


# ── QBL-01 QuantBulls: the 5-minute 5 EMA put buy - an alert candle above the EMA, the next closes below its low ─────
META_QBL01 = dict(sid="QBL-01", name="5 EMA put buy on NIFTY 5 minutes: an alert candle whose low stays above the 5 EMA, the next candle "
                  "closing below the alert candle's low buys the ATM put at that close; stop above the two candles' highs, target "
                  "three times the risk; puts only", chan="QuantBulls", video="AjgY_aSwZr0", tfs=(1,), limits="L3")


def _qbl01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (01:16); the previous session seeds the EMA (A)
    if int((b.off < 0).sum()) < 20:
        return
    e5 = I.ema(b.c, 5)                                 # the 5 EMA (01:45)
    busy, alert = -1, None
    for j, d in _closed_today(b):
        a, alert = alert, None
        if a is not None and b.c[j] < b.l[a]:          # the next candle closes below the alert candle's low (03:54): buy a put (04:02)
            if d > busy and int(b.start[j]) <= T(14, 25):   # entries on closes 09:20-14:30, one position at a time (A)
                s_in = float(b.c[j])
                stop = float(max(b.h[a], b.h[j]))      # stop above the highs of the two candles (04:12)
                R = stop - s_in
                if R > 0:
                    i_out = _spot_exit(day, d, -1, stop, s_in - 3.0 * R)   # target 1:3 (04:17)
                    _atm_leg(ctx_, picks, "QBL-01", day, d, -1, i_out, R)  # ATM weekly put (A)
                    busy = i_out if i_out is not None else len(day.t)
            continue
        if _fin(e5[j]) and b.l[j] > e5[j]:             # an alert candle of any colour: its low above the 5 EMA (03:47, 05:04)
            alert = j                                  # the newest one replaces it (08:36)


qbl01, qbl01_x = _place2("QBL-01")


# ── ROS-01 ROSHAN MISHRA 07: Bollinger (20, 2) 'One Man Army' - a candle wholly outside a band, the next breaks it ───
META_ROS01 = dict(sid="ROS-01", name="Bollinger Bands (20, 2) 'One Man Army' on NIFTY: a candle wholly above the upper band, then the "
                  "very next candle breaking its low, buys the ATM put (wholly below the lower band and its high broken, the ATM "
                  "call); stop at the signal candle's other end, target the middle band; 5-minute candles until 9:30, then 15-minute",
                  chan="ROSHAN MISHRA 07", video="NWwcFTL6gGs", tfs=(1,), limits="L3")


def _ros01_ctx(ctx_, picks, days, di):
    day = days[di]
    b5, b15 = _series(days, di, 5, n_prev=1), _series(days, di, 15, n_prev=2)
    if int((b5.off < 0).sum()) < 20 or int((b15.off < 0).sum()) < 20:
        return
    m5, u5, l5 = I.bollinger(b5.c, 20, 2.0)            # Bollinger 20, 2 (03:00) on an SMA basis (03:03)
    m15, u15, l15 = I.bollinger(b15.c, 20, 2.0)
    c5, c15 = _closed_today(b5), _closed_today(b15)
    sigs = sorted([(d, 5, j) for j, d in c5 if int(b5.start[j]) <= T(9, 25)]   # the first three 5-minute candles (04:43),
                  + [(d, 15, j) for j, d in c15])      # then 15 minutes (04:50; A: the 09:15 candle on, the 5-minute one first)
    ist = _ist_min(day)
    exp_i = 1 if day.exp and day.exp[0] == day.date else 0   # next week's contract on expiry day (A)

    def mid_at(i):                                     # the middle band of the last closed candle of the active chart (A)
        bars, mid = (c5, m5) if int(ist[i]) < T(9, 30) else (c15, m15)
        last = None
        for j, d in bars:
            if d > i:
                break
            last = j
        return float(mid[last]) if last is not None else np.nan

    busy = -1
    for d, tf, j in sigs:
        if d <= busy:                                  # one position at a time (A)
            continue
        b, up, lo = (b5, u5, l5) if tf == 5 else (b15, u15, l15)
        S_h, S_l = float(b.h[j]), float(b.l[j])
        side = -1 if S_l > up[j] else 1 if S_h < lo[j] else 0   # wholly outside, not touching, at its close (06:53)
        if not side:
            continue
        nxt0, nxt1 = int(b.start[j]) + tf, int(b.start[j]) + 2 * tf
        i_in = None
        for i in range(d + 1, len(day.t)):             # the very next candle only (07:35)
            if int(ist[i]) >= min(nxt1, T(14, 46)):    # entries to 14:45 (A)
                break
            s = float(day.spot[i])
            if int(ist[i]) < nxt0 or not np.isfinite(s):
                continue
            if side < 0 and s > S_h or side > 0 and s < S_l:
                break                                  # the wrong side broken first: no trade (09:02)
            if side < 0 and s < S_l or side > 0 and s > S_h:
                i_in = i                               # its low broken buys the put (07:45), its high the call (08:51)
                break
        if i_in is None:
            continue
        stop = S_h if side < 0 else S_l                # stop at the signal candle's high (08:15) / low (08:28)
        i_out = None
        for i in range(i_in + 1, len(day.t)):
            s = float(day.spot[i])
            if not np.isfinite(s):
                continue
            mb = mid_at(i)
            if side * (s - stop) <= 0 or (np.isfinite(mb) and side * (s - mb) >= 0):   # the target is the middle band (08:20)
                i_out = i
                break
        _leg_atm(ctx_, picks, "ROS-01", day, i_in, side, i_out, abs(float(day.spot[i_in]) - stop), exp_i=exp_i)
        busy = i_out if i_out is not None else len(day.t)


ros01, ros01_x = _place2("ROS-01")


# ── SAH-01 SAHI: three charts on 5 minutes - NIFTY vs its 9 EMA, the ATM call and put premiums vs their VWAPs ─────────
META_SAH01 = dict(sid="SAH-01", name="Three-chart scalp on 5 minutes: NIFTY closing above its 9 EMA while the ATM call closes above its "
                  "VWAP and the ATM put below its VWAP buys the ATM call (all three the other way buys the put); held until the "
                  "opposite three-chart close, which reverses the position", chan="SAHI", video="jrwFRJsvTNI", tfs=(1,),
                  limits="L3")


def _sah01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # all three charts on 5 minutes (03:37); the previous session seeds the EMA (A)
    if int((b.off < 0).sum()) < 20 or not day.exp:
        return
    e9 = I.ema(b.c, 9)                                 # the 9 EMA on NIFTY (02:37)
    memo = {}

    def vwap_at(key, i):                               # the premium's session VWAP to snapshot i (03:06): 1-minute mids weighted
        if key not in memo:                            # by each minute's traded volume, from 09:15 (A)
            m, v = _mids(day, key), _minute_vol(day, key)
            ok = np.isfinite(m) & (v > 0)
            memo[key] = (m, np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0)))
        m, pv, vv = memo[key]
        return (pv[i] / vv[i] if vv[i] > 0 else np.nan), m[i]

    def signal(j, d):
        atm = _atm(day, d)                             # the same ATM strike for the call and the put (06:45)
        kc, kp = _key(day, atm, "C"), _key(day, atm, "P")
        if kc is None or kp is None or not _fin(e9[j]):
            return 0, kc, kp
        vc, mc = vwap_at(kc, d)
        vp, mp = vwap_at(kp, d)
        if not _fin(vc, mc, vp, mp):
            return 0, kc, kp
        if b.c[j] > e9[j] and mc > vc and mp < vp:     # NIFTY above the EMA (03:24), the call above (04:27), the put below (04:34)
            return 1, kc, kp
        if b.c[j] < e9[j] and mc < vc and mp > vp:     # the put side (04:41, 04:56, 05:08)
            return -1, kc, kp
        return 0, kc, kp

    pos = None                                         # (side, decision snapshot, contract, NIFTY close, EMA)
    for j, d in _closed_today(b):
        s, kc, kp = signal(j, d)                       # all three on the same close (04:21)
        if pos is not None:
            if s != -pos[0]:
                continue
            side, d_in, key, c_in, e_in = pos          # the opposite three-chart close exits (05:16, 05:37) and reverses (A)
            _leg_key(ctx_, picks, "SAH-01", day, key, d_in, d, max(abs(c_in - e_in), 20.0))
            pos = None
        if s and T(9, 20) <= int(b.start[j]) + 5 <= T(14, 55):   # signals from the 09:20 close to 14:55 (A)
            pos = (s, d, kc if s > 0 else kp, float(b.c[j]), float(e9[j]))
    if pos is not None:
        side, d_in, key, c_in, e_in = pos              # held to the next opposite signal or 15:14
        _leg_key(ctx_, picks, "SAH-01", day, key, d_in, None, max(abs(c_in - e_in), 20.0))   # (A: sized on 20+ points)


sah01, sah01_x = _place2("SAH-01")


# ── SET-01 Smart & Easy Trade: the first 15-minute candle broken, stop at its other end, 1:2 ────────────────────────
META_SET01 = dict(sid="SET-01", name="First 15-minute candle breakout: NIFTY trading above the 9:15-9:30 high buys the ATM call (below the "
                  "low, the ATM put); stop at the candle's other end, target twice the risk on NIFTY, one trade a day",
                  chan="Smart & Easy Trade", video="wrmdlFVLztU", tfs=(1,), limits="L3")


def _set01_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the first 15-minute candle's high and low (00:43)
    if rng is None:
        return
    H, L, d0 = rng
    i_in = _first(day, d0, len(day.t) - 1, lambda s: s > H or s < L)   # the high (low) broken: a print beyond it (01:25, A)
    if i_in is None or int(_ist_min(day)[i_in]) > T(14, 30):           # no entries after 14:30 (A)
        return
    s_in = float(day.spot[i_in])
    side = 1 if s_in > H else -1
    stop = L if side > 0 else H                        # stop at the candle's low (high) (01:47)
    risk = side * (s_in - stop)
    if not risk > 0:
        return
    i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)  # about 1:2 (01:52)
    _atm_leg(ctx_, picks, "SET-01", day, i_in, side, i_out, risk)     # one trade a day (A)


set01, set01_x = _place2("SET-01")


# ── SHR-01 Sharma Research: 9 / 15 EMA pullback on 15 minutes, the signal candle's high (low) broken ───────────────────
META_SHR01 = dict(sid="SHR-01", name="9 / 15 EMA pullback on NIFTY 15 minutes: with EMA 9 above EMA 15, a candle dipping to EMA 9 and "
                  "closing back above it is the signal, and a print above its high buys the ATM call (the mirror, a red candle, the "
                  "put); stop at its low (high); out on a 15-minute close beyond EMA 15", chan="Sharma Research",
                  video="lqWRuRc58Ic", tfs=(1,), limits="L3")


def _shr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # the NIFTY 15-minute chart (00:34); earlier sessions seed the EMAs (A)
    if int((b.off < 0).sum()) < 40:
        return
    e9, e15 = I.ema(b.c, 9), I.ema(b.c, 15)
    bars = _closed_today(b)
    ist = _ist_min(day)
    busy, pend, scanned = -1, None, -1

    def trig(upto):                                    # the pending signal's high (low) broken by a print up to snapshot upto
        side, lvl, stop, d_sig = pend
        for i in range(max(d_sig, scanned) + 1, min(upto, len(day.t) - 1) + 1):
            if int(ist[i]) > T(14, 30):                # entries until 14:30 (A)
                return None
            s = float(day.spot[i])
            if np.isfinite(s) and side * (s - lvl) > 0:
                return i
        return None

    def enter(i):
        side, lvl, stop, d_sig = pend
        i_stop = _spot_exit(day, i, side, stop)        # stop at the signal low (02:17) / high (03:43)
        i_x = next((d for j, d in bars if d > i and side * (b.c[j] - e15[j]) < 0), None)   # a close beyond EMA 15 (02:58, 03:55)
        outs = [x for x in (i_stop, i_x) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "SHR-01", day, i, side, i_out, abs(float(day.spot[i]) - stop))   # an ATM option (07:35; A)
        return i_out if i_out is not None else len(day.t)

    for j, d in bars:
        if pend is not None:
            i = trig(d)
            scanned = d
            if i is not None:
                busy, pend = enter(i), None
        if d <= busy or not (_fin(e9[j]) and _fin(e15[j])):   # one position at a time (A)
            continue
        if e9[j] > e15[j] and b.l[j] <= e9[j] < b.c[j]:      # the bias (01:26); a pullback to EMA 9 reclaimed on the close (01:59, 02:07)
            pend = (1, float(b.h[j]), float(b.l[j]), d)     # bought on the break of its high (02:31)
        elif e9[j] < e15[j] and b.h[j] >= e9[j] > b.c[j] and b.c[j] < b.o[j]:   # a bearish signal candle (03:22, 03:33)
            pend = (-1, float(b.l[j]), float(b.h[j]), d)    # sold on the break of its low (03:49)
        else:
            continue
        scanned = d                                    # a newer signal candle replaces a pending one (A)
    if pend is not None and len(day.t):
        i = trig(len(day.t) - 1)
        if i is not None:
            enter(i)


shr01, shr01_x = _place2("SHR-01")


# ── SHT-01 Sahi Trade: the first 15-minute candle under 1%, broken on 5 minutes, target 1% ──────────────────────────
META_SHT01 = dict(sid="SHT-01", name="First 15-minute candle under 1%: when NIFTY's 9:30 close is within 1% of the previous close, the "
                  "first 5-minute candle breaking the 9:15-9:30 high buys the ATM call at its close (the low, the ATM put); stop at "
                  "the candle's other end, target 1% of NIFTY, one trade a day",
                  chan="Sahi Trade", video="-6zknc7Dmpg", tfs=(1,), limits="L3")


def _sht01_ctx(ctx_, picks, days, di):
    day = days[di]
    hlc = _prev_hlc(days, di)
    if hlc is None:
        return
    o, h, l, c, dec, start = _ibars(day, 15)           # the first 15-minute candle, 9:15-9:30 (01:21)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    if not abs(float(c[0]) / hlc[2] - 1) < 0.01:       # its move under 1% (01:54; A: the 9:30 close against the previous close)
        return
    H, L = float(h[0]), float(l[0])                    # mark its high and low (02:13)
    o5, h5, l5, c5, dec5, st5 = _ibars(day, 5)         # the break on a 5-minute candle (05:00)
    for j in range(len(c5)):
        if int(st5[j]) < T(9, 30):
            continue
        d = int(dec5[j])
        if d < 0 or int(st5[j]) + 5 > T(14, 30):       # breaks until 14:30 (A); no break, no trade (12:20)
            return
        up, dn = h5[j] > H, l5[j] < L
        if up and dn:
            return                                     # one candle through both ends: no trade (A)
        if not (up or dn):
            continue
        side = 1 if up else -1                         # the high broken buys the call, the low the put (02:32)
        s_in = float(c5[j])                            # entered at the breakout candle's close (05:31)
        stop = L if side > 0 else H                    # the stop at the first candle's other end (03:10, 03:15; a touch)
        if not side * (s_in - stop) > 0:
            return
        i_out = _spot_exit(day, d, side, stop, s_in * (1 + side * 0.01))   # the target 1% (02:51): all out (A)
        _atm_leg(ctx_, picks, "SHT-01", day, d, side, i_out, abs(s_in - stop))   # ATM weekly (A)
        return


sht01, sht01_x = _place2("SHT-01")


# ── SIX-01 StrategyIndex: the 15-minute opening range, the first 15-minute close beyond it, stop at its middle, 2R ────
META_SIX01 = dict(sid="SIX-01", name="15-minute opening range: the first 15-minute close above the 9:15-9:30 high buys the ATM call (below "
                  "the low, the ATM put); stop at the range's middle, target twice the risk on NIFTY, out at 15:00, one trade a day",
                  chan="StrategyIndex", video="XcOynA7I83M", tfs=(1,), limits="L3")


def _six01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)
    if len(c) < 2 or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    H, L = float(h[0]), float(l[0])                    # the 9:15-9:30 candle (01:12)
    mid_ = (H + L) / 2.0                               # the stop: the middle of the range (02:04)
    i1500 = _idx(day, T(15, 0))                        # out by 3 pm (02:31)
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(14, 30):         # candle closes up to 14:45, the last before the 15:00 exit (A)
            break
        side = 1 if c[j] > H else -1 if c[j] < L else 0            # a 15-minute CLOSE beyond the range (01:38)
        if not side:
            continue
        s_in = float(c[j])                                         # risk from the breakout candle's close (I)
        risk = side * (s_in - mid_)
        if not risk > 0:
            return
        i_out = _spot_exit(day, d, side, mid_, s_in + 2 * side * risk, upto=i1500 if i1500 >= 0 else None)   # 2R (02:12)
        if i_out is None and i1500 >= 0:
            i_out = i1500
        _atm_leg(ctx_, picks, "SIX-01", day, d, side, i_out, risk)
        return                                                     # the only trade of the day (04:47)


six01, six01_x = _place2("SIX-01")


# ── SPI-01 Sandeep Pai: the fifth 30-minute candle (11:15-11:45) broken, stop at its other end, 1:1 ─────────────────
META_SPI01 = dict(sid="SPI-01", name="Fifth 30-minute candle: after 11:45, NIFTY breaking the 11:15-11:45 candle's high buys the ATM call "
                  "(its low, the ATM put); stop at the candle's other end, target its own size beyond the level (1:1), one trade a day",
                  chan="Sandeep Pai", video="lGUA8e0hALQ", tfs=(1,), limits="L3")


def _spi01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 30)
    if len(c) < 5 or int(start[4]) != T(11, 15) or int(dec[4]) < 0:
        return
    H, L = float(h[4]), float(l[4])                    # the fifth 30-minute candle, 11:15-11:45 (00:58)
    R = H - L
    if not R > 0:
        return
    i_in = _first(day, int(dec[4]), len(day.t) - 1, lambda s: s > H or s < L)   # whichever way price breaks (01:30)
    if i_in is None or int(_ist_min(day)[i_in]) > T(14, 45):                     # entries until 14:45 (A)
        return
    s_in = float(day.spot[i_in])
    side = 1 if s_in > H else -1
    stop = L if side > 0 else H                        # stop at the candle's other end (01:42)
    tgt = H + R if side > 0 else L - R                 # 1:1 (01:53; 1:2 is the stated variant, not coded)
    i_out = _spot_exit(day, i_in, side, stop, tgt)
    _atm_leg(ctx_, picks, "SPI-01", day, i_in, side, i_out, abs(s_in - stop))   # one trade a day (A)


spi01, spi01_x = _place2("SPI-01")


# ── STX-01 STOXKART: a Parabolic SAR flip on 5 minutes, its candle's high (low) broken with RSI beyond 60 (40) ─────────
META_STX01 = dict(sid="STX-01", name="Parabolic SAR (0.01, 0.01, 0.2) flip on NIFTY 5 minutes: once the flip candle closes, a break of "
                  "its high buys the ATM call while RSI (14) is above 60 (its low, the ATM put, RSI below 40); stop 5 points beyond "
                  "the SAR dot, trailed with it; out when the SAR reverses", chan="STOXKART", video="fZ_EFAAvjt0", tfs=(1,),
                  limits="L3")


def _stx01_sar(b, step: float, cap: float):
    """Wilder's Parabolic SAR as yc_ind.psar, but returning the dot in force DURING each bar (known at the previous bar's
    close) and the trend after each bar's close (+1 dots below price, -1 above)."""
    n = len(b.c)
    dot, trend = np.full(n, np.nan), np.zeros(n, int)
    if n < 3:
        return dot, trend
    up = b.c[1] >= b.c[0]
    ep = b.h[1] if up else b.l[1]
    s = b.l[0] if up else b.h[0]
    af = step
    for i in range(2, n):
        s = s + af * (ep - s)
        if up:
            s = min(s, b.l[i - 1], b.l[i - 2])
            dot[i] = s
            if b.l[i] < s:
                up, s, ep, af = False, ep, b.l[i], step
            elif b.h[i] > ep:
                ep, af = b.h[i], min(af + step, cap)
        else:
            s = max(s, b.h[i - 1], b.h[i - 2])
            dot[i] = s
            if b.h[i] > s:
                up, s, ep, af = True, ep, b.h[i], step
            elif b.l[i] < ep:
                ep, af = b.l[i], min(af + step, cap)
        trend[i] = 1 if up else -1
    return dot, trend


def _stx01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes for intraday (09:13); the previous session warms up (A)
    if int((b.off < 0).sum()) < 30:
        return
    dot, trend = _stx01_sar(b, 0.01, 0.2)              # SAR start 0.01, step 0.01, max 0.2 (04:33)
    r = I.rsi(b.c, 14)                                 # RSI 14 (A: the period)
    bars = _closed_today(b)
    pos = {int(b.start[j]): j for j in np.flatnonzero(b.off == 0)}
    ist = _ist_min(day)
    bar_of = lambda x: pos.get(T(9, 15) + (int(ist[x]) - T(9, 15)) // 5 * 5)   # noqa: E731  (the 5-minute bar holding print x)
    busy = -1
    for n, (F, dF) in enumerate(bars):
        if dF <= busy or trend[F] == 0 or trend[F] == trend[F - 1]:
            continue                                   # F: the candle on which the dots changed side (04:01), confirmed at its close (05:47)
        side = int(trend[F])
        lvl = float(b.h[F]) if side > 0 else float(b.l[F])
        i_in, k_last = None, n
        for x in range(dF + 1, len(day.t)):
            if int(ist[x]) >= B2_LAST_ENTRY:           # entries 09:25-15:00 (A)
                break
            while k_last + 1 < len(bars) and bars[k_last + 1][1] <= x:
                k_last += 1
                if trend[bars[k_last][0]] != side:
                    break
            if trend[bars[k_last][0]] != side:
                break                                  # the SAR flipped back before the break: setup cancelled (A)
            s = float(day.spot[x])
            jr = bars[k_last][0]
            if np.isfinite(s) and int(ist[x]) >= T(9, 25) and side * (s - lvl) > 0 and _fin(r[jr]) \
                    and (r[jr] > 60 if side > 0 else r[jr] < 40):   # the flip candle's high (07:48) / low (06:08) broken, RSI (08:39)
                i_in = x
                break
        if i_in is None:
            continue
        i_out = None
        for x in range(i_in + 1, len(day.t)):          # stop just beyond the dot (06:50), trailed with it (07:02)
            k = bar_of(x)
            s = float(day.spot[x])
            if k is None or not np.isfinite(s) or not _fin(dot[k]):
                continue
            if side * (s - (float(dot[k]) - 5.0 * side)) <= 0:   # A: 5 points
                i_out = x
                break
        i_rev = next((d for j, d in bars if d > i_in and trend[j] != side), None)   # out on the next reversal (07:22)
        outs = [x for x in (i_out, i_rev) if x is not None]
        i_out = min(outs) if outs else None
        k0 = bar_of(i_in)
        risk = abs(float(day.spot[i_in]) - float(dot[k0])) + 5.0 if k0 is not None and _fin(dot[k0]) else 30.0
        _atm_leg(ctx_, picks, "STX-01", day, i_in, side, i_out, risk)   # ATM weekly (A)
        busy = i_out if i_out is not None else len(day.t)


stx01, stx01_x = _place2("STX-01")


# ── TCH-01 Trader Chitra: Camarilla S3-R3 with a Fibonacci on 5 minutes, half at 0.5, the rest at 0.618 ─────────────
META_TCH01 = dict(sid="TCH-01", name="Camarilla S3-R3 with a Fibonacci on 5 minutes: after NIFTY touches S3, a green candle closing above "
                  "the 0.236 level without reaching 0.382 buys the ATM call (after R3, a red candle closing below its 0.236 buys "
                  "the ATM put); stop at S3 / R3, half out at 0.5, the rest at 0.618",
                  chan="Trader Chitra", video="B5SpGbtsEsM", tfs=(1,), limits="L3")


def _tch01_ctx(ctx_, picks, days, di):
    day = days[di]
    hlc = _prev_hlc(days, di)                          # the previous session's high, low, close (A: TradingView's daily Camarilla)
    if hlc is None:
        return
    cm = _camarilla(*hlc)
    S3, R3 = cm["S3"], cm["R3"]                        # Pivot Points Standard, type Camarilla: S3 and R3 (05:04)
    W = R3 - S3
    if not W > 0:
        return
    lv = {1: lambda f: S3 + f * W, -1: lambda f: R3 - f * W}   # the long Fibonacci 0 at S3 (01:23), the put's 0 at R3 (03:44)
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute chart (00:53)
    armed = {1: False, -1: False}                      # a long only after price has touched S3, a put after R3 (08:00, I)
    busy = -1
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0:
            break
        if int(start[j]) > T(14, 40):                  # signal candles closing 09:20-14:45 (A)
            break
        if l[j] <= S3:
            armed[1] = True
        if h[j] >= R3:
            armed[-1] = True
        if d <= busy:                                  # one position at a time (A)
            continue
        side = 0
        if armed[1] and c[j] > o[j] and c[j] > lv[1](0.236) and h[j] < lv[1](0.382):
            side = 1                                   # a green candle closing above 0.236 (03:22), not one that reached 0.382 (10:32)
        elif armed[-1] and c[j] < o[j] and c[j] < lv[-1](0.236) and l[j] > lv[-1](0.382):
            side = -1                                  # a red candle closing below the put's 0.236 (04:32)
        if not side:
            continue
        armed[side] = False                            # a second trade that way needs a fresh touch (A)
        stop = S3 if side > 0 else R3                  # the stop is the 0 level: S3 for the call (03:15), R3 for the put (04:07)
        t1, t2 = lv[side](0.5), lv[side](0.618)        # half at 0.5, the second half at 0.618 (06:14, 06:31)
        i_a = _spot_exit(day, d, side, stop, t1)
        i_half, i_out = None, None
        if i_a is not None:
            if side * (float(day.spot[i_a]) - stop) <= 0:
                i_out = i_a                            # the stop before the first target
            else:
                i_half = i_a                           # the stop is not moved after the first half (A)
                i_out = i_a if side * (float(day.spot[i_a]) - t2) >= 0 else _spot_exit(day, i_a, side, stop, t2)
        _atm_leg(ctx_, picks, "TCH-01", day, d, side, i_out, abs(float(c[j]) - stop), i_half=i_half)   # ATM (A)
        busy = i_out if i_out is not None else len(day.t)


tch01, tch01_x = _place3("TCH-01", partial_be=False)


# ── TDD-01 Trade With Dr Devendra: EMA 9 above EMA 15, a green close above EMA 9, its high crossed ───────────────────
META_TDD01 = dict(sid="TDD-01", name="EMA 9 / EMA 15 on NIFTY 5 minutes: with EMA 9 above EMA 15, a green candle closing above EMA 9 "
                  "buys the ATM call when its high is crossed within three candles (the mirror buys the put); stop at that candle's "
                  "low (high); out on the first candle closing back across EMA 9", chan="Trade With Dr Devendra",
                  video="WpMaQNCQcjw", tfs=(1,), limits="L3")


def _tdd01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # a 1-5 minute chart (04:11; A: 5 minutes - one-minute candles are not recorded)
    if int((b.off < 0).sum()) < 30:
        return
    e9, e15 = I.ema(b.c, 9), I.ema(b.c, 15)            # EMA 9 (05:02) and EMA 15 (05:12); the previous session seeds them (A)
    bars = _closed_today(b)
    ist = _ist_min(day)
    busy, pend, scanned = -1, None, -1

    def trig(upto):                                    # the pending signal candle's high (low) crossed by a print up to snapshot upto
        side, lvl, stop, life, d_sig = pend
        for i in range(max(d_sig, scanned) + 1, min(upto, len(day.t) - 1) + 1):
            if int(ist[i]) >= min(life, B2_LAST_ENTRY):
                return None
            s = float(day.spot[i])
            if np.isfinite(s) and side * (s - lvl) > 0:
                return i
        return None

    def enter(i):
        side, lvl, stop, life, d_sig = pend
        i_stop = _spot_exit(day, i, side, stop)        # stop at the signal candle's low (10:44) / high (13:25)
        i_ema = next((d for j, d in bars if d > i and side * (b.c[j] - e9[j]) < 0), None)   # a close back across EMA 9 (11:25, 11:39)
        outs = [x for x in (i_stop, i_ema) if x is not None]
        i_out = min(outs) if outs else None
        _atm_leg(ctx_, picks, "TDD-01", day, i, side, i_out, abs(float(day.spot[i]) - stop))   # ATM weekly (A)
        return i_out if i_out is not None else len(day.t)

    for j, d in bars:
        if pend is not None:
            i = trig(d)
            scanned = d
            if i is not None:
                busy, pend = enter(i), None
        if d <= busy or not (_fin(e9[j]) and _fin(e15[j])):    # one position at a time (A)
            continue
        if e9[j] > e15[j] and b.c[j] > b.o[j] and b.c[j] > e9[j]:          # a green candle closing above EMA 9 after the cross (10:33)
            pend = (1, float(b.h[j]), float(b.l[j]), int(b.start[j]) + 20, d)   # bought above its high (10:39) within 3 candles (A)
        elif e9[j] < e15[j] and b.c[j] < b.o[j] and b.c[j] < e9[j]:        # the mirror: a red candle below EMA 9 (11:50, 11:55)
            pend = (-1, float(b.l[j]), float(b.h[j]), int(b.start[j]) + 20, d)
        else:
            continue
        scanned = d                                    # a newer signal candle replaces a pending one (A)
    if pend is not None and len(day.t):
        i = trig(len(day.t) - 1)                       # the forming candle's prints
        if i is not None:
            enter(i)


tdd01, tdd01_x = _place2("TDD-01")


# ── TMM-01 The Millionaires Mind (Sagar Sinha): 21 EMA breakout and pullback on 5 minutes, half at 1.5R ─────────────
META_TMM01 = dict(sid="TMM-01", name="21 EMA on 5 minutes: after a candle closes above the EMA from below, the first red candle within 3 "
                  "candles that still closes above it is bought on a break of its high (ATM call; the mirror buys the ATM put); "
                  "stop 1 point under its low, half at 1.5R, the rest at cost or on a close back below the EMA",
                  chan="The Millionaires Mind", video="wLP8CeYai48", tfs=(1,), limits="L3")


def _tmm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5-minute NIFTY candles, the EMA seeded with earlier sessions (A)
    if int((b.off < 0).sum()) < 60:
        return
    e = I.ema(b.c, 21)                                 # one indicator: EMA 21 (01:10)
    ist = _ist_min(day)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if d <= busy or j < 1 or not _fin(e[j], e[j - 1]):
            continue
        side = 1 if (b.c[j] > e[j] and b.c[j - 1] <= e[j - 1]) else \
            -1 if (b.c[j] < e[j] and b.c[j - 1] >= e[j - 1]) else 0   # a close through the EMA from below (02:32, 02:38); the put mirror (02:08, A)
        if not side:
            continue
        p = None
        for k in range(n + 1, n + 4):                  # a red candle within three candles of the breakout (03:02, 04:39)
            if k >= len(bars):
                return                                 # not closed yet: decided by a later run
            jk = bars[k][0]
            if side * (b.c[jk] - e[jk]) < 0:
                break                                  # a close back through the EMA first: the setup is off (04:55)
            if side * (b.c[jk] - b.o[jk]) < 0:
                p = k                                  # its close is not through the EMA (04:55)
                break
        if p is None:
            continue
        jp, dp = bars[p]
        lvl = float(b.h[jp]) + 1 if side > 0 else float(b.l[jp]) - 1      # just above the red candle's wick (05:02; 1 point, A)
        t_end = int(b.start[jp]) + 20 - 1              # the order lives for the next 3 candles (A)
        i_cx = next((dd for jj, dd in bars[p + 1:p + 4] if side * (b.c[jj] - e[jj]) < 0), None)  # cancelled by a close through the EMA (A)
        last = len(day.t) - 1
        for i in range(dp + 1, len(day.t)):
            if int(ist[i]) > min(t_end, T(14, 30)) or (i_cx is not None and i > i_cx):
                last = i - 1
                break
        i_in = _first(day, dp, last, lambda s: side * (s - lvl) >= 0)
        if i_in is None:
            continue
        seg = np.asarray(day.spot[dp + 1:i_in + 1], float)
        seg = seg[np.isfinite(seg)]
        ext = float(b.l[jp]) if side > 0 else float(b.h[jp])
        if len(seg):
            ext = min(ext, float(seg.min())) if side > 0 else max(ext, float(seg.max()))
        stop = ext - side * 1.0                        # a little below the red candle's low, or the lower low before the entry (03:37, 05:19, 05:44)
        R = side * (lvl - stop)
        if not R > 0:
            continue
        t1 = lvl + side * 1.5 * R                      # the first target 1.5R: half booked (03:57, 06:17)
        i_a = _spot_exit(day, i_in, side, stop, t1)
        i_half, i_out = None, None
        if i_a is not None:
            if side * (float(day.spot[i_a]) - stop) <= 0:
                i_out = i_a
            else:
                i_half = i_a                           # the rest: its stop at the entry (06:23, I) or a close back through the EMA (06:33)
                i_be = _spot_exit(day, i_a, side, lvl)
                i_ema = next((dd for jj, dd in bars if dd > i_a and side * (b.c[jj] - e[jj]) < 0), None)
                known = [x for x in (i_be, i_ema) if x is not None]
                i_out = min(known) if known else None
        _atm_leg(ctx_, picks, "TMM-01", day, i_in, side, i_out, R, i_half=i_half)   # ATM, current weekly expiry (A)
        busy = i_out if i_out is not None else len(day.t)


tmm01, tmm01_x = _place3("TMM-01", partial_be=False)


# ── VPD-01 Virendra Pandey: the opening-price ATM call and put, each on its own 5-minute chart with EMA 21 and EMA 34 ─
META_VPD01 = dict(sid="VPD-01", name="Opening-price ATM option on its own 5-minute chart with EMA 21 and EMA 34: after the premium has "
                  "closed below both EMAs, the first candle closing above both is the signal; buy the break of its high, stop at "
                  "its low; out when a candle closes below EMA 21 and the next breaks its low; every new cross re-enters (call "
                  "and put on their own)", chan="Virendra Pandey", video="YO8FtSB5Rp0", tfs=(1,), limits="FREE")


def _vpd01_side(day, prev, key):
    """[(entry snapshot, exit snapshot or None, risk fraction)] of one locked option's own 5-minute chart."""
    m = _mids(day, key)
    o, h, l, c, dec, start = _bars(day.t, m, 5)        # the option's own chart (17:21) on 5 minutes (08:34)
    pc = np.zeros(0)
    if prev is not None and key in prev.q:             # the chart's earlier candles warm the EMAs (A)
        pc = _bars(prev.t, _mids(prev, key), 5)[3]
    C = np.r_[pc, c]
    e21, e34 = I.ema(C, 21)[len(pc):], I.ema(C, 34)[len(pc):]   # 21 EMA (08:13) and 34 EMA (08:26)
    closes = {int(dec[j]): j for j in range(len(c)) if int(dec[j]) >= 0}
    i_end = _idx(day, T(15, 0))
    i_end = i_end if i_end >= 0 else len(day.t) - 1
    out, armed, pend, pos = [], False, None, None
    for x in range(len(day.t)):
        if pos is not None and x > pos[0] and np.isfinite(m[x]):
            if m[x] < pos[1] or (pos[2] is not None and x > pos[3] and m[x] < pos[2]):
                out.append((pos[0], x, pos[4]))        # the signal low (13:52), or the candle after a close under EMA 21 breaks its low
                pos, armed = None, False               # (12:56; the worked example 20:12-20:27): out, and armed afresh only by a close below both
        if pos is None and pend is not None and x > pend[0] and x < i_end and np.isfinite(m[x]) and m[x] > pend[1]:
            E = m[x]                                   # the break of the signal candle's high buys (12:53)
            pos, pend = [x, pend[2], None, -1, max((E - pend[2]) / E, MIN_RISK_FRAC)], None
        j = closes.get(x)
        if j is None or not _fin(e21[j], e34[j]):
            continue
        if pos is not None:                            # a close under EMA 21: the next candle breaking its low is the exit
            pos[2], pos[3] = (float(l[j]), x) if c[j] < e21[j] else (None, -1)
            continue
        if c[j] < e21[j] and c[j] < e34[j]:            # the premium first below both EMAs (11:24)
            armed, pend = True, None
        elif pend is not None and c[j] < e21[j]:       # a close below EMA 21 before the break cancels it (A: armed again)
            armed, pend = True, None
        elif armed and pend is None and c[j] > e21[j] and c[j] > e34[j] and T(9, 20) <= int(start[j]) + 5 <= T(15, 0):
            pend, armed = (x, float(h[j]), float(l[j])), False   # crosses from below to above both (11:33, 12:48); never when already above (12:20)
    if pos is not None:
        out.append((pos[0], None, pos[4]))             # held to 15:14
    return out


def _vpd01_ctx(ctx_, picks, days, di):
    day = days[di]
    i0 = _idx(day, T(9, 15))
    if i0 < 0 or not day.exp:
        return
    K = _atm(day, i0)                                  # the ATM of the opening price (05:59, 06:18), locked all day (06:42)
    prev = O.previous_session(days, di)
    for cp in ("C", "P"):                              # the buyer uses that strike's call and put (07:01); this week's expiry (A)
        key = _key(day, K, cp)
        if key is None:
            continue
        for i_in, i_out, rf in _vpd01_side(day, prev, key):   # every new cross re-enters (13:38)
            _leg(ctx_, picks, "VPD-01", day, key, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.95,
                 risk_frac=round(float(min(rf, 0.95)), 3))


vpd01, vpd01_x = _place2("VPD-01")


# ── VPD-02 Virendra Pandey: the expiry-day gamma blast - the 12:30 ATM call + put premium on 5 minutes with EMA 21 ────
META_VPD02 = dict(sid="VPD-02", name="Expiry-day gamma blast: on NIFTY's expiry day the 12:30 ATM call and put, charted together (call + "
                  "put premium) on 5 minutes with EMA 21; a candle closing above EMA 21 whose high the next candle breaks buys "
                  "both; stop at the signal candle's low; out when a candle closes below EMA 21 and the next breaks its low, else "
                  "held to the close; re-entries on fresh signals", chan="Virendra Pandey", video="asmpdqxIY-8", tfs=(1,),
                  limits="FREE")


def _vpd02_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # expiry day only (02:55)
        return
    x0 = _idx(day, T(12, 30))                          # after 12:30 (03:59): the ATM then (06:25), locked (23:16, the 17:23 example)
    if x0 < 0:
        return
    K = _atm(day, x0)
    kc, kp = _key(day, K, "C"), _key(day, K, "P")      # the call and the put of that strike (07:02)
    if kc is None or kp is None:
        return
    P = _mids(day, kc) + _mids(day, kp)                # the combined premium chart (07:39), from the open
    o, h, l, c, dec, start = _bars(day.t, P, 5)        # 5 minutes, EMA 21 of the close (10:03, 10:40)
    e21 = I.ema(c, 21)
    closes = {int(dec[j]): j for j in range(len(c)) if int(dec[j]) >= 0}
    i_end = _idx(day, T(15, 0))                        # no new entries from 15:00 (A)
    i_end = i_end if i_end >= 0 else len(day.t) - 1
    sig_bar, pos = None, None                          # sig_bar: (close snapshot, high, low) for the next candle only
    for x in range(x0, len(day.t)):
        px = P[x]
        if pos is not None and x > pos[0] and np.isfinite(px):
            if px < pos[1] or (pos[2] is not None and x > pos[3] and px < pos[2]):
                for k in (kc, kp):                     # the signal low (11:20, 11:25), or the candle after a close under
                    _leg(ctx_, picks, "VPD-02", day, k, day.t[pos[0]], day.t[x], frac=0.95, risk_frac=pos[4])   # EMA 21 breaks its low (17:36, 17:41)
                pos = None
        if pos is None and sig_bar is not None and x > sig_bar[0] and x < i_end and np.isfinite(px) and px > sig_bar[1]:
            pos = [x, sig_bar[2], None, -1, round(float(min(max((px - sig_bar[2]) / px, MIN_RISK_FRAC), 0.95)), 3)]
            sig_bar = None                             # the next candle breaks the high (12:13): buy both legs (12:20)
        j = closes.get(x)
        if j is None or not _fin(e21[j]) or int(start[j]) < T(12, 30):
            continue
        if pos is not None:
            pos[2], pos[3] = (float(l[j]), x) if c[j] < e21[j] else (None, -1)
            continue
        sig_bar = (x, float(h[j]), float(l[j])) if c[j] > e21[j] else None   # a close above EMA 21 (12:04); only the next candle
    if pos is not None:                                # may break it, else the next close above becomes the signal (re-entries 24:04)
        for k in (kc, kp):                             # no fixed target: held to the close (14:56), 15:14 on the desk
            _leg(ctx_, picks, "VPD-02", day, k, day.t[pos[0]], None, frac=0.95, risk_frac=pos[4])


vpd02, vpd02_x = _place2("VPD-02")


# ── YTT-01 Yours Telugu Trader: the first 30 minutes' range broken on a 15-minute close, 1:1 ──────────────────────────
META_YTT01 = dict(sid="YTT-01", name="First two 15-minute candles' range: the first 15-minute close above it buys the ATM call (below "
                  "it, the ATM put) at that close; stop at the breakout candle's other end (its middle when the candle is bigger "
                  "than the range); target the same distance (1:1); one trade a day", chan="Yours Telugu Trader",
                  video="QyOa5pHrPco", tfs=(1,), limits="L3")


def _ytt01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # the 15-minute chart, no indicators (00:19)
    if len(c) < 3 or int(start[0]) != T(9, 15) or int(dec[1]) < 0:
        return
    H, L = float(max(h[0], h[1])), float(min(l[0], l[1]))   # the range of the first two candles (01:09)
    for j in range(2, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) + 15 > B2_LAST_ENTRY:   # candles closing 10:00-15:00 (A)
            return
        side = 1 if c[j] > H else -1 if c[j] < L else 0   # a body close beyond the range (01:53); below it, a put (05:30)
        if not side:
            continue
        stop = float(l[j]) if side > 0 else float(h[j])   # the stop is the breakout candle (02:07)
        if h[j] - l[j] > H - L:
            stop = (float(h[j]) + float(l[j])) / 2.0   # half the candle when it is large (03:23; A: larger than the range)
        s_in = float(c[j])
        R = side * (s_in - stop)
        if not R > 0:
            return
        i_out = _spot_exit(day, d, side, stop, s_in + side * R)   # target = the stop's points, 1:1 (03:59)
        _atm_leg(ctx_, picks, "YTT-01", day, d, side, i_out, R)   # entry at that candle's close (A); ATM weekly (A)
        return                                         # one trade a day (A)


ytt01, ytt01_x = _place2("YTT-01")


# ═══ batch 3's context functions and records (iv_opt.context_fns and iv_strategies read these) ═══════════════════
CTX_FN = {
    "ALT-01": _alt01_ctx,
    "ANG-01": _ang01_ctx,
    "AWR-01": _awr01_ctx,
    "BTM-01": _btm01_ctx,
    "DDN-02": _ddn02_ctx,
    "DDN-03": _ddn03_ctx,
    "DML-01": _dml01_ctx,
    "DTG-01": _dtg01_ctx,
    "EQS-01": _eqs01_ctx,
    "HPL-01": _hpl01_ctx,
    "JRC-01": _jrc01_ctx,
    "LMN-01": _lmn01_ctx,
    "LTB-01": _ltb01_ctx,
    "MBL-01": _mbl01_ctx,
    "MKF-01": _mkf01_ctx,
    "MKF-02": _mkf02_ctx,
    "MLN-01": _mln01_ctx,
    "MMR-01": _mmr01_ctx,
    "MOS-01": _mos01_ctx,
    "MOS-02": _mos02_ctx,
    "MOS-03": _mos03_ctx,
    "MWM-01": _mwm01_ctx,
    "MWM-02": _mwm02_ctx,
    "PHN-02": _phn02_ctx,
    "PHN-03": _phn03_ctx,
    "PHN-04": _phn04_ctx,
    "PHN-05": _phn05_ctx,
    "PNT-01": _pnt01_ctx,
    "PRB-02": _prb02_ctx,
    "PRB-03": _prb03_ctx,
    "PRB-04": _prb04_ctx,
    "PTH-01": _pth01_ctx,
    "QBL-01": _qbl01_ctx,
    "ROS-01": _ros01_ctx,
    "SAH-01": _sah01_ctx,
    "SET-01": _set01_ctx,
    "SHR-01": _shr01_ctx,
    "SHT-01": _sht01_ctx,
    "SIX-01": _six01_ctx,
    "SPI-01": _spi01_ctx,
    "STX-01": _stx01_ctx,
    "TCH-01": _tch01_ctx,
    "TDD-01": _tdd01_ctx,
    "TMM-01": _tmm01_ctx,
    "VPD-01": _vpd01_ctx,
    "VPD-02": _vpd02_ctx,
    "YTT-01": _ytt01_ctx,
}
B3_META = [META_ALT01, META_ANG01, META_AWR01, META_BTM01, META_DDN02, META_DDN03, META_DML01, META_DTG01, META_EQS01,
           META_HPL01, META_JRC01, META_LMN01, META_LTB01, META_MBL01, META_MKF01, META_MKF02, META_MLN01, META_MMR01,
           META_MOS01, META_MOS02, META_MOS03, META_MWM01, META_MWM02, META_PHN02, META_PHN03, META_PHN04, META_PHN05,
           META_PNT01, META_PRB02, META_PRB03, META_PRB04, META_PTH01, META_QBL01, META_ROS01, META_SAH01, META_SET01,
           META_SHR01, META_SHT01, META_SIX01, META_SPI01, META_STX01, META_TCH01, META_TDD01, META_TMM01, META_VPD01,
           META_VPD02, META_YTT01]
SIDS_B3 = tuple(m["sid"] for m in B3_META)
