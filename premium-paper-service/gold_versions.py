"""The gold leaderboard's originals, versions and groups, paper traded forward on Delta's XAUTUSD (24 Dec 2026).

The owner's ask (24 Dec 2026), on the tables of the gold studies: "add these strategies for paper trading in the Premium
Strategies module". catalog.G56_STRATEGIES holds what this desk did not trade yet:
  originals  eight Strategy Factory strategies of the best twenty on Delta since June 2026 (the other twelve of that table already
             have their books here), and since 25 Dec 2026 four on 4-hour bars that both gold desks trade (catalog.G56B_IDS)
  versions   one version a strategy: the best of June - December 2026 (backend/research/delta_bt/gold20.py, N...) and the best of
             2009 - 2026 (gold56.py, O...). PR-12's version O002 has a book of its own and is not here
  groups     twelve groups of three to five originals, the money split equally
None of them passed a luck test: forward paper books, never approved for real money.

  the paper trades   a Factory strategy (SF...): the Factory's own decision code (backend/app/services/strategy_factory, unchanged) on
                     30-minute, 45-minute and 4-hour bars of every Delta XAUTUSD minute, weekends too, traded as the Gold Desk's tab trades it
                     (delta_bt/sf_layer1.replay, "tab"). Any other strategy: the trades its own book on this desk has recorded
  the version        its entry filters (versions.masks, versions2.masks2: the last CLOSED hour or day before the entry) and its exit
                     change (versions2.apply2)
  the copy           each kept trade priced as the backtest priced it: the real-money engine's copy of it (live_copy.copy_trade as
                     gold56.Fast._one: the desks' median delays, wait rule, stop limit, Delta's fee, spread, slippage, funding)
  the money          Rs 10 lakh at 1x, every result reinvested (catalog.ACCOUNT_MONEY). A group puts an equal share of its account
                     in each member's trade; the backtest re-split the money once a month

A Factory signal is worked out once, on the pass that first sees its bar closed, and kept (signals.json): a later pass never
changes it. Each Factory replay starts flat at REPLAY_FROM, a moment the backtest's own run of it was flat.
"""

from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

import catalog as _CAT
import cci_versions as CV

MARKET = "XAUTUSD"
HOUR, DAY = 3600, 86400
FILE_V = 1

TF_S = {"5m": 300, "15m": 900, "30m": 1800, "45m": 2700, "1h": 3600, "4h": 14400, "1d": 86400}
WINDOW = {"5m": 600, "15m": 600, "30m": 600, "45m": 400, "1h": 600, "4h": 600}     # closed bars the tab reads
HTF_LIMIT = 400
MAX_HOLD_BARS = {"5m": 96, "15m": 80, "30m": 64, "45m": 64, "1h": 60, "4h": 45}        # strategy_factory.backtest.DEFAULT_MAX_HOLD
# XAUTUSD's 4-hour bars from 17 April to 1 October 2026 00:00 UTC, of Delta's own minutes (the backtest's store): this module reads the desk's
# minutes from 1 October on (cci_versions.SINCE_YM), and a 4-hour strategy judges its last 600 bars, a hundred days
SEED = Path(__file__).resolve().parent / "gold_4h_seed.npz"
SEEDED = ("4h", "1d")
SEEN_S = 60                                      # the tab acts this long after a bar's close

_u = lambda s: int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())      # noqa: E731
REPLAY_FROM = {"SF0156": _u("2026-12-12T00:00"), "SF0205": _u("2026-12-11T00:00"), "SF0228": _u("2026-12-10T12:00"),
               "SF0324": _u("2026-12-11T00:00"), "SF0355": _u("2026-12-14T12:00"), "SF0419": _u("2026-12-12T00:00"),
               "SF0426": _u("2026-12-11T00:00"), "SF0451": _u("2026-12-11T00:00"), "SF0466": _u("2026-12-11T00:00"),
               "SF0497": _u("2026-12-12T00:00"), "SF0484": _u("2026-12-12T00:00"), "SF0469": _u("2026-12-12T00:00"),
               "SF0023": _u("2026-12-10T00:00"), "SF0310": _u("2026-12-12T00:00"),
               # only gold_top20.py's (25 Dec 2026): a moment the replay of the month before it was flat
               "SF0385": _u("2026-12-24T10:00"), "SF0352": _u("2026-12-24T20:00"), "SF0265": _u("2026-12-25T03:00"),
               "SF0117": _u("2026-12-24T12:00"), "SF0206": _u("2026-12-24T00:00"), "SF0408": _u("2026-12-24T22:00"),
               "SF0384": _u("2026-12-25T03:00"), "SF0309": _u("2026-12-24T00:00")}
