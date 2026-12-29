"""Steady NIFTY Strategies on paper (catalog.NST; the owner's ask of 29 Dec 2026, "yes, put the other five on paper trading"): five same-day
strategies on NIFTY's nearest weekly options, always ONE LOT a trade, Rs 3,00,000 of paper money each. Three buy an option, two sell one and buy
another further out as its protection. The sixth of the set, "Lean: open interest", is TGN-21 (nifty_top_grade.py).
The study: D:/intraday_ai_data/nifty_opt500 on the owner's PC (LOCK.json, group A; final/extra_0.json has their results).

NOT PROVEN. With one lot each of the five made money on 3 Aug 2020 - 23 Dec 2024, which their search (24 Dec 2024 - 24 Dec 2026) had not used, but
they were picked from a longer list after those years had been opened. Only the trades from their start on test them. Never re-tune.

THE SIGNALS are the study's: a fixed time, the day's first 5-minute candle, Supertrend + RSI + pivot + Bollinger, the option's own first candle and
the option's own rise, with up to three conditions from NIFTY, Bank Nifty and this week's option chain. The conditions, the stored minutes and the
three buyers' trades are nifty_top_grade's own code (its docstring says how the prices are taken).

THE TWO SELLERS sell at the recorded BID and buy the protection at the ASK of the same snapshot, the first after the signal. Each sold option and its
protection are one pair, managed on its own as in the study: once a minute, on the last prices of the snapshot after it, first the stop (the sold
option costs so much more than it was sold for), then the target, then "out at no gain" after a good profit, then NIFTY's own target and the opposite
signal. A pair closes on that snapshot: the sold option bought at the ASK, the protection sold at the BID; at a stop no better than the last price
and twice the usual gap. One ledger line is one whole position: `entry` is the premium received for all its options, `exit` what closing them cost,
`margin_inr` the money it blocks (the most it can lose, plus 4% of NIFTY a pair on expiry day), `legs` every option's own prices."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import dw_scalps as DW
import nifty_top10 as T
import nifty_top_grade as TG

CAPITAL, LOT = 300_000.0, 65
BUYS, SELLS = "NIFTY_OPT", "NIFTY_OPTS"
REACH = (1.0, 0.2)                                # how far a minute goes beyond its two snapshots (nifty_top10.reach). Fitted to the exchange's candles
                                                  # of 248,719 contract minutes, 5 Oct - 23 Dec 2026: a stop or target 1 to 8% away is then reached as
                                                  # often as it really was. The desk's own (1.2, 0.3) reaches a stop up to twice as often on expiry day


@dataclass(frozen=True)
class V:
    id: str
    name: str
    entry: tuple                                  # the kind of signal and its settings
    first: int                                    # first and last signal minute: the minute that just closed, 0 = 09:15
    last: int
    most: int                                     # trades a day
    days: tuple                                   # trading days to expiry it trades on; 5 = five or more
    where: tuple                                  # (condition, "side" | "size" | "plain", at least / at most, limit)
    strike: tuple                                 # ("itm", strikes) | ("price", rupees with NIFTY at 25,000) | ("own", minute, rupees): the signal's option
    stop: tuple                                   # ("pct" | "pts", how much); a seller: % above the price it was sold for
    target: tuple = ()                            # ("stop", times the stop) | ("pts", how much) | ("nifty", % of NIFTY)
    trail: tuple = ()                             # ("same",): as far behind as the stop | ("pct" | "pts", armed at, behind the best price)
    cost: int = 0                                 # out at no gain after this gain: % of the price paid, or of the premium received
    hold: int = 0                                 # minutes at most
    clock: int = 370                              # out on this minute's opening quote at the latest
    flip: bool = False                            # out on the opposite signal
    kind: str = "buy"                             # "buy" | "spread": one sold pair | "fly": a sold call pair and a sold put pair
    wing: int = 0                                 # NIFTY points between a sold option and its protection


EVERY = (0, 1, 2, 3, 4, 5)
# The exact settings of the study (LOCK.json, group A, numbers 3556, 6025, 1379, 2052 and 3780); the limits from its store/thr.npy
VERSIONS = (
    V("NST-01", "Iron fly", ("clock", 5), 0, 330, 2, (0,), (("adx15", "plain", "<=", 43.510658264160156), ("range", "plain", "<=", 1.039849042892456)),
      ("itm", 2), ("pct", 20), ("stop", 4), cost=100, clock=355, kind="fly", wing=400),
    V("NST-02", "First-candle low", ("option", 5, 5), 3, 165, 2, (0,), (("bnday", "side", ">=", -0.6098220944404602),),
      ("price", 150), ("pct", 10), ("nifty", .4), cost=10, clock=355, flip=True, kind="spread", wing=500),
    V("NST-03", "DD Nifty 3-min", ("ddn", 3, 2.0, 70, True, 2.0), 0, 345, 2, EVERY,
      (("rng30", "plain", ">=", 0.7876323461532593), ("pcr", "size", "<=", 0.25013893842697144), ("d5", "size", "<=", 2.2037668228149414)),
      ("price", 250), ("pct", 12.5), ("stop", 2), trail=("same",), hold=180, clock=355),
    V("NST-04", "First 5-min candle", ("first", 5, .08), 0, 12, 1, EVERY,
      (("pdpos", "side", ">=", 0.0), ("e50", "side", ">=", 0.0), ("d5", "size", "<=", 2.2037668228149414)),
      ("itm", 0), ("pct", 10), trail=("pct", 0, 20), cost=10, hold=180, clock=165),
    V("NST-05", "Expiry-day Rs 50 options", ("pmom", 5, 62, 25), 0, 345, 1, (0,), (("rng30", "plain", ">=", 0.7876323461532593),),
      ("own", 5, 62), ("pts", 20), ("pts", 40), trail=("pts", 20, 20), clock=370),
)
BY_ID = {v.id: v for v in VERSIONS}
MARKET = {v.id: BUYS if v.kind == "buy" else SELLS for v in VERSIONS}


# ── the signals: [(minute, 1 up / -1 down), ...] of the running session, known at the end of that minute ─────────────

def at_time(D, t: int) -> list:
    return [(t, 1)] if D.done >= t and np.isfinite(D.close[t]) else []


def first_candle(D, tf: int, body: float) -> list:
    """The day's first candle, when its body is at least `body` % of its opening price."""
    B = D.bars(tf)
    for i in range(B.a, B.n):
        if B.end[i] == tf - 1:
            x = (B.c[i] - B.o[i]) / B.o[i] * 100
            return [(tf - 1, 1 if x > 0 else -1)] if abs(x) >= body else []
    return []


