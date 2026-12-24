"""NIFTY daily-win scalps on paper (catalog.DW; the owner's ask of 24 Dec 2026): 23 option-BUYING strategies on NIFTY's nearest
weekly expiry, Rs 1,00,000 of paper money each. Their aim is a day that ends in profit: a day stops at its first profit, at its
rupee goal, or after its loss limit. The study: D:/intraday_ai_data/nifty_daily_win on the owner's PC.

THE SIGNAL. 122 numbers a minute, read from this week's option chain (prices, volume, open interest, implied volatility), NIFTY,
Bank Nifty and India VIX. 16 small models (LightGBM trees and ridge lines) forecast NIFTY's move and the option's own profit over
the next 5, 15, 30 and 60 minutes. Each forecast is scaled by its own last 120 sessions, and an average of some of them is the
score of the call and of the put. The better side is bought when its score is among the strongest 10-30% of the last 120 sessions.
The models are refitted every half year on earlier days only: dw_model.npz holds the fit for July - December 2026 and the one
used from 1 January 2027; the next one is due on 1 July 2027 (until then the last one stays in force).

THE PRICES. The app's recorded chain, one snapshot 2-7 seconds after every minute. A signal read on a snapshot buys at that
snapshot's ASK, and a faded signal or the clock sells at its BID. The stop, the profit lock and the day goal are resting orders:
they fill at their own price (a stop less the bid/ask gap) in the first minute that reached it, a sale at a goal only when the
price went a tick beyond it. The recorder misses what happened between two snapshots, so a minute's low and high come from
NIFTY's own low and high of that minute and the option's delta (REACH, fitted to the exchange's one-minute candles of 52 sessions:
five results in six are within Rs 100 a day of the ones on the exchange's candles). On the snapshots alone, stops close to the
price look far better than they are. Angel One's option charges, by order.

NOTHING IS REWRITTEN. Each minute's forecasts and candles are stored the first time they are seen (DATA/dw/<date>.npz) and never
worked out again, so a later correction of a candle cannot move an earlier trade. Numpy only (the paper container has no scipy
or lightgbm)."""

from __future__ import annotations

import logging
import math
import os
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

log = logging.getLogger("premium.dw")
IST = timezone(timedelta(hours=5, minutes=30))
MODEL_FILE = Path(__file__).resolve().parent / "dw_model.npz"
CAPITAL = 100_000.0
LOT, END, OVN = 65, 357, 0.45                     # END: the last minute of a trade; it is sold on the snapshot after it, 15:13
T0, T1 = 5, 340                                   # signal minutes 09:20 - 14:55 (minute 0 = 09:15)
NT = T1 - T0 + 1
BACK = 120                                        # sessions a forecast is scaled by, and a signal's strength is ranked in
LAG = 10                                          # minutes an index may trail the chain before the desk stops waiting for it
REACH = (1.2, 0.3)                                # a minute goes beyond its two snapshots by this many times what NIFTY's own
                                                  # low and high say, and this many points more
PAD = 14                                          # empty strikes kept on each side of the recorded ones
AVGS = ("E5to15", "E5", "E15to30", "EALL", "PALL")
TOPS = (.3, .25, .2, .15, .1)
HZ = (5, 15, 30, 60)
JOBS = tuple((learner, kind, h) for learner in ("tree", "line") for kind in ("dir", "pnl") for h in HZ)      # the 16 models
WIDTH = tuple(1 if kind == "dir" else 2 for _, kind, _ in JOBS)
FIRST = tuple(int(x) for x in np.cumsum((0,) + WIDTH[:-1]))           # a model's first column among the 24 forecasts


@dataclass(frozen=True)
class V:
    id: str
    avg: str = "E5to15"                           # the forecasts averaged into the score (horizons in minutes; PALL: the option's profit)
    top: float = .2                               # a signal is in this strongest share of the last 120 sessions
    fade: float = -.5                             # out when the held side's score falls under this multiple of the entry level
    hold: int = 120                               # minutes at most
    stop: float = .3                              # of the price paid
    itm: int = 2                                  # strikes in the money
    target: float = 0.0                           # of the price paid
    goal: float = 0.0                             # rupees a day; 0: the day ends after the first trade that leaves it in profit
    lock: float = 0.0                             # 0: sell everything at the goal; else a stop that keeps this share of it, and run on
    give: float = 1.0                             # once running: share of the day's best profit that may be given back
    part: float = 0.0                             # share of the lots sold at the goal
    run_on: bool = False                          # once running: until 15:12 instead of `hold`
    fade_on: bool = True                          # once running: a faded signal still sells
    loss: float = 8000.0                          # no new trade after a day loss of this much (0: no limit)
    trades: int = 99                              # a day
    t0: int = 5                                   # first and last signal minute
    t1: int = 340
    size: str = "same"                            # same | double (after a loss, back after a win) | recover (back once the day is in
    lots: int = 1                                 # profit) | exact (as many lots as one target needs to bring the day back to its goal)
    most: int = 1                                 # double, recover: the largest multiple of `lots`; exact: the most lots


# The exact settings of the study: more20/more19_ori.py, opt90/LOCKED.json, opt90/LOCKED2.json, more20/LOCKED3.json
VERSIONS = (
    V("DW-1", size="double", most=3),
    V("DW-2", size="recover", most=3),
    V("DW-5"),
    V("DW-5A", avg="EALL", top=.3, fade=-.25, hold=240, stop=.25, itm=3, goal=1000, loss=16000, trades=4, t1=315, lots=2),
    V("DW-1Q", avg="EALL", fade=-1, hold=60, stop=.4, target=.2, goal=200, lock=.3, run_on=True, t1=315, size="double", most=5),
    V("DW-2C", top=.3, fade=-.25, stop=0, target=.2, goal=1500, t1=300, size="exact", most=6),
    V("DW-1S", avg="E5", fade=-.25, hold=90, stop=.5, itm=1, goal=600, lock=.45, run_on=True, fade_on=False, loss=0, trades=6, t1=315,
      size="double", lots=2, most=8),
    V("DW-1P", avg="EALL", fade=-1, hold=90, stop=.2, goal=400, lock=.1, run_on=True, fade_on=False, trades=6, size="double", most=2),
    V("DW-1C", avg="E5", fade=-.25, hold=240, stop=.5, itm=1, target=.3, goal=1000, loss=0, trades=6, t1=315, size="double", lots=2, most=6),
    V("DW-5Q", avg="E5", fade=-.75, stop=.5, itm=1, goal=600, lock=.45, give=.7, fade_on=False, loss=0, lots=2),
    V("DW-1R", top=.15, fade=-.75, stop=.5, itm=0, target=.5, goal=200, lock=.1, run_on=True, loss=12000, trades=6, t1=285, size="double", most=6),
    V("DW-11", avg="EALL", top=.3, fade=0, stop=.5, itm=0, loss=12000, trades=4, t1=240, size="recover", lots=2, most=2),
    V("DW-12", avg="PALL", top=.15, stop=0, itm=0, goal=2500, lock=.45, give=.7, run_on=True, fade_on=False, trades=6, t1=285,
      size="recover", lots=2, most=3),
    V("DW-13", avg="PALL", top=.25, fade=-1, hold=180, stop=.2, itm=0, goal=1500, lock=.1, give=.7, run_on=True, loss=12000, trades=4, t1=180,
      size="double", lots=2, most=2),
    V("DW-14", avg="PALL", fade=-1, target=.5, goal=2000, lock=.3, give=.7, run_on=True, loss=0, trades=3, t0=10, t1=180, lots=2),
    V("DW-15", avg="E15to30", top=.1, fade=-.75, hold=90, stop=.2, target=.2, goal=2500, lock=.45, give=.5, loss=12000, t1=300,
      size="exact", lots=3, most=5),
    V("DW-16", avg="EALL", fade=-.25, hold=180, stop=.25, target=.3, goal=3000, lock=.6, run_on=True, trades=3, t0=10, t1=300,
      size="exact", most=6),
    V("DW-17", avg="E15to30", top=.15, fade=-1.5, hold=90, stop=.4, goal=2000, lock=.45, give=.7, run_on=True, fade_on=False, loss=16000,
      trades=3, t1=315, size="double", most=8),
    V("DW-18", avg="E15to30", fade=-.75, hold=90, target=.3, goal=4000, lock=.6, give=.7, run_on=True, loss=16000, trades=3, t1=315,
      size="recover", most=4),
    V("DW-19", avg="EALL", fade=-1, hold=340, stop=.5, itm=1, goal=1500, lock=.45, give=.7, run_on=True, fade_on=False, loss=5000, trades=4,
      size="double", most=3),
    V("DW-20", avg="PALL", top=.3, fade=-.25, target=.3, goal=1000, lock=.6, give=.5, part=.5, run_on=True, loss=16000, t0=30, t1=240,
      size="double", lots=2, most=6),
    V("DW-21", avg="PALL", top=.25, fade=-.25, hold=90, itm=3, target=.2, goal=1000, lock=.6, give=.5, part=.5, loss=16000, t0=30, t1=240,
      size="double", lots=2, most=5),
    V("DW-22", avg="E15to30", top=.25, hold=240, stop=0, itm=0, target=.5, goal=1000, loss=12000, t1=300, size="recover", lots=2, most=5),
)
BY_ID = {v.id: v for v in VERSIONS}


