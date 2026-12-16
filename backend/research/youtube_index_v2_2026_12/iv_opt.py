"""Index option buying, Version 2 (1 Dec 2026): the coded strategies of the owner's 100-channel index option-buying list
("list I"), on the app's recorded option chains (Angel One best bid / ask, open interest and day volume, every minute).
Rules are in iv_spec.py (E = stated in the video, I = inferred, A = our assumption so the rule can run); this file is the
code of those rules, version v1.

Two kinds of strategy:
- premium-chart strategies (the video reads the option's own chart): the strategy function runs on each picked
  contract-day (its quotes plus the previous session's, so indicators have their history at the open) with the
  engine's own bars, as the channel-shortlist study's QM-01 / QM-02 do;
- index-chart strategies (the video reads NIFTY): CONTEXT walks each recorded session minute by minute, builds the
  index bars from the recorder's own NIFTY prints, decides when a position opens and closes using only what was known
  at that minute, and picks the contract; the strategy function places those decisions on the contract's rows.

Either way an order decided at minute t fills at the next recorded minute: buys at the recorded ask, sales at the bid,
with NSE option costs (ze_opt). A bar counts as closed only once its last minute (or a later minute) is recorded, so a
live cycle and a later replay take the same decisions; nothing is invented when a quote is missing.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

import yc_ind as I
import yt_ind as YI
import ze_more9 as X9
import ze_opt as O
from yc_common import ctx, sig
from yc_engine import XExits
from ze_common import sorted_out
from ze_more4 import _cached, _fin

T = lambda h, m: h * 60 + m  # noqa: E731
OPT_STEP = 50.0                       # NIFTY strike step
SIDS_PREMIUM = ("DDN-01", "SBH-01", "MKV-01", "ALG-01", "AMT-01")
SIDS_INDEX = ("RSN-01", "LWM-01")
SIDS_B2 = ("TDH-01", "PHN-01", "PRB-01", "ATN-01", "MKR-01", "ABX-01", "HMA-01", "STS-01", "VJI-01", "DKN-01", "DKN-02")   # batch 2 (YouTube search)
SIDS = SIDS_PREMIUM + SIDS_INDEX + SIDS_B2


# ── chain helpers (i = a minute of the chain day) ────────────────────────────────────────────────────────────────────

def _q(day, key, i, col):
    a = day.q.get(key)
    if a is None or i < 0 or i >= len(a):
        return float("nan")
    v = float(a[i, col])
    return v if np.isfinite(v) and v > 0 else float("nan")


def ask(day, key, i):
    return _q(day, key, i, 2)


def bid(day, key, i):
    return _q(day, key, i, 1)


def mid(day, key, i):
    return O.mid_of(day, key, i)


def _idx(day, hhmm: int) -> int:
    """The snapshot for hh:mm IST (the first at or after it, at most 3 minutes late), else -1."""
    i = O.at_minute(day, hhmm)
    return i if i >= 0 and O.ist_ok(day, i, hhmm) else -1


def _atm(day, i, step=OPT_STEP) -> float:
    s = float(day.spot[i]) if 0 <= i < len(day.spot) else float("nan")
    return float(round(s / step) * step) if np.isfinite(s) else float("nan")


def _key(day, strike, cp, exp_i=0):
    if not day.exp or not np.isfinite(strike):
        return None
    k = (day.exp[min(exp_i, len(day.exp) - 1)], float(strike), cp)
    return k if k in day.q else None


def _mids(day, key) -> np.ndarray:
    """mid() at every minute of the day, as one array operation (the same numbers; a premium chart asks for hundreds)."""
    a, n = day.q.get(key), len(day.t)
    if a is None or len(a) < n:
        return np.array([mid(day, key, i) for i in range(n)])
    b, k = a[:n, 1], a[:n, 2]
    ok = np.isfinite(b) & np.isfinite(k) & (b > 0) & (k >= b)
    return np.where(ok, (b + k) / 2.0, np.nan).astype(float)


def _minute_vol(day, key) -> np.ndarray:
    """Each minute's traded volume from the recorded cumulative day volume (never negative)."""
    a = day.q[key][:, 4].astype(float)
    v = np.maximum.accumulate(np.nan_to_num(np.where(np.isfinite(a), a, np.nan), nan=0.0))
    return np.r_[v[:1], np.diff(v)]


# ── bars from minute snapshots, closed only when known to be closed ──────────────────────────────────────────────────

