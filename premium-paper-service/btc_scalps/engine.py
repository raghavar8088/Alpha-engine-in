"""The trades of the bitcoin scalps (the package btc_scalps) on Delta's BTCUSD perpetual: orders, fills, exits, the end of a day (1 Jan 2027).

Each account is one version that the study "Bitcoin scalps, 45 winning days" (25 Dec 2026, D:/intraday_ai_data/btc_daily) chose: it won each of the 45 days
from 10 November to 24 December 2026, also with costs half as high again, with worse fills and with every entry a minute late. That was looked for among
1.54 crore versions after those days were over. Over 2020, 2021, 2022, 2025 and 2026 up to 9 November together none of the 83 made money, and random
entries searched the same way reach such a record too. Not proven, so only the trades from start.START_T on test them. Never tune them.

What the study tested is done here trade for trade:
  a signal        comes from finished candles (rules.py); the order follows in the next minute
  a limit order   a little better than the signal's close, for some minutes; it fills when price trades THROUGH it by one tick, at the maker fee.
                  Five versions trade their rule's own orders
  out             at the target (a limit order), the stop, the trailing stop, a longest hold, and always at 11:59 pm India time
  a day           India's. No new trade once the day's goal, its loss limit or its number of trades is reached, or outside the version's hours
  the bot         D03-2 opens one round a day with the trend and adds up to five bigger limit orders as price goes against it; one target for all
One position at a time. Delta's fees with GST, slippage and funding as in btc_youtube.py; the whole account behind each trade (the bot: behind
all its orders together), no leverage, results reinvested.

An account's recorded trades are its memory: an open one is followed on from the order kept with it (`sig`), one that closed a while ago is never looked at
again, and new ones are looked for after it. Nothing here can reach an exchange."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import btc_youtube as B
from btc_scalps.rows import BOT_PICKS, PICKS
from btc_scalps.rules import FN, OLD, TICK, Look
from btc_youtube import DAY, INF, MAKER, NAN, SLIP, STOP_SLIP, TAKER

INDIA = 330                                                           # minutes that India is ahead of UTC
SHORT = 8                                                             # days of minutes behind the charts under an hour (one more at the day's end) ...
DAYS = {"Y13": 40, "Y38": 20, "Y40": 20}                              # ... and for the rules whose slow lines need more
STORE = "DELTA_BTCUSD"
WHY = {**B.WHY, 4: "11:59 pm or longest hold"}


def _clock(a, b):
    return tuple(a <= x < b if a < b else x >= a or x < b for x in range(24))


# the hours in which a version may open a trade, India time
HOURS = ((True,) * 24, _clock(5, 12), _clock(12, 18), _clock(18, 24), _clock(12, 24), _clock(0, 12), _clock(18, 2), _clock(9, 23))


@dataclass(frozen=True)
class Scalp:
    """`p`: the rule's settings; `ent`: None = the rule's own orders, or (how far from the signal's close, minutes the limit order stays);
    `x`: the trade's (hs stop, tpp target, trk trail and trf its start, as shares of the price; mh longest hold; goal, dstop, dmax the day's end)."""
    id: str
    sid: str
    vid: str
    p: dict
    ent: tuple | None
    x: dict


@dataclass(frozen=True)
class Bot:
    """`n` extra limit orders, each `step` further from the first price (each step `ssc` times the one before) and `vsc` times bigger; one target for
    everything, `tp` from the average price; a stop `sl` beyond the last order or none. All orders together are the whole account, once."""
    id: str
    sid: str
    vid: str
    tf: int
    on: str
    x: dict


SCALPS = tuple(Scalp(f"B45-{s}", s, f"{p['tf']}m", p, ent, x) for s, p, ent, x in PICKS)
BOTS = tuple(Bot(f"B45-{s}", s, f"{tf}m", tf, on, x) for s, tf, on, x in BOT_PICKS)
ACCOUNTS = (*SCALPS, *BOTS)


def india_day(m: int) -> int:
    return (m + INDIA) // DAY


def day_end(m: int) -> int:
    """11:59 pm India time of the day minute m lies in."""
    return (india_day(m) + 1) * DAY - INDIA - 1


# -- the orders ------------------------------------------------------------------------------------------------------------------------------

def orders(D, s: Scalp, since: int) -> dict:
    """The version's orders that can still fill at `since` (minutes since 1970) or later, and the candles that close a trade by rule."""
    if s.sid in FN:
        r = FN[s.sid](D, s.p)
        od = r["od"]
    else:                                                             # a rule in btc_youtube.py's form: the order gets its candle's close
        fn, p = OLD[s.sid]
        r = fn(D, {**p, **s.p})
        od = r["od"].copy()
        k = od[:, 2] == 0
        od[k, 3] = D.c[(od[k, 0] - 1).astype(int)]
    if s.ent is not None:                                             # the signals at the market, each as a limit order a little better than the close
        od = od[(od[:, 2] == 0) & (od[:, 3] == od[:, 3])].copy()
        od[:, 2], od[:, 3], od[:, 4] = 2, od[:, 3] * (1 - od[:, 1] * s.ent[0]), od[:, 0] + s.ent[1]
    od = od[np.where(od[:, 2] == 0, od[:, 0], od[:, 4]) + D.base >= since]
    od[:, [0, 4]] += D.base
    q = {"od": od}
    if s.x.get("xsig") and "xl" in r:
        q |= {"tf": r["tf"], "base": D.base, 1: r["xl"], -1: r["xs"]}
    return q