# ── arithmetic ───────────────────────────────────────────────────────────────────────────────────────────────────────

_erf = np.frompyfunc(math.erf, 1, 1)


def ndtr(x):
    x = np.asarray(x, float)
    ok = np.isfinite(x)
    out = np.where(np.isnan(x), np.nan, np.where(x > 0, 1.0, 0.0))
    if ok.any():
        out[ok] = 0.5 * (1.0 + _erf(x[ok] / math.sqrt(2.0)).astype(float))
    return out


def _f32(x):
    """The study kept its features in single precision."""
    return np.asarray(x, np.float32).astype(float)


def ffill(x, lim=None):
    n = x.shape[-1]
    j = np.maximum.accumulate(np.where(np.isfinite(x), np.arange(n), -1), -1)
    y = np.take_along_axis(x, np.maximum(j, 0), -1)
    bad = j < 0
    if lim is not None:
        bad = bad | ((np.arange(n) - j) > lim)
    return np.where(bad, np.nan, y)


def lag(x, k):
    y = np.full_like(x, np.nan)
    y[..., k:] = x[..., :-k]
    return y


def rsum(x, k):
    c = np.cumsum(np.nan_to_num(x))
    y = np.full_like(c, np.nan)
    y[k - 1] = c[k - 1]
    y[k:] = c[k:] - c[:-k]
    return y


def _roll(x, k, f, pad):
    p = np.concatenate([np.full(k - 1, pad), np.where(np.isfinite(x), x, pad)])
    y = f(np.lib.stride_tricks.sliding_window_view(p, k), -1)
    return np.where(np.isfinite(y), y, np.nan)


def _call(F, K, w):
    d1 = np.log(F / K) / w + w / 2
    return F * ndtr(d1) - K * ndtr(d1 - w)


def solve_w(price, F, K, kind):
    """Total standard deviation to expiry from a straddle ('s'), call ('c') or put ('p') price."""
    lo, hi = np.full(np.shape(price), 1e-5), np.full(np.shape(price), 0.6)
    for _ in range(26):
        m = (lo + hi) / 2
        c = _call(F, K, m)
        v = c + (c - F + K) if kind == "s" else c if kind == "c" else c - F + K
        up = v < price
        lo, hi = np.where(up, m, lo), np.where(up, hi, m)
    w = (lo + hi) / 2
    return np.where((w > 2e-5) & (w < 0.59) & np.isfinite(price) & np.isfinite(F), w, np.nan)


def solve_iv(p, F, K, years, cp):
    """Implied volatility a year; cp +1 call, -1 put (the 36 price measures use this one)."""
    lo, hi = np.full(p.shape, .005), np.full(p.shape, 4.0)
    for _ in range(34):
        m = (lo + hi) / 2
        s = m * np.sqrt(years)
        d = np.log(F / K) / s + s / 2
        over = cp * (F * ndtr(cp * d) - K * ndtr(cp * (d - s))) > p
        hi, lo = np.where(over, m, hi), np.where(over, lo, m)
    r = (lo + hi) / 2
    r[~np.isfinite(p + F) | (r < .01) | (r > 3.9)] = np.nan
    return r


# ── the 122 inputs of one session, each known at its minute's close ──────────────────────────────────────────────────

