"""History-test top 10: ten versions of three Premium bitcoin books, paper traded forward (20 Dec 2026).

The owner's ask (20 Dec 2026): "add these strategies to the Premium Strategies module for the paper trading and also
attach the backtest data for each strategy". The ten are the history test's best ten versions by money on BTC from
31 May 2017 to 31 Jan 2024 with at least 30 trades (backend/research/delta_bt: hist17.py, then ext24.py for
1 Feb 2024 - 20 Dec 2026). Each is one of round 3's versions (versions3.py) of a book this desk already paper trades:
PR-13 (an 11-channel book), PL-06 and NJ-27 (11-channel and channel-shortlist books). Nothing here passed a test:
these are forward paper books, never approved for real money.

A version is its ORIGINAL book's own paper trades - the desk's code, the same replay over the same Delta BTCUSD
minutes - kept only when the version's entry filters pass at the trade's entry, with the version's exit change, and
each kept trade priced the way the backtest priced it: as the real-money engine's copy of it (premium_live.py as
deployed on 9 Dec 2026; the backtest's live_copy.py with its calibrated costs).

  filters (versions.masks / versions2.masks2; nothing after the entry is read; on the paper trade's side)
    F04|skip_mon, F04|skip_tue   no entries on that UTC weekday
    F05|against                  against the 1h EMA200 trend (last closed hour's close vs its EMA200)
    F08|high                     1h ATR14 above its own median of the last 720 hours (min 240)
    F11|with, F11|against        the paper side does not pay / pays funding (Delta's FUNDING:BTCUSD hour open at entry)
    F14|after2                   not after two losing paper trades of the original in a row (closed before the entry)
    N06|mom_with                 the last 24 hourly closes' move agrees with the paper side
    N14|far2                     the last closed hour's close more than 2 ATR from its 1h EMA20
  exit changes (versions2.apply2, levels from the paper entry price)
    F19|rev    the opposite trade: its stop at the paper target (none: the paper stop mirrored), its target at the
               paper stop
    F16|x..    the stop that many times as far
    F17|3R     a target at 3 x the (version's) stop distance
  With F16 or F17, when the original is stopped out or hits its target, the version - whose stop and target differ -
  stays in until its own stop or target, or the original's entry + its horizon (round 1's 90th-percentile holding time
  of the book: PR-13 7 days, PL-06 5 days, NJ-27 5.3 days). Any other exit of the original (its trailing stop, its exit
  signal, its time exit) closes the version. One rule differs from the backtest, because a forward book cannot know the
  future: when the original is still open at entry + horizon and later stops out, the backtest dated the version's exit
  back to entry + horizon; here it closes when the original stops out. In the backtest's 2022-2026 replay on these
  prices that never happened (backend/research/delta_bt/hv_check.py).
  the copy (live_copy.copy_trade and sim.walk, BTCUSD)
    sight      the copy sees the paper entry 139.5 s after it and the paper close 167.3 s after it (the measured median
               delays of the bitcoin desks); a paper trade closed within 27.5 s of its entry is never copied
    wait       it enters at the first minute's open (from the minute of sight) where the price is inside the trade's
               stop and target by max(5 ticks, 10% of the stop distance), else not at all
    stop       the version's stop, pulled in to 7% of the price; none: a guard stop 3% away; Delta's stop-limit, its limit
               20% of the stop distance past the trigger (a minute opening past the limit leaves it resting there)
    target     Delta's take-profit at the version's target (needs a trade through it by a tick)
    exit       the paper close (or the horizon) at the market, at the open of the minute it is seen
    costs      half Delta's spread ($0.5), market slippage 0.42 bp, stop slippage 2.95 bp, Delta's taker fee 0.05% + 18%
               GST each side, and funding at every 8-hour exchange on the traded price
Sizing (the backtest's, catalog.ACCOUNT_MONEY): Rs 10 lakh, every result reinvested; each trade is worth the account's
money divided by the most trades the version had open at once in the history test (PR-13 O39 6, O08 7, O41 9; NJ-27
O37 and O02 2; the others 1), at 1x.

BX-02 top 5 (catalog.HV5, 21 Dec 2026; the owner: "add these five BX-02 versions to the Premium paper desk"): five of
100 versions of BX-02 (backend/research/delta_bt/opt100.py: chosen on 31 May 2017 - 31 Jan 2024, the five best on
1 Feb 2024 - 20 Dec 2026; none passed its luck test). Entry filters only, the same copy and sizing (1 slice: the whole
money in each trade, at 1x). Their filters, as versions.masks / versions2.masks2 build them:
    F04|skip_fri                 no Friday entries (UTC)
    F07|with                     with the daily SMA20 trend (the last closed UTC day's close vs its 20-day mean)
    F08|low                      1h ATR14 below its own median of the last 720 hours (min 240)
    N02|ema200_4h                with the 4h EMA200 trend (the last closed 4-hour bar, UTC-aligned, vs its EMA200)
    N03|sma50_d                  with the daily SMA50 trend (the last closed UTC day's close vs its 50-day mean)
    N04|rsi_side                 the last closed hour's RSI14 (Wilder) on the paper side of 50

TH-04 in low volatility (catalog.TH4, 21 Dec 2026, the owner's ask): version O007 of TH-04, one of 100 versions
(backend/research/delta_bt/lb15.py, BTC 31 May 2017 - 20 Dec 2026; none passed the luck test): F08|low alone, the same copy
and sizing (1 slice). Its original is NOT the desk's TH-04 book, whose brick has been one fixed size since 9 Nov 2026. One
size cannot serve 2017 to 2026, so the backtest (lb15.main_special) ran TH-04 again at every quarter, and run_reset does the
same here:
    a run       starts flat at the quarter's first minute (1 Jan, 1 Apr, 1 Jul, 1 Oct, 00:00 UTC), or a minute after the old
                run's last trade closes when that is later; its brick is 1% of that minute's close, in whole dollars, and
                its minutes are loaded from 150 days before the quarter
    its trades  the ones entered before the next quarter; the last of them runs to its own exit
The desk carries on the backtest's own last run (flat from 7 Oct 2026 13:48 UTC, brick $829: RESET_FROM), so the paper
account is that backtest continued: from its start time it takes the trades the backtest would have taken.
"""