def fill(tape, od: list):
    """The minute and the price at which an order fills on its own. A limit order needs price to trade through it by one tick."""
    ts, sd, typ, px, te, dead_dn, dead_up = od[:7]
    n, a, o, h, l = tape.end - tape.first, int(ts) - tape.first, tape.o, tape.h, tape.l
    if a >= n or a < 0:
        return None
    if typ == 0:
        return a + tape.first, o[a]
    up, stop, past = (typ == 1) == (sd > 0), typ == 1, 0.0 if typ == 1 else TICK      # up: does price have to rise to the level?
    for m in range(a, min(n, int(te) - tape.first)):
        if up:
            if o[m] >= px + past:
                return m + tape.first, o[m] if stop else px
            if l[m] <= dead_dn:
                return None
            if h[m] >= px + past:
                return m + tape.first, px
            if h[m] >= dead_up:
                return None
        else:
            if o[m] <= px - past:
                return m + tape.first, o[m] if stop else px
            if h[m] >= dead_up:
                return None
            if l[m] <= px - past:
                return m + tape.first, px
            if l[m] <= dead_dn:
                return None
    return None


# -- the trades ------------------------------------------------------------------------------------------------------------------------------

def opened(s: Scalp, sd: int, typ: int, raw: float, od: list) -> dict | None:
    x = s.x
    if "hs" in x:
        risk = x["hs"] * raw
    else:
        risk = sd * (raw - od[7])
        if not risk > raw * 1e-5:
            return None
        risk = max(risk * x.get("slm", 1.0), x.get("slf", 0.0) * raw)
    return {"typ": typ, "raw": raw, "risk": risk, "t1": raw + sd * x["tpp"] * raw}


