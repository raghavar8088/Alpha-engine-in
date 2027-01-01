"""Thirteen Bitcoin option strategies from YouTube videos (catalog.BYO, source btc_youtube_options) on Delta Exchange India's real option quotes.

They are the option rules of a study of 142 YouTube videos on Bitcoin trading, which worked each of them out on Delta's one-minute option prices of
25 December 2024 - 24 December 2026. The owner's ask (30 Dec 2026): every backtested set he had once asked for belongs on paper in Premium Strategies.
These are the rules as the videos give them, never one of the study's 500 changed versions. A fourteenth, A051-1, already runs as DXB-05. Most lost
money in the study, so nothing is proven: only the trades from settings.BYO_START_T on count. Never re-tune them.

  kind "trade"   options opened together and watched every minute until a leg's stop, a target, a stop, a clock or the expiry ends them
  kind "month"   options sold on the month's last Friday expiry, looked at once an hour; some move a leg when one side is worth three times the other
  kind "cover"   Bitcoin futures held for good with a call sold on them every day; one line of the ledger is one day of the whole account

One engine, `Book`, runs all of them. It asks a market (`Market`: the recorded quotes) what is known at a minute and nothing later, so the same lines
of code were run on the study's own prices, where every one of its trades came out the same (the numbers are in the page's text and the commit).

What differs on the desk, because real quotes are used: an order decided on one recorded minute is filled on the next one, bought at the best ask and
sold at the best bid (the study: mark price and a measured spread; its monthly rules on hourly prices, filled in the same hour); whole contracts of
0.001 BTC; a day in the ledger is India's day. Size as in the study: options on as much Bitcoin as the account's money would buy, no leverage,
results carried forward. Delta's fees with GST; what is held to expiry is paid out on the average of the index's last 30 minutes, as Delta does.

`run` is called by dx_cycle.py, last and apart from the other option books. It asks nobody for anything: the quotes come from dx_chain.py, the index
minutes from btc_opt_versions.py, the futures' minutes and funding from the desk's own stores. All accounts are kept in one state file, written after
the trades: a pass that breaks off is simply done again. Paper only: nothing here can reach a broker."""

from __future__ import annotations

import gzip
import json
import logging
import math
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from btc_yt_opts_rows import ROWS

log = logging.getLogger("premium.byo")
MKT, CV, DAY, WEEK, IST = "BTC_OPT", 0.001, 86400, 604800, 19800
TAKER, CAP, SETTLE, SETTLE_CAP, GST = 0.0001, 0.035, 0.00015, 0.05, 1.18
FUT_FEE, FUT_SLIP = 0.00059, 0.0001       # a futures order: Delta's taker fee with GST, and the slip the study charged
LISTED_S = 1800                           # a strike must have been quoted this long before it may be traded (a monthly one: two hours)
WAIT_S = 300                              # an order waits this long for a quote
NEAR_S = {"trade": 180, "month": 1800, "cover": 1800}      # a clock time without quotes is looked at on the first later minute within this time
LATE_S, LATE_PERP_S = 1200, 3600          # a trade decided on a minute older than this opens nothing (the futures' minutes reach the desk later)
STALE_S = 900
BEHIND_S = 7200                           # an account this far behind the others catches up on its own, 300 minutes a pass: it never holds them up
INF = float("inf")
SYM = re.compile(rb'"([CP]-BTC-[0-9.]+-[0-9]{6})"')
# Mondays on which the American or the Japanese share market is closed (A005-1 stays out): the study's list, carried on
HOL = {date(*x) for x in [(2025, 1, 13), (2025, 1, 20), (2025, 2, 17), (2025, 2, 24), (2025, 5, 5), (2025, 5, 26), (2025, 7, 21), (2025, 8, 11), (2025, 9, 1), (2025, 9, 15),
                          (2025, 10, 13), (2025, 11, 3), (2025, 11, 24), (2026, 1, 12), (2026, 1, 19), (2026, 2, 16), (2026, 2, 23), (2026, 5, 4), (2026, 5, 25),
                          (2026, 7, 20), (2026, 9, 7), (2026, 9, 21), (2026, 10, 12), (2026, 11, 23),
                          (2027, 1, 11), (2027, 1, 18), (2027, 2, 15), (2027, 3, 22), (2027, 5, 3), (2027, 5, 31), (2027, 7, 5), (2027, 7, 19), (2027, 9, 6), (2027, 9, 20),
                          (2027, 10, 11), (2028, 1, 3), (2028, 1, 10), (2028, 1, 17), (2028, 2, 21), (2028, 3, 20), (2028, 5, 29), (2028, 6, 19), (2028, 7, 17), (2028, 9, 4),
                          (2028, 9, 18), (2028, 10, 9), (2028, 12, 25)]}


# -- small things --------------------------------------------------------------------------------------------------------------------------------

def fee(px: float, s: float) -> float:
    """Delta's fee for one bitcoin's worth of an option at this premium, GST in it."""
    return GST * min(TAKER * s, CAP * max(px, 0.0))


def settle_fee(v: float, s: float) -> float:
    return GST * min(SETTLE * s, SETTLE_CAP * v) if v > 0 else 0.0


def utc(t: int) -> datetime:
    return datetime.fromtimestamp(t, timezone.utc)


def day_of(t: int) -> str:
    """India's calendar day of a time."""
    return utc(int(t) + IST).date().isoformat()


def symbol(typ: int, k: float, e: int) -> str:
    return f"{'C' if typ > 0 else 'P'}-BTC-{k:.10g}-{utc(e):%d%m%y}"


def nearest(ks, want: float) -> float | None:
    """The strike nearest to a price, the lower one of two."""
    return float(ks[int(np.argmin(np.abs(np.asarray(ks) - want)))]) if len(ks) else None


def month_end(y: int, m: int) -> int:
    """12:00 UTC of the month's last Friday: Delta's monthly expiry."""
    d = date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
    d -= timedelta(days=(d.weekday() - 4) % 7)
    return int(datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc).timestamp())