TF_OF = {"SF0156": "30m", "SF0205": "45m", "SF0228": "30m", "SF0324": "45m", "SF0355": "45m", "SF0419": "45m", "SF0426": "30m",
         "SF0451": "45m", "SF0466": "30m", "SF0497": "30m", "SF0484": "4h", "SF0469": "4h", "SF0023": "4h", "SF0310": "4h",
         "SF0385": "15m", "SF0352": "5m", "SF0265": "5m", "SF0117": "45m", "SF0206": "1h", "SF0408": "5m", "SF0384": "5m", "SF0309": "1h"}

# (entry delay, exit delay, a paper trade shorter than this is not copied), seconds: live_copy.delays, the median
LAG = {"SF": (21.0, 21.0, 0.0), "premium": (147.0, 229.7, 30.0)}
# how long a trade freed from its paper exit may run: the 90th percentile of the original's holding time (gold56 horizons.json)
HORIZON = {"DT-01": 513288.0, "YI-08": 44700.0, "YI-20": 42900.0, "RU-02": 38592.0, "PL-06": 604800.0, "SF0156": 68400.0,
           "SF0205": 108000.0, "SF0228": 100800.0, "SF0466": 90000.0}
FREE = ("stop", "target", "tp_close")            # paper exits a changed stop or target frees the copy from (versions.FREE)

EXITS = {"F16|x0.75": {"stop_x": 0.75}, "F16|x1.5": {"stop_x": 1.5}, "F16|x2": {"stop_x": 2.0}, "F17|1R": {"target_r": 1.0},
         "F17|2R": {"target_r": 2.0}, "F17|none": {"target_r": "none"}, "F18|24h": {"cap_s": 86400}, "N15|48h": {"cap_s": 172800},
         "F19|rev": {"reverse": True}}
WHY = {"F01|short": "this version only sells", "F02|s00_08": "outside 00:00-08:00 UTC", "F02|s13_21": "outside 13:00-21:00 UTC",
       "F02|s16_24": "outside 16:00-24:00 UTC", "F04|skip_mon": "no Monday entries (UTC)", "F04|skip_tue": "no Tuesday entries (UTC)",
       "F04|skip_wed": "no Wednesday entries (UTC)", "F04|skip_thu": "no Thursday entries (UTC)",
       "F04|skip_sun": "no Sunday entries (UTC)", "F07|with": "against the daily trend (20-day average)",
       "F08|high": "gold was not moving more than usual (1-hour ATR 14 against its 30-day median)",
       "F09|near": "price was more than 1 ATR from the 1-hour EMA 20", "F12|min3": "its stop was less than 0.16% away",
       "F13|first1": "not the first signal of the UTC day", "F13|first3": "not one of the first 3 signals of the UTC day",
       "N04|rsi_side": "the 1-hour RSI 14 was not on the trade's side of 50", "N05|rsi_mid": "the 1-hour RSI 14 was outside 30-70",
       "N06|mom_with": "the last 24 hours' move was the other way", "N07|mom_against": "the last 24 hours' move was the same way",
       "N13|range_mid": "price was not in the middle third of the last 24 hours' range",
       "N14|far2": "price was not more than 2 ATR from the 1-hour EMA 20"}


@dataclass(frozen=True)
class Book:
    id: str
    members: tuple              # the original strategies whose paper trades it copies (one; a group: three to five)
    vid: str
    exits: dict
    filters: tuple


def _book(r) -> Book:
    ex, fl = {}, []
    for s in filter(None, r[3].split("+")):
        if s in EXITS:
            ex.update(EXITS[s])
        elif s in WHY:
            fl.append(s)
        else:
            raise ValueError(f"{r[0]}: unknown setting {s}")
    return Book(r[0], tuple(r[1]), r[2], ex, tuple(fl))


