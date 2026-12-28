"""The trades of the fifty gold option buyers at Delta Exchange India's own quotes (XAUT options, one contract is 0.001 ounce), as the study traded them.

A part (rows.P) holds one option at a time: a call bought on an up signal, a put on a down signal, paid in full, for at most Rs 50,000 and 50 ounces, and
sold again before gold's day ends. Everything is read from what the desk has stored: gold's minutes (XAUTUSD) and one snapshot a minute of every option's
best bid and ask, taken about four seconds after the minute begins. Both are only ever added to, so a later pass finds the same trades again.

  - a purchase pays the ask of its minute's snapshot, a sale gets the bid. If the two are further apart than 15% of the price it waits for the next
    snapshot, three at most. If fewer contracts are quoted than it needs, the price is 2% worse, about the way to the next offers. An order that waits
    for a price of gold buys at the first snapshot after gold was there;
  - the target in profit is a limit order at Delta: filled at its own price once the bid is that high;
  - gold's stop, target and trailing stop are read on gold's minutes; the option is sold at the first snapshot after the touch;
  - an option that expires today is sold by 21:00 Indian time, half an hour before;
  - Delta's fee on each side: 0.01% of the gold value, at most 3.5% of the option's price, plus 18% tax.

An account runs up to five parts. Every part trades on its own; the account takes a part's trade only when its own rule allows it (rows.ACCOUNTS)."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import NamedTuple

import numpy as np

from gold_options50.signals import MINUTES, Gold

MONEY, MOST, CONTRACT = 50_000.0, 50.0, 0.001                         # rupees and ounces a trade at most; ounces in a contract
PER_DAY = 8                                                           # trades of a part on one day at most
WAIT, WIDE, THIN = 3, 0.15, 0.02                                      # snapshots an order waits for a usable quote; the widest gap; the price of too few contracts
LEAST, FAR = 1.5, 168.0                                               # hours to expiry of an option that may be bought
BEFORE = 30                                                           # today's options are sold this many minutes before they expire
SETTLES = 16                                                          # XAUT options expire at 16:00 UTC, 21:30 Indian time
STOP, TARGET, GOAL, TIME, OPPOSITE, END, LOW, EXPIRED = range(1, 9)
WHY = {STOP: "stop on gold", TARGET: "target on gold", GOAL: "target", TIME: "longest hold", OPPOSITE: "opposite signal", END: "end of the day",
       LOW: "stop on the option", EXPIRED: "expired"}


class Option(NamedTuple):
    sym: str
    side: int                                                         # 1 a call, -1 a put
    strike: float
    expiry: int                                                       # unix time


def option(sym: str) -> Option:
    """'C-XAUT-4500-291226' -> Option."""
    kind, _, strike, d = sym.split("-")
    return Option(sym, 1 if kind == "C" else -1, float(strike), int(datetime(2000 + int(d[4:]), int(d[2:4]), int(d[:2]), SETTLES, tzinfo=timezone.utc).timestamp()))


# -- prices ----------------------------------------------------------------------------------------------------------------------------------

def fee(spot: float, price: float) -> float:
    """Delta's fee and the tax on it for one side, dollars an ounce."""
    return 1.18 * min(0.0001 * spot, 0.035 * price)


def goal(buy: float, gain: float, spot0: float, spot: float) -> float:
    """The lowest limit price, in cents, that leaves `gain` of the money paid after both fees."""
    w = buy * (1 + gain)
    return math.ceil((w + fee(spot0, buy) + fee(spot, w)) * 100 - 1e-6) / 100


def worth(S: float, K: float, sd: float, side: int) -> float:
    """Black-Scholes without interest; sd: the usual move until expiry as a share of the price."""
    if sd <= 1e-7:
        return max(side * (S - K), 0.0)
    d, n = math.log(S / K) / sd + sd / 2, lambda x: 0.5 * math.erfc(-x * 0.7071067811865476)
    return max(side * (S * n(side * d) - K * n(side * (d - sd))), 0.0)


def solve(f, lo: float, hi: float) -> float:
    """x between lo and hi where the rising f passes 0."""
    for _ in range(50):
        x = (lo + hi) / 2
        lo, hi = (x, hi) if f(x) < 0 else (lo, x)
    return hi


def fall(S: float, K: float, side: int, price: float, to: float) -> float:
    """The share by which gold must move against an option that costs `price` until it is worth `to`."""
    sd = solve(lambda x: worth(S, K, x, side) - price, 1e-6, 0.5)
    return solve(lambda x: to - worth(S * (1 - side * x), K, sd, side), 0.0, 0.08)


