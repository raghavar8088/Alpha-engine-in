"""The last 14 NIFTY weekly-option strategies of the 75 that were taken from YouTube videos and backtested, on paper (catalog.NVR; the owner, 30 Dec 2026:
"if any strategies are not added add those also to the premium strategies module for the paper trading").

The rules are the originals (version V000) of the study in D:/intraday_ai_data/btc484bt on the owner's PC, strats/sNNN_N.py: what each video teaches, with
its gaps filled as the study's "choices" say. Nothing is tuned, never tune it. Over 23 Dec 2024 - 17 Dec 2026, on the exchange's real 1-minute option prices,
ALL 14 LOST MONEY. Only the days from their start on test them on paper.

The clock, the prices and the charges are those of nifty_videos.py (the first twelve of the same study): a decision uses what is known at the end of minute
k (09:15 + k) and trades on the recorded snapshot right after it, bought at the ask and sold at the bid. New here: an order that is there before the market
opens (055-2), several lots in one position (023-1, 007-2), and a position whose legs are closed and replaced one by one (024-1, 040-1, 007-1, 007-2).

They are worked out by a small job of their own (nifty_rest_job), never in the desk's index pass. Numpy only. Nothing here can reach a broker."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

import nifty_videos as NV
from nifty_videos import Day, Index, _side, bollinger, leg, mm, net_of, rma, true_range
from nifty_videos_more import _buy, _first, _touch, _up, ema, rolling, sma, spread, swings

BUYS, SELLS = "NIFTY_NVR", "NIFTY_NVRS"          # bought options, sold options (catalog.MONEY)
LAST = mm(1500)
KEEP_DAYS = 12                                   # calendar days for which finished trades stay in a book's file, so that the desk cannot miss one


# ── one book ─────────────────────────────────────────────────────────────────────────────────────────────────────────

def blocked(legs: list) -> float:
    """About the rupees a broker blocks for sold options of one expiry, one lot each: the most they can lose there with NIFTY up to 12% away (as yt592 does)."""
    at = sum(x["K"] for x in legs) / len(legs)
    return max(0.0, *(NV.LOT * sum(max((s - x["K"]) * (1 if x["cp"] == "C" else -1), 0.0) - x["in"] for x in legs) for s in (.88 * at, 1.12 * at)))


class Book(NV.Book):
    """nifty_videos.Book, and besides: orders from before the open, more than one lot, and its finished trades of the last days."""

    def __init__(self, rule, state: dict | None = None, start_t: float = 0, cut_t: float = 0):
        super().__init__(rule, state, start_t, cut_t)
        self.s.setdefault("old", [])

    def flat(self, k: int) -> bool:
        """Flat, and minute k is not older than the one in which the last exit was decided."""
        return not self.busy and k >= self.mem.get("free", 0) - 1

    def open(self, D: Day, k: int, legs: list, say: str, view: int = 0, xmin: int = 360, until: str | int = "day", **out) -> None:
        super().open(D, k, legs, say, view, xmin, until, **out)
        self.mem.setdefault("log", {})[str(k)] = None                                    # an order of today: None while it waits or is held

    def _drop(self, g: dict, why: str) -> None:
        super()._drop(g, why)
        if g["day"] == self.s["day"]:
            self.mem.setdefault("log", {})[str(g["k"])] = -1                             # never filled

    def _out(self, D: Day, g: dict, x: dict, u: int, px: float, why: str, est: bool = False) -> None:
        super()._out(D, g, x, u, px, why, est)
        if g.get("shut") and g["day"] == D.date:
            self.mem.setdefault("log", {})[str(g["k"])] = u                              # closed on that snapshot
        if self.rule.closed:
            self.rule.closed(self, g, x)

    def work(self, D: Day) -> None:
        was = self.s["day"], self.s["over"]
        super().work(D)
        if self.rule.night and was != (D.date, True) and (self.s["day"], self.s["over"]) == (D.date, True) and D.t_of(0) >= self.start_t:
            self.rule.night(self, D)

    def _minute(self, D: Day, m: int) -> None:
        if m == 0 and self.rule.first and D.t_of(0) >= self.start_t:                     # what yesterday's close has decided, at the first quotes
            self.rule.first(self, D)
            for g in self.s["groups"]:
                if not g.get("shut") and g["legs"][0].get("in") is None:
                    self._fill(D, g, 0)
        super()._minute(D, m)
        for g in [g for g in self.s["groups"] if g.get("split") and g["legs"][0].get("in") is not None]:
            self.s["groups"].remove(g)                                                   # opened together, closed one by one
            self.s["groups"] += [{**g, "legs": [x], "split": False} for x in g["legs"]]

    def docs(self, acct: str | None = None) -> list[dict]:
        """Ledger documents: the finished trades of the last days and everything still in the book."""
        every, out = self.s["groups"], list(self.s["old"])
        held = [x for g in every for x in g["legs"] if x.get("in") is not None and x.get("out") is None]
        try:
            for g in every:
                self.s["groups"] = [g]
                for d in super().docs(self.rule.market, acct, g.get("lots", 1)):
                    out.append({**d, "_id": d["_id"] + (f"|{g['lot']}" if g.get("lot") else "")})      # two lots of one contract bought at the same time
                    if self.rule.market == SELLS:                                        # one leg a group; what both block is stated by the first one held
                        x = g["legs"][0]
                        out[-1]["margin_inr"] = round(blocked([x] if x.get("out") is not None else held) if x.get("out") is not None or x is held[0] else 0.0, 2)
        finally:
            self.s["groups"] = every
        return out

    def save(self, folder: Path) -> None:
        since = (date.fromisoformat(self.s["day"]) - timedelta(days=KEEP_DAYS)).isoformat() if self.s["day"] else ""
        self.s["old"] = [d for d in self.docs() if not d["open"] and d["exit_date"] >= since]
        super().save(folder)


@dataclass(frozen=True)
class Rule:
    id: str                                      # the account
    sid: str                                     # the study's number: video-strategy
    market: str                                  # BUYS or SELLS
    at: Callable = field(repr=False)
    out: Callable | None = field(default=None, repr=False)               # out(book, day, group, m): its own reason to close at the end of minute m
    first: Callable | None = field(default=None, repr=False)             # first(book, day): its orders from before the open
    night: Callable | None = field(default=None, repr=False)             # night(book, day): what the finished session leaves for the next one
    closed: Callable | None = field(default=None, repr=False)            # closed(book, group, leg): a leg of it was just closed


# ── bought on the option's own price ─────────────────────────────────────────────────────────────────────────────────

def call_931(b: Book, D: Day, k: int) -> None:
    """371-1: the ATM call at 09:31 every day, stop 30 points, target 60 points on its own price."""
    if k == mm(931) - 1:
        b.open(D, k, [leg("C", D.atm(k), D.exps[0], 1, stop=("pts", 30.0), gain=60.0)], "9:31: the ATM call, every day", 1)


def range_call(b: Book, D: Day, k: int) -> None:
    """371-2: NIFTY passes the high of 09:15-09:30 for the first time: the ATM call, stop and target 30 points. Once a day."""
    if 15 <= k <= LAST and not b.mem.get("used") and D.X[k, 1] > (top := float(D.X[:15, 1].max())):
        b.mem["used"] = True
        b.open(D, k, [leg("C", D.atm(k), D.exps[0], 1, stop=("pts", 30.0), gain=30.0)], f"The first 15 minutes' high {top:,.0f} passed", 1)


# ── bought on 5-minute candles and averages ──────────────────────────────────────────────────────────────────────────

def _two_emas(ix: Index):
    """5-minute candles: EMA 9 and 15, ATR 14, and what the two averages rose since the candle before."""
    def make():
        b = ix.bars(5)
        ok = b["real"]
        H, L, C = (b[x][ok] for x in "HLC")
        f, s = ema(C, 9), ema(C, 15)
        return [spread(x, ok) for x in (f, s, rma(true_range(H, L, C), 14), np.diff(f, prepend=np.nan), np.diff(s, prepend=np.nan))]
    return ix.memo("two emas", make)


def _taught_candle(B: dict, j: int, s: int) -> bool:
    """A pin bar, an engulfing candle or one with a body of 70% or more, for a purchase of calls (s +1) or puts."""
    o, h, l, c, o1, c1 = (float(v) for v in (B["O"][j], B["H"][j], B["L"][j], B["C"][j], B["O"][j - 1], B["C"][j - 1]))
    body, rng, up, dn = abs(c - o), h - l, h - max(o, c), min(o, c) - l
    if not rng > 0:
        return False
    if s < 0:
        up, dn = dn, up
    pin = dn >= 2 * body and up <= .25 * rng
    engulf = s * (c - o) > 0 > s * (c1 - o1) and s * (c - o1) >= 0 >= s * (o - c1) and body > abs(c1 - o1)
    return pin or engulf or (s * (c - o) > 0 and body >= .7 * rng)


def ema_candle(b: Book, D: Day, k: int) -> None:
    """061-1: a 5-minute candle comes back to the rising EMA 9 above the EMA 15 and closes beyond both as a pin bar, an engulfing or a full candle
    (mirrored for puts); one strike in the money, stop at the candle's end, target twice that."""
    if k % 5 != 4 or not mm(920) <= k <= LAST or not b.free(k):
        return
    B, j = D.ix.bars(5), b.bar(D, 5, k)
    f, w, a, df, dw = (float(x[j]) for x in _two_emas(D.ix))
    h, l, c = (float(B[x][j]) for x in "HLC")
    if a != a:
        return
    s = 1 if f > w and min(df, dw) > max(.2 * a, 0) and l <= f and c > f else -1 if f < w and max(df, dw) < min(-.2 * a, 0) and h >= f and c < f else 0
    if not s or not _taught_candle(B, j, s):
        return
    stop = l if s > 0 else h
    if s * (c - stop) >= 1.0:
        _buy(b, D, k, s, f"Back to the 9 EMA, {_up(s)} again", stop, c + 2.0 * (c - stop), K=D.atm(k) - 50 * s)