def _bars(t, x, minutes: int):
    """`minutes`-bars of a minute series from 09:15 IST (o, h, l, c, dec, start): `dec` is the index of the snapshot at
    which the bar is known to be closed - its last minute if that was recorded, else the first snapshot of a later bar,
    else -1 (still forming); `start` is the bar's first IST minute. Snapshots without a value are skipped."""
    t = np.asarray(t, np.int64)
    mins = ((t + 19800) // 60) % 1440
    slot = (mins - T(9, 15)) // minutes
    o, h, l, c, dec, start = [], [], [], [], [], []
    keys = np.unique(slot[slot >= 0])
    for n, s in enumerate(keys):
        idx = np.flatnonzero(slot == s)
        seg = x[idx]
        ok = np.isfinite(seg)
        if not ok.any():
            continue
        v = seg[ok]
        last_min = T(9, 15) + (int(s) + 1) * minutes - 1
        if int(mins[idx[-1]]) >= last_min:
            d = int(idx[-1])
        else:
            later = np.flatnonzero(slot > s)
            d = int(later[0]) if len(later) else -1
        o.append(v[0]); h.append(v.max()); l.append(v.min()); c.append(v[-1]); dec.append(d)
        start.append(T(9, 15) + int(s) * minutes)
    return (np.array(o, float), np.array(h, float), np.array(l, float), np.array(c, float), np.array(dec, np.int64),
            np.array(start, np.int64))


_MEMO: dict = {}                      # index bars of one CONTEXT call (the same list of days), shared by its strategies


def _ibars(day, minutes: int):
    """_bars of a day's NIFTY prints, computed once per CONTEXT call (read-only: never change the arrays)."""
    key = ("b", id(day), len(day.t), minutes)
    got = _MEMO.get(key)
    if got is None:
        got = _MEMO[key] = _bars(day.t, np.asarray(day.spot, float), minutes)
    return got


def _series(days, di, minutes, n_prev=6):
    """Index bars over the previous `n_prev` recorded sessions and day di, for indicators that need history: a
    namespace of arrays (o, h, l, c) plus, per bar, its day offset (0 = day di) and its decision snapshot on day di
    (-1 on earlier days or while forming). Computed once per CONTEXT call (read-only: never change the arrays)."""
    key = ("s", id(days), len(days), di, len(days[di].t), minutes, n_prev)
    got = _MEMO.get(key)
    if got is not None:
        return got
    O_, H_, L_, C_, D_, S_, OFF = [], [], [], [], [], [], []
    for k in range(max(0, di - n_prev), di + 1):
        day = days[k]
        o, h, l, c, dec, st = _ibars(day, minutes)
        off = k - di
        if off < 0:
            dec = np.where(dec >= 0, -2, -2)         # earlier sessions: closed, no decision on day di
        O_.append(o); H_.append(h); L_.append(l); C_.append(c); D_.append(dec); S_.append(st); OFF.append(np.full(len(c), off))
    cat = lambda xs, dt=float: np.concatenate(xs).astype(dt) if xs else np.zeros(0, dt)  # noqa: E731
    got = _MEMO[key] = SimpleNamespace(o=cat(O_), h=cat(H_), l=cat(L_), c=cat(C_), dec=cat(D_, np.int64),
                                       start=cat(S_, np.int64), off=cat(OFF, np.int64))
    return got


def _closed(b, j) -> bool:
    """Bar j of a _series is closed (earlier sessions always; day di once its decision snapshot exists)."""
    return int(b.off[j]) < 0 or int(b.dec[j]) >= 0


def _leg(ctx_, picks, sid, day, key, t_in, t_out=None, **info):
    """One position decided at minute t_in (it fills at the next recorded minute), closed at the next minute after
    t_out (None: the strategy's stop, target or the session's end decides)."""
    ctx_.setdefault(sid, {}).setdefault(day.date, {}).setdefault(key, []).append(
        {"t": int(t_in), "t_out": None if t_out is None else int(t_out), **info})
    picks.setdefault(day.date, set()).add(key)


MIN_RISK_FRAC = 0.10                  # sizing floor: a trade is sized as if its stop were at least 10% of the premium away


def _unit(px: float, risk: float) -> float:
    """The risk unit a trade is sized on: its own risk, never under MIN_RISK_FRAC of the premium (so one trade never
    stakes most of the account on a stop a few paise away)."""
    return max(float(risk), MIN_RISK_FRAC * float(px), 0.05)


def _pick(ctx_, picks, sid, day, key, **info):
    """A contract a premium-chart strategy watches that day (its info: what the strategy needs from the context)."""
    ctx_.setdefault(sid, {}).setdefault(day.date, {})[key] = info
    picks.setdefault(day.date, set()).add(key)


# ═══ DDN-01 DD Nifty (Upsurge Club): on the option's own 5-minute chart, a close above the Supertrend (10, 3) with RSI
#     (14) above 70, above the option's R1 pivot and above the upper Bollinger Band (20, 2); the Supertrend is the stop
#     and the trailing exit; the call priced nearest 1% of NIFTY (calls only: the video keeps the put side for a course) ═

def _ddn01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(9, 16))
    if i < 0 or not day.exp:
        return
    s = float(day.spot[i])
    if not np.isfinite(s):
        return
    k = O.closest_premium(day, i, 0.01 * s, "C")
    if k is None:
        return
    r1 = X9._pivot_r1(O.previous_session(days, di), k)
    if np.isfinite(r1):
        _pick(ctx_, picks, "DDN-01", day, k, r1=float(r1))


def ddn01(m, B, p, cache):
    info = X9._info(p, "DDN-01", m)
    if info is None:
        return []
    r1 = float(info["r1"])
    last = m.n_days - 1
    b = B[5]
    cx = ctx(m, B, 5, cache)
    st, _ = cx.supertrend(10, 3.0)
    r14 = cx.rsi(14)
    _, up, _ = cx.bollinger(20, 2.0)
    c = b.c
    out = []
    for j in range(len(c)):
        if int(b.day[j]) != last or int(b.ist0[j]) < T(9, 20) or int(b.ist0[j]) >= T(15, 0):
            continue
        if not _fin(st[j], r14[j], up[j]):
            continue
        if c[j] > st[j] and r14[j] > 70 and c[j] > r1 and c[j] > up[j]:
            out.append(sig(b, j, 1, float(c[j]) * 0.5, "DDN01_ST_RSI_R1_BB_CE",
                           info={"risk_unit": _unit(float(c[j]), float(c[j]) - float(st[j]))}))
    return out


def ddn01_x(m, B, p, cache):
    b = B[5]
    st, _ = ctx(m, B, 5, cache).supertrend(10, 3.0)
    c = np.asarray(b.c, float)
    with np.errstate(invalid="ignore"):
        x = c < st
    return XExits(target_r=None, xbars=b, xlong=x, xshort=np.zeros(len(x), bool))


# ═══ SBH-01 Siddharth Bhanushali: NIFTY's second out-of-the-money call and put, each on its own 5-minute chart; a rising
#     22 SMA with ADX (8) back above 20 after being below it; a red then a green candle held on the MA; buy above the
#     green candle's high, stop below its low, 1:2 ═══════════════════════════════════════════════════════════════════

def _sbh01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(9, 16))
    if i < 0:
        return
    atm = _atm(day, i)
    for cp, strike in (("C", atm + 2 * OPT_STEP), ("P", atm - 2 * OPT_STEP)):
        k = _key(day, strike, cp)
        if k is not None:
            _pick(ctx_, picks, "SBH-01", day, k, cp=cp)


def sbh01(m, B, p, cache):
    info = X9._info(p, "SBH-01", m)
    if info is None:
        return []
    last = m.n_days - 1
    b = B[5]
    cx = ctx(m, B, 5, cache)
    ma = cx.sma(22)
    adx = _cached(cache, ("iv_adx8_5",), lambda: I.adx(b, 8)[0])
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for j in range(13, len(c) - 1):
        if int(b.day[j]) != last or int(b.ist0[j]) < T(9, 20) or int(b.ist0[j]) >= T(15, 0):
            continue
        if not _fin(ma[j], ma[j - 1], adx[j]):
            continue
        rising = ma[j] > ma[j - 1]
        strong = adx[j] > 20 and np.nanmin(adx[max(0, j - 12):j]) < 20       # back above 20 within the last hour
        pull = c[j - 1] < o[j - 1] and c[j] > o[j]                            # a red then a green candle
        held = l[j] <= ma[j] * 1.01 and c[j] > ma[j]                         # the green candle tested the MA and held
        if rising and strong and pull and held:
            trig = float(h[j]) + 0.05
            stop = float(l[j]) - 0.05
            exp_k = int(b.i1[min(j + 1, len(c) - 1)])                       # the buy stop lives for the next candle
            out.append(sig(b, j, 1, stop, "SBH01_22SMA_ADX8_" + info["cp"] + "E", entry_stop=trig, expire_k=exp_k,
                           info={"risk_unit": _unit(trig, trig - stop)}))
    return sorted_out(out)


def sbh01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ MKV-01 Malkansview (Vishal Malkan): the option's own 15-minute chart with RSI (14); the candle on which RSI breaks
#     above 60 is the alert candle: buy above its high, stop below its low, then hold candle by candle until one breaks
#     the previous candle's low; morning (9:15-11:30) and afternoon (13:30-15:30) zones ═══════════════════════════════

def _mkv01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(9, 16))
    if i < 0:
        return
    atm = _atm(day, i)
    for cp in "CP":
        k = _key(day, atm, cp)
        if k is not None:
            _pick(ctx_, picks, "MKV-01", day, k, cp=cp)