class Quotes:
    """The best bid and ask of every gold option, minute by minute on the days of G. snaps: the recorder's lines, the oldest first (dx_chain.read_snaps)."""

    def __init__(self, G: Gold, snaps):
        n = len(G.days) * MINUTES
        self.G, self.spot, self.book, self.kind, self.known, self.last_t = G, np.full(n, np.nan), {}, {}, 0, None
        self.memo: dict = {}
        for x in snaps:
            self.last_t = int(x["t"])
            self.known = G.begun(self.last_t)
            g = self.known - 1
            if g < 0 or G.unix(g) != self.last_t or not x.get("s"):
                continue
            self.spot[g] = x["s"]
            for sym, bid, ask, bids, asks, *_ in x["q"]:
                a = self.book.get(sym)
                if a is None:
                    a = self.book[sym] = np.full((n, 4), np.nan)
                    self.kind[sym] = option(sym)
                a[g] = bid or 0.0, ask or 0.0, bids or 0.0, asks or 0.0
        self.chain: dict = {}
        for o in sorted(self.kind.values(), key=lambda o: (o.expiry, o.strike)):
            self.chain.setdefault(o.expiry, {1: [], -1: []})[o.side].append(o)

    def both(self, g: int, o: Option) -> bool:
        bid, ask = self.book[o.sym][g, :2]
        return ask >= bid > 0

    def mid(self, g: int, o: Option) -> float:
        bid, ask = self.book[o.sym][g, :2]
        return (bid + ask) / 2

    def move(self, g: int, expiry: int) -> float | None:
        """Gold's usual move until an expiry, as a share of its price: what the call and the put next to gold's price cost together."""
        key, S = (g, expiry), self.spot[g]
        if key not in self.memo:
            puts = {o.strike: o for o in self.chain[expiry][-1] if self.both(g, o)}
            near = sorted((abs(o.strike - S), o.strike, o) for o in self.chain[expiry][1] if o.strike in puts and self.both(g, o))[:2]
            sd = []
            for _, K, o in near:
                c, p = self.mid(g, o), self.mid(g, puts[K])
                sd.append(solve(lambda x: worth(K + c - p, K, x, 1) - c, 1e-6, 0.5))          # noqa: B023 - used at once
            self.memo[key] = sum(sd) / len(sd) if sd else None
        return self.memo[key]

    def pick(self, g: int, side: int, left: float, strike: float) -> Option | None:
        """The first expiry with at least `left` hours to go, else the last one; the strike `strike` usual moves out of the money (below 0: in it)."""
        t, S, got = self.G.unix(g), self.spot[g], None
        if not S > 0:
            return None
        for e, sides in self.chain.items():
            h = (e - t) / 3600
            if LEAST <= h <= FAR:
                rows = [o for o in sides[side] if self.both(g, o)]
                if rows:
                    got = e, rows
                    if h >= left:
                        break
        sd = self.move(g, got[0]) if got else None
        if not sd:
            return None
        want = S * math.exp(side * strike * sd)
        return min(got[1], key=lambda o: abs(o.strike - want))

    def fair(self, g: int, o: Option) -> bool:
        """Quoted on both sides and not too far apart."""
        bid, ask = self.book[o.sym][g, :2]
        return ask >= bid > 0 and ask - bid <= WIDE * (bid + ask) / 2


# -- one part --------------------------------------------------------------------------------------------------------------------------------

def reached(G: Gold, order: float, sig: list, k: int, lv: float, end: int, Z: int) -> int | None:
    """The minute at whose snapshot an order at gold's price lv buys; None: it never does; -1: it still waits. It stands until half an hour before the
    day's end or the part's next signal."""
    e, s = sig[k][:2]
    lim = min([end - 30, *(x[0] for x in sig[k + 1:] if x[3] and x[0] > e)][:2])
    for i in range(e, lim):
        if i >= Z:
            return -1
        if (s * (G.o[i] - lv) <= 0) if order < 0 else (s * (G.o[i] - lv) >= 0):
            return i
        if ((G.l[i] < lv) if s > 0 else (G.h[i] > lv)) if order < 0 else ((G.h[i] >= lv) if s > 0 else (G.l[i] <= lv)):
            return i + 1
    return None