ENTRY = {"clock": at_time, "first": first_candle, "option": T.by_option, "ddn": TG.ddn, "pmom": TG.ENTRY["pmom"]}


def fair(D):
    """The session with a minute's low and high as in REACH (its stored reaches are dropped: the desk's other strategies have their own sessions)."""
    known: dict = {}

    def reach(cp: int, j: int, m: int):
        k = (cp, j, m)
        if k not in known:
            x = [v for v in (D.beyond(cp, j, m), D.beyond(cp, j, m + 1)) if v is not None]
            lo, hi = T.reach(D.S, D.d, cp, j, m, D.S.k0 + 50.0 * j, REACH)
            known[k] = (float(np.nanmin([lo, *x])), float(np.nanmax([hi, *x]))) if x else (lo, hi)
        return known[k]
    D.reach = reach
    return D


def signals(D, rule: tuple) -> list:
    key = ("nst", *rule)
    if key not in D._entries:
        D._entries[key] = ENTRY[rule[0]](D, *rule[1:])
    return D._entries[key]


# ── a sold option and its protection ─────────────────────────────────────────────────────────────────────────────────

def two_prices(D, cp: int, j: int, u: int):
    """(what a sale brings, what a purchase costs, estimated?) for a contract on snapshot u; None when the recorder has nothing of it there."""
    q = D.bid(cp, j, u)
    if q:
        return q
    p, b, a = (float(x[cp, j, u]) for x in (D.S.ltp, D.S.bid, D.S.ask))
    if not p > 0:
        return None
    gap = 2 * T.usual_gap(p, u)                                          # one side of the book is empty: nobody bids for a worthless option
    return b if b > 0 else 0.0 if p <= 1 else max(p - gap, 0.0), a if a > 0 else p + gap, not a > 0 or (p > 1 and not b > 0)


