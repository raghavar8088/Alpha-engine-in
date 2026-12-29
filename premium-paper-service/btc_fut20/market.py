"""The bitcoin minutes the accounts are played on: Delta's BTCUSD perpetual since 1 January 2025, its funding, and Binance's order flow.

  seed.npz   the search's own minutes until 30 November 2026 (order flow and funding until 23 December), made by make_kit.py
  tape/      one file a day since then, as this job first read them from the desk: what is older than LATE minutes is never changed again, so that a
             trade once decided is decided the same way in every later replay
  the desk   its stored minutes, funding rates and Binance's 5-minute candles, which another of its jobs keeps up to date. Nothing is asked of an exchange."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from btc_fut20.book import lib

BASE = lib.BASE                                                        # the first minute of all, a Wednesday 00:00 UTC
JOIN = 29934720                                                        # 1 December 2026 00:00 UTC: here the desk's minutes take over
FLOW_JOIN = 29967840                                                   # 24 December 2026 00:00 UTC: here the desk's order flow and funding take over
DAY, LATE = 1440, 20
FUND_RATE = 0.01                                                       # % every eight hours, where the desk has no rate


def month(minute: int) -> str:
    return datetime.fromtimestamp(minute * 60, timezone.utc).strftime("%Y-%m")


def date(minute: int) -> str:
    return datetime.fromtimestamp(minute * 60, timezone.utc).strftime("%Y-%m-%d")


def seed() -> dict:
    with np.load(Path(__file__).parent / "seed.npz") as z:
        o = np.cumsum(z["o"].astype(np.int64))
        r = {"o": o / 10, "h": (o + z["h"]) / 10, "l": (o - z["l"]) / 10, "c": (o + z["c"]) / 10, "v": z["v"] / 10}
        for k in "ohlcv":
            r[k][z["i" + k]] = z["x" + k]
        r.update(ft=z["ft"], fr=z["fr"], dl=z["dl"], dv=z["dv"])
    if len(r["c"]) != JOIN - BASE or len(r["dl"]) != (FLOW_JOIN - BASE) // 5:
        raise RuntimeError("the seed is not the one this code was made for")
    return r


def every_minute(first: int, last: float, t, cols: tuple) -> list:
    """(o, h, l, c, v) of every minute from `first` to the last stored one; a minute without a trade is flat at the close before it (`last` at the start)."""
    k = np.asarray(t, np.int64) // 60 - first
    ok = k >= 0
    k = k[ok]
    if not len(k):
        return [np.empty(0) for _ in range(5)]
    o, h, l, c, v = (np.asarray(x, float)[ok] for x in cols)
    n = int(k[-1]) + 1
    at = np.full(n, -1, np.int64)
    at[k] = np.arange(len(k))
    have = at >= 0
    at = np.maximum.accumulate(at)
    shut = np.where(at >= 0, c[np.maximum(at, 0)], last)
    o, h, l = (np.where(have, x[np.maximum(at, 0)], shut) for x in (o, h, l))
    return [o, np.maximum(np.maximum(o, h), shut), np.minimum(np.minimum(o, l), shut), shut, np.where(have, v[np.maximum(at, 0)], 0.0)]


def desk_minutes(data: Path, first: int, last: float) -> list:
    parts = []
    for f in sorted((data / "min1" / "DELTA_BTCUSD").glob("*.npz")):
        if len(f.stem) == 7 and f.stem >= month(first):
            with np.load(f) as z:
                parts.append([z[k] for k in ("t", "o", "h", "l", "c", "v")])
    if not parts:
        return [np.empty(0) for _ in range(5)]
    t, *q = (np.concatenate([p[i] for p in parts]) for i in range(6))
    return every_minute(first, last, t, tuple(q))


def desk_flow(data: Path, first: int, end: int) -> tuple:
    """(buys less sells, all) of Binance's BTCUSDT perpetual in every five minutes from `first` to `end`; what is not there is not a number."""
    p, n = data / "btc_youtube" / "flow_5m.json", max((end - first) // 5, 0)
    a, b = np.full(n, np.nan), np.full(n, np.nan)
    if p.exists() and n:
        d = json.loads(p.read_text())
        i = np.asarray(d["t"], np.int64) - first
        ok = (i >= 0) & (i < n * 5) & (i % 5 == 0)
        a[i[ok] // 5], b[i[ok] // 5] = np.asarray(d["d"], float)[ok], np.asarray(d["v"], float)[ok]
    return a, b


def desk_funding(data: Path) -> tuple:
    p = data / "funding" / "FUNDING_BTCUSD.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return np.asarray(d.get("t") or [], np.int64) // 60, np.asarray(d.get("o") or [], float)


class Tape:
    """The day files: minutes [JOIN, end) and order flow [FLOW_JOIN, end)."""

    def __init__(self, folder: Path, end: int | None):
        self.folder, self.end = folder, JOIN if end is None else end
        q, f = [], []
        for d in range(JOIN, self.end, DAY):
            with np.load(folder / f"{date(d)}.npz") as z:
                m = min(self.end - d, DAY)
                q.append([z[k][:m] for k in "ohlcv"])
                if d >= FLOW_JOIN:
                    f.append([z[k][:m // 5] for k in ("dl", "dv")])
                if len(z["c"]) < m:
                    raise RuntimeError(f"the kept minutes of {date(d)} are not whole")
        self.cols = [np.concatenate([x[i] for x in q]) if q else np.empty(0) for i in range(5)]
        self.flow = [np.concatenate([x[i] for x in f]) if f else np.empty(0) for i in range(2)]

    def keep(self, cols: list, flow: list, end: int) -> None:
        """Writes the days that got new minutes: cols and flow run from JOIN and FLOW_JOIN on."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for d in range((self.end - JOIN) // DAY * DAY + JOIN, end, DAY):
            a, b, z = d - JOIN, min(end, d + DAY) - JOIN, {}
            z.update({k: x[a:b] for k, x in zip("ohlcv", cols)})
            if d >= FLOW_JOIN:
                a, b = (d - FLOW_JOIN) // 5, (min(end, d + DAY) - FLOW_JOIN) // 5
                z.update(dl=flow[0][a:b], dv=flow[1][a:b])
            tmp = self.folder / f"{date(d)}.tmp.npz"
            np.savez(tmp, **z)
            os.replace(tmp, self.folder / f"{date(d)}.npz")


def open_market(data: Path, out: Path, kept_end: int | None, now: float) -> tuple:
    """(the study's Data up to the desk's last stored minute, [the minute up to which order flow is known, how many of its values are], what to call to keep
    the settled minutes, the minute up to which they are then kept). kept_end: how far the tape goes (None: no tape yet)."""
    s, tape = seed(), Tape(out / "tape", kept_end)
    first = tape.end
    before = tape.cols[3][-1] if len(tape.cols[3]) else s["c"][-1]
    new = desk_minutes(data, first, float(before))
    if kept_end is None and len(new[4]) and not new[4][:60].any():
        raise RuntimeError("the desk's bitcoin minutes do not reach back to the seed")
    cols = [np.r_[a, b] for a, b in zip(tape.cols, new)]
    end = JOIN + len(cols[3])
    a = max(first, FLOW_JOIN)
    flow = [np.r_[x, y] for x, y in zip(tape.flow, desk_flow(data, a, end))]
    five = [np.r_[s["dl"], flow[0]], np.r_[s["dv"], flow[1]]]
    known = np.flatnonzero(five[0] == five[0])
    n = end - BASE
    dl, dv = np.zeros(n), np.zeros(n)
    m = min(len(five[0]), n // 5)
    dl[:m * 5:5], dv[:m * 5:5] = five[0][:m], five[1][:m]
    dl[m * 5:], dv[m * 5:] = np.nan, np.nan
    step = np.zeros(n)
    step[s["ft"] - BASE] = s["fr"]
    t, r = desk_funding(data)
    for x in range(FLOW_JOIN, end, 480):
        j = int(np.searchsorted(t, x, side="right")) - 1
        step[x - BASE] = (float(r[j]) if j >= 0 and x - int(t[j]) < 480 else FUND_RATE) / 100.0
    D = lib.Data(BASE, end, 90, arrays={**{k: np.r_[s[k], x] for k, x in zip("ohlcv", cols)}, "F": np.cumsum(step), "dl": dl, "dv": dv})
    settled = max(min((int(now) // 60 - LATE) // 5 * 5, end // 5 * 5), first)
    return D, (BASE + (int(known[-1]) + 1) * 5, len(known)), lambda: tape.keep(cols, flow, settled) if settled > first else None, settled
