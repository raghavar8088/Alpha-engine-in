"""The ten highest-return versions of the 2,000-round NIFTY option search, on paper (catalog.R2K; the owner's ask of 26 Dec 2026):
option BUYING on NIFTY's nearest weekly expiry, same-day trades, Rs 50,000 of paper money each, the whole account in every trade
(the eighth: 75%), whole lots, profit reinvested. The study: D:/intraday_ai_data/nifty_opt500 on the owner's PC.

NOT PROVEN. They are the ten with the highest profit among 60,000,060 versions tried on 24 Dec 2024 - 24 Dec 2026. On the years they
were not chosen on (3 Aug 2020 - 23 Dec 2024) all ten lost more than 99% of the account.

THE SIGNAL. Eight kinds of entry on NIFTY's 1, 3, 5 and 15-minute candles (one of them on the option's own first candle), and three
conditions a strategy, from NIFTY, Bank Nifty, India VIX and this week's option chain (dw_scalps.signals has the chain's formulas).
Every limit is the study's own number.

THE PRICES. The app's recorded chain, one snapshot 2-9 seconds after every minute. A signal of the minute that just closed buys at
that snapshot's ASK (the study: the next candle's open plus half a usual spread). The clock, an opposite signal and the stops and
targets that are read on NIFTY sell at the BID. A stop or a target on the option's own price is a resting order: it fills at its own
price (a stop less the bid/ask gap or the study's double spread, whichever is more) in the first minute that reached it. The recorder
does not see what happened between two snapshots: a minute's low and high come from NIFTY's own (`reach`, as in dw_scalps). Angel One's
option charges, by order.

NOTHING IS REWRITTEN. NIFTY's minutes and the conditions are stored the first time they are seen (DATA/r2k/<date>.npz) and never worked
out again, so a later correction of a candle cannot move an earlier trade. Numpy only."""

from __future__ import annotations

import logging
import math
import os
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import dw_scalps as DW

log = logging.getLogger("premium.r2k")
SEED_FILE = Path(__file__).resolve().parent / "nifty_top10_seed.npz"
CAPITAL = 50_000.0
LOT, LAG, WAIT = 65, 10, 10                       # LAG: minutes the index may trail the chain; WAIT: minutes an exit waits for a quote
AUCTION = ("2026-08-03", "2026-12-04")            # NIFTY's own prints after 15:14 were false on these days (NSE's closing auction)
OPENING = (0.6, 0.3)                              # dw_scalps.REACH for the first five minutes, fitted to the exchange's candles of 540
                                                  # contract openings: the low is then right within 3% half the time, and not too low
FEATS = ("dvixpd", "dbasis5", "oinet30", "oinetday", "e50", "e200", "d5", "rvday", "dpcr30", "bn30", "gap", "pos", "tshare15", "rsi15",
         "r60", "r30", "vday5", "dayavg", "squeeze", "pdrange", "adx15", "rng30")
CHAIN = ("dbasis5", "oinet30", "oinetday", "rvday", "dpcr30", "bn30", "tshare15", "vday5", "squeeze", "rng30")      # from dw_scalps.signals


@dataclass(frozen=True)
class V:
    id: str
    name: str
    entry: tuple                                  # the kind of signal and its settings
    first: int                                    # first and last signal minute: the minute that just closed, 0 = 09:15
    last: int
    most: int                                     # trades a day
    where: tuple                                  # (condition, "side" | "size" | "plain", at least / at most, limit)
    strike: tuple                                 # ("itm", strikes) | ("price", rupees with NIFTY at 25,000)
    stop: tuple                                   # ("pct" | "pts" | "nifty", how much)
    target: tuple                                 # ("pct" | "pts", how much) | ("stop", times the stop)
    trail: tuple = ()                             # ("same",): as far behind as the stop | (armed at +%, % behind the best price)
    cost: int = 0                                 # the stop goes to the entry price after this gain, %
    hold: int = 0                                 # minutes at most
    clock: int = 370                              # sold on this minute's opening quote at the latest
    days: tuple = (0, 1, 2, 3, 4, 5)              # trading days to expiry it trades on; 5 = five or more
    side: int = 0                                 # 1 calls only, -1 puts only
    flip: bool = False                            # out on the opposite signal
    share: float = 1.0                            # of the account


