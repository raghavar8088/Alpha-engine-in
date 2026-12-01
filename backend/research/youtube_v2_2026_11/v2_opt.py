"""Version 2 option strategies on the recorded NIFTY option chain (the app's recorder: best bid / ask, OI and day volume
of the current and next weekly expiry, ATM +-12 strikes, every minute; ze_opt.py reads it). Buys fill at the recorded
ask and sales at the bid (the paper engine's contract markets); nothing is invented when a quote is missing.

CONTEXT(days) walks each recorded session minute by minute with only the snapshots known at that minute and decides,
per strategy, which contracts trade and when each position is opened and closed: {sid: {date: {contract: [legs]}}}.
The signal functions below are thin: they place the context's decisions on the contract's own minute rows (a decision
at minute t fills at the next recorded minute), with the strategy's stop for sizing; the engine prices every fill.
Markets: NIFTY_OPT (bought options), NIFTY_OPTS (sold options: margin about SPAN, catalog.MONEY)."""

from __future__ import annotations

import math
from types import SimpleNamespace

import numpy as np

import yt_ind as YI
from yc_common import sig
from yc_engine import XExits

import ze_more9 as X9
import ze_opt as O
from ze_common import sorted_out

T = lambda h, m: h * 60 + m  # noqa: E731
SELL_SIDS = ("DE2-01", "EL2-06", "OP2-01", "OP2-02", "AT2-01", "AT2-03", "SM2-01", "SM2-02", "QI2-01")
BUY_SIDS = ("CF2-02", "CF2-03", "NM2-01")


# ── quote helpers (index i = a minute of the chain day) ─────────────────────────────────────────────────────────────

def _q(day, key, i, col):
    a = day.q.get(key)
    if a is None or i < 0 or i >= len(a):
        return float("nan")
    v = float(a[i, col])
    return v if np.isfinite(v) and v > 0 else float("nan")


def bid(day, key, i):
    return _q(day, key, i, 1)


def ask(day, key, i):
    return _q(day, key, i, 2)


def mid(day, key, i):
    return O.mid_of(day, key, i)


def _ist(day, i) -> int:
    return day.ist_min(i)


def _idx(day, hhmm: int) -> int:
    i = O.at_minute(day, hhmm)
    return i if i >= 0 and O.ist_ok(day, i, hhmm) else -1


def _atm(day, i, step=50.0):
    s = float(day.spot[i]) if i >= 0 else float("nan")
    return float(round(s / step) * step) if np.isfinite(s) else float("nan")


def _key(day, strike, cp, exp_i=0):
    if not day.exp or not np.isfinite(strike):
        return None
    k = (day.exp[exp_i], float(strike), cp)
    return k if k in day.q else None


def _minute_vol(day, key):
    """Each minute's traded volume from the recorded cumulative day volume (never negative)."""
    a = day.q[key][:, 4].astype(float)
    v = np.where(np.isfinite(a), a, np.nan)
    v = np.maximum.accumulate(np.nan_to_num(v, nan=0.0))
    return np.r_[v[:1], np.diff(v)]


def _vwap(px, vol):
    """Running VWAP of a minute series (minutes without a price or volume carry the last value)."""
    num = den = 0.0
    out = np.full(len(px), np.nan)
    last = float("nan")
    for i in range(len(px)):
        if np.isfinite(px[i]) and vol[i] > 0:
            num += px[i] * vol[i]
            den += vol[i]
        if den > 0:
            last = num / den
        out[i] = last
    return out


def _mids(day, key):
    return np.array([mid(day, key, i) for i in range(len(day.t))])


