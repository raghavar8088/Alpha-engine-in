"""Stocks Intraday Top 10 (paper): what the ten accounts know before a session opens.

Sources, all read only:
    candles    this job's own store of the last 64 sessions' five-minute candles (history.npz). It starts with the backtest's data up to 24 Dec 2026; every
               later session is added from the exchange's candles that the app's backend keeps (/data/intraday/5m), the morning after
    daily      NSE's official daily prices, adjusted for splits, bonuses and rights: the store of the High Grade Strategies' evening job. It gives the day's list
               of shares, the liquidity places, the splits, and the daily row of a share on a session without candles here
    indices    NIFTY and India VIX, five-minute candles of the backend's store

The day's list is the backtest's: the 200 most traded NSE shares by the average traded value of the last 20 sessions (at least Rs 10 crore a day, last close at
least Rs 50, series EQ), known before the opening.
"""
from __future__ import annotations

import json
import pickle
import zlib
from datetime import date, timedelta
from pathlib import Path

import numpy as np

NB = 75
KEEP = 64                    # sessions of candles kept
EPOCH = date(1970, 1, 1)
LIST, MIN_VALUE, MIN_PRICE = 200, 1e8, 50.0
KEYS = ("rank", "price", "atrp", "ret1", "ret5", "ret20", "ret60", "pos20", "pos60", "clpos1", "rng1", "vol1", "oc20", "on20", "oc1", "nr7", "streak", "adv20", "pc", "pdh", "pdl",
        "gap", "hi20", "lo20")


def daykey(d: str) -> int:
    return (date.fromisoformat(d) - EPOCH).days


def ibar(path: Path):
    """The backend's bar file: (start times, open, high, low, close, volume)."""
    raw = zlib.decompress(path.read_bytes())
    if not raw.startswith(b"IBAR1\n"):
        raise ValueError(f"{path.name}: not a bar file")
    end = raw.index(b"\n", 6)
    n, pos, out = int(json.loads(raw[6:end])["n"]), end + 1, []
    for t in ("q", "d", "d", "d", "d", "q"):
        out.append(np.frombuffer(raw, dtype=f"<{t}", count=n, offset=pos))
        pos += n * 8
    return out