from __future__ import annotations

import json
import logging
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import catalog as _CAT

log = logging.getLogger("premium.hist_versions")

HOUR = 3600
FREE = ("stop", "target", "tp_close")               # versions.FREE: paper exits caused by the stop or target a version changes
HORIZON_S = {"PR-13": 604800.0, "PL-06": 432000.0, "NJ-27": 459672.00000000023,   # out/versions/dec20/horizons.json
             "BX-02": 145205.99999999997}
EXIT2 = {"F16|x0.75": {"stop_x": 0.75}, "F16|x1.5": {"stop_x": 1.5}, "F16|x2": {"stop_x": 2.0},
         "F17|3R": {"target_r": 3.0}, "F19|rev": {"reverse": True}}
LABEL = {
    "F04|skip_mon": "no Monday entries (UTC)", "F04|skip_tue": "no Tuesday entries (UTC)",
    "F05|against": "only against the 1-hour EMA 200 trend",
    "F08|high": "only when the 1-hour ATR 14 is above its 30-day median",
    "F11|with": "only when the trade's side does not pay funding", "F11|against": "only when the trade's side pays funding",
    "F14|after2": "skip after 2 losing trades of the original in a row",
    "N06|mom_with": "only when the last 24 hours' move agrees with the trade",
    "N14|far2": "only when price is more than 2 ATR from the 1-hour EMA 20",
    "F16|x0.75": "stop x0.75", "F16|x1.5": "stop x1.5", "F16|x2": "stop x2", "F17|3R": "target 3R",
    "F19|rev": "the opposite trade (reversed)",
    "F04|skip_fri": "no Friday entries (UTC)", "F07|with": "only with the daily SMA 20 trend",
    "F08|low": "only when the 1-hour ATR 14 is below its 30-day median",
    "N02|ema200_4h": "only with the 4-hour EMA 200 trend", "N03|sma50_d": "only with the daily SMA 50 trend",
    "N04|rsi_side": "only when the 1-hour RSI 14 is on the trade's side of 50",
}
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# the copy (backend/research/delta_bt/live_copy.py and sim.py: premium_live.py as deployed on 9 Dec 2026; delays from
# out/live_copy/delays.json, 19 Dec 2026; costs from out/spread/calibration.json, the "calibrated" model)
LAG_IN_S = 139.5                # the copy sees a paper entry this long after it
LAG_OUT_S = 167.3               # ... and a paper close this long after it
SAME_CYCLE_S = 27.5             # a paper exit this soon after the entry was written in the same cycle (139.5 - p10 112)
GUARD_STOP_FRAC = 0.03          # a trade with no stop gets one 3% away
MAX_STOP_FRAC = 0.07            # a stop further than 7% is pulled in to 7%
STOP_LIMIT_FRAC = 0.20          # Delta's stop-limit: its limit 20% of the stop distance past the trigger (2 ticks at least)
PAD_TICKS, PAD_FRAC = 5, 0.10   # the wait rule: inside the stop and target by max(5 ticks, 10% of the stop distance)
TICK = 0.5
HALF = 0.5                      # half Delta's BTCUSD spread, dollars
SLIP_MARKET = 4.18572746380025e-05
SLIP_STOP = 0.0002947130359896977
FEE = 0.0005 * 1.18             # Delta's taker fee with GST, each side
FUND_STEP_S = 28800             # Delta exchanges BTCUSD funding every 8 hours (00, 08, 16 UTC)
MAX_HOLD_S = 120 * 86400        # sim.walk's horizon