def signals(blk, k0, ix, bnf, vix, prev, dte: int, past: dict) -> dict:
    """The 86 option-chain signals. blk [2 call/put, strikes, 375, 6: open high low close volume open-interest], ix [375, 4] NIFTY,
    bnf and vix [375], prev = (yesterday's close, high, low), past = what earlier sessions add: `ls_end` (yesterday's log
    volatility at 15:09), `ls45` (its last 20 values at 10:00) and `lv` (the 5-minute volumes of the last sessions with as many
    days to expiry)."""
    nK, T, near5 = blk.shape[1], np.arange(375), 5
    O, H, L, C, Vv, OI = (blk[..., k] for k in range(6))
    S = _f32(ffill(np.asarray(ix[:, 3], float)))
    Vv = np.nan_to_num(Vv)
    Cf, OIf = ffill(C, 3), ffill(np.where(OI > 0, OI, np.nan), 10)
    Ks = k0 + 50.0 * np.arange(nK)
    # the nearest strike; exactly half-way between two, the one of the round hundred, whatever strikes the day adds later
    atm = lambda x: np.clip((np.round(np.nan_to_num(x, nan=k0) / 50) - round(k0 / 50)).astype(int), 4, nK - 5)  # noqa: E731
    ja = atm(S)
    F0 = np.nanmedian(np.stack([Ks[ja + o] + Cf[0, ja + o, T] - Cf[1, ja + o, T] for o in (-1, 0, 1)]), 0)
    F0 = np.where(np.abs(F0 - S) > 0.02 * S, np.nan, F0)
    jf = atm(np.where(np.isfinite(F0), F0, S))
    K = Ks[jf]
    ce, pe = Cf[0, jf, T], Cf[1, jf, T]
    w0 = solve_w(ce + pe, F0, K, "s")
    off = np.where(np.isfinite(w0), np.clip(np.round(np.nan_to_num(w0) * np.nan_to_num(F0) / 50), 1, 8), 1).astype(int)
    jp, jc = np.clip(jf - off, 0, nK - 1), np.clip(jf + off, 0, nK - 1)
    wp, wc = solve_w(Cf[1, jp, T], F0, Ks[jp], "p"), solve_w(Cf[0, jc, T], F0, Ks[jc], "c")
    rel = np.arange(nK)[:, None] - jf[None, :]
    near = np.abs(rel) <= near5
    tv = Vv * np.nan_to_num(np.where(np.isfinite(C), (O + H + L + C) / 4, 0.0))
    vC, vP = _f32((Vv[0] * near).sum(0)), _f32((Vv[1] * near).sum(0))
    tC, tP = _f32((tv[0] * near).sum(0)), _f32((tv[1] * near).sum(0))
    oC = _f32((Vv[0] * ((rel >= 1) & (rel <= near5))).sum(0))
    oP = _f32((Vv[1] * ((rel <= -1) & (rel >= -near5))).sum(0))
    sC, sP = np.nansum(np.where(near, OIf[0], np.nan), 0), np.nansum(np.where(near, OIf[1], np.nan), 0)
    oiC, oiP = _f32(np.where(sC > 0, sC, np.nan)), _f32(np.where(sP > 0, sP, np.nan))

    def share(z, s):
        z = np.where(near, z, np.nan)
        return _f32(np.where(np.isfinite(z).sum(0) >= 6, np.nansum(z, 0) / s, np.nan))
    dC, dP = {}, {}
    for k in (5, 15, 30):
        dC[str(k)], dP[str(k)] = share(OIf[0] - lag(OIf[0], k), sC), share(OIf[1] - lag(OIf[1], k), sP)
    first = [np.array([r[np.flatnonzero(np.isfinite(r))[0]] if np.isfinite(r).any() else np.nan for r in z])[:, None] for z in OIf]
    dC["day"], dP["day"] = share(OIf[0] - first[0], sC), share(OIf[1] - first[1], sP)
    a = np.where((rel >= 0) & (rel <= 9), np.nan_to_num(OIf[0]), -1)
    b = np.where((rel <= 0) & (rel >= -9), np.nan_to_num(OIf[1]), -1)
    Rk = _f32(np.where(a.max(0) > 0, Ks[a.argmax(0)] - F0, np.nan))
    Sk = _f32(np.where(b.max(0) > 0, Ks[b.argmax(0)] - F0, np.nan))
    dc = ndtr(np.log(F0 / K) / w0 + w0 / 2)
    jl = np.concatenate([[jf[0]], jf[:-1]])
    dF, dl = F0 - lag(F0, 1), lag(dc, 1)
    before = lambda cp: np.concatenate([[np.nan], Cf[cp, jl[1:], T[:-1]]])  # noqa: E731
    res = _f32(Cf[0, jl, T] - before(0) - dl * dF) + _f32(Cf[1, jl, T] - before(1) - (dl - 1) * dF)
    a, b = np.nan_to_num(OIf[0]), np.nan_to_num(OIf[1])
    cK, pK = np.cumsum(a, 0), np.cumsum(b[::-1], 0)[::-1]
    pay = (50 * np.vstack([np.zeros(375), np.cumsum(cK, 0)[:-1]])
           + 50 * np.vstack([np.cumsum(pK[::-1], 0)[::-1][1:], np.zeros(375)]))
    pain = _f32(np.where(sC + sP > 0, Ks[pay.argmin(0)] - F0, np.nan))
    G: dict = {}
    # ---- the study's signals.py
    F, w = ffill(_f32(F0)), ffill(_f32(w0))
    hi_, lo_ = _f32(ix[:, 1]), _f32(ix[:, 2])
    H1 = np.maximum.accumulate(np.where(np.isfinite(hi_), hi_, -np.inf))
    L1 = np.minimum.accumulate(np.where(np.isfinite(lo_), lo_, np.inf))
    op0 = np.flatnonzero(np.isfinite(ix[:, 0]))
    op = float(np.float32(ix[op0[0], 0])) if len(op0) else np.nan
    pc, ph, pl = (float(np.float32(x)) for x in prev)
    em = w * F
    sm = w / np.sqrt((375 - T) + dte * 375 * (1 + OVN))
    de = sm * np.sqrt(375) * F
    G["sm"] = sm * np.sqrt(375 * 250) * 100
    for k in (1, 3, 5, 15, 30, 60):
        G[f"r{k}"] = (F - lag(F, k)) / de
    G["gap"], G["fromopen"], G["frompc"] = (op - pc) / de, (S - op) / de, (S - pc) / de
    G["pos"], G["range"] = (S - L1) / (H1 - L1), (H1 - L1) / de
    G["dHigh"], G["dLow"], G["dPDH"], G["dPDL"] = (H1 - S) / de, (S - L1) / de, (S - ph) / de, (S - pl) / de
    G["twap"] = (S - np.cumsum(np.nan_to_num(S)) / np.cumsum(np.isfinite(S))) / de
    s1 = np.nan_to_num((S - lag(S, 1)) / S)
    for k in (15, 30, 60):
        G[f"rv{k}"] = np.sqrt(rsum(s1 ** 2, k) / k) / sm
    G["rvday"] = np.sqrt(np.cumsum(s1 ** 2) / np.maximum(T, 1)) / sm
    top = {k: _roll(hi_, k, np.max, -np.inf) for k in (15, 30, 60)}
    bot = {k: _roll(lo_, k, np.min, np.inf) for k in (15, 30, 60)}
    for k in (15, 30, 60):
        G[f"rng{k}"] = (top[k] - bot[k]) / (sm * np.sqrt(k) * F)
    G["squeeze"] = G["rng15"] / G["rng60"]
    for k in (15, 30):
        G[f"brk{k}"] = np.where(S > lag(top[k], 1), 1.0, np.where(S < lag(bot[k], 1), -1.0, 0.0))
    ls = np.log(sm)
    for k in (3, 5, 15, 30, 60):
        G[f"div{k}"] = ls - lag(ls, k)
    G["divopen"], G["divpd"] = ls - ls[15], ls - past.get("ls_end", np.nan)
    l45 = np.asarray(past.get("ls45", ()), float)
    G["ivrank"] = np.where(T < 45, np.nan, float(np.mean(l45 < ls[45])) if len(l45) == 20 else np.nan)
    sk, sml = ffill(_f32(np.log(wp / wc))), ffill(_f32((wp + wc) / 2 / w0 - 1))
    G["skew"], G["smile"] = sk, sml
    for k in (15, 30):
        G[f"dskew{k}"] = sk - lag(sk, k)
    G["dsmile30"] = sml - lag(sml, 30)
    stv = _f32(ce + pe)
    G["res5"], G["res15"] = rsum(res, 5) / stv, rsum(res, 15) / stv
    v = vC + vP
    v5, v30, v60 = rsum(v, 5), rsum(v, 30), rsum(v, 60)
    G["vsurge5"] = np.log(v5 / (lag(v30, 5) / 6))
    G["vsurge1"] = np.log(np.maximum(v, 1) / (lag(v30, 1) / 30))
    G["vsurge15"] = np.log(rsum(v, 15) / (lag(v60, 15) / 4))
    lv, same = np.log(np.maximum(v5, 1)), past.get("lv", ())
    G["vday5"] = lv - np.nanmean(np.stack(same[-5:]), 0) if dte <= 4 and len(same) >= 3 else np.full(375, np.nan)
    part = lambda x, y: (x - y) / (x + y)  # noqa: E731
    G["cshare1"] = part(vC, vP)
    for k in (5, 15, 30):
        G[f"cshare{k}"], G[f"tshare{k}"] = part(rsum(vC, k), rsum(vP, k)), part(rsum(tC, k), rsum(tP, k))
    G["otmshare15"], G["tshareday"] = part(rsum(oC, 15), rsum(oP, 15)), part(np.cumsum(tC), np.cumsum(tP))
    G["dcshare15"] = G["cshare5"] - lag(G["cshare30"], 5)
    for k in ("5", "15", "30", "day"):
        G[f"oinet{k}"], G[f"oitot{k}"] = dP[k] - dC[k], dP[k] + dC[k]
    pcr = np.log(oiP / oiC)
    G["pcr"], G["dpcr30"] = pcr, pcr - lag(pcr, 30)
    G["Rdist"], G["Sdist"], G["maxpain"] = Rk / em, Sk / em, pain / em
    G["unwind15"] = np.where(np.sign(F - lag(F, 15)) > 0, -dC["15"], -dP["15"])
    bs = (F - S) / S * 1e4
    med = np.full_like(bs, np.nan)
    med[29:] = np.median(np.lib.stride_tricks.sliding_window_view(bs, 30), -1)
    G["basis"], G["dbasis"] = bs, bs - lag(med, 1)
    G["dbasis5"] = rsum(G["dbasis"], 5) / 5
    vx32 = _f32(vix)
    vx = np.log(vx32)
    for k in (5, 15, 30):
        G[f"dvix{k}"] = vx - lag(vx, k)
    G["vixopen"], G["vix"] = vx - vx[5], vx32
    bl, ln = np.log(ffill(_f32(bnf))), np.log(S)
    for k in (5, 15, 30):
        G[f"bn{k}"] = ((bl - lag(bl, k)) - (ln - lag(ln, k))) * F / de
    G["bnday"] = ((bl - bl[0]) - (ln - ln[0])) * F / de
    G["strikepos"], G["premium"], G["dayem"], G["em"] = (F - _f32(K)) / 25, stv, de, em
    G["_ls"], G["_lv"], G["_F"], G["_w"] = ls, lv, F, w
    return {k: np.broadcast_to(np.asarray(x, float), (375,)) for k, x in G.items()}