BOOKS = tuple(_book(r) for r in _CAT.G56_STRATEGIES)
BY_ID = {b.id: b for b in BOOKS}
MEMBERS = tuple(dict.fromkeys(m for b in BOOKS for m in b.members))
is_sf = lambda sid: sid.startswith("SF")                                            # noqa: E731


# -- the Factory's signals ---------------------------------------------------------------------------------------------------------

class Bar:
    __slots__ = ("ts", "open", "high", "low", "close", "volume")

    def __init__(self, ts, o, h, l, c, v):
        self.ts, self.open, self.high, self.low, self.close, self.volume = ts, o, h, l, c, v


_F = None


def factory():
    """The app's own Strategy Factory modules (no database, no broker), imported when a new bar needs them."""
    global _F
    if _F is None:
        root = Path(os.getenv("PREMIUM_REPO_ROOT") or Path(__file__).resolve().parents[1])
        for p in (root / "backend", root / "strategy-service", root / "shared"):
            if str(p) not in sys.path:
                sys.path.append(str(p))
        from app.services.strategy_factory.catalog import FACTORY_CATALOG
        from app.services.strategy_factory.primitives import classify_regime
        from app.services.strategy_factory.signals import evaluate
        cat = {s.strategy_id: s for s in FACTORY_CATALOG if s.strategy_id in TF_OF}
        wrong = [s for s, tf in TF_OF.items() if s not in cat or cat[s].timeframe != tf]
        if wrong:
            raise RuntimeError(f"the Factory catalogue is not the backtest's: {wrong}")
        _F = (cat, classify_regime, evaluate)
    return _F


def bars(m, tf: str) -> dict:
    """Buckets anchored to UTC midnight, from every minute; 4-hour and daily ones begin with the seed's."""
    if tf in SEEDED:
        return _seeded(m, tf)
    return _buckets(m, tf)


def _seeded(m, tf: str) -> dict:
    try:
        with np.load(SEED) as z:
            old = {k: z[k] for k in ("ts", "o", "h", "l", "c", "v")}
    except Exception:  # noqa: BLE001 - without it the 4-hour strategies wait for bars of their own; every other book goes on
        return _buckets(m, tf)
    cut = int(old["ts"][-1]) + TF_S["4h"]                          # a midnight, UTC
    a = int(np.searchsorted(m.t, cut))
    if int(m.t[0]) > cut + 60 * 60:                               # minutes are missing in between: no bars out of thin air
        return _buckets(m, tf)
    day = old["ts"] // TF_S[tf] * TF_S[tf]
    i0 = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    i1 = np.r_[i0[1:], len(day)]
    old = {"ts": day[i0], "o": old["o"][i0], "h": np.maximum.reduceat(old["h"], i0), "l": np.minimum.reduceat(old["l"], i0), "c": old["c"][i1 - 1],
           "v": np.add.reduceat(old["v"], i0)}
    old["end"] = old["ts"] + TF_S[tf]
    if a >= len(m.t):
        return old
    new = _buckets(SimpleNamespace(**{k: getattr(m, k)[a:] for k in "tohlcv"}), tf)
    return {k: np.r_[old[k], new[k]] for k in new}


def _buckets(m, tf: str) -> dict:
    sec = TF_S[tf]
    start = m.t // DAY * DAY + (m.t % DAY) // sec * sec
    i0 = np.flatnonzero(np.r_[True, start[1:] != start[:-1]])
    i1 = np.r_[i0[1:], len(m.t)]
    return {"ts": start[i0], "end": start[i0] + sec, "o": m.o[i0], "h": np.maximum.reduceat(m.h, i0),
            "l": np.minimum.reduceat(m.l, i0), "c": m.c[i1 - 1], "v": np.add.reduceat(m.v, i0)}


def _objs(b: dict, a: int, z: int) -> list:
    return [Bar(datetime.fromtimestamp(int(b["ts"][i]), timezone.utc), float(b["o"][i]), float(b["h"][i]), float(b["l"][i]),
                float(b["c"][i]), float(b["v"][i])) for i in range(max(a, 0), z)]