# originals the backtest re-set every quarter: the first flat minute of its last run (7 Oct 2026 13:48 UTC), where the desk
# carries on (run_reset; out/layer1_lb15_after/th04_boxes.json)
RESET_FROM = {"TH-04": 1791380880}
RESET_WARM_DAYS = 150           # each run's minutes are loaded from this many days before its quarter


@dataclass(frozen=True)
class Version:
    id: str             # the desk account
    book: str           # the original's account on this desk (its BTCUSD book)
    vid: str            # round 3's version id
    settings: str       # versions3's settings string, as the history test judged it
    max_open: int       # the most trades the version had open at once in the history test: its sizing divisor
    rank: int           # its place in the history test's top 10 by money

    @property
    def parts(self) -> list[str]:
        return [s for s in self.settings.split("+") if s]

    @property
    def filters(self) -> list[str]:
        return [s for s in self.parts if s not in EXIT2]

    @property
    def spec(self) -> dict:
        d: dict = {}
        for s in self.parts:
            d.update(EXIT2.get(s, {}))
        return d

    @property
    def name(self) -> str:
        return f"{self.book} {self.vid}: " + "; ".join(LABEL[s] for s in self.parts)


VERSIONS = tuple(Version(*r[:6]) for r in _CAT.HV_STRATEGIES + getattr(_CAT, "HV5_STRATEGIES", ())    # ids, settings, sizing
                 + getattr(_CAT, "TH4_STRATEGIES", ()))
BY_ID = {v.id: v for v in VERSIONS}
BOOKS = tuple(dict.fromkeys(v.book for v in VERSIONS))


# ── entry-time features (versions.market_features / features2 on this desk's minutes) ──────────────────────────────

def hour_bars(t: np.ndarray, o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray) -> pd.DataFrame:
    """versions._bars: hourly bars from the minutes there are, indexed by the hour's start (UTC seconds)."""
    d = pd.DataFrame({"k": np.asarray(t, np.int64) // HOUR * HOUR, "o": o, "h": h, "l": l, "c": c})
    g = d.groupby("k", sort=True)
    return pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()})


def _at(series: np.ndarray, idx: np.ndarray) -> np.ndarray:
    out = np.full(len(idx), np.nan)
    ok = idx >= 0
    out[ok] = series[idx[ok]]
    return out


def bars(t: np.ndarray, o, h, l, c, sec: int) -> pd.DataFrame:
    """versions._bars: UTC-aligned bars of `sec` seconds from the minutes there are, indexed by the bar's start."""
    d = pd.DataFrame({"k": np.asarray(t, np.int64) // sec * sec, "o": o, "h": h, "l": l, "c": c})
    g = d.groupby("k", sort=True)
    return pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()})