def mkv01(m, B, p, cache):
    info = X9._info(p, "MKV-01", m)
    if info is None:
        return []
    last = m.n_days - 1
    b = B[15]
    r14 = ctx(m, B, 15, cache).rsi(14)
    h, l = b.h, b.l
    out = []
    for j in range(1, len(b.c) - 1):
        if int(b.day[j]) != last:
            continue
        t0 = int(b.ist0[j])
        if not (T(9, 15) <= t0 < T(11, 30) or T(13, 30) <= t0 < T(15, 0)):
            continue
        if not _fin(r14[j], r14[j - 1]):
            continue
        if r14[j] > 60 >= r14[j - 1]:
            exp_k = int(b.i1[min(j + 1, len(b.c) - 1)])
            trig, stop = float(h[j]) + 0.05, float(l[j]) - 0.05
            out.append(sig(b, j, 1, stop, "MKV01_RSI60_ALERT_" + info["cp"] + "E", entry_stop=trig, expire_k=exp_k,
                           info={"risk_unit": _unit(trig, trig - stop)}))
    return sorted_out(out)


def mkv01_x(m, B, p, cache):
    b = B[15]
    lvl = np.asarray(b.l, float) - 0.05
    return XExits(target_r=None, trail=("level", b, lvl, np.full(len(lvl), np.nan)))


# ═══ ALG-01 AlgoTest: VWAP on the option charts - the ATM call and put fixed at 10:00; on each one's 5-minute premium
#     chart a close above the premium's own VWAP buys it, a close below exits; trades from 10:00, re-entries allowed ═══

def _alg01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(10, 0))
    if i < 0:
        return
    atm = _atm(day, i)
    for cp in "CP":
        k = _key(day, atm, cp)
        if k is not None:
            _pick(ctx_, picks, "ALG-01", day, k, cp=cp)


def _session_vwap_bars(m, b):
    """Each bar's VWAP of the picked day's premium (mid x minute volume, from the day's first recorded minute);
    NaN on the previous session's bars."""
    last = m.n_days - 1
    rows = np.asarray(m.day) == last
    px = np.where(rows, np.asarray(m.c, float), np.nan)
    v = np.where(rows, np.asarray(m.vol, float), 0.0)
    num = np.cumsum(np.nan_to_num(px) * v)
    den = np.cumsum(v)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw_rows = np.where(den > 0, num / den, np.nan)
    out = np.full(len(b.c), np.nan)
    for j in range(len(b.c)):
        if int(b.day[j]) == last:
            out[j] = vw_rows[int(b.i1[j])]
    return out


def alg01(m, B, p, cache):
    info = X9._info(p, "ALG-01", m)
    if info is None:
        return []
    last = m.n_days - 1
    b = B[5]
    vw = _cached(cache, ("iv_vwap_5",), lambda: _session_vwap_bars(m, b))
    c = b.c
    out = []
    for j in range(1, len(c)):
        if int(b.day[j]) != last or int(b.ist0[j]) + 5 <= T(10, 0) or int(b.ist0[j]) >= T(15, 0):
            continue
        if not _fin(vw[j], vw[j - 1]):
            continue
        if c[j] > vw[j] and c[j - 1] <= vw[j - 1]:
            out.append(sig(b, j, 1, float(c[j]) * 0.5, "ALG01_PREMIUM_VWAP_" + info["cp"] + "E",
                           info={"risk_unit": _unit(float(c[j]), float(c[j]) - float(vw[j]))}))
    return out


def alg01_x(m, B, p, cache):
    b = B[5]
    vw = _cached(cache, ("iv_vwap_5",), lambda: _session_vwap_bars(m, b))
    c = np.asarray(b.c, float)
    with np.errstate(invalid="ignore"):
        x = c < vw
    return XExits(target_r=None, xbars=b, xlong=x, xshort=np.zeros(len(x), bool))


# ═══ RSN-01 Roshan (Deepak Wadhwa's podcast): RSI (14) of NIFTY against its 20 EMA on both the 15-minute and the
#     5-minute chart; when both are above, the signal candle's high broken buys a call (both below: a put), the strike a
#     100-point one priced Rs 60-100; out when the 5-minute RSI crosses back (or takes 30% once the 15-minute turns),
#     trades done by 11:30 ═══════════════════════════════════════════════════════════════════════════════════════════

def _rsi_state(b, n=14, m_=20):
    r = I.rsi(b.c, n)
    e = I.ema(r, m_)
    return r, e


def _premium_pick(day, i, cp, lo=60.0, hi=100.0, aim=80.0, step=100.0):
    """The current expiry's cp contract on a `step`-point strike whose ask at minute i is within [lo, hi], nearest `aim`."""
    if not day.exp:
        return None
    best, bd = None, float("inf")
    for key in day.q:
        if key[0] != day.exp[0] or key[2] != cp or (key[1] % step) != 0:
            continue
        a = ask(day, key, i)
        if np.isfinite(a) and lo <= a <= hi and abs(a - aim) < bd:
            best, bd = key, abs(a - aim)
    return best


