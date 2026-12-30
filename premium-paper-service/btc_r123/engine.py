"""The Delta-options engine: option strategies from YouTube run on Delta Exchange India's recorded option chains.

Input: the minute snapshots the paper desk records (premium-paper-service/dx_chain.py): for each minute, every kept BTC
or XAUT option's best bid / ask, mark price, mark IV, delta and open interest, and the spot index. A strategy sees one
snapshot at a time, in time order, and nothing after it.

Fills (no look-ahead):
- an order a strategy places on the snapshot of minute t is filled on the NEXT recorded snapshot: buys at its best ask,
  sales at its best bid. An entry fills only when every leg has that side quoted; otherwise it waits, up to
  ENTRY_WAIT_S, then is dropped. An exit leg without a quote waits for the next snapshot that has one;
- a leg still open when its contract settles is settled at its intrinsic value against the spot of the last snapshot at
  or before the settlement time (Delta settles BTC options at 12:00 UTC and XAUT options at 16:00 UTC);
- stops and targets are checked on each snapshot on the MID of best bid and ask (the mark price when one side is
  empty), and the resulting order fills on the next snapshot like any other.

Costs (Delta India's product fields, 10 Dec 2026): a fill pays min(0.01% of the underlying notional, 3.5% of the
premium) plus 18% GST, per contract; an in-the-money settlement pays min(0.015% of notional, 5% of the settlement
value) plus GST (Delta India help centre). One contract is 0.001 BTC or 0.001 XAUT.

Positions are recorded per UNIT: one unit is `ratio` contracts of every leg. The paper ledger sizes the units (1% of
equity at risk per trade, the desk's rule) from each trade's `risk` (dollars per unit) and blocks `margin` (dollars per
unit) while it is open.

State: Engine.dump() / Engine.load() carry everything (open position, pending orders, counters, the strategy's own
state) as JSON, so the desk can process only the snapshots that arrived since its last cycle; a replay from the start
and any split into increments produce the same trades (dx_checks.py proves it).
"""

from __future__ import annotations

import math
from functools import lru_cache
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
CV = {"BTC": 0.001, "XAUT": 0.001}                 # contract value (underlying units per contract)
SETTLE_H = {"BTC": 12, "XAUT": 16}                 # settlement hour, UTC
TAKER = 0.0001                                     # of underlying notional
PREMIUM_CAP = 0.035                                # of premium
SETTLE_FEE, SETTLE_CAP = 0.00015, 0.05
GST = 0.18
SHORT_MARGIN = 0.01                                # of notional, on top of the premium (product initial_margin 1%)
ENTRY_WAIT_S = 300
SAFETY_MULT = 3.0                                  # sizing only: a sold structure with no stop is sized as if it were
                                                   # bought back at 3x its credit (the desk's QI2-01 convention)


# ── contracts ────────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=65536)
def parse(sym: str) -> tuple[str, str, float, int]:
    """'C-BTC-47600-111226' -> ('C', 'BTC', 47600.0, settlement unix time)."""
    typ, und, k, d = sym.split("-")
    exp = datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2]), SETTLE_H.get(und, 12), tzinfo=timezone.utc)
    return typ, und, float(k), int(exp.timestamp())


def intrinsic(sym: str, spot: float) -> float:
    typ, _, k, _ = parse(sym)
    return max(spot - k, 0.0) if typ == "C" else max(k - spot, 0.0)


def fee(price: float, spot: float, cv: float) -> float:
    """Trading fee of one contract at this premium (dollars, GST included)."""
    return (1 + GST) * min(TAKER * spot * cv, PREMIUM_CAP * max(price, 0.0) * cv)


def settle_fee(value: float, spot: float, cv: float) -> float:
    return (1 + GST) * min(SETTLE_FEE * spot * cv, SETTLE_CAP * value * cv) if value > 0 else 0.0


# ── one snapshot of the chain ────────────────────────────────────────────────────────

