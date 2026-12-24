"""SF0451 versions: the gold CCI Breakout's best versions, paper traded forward on Delta's XAUTUSD (22 Dec 2026).

The owner's ask (22 Dec 2026), on the table of SF0451's best twenty versions: "yes, run R274, R428, and add the positive
strategies from this table to the Premium paper desk": the thirteen whose every column was positive (1 Jun - 18 Dec 2026 on
Delta's own price, the same months on spot gold, 2009-2020 and 2021 - May 2026 on spot gold). R-versions: 500 of 5.7 million
changes around SF0451 (backend/research/delta_bt/gold451.py), chosen on 2009 - May 2026; N281: one of 500 before them
(gold20.py). On 24 Dec 2026 the owner added the other eight of that best twenty (catalog.CCI2_STRATEGIES: positive on Delta's
price, down on spot gold in the same months), with a start of their own. Nothing here passed a luck test: these are forward
paper books, never approved for real money.

SF0451 is the Gold Desk's Strategy Factory "CCI Breakout, 45m". A version is its own paper run of that rule - the Factory's
decision code with this version's CCI length, level and volume rule, traded the way the Gold Desk's tab trades it - kept only
when the version's entry filters pass, with its exit change, and priced as the backtest priced it: as the real-money engine's
copy of the paper trade (premium_live.py as deployed on 9 Dec 2026; the backtest's live_copy.py with its calibrated costs).

  the signal (strategy_factory cci_breakout, volume confirmation, build_levels; sf_layer1.replay's "tab" habits)
    bars       45 minutes from UTC midnight, from every Delta XAUTUSD minute: the desk trades weekends too
    entry      the CCI of the bar just closed crosses above +level (buy) or below -level (sell), the bar's volume at least
               `volume` times the mean of the 20 bars before it (0: no volume rule); taken at the open of the minute that
               starts 60 s after the bar's close, plus / minus half Delta's spread. One position at a time
    levels     stop: the lowest low (highest high) of the last 16 bars, from the bar's close, between 0.35 and 6 ATR(14);
               target 2.5 times that distance
    exit       judged on each later closed bar, 60 s after its close: the stop first, then the target; after 64 bars, out
  filters (versions.masks / versions2.masks2, gold451.fmask; the last closed hour before the entry, nothing after it)
    atr_x      1h ATR14 above atr_x times its own median of the last 720 hours (0: any)
    rsi        1h RSI14 (Wilder) inside the band
    extra      first1 / first3: only the first / first three of this rule's paper trades of the UTC day; skip_mon, skip_thu,
               skip_sun: no entries on that UTC weekday; rsi_side: RSI14 on the trade's side of 50; breakout: buys in the top
               third of the last 24 hours' range, sells in the bottom third
  exit changes (versions2.apply2, from the paper entry price)
    stop_x     the copy's stop that many times as far; the trade still closes when the paper trade is stopped out (as in the
               backtest), so a wider stop only gives it room until that 45-minute bar has closed
    target_r   the copy's target at that many times the paper stop's distance
               With either, a paper trade that hits ITS target leaves the copy running to its own stop or target, or to
               4 days after the entry (HORIZON_S, the book's 90th-percentile holding time)
  the copy (live_copy.copy_trade and sim.walk, XAUTUSD; gold56.Fast)
    sight      it sees the paper entry and the paper exit 21 s after them (the desk's measured median for Factory books)
    wait       it enters at the first minute's open, from the minute of sight, where the price is inside the trade's stop and
               target by max(5 ticks, 10% of the stop distance)
    stop       pulled in to 7% of the price; Delta's stop-limit, its limit 20% of the stop distance past the trigger; a minute
               opening past the limit, and 9 in 22 of the minutes that jump it, end as the app's market close
    target     closed by the app at the market once the bid (ask) reaches it
    costs      half Delta's spread ($0.02), slippage 0.13 bp in and 0.61 bp on stops, the taker fee 0.009% + 18% GST each
               side, and funding at every 4-hour exchange
Sizing (catalog.ACCOUNT_MONEY): Rs 10 lakh, every result reinvested, the whole money in each trade at 1x, as backtested.

The replay starts flat at REPLAY_FROM_T, a moment the backtest's own run of all seven signals was flat, so the paper accounts
carry on the backtest: from their start they take the trades the backtest would have taken.
"""

from __future__ import annotations