def trades(G: Gold, Q: Quotes, P, sig: list, start: int, money: list) -> list[dict]:
    """The part's trades from minute `start` on. sig: its signals (signals.Rules.of); money: dollars a trade on each day of G."""
    Z, n, out, k, free, day, count = min(G.known, Q.known), len(sig), [], 0, start, -1, 0
    while k < n:
        e, s, far, ok = sig[k]
        if e >= Z:
            break
        i = e // MINUTES
        if i != day:
            day, count = i, 0
        if not ok or e < free or count >= PER_DAY:
            k += 1
            continue
        A, ref, end = float(G.M.atr[G.days[i] - 1]), float(G.o[e]), i * MINUTES + G.end[i]
        a = reached(G, P.order, sig, k, ref + s * P.order * A, end, Z) if P.order else e
        if a == -1:
            break
        x = None if a is None else buys(G, Q, P, a, s, end, money[i], Z)
        if x == -1:
            break
        if not x:
            k += 1
            continue
        follow(G, Q, P, x, sig, k, max(P.stop * far, 0.02 * A / ref) if P.own else P.stop * A / ref, A, Z)
        x["e"] = e
        out.append(x)
        count += 1
        x["free"] = free
        if x["b"] is None:
            break
        free = x["b"]
        if P.pause == 999 or P.pause == -999 and x["net"] < 0:
            free = (i + 1) * MINUTES
        elif P.pause > 0 or P.pause < 0 and x["net"] < 0:
            free += abs(P.pause)
        x["free"] = free                                              # the part's next purchase comes at this minute or later
        k += 1
        while k < n and sig[k][0] < free:
            k += 1
    return out


