"""TH-04 in low volatility: the top 20 of 500 more versions, paper traded forward (22 Dec 2026).

The owner's ask (22 Dec 2026): "add these strategies to the Premium paper desk with Rs 10 lakh of paper money, starting
now". Twenty of 500 versions of TH-04 in low volatility (backend/research/delta_bt/th500.py: chosen on BTC 31 May 2017 -
21 Jun 2026, ranked by their money on Delta's BTCUSD 22 Jun - 21 Dec 2026; none passed the luck test). Their original
is already on the desk (TH-04-O007, hist_versions.run_reset). Paper only: never approved for real money.

The original: Renko bricks of 1% of the price, set again at every quarter; Ichimoku 9 / 26 / 52 on the bricks, the cloud
moved 26 bricks forward; long when a brick closes above the base line (kijun) and the cloud, short when below both; longs
leave when a brick closes below the cloud's top, shorts when one closes above the base line; TH-04's own stop 15% away;
taken only while the 1-hour ATR 14 is below its 30-day median. A version changes one to three of these (catalog.
TH4V_STRATEGIES, the study's own words):

  its TH-04 (a list of paper trades of its own)
    B.a/b/c      lines a / b / c instead of 9 / 26 / 52, the cloud moved b bricks forward
    B.now        the cloud not moved forward
    C.week       the brick set again every Monday 00:00 UTC, not every quarter
    H.kijun      enter on the base line alone (once the cloud exists)      H.cloud   enter on the cloud alone
    H.ten        the brick must also be beyond the fast line (tenkan)      H.fresh   only on the first brick of a signal
    H.chikou     the brick must also be beyond where price was b bricks ago
    G.wait       the low-volatility rule is part of the entry: while flat, a signal's later bricks may still enter once it holds
  the calm rule (last closed bar only; the median of 30 days unless said)
    F.orig  1h ATR 14 below its median       F.n7    1h ATR 7 below its median        F.d45   1h ATR 14 below its 45-day median
    F.q40   1h ATR 14 below its 40% quantile F.pct   ATR 14 / close below its median  F.4h    4h ATR 14 below its median
    F.1h4h  F.orig and F.4h                  F.rv24  the last 24 hourly log moves' standard deviation below its median
  filters at the entry, on the trade's side
    F02|s08_16   entries 08-16 UTC only      F04|skip_x   no entries on that UTC weekday
    F05|with     with the 1h EMA200 trend    N03|sma50_d  with the daily SMA50 trend   N06|mom_with  with the last 24 hours' move
    F10|breakout long in the top third of the last 24 hours' range, short in its bottom third
  K.25           the copy takes its profit 25% from the paper entry (Delta's take-profit)

How it runs: a "core" is one such TH-04. Its run starts flat at the quarter's (or week's) first minute, or a minute after
the old run's last trade closes when that is later; the brick is 1% of that minute's close, in whole dollars; its minutes
begin 150 days before the quarter (week); the run's trades are those entered before the next one, the last of them running
to its own exit. The desk carries on the study's own last runs (RESUME), so an account is its backtest continued: from its
start it takes the trades the backtest would have taken, never one that was open before. Each kept trade is priced as the
real-money engine's copy of it (hist_versions.copy_trade: 139.5 s and 167.3 s of delay, stops pulled in to 7%, Delta's
fees and funding), Rs 10 lakh, the whole money in each trade at 1x, one trade at a time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

import catalog as _CAT
import hist_versions as HV
from feeds import DELTA_COST, DELTA_HALF
from research import YE

HOUR, DAY = 3600, 86400
WARM_DAYS = 150                 # a run's minutes begin this many days before its quarter or week
BRICK = 0.01                    # 1% of the price
CATASTROPHE = 0.15              # TH-04's own stop, from the signal brick (yc_more.CATASTROPHE)
SETUP = {1: "TH04_RENKO_LONG", -1: "TH04_RENKO_SHORT"}
# (the quarter's or week's first second, the run's first flat minute) of each core's last run in the study, which read
# Delta's minutes to 21 Dec 2026 18:46 UTC: where the desk carries on (UTC: 1 Oct and 7 Oct 13:48; V006's 7 Oct 02:03;
# Monday 21 Dec 00:00, V020's 08:58)
_Q4, _WK = 1790812800, 1797811200
RESUME = {"": (_Q4, 1791380880), "B.10/30/60": (_Q4, 1791380880), "B.10/30/60+H.fresh": (_Q4, 1791380880),
          "H.ten": (_Q4, 1791380880), "H.chikou": (_Q4, 1791380880), "G.wait": (_Q4, 1791380880),
          "G.wait+H.kijun": (_Q4, 1791338580), "C.week": (_WK, _WK), "B.now+C.week": (_WK, _WK), "C.week+H.cloud": (_WK, 1797843480)}
WHY = {
    "F.orig": "only when the 1-hour ATR 14 is below its 30-day median", "F.n7": "only when the 1-hour ATR 7 is below its 30-day median",
    "F.d45": "only when the 1-hour ATR 14 is below its 45-day median", "F.q40": "only in the quietest 40% of the last 30 days' hours",
    "F.pct": "only when the 1-hour ATR 14, as a share of the price, is below its 30-day median",
    "F.4h": "only when the 4-hour ATR 14 is below its 30-day median",
    "F.1h4h": "only when both the 1-hour and the 4-hour ATR 14 are below their 30-day medians",
    "F.rv24": "only when the last 24 hourly moves are smaller than their 30-day median",
    "F02|s08_16": "entries only 1:30-9:30 pm IST (08-16 UTC)", "F04|skip_fri": "no Friday entries (UTC)",
    "F04|skip_sun": "no Sunday entries (UTC)", "F05|with": "only with the 1-hour EMA 200 trend",
    "F10|breakout": "longs only near the 24-hour high, shorts only near the 24-hour low",
    "N03|sma50_d": "only with the daily SMA 50 trend", "N06|mom_with": "only when the last 24 hours' move agrees with the trade"}


# ── the versions ─────────────────────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Core:
    """One TH-04 of its own: its settings (the study's words, "" = the original's)."""
    name: str

    @property
    def parts(self) -> list[str]:
        return [x for x in self.name.split("+") if x]

    @property
    def lines(self) -> tuple[int, int, int, int]:
        """(tenkan, kijun, span B, how many bricks the cloud is moved forward)."""
        b = next((x[2:] for x in self.parts if x.startswith("B.")), "")
        if b == "now":
            return 9, 26, 52, 0
        t, k, s = (int(x) for x in b.split("/")) if b else (9, 26, 52)
        return t, k, s, k

    @property
    def weekly(self) -> bool:
        return "C.week" in self.parts

    @property
    def entry(self) -> str:
        return next((x[2:] for x in self.parts if x.startswith("H.")), "")

    @property
    def wait(self) -> bool:
        return "G.wait" in self.parts

    def next_reset(self, q0: int) -> int:
        return q0 + 7 * DAY if self.weekly else HV.quarter(q0)[1]


@dataclass(frozen=True)
class Version:
    id: str             # the desk account
    book: str           # its original's book
    vid: str            # the study's version id
    settings: str
    max_open: int
    rank: int           # its place in the six months' test

    spec = {}           # hist_versions.levels: no change of its own to the stop or the target of the trade it is given

    @property
    def parts(self) -> list[str]:
        return self.settings.split("+")

    @property
    def core(self) -> Core:
        return Core("+".join(x for x in self.parts if x[:2] in ("B.", "C.", "G.", "H.")))

    @property
    def target(self) -> float | None:
        return next((float(x[2:]) / 100 for x in self.parts if x.startswith("K.")), None)

    @property
    def filters(self) -> list[str]:
        """The calm rule (a waiting core holds its own), then the entry filters."""
        calm = [x for x in self.parts if x.startswith("F.")] or ["F.orig"]
        return ([] if self.core.wait else calm) + [x for x in self.parts if "|" in x]


VERSIONS = tuple(Version(*r[:6]) for r in _CAT.TH4V_STRATEGIES)
BY_ID = {v.id: v for v in VERSIONS}
assert all(v.core.name in RESUME and set(v.filters) <= set(WHY) for v in VERSIONS), "a version the module does not know"


# ── what was known at the entry ────────────────────────────────────────────────────────────────────────────────────

def _atr(b: pd.DataFrame, n: int) -> pd.Series:
    c = b["c"].shift()
    tr = pd.concat([b["h"] - b["l"], (b["h"] - c).abs(), (b["l"] - c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


class Known:
    """The calm rules and entry filters of every hour from `since`, from bars that had closed by its start (th500.vol_rules,
    versions.masks; nothing they read changes within an hour)."""

    def __init__(self, m, fund, since: int):
        self.h0 = int(since) // HOUR * HOUR
        t = np.arange(self.h0, int(m.t[-1]) + 1, HOUR, dtype=np.int64)
        h1, h4 = HV.hour_bars(m.t, m.o, m.h, m.l, m.c), HV.bars(m.t, m.o, m.h, m.l, m.c, 4 * HOUR)
        med = lambda x, n: x.rolling(n, min_periods=n // 3).median()                             # noqa: E731
        i1, i4 = (np.searchsorted(b.index.to_numpy(np.int64), t - sec, side="right") - 1 for b, sec in ((h1, HOUR), (h4, 4 * HOUR)))
        on = lambda x, i: np.where(i >= 0, x.to_numpy(bool)[np.maximum(i, 0)], False)            # noqa: E731
        a, a7, a4 = _atr(h1, 14), _atr(h1, 7), _atr(h4, 14)
        rel, rv = a / h1["c"], np.log(h1["c"]).diff().rolling(24).std(ddof=0)
        self.calm = {"F.orig": on(a < med(a, 720), i1), "F.n7": on(a7 < med(a7, 720), i1), "F.d45": on(a < med(a, 1080), i1),
                     "F.q40": on(a < a.rolling(720, min_periods=240).quantile(0.4), i1), "F.pct": on(rel < med(rel, 720), i1),
                     "F.rv24": on(rv < med(rv, 720), i1), "F.4h": on(a4 < med(a4, 180), i4)}
        self.calm["F.1h4h"] = self.calm["F.orig"] & self.calm["F.4h"]
        F = HV.features(m, t, fund)
        g = {k: F[k].to_numpy(float) for k in ("c", "ema200", "cd", "sma50_d", "c24")}
        hi, lo = (HV._at(x.to_numpy(float), i1) for x in (h1["h"].rolling(24, min_periods=24).max(),
                                                          h1["l"].rolling(24, min_periods=24).min()))
        hour, wd = t % DAY // HOUR, F["wd"].to_numpy()
        with np.errstate(invalid="ignore", divide="ignore"):
            pos = (g["c"] - lo) / (hi - lo)
            side = {"F05|with": g["c"] - g["ema200"], "N03|sma50_d": g["cd"] - g["sma50_d"], "N06|mom_with": g["c"] - g["c24"]}
            self.long = {k: x > 0 for k, x in side.items()} | {"F10|breakout": pos >= 2 / 3}
            self.short = {k: x < 0 for k, x in side.items()} | {"F10|breakout": pos <= 1 / 3}
        both = self.calm | {"F02|s08_16": (hour >= 8) & (hour < 16), "F04|skip_fri": wd != 4, "F04|skip_sun": wd != 6}
        self.long |= both
        self.short |= both

    def ok(self, name: str, t: np.ndarray, side: np.ndarray) -> np.ndarray:
        i = (np.asarray(t, np.int64) - self.h0) // HOUR
        return np.where(np.asarray(side) > 0, self.long[name][i], self.short[name][i])


# ── one core's own trades (yc_more's Renko and Ichimoku, yc_run's book) ────────────────────────────────────────────────

def bricks(c: np.ndarray, box: float, i0: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """yc_more.renko_grid from row i0, in whole boxes: (direction, close / box, row) of each brick. A brick needs a close
    a whole box beyond the last one, two boxes to turn."""
    q = c[i0:] / box
    fl, ce = np.floor(q), np.ceil(q)
    k = np.flatnonzero((fl[1:] != fl[:-1]) | (ce[1:] != ce[:-1])) + 1
    dirs, lvl, rows = [], [], []
    top = bot = int(np.rint(q[0]))
    for r, f, e in zip((k + i0).tolist(), fl[k].astype(np.int64).tolist(), ce[k].astype(np.int64).tolist()):
        if f > top:
            n = f - top
            dirs += [1] * n
            lvl += range(top + 1, f + 1)
            rows += [r] * n
            top, bot = f, f - 1
        elif e < bot:
            n = bot - e
            dirs += [-1] * n
            lvl += range(bot - 1, e - 1, -1)
            rows += [r] * n
            bot, top = e, e + 1
    return np.asarray(dirs, np.int64), np.asarray(lvl, np.int64), np.asarray(rows, np.int64)


def _mid(hi: np.ndarray, lo: np.ndarray, n: int) -> np.ndarray:
    """The middle of the last n bricks' range."""
    out = np.full(len(hi), np.nan)
    if len(hi) >= n:
        w = np.lib.stride_tricks.sliding_window_view
        out[n - 1:] = (w(hi, n).max(axis=1) + w(lo, n).min(axis=1)) / 2
    return out