import json
import logging
import math
import time
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import catalog as _CAT

log = logging.getLogger("premium.cci_versions")

MARKET = "XAUTUSD"
HOUR = 3600
BAR_S = 2700
WINDOW = 400                    # the tab reads the last 400 closed 45-minute bars
SEEN_S = 60                     # the tab acts this long after a bar's close
MAX_HOLD_BARS = 64
STOP_LOOKBACK, TARGET_R = 16, 2.5
MIN_STOP_ATR, MAX_STOP_ATR = 0.35, 6.0
VOL_BARS = 20
HORIZON_S = 345600.0            # out/gold56: SF0451's 90th-percentile holding time

# the copy (delta_bt/live_copy.py, sim.py; delays from out/live_copy/delays.json, costs from out/spread/calibration.json)
LAG_S = 21.0
GUARD_STOP_FRAC, MAX_STOP_FRAC, STOP_LIMIT_FRAC = 0.03, 0.07, 0.20
PAD_TICKS, PAD_FRAC = 5, 0.10
TICK, HALF = 0.01, 0.02
SLIP_MARKET, SLIP_STOP = 1.2972752373754853e-05, 6.09336515211768e-05
FEE = 0.00009 * 1.18            # as Delta charged the real fills, with GST, each side
GAP_P = 9 / 22
FUND_STEP_S, FUND_RATE = 14400, 0.005            # every 4 hours; percent, what Delta charged in every month so far
MAX_HOLD_S = 120 * 86400

SINCE_YM = "2026-10"                                                     # minutes from here on warm the hour bars up
REPLAY_FROM_T = int(datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc).timestamp())


@dataclass(frozen=True)
class Version:
    id: str                     # the desk account
    vid: str                    # the research's version id
    signal: tuple               # (CCI length, level, volume multiple or 0)
    stop_x: float               # 0: the paper stop
    target_r: float             # 0: the paper target
    atr_x: float                # 0: any
    rsi: tuple                  # (low, high); (0, 100): any
    extra: str                  # "" or one of the filters above
    rank: int


VERSIONS = tuple(Version(*r[:9]) for r in _CAT.CCI_STRATEGIES)
BY_ID = {v.id: v for v in VERSIONS}
WHY = {"atr": "gold was not moving enough (1-hour ATR 14 against its 30-day median)", "rsi": "the 1-hour RSI 14 was outside its band",
       "first1": "not the first signal of the UTC day", "first3": "not one of the first 3 signals of the UTC day",
       "skip_mon": "no Monday entries (UTC)", "skip_thu": "no Thursday entries (UTC)", "skip_sun": "no Sunday entries (UTC)",
       "rsi_side": "the 1-hour RSI 14 was not on the trade's side of 50",
       "breakout": "price was not in the right third of the last 24 hours' range"}


# -- the market: every Delta XAUTUSD minute this desk has stored ------------------------------------------------------------

def market(read_cols, store: str):
    """Every stored minute from SINCE_YM, weekends included, with its 45-minute bars. `read_cols`: feeds._read_cols."""
    t, o, h, l, c, v = read_cols(store, SINCE_YM, ("t", "o", "h", "l", "c", "v"))
    if not len(t):
        return None
    t = np.asarray(t, np.int64)
    m = SimpleNamespace(t=t, o=np.asarray(o, float), h=np.asarray(h, float), l=np.asarray(l, float), c=np.asarray(c, float),
                        v=np.asarray(v, float))
    start = t // 86400 * 86400 + (t % 86400) // BAR_S * BAR_S
    i0 = np.flatnonzero(np.r_[True, start[1:] != start[:-1]])
    i1 = np.r_[i0[1:], len(t)]
    m.b_end = start[i0] + BAR_S
    m.b_o, m.b_c = m.o[i0], m.c[i1 - 1]
    m.b_h, m.b_l = np.maximum.reduceat(m.h, i0), np.minimum.reduceat(m.l, i0)
    m.b_v = np.add.reduceat(m.v, i0)
    return m


def _row(m, ts: float) -> int:
    return int(np.searchsorted(m.t, ts, side="left"))


# -- the paper trades of one signal ---------------------------------------------------------------------------------------------