class Chain:
    """One recorded minute: rows[sym] = (bid, ask, bid size, ask size, mark, iv, delta, oi)."""

    def __init__(self, snap: dict):
        self.t = int(snap["t"])
        self.spot = float(snap["s"]) if snap.get("s") else None
        self.rows = {r[0]: tuple(r[1:]) for r in snap.get("q") or []}
        self._meta = {s: parse(s) for s in self.rows}

    # quotes
    def bid(self, sym):
        r = self.rows.get(sym)
        return r[0] if r and r[0] is not None and r[0] > 0 else None

    def ask(self, sym):
        r = self.rows.get(sym)
        return r[1] if r and r[1] is not None and r[1] > 0 else None

    def mark(self, sym):
        r = self.rows.get(sym)
        return r[4] if r else None

    def mid(self, sym):
        b, a = self.bid(sym), self.ask(sym)
        if b is not None and a is not None:
            return (b + a) / 2.0
        return self.mark(sym)

    def iv(self, sym):
        r = self.rows.get(sym)
        return r[5] if r else None

    def delta(self, sym):
        r = self.rows.get(sym)
        return r[6] if r else None

    # the chain's shape
    def expiries(self, min_s: int = 0) -> list[int]:
        """Settlement times still ahead (by at least min_s seconds), soonest first."""
        return sorted({m[3] for m in self._meta.values() if m[3] - self.t > min_s})

    def contracts(self, exp: int, typ: str) -> list[tuple[float, str]]:
        """(strike, symbol) of one expiry and type with both sides quoted, by strike."""
        return sorted((m[2], s) for s, m in self._meta.items()
                      if m[3] == exp and m[0] == typ and self.bid(s) is not None and self.ask(s) is not None)

    def atm_strike(self, exp: int) -> float | None:
        """The strike nearest spot that has both a quoted call and a quoted put (the lower one on a tie)."""
        if self.spot is None:
            return None
        calls = {k for k, _ in self.contracts(exp, "C")}
        both = sorted(k for k, _ in self.contracts(exp, "P") if k in calls)
        return min(both, key=lambda k: (abs(k - self.spot), k)) if both else None

    def sym(self, exp: int, typ: str, strike: float) -> str | None:
        for k, s in self.contracts(exp, typ):
            if k == strike:
                return s
        return None

    # strike pickers: each returns a symbol (or None when nothing quoted fits)
    def pick_atm(self, exp: int, typ: str) -> str | None:
        k = self.atm_strike(exp)
        return self.sym(exp, typ, k) if k is not None else None

    def pick_steps(self, exp: int, typ: str, n: int) -> str | None:
        """n strikes out of the money from the ATM strike (n < 0: in the money)."""
        k0 = self.atm_strike(exp)
        if k0 is None:
            return None
        ks = [k for k, _ in self.contracts(exp, typ)]
        if k0 not in ks:
            return None
        i = ks.index(k0) + (n if typ == "C" else -n)
        return self.sym(exp, typ, ks[i]) if 0 <= i < len(ks) else None

    def pick_distance(self, exp: int, typ: str, dist: float, pct: bool = True) -> str | None:
        """The strike nearest spot +- dist (a fraction of spot when pct, else price points): calls above, puts below."""
        if self.spot is None:
            return None
        d = self.spot * dist if pct else dist
        want = self.spot + d if typ == "C" else self.spot - d
        cs = self.contracts(exp, typ)
        return min(cs, key=lambda x: (abs(x[0] - want), x[0]))[1] if cs else None

    def pick_delta(self, exp: int, typ: str, target: float) -> str | None:
        """The strike whose absolute delta is nearest `target` (0.30 = a 30-delta option)."""
        cs = [(abs(abs(self.delta(s)) - target), k, s) for k, s in self.contracts(exp, typ) if self.delta(s) is not None]
        return min(cs)[2] if cs else None

    def pick_premium(self, exp: int, typ: str, price: float, rule: str = "nearest") -> str | None:
        """The strike whose mid is nearest `price` ('nearest'), or the highest mid not above it ('at_most'), or the
        lowest mid not below it ('at_least')."""
        cs = [(self.mid(s), k, s) for k, s in self.contracts(exp, typ) if self.mid(s) is not None]
        if rule == "at_most":
            cs = [c for c in cs if c[0] <= price]
            return max(cs)[2] if cs else None
        if rule == "at_least":
            cs = [c for c in cs if c[0] >= price]
            return min(cs)[2] if cs else None
        return min(cs, key=lambda c: (abs(c[0] - price), c[1]))[2] if cs else None

    def strike_of(self, sym: str) -> float:
        return parse(sym)[2]