def _rsn01_ctx(ctx_, picks, days, di):
    day = days[di]
    b5, b15 = _series(days, di, 5), _series(days, di, 15)
    # history from earlier sessions only: a guard on today's own minutes would change as the day fills (look-ahead)
    if int((b5.off < 0).sum()) < 60 or int((b15.off < 0).sum()) < 40:
        return
    r5, e5 = _rsi_state(b5)
    r15, e15 = _rsi_state(b15)
    day_bars = np.flatnonzero(b5.off == 0)
    t15 = np.flatnonzero(b15.off == 0)
    ist = ((day.t + 19800) // 60) % 1440

    def side15(at_i):
        """The latest closed 15-minute state known at snapshot at_i (+1 / -1 / 0)."""
        s = 0
        for j in range(len(b15.c)):
            if int(b15.off[j]) < 0:
                ok = True
            else:
                ok = 0 <= int(b15.dec[j]) <= at_i
            if not ok:
                break
            if _fin(r15[j], e15[j]):
                s = 1 if r15[j] > e15[j] else -1 if r15[j] < e15[j] else 0
        return s
    del t15
    busy_until = -1
    prev_both = 0
    for j in day_bars:
        d = int(b5.dec[j])
        if d < 0:
            break
        if not _fin(r5[j], e5[j]):
            continue
        s5 = 1 if r5[j] > e5[j] else -1 if r5[j] < e5[j] else 0
        s15 = side15(d)
        both = s5 if (s5 != 0 and s5 == s15) else 0
        fresh = both != 0 and both != prev_both
        prev_both = both
        if not fresh or d <= busy_until or int(ist[d]) >= T(11, 25) or int(b5.start[j]) < T(9, 15):
            continue
        side = both
        lvl = float(b5.h[j]) if side > 0 else float(b5.l[j])
        nxt_end = int(b5.start[j]) + 10 - 1                               # the high must break within the next candle
        i_in = None
        for i in range(d + 1, len(day.t)):
            if int(ist[i]) > nxt_end:
                break
            s = float(day.spot[i])
            if np.isfinite(s) and ((side > 0 and s > lvl) or (side < 0 and s < lvl)):
                i_in = i
                break
        if i_in is None:
            continue
        cp = "C" if side > 0 else "P"
        k = _premium_pick(day, i_in, cp)
        if k is None:
            continue
        a_in = ask(day, k, i_in)
        i_out = None
        for jj in day_bars[day_bars > j]:
            dd = int(b5.dec[jj])
            if dd < 0:
                break
            if _fin(r5[jj], e5[jj]) and ((side > 0 and r5[jj] < e5[jj]) or (side < 0 and r5[jj] > e5[jj])):
                i_out = dd
                break
        # the 30% take once the 15-minute turns against the trade, minute by minute until the RSI exit
        last_i = i_out if i_out is not None else len(day.t) - 1
        for i in range(i_in + 1, last_i + 1):
            bd = bid(day, k, i)
            if np.isfinite(bd) and bd >= 1.30 * a_in and side15(i) == -side:
                i_out = i
                break
        # trades are done by 11:30: out at the 11:30 snapshot (set only once that minute is recorded)
        i1130 = _idx(day, T(11, 30))
        if i1130 >= 0 and (i_out is None or i_out > i1130):
            i_out = i1130
        _leg(ctx_, picks, "RSN-01", day, k, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.5,
             risk_frac=0.30)
        busy_until = i_out if i_out is not None else len(day.t)


# ═══ LWM-01 Learn With Mishan: the magic pivot - daily Fibonacci pivot points; at a support (S1-S3, or the pivot when
#     price comes down to it) only calls, on a bullish engulfing candle; at a resistance (R1-R3, or the pivot from below)
#     only puts, on a bearish engulfing; in on the break of the engulfing candle, stop at its other end, target two
#     levels away and never under 1:2 ═══════════════════════════════════════════════════════════════════════════════

def _fib_levels(H, L, C):
    P = (H + L + C) / 3.0
    r = H - L
    return {"S3": P - r, "S2": P - 0.618 * r, "S1": P - 0.382 * r, "P": P, "R1": P + 0.382 * r, "R2": P + 0.618 * r,
            "R3": P + r}


LADDER = ("S3", "S2", "S1", "P", "R1", "R2", "R3")


def _lwm01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None:
        return
    sp = np.asarray(prev.spot, float)
    sp = sp[np.isfinite(sp)]
    if len(sp) < 200:
        return
    lv = _fib_levels(float(sp.max()), float(sp.min()), float(sp[-1]))
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 5)
    ist = ((day.t + 19800) // 60) % 1440
    busy_until = -1
    for j in range(1, len(c) - 1):
        d = int(dec[j])
        if d < 0:
            break
        if d <= busy_until or int(start[j]) < T(9, 20) or int(start[j]) >= T(14, 30):
            continue
        bull = c[j] > o[j] and c[j - 1] < o[j - 1] and c[j] >= o[j - 1] and o[j] <= c[j - 1] and (c[j] - o[j]) > (o[j - 1] - c[j - 1])
        bear = c[j] < o[j] and c[j - 1] > o[j - 1] and c[j] <= o[j - 1] and o[j] >= c[j - 1] and (o[j] - c[j]) > (c[j - 1] - o[j - 1])
        if not (bull or bear):
            continue
        lo2, hi2 = min(l[j], l[j - 1]), max(h[j], h[j - 1])
        side, at = 0, None
        for name in LADDER:
            x = lv[name]
            if not (lo2 <= x <= hi2):
                continue
            if bull and (name.startswith("S") or (name == "P" and c[max(0, j - 3)] > x)):
                side, at = 1, name
            elif bear and (name.startswith("R") or (name == "P" and c[max(0, j - 3)] < x)):
                side, at = -1, name
            if side:
                break
        if not side:
            continue
        trig = float(h[j]) if side > 0 else float(l[j])
        stop = float(l[j]) if side > 0 else float(h[j])
        risk = abs(trig - stop)
        if risk <= 0:
            continue
        pos = LADDER.index(at)
        two = pos + 2 * side
        lvl_tgt = lv[LADDER[two]] if 0 <= two < len(LADDER) else None
        tgt = trig + side * 2.0 * risk
        if lvl_tgt is not None and side * (lvl_tgt - trig) > 2.0 * risk:
            tgt = float(lvl_tgt)
        nxt_end = int(start[j]) + 10 - 1
        i_in = None
        for i in range(d + 1, len(day.t)):
            if int(ist[i]) > nxt_end:
                break
            s = float(day.spot[i])
            if np.isfinite(s) and ((side > 0 and s > trig) or (side < 0 and s < trig)):
                i_in = i
                break
        if i_in is None:
            continue
        cp = "C" if side > 0 else "P"
        k = _key(day, _atm(day, i_in), cp)
        if k is None or not np.isfinite(ask(day, k, i_in)):
            continue
        i_out = None
        for i in range(i_in + 1, len(day.t)):
            s = float(day.spot[i])
            if not np.isfinite(s):
                continue
            if (side > 0 and (s <= stop or s >= tgt)) or (side < 0 and (s >= stop or s <= tgt)):
                i_out = i
                break
        _leg(ctx_, picks, "LWM-01", day, k, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.5,
             risk_frac=0.25, level=at)
        busy_until = i_out if i_out is not None else len(day.t)


# ═══ AMT-01 Algo Trading Marathi: NIFTY's first in-the-money call and put noted at the open; when either premium has
#     risen 10% from its opening price it is bought, with a 10% stop trailed point for point; out by 15:15 ════════════

AMT_RISE = 0.10                        # "10%chaa momentam" (03:04): 100 -> 110 buys
AMT_STOP = 0.10                        # "10%chaa stopalos" (04:06-04:26), trailed one point for one point (04:18)


def _amt01_ctx(ctx_, picks, days, di):
    day = days[di]
    i = _idx(day, T(9, 16))
    if i < 0:
        return
    atm = _atm(day, i)
    for cp, strike in (("C", atm - OPT_STEP), ("P", atm + OPT_STEP)):   # 26000 -> the 25950 call (03:14-03:17)
        k = _key(day, strike, cp)
        if k is not None:
            _pick(ctx_, picks, "AMT-01", day, k, cp=cp)


def _amt01_ref(m, b):
    """(first bar of the picked day, its opening premium = the close of the day's first recorded 1-minute bar), or None."""
    last = m.n_days - 1
    for j in range(len(b.c)):
        if int(b.day[j]) == last and np.isfinite(b.c[j]) and b.c[j] > 0:
            return j, float(b.c[j])
    return None


def amt01(m, B, p, cache):
    info = X9._info(p, "AMT-01", m)
    if info is None:
        return []
    b = B[1]
    ref = _cached(cache, ("iv_amt_ref",), lambda: _amt01_ref(m, b))
    if ref is None:
        return []
    j0, px0 = ref
    if j0 + 1 >= len(b.c) or int(b.ist0[j0]) >= T(15, 0):
        return []
    trig = round(px0 * (1 + AMT_RISE), 2)
    stop = round(trig * (1 - AMT_STOP), 2)
    last_ok = [j for j in range(j0 + 1, len(b.c)) if int(b.day[j]) == m.n_days - 1 and int(b.ist0[j]) < T(15, 0)]
    if not last_ok:
        return []
    exp_k = int(b.i1[last_ok[-1]])                         # the buy-stop rests until 15:00 (one entry a side a day)
    return [sig(b, j0, 1, stop, "AMT01_MOMENTUM10_" + info["cp"] + "E", entry_stop=trig, expire_k=exp_k,
                info={"risk_unit": _unit(trig, trig - stop)})]


def amt01_x(m, B, p, cache):
    b = B[1]
    ref = _cached(cache, ("iv_amt_ref",), lambda: _amt01_ref(m, b))
    lvl = np.full(len(b.c), np.nan)
    if ref is not None:
        j0, px0 = ref
        trig = round(px0 * (1 + AMT_RISE), 2)
        c = np.where(np.isfinite(b.c), b.c, -np.inf)
        run = np.maximum.accumulate(c[j0:])                # the highest premium so far today (known at each bar)
        lvl[j0:] = np.where(np.isfinite(run), run - AMT_STOP * trig, np.nan)
    return XExits(target_r=None, trail=("level", b, lvl, np.full(len(lvl), np.nan)))


# ═══ batch 2 (YouTube search, 2 Dec 2026): eight strategies read on NIFTY's own chart - decided on the recorder's NIFTY
#     prints with the candles closed at each minute, traded through the current expiry's ATM call or put (our
#     assumption where a video names no strike), exits checked on the prints minute by minute ════════════════════════

B2_LAST_ENTRY = T(15, 0)               # no new entry from 15:00 (A: the desk's NIFTY option books are flat by 15:14)


def _ist_min(day) -> np.ndarray:
    return ((np.asarray(day.t, np.int64) + 19800) // 60) % 1440


def _first(day, i0, i1, cond):
    """The first snapshot i in (i0, i1] whose NIFTY print satisfies cond, else None."""
    for i in range(i0 + 1, min(i1, len(day.t) - 1) + 1):
        s = float(day.spot[i])
        if np.isfinite(s) and cond(s):
            return i
    return None


def _spot_exit(day, i_in, side, stop, tgt=None, be_at=None, upto=None):
    """The first snapshot after i_in at which NIFTY's print reaches the stop or the target; with be_at the stop moves to
    the entry print once price has gone be_at points the trade's way. None: nothing hit by `upto` (or the session's end)."""
    s_in = float(day.spot[i_in])
    st = float(stop)
    last = len(day.t) - 1 if upto is None else min(int(upto), len(day.t) - 1)
    for i in range(i_in + 1, last + 1):
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - st) <= 0:
            return i
        if tgt is not None and side * (s - tgt) >= 0:
            return i
        if be_at is not None and side * (s - s_in) >= be_at:
            st = max(st, s_in) if side > 0 else min(st, s_in)
    return None


def _atm_leg(ctx_, picks, sid, day, i_in, side, i_out, risk_pts, i_half=None, itm=0, **extra):
    """Buys the current expiry's ATM call (side +1) or put (-1), decided at snapshot i_in (filled at the next recorded
    minute); sized as if the option risked half the index points to the stop (an ATM delta near 0.5), never under 10%
    of the premium. i_half: the snapshot after which half is booked (the rest's stop then moves to the entry)."""
    cp = "C" if side > 0 else "P"
    k = _key(day, _atm(day, i_in) - side * OPT_STEP * itm, cp)     # itm: strikes in the money (0 = ATM)
    if k is None:
        return None
    a = ask(day, k, i_in)
    if not np.isfinite(a) or a <= 0:
        return None
    rf = min(max(0.5 * float(risk_pts) / a, MIN_RISK_FRAC), 1.0)
    if i_half is not None:
        extra["t_half"] = int(day.t[i_half])
    _leg(ctx_, picks, sid, day, k, day.t[i_in], None if i_out is None else day.t[i_out], frac=0.5, risk_frac=rf, **extra)
    return k


def _closed_today(b):
    """(bar index, decision snapshot) of a _series' bars on day di that are known closed, in order (stops at the first
    still-forming bar)."""
    out = []
    for j in np.flatnonzero(b.off == 0):
        d = int(b.dec[j])
        if d < 0:
            break
        out.append((int(j), d))
    return out


# ── TDH-01 TradeHull: the 30-minute opening range with a 40% buffer ────────────────────────────────────────────────
def _tdh01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 30)
    if len(c) < 2 or int(start[0]) != T(9, 15) or int(dec[0]) < 0:
        return
    H, L = float(h[0]), float(l[0])
    R = H - L
    if not R > 0:
        return
    up, dn = H + 0.4 * R, L - 0.4 * R
    ist = _ist_min(day)
    for j in range(1, len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY:
            break
        side = 1 if c[j] > up else -1 if c[j] < dn else 0
        if not side:
            continue
        stop = L if side > 0 else H                         # the range's other end
        i_out = _spot_exit(day, d, side, stop)
        _atm_leg(ctx_, picks, "TDH-01", day, d, side, i_out, abs(float(day.spot[d]) - stop))
        return                                             # one breakout a day (A)


# ── PHN-01 Trading Edge by PhonePe: the 9:30 "make-or-break" ───────────────────────────────────────────────────────
def _phn01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 5)
    if len(c) < 4 or [int(x) for x in start[:3]] != [T(9, 15), T(9, 20), T(9, 25)] or int(dec[2]) < 0:
        return
    H, L = float(max(h[:3])), float(min(l[:3]))
    ist = _ist_min(day)
    trades, busy = 0, -1
    for j in range(3, len(c)):
        if trades >= 2:                                    # at most two attempts a day
            break
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY:
            break
        if d <= busy:
            continue
        side = 1 if c[j] >= H + 5 else -1 if c[j] <= L - 5 else 0      # a full close 5 points beyond the range
        if not side:
            continue
        lvl = H if side > 0 else L
        inval, trig = lvl - 5 * side, lvl + 15 * side
        # the retest: back within 5 points of the broken level; then the entry 15 points beyond it - a print back 5
        # points inside the range first voids the setup
        i_rt = _first(day, d, len(day.t) - 1, lambda s: side * (s - lvl) <= 5)
        if i_rt is None or int(ist[i_rt]) >= B2_LAST_ENTRY:
            break
        i_in, void = None, None
        for i in range(i_rt, len(day.t)):
            s = float(day.spot[i])
            if not np.isfinite(s):
                continue
            if int(ist[i]) >= B2_LAST_ENTRY:
                void = i
                break
            if side * (s - inval) <= 0:
                void = i
                break
            if side * (s - trig) >= 0:
                i_in = i
                break
        if i_in is None:
            if void is None:
                break
            busy = void
            continue
        i_out = _spot_exit(day, i_in, side, inval, trig + 40 * side)           # risk 20 points, 1:2
        _atm_leg(ctx_, picks, "PHN-01", day, i_in, side, i_out, 20.0)
        trades += 1
        busy = i_out if i_out is not None else len(day.t)