def follow(tape, s: Scalp, i0: int, sd: int, x: dict, sig: dict) -> dict:
    """The trade opened in minute i0, minute by minute. In a minute that reaches both the stop and the target the stop counts; the target needs one
    tick beyond it and pays the maker fee."""
    o, h, l, c, first, n = tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first
    raw, risk, t1, typ = x["raw"], x["risk"], x["t1"], x["typ"]
    trk, trf, out_on = s.x.get("trk"), s.x.get("trf", 0.0) * raw, sig.get(sd)
    ep, stop, best, moved, fee = raw * (1 + sd * (SLIP if typ == 0 else STOP_SLIP if typ == 1 else 0.0)), raw - sd * risk, raw, False, TAKER
    m = i = i0 - first
    lim, why = min(day_end(i0), i0 + s.x.get("mh", INF)) - first, 5
    while m < n:
        if m > i:
            if out_on is not None and (m + first - sig["base"]) % sig["tf"] == 0:
                b = (m + first - sig["base"]) // sig["tf"] - 1
                if 0 <= b < len(out_on) and out_on[b]:
                    px, why = o[m] * (1 - sd * SLIP), 3
                    break
            if m >= lim:
                px, why = o[m] * (1 - sd * SLIP), 4
                break
        adv, fav = (l[m], h[m]) if sd > 0 else (h[m], l[m])
        if sd * (stop - adv) >= 0:
            px = o[m] if m > i and sd * (stop - o[m]) > 0 else stop
            px, why = px * (1 - sd * STOP_SLIP), 6 if moved else 1
            break
        if m > i or typ == 0:
            if sd * (fav - t1) >= TICK:
                px, why, fee = t1, 2, MAKER
                break
            if sd * (fav - best) > 0:
                best = fav
            if trk and sd * (best - raw) >= trf and sd * (best - sd * trk * raw - stop) > 0:
                stop, moved = best - sd * trk * raw, True
        m += 1
    if why == 5:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    gain = sd * (px / ep - 1)
    return {"j": m + first, "why": why, "part": False, "entry": ep, "gain": gain, "stop": stop, "target": t1, "unit": risk,
            "net": gain - (MAKER if typ == 2 else TAKER) - fee * px / ep - sd * tape.funding(i0, m + first)}


# -- the averaging bot -------------------------------------------------------------------------------------------------------------------------

def starts(D, b: Bot) -> tuple:
    """(may a buy round, a sell round start?) at the open of the minute after each candle of the bot's chart."""
    if b.on == "always":
        on = np.ones(D.b(b.tf).n, bool)
        return on, on
    r = []
    for sg in (1, -1):
        V = Look(D, b.tf, sg)
        mid, w = V.bb(20, 1.0) if b.on == "under the band" else (V.ma(200), 0.0)
        r.append(V.c > mid if b.on == "with the trend" else V.c < mid - w)
    return tuple(r)


def deal(tape, b: Bot, i0: int, sd: int, x: dict) -> dict:
    """One round: the first order filled in minute i0, the others as price goes against it. No target counts in a minute in which an order fills, the
    stop comes before the target. Everything is closed at 11:59 pm."""
    o, h, l, c, first, n, q = tape.o, tape.h, tape.l, tape.c, tape.first, tape.end - tape.first, b.x
    raw, wait, k = x["raw"], bool(x["typ"]), q["n"] + 1
    W = [q["vsc"] ** i for i in range(k)]
    W = [w / sum(W) for w in W]
    X, g, z = [raw], 0.0, q["step"]
    for _ in range(1, k):
        g += z
        z *= q["ssc"]
        X.append(raw * (1 - sd * g))
    stop = X[-1] * (1 - sd * q["sl"]) if q.get("sl") else NAN
    P, T = [raw if wait else raw * (1 + sd * SLIP)], [i0]
    m = i = i0 - first
    lim, why, fee = day_end(i0) - first, 5, TAKER
    used, inv = W[0], W[0] / P[0]
    while m < n:
        if m >= lim:
            px, why = o[m] * (1 - sd * SLIP), 4
            break
        adv, fav, new = (l[m], h[m], wait and m == i) if sd > 0 else (h[m], l[m], wait and m == i)
        while len(P) < k and sd * (X[len(P)] - adv) >= TICK:
            j = len(P)
            P.append(X[j])
            T.append(m + first)
            used += W[j]
            inv += W[j] / X[j]
            new = True
        if stop == stop and sd * (stop - adv) >= 0:
            px = o[m] if m > i and sd * (stop - o[m]) > 0 else stop
            px, why = px * (1 - sd * STOP_SLIP), 1
            break
        goal = used / inv * (1 + sd * q["tp"])
        if not new and sd * (fav - goal) >= TICK:
            px, why, fee = goal, 2, MAKER
            break
        m += 1
    if why == 5:
        m, px = n - 1, c[n - 1] * (1 - sd * SLIP)
    av, net = used / inv, 0.0
    for j, p in enumerate(P):
        net += W[j] * (sd * (px / p - 1) - (MAKER if j or wait else TAKER) - fee * px / p - sd * tape.funding(T[j], m + first))
    x["size"] = used                                                  # the share of the account that is in the trade
    return {"j": m + first, "why": why, "part": False, "entry": av, "gain": sd * (px / av - 1), "net": net / used, "whole": net, "stop": stop,
            "target": av * (1 + sd * q["tp"]), "unit": .01 * raw}