# The exact settings of the study: final/b2000_list.json, places 1 to 10; the limits from store/thr.npy
VERSIONS = (
    V("R2K-01", "Supertrend", ("trend", 5, 2.5, 15), 3, 255, 1,
      (("dvixpd", "plain", ">=", -0.024469835683703423), ("dbasis5", "side", "<=", 1.9252437353134155), ("oinet30", "side", "<=", 0.18518202006816864)),
      ("itm", 1), ("nifty", .7), ("pts", 100), hold=150, clock=355, days=(0, 1, 2)),
    V("R2K-02", "Opening scalp", ("range", 0, 5, 1, 2), 3, 30, 1,
      (("oinetday", "size", "<=", 0.2229093313217163), ("e50", "size", ">=", 0.10759852081537247), ("d5", "size", "<=", 2.973135232925415)),
      ("price", 100), ("nifty", .5), ("stop", 3), trail=(75, 25), days=(0, 2, 3, 4, 5), side=-1, flip=True),
    V("R2K-03", "10:30 range", ("range", 75, 20, 5, 0), 0, 165, 2,
      (("rvday", "plain", "<=", 1.223301887512207), ("dpcr30", "size", "<=", 0.17298954725265503), ("bn30", "side", ">=", -0.08889169245958328)),
      ("itm", 0), ("nifty", .4), ("pts", 100), cost=50, days=(0, 1, 2)),
    V("R2K-04", "EMA pull-back", ("pullback", 15, 9, 20), 0, 345, 3,
      (("dbasis5", "side", ">=", -1.9252437353134155), ("gap", "size", ">=", 0.03559675067663193), ("pos", "side", ">=", 0.0)),
      ("itm", 1), ("pts", 50), ("stop", 2), trail=("same",), cost=20, clock=360, side=-1),
    V("R2K-05", "MACD", ("macd", 5, 5, 35, 5), 60, 315, 1,
      (("tshare15", "size", "<=", 0.10563673824071884), ("oinet30", "size", ">=", 0.045618508011102676), ("rsi15", "side", ">=", -4.123135089874268)),
      ("itm", 1), ("nifty", .7), ("stop", 2), cost=50, hold=240, clock=360),
    V("R2K-06", "Price gap", ("gap", 3), 120, 345, 2,
      (("e200", "side", ">=", -0.2473067045211792), ("r60", "side", ">=", -0.1920984387397766), ("r30", "size", ">=", 0.024078750982880592)),
      ("price", 62), ("pct", 35), ("pts", 100), trail=(100, 20), cost=50, hold=120, days=(0,)),
    V("R2K-07", "Move start", ("swing", 5, 1), 0, 135, 1,
      (("vday5", "plain", ">=", -0.1882656216621399), ("d5", "side", "<=", 0.0), ("dayavg", "side", ">=", -0.19560734927654266)),
      ("itm", 0), ("pct", 75), ("stop", 1.5), trail=(75, 25), cost=20),
    V("R2K-08", "9:35 high", ("range", 20, 10, 1, 0), 5, 345, 1,
      (("squeeze", "plain", ">=", 1.3093063831329346), ("bn30", "side", ">=", -0.18277478218078613), ("rsi15", "size", ">=", 2.022721529006958)),
      ("itm", 0), ("pts", 50), ("stop", 2.5), trail=(0, 50), cost=75, side=1, flip=True, share=.75),
    V("R2K-09", "First candle", ("option", 5, 5), 3, 90, 10,
      (("rvday", "plain", ">=", 0.8265858888626099), ("dvixpd", "plain", "<=", 0.05649341642856598), ("d5", "size", "<=", 2.973135232925415)),
      ("itm", 1), ("nifty", .05), ("pct", 100), trail=(0, 40), hold=30, clock=105, days=(0, 2, 3, 4, 5)),
    V("R2K-10", "Stop hunt", ("hunt", 5), 3, 330, 3,
      (("pdrange", "plain", ">=", 0.9373166561126709), ("adx15", "plain", ">=", 18.5982666015625), ("rng30", "plain", ">=", 0.9436755180358887)),
      ("itm", 1), ("pct", 60), ("stop", 3), trail=(0, 40), cost=100, hold=120, clock=360),
)
BY_ID = {v.id: v for v in VERSIONS}


# ── NIFTY's candles and averages, as the study worked them out ───────────────────────────────────────────────────────

class Bars:
    """Finished candles of `tf` minutes over the sessions X [days, 375, open high low close], oldest first. `end`: the candle's last
    minute. A minute without a print is NaN and changes nothing. The last session is known up to the minute `done`."""

    def __init__(self, X, tf: int, done: int):
        n = 375 // tf
        Z = X.reshape(len(X), n, tf, 4)
        ok = np.isfinite(Z[..., 3])
        first, last = ok.argmax(-1)[..., None], (tf - 1 - ok[..., ::-1].argmax(-1))[..., None]
        o, c = np.take_along_axis(Z[..., 0], first, -1)[..., 0], np.take_along_axis(Z[..., 3], last, -1)[..., 0]
        h, lo = np.where(ok, Z[..., 1], -np.inf).max(-1), np.where(ok, Z[..., 2], np.inf).min(-1)
        there = ok.any(-1)
        there[-1, (np.arange(n) + 1) * tf - 1 > done] = False
        d, b = np.nonzero(there)
        self.o, self.h, self.l, self.c = (x[d, b].tolist() for x in (o, h, lo, c))
        self.day, self.end, self.today = d, (b + 1) * tf - 1, len(X) - 1
        now = np.flatnonzero(d == self.today)
        self.a = int(now[0]) if len(now) else len(d)                       # the running session's first candle
        self.n = len(d)

    def by_minute(self, x) -> np.ndarray:
        """[375] of the running session: the value of the last candle that was finished at that minute."""
        out = np.full(375, x[self.a - 1] if self.a else np.nan)
        for i in range(self.a, self.n):
            out[self.end[i]:] = x[i]
        return out


def ema(x, n):
    a, y = 2.0 / (n + 1), [x[0]]
    for v in x[1:]:
        y.append(y[-1] + a * (v - y[-1]))
    return y


def rma(x, n):
    a, y = 1.0 / n, [x[0]]
    for v in x[1:]:
        y.append(y[-1] + a * (v - y[-1]))
    return y


def rsi(c, n):
    y, u, d, a = [50.0], 0.0, 0.0, 1.0 / n
    for i in range(1, len(c)):
        g = c[i] - c[i - 1]
        u += a * (max(g, 0.0) - u)
        d += a * (max(-g, 0.0) - d)
        y.append(100.0 if d == 0 else 100 - 100 / (1 + u / d))
    return y