def _shift(x: np.ndarray, n: int) -> np.ndarray:
    if n == 0:
        return x
    out = np.full(len(x), np.nan)
    if n < len(x):
        out[n:] = x[:len(x) - n]
    return out


def rules(core: Core, dirs: np.ndarray, lvl: np.ndarray, rows: np.ndarray):
    """(long entry, short entry, long exit, short exit) on every brick. Entries only on a minute's last brick, once every
    line exists; exits on any brick."""
    x, op = lvl.astype(float), lvl - dirs
    hi, lo = np.maximum(op, lvl).astype(float), np.minimum(op, lvl).astype(float)
    T, K, S, sh = core.lines
    ten, kij = _mid(hi, lo, T), _mid(hi, lo, K)
    sa, sb = _shift((ten + kij) / 2, sh), _shift(_mid(hi, lo, S), sh)
    with np.errstate(invalid="ignore"):
        top, bot = np.maximum(sa, sb), np.minimum(sa, sb)
        up, dn = (x > kij) & (x > top), (x < kij) & (x < bot)
        if core.entry == "cloud":
            up, dn = x > top, x < bot
        elif core.entry == "kijun":
            up, dn = x > kij, x < kij
        elif core.entry == "ten":
            up, dn = up & (x > ten), dn & (x < ten)
        elif core.entry == "chikou":
            back = _shift(x, K)
            up, dn = up & (x > back), dn & (x < back)
        elif core.entry == "fresh":
            up, dn = up & ~np.concatenate([[False], up[:-1]]), dn & ~np.concatenate([[False], dn[:-1]])
        elif core.entry:
            raise KeyError(core.entry)
        xl, xs = x < np.fmax(sa, sb), x > kij
    ok = np.concatenate([rows[1:] != rows[:-1], [True]]) & np.isfinite(kij) & np.isfinite(sa) & np.isfinite(sb)
    return up & ok, dn & ok, xl, xs