def wrong_colour(b: Book, D: Day, g: dict, m: int) -> str | None:
    """061-1: out as soon as the running 5-minute candle turns to the other colour (at a minute's end)."""
    return "the candle turned to the other colour" if (float(D.X[m, 3]) - float(D.X[m - m % 5, 0])) * g["view"] < 0 else None


def _ema20(ix: Index):
    """5-minute candles: the EMA 20, and which closes are above and below it."""
    def make():
        b = ix.bars(5)
        e = spread(ema(b["C"][b["real"]], 20), b["real"])
        with np.errstate(invalid="ignore"):
            return e, b["C"] > e, b["C"] < e
    return ix.memo("ema 20", make)


def _cross_break(D: Day, k: int, log: dict):
    """027-1's purchase due at minute k: (side, level, EMA 20), or None. The day's finished 5-minute candles are read from the first one on, as a trader
    does: cross, one of the next two candles of the other colour, the break of its end. log: what became of the orders of today (Book.mem)."""
    B, (E, above, below) = D.ix.bars(5), _ema20(D.ix)
    z, n, X = D.i * B["n"], (k + 1) // 5, D.X                                            # n: candles finished by the end of minute k
    O, H, L, C = (B[x][z:z + n] for x in "OHLC")
    free, j = -1, 0
    while j < n:
        if 5 * j + 4 < free - 1 or E[z + j] != E[z + j]:
            j += 1
            continue
        s = 1 if C[j] > O[j] and above[z + j] and z + j and below[z + j - 1] else -1 if C[j] < O[j] and below[z + j] and z + j and above[z + j - 1] else 0
        if not s:
            j += 1
            continue
        wrong, ref, back = below if s > 0 else above, None, None
        for c in (j + 1, j + 2):
            if c >= n:
                return None                                                              # not known yet
            if wrong[z + c]:
                back = c
                break
            if (C[c] - O[c]) * s < 0:
                ref = c
                break
        if ref is None:
            j = back if back is not None else j + 1
            continue
        at, hit, c = float(H[ref] if s > 0 else L[ref]), None, ref + 1
        while 5 * c <= LAST:
            lo, hi = max(5 * c, mm(920), free), min(5 * c + 4, LAST, k)
            if hi >= lo and (x := _first(X[lo:hi + 1, 1] > at if s > 0 else X[lo:hi + 1, 2] < at)) is not None:
                hit = lo + x
                break
            if c >= n:
                return None
            if wrong[z + c]:
                break
            c += 1
        if hit is None:
            j = max(c, j + 1)
            continue
        line = float(E[z + (hit + 1) // 5 - 1])
        if not s * (at - line) > .5:
            j = c + 1
        elif hit == k:
            return s, at, line
        elif (u := log.get(str(hit), -1)) is None:
            return None                                                                  # still held
        elif u < 0:
            j = c + 1                                                                    # never filled
        else:
            free, j = u, c                                                               # the candle of the break may itself be the one that closed it
    return None


def cross_break(b: Book, D: Day, k: int) -> None:
    """027-1: a 5-minute close across the EMA 20, a candle of the other colour, and NIFTY passes its end. Target three times the way to the EMA 20."""
    if mm(920) <= k <= LAST and not b.busy and (x := _cross_break(D, k, b.mem.get("log", {}))):
        s, at, line = x
        b.open(D, k, [leg(_side(s), D.atm(k), D.exps[0], 1)], f"EMA 20 crossed {_up(s)}, candle broken at {at:,.0f} · out on a 5-minute close back across "
               f"the EMA 20 · NIFTY target {at + 3.0 * (at - line):,.0f}", s, itgt=at + 3.0 * (at - line))


def back_across(b: Book, D: Day, g: dict, m: int) -> str | None:
    """027-1: out on a 5-minute close on the wrong side of the EMA 20."""
    if m % 5 != 4 or m > D.known:
        return None
    _, above, below = _ema20(D.ix)
    return "closed back across the EMA 20" if (below if g["view"] > 0 else above)[b.bar(D, 5, m)] else None


def _patterns(D: Day) -> list:
    """023-1's double bottoms (+1) and tops (-1) of the day on 5-minute candles: (minute of the decision, side, close, neckline, the two lows, where the move
    down started). First low outside the Bollinger band (20, 2), a second one that breaks it and closes back, two closes beyond the neckline, all
    within 12 candles and without touching the other band."""
    def line():
        B = D.ix.bars(5)
        hi, lo = bollinger(B["C"], 20, 2.0)
        a = np.arange(len(hi))
        with np.errstate(invalid="ignore"):
            return hi, lo, np.maximum.accumulate(np.where(B["H"] >= hi, a, -1)), np.maximum.accumulate(np.where(B["L"] <= lo, a, -1))
    B, (top, low, t_up, t_dn) = D.ix.bars(5), D.ix.memo("bands 5", line)
    a0 = D.i * B["n"]
    z = a0 + int(B["real"][a0:a0 + B["n"]].sum())
    out = []
    for s in (1, -1):                                                                    # a top is read as a bottom upside down
        Lw, Hw, Cw = ((B["L"] if s > 0 else -B["H"])[a0:z], (B["H"] if s > 0 else -B["L"])[a0:z], s * B["C"][a0:z])
        near, far, n = (low if s > 0 else -top)[a0:z], (top if s > 0 else -low)[a0:z], z - a0
        used: list = []                                                                  # (the last low used up, the candle at whose close that is known)
        for p in range(2, n - 2):
            L1 = Lw[p]
            if not (L1 < Lw[p - 2:p].min() and L1 <= Lw[p + 1:p + 3].min() and L1 < near[p]) or (Hw[p:p + 3] >= far[p:p + 3]).any():
                continue
            second = None
            for j in range(p + 3, min(n, p + 15)):
                if Hw[j] >= far[j]:
                    break
                if Lw[j] < L1:
                    if Cw[j] > L1:
                        second = j, j, Lw[j]
                    elif j + 1 < n and Cw[j + 1] > L1 and Hw[j + 1] < far[j + 1]:
                        second = j, j + 1, min(Lw[j], Lw[j + 1])
                    break
            if second is None or any(p <= u and v <= second[1] for u, v in used):
                continue
            first, back, L2 = second
            neck, count, got = Hw[p:first].max(), 0, None
            for j in range(back, min(n, back + 13)):
                if Cw[j] < L2:
                    break
                count = count + 1 if Cw[j] > neck else 0
                if count >= 2:
                    got = j
                    break
            if got is not None and any(p <= u and v <= got for u, v in used):
                got = None
            used.append((back, back))
            if got is None:
                continue
            used.append((got, got))
            g1 = a0 + p
            g0 = max(int((t_up if s > 0 else t_dn)[g1]), 0) if (t_up if s > 0 else t_dn)[g1] >= 0 else a0
            began = B["H"][g0:g1 + 1].max() if s > 0 else B["L"][g0:g1 + 1].min()
            out.append((5 * got + 4, s, float(s * Cw[got]), float(s * neck), float(s * min(L1, L2)), float(began)))
    return sorted(out, key=lambda x: x[0])


def double_bottom(b: Book, D: Day, k: int) -> None:
    """023-1: two lots on the second close beyond the neckline. Lot 1 out at 1:1, lot 2 where the move started, its stop at the entry once 1:1 was reached."""
    if k % 5 != 4 or not mm(920) <= k < LAST or not b.flat(k):
        return
    for m, s, c, neck, low, began in D.memo("patterns", lambda: _patterns(D)):
        if m != k or s * (c - neck) > .5 * s * (neck - low):                             # entry too far beyond the neckline
            continue
        stop = low - 2.0 * s
        R = s * (c - stop)
        if R <= 0:
            continue
        one = c + s * R
        if 0 <= s * (began - one) <= .5 * R:                                             # the move started near there: booked there instead
            one = began
        two = began if s * (began - one) > 0 else c + 2.0 * s * R
        if s * (two - one) <= 0:
            two = one + s * R
        say = f"{'Double bottom' if s > 0 else 'Double top'} at the Bollinger band · NIFTY stop {stop:,.0f}, target "
        K = D.atm(k)
        b.open(D, k, [leg(_side(s), K, D.exps[0], 1, tag="lot 1")], say + f"{one:,.0f}", s, istop=stop, itgt=one, lot="1")
        b.open(D, k, [leg(_side(s), K, D.exps[0], 1, tag="lot 2")], say + f"{two:,.0f}", s, istop=stop, itgt=two, lot="2", x=[one, c])
        return


def stop_to_entry(b: Book, D: Day, g: dict, m: int) -> str | None:
    """023-1's second lot: from the minute after the first target its stop is the entry."""
    if g.get("x") and (D.X[m, 1] >= g["x"][0] if g["view"] > 0 else D.X[m, 2] <= g["x"][0]):
        g["istop"], g["x"] = g["x"][1], None
    return None


# ── bought at a line NIFTY comes back to ─────────────────────────────────────────────────────────────────────────────

def _placed(b: Book, k: int, orders: list):
    """The newest setup that was there before minute k, if the book was flat when it came; a newer one replaces an older one."""
    live = [x for x in orders if x[0] < k]
    return live[-1] if live and not b.busy and b.mem.get("free", 0) <= live[-1][0] < LAST else None


def _gap_turns(D: Day) -> list:
    """030-1's setups of the day on 1-minute candles: (minute it is known, side, level, stop, the move's far end). NIFTY closes beyond its last swing
    against the trend so far, and that move left a gap in the 50-61.8% zone of its length."""
    n = D.known + 1
    h, l, c = D.X[:n, 1], D.X[:n, 2], D.X[:n, 3]
    hi, lo = swings(h, l, 3)
    top = bot = None
    trend, out = 0, []
    for j in range(n):
        q, turn = j - 3, None
        if q >= 3 and hi[q]:
            top = q
        if q >= 3 and lo[q]:
            bot = q
        if top is not None and c[j] > h[top]:
            turn, trend, top = (1, top) if trend == -1 else None, 1, None
        elif bot is not None and c[j] < l[bot]:
            turn, trend, bot = (-1, bot) if trend == 1 else None, -1, None
        if turn is None or j + 1 >= n:
            continue
        s, p = turn
        x = p + int(np.argmin(l[p:j + 1]) if s > 0 else np.argmax(h[p:j + 1]))
        end, far = (float(l[x]), float(h[x:j + 2].max())) if s > 0 else (float(h[x]), float(l[x:j + 2].min()))
        size, best = (far - end) * s, None
        if size <= 0:
            continue
        zone = sorted((far - .618 * size * s, far - .5 * size * s))
        for q in range(x + 1, j + 1):
            g0, g1 = (float(h[q - 1]), float(l[q + 1])) if s > 0 else (float(h[q + 1]), float(l[q - 1]))
            if g0 < g1 and g0 <= zone[1] and g1 >= zone[0] and (best is None or (.5 * (g0 + g1) - best[0]) * s > 0):
                best = .5 * (g0 + g1), (min(float(l[q]), g0) - 2.0) if s > 0 else (max(float(h[q]), g1) + 2.0)
        if best:
            out.append((j + 1, s, *best, far))
    return out


def gap_turn(b: Book, D: Day, k: int) -> None:
    """030-1: NIFTY turns on 1-minute candles and is bought when it comes back to the middle of the gap the turn left. Target four times the stop."""
    if b.fills or not mm(920) <= k <= LAST or not (x := _placed(b, k, D.memo("gap turns", lambda: _gap_turns(D)))):
        return
    placed, s, at, stop, far = x
    if (at - stop) * s > 0 and _touch(D, placed + 1, k, s, at) == k:
        _buy(b, D, k, s, f"Turned {_up(s)}, back to the gap of the turn", stop, at + 4.0 * (at - stop), x=[at, far, k])


def gap_to_entry(b: Book, D: Day, g: dict, m: int) -> str | None:
    """030-1: after a 1-minute close beyond the move's far end, out when NIFTY is back at the entry."""
    at, far, k = g["x"]
    v = g["view"]
    if (far - at) * v > 0 and ((D.X[k + 1:m, 3] - far) * v > 0).any() and (D.X[m, 2] <= at if v > 0 else D.X[m, 1] >= at):
        return "stop at the entry"
    return None


def _swing_lines(D: Day) -> list:
    """063-1's setups of the day on 5-minute candles: (minute it is known, side, line, stop). A wick breaks the last swing and the candle closes beyond the
    end of the candle from which that move started; the line is that candle's end."""
    B = D.ix.bars(5)
    z = D.i * B["n"]
    ok = B["real"][z:z + B["n"]]
    o, h, l, c = (B[x][z:z + B["n"]][ok] for x in "OHLC")
    hi, lo = swings(h, l, 2)
    top = bot = None
    out = []
    for j in range(len(c)):
        q = j - 2
        if q >= 2 and hi[q]:
            top = q
        if q >= 2 and lo[q]:
            bot = q
        up, dn = top is not None and h[j] > h[top], bot is not None and l[j] < l[bot]
        if up and dn:                                                                    # both ends in one candle: nothing to read from it
            top = bot = None
        elif dn:
            x = bot + 1 + int(np.argmax(h[bot + 1:j + 1]))
            a = next((y for y in range(x, j) if c[y] < o[y]), None)
            if a is not None and c[j] < l[a]:
                out.append((5 * j + 4, -1, float(l[a]), float(h[x]) + 2.0))
            bot = None
        elif up:
            x = top + 1 + int(np.argmin(l[top + 1:j + 1]))
            a = next((y for y in range(x, j) if c[y] > o[y]), None)
            if a is not None and c[j] > h[a]:
                out.append((5 * j + 4, 1, float(h[a]), float(l[x]) - 2.0))
            top = None
    return out


def swing_line(b: Book, D: Day, k: int) -> None:
    """063-1: bought when NIFTY comes back to the line of a broken swing; stop beyond the swing's end, target twice that."""
    if mm(920) <= k <= LAST and (x := _placed(b, k, D.memo("swing lines", lambda: _swing_lines(D)))):
        placed, s, at, stop = x
        if (at - stop) * s > 0 and _touch(D, placed + 1, k, s, at) == k:
            _buy(b, D, k, s, f"Swing broken {_up(s)}, back to the line where the move began", stop, at + 2.0 * (at - stop))


def _hour_sweeps(D: Day) -> list:
    """018-1: a 1-hour candle passes one end of the hour before it and closes back inside: (its last minute, its first minute, side, the end it reached)."""
    B = D.ix.bars(60)
    z = D.i * B["n"]
    ok = B["real"][z:z + B["n"]]
    h, l, c = (B[x][z:z + B["n"]][ok] for x in "HLC")
    out = []
    for j in range(1, len(c)):
        up, dn = h[j] > h[j - 1], l[j] < l[j - 1]
        if up != dn and l[j - 1] < c[j] < h[j - 1]:
            out.append((min(60 * j + 59, D.final), 60 * j, -1 if up else 1, float(h[j] if up else l[j])))
    return out


def _big_gaps(D: Day) -> list:
    """018-1: 5-minute gaps of the day whose middle candle's body is at least 1.5 times the average of the 20 before it: (first minute, last minute, side,
    near edge)."""
    B = D.ix.bars(5)

    def bodies():
        x = np.full(len(B["C"]), np.nan)
        j = np.flatnonzero(B["real"])
        x[j[1:]] = sma(np.abs(B["C"] - B["O"])[j], 20)[:-1]
        return x
    mean, z = D.ix.memo("bodies 5", bodies), D.i * B["n"]
    o, h, l, c, ok = (B[x][z:z + B["n"]] for x in ("O", "H", "L", "C", "real"))
    out = []
    for a in range(len(c) - 2):
        body = float(c[a + 1] - o[a + 1])
        s = 1 if h[a] < l[a + 2] and body > 0 else -1 if l[a] > h[a + 2] and body < 0 else 0
        if s and ok[a + 2] and abs(body) >= 1.5 * mean[z + a + 1]:
            out.append((5 * a, 5 * a + 14, s, float(l[a + 2] if s > 0 else h[a + 2])))
    return out


def hour_gap(b: Book, D: Day, k: int) -> None:
    """018-1: after such a sweep, bought the other way when NIFTY comes back to a big 5-minute gap left since the sweeping hour began. Stop 5 points beyond the
    sweep's end, target twice that. Off once NIFTY passes the sweep's end."""
    if not mm(920) <= k <= LAST or not (x := _placed(b, k, D.memo("hour sweeps", lambda: _hour_sweeps(D)))):
        return
    known, began, s, end = x
    if k > known + 1 and _first(D.X[known + 1:k, 2] < end if s > 0 else D.X[known + 1:k, 1] > end) is not None:
        return
    first = None
    for a, z, way, edge in D.memo("big gaps", lambda: _big_gaps(D)):
        if way != s or a < began or z >= k or (z < known and _touch(D, z + 1, known, s, edge) is not None):
            continue
        m = _touch(D, max(z, known) + 1, k, s, edge)
        if m is not None and (first is None or m < first[0]):
            first = m, edge
    if first is None or first[0] != k:
        return
    at = first[1]
    stop = min(end, float(D.X[k, 2])) - 5.0 if s > 0 else max(end, float(D.X[k, 1])) + 5.0
    if (at - stop) * s > 0:
        _buy(b, D, k, s, f"Hour's {'low' if s > 0 else 'high'} swept, back to a 5-minute gap", stop, at + 2.0 * (at - stop))


def _band_turns(D: Day) -> list:
    """019-1's signals of the day on 1-minute candles: (minute, side, stop, close). NIFTY went beyond the band (VWAP by the options' volume, 1 standard
    deviation) and closes back inside with a candle of the other colour, before it has touched VWAP."""
    n = D.known + 1
    o, h, l, c = (D.X[:n, x] for x in range(4))
    v = np.array([D.volume(m) for m in range(n)])
    tp = (h + l + c) / 3.0
    x, cv = tp - tp[0], np.cumsum(v)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = np.where(cv > 0, np.cumsum(x * v) / cv, np.nan)
        sd = np.sqrt(np.maximum(np.where(cv > 0, np.cumsum(x * x * v) / cv, np.nan) - mean * mean, 0.0))
    vwap, out = mean + tp[0], []
    armed = {-1: None, 1: None}                                                          # the far end since NIFTY went beyond that band
    for m in range(n):
        if not sd[m] > 0:
            continue
        w = float(vwap[m])
        for s in (-1, 1):
            edge, far = w - s * float(sd[m]), float(l[m] if s > 0 else h[m])
            if armed[s] is not None:
                armed[s] = min(armed[s], far) if s > 0 else max(armed[s], far)
                if h[m] >= w if s > 0 else l[m] <= w:
                    armed[s] = None
                elif (c[m] - o[m]) * s > 0 and min((o[m] - edge) * s, (c[m] - edge) * s) > 0 and (w - c[m]) * s > 0:
                    out.append((m, s, armed[s], float(c[m])))
                    armed[s] = None
            if armed[s] is None and (edge - far) * s > 0:
                armed[s] = far
    return out


def band_turn(b: Book, D: Day, k: int) -> None:
    """019-1: back inside the VWAP band: stop at the far end, target 1.5 times that. None after three losses in a row that day."""
    if mm(920) <= k < LAST and b.flat(k) and b.mem.get("lost", 0) < 3:
        for m, s, stop, c in D.memo("band turns", lambda: _band_turns(D)):
            if m == k and (c - stop) * s > 0:
                return _buy(b, D, k, s, f"Back inside the VWAP band, {_up(s)}", stop, c + 1.5 * (c - stop))


# ── held for days ────────────────────────────────────────────────────────────────────────────────────────────────────

def _ema_swings(ix: Index):
    """055-2 on 125-minute candles: every candle's signal, its number among the real ones, and the last swing low and high that was confirmed by its close
    (price, and the number of the candle that confirmed it)."""
    def make():
        bars = ix.bars(125)
        ok = bars["real"]
        O, H, L, C = (bars[x][ok] for x in "OHLC")
        e9, e20 = ema(C, 9), ema(C, 20)
        hi, lo, side = np.maximum(e9, e20), np.minimum(e9, e20), np.sign(C - e20)
        crosses = np.convolve(np.r_[0, side[1:] != side[:-1]].astype(int), np.ones(10, int))[:len(C)]
        sig, armed, back = np.zeros(len(C)), {1: False, -1: False}, {1: False, -1: False}
        for j in range(len(C)):
            for s, beyond, across in ((1, C[j] > hi[j], C[j] < lo[j]), (-1, C[j] < lo[j], C[j] > hi[j])):
                if across:
                    armed[s] = back[s] = False
                    continue
                if armed[s] and (L[j] <= hi[j] if s > 0 else H[j] >= lo[j]):
                    back[s] = True
                if beyond and armed[s] and back[s] and (C[j] - O[j]) * s > 0:
                    sig[j], back[s] = s if crosses[j] < 3 else sig[j], False
                armed[s] = armed[s] or beyond
        top, bot = swings(H, L, 2)
        last = {1: [], -1: []}
        for s, at, px in ((1, bot, L), (-1, top, H)):
            now, when = math.nan, -1.0
            for j in range(len(C)):
                if j >= 4 and at[j - 2]:
                    now, when = float(px[j - 2]), float(j)
                last[s].append((now, when))
        return (spread(sig, ok), np.cumsum(ok) - 1, {s: [spread(np.array(v)[:, x], ok, carry=True) for x in (0, 1)] for s, v in last.items()})
    return ix.memo("ema swings", make)


def _pulled_back(b: Book, D: Day, k: int) -> dict | None:
    """055-2's signal of the 125-minute candle that ended with minute k: a close away from the EMAs 9 and 20 after a pullback to them."""
    B, j = D.ix.bars(125), min(k, 374) // 125
    n, (sig, _, _) = D.i * 3 + j, _ema_swings(D.ix)
    s = int(sig[n]) if b.free(k) and B["real"][n] and sig[n] == sig[n] else 0
    if not s:
        return None
    last = np.arange(max(0, n - 15), n + 1)
    last = last[B["real"][last]][-5:]
    c, stop = float(B["C"][n]), float(B["L"][last].min() if s > 0 else B["H"][last].max())
    return {"s": s, "c": c, "stop": stop, "bar": [D.date, j]} if s * (c - stop) >= 1.0 else None


def _pullback(b: Book, D: Day, k: int, w: dict) -> None:
    """Next week's option at the money of the signal candle's close, held to 15:15 of its expiry day."""
    s = w["s"]
    b.open(D, k, [leg(_side(s), int(round(w["c"] / 50.0)) * 50, D.exps[1], 1)], f"125-minute pullback to the 9 and 20 EMA, {_up(s)} again · NIFTY stop "
           f"{w['stop']:,.0f}, then every new swing", s, until="expiry", istop=w["stop"], x={"stop": w["stop"], "bar": w["bar"]})


def pullback_swing(b: Book, D: Day, k: int) -> None:
    """055-2: the signals of the day's first two candles are bought at once, the last one's at the next open."""
    if k in (124, 249) and (w := _pulled_back(b, D, k)):
        _pullback(b, D, k, w)


def pullback_night(b: Book, D: Day) -> None:
    b.keep["wait"] = _pulled_back(b, D, D.known)


def pullback_morning(b: Book, D: Day) -> None:
    w = b.keep.pop("wait", None)
    if w and D.i and w["bar"][0] == D.ix.dates[D.i - 1] and not b.busy:
        _pullback(b, D, -1, w)


def new_swing(b: Book, D: Day, g: dict, m: int) -> str | None:
    """055-2: out when NIFTY passes the last swing that was confirmed after the entry candle."""
    if m > D.known or g["x"]["bar"][0] not in D.ix.pos:
        return None
    s, (_, rank, last) = g["view"], _ema_swings(D.ix)
    q = D.i * 3 + m // 125 - 1                                                 # the last candle that was over before minute m
    now, when = (float(x[q]) for x in last[s])
    if not when > rank[D.ix.pos[g["x"]["bar"][0]] * 3 + g["x"]["bar"][1]]:
        return None
    line = max(now, g["x"]["stop"]) if s > 0 else min(now, g["x"]["stop"])
    return "stop at the last swing" if (D.X[m, 2] < line if s > 0 else D.X[m, 1] > line) else None


def _cloud_days(ix: Index):
    """040-1 on daily candles, Ichimoku 9, 26, 52: (buy, out) after every session's close."""
    def make():
        x = ix.X
        a = np.array([int(np.flatnonzero(np.isfinite(d[:, 3]))[0]) if np.isfinite(d[:, 3]).any() else 0 for d in x])
        i = np.arange(len(x))
        with np.errstate(invalid="ignore"):
            O, H, L, C = x[i, a, 0], np.fmax.reduce(x[:, :, 1], 1), np.fmin.reduce(x[:, :, 2], 1), x[i, np.maximum(ix.last, 0), 3]
            one = sum((rolling(H, n, np.max) + rolling(L, n, np.min)) / 2.0 for n in (9, 26)) / 2.0
            two = (rolling(H, 52, np.max) + rolling(L, 52, np.min)) / 2.0
            return (C > np.fmax(one, two)) & np.isfinite(one) & np.isfinite(two) & (C > O) & (one > two), (C < one) & (C < O)
    return ix.memo("cloud days", make)


def cloud_call(b: Book, D: Day, k: int) -> None:
    """040-1: a green day that closes above both lines of the cloud, the first above the second: next week's ATM call at 09:16. It is carried on, rolled the day
    before its expiry and moved back to the money, until a red day closes below the first line."""
    if b.busy or not D.i or not (k == 0 or b.mem.get("again")):
        return
    buy, out = _cloud_days(D.ix)
    say = "Carried on with the new ATM call"
    if not b.mem.pop("again", None):                                                     # the morning
        if b.keep.get("long") and out[D.i - 1]:
            b.keep["long"] = False
        if not b.keep.get("long"):
            if not buy[D.i - 1]:
                return
            say = "Green day above the Ichimoku cloud"
    b.open(D, k, [leg("C", D.atm(k), D.exps[1], 1)], say, 1, until="expiry")


def _dealt(D: Day, key: tuple, m: int) -> bool:
    """That contract was traded in minute m."""
    a, b = D.row(key, m), D.row(key, m + 1)
    return a is not None and b is not None and bool(b[4] > a[4])


def cloud_out(b: Book, D: Day, g: dict, m: int) -> str | None:
    """040-1: out the morning after a red close below the first line; sold and bought again on the last day before the expiry, and once the call is more than
    four strikes away from the money (in a minute in which it was traded)."""
    x = g["legs"][0]
    if m == 0 and D.i and _cloud_days(D.ix)[1][D.i - 1]:
        b.keep["long"] = False
        return "a red day closed below the line"
    roll = m == 0 and x["exp"] == D.exps[0] and D.left <= 1
    if roll or (m <= D.known and abs(x["K"] - D.atm(m)) > 200 and _dealt(D, (x["exp"], x["K"], x["cp"]), m)):
        b.keep["long"] = b.mem["again"] = True
        return "rolled to the next week" if roll else "moved back to the money"
    return None


def strangle(b: Book, D: Day, k: int) -> None:
    """024-1: on the first session after an expiry, 09:20: the call and the put 8 strikes away; the dearer one is sold, and on the other side the strike priced
    nearest to it. What _balance decides at a minute's end is sold here."""
    p = b.keep.get("p")
    if p and (x := b.mem.get("act", {})) and x["m"] == k and x.get("sell"):
        cp, K, why = x["sell"]
        b.open(D, k, [leg(cp, K, p["exp"], -1)], why, until="expiry")
    if k != mm(920) - 1 or b.busy or not D.new_week:
        return
    e, atm, u, got = D.exps[0], D.atm(k), D.seen_at(k + 1), {}
    for cp, s in (("C", 1), ("P", -1)):
        got[cp] = next(((j, x) for j in range(8, 0, -1) if u is not None and (x := D.price((e, float(atm + 50 * s * j), cp), u)) == x), None)
    if not all(got.values()):
        return b.saw(D, k, "no price to choose the strikes by")
    dear = "C" if got["C"][1] >= got["P"][1] else "P"
    other, want, best = "P" if dear == "C" else "C", got[dear][1], None
    for j in range(got[other][0] + 1):
        K = atm + 50 * j * (1 if other == "C" else -1)
        x = D.price((e, float(K), other), u)
        if x == x and (best is None or abs(x - want) < best[0]):
            best = abs(x - want), K
    K = {dear: atm + 50 * got[dear][0] * (1 if dear == "C" else -1), other: best[1]}
    b.keep["p"] = {"exp": e, "day": D.date, "won": 0.0, "got": None}
    b.open(D, k, [leg(cp, K[cp], e, -1) for cp in "CP"], f"New week: call and put sold, both near Rs {want:.0f}", until="expiry", split=True)


def _balance(b: Book, D: Day, m: int) -> dict:
    """024-1 at the end of minute m: everything closed at 75% of the premium won or once as much as it is lost; when one side is worth three times the other,
    the cheap side is bought back and sold again nearer, where it costs about as much as the dear side, never past the other strike."""
    p, held = b.keep["p"], {}
    for g in b.s["groups"]:
        x = g["legs"][0]
        if g.get("shut") or x["exp"] != p["exp"]:
            continue
        held[x["cp"]] = (g, x, math.nan if x.get("in") is None or (x["in_day"] == D.date and x["in_u"] > m) else D.worth(x, m + 1)[0])
    if p["got"] is None:
        if len(held) < 2 or any(x.get("in") is None for _, x, _ in held.values()):
            return {}
        p["got"] = sum(x["in"] for _, x, _ in held.values())
    now = {cp: v if v == v else (x.get("seen") or [x.get("in")])[0] for cp, (_, x, v) in held.items()}
    made = p["won"] + sum(x["in"] - now[cp] for cp, (_, x, _) in held.items() if x.get("in") is not None)
    if made >= .75 * p["got"] or made <= -p["got"]:
        return {"all": "target" if made > 0 else "stop"}
    if len(held) < 2 or any(x.get("in") is None for _, x, _ in held.values()) or held["C"][1]["K"] <= held["P"][1]["K"]:
        return {}
    lo, hi = sorted(now.values())
    if not (lo > 0 and hi >= 3.0 * lo):
        return {}
    cp = "C" if now["C"] <= now["P"] else "P"
    K, end, best, step = held[cp][1]["K"], held["P" if cp == "C" else "C"][1]["K"], None, -50 if cp == "C" else 50
    while (end - K) * step > 0:
        K += step
        x = D.price((p["exp"], K, cp), m + 1)
        if x == x and (best is None or abs(x - hi) < best[0]):
            best = abs(x - hi), K
    return {} if best is None else {"swap": cp, "sell": [cp, best[1], f"The other side costs Rs {hi:.0f}, this one cost Rs {lo:.0f}: sold again nearer"]}


def strangle_closed(b: Book, g: dict, x: dict) -> None:
    if b.keep.get("p") and b.keep["p"]["exp"] == x["exp"]:
        b.keep["p"]["won"] += x["in"] - x["out"]


def strangle_out(b: Book, D: Day, g: dict, m: int) -> str | None:
    if m > min(D.known, 373) or not b.keep.get("p"):                                     # after the day's last minute nothing can be traded
        return None
    act = b.mem.get("act")
    if not act or act["m"] != m:
        act = b.mem["act"] = {"m": m, **_balance(b, D, m)}
    return act.get("all") or ("moved nearer" if act.get("swap") == g["legs"][0]["cp"] else None)


# ── 007: big 125-minute candles ──────────────────────────────────────────────────────────────────────────────────────

ROLL = "rolled"


def _lots(b: Book, D: Day, k: int, what: str) -> None:
    """Order the lots of an entry ("first") or of the addition ("add") of the position."""
    p, two = b.keep["pos"], b.rule.sid == "007-2"
    s, now, stop = p["s"], D.spot(k), p["stop"]
    for end in ("booked", "trail") if two else ("",):
        goal = now + 4.0 * (now - stop) if end == "booked" else None
        if goal is None or (now - stop) * s > 0:
            say = f"target {goal:,.0f}" if goal is not None else "moved along behind every further big candle"
            _lot(b, D, k, {"n": p["n"], "lot": f"{what} {end}".strip(), "goal": goal}, p["lots"], f"Big 125-minute candle {_up(s)} · NIFTY stop {stop:,.0f}, {say}")


def _lot(b: Book, D: Day, k: int, x: dict, lots: int, say: str) -> None:
    s = b.keep["pos"]["s"]
    b.open(D, k, [leg(_side(s), D.atm(k), D.exps[1], 1, tag="added" if x["lot"].startswith("add") else "")], say, s, until="expiry", x=x, lot=x["lot"], lots=lots)


def big_candle(b: Book, D: Day, k: int) -> None:
    """007-1 and 007-2: a 125-minute candle with a body of 0.33-0.99%: next week's ATM option its way at its close (the day's last candle: the next day at
    09:16, unless the first minute reaches the stop). Stop at the candle's other end, moved behind every further candle of 0.33% or more; one addition after the
    first of them. 007-2: every entry is two lots, one booked at four times its stop; five lots for each after five losing positions in a row."""
    p = b.keep.get("pos")
    if p and not p.get("over"):
        for g in [g for g in b.s["groups"] if g.get("why") == ROLL and g["due"] == k + 1 and g["x"]["n"] == p["n"]]:
            _lot(b, D, k, g["x"], g.get("lots", 1), g["say"])
        if k == 0 and p.pop("add", None):
            _lots(b, D, k, "add")
    if k == 0 and (w := b.keep.pop("wait", None)) and not _riding(b) and D.i and w["bar"][0] == D.ix.dates[D.i - 1]:
        if not (D.X[0, 2] <= w["stop"] if w["s"] > 0 else D.X[0, 1] >= w["stop"]):
            _enter(b, D, k, w)
    if k in (124, 249):
        if _ride(b, D, k // 125):
            _lots(b, D, k, "add")
        elif w := _big(b, D, k // 125):
            _enter(b, D, k, w)


def candle_night(b: Book, D: Day) -> None:
    """The day's last 125-minute candle: what it decides is done the next morning."""
    if _ride(b, D, 2):
        b.keep["pos"]["add"] = True
    else:
        b.keep["wait"] = _big(b, D, 2)


def _riding(b: Book) -> bool:
    """The position is still on: its stop was not reached and a lot of it is held or ordered."""
    p = b.keep.get("pos")
    if p and not p.get("over") and not any(not g.get("shut") and g["x"]["n"] == p["n"] for g in b.s["groups"]):
        p["over"] = True
    return bool(p) and not p.get("over")


def _ride(b: Book, D: Day, j: int) -> bool:
    """The position's stop behind the j-th candle of the day, if that is a big one its way. True: the first of them, so the position is added to."""
    if not _riding(b) or not [D.date, j] > (p := b.keep["pos"])["bar"]:
        return False
    B, n = D.ix.bars(125), D.i * 3 + j
    o, c = float(B["O"][n]), float(B["C"][n])
    if not B["real"][n] or not p["s"] * (c - o) / o * 100.0 > .33:
        return False
    p["stop"] = max(p["stop"], float(B["L"][n])) if p["s"] > 0 else min(p["stop"], float(B["H"][n]))
    new, p["added"] = not p.get("added"), True
    return new


def _big(b: Book, D: Day, j: int) -> dict | None:
    """The signal of the j-th candle of the day, while no position is on."""
    B, n = D.ix.bars(125), D.i * 3 + j
    o, c = float(B["O"][n]), float(B["C"][n])
    body = (c - o) / o * 100.0
    if _riding(b) or not B["real"][n] or not .33 < abs(body) < .33 * 3.0:
        return None
    return {"s": 1 if body > 0 else -1, "stop": float(B["L"][n] if body > 0 else B["H"][n]), "bar": [D.date, j]}


def _enter(b: Book, D: Day, k: int, w: dict) -> None:
    K = b.keep
    if (D.spot(k) - w["stop"]) * w["s"] <= 0:
        return b.saw(D, k, "NIFTY is already at the stop")
    run = K.get("lost", 0)
    if K.get("made") is not None:                                                        # the last position that was filled, as its result is known now
        run = run + 1 if K["made"] < 0 else 0
    K.update(lost=run, made=None, pos={**w, "n": (K.get("pos") or {}).get("n", 0) + 1, "lots": 5 if b.rule.sid == "007-2" and run >= 5 else 1})
    _lots(b, D, k, "first")


def candle_out(b: Book, D: Day, g: dict, m: int) -> str | None:
    """007: the position's stop, the lot's own target, and the roll: more than 125 points from its strike, or 15:15 of its expiry day. What happens in the
    day's last minute is done the next morning at 09:16."""
    x, v, p = g["x"], g["view"], b.keep["pos"]
    if x.get("late"):
        return x["late"]
    mine = p["n"] == x["n"]
    why = "stop" if mine and (p.get("over") == [D.date, m] or not p.get("over")) and (D.X[m, 2] <= p["stop"] if v > 0 else D.X[m, 1] >= p["stop"]) else \
        "target" if x["goal"] is not None and (D.X[m, 1] >= x["goal"] if v > 0 else D.X[m, 2] <= x["goal"]) else None
    if why == "stop":
        p["over"] = [D.date, m]
    if why and m >= 374:
        x["late"] = why
        return None
    if why:
        return why
    ends = D.date == g["legs"][0]["exp"]
    if m <= min(D.known, mm(1515) - 2 if ends else 373) and abs(D.spot(m) - g["legs"][0]["K"]) > 125 or (ends and m == mm(1515) - 1):
        return ROLL
    return None


def candle_closed(b: Book, g: dict, x: dict) -> None:
    """What the position has made so far, one lot of each order counted."""
    if g["x"]["n"] == b.keep["pos"]["n"]:
        made, cost = net_of(x, x["out"])
        b.keep["made"] = (b.keep.get("made") or 0.0) + made - cost


# ── the books ────────────────────────────────────────────────────────────────────────────────────────────────────────

RULES = tuple(Rule(f"NV-{x[0]}", *x) for x in (
    ("007-1", BUYS, big_candle, candle_out, None, candle_night, candle_closed),
    ("007-2", BUYS, big_candle, candle_out, None, candle_night, candle_closed),
    ("018-1", BUYS, hour_gap),
    ("019-1", BUYS, band_turn),
    ("023-1", BUYS, double_bottom, stop_to_entry),
    ("024-1", SELLS, strangle, strangle_out, None, None, strangle_closed),
    ("027-1", BUYS, cross_break, back_across),
    ("030-1", BUYS, gap_turn, gap_to_entry),
    ("040-1", BUYS, cloud_call, cloud_out),
    ("055-2", BUYS, pullback_swing, new_swing, pullback_morning, pullback_night),
    ("061-1", BUYS, ema_candle, wrong_colour),
    ("063-1", BUYS, swing_line),
    ("371-1", BUYS, call_931),
    ("371-2", BUYS, range_call),
))
BY_ID = {r.id: r for r in RULES}