def measures(blk, k0, ix, days_left: int, dte: int) -> dict:
    """The 36 price, volume and open-interest measures of the option at the money now. days_left: calendar days to expiry."""
    nK, T, m = blk.shape[1], 375, np.arange(375)
    S = ffill(np.asarray(ix[:, 3], float))
    C, OI = ffill(blk[..., 3]), ffill(np.where(blk[..., 5] > 0, blk[..., 5], np.nan))
    tr = np.isfinite(blk[..., 3])
    Vv = np.nan_to_num(np.where(tr, blk[..., 4], 0))
    last = np.maximum.accumulate(np.where(tr, m, -99), -1)
    C = np.where(m - last <= 5, C, np.nan)                             # no trade for more than 5 minutes: unknown
    mid = np.nan_to_num(np.nanmean(S), nan=k0) if np.isfinite(S).any() else k0
    pos = lambda x: np.clip((np.round(np.nan_to_num(x, nan=mid) / 50) - round(k0 / 50)).astype(int), 6, nK - 7)  # noqa: E731
    j, Ks = pos(S), k0 + 50.0 * np.arange(nK)
    syn = np.stack([np.where(tr[0, j + q, m] & tr[1, j + q, m], Ks[j + q] + C[0, j + q, m] - C[1, j + q, m], np.nan) for q in (-1, 0, 1)])
    F = ffill(np.nanmedian(syn, 0))
    years = np.maximum(days_left * 1440 + 375 - (m + 1), 2) / 525600.0
    jf = pos(F)
    cp = np.where(F <= Ks[jf], 1, -1)
    X: dict = {"iv": solve_iv(np.where(cp > 0, C[0, jf, m], C[1, jf, m]), F, Ks[jf], years, cp)}
    oo = np.nan_to_num(OI)
    X["cw"], X["pw"] = (np.where(x.max(0) > 0, Ks[np.argmax(x, 0)], np.nan) for x in oo)

    def look(A, n):
        r = A[j, np.maximum(m - n, 0)]
        r[:n] = np.nan
        return r
    st = C[0] + C[1]
    X["str"] = st[j, m]
    for n in (1, 5, 15, 30):
        X[f"str{n}"] = look(st, n)
    Hh = np.where(tr, blk[..., 1], np.nan)
    for n in (5, 10, 20, 30):
        w = np.stack([np.where(m - g >= 0, m - g, 0) for g in range(1, n + 1)])                  # the n minutes before
        for s, a in ((0, "c"), (1, "p")):
            z = np.nanmax(Hh[s][j, w], 0)
            z[:n] = np.nan
            X[f"{a}own{n}"] = z
    z = st[j, w]
    X["strhi30"], X["strlo30"], X["strhi15"] = np.nanmax(z, 0), np.nanmin(z, 0), np.nanmax(z[:15], 0)
    X["strhi30"][:30] = X["strlo30"][:30] = X["strhi15"][:15] = np.nan
    cum = np.cumsum(Vv, -1)
    vw = np.cumsum(np.where(tr, (blk[..., 1] + blk[..., 2] + blk[..., 3]) / 3, 0) * Vv, -1) / np.maximum(cum, 1)
    for s, a in ((0, "c"), (1, "p")):
        X[a], X[f"{a}vw"] = C[s][j, m], vw[s][j, m]
        X[f"{a}vr"] = Vv[s][j, m] / np.maximum((look(cum[s], 1) - look(cum[s], 21)) / 20, 1)
        X[f"{a}atoi5"] = OI[s][j, m] / look(OI[s], 5) - 1
        for n in (1, 3, 5):
            X[f"{a}{n}"] = look(C[s], n)
    X = {k: np.asarray(x, np.float32) for k, x in X.items()}
    s32, D = np.asarray(S, np.float32), {}
    rate = lambda x, y: x / y - 1  # noqa: E731
    for a in ("c", "p"):
        q = X[a]
        for n in (1, 3, 5):
            D[f"{a}_r{n}"] = rate(q, X[f"{a}{n}"])
        for n in (5, 10, 20, 30):
            D[f"{a}_hi{n}"] = rate(q, X[f"{a}own{n}"])
        D[f"{a}_vwap"], D[f"{a}_volr"], D[f"{a}_oi5"], D[f"{a}_prem"] = rate(q, X[f"{a}vw"]), X[f"{a}vr"], X[f"{a}atoi5"], q
    for n in (1, 5, 15, 30):
        D[f"str_r{n}"] = rate(X["str"], X[f"str{n}"])
    D["str_hi15"], D["str_hi30"], D["str_lo30"] = rate(X["str"], X["strhi15"]), rate(X["str"], X["strhi30"]), rate(X["str"], X["strlo30"])
    D["str_pct"], D["cwall"], D["pwall"] = X["str"] / s32 * 100, (X["cw"] - s32) / s32 * 1e4, (X["pw"] - s32) / s32 * 1e4
    D["iv"], D["minute"], D["dte"], D["mod30"] = X["iv"], m.astype(np.float32), np.full(T, dte, np.float32), np.mod(m, 30).astype(np.float32)
    return {k: np.clip(np.where(np.isfinite(x), x, np.nan), -1e6, 1e6) for k, x in D.items()}


def inputs(blk, k0, ix, bnf, vix, prev, dte: int, days_left: int, past: dict, cols) -> tuple[np.ndarray, dict]:
    """([375, 122] inputs in the models' order, the session's own series that later sessions and the exits need)."""
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        blk = np.asarray(blk, np.float32).astype(float)
        G = signals(blk, k0, ix, bnf, vix, prev, dte, past)
        D = {**{k: v for k, v in G.items() if k[0] != "_"}, **measures(blk, k0, ix, days_left, dte)}
        X = np.column_stack([np.asarray(D[c], np.float32) for c in cols])
        X[~np.isfinite(X)] = np.nan
        X[:15, list(cols).index("divopen")] = np.nan                    # before 09:30 the volatility of 09:30 is not known yet
    return X, {k[1:]: np.asarray(v, np.float32) for k, v in G.items() if k[0] == "_"}