# ── PRB-01 Prabhat Sir: the smaller body of the first two 3-minute candles, 9:21-9:30 ──────────────────────────────
def _prb01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 3)
    if len(c) < 3 or int(start[0]) != T(9, 15) or int(start[1]) != T(9, 18) or int(dec[1]) < 0:
        return
    k = 1 if abs(c[1] - o[1]) <= abs(c[0] - o[0]) else 0  # the smaller body (a tie: the later candle, A)
    top, bot = float(max(o[k], c[k])), float(min(o[k], c[k]))
    i930 = _idx(day, T(9, 30))
    for j in range(2, len(c)):
        d = int(dec[j])
        if d < 0 or int(start[j]) > T(9, 24):              # the 9:21 and 9:24 candles (a later close leaves no time)
            break
        side = 1 if (c[j] > o[j] and c[j] > top) else -1 if (c[j] < o[j] and c[j] < bot) else 0
        if not side:
            continue
        i_out = None
        for jj in range(j + 1, len(c)):                    # a whole body closed beyond the other line
            dd = int(dec[jj])
            if dd < 0:
                break
            if (side > 0 and max(o[jj], c[jj]) < bot) or (side < 0 and min(o[jj], c[jj]) > top):
                i_out = dd
                break
        if i930 >= 0 and (i_out is None or i_out > i930):  # positions cut by 9:30
            i_out = i930
        _atm_leg(ctx_, picks, "PRB-01", day, d, side, i_out, abs(float(day.spot[d]) - (bot if side > 0 else top)))
        return                                             # once a day