# ── expiry pickers ───────────────────────────────────────────────────────────────────

def first_expiry(ch: Chain, min_s: int = 0) -> int | None:
    e = ch.expiries(min_s)
    return e[0] if e else None


def expiry_nearest_days(ch: Chain, days: float) -> int | None:
    e = ch.expiries(0)
    return min(e, key=lambda x: (abs((x - ch.t) / 86400 - days), x)) if e else None


def weekly_expiry(ch: Chain, min_s: int = 0) -> int | None:
    """The first Friday settlement still ahead (by min_s)."""
    for e in ch.expiries(min_s):
        if datetime.fromtimestamp(e, timezone.utc).weekday() == 4:
            return e
    return None


def monthly_expiry(ch: Chain, min_s: int = 0) -> int | None:
    """The first last-Friday-of-the-month settlement still ahead (by min_s)."""
    for e in ch.expiries(min_s):
        d = datetime.fromtimestamp(e, timezone.utc)
        if d.weekday() == 4 and (d + timedelta(days=7)).month != d.month:
            return e
    return None


# ── positions ────────────────────────────────────────────────────────────────────────

@dataclass
class Leg:
    sym: str
    side: int                     # +1 bought, -1 sold
    ratio: int = 1
    entry_px: float | None = None
    entry_t: int | None = None
    exit_px: float | None = None
    exit_t: int | None = None
    fees: float = 0.0             # dollars per unit (ratio contracts)
    why: str | None = None        # how it was closed

    @property
    def open(self) -> bool:
        return self.entry_t is not None and self.exit_t is None


@dataclass
class Position:
    legs: list = field(default_factory=list)          # Leg
    opened_t: int | None = None
    setup: str = ""
    risk: float = 0.0                                  # dollars per unit (sizing)
    margin: float = 0.0                                # dollars per unit
    entry_credit: float = 0.0                          # premium received (+) or paid (-) per unit at the first fills
    stop: float | None = None                          # shown on the page: the stop level (net premium per unit)
    target: float | None = None
    info: dict = field(default_factory=dict)           # the strategy's notes on this position (JSON values)

    def open_legs(self) -> list:
        return [x for x in self.legs if x.open]


@dataclass
class Order:
    kind: str                     # "open" | "close" | "add"
    legs: list                    # for open/add: [(sym, side, ratio)], for close: leg indexes
    placed_t: int
    why: str = ""
    setup: str = ""
    info: dict = field(default_factory=dict)