# -- one account after another -----------------------------------------------------------------------------------------------------------------

class Pass(B.Pass):
    """The market up to the last stored minute, and the way an account goes on from its recorded trades."""

    def __init__(self, first: int, cols: tuple, long: B.Frame, fund: tuple, start: int, flow: tuple | None = None):
        super().__init__(long, {}, (first, *cols[:4]), fund, start)
        self.cols, self.flow, self.frames = cols, flow, {}

    def frame(self, back: int) -> B.Frame:
        """The minutes from 5:30 am India time on, `back` to `back` + 1 days ago; charts of an hour and more come from the long frame."""
        if back not in self.frames:
            base = max((self.now // DAY - back) * DAY, self.first)
            D = self.frames[back] = B.Frame(base, 1, tuple(x[base - self.first:] for x in self.cols), self.long, self.flow)
            D.gaps = self.long.gaps
        return self.frames[back]

    def run(self, v: Scalp | Bot, book: list[dict], late: float) -> list[dict]:
        """The account's trades that are not sealed, the oldest first, and the new ones after them. `book`: its recorded trades of the last days and
        every one that is not sealed. A sealed trade is left as it is, another is followed on from the order kept with it. The day's sum and number
        come from the recorded trades; a new trade is looked for on fresh minutes only (from `late`, seconds since 1970)."""
        bot, free, out, sig, days = isinstance(v, Bot), self.start, [], None, {}

        def add(i0, net):
            q = days.setdefault(india_day(i0), [0.0, 0])
            q[0] += net
            q[1] += 1

        def signals():
            nonlocal sig
            sig = sig or orders(self.frame(DAYS.get(v.sid, SHORT)), v, max(self.start, int(late) // 60))
            return sig

        def step(i0, sd, x):
            if bot:
                return deal(self.tape(i0), v, i0, sd, x)
            return follow(self.tape(i0), v, i0, sd, x, signals() if v.x.get("xsig") else {})
        for d in book:
            i0 = d["entry_t"] // 60
            if d["sealed"]:
                j, why, net = d["exit_t"] // 60, d["reason"], d["net"]
            else:
                x = {k: (NAN if q is None else q) for k, q in d["sig"].items()}
                r = step(i0, d["side"], x)
                out.append(self.doc(v, i0, d["side"], x, r))
                if r["why"] == 5:
                    return out
                j, why, net = r["j"], WHY[r["why"]], out[-1]["net"]
            add(i0, net)
            free = max(free, j if why in (WHY[3], WHY[4]) else j + 1)  # out at a minute's open: that minute is free again
        free = max(free, int(late) // 60)
        if any(self._may(v, m, days) for m in range(free, self.now)):  # else the day is done, or the clock says no: no need to look
            for i0, sd, x in self._deals(v, free, days) if bot else self.found(v, signals(), free, days):
                r = step(i0, sd, x)
                out.append(self.doc(v, i0, sd, x, r))
                add(i0, out[-1]["net"])
        return out

    def _may(self, v, i0: int, days: dict) -> bool:
        """Does the day still take a trade that opens in minute i0?"""
        got, n = days.get(india_day(i0), (0.0, 0))
        x = v.x
        if got >= x.get("goal", INF) or got <= -x.get("dstop", INF) or (x.get("dmax") and n >= x["dmax"]):
            return False
        return HOURS[x.get("hours", 0)][(i0 + INDIA) % DAY // 60] and i0 < day_end(i0)

    def found(self, v: Scalp, sig: dict, free: int, days: dict):
        """The trades from minute `free` on, one after another: (minute, side, what was ordered)."""
        tape, side, od = self.tape(free - DAY), v.x.get("side", 0), sig["od"].tolist()
        fills = sorted((f[0], k, f[1]) for k, f in ((k, fill(tape, x)) for k, x in enumerate(od)) if f is not None and f[0] >= free)
        for i0, k, raw in fills:
            sd = int(od[k][1])
            if i0 < free or (side == 1 and sd < 0) or (side == 2 and sd > 0) or not self._may(v, i0, days):
                continue
            x = opened(v, sd, int(od[k][2]), raw, od[k])
            if x is None:
                continue
            yield i0, sd, x
            r = follow(tape, v, i0, sd, x, sig)
            if r["why"] == 5:
                return
            free = r["j"] if r["why"] in (3, 4) else r["j"] + 1

    def _deals(self, b: Bot, free: int, days: dict):
        tape, D = self.tape(free - DAY), self.frame(SHORT)
        buy, sell = starts(D, b)
        side, off, m = b.x.get("side", 0), b.x.get("off", 0.0), free
        while m < self.now:
            if not self._may(b, m, days):
                m += 1
                continue
            k, i = (m - D.base) // b.tf - 1, m - tape.first
            up, dn = bool(buy[k]) and side != 2, bool(sell[k]) and side != 1
            if off:                                                   # the first order rests a little beyond the last close and moves every minute
                up = up and tape.l[i] <= tape.c[i - 1] * (1 - off) - TICK
                dn = dn and tape.h[i] >= tape.c[i - 1] * (1 + off) + TICK
            if not up and not dn:
                m += 1
                continue
            sd = 1 if up else -1
            x = {"raw": tape.c[i - 1] * (1 - sd * off) if off else tape.o[i], "typ": 2 if off else 0}
            yield m, sd, x
            r = deal(tape, b, m, sd, x)
            if r["why"] == 5:
                return
            m = r["j"] if r["why"] == 4 else r["j"] + 1

    def doc(self, v, i0: int, sd: int, x: dict, r: dict) -> dict:
        d = super().doc(v, i0, sd, x, r)
        d["reason"], d["net"] = WHY[r["why"]], float(r.get("whole", r["net"]))      # net: what the trade made, as a share of the account
        return d


# -- the desk's prices -----------------------------------------------------------------------------------------------------------------------

def market(first: int, cols: tuple, seed: dict, fund: tuple, flow: tuple, start: int) -> Pass:
    """`cols`: every minute (o, h, l, c, v) from `first` on, a Wednesday 00:00 UTC at least a week before B.JOIN; `start`: minute since 1970."""
    hours = tuple(np.r_[seed[x], y] for x, y in zip("OHLCV", B.hourly(tuple(x[B.JOIN - first:] for x in cols))))
    long = B.Frame(B.LONG, 60, hours)
    long.gaps = B.Gaps(B.Frame(B.JOIN - B.WEEK, 1, tuple(x[B.JOIN - B.WEEK - first:] for x in cols)), seed)
    return Pass(first, cols, long, fund, start, flow)


def stored(data: Path) -> tuple:
    """What the desk has stored: (first minute, every minute of Delta's BTCUSD since, its funding, Binance's 5-minute order flow). Only B037-1 asks for
    the order flow: a candle whose flow is not there yet gives no signal, and one that comes more than 20 minutes late gives no trade."""
    first, parts = B.JOIN - B.WEEK, []
    for f in sorted((data / "min1" / STORE).glob("*.npz")):           # one file a month; ".tmp.npz" is one being written
        if not f.name.endswith(".tmp.npz") and f.stem >= "2026-10":
            with np.load(f) as z:
                parts.append([z[k] for k in "tohlcv"])
    t, *q = (np.concatenate(x) for x in zip(*parts)) if parts else (np.empty(0),) * 6
    if not len(t) or int(t[0]) > first * 60 + 3600:
        raise RuntimeError("the desk's bitcoin minutes do not reach back to the seed")
    p = data / "funding" / "FUNDING_BTCUSD.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return first, B.every_minute(first, t, *q), (np.asarray(d.get("t") or [], np.int64), np.asarray(d.get("o") or [], float)), \
        B.read_flow(data / "btc_youtube" / "flow_5m.json")


def open_market(data: Path, start_t: int) -> Pass:
    with np.load(B.SEED) as z:
        seed = {k: z[k] for k in z.files}
    first, cols, fund, flow = stored(data)
    return market(first, cols, seed, fund, flow, start_t // 60)