def _bars5(t, x):
    """5-minute candles (o, h, l, c, last index) of a minute series from 09:15 IST; a candle closes at its last minute."""
    mins = ((t + 19800) // 60) % 1440
    slot = (mins - T(9, 15)) // 5
    o, h, l, c, last = [], [], [], [], []
    for s in np.unique(slot):
        idx = np.flatnonzero(slot == s)
        seg = x[idx]
        ok = np.isfinite(seg)
        if not ok.any():
            continue
        v = seg[ok]
        o.append(v[0]); h.append(v.max()); l.append(v.min()); c.append(v[-1]); last.append(int(idx[ok][-1]))
    return np.array(o), np.array(h), np.array(l), np.array(c), np.array(last, np.int64)


def _leg(ctx_, picks, sid, day, key, t_in, t_out=None, stop=None, **info):
    """Record one position: decided at minute t_in (fills at the next recorded minute), closed at the next minute after
    t_out (None: the strategy's own stop / target / clock decides)."""
    ctx_.setdefault(sid, {}).setdefault(day.date, {}).setdefault(key, []).append(
        {"t": int(t_in), "t_out": None if t_out is None else int(t_out), "stop": stop, **info})
    picks.setdefault(day.date, set()).add(key)


# ── the strategies' daily decisions ─────────────────────────────────────────────────────────────────────────────────

def _time_straddle(ctx_, picks, sid, day, hhmm, mult, strikes):
    i = _idx(day, hhmm)
    if i < 0:
        return
    for cp, strike in strikes(day, i):
        k = _key(day, strike, cp)
        if k is not None and np.isfinite(bid(day, k, i)):
            _leg(ctx_, picks, sid, day, k, day.t[i], None, mult=mult)


def _atm_pair(day, i):
    s = _atm(day, i)
    return [("C", s), ("P", s)]


def _strangle100(day, i):
    s = float(day.spot[i])
    if not np.isfinite(s):
        return []
    up = math.ceil((s + 100) / 50) * 50
    dn = math.floor((s - 100) / 50) * 50
    return [("C", float(up)), ("P", float(dn))]


def _at201(ctx_, picks, day):
    if O.days_to_expiry(day) > 3:
        return
    i0, i1 = _idx(day, T(9, 20)), _idx(day, T(9, 55))
    if i0 < 0 or i1 < 0:
        return
    for cp, strike in _atm_pair(day, i0):
        k = _key(day, strike, cp)
        if k is None:
            continue
        ms = [mid(day, k, i) for i in range(i0, i1 + 1)]
        ms = [x for x in ms if np.isfinite(x)]
        if len(ms) < 10:
            continue
        lo = min(ms)
        for i in range(i1 + 1, len(day.t)):
            if _ist(day, i) >= T(15, 5):
                break
            b_ = bid(day, k, i)
            if np.isfinite(b_) and b_ <= 0.9 * lo:
                _leg(ctx_, picks, "AT2-01", day, k, day.t[i], None, mult=1.4)
                break


def _sm201(ctx_, picks, day):
    i0 = _idx(day, T(9, 20))
    if i0 < 0:
        return
    for cp, strike in _atm_pair(day, i0):
        k = _key(day, strike, cp)
        if k is None:
            continue
        ref = mid(day, k, i0)
        if not np.isfinite(ref):
            continue
        for i in range(i0 + 1, len(day.t)):
            if _ist(day, i) >= T(15, 0):
                break
            b_ = bid(day, k, i)
            if np.isfinite(b_) and b_ <= ref - 5.0:
                _leg(ctx_, picks, "SM2-01", day, k, day.t[i], None, mult=1.25)
                break


def _sm202(ctx_, picks, day):
    """Rs 100 call and put at 9:19; when either leg's ask reaches 1.25x its sale, close both and re-enter the next
    minute at the strikes then nearest Rs 100 (twice a day); whatever is open is closed by the clock (15:10)."""
    i = _idx(day, T(9, 19))
    if i < 0:
        return
    re_left = 2
    while i is not None and i < len(day.t) and _ist(day, i) < T(15, 5):
        legs = []
        for cp in "CP":
            k = O.closest_premium(day, i, 100.0, cp)
            b_ = bid(day, k, i) if k is not None else float("nan")
            if k is None or not np.isfinite(b_):
                return
            legs.append((k, b_))
        hit = None
        for j in range(i + 1, len(day.t)):
            if _ist(day, j) >= T(15, 9):
                break
            if any(np.isfinite(ask(day, k, j)) and ask(day, k, j) >= 1.25 * px for k, px in legs):
                hit = j
                break
        for k, px in legs:
            _leg(ctx_, picks, "SM2-02", day, k, day.t[i], None if hit is None else day.t[hit], stop=1.25 * px)
        if hit is None or re_left == 0:
            return
        re_left -= 1
        i = hit + 1


def _straddle_series(day, i0):
    s = _atm(day, i0)
    kc, kp = _key(day, s, "C"), _key(day, s, "P")
    if kc is None or kp is None:
        return None
    mc, mp = _mids(day, kc), _mids(day, kp)
    comb = mc + mp
    vol = _minute_vol(day, kc) + _minute_vol(day, kp)
    return kc, kp, comb, _vwap(comb, vol)


def _at203(ctx_, picks, day):
    i0 = _idx(day, T(9, 16))
    if i0 < 0:
        return
    got = _straddle_series(day, i0)
    if got is None:
        return
    kc, kp, comb, vw = got
    o, h, l, c, last = _bars5(day.t, comb)
    vwc = vw[last]
    entries, pos = 0, None
    for j in range(1, len(c)):
        i = int(last[j])
        if _ist(day, i) < T(9, 20) or not np.isfinite(vwc[j]):
            continue
        if pos is None and entries < 6 and c[j] < vwc[j] and _ist(day, i) < T(15, 0):
            pos = i
            entries += 1
        elif pos is not None and c[j] > vwc[j]:
            for k in (kc, kp):
                px = mid(day, k, pos)
                _leg(ctx_, picks, "AT2-03", day, k, day.t[pos], day.t[i], stop=1.5 * px if np.isfinite(px) else None)
            pos = None
    if pos is not None:
        for k in (kc, kp):
            px = mid(day, k, pos)
            _leg(ctx_, picks, "AT2-03", day, k, day.t[pos], None, stop=1.5 * px if np.isfinite(px) else None)


def _pnf_columns(x, box, rev=3):
    """Point & Figure columns of a minute series as it arrives: for each minute, the column direction (+1 X / -1 O),
    the running column's extreme and the previous same-direction column's extreme; events: a new O column low one
    box below the previous O column's low (a double bottom sell) at that minute."""
    n = len(x)
    events = np.zeros(n, bool)
    last_x_top = np.full(n, np.nan)
    direction, top, bot = 0, np.nan, np.nan
    prev_o_low, cur_o_low, prev_x_top = np.nan, np.nan, np.nan
    for i in range(n):
        v = x[i]
        if not np.isfinite(v):
            last_x_top[i] = prev_x_top
            continue
        if direction == 0:
            top = bot = v
            direction = -1
            cur_o_low = v
        elif direction > 0:
            if v >= top + box:
                top = v
            elif v <= top - rev * box:
                prev_x_top = top
                direction, bot = -1, v
                prev_o_low, cur_o_low = cur_o_low, v
        else:
            if v <= bot - box:
                bot = v
                if np.isfinite(prev_o_low) and bot <= prev_o_low - box and cur_o_low > prev_o_low - box:
                    events[i] = True
                cur_o_low = min(cur_o_low, bot)
            elif v >= bot + rev * box:
                direction, top = 1, v
        last_x_top[i] = prev_x_top
    return events, last_x_top


def _de201(ctx_, picks, day):
    from datetime import date as _d
    if _d.fromisoformat(day.date).weekday() not in (4, 0, 1):          # Friday, Monday, Tuesday (NIFTY's expiry)
        return
    i0 = _idx(day, T(9, 16))
    if i0 < 0:
        return
    got = _straddle_series(day, i0)
    if got is None:
        return
    kc, kp, comb, vw = got
    p0 = comb[i0]
    if not np.isfinite(p0):
        return
    ev, xtop = _pnf_columns(comb, 0.005 * p0, 3)
    entries, pos = 0, None
    for i in range(i0 + 1, len(day.t)):
        t = _ist(day, i)
        if not (np.isfinite(comb[i]) and np.isfinite(vw[i])):
            continue
        if pos is None:
            if entries < 3 and T(9, 20) <= t <= T(14, 30) and ev[i] and comb[i] < vw[i]:
                top = xtop[i] if np.isfinite(xtop[i]) and xtop[i] > vw[i] else vw[i] + 10.0
                dist = min(max(top - comb[i], 1.0), 15.0)
                pos = (i, comb[i] + dist)
                entries += 1
            continue
        i_in, stop_c = pos
        if comb[i] >= stop_c or comb[i] > vw[i]:                # the P&F stop or a move back above the VWAP
            for k in (kc, kp):
                px = mid(day, k, i_in)
                _leg(ctx_, picks, "DE2-01", day, k, day.t[i_in], day.t[i], stop=1.5 * px if np.isfinite(px) else None)
            pos = None
    if pos is not None:
        i_in, stop_c = pos
        for k in (kc, kp):
            px = mid(day, k, i_in)
            _leg(ctx_, picks, "DE2-01", day, k, day.t[i_in], None, stop=1.5 * px if np.isfinite(px) else None)


def _spot_st(days, di):
    """Supertrend (10, 3) of 5-minute NIFTY spot candles over the previous and the current session, and each candle's
    (day index, last minute index)."""
    rows = []
    for dd in (di - 1, di):
        if dd < 0:
            continue
        o, h, l, c, last = X9._spot_bars(days[dd], 5)
        for j in range(len(c)):
            rows.append((o[j], h[j], l[j], c[j], dd, int(last[j])))
    if len(rows) < 12:
        return None
    a = np.array([r[:4] for r in rows], float)
    b = SimpleNamespace(o=a[:, 0], h=a[:, 1], l=a[:, 2], c=a[:, 3])
    line, dirn = YI.supertrend(b, 10, 3.0)
    return line, dirn, [(r[4], r[5]) for r in rows]


def _el206(ctx_, picks, days, di):
    day = days[di]
    dte = O.days_to_expiry(day)
    if dte not in (0, 1):
        return
    got = _spot_st(days, di)
    if got is None:
        return
    line, dirn, where = got
    for j, (dd, i) in enumerate(where):                       # the 09:15-09:20 candle of today: decided at 09:20
        if dd == di and _ist(day, i) >= T(9, 19):
            if not np.isfinite(line[j]):
                return
            cp = "P" if dirn[j] > 0 else "C"
            strike = float(round(line[j] / 100.0) * 100)
            k = _key(day, strike, cp)
            if k is not None and np.isfinite(bid(day, k, i)):
                _leg(ctx_, picks, "EL2-06", day, k, day.t[i], None, mult=1.5 if dte == 1 else 2.0,
                     tp=0.30 if dte == 1 else None)
            return


def _pcr(day, i):
    if not day.exp:
        return float("nan")
    e = day.exp[0]
    call = put = 0.0
    for (ex, strike, cp), a in day.q.items():
        if ex != e:
            continue
        oi = a[i, 3] if i < len(a) else np.nan
        if np.isfinite(oi) and oi > 0:
            if cp == "C":
                call += oi
            else:
                put += oi
    return put / call if call > 0 else float("nan")


def _nm201(ctx_, picks, day):
    i_a, i_z = _idx(day, T(10, 15)), _idx(day, T(13, 0))
    if i_a < 0 or i_z < 0:
        return
    for i in range(i_a, i_z + 1):
        pcr = _pcr(day, i)
        if not np.isfinite(pcr) or 0.70 < pcr < 1.5:
            continue
        cp = "C" if pcr >= 1.5 else "P"
        k = _key(day, _atm(day, i), cp)
        if k is None:
            continue
        mids = _mids(day, k)
        vw = _vwap(mids, _minute_vol(day, k))
        if not (np.isfinite(mids[i]) and np.isfinite(vw[i])):
            continue
        was_above = np.nanmax(np.where(np.arange(len(mids)) < i, mids / np.where(vw > 0, vw, np.nan), np.nan)) >= 1.05
        if was_above and mids[i] <= vw[i] and np.isfinite(ask(day, k, i)):
            _leg(ctx_, picks, "NM2-01", day, k, day.t[i], None, frac=0.25)
            return


def _cf202(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None or not len(prev.spot) or not len(day.spot):
        return
    pc = float(prev.spot[np.flatnonzero(np.isfinite(prev.spot))[-1]]) if np.isfinite(prev.spot).any() else float("nan")
    o, h, l, c, last = X9._spot_bars(day, 5)
    if len(c) < 4 or not np.isfinite(pc):
        return
    gap = (o[0] - pc) / pc
    if abs(gap) < 0.003:
        return
    side = -1 if gap > 0 else 1                               # gap up: fill down (buy the put); gap down: the call
    lvl = l[0] if gap > 0 else h[0]
    broke = None
    for j in range(1, len(c)):
        if _ist(day, int(last[j])) >= T(10, 30) and broke is None:
            return
        if broke is None:
            if (side < 0 and c[j] < lvl) or (side > 0 and c[j] > lvl):
                broke = j
            continue
        if _ist(day, int(last[j])) >= T(11, 30):
            return
        retest = (side < 0 and h[j] >= lvl - 3 and c[j] < lvl) or (side > 0 and l[j] <= lvl + 3 and c[j] > lvl)
        if not retest:
            continue
        i = int(last[j])
        cp = "P" if side < 0 else "C"
        k = _key(day, _atm(day, i), cp)
        if k is None or not np.isfinite(ask(day, k, i)):
            return
        stop_lvl = h[j] + 1 if side < 0 else l[j] - 1
        out_i = None
        for ii in range(i + 1, len(day.t)):
            s = day.spot[ii]
            if not np.isfinite(s):
                continue
            if (side < 0 and (s <= pc or s >= stop_lvl)) or (side > 0 and (s >= pc or s <= stop_lvl)):
                out_i = ii
                break
        _leg(ctx_, picks, "CF2-02", day, k, day.t[i], None if out_i is None else day.t[out_i], frac=0.40)
        return


def _cf203(ctx_, picks, day):
    o, h, l, c, last = X9._spot_bars(day, 5)
    if len(c) < 6:
        return
    for j in range(2, len(c) - 1):
        if _ist(day, int(last[j])) < T(9, 25):
            continue
        if _ist(day, int(last[j])) >= T(13, 0):
            return
        hi_before, lo_before = float(np.max(h[:j])), float(np.min(l[:j]))
        for side in (1, -1):
            brk = (side > 0 and c[j] > hi_before) or (side < 0 and c[j] < lo_before)
            if not brk or j + 1 >= len(c):
                continue
            ins = j + 1
            if not (h[ins] <= h[j] and l[ins] >= l[j]):
                continue
            trig = h[ins] if side > 0 else l[ins]
            first_i = int(last[ins]) + 1
            end_i = int(last[min(ins + 2, len(c) - 1)])
            for i in range(first_i, min(end_i, len(day.t) - 1) + 1):
                s = day.spot[i]
                if not np.isfinite(s) or not ((side > 0 and s > trig) or (side < 0 and s < trig)):
                    continue
                cp = "C" if side > 0 else "P"
                k = _key(day, _atm(day, i), cp)
                if k is None or not np.isfinite(ask(day, k, i)):
                    return
                stop_lvl = l[j] - 8 if side > 0 else h[j] + 8
                out_i = None
                for ii in range(i + 1, len(day.t)):
                    sp = day.spot[ii]
                    if np.isfinite(sp) and ((side > 0 and sp <= stop_lvl) or (side < 0 and sp >= stop_lvl)):
                        out_i = ii
                        break
                    jj = int(np.searchsorted(last, ii))      # a 5-minute close beyond the previous candle's extreme
                    if jj < len(last) and int(last[jj]) == ii and jj >= 1 and jj > ins:
                        if (side > 0 and c[jj] < l[jj - 1]) or (side < 0 and c[jj] > h[jj - 1]):
                            out_i = ii
                            break
                _leg(ctx_, picks, "CF2-03", day, k, day.t[i], None if out_i is None else day.t[out_i], frac=0.40)
                return
            return
    return


def CONTEXT(days):
    """(context, picks) of the Version 2 option books over the given chain days."""
    ctx_: dict = {sid: {} for sid in SELL_SIDS + BUY_SIDS}
    picks: dict = {}
    for di, day in enumerate(days):
        if not len(day.t) or not day.exp:
            continue
        try:
            _time_straddle(ctx_, picks, "OP2-01", day, T(13, 0), 1.3, _atm_pair)
            _time_straddle(ctx_, picks, "OP2-02", day, T(12, 30), 1.3, _strangle100)
            _time_straddle(ctx_, picks, "QI2-01", day, T(9, 20), 3.0, _atm_pair)
            _at201(ctx_, picks, day)
            _sm201(ctx_, picks, day)
            _sm202(ctx_, picks, day)
            _at203(ctx_, picks, day)
            _de201(ctx_, picks, day)
            _el206(ctx_, picks, days, di)
            _nm201(ctx_, picks, day)
            _cf202(ctx_, picks, days, di)
            _cf203(ctx_, picks, day)
        except Exception:  # noqa: BLE001 - one day's odd quotes must not stop the other days or the desk
            continue
    return ctx_, picks


# ── the signal functions (one per strategy, run on each picked contract-day) ──────────────────────────────────────

def _legs_of(p, sid, m):
    return (((p or {}).get("ctx") or {}).get(sid) or {}).get(getattr(m, "chain_date", None), {}).get(
        getattr(m, "contract", None)) or []


def _signals(m, B, p, sid, side):
    b = B[1]
    out = []
    for leg in _legs_of(p, sid, m):
        j = X9._row_at(m, leg["t"])
        if j < 0 or j + 1 >= len(m.t):
            continue
        px = float(b.c[j])
        if leg.get("stop") is not None and np.isfinite(leg["stop"]):
            stop = float(leg["stop"])
        elif leg.get("mult"):
            stop = px * float(leg["mult"])
        else:
            stop = px * (1 - float(leg.get("frac") or 0.25)) if side > 0 else px * 1.3
        if (side < 0 and stop <= px) or (side > 0 and stop >= px):
            continue
        info = {"t_out": leg.get("t_out")}
        tgt = None
        if leg.get("tp"):
            tgt = px * float(leg["tp"])
        out.append(sig(b, j, side, stop, sid.replace("-", "") + ("_SELL" if side < 0 else "_BUY"), target_px=tgt, info=info))
    return sorted_out(out)


def _exit_flags(m, B, p, sid):
    b = B[1]
    flag = np.zeros(len(b.c), bool)
    for leg in _legs_of(p, sid, m):
        if leg.get("t_out") is not None:
            j = X9._row_at(m, leg["t_out"])
            if j >= 0:
                flag[j] = True
    return flag


def _sell(sid):
    def fn(m, B, p, cache):
        return _signals(m, B, p, sid, -1)

    def ex(m, B, p, cache):
        b = B[1]
        f = _exit_flags(m, B, p, sid)
        if sid == "EL2-06":                                    # out on a 5-minute close of the option above its own Supertrend
            b5 = B[5]
            line, dirn = YI.supertrend(b5, 10, 3.0)
            up = np.zeros(len(b.c), bool)
            for j in range(1, len(b5.c)):
                if dirn[j] > 0 and dirn[j - 1] <= 0:
                    up[int(b5.i1[j])] = True
            f = f | up
        return XExits(target_r=None, xbars=b, xlong=np.zeros(len(b.c), bool), xshort=f)
    return fn, ex


def _buy(sid, partial=False, target_r=None):
    def fn(m, B, p, cache):
        return _signals(m, B, p, sid, 1)

    def ex(m, B, p, cache):
        b = B[1]
        f = _exit_flags(m, B, p, sid)
        if partial:
            return XExits(target_r=target_r, partial_at_r=1.0, partial_be=True, xbars=b, xlong=f,
                          xshort=np.zeros(len(b.c), bool))
        return XExits(target_r=target_r, xbars=b, xlong=f, xshort=np.zeros(len(b.c), bool))
    return fn, ex


FNS = {sid: _sell(sid) for sid in SELL_SIDS}
FNS["CF2-02"] = _buy("CF2-02")
FNS["CF2-03"] = _buy("CF2-03")
FNS["NM2-01"] = _buy("NM2-01", partial=True, target_r=3.0)