def _cci(m, period: int) -> np.ndarray:
    """strategy_service.indicators.cci of every bar (0 until there are `period` bars)."""
    tp = (m.b_h + m.b_l + m.b_c) / 3
    out = np.zeros(len(tp))
    if len(tp) >= period:
        w = np.lib.stride_tricks.sliding_window_view(tp, period)
        mean = w.sum(axis=1) / period
        mad = np.abs(w - mean[:, None]).sum(axis=1) / period
        with np.errstate(invalid="ignore", divide="ignore"):
            out[period - 1:] = np.where(mad > 0, (w[:, -1] - mean) / (0.015 * mad), 0.0)
    return out


def _atr(m, i: int) -> float:
    """strategy_service.indicators.atr(bars, 14) of the window that ends with bar i (Wilder, seeded inside the window)."""
    a = i - WINDOW + 1
    h, l, pc = m.b_h[a + 1:i + 1], m.b_l[a + 1:i + 1], m.b_c[a:i]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    x = float(tr[:14].sum()) / 14
    for q in tr[14:].tolist():
        x = (x * 13 + q) / 14
    return x


def _levels(side: int, entry: float, atr: float, structural: float) -> tuple[float, float] | None:
    """strategy_factory.primitives.build_levels: (stop, target), or None when the geometry is degenerate."""
    if entry <= 0 or atr <= 0:
        return None
    dist = (entry - structural) if side > 0 else (structural - entry)
    if dist <= 0:
        return None
    dist = min(max(dist, MIN_STOP_ATR * atr), MAX_STOP_ATR * atr)
    stop, target = entry - side * dist, entry + side * TARGET_R * dist
    if stop <= 0 or target <= 0 or not side * stop < side * entry < side * target:
        return None
    return stop, target


def paper_trades(signal: tuple, m, start_t: int = REPLAY_FROM_T) -> list[dict]:
    """The rule's own paper trades (sf_layer1.replay, "tab"), flat at start_t: one position at a time, managed and then scanned
    on every bar that has closed. A trade still open has exit_t None."""
    period, level, mult = signal
    n_bars, n = len(m.b_end), len(m.t)
    end_t = int(m.t[-1]) + 60
    cci = _cci(m, period)
    prev = np.r_[0.0, cci[:-1]]
    buy, sell = (prev <= level) & (cci > level), (prev >= -level) & (cci < -level)
    if mult:
        cs = np.r_[0.0, np.cumsum(m.b_v)]
        k = np.arange(n_bars)
        avg = np.where(k >= VOL_BARS, (cs[k] - cs[np.maximum(k - VOL_BARS, 0)]) / VOL_BARS, 0.0)
        ok = (avg > 0) & (m.b_v >= avg * mult)
        buy, sell = buy & ok, sell & ok
    out: list[dict] = []
    p = None
    for i in range(int(np.searchsorted(m.b_end, start_t, side="left")), n_bars):
        close_t = int(m.b_end[i])
        if close_t > end_t:                                    # the last bar still forms
            break
        seen = close_t + SEEN_S
        if p is not None:
            p["held"] += 1
            s = p["side"]
            if (m.b_l[i] <= p["_stop"]) if s > 0 else (m.b_h[i] >= p["_stop"]):
                p.update(reason="stoploss", exit_t=seen)
            elif (m.b_h[i] >= p["_target"]) if s > 0 else (m.b_l[i] <= p["_target"]):
                p.update(reason="target", exit_t=seen)
            elif p["held"] >= MAX_HOLD_BARS:
                r = _row(m, seen)
                if r < n:
                    p.update(reason="max_hold", exit_t=int(m.t[r]))
            if p["exit_t"] is not None:
                out.append(p)
                p = None
        if p is not None or i + 1 < WINDOW or not (buy[i] or sell[i]):
            continue
        r = _row(m, seen)
        if r >= n:                                             # its entry minute is not here yet: the next pass takes it
            continue
        side = 1 if buy[i] else -1
        ref = float(m.b_c[i])
        lo = max(0, i - STOP_LOOKBACK + 1)
        lv = _levels(side, ref, _atr(m, i), float(m.b_l[lo:i + 1].min()) if side > 0 else float(m.b_h[lo:i + 1].max()))
        if lv is None:
            continue
        p = {"side": side, "entry_t": int(m.t[r]), "entry": round(float(m.o[r]) + side * HALF, 4), "_stop": lv[0], "_target": lv[1],
             "stop": round(lv[0], 4), "target": round(lv[1], 4), "exit_t": None, "reason": "open", "held": 0,
             "pid": f"SF0451|{MARKET}|{close_t - BAR_S}|{side}"}
    if p is not None:
        out.append(p)
    seen_day: dict = {}
    for q in out:                                              # its place among this rule's paper trades of the UTC day
        d = q["entry_t"] // 86400
        q["nday"] = seen_day.get(d, 0)
        seen_day[d] = q["nday"] + 1
    return out