def signals(m, B: dict, path: Path | None, from_t: dict = REPLAY_FROM, sids: tuple | None = None) -> dict:
    """{sid: {bar close: (side, stop, target)}} of every bar closed since the replay's start whose entry minute is here. What an
    earlier pass worked out is read from `path` and never worked out again; `sids`: others than this module's, in a file of their own."""
    sids = [s for s in TF_OF if s in (MEMBERS if sids is None else sids)]
    kept: dict = {}
    if path is not None and path.exists():
        try:
            d = json.loads(path.read_text())
            kept = d["sids"] if d.get("v") == FILE_V else {}
        except (ValueError, KeyError):
            kept = {}
    fresh = False
    done = {s: int((kept.get(s) or {}).get("done") or 0) for s in sids}
    out = {s: {int(k): tuple(v) for k, v in ((kept.get(s) or {}).get("sig") or {}).items()} for s in sids}
    last_t = int(m.t[-1])
    for tf in dict.fromkeys(TF_OF[s] for s in sids):
        b, W = B[tf], WINDOW[tf]
        mine = [s for s in sids if TF_OF[s] == tf]
        i = int(np.searchsorted(b["end"], min(max(done[s] + 1, from_t[s]) for s in mine), side="left"))
        for i in range(i, len(b["end"])):
            close_t = int(b["end"][i])
            if close_t + SEEN_S > last_t:                     # still forming, or its entry minute is not here yet
                break
            todo = [s for s in mine if close_t > done[s] and close_t >= from_t[s]]
            if not todo:
                continue
            if i + 1 >= W:
                cat, regime_of, evaluate = factory()
                sl = _objs(b, i - W + 1, i + 1)
                regime = regime_of(sl)
                for s in todo:
                    st, htf = cat[s], None
                    if st.htf:
                        H = B[st.htf]
                        j = int(np.searchsorted(H["end"], close_t, side="right"))
                        htf = _objs(H, j - HTF_LIMIT, j)
                    try:
                        sig, _ = evaluate(st, sl, MARKET, "DELTA", htf, regime)
                    except Exception:  # noqa: BLE001 - as the tab: one error costs one signal
                        sig = None
                    if sig is not None:
                        out[s][close_t] = (1 if sig.side == "BUY" else -1, float(sig.stop), float(sig.target))
            for s in todo:
                done[s] = close_t
            fresh = True
    if fresh and path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"v": FILE_V, "sids": {s: {"done": done[s], "sig": out[s]} for s in sids}}))
        tmp.replace(path)
    return out


def factory_trades(sid: str, sig: dict, m, b: dict, start_t: int | None = None) -> list[dict]:
    """The strategy's own paper trades (sf_layer1.replay, "tab"), flat at the start: one position at a time, judged and then
    scanned on every closed bar. A trade still open has exit_t None."""
    n, end_t, half = len(m.t), int(m.t[-1]) + 60, CV.HALF
    out, p = [], None
    for i in range(int(np.searchsorted(b["end"], start_t or REPLAY_FROM[sid], side="left")), len(b["end"])):
        close_t = int(b["end"][i])
        if close_t > end_t:
            break
        seen = close_t + SEEN_S
        if p is not None:
            p["held"] += 1
            s = p["side"]
            if (b["l"][i] <= p["_stop"]) if s > 0 else (b["h"][i] >= p["_stop"]):
                p.update(reason="stoploss", exit_t=seen)
            elif (b["h"][i] >= p["_target"]) if s > 0 else (b["l"][i] <= p["_target"]):
                p.update(reason="target", exit_t=seen)
            elif p["held"] >= MAX_HOLD_BARS[TF_OF[sid]]:
                r = CV._row(m, seen)
                if r < n:
                    p.update(reason="max_hold", exit_t=int(m.t[r]))
            if p["exit_t"] is not None:
                out.append(p)
                p = None
        g = sig.get(close_t)
        if p is not None or g is None:
            continue
        r = CV._row(m, seen)
        if r >= n:
            continue
        p = {"side": g[0], "entry_t": int(m.t[r]), "entry": round(float(m.o[r]) + g[0] * half, 4), "_stop": g[1], "_target": g[2],
             "stop": round(g[1], 4), "target": round(g[2], 4), "exit_t": None, "reason": "open", "held": 0,
             "pid": f"{sid}|{MARKET}|{close_t - TF_S[TF_OF[sid]]}|{g[0]}"}
    if p is not None:
        out.append(p)
    return _numbered(out)