class Ctx:
    """What a strategy sees on one snapshot."""

    def __init__(self, eng: "Engine", ch: Chain, prev: Chain | None):
        self.eng, self.ch, self.prev = eng, ch, prev
        self.t, self.spot = ch.t, ch.spot
        self.ist = datetime.fromtimestamp(ch.t, IST)
        self.utc = datetime.fromtimestamp(ch.t, timezone.utc)
        self.s = eng.s                                     # the strategy's own JSON state
        self.pos: Position | None = eng.pos
        self.cv = CV[eng.und]

    # orders
    @property
    def busy(self) -> bool:
        """An order is waiting to fill."""
        return bool(self.eng.orders)

    def open(self, legs: list, setup: str, info: dict | None = None) -> bool:
        """Open a position: legs = [(symbol, +1 buy / -1 sell, ratio)]. Fills on the next snapshot (all legs or none)."""
        if self.eng.pos is not None or self.eng.orders or not legs or any(s is None for s, _, _ in legs):
            return False
        self.eng.orders.append(Order("open", [list(x) for x in legs], self.t, setup=setup, info=dict(info or {})))
        return True

    def close(self, why: str, legs: list | None = None) -> bool:
        """Close the open legs (or the given leg indexes) at the next snapshot."""
        p = self.eng.pos
        if p is None:
            return False
        idx = [i for i, x in enumerate(p.legs) if x.open and (legs is None or i in legs)]
        if not idx or any(o.kind == "close" and set(o.legs) & set(idx) for o in self.eng.orders):
            return False
        self.eng.orders.append(Order("close", idx, self.t, why=why))
        return True

    def hold(self) -> None:
        """Keep the position (one trade) open while none of its legs is, until release(): a leg-wise strategy whose
        sides were all stopped may still re-enter them inside the same session."""
        self.eng.s["_hold"] = True

    def release(self) -> None:
        """End a hold: the position is finished as soon as no leg is open and no leg is waiting to be added."""
        self.eng.s.pop("_hold", None)
        self.eng._maybe_done(self.ch)

    def pending(self) -> tuple[set, set]:
        """(indexes of legs with a waiting close order, symbols with a waiting open/add order)."""
        idx, syms = set(), set()
        for o in self.eng.orders:
            if o.kind == "close":
                idx.update(o.legs)
            else:
                syms.update(x[0] for x in o.legs)
        return idx, syms

    def add(self, legs: list, why: str) -> bool:
        """Add legs to the open position (an adjustment) at the next snapshot."""
        if self.eng.pos is None or not legs or any(s is None for s, _, _ in legs):
            return False
        self.eng.orders.append(Order("add", [list(x) for x in legs], self.t, why=why))
        return True

    # marks
    def mid(self, sym: str) -> float | None:
        return self.ch.mid(sym)

    def leg_mid(self, leg: Leg) -> float | None:
        return self.ch.mid(leg.sym)

    def open_value(self) -> float | None:
        """Net value of the open legs at mid, per unit, in premium points (bought +, sold -)."""
        p = self.eng.pos
        if p is None:
            return None
        v = 0.0
        for x in p.open_legs():
            m = self.ch.mid(x.sym)
            if m is None:
                return None
            v += x.side * x.ratio * m
        return v

    def pnl_points(self) -> float | None:
        """The position's result so far per unit in premium points (closed legs at their fills, open legs at mid),
        before costs."""
        p = self.eng.pos
        if p is None:
            return None
        tot = 0.0
        for x in p.legs:
            if x.entry_px is None:
                continue
            px = x.exit_px if not x.open else self.ch.mid(x.sym)
            if px is None:
                return None
            tot += x.side * x.ratio * (px - x.entry_px)
        return tot