# ── ATN-01 AlgoTRONN (Tradetron): the Supertrend crossover candle's high or low broken ─────────────────────────────
def _atn01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)
    if int((b.off < 0).sum()) < 40:
        return
    st, sd = YI.supertrend(b, 10, 3.0)
    ist = _ist_min(day)
    bars = _closed_today(b)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if j < 1 or not (np.isfinite(st[j]) and np.isfinite(st[j - 1])):
            continue
        side = 1 if (sd[j] > 0 and sd[j - 1] < 0) else -1 if (sd[j] < 0 and sd[j - 1] > 0) else 0
        if not side:
            continue
        lvl = float(b.h[j]) if side > 0 else float(b.l[j])
        flip = next((dd for jj, dd in bars[n + 1:] if sd[jj] == -side), None)        # the Supertrend turned back
        i_end = (flip if flip is not None else len(day.t) - 1)
        i_in = _first(day, d, i_end, lambda s: side * (s - lvl) > 0)
        if i_in is None or int(ist[i_in]) >= B2_LAST_ENTRY:
            continue
        # out on a 5-minute close back across the Supertrend; the 20-point premium stop rides on the fill (stop_dist)
        _atm_leg(ctx_, picks, "ATN-01", day, i_in, side, flip if (flip is not None and flip > i_in) else None, 40.0,
                 stop_dist=20.0)
        return                                             # one entry a day


# ── MKR-01 MarketubeRR: the previous two days' highs and lows ──────────────────────────────────────────────────────
def _mkr01_ctx(ctx_, picks, days, di):
    day = days[di]
    if di < 2:
        return
    levels = []
    for back in (1, 2):
        sp = np.asarray(days[di - back].spot, float)
        sp = sp[np.isfinite(sp)]
        if len(sp) < 200:
            return
        levels += [float(sp.max()), float(sp.min())]
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 5)
    ist = _ist_min(day)
    busy = -1
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY:
            break
        if d <= busy:
            continue
        side = 0
        for x in levels:                                   # a 5-minute candle closing across a level
            if o[j] < x < c[j]:
                side = 1
            elif o[j] > x > c[j]:
                side = -1
            if side:
                break
        if not side:
            continue
        trig = float(h[j]) + 5 if side > 0 else float(l[j]) - 5
        stop = float(l[j]) - 4 if side > 0 else float(h[j]) + 4
        nxt_end = int(start[j]) + 10 - 1                   # the break within the next candle (A)
        i_in = None
        for i in range(d + 1, len(day.t)):
            if int(ist[i]) > nxt_end or int(ist[i]) >= B2_LAST_ENTRY:
                break
            s = float(day.spot[i])
            if np.isfinite(s) and side * (s - trig) >= 0:
                i_in = i
                break
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        # half at +50 points; the rest's stop then sits at the entry (cost) for the rest of the day
        i_half = _spot_exit(day, i_in, side, stop, s_in + 50 * side)
        if i_half is not None and side * (float(day.spot[i_half]) - s_in) >= 50:
            i_out = _spot_exit(day, i_half, side, s_in)
            _atm_leg(ctx_, picks, "MKR-01", day, i_in, side, i_out, abs(s_in - stop), i_half=i_half)
        else:
            i_out = i_half
            _atm_leg(ctx_, picks, "MKR-01", day, i_in, side, i_out, abs(s_in - stop))
        busy = i_out if i_out is not None else len(day.t)


# ── ABX-01 AbhishekXTrades: Supertrend side, RSI crossing 50, ADX above 20 ─────────────────────────────────────────
def _abx01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)
    if int((b.off < 0).sum()) < 40:
        return
    st, sd = YI.supertrend(b, 10, 3.0)
    r = I.rsi(b.c, 14)
    ax, _, _ = I.adx(b, 14)
    ist = _ist_min(day)
    busy = -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if d <= busy or j < 1 or not _fin(r[j], r[j - 1], ax[j], st[j]):
            continue
        side = 1 if (sd[j] > 0 and r[j - 1] <= 50 < r[j] and ax[j] > 20) else \
            -1 if (sd[j] < 0 and r[j - 1] >= 50 > r[j] and ax[j] > 20) else 0
        if not side:
            continue
        trig = float(b.h[j]) if side > 0 else float(b.l[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])
        risk = abs(trig - stop)
        if not risk > 0:
            continue
        nxt_end = int(b.start[j]) + 10 - 1                 # the trigger candle's high broken within the next candle (A)
        i_in = None
        for i in range(d + 1, len(day.t)):
            if int(ist[i]) > nxt_end or int(ist[i]) >= B2_LAST_ENTRY:
                break
            s = float(day.spot[i])
            if np.isfinite(s) and side * (s - trig) > 0:
                i_in = i
                break
        if i_in is None:
            continue
        i_out = _spot_exit(day, i_in, side, stop, trig + 2 * risk * side, be_at=risk)     # 1:2, break-even at 1:1
        _atm_leg(ctx_, picks, "ABX-01", day, i_in, side, i_out, risk)
        busy = i_out if i_out is not None else len(day.t)