def true_range(h, lo, c):
    return [h[0] - lo[0]] + [max(h[i] - lo[i], abs(h[i] - c[i - 1]), abs(lo[i] - c[i - 1])) for i in range(1, len(c))]


def supertrend(h, lo, c, n, k):
    """1 up, -1 down."""
    a = rma(true_range(h, lo, c), n)
    up, dn, side = (h[0] + lo[0]) / 2 + k * a[0], (h[0] + lo[0]) / 2 - k * a[0], [1]
    for i in range(1, len(c)):
        u, w = (h[i] + lo[i]) / 2 + k * a[i], (h[i] + lo[i]) / 2 - k * a[i]
        up = u if u < up or c[i - 1] > up else up
        dn = w if w > dn or c[i - 1] < dn else dn
        side.append((1 if c[i] > up else -1) if side[-1] < 0 else (-1 if c[i] < dn else 1))
    return side


def adx(h, lo, c, n):
    p, q = [0.0], [0.0]
    for i in range(1, len(c)):
        u, d = h[i] - h[i - 1], lo[i - 1] - lo[i]
        p.append(u if u > d and u > 0 else 0.0)
        q.append(d if d > u and d > 0 else 0.0)
    p, q = rma(p, n), rma(q, n)
    return rma([100 * abs(a - b) / (a + b) if a + b > 0 else 0.0 for a, b in zip(p, q)], n)


# ── the eight kinds of entry: [(minute, 1 up / -1 down), ...] of the running session, known at the end of that minute ────

def by_range(D: "Day", a: int, n: int, tf: int, buf: int) -> list:
    """The first close outside the range of the minutes a .. a + n - 1, and every later change of side."""
    H, L = D.high[a:a + n], D.low[a:a + n]
    if not np.isfinite(H).any() or D.done < a + n - 1:
        return []
    hi, lo = float(np.nanmax(H)), float(np.nanmin(L))
    b, was, out = buf / 1e4 * hi, 0, []
    for m in range(a + n, min(D.done, 371) + 1):
        c = D.close[m]
        if (m + 1) % tf or not np.isfinite(c):
            continue
        s = 1 if c > hi + b else -1 if c < lo - b else 0
        if s and s != was:
            out.append((m, s))
        was = s
    return out


def by_trend(D: "Day", tf: int, k: float, least: float) -> list:
    """Supertrend, RSI above or below 50 and a trend of some strength agree; once until they stop agreeing, afresh every day."""
    B = D.bars(tf)
    side, r, a = supertrend(B.h, B.l, B.c, 10, k), rsi(B.c, 14), adx(B.h, B.l, B.c, 14)
    out, up, dn = [], False, False
    for i in range(B.a, B.n):
        u, d = side[i] > 0 and r[i] > 50 and a[i] >= least, side[i] < 0 and r[i] < 50 and a[i] >= least
        if u and not up:
            out.append((int(B.end[i]), 1))
        elif d and not dn:
            out.append((int(B.end[i]), -1))
        up, dn = u, d
    return out


def by_macd(D: "Day", tf: int, fast: int, slow: int, smooth: int) -> list:
    """MACD crosses its signal line on its own side of zero."""
    B = D.bars(tf)
    m = [a - b for a, b in zip(ema(B.c, fast), ema(B.c, slow))]
    d = [a - b for a, b in zip(m, ema(m, smooth))]
    out = []
    for i in range(max(B.a, 1), B.n):
        if d[i] > 0 >= d[i - 1] and m[i] > 0:
            out.append((int(B.end[i]), 1))
        elif d[i] < 0 <= d[i - 1] and m[i] < 0:
            out.append((int(B.end[i]), -1))
    return out


def by_pullback(D: "Day", tf: int, fast: int, slow: int) -> list:
    """With the two averages: price comes back to them and closes beyond them again."""
    B = D.bars(tf)
    f, s = ema(B.c, fast), ema(B.c, slow)
    out, touched = [], False
    for i in range(B.a, B.n):
        if B.end[i] > 371:
            break
        a, b, o, c = min(f[i], s[i]), max(f[i], s[i]), B.o[i], B.c[i]
        side, below, above = 1 if f[i] > s[i] else -1, c < a, c > b
        if (side > 0 and below) or (side < 0 and above):
            touched = False
            continue
        if (side > 0 and B.l[i] <= b and o >= a) or (side < 0 and B.h[i] >= a and o <= b):
            touched = True
        if touched and ((side > 0 and above and c > o) or (side < 0 and below and c < o)):
            out.append((int(B.end[i]), side))
            touched = False
    return out


def by_gap(D: "Day", tf: int) -> list:
    """Price touches the gap that three candles of the day left open."""
    B = D.bars(tf)
    out, up, dn = [], None, None                                           # the open gap above which / below which: (near edge, far edge)
    for i in range(B.a, B.n):
        if B.end[i] > 371:
            break
        t = int(B.end[i])
        if up:
            if B.c[i] < up[1]:
                up = None
            elif B.l[i] <= up[0]:
                out.append((t, 1))
                up = None
        if dn:
            if B.c[i] > dn[1]:
                dn = None
            elif B.h[i] >= dn[0]:
                out.append((t, -1))
                dn = None
        if i - 2 >= B.a:
            if B.l[i] > B.h[i - 2]:
                up = (B.l[i], B.h[i - 2])
            if B.h[i] < B.l[i - 2]:
                dn = (B.h[i], B.l[i - 2])
    return out