class Engine:
    """Runs one strategy over snapshots of one underlying."""

    def __init__(self, strategy, und: str, start_t: int):
        self.strat, self.und, self.start_t = strategy, und, start_t
        self.pos: Position | None = None
        self.orders: list[Order] = []
        self.s: dict = {}
        self.trades: list[dict] = []            # finished trades (the caller drains them)
        self.last_t: int | None = None
        self.prev_spot: float | None = None
        self.prev_snap: dict | None = None      # the last minute's time and spot (no quotes: nothing reads them), kept
                                                # so a resumed engine settles exactly as a continuous one
        self.notes: dict = {}                   # counts of untaken setups and why (for the status page)
        self.live_cut: int | None = None        # the desk's freshness rule: an entry decided before this time is
                                                # dropped (quotes that arrive late feed exits, never new entries)
        self._prev_ch: Chain | None = None      # prev_snap as a Chain (a cache; rebuilt from prev_snap after load)

    # ── state ──
    def dump(self) -> dict:
        return {"pos": _pos_dump(self.pos), "orders": [asdict(o) for o in self.orders], "s": self.s,
                "last_t": self.last_t, "prev_spot": self.prev_spot, "prev_snap": self.prev_snap, "notes": self.notes}

    def load(self, d: dict) -> None:
        self.pos = _pos_load(d.get("pos"))
        self.orders = [Order(**o) for o in d.get("orders") or []]
        self.s = d.get("s") or {}
        self.last_t = d.get("last_t")
        self.prev_spot = d.get("prev_spot")
        self.prev_snap = d.get("prev_snap")
        self.notes = d.get("notes") or {}

    def note(self, why: str) -> None:
        self.notes[why] = self.notes.get(why, 0) + 1

    # ── the loop ──
    def step(self, snap: dict, ch: Chain | None = None) -> None:
        """Process one snapshot (`ch`: the same snapshot already parsed, shared by the books of one underlying)."""
        if self.last_t is not None and int(snap["t"]) <= self.last_t:
            return
        ch = ch if ch is not None else Chain(snap)
        prev = self._prev_ch
        if prev is None and self.prev_snap:
            prev = Chain(self.prev_snap)
        if ch.spot is None:                       # an empty minute: nothing can be filled or marked
            self.last_t = ch.t
            return
        self._settle(ch, prev)
        self._fill(ch)
        if ch.t >= self.start_t:
            self.strat.on_snap(Ctx(self, ch, prev))
        self.last_t = ch.t
        self.prev_spot = ch.spot
        self.prev_snap = {"t": ch.t, "s": snap.get("s"), "q": []}   # a resumed engine sees the same
        self._prev_ch = Chain(self.prev_snap)

    def _settle(self, ch: Chain, prev: Chain | None) -> None:
        """Legs whose contract settled since the last snapshot: intrinsic value at the last spot at or before it."""
        p = self.pos
        if p is None:
            return
        for x in p.legs:
            if not x.open:
                continue
            exp = parse(x.sym)[3]
            if exp <= ch.t:
                # the last spot at or before the settlement: this minute's if it is the settlement minute (or nothing
                # earlier is known), else the previous snapshot's (which came before the settlement, or it would have
                # settled there)
                spot = ch.spot if ch.t == exp or prev is None or prev.spot is None else prev.spot
                v = intrinsic(x.sym, spot)
                x.exit_px, x.exit_t, x.why = v, exp, "expiry"
                x.fees += x.ratio * settle_fee(v, spot, CV[self.und])
        # an exit order for a settled leg has nothing left to do
        for o in self.orders:
            if o.kind == "close":
                o.legs = [i for i in o.legs if p.legs[i].open]
        self.orders = [o for o in self.orders if o.kind != "close" or o.legs]
        self._maybe_done(ch)

    def _fill(self, ch: Chain) -> None:
        cv = CV[self.und]
        keep = []
        for o in self.orders:
            if o.placed_t >= ch.t:
                keep.append(o)
                continue
            if o.kind == "open" and self.live_cut is not None and o.placed_t < self.live_cut:
                self.note("entry dropped: decided on a late snapshot")
                continue
            if o.kind in ("open", "add"):
                px = []
                for sym, side, ratio in o.legs:
                    q = ch.ask(sym) if side > 0 else ch.bid(sym)
                    if q is None or parse(sym)[3] <= ch.t:
                        px = None
                        break
                    px.append(q)
                if px is None:
                    if ch.t - o.placed_t <= ENTRY_WAIT_S:
                        keep.append(o)
                    else:
                        self.note("entry dropped: a leg had no quote for 5 minutes")
                    continue
                legs = [Leg(sym, int(side), int(ratio), q, ch.t, fees=int(ratio) * fee(q, ch.spot, cv))
                        for (sym, side, ratio), q in zip(o.legs, px)]
                if o.kind == "open":
                    p = Position(legs=legs, opened_t=ch.t, setup=o.setup, info=o.info)
                    p.entry_credit = -sum(x.side * x.ratio * x.entry_px for x in legs)
                    self.pos = p
                    self._count_entry(ch.t)
                    self.strat.on_open(p, ch)
                    p.risk, p.margin = self.strat.risk(p, ch), margin_of(p, ch)
                elif self.pos is not None:
                    self.pos.legs.extend(legs)
                    self.pos.margin = max(self.pos.margin, margin_of(self.pos, ch))
            else:
                p = self.pos
                if p is None:
                    continue
                left = []
                for i in o.legs:
                    x = p.legs[i]
                    if not x.open:
                        continue
                    q = ch.bid(x.sym) if x.side > 0 else ch.ask(x.sym)
                    if q is None:
                        left.append(i)
                        continue
                    x.exit_px, x.exit_t, x.why = q, ch.t, o.why
                    x.fees += x.ratio * fee(q, ch.spot, cv)
                if left:
                    o.legs = left
                    keep.append(o)
        self.orders = keep
        self._maybe_done(ch)

    def _count_entry(self, t: int) -> None:
        """Entries per UTC day (the last three days), for the status page."""
        day = datetime.fromtimestamp(t, timezone.utc).date().isoformat()
        ent = self.s.setdefault("entries", {})
        ent[day] = ent.get(day, 0) + 1
        for k in sorted(ent)[:-3]:
            del ent[k]
        self.s["last_entry_t"] = t

    def _maybe_done(self, ch: Chain) -> None:
        p = self.pos
        if p is None or p.open_legs() or any(o.kind == "add" for o in self.orders) or self.s.get("_hold"):
            return
        self.trades.append(trade_of(p, self.und, open_=False))
        self.pos = None
        self.strat.on_close(p, ch)

    def open_trade(self, ch_snap) -> dict | None:
        """The open position as a trade marked at a snapshot (a dict or a Chain: the mid), or None."""
        if self.pos is None or not ch_snap:
            return None
        ch = ch_snap if isinstance(ch_snap, Chain) else Chain(ch_snap)
        return trade_of(self.pos, self.und, open_=True, ch=ch)