# ── HMA-01 Himanshu Arora: Bollinger (50, 2), RSI 60/40, MACD, 9:20-13:00 ──────────────────────────────────────────
def _hma01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)
    if int((b.off < 0).sum()) < 60:
        return
    _mid, upb, lob = YI.bollinger(b.c, 50, 2.0)
    r = I.rsi(b.c, 14)
    ml, _sg, _ = I.macd(b.c, 12, 26, 9)
    e5, e15 = I.ema(b.c, 5), I.ema(b.c, 15)
    width = upb - lob
    ist = _ist_min(day)
    bars = _closed_today(b)
    busy, prev = -1, 0
    for n, (j, d) in enumerate(bars):
        if j < 1 or not _fin(upb[j], lob[j], width[j - 1], r[j], ml[j]):
            prev = 0
            continue
        expanding = width[j] > width[j - 1]
        side = 1 if (b.h[j] > upb[j] and r[j] > 60 and ml[j] > 0 and expanding) else \
            -1 if (b.l[j] < lob[j] and r[j] < 40 and ml[j] < 0 and expanding) else 0
        fresh = side != 0 and side != prev
        prev = side
        t_dec = int(ist[d])
        if not fresh or d <= busy or t_dec < T(9, 20) or t_dec >= T(13, 0):
            continue
        # out when the 5 EMA crosses the 15 EMA against the trade (a closed candle); half at +35 points, the rest at +75
        i_x = next((dd for jj, dd in bars[n + 1:] if _fin(e5[jj], e15[jj]) and side * (e5[jj] - e15[jj]) < 0), None)
        s_in = float(day.spot[d])
        upto = i_x if i_x is not None else len(day.t) - 1
        i_a = _first(day, d, upto, lambda s: side * (s - s_in) >= 35)
        i_b = _first(day, d, upto, lambda s: side * (s - s_in) >= 75)
        i_out = i_b if i_b is not None else i_x
        _atm_leg(ctx_, picks, "HMA-01", day, d, side, i_out, 35.0, i_half=i_a)
        busy = i_out if i_out is not None else len(day.t)


# ── STS-01 Strategic Stocks: Supertrend on 3 minutes, calls only ───────────────────────────────────────────────────
def _sts01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)
    if int((b.off < 0).sum()) < 40:
        return
    st, sd = YI.supertrend(b, 10, 3.0)
    ist = _ist_min(day)
    bars = _closed_today(b)
    busy = -1
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if d <= busy or j < 1 or not (np.isfinite(st[j]) and np.isfinite(st[j - 1])):
            continue
        if not (sd[j] > 0 and sd[j - 1] < 0):              # the close goes above the Supertrend
            continue
        i_out = next((dd for jj, dd in bars[n + 1:] if sd[jj] < 0), None)          # out when it turns red
        _atm_leg(ctx_, picks, "STS-01", day, d, 1, i_out, abs(float(day.spot[d]) - float(st[j])))
        busy = i_out if i_out is not None else len(day.t)


# ── VJI-01 VJINVESTMENT: 5 and 20 EMA cross on 3 minutes, stop at the candle, 1:1 ──────────────────────────────────
def _vji01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)
    if int((b.off < 0).sum()) < 40:
        return
    e5, e20 = I.ema(b.c, 5), I.ema(b.c, 20)
    ist = _ist_min(day)
    busy = -1
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if d <= busy or j < 1 or int(b.start[j]) < T(9, 21) or not _fin(e5[j], e20[j], e5[j - 1], e20[j - 1]):
            continue                                       # the first 5-minute candle (9:15-9:20) is skipped
        up = e5[j - 1] <= e20[j - 1] and e5[j] > e20[j] and b.c[j] > e20[j]
        dn = e5[j - 1] >= e20[j - 1] and e5[j] < e20[j] and b.c[j] < e20[j]
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])
        s_in = float(day.spot[d])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, s_in + side * risk)                    # 1:1
        _atm_leg(ctx_, picks, "VJI-01", day, d, side, i_out, risk)
        busy = i_out if i_out is not None else len(day.t)


def _after(day, i, seconds):
    """The first snapshot at least `seconds` after snapshot i, else None (not yet recorded)."""
    k = int(np.searchsorted(day.t, int(day.t[i]) + int(seconds), "left"))
    return k if k < len(day.t) else None


# ── DKN-01 Dhan Kannada: the 10:00 candle's high or low broken, 1:1; a stopped first trade reverses at 1:1.5 ───────
def _dkn01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _bars(day.t, np.asarray(day.spot, float), 15)
    if len(c) < 5 or int(start[3]) != T(10, 0) or int(dec[3]) < 0:
        return
    H, L = float(h[3]), float(l[3])
    buf = 5.0                                              # "a little buffer" (A)
    ist = _ist_min(day)
    i_in = _first(day, int(dec[3]), len(day.t) - 1, lambda s: s > H or s < L)
    if i_in is None or int(ist[i_in]) > T(11, 15):         # setups that come late are skipped (A: within an hour)
        return
    side = 1 if float(day.spot[i_in]) > H else -1
    for n, rr in enumerate((1.0, 1.5)):                    # the first trade at 1:1; a stopped one reverses at 1:1.5
        stop = L - buf if side > 0 else H + buf
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0:
            return
        lim = _after(day, i_in, 2 * 3600)                  # out after two hours whatever happens
        i_out = _spot_exit(day, i_in, side, stop, s_in + side * rr * risk, upto=lim)
        if i_out is None and lim is not None:
            i_out = lim
        _atm_leg(ctx_, picks, "DKN-01", day, i_in, side, i_out, risk)
        if n == 1 or i_out is None or side * (float(day.spot[i_out]) - stop) > 0 or int(ist[i_out]) >= B2_LAST_ENTRY:
            return                                         # a target or time exit, or the second trade: done
        side, i_in = -side, i_out                          # stopped beyond the other side: the reverse starts there


# ── DKN-02 Dhan Kannada: 9 / 20 EMA on 2 minutes, the pullback into the gap, ADX 25-50 ─────────────────────────────
def _dkn02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 2, n_prev=2)
    if int((b.off < 0).sum()) < 60:
        return
    e9, e20 = I.ema(b.c, 9), I.ema(b.c, 20)
    ax, _, _ = I.adx(b, 14)
    ist = _ist_min(day)
    busy, armed = -1, 0
    for j, d in _closed_today(b):
        if j < 1 or not _fin(e9[j], e20[j], e9[j - 1], e20[j - 1]):
            continue
        if e9[j - 1] <= e20[j - 1] and e9[j] > e20[j]:
            armed = 1                                      # a cross up: wait for the pullback (not the cross candle)
            continue
        if e9[j - 1] >= e20[j - 1] and e9[j] < e20[j]:
            armed = -1
            continue
        if not armed or d <= busy or int(ist[d]) >= B2_LAST_ENTRY:
            continue
        side = armed
        back = (b.l[j] <= e9[j]) if side > 0 else (b.h[j] >= e9[j])          # price back into the gap
        if not back or not _fin(ax[j]) or not (25 <= ax[j] <= 50):
            continue
        s_in = float(day.spot[d])
        i_out = _spot_exit(day, d, side, s_in - side * 15, s_in + side * 15)  # stop 15, target 15
        _atm_leg(ctx_, picks, "DKN-02", day, d, side, i_out, 15.0, itm=1)
        busy = i_out if i_out is not None else len(day.t)
        armed = 0                                          # one entry per cross (A)

# ═══ context and the thin signal functions of the index-chart strategies ════════════════════════════════════════════