def by_swing(D: "Day", tf: int, k: int) -> list:
    """A close beyond the last swing high or low, then the return to the candle where that move began."""
    B = D.bars(tf)
    h, lo, c = B.h, B.l, B.c
    out, top, bot, it, ib, up, dn, day = [], None, None, 0, 0, None, None, -1
    for i in range(max(2 * k, int(np.searchsorted(B.day, B.today - 10))), B.n):
        q = i - k
        near = [z for z in range(q - k, i + 1) if z != q]
        if all(h[z] < h[q] for z in near):
            top, it = h[q], q
        if all(lo[z] > lo[q] for z in near):
            bot, ib = lo[q], q
        if B.day[i] != day:
            day, up, dn = B.day[i], None, None
        now, t = B.day[i] == B.today and B.end[i] <= 371, int(B.end[i])
        if up:
            if c[i] < up[1]:
                up = None
            elif lo[i] <= up[0]:
                if now:
                    out.append((t, 1))
                up = None
        if dn:
            if c[i] > dn[1]:
                dn = None
            elif h[i] >= dn[0]:
                if now:
                    out.append((t, -1))
                dn = None
        if top is not None and c[i] > top:
            z = min(range(it, i + 1), key=lambda z: lo[z])
            up, top = (h[z], lo[z]), None
        if bot is not None and c[i] < bot:
            z = max(range(ib, i + 1), key=lambda z: h[z])
            dn, bot = (lo[z], h[z]), None
    return out


def by_hunt(D: "Day", tf: int) -> list:
    """A candle runs beyond the high or low of the last full hour from 09:15 and closes back inside it."""
    out = []
    for m in range(tf - 1, min(D.done, 371) + 1, tf):
        a = m - tf + 1
        x = a // 60 * 60
        c = D.close[m]
        if x < 60 or not np.isfinite(c) or not np.isfinite(D.high[a:m + 1]).any() or not np.isfinite(D.high[x - 60:x]).any():
            continue
        h, lo = float(np.nanmax(D.high[a:m + 1])), float(np.nanmin(D.low[a:m + 1]))
        u, d = float(np.nanmax(D.high[x - 60:x])), float(np.nanmin(D.low[x - 60:x]))
        if h > u > c > d:
            out.append((m, -1))
        elif lo < d < c < u:
            out.append((m, 1))
    return out


def reach(S, d: dict, cp: int, j: int, m: int, K: float, by: tuple = DW.REACH) -> tuple[float, float]:
    """(low, high) of a contract in minute m: its two snapshots, and beyond them `by[0]` times what NIFTY's own low and high of the
    minute say through the option's delta, and by[1] points."""
    a, b = S.ltp[cp, j, m], S.ltp[cp, j, m + 1]
    if not np.isfinite(a) and not np.isfinite(b):
        return math.nan, math.nan
    a, b = (float(x) if np.isfinite(x) else float(b if np.isfinite(b) else a) for x in (a, b))
    lo, hi = min(a, b), max(a, b)
    F, w, i = float(d["F"][m]), float(d["w"][m]), d["ix"][m]
    if np.isfinite(i).all() and F > 0 and w > 0:
        dl = .5 * (1 + math.erf((math.log(F / K) / w + w / 2) / math.sqrt(2))) - cp
        far = [(a + dl * (float(x) - float(i[0])) + b + dl * (float(x) - float(i[3]))) / 2 for x in (i[1], i[2])]
        lo, hi = lo - by[0] * max(lo - min(far), 0) - by[1], hi + by[0] * max(max(far) - hi, 0) + by[1]
    return max(lo, .05), hi


def by_option(D: "Day", n: int, tf: int) -> list:
    """The option at the money at the open closes under the low of its own first minutes: the call's break is a signal down, the
    put's a signal up."""
    S, op = D.S, D.open_px
    if not np.isfinite(op) or D.done < n - 1:
        return []
    j = int(round((math.floor(op / 50 + .5) * 50 - S.k0) / 50))
    if not 0 <= j < S.nK:
        return []
    K, low = S.k0 + 50 * j, [math.nan, math.nan]
    for cp in (0, 1):
        x = [reach(S, D.d, cp, j, m, K, OPENING)[0] for m in range(n) if D.traded(cp, j, m, 1)]
        low[cp] = min(x) if x else math.nan
    out, was = [], [False, False]
    for m in range(n, min(D.done, 369) + 1):
        if (m + 1) % tf:
            continue
        for cp in (0, 1):
            p = S.ltp[cp, j, m + 1]
            if not np.isfinite(low[cp]) or not np.isfinite(p) or not D.traded(cp, j, m, tf):
                continue
            u = bool(p < low[cp])
            if u and not was[cp]:
                out.append((m, -1 if cp == 0 else 1))
            was[cp] = u
    return out


ENTRY = {"range": by_range, "trend": by_trend, "macd": by_macd, "pullback": by_pullback, "gap": by_gap, "swing": by_swing, "hunt": by_hunt,
         "option": by_option}


# ── the sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────

BLANK = {"ix": ((375, 4), float), "X": ((375, len(FEATS)), np.float32), "F": ((375,), np.float32), "w": ((375,), np.float32),
         "lv": ((375,), np.float32)}


def load_day(path: Path) -> dict | None:
    if path.exists():
        try:
            with np.load(path, allow_pickle=False) as z:
                d = {k: np.array(z[k]) for k in BLANK}
                if all(d[k].shape == BLANK[k][0] for k in BLANK):
                    return {**d, "done": int(z["done"]), "dte": int(z["dte"]), "final": bool(z["final"]), "vix": float(z["vix"])}
        except Exception:  # noqa: BLE001 - an unreadable file is worked out again
            log.warning("unreadable %s", path)
    return None