def run_pair(v: V, D, cp: int, ja: int, jb: int, m0: int, side: int, e: int, end: int, ref: float, first_sold: float, later, over: bool) -> dict:
    """One pair from its entry on snapshot e to its exit, or to the newest minute known. ref: the premium received, first_sold: the sold option's
    price, both as the study takes them for the whole position."""
    S, done, spot = D.S, D.done, float(D.close[m0])
    sold, paid = S.quote(cp, ja, e)[0], S.quote(cp, jb, e)[1]
    stop, back = sold * (1 + v.stop[1] / 100), v.cost / 100 * ref
    goal = v.target[1] * v.stop[1] / 100 * first_sold if v.target[0] == "stop" else None
    with_us = v.target[1] / 100 * spot if v.target[0] == "nifty" else None
    a, b, best, m, out, shut, est, moved = sold, paid, 0.0, e, None, None, False, False

    def close_at(u0: int):
        """(snapshot, cost of the sold option, value of the protection, estimated?) on the first snapshot from u0 on that has both; the last
        prices with a double gap when WAIT minutes have none; None: not known yet."""
        for u in range(u0, min(u0 + T.WAIT, 376) + 1):
            if u > done + 1:
                break
            q, r = two_prices(D, cp, ja, u), two_prices(D, cp, jb, u)
            if q and r:
                xa, xb = q[1], r[0]
                if out == "stop":
                    p, w = D.last(cp, ja, u), D.last(cp, jb, u)
                    xa, xb = max(xa, p + 2 * T.usual_gap(p, u)), max(min(xb, w - 2 * T.usual_gap(w, u)), 0.0)
                return u, xa, xb, q[2] or r[2]
        if not over and done + 1 < u0 + T.WAIT:
            return None
        return u0, a + 2 * T.usual_gap(a, u0), max(b - 2 * T.usual_gap(b, u0), 0.0), True
    while True:
        if out or m >= end or (over and m > done):
            if got := close_at(m):
                (shut, a, b, est), out = got, out or "time"
            break
        if m > done:
            break
        p, w = D.last(cp, ja, m + 1), D.last(cp, jb, m + 1)
        a, b = p if p > 0 else a, w if w > 0 else b
        gain = (sold - a) - (paid - b)
        if a >= stop:
            out = "stop"
        elif goal and gain >= goal:
            out = "target"
        elif back and best >= back and gain <= 0:
            out, moved = "stop", True
        best = max(best, gain)
        if not out and with_us and side * (D.close[m] - spot) >= with_us:
            out = "target"
        if not out and any(t <= m and s in (-side, 2 * side) for t, s in later):
            out = "signal"
        m += 1
    if shut is None:                                                      # still open: what closing it would cost on the newest quotes
        now = next(((q[1], r[0]) for u in range(min(done + 1, 376), e - 1, -1) if (q := two_prices(D, cp, ja, u)) and (r := two_prices(D, cp, jb, u))), (a, b))
        a, b = now
    return {"cp": cp, "ja": ja, "jb": jb, "sold": sold, "paid": paid, "cost": a, "value": b, "at": shut, "why": out if shut is not None else None,
            "est": est, "moved": moved}


def fees(p: dict, qty: float) -> float:
    """Angel One's charges on one pair: four orders."""
    return T.fees(qty * (p["paid"] + p["cost"]), qty * (p["sold"] + p["value"]), 4 * math.ceil(qty / 1800))


# ── one strategy, one session ────────────────────────────────────────────────────────────────────────────────────────

class _Strike:
    def __init__(self, *strike):
        self.strike = strike


def rows(v: V, D, side: int, m: int) -> list:
    """[(call 0 / put 1, the row it trades, the row of its protection or None), ...]; empty: no option at the wanted price or strike."""
    out = []
    for cp in ((0, 1) if v.kind == "fly" else (1 if side > 0 else 0,) if v.kind == "spread" else (0 if side > 0 else 1,)):
        own = v.strike[0] == "own"
        j = T.choose(_Strike("price", v.strike[2]) if own else v, D, cp, v.strike[1] if own else m)
        w = None if v.kind == "buy" else j + (-1 if cp else 1) * v.wing // 50
        if j < 0 or (w is not None and not 0 <= w < D.S.nK):
            return []
        out.append((cp, j, w))
    return out