def buys(G: Gold, Q: Quotes, P, a: int, s: int, end: int, money: float, Z: int):
    """The purchase at the first usable snapshot from minute a on; None: there is none, or the rule does not want it; -1: not known yet."""
    for g in range(a, a + WAIT):
        if g >= Z:
            return -1
        o = Q.pick(g, s, P.left, P.strike)
        if o is not None and Q.fair(g, o):
            break
    else:
        return None
    bid, ask, _, size = (float(x) for x in Q.book[o.sym][g])
    spot, mid = float(Q.spot[g]), (bid + ask) / 2
    end = min(end, g + (o.expiry - G.unix(g)) // 60 - BEFORE)          # an option that expires today is sold before it does
    if size < math.floor(min(money / ask, MOST) / CONTRACT):
        ask = math.ceil(ask * (1 + THIN) * 100 - 1e-6) / 100
    c = math.floor(min(money / ask, MOST) / CONTRACT + 1e-9)
    if mid < 0.00015 * spot or end - g < 5 or c < 1:
        return None
    return {"a": g, "b": None, "o": o, "s": s, "n": c, "oz": c * CONTRACT, "buy": ask, "mid": mid, "spot": spot, "ref": float(G.o[g]), "end": end, "why": None}


def follow(G: Gold, Q: Quotes, P, x: dict, sig: list, k: int, dist: float, A: float, Z: int) -> None:
    """From the purchase to the sale, written into x: b the snapshot of the sale (None: still open), sell, net (dollars), why."""
    g, s, o, buy, ep, book = x["a"], x["s"], x["o"], x["buy"], x["ref"], Q.book[x["o"].sym]
    dist = min(max(dist, 0.0003), 0.08)
    st, tp = ep * (1 - s * dist), ep * (1 + s * P.target * dist) if P.target > 0 else 0.0
    limit, low = goal(buy, P.opt_target, x["spot"], x["spot"]) if P.opt_target > 0 else 0.0, 0.0
    if P.opt_stop > 0:                                                # its distance in gold counts for `even` if it is the nearer stop
        low = x["mid"] * (1 - P.opt_stop)
        dist = min(dist, max(fall(x["spot"], o.strike, s, x["mid"], low), 0.0003))
    aim, best, q, i, sale, why, filled = min(g + P.hold, x["end"]), ep, k + 1, g, None, None, 0.0
    half = (g + P.hold // 2 if P.hold < 999 else g + 60) if P.leave == 2 else -1
    while i < Z:
        if i > g:
            bid, ask, size = book[i, :3]
            if limit and bid >= limit and size >= x["n"]:             # the waiting order was filled on the way, at its own price
                sale, why, filled = i, GOAL, limit
                break
            if i >= aim:
                sale, why = i, END if i >= x["end"] else TIME
                break
            if P.leave == 1:
                hit = False
                while q < len(sig) and sig[q][0] <= i:
                    hit |= sig[q][1] == -s and sig[q][0] > g
                    q += 1
                if hit:
                    sale, why = i, OPPOSITE
                    break
            if i == half:
                w = goal(buy, 0.01, x["spot"], float(Q.spot[i]) if Q.spot[i] > 0 else x["spot"])
                if not limit or w < limit:
                    limit = w
                    if bid >= limit and size >= x["n"]:               # already there: sold at once, at the bid
                        sale, why, filled = i, GOAL, float(bid)
                        break
            p = G.o[i]
            if s * (p - st) <= 0:
                sale, why = i, STOP
                break
            if tp and s * (p - tp) >= 0:
                sale, why = i, TARGET
                break
            if low and bid > 0 and (bid + ask) / 2 <= low:
                sale, why = i + 1, LOW
                break
        hi, lo = G.h[i], G.l[i]
        if (lo <= st) if s > 0 else (hi >= st):
            sale, why = i + 1, STOP
            break
        if tp and ((hi > tp) if s > 0 else (lo < tp)):
            sale, why = i + 1, TARGET
            break
        best = max(best, hi) if s > 0 else min(best, lo)
        if P.even > 0 and s * (best - ep) >= P.even * dist * ep and s * (ep - st) > 0:
            st = ep
        if P.trail > 0 and s * (best - s * P.trail * A - st) > 0:
            st = best - s * P.trail * A
        i += 1
    x.update(stop=st, aim=tp, limit=limit, low=low)
    if filled:
        x["b"], x["sell"] = sale, filled
    elif sale is not None:
        for j in range(sale, Z):
            bid, _, size = book[j, :3]
            if G.unix(j) >= o.expiry:                                 # never sold: Delta pays what it is worth
                sale, x["b"], why = j, j, EXPIRED
                x["sell"] = max(s * (float(G.o[j]) - o.strike), 0.0)
                break
            if bid > 0 and (Q.fair(j, o) or j >= sale + WAIT):
                bid = float(bid) if size >= x["n"] else math.floor(bid * (1 - THIN) * 100 + 1e-6) / 100
                x["b"], x["sell"] = j, min(bid, limit) if limit else bid
                break
    if x["b"] is None:                                                # still held: what a sale would bring now
        j = next((j for j in range(min(i, Z - 1), g - 1, -1) if book[j, 0] > 0), g)
        x["now"], x["sell"] = j, float(book[j, 0])
    else:
        x["why"] = why
    j = x["now"] if x["b"] is None else x["b"]
    spot = float(Q.spot[j]) if Q.spot[j] > 0 else x["spot"]
    x["fees"] = fee(x["spot"], buy) + (1.18 * min(0.00015 * spot, 0.05 * x["sell"]) if why == EXPIRED and x["b"] is not None else fee(spot, x["sell"]))
    x["out"], x["net"] = float(G.o[j]), (x["sell"] - buy - x["fees"]) * x["oz"]


# -- the account -----------------------------------------------------------------------------------------------------------------------------

FULL, AGAINST, COUNT, WON, LOST = range(5)                             # why an account leaves a part's trade
LEFT = {FULL: "its other trades are still open", AGAINST: "a trade in the other direction is open", COUNT: "it has made its trades for the day",
        WON: "the day is in profit, so it is done for the day", LOST: "the day's loss limit is reached"}


def account(rule: tuple, parts: list, rates: list) -> tuple[list, list]:
    """([(part, trade)] taken, [(part, trade, why not)]). rule: rows.ACCOUNTS; parts: every part's trades; rates: rupees a dollar on each day of G."""
    room, one_way, lock, limit, most = rule
    line = sorted(((x["a"], p, j) for p, y in enumerate(parts) for j, x in enumerate(y)))
    took, left, held, day, net, count = [], [], [], -1, 0.0, 0
    for a, p, j in line:
        x, d = parts[p][j], a // MINUTES
        if d != day:
            day, net, count, held = d, 0.0, 0, []
        for y in [y for y in held if y["b"] is not None and y["b"] <= a]:
            net += y["net"] * rates[d]
            held.remove(y)
        why = (FULL if len(held) >= room else COUNT if count >= most else WON if lock >= 0 and net > 0 and net >= lock else LOST if 0 < limit <= -net
               else AGAINST if one_way and any(y["s"] != x["s"] for y in held) else None)
        if why is not None:
            left.append((p, x, why))
            continue
        held.append(x)
        count += 1
        took.append((p, x))
    return took, left