def save_day(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **d)
    os.replace(tmp, path)


def stored_days(folder: Path, final_only: bool = False) -> list[str]:
    days = sorted(f.name[:10] for f in Path(folder).glob("????-??-??.npz"))
    return [x for x in days if not final_only or (load_day(Path(folder) / f"{x}.npz") or {}).get("final")]


class History:
    """What earlier sessions give to a later one: the option volume of each minute and the last India VIX. The study's until 24 Dec 2026
    (nifty_top10_seed.npz), this desk's own after that."""

    def __init__(self, before: str | None = None):
        with np.load(SEED_FILE, allow_pickle=False) as z:
            keep = [i for i, x in enumerate(z["days"]) if before is None or str(x) < before]
            self.days, self.dte = [str(z["days"][i]) for i in keep], [int(z["dte"][i]) for i in keep]
            self.lv, self.vix = [z["lv"][i].astype(float) for i in keep], [float(z["vix"][i]) for i in keep]

    def add(self, day: str, d: dict) -> None:
        self.days.append(day)
        self.dte.append(d["dte"])
        self.lv.append(np.where(d["lv"] > 0, d["lv"], np.nan).astype(float))              # no volume at all: a hole in the recording
        self.vix.append(d["vix"])


def seed_end() -> str:
    with np.load(SEED_FILE, allow_pickle=False) as z:
        return str(z["days"][-1])


def index_days(m) -> dict:
    """{day: [375, open high low close]} of a feeds.index_market series."""
    dates = [str(x) for x in np.asarray(m.date).astype("datetime64[D]")]
    out = {}
    for x, a, b in zip(dates, np.asarray(m.d0), np.asarray(m.d1)):
        base = int(np.datetime64(x, "s").astype(np.int64)) + 9 * 3600 + 15 * 60 - 19800
        r = (np.asarray(m.t[int(a):int(b)], np.int64) - base) // 60
        ok, X = (r >= 0) & (r < 375), np.full((375, 4), np.nan)
        for c, k in enumerate("ohlc"):
            X[r[ok], c] = np.asarray(getattr(m, k)[int(a):int(b)], float)[ok]
        if AUCTION[0] <= x <= AUCTION[1]:
            X[360:] = np.nan
        out[x] = X
    return out


class Day:
    """One recorded session: its quotes, NIFTY's sessions before it, and what is stored of it (`d`)."""

    def __init__(self, S, d: dict, before: np.ndarray):
        self.S, self.d, self.date = S, d, S.date
        self.done = d["done"]
        self.X = np.concatenate([before, d["ix"][None]])
        c = DW.ffill(d["ix"][:, 3])
        self.close = np.where(np.arange(375) <= self.done, c, np.nan)
        self.high, self.low = (np.where(np.isfinite(d["ix"][:, k]), d["ix"][:, k], self.close) for k in (1, 2))
        o = np.flatnonzero(np.isfinite(d["ix"][:, 0]))
        self.open_px = float(d["ix"][o[0], 0]) if len(o) else np.nan
        ends = lambda x, k: x[k][np.flatnonzero(np.isfinite(x[k]))[-1]]  # noqa: E731
        self.shut = np.array([ends(before[..., 3], i) for i in range(len(before))])
        self.scale = float(self.shut[-1]) / 25000.0                       # rupee and point levels move with NIFTY
        self.expiry_in = min(d["dte"], 5)
        self._bars: dict = {}
        self._entries: dict = {}

    def bars(self, tf: int) -> Bars:
        if tf not in self._bars:
            self._bars[tf] = Bars(self.X, tf, self.done)
        return self._bars[tf]

    def entries(self, rule: tuple) -> list:
        if rule not in self._entries:
            self._entries[rule] = ENTRY[rule[0]](self, *rule[1:])
        return self._entries[rule]

    def traded(self, cp: int, j: int, m: int, back: int) -> bool:
        """Did the contract trade in the `back` minutes that end with minute m?"""
        c = self.S.cum[cp, j]
        a, b = c[max(m + 1 - back, 0)], c[m + 1]
        return bool(np.isfinite(b) and b > 0 and not (np.isfinite(a) and b <= a))

    def feature(self, name: str, m: int) -> float:
        return float(self.d["X"][m, FEATS.index(name)])


def conditions(D: Day, G: dict, vix, vix_before: float) -> np.ndarray:
    """[375, FEATS]: every condition at the end of every minute, in the study's units."""
    F = {k: G[k] for k in CHAIN}
    de, c, T = DW.ffill(np.asarray(G["dayem"], float)), D.close, np.arange(375)
    ones, pc = np.ones(375), float(D.shut[-1])
    B5, B15 = D.bars(5), D.bars(15)
    hi, lo = np.maximum.accumulate(np.nan_to_num(D.high, nan=-1e9)), np.minimum.accumulate(np.nan_to_num(D.low, nan=1e9))
    F["pos"] = np.where(hi > lo, (c - lo) / (hi - lo) - .5, np.nan)
    F["dayavg"] = (c - np.cumsum(np.nan_to_num(c)) / np.maximum(np.cumsum(np.isfinite(c)), 1)) / de
    for k in (30, 60):
        F[f"r{k}"] = (c - DW.lag(c, k)) / de
    for n in (50, 200):
        F[f"e{n}"] = (c - B5.by_minute(ema(B5.c, n))) / de
    F["rsi15"] = B15.by_minute(rsi(B15.c, 14)) - 50
    F["adx15"] = B15.by_minute(adx(B15.h, B15.l, B15.c, 14))
    F["gap"], F["d5"] = (D.open_px - pc) / pc * 100 * ones, (pc / D.shut[-6] - 1) * 100 * ones
    span = np.nanmax(D.X[:-1, :, 1], 1) - np.nanmin(D.X[:-1, :, 2], 1)
    F["pdrange"] = span[-1] / span[-11:-1].mean() * ones
    F["dvixpd"] = vix / vix_before - 1
    F["vday5"] = np.where(np.asarray(G["_lv"], float) > 0, F["vday5"], np.nan)
    X = np.column_stack([np.asarray(F[k], np.float32) for k in FEATS])
    X[~np.isfinite(X) | (T[:, None] > D.done)] = np.nan
    return X