def margin_of(p: Position, ch: Chain) -> float:
    """Dollars per unit blocked by the open legs: the maximum loss of a covered structure (a debit structure: what it
    cost), else each sold leg's premium plus SHORT_MARGIN of the notional, plus what the bought legs cost."""
    cv = CV[parse(p.legs[0].sym)[1]]
    legs = [x for x in p.legs if x.entry_px is not None and x.exit_t is None]
    if not legs:
        return 0.0
    ml = max_loss(legs, ch.spot)
    bought = sum(x.ratio * x.entry_px for x in legs if x.side > 0) * cv
    if ml is not None:                     # the worst loss already counts what the bought legs cost
        return max(ml, 0.0) * cv
    sold = sum(x.ratio * (x.entry_px + SHORT_MARGIN * (ch.spot or 0.0)) for x in legs if x.side < 0)
    return sold * cv + bought


def max_loss(legs: list, spot: float | None) -> float | None:
    """Worst result at expiry, in premium points per unit (positive = a loss), of legs that share one expiry and whose
    sold calls and sold puts are each covered by bought ones; None when the loss is open-ended or expiries differ."""
    legs = [x for x in legs if x.entry_px is not None and x.exit_t is None]
    if not legs or len({parse(x.sym)[3] for x in legs}) > 1:
        return None
    for typ in ("C", "P"):
        if sum(x.side * x.ratio for x in legs if parse(x.sym)[0] == typ) < 0:
            return None
    ks = sorted({parse(x.sym)[2] for x in legs})
    grid = [0.0] + ks + [ks[-1] * 3]
    worst = min(sum(x.side * x.ratio * (intrinsic(x.sym, s) - x.entry_px) for x in legs) for s in grid)
    return -worst


def credit_of(legs: list) -> float:
    """Net premium received per unit (+ for a credit, - for a debit) at the entry fills."""
    return -sum(x.side * x.ratio * x.entry_px for x in legs if x.entry_px is not None)