# ── the models ───────────────────────────────────────────────────────────────────────────────────────────────────────

class Bundle:
    def __init__(self, path: Path = MODEL_FILE):
        z = np.load(path, allow_pickle=False)
        self.z = {k: z[k] for k in z.files}
        self.cols = [str(x) for x in self.z["cols"]]
        self.cuts = [str(x) for x in self.z["cuts"]]                    # the first day each fit is used
        self.days = [str(x) for x in self.z["days"]]                    # the study's last sessions, the history of the first ones here
        self.trained_to = [str(x) for x in self.z["trained_to"]]

    def fit_no(self, day: str) -> int:
        return max(0, sum(c <= day for c in self.cuts) - 1)

    def forecasts(self, X, day: str) -> np.ndarray:
        """[rows, 24]: the 16 models' forecasts (one column for NIFTY's move, two for the call's and the put's profit)."""
        s, z = self.fit_no(day), self.z
        out = np.zeros((len(X), 24))
        leaf = _leaves(z[f"feature{s}"], z[f"cut{s}"], z[f"left{s}"], z[f"right{s}"], z[f"flags{s}"], np.asarray(X, float))
        val = z[f"value{s}"][np.arange(leaf.shape[1]), leaf]            # [rows, trees]
        for c in range(12):
            out[:, c] = val[:, z[f"column{s}"] == c].sum(1)
        mu, lo, hi, me, sd = z[f"scale{s}"]
        v = np.clip(np.where(np.isfinite(X), X, mu.astype(np.float32)), lo, hi).astype(np.float64)
        out[:, 12:] = ((v - me) / sd) @ z[f"weight{s}"].T + z[f"base{s}"]
        return out.astype(np.float32)


def _leaves(feature, cut, left, right, flags, X):
    """The leaf each row lands on in each tree, [rows, trees], by LightGBM's own rule (Tree::NumericalDecision). A child is an inner
    node (0 and up) or a leaf (-1 - its number); flags: 1 = missing goes left, 2 = zero is missing, 4 = NaN is missing."""
    n, nt = len(X), len(feature)
    at, rows, tree = np.zeros((n, nt), np.int64), np.arange(n)[:, None], np.arange(nt)[None, :]
    for _ in range(feature.shape[1] + 1):
        inner = at >= 0
        if not inner.any():
            break
        k = np.maximum(at, 0)
        x, g = X[rows, feature[tree, k]], flags[tree, k]
        nan = np.isnan(x)
        miss = (nan & ((g & 4) > 0)) | (((g & 2) > 0) & (nan | (np.abs(x) <= 1e-35)))
        go = np.where(miss, (g & 1) > 0, np.where(nan, 0.0, x) <= cut[tree, k])
        at = np.where(inner, np.where(go, left[tree, k], right[tree, k]), at)
    return -1 - at


def day_stats(fc) -> np.ndarray:
    """[16, 3]: how many forecasts each model made, their sum and the sum of their squares."""
    out = np.zeros((16, 3))
    for k, (a, n) in enumerate(zip(FIRST, WIDTH)):
        x = np.asarray(fc[:, a:a + n], float)
        x = x[np.isfinite(x)]
        out[k] = len(x), x.sum(), (x ** 2).sum()
    return out


def scale_of(stats) -> np.ndarray:
    """[16, 2]: (mean, spread) of each model over the last sessions; a forecast of NIFTY's move is not centred."""
    n, s, q = np.asarray(stats, float).sum(0).T
    with np.errstate(all="ignore"):
        mean, sd = s / n, np.sqrt(np.maximum(q / n - (s / n) ** 2, 0))
    return np.column_stack([np.where([kind == "dir" for _, kind, _ in JOBS], 0.0, mean), sd])


def scores(fc, scale) -> np.ndarray:
    """[rows, averages, 2 call/put]."""
    Z = np.full((len(fc), 16, 2), np.nan)
    for k, (a, n) in enumerate(zip(FIRST, WIDTH)):
        u = (np.asarray(fc[:, a:a + n], float) - scale[k, 0]) / scale[k, 1]
        Z[:, k] = np.column_stack([u[:, 0], -u[:, 0]]) if n == 1 else u
    pick = {"E5to15": lambda kind, h: h in (5, 15), "E5": lambda kind, h: h == 5, "E15to30": lambda kind, h: h in (15, 30),
            "EALL": lambda kind, h: True, "PALL": lambda kind, h: kind == "pnl"}
    return np.stack([Z[:, [pick[a](kind, h) for _, kind, h in JOBS]].mean(1) for a in AVGS], 1).astype(np.float32)


def levels_of(best) -> np.ndarray:
    """[averages, TOPS]: the score a signal needs. best [sessions, rows, averages]: the better side's score."""
    out = np.full((len(AVGS), len(TOPS)), np.nan)
    for k in range(len(AVGS)):
        w = np.asarray(best)[:, :, k]
        w = w[np.isfinite(w)]
        if len(w) > 1000:
            out[k] = np.quantile(w, [1 - q for q in TOPS])
    return out


# ── the recorded chain, one session ──────────────────────────────────────────────────────────────────────────────────