def grid(t, o, h, l, c, v, days: list[str]) -> np.ndarray:
    """Candles on a (days, 75, 5) grid; NaN where there is none."""
    out = np.full((len(days), NB, 5), np.nan)
    if not len(t) or not len(days):
        return out
    keys = np.array([daykey(d) for d in days])
    loc = np.asarray(t, np.int64) + 19800
    b = ((loc % 86400) - 33300) // 300
    j = np.searchsorted(keys, loc // 86400)
    ok = (b >= 0) & (b < NB) & (h >= l) & (c > 0) & (j < len(keys))
    ok &= keys[np.minimum(j, len(keys) - 1)] == loc // 86400
    out[j[ok], b[ok]] = np.stack([np.asarray(x, float)[ok] for x in (o, h, l, c, v)], -1)
    return out


# ── the store of candles ─────────────────────────────────────────────────────────────

class History:
    """names x sessions x 75 candles, prices in paise and volumes as whole numbers (-1 = no candle), as they were when stored; basis: the split factor already in
    those prices then (shares x sessions)."""

    def __init__(self, days, names, a, basis):
        self.days, self.names, self.a, self.basis = list(days), list(names), a, basis
        self.at = {n: i for i, n in enumerate(self.names)}

    @classmethod
    def load(cls, path: Path):
        with np.load(path, allow_pickle=False) as z:
            return cls([str(x) for x in z["days"]], [str(x) for x in z["names"]], z["a"], z["basis"])

    def save(self, path: Path) -> None:
        part = path.with_name(path.name + ".part.npz")
        np.savez_compressed(part, days=np.array(self.days), names=np.array(self.names), a=self.a, basis=self.basis)
        part.replace(path)

    def candles(self, i: int, j) -> np.ndarray:
        """Share i on sessions j (a slice or an index list): floats, NaN where there is no candle."""
        x = self.a[i, j]
        out = np.where(x[..., 3:4] < 0, np.nan, x.astype(float))
        out[..., :4] /= 100.0
        return out

    def put(self, name: str, day: str, bars: np.ndarray, basis: float) -> None:
        if day not in self.days:
            at = int(np.searchsorted(self.days, day))
            self.days.insert(at, day)
            self.a = np.insert(self.a, at, -1, axis=1)
            self.basis = np.insert(self.basis, at, 1.0, axis=1)
        if name not in self.at:
            self.at[name] = len(self.names)
            self.names.append(name)
            self.a = np.concatenate([self.a, np.full((1, *self.a.shape[1:]), -1, self.a.dtype)])
            self.basis = np.concatenate([self.basis, np.ones((1, self.basis.shape[1]), self.basis.dtype)])
        i, j, ok = self.at[name], self.days.index(day), np.isfinite(bars[:, 3])
        q = np.full((NB, 5), -1, self.a.dtype)
        q[ok, :4], q[ok, 4] = np.round(bars[ok, :4] * 100), np.round(np.nan_to_num(bars[ok, 4]))
        self.a[i, j], self.basis[i, j] = q, basis

    def full_days(self) -> list[str]:
        """The sessions on which most of the shares have their candles (an hour's session has not)."""
        k = (self.a[:, :, :, 3] >= 0).sum(2) >= 40
        some = (self.a[:, :, :, 3] >= 0).any(2)
        with np.errstate(all="ignore"):
            return [d for j, d in enumerate(self.days) if k[:, j].sum() > 0.5 * max(int(some[:, j].sum()), 1)]

    def cut(self) -> None:
        if len(self.days) > KEEP:
            n = len(self.days) - KEEP
            self.days, self.a, self.basis = self.days[n:], self.a[:, n:], self.basis[:, n:]


# ── the official daily prices ────────────────────────────────────────────────────────

class Daily:
    """The last `back` sessions before `day` of the adjusted official prices, as (sessions x shares) tables."""

    def __init__(self, folder: Path, day: str, back: int = 100):
        m = json.loads((folder / "store.json").read_text(encoding="utf-8"))
        with open(folder / m["store"], "rb") as f:
            s = pickle.load(f)
        self.last, d0 = m["last"], np.datetime64(day)
        ses = np.unique(np.concatenate([s[n]["d"] for n in ("RELIANCE", "HDFCBANK", "SBIN", "INFY", "TCS") if n in s]))
        ses = ses[ses < d0][-back:]
        self.days, self.names = [str(x) for x in ses], list(s)
        T, N = len(ses), len(s)
        self.t = {k: np.full((T, N), np.nan) for k in ("o", "h", "l", "c", "v", "value", "raw")}
        self.eq, self.listed = np.zeros((T, N), bool), np.zeros(N, int)
        for i, n in enumerate(self.names):
            b = s[n]
            e = int(np.searchsorted(b["d"], d0))
            self.listed[i] = e
            a = int(np.searchsorted(b["d"][:e], ses[0]))
            j = np.searchsorted(ses, b["d"][a:e])
            ok = (j < T) & (ses[np.minimum(j, T - 1)] == b["d"][a:e])
            for k in ("o", "h", "l", "c", "v", "raw"):
                self.t[k][j[ok], i] = b[k][a:e][ok]
            self.t["value"][j[ok], i] = b["to"][a:e][ok] * 1e5
            self.eq[j[ok], i] = b["eq"][a:e][ok]
        whole = np.nansum(self.t["value"], 1)                                                          # Diwali's one-hour session trades a fraction of a normal day
        keep = whole > 0.3 * np.median(whole)
        self.short = [d for d, k in zip(self.days, keep) if not k]
        self.days, self.t, self.eq = [d for d, k in zip(self.days, keep) if k], {k: v[keep] for k, v in self.t.items()}, self.eq[keep]
        self.dj = {d: j for j, d in enumerate(self.days)}
        self.at = {n: i for i, n in enumerate(self.names)}
        self.ahead = {x[0]: float(x[2]) for x in m.get("ahead", []) if x[1] == day}                      # splits whose first day is this session
        with np.errstate(all="ignore"):
            self.done = self.t["c"] / self.t["raw"]                                                    # the split factor in each adjusted price

    def full_days(self) -> list[str]:
        return list(self.days)

    def the_list(self, before: int) -> list[str]:
        """The 200 shares of the session after session number `before` (an index of days), most traded first."""
        v = self.t["value"][max(0, before - 19):before + 1]
        k = np.isfinite(v)
        with np.errstate(all="ignore"):
            avg = np.where(k.sum(0) >= 15, np.where(k, v, 0).sum(0) / np.maximum(k.sum(0), 1), np.nan)
        raw = self.t["raw"][max(0, before - 5):before + 1]                                              # the last close, at most 5 sessions old
        last = np.full(raw.shape[1], np.nan)
        for r in raw:
            last = np.where(np.isfinite(r), r, last)
        x = np.where((avg >= MIN_VALUE) & (last >= MIN_PRICE) & self.eq[before], avg, np.nan)
        o = np.argsort(-np.nan_to_num(x, nan=-1.0), kind="stable")
        return [self.names[i] for i in o if np.isfinite(x[i])][:LIST]

    def places(self, names) -> dict:
        """Liquidity place among `names`: the median traded value of the last 60 sessions (at least 40), listed 120 sessions, last close at least Rs 50."""
        ix = [self.at[n] for n in names if n in self.at]
        v, raw = self.t["value"][-60:, ix], self.t["raw"][:, ix]
        with np.errstate(all="ignore"):
            med = np.where(np.isfinite(v).sum(0) >= 40, np.nanmedian(np.where(np.isfinite(v).any(0), v, 0), 0), np.nan)
        last = np.full(len(ix), np.nan)
        for r in raw:
            last = np.where(np.isfinite(r), r, last)
        med = np.where((self.listed[ix] >= 120) & (last >= MIN_PRICE), med, np.nan)
        o = [q for q in np.argsort(-np.nan_to_num(med, nan=-1.0), kind="stable") if np.isfinite(med[q])]
        return {self.names[ix[q]]: k + 1.0 for k, q in enumerate(o)}


# ── what is known about one share ────────────────────────────────────────────────────

def _mean(a, n, least):
    w = a[-n:]
    w = w[np.isfinite(w)]
    return float(w.mean()) if len(w) >= least else np.nan


def facts(O, H, L, C, V, VA) -> dict | None:
    """The daily facts of the session after the last row (prices of the sessions on which the share traded), as in the backtest's tables."""
    m = len(C)
    if m < 30:
        return None
    pc = np.r_[np.nan, C[:-1]]
    div = lambda a, b: float(np.float64(a) / np.float64(b))                                          # noqa: E731 - a day without any move gives nan, as in the backtest's tables
    with np.errstate(all="ignore"):
        tr = np.fmax(H - L, np.fmax(np.abs(H - pc), np.abs(L - pc))) / pc
        on, oc, cc = O / pc - 1, C / O - 1, C / pc - 1
        atr = _mean(tr, 14, 10)
        ret = lambda k: float(C[-1] / C[-1 - k] - 1) if m > k else np.nan                                # noqa: E731
        hi20, lo20 = (float(np.max(H[-20:])), float(np.min(L[-20:]))) if m >= 10 else (np.nan, np.nan)
        hi60, lo60 = float(np.max(H[-60:])), float(np.min(L[-60:]))
        run = 0
        for x in cc[1:]:
            run = (run + 1 if run > 0 else 1) if x > 0 else ((run - 1 if run < 0 else -1) if x < 0 else 0)
        last = float(C[-1])
        return {"price": last, "atrp": atr, "ret1": float(cc[-1]), "ret5": ret(5), "ret20": ret(20), "ret60": ret(60), "pos20": div(2 * (last - lo20), hi20 - lo20) - 1,
                "pos60": div(2 * (last - lo60), hi60 - lo60) - 1, "clpos1": div(2 * (last - float(L[-1])), H[-1] - L[-1]) - 1, "rng1": div(tr[-1], atr),
                "vol1": div(V[-1], _mean(V, 20, 10)), "oc20": _mean(oc, 20, 10), "on20": _mean(on, 20, 10), "oc1": float(oc[-1]),
                "nr7": 1.0 + float(np.sum(tr[-7:-1] < tr[-1])), "streak": float(run), "adv20": _mean(VA, 20, 10), "pc": last, "pdh": float(H[-1]), "pdl": float(L[-1]),
                "hi20": hi20, "lo20": lo20}


def share(hist: History, daily: Daily, name: str, days: list[str], official: str | None = None) -> dict | None:
    """One share before the session after days[-1]: its daily facts, its usual volume per candle, its usual move of the next hour, and its candles of the
    last sessions, all on today's price scale. official: its name in NSE's daily files, if it is another one."""
    official = official or name
    i, k = hist.at.get(name), daily.at.get(official)
    jump = daily.ahead.get(official, 1.0)
    at = {d: j for j, d in enumerate(hist.days)}
    dj = daily.dj
    rows, bars = [], np.full((len(days), NB, 5), np.nan)
    for q, d in enumerate(days):
        x = hist.candles(i, at[d]) if i is not None and d in at else None
        n = int(np.isfinite(x[:, 3]).sum()) if x is not None else 0
        if n:
            f = jump
            if k is not None and d in dj and np.isfinite(daily.done[dj[d], k]):
                f *= float(daily.done[dj[d], k]) / float(hist.basis[i, at[d]])
            if f != 1.0:
                x[:, :4] *= f
                x[:, 4] /= f
            bars[q] = x
        if n >= 40:
            ok = np.isfinite(x[:, 3])
            y = x[ok]
            rows.append((y[0, 0], y[:, 1].max(), y[:, 2].min(), y[-1, 3], y[:, 4].sum(), float((y[:, 4] * y[:, 3]).sum())))
        elif k is not None and d in dj and np.isfinite(daily.t["c"][dj[d], k]):
            t = {a: float(daily.t[a][dj[d], k]) for a in ("o", "h", "l", "c", "v", "value")}
            rows.append((t["o"] * jump, t["h"] * jump, t["l"] * jump, t["c"] * jump, t["v"] / jump, t["value"]))
    if not rows:
        return None
    f = facts(*np.array(rows, float).T)
    if f is None:
        return None
    w = bars[-20:]
    has = np.isfinite(w[:, :, 3]).sum(1) >= 40
    v, nxt = np.where(has[:, None], np.nan_to_num(w[:, :, 4]), np.nan), np.full((len(w), NB), np.nan)
    with np.errstate(all="ignore"):
        nxt[:, :NB - 12] = w[:, 11:NB - 1, 3] / w[:, :NB - 12, 0] - 1
        nxt = np.where(np.abs(nxt) < 0.2, nxt, np.nan)
        mean = lambda a: np.where(np.isfinite(a).sum(0) >= 10, np.nansum(a, 0) / np.maximum(np.isfinite(a).sum(0), 1), np.nan)       # noqa: E731
        return {"facts": f, "usual": mean(v), "hour": mean(nxt), "bars": bars, "gaps": [d for q, d in enumerate(days) if not np.isfinite(bars[q, :, 3]).any()]}


def market(nifty: np.ndarray, vix: np.ndarray, day: str) -> dict:
    """NIFTY and VIX before the session, from the (sessions x 75 x 5) candles of the sessions before; a missing session keeps the close before it."""
    def daily(b):
        o, h, l, c = (np.full(len(b), np.nan) for _ in range(4))
        for j, x in enumerate(b):
            y = x[np.isfinite(x[:, 3])]
            if len(y):
                o[j], h[j], l[j], c[j] = y[0, 0], y[:, 1].max(), y[:, 2].min(), y[-1, 3]
            elif j:
                c[j] = c[j - 1]
        return o, h, l, c
    _, h, l, c = daily(nifty)
    v = daily(vix)[3]
    hi, lo = np.nanmax(h[-20:]), np.nanmin(l[-20:])
    return {"nret1": float(c[-1] / c[-2] - 1), "nret5": float(c[-1] / c[-6] - 1), "npos20": float(2 * (c[-1] - lo) / (hi - lo) - 1), "vix": float(v[-1]),
            "vixchg": float(v[-1] / v[-6] - 1), "wday": float(date.fromisoformat(day).weekday()), "nifty_close": float(c[-1])}


def before(day: str, holidays: dict) -> str:
    """The session before `day`."""
    d = date.fromisoformat(day) - timedelta(days=1)
    while not is_session(d.isoformat(), holidays):
        d -= timedelta(days=1)
    return d.isoformat()


def is_session(day: str, holidays: dict) -> bool:
    return day in holidays["weekend_sessions"] or (date.fromisoformat(day).weekday() < 5 and day not in holidays["holidays"])