def walk(core: Core, m, known: Known, q0: int, s: int, q1: int) -> list:
    """The core's paper trades (yt_engine.Trade) of the run that is flat at s, entered before q1: in at the open after the
    signal's minute, out at the open after the first brick that says so, or at the 15% stop; one still open is marked at the
    last close with reason "time"."""
    n = len(m.t)
    box = float(max(1.0, round(float(m.c[HV._row_at(m, s)]) * BRICK)))
    dirs, lvl, rows = bricks(m.c, box, HV._row_at(m, (q0 // DAY - WARM_DAYS) * DAY))
    if not len(lvl):
        return []
    up, dn, xl, xs = rules(core, dirs, lvl, rows)
    sig = np.flatnonzero((up | dn) & (rows + 1 < n))
    et = m.t[rows[sig] + 1]
    sig = sig[(et >= s) & (et < q1)]
    if core.wait:
        sig = sig[known.ok("F.orig", m.t[rows[sig] + 1], np.ones(len(sig)))]
    at, leave = rows[sig], {1: rows[xl], -1: rows[xs]}
    out, i = [], 0
    while i < len(sig):
        b = int(sig[i])
        side, k = (1 if up[b] else -1), int(rows[b]) + 1
        slip = DELTA_COST.pct_slip * m.o[k]
        entry = float(m.o[k] + side * (DELTA_HALF + slip))
        stop = float(lvl[b] * box * (1 - side * CATASTROPHE))
        if not (entry - stop) * side > 0:
            i += 1
            continue
        j = int(np.searchsorted(leave[side], k, "left"))
        x = int(leave[side][j]) + 1 if j < len(leave[side]) else n
        z = min(x, n - 1) + 1
        hit = HV._first(m.l[k:z] - DELTA_HALF <= stop if side > 0 else m.h[k:z] + DELTA_HALF >= stop)
        if hit >= 0:
            x, reason = k + hit, "stop"
            gap = m.o[x] - side * DELTA_HALF
            px = (min(stop, gap) if side > 0 else max(stop, gap)) - side * slip
        elif x > n - 1:
            x, px, reason = n - 1, m.c[n - 1], "time"
        else:
            px, reason = m.o[x] - side * (DELTA_HALF + slip), "exit_signal"
        r = 2 * box                                             # TH-04's unit: a turn of two bricks
        gross, cost = side * (float(px) - entry), DELTA_COST.pct_comm * (entry + float(px))
        out.append(YE.Trade(
            market="BTCUSD", strategy="TH-04", variant=core.name or "orig", setup=SETUP[side], day=int(m.day[k]),
            date=str(m.date[m.day[k]]), split="", excluded=False, side=side, sig_k=k - 1, entry_k=k, exit_k=x, entry=entry, stop=stop,
            target=math.nan, exit=float(px), reason=reason, risk=r, r_gross=gross / r, r_net=(gross - cost) / r, cost_r=cost / r,
            rows_held=x - k + 1, mfe_r=math.nan, mae_r=math.nan))
        if reason == "time":
            break
        i = int(np.searchsorted(at, x, "right"))               # a signal in the exit's own minute is not taken
    return out


def is_open(m, t) -> bool:
    return t.reason == "time" and t.exit_k == len(m.t) - 1


def follow(core: Core, m, known: Known, q0: int, s: int) -> tuple[list, list[tuple[int, int]]]:
    """(the core's paper trades from its run (q0, s) to the newest minute, run after run; where each following run began)."""
    out, nxt = [], []
    while True:
        q1 = core.next_reset(q0)
        if s < q1:                                              # else the old run's last trade outlived this one's whole span
            if s > int(m.t[-1]):                                # its first minute is not here yet
                return out, nxt
            new = walk(core, m, known, q0, s, q1)
            out += new
            if int(m.t[-1]) < q1 or (new and is_open(m, new[-1])):
                return out, nxt                                 # the span, or its last trade, still runs
            s = max([q1] + [int(m.t[x.exit_k]) + 60 for x in new[-1:]])
        q0 = q1
        nxt.append((q0, s))


# ── one pass of the desk ───────────────────────────────────────────────────────────────────────────────────────────

def resume(v: Version, state: dict | None) -> tuple[int, int]:
    """(q0, s) of the run a pass begins with: the book's own (premium_books.reset), else the study's last."""
    return (int(state["q0"]), int(state["s"])) if state and state.get("s") else RESUME[v.core.name]


def first_day(runs) -> date:
    """The first UTC day the runs' minutes are needed from."""
    return datetime.fromtimestamp(min(q0 for q0, _s in runs), timezone.utc).date() - timedelta(days=WARM_DAYS)


class Pass:
    """The minutes and what is worked out from them once a pass: the calm rules, the filters and each core's trades."""

    def __init__(self, m, fund, runs):
        self.m, self.fund, self.cores = m, fund, {}
        self.known = Known(m, fund, min(s for _q0, s in runs))

    def run(self, v: Version, since_t: int, state: dict | None, final_day: str) -> tuple[list, dict, dict | None]:
        """(the version's copies entered on paper at or after since_t, the latest of its core's trades and what became of it,
        the run the next pass can begin with or None). A run is done with a day after the next one starts: its trades are
        sealed by then, and later passes leave it out."""
        m, at = self.m, resume(v, state)
        key = (v.core.name, at)
        if key not in self.cores:
            self.cores[key] = follow(v.core, m, self.known, *at)
        legs, later = self.cores[key]
        final_t = int(datetime.fromisoformat(final_day).replace(tzinfo=timezone.utc).timestamp()) + DAY
        nxt = next(({"q0": a, "s": b} for a, b in reversed(later) if b + DAY <= final_t), None)
        own = [t for t in legs if int(m.t[t.entry_k]) >= since_t]
        if not own:
            if not legs or not is_open(m, legs[-1]):
                return [], {}, nxt
            return [], {"last_t": int(m.t[legs[-1].entry_k]), "today": True, "n_today": 0, "taken": False,
                        "why": "it opened before this account started; the next one can be taken"}, nxt
        et, side = np.array([int(m.t[t.entry_k]) for t in own]), np.array([t.side for t in own])
        masks = {f: self.known.ok(f, et, side) for f in v.filters}
        out, why = [], [next((WHY[f] for f in v.filters if not masks[f][i]), None) for i in range(len(own))]
        for i, t in enumerate(own):
            if why[i]:
                continue
            tgt = t.entry * (1 + t.side * v.target) if v.target else math.nan
            c, why[i] = HV.copy_trade(v, HV.replace(t, target=tgt), m, self.fund, is_open(m, t))
            if c is not None:
                out.append(HV.replace(c, variant=v.vid))
        today = int(m.t[-1]) // DAY                             # a setup whose trade still runs in its TH-04 is the current one
        return out, {"last_t": int(et[-1]), "today": bool(et[-1] // DAY == today or is_open(m, own[-1])),
                     "n_today": int((et // DAY == today).sum()), "taken": why[-1] is None, "why": why[-1]}, nxt