def trades_of(v: V, D, over: bool, start_t: int = 0, may=None) -> tuple[list[dict], dict]:
    """The strategy's trades of the session so far, and its latest signal's fate. may(position, snapshot time): False skips an entry this desk can no
    longer take (it was not recorded in time)."""
    fate = {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    out: list[dict] = []
    if D.expiry_in not in v.days:
        return out, fate
    S, free, events = D.S, -1, signals(D, v.entry)
    for i, (m, side) in enumerate(events):
        if abs(side) == 2 or not v.first <= m <= v.last or S.t_of(m + 1) < start_t or not np.isfinite(D.close[m]) or not T.agrees(v, D, m, side):
            continue
        fate.update(n_today=fate["n_today"] + 1, last_t=S.t_of(m + 1), today=True, taken=False)
        if out and (out[-1]["open"] or m < free):
            fate["why"] = "a trade was already open"
            continue
        if len(out) >= v.most:
            fate["why"] = "the day's trades are used up"
            continue
        legs = rows(v, D, side, m)
        if not legs:
            fate["why"] = "no option at the wanted price or strike"
            continue
        every = [(cp, j) for cp, *js in legs for j in js if j is not None]
        e = next((u for u in range(m + 1, m + 4) if u <= 374 and all(S.quote(cp, j, u) for cp, j in every)), None)
        end = v.clock if e is None or not v.hold else min(v.clock, e + v.hold)
        if e is None or e >= end:
            fate["why"] = "waiting for the next quote" if e is None and not over and D.done < m + 3 else "no quote to trade at"
            continue
        if any(D.volume(cp, j, m) // 250 * 25.0 < LOT for cp, j in every):         # one lot is at most a tenth of five minutes' volume
            fate["why"] = "the option trades too little"
            continue
        later = [y for y in events[i + 1:] if y[0] > m] if v.flip else ()
        x = {"side": side, "t": m, "e": e, "legs": legs, "name": sym(v, D, legs)}
        if v.kind == "buy":
            (cp, j, _), = legs
            ask = S.quote(cp, j, e)[1]
        else:
            got = [S.quote(cp, j, e)[0] - S.quote(cp, w, e)[1] for cp, j, w in legs]
            x.update(credit=sum(got), ref=sum(got) / len(got))
            if x["ref"] <= .5:
                fate["why"] = "the premium is too small"
                continue
        if may is not None and not may(x["name"], S.t_of(e)):
            fate["why"] = "the desk saw it too late"
            continue
        if v.kind == "buy":
            x.update(TG.run_trade(v, D, cp, j, m, side, side, e, end, ask, later, over))
            x["net"] = LOT * (x["px"] - x["buy"]) - T.fees(LOT * x["buy"], LOT * x["px"], 2)
        else:
            first = S.quote(legs[0][0], legs[0][1], e)[0]
            P = [run_pair(v, D, cp, j, w, m, side, e, end, x["ref"], first, later, over) for cp, j, w in legs]
            blocked = max(v.wing - x["credit"], 0.0) + (.04 if D.expiry_in == 0 else .02) * float(D.close[m]) * len(P)
            x.update(pairs=P, buy=x["credit"], px=sum(p["cost"] - p["value"] for p in P), open=any(p["at"] is None for p in P), need=LOT * blocked,
                     net=sum(LOT * (p["sold"] - p["paid"] - p["cost"] + p["value"]) - fees(p, LOT) for p in P))
            x["at"] = None if x["open"] else max(p["at"] for p in P)
            x["free"] = None if x["open"] else x["at"] - 1
        out.append(x)
        free = x["free"]
        fate.update(taken=True, why=None)
    return out, fate


# ── the ledger ───────────────────────────────────────────────────────────────────────────────────────────────────────

def _K(D, j: int) -> float:
    return D.S.k0 + 50.0 * j


def sym(v: V, D, legs: list) -> str:
    """NIFTY 05JAN27 25400 CE; a seller's whole position: NIFTY 05JAN27 sold 25600 PE, bought 25100 PE."""
    one = DW.symbol(D.S.exp, _K(D, legs[0][1]), "P" if legs[0][0] else "C")
    if v.kind == "buy":
        return one
    sold, bought = (" + ".join(f"{int(_K(D, x[i]))} {'PE' if x[0] else 'CE'}" for x in legs) for i in (1, 2))
    return f"{' '.join(one.split()[:2])} sold {sold}, bought {bought}"


def trade_id(v: V, name: str, entry_t: int) -> str:
    return f"{v.id}|{MARKET[v.id]}|{name}|{entry_t}|1"


def _why(p: dict) -> str:
    return ("moved stop" if p["moved"] else T.WHY[p["why"]]) + (" (price estimated)" if p["est"] else "")


def docs(v: V, D, trades: list[dict]) -> list[dict]:
    """Ledger documents, one a position. `fixed_qty`: always one lot; r_net carries the trade's exact charges."""
    out, S = [], D.S
    for x in trades:
        entry_t, sells = S.t_of(x["e"]), v.kind != "buy"
        gross = LOT * (x["px"] - x["buy"]) * (-1 if sells else 1)
        doc = {"_id": trade_id(v, x["name"], entry_t), "acct": v.id, "book": f"{v.id}|{MARKET[v.id]}", "mkt": MARKET[v.id], "sym": x["name"],
               "variant": v.id.split("-", 1)[1], "side": -1 if sells else 1, "date": S.date, "entry_t": entry_t,
               "exit_t": None if x["open"] else S.t_of(x["at"]), "exit_date": S.date, "entry": round(x["buy"], 2), "stop": None, "target": None,
               "exit": round(x["px"], 2), "unit": round(x["buy"], 2), "fixed_qty": LOT, "r_net": x["net"] / (LOT * round(x["buy"], 2)),
               "r_gross": gross / (LOT * round(x["buy"], 2)), "cost_r": (gross - x["net"]) / (LOT * round(x["buy"], 2)), "open": x["open"], "rank": None}
        if sells:
            P, tell = x["pairs"], lambda p, j: f"{int(_K(D, p[j]))} {'PE' if p['cp'] else 'CE'}"
            what = "Iron fly" if v.kind == "fly" else f"{'Put' if P[0]['cp'] else 'Call'} spread"
            doc["setup"] = (f"{what}, 1 lot: sold " + " and ".join(f"{tell(p, 'ja')} at {p['sold']:.2f}" for p in P) + ", bought "
                            + " and ".join(f"{tell(p, 'jb')} at {p['paid']:.2f}" for p in P) + f", signal at {T.clock(x['t'])}")
            said = [_why(p) if p["at"] is not None else "open" for p in P]
            doc["reason"] = said[0] if len(set(said)) == 1 else ", ".join(f"{'put' if p['cp'] else 'call'} side {w}" for p, w in zip(P, said))
            doc["last"], doc["margin_inr"] = round(x["px"], 2), round(x["need"], 2)
            doc["legs"] = [{"sym": DW.symbol(S.exp, _K(D, p[j]), "P" if p["cp"] else "C"), "side": sd, "entry": round(p[a], 2), "exit": round(p[b], 2),
                            "exit_t": None if p["at"] is None else S.t_of(p["at"]), "reason": w}
                           for p, w in zip(P, said) for j, sd, a, b in (("ja", -1, "sold", "cost"), ("jb", 1, "paid", "value"))]
        else:
            doc["setup"] = f"{'Call' if x['cp'] == 'C' else 'Put'}, 1 lot, signal at {T.clock(x['t'])}"
            doc["reason"] = "open" if x["open"] else ("moved stop" if x["why"] == "stop" and x["moved"] else T.WHY[x["why"]]) + (" (price estimated)" if x["est"] else "")
            doc["last"], doc["stop"] = round(x["last"], 2), round(x["stop"], 2) if x["stop"] else None
            doc["target"] = round(x["target"], 2) if x["target"] else None
        out.append(doc)
    return out


def run(desk, acct: str, start_t: int, since: str = "", may=None) -> tuple[list[dict], dict]:
    """A strategy's ledger documents from the day `since` on, over the sessions of a nifty_top_grade.Pass. may(trade id, entry time)."""
    v, out, fate = BY_ID[acct], [], {}
    for D, over in desk.sessions:
        if D.date < since:
            continue
        tr, fate = trades_of(v, fair(D), over, start_t, None if may is None else (lambda name, u: may(trade_id(v, name, u), u)))
        fate["today"] = fate["today"] and not over
        out += docs(v, D, tr)
    return out, fate