class Session:
    """One recorded session on the study's minutes. Snapshot u is the first one taken in minute u (09:15 + u), so minute m opens on
    snapshot m and closes on snapshot m + 1. `chain` is ze_opt.ChainDay."""

    def __init__(self, chain):
        self.date, self.chain = chain.date, chain
        d = date.fromisoformat(chain.date)
        self.open_t = int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp())
        self.at = np.full(378, -1)
        for i, u in enumerate((np.asarray(chain.t) - self.open_t) // 60):
            if 0 <= u < 377 and self.at[u] < 0:
                self.at[u] = i
        self.exp = min((e for e in chain.exp if e >= chain.date), default=None)
        have = np.flatnonzero(self.at[:377] >= 0)
        self.upto = int(have[-1]) - 1 if len(have) else -1               # the last minute whose closing snapshot is here
        keys = [k for k in chain.q if k[0] == self.exp]
        self.empty = not keys or not len(have)
        if self.empty:
            return
        ks = [k[1] for k in keys]
        self.k0 = min(ks) - 50.0 * PAD
        self.nK = int(round((max(ks) - min(ks)) / 50)) + 1 + 2 * PAD
        q = np.full((2, self.nK, 378, 5), np.nan)                         # last price, bid, ask, open interest, day volume
        for k in keys:
            q[0 if k[2] == "C" else 1, int(round((k[1] - self.k0) / 50)), have] = chain.q[k][self.at[have]]
        self.ltp, self.bid, self.ask, self.oi, self.cum = (q[..., i] for i in range(5))

    def t_of(self, u: int) -> int:
        return int(self.chain.t[self.at[u]]) if self.at[u] >= 0 else self.open_t + 60 * u

    def bars(self) -> np.ndarray:
        """[2, strikes, 375, 6]: a minute without a trade has no candle, as on the exchange."""
        o, c, v = self.ltp[..., :375], self.ltp[..., 1:376], self.cum[..., 1:376] - self.cum[..., :375]
        ok = (v > 0) & np.isfinite(o + c)
        px = [np.where(ok, x, np.nan) for x in (o, np.fmax(o, c), np.fmin(o, c), c, v)]
        return np.stack(px + [self.oi[..., 1:376]], -1)

    def vix(self) -> np.ndarray:
        x = np.full(375, np.nan)
        ok = self.at[1:376] >= 0
        x[ok] = np.asarray(self.chain.vix, float)[self.at[1:376][ok]]
        return ffill(x)

    def quote(self, c: int, j: int, u: int):
        """(bid, ask) on snapshot u, or None without a two-sided quote."""
        b, a = self.bid[c, j, u], self.ask[c, j, u]
        return (float(b), float(a)) if 0 < b <= a else None


FIXED = {(1, 26), (4, 14), (5, 1), (8, 15), (10, 2), (12, 25)}           # shut every year, whatever the published list covers


def trading_days_left(day: str, exp: str, holidays) -> int:
    d, e, n = date.fromisoformat(day), date.fromisoformat(exp), 0
    while d < e:
        d += timedelta(days=1)
        n += d.weekday() < 5 and (d.month, d.day) not in FIXED and d.isoformat() not in holidays
    return n


# ── the store: written once a minute, never rewritten ────────────────────────────────────────────────────────────────

BLANK = {"fc": ((NT, 24), np.float32), "sc": ((NT, len(AVGS), 2), np.float32), "ix": ((375, 4), np.float32), "ls": ((375,), np.float32),
         "lv": ((375,), np.float32), "F": ((375,), np.float32), "w": ((375,), np.float32), "scale": ((16, 2), float),
         "level": ((len(AVGS), len(TOPS)), float)}


def load_day(path: Path) -> dict | None:
    if path.exists():
        try:
            z = np.load(path, allow_pickle=False)
            d = {k: np.array(z[k]) for k in BLANK}
            if all(d[k].shape == BLANK[k][0] for k in BLANK):
                return {**d, "done": int(z["done"]), "dte": int(z["dte"]), "final": bool(z["final"])}
        except Exception:  # noqa: BLE001 - an unreadable file is worked out again
            log.warning("unreadable %s", path)
    return None


def save_day(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **d)
    os.replace(tmp, path)


def stored_days(folder: Path, final_only: bool = False) -> list[str]:
    out = []
    for f in sorted(Path(folder).glob("????-??-??.npz")):
        if final_only:
            try:
                if not bool(np.load(f, allow_pickle=False)["final"]):
                    continue
            except Exception:  # noqa: BLE001
                continue
        out.append(f.name[:10])
    return out


class History:
    """What earlier sessions give to a later one."""

    def __init__(self, B: Bundle, before: str | None):
        z, k = B.z, [i for i, d in enumerate(B.days) if before is None or d < before]
        self.days, self.dte = [B.days[i] for i in k], [int(z["dte"][i]) for i in k]
        self.stats, self.best = [z["stats"][i] for i in k], [z["best"][i] for i in k]
        self.ls_end, self.ls45, self.lv = [float(z["ls_end"][i]) for i in k], [float(z["ls45"][i]) for i in k], [z["lv"][i] for i in k]

    def add(self, day: str, d: dict) -> None:
        self.days.append(day)
        self.dte.append(d["dte"])
        self.stats.append(day_stats(d["fc"]))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.best.append(np.nanmax(d["sc"], -1))
        self.ls_end.append(float(d["ls"][354]))
        self.ls45.append(float(d["ls"][45]))
        self.lv.append(d["lv"])

    def past(self, dte: int) -> dict:
        same = [self.lv[i].astype(float) for i, x in enumerate(self.dte) if x == dte]
        return {"ls_end": self.ls_end[-1] if self.ls_end else np.nan, "ls45": self.ls45[-20:], "lv": same[-5:]}

    def scale(self) -> np.ndarray:
        return scale_of(self.stats[-BACK:])

    def levels(self) -> np.ndarray:
        return levels_of(self.best[-BACK:])


def day_of(B: Bundle, S: Session, hist: History, ix, bn, prev, dte: int, folder: Path, over: bool) -> dict:
    """The session's stored forecasts and candles, brought forward to the newest minute the chain and the indices know."""
    path = folder / f"{S.date}.npz"
    d = load_day(path)
    if d is None:
        d = {k: np.full(shape, np.nan, kind) for k, (shape, kind) in BLANK.items()}
        d.update(done=-1, dte=dte, final=False, scale=hist.scale(), level=hist.levels())
    if d["final"]:
        return d
    ix = ix if ix is not None else np.full((375, 4), np.nan)
    bn = bn if bn is not None else np.full(375, np.nan)
    last = lambda x: int(np.flatnonzero(np.isfinite(x))[-1]) if np.isfinite(x).any() else -1  # noqa: E731
    known = min(S.upto, last(ix[:, 3]), last(bn))
    if over or S.upto - known > LAG:                   # an index feed that stopped: the option prices go on, so open trades still
        known = max(known, S.upto)                     # reach their exits; without NIFTY's minute there is no forecast
    done = d["done"]
    if known > done:
        new = slice(done + 1, known + 1)
        d["ix"][new] = ix[new]
        if np.isfinite(ix[:, 0]).any():
            left = (date.fromisoformat(S.exp) - date.fromisoformat(S.date)).days
            X, own = inputs(S.bars(), S.k0, ix, bn, S.vix(), prev, d["dte"], left, hist.past(d["dte"]), B.cols)
            for k in ("ls", "lv", "F", "w"):
                d[k][new] = own[k][new]
            m = np.arange(max(done + 1, T0), min(known, T1) + 1)
            m = m[np.isfinite(ix[m, 3])]
            if len(m):
                d["fc"][m - T0] = B.forecasts(X[m], S.date)
                d["sc"][m - T0] = scores(d["fc"][m - T0], d["scale"])
        d["done"] = known
    d["final"] = bool(over)
    if d["done"] >= 0:
        save_day(path, d)
    return d


# ── money ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def slip(p: float) -> float:
    return max(.05, .0015 * p)


def fees(bought: float, sold: float, orders: int) -> float:
    """Angel One's option charges: `bought` and `sold` in rupees of premium, `orders` in all."""
    tax, sebi, brok = (bought + sold) * .0003503, (bought + sold) * 1e-6, 20 * orders
    return brok + sold * .0015 + tax + sebi + bought * 3e-5 + .18 * (brok + tax + sebi)


def net_of(buy: float, qty: int, sells) -> float:
    """One buy order, each sale its own order. sells: [(price, quantity), ...]"""
    got = sum(p * q for p, q in sells)
    return got - buy * qty - fees(buy * qty, got, 1 + len(sells))


def _tick_up(p: float) -> float:
    return math.ceil(round(p / .05, 6)) * .05


def goal_price(buy: float, qty: int, need: float) -> float:
    """The lowest tick at which selling everything leaves at least `need` after charges."""
    lo, p = _tick_up(buy * .2), _tick_up(buy + (need + 47) / qty)
    while net_of(buy, qty, [(p, qty)]) < need - 1e-6:
        p += .05
    while p - .05 > lo and net_of(buy, qty, [(p - .05, qty)]) >= need - 1e-6:
        p -= .05
    return p


def keep_price(buy: float, qty: int, sold, left: int, need: float) -> float:
    """The lowest tick for the stop at which the lots still held, sold the usual slippage under it, leave the trade with `need`."""
    lo, hi = -5000.0, 20000.0
    for _ in range(90):
        mid = (lo + hi) / 2
        if net_of(buy, qty, sold + [(mid, left)]) >= need:
            hi = mid
        else:
            lo = mid
    return math.ceil(round((hi + slip(max(hi, 0))) / .05, 6)) * .05


# ── one strategy, one session ────────────────────────────────────────────────────────────────────────────────────────

def _reach(S: Session, d: dict, c: int, j: int, m: int, K: float) -> tuple[float, float]:
    """(low, high) the contract is taken to have traded at in minute m: its two snapshots, and beyond them NIFTY's low and high of
    the minute carried over by the option's delta (REACH)."""
    a, b = S.ltp[c, j, m], S.ltp[c, j, m + 1]
    if not np.isfinite(a) and not np.isfinite(b):
        return math.nan, math.nan
    a, b = (float(x) if np.isfinite(x) else float(b if np.isfinite(b) else a) for x in (a, b))
    lo, hi = min(a, b), max(a, b)
    F, w, i = float(d["F"][m]), float(d["w"][m]), d["ix"][m]
    if np.isfinite(i).all() and F > 0 and w > 0:
        dl = float(ndtr(np.array([math.log(F / K) / w + w / 2]))[0]) - c
        far = [(a + dl * (float(x) - float(i[0])) + b + dl * (float(x) - float(i[3]))) / 2 for x in (i[1], i[2])]
        lo, hi = lo - REACH[0] * max(lo - min(far), 0) - REACH[1], hi + REACH[0] * max(max(far) - hi, 0) + REACH[1]
    return max(lo, .05), hi


def trades_of(v: V, S: Session, d: dict, cash: float, over: bool, start_t: int = 0, may=None) -> tuple[list[dict], dict]:
    """The strategy's trades of the session so far, and its latest signal's fate. `cash`: its money at the start of the day.
    may(strike, call/put, snapshot time): False skips an entry this desk can no longer take (it was not recorded in time)."""
    fate = {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    k = AVGS.index(v.avg)
    sc, th = d["sc"][:, k].astype(float), float(d["level"][k, TOPS.index(v.top)])
    done, spot = (374 if over else d["done"]), ffill(d["ix"][:, 3].astype(float))
    best = np.max(sc, -1)                                                  # NaN when either side is unknown
    with np.errstate(all="ignore"):
        on = [int(i) + T0 for i in np.flatnonzero(best >= th) if v.t0 <= i + T0 <= min(v.t1, d["done"]) and S.t_of(int(i) + T0 + 1) >= start_t]
    if not on:
        return [], fate
    fate.update(n_today=len(on), last_t=S.t_of(on[-1] + 1), today=True)
    out: list[dict] = []
    made, mult, t = 0.0, 1, v.t0

    def two_sided(c, j, a):                                                # the first of the next 3 snapshots with a quote
        return next((u for u in range(a, a + 3) if u <= 376 and S.quote(c, j, u)), None)

    while len(out) < v.trades:
        t = next((x for x in on if x >= t), None)
        if t is None:
            break
        c = 1 if sc[t - T0, 1] > sc[t - T0, 0] else 0
        atm = int(np.round(spot[t] / 50.0)) * 50
        K = atm + 50 * v.itm if c else atm - 50 * v.itm
        j = int(round((K - S.k0) / 50))
        e = two_sided(c, j, t + 1) if 0 <= j < S.nK else None
        if e is not None and e > done + 1:
            e = None
        if e is None or e >= END:
            if e is None and not over and done < t + 3 and 0 <= j < S.nK:
                fate["why"] = "waiting for the next quote"
                break
            fate["why"] = "no quote to buy at"
            t += 1
            continue
        buy = S.quote(c, j, e)[1]
        if buy < 1:
            fate["why"] = "the option costs less than Rs 1"
            t += 1
            continue
        if v.size == "exact" and out and made < 0:
            gain = v.target * buy * LOT - fees(buy * LOT, buy * (1 + v.target) * LOT, 2)
            n = v.most if gain <= 0 else min(max(math.ceil((max(v.goal, 1) - made) / gain), v.lots), v.most)
        else:
            n = v.lots * mult
        n = min(n, int((cash + min(made, 0.0)) // (buy * LOT)))
        if n < 1:
            fate["why"] = "not enough money left for one lot"
            t += 1
            continue
        if may is not None and not may(K, "P" if c else "C", S.t_of(e)):
            fate["why"] = "the desk saw it too late"
            t += 1
            continue
        x = _run_trade(v, S, d, sc, th, c, j, K, t, e, buy, n, made, done, over)
        out.append(x)
        if x["open"]:
            break
        made += x["net"]
        if v.size == "double":
            mult = 1 if x["net"] > 0 else min(2 * mult, v.most)
        elif v.size == "recover":
            mult = (1 if made > 0 else mult) if x["net"] > 0 else min(2 * mult, v.most)
        if made >= 1 or (v.loss and made <= -v.loss):
            break
        t = max(x["x"], t + 1)
    fate["taken"] = bool(out and out[-1]["t"] == on[-1])
    if fate["taken"]:
        fate["why"] = None
    elif out and out[-1]["open"]:
        fate["why"] = "a trade was already open"
    elif made >= 1:
        fate["why"] = "the day is already in profit"
    elif v.loss and made <= -v.loss:
        fate["why"] = "the day's loss limit is reached"
    elif len(out) >= v.trades:
        fate["why"] = "the day's trades are used up"
    elif not fate["why"]:
        fate["why"] = "a trade was still open at that minute"
    return out, fate


def _run_trade(v: V, S: Session, d: dict, sc, th: float, c: int, j: int, K: float, t: int, e: int, buy: float, n: int, made: float,
               done: int, over: bool) -> dict:
    """One trade from its entry on snapshot e to its exit, or to the newest minute known."""
    Q = LOT * n
    stop = buy * (1 - v.stop) if v.stop else None
    tg = _tick_up(buy * (1 + v.target)) if v.target else None
    if v.goal:
        g = goal_price(buy, Q, v.goal - made)
        tg = g if tg is None else min(tg, g)
    last = min(e + v.hold - 1, END)
    seen, sold, left = buy, [], Q
    running, hold, goal_day, top_day = False, None, 0.0, 0.0
    sell, why, x, at, est = None, None, None, None, False
    order = lambda p, m: max(p - max(slip(p), (q[1] - q[0]) if (q := S.quote(c, j, m)) else 0.0), 0.0)  # noqa: E731

    def at_bid(m):
        """(snapshot, bid) of the first two-sided quote after minute m; the last price less slippage when three have none."""
        for u in range(m + 1, m + 4):
            if u > (376 if over else done + 1):
                break
            if u <= 376 and S.quote(c, j, u):
                return u, S.quote(c, j, u)[0], False
        return (m + 1, max(seen - slip(seen), 0.0), True) if over or done >= m + 3 else (None, None, False)

    m = e - 1
    while m < min(last, done):
        m += 1
        op, cl = S.ltp[c, j, m], S.ltp[c, j, m + 1]
        lo, hi = _reach(S, d, c, j, m, K)
        if stop is not None and lo <= stop:
            sell, x, why = order(float(op) if op < stop else stop, m), m, "stop"
            break
        if hold is not None and lo <= hold:
            sell, x, why = order(float(op) if op < hold else hold, m), m, "lock"
            break
        if not running and tg is not None and hi >= tg + .05 - 1e-7:
            f = max(tg, float(op)) if np.isfinite(op) and m > e else tg
            goal_day = made + net_of(buy, Q, [(tg, Q)])
            if not v.lock or goal_day <= 0:
                sell, x, why = f, m, "goal"
                break
            running, some = True, int(n * v.part + 1e-9)
            if some:
                sold, left = [(f, LOT * some)], Q - LOT * some
            if v.run_on:
                last = END
        if running and np.isfinite(hi):
            top_day = max(top_day, made + net_of(buy, Q, sold + [(hi, left)]))
        if np.isfinite(cl):
            seen = float(cl)
        if running:
            h = keep_price(buy, Q, sold, left, max(v.lock * goal_day, (1 - v.give) * top_day) - made)
            if hold is None or h > hold:
                hold = h
                if np.isfinite(cl) and cl <= hold and m < last:
                    why = "lock"
        s = sc[m - T0, c] if T0 <= m <= T1 else math.nan
        if why is None and (v.fade_on or not running) and m < last and s < v.fade * th:
            why = "fade"
        if why is None and m >= last:
            why = "time"
        if why:
            u, p, est = at_bid(m)
            if u is None:                                                  # no quote to sell at yet
                m, why = done, None
                break
            sell, x, at = p, (m if why == "time" else u), u
            break
    bid = next((S.quote(c, j, u)[0] for u in range(min(done + 1, 376), e - 1, -1) if S.quote(c, j, u)), buy)
    sells = sold + [(bid if sell is None else sell, left)]
    return {"K": K, "cp": "P" if c else "C", "t": t, "e": e, "buy": buy, "lots": n, "sells": sells, "net": net_of(buy, Q, sells), "x": x,
            "at": x + 1 if at is None and x is not None else at, "why": why, "open": sell is None, "est": est, "last": bid, "stop": hold if hold is not None and hold > (stop or 0) else stop,
            "target": None if running else tg, "strength": float(sc[t - T0, c]) / th if th > 0 else None}


WHY = {"time": "time", "stop": "stop", "goal": "goal", "lock": "locked profit", "fade": "signal faded"}


def symbol(exp: str, K: float, cp: str) -> str:
    return f"NIFTY {datetime.strptime(exp, '%Y-%m-%d').strftime('%d%b%y').upper()} {int(K)} {cp}E"


def trade_id(v: V, market: str, exp: str, K: float, cp: str, entry_t: int) -> str:
    return f"{v.id}|{market}|{symbol(exp, K, cp)}|{entry_t}|1"


def docs(v: V, market: str, S: Session, trades: list[dict]) -> list[dict]:
    """Ledger documents. `fixed_qty`: the lots the strategy itself chose. One unit risks the whole premium paid; r_net carries the
    trade's exact charges, and `exit` is the average price of its sales."""
    out = []
    for i, x in enumerate(trades, 1):
        Q, entry_t = LOT * x["lots"], S.t_of(x["e"])
        avg = sum(p * q for p, q in x["sells"]) / Q
        gross, net = Q * (avg - x["buy"]), x["net"]
        out.append({
            "_id": trade_id(v, market, S.exp, x["K"], x["cp"], entry_t), "acct": v.id, "book": f"{v.id}|{market}", "mkt": market,
            "sym": symbol(S.exp, x["K"], x["cp"]), "variant": v.id.split("-", 1)[1],
            "setup": f"{'Call' if x['cp'] == 'C' else 'Put'}, {x['lots']} lot{'s' if x['lots'] > 1 else ''}, trade {i} of the day"
                     + (f", signal {x['strength']:.1f}x its entry level" if x["strength"] else ""),
            "side": 1, "date": S.date, "entry_t": entry_t,
            "exit_t": None if x["open"] else S.t_of(x["at"]),
            "exit_date": S.date, "entry": round(x["buy"], 2), "stop": round(x["stop"], 2) if x["stop"] else None,
            "target": round(x["target"], 2) if x["target"] else None, "exit": round(avg, 2),
            "reason": "open" if x["open"] else WHY[x["why"]] + (" (price estimated)" if x["est"] else ""),
            "unit": round(x["buy"], 2), "fixed_qty": Q, "r_net": net / (Q * x["buy"]), "r_gross": gross / (Q * x["buy"]),
            "cost_r": (gross - net) / (Q * x["buy"]), "open": x["open"], "last": round(x["last"], 2), "rank": None})
    return out


# ── one pass over every strategy ─────────────────────────────────────────────────────────────────────────────────────

def _index_day(m, day: str):
    """[375, 4] open high low close of one session of a feeds.index_market series, or None."""
    k = np.flatnonzero(np.asarray(m.date).astype(str) == day)
    if not len(k):
        return None
    a, b = int(m.d0[k[0]]), int(m.d1[k[0]])
    d = date.fromisoformat(day)
    r = (np.asarray(m.t[a:b]) - int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp())) // 60
    out, ok = np.full((375, 4), np.nan), (r >= 0) & (r < 375)
    for c, n in enumerate("ohlc"):
        out[r[ok], c] = np.asarray(getattr(m, n)[a:b], float)[ok]
    return out


class Pass:
    """The sessions from `first` on: their forecasts and candles (stored) and their prices. `chains`: the sessions to trade or to
    bring up to date; every other finished session since the bundle comes from the store, as history."""

    def __init__(self, chains: list, markets: dict, first: str, folder: Path, holidays, today: str, B: Bundle | None = None,
                 closed: bool = False):
        self.B = B = B or Bundle()
        self.sessions = []
        by_day = {c.date: c for c in chains}
        H = History(B, min(by_day) if by_day else None)
        after = H.days[-1] if H.days else ""
        dates = sorted({str(x) for x in np.asarray(markets["NIFTY"].date).astype(str)} | set(by_day))
        for day in sorted(set(by_day) | {x for x in stored_days(folder) if after < x < today}):
            if day not in by_day:
                d = load_day(folder / f"{day}.npz")
                if d is not None and d["done"] >= 0:
                    H.add(day, d)
                continue
            S = Session(by_day[day])
            if S.exp is None or S.empty or S.upto < 0 or dates.index(day) == 0:
                continue
            ix, bn = _index_day(markets["NIFTY"], day), _index_day(markets["BANKNIFTY"], day)
            y = _index_day(markets["NIFTY"], dates[dates.index(day) - 1])
            prev = (y[:, 3][np.isfinite(y[:, 3])][-1], np.nanmax(y[:, 1]), np.nanmin(y[:, 2])) if y is not None else (np.nan,) * 3
            over = day < today or closed
            d = day_of(B, S, H, ix, bn[:, 3] if bn is not None else None, prev, trading_days_left(day, S.exp, holidays), folder, over)
            if d["done"] < 0:
                continue
            if day >= first:
                self.sessions.append((S, d, over))
            H.add(day, d)

    def run(self, v: V, market: str, start_t: int, since: str = "", cash: float = CAPITAL, may=None) -> tuple[list[dict], dict]:
        """The strategy's ledger documents from `since` on; `cash`: its money before that day. may(trade id, entry time)."""
        out, fate = [], {}
        for S, d, over in self.sessions:
            if S.date < since:
                continue
            ask = None if may is None else (lambda K, cp, u, S=S: may(trade_id(v, market, S.exp, K, cp, u), u))
            tr, fate = trades_of(v, S, d, cash, over, start_t, ask)
            fate["today"] = fate["today"] and not over
            cash += sum(x["net"] for x in tr if not x["open"])
            out += docs(v, market, S, tr)
        return out, fate