def features(m, t: np.ndarray, fund: tuple[np.ndarray, np.ndarray] | None) -> pd.DataFrame:
    """Per entry time t (UTC seconds): the last CLOSED hour's close (start <= t - 1 h), its EMA200, EMA20, ATR14 and
    RSI14, the ATR's 720-hour median, the close 24 hours (bars) before; the last closed 4-hour bar's close and its EMA200;
    the last closed UTC day's close and its 20- and 50-day means; the funding rate in force (the latest hour start <= t);
    and the UTC weekday (0 = Monday)."""
    t = np.asarray(t, np.int64)
    h1 = hour_bars(m.t, m.o, m.h, m.l, m.c)
    cl, hi, lo = h1["c"], h1["h"], h1["l"]
    tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    ema200 = cl.ewm(span=200, adjust=False).mean()
    ema200.iloc[:200] = np.nan
    ema20 = cl.ewm(span=20, adjust=False).mean()
    ema20.iloc[:20] = np.nan
    med = atr.rolling(720, min_periods=240).median()
    dlt = cl.diff()                                     # versions2.features2's RSI14 (Wilder's smoothing)
    up = dlt.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-dlt.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    with np.errstate(invalid="ignore", divide="ignore"):
        rsi = 100 - 100 / (1 + up / dn)
    rsi.iloc[:14] = np.nan
    i1 = np.searchsorted(h1.index.to_numpy(np.int64), t - HOUR, side="right") - 1
    out = pd.DataFrame({k: _at(s.to_numpy(float), i1) for k, s in
                        (("c", cl), ("ema200", ema200), ("ema20", ema20), ("atr", atr), ("atr_med", med), ("c24", cl.shift(24)),
                         ("rsi", rsi))})
    h4 = bars(m.t, m.o, m.h, m.l, m.c, 4 * HOUR)
    e200 = h4["c"].ewm(span=200, adjust=False).mean()
    e200.iloc[:200] = np.nan
    i4 = np.searchsorted(h4.index.to_numpy(np.int64), t - 4 * HOUR, side="right") - 1
    out["c4b"], out["ema200_4h"] = _at(h4["c"].to_numpy(float), i4), _at(e200.to_numpy(float), i4)
    d1 = bars(m.t, m.o, m.h, m.l, m.c, 86400)
    idd = np.searchsorted(d1.index.to_numpy(np.int64), t - 86400, side="right") - 1
    out["cd"] = _at(d1["c"].to_numpy(float), idd)
    out["sma20_d"] = _at(d1["c"].rolling(20, min_periods=20).mean().to_numpy(float), idd)
    out["sma50_d"] = _at(d1["c"].rolling(50, min_periods=50).mean().to_numpy(float), idd)
    if fund is not None and len(fund[0]):
        j = np.searchsorted(fund[0], t, side="right") - 1
        out["fund"] = _at(np.asarray(fund[1], float), j)
    else:
        out["fund"] = np.nan
    out["wd"] = ((t // 86400) + 3) % 7                    # 1 Jan 1970 was a Thursday: 0 = Monday
    return out


def loss2(orig: list, t_entry: np.ndarray) -> np.ndarray:
    """versions.paper_features' loss2: the original's last two paper trades closed strictly before each entry both lost."""
    closed = sorted((float(x[0]), float(x[1])) for x in orig if x[0] is not None)        # (exit_t, r_net)
    if not closed:
        return np.zeros(len(t_entry), bool)
    xt = np.array([a for a, _ in closed])
    lose = np.concatenate([[False], np.nan_to_num(np.array([b for _, b in closed])) < 0])
    j = np.searchsorted(xt, np.asarray(t_entry, float), side="left")
    l1 = lose[j] & (j >= 1)
    return l1 & (j >= 2) & lose[np.maximum(j - 1, 0)]


def keep_mask(v: Version, side: np.ndarray, F: pd.DataFrame, l2: np.ndarray | None) -> tuple[np.ndarray, list]:
    """(keep, the first filter that refused each trade or None) - the versions' masks, on the PAPER side."""
    s = np.asarray(side, float)
    g = lambda k: F[k].to_numpy(float)                  # noqa: E731
    with np.errstate(invalid="ignore", divide="ignore"):
        stretch = np.abs(g("c") - g("ema20")) / g("atr")
        rsi = g("rsi")
        rules = {f"F04|skip_{d}": F["wd"].to_numpy() != i for i, d in enumerate(DAYS)}
        rules.update({
            "F05|against": s * (g("c") - g("ema200")) < 0,
            "F07|with": s * (g("cd") - g("sma20_d")) > 0,
            "F08|high": g("atr") > g("atr_med"), "F08|low": g("atr") < g("atr_med"),
            "F11|with": s * g("fund") <= 0, "F11|against": s * g("fund") > 0,
            "N02|ema200_4h": s * (g("c4b") - g("ema200_4h")) > 0,
            "N03|sma50_d": s * (g("cd") - g("sma50_d")) > 0,
            "N04|rsi_side": ((s > 0) & (rsi > 50)) | ((s < 0) & (rsi < 50)),
            "N06|mom_with": s * (g("c") - g("c24")) > 0,
            "N14|far2": stretch > 2.0,
        })
    if l2 is not None:
        rules["F14|after2"] = ~np.asarray(l2, bool)
    keep = np.ones(len(s), bool)
    why: list = [None] * len(s)
    for f in v.filters:
        mk = np.asarray(rules[f], bool)
        for i in np.flatnonzero(keep & ~mk):
            why[i] = f
        keep &= mk
    return keep, why


# ── the version's levels (versions2.apply2) ───────────────────────────────────────────────────────────────────────────

def levels(v: Version, t) -> tuple[int, float, float, bool]:
    """(side, stop, target, free) of the version's trade from the original's paper trade `t`, as versions2.apply2
    (NaN = none); free = the version stays in when the original's stop or target ends it."""
    spec = v.spec
    side = int(t.side)
    e = float(t.entry)
    stop = float(t.stop) if t.stop is not None and np.isfinite(t.stop) and t.stop > 0 else math.nan
    tgt = float(t.target) if t.target is not None and np.isfinite(t.target) and t.target > 0 else math.nan
    free = False
    if spec.get("reverse"):
        dist0 = abs(e - stop)
        nstop = tgt if np.isfinite(tgt) else e + side * dist0
        tgt, stop, side = stop, nstop, -side
    dist = abs(e - stop)
    if "stop_x" in spec and np.isfinite(dist):
        stop = e - side * spec["stop_x"] * dist
        free |= t.reason in FREE
    if "target_r" in spec and np.isfinite(dist):
        tgt = math.nan if spec["target_r"] == "none" else e + side * float(spec["target_r"]) * dist
        free |= t.reason in FREE
    return side, stop, tgt, free


# ── the copy, minute by minute (live_copy.copy_trade, sim.walk) ──────────────────────────────────────────────────────

def _first(mask: np.ndarray) -> int:
    if not len(mask):
        return -1
    i = int(np.argmax(mask))
    return i if mask[i] else -1


def _row_at(m, ts: float) -> int:
    """The first row whose minute starts at or after ts."""
    return int(np.searchsorted(m.t, ts, side="left"))


def _wait_rule(m, side: int, k0: int, k1: int, stop_p: float, entry: float, target: float | None) -> int:
    """live_copy.wait_rule: the first minute in [k0, k1) whose open is inside the stop and target by the pad, or -1."""
    k = k0
    while k < k1:
        kk = min(k1, k + 1440)
        px = m.o[k:kk] + side * HALF
        if not stop_p > 0:
            stop = px * (1 - side * GUARD_STOP_FRAC)
            ref = px
        else:
            stop = np.where(side * (px - stop_p) > MAX_STOP_FRAC * px, px * (1 - side * MAX_STOP_FRAC), stop_p)
            ref = entry
        pad = np.maximum(PAD_TICKS * TICK, PAD_FRAC * np.abs(ref - stop))
        tg = target if target else (math.inf if side > 0 else 0.0)
        ok = ((stop + pad < px) & (px < tg - pad)) if side > 0 else ((tg + pad < px) & (px < stop - pad))
        i = _first(ok)
        if i >= 0:
            return k + i
        k = kk
    return -1


def _stop_used(side: int, px: float, stop_p: float) -> float:
    """live_copy.legs_for: the version's stop pulled in to 7% of the price; none: a guard stop 3% away."""
    if not stop_p > 0:
        return px * (1 - side * GUARD_STOP_FRAC)
    if side * (px - stop_p) > MAX_STOP_FRAC * px:
        return px * (1 - side * MAX_STOP_FRAC)
    return stop_p


def funding_paid(m, fund, side: int, t_in: float, t_out: float) -> float:
    """sim.funding_paid per bitcoin: received (+) or paid (-) at every exchange strictly after t_in and at or before
    t_out, on the traded open of that minute (this desk keeps no mark prices); the rate in force is the latest stored
    hour at or before the exchange (a missing hour reads as the one before it, at most 8 hours back)."""
    if fund is None or not len(fund[0]):
        return 0.0
    first = (int(t_in) // FUND_STEP_S + 1) * FUND_STEP_S
    times = np.arange(first, int(t_out) + 1, FUND_STEP_S, dtype=np.int64)
    if not len(times):
        return 0.0
    ft, fr = np.asarray(fund[0], np.int64), np.asarray(fund[1], float)
    j = np.searchsorted(ft, times, side="right") - 1
    ok = (j >= 0) & (times - ft[np.maximum(j, 0)] < FUND_STEP_S)
    rate = np.where(ok, fr[np.maximum(j, 0)], np.nan)
    px = m.o[np.clip(np.searchsorted(m.t, times), 0, len(m.t) - 1)]
    amt = -side * px * rate / 100.0
    return float(np.nansum(amt))


def copy_trade(v: Version, t, m, fund, still_open: bool):
    """(the copy of the version's trade from the original's paper trade `t`, as a yt_engine.Trade, None) or
    (None, why it is not copied). `still_open`: the original has not closed yet."""
    n = len(m.t)
    last = n - 1
    side, stop_v, tgt_v, free = levels(v, t)
    stop_p = stop_v if np.isfinite(stop_v) and stop_v > 0 else 0.0
    target = tgt_v if np.isfinite(tgt_v) and tgt_v > 0 else None
    entry_t, e = float(m.t[t.entry_k]), float(t.entry)
    x_t = None if still_open else float(m.t[t.exit_k])
    horizon = False
    if x_t is not None and free and x_t < entry_t + HORIZON_S[v.book]:
        x_t, horizon = entry_t + HORIZON_S[v.book], True    # freed: held to the horizon (may lie ahead: still open)
    V = entry_t + LAG_IN_S
    if x_t is None:
        W = None
    elif x_t - entry_t <= SAME_CYCLE_S:
        W = V
    else:
        W = max(V, x_t + LAG_OUT_S)
    if W is not None and W <= V:
        return None, "closed on paper before it could be copied"
    k0 = _row_at(m, V // 60 * 60)
    if k0 >= n:
        return None, "not seen by the copy yet"
    k1 = n if W is None else max(_row_at(m, W // 60 * 60), k0 + 1)
    k = _wait_rule(m, side, k0, k1, stop_p, e, target)
    if k < 0:
        return None, ("waiting for the price to come back inside its stop and target" if k1 >= n
                      else "closed on paper before the price came back inside its stop and target")
    px = float(m.o[k] + side * HALF)
    stop = _stop_used(side, px, stop_p)
    px_in = float(m.o[k] + side * (HALF + m.o[k] * SLIP_MARKET))
    exit_plan = None if W is None else max(W // 60 * 60, float(m.t[k]) + 60)
    k_end = n if exit_plan is None else min(n, _row_at(m, exit_plan))
    k_end = min(k_end, _row_at(m, float(m.t[k]) + MAX_HOLD_S))
    a, b = k + 1, k_end                                 # the legs count from the minute after the fill
    exit_k = exit_px = None
    reason = ""
    if a < b:
        hs = _first(m.l[a:b] <= stop) if side > 0 else _first(m.h[a:b] >= stop)
        ht = -1
        if target is not None:
            ht = _first(m.h[a:b] >= target + TICK) if side > 0 else _first(m.l[a:b] <= target - TICK)
        if hs >= 0 and (ht < 0 or hs <= ht):            # a minute reaching both: the stop
            kk = a + hs
            o = float(m.o[kk])
            lim = stop - side * max(abs(px_in - stop) * STOP_LIMIT_FRAC, 2 * TICK)
            if (o < lim) if side > 0 else (o > lim):    # opened past the limit: it rests until the price comes back
                hit = _first(m.h[kk + 1:b] >= lim) if side > 0 else _first(m.l[kk + 1:b] <= lim)
                if hit >= 0:
                    exit_k, exit_px, reason = kk + 1 + hit, lim, "stop"
            else:
                base = min(o, stop) if side > 0 else max(o, stop)
                p = base - side * (HALF + base * SLIP_STOP)
                exit_k, exit_px, reason = kk, (max(p, lim) if side > 0 else min(p, lim)), "stop"
        elif ht >= 0:
            kk = a + ht
            o = float(m.o[kk])
            gapped = (o >= target) if side > 0 else (o <= target)
            exit_k, exit_px, reason = kk, ((o - side * HALF) if gapped else target), "target"
    open_ = False
    if exit_k is None:
        if exit_plan is not None and k_end < n:         # the paper close (or the horizon), at the market
            exit_k = k_end
            o = float(m.o[k_end])
            exit_px = o - side * (HALF + o * SLIP_MARKET)
            reason = "max_hold" if horizon else str(t.reason)
        else:                                           # still open: marked at the last minute's close
            exit_k, exit_px, reason, open_ = last, float(m.c[last]), "time", True
    gross = side * (exit_px - px_in)
    fees = FEE * px_in + (0.0 if open_ else FEE * exit_px)
    fnd = funding_paid(m, fund, side, float(m.t[k]), float(m.t[exit_k]))
    net = gross - fees + fnd
    unit = abs(px_in - stop)
    day = str(m.date[m.day[k]]) if hasattr(m, "date") and hasattr(m, "day") else t.date
    return replace(t, side=int(side), date=day, entry_k=int(k), exit_k=int(exit_k), entry=float(px_in), stop=float(stop),
                   target=float(target) if target is not None else math.nan, exit=float(exit_px), reason=reason,
                   risk=float(unit), r_gross=float(gross / unit), r_net=float(net / unit),
                   cost_r=float((gross - net) / unit), rows_held=int(exit_k - k + 1)), None


# ── one version over the original's trades ────────────────────────────────────────────────────────────────────────

def run(v: Version, trades: list, m, fund, since_t: int | None = None) -> tuple[list, dict]:
    """(the version's trades, the latest original trade's fate) from the original book's paper trades of this replay.
    Only trades entered at or after since_t are the version's (it starts flat); earlier ones only feed F14's history."""
    last = len(m.t) - 1
    if not trades:
        return [], {}
    t_in = np.array([float(m.t[x.entry_k]) for x in trades])
    open_ = [x.reason == "time" and int(x.exit_k) == last for x in trades]
    sel = np.ones(len(trades), bool) if since_t is None else t_in >= since_t
    if not sel.any():
        return [], {}
    idx = np.flatnonzero(sel)
    side = np.array([x.side for x in trades])[idx]
    F = features(m, t_in[idx].astype(np.int64), fund)
    l2 = None
    if "F14|after2" in v.filters:
        hist = [(None if open_[i] else float(m.t[trades[i].exit_k]), trades[i].r_net) for i in range(len(trades))]
        l2 = loss2(hist, t_in[idx])
    keep, why = keep_mask(v, side, F, l2)
    rev = bool(v.spec.get("reverse"))
    out = []
    note = {}
    for i, k in zip(idx, keep):
        if not k:
            continue
        c, no = copy_trade(v, trades[i], m, fund, open_[i])
        if c is None:
            note[i] = no
            continue
        out.append(replace(c, variant=v.vid, setup=f"{trades[i].setup} reversed" if rev else trades[i].setup))
    j = int(np.argmax(t_in[idx]))                       # the latest original trade: taken or not, and why
    jj = int(idx[j])
    day = (np.asarray(t_in[idx], np.int64) // 86400)
    today = int(m.t[last]) // 86400
    taken = bool(keep[j]) and jj not in note
    fate = {"last_t": int(t_in[idx][j]), "taken": taken,
            "why": None if taken else (LABEL.get(why[j], why[j]) if not keep[j] else note.get(jj)),
            "orig_side": int(side[j]), "today": bool(day[j] == today), "n_today": int((day == today).sum())}
    return out, fate


# ── an original re-set every quarter (lb15.main_special) ─────────────────────────────────────────────────────────────

def quarter(t: float) -> tuple[int, int]:
    """The UTC calendar quarter holding t: its first second, and the next quarter's."""
    d = datetime.fromtimestamp(int(t), timezone.utc)
    mo = (d.month - 1) // 3 * 3 + 1
    a = datetime(d.year, mo, 1, tzinfo=timezone.utc)
    b = datetime(d.year + mo // 10, (mo + 3) % 12, 1, tzinfo=timezone.utc)
    return int(a.timestamp()), int(b.timestamp())


def run_reset(v: Version, market, book_run, to_docs, fund, since_t: int, state: dict | None, final_day: str):
    """(the version's ledger documents, the latest original trade's fate, where the next pass can begin or None) for a book
    whose original is re-set every quarter (the module's notes). `market(day)`: the minutes from that UTC day; `book_run(m,
    box, s)`: the original's trades on m, flat at s; `to_docs(trades, m)`: ledger documents. `state`: the run to begin with
    ({"q0": its quarter, "s": its first flat minute}); none: RESET_FROM. A run is done with a day after the next one starts:
    its trades are sealed by then, and later passes leave it out."""
    s = int((state or {}).get("s") or RESET_FROM[v.book])
    q0 = int((state or {}).get("q0") or quarter(s)[0])
    final_t = int(datetime.combine(date.fromisoformat(final_day), datetime.min.time(), timezone.utc).timestamp()) + 86400
    docs, fate, nxt = [], {}, None
    while True:
        q1 = quarter(q0)[1]
        if s < q1:                          # else the old run's last trade outlived this whole quarter
            m = market(datetime.fromtimestamp(q0, timezone.utc).date() - timedelta(days=RESET_WARM_DAYS))
            last = len(m.t) - 1
            if s > int(m.t[last]):          # its first minute is not here yet
                break
            box = float(max(1.0, round(float(m.c[_row_at(m, s)]) * 0.01)))
            src = [x for x in book_run(m, box, s) if int(m.t[x.entry_k]) < q1]
            tr, f = run(v, src, m, fund, since_t=max(int(since_t), s))
            docs += to_docs(tr, m)
            fate = f or fate
            if int(m.t[last]) < q1 or any(x.reason == "time" and int(x.exit_k) == last for x in src):
                break                       # the quarter, or its last trade, still runs
            s = max([q1] + [int(m.t[x.exit_k]) + 60 for x in src])
        q0 = q1
        if s + 86400 <= final_t:
            nxt = {"q0": q0, "s": s}
    return docs, fate, nxt


# ── Delta's funding rate (FUNDING:BTCUSD hourly candles; the hour's open is the rate in force from that hour) ──────────

DELTA_API = "https://api.india.delta.exchange"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
FUND_BACK_MAX_H = 24 * 30               # after a long outage, at most 30 days are fetched back (one call holds 2,000 hours)


def funding_path(data_dir: Path) -> Path:
    return data_dir / "funding" / "FUNDING_BTCUSD.json"


def read_funding(data_dir: Path) -> tuple[np.ndarray, np.ndarray]:
    p = funding_path(data_dir)
    if not p.exists():
        return np.empty(0, np.int64), np.empty(0)
    d = json.loads(p.read_text())
    return np.asarray(d.get("t") or [], np.int64), np.asarray(d.get("o") or [], float)


def update_funding(data_dir: Path, now_ts: int | None = None, back_h: int = 48) -> dict:
    """Merge Delta's FUNDING:BTCUSD hourly candles into the store: the last `back_h` hours, or from the last stored hour
    after an outage (at most FUND_BACK_MAX_H back; the first time, 7 days). Stored hours never change; Delta's API leaves
    some hours out, and a missing hour reads as the hour before it."""
    now_ts = int(now_ts or time.time())
    t, o = read_funding(data_dir)
    have = dict(zip(t.tolist(), o.tolist()))
    hour = now_ts // HOUR * HOUR
    start = hour - back_h * HOUR
    start = min(start, int(t.max()) - HOUR) if len(t) else hour - 7 * 24 * HOUR
    start = max(start, hour - FUND_BACK_MAX_H * HOUR)
    url = f"{DELTA_API}/v2/history/candles?" + urllib.parse.urlencode({"resolution": "1h", "symbol": "FUNDING:BTCUSD",
                                                                         "start": start, "end": now_ts})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        rows = json.load(r).get("result") or []
    new = 0
    for x in rows:
        h = int(x["time"])
        if h % HOUR or x.get("open") is None or h in have:
            continue
        have[h] = float(x["open"])
        new += 1
    if new:
        ks = sorted(have)
        p = funding_path(data_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"t": ks, "o": [have[k] for k in ks]}))
        tmp.replace(p)
    return {"new": new, "hours": len(have), "last": max(have) if have else None}