def _numbered(ps: list[dict]) -> list[dict]:
    seen: dict = {}
    for q in ps:                                               # its place among the strategy's paper trades of the UTC day
        d = q["entry_t"] // DAY
        q["nday"] = seen.get(d, 0)
        seen[d] = q["nday"] + 1
    return ps


def desk_trades(sid: str, docs: list[dict]) -> list[dict]:
    """The paper trades this desk's own book of the strategy has recorded (premium_trades), as this module reads them."""
    good = lambda x: float(x) if x is not None and float(x) > 0 else None              # noqa: E731
    out = [{"side": int(d["side"]), "entry_t": int(d["entry_t"]), "entry": float(d["entry"]), "stop": good(d.get("stop")),
            "target": good(d.get("target")), "exit_t": None if d.get("open") or d.get("exit_t") is None else int(d["exit_t"]),
            "reason": "open" if d.get("open") else str(d.get("reason")),
            "pid": f"{sid}|{MARKET}|{MARKET}|{int(d['entry_t'])}|{int(d['side'])}"} for d in docs]
    return _numbered(sorted(out, key=lambda p: (p["entry_t"], p["side"])))


# -- the entry filters ----------------------------------------------------------------------------------------------------------------

def features(m, t: np.ndarray) -> dict:
    """versions.market_features and versions2.features2: the last CLOSED hour's (UTC day's) values at each entry time."""
    t = np.asarray(t, np.int64)
    g = pd.DataFrame({"k": m.t // HOUR * HOUR, "h": m.h, "l": m.l, "c": m.c}).groupby("k", sort=True)
    hi, lo, cl = g["h"].max(), g["l"].min(), g["c"].last()
    tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    ema20 = cl.ewm(span=20, adjust=False).mean()
    ema20.iloc[:20] = np.nan
    d = cl.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    with np.errstate(invalid="ignore", divide="ignore"):
        rsi = 100 - 100 / (1 + up / dn)
    rsi.iloc[:14] = np.nan
    i = np.searchsorted(cl.index.to_numpy(np.int64), t - HOUR, side="right") - 1
    at = lambda s: np.where(i >= 0, s.to_numpy(float)[np.maximum(i, 0)], np.nan)          # noqa: E731
    dc = pd.DataFrame({"k": m.t // DAY * DAY, "c": m.c}).groupby("k", sort=True)["c"].last()
    s20 = dc.rolling(20, min_periods=20).mean()
    j = np.searchsorted(dc.index.to_numpy(np.int64), t - DAY, side="right") - 1
    atd = lambda s: np.where(j >= 0, s.to_numpy(float)[np.maximum(j, 0)], np.nan)         # noqa: E731
    c, h24, l24 = at(cl), at(hi.rolling(24, min_periods=24).max()), at(lo.rolling(24, min_periods=24).min())
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"atr": at(atr), "med": at(atr.rolling(720, min_periods=240).median()), "rsi": at(rsi), "pos": (c - l24) / (h24 - l24),
                "stretch": np.abs(c - at(ema20)) / at(atr), "mom": c - at(cl.shift(24)), "day": atd(dc) - atd(s20),
                "h": (t % DAY) // HOUR, "wd": (t // DAY + 3) % 7}                             # 0 = Monday


def refused(b: Book, p: dict, f: dict, i: int) -> str | None:
    """The first filter that refuses this paper trade (judged on the PAPER trade's side, also for an opposite trade), or None. A
    value that is missing refuses, as in the backtest."""
    s, h, wd = p["side"], f["h"][i], f["wd"][i]
    for x in b.filters:
        k, v = x.split("|")
        if k == "F01":
            ok = s < 0
        elif k == "F02":
            ok = int(v[1:3]) <= h < int(v[4:6])
        elif k == "F04":
            ok = wd != ("mon", "tue", "wed", "thu", "fri", "sat", "sun").index(v[5:])
        elif k == "F07":
            ok = s * f["day"][i] > 0
        elif k == "F08":
            ok = f["atr"][i] > f["med"][i]
        elif k == "F09":
            ok = f["stretch"][i] <= 1.0
        elif k == "F12":
            ok = p["stop"] is not None and abs(p["entry"] - p["stop"]) / p["entry"] * 1e4 >= MIN3_BP
        elif k == "F13":
            ok = p["nday"] < int(v[5:])
        elif k == "N04":
            ok = f["rsi"][i] > 50 if s > 0 else f["rsi"][i] < 50
        elif k == "N05":
            ok = 30 <= f["rsi"][i] <= 70
        elif k == "N06":
            ok = s * f["mom"][i] > 0
        elif k == "N07":
            ok = s * f["mom"][i] < 0
        elif k == "N13":
            ok = 1 / 3 < f["pos"][i] < 2 / 3
        elif k == "N14":
            ok = f["stretch"][i] > 2.0
        if not ok:
            return x
    return None


MIN3_BP = 16.0                                   # versions.STOP_BP["XAUTUSD"][2]


def changed(p: dict, ex: dict, horizon: float) -> tuple:
    """(side, stop, target, exit time) of the trade to copy: versions2.apply2."""
    s, e, stop, tgt, xt, free = p["side"], p["entry"], p["stop"], p["target"], p["exit_t"], False
    if ex.get("reverse"):                        # the opposite trade: its stop at the original's target, its target at the stop
        new = tgt if tgt is not None else (e + s * abs(e - stop) if stop is not None else None)
        tgt, stop, s = stop, new, -s
    if stop is not None and ("stop_x" in ex or "target_r" in ex):
        dist = abs(e - stop)
        if "stop_x" in ex:
            stop = e - s * ex["stop_x"] * dist
        if "target_r" in ex:
            tgt = None if ex["target_r"] == "none" else e + s * float(ex["target_r"]) * dist
        free = p["reason"] in FREE
    if free:
        xt = p["entry_t"] + horizon
    if "cap_s" in ex:
        cap = p["entry_t"] + ex["cap_s"]
        xt = cap if xt is None else min(xt, cap)
    return s, stop, tgt, xt, free


# -- the copy, minute by minute (gold56.Fast._one) -----------------------------------------------------------------------------------

def copy_trade(p: dict, ex: dict, horizon: float, lag: tuple, m, fund: tuple):
    """(the copy of one paper trade, None) or (None, why it is not copied)."""
    n, half, tick, e = len(m.t), CV.HALF, CV.TICK, p["entry"]
    s, stop_p, target, x_t, free = changed(p, ex, horizon)
    stop_p = stop_p or 0.0
    target = target if target and target > 0 else None
    li, lo, window = lag
    see = p["entry_t"] + li
    gone = None if x_t is None else see if x_t - p["entry_t"] <= window else max(see, x_t + lo)
    if gone is not None and gone <= see:
        return None, "closed on paper before the copy could enter"
    k0 = CV._row(m, int(see // 60 * 60))
    if k0 >= n:
        return None, "not seen by the copy yet"
    k1 = n if gone is None else max(CV._row(m, int(gone // 60 * 60)), k0 + 1)
    for k in range(k0, min(k1, n)):
        px = float(m.o[k]) + s * half
        stop, inside = CV._legs(s, px, stop_p, e, target)
        if inside:
            break
    else:
        return None, ("waiting for the price to come back inside its stop and target" if k1 >= n
                      else "closed on paper before the price came back inside its stop and target")
    o = float(m.o[k])
    px_in = o + s * (half + o * CV.SLIP_MARKET)
    t_in = int(m.t[k])
    end = min(n, CV._row(m, t_in + CV.MAX_HOLD_S))
    if gone is not None:
        end = min(end, CV._row(m, max(int(gone // 60 * 60), t_in + 60)))
    a = k + 1
    hs = CV._first(m.l[a:end] <= stop) if s > 0 else CV._first(m.h[a:end] >= stop)
    ht = -1
    if target is not None:
        ht = CV._first(m.h[a:end] >= target + 2 * half) if s > 0 else CV._first(m.l[a:end] <= target - 2 * half)
    done, ss = True, CV.SLIP_STOP
    if hs >= 0 and not 0 <= ht < hs:                           # a minute reaching both: the stop
        kk, reason = a + hs, "stop"
        o = float(m.o[kk])
        lim = stop - s * max(abs(px_in - stop) * CV.STOP_LIMIT_FRAC, 2 * tick)
        if (o < lim) if s > 0 else (o > lim):
            x = o - s * (half + o * ss)
        elif ((m.l[kk] < lim) if s > 0 else (m.h[kk] > lim)) and CV._unit(f"{p['pid']}|{int(m.t[kk])}") < CV.GAP_P:
            x = lim
        else:
            base = min(o, stop) if s > 0 else max(o, stop)
            x = base - s * (half + base * ss)
            x = max(x, lim) if s > 0 else min(x, lim)
    elif ht >= 0:
        kk, reason = a + ht, "target"
        o = float(m.o[kk])
        x = o - s * half if ((o >= target) if s > 0 else (o <= target)) else target - s * target * ss
    elif gone is not None and end < n:
        kk = end
        reason = "max_hold" if free or p["exit_t"] is None or x_t < p["exit_t"] else {"stoploss": "stop"}.get(p["reason"], p["reason"])
        o = float(m.o[kk])
        x = o - s * (half + o * CV.SLIP_MARKET)
    else:
        kk, x, reason, done = n - 1, float(m.c[n - 1]), "open", False
    t_out = int(m.t[kk])
    gross = s * (x - px_in)
    fees = CV.FEE * px_in + (CV.FEE * x if done else 0.0)
    net = gross - fees + CV.funding_paid(m, fund, s, t_in, t_out)
    return {"side": s, "entry_t": t_in, "entry": px_in, "stop": stop, "target": target, "exit_t": t_out if done else None,
            "mark_t": t_out, "exit": x, "reason": reason, "unit": abs(px_in - stop), "gross": gross, "net": net, "open": not done,
            "paper_t": p["entry_t"], "paper_e": e}, None


# -- one book over its members' paper trades -------------------------------------------------------------------------------------------

def run(b: Book, papers: dict, m, fund: tuple, since_t: int) -> tuple[list[dict], dict]:
    """(the book's trades whose paper trade was entered from since_t on, its latest signal's fate for the page)."""
    ps = sorted(((p, sid) for sid in b.members for p in papers[sid] if p["entry_t"] >= since_t), key=lambda q: (q[0]["entry_t"], q[1]))
    if not ps:
        return [], {}
    f = features(m, np.array([p["entry_t"] for p, _ in ps])) if b.filters else None
    out, why = [], {}
    for i, (p, sid) in enumerate(ps):
        no = refused(b, p, f, i) if b.filters else None
        if no is not None:
            why[i] = WHY[no]
            continue
        c, wait = copy_trade(p, b.exits, HORIZON.get(sid, 0.0), LAG["SF" if is_sf(sid) else "premium"], m, fund)
        if c is None:
            why[i] = wait
            continue
        out.append({**c, "sid": sid})
    j, today = len(ps) - 1, int(m.t[-1]) // DAY
    day = [p["entry_t"] // DAY for p, _ in ps]
    return out, {"last_t": ps[j][0]["entry_t"], "taken": j not in why, "why": why.get(j), "today": day[j] == today,
                 "n_today": sum(d == today for d in day)}


def docs(b: Book, trades: list[dict], m) -> list[dict]:
    """Ledger documents, per ounce, keyed by the PAPER trade they copy (two members of a group can fill in one minute)."""
    num = lambda x: None if x is None or not math.isfinite(x) else round(float(x), 6)       # noqa: E731
    day = lambda t: datetime.fromtimestamp(int(t), timezone.utc).date().isoformat()         # noqa: E731
    group = len(b.members) > 1
    return [{"_id": f"{b.id}|{MARKET}|{c['sid']}|{c['paper_t']}|{c['side']}", "acct": b.id, "book": f"{b.id}|{MARKET}", "mkt": MARKET,
             "sym": MARKET, "variant": b.vid, "setup": f"{c['sid']} {'buy' if c['side'] > 0 else 'sell'}" if group else
             ("buy" if c["side"] > 0 else "sell"), "side": int(c["side"]),
             "date": day(c["entry_t"]), "entry_t": int(c["entry_t"]), "exit_t": None if c["open"] else int(c["exit_t"]),
             "exit_date": day(c["mark_t"]), "entry": num(c["entry"]), "stop": num(c["stop"]), "target": num(c["target"]),
             "exit": num(c["exit"]), "reason": c["reason"], "unit": num(c["unit"]), "r_net": num(c["net"] / c["unit"]),
             "r_gross": num(c["gross"] / c["unit"]), "cost_r": num((c["gross"] - c["net"]) / c["unit"]), "open": bool(c["open"]),
             "last": num(m.c[-1]), "rank": None} for c in trades]