def month_ends(t: int) -> list[int]:
    """The monthly expiries from a month before t to three months after it."""
    d = utc(t)
    return [month_end(d.year + (d.month - 1 + k) // 12, (d.month - 1 + k) % 12 + 1) for k in range(-1, 4)]


def ema_last(x, n: int) -> float:
    """Exponential average of a series, begun with the plain average of its first n values."""
    e, k = float(np.sum(x[:n])) / n, 2.0 / (n + 1)
    for v in x[n:]:
        e += k * (float(v) - e)
    return e


def profile(h, l, v, rows: int = 60, share: float = 0.7) -> tuple:
    """Volume profile of a day's minutes: (busiest price, upper and lower edge of the area that holds `share` of the volume)."""
    lo, hi = float(np.min(l)), float(np.max(h))
    if hi <= lo or float(np.sum(v)) <= 0:
        return math.nan, math.nan, math.nan
    w, hist, tot = (hi - lo) / rows, [0.0] * rows, 0.0
    for a, b, q in zip(l.tolist(), h.tolist(), v.tolist()):
        x, y = min(max(int((a - lo) / w), 0), rows - 1), min(max(int((b - lo) / w), 0), rows - 1)
        q1 = q / (y - x + 1)
        for k in range(x, y + 1):
            hist[k] += q1
        tot += q
    p = max(range(rows), key=lambda k: (hist[k], -k))
    x = y = p
    s = hist[p]
    while s < share * tot and (x > 0 or y < rows - 1):
        dn, up = hist[x - 1] if x > 0 else -1.0, hist[y + 1] if y < rows - 1 else -1.0
        if up >= dn:
            y += 1
            s += up
        else:
            x -= 1
            s += dn
    return lo + (p + 0.5) * w, lo + (y + 1) * w, lo + x * w


SWING, REACH = 12, 288                     # candles on each side of a swing; the oldest swing still looked at


def swings(c: np.ndarray) -> tuple:
    """From the index's minute closes up to now (five a candle): the last candle (high, low, close) and the last confirmed swing high and low, each
    (price, candles ago) or None."""
    x = c[1:].reshape(-1, 5)
    o = np.r_[c[0], x[:-1, -1]]
    h, l, n = np.maximum(x.max(1), o), np.minimum(x.min(1), o), len(x)
    out = []
    for y in (h, -l):
        win = np.lib.stride_tricks.sliding_window_view(y, SWING).max(1)           # win[i]: the highest of i .. i + 11
        j = np.arange(SWING, n - SWING)
        ok = np.flatnonzero((win[j - SWING] <= y[j]) & (win[j + 1] < y[j]))
        out.append(None if not len(ok) else (abs(float(y[j[ok[-1]]])), int(n - 1 - j[ok[-1]])))
    return (float(h[-1]), float(l[-1]), float(x[-1, -1])), out[0], out[1]


# -- one account ---------------------------------------------------------------------------------------------------------------------------------

def new_account(capital: float, start: int) -> dict:
    """`cash`: the money after every finished trade, in rupees. `seen`: the last minute looked at. `new`: an entry waiting for its quotes."""
    return {"cash": capital, "seen": start - 1, "pos": None, "new": None, "cov": {"lots": [], "calls": [], "first": None, "last": None, "day": None},
            "e": 0, "held": None, "hour": 0, "last_entry": None, "n_day": [None, 0], "sig": None, "notes": {}}


class Book:
    """One account on a market. `step` is given every minute in order; `done` collects what has finished."""

    def __init__(self, sid: str, a: dict, start: int, cut: int | None = None):
        self.sid, self.a, self.start, self.cut = sid, a, start, cut            # cut: the study's last minute, where it values what is open
        self.kind, self.rule, self.p = ROWS[sid]["kind"], ROWS[sid]["rule"], ROWS[sid]["p"]
        self.done: list = []
        self.live_cut, self.rate = None, 1.0

    def note(self, why: str) -> None:
        self.a["notes"][why] = self.a["notes"].get(why, 0) + 1

    def step(self, m) -> None:
        a = self.a
        if self.kind == "cover":
            self._cover(m)
        else:
            just = self._orders(m)
            if a["pos"] is not None:
                (self._hourly if self.kind == "month" else self._watch)(m, just)
            if m.t >= self.start:
                (self._month if self.kind == "month" else self._look)(m)
            if m.at_once:                                     # the study's hourly prices: filled in the same hour
                self._orders(m)
        a["seen"] = m.t

    def free(self) -> bool:
        """Nothing is open, or all that is open is about to be closed."""
        p = self.a["pos"]
        return p is None or bool(p["out"] and not p["out"].get("swap") and len(p["out"]["legs"]) == sum("x" not in x for x in p["legs"]))

    def due(self, m, T: int) -> bool:
        """A clock time is looked at once, on the first minute with quotes at or after it."""
        if T <= self.a["seen"] or T < self.start:
            return False
        if m.t - T > NEAR_S[self.kind]:
            self.note("no quotes at its time")
            return False
        return True

    # -- orders

    def _orders(self, m) -> str | None:
        """Fills what an earlier minute decided: first what closes, then what opens."""
        a, just = self.a, None
        p = a["pos"]
        if p is not None and p["out"] and (m.at_once or m.t > p["out"]["at"]) and self._leave(m):
            just = "out"
        if a["new"] and a["pos"] is None and (m.at_once or m.t > a["new"][0]["at"]) and self._enter(m):
            just = "in"
        return just

    def _enter(self, m) -> bool:
        a, t = self.a, m.t
        at = a["new"][0]["at"]
        if self.live_cut is not None and at < self.live_cut:
            self.note("entry dropped: decided on a late minute")
            a["new"] = None
            return False
        for o in a["new"]:
            if t >= o["e"]:
                continue
            s, q = o["S0"], []
            for typ, k, sym, sd in o["legs"]:
                x = m.price(sym, typ, k, sd, s, (o["e"] - o["T"]) / 3600, m.mark(sym))
                if x is None or not x > 0:
                    break
                q.append(x)
            if len(q) < len(o["legs"]):
                continue
            prem = sum(-sd * x for (*_, sd), x in zip(o["legs"], q))           # money received (+) or paid (-) for one bitcoin
            p = {"T": o["T"], "at": t, "e": o["e"], "end": o.get("end"), "S0": s, "prem": prem, "cost": sum(fee(x, s) for x in q), "worst": 0.0, "out": None,
                 "hour": t // 3600 * 3600, "moved": 0, "adj": 0, "band": o.get("band"),
                 "legs": [{"typ": typ, "K": k, "sym": sym, "sd": sd, "q": x, "t": t, "m": m.mark(sym)} for (typ, k, sym, sd), x in zip(o["legs"], q)]}
            r = self.p
            p["tgt"], p["stop"] = (r["tgt"] * prem if r.get("tgt") else None), (r["stop"] * prem if r.get("stop") else None)
            if self.rule == "support":                                         # the option's own support: risk to just under it, twice that as the target
                p["stop"] = max(q[0] - o["base"], .02 * q[0])
                p["tgt"] = r["rr"] * p["stop"]
            p["one"] = r["one"] * -prem if r.get("one") else None              # everything is closed when one option is worth this
            p["half"] = r.get("half")                                          # a bought option is closed at this share of its price
            p["qty"] = m.contracts(a["cash"] / self.rate, s)
            p["rate"], p["margin"] = self.rate, margin_of(p["legs"], s)
            a["new"] = None
            if p["qty"] < 1:
                self.note("the money does not pay for one contract")
                return False
            a["pos"], a["last_entry"] = p, t
            d = day_of(t)
            a["n_day"] = [d, a["n_day"][1] + 1 if a["n_day"][0] == d else 1]
            return True
        if not m.real or t - at >= WAIT_S:
            self.note("entry dropped: no quote")
            a["new"] = None
        return False

    def _leave(self, m) -> bool:
        """Closes the legs of the waiting order, and sells the new one of a move."""
        p, t = self.a["pos"], m.t
        o, s = p["out"], m.spot(t)
        hrs, wait = (p["e"] - o["to"]) / 3600, m.real and t - o["at"] < WAIT_S
        px = []
        for i in o["legs"]:
            x = p["legs"][i]
            v = m.mark(x["sym"])
            x["m"] = v if v is not None else x["m"]
            px.append(m.price(x["sym"], x["typ"], x["K"], -x["sd"], s, hrs, x["m"]))
        new = o.get("swap")
        if new:                                                                # a leg is moved: both prices or nothing
            b = m.price(new[2], new[0], new[1], -1, s, hrs, m.mark(new[2]))
            if None in px or b is None or not b > 0:
                if not wait:
                    p["out"] = None
                    self.note("a leg could not be moved: no quote")
                return False
        elif None in px and wait:
            return False
        for i, v in zip(o["legs"], px):
            x = p["legs"][i]
            if v is None:                                                      # nobody quotes it: bought back at the mark, sold for nothing
                v = max(x["m"] or 0.0, 0.0) if x["sd"] < 0 else 0.0
            x["x"], x["xt"], x["why"] = v, t, o["why"]
            p["cost"] += fee(v, s)
        p["out"] = None
        if new:
            p["legs"].append({"typ": new[0], "K": new[1], "sym": new[2], "sd": -1, "q": b, "t": t, "m": m.mark(new[2])})
            p["cost"] += fee(b, s)
            p["adj"] += 1
            p["margin"] = max(p["margin"], margin_of(p["legs"], s))
        elif all("x" in x for x in p["legs"]):
            self._finish(o.get("label", o["to"]), t, o["why"])
        return True

    def _settle(self, m) -> None:
        """Delta pays out what is open at expiry on the average of the index's last half hour."""
        p = self.a["pos"]
        z = m.settle(p["e"])
        for x in p["legs"]:
            if "x" not in x:
                x["x"], x["xt"], x["why"] = max(x["typ"] * (z - x["K"]), 0.0), p["e"], "expiry"
                if x["sd"] < 0 or self.kind != "month" or m.real:              # (the study left out the fee on a monthly rule's bought options)
                    p["cost"] += settle_fee(x["x"], z)
        self._finish(p["e"], p["e"], "expiry")

    def _finish(self, label: int, t: int, why: str) -> None:
        p = self.a["pos"]
        r = (sum(x["sd"] * (x["x"] - x["q"]) for x in p["legs"]) - p["cost"]) / p["S0"]
        self.a["pos"] = None
        self._book({**p, "label": label, "exit": t, "why": why, "r": r, "low": min(p["worst"] / p["S0"], r, 0.0)})

    def _book(self, row: dict) -> None:
        """A finished trade (or day) goes into the account before the next one opens: on the desk as the ledger works it out."""
        d = to_doc(self.sid, row)
        self.a["cash"] = round(self.a["cash"] + d["pnl"], 2)
        self.done.append(d)

    @staticmethod
    def _total(p: dict) -> float:
        """What the position has made so far in dollars for one bitcoin: closed legs at their prices, open ones at their marks, costs off."""
        return sum(x["sd"] * ((x["x"] if "x" in x else x["m"] or 0.0) - x["q"]) for x in p["legs"]) - p["cost"]

    # -- kind "trade"

    def _watch(self, m, just: str | None) -> None:
        p, t = self.a["pos"], m.t
        live = [i for i, x in enumerate(p["legs"]) if "x" not in x]
        for i in live:
            v = m.mark(p["legs"][i]["sym"])
            if v is not None:
                p["legs"][i]["m"] = v
        if just == "in":                                                       # the first look comes a minute after the purchase
            return
        end = min(p["e"], p["end"] or INF, self.cut or INF)
        last = t >= end
        if p["out"] is None and not (last and (m.real or just == "out")):
            tot, ev = self._total(p), None
            p["worst"] = min(p["worst"], tot)
            for i in live:
                x = p["legs"][i]
                if x["sd"] > 0 and p["half"] and x["m"] <= p["half"] * x["q"]:
                    ev = (f"the {'call' if x['typ'] > 0 else 'put'} had lost half of its price", [i])
                elif x["sd"] > 0 and p["one"] and x["m"] >= p["one"]:
                    ev = ("one option reached 1.5 times both prices", live)
                if ev:
                    break
            if ev is None:
                s = m.spot(t)
                ev = (("target", live) if p["tgt"] is not None and tot >= p["tgt"] else ("stop", live) if p["stop"] is not None and -tot >= p["stop"] else
                      ("bitcoin left the area", live) if p["band"] and not p["band"][0] <= s <= p["band"][1] else None)
            if ev:
                p["out"] = {"legs": ev[1], "why": ev[0], "at": t, "to": int(min(t, end - 60))}
                if last:
                    self._leave(m)
        if last and self.a["pos"] is not None:
            if end == p["e"]:
                self._settle(m)
            elif p["out"] is None:
                p["out"] = {"legs": [i for i, x in enumerate(p["legs"]) if "x" not in x], "why": "time", "at": t, "to": int(end)}
                self._leave(m)

    def _look(self, m) -> None:
        """A new trade, if this is its time and nothing is in the way."""
        r = self.p
        T = m.t - (m.t - r["at"]) % r["every"]
        if not self.due(m, T) or not self.free() or self.a["new"]:
            return
        if self.rule == "support" and self.live_cut is not None and m.t < self.live_cut:       # too late to buy: the three hours before it need not be read
            return
        got = []
        for o in getattr(self, "_" + self.rule)(m, T):
            if (min(o["e"], o.get("end") or INF, self.cut or INF) - T) // 60 >= 5:
                got.append({**o, "T": T, "at": m.t, "S0": m.spot(T)})
        self.a["new"] = got or None

    def _pair(self, m, T: int, e: int, sd: int) -> list:
        """The call and the put at the money."""
        s = m.spot(T)
        k = [(typ, nearest(m.strikes(e, typ, T), s)) for typ in (1, -1)]
        return [] if any(x is None for _, x in k) else [[typ, x, symbol(typ, x, e), sd] for typ, x in k]

    def _weekly(self, m, T: int) -> list:
        """A001-1: Saturday 0:00 India, call and put at the money of next Friday's expiry."""
        e = T - int(6.5 * 3600) + WEEK
        g = self._pair(m, T, e, 1)
        return [{"e": e, "legs": g}] if g else []

    def _monday(self, m, T: int) -> list:
        """A005-1: Monday 2:30 India after a quiet weekend, the first call and put out of the money that expire the same day."""
        d = T - 21 * 3600
        e = d + DAY + 12 * 3600
        x = m.closes(d - DAY, T)
        if utc(d + DAY).date() in HOL or not len(x) or x.max() - x.min() > self.p["rng"]:
            return []
        s = m.spot(T)
        c, q = [k for k in m.strikes(e, 1, T) if k > s], [k for k in m.strikes(e, -1, T) if k < s]
        if not c or not q:
            return []
        return [{"e": e, "end": int(min(T + 6 * 3600, e - 60)), "legs": [[1, float(c[0]), symbol(1, c[0], e), 1], [-1, float(q[-1]), symbol(-1, q[-1], e), 1]]}]

    def _daily(self, m, T: int) -> list:
        """A422-2: every day at 18:00 India, call and put at the money of the next daily expiry sold and left alone."""
        e = m.expiry(T, self.p["mh"])
        g = self._pair(m, T, e, -1) if e is not None and e - T <= 3 * DAY else []
        return [{"e": e, "legs": g}] if g else []

    def _balance(self, m, T: int) -> list:
        """A052-4: 5:30 India after a balanced day that opens inside yesterday's value area: the day's straddle sold, out when bitcoin leaves the area."""
        x = m.yesterday(T)
        if x is None:
            return []
        h, l, v, op = x
        poc, vah, val = profile(h, l, v)
        pos = (poc - float(l.min())) / max(float(h.max()) - float(l.min()), 1e-9)
        if not 1 / 3 <= pos <= 2 / 3 or not val <= op <= vah:
            return []
        e = m.expiry(T, self.p["mh"])
        g = self._pair(m, T, e, -1) if e is not None and e - T <= 4 * DAY else []
        return [{"e": e, "legs": g, "band": [val, vah]}] if g else []

    def _support(self, m, T: int) -> list:
        """A291-1: bitcoin back at its last five-minute swing, and the option at the money turning up from its own three-hour low."""
        r, out = self.p, []
        c = m.closes(T - (REACH + SWING + 1) * 300 - 60, T)
        if len(c) < (REACH + SWING + 1) * 5 + 1:
            return []
        (h, l, close), top, low = swings(c)
        for typ, lev in ((-1, top), (1, low)):
            if lev is None or not SWING + 3 < lev[1] < REACH:
                continue
            if not ((l <= lev[0] * (1 + r["tol"]) and close > lev[0]) if typ > 0 else (h >= lev[0] * (1 - r["tol"]) and close < lev[0])):
                continue
            e = m.expiry(T, 6)
            k = nearest(m.strikes(e, typ, T - 60), m.spot(T)) if e is not None and e - T <= 40 * 3600 else None
            if k is None:
                continue
            x = m.history(symbol(typ, k, e), T, r["look"])
            if x is None:
                continue
            now, ago, m6, lo = float(x[-1]), float(x[-6]), float(x[-6:].min()), float(x[:-5].min())
            if now >= ago * (1 + r["grn"]) and lo * (1 - r["slp"]) <= m6 <= lo * (1 + r["near"]) and now <= lo * (1 + r["near"] + 2 * r["grn"]):
                out.append({"e": e, "end": int(min(T + r["hold"] * 3600, e - 600)), "legs": [[typ, k, symbol(typ, k, e), 1]], "base": lo * (1 - r["slp"])})
        return out

    # -- kind "month"

    def _hourly(self, m, just: str | None) -> None:
        p, t = self.a["pos"], m.t
        hour = t // 3600 * 3600
        for x in p["legs"]:
            if "x" not in x:
                v = m.mark(x["sym"])
                if v is not None:
                    x["m"], x["mt"] = (v if math.isfinite(v) else None), t
        if t >= p["e"]:
            self._settle(m)
            return
        if hour <= p["hour"] or p["out"]:
            return
        p["hour"] = hour
        r, net = self.p, p["prem"]
        live = [i for i, x in enumerate(p["legs"]) if "x" not in x]
        for i in live:                                                         # a mark older than a day says nothing
            x = p["legs"][i]
            if x["m"] is not None and t - x.get("mt", x["t"]) > DAY:
                x["m"] = None
        i1, i2 = (next(i for i in live if p["legs"][i]["sd"] < 0 and p["legs"][i]["typ"] == y) for y in (1, -1))
        mk = {1: p["legs"][i1]["m"], -1: p["legs"][i2]["m"]}
        out = None
        if None not in mk.values():
            tot = self._total(p)
            p["worst"] = min(p["worst"], tot)
            if p["tgt"] is not None and tot >= p["tgt"]:
                out = {"legs": live, "why": "target"}
            elif p["stop"] is not None and tot <= -p["stop"]:
                out = {"legs": live, "why": "stop"}
            elif r.get("ratio") and min(mk.values()) > 0:
                out = self._move(m, p, {1: i1, -1: i2}, mk, tot, net, live)
        if out is None and self.cut and t >= self.cut // 3600 * 3600:
            out = {"legs": live, "why": "still open", "label": self.cut}
        if out:
            p["out"] = {**out, "at": t, "to": hour}

    def _move(self, m, p: dict, i: dict, mk: dict, tot: float, net: float, live: list) -> dict | None:
        """One side is worth `ratio` times the other: the cheap one is sold again nearer to the price, never past the other. A058-1, once: when both
        already share a strike, the losing one is moved 6% beyond the price, or everything is closed if half the first premium is gone."""
        r, t = self.p, m.t
        hi = 1 if mk[1] >= mk[-1] else -1
        lo = -hi
        if mk[hi] / mk[lo] < r["ratio"]:
            return None
        k = {y: p["legs"][i[y]]["K"] for y in (1, -1)}
        if k[1] > k[-1]:
            ks, v = m.month(p["e"], t)[lo]
            c = np.flatnonzero(np.isfinite(v) & (v > 0) & (ks * lo >= k[hi] * lo))
            if len(c):
                n = float(ks[c[np.argmin(np.abs(v[c] - mk[hi]))]])
                if n != k[lo]:
                    return {"legs": [i[lo]], "why": "moved nearer", "swap": [lo, n, symbol(lo, n, p["e"])]}
        elif r.get("mv") and not p["moved"]:
            p["moved"] = 1
            if tot <= -.5 * net:
                return {"legs": live, "why": "closed at the straddle"}
            ks, v = m.month(p["e"], t)[hi]
            c = np.flatnonzero(np.isfinite(v))
            n = float(ks[c[np.argmin(np.abs(ks[c] - m.spot(t) * (1 + hi * r["mv"])))]]) if len(c) else k[hi]
            if n != k[hi]:
                return {"legs": [i[hi]], "why": "moved 6% beyond the price", "swap": [hi, n, symbol(hi, n, p["e"])]}
        return None

    def _begin(self, e: int) -> int:
        """When this rule opens the trade of a monthly expiry."""
        if "day" in self.p:
            d = utc(e)
            return int(datetime(d.year, d.month, self.p["day"], 12, tzinfo=timezone.utc).timestamp())
        return e - self.p["before"] * DAY

    def _month(self, m) -> None:
        """One trade a monthly expiry. Is the last one still open at its time, it starts when that is over, if 70% of its time is left."""
        a, hour = self.a, m.t // 3600 * 3600
        if hour <= a["hour"]:
            return
        a["hour"] = hour
        todo = None
        for e in month_ends(m.t):
            T = self._begin(e)
            if e > a["e"] and T <= hour:
                if self.due(m, T):
                    a["held"], todo = ([e, T], None) if not self.free() else (None, (e, T))
                if T >= self.start:
                    a["e"] = e
        if todo is None and a["held"] and self.free():
            e, T = a["held"]
            a["held"] = None
            if e - hour >= .7 * (e - T):
                todo = e, hour
        if todo:
            g = self._sell_month(m, *todo)
            if g:
                a["new"] = [{"T": todo[1], "at": m.t, "e": todo[0], "S0": m.spot(todo[1]), "legs": g}]
            else:
                self.note("no strikes for the month")

    def _sell_month(self, m, e: int, T: int) -> list | None:
        r, s = self.p, m.spot(T)
        q = m.month(e, m.t)
        if q is None:
            return None
        far = {1: None, -1: None}

        def at(y: int, want: float):                                           # the strike nearest to a price
            ks, v = q[y]
            c = np.flatnonzero(np.isfinite(v))
            return int(c[np.argmin(np.abs(ks[c] - want))]) if len(c) else None

        def worth(y: int, want: float, ok):                                    # the strike whose premium is nearest to an amount
            _, v = q[y]
            c = np.flatnonzero(np.isfinite(v) & (v > 0) & ok)
            return int(c[np.argmin(np.abs(v[c] - want))]) if len(c) else None
        if "day" in r:                                                         # the farthest strikes, the dearer side first, the other at the same premium
            for y in (1, -1):
                ks, v = q[y]
                c = np.flatnonzero(np.isfinite(v) & (ks * y > s * y) & (np.abs(ks / s - 1) <= r["cap"]))
                if not len(c):
                    return None
                far[y] = int(c[-1] if y > 0 else c[0])
            a, b = q[1][1][far[1]], q[-1][1][far[-1]]
            if a >= b:
                far[-1] = worth(-1, a, q[-1][0] < s)
            else:
                far[1] = worth(1, b, q[1][0] > s)
        elif "dc" in r:
            far = {1: at(1, s * (1 + r["dc"])), -1: at(-1, s * (1 - r["dp"]))}
        else:                                                                  # one strike for both, a step ahead in the direction of the 20-day average
            c = m.daily(T, 120)
            if c is None:
                return None
            far[1] = at(1, s * (1 + float(np.sign(c[-1] - ema_last(c, 20))) * r["off"]))
            same = np.flatnonzero(q[-1][0] == q[1][0][far[1]]) if far[1] is not None else []
            far[-1] = int(same[0]) if len(same) else None
        if None in far.values():
            return None
        k = {y: float(q[y][0][far[y]]) for y in (1, -1)}
        bid = {y: m.price(symbol(y, k[y], e), y, k[y], -1, s, (e - T) / 3600, float(q[y][1][far[y]])) for y in (1, -1)}
        if any(x is None or not x > 0 for x in bid.values()):
            return None
        legs = [[y, k[y], symbol(y, k[y], e), -1] for y in (1, -1)]
        if r.get("wing"):
            for y in (1, -1):
                ks, v = q[y]
                ok = ks * y > k[y] * y
                if "day" in r:
                    i = worth(y, r["wing"] * v[far[y]], ok)
                else:                                                          # where the straddle stops paying
                    c = np.flatnonzero(np.isfinite(v) & ok)
                    i = int(c[np.argmin(np.abs(ks[c] - (k[1] + y * (bid[1] + bid[-1]))))]) if len(c) else None
                if i is None:
                    continue
                x = m.price(symbol(y, ks[i], e), y, float(ks[i]), 1, s, (e - T) / 3600, float(v[i]))
                if x is not None and x > 0:
                    legs.append([y, float(ks[i]), symbol(y, ks[i], e), 1])
        return legs

    # -- kind "cover"

    def _cover(self, m) -> None:
        c, r, t, a_seen = self.a["cov"], self.p, m.t, self.a["seen"]
        d = c["day"]
        if d is not None:
            if d["ask"] and t > d["ask"]["at"]:
                self._cover_fill(m, d)
            over = t >= min(d["T"] + DAY, self.cut or INF)
            at = int(min(t - (t - r["at"]) % DAY, self.cut or INF)) if over else t          # the sale's clock time, also when its minute has no quotes
            at = self.cut if self.cut and over and t >= self.cut else at
            d["v"] = self._cover_value(m, d, at)
            d["low"] = min(d["low"], d["v"])
            if over:
                self._cover_end(m, d, at)
        if c["day"] is None and t >= self.start and not (self.cut and t >= self.cut):
            T = t - (t - r["at"]) % DAY
            if self.due(m, T) or ((c["lots"] or c["calls"]) and a_seen < T):   # what is held goes on, orders or not
                self._cover_begin(m, T)

    def _cover_value(self, m, d: dict, at: int) -> float:
        """What futures and calls have made since the day began, before costs."""
        c, t = self.a["cov"], m.t
        v = sum(b for _, b in c["lots"]) * (m.perp_close(at) - d["S"]) if c["lots"] else 0.0
        for x in c["calls"]:
            if t > x["e"]:
                x["m"] = max(m.settle(x["e"]) - x["K"], 0.0)
            else:
                q = m.mark(x["sym"])
                x["m"] = q if q is not None else x["m"]
            v += x["b"] * (x["last"] - x["m"])
        return v

    def _cover_begin(self, m, T: int) -> None:
        """The day's order: futures bought (or all sold at a profit), then a call sold on them for the next daily expiry."""
        a, r, t = self.a, self.p, m.t
        c, lots = a["cov"], a["cov"]["lots"]
        s, ix, e0 = m.perp_open(T), m.spot(T), a["cash"] / self.rate
        d = {"T": T, "S": s, "E": e0, "cost": 0.0, "low": INF, "v": 0.0, "ask": None, "rate": self.rate, "did": [], "held": sum(b for _, b in lots)}
        w = [x * b for x, b in lots]                                           # what each part cost, in dollars
        avg = sum(x * q for (x, _), q in zip(lots, w)) / sum(w) if lots else math.nan
        fresh, n = t - T <= NEAR_S["cover"] and (self.live_cut is None or t >= self.live_cut), 0.0
        if lots and r["up"] and s >= avg * (1 + r["up"]):
            d["cost"] -= sum(b * s * FUT_FEE + q * FUT_SLIP for (_, b), q in zip(lots, w))
            d["did"].append("all futures sold 5% above their average price")
            d["ask"] = {"at": t, "back": True} if c["calls"] else None
            c["lots"], c["last"] = [], None
        elif not lots or (len(lots) < r["lots"] and s <= c["last"] * (1 - r["dip"])):
            b = m.size(e0 / r["lots"], s) if fresh else 0.0
            if b > 0:
                lots.append([s, b])
                n = b * s
                d["cost"] -= n * (FUT_FEE + FUT_SLIP)
                d["did"].append("futures bought")
                c["last"], c["first"] = s, c["first"] or s
        else:
            n = sum(w) if s >= avg or r["all"] else w[-1]
        if not c["lots"] and not c["calls"] and not d["cost"]:
            return                                                             # nothing held and nothing bought: no day
        if n > 0 and fresh:
            e = m.expiry(T, r["mh"])
            want = max(s, min(c["first"], s * 1.02)) if r["keep"] else s
            k = nearest(m.strikes(e, 1, T), want) if e is not None and e - T <= 5 * DAY else None
            if k is not None:
                d["ask"] = {"at": t, "e": e, "K": k, "sym": symbol(1, k, e), "b": m.size(n, ix, True), "S": ix}
        d["held"] = max(d["held"], sum(b for _, b in c["lots"]))
        a["last_entry"] = T
        c["day"] = d

    def _cover_fill(self, m, d: dict) -> None:
        c, o, t = self.a["cov"], d["ask"], m.t
        wait = m.real and t - o["at"] < WAIT_S
        if o.get("back"):                                                      # the calls are bought back
            s = m.spot(d["T"])
            px = [m.price(x["sym"], 1, x["K"], 1, s, (x["e"] - d["T"]) / 3600, x["last"] if (q := m.mark(x["sym"])) is None else q) for x in c["calls"]]
            if None in px and wait:
                return
            for x, k in zip(c["calls"], px):
                k = k if k is not None else x["last"] if (q := m.mark(x["sym"])) is None else q
                d["cost"] += x["b"] * (x["last"] - k) - x["b"] * fee(k, s)
                d["did"].append(f"call {x['K']:.10g} bought back at {k:g}")
            c["calls"] = []
        else:
            q = m.mark(o["sym"])
            b = m.price(o["sym"], 1, o["K"], -1, o["S"], (o["e"] - d["T"]) / 3600, q) if t < o["e"] else None
            if b is None or not b > 0:
                if wait:
                    return
                self.note("no call sold: no quote")
            elif o["b"] > 0:
                c["calls"].append({"e": o["e"], "K": o["K"], "sym": o["sym"], "b": o["b"], "sold": b, "t": t, "last": b, "m": b})
                d["cost"] -= o["b"] * fee(b, o["S"])
                d["did"].append(f"call {o['K']:.10g} of {utc(o['e']):%d %b} sold at {b:g}")
        d["ask"] = None

    def _cover_costs(self, m, d: dict, upto: int) -> float:
        """The day's costs so far: fees, slip, funding, and the fee of a call paid out at expiry."""
        c = self.a["cov"]
        cost = d["cost"] - sum(b for _, b in c["lots"]) * d["S"] * m.funded(d["T"], upto)
        return cost - sum(x["b"] * settle_fee(x["m"], m.settle(x["e"])) for x in c["calls"] if x["e"] < m.t)

    def cover_row(self, m, d: dict, at: int, over: bool) -> dict:
        c, cost = self.a["cov"], self._cover_costs(m, d, at)
        usd = cost + d["v"]
        return {"T": d["T"], "at": d["T"], "exit": at if over else None, "label": at, "why": "the day's end" if over else "open", "usd": usd, "cost": -cost, "r": usd / d["E"],
                "low": min(d["low"] + cost, 0.0) / d["E"], "S": d["S"], "P": m.perp_close(at), "held": d["held"], "calls": [dict(x) for x in c["calls"]], "did": d["did"],
                "rate": d["rate"]}

    def _cover_end(self, m, d: dict, at: int) -> None:
        """The day is over: its result goes into the account, and what is still held is valued from here on."""
        c = self.a["cov"]
        row = self.cover_row(m, d, at, True)
        c["calls"] = [{**x, "last": x["m"]} for x in c["calls"] if x["e"] >= m.t]
        c["day"] = None
        self._book(row)


# -- the ledger's record of a trade (the fields of dx_desk.to_doc) ----------------------------------------------------------------------------------

def _payoff(legs: list, s: float) -> float:
    return sum(x["sd"] * (max(x["typ"] * (s - x["K"]), 0.0) - x["q"]) for x in legs)


def max_loss(legs: list) -> float | None:
    """Dollars for one bitcoin that open legs can lose at their expiry; None when a sold option has no bought one beyond it."""
    if any(sum(x["sd"] for x in legs if x["typ"] == y) < 0 for y in (1, -1)):
        return None
    ks = [x["K"] for x in legs]
    return -min(_payoff(legs, s) for s in [0.0, *ks, 3 * max(ks)])


def margin_of(legs: list, s: float) -> float:
    """Dollars for one bitcoin that the position blocks: what it can lose, or each sold option's premium and 1% of the bitcoin (the desk's rule)."""
    legs = [x for x in legs if "x" not in x]
    most = max_loss(legs)
    return max(most, 0.0) if most is not None else sum(x["q"] + (0.01 * s if x["sd"] < 0 else 0.0) for x in legs)


def _r(x, n: int = 4):
    return None if x is None else round(float(x), n)


def _words(legs: list, e: int) -> str:
    return f"BTC {utc(e):%d %b}: " + " + ".join(f"{'sold' if x['sd'] < 0 else 'bought'} {x['K']:.10g} {'C' if x['typ'] > 0 else 'P'}" for x in legs)


def to_doc(acct: str, p: dict) -> dict:
    """A finished row of `Book.done`, or an open one ("exit" None and "label" the last minute looked at), for the desk's ledger. One unit = one contract."""
    open_, rate, day, at = p["exit"] is None, p["rate"], day_of(p["exit"] if p["exit"] is not None else p["label"]), p["at"]
    d = {"_id": f"{acct}|{MKT}|{at}", "acct": acct, "book": f"{acct}|{MKT}", "mkt": MKT, "variant": acct.split("-", 1)[1], "date": day_of(at), "entry_t": int(at),
         "exit_t": None if open_ else int(p["exit"]), "exit_date": day, "reason": p["why"], "open": open_, "rank": None, "und": "BTC"}
    if "usd" in p:                                                             # kind "cover": a day of the whole account
        qty, s = max(round(p["held"] / CV), 1), p["S"]
        unit, net, cost = s * CV, p["usd"] / qty, p["cost"] / qty
        d.update({"sym": f"{p['held']:.3f} BTC futures held" + "".join(f" + sold {x['K']:.10g} C {utc(x['e']):%d %b}" for x in p["calls"]),
                  "setup": "; ".join(p["did"]) or "futures held", "side": 1, "entry": _r(s), "exit": None if open_ else _r(p["P"]), "last": _r(p["P"]) if open_ else None,
                  "stop": None, "target": None, "margin": unit,
                  "legs": [{"sym": x["sym"], "side": -1, "ratio": 1, "entry": x["sold"], "entry_t": x["t"], "exit": _r(x["m"]) if x["e"] < p["label"] else None,
                            "exit_t": x["e"] if x["e"] < p["label"] else None, "why": "expiry" if x["e"] < p["label"] else None} for x in p["calls"]],
                  "info": {"worst": _r(100 * p["low"], 3), "held_btc": round(p["held"], 6)}})
    else:
        pts = sum(x["sd"] * ((x["x"] if "x" in x else x["q"] if x["m"] is None else x["m"]) - x["q"]) for x in p["legs"])      # open legs at Delta's mark price
        prem, first = p["prem"], [x for x in p["legs"] if x["t"] == at]
        most = max_loss(first)
        qty, net, cost = p["qty"], (pts - p["cost"]) * CV, p["cost"] * CV
        unit = (p["stop"] if prem > 0 and p["stop"] else max(most, 0.0) if most is not None else 2 * prem) * CV
        now = prem - pts                                                       # what closing costs (sold) or brings (bought, as a negative number)
        d.update({"sym": _words(first, p["e"]) + (" (moved)" if p["adj"] else ""), "setup": f"{ROWS[acct]['setup']} · BTC {p['S0']:,.0f}", "side": -1 if prem > 0 else 1,
                  "entry": _r(abs(prem)), "exit": None if open_ else _r(abs(now)), "last": _r(abs(now)) if open_ else None,
                  "stop": _r(abs(prem - -p["stop"])) if p["stop"] else None, "target": _r(abs(prem - p["tgt"])) if p["tgt"] else None, "margin": p["margin"] * CV,
                  "legs": [{"sym": x["sym"], "side": x["sd"], "ratio": 1, "entry": x["q"], "entry_t": x["t"], "exit": x.get("x"), "exit_t": x.get("xt"), "why": x.get("why")}
                           for x in p["legs"]],
                  "info": {"T": p["T"], "btc": p["S0"], "worst": _r(100 * min(p["worst"] / p["S0"], 0.0), 3), "moves": p["adj"]}})
    unit = max(unit, 1e-6)
    d.update({"unit": round(unit, 6), "cost_r": round(cost / unit, 6), "margin_unit": round(d.pop("margin"), 6)})
    d["r_net"] = round(net / d["unit"], 10)
    d.update({"r_gross": round(d["r_net"] + d["cost_r"], 6), "net_usd_unit": round(net, 6), "fixed_qty": qty, "margin_inr": round(qty * d["margin_unit"] * rate, 2), "rate": rate})
    d["pnl"] = round(qty * d["r_net"] * d["unit"] * rate, 2)                   # as the ledger works it out
    return d


# -- the market as the desk recorded it -------------------------------------------------------------------------------------------------------------

def parse(sym: str) -> tuple[int, float, int]:
    t, _, k, d = sym.split("-")
    return 1 if t == "C" else -1, float(k), int(datetime(2000 + int(d[4:]), int(d[2:4]), int(d[:2]), 12, tzinfo=timezone.utc).timestamp())


class Tape:
    """The lines dx_chain.py has written, one a minute. A plain file is entered near the wanted minute, so no pass reads a whole day; of yesterday's
    zipped one the last hours are unpacked once a pass and kept."""
    TAIL = 12600

    def __init__(self, root: Path | None = None):
        import dx_chain as X
        self.files = {p.name[:10]: p for p in X.day_files("BTC", root)}
        self.kept: dict = {}

    def lines(self, a: int, b: int):
        """(minute, line) from a to b, both in; of a minute written twice the first."""
        seen = a - 1
        for d in sorted(self.files):
            if not utc(a).date().isoformat() <= d <= utc(b).date().isoformat():
                continue
            for line in self._read(d, a):
                if not line.endswith(b"\n"):
                    break                                                      # still being written
                t = self._t(line)
                if t is not None and t > b:
                    break
                if t is not None and t > seen:
                    seen = t
                    yield t, line

    def _read(self, d: str, a: int):
        """The raw lines of a day's file from a little before minute a on."""
        p = self.files[d]
        if not p.name.endswith(".gz"):
            if p.exists():
                with open(p, "rb") as fh:
                    fh.seek(self._near(fh, a))
                    yield from fh
                return
            p = p.with_name(p.name + ".gz")                                    # zipped a moment ago
        tail = int(datetime.fromisoformat(d + "T00:00+00:00").timestamp()) + DAY - self.TAIL
        if a < tail:
            with gzip.open(p, "rb") as fh:
                yield from fh
            return
        if d not in self.kept:
            with gzip.open(p, "rb") as fh:
                self.kept[d] = [x for x in fh if (self._t(x) or 0) >= tail]
        yield from self.kept[d]

    @staticmethod
    def _t(line: bytes) -> int | None:
        try:
            return int(line[5:line.index(b",", 0, 40)])
        except ValueError:
            return None

    def _near(self, fh, a: int) -> int:
        """The start of a line before minute a, not far from it."""
        lo, hi = 0, fh.seek(0, os.SEEK_END)
        while hi - lo > 300_000:
            mid = (lo + hi) // 2
            fh.seek(mid)
            fh.readline()
            at = fh.tell()
            t = self._t(fh.readline())
            if t is None or t >= a or at >= hi:
                hi = mid
            else:
                lo = at
        return lo


class Perp:
    """The BTCUSD perpetual's minutes from the desk's store, without holes: a minute that did not trade is flat at the last price."""

    def __init__(self, data: Path, a: int, b: int):
        cols, months = [], sorted({utc(x).strftime("%Y-%m") for x in range(a, b + DAY, DAY)})
        for mth in months:
            f = data / "min1" / "DELTA_BTCUSD" / f"{mth}.npz"
            if f.exists():
                with np.load(f) as z:
                    cols.append(np.column_stack([np.asarray(z[k], float) for k in "tohlcv"]))
        m = np.concatenate(cols) if cols else np.zeros((0, 6))
        m = m[(m[:, 0] >= a) & (m[:, 0] < b)]
        if not len(m):
            raise RuntimeError("no minutes of the BTCUSD perpetual")
        m = m[np.r_[True, np.diff(m[:, 0]) > 0]]
        self.t0, n = int(m[0, 0]), int(m[-1, 0] - m[0, 0]) // 60 + 1
        i = ((m[:, 0] - self.t0) // 60).astype(int)
        have = np.zeros(n, bool)
        have[i] = True
        j = np.maximum.accumulate(np.where(have, np.arange(n), 0))
        full = np.zeros((n, 5))
        full[i] = m[:, 1:]
        last = full[j, 3]
        self.o, self.h, self.l, self.c = (np.where(have, full[:, x], last) for x in range(4))
        self.v, self.upto = np.where(have, full[:, 4], 0.0), self.t0 + 60 * n

    def i(self, t: int) -> int:
        i = (int(t) - self.t0) // 60
        if not 0 <= i < len(self.c):
            raise RuntimeError(f"no minute {utc(int(t)):%d %b %H:%M} of the BTCUSD perpetual")
        return i


class Market:
    """What is known at a recorded minute. `k`: the index's finished minutes (btc_opt_versions.Candles)."""
    real, at_once = True, False

    def __init__(self, k, tape: Tape, data: Path):
        self.k, self.tape, self.data, self.t, self.rows = k, tape, data, 0, {}
        self._chain = self._old = self._perp = self._fund = None
        self.since = k.upto                                                    # the oldest minute an account with futures still has to look at

    def at(self, t: int, rows: list) -> "Market":
        self.t, self.rows, self._chain = t, {q[0]: q for q in rows}, None
        return self

    # the index
    def closes(self, a: int, b: int) -> np.ndarray:
        """Closes of the minutes that begin from a to before b."""
        i, j = (a - self.k.t0) // 60, (b - self.k.t0) // 60
        return self.k.c[i:j] if 0 <= i and j <= len(self.k.c) else self.k.c[:0]

    def spot(self, t: int) -> float:
        x = self.closes(t // 60 * 60 - 60, t // 60 * 60)
        if not len(x):
            raise RuntimeError(f"no index minute before {utc(t):%d %b %H:%M}")
        return float(x[0])

    def settle(self, e: int) -> float:
        x = self.closes(e - 1800, e)
        if not len(x):
            raise RuntimeError(f"no index minutes before {utc(e):%d %b %H:%M}")
        return float(np.mean(x))

    def daily(self, T: int, n: int) -> np.ndarray | None:
        """The index at this clock time of the last n days."""
        with np.load(self.data / "btc_index_1h.npz") as z:
            m = z["m"][:, [0, 4]]
        h = {int(t): float(np.float32(c)) for t, c in m[(m[:, 0] - T) % DAY == DAY - 3600]}
        out = [h.get(T - 3600 - i * DAY) for i in range(n)][::-1]
        for i, v in enumerate(out):
            if v is None:                                                      # an hour not stored yet
                x = self.closes(T - 60 - (n - 1 - i) * DAY, T - (n - 1 - i) * DAY)
                if not len(x):
                    return None
                out[i] = float(x[0])
        return np.array(out)

    # the options
    def chain(self) -> dict:
        if self._chain is None:
            self._chain = {}
            for sym in self.rows:
                typ, k, e = parse(sym)
                if e > self.t:
                    self._chain.setdefault(e, {1: [], -1: []})[typ].append((k, sym))
        return self._chain

    def quoted(self, t: int) -> frozenset | None:
        """The contracts on the last line of the ten minutes up to t; None without one."""
        if self._old is None or self._old[0] != t:
            last = None
            for _, line in self.tape.lines(t - 600, t):
                last = line
            names = SYM.findall(last) if last else []
            self._old = t, (frozenset(x.decode() for x in names) if names else None)
        return self._old[1]

    def expiry(self, t: int, hours: float) -> int | None:
        return min((e for e in self.chain() if e >= t + hours * 3600), default=None)

    def strikes(self, e: int, typ: int, t: int, wait: int = LISTED_S) -> list:
        old, side = self.quoted(t - wait), self.chain().get(e)
        return sorted(k for k, sym in side[typ] if old is None or sym in old) if side else []

    def month(self, e: int, t: int) -> dict | None:
        """{type: (strikes, their marks)} of a monthly expiry, the strikes that have been quoted for two hours."""
        out = {y: self.strikes(e, y, t, 7200) for y in (1, -1)}
        mark = lambda y, k: math.nan if (v := self.mark(symbol(y, k, e))) is None else v      # noqa: E731
        return {y: (np.array(ks), np.array([mark(y, k) for k in ks])) for y, ks in out.items()} if all(out.values()) else None

    def mark(self, sym: str) -> float | None:
        q = self.rows.get(sym)
        return None if q is None or q[5] is None else float(q[5])

    def price(self, sym: str, typ: int, k: float, side: int, s: float, hrs: float, mark) -> float | None:
        """The best ask (we buy) or the best bid (we sell), None without one."""
        q = self.rows.get(sym)
        v = None if q is None else q[2] if side > 0 else q[1]
        return float(v) if v is not None and v > 0 else None

    def history(self, sym: str, t: int, n: int) -> np.ndarray | None:
        """The option's mark at each of the last n minutes up to t; a missing minute keeps the one before. None if it was not quoted all the time."""
        a, want, out = t - (n - 1) * 60, f'["{sym}",'.encode(), np.full(n + 10, math.nan)
        for u, line in self.tape.lines(a - 600, t):
            i = line.find(want)
            if i >= 0:
                v = json.loads(line[i:line.index(b"]", i) + 1])[5]
                out[(u - a) // 60 + 10] = math.nan if v is None else v
        j = np.maximum.accumulate(np.where(np.isfinite(out), np.arange(n + 10), 0))
        out = out[j][10:]
        return out if np.isfinite(out).all() else None

    @staticmethod
    def contracts(usd: float, s: float) -> int:
        """Options on as much bitcoin as the money would buy, in whole contracts."""
        return int(usd / s / CV + 1e-9)

    def size(self, usd: float, s: float, near: bool = False) -> float:
        n = usd / s / CV
        return (round(n) if near else int(n + 1e-9)) * CV

    # the perpetual
    def perp(self) -> Perp:
        if self._perp is None:
            self._perp = Perp(self.data, min(self.since, self.k.upto - 2 * DAY) // DAY * DAY - 2 * DAY, self.k.upto + DAY)
        return self._perp

    def perp_open(self, t: int) -> float:
        return float(self.perp().o[self.perp().i(t)])

    def perp_close(self, t: int) -> float:
        """Close of the last minute before t."""
        return float(self.perp().c[self.perp().i(t - 60)])

    def yesterday(self, T: int) -> tuple | None:
        """The minutes of the day before T (high, low, volume) and the open at T."""
        p = self.perp()
        i, j = (T - DAY - p.t0) // 60, p.i(T)
        return None if i < 0 else (p.h[i:j], p.l[i:j], p.v[i:j], float(p.o[j]))

    def funded(self, a: int, b: int) -> float:
        """The funding rates exchanged after a and up to b (every eight hours), added up; a missing hour reads as the one before it."""
        if self._fund is None:
            import hist_versions as HV
            t, o = HV.read_funding(self.data)
            self._fund = t, np.asarray(o, float) / 100.0
        t, o = self._fund
        out = 0.0
        for h in range((a // 28800 + 1) * 28800, b + 1, 28800):
            i = int(np.searchsorted(t, h, side="right")) - 1
            out += float(o[i]) if i >= 0 else 0.0
        return out


# -- one pass ----------------------------------------------------------------------------------------------------------------------------------------

def _state(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _keep(path: Path, st: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh, separators=(",", ":"), allow_nan=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def needs_perp(sid: str) -> bool:
    return ROWS[sid]["kind"] == "cover" or ROWS[sid]["rule"] == "balance"


def advance(st: dict, m: Market, upto: dict, start: int, rates, now: float, most: int = 1500) -> tuple[dict, int]:
    """Every account over the minutes recorded since its last one. Returns {account: finished trades} and the last minute seen."""
    books = {b: Book(b, a, start) for b, a in st["s"].items()}
    for b, x in books.items():
        x.live_cut = int(now - (LATE_PERP_S if needs_perp(b) else LATE_S))
    seen = {b: a["seen"] for b, a in st["s"].items()}
    front, last, errors = max(seen.values()) - BEHIND_S, 0, {}
    for far in (False, True):
        group = {b: x for b, x in books.items() if seen[b] < upto[b] and (seen[b] < front) == far}
        if not group:
            continue
        for n, (t, line) in enumerate(m.tape.lines(min(seen[b] for b in group) + 1, max(upto[b] for b in group))):
            if n >= (300 if far else most):
                break                                                          # the rest waits for the next pass
            snap = json.loads(line)
            if not snap.get("q"):
                continue
            m.at(t, snap["q"])
            last = max(last, t)
            rate = rates(day_of(t))
            for b, x in group.items():
                if b not in errors and x.a["seen"] < t <= upto[b]:
                    x.rate = rate
                    try:
                        x.step(m)
                    except Exception as exc:  # noqa: BLE001 - this account stops here and is not saved; the others go on
                        log.exception(b)
                        errors[b] = str(exc)[:200]
    return {"done": {b: x.done for b, x in books.items()}, "errors": errors}, last


def open_row(a: dict, sid: str, m: Market) -> dict | None:
    """What the account holds now, as a row for to_doc."""
    if a["pos"] is not None:
        return {**a["pos"], "exit": None, "label": a["seen"], "why": "open"}
    d = a["cov"]["day"]
    if d is None:
        return None
    m.t = a["seen"]
    return Book(sid, a, 0).cover_row(m, d, a["seen"], False)


def run(db, now: float | None = None) -> dict:
    """One pass of the thirteen accounts."""
    import btc_opt_versions as V
    import catalog as C
    import dx_desk as D
    import ledger as L
    import settings as S
    t0, now, start = time.time(), time.time() if now is None else now, S.BYO_START_T
    ids = [a.id for a in C.ACCOUNTS if a.source == C.BYO]
    info: dict = {"books": len(ids), "trades": 0, "errors": {}}
    if now < start:                                                            # flat until then; the accounts already show
        L.update_accounts(db, ids)
        return {**info, "waiting": len(ids)}
    path, T = D.STATE / "btc_youtube_options.json", db.premium_trades
    st = _state(path)
    if st is None:
        if T.find_one({"acct": {"$in": ids}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        st = {"s": {b: new_account(float(S.CAPITAL), start) for b in ids}}
    old = json.dumps(st)
    T.delete_many({"$or": [{"book": f"{b}|{MKT}", **x} for b, a in st["s"].items()                                                # of a pass that broke off
                           for x in ({"sealed": True, "exit_t": {"$gt": a["seen"]}}, {"sealed": False, "entry_t": {"$gt": a["seen"]}})]})
    k = V.candles(now, fetch=lambda *_: {})                                    # the stored minutes; btc_opt_versions.run has just brought them up to now
    m = Market(k, Tape(), Path(S.DATA))
    m.since = max(min(a["seen"] for b, a in st["s"].items() if needs_perp(b)), k.t0)
    upto = {b: k.upto for b in ids}
    try:
        perp = min(k.upto, m.perp().upto - 60)                                 # a look at minute t needs the futures' price at t itself
    except Exception as exc:  # noqa: BLE001 - only the accounts with futures wait
        log.exception("perpetual")
        perp, info["errors"] = 0, {f"{b}|{MKT}": str(exc)[:200] for b in ids if needs_perp(b)}
    upto.update({b: perp for b in ids if needs_perp(b)})
    for b, t in upto.items():
        if now - t > STALE_S + (2700 if needs_perp(b) else 0):
            info["errors"].setdefault(f"{b}|{MKT}", f"{'the futures' if needs_perp(b) else 'bitcoin index'} minutes stop {int(now - t) // 60} minutes ago")
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    fallback = rates[max(rates)] if rates else 94.0
    res, last = advance(st, m, upto, start, lambda d: L._rate(rates, d, fallback), now)
    before, day0 = json.loads(old)["s"], day_of(start)
    for b in ids:                                                              # the trades first, the state last
        a, done = st["s"][b], res["done"][b]
        if b in res["errors"]:
            info["errors"][f"{b}|{MKT}"] = res["errors"][b]
            st["s"][b] = before[b]
            continue
        x = open_row(a, b, m) if last else None
        was = before[b]["pos"] is not None or before[b]["cov"]["day"] is not None
        if last and (done or x or was):
            L.persist(db, b, MKT, done + ([to_doc(b, x)] if x else []), day0, D.SEALED_ALL, True)
            info["trades"] += len(done)
        today, e = day_of(now), a["last_entry"]
        db.premium_books.update_one({"_id": f"{b}|{MKT}"}, {"$set": {"signal": {
            "last_t": e, "today": bool(e) and day_of(e) == today, "taken": None, "why": None, "n_today": a["n_day"][1] if a["n_day"][0] == today else 0, "notes": a["notes"]},
            "signal_at": datetime.now(timezone.utc)}}, upsert=True)
    _keep(path, st)
    L.update_accounts(db, ids)
    info.update(last_t=last or None, open=sum(a["pos"] is not None or a["cov"]["day"] is not None for a in st["s"].values()), took_s=round(time.time() - t0, 2))
    return info