def day_of(S, hist: History, before: np.ndarray, yesterday: str, ix, bn, dte: int, folder: Path, over: bool) -> Day | None:
    """The session, brought forward to the newest minute the chain and both indices know. A minute already stored stays as it is."""
    path = folder / f"{S.date}.npz"
    d = load_day(path)
    if d is None:
        d = {k: np.full(shape, np.nan, kind) for k, (shape, kind) in BLANK.items()}
        d.update(done=-1, dte=dte, final=False, vix=np.nan)
    if not d["final"]:
        ix, bn = (np.full((375, 4), np.nan) if x is None else np.array(x, float) for x in (ix, bn))
        last = lambda x: int(np.flatnonzero(np.isfinite(x))[-1]) if np.isfinite(x).any() else -1  # noqa: E731
        upto = min(S.upto, 374)
        known = min(upto, last(ix[:, 3]), last(bn[:, 3]))
        if over or upto - known > LAG:             # an index feed that stopped: the option prices go on, and NIFTY's last price is in
            known = upto                           # every snapshot, so open trades still reach their exits
        if known > d["done"]:
            new = np.arange(d["done"] + 1, known + 1)
            spot = np.append(np.asarray(S.chain.spot, float), np.nan)[S.at]
            for m in new[~np.isfinite(ix[new, 3])]:
                if m > last(ix[:, 3]) and np.isfinite(spot[m + 1]):
                    a = spot[m] if np.isfinite(spot[m]) else spot[m + 1]
                    ix[m] = a, max(a, spot[m + 1]), min(a, spot[m + 1]), spot[m + 1]
            d["ix"][new] = ix[new]
            d["done"] = known
            D = Day(S, d, before)
            if np.isfinite(D.open_px):
                with warnings.catch_warnings(), np.errstate(all="ignore"):
                    warnings.simplefilter("ignore")
                    y, vix = before[-1], S.vix()
                    prev = (D.shut[-1], np.nanmax(y[:, 1]), np.nanmin(y[:, 2]))
                    past = {"lv": [x for x, k in zip(hist.lv, hist.dte) if k == d["dte"]][-5:]}
                    G = DW.signals(np.asarray(S.bars(), np.float32).astype(float), S.k0, d["ix"], bn[:, 3], vix, prev, d["dte"], past)
                    X = conditions(D, G, vix, hist.vix[-1] if hist.days and hist.days[-1] == yesterday else np.nan)
                d["X"][new] = X[new]
                for k in ("F", "w", "lv"):
                    d[k][new] = np.asarray(G[f"_{k}"], np.float32)[new]
                d["vix"] = float(vix[known])
        d["final"] = bool(over)
        if d["done"] >= 0:
            save_day(path, d)
    return Day(S, d, before) if d["done"] >= 0 else None


# ── money ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def fees(bought: float, sold: float, orders: int) -> float:
    """Angel One's option charges as the study took them: `bought` and `sold` in rupees of premium, `orders` in all."""
    brok, exch, sebi = 20.0 * orders, .000355299 * (bought + sold), 1e-6 * (bought + sold)
    return brok + exch + sebi + .18 * (brok + exch + sebi) + .0015 * sold + 3e-5 * bought


def usual_gap(p: float, m: int) -> float:
    """Half the bid/ask gap the study assumed."""
    return max(.15, .002 * p) * (2 if m < 5 else 1)


# ── one strategy, one session ────────────────────────────────────────────────────────────────────────────────────────

def agrees(v: V, D: Day, m: int, side: int) -> bool:
    for name, how, sign, limit in v.where:
        x = D.feature(name, m)
        x = abs(x) if how == "size" else x * side if how == "side" else x
        if not (x >= limit if sign == ">=" else x <= limit):                  # an unknown number never agrees
            return False
    return True


def choose(v: V, D: Day, cp: int, m: int) -> int:
    """The strike's row, or -1."""
    S, spot = D.S, float(D.close[m])
    if v.strike[0] == "itm":
        K = math.floor(spot / 50 + .5) * 50 + (50 if cp else -50) * v.strike[1]
        j = int(round((K - S.k0) / 50))
        return j if 0 <= j < S.nK else -1
    want, best = v.strike[1] * D.scale, (math.inf, -1)
    for j in range(S.nK):
        p = S.ltp[cp, j, m + 1]
        if np.isfinite(p) and p > 0 and D.traded(cp, j, m, 6) and abs(p - want) < best[0]:
            best = (abs(p - want), j)
    return best[1] if best[0] <= .4 * want else -1