def trade_of(p: Position, und: str, open_: bool, ch: Chain | None = None) -> dict:
    cv = CV[und]
    gross_pts, fees = 0.0, 0.0
    last_val = 0.0
    for x in p.legs:
        if x.entry_px is None:
            continue
        if x.open:
            px = ch.mid(x.sym) if ch is not None else None
            if px is None:
                px = ch.mark(x.sym) if ch is not None and ch.mark(x.sym) is not None else x.entry_px
            last_val += x.side * x.ratio * px
        else:
            px = x.exit_px
        gross_pts += x.side * x.ratio * (px - x.entry_px)
        fees += x.fees
    gross = gross_pts * cv
    net = gross - fees
    exit_t = None if open_ else max(x.exit_t for x in p.legs if x.exit_t is not None)
    why = None if open_ else _why(p)
    return {
        "entry_t": p.opened_t, "exit_t": exit_t, "open": open_, "setup": p.setup, "credit": round(p.entry_credit, 6),
        "risk": p.risk, "margin": p.margin, "gross": gross, "fees": fees, "net": net, "reason": "open" if open_ else why,
        "stop": p.stop, "target": p.target, "last": last_val if open_ else None,
        "legs": [{"sym": x.sym, "side": x.side, "ratio": x.ratio, "entry": x.entry_px, "entry_t": x.entry_t,
                  "exit": x.exit_px, "exit_t": x.exit_t, "why": x.why} for x in p.legs],
        "info": p.info,
    }


def _why(p: Position) -> str:
    whys = [x.why for x in p.legs if x.why]
    last = max(p.legs, key=lambda x: x.exit_t or 0)
    return last.why or (whys[-1] if whys else "closed")


def _pos_dump(p: Position | None):
    return None if p is None else {**asdict(p), "legs": [asdict(x) for x in p.legs]}


def _pos_load(d):
    if not d:
        return None
    legs = [Leg(**x) for x in d.pop("legs")]
    return Position(legs=legs, **d)


# ── strategies ───────────────────────────────────────────────────────────────────────

class Strategy:
    """A strategy is a class with on_snap(ctx). It keeps every value it must remember in ctx.s (JSON), never on self."""
    und = "BTC"

    def on_snap(self, ctx: Ctx) -> None:          # pragma: no cover - every strategy defines it
        raise NotImplementedError

    def on_open(self, p: Position, ch: Chain) -> None:
        """Called when an entry fills (set p.stop / p.target for the page here)."""

    def on_close(self, p: Position, ch: Chain) -> None:
        """Called when the last leg is closed."""

    def risk(self, p: Position, ch: Chain) -> float:
        """Dollars per unit at risk, for sizing: the maximum loss of a covered structure, what a bought structure cost,
        or for a sold one with no stop SAFETY_MULT times its credit less the credit."""
        cv = CV[self.und]
        ml = max_loss(p.legs, ch.spot)
        if ml is not None:
            return max(ml, 0.0) * cv
        c = credit_of(p.legs)
        if c <= 0:
            return -c * cv
        return (SAFETY_MULT - 1.0) * c * cv


def stop_risk(p: Position, frac: float) -> float:
    """Dollars per unit lost if a sold structure is bought back at (1 + frac) x its credit."""
    return frac * max(credit_of(p.legs), 0.0) * CV[parse(p.legs[0].sym)[1]]


def ist_minutes(ctx: Ctx) -> int:
    return ctx.ist.hour * 60 + ctx.ist.minute


def at_clock(ctx: Ctx, hhmm: int, tz: str = "ist", window: int = 10) -> bool:
    """True on the first snapshot at or after the clock time (within `window` minutes), once per calendar day of that
    clock: it remembers the day in ctx.s['clock_<tz><hhmm>']."""
    now = ctx.ist if tz == "ist" else ctx.utc
    m = now.hour * 60 + now.minute
    target = (hhmm // 100) * 60 + hhmm % 100
    key = f"clock_{tz}{hhmm}"
    day = now.date().isoformat()
    if target <= m < target + window and ctx.s.get(key) != day:
        ctx.s[key] = day
        return True
    return False


def num(x, nd: int = 6):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), nd)