CTX_FN = {"DDN-01": _ddn01_ctx, "SBH-01": _sbh01_ctx, "MKV-01": _mkv01_ctx, "ALG-01": _alg01_ctx, "RSN-01": _rsn01_ctx,
          "LWM-01": _lwm01_ctx, "AMT-01": _amt01_ctx, "TDH-01": _tdh01_ctx, "PHN-01": _phn01_ctx, "PRB-01": _prb01_ctx,
          "ATN-01": _atn01_ctx, "MKR-01": _mkr01_ctx, "ABX-01": _abx01_ctx, "HMA-01": _hma01_ctx, "STS-01": _sts01_ctx,
          "VJI-01": _vji01_ctx, "DKN-01": _dkn01_ctx, "DKN-02": _dkn02_ctx}


def set_modules() -> list:
    """The strategy files of the 20-set plan (13 Dec 2026): iv_s01.py, iv_s02.py ... in this folder, imported in order.
    Each holds its strategies' code and SET_META (one dict per strategy, as iv_b3's B3_META) and CTX_FN. A file that
    fails to import is reported and skipped, so the other books keep trading."""
    import importlib
    import re as _re
    import sys as _sys
    from pathlib import Path as _Path
    out = []
    for f in sorted(_Path(__file__).resolve().parent.glob("iv_s[0-9][0-9].py")):
        if not _re.fullmatch(r"iv_s\d\d\.py", f.name):
            continue
        try:
            out.append(importlib.import_module(f.stem))
        except Exception as e:  # noqa: BLE001
            print(f"iv_opt: {f.name} not loaded: {e!r}", file=_sys.stderr)
    return out


def context_fns() -> dict:
    """{sid: its context function}: this file's, then batch 3's (iv_b3.py, imported here so either file can be imported
    first), then each set file's (set_modules); a strategy file that fails to import leaves the others trading."""
    out = dict(CTX_FN)
    try:
        import iv_b3
        out.update(iv_b3.CTX_FN)
    except ImportError:
        pass
    for m in set_modules():
        out.update(m.CTX_FN)
    return out


def CONTEXT(days, only=None, since=None):
    """(context, picks) of every strategy here over the given NIFTY chain days: context = {sid: {date: {contract: info
    (premium-chart) or [legs] (index-chart)}}}, picks = {date: {contract, ...}} (the contract-days the pool needs).
    only: a set of strategy ids to build (the checks build one strategy at a time); None = all. since: an ISO date - the
    days before it are history for the indicators only, no decision of theirs is built (the desk replays only its
    unsealed days; each day's decisions are built from the days up to it, so the later days' are the same); None = all."""
    fns = context_fns()
    ctx_: dict = {sid: {} for sid in fns}
    picks: dict = {}
    use = [fn for sid, fn in fns.items() if only is None or sid in only]
    _MEMO.clear()
    for di, day in enumerate(days):
        if not len(day.t) or not day.exp or (since is not None and day.date < since):
            continue
        for fn in use:
            try:
                fn(ctx_, picks, days, di)
            except Exception:  # noqa: BLE001 - one day's odd quotes must not stop the other days or the desk
                continue
    _MEMO.clear()
    return ctx_, picks


def _legs_of(p, sid, m):
    return (((p or {}).get("ctx") or {}).get(sid) or {}).get(getattr(m, "chain_date", None), {}).get(
        getattr(m, "contract", None)) or []


def _bar_at(b, j: int) -> int:
    """The bar of b holding minute row j. Rows and 1-minute bars differ once the recorder took two snapshots inside one
    minute (bb_markets.bars merges them): a row index must never be used as a bar index. Batch 3 (iv_b3.py) places its
    orders with it; _place and _place2 below keep the row index the batch 1-2 books have traded with since 2 Dec (their
    execution is not changed while they trade - the owner decides; see README)."""
    return int(np.searchsorted(b.i0, int(j), "right")) - 1


def _place(sid):
    def fn(m, B, p, cache):
        b = B[1]
        out = []
        for leg in _legs_of(p, sid, m):
            j = X9._row_at(m, leg["t"])
            if j < 0 or j + 1 >= len(m.t):
                continue
            px = float(b.c[j])
            stop = px * (1 - float(leg.get("frac") or 0.5))
            info = {"risk_unit": max(px * float(leg.get("risk_frac") or 0.3), 0.05)}
            out.append(sig(b, j, 1, stop, sid.replace("-", "") + "_" + ("CE" if m.contract[2] == "C" else "PE"), info=info))
        return sorted_out(out)

    def ex(m, B, p, cache):
        b = B[1]
        flag = np.zeros(len(b.c), bool)
        for leg in _legs_of(p, sid, m):
            if leg.get("t_out") is not None:
                j = X9._row_at(m, leg["t_out"])
                if j >= 0:
                    flag[j] = True
        return XExits(target_r=None, xbars=b, xlong=flag, xshort=np.zeros(len(b.c), bool))
    return fn, ex


rsn01, rsn01_x = _place("RSN-01")
lwm01, lwm01_x = _place("LWM-01")


def _row_from(m, t) -> int:
    """The contract's first row at or after t (a minute without its quote moves the order to its next quote), else -1."""
    j = int(np.searchsorted(m.t, int(t), "left"))
    return j if j < len(m.t) else -1


def _place2(sid):
    """Batch 2's legs: as _place, but a decision or exit minute without this contract's quote acts on its next quote;
    leg["stop_dist"]: a stop that many premium points under the actual fill (sized on it); leg["t_half"]: half booked
    after that minute, the rest's stop then at the entry (the engine's partial_flag)."""
    def fn(m, B, p, cache):
        b = B[1]
        out = []
        for leg in _legs_of(p, sid, m):
            j = _row_from(m, leg["t"])
            if j < 0 or j + 1 >= len(m.t) or int(m.day[j]) != m.n_days - 1:
                continue
            px = float(b.c[j])
            if leg.get("stop_dist"):
                sd_ = float(leg["stop_dist"])
                stop, info = px - sd_, {"risk_unit": sd_, "stop_dist": sd_}
            else:
                stop = px * (1 - float(leg.get("frac") or 0.5))
                info = {"risk_unit": max(px * float(leg.get("risk_frac") or 0.3), 0.05)}
            out.append(sig(b, j, 1, stop, sid.replace("-", "") + "_" + ("CE" if m.contract[2] == "C" else "PE"), info=info))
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
                        arr[j] = True
        kw = {"partial_flag": (b, half, np.zeros(len(b.c), bool))} if half.any() else {}
        return XExits(target_r=None, xbars=b, xlong=flag, xshort=np.zeros(len(b.c), bool), **kw)
    return fn, ex


tdh01, tdh01_x = _place2("TDH-01")
phn01, phn01_x = _place2("PHN-01")
prb01, prb01_x = _place2("PRB-01")
atn01, atn01_x = _place2("ATN-01")
mkr01, mkr01_x = _place2("MKR-01")
abx01, abx01_x = _place2("ABX-01")
hma01, hma01_x = _place2("HMA-01")
sts01, sts01_x = _place2("STS-01")
vji01, vji01_x = _place2("VJI-01")
dkn01, dkn01_x = _place2("DKN-01")
dkn02, dkn02_x = _place2("DKN-02")