def trades_of(v: V, D: Day, cash: float, over: bool, start_t: int = 0, may=None) -> tuple[list[dict], dict]:
    """The strategy's trades of the session so far, and its latest signal's fate. `cash`: its money at the start of the day.
    may(strike, call/put, snapshot time): False skips an entry this desk can no longer take (it was not recorded in time)."""
    fate = {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    out: list[dict] = []
    if D.expiry_in not in v.days:
        return out, fate
    S, free, signals = D.S, -1, D.entries(v.entry)
    for m, side in signals:
        if not v.first <= m <= v.last or (v.side and side != v.side) or S.t_of(m + 1) < start_t or not agrees(v, D, m, side):
            continue
        fate.update(n_today=fate["n_today"] + 1, last_t=S.t_of(m + 1), today=True, taken=False)
        if out and (out[-1]["open"] or m < free):
            fate["why"] = "a trade was already open"
            continue
        if len(out) >= v.most:
            fate["why"] = "the day's trades are used up"
            continue
        cp = 0 if side > 0 else 1
        j = choose(v, D, cp, m)
        if j < 0:
            fate["why"] = "no option at the wanted price or strike"
            continue
        e = next((u for u in range(m + 1, m + 4) if u <= 374 and S.quote(cp, j, u)), None)
        end = v.clock if e is None or not v.hold else min(v.clock, e + v.hold)
        if e is None or e >= end:
            fate["why"] = "waiting for the next quote" if e is None and not over and D.done < m + 3 else "no quote to buy at"
            continue
        buy = S.quote(cp, j, e)[1]
        a, b = S.cum[cp, j, max(m - 4, 0)], S.cum[cp, j, m + 1]
        volume = (b - (a if np.isfinite(a) else 0.0)) if np.isfinite(b) else 0.0
        lots = int(min(cash * min(v.share, .995) / (buy * LOT), volume // 250 * 25.0 / LOT))         # at most a tenth of 5 minutes' volume
        if lots < 1:
            fate["why"] = "not enough money left for one lot" if cash * min(v.share, .995) < buy * LOT else "the option trades too little"
            continue
        K = S.k0 + 50.0 * j
        if may is not None and not may(K, "P" if cp else "C", S.t_of(e)):
            fate["why"] = "the desk saw it too late"
            continue
        x = _run_trade(v, D, cp, j, K, m, side, e, end, buy, lots, [y for y in signals if y[0] > m] if v.flip else (), over)
        out.append(x)
        fate.update(taken=True, why=None)
        cash = max(cash + (0.0 if x["open"] else x["net"]), 0.0)
        free = x["free"]
    return out, fate


def _run_trade(v: V, D: Day, cp: int, j: int, K: float, m0: int, side: int, e: int, end: int, buy: float, lots: int, later, over: bool) -> dict:
    """One trade from its entry on snapshot e to its exit, or to the newest minute known."""
    S, done, spot, Q = D.S, D.done, float(D.close[m0]), lots * LOT
    kind, x = v.stop
    stop = buy * (1 - x / 100) if kind == "pct" else buy - x * D.scale if kind == "pts" and x * D.scale < buy else None
    against = x / 100 * spot if kind == "nifty" else None                     # NIFTY points
    risk, (kind, x) = buy - stop if stop is not None else None, v.target
    goal = buy * (1 + x / 100) if kind == "pct" else buy + x * D.scale if kind == "pts" else buy + x * risk if risk else None
    with_us = x * against if kind == "stop" and against else None
    first_stop, first_goal, top = stop, goal, buy
    behind = risk or buy + 1                                                  # ("same",) without a stop: the study's own distance
    sell = why = at = None
    est, free, out, m = False, None, None, e

    def at_bid(a: int):
        """(snapshot, bid) of the first two-sided quote from snapshot a on; the last price less a double spread when WAIT minutes have none."""
        for u in range(a, min(a + WAIT, 376) + 1):
            if u > done + 1:
                break
            if S.quote(cp, j, u):
                return u, S.quote(cp, j, u)[0], False
        if not over and done + 1 < a + WAIT:
            return None, None, False
        p = DW.ffill(S.ltp[cp, j, :min(a, 377) + 1])[-1]
        return a, max(float(p) - 2 * usual_gap(p, a), 0.0) if np.isfinite(p) else 0.0, True
    while True:
        if out or m >= end or (over and m > done):
            at, sell, est = at_bid(m)
            if sell is not None:
                why, free = out or "time", m - 1
            break
        if m > done:
            break
        lo, hi = reach(S, D.d, cp, j, m, K)
        if stop is not None and lo <= stop:
            op, q = S.ltp[cp, j, m], S.quote(cp, j, m)
            p = min(stop, float(op)) if np.isfinite(op) else stop
            sell = max(p - max(2 * usual_gap(p, m), (q[1] - q[0]) if q else 0.0), 0.0)
            sell, why, at, free = math.floor(round(sell / .05, 6)) * .05, "stop", m + 1, m
            break
        if goal is not None and m > e and hi >= goal + .05 - 1e-9:
            sell, why, at, free = goal, "target", m + 1, m
            break
        if np.isfinite(hi):
            top = max(top, hi)
        if v.trail == ("same",):
            stop = max(stop, top - behind) if stop is not None else stop
        elif v.trail and top >= buy * (1 + v.trail[0] / 100):
            stop = max(stop or 0.0, top * (1 - v.trail[1] / 100))
        if v.cost and top >= buy * (1 + v.cost / 100):
            stop = max(stop or 0.0, buy)
        gain = side * (D.close[m] - spot)
        if against is not None and gain <= -against:
            out = "stop"
        elif with_us is not None and gain >= with_us:
            out = "target"
        elif any(t <= m and s == -side for t, s in later):
            out = "signal"
        m += 1
    bid = next((S.quote(cp, j, u)[0] for u in range(min(done + 1, 376), e - 1, -1) if S.quote(cp, j, u)), buy)
    px = bid if sell is None else sell
    net = Q * (px - buy) - fees(Q * buy, Q * px, 2 * math.ceil(Q / 1800))
    return {"K": K, "cp": "P" if cp else "C", "side": side, "t": m0, "e": e, "buy": buy, "lots": lots, "sell": sell, "px": px, "net": net, "at": at,
            "why": why, "open": sell is None, "est": est, "last": bid, "free": free, "moved": stop is not None and stop != first_stop,
            "stop": stop if stop else None, "target": first_goal}


WHY = {"time": "time", "stop": "stop", "target": "target", "signal": "opposite signal"}


def trade_id(v: V, market: str, exp: str, K: float, cp: str, entry_t: int) -> str:
    return f"{v.id}|{market}|{DW.symbol(exp, K, cp)}|{entry_t}|1"


def clock(m: int) -> str:
    """The time at the end of minute m."""
    return f"{(556 + m) // 60}:{(556 + m) % 60:02d}"


def docs(v: V, market: str, D: Day, trades: list[dict]) -> list[dict]:
    """Ledger documents. `fixed_qty`: the lots the strategy itself chose. One unit risks the whole premium paid; r_net carries the
    trade's exact charges."""
    out, S = [], D.S
    for x in trades:
        Q, entry_t = LOT * x["lots"], S.t_of(x["e"])
        gross = Q * (x["px"] - x["buy"])
        why = "open" if x["open"] else ("moved stop" if x["why"] == "stop" and x["moved"] else WHY[x["why"]]) + (" (price estimated)" if x["est"] else "")
        out.append({
            "_id": trade_id(v, market, S.exp, x["K"], x["cp"], entry_t), "acct": v.id, "book": f"{v.id}|{market}", "mkt": market,
            "sym": DW.symbol(S.exp, x["K"], x["cp"]), "variant": v.id.split("-", 1)[1],
            "setup": f"{'Call' if x['cp'] == 'C' else 'Put'}, {x['lots']} lot{'s' if x['lots'] > 1 else ''}, signal at {clock(x['t'])}",
            "side": 1, "date": S.date, "entry_t": entry_t, "exit_t": None if x["open"] else S.t_of(x["at"]), "exit_date": S.date,
            "entry": round(x["buy"], 2), "stop": round(x["stop"], 2) if x["stop"] else None,
            "target": round(x["target"], 2) if x["target"] else None, "exit": round(x["px"], 2), "reason": why,
            "unit": round(x["buy"], 2), "fixed_qty": Q, "r_net": x["net"] / (Q * x["buy"]), "r_gross": gross / (Q * x["buy"]),
            "cost_r": (gross - x["net"]) / (Q * x["buy"]), "open": x["open"], "last": round(x["last"], 2), "rank": None})
    return out


# ── one pass over the ten ────────────────────────────────────────────────────────────────────────────────────────────

class Pass:
    """The sessions from `first` on. `chains`: the recorded sessions to trade or to bring up to date; every other finished session since
    the seed comes from the store, as history."""

    def __init__(self, chains: list, markets: dict, first: str, folder: Path, holidays, today: str, closed: bool = False):
        self.sessions = []
        by_day = {c.date: c for c in chains}
        H = History(min(by_day) if by_day else None)
        after = H.days[-1] if H.days else ""
        nifty, bank = index_days(markets["NIFTY"]), index_days(markets["BANKNIFTY"])
        for day in sorted(set(by_day) | {x for x in stored_days(folder) if after < x < today}):
            kept = load_day(folder / f"{day}.npz")
            if day not in by_day:
                if kept is not None and kept["done"] >= 0:
                    H.add(day, kept)
                    nifty.setdefault(day, kept["ix"])
                continue
            S = DW.Session(by_day[day])
            older = [x for x in sorted(nifty) if x < day and np.isfinite(nifty[x][:, 3]).sum() >= 200]
            if S.exp is None or S.empty or S.upto < 0 or len(older) < 25:
                continue
            over = day < today or closed
            D = day_of(S, H, np.stack([nifty[x] for x in older[-70:]]), older[-1], nifty.get(day), bank.get(day),
                       DW.trading_days_left(day, S.exp, holidays), folder, over)
            if D is None:
                continue
            if day >= first:
                self.sessions.append((D, over))
            H.add(day, D.d)

    def run(self, v: V, market: str, start_t: int, since: str = "", cash: float = CAPITAL, may=None) -> tuple[list[dict], dict]:
        """The strategy's ledger documents from `since` on; `cash`: its money before that day. may(trade id, entry time)."""
        out, fate = [], {}
        for D, over in self.sessions:
            if D.date < since:
                continue
            ask = None if may is None else (lambda K, cp, u, D=D: may(trade_id(v, market, D.S.exp, K, cp, u), u))
            tr, fate = trades_of(v, D, cash, over, start_t, ask)
            fate["today"] = fate["today"] and not over
            cash += sum(x["net"] for x in tr if not x["open"])
            out += docs(v, market, D, tr)
        return out, fate