# -- the entry filters ------------------------------------------------------------------------------------------------------------

def features(m, t: np.ndarray) -> dict:
    """Per entry time: the last CLOSED hour's ATR14 against its 720-hour median, RSI14, and where its close sits in the last
    24 hourly bars' range (versions.market_features, versions2.features2)."""
    k = m.t // HOUR * HOUR
    g = pd.DataFrame({"k": k, "h": m.h, "l": m.l, "c": m.c}).groupby("k", sort=True)
    hi, lo, cl = g["h"].max(), g["l"].min(), g["c"].last()
    tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    med = atr.rolling(720, min_periods=240).median()
    d = cl.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    with np.errstate(invalid="ignore", divide="ignore"):
        rsi = 100 - 100 / (1 + up / dn)
    rsi.iloc[:14] = np.nan
    h24, l24 = hi.rolling(24, min_periods=24).max(), lo.rolling(24, min_periods=24).min()
    i = np.searchsorted(cl.index.to_numpy(np.int64), np.asarray(t, np.int64) - HOUR, side="right") - 1
    at = lambda s: np.where(i >= 0, s.to_numpy(float)[np.maximum(i, 0)], np.nan)          # noqa: E731
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"atr_x": at(atr) / at(med), "rsi": at(rsi), "pos": (at(cl) - at(l24)) / (at(h24) - at(l24)),
                "wd": ((np.asarray(t, np.int64) // 86400) + 3) % 7}                        # 0 = Monday


def refused(v: Version, p: dict, f: dict, i: int) -> str | None:
    """The first filter that refuses this paper trade, or None (a value that is missing refuses, as in the backtest)."""
    s, rsi = p["side"], f["rsi"][i]
    if v.atr_x and not f["atr_x"][i] > v.atr_x:
        return "atr"
    if v.rsi != (0, 100) and not v.rsi[0] <= rsi <= v.rsi[1]:
        return "rsi"
    ok = {"": True, "first1": p["nday"] < 1, "first3": p["nday"] < 3, "skip_mon": f["wd"][i] != 0, "skip_thu": f["wd"][i] != 3,
          "skip_sun": f["wd"][i] != 6, "rsi_side": rsi > 50 if s > 0 else rsi < 50,
          "breakout": f["pos"][i] >= 2 / 3 if s > 0 else f["pos"][i] <= 1 / 3}[v.extra]
    return None if ok else v.extra


# -- the copy, minute by minute (gold56.Fast._one = live_copy.copy_trade) -----------------------------------------------------------

def _first(mask: np.ndarray) -> int:
    if not len(mask):
        return -1
    i = int(np.argmax(mask))
    return i if mask[i] else -1


def _unit(key: str) -> float:
    """sim._unit: a fixed number in [0, 1) for a key."""
    return (zlib.crc32(key.encode()) & 0xFFFFFFFF) / 2 ** 32


def _legs(s: int, px: float, stop_p: float, entry: float, target: float | None) -> tuple[float, bool]:
    """live_copy.legs_for: (the stop used, whether the price is inside the wait rule)."""
    guard = not stop_p > 0
    stop = px * (1 - s * GUARD_STOP_FRAC) if guard else stop_p
    if not guard and s * (px - stop_p) > MAX_STOP_FRAC * px:
        stop = px * (1 - s * MAX_STOP_FRAC)
    lo, hi = (stop, target if target else math.inf) if s > 0 else (target if target else 0.0, stop)
    pad = max(PAD_TICKS * TICK, PAD_FRAC * abs((px if guard else entry) - stop))
    return stop, lo + pad < px < hi - pad


def funding_paid(m, fund: tuple, side: int, t_in: int, t_out: int) -> float:
    """Dollars an ounce received (+) or paid (-) at every 4-hour exchange after t_in and up to t_out: the rate in force (the
    latest stored hour, FUND_RATE when none is stored) on the traded open of that minute."""
    times = np.arange((int(t_in) // FUND_STEP_S + 1) * FUND_STEP_S, int(t_out) + 1, FUND_STEP_S, dtype=np.int64)
    if not len(times):
        return 0.0
    rate = np.full(len(times), FUND_RATE)
    if fund is not None and len(fund[0]):
        j = np.searchsorted(fund[0], times, side="right") - 1
        ok = (j >= 0) & (times - np.asarray(fund[0], np.int64)[np.maximum(j, 0)] < FUND_STEP_S)
        rate = np.where(ok, np.asarray(fund[1], float)[np.maximum(j, 0)], rate)
    px = m.o[np.clip(np.searchsorted(m.t, times), 0, len(m.t) - 1)]
    return float((-side * px * rate / 100.0).sum())


def copy_trade(v: Version, p: dict, m, fund: tuple):
    """(the copy of one paper trade as a dict, None) or (None, why it is not copied)."""
    n, s, e = len(m.t), p["side"], p["entry"]
    dist = abs(e - p["stop"])
    stop_p = e - s * v.stop_x * dist if v.stop_x else p["stop"]
    target = e + s * v.target_r * dist if v.target_r else p["target"]
    x_t, horizon = p["exit_t"], False
    if x_t is not None and p["reason"] == "target" and (v.stop_x or v.target_r):
        x_t, horizon = p["entry_t"] + HORIZON_S, True
    see = p["entry_t"] + LAG_S
    gone = None if x_t is None else max(see, x_t + LAG_S)
    k0 = _row(m, see // 60 * 60)
    if k0 >= n:
        return None, "not seen by the copy yet"
    k1 = n if gone is None else max(_row(m, gone // 60 * 60), k0 + 1)
    for k in range(k0, min(k1, n)):
        px = float(m.o[k]) + s * HALF
        stop, inside = _legs(s, px, stop_p, e, target)
        if inside:
            break
    else:
        return None, ("waiting for the price to come back inside its stop and target" if k1 >= n
                      else "closed on paper before the price came back inside its stop and target")
    o = float(m.o[k])
    px_in = o + s * (HALF + o * SLIP_MARKET)
    t_in = int(m.t[k])
    end = min(n, _row(m, t_in + MAX_HOLD_S))
    if gone is not None:
        end = min(end, _row(m, max(gone // 60 * 60, t_in + 60)))
    a = k + 1
    hs = _first(m.l[a:end] <= stop) if s > 0 else _first(m.h[a:end] >= stop)
    ht = _first(m.h[a:end] >= target + 2 * HALF) if s > 0 else _first(m.l[a:end] <= target - 2 * HALF)
    done = True
    if hs >= 0 and not 0 <= ht < hs:                           # a minute reaching both: the stop
        kk, reason = a + hs, "stop"
        o = float(m.o[kk])
        lim = stop - s * max(abs(px_in - stop) * STOP_LIMIT_FRAC, 2 * TICK)
        if (o < lim) if s > 0 else (o > lim):
            x = o - s * (HALF + o * SLIP_STOP)
        elif ((m.l[kk] < lim) if s > 0 else (m.h[kk] > lim)) and _unit(f"{p['pid']}|{int(m.t[kk])}") < GAP_P:
            x = lim
        else:
            base = min(o, stop) if s > 0 else max(o, stop)
            x = base - s * (HALF + base * SLIP_STOP)
            x = max(x, lim) if s > 0 else min(x, lim)
    elif ht >= 0:
        kk, reason = a + ht, "target"
        o = float(m.o[kk])
        x = o - s * HALF if ((o >= target) if s > 0 else (o <= target)) else target - s * target * SLIP_STOP
    elif gone is not None and end < n:
        kk, reason = end, "max_hold" if horizon or p["reason"] == "max_hold" else "signal exit" if p["reason"] == "target" else "stop"
        o = float(m.o[kk])
        x = o - s * (HALF + o * SLIP_MARKET)
    else:
        kk, x, reason, done = n - 1, float(m.c[n - 1]), "open", False
    t_out = int(m.t[kk])
    gross = s * (x - px_in)
    fees = FEE * px_in + (FEE * x if done else 0.0)
    net = gross - fees + funding_paid(m, fund, s, t_in, t_out)
    return {"side": s, "entry_t": t_in, "entry": px_in, "stop": stop, "target": target, "exit_t": t_out if done else None,
            "mark_t": t_out, "exit": x, "reason": reason, "unit": abs(px_in - stop), "gross": gross, "net": net, "open": not done,
            "paper_t": p["entry_t"]}, None


# -- one version over its signal's paper trades --------------------------------------------------------------------------------------

def run(v: Version, papers: list[dict], m, fund: tuple, since_t: int) -> tuple[list[dict], dict]:
    """(the version's trades entered from since_t on, its latest signal's fate for the page)."""
    ps = [p for p in papers if p["entry_t"] >= since_t]
    if not ps:
        return [], {}
    f = features(m, np.array([p["entry_t"] for p in ps]))
    out, why = [], {}
    for i, p in enumerate(ps):
        no = refused(v, p, f, i)
        if no is not None:
            why[i] = WHY[no]
            continue
        c, wait = copy_trade(v, p, m, fund)
        if c is None:
            why[i] = wait
            continue
        out.append(c)
    j, today = len(ps) - 1, int(m.t[-1]) // 86400
    day = [p["entry_t"] // 86400 for p in ps]
    return out, {"last_t": ps[j]["entry_t"], "taken": j not in why, "why": why.get(j), "today": day[j] == today,
                 "n_today": sum(d == today for d in day)}


def docs(v: Version, trades: list[dict], m) -> list[dict]:
    """Ledger documents, per ounce (runner.docs_from's fields; days are UTC dates: this book trades every day of the week)."""
    num = lambda x: None if x is None or not math.isfinite(x) else round(float(x), 6)       # noqa: E731
    day = lambda t: datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()         # noqa: E731
    return [{"_id": f"{v.id}|{MARKET}|{MARKET}|{c['entry_t']}|{c['side']}", "acct": v.id, "book": f"{v.id}|{MARKET}", "mkt": MARKET,
             "sym": MARKET, "variant": v.vid, "setup": "CCI breakout" if c["side"] > 0 else "CCI breakdown", "side": int(c["side"]),
             "date": day(c["entry_t"]), "entry_t": int(c["entry_t"]), "exit_t": None if c["open"] else int(c["exit_t"]),
             "exit_date": day(c["mark_t"]), "entry": num(c["entry"]), "stop": num(c["stop"]), "target": num(c["target"]),
             "exit": num(c["exit"]), "reason": c["reason"], "unit": num(c["unit"]), "r_net": num(c["net"] / c["unit"]),
             "r_gross": num(c["gross"] / c["unit"]), "cost_r": num((c["gross"] - c["net"]) / c["unit"]), "open": bool(c["open"]),
             "last": num(m.c[-1]), "rank": None} for c in trades]


# -- Delta's funding rate (FUNDING:XAUTUSD hourly candles; the hour's open is the rate in force from that hour) ---------------------

DELTA_API = "https://api.india.delta.exchange"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def funding_path(data_dir: Path) -> Path:
    return Path(data_dir) / "funding" / "FUNDING_XAUTUSD.json"


def read_funding(data_dir: Path) -> tuple[np.ndarray, np.ndarray]:
    p = funding_path(data_dir)
    if not p.exists():
        return np.empty(0, np.int64), np.empty(0)
    d = json.loads(p.read_text())
    return np.asarray(d.get("t") or [], np.int64), np.asarray(d.get("o") or [], float)


def update_funding(data_dir: Path, now_ts: int | None = None, back_h: int = 48) -> dict:
    """Merge the last `back_h` hours (the first time, and after an outage, up to 30 days); a stored hour never changes. Asked
    once an hour: the rate only changes at an exchange."""
    now_ts = int(now_ts or time.time())
    t, o = read_funding(data_dir)
    hour = now_ts // HOUR * HOUR
    if len(t) and int(t.max()) >= hour:
        return {"new": 0, "hours": len(t), "last": int(t.max())}
    start = max(min(hour - back_h * HOUR, int(t.max()) - HOUR) if len(t) else hour - 30 * 24 * HOUR, hour - 30 * 24 * HOUR)
    url = f"{DELTA_API}/v2/history/candles?" + urllib.parse.urlencode({"resolution": "1h", "symbol": f"FUNDING:{MARKET}", "start": start,
                                                                         "end": now_ts})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        rows = json.load(r).get("result") or []
    have = dict(zip(t.tolist(), o.tolist()))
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
