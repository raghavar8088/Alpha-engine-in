"""The option strategies read from the YouTube videos (read/*.json), coded on dx_engine for Delta Exchange India's
recorded BTC and XAUT option chains: Bitcoin books (DXB-xx, the Crypto tab) and gold books (DXG-xx, the Gold tab). The
owner's first list (10 Dec 2026) gave DXB-01..19 and DXG-01..04; his second list (50 more channels, the same night;
catalogue/picks2.tsv, each video with its row) gives DXB-20 on and DXG-05 on, at the end of this file.

Only the readings whose verdict is `complete` are coded, and of those not the few whose rules still leave a choice
the coder would have to invent (catalogue/coder2.json names them and why; the page shows its note). Every number
below is the speaker's (an E rule, said, or an I rule, read from his worked trade), except where a comment says `A:`.
Those are the coder's assumptions, made only where the video leaves a gap the desk must fill to place an order. The
same assumptions are listed in each record's `assume`, which the page shows. Nothing here was tuned on any result,
and nothing may be: these books were coded before a single paper trade.

Shared assumptions (every book):
- A: times are IST (every speaker ties his clock to Delta's 17:30 IST BTC expiry, or says IST);
- A: "ATM" is the listed strike nearest the spot index (dx_engine.Chain.atm_strike), and "OTM n" counts listed
  strikes with both sides quoted outward from it (AlgoTest's OTM n), whatever their spacing;
- A: a premium is the mid of best bid and ask; "a premium near $X" is the out-of-the-money strike whose mid is nearest
  X; a stop, target or trigger is checked on the mid at every minute's snapshot;
- A: one contract per leg per unit (ratios as said); the desk sizes units at 1% of equity at risk (the desk's rule);
- A: gold methods taught on MCX gold are traded on Delta's XAUT options, the only gold options the desk can quote:
  their distances are kept as fractions of the price, and "monthly / next expiry" becomes the XAUT expiry named.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from dx_engine import (IST, CV, Chain, Ctx, Position, Strategy, at_clock, credit_of, first_expiry, intrinsic, margin_of,
                       max_loss, parse)

UTC = timezone.utc


# ── helpers ──────────────────────────────────────────────────────────────────────────

def ist_day(t: int) -> date:
    return datetime.fromtimestamp(t, IST).date()


def ist_at(day: date, hhmm: int) -> int:
    return int(datetime(day.year, day.month, day.day, hhmm // 100, hhmm % 100, tzinfo=IST).timestamp())


def expiry_on(ch: Chain, day: date) -> int | None:
    """The expiry settling on this IST date (BTC dailies 17:30 IST, XAUT 21:30 IST), if listed and still ahead."""
    for e in ch.expiries(60):
        if ist_day(e) == day:
            return e
    return None


def _is_monthly(e: int) -> bool:
    d = datetime.fromtimestamp(e, UTC)
    return d.weekday() == 4 and (d + timedelta(days=7)).month != d.month


def monthly_of(ch: Chain, year: int, month: int) -> int | None:
    """The last-Friday (monthly) expiry of that calendar month, if listed and still ahead."""
    for e in ch.expiries(60):
        d = datetime.fromtimestamp(e, UTC)
        if (d.year, d.month) == (year, month) and _is_monthly(e):
            return e
    return None


def next_month(day: date) -> tuple[int, int]:
    return (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)


def friday_at_least(ch: Chain, days: float, after: int | None = None) -> int | None:
    """The first Friday expiry at least `days` ahead (and after `after`)."""
    for e in ch.expiries(int(days * 86400)):
        if datetime.fromtimestamp(e, UTC).weekday() == 4 and (after is None or e > after):
            return e
    return None


def otm(ch: Chain, exp: int, typ: str) -> list[tuple[float, str]]:
    """Quoted out-of-the-money strikes of one expiry: calls above spot, puts below."""
    return [(k, s) for k, s in ch.contracts(exp, typ) if (k > ch.spot if typ == "C" else k < ch.spot)]


def otm_premium(ch: Chain, exp: int, typ: str, price: float) -> str | None:
    """The out-of-the-money strike whose mid is nearest `price` (the nearer strike to spot on a tie)."""
    cs = [(ch.mid(s), k, s) for k, s in otm(ch, exp, typ) if ch.mid(s) is not None]
    if not cs:
        return None
    return min(cs, key=lambda c: (abs(c[0] - price), abs(c[1] - ch.spot)))[2]


def nearest(ch: Chain, exp: int, typ: str, level: float) -> str | None:
    """The quoted strike nearest a price level (the lower one on a tie)."""
    cs = ch.contracts(exp, typ)
    return min(cs, key=lambda x: (abs(x[0] - level), x[0]))[1] if cs else None


def beyond(ch: Chain, exp: int, typ: str, sym: str, level: float) -> str | None:
    """A wing: the quoted strike nearest `level` among those strictly further out of the money than `sym`."""
    k0 = parse(sym)[2]
    cs = [(k, s) for k, s in ch.contracts(exp, typ) if (k > k0 if typ == "C" else k < k0)]
    return min(cs, key=lambda x: (abs(x[0] - level), x[0]))[1] if cs else None


def next_out(ch: Chain, exp: int, typ: str, sym: str) -> str | None:
    """The next quoted strike further out of the money than `sym`."""
    k0 = parse(sym)[2]
    cs = [(k, s) for k, s in ch.contracts(exp, typ) if (k > k0 if typ == "C" else k < k0)]
    if not cs:
        return None
    return min(cs)[1] if typ == "C" else max(cs)[1]


def wing_premium(ch: Chain, exp: int, typ: str, sym: str, price: float) -> str | None:
    """A wing further out than `sym` whose mid is nearest `price`."""
    k0 = parse(sym)[2]
    cs = [(ch.mid(s), k, s) for k, s in ch.contracts(exp, typ)
          if (k > k0 if typ == "C" else k < k0) and ch.mid(s) is not None]
    return min(cs, key=lambda c: (abs(c[0] - price), abs(c[1] - k0)))[2] if cs else None


def typ_of(sym: str) -> str:
    return parse(sym)[0]


def buyback(ctx: Ctx) -> float | None:
    """What the open legs would cost to close at mid, per unit (a credit structure: the premium still sold)."""
    v = ctx.open_value()
    return None if v is None else -v


# ── shared shapes ────────────────────────────────────────────────────────────────────

class Base(Strategy):
    und = "BTC"
    SETUP = ""

    def __init__(self, slot=None):
        self.slot = slot


class LegShort(Base):
    """Sell a call and a put at a clock time, each leg on its own: a stop (and a target) per leg, a stopped leg sold
    again ('cost': when its price is back at that side's first entry price; 'asap': at once, the strike picked
    again), whatever is open bought back at the time exit. One session is one trade."""
    ENTRY = 920                  # IST hhmm
    DAYS: set | None = None      # IST weekdays (Monday 0) on which a session may start
    EXIT = (0, 1729)             # (days after the entry date, IST hhmm)
    STOP: float | None = 1.0     # leg bought back when its mid reaches entry x (1 + STOP)
    TARGET: float | None = None  # leg bought back when its mid falls to entry x (1 - TARGET)
    RE_N = 0                     # re-entries per side after a stop
    RE_MODE = "cost"

    def expiry(self, ctx: Ctx) -> int | None:
        return expiry_on(ctx.ch, ctx.ist.date())

    def pick(self, ctx: Ctx, exp: int, typ: str) -> str | None:  # pragma: no cover - each book defines it
        raise NotImplementedError

    def slot_ok(self, ctx: Ctx) -> bool:
        return True

    def risk(self, p: Position, ch: Chain) -> float:
        if self.STOP is None:
            return super().risk(p, ch)
        return self.STOP * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p: Position, ch: Chain) -> None:
        c = credit_of(p.legs)
        p.stop = c * (1 + self.STOP) if self.STOP is not None else None
        p.target = c * (1 - self.TARGET) if self.TARGET is not None else None

    def on_snap(self, ctx: Ctx) -> None:
        s = ctx.s
        sess = s.get("sess")
        if sess is None:
            if ctx.pos is not None or ctx.busy:
                return
            if self.DAYS is not None and ctx.ist.weekday() not in self.DAYS:
                return
            if not self.slot_ok(ctx) or not at_clock(ctx, self.ENTRY):
                return
            exp = self.expiry(ctx)
            if exp is None:
                ctx.eng.note("no expiry listed")
                return
            end = min(ist_at(ctx.ist.date() + timedelta(days=self.EXIT[0]), self.EXIT[1]), exp)
            syms = {typ: self.pick(ctx, exp, typ) for typ in ("C", "P")}
            if None in syms.values():
                ctx.eng.note("no strike quoted")
                return
            if ctx.open([(syms["C"], -1, 1), (syms["P"], -1, 1)], self.SETUP):
                ctx.hold()
                s["sess"] = {"exp": exp, "end": end, "n": {"C": 0, "P": 0}, "done": {"C": False, "P": False}}
            return
        p = ctx.pos
        if p is None:
            if not ctx.busy:                     # the entry was dropped (no quote, or a late snapshot)
                s.pop("sess", None)
                ctx.release()
            return
        pend_idx, pend_syms = ctx.pending()
        if ctx.t >= sess["end"]:
            idx = [i for i, x in enumerate(p.legs) if x.open and i not in pend_idx]
            if idx:
                ctx.close("time exit", idx)
            if not p.open_legs() and not pend_syms:
                s.pop("sess", None)
                ctx.release()
            return
        for typ in ("C", "P"):
            mine = [i for i, x in enumerate(p.legs) if typ_of(x.sym) == typ]
            if not mine:
                continue
            i = mine[-1]
            x = p.legs[i]
            if x.open:
                if i in pend_idx:
                    continue
                m = ctx.mid(x.sym)
                if m is None:
                    continue
                if self.STOP is not None and m >= x.entry_px * (1 + self.STOP):
                    ctx.close("stop", [i])
                elif self.TARGET is not None and m <= x.entry_px * (1 - self.TARGET):
                    ctx.close("target", [i])
                continue
            if x.entry_px is None or sess["done"][typ] or any(typ_of(z) == typ for z in pend_syms):
                continue
            if x.why != "stop" or sess["n"][typ] >= self.RE_N:
                sess["done"][typ] = True
                continue
            if self.RE_MODE == "cost":
                m = ctx.mid(x.sym)
                if m is not None and m <= p.legs[mine[0]].entry_px and ctx.add([(x.sym, -1, 1)], "re-entry"):
                    sess["n"][typ] += 1
            else:
                sym = self.pick(ctx, sess["exp"], typ)
                if sym is not None and ctx.add([(sym, -1, 1)], "re-entry"):
                    sess["n"][typ] += 1
        if all(sess["done"].values()) and not p.open_legs() and not ctx.busy:
            s.pop("sess", None)
            ctx.release()


class Combo(Base):
    """A structure opened in one order and closed together: entry at a clock time (or whenever flat), a target / stop
    on the whole position, a time exit or expiry."""
    ENTRY: int | None = None     # IST hhmm; None = open whenever flat (and past `wait_until`)
    DAYS: set | None = None
    WAIT_S = 0                   # after a position ends, wait this long before the next (continuous books)

    def expiry(self, ctx: Ctx) -> int | None:  # pragma: no cover
        raise NotImplementedError

    def legs(self, ctx: Ctx, exp: int) -> list | None:  # pragma: no cover
        raise NotImplementedError

    def end_time(self, ctx: Ctx, exp: int) -> int | None:
        return None                              # held to expiry

    def exit_why(self, ctx: Ctx, p: Position) -> str | None:
        return None

    def manage(self, ctx: Ctx, p: Position) -> None:
        why = self.exit_why(ctx, p)
        if why:
            ctx.close(why)

    def can_enter(self, ctx: Ctx) -> bool:
        if self.DAYS is not None and ctx.ist.weekday() not in self.DAYS:
            return False
        if self.ENTRY is None:
            return ctx.t >= ctx.s.get("wait_until", 0)
        return at_clock(ctx, self.ENTRY)

    def on_snap(self, ctx: Ctx) -> None:
        s = ctx.s
        p = ctx.pos
        if p is None:
            if s.pop("held", None):
                s["wait_until"] = ctx.t + self.WAIT_S
            if ctx.busy or not self.can_enter(ctx):
                return
            exp = self.expiry(ctx)
            if exp is None:
                ctx.eng.note("no expiry listed")
                return
            legs = self.legs(ctx, exp)
            if not legs or any(x[0] is None for x in legs):
                ctx.eng.note("no strike quoted")
                return
            if len({x[0] for x in legs}) < len(legs):
                ctx.eng.note("two legs on one contract")
                return
            if ctx.open(legs, self.SETUP):
                s["end"] = self.end_time(ctx, exp)
            return
        s["held"] = True
        pend_idx, _ = ctx.pending()
        if pend_idx:
            return
        end = s.get("end")
        if end is not None and ctx.t >= end:
            ctx.close("time exit")
            return
        self.manage(ctx, p)


def _credit_checks(ctx: Ctx, p: Position, target_left: float | None, stop_x: float | None) -> str | None:
    """Credit structures: 'target' when the premium still sold falls to target_left x the credit, 'stop' when it
    reaches stop_x x the credit."""
    v = buyback(ctx)
    c = p.entry_credit
    if v is None or c <= 0:
        return None
    if target_left is not None and v <= target_left * c:
        return "target"
    if stop_x is not None and v >= stop_x * c:
        return "stop"
    return None


# ── Bitcoin: AlgoTest ────────────────────────────────────────────────────────────────

class B01(LegShort):
    """7dU4FfLZltY: 09:20 sell today's OTM4 call and put, 100% stop per leg, one re-cost re-entry, out 17:29."""
    SETUP = "OTM4 0DTE strangle 09:20"
    ENTRY, EXIT, STOP, RE_N, RE_MODE = 920, (0, 1729), 1.0, 1, "cost"

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_steps(exp, typ, 4)


class B02(Base):
    """dUuK0ebNP2g: at 19:30 lock the call and the put priced nearest 80 (next day's expiry); buy each once its premium
    is 140% above the locked price; stop 60% under the entry, raised 5% of the entry for each 6% gained; out 17:29
    next day. Tuesday, Wednesday, Thursday and Sunday only."""
    SETUP = "19:30 premium-80 momentum buy"
    DAYS = {1, 2, 3, 6}
    LOCK, EXIT, PREMIUM, TRIGGER, SL, TRAIL_X, TRAIL_Y = 1930, 1729, 80.0, 2.40, 0.60, 0.06, 0.05

    def risk(self, p, ch):
        return self.SL * max(-credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        debit = -credit_of(p.legs)
        p.stop, p.target = debit * (1 - self.SL), None

    def on_snap(self, ctx):
        s = ctx.s
        sess = s.get("sess")
        p = ctx.pos
        if sess is None:
            if p is not None or ctx.busy or ctx.ist.weekday() not in self.DAYS or not at_clock(ctx, self.LOCK):
                return
            nxt = ctx.ist.date() + timedelta(days=1)
            exp = expiry_on(ctx.ch, nxt)
            if exp is None:
                ctx.eng.note("no expiry listed")
                return
            legs = {}
            for typ in ("C", "P"):
                sym = otm_premium(ctx.ch, exp, typ, self.PREMIUM)
                if sym is not None:
                    legs[typ] = {"sym": sym, "lock": ctx.mid(sym), "state": "wait", "hi": None}
            if not legs:
                ctx.eng.note("no strike quoted")
                return
            s["sess"] = {"exp": exp, "end": min(ist_at(nxt, self.EXIT), exp), "legs": legs}
            return
        pend_idx, pend_syms = ctx.pending()
        if ctx.t >= sess["end"]:
            if p is not None:
                idx = [i for i, x in enumerate(p.legs) if x.open and i not in pend_idx]
                if idx:
                    ctx.close("time exit", idx)
                if p.open_legs() or pend_syms:
                    return
            elif ctx.busy:
                return
            s.pop("sess", None)
            ctx.release()
            return
        for typ, L in sess["legs"].items():
            sym = L["sym"]
            if L["state"] == "ordered":
                if p is not None and any(x.sym == sym for x in p.legs):
                    L["state"] = "in"
                elif sym not in pend_syms:
                    L["state"] = "wait"            # the order was dropped: watch again
            if L["state"] == "wait":
                m = ctx.mid(sym)
                if m is not None and L["lock"] and m >= L["lock"] * self.TRIGGER:
                    ok = ctx.add([(sym, 1, 1)], "momentum entry") if p is not None else ctx.open([(sym, 1, 1)], self.SETUP)
                    if ok:
                        L["state"] = "ordered"
                        ctx.hold()
                continue
            if L["state"] != "in" or p is None:
                continue
            i = max(j for j, x in enumerate(p.legs) if x.sym == sym)
            x = p.legs[i]
            if not x.open:
                L["state"] = "done"
                continue
            if i in pend_idx:
                continue
            m = ctx.mid(sym)
            if m is None:
                continue
            L["hi"] = max(L["hi"] or x.entry_px, m)
            steps = max(math.floor((L["hi"] / x.entry_px - 1.0) / self.TRAIL_X + 1e-9), 0)
            sl = x.entry_px * (1.0 - self.SL + self.TRAIL_Y * steps)
            if m <= sl:
                ctx.close("trailing stop" if steps else "stop", [i])


# ── Bitcoin: Delta Exchange ──────────────────────────────────────────────────────────

class B03(LegShort):
    """ZNtE_tkycvw: 23:00 sell the OTM15 call and put of the next day's expiry, 100% stop per leg, two re-cost
    re-entries per leg, out 17:15 next day."""
    SETUP = "OTM15 overnight strangle 23:00"
    ENTRY, EXIT, STOP, RE_N, RE_MODE = 2300, (1, 1715), 1.0, 2, "cost"

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_steps(exp, typ, 15)


class B04(B03):
    """dK3FCfA6PcI: 23:30 sell the OTM15 call and put of the next day's expiry, 50% stop per leg, four re-cost
    re-entries per leg, out 17:15 next day."""
    SETUP = "OTM15 overnight strangle 23:30"
    ENTRY, EXIT, STOP, RE_N, RE_MODE = 2330, (1, 1715), 0.5, 4, "cost"


class B05(Combo):
    """nI3xJ1SZuJ0: 21:00 sell the call and put about 2% from spot on the next day's expiry; out when the premium
    has decayed 70% or reached twice the credit, else at 17:00 next day. A: entries Monday to Thursday."""
    SETUP = "2% strangle 21:00"
    ENTRY, DAYS = 2100, {0, 1, 2, 3}

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        return [(nearest(ctx.ch, exp, "C", ctx.spot * 1.02), -1, 1), (nearest(ctx.ch, exp, "P", ctx.spot * 0.98), -1, 1)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date() + timedelta(days=1), 1700), exp)

    def risk(self, p, ch):
        return 1.0 * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = 0.30 * c, 2.0 * c

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, 0.30, 2.0)


class _PremiumStrangle(Combo):
    """Zv8_s1wmw6g: sell the out-of-the-money call and put priced nearest PREMIUM; when either leg's price doubles,
    close both; book at 10% of the credit; open again at once (A: whenever flat)."""
    PREMIUM = 1000.0

    def legs(self, ctx, exp):
        return [(otm_premium(ctx.ch, exp, "C", self.PREMIUM), -1, 1), (otm_premium(ctx.ch, exp, "P", self.PREMIUM), -1, 1)]

    def risk(self, p, ch):
        # A: a leg bought back at twice its price loses about that leg's premium, half the credit
        return 0.5 * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = 0.90 * c, None

    def exit_why(self, ctx, p):
        for x in p.open_legs():
            m = ctx.mid(x.sym)
            if m is not None and x.side < 0 and m >= 2.0 * x.entry_px:
                return "stop"
        return _credit_checks(ctx, p, 0.90, None)


class B06(_PremiumStrangle):
    """Zv8_s1wmw6g#0: next month's monthly, legs near $1000."""
    SETUP = "monthly $1000 strangle"
    PREMIUM = 1000.0

    def expiry(self, ctx):
        return monthly_of(ctx.ch, *next_month(ctx.ist.date()))


class B07(_PremiumStrangle):
    """Zv8_s1wmw6g#1: the weekly about a week out, legs near $200."""
    SETUP = "weekly $200 strangle"
    PREMIUM = 200.0

    def expiry(self, ctx):
        return friday_at_least(ctx.ch, 7)


class _PremiumCondor(Combo):
    """B4XQ313bW-s: sell the out-of-the-money call and put priced nearest PREMIUM, buy wings further out priced
    nearest 40% of each sold leg; book at 10% of the credit, cut at STOP_PCT of it; after either, wait a day."""
    PREMIUM, WING, STOP_PCT, WAIT_S = 1000.0, 0.40, 0.05, 86400

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = otm_premium(ch, exp, "C", self.PREMIUM), otm_premium(ch, exp, "P", self.PREMIUM)
        if sc is None or sp is None:
            return None
        lc = wing_premium(ch, exp, "C", sc, self.WING * ch.mid(sc))
        lp = wing_premium(ch, exp, "P", sp, self.WING * ch.mid(sp))
        return [(sc, -1, 1), (sp, -1, 1), (lc, 1, 1), (lp, 1, 1)]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = 0.90 * c, (1 + self.STOP_PCT) * c

    def exit_why(self, ctx, p):
        pnl, c = ctx.pnl_points(), p.entry_credit
        if pnl is None or c <= 0:
            return None
        if pnl >= 0.10 * c:
            return "target"
        if pnl <= -self.STOP_PCT * c:
            return "stop"
        return None


class B08(_PremiumCondor):
    """B4XQ313bW-s#0: monthly iron condor, $1000 sold, $400 wings, target 10%, stop 5% of the credit."""
    SETUP = "monthly $1000 iron condor"
    PREMIUM, STOP_PCT = 1000.0, 0.05

    def expiry(self, ctx):
        return monthly_of(ctx.ch, *next_month(ctx.ist.date()))


class B09(_PremiumCondor):
    """B4XQ313bW-s#1: weekly iron condor 7-10 days out, $200 sold, $80 wings, target 10%, stop about 7% of the
    credit (his $2-2.5 on a $33 maximum profit)."""
    SETUP = "weekly $200 iron condor"
    PREMIUM, STOP_PCT = 200.0, 0.07

    def expiry(self, ctx):
        return friday_at_least(ctx.ch, 7)


class B10(Combo):
    """YITmmWvQmUo: in the evening sell the ATM call and put of the next day's expiry, buy wings 600 points away; out
    early next morning, or at a 10% profit or loss of the margin (the maximum loss)."""
    SETUP = "next-day iron fly"
    ENTRY = 2000                 # A: "evening"

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch = ctx.ch
        k = ch.atm_strike(exp)
        if k is None:
            return None
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        if sc is None or sp is None:
            return None
        return [(sc, -1, 1), (sp, -1, 1), (beyond(ch, exp, "C", sc, k + 600), 1, 1), (beyond(ch, exp, "P", sp, k - 600), 1, 1)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date() + timedelta(days=1), 800), exp)   # A: "early morning"

    def on_open(self, p, ch):
        ml = max_loss(p.legs, ch.spot) or 0.0
        c = credit_of(p.legs)
        p.info["max_loss"] = round(ml, 4)
        p.target, p.stop = c - 0.10 * ml, c + 0.10 * ml

    def exit_why(self, ctx, p):
        pnl, ml = ctx.pnl_points(), p.info.get("max_loss") or 0.0
        if pnl is None or ml <= 0:
            return None
        if pnl >= 0.10 * ml:
            return "target"
        if pnl <= -0.10 * ml:
            return "stop"
        return None


class B11(Combo):
    """5j9sBjAFumU ("Hawk spread"): Friday, sell 5 of the week-1 call and put priced near $300, buy 3 of the week-2
    call and put priced near $300; after the weekend, with a profit, buy 5 of the next strike beyond each sold one;
    everything out on the week-1 expiry day (A: 11:00 IST), and the next Friday's opens."""
    SETUP = "5:3 weekly double calendar"
    ENTRY, DAYS = 1100, {4}      # I: Friday from 11:00 (her weekend window)
    PREMIUM, SOLD, BOUGHT = 300.0, 5, 3

    def expiry(self, ctx):
        return friday_at_least(ctx.ch, 1)

    def legs(self, ctx, exp):
        ch = ctx.ch
        wk2 = friday_at_least(ch, 1, after=exp)
        if wk2 is None:
            return None
        return [(otm_premium(ch, exp, "C", self.PREMIUM), -1, self.SOLD), (otm_premium(ch, exp, "P", self.PREMIUM), -1, self.SOLD),
                (otm_premium(ch, wk2, "C", self.PREMIUM), 1, self.BOUGHT), (otm_premium(ch, wk2, "P", self.PREMIUM), 1, self.BOUGHT)]

    def end_time(self, ctx, exp):
        # A: out at 11:00 IST on the week-1 expiry day ("close before expiry"), so the next Friday's spread opens then
        return min(ist_at(ist_day(exp), 1100), exp)

    def on_open(self, p, ch):
        p.info["wk1"] = parse(p.legs[0].sym)[3]
        p.info["adjust_at"] = ist_at(ist_day(p.opened_t) + timedelta(days=3), 1100)   # A: Monday 11:00 IST

    def manage(self, ctx, p):
        if p.info.get("adjusted") or ctx.t < p.info.get("adjust_at", 1 << 62):
            return
        p.info["adjusted"] = True
        pnl = ctx.pnl_points()
        if pnl is None or pnl <= 0:                     # A: "some profit has accrued" = any profit at mid
            ctx.eng.note("no wings: no profit after the weekend")
            return
        wk1 = p.info["wk1"]
        wings = []
        for x in p.open_legs():
            if x.side < 0 and parse(x.sym)[3] == wk1:
                wings.append((next_out(ctx.ch, wk1, typ_of(x.sym), x.sym), 1, self.SOLD))
        if wings and all(w[0] is not None for w in wings):
            ctx.add(wings, "wings after the weekend")
        else:
            ctx.eng.note("no wings: next strike not quoted")


# ── Bitcoin: Optionables ─────────────────────────────────────────────────────────────

class B12(Combo):
    """LrBXT5C_YYY#0: 14:00 sell today's call and put 250 points from BTC, buy 1.1 times as many 500 points away;
    no stop, held to the 17:30 settlement."""
    SETUP = "14:00 0DTE iron condor"
    ENTRY = 1400

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc, sp = nearest(ch, exp, "C", s + 250), nearest(ch, exp, "P", s - 250)
        if sc is None or sp is None:
            return None
        # 10 sold : 11 bought (his 600 : 660)
        return [(sc, -1, 10), (sp, -1, 10), (beyond(ch, exp, "C", sc, s + 500), 1, 11), (beyond(ch, exp, "P", sp, s - 500), 1, 11)]


class B13(Combo):
    """LrBXT5C_YYY#1: 14:00 sell today's call and put 750 points from BTC, buy the 1,000-point call and put; each
    sold leg stopped at 100%; held to the 17:30 settlement."""
    SETUP = "14:00 0DTE hedged strangle"
    ENTRY = 1400

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc, sp = nearest(ch, exp, "C", s + 750), nearest(ch, exp, "P", s - 750)
        if sc is None or sp is None:
            return None
        return [(sc, -1, 1), (sp, -1, 1), (beyond(ch, exp, "C", sc, s + 1000), 1, 1), (beyond(ch, exp, "P", sp, s - 1000), 1, 1)]

    def on_open(self, p, ch):
        p.stop = sum(x.entry_px * 2 for x in p.legs if x.side < 0) - sum(x.entry_px for x in p.legs if x.side > 0)

    def manage(self, ctx, p):
        for i, x in enumerate(p.legs):
            if x.open and x.side < 0:
                m = ctx.mid(x.sym)
                if m is not None and m >= 2.0 * x.entry_px:
                    ctx.close("stop", [i])        # A: the hedge stays to the settlement


# ── Bitcoin: Theta Gainers ───────────────────────────────────────────────────────────

class B14(LegShort):
    """D9ZubFgO19o: 09:35 sell today's OTM5 call and put, 75% stop per leg, one re-entry (ASAP, OTM5 picked again)
    per side, out 17:25."""
    SETUP = "OTM5 0DTE strangle 09:35"
    ENTRY, EXIT, STOP, RE_N, RE_MODE = 935, (0, 1725), 0.75, 1, "asap"

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_steps(exp, typ, 5)


class B15(LegShort):
    """ZkSHMniltv4: 09:00 sell today's call and put priced nearest $100, 105% stop per leg, out 17:00."""
    SETUP = "$100 0DTE strangle 09:00"
    ENTRY, EXIT, STOP, RE_N = 900, (0, 1700), 1.05, 0

    def pick(self, ctx, exp, typ):
        return otm_premium(ctx.ch, exp, typ, 100.0)


class B16(Combo):
    """Mt0uebHIu7s: 18:00 sell the next day's ATM call and put; out at 50% of the credit kept or a loss equal to the
    credit, else expiry."""
    SETUP = "18:00 ATM straddle"
    ENTRY = 1800

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        return [(ctx.ch.pick_atm(exp, "C"), -1, 1), (ctx.ch.pick_atm(exp, "P"), -1, 1)]

    def risk(self, p, ch):
        return 1.0 * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = 0.5 * c, 2.0 * c

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, 0.5, 2.0)


class B17(LegShort):
    """N1EwDo3fdmU: 22:30 sell the call and put 1.8 x the ATM straddle away from ATM on the expiry two days out, 100%
    stop per leg, out 17:25 on the expiry day. A new one every night: two slots (even / odd days) carry the overlap."""
    SETUP = "1.8x straddle-width strangle, 2-day"
    ENTRY, EXIT, STOP, RE_N = 2230, (2, 1725), 1.0, 0

    def slot_ok(self, ctx):
        return self.slot is None or ctx.ist.date().toordinal() % 2 == self.slot

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=2))

    def pick(self, ctx, exp, typ):
        ch = ctx.ch
        k = ch.atm_strike(exp)
        if k is None:
            return None
        mc, mp = ch.mid(ch.sym(exp, "C", k)), ch.mid(ch.sym(exp, "P", k))
        if mc is None or mp is None:
            return None
        d = 1.8 * (mc + mp)
        return nearest(ch, exp, typ, k + d if typ == "C" else k - d)


class B18(Base):
    """2f4EEUYsIMg: when the new daily opens (17:30 IST) sell its ATM call and put; out when the two together cost
    2100/1860 of the credit (his worked stop); after a stop, sell the same strikes again once their total is back at
    the first credit, at most twice; else held to expiry."""
    SETUP = "17:30 ATM straddle"
    ENTRY, STOP_X, RE_N, RE_LAST_S = 1731, 2100.0 / 1860.0, 2, 1800

    def risk(self, p, ch):
        return (self.STOP_X - 1.0) * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.stop = self.STOP_X * c

    def on_snap(self, ctx):
        s = ctx.s
        p = ctx.pos
        sess = s.get("sess")
        if p is not None:
            if sess is not None and sess.get("credit0") is None:
                sess["credit0"] = p.entry_credit
            pend_idx, _ = ctx.pending()
            if pend_idx:
                return
            if _credit_checks(ctx, p, None, self.STOP_X) == "stop":
                ctx.close("stop")
            return
        if ctx.busy:
            return
        if sess is not None and (ctx.t >= sess["exp"] or sess.get("credit0") is None):
            s.pop("sess", None)                  # expired, or the first entry never filled
            sess = None
        if sess is None:
            if not at_clock(ctx, self.ENTRY):
                return
            exp = expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))
            if exp is None:
                ctx.eng.note("no expiry listed")
                return
            c, pt = ctx.ch.pick_atm(exp, "C"), ctx.ch.pick_atm(exp, "P")
            if c is None or pt is None:
                ctx.eng.note("no strike quoted")
                return
            if ctx.open([(c, -1, 1), (pt, -1, 1)], self.SETUP):
                s["sess"] = {"exp": exp, "C": c, "P": pt, "credit0": None, "n": 0}
            return
        if sess["n"] >= self.RE_N or ctx.t >= sess["exp"] - self.RE_LAST_S:
            return
        mc, mp = ctx.mid(sess["C"]), ctx.mid(sess["P"])
        if mc is not None and mp is not None and mc + mp <= sess["credit0"]:
            if ctx.open([(sess["C"], -1, 1), (sess["P"], -1, 1)], self.SETUP + " re-entry"):
                sess["n"] += 1


class B19(Base):
    """eOv7LBJnHNY: sell the farthest listed call and put of the monthly about a month out, the cheaper side moved
    in until the two premiums match; when one leg costs 3x the other, buy back the cheaper and sell that side again
    at the expensive leg's premium, until the strikes meet (a straddle); out at 70% of the first credit earned or a
    loss equal to it; next cycle the next month."""
    SETUP = "monthly matched strangle, 3x rolls"
    TP, SL, RATIO = 0.70, 1.0, 3.0
    FAR = 0.30                   # A: "farthest listed" = the farthest strikes within 30% of spot (fixed here, never
                                 # whatever band the desk happens to record)

    def risk(self, p, ch):
        return self.SL * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = (1 - self.TP) * c, (1 + self.SL) * c

    def _expiry(self, ctx):
        d = ctx.ist.date()
        if d.day <= 5:
            return monthly_of(ctx.ch, d.year, d.month)
        return monthly_of(ctx.ch, *next_month(d))

    def on_snap(self, ctx):
        s = ctx.s
        p = ctx.pos
        ch = ctx.ch
        if p is None:
            if s.pop("held", None):
                y, m = next_month(ctx.ist.date())
                s["after"] = ist_at(date(y, m, 1), 0)    # A: the next cycle opens in the next month's first days
            if ctx.busy or ctx.t < s.get("after", 0):
                return
            exp = self._expiry(ctx)
            if exp is None:
                ctx.eng.note("no expiry listed")
                return
            calls = [c for c in otm(ch, exp, "C") if c[0] <= ch.spot * (1 + self.FAR)]
            puts = [q for q in otm(ch, exp, "P") if q[0] >= ch.spot * (1 - self.FAR)]
            if not calls or not puts:
                ctx.eng.note("no strike quoted")
                return
            fc, fp = calls[-1][1], puts[0][1]               # the farthest listed strikes (within FAR)
            mc, mp = ch.mid(fc), ch.mid(fp)
            if mc is None or mp is None:
                return
            if mc < mp:
                fc = otm_premium(ch, exp, "C", mp) or fc
            elif mp < mc:
                fp = otm_premium(ch, exp, "P", mc) or fp
            ctx.open([(fc, -1, 1), (fp, -1, 1)], self.SETUP)
            return
        s["held"] = True
        pend_idx, pend_syms = ctx.pending()
        if pend_idx or pend_syms:
            return
        pnl, c0 = ctx.pnl_points(), p.entry_credit
        if pnl is None or c0 <= 0:
            return
        if pnl >= self.TP * c0:
            ctx.close("target")
            return
        if pnl <= -self.SL * c0:
            ctx.close("stop")
            return
        legs = {typ_of(x.sym): (i, x) for i, x in enumerate(p.legs) if x.open and x.side < 0}
        if set(legs) != {"C", "P"}:
            return
        (ic, xc), (ip, xp) = legs["C"], legs["P"]
        kc, kp = parse(xc.sym)[2], parse(xp.sym)[2]
        if kc <= kp:                                          # a straddle (or crossed): no more rolls
            return
        mc, mp = ctx.mid(xc.sym), ctx.mid(xp.sym)
        if not mc or not mp or max(mc, mp) < self.RATIO * min(mc, mp):
            return
        exp = parse(xc.sym)[3]
        if mc < mp:          # the call decayed: sell a call nearer, at the put's premium, never below the put strike
            cs = [(ch.mid(sy), k, sy) for k, sy in ch.contracts(exp, "C") if kp <= k <= kc and ch.mid(sy) is not None]
            cheap_i, cheap_sym, want = ic, xc.sym, mp
        else:
            cs = [(ch.mid(sy), k, sy) for k, sy in ch.contracts(exp, "P") if kp <= k <= kc and ch.mid(sy) is not None]
            cheap_i, cheap_sym, want = ip, xp.sym, mc
        if not cs:
            return
        new = min(cs, key=lambda z: (abs(z[0] - want), z[1]))[2]
        if new == cheap_sym:
            return
        ctx.close("3x roll", [cheap_i])
        ctx.add([(new, -1, 1)], "3x roll")


# ── gold (XAUT options) ──────────────────────────────────────────────────────────────

class G01(Combo):
    """CmFEx-gT5us: Friday about 12:30 IST, two call calendars: sell today's ATM call and buy tomorrow's same strike,
    and the same two strikes ($20) higher; no stop; the sold calls expire 21:30 IST and the bought ones are sold
    then."""
    und = "XAUT"
    SETUP = "Friday XAUT call calendars"
    ENTRY, DAYS = 1230, {4}

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch = ctx.ch
        exp2 = expiry_on(ch, ctx.ist.date() + timedelta(days=1))
        k = ch.atm_strike(exp)
        if exp2 is None or k is None:
            return None
        s1 = ch.sym(exp, "C", k)
        s2 = beyond(ch, exp, "C", s1, k + 20.0) if s1 else None
        if s1 is None or s2 is None:
            return None
        k2 = parse(s2)[2]
        return [(s1, -1, 1), (ch.sym(exp2, "C", k), 1, 1), (s2, -1, 1), (ch.sym(exp2, "C", k2), 1, 1)]

    def manage(self, ctx, p):
        if not any(x.open and x.side < 0 for x in p.legs):
            ctx.close("sold calls expired")


class _MaRegime(Combo):
    """D-stOH-qIGQ: 9 / 30 / 100-period moving averages of hourly gold closes. While they are in this book's order,
    hold a credit spread on the furthest listed XAUT expiry (open again after each settlement); when the order breaks
    on an hourly close, buy it back."""
    und = "XAUT"
    SEED = {"symbol": ".DEXAUTUSD", "resolution": "1h", "bars": 130}
    MAS = (9, 30, 100)
    KEEP = 130

    def _hourly(self, ctx) -> bool:
        """Record the hourly closes (the last spot before each hour turns); True when one was added."""
        s = ctx.s
        hour = ctx.t // 3600 * 3600
        cur = s.get("h_cur")
        if cur is None:
            s["h_cur"] = hour
            return bool(s.get("h"))              # the seeded closes give the order at once
        if hour <= cur:
            return False
        close = ctx.prev.spot if ctx.prev is not None and ctx.prev.spot is not None and ctx.prev.t < hour else None
        h = s.setdefault("h", [])
        if close is not None:
            h.append([cur, close])
            del h[:-self.KEEP]
        s["h_cur"] = hour
        return close is not None

    def regime(self, ctx) -> bool | None:
        h = ctx.s.get("h") or []
        if len(h) < self.MAS[-1]:
            return None
        cl = [x[1] for x in h]
        a, b, c = (sum(cl[-n:]) / n for n in self.MAS)
        return self.order(a, b, c)

    def order(self, a, b, c) -> bool:  # pragma: no cover
        raise NotImplementedError

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[-1] if e else None

    def can_enter(self, ctx):
        return ctx.s.get("ok") is True

    def on_snap(self, ctx):
        if self._hourly(ctx):
            r = self.regime(ctx)
            ctx.s["ok"] = r
            if r is None:
                ctx.eng.note("moving averages warming up")
        p = ctx.pos
        if p is not None and ctx.s.get("ok") is not True:
            pend_idx, _ = ctx.pending()
            if not pend_idx:
                ctx.close("moving-average order changed")
            return
        super().on_snap(ctx)


class G02(_MaRegime):
    """D-stOH-qIGQ#0: 9 < 30 < 100 -> bear call spread: sell the call about 1.04% above gold (his 97,000 with futures
    at 96,000), buy the call about 1.04% higher again (his 98,000)."""
    SETUP = "MA bear call spread"

    def order(self, a, b, c):
        return a < b < c

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc = nearest(ch, exp, "C", s * (1 + 1000 / 96000))
        if sc is None or parse(sc)[2] <= s:
            return None
        return [(sc, -1, 1), (beyond(ch, exp, "C", sc, parse(sc)[2] + s * 1000 / 96000), 1, 1)]


class G03(_MaRegime):
    """D-stOH-qIGQ#1: 9 > 30 > 100 -> bull put spread: sell the put about 1.5% below gold, buy the put 2.1% (his
    2,000 on 95,000) below the sold one."""
    SETUP = "MA bull put spread"

    def order(self, a, b, c):
        return a > b > c

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sp = nearest(ch, exp, "P", s * (1 - 0.015))
        if sp is None or parse(sp)[2] >= s:
            return None
        k = parse(sp)[2]
        return [(sp, -1, 1), (beyond(ch, exp, "P", sp, k * (1 - 2000 / 95000)), 1, 1)]


class G04(LegShort):
    """Dspm_PPo3vI: 16:30 IST sell the OTM1 call and put, each leg out at a 75% target or a 30% stop, one re-cost
    re-entry per leg after a stop, everything out at 23:00 IST. A: Monday to Friday (MCX days); the XAUT expiry of
    the next day (the first one still open at 23:00)."""
    und = "XAUT"
    SETUP = "16:30 OTM1 strangle"
    ENTRY, DAYS, EXIT, STOP, TARGET, RE_N, RE_MODE = 1630, {0, 1, 2, 3, 4}, (0, 2300), 0.30, 0.75, 1, "cost"

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_steps(exp, typ, 1)


# ── list 2: the owner's 50 more channels (10-11 Dec 2026) ─────────────────────────────
#
# Shared assumptions of list 2, beyond the ones above (each record also lists its own):
# - A: a spoken window ("4 to 5 hours before the expiry", "6 to 8 hours before") is taken at its first moment;
# - A: "N points out of the money" is measured from the spot index; a far leg is placed only when the chain lists a
#   strike within a quarter of that distance of it (else no trade: never a nearer strike standing in);
# - A: "30 days to expiry" (or 17, 60) is the listed expiry nearest that many days (Delta lists dailies, a few Friday
#   weeklies and the monthlies), among those that leave room for the video's exit;
# - A: US and Indian index speakers' rules (SPX, IWM, NIFTY, SENSEX) keep their deltas, days to expiry and shares of
#   the credit; a distance in index points becomes the same share of BTC; their clock keeps the same time before the
#   expiry (SPX's 4 p.m. ET and NIFTY's / SENSEX's 15:30 IST become Delta's 17:30 IST);
# - A: a structure whose loss has no limit and no stop of its own is sized at its worst loss if the underlying settled
#   anywhere within MOVE of the entry price (BTC 20% when the first expiry is within 8 days, 40% beyond; XAUT 5% and
#   10%), never below the desk's usual risk: the desk's 1% at risk needs a loss to size by.

def payoff(legs: list, s: float) -> float:
    """Points per unit if every leg settled at its intrinsic value with the underlying at s, after the prices paid."""
    return sum(x.side * x.ratio * (intrinsic(x.sym, s) - x.entry_px) for x in legs if x.entry_px is not None)


def max_profit(legs: list) -> float:
    """The best result at expiry, points per unit, of legs on one expiry: the payoff is straight between strikes, so
    its highest point is at a strike or an end."""
    ks = sorted({parse(x.sym)[2] for x in legs})
    return max(payoff(legs, v) for v in [0.0] + ks + [ks[-1] * 3])


def stress_loss(legs: list, spot: float, move: float) -> float:
    """The worst loss, points per unit, with the underlying settling anywhere within +-move (a fraction) of spot, every
    leg at its intrinsic value (a later expiry's time value left out)."""
    lo, hi = spot * (1 - move), spot * (1 + move)
    grid = [lo, hi] + [k for k in {parse(x.sym)[2] for x in legs} if lo < k < hi]
    return max(0.0, -min(payoff(legs, v) for v in grid))


def level(credit: float, pnl: float) -> float:
    """The position's price, as the page shows stops and targets, when it has made pnl points per unit: what a credit
    structure costs to buy back, or what a debit structure is worth."""
    return credit - pnl if credit >= 0 else -credit + pnl


def expiries_by_days(ch: Chain, days: float, min_days: float = 0.0) -> list[int]:
    """Listed expiries more than min_days ahead, the nearest to `days` first (the sooner on a tie)."""
    return sorted(ch.expiries(int(min_days * 86400)), key=lambda e: (abs((e - ch.t) / 86400 - days), e))


def near_level(ch: Chain, exp: int, typ: str, level: float, tol: float) -> str | None:
    """The quoted strike nearest a price level when one lies within tol of it; None when the chain stops short."""
    sym = nearest(ch, exp, typ, level)
    return sym if sym is not None and abs(parse(sym)[2] - level) <= tol else None


def out_by(ch: Chain, exp: int, typ: str, spot: float, dist: float) -> str | None:
    """'dist points out of the money': the strike nearest spot +- dist (calls above, puts below), within dist / 4."""
    return near_level(ch, exp, typ, spot + dist if typ == "C" else spot - dist, dist / 4)


def hourly_close(ctx: Ctx, keep: int) -> bool:
    """Record the hourly closes of the spot index in ctx.s['h'] ([hour start, last spot before the hour ended], after
    any seeded ones); True only when a close was added on this snapshot."""
    s = ctx.s
    hour = ctx.t // 3600 * 3600
    cur = s.get("h_cur")
    if cur is None:
        s["h_cur"] = hour
        return False
    if hour <= cur:
        return False
    close = ctx.prev.spot if ctx.prev is not None and ctx.prev.spot is not None and ctx.prev.t < hour else None
    h = s.setdefault("h", [])
    if close is not None:
        h.append([cur, close])
        del h[:-keep]
    s["h_cur"] = hour
    return close is not None


def bs_call(s: float, k: float, tau: float, iv: float | None) -> float:
    """Black-Scholes value of a call with no rates (Delta's options settle on the spot index); tau in years."""
    if tau <= 0 or not iv or iv <= 0 or s <= 0:
        return max(s - k, 0.0)
    v = iv * math.sqrt(tau)
    d1 = (math.log(s / k) + 0.5 * v * v) / v
    n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))  # noqa: E731
    return s * n(d1) - k * n(d1 - v)


def calendar_breakevens(k: float, left_s: float, iv: float | None, debit: float) -> tuple[float, float] | None:
    """Where a same-strike call calendar breaks even when its sold call settles (where a platform's 'expiration line'
    crosses zero): the bought call, left_s seconds still to run at implied volatility iv, less the sold call's
    intrinsic value, equals the debit paid. None when that line is below zero everywhere."""
    tau = left_s / (365 * 86400)
    f = lambda s: bs_call(s, k, tau, iv) - max(s - k, 0.0) - debit  # noqa: E731
    lo_end, hi_end = k * 0.05, k * 4.0
    if not iv or f(k) <= 0 or f(lo_end) > 0 or f(hi_end) > 0:
        return None

    def root(a: float, b: float) -> float:      # f changes sign once between a and b
        neg_a = f(a) <= 0
        for _ in range(80):
            m = (a + b) / 2
            if (f(m) <= 0) == neg_a:
                a = m
            else:
                b = m
        return (a + b) / 2

    return root(lo_end, k), root(k, hi_end)


class Sized:
    """List 2's sizing (a mixin, first in the bases): see the shared assumptions above."""
    MOVE = {"BTC": (0.20, 0.40), "XAUT": (0.05, 0.10)}

    def risk(self, p, ch):
        base = Strategy.risk(self, p, ch)
        if max_loss(p.legs, ch.spot) is not None:
            return base
        exp0 = min(parse(x.sym)[3] for x in p.legs)
        near, far = self.MOVE[self.und]
        m = near if exp0 - ch.t <= 8 * 86400 else far
        return max(base, stress_loss(p.legs, ch.spot, m) * CV[self.und])


class MarginStop:
    """A stop (and a target) as a share of the margin the position blocks at entry (a mixin, first in the bases)."""
    STOP_M: float | None = None
    TARGET_M: float | None = None

    def on_open(self, p, ch):
        m = margin_of(p, ch) / CV[self.und]
        c = credit_of(p.legs)
        p.info["margin_pts"] = round(m, 4)
        p.stop = level(c, -self.STOP_M * m) if self.STOP_M is not None else None
        p.target = level(c, self.TARGET_M * m) if self.TARGET_M is not None else None

    def risk(self, p, ch):
        return self.STOP_M * margin_of(p, ch)

    def exit_why(self, ctx, p):
        pnl, m = ctx.pnl_points(), p.info.get("margin_pts") or 0.0
        if pnl is None or m <= 0:
            return None
        if self.TARGET_M is not None and pnl >= self.TARGET_M * m:
            return "target"
        if pnl <= -self.STOP_M * m:
            return "stop"
        return None


class ProfitShare:
    """Out when the position has made TP of its best possible result at expiry (a mixin, first in the bases)."""
    TP = 0.70

    def on_open(self, p, ch):
        mp = max_profit(p.legs)
        p.info["max_profit"] = round(mp, 4)
        p.target = level(credit_of(p.legs), self.TP * mp)

    def exit_why(self, ctx, p):
        pnl, mp = ctx.pnl_points(), p.info.get("max_profit") or 0.0
        if pnl is not None and mp > 0 and pnl >= self.TP * mp:
            return "target"
        return None


class Rotating(Combo):
    """A new position every day, week or month (PERIOD) while earlier ones run: slot n of N opens in the periods whose
    number is n modulo N, so N slots (the record's `slots`) carry up to N overlapping positions; a slot still holding
    its last one skips its turn."""
    N, PERIOD = 1, "week"

    def period_no(self, ctx) -> int:
        d = ctx.ist.date()
        if self.PERIOD == "day":
            return d.toordinal()
        if self.PERIOD == "month":
            return d.year * 12 + d.month
        return d.toordinal() // 7

    def can_enter(self, ctx):
        if self.slot is not None and self.period_no(ctx) % self.N != self.slot:
            return False
        return super().can_enter(ctx)


# Bitcoin: Crypto Options Academy (row 2)

class B20(MarginStop, Sized, Combo):
    """Z6xJx177cUM: on the expiry nearest 30 days sell 3 ATM calls and puts and 4 calls and puts 8,000 points out;
    on the expiry nearest 60 days (a later one) buy 3 calls and puts 5,000 points out; out 3 days before the sold
    expiry, or when the loss reaches 30% of the margin; the next one when flat."""
    SETUP = "30-day straddle + 8000 strangle, 60-day hedge"
    STOP_M, LEFT_D = 0.30, 3

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, 30, self.LEFT_D + 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        later = [e for e in ch.expiries(0) if e > exp]
        k = ch.atm_strike(exp)
        if not later or k is None:
            return None
        e2 = min(later, key=lambda e: (abs((e - ch.t) / 86400 - 60), e))
        out = [(ch.sym(exp, "C", k), -1, 3), (ch.sym(exp, "P", k), -1, 3),
               (out_by(ch, exp, "C", s, 8000), -1, 4), (out_by(ch, exp, "P", s, 8000), -1, 4),
               (out_by(ch, e2, "C", s, 5000), 1, 3), (out_by(ch, e2, "P", s, 5000), 1, 3)]
        return None if any(x[0] is None for x in out) else out

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400


class B21(Sized, Combo):
    """4M5ew2MtC0g: 12:30 IST (5 hours before the 17:30 expiry) sell 3 of today's calls and puts 1,000 points out and
    buy 4 of tomorrow's ATM calls and puts; everything out 16:30 IST (an hour before the expiry); no stop."""
    SETUP = "12:30 0DTE 1000 strangle x3, next-day straddle x4"
    ENTRY = 1230

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        e2 = expiry_on(ch, ctx.ist.date() + timedelta(days=1))
        k = ch.atm_strike(e2) if e2 else None
        if k is None:
            return None
        return [(out_by(ch, exp, "C", s, 1000), -1, 3), (out_by(ch, exp, "P", s, 1000), -1, 3),
                (ch.sym(e2, "C", k), 1, 4), (ch.sym(e2, "P", k), 1, 4)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date(), 1630), exp)


class B22(Sized, Combo):
    """x9tikG-s3ws: 17:31 IST (24 hours before the next daily expiry) sell 10 calls 3,000 points out on that expiry and
    buy 1 put 500 points out on the daily after it; everything out 09:30 IST on the expiry day (8 hours before it)."""
    SETUP = "17:31 10x 3000 calls, next-day put hedge"
    ENTRY = 1731

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        e2 = expiry_on(ch, ctx.ist.date() + timedelta(days=2))
        if e2 is None:
            return None
        return [(out_by(ch, exp, "C", s, 3000), -1, 10), (out_by(ch, e2, "P", s, 500), 1, 1)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date() + timedelta(days=1), 930), exp)


class B23(ProfitShare, Sized, Combo):
    """MS6PZLUrARU: 17:31 IST on the next daily expiry buy 1 call 2,000 points out, sell 2 at 3,000, buy 3 at 4,000,
    sell 8 at 5,000; out at 70% of the best possible result, else 13:30 IST on the expiry day (4 hours before it)."""
    SETUP = "17:31 call ladder 1/2/3/8"
    ENTRY, TP = 1731, 0.70

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        return [(out_by(ch, exp, "C", s, 2000), 1, 1), (out_by(ch, exp, "C", s, 3000), -1, 2),
                (out_by(ch, exp, "C", s, 4000), 1, 3), (out_by(ch, exp, "C", s, 5000), -1, 8)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date() + timedelta(days=1), 1330), exp)


class B24(ProfitShare, Sized, Combo):
    """1qQ6y3fx5-A: on the expiry nearest 30 days an iron fly (sell the ATM call and put, buy the call and put 5,000
    points out) and 15 calls and puts sold 20,000 points out; out at 70% of the best possible result, else when 10
    days are left; the next one when flat."""
    SETUP = "30-day iron fly + 15x 20000 strangle"
    TP, LEFT_D = 0.70, 10

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, 30, self.LEFT_D + 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        k = ch.atm_strike(exp)
        if k is None:
            return None
        out = [(ch.sym(exp, "C", k), -1, 1), (ch.sym(exp, "P", k), -1, 1),
               (out_by(ch, exp, "C", s, 5000), 1, 1), (out_by(ch, exp, "P", s, 5000), 1, 1),
               (out_by(ch, exp, "C", s, 20000), -1, 15), (out_by(ch, exp, "P", s, 20000), -1, 15)]
        return None if any(x[0] is None for x in out) else out

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400


class B25(Combo):
    """xrm4mBsFVVY: every day 12:30 IST (5 hours before the 17:30 expiry) buy today's call and put 1,000 points out;
    no stop, no adjustment; held to the settlement."""
    SETUP = "12:30 0DTE long 1000 strangle"
    ENTRY = 1230

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        return [(out_by(ch, exp, "C", s, 1000), 1, 1), (out_by(ch, exp, "P", s, 1000), 1, 1)]


class B26(MarginStop, Combo):
    """mR90VgA3XzQ: 19:00 IST on the next day's expiry sell 1 ATM call and put, buy 2 calls and puts 600 points out,
    sell 2 calls and puts 2,000 points out; out at a 2% profit or a 2% loss of the margin, else held to the 17:30 IST
    settlement (one day)."""
    SETUP = "19:00 1x2 iron fly + 2000 strangle"
    ENTRY, STOP_M, TARGET_M = 1900, 0.02, 0.02

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        k = ch.atm_strike(exp)
        if k is None:
            return None
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        if sc is None or sp is None:
            return None
        return [(sc, -1, 1), (sp, -1, 1), (beyond(ch, exp, "C", sc, s + 600), 1, 2), (beyond(ch, exp, "P", sp, s - 600), 1, 2),
                (out_by(ch, exp, "C", s, 2000), -1, 2), (out_by(ch, exp, "P", s, 2000), -1, 2)]


class B27(MarginStop, Combo):
    """Mj91usG187M: buy the ATM call and put of the first expiry at least 30 days out, sell the call and put 4,000
    points out on the expiry nearest 17 days (an earlier one); out after 17 days or when the sold legs settle, or at a
    loss of 3% of the margin; the next one when flat."""
    SETUP = "calendar: 30-day straddle vs 17-day 4000 strangle"
    STOP_M, HOLD_D = 0.03, 17

    def expiry(self, ctx):                       # the sold legs' expiry
        for e in expiries_by_days(ctx.ch, self.HOLD_D, 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        far = [e for e in ch.expiries(30 * 86400) if e > exp]
        k = ch.atm_strike(far[0]) if far else None
        if k is None:
            return None
        out = [(ch.sym(far[0], "C", k), 1, 1), (ch.sym(far[0], "P", k), 1, 1),
               (out_by(ch, exp, "C", s, 4000), -1, 1), (out_by(ch, exp, "P", s, 4000), -1, 1)]
        return None if any(x[0] is None for x in out) else out

    def end_time(self, ctx, exp):
        return min(ctx.t + self.HOLD_D * 86400, exp)


# Bitcoin: CoinSwitch (row 3)

class B28(Base):
    """QSsmiA5oLLg: Bollinger bands of 20 hourly closes and 1 standard deviation on BTC. An hourly close above the
    upper band (after one inside): sell the put at the strike nearest the lower band; below the lower band: sell the
    call nearest the upper band; on the first daily expiry at least 3 hours away; bought back when its price doubles,
    else held to the settlement; one position at a time."""
    SETUP = "hourly Bollinger(20,1) breakout, short option"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1h", "bars": 30}
    N, K, STOP, MIN_LEFT_S, KEEP = 20, 1.0, 1.0, 3 * 3600, 30

    def bands(self, cl: list) -> tuple[float, float]:
        w = cl[-self.N:]
        m = sum(w) / self.N
        sd = math.sqrt(sum((x - m) ** 2 for x in w) / self.N)       # A: the population deviation (TradingView's)
        return m - self.K * sd, m + self.K * sd

    def side(self, cl: list) -> str:
        lo, up = self.bands(cl)
        return "up" if cl[-1] > up else "down" if cl[-1] < lo else "in"

    def risk(self, p, ch):
        return self.STOP * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        p.stop = credit_of(p.legs) * (1 + self.STOP)

    def on_snap(self, ctx):
        if hourly_close(ctx, self.KEEP):
            cl = [x[1] for x in ctx.s.get("h") or []]
            if len(cl) <= self.N:
                ctx.eng.note("bands warming up")
            elif ctx.pos is None and not ctx.busy:
                now, before = self.side(cl), self.side(cl[:-1])
                if before == "in" and now != "in":
                    self.enter(ctx, now, *self.bands(cl))
        p = ctx.pos
        if p is None:
            return
        pend_idx, _ = ctx.pending()
        if pend_idx:
            return
        x = p.legs[0]
        m = ctx.mid(x.sym)
        if x.open and m is not None and m >= x.entry_px * (1 + self.STOP):
            ctx.close("stop")

    def enter(self, ctx, side, lo, up):
        ch = ctx.ch
        exp = first_expiry(ch, self.MIN_LEFT_S)
        if exp is None:
            ctx.eng.note("no expiry listed")
            return
        if side == "up":                         # broke out upwards: sell the put at the lower band
            sym = nearest(ch, exp, "P", lo)
            ok = sym is not None and parse(sym)[2] < ch.spot
        else:
            sym = nearest(ch, exp, "C", up)
            ok = sym is not None and parse(sym)[2] > ch.spot
        if not ok:
            ctx.eng.note("no out-of-the-money strike at the band")
            return
        ctx.open([(sym, -1, 1)], self.SETUP, {"band": round(lo if side == "up" else up, 2), "breakout": side})


# Bitcoin: Crypto Mastery with RK Gupta (row 8)

class B29(Combo):
    """AMKCCfCL174 (1OunpSlHGqQ teaches the same): every Thursday sell Saturday's ATM call and buy Sunday's call at
    the same strike; out when the sold call settles (Saturday 17:30 IST), the bought one sold then; no stop."""
    SETUP = "Thursday weekend call calendar"
    ENTRY, DAYS = 1800, {3}

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=2))

    def legs(self, ctx, exp):
        ch = ctx.ch
        e2 = expiry_on(ch, ctx.ist.date() + timedelta(days=3))
        if e2 is None or ch.spot is None:
            return None
        both = {k for k, _ in ch.contracts(exp, "C")} & {k for k, _ in ch.contracts(e2, "C")}
        if not both:
            return None
        k = min(both, key=lambda x: (abs(x - ch.spot), x))      # A: the strike nearest BTC listed on both days
        return [(ch.sym(exp, "C", k), -1, 1), (ch.sym(e2, "C", k), 1, 1)]

    def manage(self, ctx, p):
        if not any(x.open and x.side < 0 for x in p.legs):
            ctx.close("sold call settled")


# Bitcoin, taught on US options: Option Alpha (row 21)

class B30(Rotating):
    """YH7s8EwmB7c#0 (taught on IWM): every week (A: Monday 18:00 IST) on the expiry nearest 30 days sell the put
    nearest 30 delta and buy the put nearest 10 delta; out at 50% of the credit kept, else 2 days before the expiry;
    no stop; a new one each week while the earlier ones run."""
    SETUP = "weekly 30-day 30/10-delta put spread"
    ENTRY, DAYS, N, LEFT_D = 1800, {0}, 7, 2

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, 30, self.LEFT_D + 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch = ctx.ch
        sp, lp = ch.pick_delta(exp, "P", 0.30), ch.pick_delta(exp, "P", 0.10)
        if sp is None or lp is None or parse(lp)[2] >= parse(sp)[2]:
            return None
        return [(sp, -1, 1), (lp, 1, 1)]

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400

    def on_open(self, p, ch):
        p.target = 0.5 * credit_of(p.legs)

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, 0.5, None)


class B31(Combo):
    """nTzLgWtbneU (taught on SPX): every day 6 hours before the expiry (his 10:00 a.m. on a 4 p.m. expiry: 11:30 IST)
    an iron fly on today's expiry centred on the strike nearest yesterday's close (BTC at the 17:30 IST settlement),
    wings 0.2% of BTC out (his $10 on SPX near 5,000); only when the four legs' bid-ask spreads add up to at most 20%
    of the wing width (his $2 on $10); no stop; held to the settlement."""
    SETUP = "11:30 0DTE iron fly at yesterday's close"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1h", "bars": 30}
    ENTRY, WING, SPREAD, KEEP = 1130, 0.002, 0.20, 30

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def prev_close(self, ctx) -> float | None:
        """BTC at the last 12:00 UTC (17:30 IST) settlement: the close of the hour that ended then."""
        st = (ctx.t - 12 * 3600) // 86400 * 86400 + 12 * 3600
        for hr, c in reversed(ctx.s.get("h") or []):
            if hr == st - 3600:
                return c
        return None

    def legs(self, ctx, exp):
        ch = ctx.ch
        pc = self.prev_close(ctx)
        if pc is None:
            ctx.eng.note("no close at the last settlement")
            return None
        calls = {k for k, _ in ch.contracts(exp, "C")}
        both = sorted(k for k, _ in ch.contracts(exp, "P") if k in calls)
        if not both:
            return None
        k = min(both, key=lambda x: (abs(x - pc), x))
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        w = max(self.WING * ch.spot, 1.0)
        lc, lp = beyond(ch, exp, "C", sc, k + w), beyond(ch, exp, "P", sp, k - w)
        if lc is None or lp is None:
            return None
        legs = [(sc, -1, 1), (sp, -1, 1), (lc, 1, 1), (lp, 1, 1)]
        width = min(parse(lc)[2] - k, k - parse(lp)[2])
        spread = sum(ch.ask(x[0]) - ch.bid(x[0]) for x in legs)
        if spread > self.SPREAD * width:
            ctx.eng.note("spread too wide")
            return None
        return legs

    def can_enter(self, ctx):
        m = ctx.ist.hour * 60 + ctx.ist.minute
        e = (self.ENTRY // 100) * 60 + self.ENTRY % 100
        return e <= m < e + 15 and ctx.s.get("day") != ctx.ist.date().isoformat()   # his bot retries for 15 minutes

    def end_time(self, ctx, exp):
        ctx.s["day"] = ctx.ist.date().isoformat()   # opened: one a day
        return None

    def on_snap(self, ctx):
        hourly_close(ctx, self.KEEP)
        super().on_snap(ctx)


class B32(Rotating):
    """gHGcgUuJpaU (taught on IWM): every week (A: Monday 18:00 IST) on the expiry nearest 10 days, when that expiry's
    ATM implied volatility is above 20%, sell the call and put nearest 15 delta and buy the ones nearest 5 delta; out
    at 30% of the credit kept, else a day before the expiry; no stop; a new one each week while the last one runs."""
    SETUP = "weekly 10-day 15/5-delta iron condor"
    ENTRY, DAYS, N, LEFT_D, IV_MIN = 1800, {0}, 2, 1, 0.20

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, 10, self.LEFT_D + 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch = ctx.ch
        atm = ch.pick_atm(exp, "C")
        iv = ch.iv(atm) if atm else None
        if iv is None or iv <= self.IV_MIN:
            ctx.eng.note("implied volatility not above 20%")
            return None
        sc, sp = ch.pick_delta(exp, "C", 0.15), ch.pick_delta(exp, "P", 0.15)
        lc, lp = ch.pick_delta(exp, "C", 0.05), ch.pick_delta(exp, "P", 0.05)
        if None in (sc, sp, lc, lp) or parse(lc)[2] <= parse(sc)[2] or parse(lp)[2] >= parse(sp)[2]:
            return None
        return [(sc, -1, 1), (sp, -1, 1), (lc, 1, 1), (lp, 1, 1)]

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400

    def on_open(self, p, ch):
        p.target = 0.7 * credit_of(p.legs)

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, 0.7, None)


# Bitcoin, taught on US options: Option Omega (row 28)

class B33(Rotating):
    """LJczl_nbIlI (taught on SPX): every day at 11:15 IST (his 9:45, 6 h 15 min before the expiry hour) on the expiry
    nearest 45 days buy the call nearest 60 delta and sell the call nearest 55 delta; out at a 10% profit or a 30% loss
    of the debit; else held to expiry; up to 7 at once (a day whose slot is busy is skipped)."""
    SETUP = "daily 45-day 60/55-delta call spread"
    ENTRY, N, PERIOD, TP, SL = 1115, 7, "day", 0.10, 0.30

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, 45, 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch = ctx.ch
        lc = ch.pick_delta(exp, "C", 0.60)
        if lc is None:
            return None
        k = parse(lc)[2]                         # A: the sold call is the one nearest 55 delta above the bought one
        cs = [(abs(abs(ch.delta(sy)) - 0.55), kk, sy) for kk, sy in ch.contracts(exp, "C") if kk > k and ch.delta(sy) is not None]
        return [(lc, 1, 1), (min(cs)[2], -1, 1)] if cs else None

    def risk(self, p, ch):
        return self.SL * max(-credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        d = -credit_of(p.legs)
        p.target, p.stop = d * (1 + self.TP), d * (1 - self.SL)

    def exit_why(self, ctx, p):
        pnl, d = ctx.pnl_points(), -p.entry_credit
        if pnl is None or d <= 0:
            return None
        if pnl >= self.TP * d:
            return "target"
        if pnl <= -self.SL * d:
            return "stop"
        return None


# Bitcoin, taught on US options: projectoption (row 31)

class B34(Rotating):
    """6C35sMW6lsU (taught on SPY): on the 1st of each month (18:00 IST) sell the call and put nearest 16 delta of next
    month's monthly expiry; bought back when the pair costs twice the credit (a loss equal to it), else held to expiry;
    the next month's opens while it runs."""
    SETUP = "monthly 16-delta strangle, 100% stop"
    ENTRY, N, PERIOD = 1800, 2, "month"

    def can_enter(self, ctx):
        # a minute with no quotes does not use up the day (the next entry is a month away)
        return ctx.ist.day == 1 and bool(ctx.ch.expiries(60)) and super().can_enter(ctx)

    def expiry(self, ctx):
        return monthly_of(ctx.ch, *next_month(ctx.ist.date()))

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = ch.pick_delta(exp, "C", 0.16), ch.pick_delta(exp, "P", 0.16)
        if sc is None or sp is None or parse(sc)[2] <= ch.spot or parse(sp)[2] >= ch.spot:
            return None
        return [(sc, -1, 1), (sp, -1, 1)]

    def risk(self, p, ch):
        return 1.0 * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        p.stop = 2.0 * credit_of(p.legs)

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, None, 2.0)


# Bitcoin, taught on NIFTY and SENSEX: In The Money by Zerodha (row 42)

class B35(LegShort):
    """g_vbR6oHz3s (taught on NIFTY): every day at 11:20 IST (his 9:20 a.m., 6 h 10 min before the 15:30 expiry) sell
    today's ATM call and put; each leg bought back when its price is 20% above its sale; whatever is open bought back
    at 17:20 IST (his 3:20 p.m.); no re-entry."""
    SETUP = "11:20 0DTE ATM straddle, 20% leg stops"
    ENTRY, EXIT, STOP, RE_N = 1120, (0, 1720), 0.20, 0

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_atm(exp, typ)


class B36(Combo):
    """z9nviVN6pa8#0 (taught on NIFTY): 45 days before each monthly expiry, at 17:15 IST (his 3:15 p.m., 15 minutes
    before the expiry hour), sell the monthly's ATM call and put; checked at every hourly close: out when the pair costs
    50% of the credit (target) or 200% of it (stop); else 21 days before the expiry, at 17:15 IST."""
    SETUP = "45-day monthly ATM straddle, 50% / 200%, out at 21 days"
    ENTRY, DTE, LEFT_D, KEEP, STOP_X = 1715, 45, 21, 0.50, 2.0

    def _monthly(self, ctx):
        d = ctx.ist.date() + timedelta(days=self.DTE)
        e = monthly_of(ctx.ch, d.year, d.month)
        return e if e is not None and ist_day(e) == d else None

    def can_enter(self, ctx):
        # a minute with no quotes does not use up the day (the next entry is a month away)
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx) and self._monthly(ctx) is not None

    def expiry(self, ctx):
        return self._monthly(ctx)

    def legs(self, ctx, exp):
        ch = ctx.ch
        k = ch.atm_strike(exp)
        return None if k is None else [(ch.sym(exp, "C", k), -1, 1), (ch.sym(exp, "P", k), -1, 1)]

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400 - 900

    def risk(self, p, ch):
        return (self.STOP_X - 1.0) * max(credit_of(p.legs), 0.0) * CV[self.und]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = self.KEEP * c, self.STOP_X * c

    def exit_why(self, ctx, p):
        if ctx.prev is not None and ctx.prev.t // 3600 == ctx.t // 3600:
            return None                          # his checks: at the hourly closes only
        return _credit_checks(ctx, p, self.KEEP, self.STOP_X)


class B37(B36):
    """z9nviVN6pa8#1 (taught on NIFTY): B36's rules on the monthly's call and put nearest 30 delta."""
    SETUP = "45-day monthly 30-delta strangle, 50% / 200%, out at 21 days"

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = ch.pick_delta(exp, "C", 0.30), ch.pick_delta(exp, "P", 0.30)
        if sc is None or sp is None or parse(sc)[2] <= ch.spot or parse(sp)[2] >= ch.spot:
            return None
        return [(sc, -1, 1), (sp, -1, 1)]


class B38(LegShort):
    """bhDftVkZGaY#0 (taught on SENSEX same-day options): six separate trades a day, at 11:20, 12:20, 13:20, 14:20,
    15:20 and 16:20 IST (his 9:20 a.m. to 2:20 p.m., the same time before the 15:30 expiry), each selling today's ATM
    call and put; each leg bought back when its price is 50% above its sale; whatever is open bought back at 17:20 IST.
    Slot n is the n-th entry time."""
    SETUP = "six hourly 0DTE ATM straddles, 50% leg stops"
    TIMES = (1120, 1220, 1320, 1420, 1520, 1620)
    EXIT, STOP, RE_N = (0, 1720), 0.50, 0

    def __init__(self, slot=None):
        super().__init__(slot)
        self.ENTRY = self.TIMES[slot or 0]

    def pick(self, ctx, exp, typ):
        return ctx.ch.pick_atm(exp, typ)


class B39(B38):
    """bhDftVkZGaY#1: B38's six trades a day on today's call and put nearest 20 delta."""
    SETUP = "six hourly 0DTE 20-delta strangles, 50% leg stops"

    def pick(self, ctx, exp, typ):
        ch = ctx.ch
        sym = ch.pick_delta(exp, typ, 0.20)
        if sym is None or ch.spot is None:
            return None
        k = parse(sym)[2]
        return sym if (k > ch.spot if typ == "C" else k < ch.spot) else None


# Bitcoin, taught on SPX: Sheridan Risk Management (row 44)

class _Calendar(Combo):
    """Dan Sheridan's short-term calendars (taught on SPX): on DAYS at 18:00 IST sell the call at the strike nearest BTC
    (quoted on both expiries) on the expiry nearest SHORT_D days and buy the same strike's call on the later expiry
    nearest LONG_D days; out HOLD_D days after the entry at 17:30 IST (his close), at TP of the debit when given, and
    when BTC leaves the expiration break-evens widened by BE_PAD of BTC, when given; one at a time."""
    ENTRY = 1800
    SHORT_D, LONG_D, HOLD_D = 15, 20, 4
    TP: float | None = None
    BE_PAD: float | None = None                  # None: no break-even stop

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, self.SHORT_D, self.HOLD_D + 1):
            if self.legs(ctx, e):
                return e
        return None

    def legs(self, ctx, exp):
        ch = ctx.ch
        later = [e for e in ch.expiries(0) if e > exp]
        if not later or ch.spot is None:
            return None
        e2 = min(later, key=lambda e: (abs((e - ch.t) / 86400 - self.LONG_D), e))
        both = {k for k, _ in ch.contracts(exp, "C")} & {k for k, _ in ch.contracts(e2, "C")}
        if not both:
            return None
        k = min(both, key=lambda x: (abs(x - ch.spot), x))
        return [(ch.sym(exp, "C", k), -1, 1), (ch.sym(e2, "C", k), 1, 1)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date() + timedelta(days=self.HOLD_D), 1730), exp)

    def on_open(self, p, ch):
        d = -credit_of(p.legs)
        p.target = d * (1 + self.TP) if self.TP is not None else None
        if self.BE_PAD is None or ch.spot is None:
            return
        short = next(x for x in p.legs if x.side < 0)
        long_ = next(x for x in p.legs if x.side > 0)
        k, t1, t2 = parse(short.sym)[2], parse(short.sym)[3], parse(long_.sym)[3]
        be = calendar_breakevens(k, t2 - t1, ch.iv(long_.sym), d)
        if be is not None:
            pad = self.BE_PAD * ch.spot
            p.info["stop_below"], p.info["stop_above"] = round(be[0] - pad, 2), round(be[1] + pad, 2)

    def exit_why(self, ctx, p):
        s, lo, hi = ctx.spot, p.info.get("stop_below"), p.info.get("stop_above")
        if s is not None and lo is not None and (s <= lo or s >= hi):
            return "stop"
        pnl, d = ctx.pnl_points(), -p.entry_credit
        if self.TP is not None and pnl is not None and d > 0 and pnl >= self.TP * d:
            return "target"
        return None


class B40(_Calendar):
    """TswI0avOtNI: every Thursday sell the ATM call of the expiry nearest 15 days and buy the same strike's call on the
    later expiry nearest 20 days (his 5 days past the short); out at a 10% profit on the debit, else Monday (the latest
    he stays in) at 17:30 IST; no stop."""
    SETUP = "Thursday 15-day ATM call calendar, out Monday"
    DAYS, SHORT_D, LONG_D, HOLD_D, TP = {3}, 15, 20, 4, 0.10


class B41(_Calendar):
    """wJ_mebWmf3M: every Thursday sell the ATM call of the expiry nearest 15 days and buy the same strike's call on the
    later expiry nearest 18 days (his 3 days past the short); out at a 10% profit on the debit, or when BTC is 0.17%
    beyond an expiration break-even (his 10 SPX points near 5,740), else Tuesday at 17:30 IST."""
    SETUP = "Thursday 15-day ATM calendar, break-even stop, out Tuesday"
    DAYS, SHORT_D, LONG_D, HOLD_D, TP, BE_PAD = {3}, 15, 18, 5, 0.10, 10 / 5740


class B42(_Calendar):
    """fVzVpICLQ9M: every Wednesday sell the ATM call of the expiry nearest 16 days and buy the same strike's call on the
    later expiry nearest 21 days (his 5 days past the short); out when BTC leaves the expiration break-evens, else
    Friday at 17:30 IST (his end of Friday, about 20% of the trade's life); no target."""
    SETUP = "Wednesday 16-day ATM calendar, break-even stop, out Friday"
    DAYS, SHORT_D, LONG_D, HOLD_D, BE_PAD = {2}, 16, 21, 2, 0.0


# Gold (XAUT): Crypto Options Academy (row 2)

class G05(Sized, Combo):
    """7bMAW89YFKw: 19:30 IST (2 hours before the 21:30 XAUT expiry) buy 5 of today's calls and puts 20 points out;
    on the later listed expiry sell 2 ATM calls and puts and buy 5 calls and puts 20 points out; everything out 21:00
    IST (after 1.5 hours); no stop, no adjustment."""
    und = "XAUT"
    SETUP = "19:30 XAUT 0DTE strangle + next-expiry iron fly"
    ENTRY = 1930

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        later = [e for e in ch.expiries(0) if e > exp]
        if not later:
            return None
        e2 = later[-1]
        k = ch.atm_strike(e2)
        if k is None:
            return None
        sc, sp = ch.sym(e2, "C", k), ch.sym(e2, "P", k)
        if sc is None or sp is None:
            return None
        return [(out_by(ch, exp, "C", s, 20), 1, 5), (out_by(ch, exp, "P", s, 20), 1, 5),
                (sc, -1, 2), (sp, -1, 2), (beyond(ch, e2, "C", sc, s + 20), 1, 5), (beyond(ch, e2, "P", sp, s - 20), 1, 5)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date(), 2100), exp)


# ── the registry ─────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Rec:
    sid: str
    video: str                  # read/<video>.json, '#n' = its n-th strategy
    channel: str
    und: str
    mkt: str
    cls: type
    name: str                   # the rule in one sentence (the page's account name)
    assume: tuple = ()          # the coder's A rules beyond the shared ones
    slots: tuple = (None,)      # parallel engines of one book (overlapping positions)
    start_t: int | None = None
    same: tuple = ()            # other videos that teach this same set-up (read/<video>.json), shown as coded by it


_R = [
    Rec("DXB-01", "7dU4FfLZltY#0", "AlgoTest", "BTC", "BTC_OPT", B01,
        "BTC 0DTE strangle at 09:20 IST: sell today's OTM4 call and put; each leg stopped at 100% (premium doubled); one re-cost re-entry per leg (sold again when its price is back at the entry); out 17:29 IST",
        ("A: the re-entered leg carries the same 100% stop; re-entries until the 17:29 exit",)),
    Rec("DXB-02", "dUuK0ebNP2g#0", "AlgoTest", "BTC", "BTC_OPT", B02,
        "BTC premium-80 momentum buy: at 19:30 IST lock the call and the put of the next day's expiry priced nearest $80; buy either once its price is 140% above the lock; stop 60% under the entry, raised 5% of the entry for each 6% gained; out 17:29 IST next day; Tue, Wed, Thu and Sun only",
        ("A: '80' is $80 (Delta quotes BTC options in dollars)", "A: the stop and the trail are measured from the entry fill",
         "A: a leg may trigger any time until the 17:29 exit; both legs may trigger (one trade)", "A: the weekday is the 19:30 lock's IST date")),
    Rec("DXB-03", "ZNtE_tkycvw#0", "Delta Exchange", "BTC", "BTC_OPT", B03,
        "BTC overnight strangle at 23:00 IST: sell the OTM15 call and put of the next day's expiry; each leg stopped at 100%; up to two re-cost re-entries per leg; out 17:15 IST next day",
        ("A: ATM from the spot index (he names the futures; the desk records the index)", "A: re-entered legs carry the same 100% stop")),
    Rec("DXB-04", "dK3FCfA6PcI#0", "Delta Exchange", "BTC", "BTC_OPT", B04,
        "BTC overnight strangle at 23:30 IST: sell the OTM15 call and put of the next day's expiry; each leg stopped at 50%; up to four re-cost re-entries per leg; out 17:15 IST next day",
        ("A: re-entered legs carry the same 50% stop; the four re-entries are per leg (set in each leg)",)),
    Rec("DXB-05", "nI3xJ1SZuJ0#0", "Delta Exchange", "BTC", "BTC_OPT", B05,
        "BTC 2% strangle at 21:00 IST: sell the call and put nearest 2% from spot on the next day's expiry; out when the pair has lost 70% of its premium or costs twice the credit, else 17:00 IST next day; no weekend trades",
        ("A: entries Monday to Thursday, so no position is open on a Saturday or Sunday (his backtest: 214 trading days)",
         "A: strikes nearest spot x 1.02 and spot x 0.98", "A: no macro-event filter (the desk has no event calendar; his backtest had none)")),
    Rec("DXB-06", "Zv8_s1wmw6g#0", "Delta Exchange", "BTC", "BTC_OPT", B06,
        "BTC monthly strangle: sell next month's monthly call and put priced nearest $1000 each; when either leg's price doubles close both; book at 10% of the credit; open a new one at once after either",
        ("I: run continuously - a new strangle whenever flat", "A: a stop is a leg's price at twice its entry (his examples, per leg)",
         "A: no time exit stated: held to expiry if neither hits")),
    Rec("DXB-07", "Zv8_s1wmw6g#1", "Delta Exchange", "BTC", "BTC_OPT", B07,
        "BTC weekly strangle: sell the call and put priced nearest $200 on the first Friday expiry at least 7 days out; when either leg's price doubles close both; book at 10% of the credit; open a new one at once after either",
        ("I: run continuously - a new strangle whenever flat", "A: 'about a week left' = the first Friday expiry at least 7 days out",
         "A: no time exit stated: held to expiry if neither hits")),
    Rec("DXB-08", "B4XQ313bW-s#0", "Delta Exchange", "BTC", "BTC_OPT", B08,
        "BTC monthly iron condor: on next month's monthly sell the call and put priced nearest $1000, buy wings further out priced nearest 40% of each; book at 10% of the net credit, cut at a 5% loss; wait a day, then the next",
        ("I: next month's monthly (his strangle episode)", "A: profit and loss as shares of the net credit (his $15 of $125)",
         "A: the 5% stop is his example of the optional stop", "A: 'about a day' = 24 hours; held to expiry if neither hits")),
    Rec("DXB-09", "B4XQ313bW-s#1", "Delta Exchange", "BTC", "BTC_OPT", B09,
        "BTC weekly iron condor: on the first Friday expiry at least 7 days out sell the call and put priced nearest $200, buy wings priced nearest 40% of each ($80); book at 10% of the net credit, cut at a 7% loss; wait a day, then the next",
        ("I: the 7% stop is his $2-2.5 on a $33 maximum profit", "A: 'about a day' = 24 hours; held to expiry if neither hits")),
    Rec("DXB-10", "YITmmWvQmUo#0", "Delta Exchange", "BTC", "BTC_OPT", B10,
        "BTC next-day iron fly: at 20:00 IST sell the next day's ATM call and put, buy the call and put 600 points away; out at a 10% profit or loss of the maximum loss, else 08:00 IST",
        ("A: 'evening' = 20:00 IST and 'early morning' = 08:00 IST", "A: the 10% target and stop are on the margin (the maximum loss)",
         "A: wings at the quoted strike nearest ATM +- 600")),
    Rec("DXB-11", "5j9sBjAFumU#0", "Delta Exchange", "BTC", "BTC_OPT", B11,
        "BTC 5:3 double calendar (Hawk spread): Friday 11:00 IST sell 5 of the next Friday's call and put priced nearest $300, buy 3 of the following Friday's call and put priced nearest $300; Monday 11:00 IST, if in profit, buy 5 of the next strike beyond each sold one; everything out 11:00 IST on the first expiry day, and the next one opens",
        ("I: Friday 11:00 IST (her weekend window)", "A: the wings on Monday 11:00 IST when the position shows any profit at mid",
         "A: out 11:00 IST on the week-1 expiry day (she closes before expiry), so a new spread opens each Friday; no stop, no target (none stated)")),
    Rec("DXB-12", "LrBXT5C_YYY#0", "Optionables", "BTC", "BTC_OPT", B12,
        "BTC 0DTE iron condor at 14:00 IST: sell today's call and put nearest 250 points from BTC, buy 1.1 times as many nearest 500 points away; no stop; held to the 17:30 IST settlement",
        ("A: 14:00 IST, the start of his 2:00-2:15 window", "A: 10 sold to 11 bought per unit")),
    Rec("DXB-13", "LrBXT5C_YYY#1", "Optionables", "BTC", "BTC_OPT", B13,
        "BTC 0DTE hedged strangle at 14:00 IST: sell today's call and put nearest 750 points from BTC, buy the ones nearest 1,000 points away; each sold leg stopped when its price doubles; held to the 17:30 IST settlement",
        ("A: a stopped leg's hedge is kept to the settlement", "A: no re-entry (none stated)")),
    Rec("DXB-14", "D9ZubFgO19o#0", "Theta Gainers", "BTC", "BTC_OPT", B14,
        "BTC 0DTE strangle at 09:35 IST: sell today's OTM5 call and put; each leg stopped at 75%; after a stop sell that side again at once at OTM5 (once per side); out 17:25 IST",
        ("I: 09:35 IST, his backtest and closing summary", "A: the re-entry is AlgoTest's RE-ASAP ('esep'): OTM5 picked again, same 75% stop")),
    Rec("DXB-15", "ZkSHMniltv4#0", "Theta Gainers", "BTC", "BTC_OPT", B15,
        "BTC 0DTE strangle at 09:00 IST: sell today's call and put priced nearest $100 each; each leg stopped at 105%; out 17:00 IST",
        ("A: a 105% stop = the leg's price at 2.05 times its entry",)),
    Rec("DXB-16", "Mt0uebHIu7s#0", "Theta Gainers", "BTC", "BTC_OPT", B16,
        "BTC ATM straddle at 18:00 IST: sell the next day's ATM call and put; out when 50% of the credit is earned or the loss equals the credit; else held to expiry",
        ("A: one trade a day (TP / SL end the day's trade)",)),
    Rec("DXB-17", "N1EwDo3fdmU#0", "Theta Gainers", "BTC", "BTC_OPT", B17,
        "BTC 2-day strangle at 22:30 IST: on the expiry two days out sell the call and put 1.8 times the ATM straddle's price away from ATM; each leg stopped at 100%; out 17:25 IST on the expiry day; a new one every night",
        ("A: the straddle of the traded expiry (AlgoTest's straddle width)", "I: positions overlap (a new one each night), carried by two slots"),
        slots=(0, 1)),
    Rec("DXB-18", "2f4EEUYsIMg#0", "Theta Gainers", "BTC", "BTC_OPT", B18,
        "BTC ATM straddle at 17:31 IST: sell the new daily's ATM call and put; out when the pair costs 2100/1860 of the credit; then sell the same strikes again when their total is back at the first credit, at most twice; else held to expiry",
        ("I: the stop is his worked 1860 -> 2100 (+12.9%)", "A: re-entries at most 2 ('2-3'), until 30 minutes before expiry",
         "A: the '$100 at a time' trail is not defined, so not used")),
    Rec("DXB-19", "eOv7LBJnHNY#0", "Theta Gainers", "BTC", "BTC_OPT", B19,
        "BTC monthly matched strangle: sell the farthest listed call and put of the monthly (this month's in its first 5 days, else next month's), the cheaper side moved in to match the other's premium; when one leg costs 3 times the other, buy back the cheaper and sell that side at the expensive leg's premium, until a straddle; out at 70% of the first credit earned or a loss equal to it",
        ("A: the farthest strikes the desk records (within 30% of spot)", "A: the next cycle opens on the 1st of the following month",
         "A: no time exit stated: held to expiry")),
    Rec("DXG-01", "CmFEx-gT5us#0", "Pushkar Raj Thakur", "XAUT", "XAUT_OPT", G01,
        "XAUT Friday call calendars at 12:30 IST: sell today's ATM call and buy tomorrow's same strike, and the same two strikes ($20) higher; no stop; the sold calls expire 21:30 IST, the bought ones are sold then",
        ("I: 12:30 IST, his worked trade", "I: the second calendar above (his 4300)", "A: no optional 19:00 cut, no extra 4240 calendar (judgement calls)")),
    Rec("DXG-02", "D-stOH-qIGQ#0", "Dhan", "XAUT", "XAUT_OPT", G02,
        "XAUT bear call spread on 9 < 30 < 100 hourly moving averages: sell the call about 1.04% above gold, buy the one about 1.04% higher; held while the order lasts (renewed after each expiry), bought back when it breaks",
        ("A: taught on MCX gold: traded on XAUT options, distances as % of price (his 1,000 / 96,000)",
         "A: simple moving averages of the XAUT index's hourly closes", "A: 'next expiry' = the furthest listed XAUT expiry (1-2 days)",
         "A: no 'sharply bullish' exit (a judgement)")),
    Rec("DXG-03", "D-stOH-qIGQ#1", "Dhan", "XAUT", "XAUT_OPT", G03,
        "XAUT bull put spread on 9 > 30 > 100 hourly moving averages: sell the put about 1.5% below gold, buy the one 2.1% under it; held while the order lasts (renewed after each expiry), bought back when it breaks",
        ("A: taught on MCX gold: traded on XAUT options, distances as % of price (his 2,000 / 95,000)",
         "A: simple moving averages of the XAUT index's hourly closes", "A: 'next expiry' = the furthest listed XAUT expiry (1-2 days)")),
    Rec("DXG-04", "Dspm_PPo3vI#0", "AlgoTest", "XAUT", "XAUT_OPT", G04,
        "XAUT strangle at 16:30 IST: sell the OTM1 call and put; each leg out at a 75% target or a 30% stop; one re-cost re-entry per leg after a stop; everything out 23:00 IST; Monday to Friday",
        ("A: taught on MCX Gold Mini (monthly): traded on the next day's XAUT expiry, the first still open at the 23:00 exit",
         "I: the 23:00 IST exit is in the video's description", "A: Monday to Friday, the MCX days; no DTE filter (the chosen one is not in the captions)")),
    # ── list 2 (the owner's 50 more channels; catalogue/picks2.tsv) ──
    Rec("DXB-20", "Z6xJx177cUM#0", "Crypto Options Academy", "BTC", "BTC_OPT", B20,
        "BTC 30-day straddle + strangle with a 60-day hedge: on the expiry nearest 30 days sell 3 ATM calls and puts and 4 calls and puts 8,000 points out, on the expiry nearest 60 days buy 3 calls and puts 5,000 points out; out 3 days before the sold expiry or at a loss of 30% of the margin; the next one when flat",
        ("A: '30 days' and '60 days' = the listed expiries nearest those days; the desk records expiries up to 65 days out, so in the weeks when Delta's third monthly (66-78 days) is the nearest to 60 days, the second monthly stands in", "A: the stop is 30% of the margin blocked at entry (the first number of his 30-35% of the 'maximum margin')",
         "A: no rolls: his 'very fast' and 'sharp' moves have no number", "A: a new one as soon as the last one ends (no entry day or time given)")),
    Rec("DXB-21", "4M5ew2MtC0g#0", "Crypto Options Academy", "BTC", "BTC_OPT", B21,
        "BTC 0DTE strangle hedged by tomorrow's straddle: at 12:30 IST sell 3 of today's calls and puts 1,000 points out, buy 4 of tomorrow's ATM calls and puts; everything out 16:30 IST; no stop",
        ("A: 12:30 IST, the first moment of his '4 to 5 hours before the expiry'", "I: the bought legs close with the sold ones ('close the trade')",
         "A: every day (no weekday given)")),
    Rec("DXB-22", "x9tikG-s3ws#0", "Crypto Options Academy", "BTC", "BTC_OPT", B22,
        "BTC 10x call sale with a put hedge: at 17:31 IST sell 10 calls 3,000 points out on the next daily expiry, buy 1 put 500 points out on the daily after it; everything out 09:30 IST on the expiry day",
        ("A: 17:31 IST, when the next daily is about 24 hours away (his 'at least 20 hours')", "A: out 09:30 IST, the first moment of his '6 to 8 hours before the expiry'",
         "A: no buy-back adjustment: how many calls ('some') is not given", "A: sized as if BTC could settle 20% away (no stop, the calls are uncovered)")),
    Rec("DXB-23", "MS6PZLUrARU#0", "Crypto Options Academy", "BTC", "BTC_OPT", B23,
        "BTC call ladder: at 17:31 IST on the next daily expiry buy 1 call 2,000 points out, sell 2 at 3,000, buy 3 at 4,000, sell 8 at 5,000; out at 70% of the best possible result, else 13:30 IST on the expiry day",
        ("A: 17:31 IST, when the next daily is about 24 hours away (his 'at least 20 hours')", "A: 70%, the first number of his 70-80%",
         "A: no adjustment: his two choices (buy back half, or move the 5,000 calls out) have no default", "A: sized as if BTC could settle 20% away (no stop, 6 calls uncovered)")),
    Rec("DXB-24", "1qQ6y3fx5-A#0", "Crypto Options Academy", "BTC", "BTC_OPT", B24,
        "BTC 30-day iron fly + 15x wide strangle: on the expiry nearest 30 days sell the ATM call and put, buy the call and put 5,000 points out, sell 15 calls and puts 20,000 points out; out at 70% of the best possible result, else 10 days before expiry; the next one when flat",
        ("I: wings 5,000 points out, his worked trade (85,000 / 95,000 with BTC near 90,000); the captions say 500 once", "A: 70% and 10 days, the first numbers of his 70-80% and 7-10 days",
         "A: no adjustment: his two choices have no default and no trigger", "A: only on an expiry that lists a strike near 20,000 points out (no nearer stand-in)",
         "A: sized as if BTC could settle 40% away (no stop)")),
    Rec("DXB-25", "xrm4mBsFVVY#0", "Crypto Options Academy", "BTC", "BTC_OPT", B25,
        "BTC 0DTE long strangle: every day at 12:30 IST buy today's call and put 1,000 points out; held to the 17:30 IST settlement",
        ("A: 12:30 IST, the first moment of his '4 to 5 hours before the expiry'", "I: held to the settlement (his payoff: the premium is the most it can lose)",
         "A: one call and one put per unit (his 50 lots are sizing)")),
    Rec("DXB-26", "mR90VgA3XzQ#0", "Crypto Options Academy", "BTC", "BTC_OPT", B26,
        "BTC next-day 1x2 iron fly + 2,000-point strangle: at 19:00 IST on the next day's expiry sell 1 ATM call and put, buy 2 calls and puts 600 points out, sell 2 calls and puts 2,000 points out; out at a 2% profit or a 2% loss of the margin, else held to the 17:30 IST settlement",
        ("A: 19:00 IST, the first moment of his 7-8 pm", "A: the 2% stop and target are on the margin the position blocks (he gives no base)",
         "I: 600-point wings on both sides (the captions name the put twice; his trade buys both)", "A: 'hold one day, then take it out' = held to the next day's settlement")),
    Rec("DXB-27", "Mj91usG187M#0", "Crypto Options Academy", "BTC", "BTC_OPT", B27,
        "BTC calendar: buy the ATM call and put of the first expiry at least 30 days out, sell the call and put 4,000 points out on the expiry nearest 17 days; out after 17 days or when the sold legs settle, or at a loss of 3% of the margin; the next one when flat",
        ("A: the stop is 3% of the margin blocked at entry (the first number of his 3-5%; he gives no base)", "A: no rolls: his breakout choices (hold, roll or close a side) have no default",
         "A: a new one as soon as the last one ends")),
    Rec("DXB-28", "QSsmiA5oLLg#0", "CoinSwitch", "BTC", "BTC_OPT", B28,
        "BTC Bollinger breakout option sale: when an hourly close breaks the 20-hour, 1-deviation Bollinger band, sell the put at the lower band (an upward break) or the call at the upper band (a downward break) on the first daily expiry at least 3 hours away; bought back when its price doubles, else held to the settlement; one at a time",
        ("A: a break = an hourly close outside the band after one inside it", "A: the out-of-the-money strike nearest the band",
         "A: the first daily expiry at least 3 hours away (his 10:30 signal took the next day's against his 1:30 pm expiry)", "A: the stop at 2 times the premium, the least he allows",
         "A: hourly closes of Delta's BTC index, seeded from its candles at the start")),
    Rec("DXB-29", "AMKCCfCL174#0", "Crypto Mastery with RK Gupta", "BTC", "BTC_OPT", B29,
        "BTC weekend call calendar: every Thursday at 18:00 IST sell Saturday's ATM call and buy Sunday's call at the same strike; out when the sold call settles (Saturday 17:30 IST), the bought one sold then; no stop",
        ("A: Thursday 18:00 IST, after Thursday's 17:30 settlement, when Sunday's daily is listed", "A: calls, as in both his trades (puts are an alternative)",
         "A: out at the Saturday settlement (his 'two days'; no profit target given)", "A: the strike nearest BTC listed on both days"),
        same=("1OunpSlHGqQ",)),
    Rec("DXB-30", "YH7s8EwmB7c#0", "Option Alpha", "BTC", "BTC_OPT", B30,
        "BTC weekly 30-day put credit spread: every Monday at 18:00 IST on the expiry nearest 30 days sell the put nearest 30 delta and buy the put nearest 10 delta; out at 50% of the credit kept, else 2 days before the expiry; no stop; up to 7 at once",
        ("A: taught on IWM (US ETF options): his deltas, days and 50% kept", "A: Monday 18:00 IST (he gives no weekday or time)",
         "A: up to 7 at once (a new one each week while earlier ones run)"),
        slots=tuple(range(7))),
    Rec("DXB-31", "nTzLgWtbneU#0", "Option Alpha", "BTC", "BTC_OPT", B31,
        "BTC 0DTE iron fly at yesterday's close: every day at 11:30 IST sell today's call and put at the strike nearest BTC's last 17:30 IST settlement, buy the call and put 0.2% of BTC further out; only when the four legs' bid-ask spreads add up to at most 20% of the wing width; no stop; held to the settlement",
        ("A: taught on SPX: his 10:00 a.m., 6 hours before the 4 p.m. expiry, = 11:30 IST, 6 hours before Delta's", "A: 'yesterday's close' = BTC's index at the last 17:30 IST settlement",
         "A: his $10 wings on SPX near 5,000 = 0.2% of BTC", "A: his $2 spread limit on $10 wings = 20% of the wing width",
         "I: tried until 11:45 IST (his bot scans 15 minutes)", "A: every day (BTC options expire daily); not his 'within 0.5% of the close' variant")),
    Rec("DXB-32", "gHGcgUuJpaU#0", "Option Alpha", "BTC", "BTC_OPT", B32,
        "BTC weekly 10-day iron condor: every Monday at 18:00 IST, when the ATM implied volatility of the expiry nearest 10 days is above 20%, sell its call and put nearest 15 delta and buy the ones nearest 5 delta; out at 30% of the credit kept, else a day before the expiry; no stop",
        ("A: taught on IWM: his deltas, days, 20% volatility floor and 30% kept", "A: 'the underlying's IV' = the mark IV of that expiry's ATM call",
         "A: Monday 18:00 IST, so the Friday 11 days out is the nearest to 10 days", "A: two at once at most (his positions last about 10 days)"),
        slots=(0, 1)),
    Rec("DXB-33", "LJczl_nbIlI#0", "Option Omega", "BTC", "BTC_OPT", B33,
        "BTC daily 45-day call spread: every day at 11:15 IST on the expiry nearest 45 days buy the call nearest 60 delta and sell the call nearest 55 delta; out at a 10% profit or a 30% loss of the debit, else held to expiry; up to 7 at once",
        ("A: taught on SPX: his deltas, days and 10% / 30% kept, both on the debit paid", "I: entry 9:45 (the captions print '945'): 11:15 IST, the same 6 h 15 min before the expiry hour",
         "A: up to 7 at once (a day whose slot is still busy is skipped)", "A: held to expiry if neither is hit (no time exit given)",
         "A: the sold call is the one nearest 55 delta above the bought one (Delta's $1,000 steps can make both picks one strike)"),
        slots=tuple(range(7))),
    Rec("DXB-34", "6C35sMW6lsU#0", "projectoption", "BTC", "BTC_OPT", B34,
        "BTC monthly 16-delta strangle: on the 1st of each month at 18:00 IST sell the call and put nearest 16 delta of next month's monthly expiry; bought back when the pair costs twice the credit, else held to expiry",
        ("A: taught on SPY: the 16 delta and the 100% loss limit kept", "A: his 'following month's standard expiry' (43-52 days) = Delta's next-month monthly (about 52-58 days from the 1st)",
         "A: the 1st at 18:00 IST (his 'first trading day')", "I: two run at once (a new one each month, each held to its expiry)"),
        slots=(0, 1)),
    Rec("DXB-35", "g_vbR6oHz3s#0", "In The Money by Zerodha", "BTC", "BTC_OPT", B35,
        "BTC 0DTE ATM straddle at 11:20 IST: sell today's ATM call and put; each leg bought back when its price is 20% above its sale; whatever is open bought back at 17:20 IST; no re-entry",
        ("A: taught on NIFTY weekly options: his 9:20 a.m. and 3:20 p.m., 6 h 10 min and 10 min before the 15:30 expiry, = 11:20 and 17:20 IST before Delta's 17:30 expiry",
         "A: every day on today's expiry: his test by days to expiry finds the expiry day (0DT) still works, and Delta's BTC options expire daily",
         "A: no re-entry after a stop (his test has none)")),
    Rec("DXB-36", "z9nviVN6pa8#0", "In The Money by Zerodha", "BTC", "BTC_OPT", B36,
        "BTC 45-day monthly ATM straddle: 45 days before each monthly expiry, at 17:15 IST, sell its ATM call and put; at each hourly close out when the pair costs 50% of the credit (target) or 200% of it (stop); else 21 days before the expiry",
        ("A: taught on NIFTY monthly options: his 3:15 p.m., 15 minutes before the 15:30 close, = 17:15 IST before Delta's 17:30 expiry; the exit 21 days before the expiry at the same time",
         "A: Delta's BTC monthly (the last Friday) for his NIFTY monthly",
         "A: checked on the mid at the first snapshot of each hour (his hourly closes, on the last traded price)",
         "A: no VIX filter (his optional filter needs a year of VIX history; the baseline he tests has none)")),
    Rec("DXB-37", "z9nviVN6pa8#1", "In The Money by Zerodha", "BTC", "BTC_OPT", B37,
        "BTC 45-day monthly 30-delta strangle: 45 days before each monthly expiry, at 17:15 IST, sell its call and put nearest 30 delta; at each hourly close out when the pair costs 50% of the credit (target) or 200% of it (stop); else 21 days before the expiry",
        ("A: taught on NIFTY monthly options: his 3:15 p.m., 15 minutes before the 15:30 close, = 17:15 IST before Delta's 17:30 expiry; the exit 21 days before the expiry at the same time",
         "A: Delta's BTC monthly (the last Friday) for his NIFTY monthly", "A: the deltas are read at entry, from Delta's quoted deltas",
         "A: checked on the mid at the first snapshot of each hour (his hourly closes, on the last traded price)",
         "A: no VIX filter (his optional filter needs a year of VIX history; the baseline he tests has none)")),
    Rec("DXB-38", "bhDftVkZGaY#0", "In The Money by Zerodha", "BTC", "BTC_OPT", B38,
        "BTC six 0DTE ATM straddles a day: at 11:20, 12:20, 13:20, 14:20, 15:20 and 16:20 IST, each a separate trade, sell today's ATM call and put; each leg bought back when its price is 50% above its sale; whatever is open bought back at 17:20 IST",
        ("A: taught on SENSEX same-day options: his 9:20 a.m. to 2:20 p.m. entries kept at the same time before the 15:30 expiry (11:20 to 16:20 IST before Delta's 17:30)",
         "A: out at 17:20 IST if not stopped: this video gives no exit time (its rules were on screen), and his 9:20-straddle video in the same series squares off at 3:20 p.m.",
         "A: no re-entry after a stop; every day (Delta's BTC options expire daily)", "I: up to six at once (one per entry time)"),
        slots=tuple(range(6))),
    Rec("DXB-39", "bhDftVkZGaY#1", "In The Money by Zerodha", "BTC", "BTC_OPT", B39,
        "BTC six 0DTE 20-delta strangles a day: at 11:20, 12:20, 13:20, 14:20, 15:20 and 16:20 IST, each a separate trade, sell today's call and put nearest 20 delta; each leg bought back when its price is 50% above its sale; whatever is open bought back at 17:20 IST",
        ("A: taught on SENSEX same-day options: his 9:20 a.m. to 2:20 p.m. entries kept at the same time before the 15:30 expiry (11:20 to 16:20 IST before Delta's 17:30)",
         "A: out at 17:20 IST if not stopped: this video gives no exit time (its rules were on screen), and his 9:20-straddle video in the same series squares off at 3:20 p.m.",
         "A: the deltas are read at each entry, from Delta's quoted deltas", "A: no re-entry after a stop; every day (Delta's BTC options expire daily)",
         "I: up to six at once (one per entry time); not his variant of the 9:20 entry alone at six times the size"),
        slots=tuple(range(6))),
    Rec("DXB-40", "TswI0avOtNI#0", "Sheridan Risk Management", "BTC", "BTC_OPT", B40,
        "BTC Thursday 15-day call calendar: every Thursday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 15 days and buy the same strike's call on the later expiry nearest 20 days; out at a 10% profit on the debit, else Monday at 17:30 IST; no stop",
        ("A: taught on SPX: his 15 days, 5 days between the legs, 10% and Monday exit kept",
         "A: Delta lists no expiry 5 days after the sold one: the bought call is on the later listed expiry nearest 20 days (often the next monthly)",
         "A: Thursday 18:00 IST (he gives no time); out Monday at 17:30 IST, his close mapped to Delta's expiry hour",
         "A: his 'usually try to get 10 percent' is placed as a target")),
    Rec("DXB-41", "wJ_mebWmf3M#0", "Sheridan Risk Management", "BTC", "BTC_OPT", B41,
        "BTC Thursday 15-day calendar with a break-even stop: every Thursday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 15 days and buy the same strike's call on the later expiry nearest 18 days; out at a 10% profit on the debit, or when BTC goes 0.17% beyond an expiration break-even, else Tuesday at 17:30 IST",
        ("A: taught on SPX: calls (he never says calls or puts; at one strike they behave alike, and his 15-day calendar video uses calls)",
         "A: his '10 to 15 percent' = 10%; his 'not more than Tuesday or Wednesday' = Tuesday (a spoken range at its first value)",
         "A: his 10 SPX points near 5,740 = 0.17% of BTC",
         "A: the break-evens are worked out once, at entry: the bought call valued by Black-Scholes at its entry mark IV when the sold call settles (his platform's expiration line)",
         "A: Delta lists no expiry 3 days after the sold one: the bought call is on the later listed expiry nearest 18 days (often the next monthly)",
         "A: Thursday 18:00 IST (he gives no time); exits at 17:30 IST, his close",
         "A: after a stop the next one waits for Thursday (his 'reposition it the next day or two' gives no time)")),
    Rec("DXB-42", "fVzVpICLQ9M#0", "Sheridan Risk Management", "BTC", "BTC_OPT", B42,
        "BTC Wednesday 16-day calendar with a break-even stop: every Wednesday at 18:00 IST sell the call at the strike nearest BTC on the expiry nearest 16 days and buy the same strike's call on the later expiry nearest 21 days; out when BTC leaves the expiration break-evens, else Friday at 17:30 IST; no target",
        ("A: taught on SPX: calls (he never says calls or puts; at one strike they behave alike)",
         "I: Wednesday: his example is Wednesday 15 Feb, 16 days before the 3 March expiry (he also says Monday once)",
         "A: out when BTC leaves the break-evens (his 'take it off or adjust': taken off)",
         "A: the break-evens are worked out once, at entry: the bought call valued by Black-Scholes at its entry mark IV when the sold call settles (his platform's expiration line)",
         "A: Delta lists no expiry 5 days after the sold one: the bought call is on the later listed expiry nearest 21 days (often the next monthly)",
         "A: Wednesday 18:00 IST (he gives no time); out Friday at 17:30 IST, his end of the day",
         "A: no volatility filter (his low-volatility preference has no number)")),
    Rec("DXG-05", "7bMAW89YFKw#0", "Crypto Options Academy", "XAUT", "XAUT_OPT", G05,
        "XAUT 0DTE strangle + next-expiry iron fly: at 19:30 IST buy 5 of today's calls and puts 20 points out; on the later listed XAUT expiry sell 2 ATM calls and puts and buy 5 calls and puts 20 points out; everything out 21:00 IST; no stop",
        ("A: Delta lists only the next two XAUT expiries, so his 'next weekly' (6-7 days) legs go on the later one", "A: 19:30 IST, the first moment of his '1.5 to 2 hours before the expiry'",
         "I: out after 1.5 hours, 21:00 IST (the captions print '1ढ़ ghante')", "A: his 50 / 20 / 50 lots = 5 / 2 / 5 per unit")),
]

STRATEGIES: dict[str, Rec] = {r.sid: r for r in _R}


# ---------------------------------------------------------------------------------------------------------
# List 4 (11 Dec 2026, the owner: "can't you add complete rules by yourself?"): list-2 videos read as
# incomplete, ambiguous or concept whose structure the coder completed under one fixed policy
# (COMPLETE_BRIEF3.md, C1-C14; every fill marked "C:" in the book's assume). Paper only, from their own start
# (settings.dxo_start(4)); not backtested.
# ---------------------------------------------------------------------------------------------------------

# ----- list4/part_A.py -----
# ── list 3, part A: BTC-native structures, their missing rules completed by the coder (11 Dec 2026) ─────────────────
#
# COMPLETE_BRIEF3.md: list-2 videos read as incomplete (Crypto Options Academy, P R Sundar), completed under ONE fixed
# policy (C1-C14), the same for every book and never chosen to look good. Each book keeps what its speaker states (E:
# said, I: read from his worked trade) and the shared A rules above; every rule the coder filled is a `C:` in its
# record. Nothing here is tuned and nothing is backtested. Shared by this part's books:
# - C1: opened at 17:35 IST, just after Delta's 17:30 BTC settlement (a weekly book on Friday, a daily book every day,
#   a longer book whenever it is flat); C12: a same-day book at 11:00 IST, 6.5 hours before the expiry; a minute with
#   no quotes does not use up the day's entry;
# - C13: the desk records expiries up to 65 days out, so every expiry is picked among those;
# - A (list 2's rule): "N points out of the money" is measured from the spot index and placed only on a listed strike
#   within a quarter of that distance (never a nearer strike standing in); a strike kept as a share of the price (C3)
#   is placed the same way; a leg the speaker puts further out than another is always on a strike beyond it;
# - C5 / C7: the exits of a credit structure / a ratio, mixed or two-expiry structure that has none of its own. C7's
#   best possible result is the payoff at expiry with every leg at its intrinsic value (list 2's stress-loss view of a
#   later expiry); its stop is the risk the desk sized the trade on (1 R); a two-expiry structure ends when its first
#   expiry settles, its later legs closed then;
# - C14: sized by the desk's rule, 1% of the account at risk per unit: a covered structure on its worst loss at expiry,
#   an uncovered or two-expiry one on its worst loss if BTC settled anywhere within 20% of the entry (first expiry
#   within 8 days) or 40% (Sized).
#
# Not built: none of this part's 13 videos (each completes under the policy).

_A_HORIZON_D = 65                              # the recorder keeps BTC expiries up to 65 days out (C13)


def _A_listed(ch: Chain, min_days: float = 0.0) -> list[int]:
    """Listed expiries more than min_days ahead and within the 65 days the desk records (C13), soonest first."""
    return [e for e in ch.expiries(int(min_days * 86400)) if e - ch.t <= _A_HORIZON_D * 86400]


def _A_nearest(es: list[int], t: int, days: float) -> int | None:
    """Of these expiries, the one nearest `days` ahead of t (the sooner on a tie)."""
    return min(es, key=lambda e: (abs((e - t) / 86400 - days), e)) if es else None


def _A_strike(ch: Chain, exp: int, typ: str, lvl: float, tol: float, past: str | None = None) -> str | None:
    """The quoted strike nearest the level `lvl` when one lies within tol of it (None when the chain stops short: never a
    nearer strike standing in); with `past` (a symbol of the same type), only strikes further out of the money than it."""
    cs = ch.contracts(exp, typ)
    if past is not None:
        k0 = parse(past)[2]
        cs = [(k, s) for k, s in cs if (k > k0 if typ == "C" else k < k0)]
    if not cs:
        return None
    k, sym = min(cs, key=lambda x: (abs(x[0] - lvl), x[0]))
    return sym if abs(k - lvl) <= tol else None


def _A_pts(ch: Chain, exp: int, typ: str, spot: float, dist: float, past: str | None = None) -> str | None:
    """'dist points out of the money' from the spot index (calls above, puts below; dist < 0: in the money), within a
    quarter of the distance (list 2's rule)."""
    return _A_strike(ch, exp, typ, spot + dist if typ == "C" else spot - dist, abs(dist) / 4, past)


def _A_share(ch: Chain, exp: int, typ: str, spot: float, frac: float, past: str | None = None) -> str | None:
    """A strike at frac x the spot (C3: a worked trade's strike kept as a share of its price; 1.0 = the ATM strike),
    within a quarter of its distance from the spot."""
    if frac == 1.0:
        return ch.pick_atm(exp, typ)
    return _A_strike(ch, exp, typ, spot * frac, abs(frac - 1.0) * spot / 4, past)


def _A_whole(legs: list) -> list | None:
    """The legs when every one is quoted, else None."""
    return None if not legs or any(x[0] is None for x in legs) else legs


def _A_best(legs: list) -> float | None:
    """C7's best possible result at expiry, points per unit, every leg at its intrinsic value; None when it has no limit
    (more calls bought than sold)."""
    if sum(x.side * x.ratio for x in legs if typ_of(x.sym) == "C") > 0:
        return None
    return max_profit(legs)


class _A_Book(Combo):
    """Part A's shape: one position at a time, opened at ENTRY (IST: 17:35 by C1) when flat, on DAYS when given; a minute
    with no quotes does not use up the day."""
    ENTRY = 1735

    def can_enter(self, ctx):
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx)


class _A_C5:
    """C5 (a mixin, first in the bases): a credit structure out when its legs cost KEEP of the credit to buy back
    (target) or STOP_X of it (stop), checked on the mid every minute; else held to expiry."""
    KEEP, STOP_X = 0.50, 2.0

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = self.KEEP * c, self.STOP_X * c

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, self.KEEP, self.STOP_X)


class _A_C7:
    """C7 (a mixin, first in the bases): out at TP of the best possible result at expiry (target), or when the loss
    reaches the risk the desk sized the trade on (1 R, stop), checked on the mid every minute; a two-expiry structure
    also when its first expiry has settled (its later legs closed then); else held to expiry."""
    TP = 0.50

    def on_open(self, p, ch):
        c, mp = credit_of(p.legs), _A_best(p.legs)
        r = self.risk(p, ch) / CV[self.und]      # the engine sizes the trade on this same risk (p.risk)
        p.info["max_profit"] = round(mp, 4) if mp is not None else None
        p.info["risk_pts"] = round(r, 4)
        p.target = level(c, self.TP * mp) if mp is not None and mp > 0 else None
        p.stop = level(c, -r)

    def exit_why(self, ctx, p):
        if any(x.why == "expiry" for x in p.legs):
            return "first expiry settled"        # a leg settled while others are open: the later legs closed now
        pnl, mp = ctx.pnl_points(), p.info.get("max_profit")
        if pnl is None:
            return None
        if mp is not None and mp > 0 and pnl >= self.TP * mp:
            return "target"
        r = p.risk / CV[self.und]
        if r > 0 and pnl <= -r:
            return "stop"
        return None


def _A_farthest(ch: Chain) -> int | None:
    """C13: the farthest listed expiry within the 65 days the desk records."""
    es = _A_listed(ch)
    return es[-1] if es else None


# Bitcoin: Crypto Options Academy (row 2), list-2 readings completed

class C43(_A_C5, Sized, _A_Book):
    """2ziepXIM-uY: about 7 days before the weekly expiry sell 2 puts 4,000 points below BTC and buy 2 puts 5,500 below,
    sell 1 call 1,500 points above and buy 1 call 2,000 above (his 'rolling credit spread'). C: every Friday at 17:35
    IST on the expiry nearest 7 days (C1); out when the legs cost 50% of the credit to buy back or twice the credit,
    else held to expiry (C5); his crash re-centring, call-only week, profit lock and size-up are not traded (C8)."""
    SETUP = "Friday 7-day 2x put spread 4000/5500 + call spread 1500/2000"
    DAYS, WEEK_D = {4}, 7

    def expiry(self, ctx):
        return _A_nearest(_A_listed(ctx.ch), ctx.t, self.WEEK_D)

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sp, sc = _A_pts(ch, exp, "P", s, 4000), _A_pts(ch, exp, "C", s, 1500)
        if sp is None or sc is None:
            return None
        return _A_whole([(sp, -1, 2), (_A_pts(ch, exp, "P", s, 5500, sp), 1, 2),
                         (sc, -1, 1), (_A_pts(ch, exp, "C", s, 2000, sc), 1, 1)])


class C44(_A_C7, Sized, _A_Book):
    """Gad03TQJZ1k: on an expiry more than 30 days out buy 1 ATM put and sell 7 puts 10,000 points out of the money.
    C: whenever flat, at 17:35 IST, on the first listed expiry more than 30 days out (C1); out at 50% of its best result
    at expiry or a loss of 1 R, else held to expiry (C7); his buy-back, roll and conversion are not traded (C8)."""
    SETUP = "30+ day 1x7 put ratio, ATM / 10000 out"
    MIN_D = 30

    def expiry(self, ctx):
        es = _A_listed(ctx.ch, self.MIN_D)
        return es[0] if es else None

    def legs(self, ctx, exp):
        ch = ctx.ch
        lp = ch.pick_atm(exp, "P")
        if lp is None:
            return None
        return _A_whole([(lp, 1, 1), (_A_pts(ch, exp, "P", ctx.spot, 10000, lp), -1, 7)])


class C45(_A_C7, Sized, _A_Book):
    """OXX3wGbmHrw: on an expiry more than 80 days out sell 3 calls and 3 puts 3,000 points out of the money and buy 2
    calls and 2 puts 7,000 points out (a 3:2 ratio iron condor). C: the farthest listed expiry within 65 days (C13),
    whenever flat at 17:35 IST (C1); out at 50% of its best result at expiry or a loss of 1 R, else held to expiry (C7);
    his rolls, extra longs and side exits are not traded (C8)."""
    SETUP = "farthest-expiry 3:2 ratio iron condor 3000/7000"

    def expiry(self, ctx):
        return _A_farthest(ctx.ch)

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc, sp = _A_pts(ch, exp, "C", s, 3000), _A_pts(ch, exp, "P", s, 3000)
        if sc is None or sp is None:
            return None
        return _A_whole([(sc, -1, 3), (sp, -1, 3),
                         (_A_pts(ch, exp, "C", s, 7000, sc), 1, 2), (_A_pts(ch, exp, "P", s, 7000, sp), 1, 2)])


class C46(_A_C7, Sized, _A_Book):
    """_u2vRKoDFfg: on an expiry more than 30 days out sell 2 ATM calls and 2 ATM puts, buy 5 puts 8,000 points out of
    the money, sell 60 calls 30,000 points out and 50 puts 19,000 points out. C: whenever flat, at 17:35 IST, on the
    first listed expiry more than 30 days out (C1); out at 50% of its best result at expiry or a loss of 1 R, else held
    to expiry (C7); his buy-backs, rolls and hedges after a 10% move or a fall are not traded (C8)."""
    SETUP = "30+ day 2x ATM straddle, 5x 8000 puts, 60x 30000 calls, 50x 19000 puts"
    MIN_D = 30

    def expiry(self, ctx):
        es = _A_listed(ctx.ch, self.MIN_D)
        return es[0] if es else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        k = ch.atm_strike(exp)
        if k is None:
            return None
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        if sc is None or sp is None:
            return None
        lp = _A_pts(ch, exp, "P", s, 8000, sp)
        if lp is None:
            return None
        return _A_whole([(sc, -1, 2), (sp, -1, 2), (lp, 1, 5),
                         (_A_pts(ch, exp, "C", s, 30000, sc), -1, 60), (_A_pts(ch, exp, "P", s, 19000, lp), -1, 50)])


class C47(_A_C7, Sized, _A_Book):
    """ceWhJmw_WFA: on an expiry more than about 75 days out sell 1 put 4,000 points out of the money, buy 2 puts 5,000
    out, sell 1 put 7,000 out, sell 5 calls 19,000 out and buy 1 call 21,000 out; held about 60 to 70 days. C: the
    farthest listed expiry within 65 days (C13), whenever flat at 17:35 IST (C1); out 60 days after entry (C4) or at the
    expiry, sooner at 50% of its best result at expiry or a loss of 1 R (C7); his call rolls, buy-backs and added calls
    are not traded (C8)."""
    SETUP = "farthest-expiry put fly 4000/5000/7000 + 5x1 call ratio 19000/21000, 60-day hold"
    HOLD_D = 60

    def expiry(self, ctx):
        return _A_farthest(ctx.ch)

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        p4, c19 = _A_pts(ch, exp, "P", s, 4000), _A_pts(ch, exp, "C", s, 19000)
        p5 = _A_pts(ch, exp, "P", s, 5000, p4) if p4 else None
        p7 = _A_pts(ch, exp, "P", s, 7000, p5) if p5 else None
        c21 = _A_pts(ch, exp, "C", s, 21000, c19) if c19 else None
        return _A_whole([(p4, -1, 1), (p5, 1, 2), (p7, -1, 1), (c19, -1, 5), (c21, 1, 1)])

    def end_time(self, ctx, exp):
        return min(ctx.t + self.HOLD_D * 86400, exp)


class C48(_A_C7, Sized, _A_Book):
    """ejWqqeNeDVU: on the monthly expiry about 25 to 30 days out sell 5 puts 10,000 points out of the money and 4 puts
    11,000 out; on the next monthly buy 1 put 2,000 points in the money. C: whenever flat, at 17:35 IST (C1), on the
    listed monthly nearest 25 days (C4); out at 50% of its best result at expiry or a loss of 1 R, else when the sold
    puts settle, the bought put sold then (C7); his put roll is not traded (C8)."""
    SETUP = "25-day monthly 5x 10000 + 4x 11000 puts, next-monthly 2000 ITM put"
    DTE = 25

    def expiry(self, ctx):
        return _A_nearest([e for e in _A_listed(ctx.ch) if _is_monthly(e)], ctx.t, self.DTE)

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        nxt = [e for e in _A_listed(ch) if e > exp and _is_monthly(e)]
        if not nxt:
            ctx.eng.note("next monthly not listed")
            return None
        p10 = _A_pts(ch, exp, "P", s, 10000)
        p11 = _A_pts(ch, exp, "P", s, 11000, p10) if p10 else None
        return _A_whole([(p10, -1, 5), (p11, -1, 4), (_A_pts(ch, nxt[0], "P", s, -2000), 1, 1)])


class C49(_A_C7, Sized, _A_Book):
    """fvTfvYyFpdU: buy 30 calls and 30 puts 500 points out of the money on the expiry more than 24 hours away and sell
    40 calls and 40 puts 500 points out on the expiry more than 48 hours away; keep the trade 24 to 48 hours. C: every
    day at 17:35 IST (C1); out 24 hours after entry (C4), sooner at 50% of its best result at expiry or a loss of 1 R
    (C7); his exit of the sold calls on a 3,500-point rally and his trend hedge are not traded (C8)."""
    SETUP = "17:35 calendar strangle: 3x 500 out (24h+) bought, 4x 500 out (48h+) sold, 24 h"
    HOLD_S = 24 * 3600

    def expiry(self, ctx):
        es = ctx.ch.expiries(24 * 3600)
        return es[0] if es else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        far = [e for e in ch.expiries(48 * 3600) if e > exp]
        if not far:
            return None
        e2 = far[0]
        return _A_whole([(_A_pts(ch, exp, "C", s, 500), 1, 3), (_A_pts(ch, exp, "P", s, 500), 1, 3),
                         (_A_pts(ch, e2, "C", s, 500), -1, 4), (_A_pts(ch, e2, "P", s, 500), -1, 4)])

    def end_time(self, ctx, exp):
        return ctx.t + self.HOLD_S


class C50(_A_C7, Sized, _A_Book):
    """lwlGD2UjXSs: on the expiry less than 24 hours away sell 4 calls and 4 puts 2,000 points out of the money; on the
    expiry less than 48 hours away (the two-day chain) buy 3 calls and 3 puts 1,000 points out (an intraday book). C:
    every day at 11:00 IST, 6.5 hours before the 17:30 expiry (C12), today's and tomorrow's expiries; out at 50% of its
    best result at expiry or a loss of 1 R, else at the settlement, the bought legs sold then (C7); his breakout
    adjustments are not traded (C8)."""
    SETUP = "11:00 0DTE 4x 2000 strangle sold, next-day 3x 1000 strangle bought"
    ENTRY = 1100

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        nxt = [e for e in ch.expiries(0) if exp < e < ctx.t + 2 * 86400]
        if not nxt:
            return None
        e2 = nxt[0]
        return _A_whole([(_A_pts(ch, exp, "C", s, 2000), -1, 4), (_A_pts(ch, exp, "P", s, 2000), -1, 4),
                         (_A_pts(ch, e2, "C", s, 1000), 1, 3), (_A_pts(ch, e2, "P", s, 1000), 1, 3)])


class C51(_A_C7, Sized, _A_Book):
    """qZIgytKS3I4: every day sell 1 ATM call and 1 ATM put on the daily expiry and buy a put 5% below and a call 5%
    above BTC on it; on the weekly (Friday) expiry buy the same 5% put and call (his 'calendar shield'). C: every day at
    17:35 IST, just after his 5:30 (the 17:30 IST settlement), on the next day's expiry (C1), the weekly legs on the
    first Friday expiry after it; out at 50% of its best result at expiry or a loss of 1 R, else when the daily legs
    settle, the weekly ones sold then (C7); no 'volatile three days' skip (C2); his re-centring on a 2% move and shield
    roll on a 5% move are not traded (C8)."""
    SETUP = "17:35 next-day ATM straddle, 5% wings next day and weekly"
    PCT = 0.05

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        wk = friday_at_least(ch, 0, after=exp)
        k = ch.atm_strike(exp)
        if wk is None or k is None:
            return None
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        if sc is None or sp is None:
            return None
        d = self.PCT * s
        return _A_whole([(sc, -1, 1), (sp, -1, 1),
                         (_A_pts(ch, exp, "P", s, d, sp), 1, 1), (_A_pts(ch, exp, "C", s, d, sc), 1, 1),
                         (_A_pts(ch, wk, "P", s, d), 1, 1), (_A_pts(ch, wk, "C", s, d), 1, 1)])


# Bitcoin: P R Sundar (row 1), list-2 readings completed

class _A_Sundar(_A_C7, Sized, _A_Book):
    """P R Sundar's BTC structures, named by strikes at one day's BTC price (SPOT0): each strike kept as its share of
    that price (C3); whenever flat, at 17:35 IST (C1; his view is no filter, C2), on the farthest listed expiry within
    65 days (C13: his expiries were months out); out at 50% of the best result at expiry or a loss of 1 R, else held to
    expiry (C7). LEGS: (type, his strike, side, ratio, index of the leg it must lie beyond, or None)."""
    SPOT0 = 1.0
    LEGS: tuple = ()

    def expiry(self, ctx):
        return _A_farthest(ctx.ch)

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        out = []
        for typ, k, side, n, past in self.LEGS:
            ref = out[past][0] if past is not None else None
            if past is not None and ref is None:
                return None
            out.append((_A_share(ch, exp, typ, s, k / self.SPOT0, ref), side, n))
        return _A_whole(out)


class C52(_A_Sundar):
    """AkMcae6Z3ts: June expiry with BTC near 35,000: buy the 35,000 call, sell 2 of the 50,000 call and 1 of the 55,000
    call, buy the 25,000 put and sell 2 of the 20,000 put. C: the strikes as shares of 35,000 (C3, C4); the rest as in
    _A_Sundar."""
    SETUP = "long-dated 35K/50K/55K call ratio + 25K/20K put ratio (as shares of 35K)"
    SPOT0 = 35000.0
    LEGS = (("C", 35000, 1, 1, None), ("C", 50000, -1, 2, None), ("C", 55000, -1, 1, 1),
            ("P", 25000, 1, 1, None), ("P", 20000, -1, 2, 3))


class C53(_A_Sundar):
    """Jc5X6i41954: about 2.5 months out with BTC near 20,000: buy the 22,000 put (in the money), sell 4 of the 15,000
    put, sell the 13,000 put (the captions' '133,000'), the 25,000 call and the 30,000 call. C: the strikes as shares of
    20,000 (C3); the quantities he never says one each; the rest as in _A_Sundar."""
    SETUP = "bearish 22K ITM put x1, 15K puts x4, 13K put, 25K + 30K calls (as shares of 20K)"
    SPOT0 = 20000.0
    LEGS = (("P", 22000, 1, 1, None), ("P", 15000, -1, 4, None), ("P", 13000, -1, 1, 1),
            ("C", 25000, -1, 1, None), ("C", 30000, -1, 1, 3))


class C54(_A_Sundar):
    """TGgAe6aJxUg: September expiry with BTC at 39,576: buy 200 of the 35,000 call (5,000 in the money), sell 800 of
    the 55,000 call (1:4), sell 400 of the 25,000 put and 200 of the 20,000 put; followed to the end of September. C:
    the strikes as shares of 39,576 (C3); the rest as in _A_Sundar."""
    SETUP = "1x4 call ratio 35K/55K + 25K x2 / 20K puts (as shares of 39,576)"
    SPOT0 = 39576.0
    LEGS = (("C", 35000, 1, 1, None), ("C", 55000, -1, 4, None), ("P", 25000, -1, 2, None), ("P", 20000, -1, 1, 2))


class C55(_A_Sundar):
    """ra-XN85KsmI: long-dated (2 to 3 months) with BTC near 90,000: buy the 90,000 put, sell double the 80,000 put, and
    sell the 125,000 call (the all-time high) to collect the put ratio's remaining shortfall; all at market. C: the
    strikes as shares of 90,000 (C3); the expiry nearest 60 days (C4: his 2 of 2 to 3 months); the calls as many as
    cover the put ratio's net cost at mid, at least one; the rest as in _A_Sundar."""
    SETUP = "90K/80K 1x2 put ratio + 125K calls covering its cost (as shares of 90K)"
    SPOT0, CALL, DAYS_TO = 90000.0, 125000, 60
    LEGS = (("P", 90000, 1, 1, None), ("P", 80000, -1, 2, 0))

    def expiry(self, ctx):
        return _A_nearest(_A_listed(ctx.ch), ctx.t, self.DAYS_TO)

    def legs(self, ctx, exp):
        out = super().legs(ctx, exp)
        if out is None:
            return None
        ch = ctx.ch
        sc = _A_share(ch, exp, "C", ctx.spot, self.CALL / self.SPOT0)
        mids = [ch.mid(x[0]) for x in out]
        mc = ch.mid(sc) if sc is not None else None
        if mc is None or mc <= 0 or None in mids:
            return None
        cost = sum(side * n * m for (_, side, n), m in zip(out, mids))     # the put ratio's net cost at mid
        return out + [(sc, -1, max(1, math.ceil(cost / mc - 1e-9)))]


R3_A = [
    Rec("DXB-43", "2ziepXIM-uY#0", "Crypto Options Academy", "BTC", "BTC_OPT", C43,
        "BTC weekly put and call credit spreads: every Friday at 17:35 IST on the expiry nearest 7 days sell 2 puts 4,000 points below BTC and buy 2 puts 5,500 below, sell 1 call 1,500 points above and buy 1 call 2,000 above; out when the legs cost 50% of the credit to buy back (target) or twice the credit (stop), else held to expiry",
        ("E: the call spread 1,500 / 2,000 points above BTC, as he says it and as his demo buys it (his aside '65,500' would be 3,000 above)",
         "A: points measured from the BTC index; each leg only on a listed strike within a quarter of its distance (list 2's rule), each bought leg on a strike beyond its sold one",
         "A: his 2 and 1 lots = 2 and 1 per unit (twice as many put spreads as call spreads)",
         "C: no entry day or time (only 'about 7 days before' the weekly expiry; his demo opened 8 days before): every Friday at 17:35 IST, just after the weekly settlement, on the expiry nearest 7 days (C1)",
         "C: no exit, stop or hold rule: out when the four legs cost 50% of the credit to buy back (target) or twice the credit (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: his crash re-centring (at most twice a week), call-only week after a 12% fall and profit lock are not traded (C8)",
         "C: sized at 1% of the account on its worst loss at expiry, a covered structure; not his 2.5-3x size after a losing week (C14)")),
    Rec("DXB-44", "Gad03TQJZ1k#0", "Crypto Options Academy", "BTC", "BTC_OPT", C44,
        "BTC 30-day 1x7 put ratio: whenever flat, at 17:35 IST on the first listed expiry more than 30 days out, buy 1 ATM put and sell 7 puts 10,000 points out of the money; out at 50% of its best possible result at expiry (target) or at a loss of 1 R, the risk it was sized on (stop); else held to expiry",
        ("A: 'more than 30 days to expiry' = the first listed expiry more than 30 days out",
         "A: 10,000 points measured from the BTC index; the sold puts only on a listed strike within 2,500 points of that level (list 2's rule)",
         "A: his 1 and 7 lots = 1 and 7 per unit",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no exit, stop or hold rule for this ratio structure: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "C: his adjustments when BTC nears the sold puts (buy back 2-3, roll the bought put 2,000-4,000 points down, add a put) are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (six puts uncovered) (C14)")),
    Rec("DXB-45", "OXX3wGbmHrw#0", "Crypto Options Academy", "BTC", "BTC_OPT", C45,
        "BTC 3:2 ratio iron condor: whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, sell 3 calls and 3 puts 3,000 points out of the money and buy 2 calls and 2 puts 7,000 points out; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("C: his 'more than 80 days' is beyond the 65 days the desk records: the farthest listed expiry within 65 days (C13)",
         "A: points measured from the BTC index; each leg only on a listed strike within a quarter of its distance (list 2's rule)",
         "A: his 3 and 2 lots = 3 and 2 per unit",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no exit, stop or hold rule for this ratio structure: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "C: his roll of a sold side to 5,000 or 6,000 points out, extra longs and side exits on a strong move are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (a call and a put uncovered) (C14)")),
    Rec("DXB-46", "_u2vRKoDFfg#0", "Crypto Options Academy", "BTC", "BTC_OPT", C46,
        "BTC 30-day ATM straddle with far wings: whenever flat, at 17:35 IST on the first listed expiry more than 30 days out, sell 2 ATM calls and 2 ATM puts, buy 5 puts 8,000 points out of the money, sell 60 calls 30,000 points out and 50 puts 19,000 points out; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("A: 'more than 30 days to expiry' = the first listed expiry more than 30 days out (his demo: 34 days)",
         "A: points measured from the BTC index; each leg only on a listed strike within a quarter of its distance (list 2's rule): the desk records strikes up to 50% from BTC, so the 30,000-point calls trade only while a recorded strike lies within 7,500 points of their level",
         "A: his 2 / 5 / 60 / 50 lots = the same per unit",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no exit, stop or hold rule for this ratio structure: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "C: his buy-back of the far calls and straddle roll after a 10% move, call debit spreads or futures hedge, and profit on 2 of the 5 puts and straddle roll after a fall are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (C14)")),
    Rec("DXB-47", "ceWhJmw_WFA#0", "Crypto Options Academy", "BTC", "BTC_OPT", C47,
        "BTC put butterfly with a 5x1 call ratio, held 60 days: whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, sell 1 put 4,000 points out of the money, buy 2 puts 5,000 out and sell 1 put 7,000 out, sell 5 calls 19,000 out and buy 1 call 21,000 out; out 60 days after entry or at expiry, sooner at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop)",
        ("C: his 'about 75 days or more' is beyond the 65 days the desk records: the farthest listed expiry within 65 days (C13)",
         "C: his 'hold about 60 to 70 days' = 60 days (C4): out 60 days after entry, or at the expiry when sooner",
         "A: points measured from the BTC index (his demo: puts 4,000, 5,000 and 7,000 below BTC near 68,000); each leg only on a listed strike within a quarter of its distance, each further-out leg on a strike beyond the one before it",
         "A: his 1 / 2 / 1 / 5 / 1 lots = the same per unit",
         "C: no entry day, time or condition: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no stop or target (he says the put side cannot lose): out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute (C7)",
         "C: his roll, buy-back of 2-3 or 4 added calls when BTC covers 70-75% of the way to the call break-even, and his late 'roll with the market' are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (four calls uncovered) (C14)")),
    Rec("DXB-48", "ejWqqeNeDVU#0", "Crypto Options Academy", "BTC", "BTC_OPT", C48,
        "BTC monthly far put sale with a next-month ITM put: whenever flat, at 17:35 IST on the listed monthly expiry nearest 25 days, sell 5 puts 10,000 points out of the money and 4 puts 11,000 out, and buy 1 put 2,000 points in the money on the next monthly; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else when the sold puts settle, the bought put sold then",
        ("C: his 'monthly expiry about 25 to 30 days out' = 25 days (C4): the listed monthly (last-Friday) expiry nearest 25 days",
         "E: the bought put on the next monthly expiry; no trade while it is beyond the 65 days the desk records",
         "A: points measured from the BTC index (in the money: above it); each leg only on a listed strike within a quarter of its distance (list 2's rule), the 11,000-point puts on a strike beyond the 10,000-point ones",
         "A: his 5 / 4 / 1 lots = the same per unit",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no exit for this two-expiry structure: out at 50% of its best possible result at expiry, every leg at its intrinsic value (target), or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else when the sold puts settle, the bought put sold then (C7)",
         "C: his roll of the 5 sold puts 5,000 points further out when BTC nears the break-even is not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (20% when the sold puts expire within 8 days), the later put at its intrinsic value (C14)")),
    Rec("DXB-49", "fvTfvYyFpdU#0", "Crypto Options Academy", "BTC", "BTC_OPT", C49,
        "BTC 24-hour calendar strangle: every day at 17:35 IST buy 3 calls and 3 puts 500 points out of the money on the first expiry more than 24 hours away and sell 4 calls and 4 puts 500 points out on the first expiry more than 48 hours away; out after 24 hours, sooner at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop)",
        ("E: the bought legs on the expiry more than 24 hours away and the sold ones on the expiry more than 48 hours away, as he says and as in his demo (15 and 16 September)",
         "C: no entry day or time: every day at 17:35 IST (C1), so the bought legs are on the daily two days out and the sold ones on the daily three days out",
         "C: his 'keep the trade only 24 to 48 hours' = 24 hours (C4): out 24 hours after entry, both expiries still ahead",
         "A: his 30 and 40 lots = 3 and 4 per unit",
         "A: 500 points measured from the BTC index; each leg only on a listed strike within 125 points of its level (list 2's rule)",
         "C: no target or stop: out at 50% of its best possible result at expiry, every leg at its intrinsic value (target), or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute (C7)",
         "C: his exit of the 40 sold calls on a 3,500-point rally and his optional hedge on the trending side are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 20% of the entry, every leg at its intrinsic value (C14)")),
    Rec("DXB-50", "lwlGD2UjXSs#0", "Crypto Options Academy", "BTC", "BTC_OPT", C50,
        "BTC same-day 2,000-point strangle x4 hedged by tomorrow's 1,000-point strangle x3: every day at 11:00 IST sell 4 calls and 4 puts 2,000 points out of the money on today's expiry and buy 3 calls and 3 puts 1,000 points out on tomorrow's; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else at the 17:30 IST settlement, the bought legs sold then",
        ("C: an intraday book on the expiry less than 24 hours away (a same-day book) with no clock: every day at 11:00 IST, 6.5 hours before the 17:30 expiry (C12)",
         "E: the bought legs on the expiry less than 48 hours away (his two-day chain): tomorrow's",
         "A: points measured from the BTC index; each leg only on a listed strike within a quarter of its distance (list 2's rule)",
         "A: his 4 and 3 lots = 4 and 3 per unit",
         "C: no stop, target or time exit: out at 50% of its best possible result at expiry, every leg at its intrinsic value (target), or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else at the 17:30 IST settlement, the bought legs sold then (C7, C12)",
         "C: his breakout adjustments (buy back half a side, add a long, close the call side) are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 20% of the entry, every leg at its intrinsic value (C14)")),
    Rec("DXB-51", "qZIgytKS3I4#0", "Crypto Options Academy", "BTC", "BTC_OPT", C51,
        "BTC daily ATM straddle with a 5% daily and weekly shield: every day at 17:35 IST on the next day's expiry sell the ATM call and put and buy a put 5% below and a call 5% above BTC, and buy the same 5% put and call on the first Friday expiry after it; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else when the daily legs settle, the weekly ones sold then",
        ("C: his 'check at 5:30 the next day' is the 17:30 IST daily settlement: every day at 17:35 IST, just after it, on the next day's expiry (C1)",
         "A: 'the weekly (Friday) expiry' = the first Friday expiry after the daily one (on a Thursday, the next week's)",
         "A: 5% measured from the BTC index; each bought leg only on a listed strike within 1.25% of BTC of its level",
         "A: one structure a day: the weekly shield is bought with each day's legs and sold when they settle (his keeping it through the week goes with his adjustments, C8)",
         "C: his skip after three very volatile days has no number: no filter (C2)",
         "C: no stop, target or exit: out at 50% of its best possible result at expiry (target: with one call net long that best has no limit, so none in practice) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else when the daily legs settle, the weekly ones sold then (C7)",
         "C: his re-centring of the daily legs on a 2% move and new weekly shield on a 5% move are not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 20% of the entry, every leg at its intrinsic value (C14)")),
    Rec("DXB-52", "AkMcae6Z3ts#0", "P R Sundar", "BTC", "BTC_OPT", C52,
        "BTC long-dated call and put ratios (his 35K / 50K / 55K calls and 25K / 20K puts at BTC 35K): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy the ATM call, sell 2 calls 42.9% above BTC and 1 call 57.1% above, buy 1 put 28.6% below and sell 2 puts 42.9% below; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("C: strikes named only in his trade at BTC 35,000 (the first value of his '35-36K', C4), kept as shares of BTC (C3): the 35K call at the money, the 50K and 55K calls 42.9% and 57.1% above, the 25K and 20K puts 28.6% and 42.9% below",
         "A: each leg on the listed strike nearest its share, only within a quarter of its distance from BTC (list 2's rule), the 55K-share call beyond the 50K-share one and the 20K-share put beyond the 25K-share one; the desk records strikes up to 50% from BTC, so the 57.1% call takes the farthest recorded one when it lies within 14.3% of BTC of the level",
         "A: his 100 / 200 / 100 / 100 / 200 units = 1 / 2 / 1 / 1 / 2 per unit",
         "C: his June expiry was months away (he trades 'long term', and his what-if runs 1 to 2 months ahead): beyond the 65 days the desk records, so the farthest listed expiry within 65 days (C13)",
         "C: opened on his view ('Bitcoin has crashed'): no filter; whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C2, C1)",
         "C: no stop, target or time exit: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "A: his market order for the bought call and limit orders near the bid for the sold legs: every leg fills at the next snapshot's ask or bid",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (two calls and a put uncovered) (C14)")),
    Rec("DXB-53", "Jc5X6i41954#0", "P R Sundar", "BTC", "BTC_OPT", C53,
        "BTC bearish put ratio with short wings (his 22K / 15K / 13K puts and 25K / 30K calls at BTC 20K): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy 1 put 10% above BTC (in the money), sell 4 puts 25% below and 1 put 35% below, sell 1 call 25% above and 1 call 50% above; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("C: strikes named only in his trade with BTC 'closer to 20,000', kept as shares of BTC (C3): the 22K put 10% above (in the money), the 15K and 13K puts 25% and 35% below, the 25K and 30K calls 25% and 50% above",
         "I: the put the captions print as '133,000' is the 13,000 put (the reading's best reading: his lower break-even is about 12,800)",
         "A: his 1,000 and 4,000 quantities = 1 and 4 per unit; the 13K put, 25K call and 30K call quantities are never said: one each per unit (one contract per leg per unit, the shared rule)",
         "A: each leg on the listed strike nearest its share, only within a quarter of its distance from BTC (list 2's rule), the 13K-share put beyond the 15K-share one and the 30K-share call beyond the 25K-share one",
         "C: his expiry about 2.5 months out (about 76 days) is beyond the 65 days the desk records: the farthest listed expiry within 65 days (C13)",
         "C: opened on his bearish view after a short-covering rally: no filter; whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C2, C1)",
         "C: no stop, target or time exit (his 'a quarter of the maximum profit' illustrates a return, not a rule): out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "C: his adjustments 'along the way' are never defined and not traded (C8)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (four puts and two calls uncovered) (C14)")),
    Rec("DXB-54", "TGgAe6aJxUg#0", "P R Sundar", "BTC", "BTC_OPT", C54,
        "BTC 1x4 call ratio with short puts (his 35K / 55K calls and 25K / 20K puts at BTC 39,576): whenever flat, at 17:35 IST on the farthest listed expiry within 65 days, buy 1 call 11.6% below BTC (in the money), sell 4 calls 39.0% above, sell 2 puts 36.8% below and 1 put 49.5% below; out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("C: strikes named only in his trade at BTC 39,576, kept as shares of BTC (C3): the 35K call 11.6% below (in the money; his '5,000 in the money' near 40,000), the 55K call 39.0% above, the 25K and 20K puts 36.8% and 49.5% below",
         "A: his 200 / 800 / 400 / 200 units = 1 / 4 / 2 / 1 per unit",
         "A: each leg on the listed strike nearest its share, only within a quarter of its distance from BTC (list 2's rule), the 20K-share put beyond the 25K-share one",
         "C: his September expiry, about 5 months out, is beyond the 65 days the desk records: the farthest listed expiry within 65 days (C13)",
         "C: opened on his view (range-bound and bullish, implied volatility 'low' with no level): no filter; whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C2, C1)",
         "I: 'following it up until the end of September' = held to the expiry",
         "C: no stop or target: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute (C7)",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (three calls and three puts uncovered) (C14)")),
    Rec("DXB-55", "ra-XN85KsmI#0", "P R Sundar", "BTC", "BTC_OPT", C55,
        "BTC put ratio financed by far calls (his 90K / 80K puts and 125K call at BTC 90K): whenever flat, at 17:35 IST on the listed expiry nearest 60 days, buy the ATM put, sell 2 puts 11.1% below BTC, and sell calls 38.9% above BTC, as many as cover the put ratio's net cost at mid (at least one); out at 50% of its best possible result at expiry (target) or at a loss of 1 R (stop); else held to expiry",
        ("C: strikes named only in his trade with BTC about 90,000, kept as shares of BTC (C3): the 90K put at the money, the 80K put 11.1% below, the 125K call (the all-time high) 38.9% above",
         "I: the calls are sold 'to collect the remaining shortfall in premium': as many as cover the bought put less the two sold puts at the mids, rounded up, at least one",
         "A: his 0.1 BTC bought and double that sold = 1 and 2 per unit",
         "C: no expiry for this trade; his 'long term, 2 to 3 months' = 2 months (C4): the listed expiry nearest 60 days, within the 65 days the desk records",
         "A: each leg on the listed strike nearest its share, only within a quarter of its distance from BTC (list 2's rule)",
         "C: opened on his wish to profit if crypto falls: no filter; whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C2, C1)",
         "C: no stop, target or time exit: out at 50% of its best possible result at expiry (target) or when its loss reaches the risk it was sized on (1 R, stop), checked on the mid every minute; else held to expiry (C7)",
         "A: his market orders for all legs at once: every leg fills at the next snapshot's bid or ask",
         "C: his promised adjustments are never defined and not traded (C8); last week's 91K straddle, an update, is not this book",
         "C: sized at 1% of the account on its worst loss if BTC settled anywhere within 40% of the entry (C14)")),
]


# ----- list4/part_B.py -----
# ── list 3, part B: US-taught credit structures on BTC, their missing rules completed by the coder (11 Dec 2026) ─────
#
# COMPLETE_BRIEF3.md: list-2 videos read as incomplete or ambiguous (projectoption, Options With Davis, Options Trading
# IQ), completed under ONE fixed policy (C1-C14), the same for every book and never chosen to look good. Each book keeps
# what its speaker states (E: said, I: read from his worked trade) and the shared A rules above; every rule the coder
# filled is a `C:` in its record. Nothing here is tuned and nothing is backtested. These speakers teach US options (SPY,
# XSP, Apple, index ETFs): their structures trade on Delta's BTC options (C9), a worked example's point widths kept as
# shares of its price (C3, C9). Each book holds one position at a time and opens the next at 17:35 IST whenever flat
# (C1), on the expiry its days name.
#
# Not built: tqe4kNnQRGc (Options Trading IQ, "The Two Rules That Tell You Exactly When to Close an Iron Condor"), an
# exit-only lesson (out at 50% of the credit or at 21 days to expiry): no strike, delta or width is said anywhere in it
# (its Nvidia condor shows them only on screen), and no C rule fills a missing short strike.

def _B_monthly_by_days(ch: Chain, days: float, min_days: float = 0.0) -> int | None:
    """The monthly (last-Friday) expiry nearest `days` among those more than min_days ahead (the sooner on a tie)."""
    for e in expiries_by_days(ch, days, min_days):
        if _is_monthly(e):
            return e
    return None


def _B_nearest_days(ch: Chain, days: float, min_days: float = 0.0) -> int | None:
    """The listed expiry nearest `days` among those more than min_days ahead (the sooner on a tie)."""
    e = expiries_by_days(ch, days, min_days)
    return e[0] if e else None


def _B_otm_delta(ch: Chain, exp: int, typ: str, d: float) -> str | None:
    """The quoted call or put nearest `d` delta, when it is out of the money (a call above BTC, a put below)."""
    sym = ch.pick_delta(exp, typ, d)
    if sym is None or ch.spot is None:
        return None
    k = parse(sym)[2]
    return sym if (k > ch.spot if typ == "C" else k < ch.spot) else None


def _B_delta_beyond(ch: Chain, exp: int, typ: str, sym: str, d: float) -> str | None:
    """A wing by delta: the quoted strike nearest `d` delta among those further out of the money than `sym`."""
    k0 = parse(sym)[2]
    cs = [(abs(abs(ch.delta(s)) - d), k, s) for k, s in ch.contracts(exp, typ)
          if (k > k0 if typ == "C" else k < k0) and ch.delta(s) is not None]
    return min(cs)[2] if cs else None


def _B_even_wings(ch: Chain, exp: int, sc: str, sp: str, width: float) -> tuple[str, str] | None:
    """Wings the same distance beyond a sold call and a sold put: of the distances quoted on both sides, the one nearest
    `width` points (the narrower on a tie). Returns (call wing, put wing)."""
    kc, kp = parse(sc)[2], parse(sp)[2]
    calls = {round(k - kc, 6): s for k, s in ch.contracts(exp, "C") if k > kc}
    puts = {round(kp - k, 6): s for k, s in ch.contracts(exp, "P") if k < kp}
    both = set(calls) & set(puts)
    if not both:
        return None
    w = min(both, key=lambda x: (abs(x - width), x))
    return calls[w], puts[w]


def _B_condor(ch: Chain, exp: int, d: float, wing: float) -> list | None:
    """Sell the call and the put nearest `d` delta (out of the money) and buy wings the same width beyond both, the
    width quoted on both sides nearest `wing` of BTC."""
    sc, sp = _B_otm_delta(ch, exp, "C", d), _B_otm_delta(ch, exp, "P", d)
    if sc is None or sp is None:
        return None
    w = _B_even_wings(ch, exp, sc, sp, wing * ch.spot)
    return None if w is None else [(sc, -1, 1), (sp, -1, 1), (w[0], 1, 1), (w[1], 1, 1)]


class _B_Credit(Combo):
    """Part B's shape: one position at a time, opened at 17:35 IST whenever flat (C1; a minute with no quotes does not
    use up the day); out when the open legs cost KEEP of the credit (target) or STOP_X of it (stop), checked on the mid
    at every minute (None: no such exit), LEFT_D days before the expiry at the latest (None: held to expiry). Sized
    (C14) as the desk sizes: a covered structure on its worst loss at expiry; an uncovered one (`Sized` first in its
    bases, whatever its stop) on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), never below the
    desk's usual risk."""
    ENTRY = 1735
    KEEP: float | None = 0.50
    STOP_X: float | None = 2.0
    LEFT_D: int | None = None

    def can_enter(self, ctx):
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx)

    def end_time(self, ctx, exp):
        return exp - self.LEFT_D * 86400 if self.LEFT_D is not None else None

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target = self.KEEP * c if self.KEEP is not None else None
        p.stop = self.STOP_X * c if self.STOP_X is not None else None

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, self.KEEP, self.STOP_X)


# Bitcoin, taught on US options: projectoption (row 31)

class C56(Sized, _B_Credit):
    """KXnuZ3DtqmI (taught on SPY): whenever flat, at 17:35 IST (C1), sell the put nearest 16 delta of the monthly
    (last-Friday) expiry nearest 45 days (his standard cycle closest to 45 days); out when it costs 50% of the credit
    (his preferred target) or twice the credit (C5: his 'some loss management' names no level; his 100% loss level);
    else held to expiry."""
    SETUP = "45-day monthly 16-delta short put, 50% / 2x"
    DTE, DELTA = 45, 0.16

    def expiry(self, ctx):
        return _B_monthly_by_days(ctx.ch, self.DTE, 1)

    def legs(self, ctx, exp):
        sp = _B_otm_delta(ctx.ch, exp, "P", self.DELTA)
        return None if sp is None else [(sp, -1, 1)]


class C57(_B_Credit):
    """cu1FXt4JEs8 (taught on SPY): whenever flat, at 17:35 IST (C1), on the monthly (last-Friday) expiry nearest 45
    days sell the call and put nearest 16 delta and buy the call and put nearest 5 delta beyond them (his first
    variation); out when the condor costs 50% of the credit (C4: the first of his best 50-75%) or twice the credit (C5:
    no loss level chosen; his 100% level); else held to expiry."""
    SETUP = "45-day monthly 16/5-delta iron condor, 50% / 2x"
    DTE, SHORT_D, WING_D = 45, 0.16, 0.05

    def expiry(self, ctx):
        return _B_monthly_by_days(ctx.ch, self.DTE, 1)

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _B_otm_delta(ch, exp, "C", self.SHORT_D), _B_otm_delta(ch, exp, "P", self.SHORT_D)
        if sc is None or sp is None:
            return None
        lc, lp = _B_delta_beyond(ch, exp, "C", sc, self.WING_D), _B_delta_beyond(ch, exp, "P", sp, self.WING_D)
        return None if lc is None or lp is None else [(sc, -1, 1), (sp, -1, 1), (lc, 1, 1), (lp, 1, 1)]


# Bitcoin, taught on US options: Options With Davis (row 33)

class C58(Sized, _B_Credit):
    """HKHWrRFoNk4 (taught on IWM and SPY): whenever flat, at 17:35 IST (C1), on the expiry nearest 30 days (C4: 30 to
    45) a jade lizard: sell the put nearest 15 delta and the call nearest 25 delta (C4: 15-25 and 25-35), and buy the
    call above the sold one that, of those keeping the total credit above the call spread's width (his rule: no risk
    above), makes the call spread's credit nearest 30% of the total (his rough guide), at the mids; out when the three
    cost 50% of the credit (his target) or twice the credit (C5); else held to expiry."""
    SETUP = "30-day jade lizard: 15-delta put, 25-delta call spread, 50% / 2x"
    DTE, PUT_D, CALL_D, SHARE = 30, 0.15, 0.25, 0.30

    def expiry(self, ctx):
        return _B_nearest_days(ctx.ch, self.DTE, 1)

    def legs(self, ctx, exp):
        ch = ctx.ch
        sp, sc = _B_otm_delta(ch, exp, "P", self.PUT_D), _B_otm_delta(ch, exp, "C", self.CALL_D)
        if sp is None or sc is None:
            return None
        mp, mc, kc = ch.mid(sp), ch.mid(sc), parse(sc)[2]
        if mp is None or mc is None:
            return None
        best = None
        for k, lc in ch.contracts(exp, "C"):
            ml = ch.mid(lc)
            if k <= kc or ml is None:
                continue
            spread = mc - ml
            total = mp + spread
            if spread <= 0 or total <= k - kc:
                continue                         # a loss above the long call: not a jade lizard
            key = (abs(spread / total - self.SHARE), k)
            if best is None or key < best[0]:
                best = (key, lc)
        if best is None:
            ctx.eng.note("no long call keeps the credit above the width")
            return None
        return [(sp, -1, 1), (sc, -1, 1), (best[1], 1, 1)]


class C59(_B_Credit):
    """JIGBUXQo9UE (taught on US index ETFs): whenever flat, at 17:35 IST (C1), on the expiry nearest 45 days among
    those more than 22 days away sell the call and put nearest 16 delta (C4: 16-20) and buy wings the same width beyond
    both (his even wings), the width quoted on both sides nearest 3.53% of BTC (C3: his $6 wings with the price at
    170); out at 50% of the credit kept or 21 days before the expiry, whichever comes first (his combo), or when the
    condor costs twice the credit (C5: no stop)."""
    SETUP = "45-day 16-delta iron condor, even wings, 50% / 21 DTE / 2x"
    DTE, DELTA, WING, LEFT_D = 45, 0.16, 6 / 170, 21

    def expiry(self, ctx):
        return _B_nearest_days(ctx.ch, self.DTE, self.LEFT_D + 1)

    def legs(self, ctx, exp):
        return _B_condor(ctx.ch, exp, self.DELTA, self.WING)


class C60(Sized, MarginStop, _B_Credit):
    """uXWpE55C6n8 (taught on US stocks and ETFs): whenever flat, at 17:35 IST (C1), on the expiry nearest 30 days (C10:
    none named) among those more than 22 days away sell the call and put nearest 16 delta (his neutral strangle, C4:
    16-20); out at 50% of the credit kept, when the loss reaches the margin the position blocked at entry (his 'initial
    buying power requirement'), or 21 days before the expiry at the latest."""
    SETUP = "30-day 16-delta strangle, 50% / margin stop / 21 DTE"
    DTE, DELTA, LEFT_D, STOP_M, STOP_X = 30, 0.16, 21, 1.0, None

    def expiry(self, ctx):
        return _B_nearest_days(ctx.ch, self.DTE, self.LEFT_D + 1)

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _B_otm_delta(ch, exp, "C", self.DELTA), _B_otm_delta(ch, exp, "P", self.DELTA)
        return None if sc is None or sp is None else [(sc, -1, 1), (sp, -1, 1)]

    def on_open(self, p, ch):
        MarginStop.on_open(self, p, ch)
        p.target = self.KEEP * credit_of(p.legs)

    def exit_why(self, ctx, p):
        return MarginStop.exit_why(self, ctx, p) or _credit_checks(ctx, p, self.KEEP, None)


class C61(_B_Credit):
    """9I0ZHsbGAjE (taught on XSP): whenever flat, at 17:35 IST (C1), on the expiry nearest 45 days sell the put nearest
    20 delta and buy the put 1.78% of BTC below it (C3: his 525 / 515 with XSP at 561); with them a put debit spread
    0.71% of BTC wide (C3: his 554 / 550): its bought put starts at the money and moves one quoted strike further out of
    the money at a time until the four legs together are a credit at the mids (his rule), its sold put staying above
    the credit spread's; no stop, no target: held to expiry (his rule)."""
    SETUP = "45-day 20-delta put credit spread financing a put debit spread"
    DTE, DELTA, CS_W, DS_W = 45, 0.20, 10 / 561, 4 / 561
    KEEP: float | None = None
    STOP_X: float | None = None

    def expiry(self, ctx):
        return _B_nearest_days(ctx.ch, self.DTE, 1)

    def legs(self, ctx, exp):
        ch = ctx.ch
        sp = _B_otm_delta(ch, exp, "P", self.DELTA)
        k_atm = ch.atm_strike(exp)
        if sp is None or k_atm is None:
            return None
        ks = parse(sp)[2]
        lp = beyond(ch, exp, "P", sp, ks - self.CS_W * ch.spot)
        m_sp, m_lp = ch.mid(sp), ch.mid(lp) if lp else None
        if m_sp is None or m_lp is None:
            return None
        for k, bp in sorted(((k, s) for k, s in ch.contracts(exp, "P") if ks < k <= k_atm), reverse=True):
            ds = beyond(ch, exp, "P", bp, k - self.DS_W * ch.spot)
            if ds is None or parse(ds)[2] <= ks:
                break                            # the debit spread would reach the credit spread's sold put
            mb, md = ch.mid(bp), ch.mid(ds)
            if mb is not None and md is not None and (m_sp - m_lp) - (mb - md) > 0:
                return [(sp, -1, 1), (lp, 1, 1), (bp, 1, 1), (ds, -1, 1)]
        ctx.eng.note("no debit spread leaves a credit")
        return None


# Bitcoin, taught on US options: Options Trading IQ (row 46)

class C62(_B_Credit):
    """bWhPzzklndo (taught on Apple and SPY): whenever flat, at 17:35 IST (C1), on the monthly (last-Friday) expiry
    nearest 30 days (C4: 30 to 45) among those more than 11 days away sell the call and put nearest 15 delta and buy
    wings the same width beyond both, the width quoted on both sides nearest 1.97% of BTC (C9: his 5-point wings on
    Apple near 254); out when BTC reaches halfway from its price at the fill to either sold strike (his alerts: 'adjust
    or close', adjustments not traded, C8), at 50% of the credit kept (C4: 50-75%), or 10 days before the expiry (C4:
    10-14)."""
    SETUP = "30-day monthly 15-delta iron condor, halfway alerts, 50% / 10 DTE"
    DTE, DELTA, WING, LEFT_D = 30, 0.15, 5 / 254, 10
    STOP_X: float | None = None

    def expiry(self, ctx):
        return _B_monthly_by_days(ctx.ch, self.DTE, self.LEFT_D + 1)

    def legs(self, ctx, exp):
        return _B_condor(ctx.ch, exp, self.DELTA, self.WING)

    def on_open(self, p, ch):
        super().on_open(p, ch)
        k = {typ_of(x.sym): parse(x.sym)[2] for x in p.legs if x.side < 0}
        p.info["alert_above"] = round((ch.spot + k["C"]) / 2, 2)
        p.info["alert_below"] = round((ch.spot + k["P"]) / 2, 2)

    def exit_why(self, ctx, p):
        s, lo, hi = ctx.spot, p.info.get("alert_below"), p.info.get("alert_above")
        if s is not None and lo is not None and hi is not None and (s <= lo or s >= hi):
            return "stop"
        return super().exit_why(ctx, p)


class C63(Sized, _B_Credit):
    """YCACBAsAp38 (taught on US stocks): whenever flat, at 17:35 IST (C1), on the expiry nearest 30 days sell the put
    nearest 20 delta (C4: the first values of his 30-45 days and 20-30 delta), his cash-secured put margined as the desk
    margins a sold option; out when it costs 50% of the credit or twice the credit (C5: he gives no exit); else held to
    expiry."""
    SETUP = "30-day 20-delta short put (cash-secured put), 50% / 2x"
    DTE, DELTA = 30, 0.20

    def expiry(self, ctx):
        return _B_nearest_days(ctx.ch, self.DTE, 1)

    def legs(self, ctx, exp):
        sp = _B_otm_delta(ctx.ch, exp, "P", self.DELTA)
        return None if sp is None else [(sp, -1, 1)]


R3_B = [
    Rec("DXB-56", "KXnuZ3DtqmI#0", "projectoption", "BTC", "BTC_OPT", C56,
        "BTC 45-day monthly 16-delta short put: whenever flat, at 17:35 IST, sell the put nearest 16 delta of the monthly (last-Friday) expiry nearest 45 days; out when it costs 50% of the credit (target) or twice the credit (stop); else held to expiry",
        ("A: taught on SPY (US ETF options), his study of a 16-delta short put: traded on BTC options, his delta, days and preferred 50% profit target kept (C9)",
         "A: his 'standard expiration cycle closest to 45 days' (not weekly, not quarterly) = Delta's BTC monthly (the last Friday) nearest 45 days",
         "C: his study opens one every trading day to gather data and he leaves every day or once a cycle open: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1)",
         "C: no loss level chosen ('some loss management'; he tested 100%, 200% and 300% and would 'never' sell puts without taking losses): out when the put costs twice the credit, a loss equal to it (his 100% level); both checked on the mid every minute (C5)",
         "I: held to expiry when neither is hit (his study)",
         "A: no VIX filter: his VIX buckets are results, not an entry rule, and the desk has no VIX",
         "C: no roll after a profit (C8)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-57", "cu1FXt4JEs8#0", "projectoption", "BTC", "BTC_OPT", C57,
        "BTC 45-day monthly 16/5-delta iron condor: whenever flat, at 17:35 IST, on the monthly (last-Friday) expiry nearest 45 days sell the call and put nearest 16 delta and buy the call and put nearest 5 delta beyond them; out when the condor costs 50% of the credit (target) or twice the credit (stop); else held to expiry",
        ("A: taught on SPY (US ETF options), his study of two iron condors: traded on BTC options, his deltas and days kept (C9)",
         "A: his 'expiration cycle closest to 45 days' (a standard cycle) = Delta's BTC monthly (the last Friday) nearest 45 days",
         "I: the reading's book is his first variation, sell 16 delta and buy 5 delta; his second (30 / 16 delta) is not coded here",
         "A: each wing is the strike nearest 5 delta further out than its sold strike (Delta's coarse far strikes can make both picks one strike)",
         "C: his best targets for the 16-delta condor, 50% or 75% of the credit: 50%, the first value (C4)",
         "C: no loss level chosen (he tested 100%, 200% and 300%, or none): out when the condor costs twice the credit, a loss equal to it (his 100% level); both checked on the mid every minute (C5)",
         "I: held to expiry when neither is hit (his study)",
         "C: his study opens one every trading day to gather data: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1)",
         "A: no VIX filter: his VIX buckets are results, not an entry rule, and the desk has no VIX",
         "C: sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-58", "HKHWrRFoNk4#0", "Options With Davis", "BTC", "BTC_OPT", C58,
        "BTC 30-day jade lizard: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the put nearest 15 delta and the call nearest 25 delta, and buy the call above it that keeps the total credit above the call spread's width with the call spread's credit nearest 30% of the total; out when the three cost 50% of the credit (target) or twice the credit (stop); else held to expiry",
        ("A: taught on IWM and SPY (US ETF options): traded on BTC options, his deltas, days, credit-above-width rule and 50% target kept (C9)",
         "A: his cash-secured put is a short BTC put, margined as the desk margins a sold option (its premium plus 1% of BTC's value)",
         "C: his 30 to 45 days, 15 to 25 delta (put) and 25 to 35 delta (call; '30 to 35' once earlier, 25 to 35 on his platform): the first values, the listed expiry nearest 30 days, 15 delta and 25 delta (C4)",
         "I: the long call: of the calls above the sold one whose total credit stays above the call spread's width (his 'has to be more than the width'), the one whose call spread brings nearest 30% of the total credit (his rough guide, which he relaxes to 26% in his SPY example), at the mids; no trade when no call keeps the credit above the width",
         "C: his 'sideways, neutral to bullish' view is no filter: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1, C2)",
         "C: no stop (below the break-even he closes the call spread, then keeps, rolls or lets the put expire): out when the three cost twice the credit, checked on the mid every minute like his 50% target; else held to expiry (C5)",
         "C: his partial close and rolls are not traded (C8)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-59", "JIGBUXQo9UE#0", "Options With Davis", "BTC", "BTC_OPT", C59,
        "BTC 45-day 16-delta iron condor with even wings: whenever flat, at 17:35 IST, on the expiry nearest 45 days (more than 22 days away) sell the call and put nearest 16 delta and buy the call and put the same width beyond them, the width nearest 3.53% of BTC; out at 50% of the credit kept or 21 days before the expiry, whichever comes first, or when the condor costs twice the credit",
        ("A: taught on US index ETFs (no ticker named): traded on BTC options, his 45 days, even wings, 50% target and 21-day exit kept (C9)",
         "A: 'around the 45 DTE mark' = the listed expiry nearest 45 days, among those more than 22 days away (room for his 21-day exit)",
         "C: his 16 to 20 delta: 16 delta, the first value (C4)",
         "C: his wing width follows his dollar risk ($5, widened to $6 for a $500 risk): his worked $6 wings with the price at 170 (shorts 180 / 160) kept as 6/170 of the price, the width quoted on both sides nearest 3.53% of BTC (C3; his even wings)",
         "I: his combo: out at 50% of the credit kept or at 21 days to expiry, whichever comes first (he offers either alone too, and the combo keeps both)",
         "C: no stop: out when the condor costs twice the credit; checked on the mid every minute (C5)",
         "C: 'price inside its previous high and low' has no lookback (a chart read by eye): no filter; one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1, C2)",
         "C: sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-60", "uXWpE55C6n8#0", "Options With Davis", "BTC", "BTC_OPT", C60,
        "BTC 30-day 16-delta short strangle: whenever flat, at 17:35 IST, on the expiry nearest 30 days (more than 22 days away) sell the call and put nearest 16 delta; out at 50% of the credit kept, when the loss reaches the margin the position blocked at entry, or 21 days before the expiry at the latest",
        ("A: taught on US stocks and ETFs: traded on BTC options, his neutral strangle, 50% target, 21-day exit and buying-power stop kept (C9)",
         "C: his 16 to 20 delta: 16 delta, the first value (C4); his bullish and bearish strangles need his view of the market: the neutral one is traded (C2)",
         "C: no expiry in this video: the listed expiry nearest 30 days, among those more than 22 days away (room for his 21-day exit) (C10)",
         "A: his 'initial buying power requirement' = the margin the desk blocks at entry (each sold leg's premium plus 1% of BTC's value): out when the loss reaches it",
         "C: he takes 50% on 'some' trades and lets the rest run to 21 days, with no rule for which: the 50% target on every one, a speaker's own target kept (C5); both checked on the mid every minute",
         "C: no entry day or time: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1); so his staggered exits of several strangles never arise",
         "C: his rolls of the untested side are not traded (C8)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-61", "9I0ZHsbGAjE#0", "Options With Davis", "BTC", "BTC_OPT", C61,
        "BTC 45-day put credit spread financing a put debit spread: whenever flat, at 17:35 IST, on the expiry nearest 45 days sell the put nearest 20 delta and buy the put 1.78% of BTC below it; buy a put and sell the one 0.71% of BTC below it, the bought put starting at the money and moved one strike further out at a time until the four legs are a credit; no stop, no target: held to expiry",
        ("A: taught on XSP (cash-settled mini-SPX options): traded on BTC options, his 45 days, 20-delta sold put, net credit and hold to expiry kept (C9)",
         "A: 'the 45 DTE' = the listed expiry nearest 45 days",
         "C: his credit spread width follows his dollar risk: his worked 525 / 515 (10 wide, XSP at 561) kept as a share of the price, the bought put the quoted strike nearest 1.78% of BTC below the sold one (C3)",
         "C: the debit spread's width is only in his worked trades: his final 554 / 550 (4 wide) kept as a share of the price, 0.71% of BTC (C3)",
         "I: the debit spread starts at the money and moves out of the money until the whole trade is a credit (his 'no risk to the upside'), at the mids; no trade when it would reach the credit spread's sold put",
         "E: no stop and no target: held to expiry ('holding to expiration does better than having a stop-loss')",
         "C: no entry day or time: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1)",
         "C: sized at 1% of the account on its worst loss at expiry (C14; his dollar risk sets only his width)")),
    Rec("DXB-62", "bWhPzzklndo#0", "Options Trading IQ", "BTC", "BTC_OPT", C62,
        "BTC 30-day monthly 15-delta iron condor with halfway alerts: whenever flat, at 17:35 IST, on the monthly (last-Friday) expiry nearest 30 days (more than 11 days away) sell the call and put nearest 15 delta and buy the call and put the same width beyond them, the width nearest 1.97% of BTC; out when BTC reaches halfway from its entry price to either sold strike, at 50% of the credit kept, or 10 days before the expiry",
        ("A: taught on Apple and SPY (US stock and ETF options): traded on BTC options, his 15 delta, monthly expiries, alerts and exits kept (C9)",
         "A: his 'main monthly expirations' = Delta's BTC monthlies (the last Friday), among those more than 11 days away (room for the 10-day exit)",
         "C: his 30 to 45 days, 50 to 75% of the credit and 10 to 14 days: the first values, the monthly nearest 30 days, 50% and 10 days before the expiry (C4)",
         "C: his 5-point wings on Apple (his worked 230 / 225 and 280 / 285, Apple near 254 by his halfway alert at 242) kept as a share of the price, the width quoted on both sides nearest 1.97% of BTC (C9; C4 for his 5 to 10 on ETFs)",
         "C: at his halfway alerts he would 'adjust or close' and never lets the price pass a sold strike: adjustments are not traded (C8), so the condor is closed when BTC reaches halfway from its price at the fill to either sold strike, checked on the index every minute",
         "C: 15 delta, not his support-and-resistance alternative (a chart read by eye) (C2)",
         "C: no entry day or trigger; his rangebound, low-volatility view is no filter: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1, C2)",
         "A: no event or liquidity filter: the desk has no earnings or economic calendar, and Delta's BTC options are the only BTC options it trades",
         "C: sized at 1% of the account on its worst loss at expiry (his own 1 to 2% on the maximum loss) (C14)")),
    Rec("DXB-63", "YCACBAsAp38#0", "Options Trading IQ", "BTC", "BTC_OPT", C63,
        "BTC 30-day 20-delta short put (cash-secured put): whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the put nearest 20 delta; out when it costs 50% of the credit (target) or twice the credit (stop); else held to expiry",
        ("A: taught on US stocks (Nvidia, Apple): traded on BTC options, his delta and days kept (C9)",
         "A: his cash-secured put is a short BTC put, margined as the desk margins a sold option (its premium plus 1% of BTC's value), not cash set aside for the coins",
         "C: his 20 to 30 delta and 30 to 45 days: the first values, 20 delta and the listed expiry nearest 30 days (C4); his 30-delta, 45-day '70% probability' trade is an example",
         "C: his 'IV high: 10 to 15 delta' has no level: the 20-delta baseline every time (C2)",
         "C: no exit in the video: out when the put costs 50% of the credit (target) or twice the credit (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: no entry day or time: one at a time, a new one at 17:35 IST whenever flat, just after Delta's 17:30 settlement (C1)",
         "C: no roll (C8)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
]


# ----- list4/part_C.py -----
# ── list 3, part C: US-taught structures on BTC, their missing rules completed by the coder (11 Dec 2026) ──────────
#
# COMPLETE_BRIEF3.md: list-2 videos read as incomplete, ambiguous or concept, completed under ONE fixed policy (C1-C14),
# the same for every book and never chosen to look good. Each book keeps what its speaker states (E: said, I: read
# from his worked trade) and the shared A rules above; every rule the coder filled is a `C:` in its record. Nothing here
# is tuned and nothing is backtested. These speakers teach US options (SPX, SPY, single stocks): their structures trade
# on Delta's BTC options (C9), a worked example's strikes kept as shares of its price (C3).

def _C_otm_delta(ch: Chain, exp: int, typ: str, d: float) -> str | None:
    """The quoted call or put nearest `d` delta, when it is out of the money (a call above BTC, a put below)."""
    sym = ch.pick_delta(exp, typ, d)
    if sym is None or ch.spot is None:
        return None
    k = parse(sym)[2]
    return sym if (k > ch.spot if typ == "C" else k < ch.spot) else None


def _C_otm_frac(ch: Chain, exp: int, typ: str, frac: float) -> str | None:
    """The quoted strike nearest `frac` of BTC out of the money (calls above, puts below), when it is out of the money."""
    if ch.spot is None:
        return None
    sym = nearest(ch, exp, typ, ch.spot * (1 + frac) if typ == "C" else ch.spot * (1 - frac))
    if sym is None:
        return None
    k = parse(sym)[2]
    return sym if (k > ch.spot if typ == "C" else k < ch.spot) else None


def _C_wing(ch: Chain, exp: int, sym: str | None, dist: float) -> str | None:
    """A sold leg's wing: the quoted strike of its type nearest `dist` points further out of the money than it (only
    strikes strictly beyond it count)."""
    if sym is None:
        return None
    typ, _, k, _ = parse(sym)
    return beyond(ch, exp, typ, sym, k + dist if typ == "C" else k - dist)


def _C_condor(sc: str | None, sp: str | None, lc: str | None, lp: str | None) -> list | None:
    """Sell the call sc and the put sp, buy the call lc and the put lp (None unless all four are quoted)."""
    if None in (sc, sp, lc, lp):
        return None
    return [(sc, -1, 1), (sp, -1, 1), (lc, 1, 1), (lp, 1, 1)]


class _C_Credit(Combo):
    """A list-3 credit structure: opened at ENTRY (IST) when flat, on the listed expiry nearest DTE days (the nearest on
    which its legs can be placed); bought back when it costs KEEP of the credit (target) or STOP_X of it (stop), checked
    on the mid at every minute; else held to expiry. Sized (C14) on its worst loss at expiry when covered, else as
    `Sized` sizes an uncovered structure: its loss under a 20% move of the price (40% beyond 8 days), never less than the
    desk's own risk."""
    ENTRY = 1735
    DTE: float = 30
    KEEP: float | None = 0.50
    STOP_X: float = 2.0

    def expiry(self, ctx):
        for e in expiries_by_days(ctx.ch, self.DTE, 1):
            if self.legs(ctx, e):
                return e
        return None

    def risk(self, p, ch):
        base = super().risk(p, ch)
        if max_loss(p.legs, ch.spot) is not None:
            return base
        exp0 = min(parse(x.sym)[3] for x in p.legs)          # Sized's rule (C14), the same numbers
        near, far = Sized.MOVE[self.und]
        m = near if exp0 - ch.t <= 8 * 86400 else far
        return max(base, stress_loss(p.legs, ch.spot, m) * CV[self.und])

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target = self.KEEP * c if self.KEEP is not None else None
        p.stop = self.STOP_X * c

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, self.KEEP, self.STOP_X)


# Bitcoin, taught on US options: Sasha the Options Coach (row 47)

class C65(_C_Credit):
    """ny2bFyNraQA (taught on US stocks): whenever flat, at 17:35 IST (C1), on the expiry nearest 17 days (C4: the
    first of his worked trades' 17 to 24 days) sell the put nearest 25 delta (his 'perfect spot', C3) and buy the put
    1/95 of BTC below it (his $1-wide 82/81 spread on the $95 stock, C3); out when the spread costs twice the credit
    (his 'risking one to make one') or 50% of it (C5); else held to expiry."""
    SETUP = "17-day 25-delta put credit spread"
    DTE, SHORT_D, WIDTH = 17, 0.25, 1 / 95

    def legs(self, ctx, exp):
        ch = ctx.ch
        sp = _C_otm_delta(ch, exp, "P", self.SHORT_D)
        lp = _C_wing(ch, exp, sp, self.WIDTH * ch.spot)
        return None if sp is None or lp is None else [(sp, -1, 1), (lp, 1, 1)]


class C66(_C_Credit):
    """aN-B0O2kuz4 (taught on SPX weeklies): every Friday at 17:35 IST (C1, a weekly book) on the expiry nearest 7 days
    sell the call and put nearest 20 delta (C4: the first of his 'between 20 and 10') and buy the strikes nearest 5% of
    BTC beyond each (C11); out when the loss reaches 250/285 of the credit (his $250 stop on a $285 credit) or the
    condor costs 50% of the credit (C5); else held to expiry; no staggered condors (C8)."""
    SETUP = "Friday 7-day 20-delta iron condor"
    DAYS, DTE, STOP_X, SHORT_D, WING = {4}, 7, 1 + 250 / 285, 0.20, 0.05

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_delta(ch, exp, "C", self.SHORT_D), _C_otm_delta(ch, exp, "P", self.SHORT_D)
        w = self.WING * ch.spot
        return _C_condor(sc, sp, _C_wing(ch, exp, sc, w), _C_wing(ch, exp, sp, w))


class C67(Combo):
    """xPlylS2iTzk (taught on US stocks): every day at 17:35 IST (C1, a daily book) on the next day's expiry (his 1 DTE)
    buy a call butterfly centred on the ATM strike (C4: the first of his 'at the money or a little bit out of the
    money'): sell 2 ATM calls, buy 1 call at the strike nearest 5% of BTC below and 1 nearest 5% above (C11); out when
    it is worth twice the debit (C6); no stop (his 'the most you can risk is what you paid ... let them expire'); else
    held to the 17:30 IST settlement."""
    SETUP = "17:35 1-DTE ATM call butterfly"
    ENTRY, WING, TP = 1735, 0.05, 1.0

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch = ctx.ch
        k = ch.atm_strike(exp)
        mid = ch.sym(exp, "C", k) if k is not None else None
        if mid is None:
            return None
        w = self.WING * ch.spot
        below = [(kk, s) for kk, s in ch.contracts(exp, "C") if kk < k]
        lo = min(below, key=lambda x: (abs(x[0] - (k - w)), x[0]))[1] if below else None
        hi = _C_wing(ch, exp, mid, w)
        return None if lo is None or hi is None else [(lo, 1, 1), (mid, -1, 2), (hi, 1, 1)]

    def on_open(self, p, ch):
        p.target = level(credit_of(p.legs), self.TP * max(-credit_of(p.legs), 0.0))

    def exit_why(self, ctx, p):
        pnl, d = ctx.pnl_points(), -p.entry_credit
        if pnl is not None and d > 0 and pnl >= self.TP * d:
            return "target"
        return None


# Bitcoin, taught on US options: Sky View Trading (row 32)

class C68(_C_Credit):
    """Eg8IyTPoaQY (taught on stocks): whenever flat, at 17:35 IST (C1), on the expiry nearest 30 days (C4: the first of
    his preferred 30 to 60) sell the call and put nearest 13 delta (his 13% probability in the money, C3) and buy the
    strikes nearest 5/75 of BTC beyond each (his 5-point wings, on stock XYZ at $75, C3); out at 50% / 200% of the
    credit (C5); else held to expiry."""
    SETUP = "30-day 13-delta iron condor, 6.7% wings"
    DTE, SHORT_D, WING = 30, 0.13, 5 / 75

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_delta(ch, exp, "C", self.SHORT_D), _C_otm_delta(ch, exp, "P", self.SHORT_D)
        w = self.WING * ch.spot
        return _C_condor(sc, sp, _C_wing(ch, exp, sc, w), _C_wing(ch, exp, sp, w))


class C69(_C_Credit):
    """MMYZeJHT_e0 (taught on stocks): whenever flat, at 17:35 IST (C1), on the expiry nearest 30 days (C4: the first of
    his examples' 30 and 38 days) sell the call and put nearest 16 delta (his 16% probability in the money, C3); out at
    50% / 200% of the credit (C5); else held to expiry."""
    SETUP = "30-day 16-delta short strangle"
    DTE, SHORT_D = 30, 0.16

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_delta(ch, exp, "C", self.SHORT_D), _C_otm_delta(ch, exp, "P", self.SHORT_D)
        return None if sc is None or sp is None else [(sc, -1, 1), (sp, -1, 1)]


# Bitcoin, taught on US options: The Options Industry Council (row 36)

class C70(_C_Credit):
    """2LqHVUwralQ (a worked example on a stock): whenever flat, at 17:35 IST (C1), on the expiry nearest 28 days (his
    example's) sell the call and put nearest 2.5/87.5 (2.86%) of BTC away and buy the strikes nearest 7.5/87.5 (8.57%)
    away (his 85/80 puts and 90/95 calls on the $87.50 stock, C3); out at 50% / 200% of the credit (C5); else held to
    expiry."""
    SETUP = "28-day 2.9% / 8.6% iron condor"
    DTE, SHORT, LONG = 28, 2.5 / 87.5, 7.5 / 87.5

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_frac(ch, exp, "C", self.SHORT), _C_otm_frac(ch, exp, "P", self.SHORT)
        lc = beyond(ch, exp, "C", sc, ch.spot * (1 + self.LONG)) if sc else None
        lp = beyond(ch, exp, "P", sp, ch.spot * (1 - self.LONG)) if sp else None
        return _C_condor(sc, sp, lc, lp)


# Bitcoin, taught on US options: InTheMoney (row 35)

class C71(_C_Credit):
    """NWEcOwKMyhs (taught on SPY): whenever flat, at 17:35 IST (C1; his chart read is no filter, C2), on the expiry
    nearest 30 days (his 'within a month or a little bit over') sell the call and put nearest 6/288 (2.08%) of BTC
    away (his 294 call and 282 put either side of his range's middle, 288, C3) and buy the next listed strike beyond
    each (his 'one strike further out'); out at 50% / 200% of the credit (C5); else held to expiry."""
    SETUP = "30-day 2.1% iron condor, next-strike wings"
    DTE, SHORT = 30, 6 / 288

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_frac(ch, exp, "C", self.SHORT), _C_otm_frac(ch, exp, "P", self.SHORT)
        lc = next_out(ch, exp, "C", sc) if sc else None
        lp = next_out(ch, exp, "P", sp) if sp else None
        return _C_condor(sc, sp, lc, lp)


# Bitcoin, taught on SPX same-day options: Aeromir (row 45)

class C72(Combo):
    """K0nfhVjzzFQ (John Einar's Breakeven Iron Condor, taught on SPX same-day options): every day at 11:00 IST (C12) on
    today's expiry sell the call and put nearest 5 delta (C4: the first of his 5-15) and buy the strikes nearest 25/4130
    of BTC beyond each (his 25-point wings on SPX near 4,130, C3). A side (its sold and bought leg) is bought back when
    its spread costs the condor's credit less 5/210 of it (his stop 5 cents under a $2.10 fill, C4), the other side
    kept with its own stop; the whole condor bought back when it costs 35/210 of the credit (his 35-cent closing order)
    while all four legs are open; else held to the 17:30 IST settlement (C12)."""
    SETUP = "11:00 0DTE 5-delta breakeven iron condor"
    ENTRY, SHORT_D, WING = 1100, 0.05, 25 / 4130
    SIDE_STOP, LEFT = 1 - 0.05 / 2.10, 0.35 / 2.10

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_delta(ch, exp, "C", self.SHORT_D), _C_otm_delta(ch, exp, "P", self.SHORT_D)
        w = self.WING * ch.spot
        return _C_condor(sc, sp, _C_wing(ch, exp, sc, w), _C_wing(ch, exp, sp, w))

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = self.LEFT * c, self.SIDE_STOP * c       # the stop: one side's spread price
        p.info["side_stop"] = round(self.SIDE_STOP * c, 4)

    def manage(self, ctx, p):
        c = p.entry_credit
        if c <= 0:
            return
        if len(p.open_legs()) == 4:
            v = buyback(ctx)
            if v is not None and v <= self.LEFT * c:
                ctx.close("target")
                return
        for typ in ("C", "P"):
            idx = [i for i, x in enumerate(p.legs) if x.open and typ_of(x.sym) == typ]
            if len(idx) != 2:
                continue
            mids = [ctx.mid(p.legs[i].sym) for i in idx]
            if None in mids:
                continue
            side = -sum(p.legs[i].side * m for i, m in zip(idx, mids))       # what the side costs to buy back
            if side >= self.SIDE_STOP * c:
                ctx.close("stop", idx)


# Bitcoin, taught on SPX same-day options: Outlier Trading (row 34)

class C73(_C_Credit):
    """LIItjS6pXQI (taught on SPX same-day options): every day at 11:00 IST (C12) on today's expiry sell the call and put
    nearest 25 delta (his 'typically around 25 delta', within 10 to 35); out when the pair costs 50% of the credit
    (target) or twice it (stop) (C5); else held to the 17:30 IST settlement."""
    SETUP = "11:00 0DTE 25-delta short strangle"
    ENTRY, SHORT_D = 1100, 0.25

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch = ctx.ch
        sc, sp = _C_otm_delta(ch, exp, "C", self.SHORT_D), _C_otm_delta(ch, exp, "P", self.SHORT_D)
        return None if sc is None or sp is None else [(sc, -1, 1), (sp, -1, 1)]


R3_C = [
    Rec("DXB-65", "ny2bFyNraQA#0", "Sasha the Options Coach", "BTC", "BTC_OPT", C65,
        "BTC 17-day 25-delta put credit spread: whenever flat, at 17:35 IST, on the expiry nearest 17 days sell the put nearest 25 delta and buy the put 1.05% of BTC below it; out when the spread costs twice the credit (stop) or 50% of it (target); else held to expiry",
        ("A: taught on US stock options (a $95 stock, CRM, Caterpillar): traded on BTC options, his delta kept (C9)",
         "C: the 'perfect spot' (a credit about equal to the loss at the break-even) is judged by eye on his P&L graph: the 25 delta he reads off it stands for it (C3)",
         "C: the width only in his worked trades ($1 on the $95 stock; $5 on Caterpillar, whose price he does not say): his recommended 82/81 spread on the $95 stock kept as 1/95 of the price: the bought put is the listed strike nearest 1.05% of BTC below the sold one (C3)",
         "C: days only in his worked trades (Caterpillar 17, CRM 24): the listed expiry nearest 17 days, the first value of that range (C4)",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "I: the stop is his 'risking one to make one': out when the loss equals the credit (the spread costs twice it)",
         "C: no target: out when the spread costs 50% of the credit; both checked on the mid every minute; else held to expiry (C5)",
         "C: no adjustment or roll (C8); sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-66", "aN-B0O2kuz4#0", "Sasha the Options Coach", "BTC", "BTC_OPT", C66,
        "BTC weekly 20-delta iron condor: every Friday at 17:35 IST on the expiry nearest 7 days sell the call and put nearest 20 delta and buy the strikes 5% of BTC beyond each; out when the loss reaches 250/285 of the credit (stop) or the condor costs 50% of it (target); else held to expiry",
        ("A: taught on SPX weekly options: his 7 days, delta and stop (as a share of his credit) kept (C9)",
         "C: his 'somewhere between 20 and 10' delta: 20, the first value he gives (C4)",
         "C: no wing width (his example gives only a $285 credit on $715 risk, not SPX's level): each wing the listed strike nearest 5% of BTC beyond its sold strike (C11)",
         "C: no weekday or time for this weekly book: every Friday at 17:35 IST, just after Delta's weekly settlement, on the expiry nearest 7 days (C1)",
         "A: his stop 'around 250' dollars on his example's $285 credit, kept as a share of it: out when the loss reaches 250/285 (88%) of the credit, the condor costing 1.88 times it",
         "C: no fixed target (he lets it expire or takes 8-10% early, by judgement): out when the condor costs 50% of the credit; both checked on the mid every minute; else held to expiry (C5)",
         "C: his optional staggered condors at 14, 21 and 28 days are not traded: one at a time (C8)",
         "C: sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-67", "xPlylS2iTzk#0", "Sasha the Options Coach", "BTC", "BTC_OPT", C67,
        "BTC 1-DTE ATM call butterfly: every day at 17:35 IST on the next day's expiry sell 2 ATM calls and buy the calls nearest 5% of BTC below and above; out when it is worth twice the debit; no stop; else held to the 17:30 IST settlement",
        ("A: taught on US stock options (Tesla, CRM, AMD): traded on BTC options (C9)",
         "E: his 1 DTE: the next day's expiry",
         "C: no entry time (he sets it up after the close): every day at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: his centre 'at the money or a little bit out of the money': the ATM strike, the first value (C4); calls, as in all his examples; his slightly bullish Tesla chart is no filter (C2)",
         "C: no wing width (his CRM fly is $2.50 wide, but no CRM price is said): each wing the listed call nearest 5% of BTC from the centre (C11)",
         "E: no stop: 'the most you can risk is what you paid for it ... let them expire'",
         "C: no target: out when the butterfly is worth twice the debit, checked on the mid every minute; else held to the 17:30 IST settlement (C6)",
         "A: his $25-45 per butterfly is the size of a US contract, not a rule the BTC desk can use: units sized at 1% of the account on the debit (C14)")),
    Rec("DXB-68", "Eg8IyTPoaQY#0", "Sky View Trading", "BTC", "BTC_OPT", C68,
        "BTC 30-day 13-delta iron condor: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put nearest 13 delta and buy the strikes 6.67% of BTC beyond each; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry",
        ("A: taught on US stock options (stock XYZ, Tesla): traded on BTC options (C9)",
         "C: read as a concept video; the structure from his Tesla order: short strikes at a 13% probability in the money = the call and put nearest 13 delta (C3)",
         "C: his 5-point wings, priced only on stock XYZ at $75 (his Tesla screen shows no price): 5/75 (6.67%) of BTC beyond each sold strike, the listed strike nearest that (C3)",
         "C: his preferred 30 to 60 days (his Tesla trade: 30): the listed expiry nearest 30 days, the first value (C4)",
         "C: no entry day or time; his neutral view is no filter: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1, C2)",
         "C: no exit (buy it back near zero or let it expire, 'the choice is yours'): out when the condor costs 50% of the credit (target) or twice it (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: not his variation with the sold strikes moved in for more credit (an option with no rule); no adjustment (C8); sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-69", "MMYZeJHT_e0#0", "Sky View Trading", "BTC", "BTC_OPT", C69,
        "BTC 30-day 16-delta short strangle: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put nearest 16 delta; out when the pair costs 50% of the credit (target) or twice it (stop); else held to expiry",
        ("A: taught on US stock options (stock XYZ, Netflix): traded on BTC options (C9)",
         "C: read as a concept video; the structure from his Netflix order: strikes at a 16% probability in the money (his 'starting point') = the call and put nearest 16 delta (C3)",
         "C: days only in his examples (stock XYZ 'call it 30 days', Netflix 38): the listed expiry nearest 30 days, the first value (C4)",
         "C: no entry day or time; his sideways view is no filter: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1, C2)",
         "C: no exit or stop: out when the strangle costs 50% of the credit (target) or twice it (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: no adjustment (C8); sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-70", "2LqHVUwralQ#0", "The Options Industry Council (OIC)", "BTC", "BTC_OPT", C70,
        "BTC 28-day iron condor from OIC's worked example: whenever flat, at 17:35 IST, on the expiry nearest 28 days sell the call and put 2.86% of BTC away and buy the ones 8.57% away; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry",
        ("A: an explainer's worked example on a stock: traded on BTC options (C9)",
         "C: strikes only in his worked example (stock at 87.50: 80/85 puts, 90/95 calls) kept as shares of 87.50: the sold call and put nearest 2.86% of BTC away, the bought ones nearest 8.57% (C3)",
         "I: his example's 28 days: the listed expiry nearest 28 days",
         "C: no entry day or time; his neutral forecast is no filter: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1, C2)",
         "C: no exit: out when the condor costs 50% of the credit (target) or twice it (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: no adjustment (C8); sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-71", "NWEcOwKMyhs#0", "InTheMoney", "BTC", "BTC_OPT", C71,
        "BTC 30-day 2.1% iron condor: whenever flat, at 17:35 IST, on the expiry nearest 30 days sell the call and put 2.08% of BTC away and buy the next listed strike beyond each; out when the condor costs 50% of the credit (target) or twice it (stop); else held to expiry",
        ("A: taught on SPY options: traded on BTC options (C9)",
         "C: his sold strikes by eye at the chart's resistance and support (SPY 294 call, 282 put) kept as shares of the price, SPY taken at the middle of that range, 288 (he does not say it): the call and put nearest 2.08% of BTC away (C3); his chart read is no filter (C2)",
         "E: the bought call and put 'one strike further out of the money' (his 295 and 281): the next listed strike beyond each sold one; the dollar more he then adds for credit (296 and 280, the order he sends) is his option, not used (C4: the first)",
         "E: about a month to expiry ('within a month or a little bit over a month'): the listed expiry nearest 30 days (C10's default too)",
         "C: no entry day or time: whenever flat, at 17:35 IST, just after Delta's 17:30 settlement (C1)",
         "C: no exit ('buy to close at any point'): out when the condor costs 50% of the credit (target) or twice it (stop), checked on the mid every minute; else held to expiry (C5)",
         "C: no adjustment (C8); sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-72", "K0nfhVjzzFQ#0", "Aeromir", "BTC", "BTC_OPT", C72,
        "BTC 0DTE breakeven iron condor: every day at 11:00 IST on today's expiry sell the call and put nearest 5 delta and buy the strikes 0.61% of BTC beyond each; a side is bought back when its spread costs 97.6% of the condor's credit, the other side kept; the whole condor out when it costs 1/6 of the credit; else held to the 17:30 IST settlement",
        ("A: taught on SPX same-day options (John Einar's Breakeven Iron Condor): traded on today's BTC expiry, his deltas and shares of the credit kept (C9)",
         "I: same-day options: 'a day trading strategy', with more trades now that SPX lists five expiries a week (the description: SPX 0DTE)",
         "C: his short legs 'between 5 and 15 delta': the call and put nearest 5 delta, the first value (C4); not his pick among them by a spread price near $1, a choice on his sheet",
         "C: the wing width only in his worked trade (4045/4070 puts, 4190/4215 calls: 25 points) kept as a share of SPX, taken at 4,130 between his sold strikes (he does not say it): the listed strikes nearest 0.61% of BTC beyond each sold one (C3)",
         "C: his stop on each side 'five or ten cents below the fill price' of the condor: 5 cents, the first value (C4), kept as a share of his $2.10 fill: a side (its sold and bought leg) is bought back when its spread costs 97.6% of the condor's credit; the other side stays on with its own stop (E: 'take the whole side off')",
         "I: the whole condor bought back when it costs 35/210 of the credit (his 35-cent closing order on a $2.10 fill), while all four legs are open",
         "C: no entry time (John's ~3 trades a day have no clock): one a day at 11:00 IST, 6.5 h before the 17:30 expiry (C12); no re-entry (C8)",
         "C: no time exit ('you can close it later in the day if you want to'): held to the 17:30 IST settlement (C12)",
         "C: sized at 1% of the account on its worst loss at expiry (C14)")),
    Rec("DXB-73", "LIItjS6pXQI#0", "Outlier Trading", "BTC", "BTC_OPT", C73,
        "BTC 0DTE 25-delta short strangle: every day at 11:00 IST on today's expiry sell the call and put nearest 25 delta; out when the pair costs 50% of the credit (target) or twice it (stop); else held to the 17:30 IST settlement",
        ("A: taught on SPX same-day options: traded on today's BTC expiry, his delta kept (C9)",
         "E: his 'typically around 25 delta' (within his 10 to 35): the call and put nearest 25 delta",
         "C: no entry time ('at different points throughout the day', by his volatility sampling): one a day at 11:00 IST, 6.5 h before the 17:30 expiry (C12); his sampling is no filter (C2)",
         "A: the strangle without the wings he 'very often' adds (no width or rule given for them)",
         "C: no exit or stop: out when the strangle costs 50% of the credit (target) or twice it (stop), checked on the mid every minute; else held to the 17:30 IST settlement (C5, C12)",
         "C: no adjustment or re-entry (C8); sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
]


# ----- list4/part_D.py -----
# ── list 4, part D: remaining List 2 Crypto, US/GLD & Gold options completed by the coder (11 Dec 2026) ──────────
#
# COMPLETE_BRIEF3.md / CODE_BRIEF_L3.md: List 2 videos from CoinSwitch, HavenArk, Ganesh Sharma, Option Prophets,
# OptionStrat, Option Alpha, Schwab Network, Prosper Trading Academy, Option Pit and Trading & Investing 1M+, completed
# under one fixed policy (C1-C14) and put-call parity (P1-P2 for spot + option positions).
# Not built from these rows (catalogue/coder3.json says why):
# - 7vhQ9Ksd6KI (Option Pit: one discretionary stock trade, which the policy does not build)
# - BphnSQeI4RI (NavigationTrading exit-only 40% condor lesson: no entry or strikes)
# - tqe4kNnQRGc (Options Trading IQ exit-only lesson: no strike, delta or width)
# - 66ld8_z58DY, fh5FQ5ETEOY (OptionStrat GLD condor follow-up adjustment and close-out reviews)
# - p8EASNS1fYs (OptionStrat GLD BWB: no strikes or ratios stated)


def _D_bs_put(s: float, k: float, tau: float, iv: float | None) -> float:
    """Black-Scholes value of a put with no rates (bs_call + put-call parity k - s)."""
    return bs_call(s, k, tau, iv) + k - s


def _D_weekly_expiry(ch: Chain, min_s: int = 0) -> int | None:
    """First Friday settlement still ahead by min_s."""
    for e in ch.expiries(min_s):
        if datetime.fromtimestamp(e, UTC).weekday() == 4:
            return e
    return None


def _D_monthly_expiry(ch: Chain, min_s: int = 0) -> int | None:
    """First last-Friday-of-the-month settlement still ahead by min_s."""
    for e in ch.expiries(min_s):
        d = datetime.fromtimestamp(e, UTC)
        if d.weekday() == 4 and (d + timedelta(days=7)).month != d.month:
            return e
    return None


def _D_one_r(ctx: Ctx, p: Position, und: str) -> bool:
    """C7 stop: loss at mid reaches the position's sized risk (1 R)."""
    pnl = ctx.pnl_points()
    return pnl is not None and p.risk > 0 and pnl * CV[und] <= -p.risk


def _D_c5_exit(ctx: Ctx, p: Position, keep: float | None, stop_x: float | None) -> str | None:
    """C5 credit-structure exits checked every minute at mid: close when cost <= keep * credit or >= stop_x * credit."""
    c = credit_of(p.legs)
    v = ctx.open_value()
    if c <= 0 or v is None:
        return None
    cost = -v
    if keep is not None and cost <= keep * c:
        return "target"
    if stop_x is not None and cost >= stop_x * c:
        return "stop"
    return None


def _D_c6_exit(ctx: Ctx, p: Position, tp_x: float = 2.0, sl_x: float = 0.5) -> str | None:
    """C6 debit-structure exits checked every minute at mid: close at tp_x * debit or sl_x * debit."""
    debit = -credit_of(p.legs)
    v = ctx.open_value()
    if debit <= 0 or v is None:
        return None
    if v >= tp_x * debit:
        return "target"
    if v <= sl_x * debit:
        return "stop"
    return None


class _D_Book(Combo):
    """Part D base: requires quoted expiries ahead and checks clock once quotes exist."""
    ENTRY = 1735

    def can_enter(self, ctx):
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx)


class _D_C5(_D_Book):
    """Credit structure with C5 exits (target keep * credit, stop stop_x * credit) and Sized risk."""
    KEEP: float | None = 0.50
    STOP_X: float | None = 2.0

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target = self.KEEP * c if self.KEEP is not None and c > 0 else None
        p.stop = self.STOP_X * c if self.STOP_X is not None and c > 0 else None

    def exit_why(self, ctx, p):
        return _D_c5_exit(ctx, p, self.KEEP, self.STOP_X)


class _D_C6(_D_Book):
    """Debit structure with C6 exits (target TP_X * debit, stop SL_X * debit) and Sized risk."""
    TP_X: float = 2.0
    SL_X: float = 0.5

    def on_open(self, p, ch):
        d = -credit_of(p.legs)
        p.target = self.TP_X * d if d > 0 else None
        p.stop = self.SL_X * d if self.SL_X is not None and d > 0 else None

    def exit_why(self, ctx, p):
        return _D_c6_exit(ctx, p, self.TP_X, self.SL_X)


def _D_ichimoku_trend(bars: list) -> str | None:
    """1h Ichimoku trend: 'up' if last close is above Tenkan(9), Kijun(26) and both current cloud spans (26 bars back);
    'down' if below all four; None while warming up."""
    if len(bars) < 78:
        return None

    def hl(seg):
        return (max(b[2] for b in seg) + min(b[3] for b in seg)) / 2

    def span_at(idx: int) -> tuple[float, float]:
        sub = bars[:idx + 1]
        t9 = hl(sub[-9:])
        k26 = hl(sub[-26:])
        sa = (t9 + k26) / 2
        sb = hl(sub[-52:])
        return sa, sb

    t_now, k_now = hl(bars[-9:]), hl(bars[-26:])
    sa_now, sb_now = span_at(len(bars) - 27)
    c = bars[-1][4]
    if c > max(t_now, k_now, sa_now, sb_now):
        return "up"
    if c < min(t_now, k_now, sa_now, sb_now):
        return "down"
    return None


def _D_daily_cpr(bars_1h: list, t: int) -> tuple[float, float] | None:
    """Prior UTC day's CPR (bottom, top) from 1h bars."""
    cur_day = (t // 86400) * 86400
    prev = [b for b in bars_1h if cur_day - 86400 <= b[0] < cur_day]
    if not prev or bars_1h[0][0] > cur_day - 86400:
        return None
    hi, lo, cl = max(b[2] for b in prev), min(b[3] for b in prev), prev[-1][4]
    p = (hi + lo + cl) / 3
    bc = (hi + lo) / 2
    tc = 2 * p - bc
    return min(bc, tc), max(bc, tc)


def _D_best_calendar_diag(legs: list, short_exp: int, iv_long: float | None, t_end: int) -> float | None:
    """Best possible payoff at short_exp settlement, valuing later-exp legs via Black-Scholes at entry mark IV."""
    long_calls = sum(x.side * x.ratio for x in legs if parse(x.sym)[3] > short_exp and parse(x.sym)[0] == "C")
    long_puts = sum(x.side * x.ratio for x in legs if parse(x.sym)[3] > short_exp and parse(x.sym)[0] == "P")
    if long_calls > 0 and long_puts <= 0:
        # unbounded upside only when net call ratio > 0 across expiries
        net_calls = sum(x.side * x.ratio for x in legs if parse(x.sym)[0] == "C")
        if net_calls > 0:
            return None
    ks = sorted({parse(x.sym)[2] for x in legs})
    lo = min(ks) * 0.6
    hi = max(ks) * 1.6
    best = None
    for i in range(41):
        s = lo + (hi - lo) * i / 40
        tot = 0.0
        for x in legs:
            if x.entry_px is None:
                continue
            typ, _, k, exp = parse(x.sym)
            if exp <= short_exp:
                val = intrinsic(x.sym, s)
            else:
                tau = max(exp - t_end, 0) / (365 * 86400)
                val = bs_call(s, k, tau, iv_long) if typ == "C" else _D_bs_put(s, k, tau, iv_long)
            tot += x.side * x.ratio * (val - x.entry_px)
        best = tot if best is None else max(best, tot)
    return best if best is not None and best > 0 else None


# Row 43: Option Pit (US NKE diagonal call spread -> BTC_OPT)

# Row 3: CoinSwitch BTC weekly short strangle

class C74(Sized, _D_C5):
    """GHBUDaJhmVI (CoinSwitch): every Friday at 17:35 IST on the next weekly expiry (nearest 7 days), sell the put
    nearest 88/97 of BTC (-9.28%) and call nearest 121/97 of BTC (+24.74%); out at 50% of credit or 2x credit (C5)."""
    SETUP = "Friday weekly worked-ratio short strangle"
    DAYS, DTE = {4}, 7
    PUT_R, CALL_R = 88.0 / 97.0, 121.0 / 97.0

    def expiry(self, ctx):
        return _D_weekly_expiry(ctx.ch, 5 * 86400) or (expiries_by_days(ctx.ch, self.DTE, 1) or [None])[0]

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sp = near_level(ch, exp, "P", s * self.PUT_R, 0.25 * (1.0 - self.PUT_R) * s)
        sc = near_level(ch, exp, "C", s * self.CALL_R, 0.25 * (self.CALL_R - 1.0) * s)
        if sp is None or sc is None or parse(sp)[2] >= s or parse(sc)[2] <= s:
            return None
        return [(sp, -1, 1), (sc, -1, 1)]


# Row 3: CoinSwitch BTC daily CPR + 1h Ichimoku 1d option sell

class C75(Sized, _D_C5):
    """s83fy0ZNHc0 (CoinSwitch): on a 15m close outside the prior UTC day's CPR agreeing with the 1h Ichimoku cloud
    trend (above cloud/Tenkan/Kijun = up -> sell tomorrow's +0.73% OTM put; below = down -> sell +0.73% OTM call); out
    at 50% of credit or 2x credit (C5)."""
    SETUP = "daily CPR + 1h Ichimoku 1d short option"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1h", "bars": 120, "ohlc": True}
    ENTRY = None
    KEEP_1H, KEEP_15M = 120, 4
    OTM_R = 700.0 / 96000.0

    def _update_bars(self, ctx: Ctx, key: str, width: int, keep: int) -> bool:
        s, px = ctx.s, ctx.spot
        start = (ctx.t // width) * width
        cur_k = f"{key}_cur"
        cur = s.get(cur_k)
        done = False
        if cur is not None and start > cur[0]:
            h = s.setdefault(key, [])
            if not h or h[-1][0] < cur[0]:
                h.append(cur)
                del h[:-keep]
            cur, done = None, True
        if cur is None:
            s[cur_k] = [start, px, px, px, px]
        else:
            cur[2], cur[3], cur[4] = max(cur[2], px), min(cur[3], px), px
        return done

    def can_enter(self, ctx):
        if not bool(ctx.ch.expiries(60)) or ctx.s.get("m15_done") is not True:
            return False
        return True

    def on_snap(self, ctx):
        self._update_bars(ctx, "h", 3600, self.KEEP_1H)
        ctx.s["m15_done"] = self._update_bars(ctx, "m15", 900, self.KEEP_15M)
        super().on_snap(ctx)

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        h1 = ctx.s.get("h") or []
        m15 = ctx.s.get("m15") or []
        cpr = _D_daily_cpr(h1, ctx.t)
        trend = _D_ichimoku_trend(h1)
        if cpr is None or trend is None or not m15:
            ctx.eng.note("CPR / Ichimoku warming up")
            return None
        lo, hi = cpr
        c15 = m15[-1][4]
        ch, s = ctx.ch, ctx.spot
        if trend == "down" and c15 < lo:
            sc = beyond(ch, exp, "C", ch.pick_atm(exp, "C"), s * (1 + self.OTM_R)) if ch.pick_atm(exp, "C") else near_level(ch, exp, "C", s * (1 + self.OTM_R), 0.01 * s)
            if sc is None or parse(sc)[2] <= s:
                return None
            return [(sc, -1, 1)]
        if trend == "up" and c15 > hi:
            sp = near_level(ch, exp, "P", s * (1 - self.OTM_R), 0.01 * s)
            if sp is None or parse(sp)[2] >= s:
                return None
            return [(sp, -1, 1)]
        ctx.eng.note("checklist not met: CPR / Ichimoku")
        return None


# Row 5: HavenArk Academy weekly BTC short strangle

class C76(Sized, _D_C5):
    """Xoin6UW5Kh8 (HavenArk): every Friday at 17:35 IST on the next weekly Friday expiry, sell the OTM call and put
    nearest 0.04 delta (his 0.02-0.04 OTM delta screen); combined stop when loss reaches 2x credit (risking 4% to make
    2%, i.e., cost 3x credit); else held to Friday expiry."""
    SETUP = "Friday 0.04-delta short strangle, 2:1 stop"
    DAYS, DTE, DELTA = {4}, 7, 0.04
    KEEP, STOP_X = None, 3.0

    def expiry(self, ctx):
        return _D_weekly_expiry(ctx.ch, 5 * 86400) or (expiries_by_days(ctx.ch, self.DTE, 1) or [None])[0]

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc, sp = ch.pick_delta(exp, "C", self.DELTA), ch.pick_delta(exp, "P", self.DELTA)
        if sc is None or sp is None or parse(sc)[2] <= s or parse(sp)[2] >= s:
            return None
        return [(sc, -1, 1), (sp, -1, 1)]


# Row 15: Option Prophets daily ETH long strangle -> BTC_OPT

class C77(Sized, _D_C6):
    """dTgNrTcB2Rk (Option Prophets): every day at 17:35 IST on tomorrow's expiry, buy put at 2050/2075 (-1.20%) and
    call at 2125/2075 (+2.41%); out at 2x debit or 0.5x debit (C6); else expiry."""
    SETUP = "daily worked-ratio long strangle"
    PUT_R, CALL_R = 2050.0 / 2075.0, 2125.0 / 2075.0

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        lp = near_level(ch, exp, "P", s * self.PUT_R, 0.02 * s)
        lc = near_level(ch, exp, "C", s * self.CALL_R, 0.02 * s)
        if lp is None or lc is None:
            return None
        return [(lp, 1, 1), (lc, 1, 1)]


# Row 15: Option Prophets weekly BTC long strangle

class C78(Sized, _D_C6):
    """LTIfQBqz8hw (Option Prophets): every Friday at 17:35 IST on the weekly expiry nearest 7 days, buy call at 82/78.5
    (+4.46%) and put at 74/78.5 (-5.73%); out at 2x debit or 0.5x debit (C6); else expiry."""
    SETUP = "weekly 6% corridor long strangle"
    DAYS, DTE = {4}, 7
    CALL_R, PUT_R = 82.0 / 78.5, 74.0 / 78.5

    def expiry(self, ctx):
        return _D_weekly_expiry(ctx.ch, 5 * 86400) or (expiries_by_days(ctx.ch, self.DTE, 1) or [None])[0]

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        lc = near_level(ch, exp, "C", s * self.CALL_R, 0.03 * s)
        lp = near_level(ch, exp, "P", s * self.PUT_R, 0.03 * s)
        if lc is None or lp is None:
            return None
        return [(lc, 1, 1), (lp, 1, 1)]


# Row 15: Option Prophets Friday iron condor -> BTC_OPT

class C79(Sized, _D_C5):
    """snbAR8NttkA (Option Prophets): every Friday at 17:35 IST on tomorrow's expiry, sell put 2450/2495 (-1.80%), buy
    put 2400/2495 (-3.81%), sell call 2540/2495 (+1.80%), buy call 2600/2495 (+4.21%); out at 50% credit / 2x credit (C5)."""
    SETUP = "Friday next-day iron condor"
    DAYS = {4}
    SP, LP, SC, LC = 2450.0 / 2495.0, 2400.0 / 2495.0, 2540.0 / 2495.0, 2600.0 / 2495.0

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sp = near_level(ch, exp, "P", s * self.SP, 0.015 * s)
        lp = beyond(ch, exp, "P", sp, s * self.LP) if sp else None
        sc = near_level(ch, exp, "C", s * self.SC, 0.015 * s)
        lc = beyond(ch, exp, "C", sc, s * self.LC) if sc else None
        if None in (sp, lp, sc, lc):
            return None
        return [(sp, -1, 1), (lp, 1, 1), (sc, -1, 1), (lc, 1, 1)]


# Row 4: Ganesh Sharma covered call (put-call parity P1)

class C91(Sized, _D_C5):
    """lHG0MWZBrog (Ganesh Sharma, put-call parity P1): spot BTC + short call at 83.2/80.7 (+3.10%) on ~28d expiry ->
    short ITM/ATM put at 1.0310 * BTC on expiry nearest 28 days; out at 50% credit or 2x credit (C5); else expiry."""
    SETUP = "28d covered call (parity short put)"
    DTE, CALL_R = 28, 83.2 / 80.7

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, self.DTE, 1)
        return e[0] if e else None

    def legs(self, ctx, exp):
        sp = near_level(ctx.ch, exp, "P", ctx.spot * self.CALL_R, 0.03 * ctx.spot)
        return None if sp is None else [(sp, -1, 1)]


# Row 4: Ganesh Sharma zero-cost collar (put-call parity P2)

class C92(Sized, _D_C5):
    """QbqiEKjx_J4 (Ganesh Sharma, put-call parity P2): long spot + short call 83.2/78.4 (+6.12%) + OTM long put
    matching call premium on 30d expiry -> bull put spread (sell put at 1.0612 * spot, buy lower OTM put matching call
    mid); out at 50% credit / 2x credit (C5); else expiry."""
    SETUP = "30d zero-cost collar (parity bull put spread)"
    DTE, CALL_R = 30, 83.2 / 78.4

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, self.DTE, 1)
        return e[0] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        k_call_sym = nearest(ch, exp, "C", s * self.CALL_R)
        cmid = ch.mid(k_call_sym) if k_call_sym else None
        sp = near_level(ch, exp, "P", s * self.CALL_R, 0.03 * s)
        if sp is None or cmid is None:
            return None
        k_sp = parse(sp)[2]
        cands = [(abs(ch.mid(sy) - cmid), k, sy) for k, sy in ch.contracts(exp, "P")
                 if k < k_sp and ch.mid(sy) is not None]
        if not cands:
            return None
        lp = min(cands)[2]
        return [(sp, -1, 1), (lp, 1, 1)]


# Row 40: Trading & Investing 1M+ / Rohit Yadav monthly short strangle

class C93(Sized, _D_C5):
    """b18NrFsWl98 (Trading & Investing 1M+): whenever flat at 17:35 IST, on monthly expiry nearest 30 days sell call at
    265/260 (+1.92%) and put at 255/260 (-1.92%); out at 50% credit or 2x credit (C5); else expiry."""
    SETUP = "monthly 1.92% fair-value short strangle"
    DTE, CALL_R, PUT_R = 30, 265.0 / 260.0, 255.0 / 260.0

    def expiry(self, ctx):
        return _D_monthly_expiry(ctx.ch, 15 * 86400) or (expiries_by_days(ctx.ch, self.DTE, 1) or [None])[0]

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc = near_level(ch, exp, "C", s * self.CALL_R, 0.02 * s)
        sp = near_level(ch, exp, "P", s * self.PUT_R, 0.02 * s)
        if sc is None or sp is None or parse(sc)[2] <= s or parse(sp)[2] >= s:
            return None
        return [(sc, -1, 1), (sp, -1, 1)]


# Row 15 (Gold): Option Prophets Gold weekly long strangle -> XAUT_OPT

def _D_xaut_scale(ch: Chain, exp: int, dte_taught: float) -> float:
    """Scale multi-day gold/GLD moneyness to Delta's 1-2d XAUT expiry by sqrt(T_listed / T_taught)."""
    dd = max((exp - ch.t) / 86400.0, 0.10)
    return math.sqrt(min(1.0, dd / max(dte_taught, 0.5)))


class G06(Sized, _D_C6):
    """dbi020qDZDU (Option Prophets): whenever flat at 21:35 IST on the later listed XAUT expiry, buy 5 calls and 2
    puts scaled from 3d gold (+3.37% / -3.37% by sqrt(T/3)); out at 2x debit or 0.5x debit (C6); else expiry."""
    und = "XAUT"
    SETUP = "XAUT ~2% scaled 5:2 long strangle"
    ENTRY = 2135                     # C1: gold opens at 21:35 IST, just after the 21:30 IST XAUT settlement
    CALL_R, PUT_R, TAUGHT_D = 4600.0 / 4450.0 - 1.0, 1.0 - 4300.0 / 4450.0, 3.0

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[-1] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc = _D_xaut_scale(ch, exp, self.TAUGHT_D)
        atm_c, atm_p = ch.pick_atm(exp, "C"), ch.pick_atm(exp, "P")
        lc = beyond(ch, exp, "C", atm_c, s * (1 + self.CALL_R * sc)) if atm_c else None
        lp = beyond(ch, exp, "P", atm_p, s * (1 - self.PUT_R * sc)) if atm_p else None
        if lc is None or lp is None:
            return None
        return [(lc, 1, 5), (lp, 1, 2)]


# Row 19 (Gold): OptionStrat GLD broken wing iron condor -> XAUT_OPT

class G07(Sized, _D_C5):
    """yKtrF9KK8eI (OptionStrat GLD): whenever flat at 21:35 IST on the later listed XAUT expiry, broken-wing iron condor
    scaled from 25 DTE GLD (404/395P, 420/422C near 402 by sqrt(T/25)); out at 50% credit or 2x credit (C5)."""
    und = "XAUT"
    SETUP = "XAUT broken-wing iron condor"
    ENTRY = 2135                     # C1: gold opens at 21:35 IST, just after the 21:30 IST XAUT settlement
    SP_D, LP_D, SC_D, LC_D, TAUGHT_D = (404.0 - 402.0) / 402.0, (402.0 - 395.0) / 402.0, (420.0 - 402.0) / 402.0, (422.0 - 402.0) / 402.0, 25.0

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[-1] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc_f = _D_xaut_scale(ch, exp, self.TAUGHT_D)
        sp = nearest(ch, exp, "P", s * (1 + self.SP_D * sc_f))
        lp = beyond(ch, exp, "P", sp, s * (1 - self.LP_D * sc_f)) if sp else None
        atm_c = ch.pick_atm(exp, "C")
        sc = beyond(ch, exp, "C", atm_c, s * (1 + self.SC_D * sc_f)) if atm_c else None
        lc = beyond(ch, exp, "C", sc, parse(sc)[2] + s * max((self.LC_D - self.SC_D) * sc_f, 0.0025)) if sc else None
        if None in (sp, lp, sc, lc):
            return None
        return [(sp, -1, 1), (lp, 1, 1), (sc, -1, 1), (lc, 1, 1)]


# Row 21 (Gold): Option Alpha GLD bear call credit spread -> XAUT_OPT

class G08(Sized, _D_Book):
    """OI7LU8IcH9Y (Option Alpha GLD): whenever flat at 21:35 IST on the later listed XAUT expiry, bear call spread
    scaled from 20 DTE +2.5% OTM ($3/268 width); target 75% credit, close 1d before expiry when >24h left, no stop."""
    und = "XAUT"
    SETUP = "XAUT scaled OTM bear call spread (75% target, no stop)"
    ENTRY = 2135                     # C1: gold opens at 21:35 IST, just after the 21:30 IST XAUT settlement
    OTM, WIDTH_R, TAUGHT_D, KEEP = 0.025, 3.0 / 268.0, 20.0, 0.25

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[-1] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc_f = _D_xaut_scale(ch, exp, self.TAUGHT_D)
        atm = ch.pick_atm(exp, "C")
        sc = beyond(ch, exp, "C", atm, s * (1 + self.OTM * sc_f)) if atm else None
        lc = beyond(ch, exp, "C", sc, parse(sc)[2] + s * max(self.WIDTH_R * sc_f, 0.0025)) if sc else None
        if sc is None or lc is None:
            return None
        return [(sc, -1, 1), (lc, 1, 1)]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target = self.KEEP * c if c > 0 else None
        p.info["exp"] = parse(p.legs[0].sym)[3]
        p.info["early_ok"] = (p.info["exp"] - ch.t) > 86400 + 3600

    def exit_why(self, ctx, p):
        res = _D_c5_exit(ctx, p, self.KEEP, None)
        if res:
            return res
        exp = p.info.get("exp") or 0
        if p.info.get("early_ok") and exp - ctx.t <= 86400:
            return "1 day before expiry"
        return None


# Row 23 (Gold): Schwab Network GLD bull call vertical -> XAUT_OPT

class G09(Sized, _D_C6):
    """xloUHrFsjp0 (Schwab GLD): whenever flat at 21:35 IST on the later listed XAUT expiry, buy ATM call and sell OTM
    call scaled from 42 DTE +6.83% (25/366 by sqrt(T/42)); out at 2x debit or 0.5x debit (C6); else expiry."""
    und = "XAUT"
    SETUP = "XAUT ATM/scaled bull call vertical"
    ENTRY = 2135                     # C1: gold opens at 21:35 IST, just after the 21:30 IST XAUT settlement
    WIDTH_R, TAUGHT_D = 25.0 / 366.0, 42.0

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[-1] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        sc_f = _D_xaut_scale(ch, exp, self.TAUGHT_D)
        lc = ch.pick_atm(exp, "C")
        sc = beyond(ch, exp, "C", lc, s * (1 + max(self.WIDTH_R * sc_f, 0.005))) if lc else None
        if lc is None or sc is None:
            return None
        return [(lc, 1, 1), (sc, -1, 1)]


# Row 30 (Gold): Prosper Trading Academy GLD diagonal put spread -> XAUT_OPT

class G10(Sized, _D_Book):
    """48t3hQIKTH4 (Prosper GLD): whenever flat at 21:35 IST, sell scaled OTM put on near XAUT expiry and buy scaled OTM
    put on later XAUT expiry (no 200-DMA chart filter under C2); out at 50% best at near settlement or 1 R stop."""
    und = "XAUT"
    SETUP = "XAUT near/later put diagonal"
    ENTRY = 2135                     # C1: gold opens at 21:35 IST, just after the 21:30 IST XAUT settlement
    SHORT_OTM, LONG_OTM, SHORT_D, LONG_D, TP = (168.0 - 162.5) / 168.0, (168.0 - 165.0) / 168.0, 10.0, 31.0, 0.50

    def expiry(self, ctx):
        e = ctx.ch.expiries(3600)
        return e[0] if len(e) >= 2 else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        later = [e for e in ch.expiries(3600) if e > exp]
        if not later:
            return None
        lexp = later[-1]
        sc_s = _D_xaut_scale(ch, exp, self.SHORT_D)
        sc_l = _D_xaut_scale(ch, lexp, self.LONG_D)
        atm0, atm1 = ch.pick_atm(exp, "P"), ch.pick_atm(lexp, "P")
        sp = beyond(ch, exp, "P", atm0, s * (1 - self.SHORT_OTM * sc_s)) if atm0 else None
        lp = beyond(ch, lexp, "P", atm1, s * (1 - self.LONG_OTM * sc_l)) if atm1 else None
        if sp is None or lp is None:
            return None
        return [(sp, -1, 1), (lp, 1, 1)]

    def on_open(self, p, ch):
        short_exp = min(parse(x.sym)[3] for x in p.legs)
        long_leg = next(x for x in p.legs if parse(x.sym)[3] > short_exp)
        best = _D_best_calendar_diag(p.legs, short_exp, ch.iv(long_leg.sym), short_exp)
        p.info["best"] = round(best, 6) if best else None
        d = -credit_of(p.legs)
        if best:
            p.target = d + self.TP * best
        p.stop = d - p.risk / CV[self.und]

    def exit_why(self, ctx, p):
        if any(not x.open and x.side < 0 for x in p.legs):
            return "sold put settled"
        best = p.info.get("best")
        pnl = ctx.pnl_points()
        if best and pnl is not None and pnl >= self.TP * best:
            return "target"
        if _D_one_r(ctx, p, self.und):
            return "stop"
        return None


R3_D = [
    Rec("DXB-74", "GHBUDaJhmVI#0", "CoinSwitch", "BTC", "BTC_OPT", C74,
        "BTC Friday weekly worked-ratio short strangle: every Friday at 17:35 IST sell the put 9.28% below BTC and the call 24.74% above BTC on next Friday's expiry; out at 50% of credit (target) or twice credit (stop); else held to expiry",
        ("C: CoinSwitch weekly demo (spot ~97,000, 88,000 put / 121,000 call) kept as shares of spot (-9.28% / +24.74%) (C3)",
         "C: weekly cycle with no entry clock: every Friday at 17:35 IST on next Friday expiry (C1)",
         "C: no target or stop: out at 50% of credit (target) or 2x credit (stop), else expiry (C5)",
         "C: sized by Sized (1% of account on 20%/40% move loss) (C14)")),
    Rec("DXB-75", "s83fy0ZNHc0#0", "CoinSwitch", "BTC", "BTC_OPT", C75,
        "BTC daily CPR + 1h Ichimoku 1d option sell: on a 15m close below prior UTC day's CPR with 1h Ichimoku bearish sell tomorrow's +0.73% call (or mirror: above CPR + bullish 1h Ichimoku -> -0.73% put); out at 50% of credit or 2x credit; else held to expiry",
        ("E: daily CPR ((H+L+C)/3, (H+L)/2, 2P-BC) computed on completed prior UTC day's 1h BTC bars, seeded at start; 1h Ichimoku (9/26/52)",
         "E: 15m close trigger confirming direction; A: worked strike 96,700 at 96,000 (+0.73% OTM) on next-day BTC_OPT expiry",
         "C: no stop or target for options (futures stop at R1 only): out at 50% credit target or 2x credit stop, else expiry (C5)",
         "C: sized by Sized (C14)")),
    Rec("DXB-76", "Xoin6UW5Kh8#0", "HavenArk Academy", "BTC", "BTC_OPT", C76,
        "BTC Friday weekly 0.04-delta short strangle: every Friday at 17:35 IST on next Friday expiry sell OTM call and put nearest 0.04 delta; stop when combined loss reaches 2x credit (risk 4% to make 2%); else held to expiry",
        ("I: single weekly entry (multiple discretionary adjustments not traded under C8), opened every Friday at 17:35 IST on weekly expiry (C1)",
         "I: OTM 0.04 delta taken from speaker's delta screen example (0.02-0.04); A: directional skew dropped (C2)",
         "E: risking 4% of capital to target 2% weekly = stop at loss of 2x credit (cost 3x credit); held to expiry when not stopped",
         "C: sized by Sized (C14)")),
    Rec("DXB-77", "dTgNrTcB2Rk#0", "Option Prophets", "BTC", "BTC_OPT", C77,
        "BTC daily worked-ratio long strangle: every day at 17:35 IST on tomorrow's expiry buy put -1.20% below BTC and call +2.41% above BTC; out at 2x debit (target) or 0.5x debit (stop); else held to expiry",
        ("A: taught on ETH (2050P / 2125C around 2075 spot) mapped as shares of spot (-1.20% / +2.41%) on BTC_OPT (C9, C3)",
         "C: discretionary forecast dropped: entered daily at 17:35 IST on tomorrow's expiry (C1, C2)",
         "C: fixed $45/$25 limit orders replaced by C6 debit policy (target 2x debit, stop 0.5x debit), else expiry (C6)",
         "C: sized at 1% on debit paid (C14)")),
    Rec("DXB-78", "LTIfQBqz8hw#0", "Option Prophets", "BTC", "BTC_OPT", C78,
        "BTC Friday weekly 6% corridor long strangle: every Friday at 17:35 IST on next weekly expiry buy call +4.46% above and put -5.73% below BTC; out at 2x debit (target) or 0.5x debit (stop); else held to expiry",
        ("C: worked trade 82k call / 74k put at 78.5k BTC kept as shares of spot (+4.46% / -5.73%) (C3)",
         "C: discretionary forecast/backtester dropped: weekly entry Friday 17:35 IST on next Friday expiry (C1, C2)",
         "C: vague 'partially lock profits/adjust' replaced by C6 (target 2x debit, stop 0.5x debit), else expiry (C6)",
         "C: sized at 1% of account on debit paid (C14)")),
    Rec("DXB-79", "snbAR8NttkA#0", "Option Prophets", "BTC", "BTC_OPT", C79,
        "BTC Friday next-day iron condor: every Friday at 17:35 IST on tomorrow's expiry sell -1.80% put / +1.80% call and buy -3.81% put / +4.21% call; out at 50% of credit (target) or 2x credit (stop); else held to expiry",
        ("A: taught on ETH Friday iron condor (2450/2400P, 2540/2600C around 2495 mid) mapped as shares on BTC_OPT (C9, C3)",
         "E: Friday session on tomorrow's expiry; C: discretionary forecast dropped, entered Friday 17:35 IST (C1, C2)",
         "C: no target/stop stated: C5 exits (50% credit target, 2x credit stop), else expiry (C5); sized on max loss (C14)")),
    Rec("DXB-91", "lHG0MWZBrog#0", "Ganesh Sharma", "BTC", "BTC_OPT", C91,
        "BTC 28d covered call (put-call parity): whenever flat at 17:35 IST on expiry nearest 28 days sell put at +3.10% (1.031x BTC); out at 50% of credit or 2x credit; else held to expiry",
        ("A: spot + short call at 83.2L/80.7L (+3.10%) mapped via put-call parity P1 to a short put at 1.0310x spot (P1, C3)",
         "C: sideways judgement dropped: entered whenever flat at 17:35 IST on expiry nearest 28 days (C1, C2)",
         "C: no stop/early exit: C5 exits (50% credit target, 2x credit stop), else expiry (C5); sized by Sized (C14)")),
    Rec("DXB-92", "QbqiEKjx_J4#0", "Ganesh Sharma", "BTC", "BTC_OPT", C92,
        "BTC 30d zero-cost collar (put-call parity bull put spread): whenever flat at 17:35 IST on expiry nearest 30 days sell put at +6.12% (83.2/78.4) and buy OTM put matching that call's mid premium; out at 50% of credit or 2x credit; else held to expiry",
        ("A: spot + short OTM call (83.2/78.4 = +6.12%) + cost-matched long put mapped via put-call parity P2 to a bull put spread (P2, C3)",
         "C: no entry clock: whenever flat at 17:35 IST on expiry nearest 30 days (C1, C4: 30d)",
         "C: no stop/target: C5 exits (50% credit target, 2x credit stop), else expiry (C5); sized on max spread loss (C14)")),
    Rec("DXB-93", "b18NrFsWl98#0", "Trading & Investing 1M+", "BTC", "BTC_OPT", C93,
        "BTC monthly 1.92% short strangle: whenever flat at 17:35 IST on monthly expiry sell call +1.92% above and put -1.92% below BTC; out at 50% of credit or 2x credit; else held to expiry",
        ("A: taught on Nifty/BN monthly (26500/25500 window around 26000) mapped as +/-1.92% OTM strangle on BTC_OPT monthly (C9, C3)",
         "C: discretionary fair-value view, staggered tranches and strike-shifting omitted (C2, C8); C5 target/stop applied (C5)",
         "C: sized by Sized (1% of account on 40% move loss) (C14)")),
    Rec("DXG-06", "dbi020qDZDU#0", "Option Prophets", "XAUT", "XAUT_OPT", G06,
        "XAUT scaled 3.37% OTM 5:2 long strangle: whenever flat at 21:35 IST on the later listed XAUT expiry buy 5 calls and 2 puts scaled from 3d gold (+3.37%/-3.37% by sqrt(T/3)); out at 2x debit or 0.5x debit; else held to expiry",
        ("C: no entry time in the video: 21:35 IST, just after Delta's 21:30 IST XAUT settlement (C1)",
         "A: taught on Bybit 3-day gold (4600C / 4300P around 4450 mid, 0.5:0.2 ratio) mapped to later listed XAUT_OPT daily expiry (~1-2d on Delta); OTM distances scaled by sqrt(T_listed/3d) so quotes lie inside the 1-2d chain",
         "C: discretionary forecasts dropped (C2); C6 exits (2x debit target, 0.5x debit stop) replace fixed dollar orders; sized at 1% on debit (C14)")),
    Rec("DXG-07", "yKtrF9KK8eI#0", "OptionStrat", "XAUT", "XAUT_OPT", G07,
        "XAUT scaled broken-wing iron condor: whenever flat at 21:35 IST on the later listed XAUT expiry sell put +0.50%*sqrt(T/25) / buy put -1.74%*sqrt(T/25) / sell call +4.48%*sqrt(T/25) / buy next higher call; out at 50% of credit or 2x credit; else held to expiry",
        ("C: no entry time in the video: 21:35 IST, just after Delta's 21:30 IST XAUT settlement (C1)",
         "A: taught on 25 DTE GLD (404/395P, 420/422C near 402 mid) mapped to later listed XAUT_OPT daily expiry (~1-2d on Delta); distances scaled by sqrt(T_listed/25d) to match 1-2d volatility",
         "C: discretionary 400-support stabilization dropped (C2); C5 exits (50% credit, 2x stop) applied (C5); sized on max spread loss (C14)")),
    Rec("DXG-08", "OI7LU8IcH9Y#0", "Option Alpha", "XAUT", "XAUT_OPT", G08,
        "XAUT scaled OTM bear call spread: whenever flat at 21:35 IST on the later listed XAUT expiry sell call >= 2.5%*sqrt(T/20) OTM and buy next listed higher call; out at 75% of credit (target) or 1d before expiry when >24h left; no stop",
        ("C: no entry time in the video: 21:35 IST, just after Delta's 21:30 IST XAUT settlement (C1)",
         "A: taught on 20-45 DTE GLD (2.5%+ OTM, $3 width ~1.1%) mapped to later listed XAUT_OPT expiry (~1-2d on Delta); distance scaled by sqrt(T_listed/20d)",
         "E: target 75% of credit, time exit 1 day before expiry when >24h remains, explicitly no stop; C: RSI/MACD & Alpha filters dropped (C2)",
         "C: sized at 1% on max spread loss (C14)")),
    Rec("DXG-09", "xloUHrFsjp0#0", "Schwab Network", "XAUT", "XAUT_OPT", G09,
        "XAUT ATM/scaled bull call vertical: whenever flat at 21:35 IST on the later listed XAUT expiry buy ATM call and sell call scaled from 42 DTE +6.83% (25/366 * sqrt(T/42)); out at 2x debit (target) or 0.5x debit (stop); else held to expiry",
        ("C: no entry time in the video: 21:35 IST, just after Delta's 21:30 IST XAUT settlement (C1)",
         "A: taught on 42 DTE GLD (365/390C near 366 = +6.83% width) mapped to later listed XAUT_OPT daily expiry (~1-2d on Delta); width scaled by sqrt(T_listed/42d)",
         "C: bullish view dropped (C2); C6 exits (2x debit target, 0.5x debit stop), else expiry (C6); sized on debit paid (C14)")),
    Rec("DXG-10", "48t3hQIKTH4#0", "Prosper Trading Academy", "XAUT", "XAUT_OPT", G10,
        "XAUT near/later scaled put diagonal: whenever flat at 21:35 IST sell scaled -3.27%*sqrt(T/10) put on near XAUT expiry and buy scaled -1.79%*sqrt(T/31) put on later XAUT expiry; out at 50% of best possible result at near settlement (BS) or 1 R stop; else closed when near put settles",
        ("C: no entry time in the video: 21:35 IST, just after Delta's 21:30 IST XAUT settlement (C1)",
         "A: taught on 10d/31d GLD (162.5/165 puts near 168 = -3.27%/-1.79%) mapped onto near vs later listed XAUT_OPT daily expiries, distances scaled by sqrt(T_listed/T_taught)",
         "C: 200-DMA chart resistance check has no tolerance and exceeds check horizon: no filter (C2); C7 exits (50% best at near settlement / 1 R stop)",
         "C: sized by Sized (1% on 5% move stress loss) (C14)")),
]


# ----- list4/part_E.py -----
# ── list 3, part E: list-2 videos whose rules the coder completed (the owner's ask, 11 Dec 2026) ───────────────────
#
# US- and Indian-taught books, traded on BTC. Each keeps the speaker's structure and every rule he states (E / I); each
# gap is filled by COMPLETE_BRIEF3.md's one policy (C1-C14), the same for every book, named in the record's `assume`
# as `C:` (mappings as `A:`). Nothing here was tuned on any result and nothing was backtested. Not built from these
# videos: the double diagonal of PUirX0zWsjI (its bought legs and their expiries are never given).

def _E_bars(ctx: Ctx, width: int, keep: int) -> bool:
    """Record the spot index's candles of `width` seconds, aligned as Delta's are (UTC hours, UTC days), in ctx.s['h']
    as [start, open, high, low, close] rows after any seeded ones (the seed's 'ohlc' rows); True only when a candle was
    completed on this snapshot. The candle in progress waits in ctx.s['b_cur'] (a book's first one holds only what it
    saw)."""
    s, px = ctx.s, ctx.spot
    start = ctx.t // width * width
    cur = s.get("b_cur")
    done = False
    if cur is not None and start > cur[0]:
        h = s.setdefault("h", [])
        if not h or h[-1][0] < cur[0]:
            h.append(cur)
            del h[:-keep]
        cur, done = None, True
    if cur is None:
        s["b_cur"] = [start, px, px, px, px]
    else:
        cur[2], cur[3], cur[4] = max(cur[2], px), min(cur[3], px), px
    return done


def _E_atr(bars: list, n: int = 14) -> float | None:
    """Wilder's average true range of [t, o, h, l, c] candles: the first n true ranges averaged, then smoothed by
    (n - 1) / n; None until there are n + 1 candles."""
    if len(bars) < n + 1:
        return None
    trs = [max(b[2] - b[3], abs(b[2] - a[4]), abs(b[3] - a[4])) for a, b in zip(bars, bars[1:])]
    atr = sum(trs[:n]) / n
    for x in trs[n:]:
        atr = (atr * (n - 1) + x) / n
    return atr


def _E_supertrend(bars: list, n: int = 10, k: float = 3.0) -> tuple[float, bool] | None:
    """TradingView's ta.supertrend(k, n) over [t, o, h, l, c] candles (Wilder's ATR of n, bands k ATRs from the
    candle's (high + low) / 2, each band ratcheted until the close crosses it): (the line at the last candle, True when
    it is the lower band, an uptrend), or None until the ATR exists."""
    atr = None
    acc, cnt = 0.0, 0
    fu = fl = line = None
    dirn = 1
    pc = None
    for _, _, h, l, c in bars:
        tr = h - l if pc is None else max(h - l, abs(h - pc), abs(l - pc))
        cnt += 1
        if atr is None and cnt < n:
            acc += tr
            pc = c
            continue
        now = (acc + tr) / n if atr is None else (atr * (n - 1) + tr) / n
        mid = (h + l) / 2
        bu, bl = mid + k * now, mid - k * now
        pu, pl = fu or 0.0, fl or 0.0                                   # nz(band[1])
        nl = bl if bl > pl or (pc is not None and pc < pl) else pl
        nu = bu if bu < pu or (pc is not None and pc > pu) else pu
        if atr is None:
            dirn = 1                                                    # the first candle with an ATR: downtrend
        elif line == fu:
            dirn = -1 if c > nu else 1
        else:
            dirn = 1 if c < nl else -1
        line = nl if dirn == -1 else nu
        fu, fl, atr, pc = nu, nl, now, c
    return None if line is None else (line, dirn == -1)


def _E_week_cpr(bars: list, t: int) -> tuple[float, float] | None:
    """The weekly central pivot range from the last completed week's high, low and close (weeks from Monday 00:00 UTC,
    as Delta's weekly candles): pivot P = (H + L + C) / 3, BC = (H + L) / 2, TC = 2P - BC; (bottom, top), or None
    until the candles reach back to that week's start."""
    day = t // 86400
    w = (day - (day - 4) % 7) * 86400                    # this week's Monday 00:00 UTC (1 Jan 1970 was a Thursday)
    wk = [b for b in bars if w - 7 * 86400 <= b[0] < w]
    if not wk or bars[0][0] > w - 7 * 86400:
        return None
    hi, lo, cl = max(b[2] for b in wk), min(b[3] for b in wk), wk[-1][4]
    p = (hi + lo + cl) / 3
    bc = (hi + lo) / 2
    tc = 2 * p - bc
    return min(bc, tc), max(bc, tc)


def _E_nearest_otm(ch: Chain, exp: int, typ: str, lvl: float) -> str | None:
    """The out-of-the-money strike (calls above spot, puts below) nearest a level (the lower one on a tie)."""
    cs = otm(ch, exp, typ)
    return min(cs, key=lambda x: (abs(x[0] - lvl), x[0]))[1] if cs else None


def _E_one_r(ctx: Ctx, p: Position, und: str) -> bool:
    """C7's stop: the loss so far (mid) has reached the risk the desk sized the position on (1 R)."""
    pnl = ctx.pnl_points()
    return pnl is not None and p.risk > 0 and pnl * CV[und] <= -p.risk


class _E_Combo(Combo):
    """A Combo whose entry clock is not used up by a minute with no quotes (a day's or a week's chance is not lost to
    it, as B34 / B36)."""

    def can_enter(self, ctx):
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx)


class _E_Bars(_E_Combo):
    """Records the index's candles of BAR_W seconds (seeded from Delta's candles: SEED with 'ohlc') before deciding."""
    BAR_W, KEEP = 86400, 60

    def on_snap(self, ctx):
        _E_bars(ctx, self.BAR_W, self.KEEP)
        super().on_snap(ctx)


# Bitcoin, taught on a US stock: OptionsPlay (row 22)

class C80(_E_Combo):
    """tdJ33MXstfw (taught on Booking Holdings, a $4,000 stock): every Monday at 11:00 IST (his 'Monday, after the market
    opens': the US 9:30 a.m. open kept 6.5 hours before the 4 p.m. close) on the expiry nearest 8 days buy the
    out-of-the-money put nearest 0.17% under BTC, sell 2 puts at the strike below it nearest 0.67% under BTC and buy 1
    put as far below those (his 4040 / 4020 / 4000 with the stock at 4047); out when it is worth twice the debit, or when
    BTC falls to the lowest strike; no stop; else held to expiry; one at a time."""
    SETUP = "Monday 8-day put butterfly, out at double"
    ENTRY, DAYS, DTE = 1100, {0}, 8
    SPOT, K_HI, K_MID = 4047.0, 4040.0, 4020.0           # his worked trade (the lowest strike as far below the middle)

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, self.DTE, 1)
        return e[0] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        hi = _E_nearest_otm(ch, exp, "P", s * self.K_HI / self.SPOT)     # 'the first leg is out of the money'
        mid = beyond(ch, exp, "P", hi, s * self.K_MID / self.SPOT) if hi else None
        if mid is None:
            return None
        lo = ch.sym(exp, "P", 2 * parse(mid)[2] - parse(hi)[2])           # his even wings (1 x 2 x 1)
        if lo is None:
            ctx.eng.note("no lower wing as far below")
            return None
        return [(hi, 1, 1), (mid, -1, 2), (lo, 1, 1)]

    def on_open(self, p, ch):
        p.target = 2.0 * -credit_of(p.legs)
        p.info["low_strike"] = min(parse(x.sym)[2] for x in p.legs)

    def exit_why(self, ctx, p):
        if ctx.spot is not None and ctx.spot <= p.info.get("low_strike", 0.0):
            return "BTC at the lowest strike"
        pnl, d = ctx.pnl_points(), -p.entry_credit
        if pnl is not None and d > 0 and pnl >= d:
            return "target"
        return None


# Bitcoin, taught on NIFTY: Trading & Investing 1M+ / Vineet Mehra (row 40)

class C81(_E_Bars):
    """MxdZH1XbZBw (taught on NIFTY and Bank Nifty weekly options): every Tuesday at 12:15 IST (his Monday 10:15, 3 days
    5 h 15 min before NIFTY's Thursday 15:30 weekly expiry, kept before Delta's Friday 17:30 weekly), on the last closed
    hourly candle: a close above the weekly CPR, the hourly Supertrend (10, 3) below the CPR and the close above the
    hourly SMA 21 -> sell the put at the strike nearest the Supertrend line and buy the put 0.8% of BTC under it (a bull
    put spread); a close below the CPR, the Supertrend above it and the close below the SMA 21 -> the same with calls
    (a bear call spread); on that Friday's expiry; out when the sold option's price is 70% above its sale, on the day
    before the expiry once it has lost 80%, or on the expiry day once it is under 10% of its sale; else expiry."""
    SETUP = "weekly CPR + hourly Supertrend credit spread"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1h", "bars": 240, "ohlc": True}
    BAR_W, KEEP = 3600, 240
    ENTRY, DAYS = 1215, {1}
    ST_N, ST_K, SMA_N = 10, 3.0, 21
    HEDGE = 200 / 25000          # his 200 NIFTY points (the first of 200-250) with NIFTY near 25,000 (August 2024)
    STOP, DAY_BEFORE, LAST_DAY = 0.70, 0.80, 0.90

    def expiry(self, ctx):
        e = expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=3))         # that week's Friday
        return e if e is not None and datetime.fromtimestamp(e, UTC).weekday() == 4 else None

    def legs(self, ctx, exp):
        ch = ctx.ch
        bars = ctx.s.get("h") or []
        cpr = _E_week_cpr(bars, ctx.t)
        st = _E_supertrend(bars, self.ST_N, self.ST_K)
        if cpr is None or st is None or len(bars) < self.SMA_N:
            ctx.eng.note("indicators warming up")
            return None
        lo, hi = cpr
        line = st[0]
        close = bars[-1][4]
        sma = sum(b[4] for b in bars[-self.SMA_N:]) / self.SMA_N
        if close > hi and line < lo and close > sma:
            typ = "P"
        elif close < lo and line > hi and close < sma:
            typ = "C"
        else:
            ctx.eng.note("checklist not met: no trade this week")
            return None
        sold = _E_nearest_otm(ch, exp, typ, line)
        if sold is None:
            ctx.eng.note("no out-of-the-money strike at the Supertrend")
            return None
        k, w = parse(sold)[2], self.HEDGE * ch.spot
        hedge = beyond(ch, exp, typ, sold, k - w if typ == "P" else k + w)
        return [(sold, -1, 1), (hedge, 1, 1)]

    def on_open(self, p, ch):
        sold = next(x for x in p.legs if x.side < 0)
        bought = next(x for x in p.legs if x.side > 0)
        p.stop = (1 + self.STOP) * sold.entry_px - bought.entry_px       # the page's level, the hedge at its price paid

    def exit_why(self, ctx, p):
        sold = next((x for x in p.legs if x.side < 0 and x.open), None)
        m = ctx.mid(sold.sym) if sold is not None else None
        if m is None:
            return None
        if m >= (1 + self.STOP) * sold.entry_px:
            return "stop"
        exp_day = ist_day(parse(sold.sym)[3])
        if ctx.ist.date() == exp_day - timedelta(days=1) and m <= (1 - self.DAY_BEFORE) * sold.entry_px:
            return "decayed 80% the day before expiry"
        if ctx.ist.date() == exp_day and m < (1 - self.LAST_DAY) * sold.entry_px:
            return "under 10% on the expiry day"
        return None


# Bitcoin, taught on US stocks: Barchart (row 48)

class C82(_E_Bars):
    """GoD7WcCEeXQ (taught on US stocks): whenever flat, at 17:35 IST, when BTC's 14-day average true range is at least
    1.5% of its price, buy the call on the expiry nearest 15 days that is at least 5% in the money, has a time value under
    2% of BTC and a delta from 0.5 to 0.9 (the one nearest 0.5 delta); out when it has gained the expected move to its
    expiry (BTC x the ATM implied volatility x the square root of the years left) times its delta, or lost half that
    gain; else held to expiry."""
    SETUP = "15-day deep ITM call, target expected move x delta"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1d", "bars": 60, "ohlc": True}
    BAR_W, KEEP = 86400, 60
    ENTRY, DTE, ITM, TV, D_LO, D_HI, ATR_N, ATR_MIN, SL = 1735, 15, 0.05, 0.02, 0.5, 0.9, 14, 0.015, 0.5

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, self.DTE, 1)
        return e[0] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        atr = _E_atr(ctx.s.get("h") or [], self.ATR_N)
        if atr is None:
            ctx.eng.note("average true range warming up")
            return None
        if atr < self.ATR_MIN * s:
            ctx.eng.note("average true range under 1.5% of BTC")
            return None
        atm = ch.pick_atm(exp, "C")
        if atm is None or not ch.iv(atm):
            ctx.eng.note("no ATM implied volatility")
            return None
        cands = []
        for k, sy in ch.contracts(exp, "C"):
            m, d = ch.mid(sy), ch.delta(sy)
            if m is None or d is None or k > (1 - self.ITM) * s:
                continue
            if m - (s - k) < self.TV * s and self.D_LO <= d <= self.D_HI:
                cands.append((abs(d - self.D_LO), -k, sy))
        if not cands:
            ctx.eng.note("no call passes his screen")
            return None
        return [(min(cands)[2], 1, 1)]

    def on_open(self, p, ch):
        x = p.legs[0]
        exp = parse(x.sym)[3]
        atm = ch.pick_atm(exp, "C")
        iv, dl = (ch.iv(atm) if atm else None), ch.delta(x.sym)
        em = ch.spot * iv * math.sqrt(max(exp - ch.t, 0) / (365 * 86400)) if iv and ch.spot else 0.0
        gain = em * dl if dl and dl > 0 else 0.0
        p.info.update(expected_move=round(em, 2), delta=dl, gain=round(gain, 4))
        if gain > 0:
            p.target, p.stop = x.entry_px + gain, x.entry_px - self.SL * gain

    def exit_why(self, ctx, p):
        g, pnl = p.info.get("gain") or 0.0, ctx.pnl_points()
        if g <= 0 or pnl is None:
            return None
        if pnl >= g:
            return "target"
        if pnl <= -self.SL * g:
            return "stop"
        return None


# Bitcoin, taught on a US stock: Prosper Trading Academy (row 30)

class C83(_E_Combo):
    """SB8fO13T8dY (taught on TSLA): every Friday at 17:35 IST on the expiry nearest 7 days (his 'next week') sell 2
    calls at the strike above BTC nearest BTC plus that expiry's ATM straddle price (his expected move: TSLA 1,135 + $87
    -> 1,220), buy 1 call at the strike below it nearest 1.76% of BTC under it and 1 as far above (his $20 wings,
    1,200 / 1,220 / 1,240); out when it is worth twice the debit (target) or half of it (stop); else held to expiry."""
    SETUP = "weekly call butterfly at the expected move"
    ENTRY, DAYS, DTE, WING, TP_X, SL_X = 1735, {4}, 7, 20 / 1135, 1.0, 0.5

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, self.DTE, 1)
        return e[0] if e else None

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        k0 = ch.atm_strike(exp)
        if k0 is None:
            return None
        mc, mp = ch.mid(ch.sym(exp, "C", k0)), ch.mid(ch.sym(exp, "P", k0))
        mid = _E_nearest_otm(ch, exp, "C", s + mc + mp) if mc is not None and mp is not None else None
        if mid is None:
            return None
        km = parse(mid)[2]
        lows = [(k, sy) for k, sy in ch.contracts(exp, "C") if k < km]
        if not lows:
            return None
        kl, lo = min(lows, key=lambda x: (abs(x[0] - (km - self.WING * s)), x[0]))
        hi = ch.sym(exp, "C", 2 * km - kl)                                # his even wings (1 x 2 x 1)
        if hi is None:
            ctx.eng.note("no upper wing as far above")
            return None
        return [(lo, 1, 1), (mid, -1, 2), (hi, 1, 1)]

    def on_open(self, p, ch):
        d = -credit_of(p.legs)
        p.target, p.stop = d * (1 + self.TP_X), d * (1 - self.SL_X)

    def exit_why(self, ctx, p):
        pnl, d = ctx.pnl_points(), -p.entry_credit
        if pnl is None or d <= 0:
            return None
        if pnl >= self.TP_X * d:
            return "target"
        if pnl <= -self.SL_X * d:
            return "stop"
        return None


# Bitcoin, taught on NIFTY: Quantsapp (row 38)

class C84(Sized, _E_Combo):
    """3PMvsNrjBoU (taught on NIFTY weekly options): every day at 11:45 IST (his 9:45 a.m., 5 h 45 min before the 15:30
    expiry) sell today's ATM call and put; out when the pair costs 20% of the credit (target); stopped at twice the
    credit until it has fallen to 50% of the credit, at 70% of the credit after that (his Rs 100 -> 50 -> stop 70);
    whatever is open bought back at 16:30 IST (his 2:30 p.m.)."""
    SETUP = "11:45 0DTE ATM straddle, 70% stop after 50%"
    ENTRY, EXIT, LEFT, STOP_X, TRAIL_AT, TRAIL_X = 1145, 1630, 0.20, 2.0, 0.50, 0.70

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date())

    def legs(self, ctx, exp):
        ch = ctx.ch
        k = ch.atm_strike(exp)
        return None if k is None else [(ch.sym(exp, "C", k), -1, 1), (ch.sym(exp, "P", k), -1, 1)]

    def end_time(self, ctx, exp):
        return min(ist_at(ctx.ist.date(), self.EXIT), exp)

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = self.LEFT * c, self.STOP_X * c

    def exit_why(self, ctx, p):
        v, c = buyback(ctx), p.entry_credit
        if v is None or c <= 0:
            return None
        if not p.info.get("trail") and v <= self.TRAIL_AT * c:
            p.info["trail"] = True                                       # fallen to 50: the stop goes to 70
            p.stop = self.TRAIL_X * c
        if v <= self.LEFT * c:
            return "target"
        if v >= (self.TRAIL_X if p.info.get("trail") else self.STOP_X) * c:
            return "stop"
        return None


class C85(Sized, _E_Bars):
    """7_UMsYTp4TU (taught on NIFTY): every day at 17:35 IST sell the next day's ATM call and put (his straddle close to
    the expiry), only when its break-evens (the strike +- the two prices) are further apart than BTC's 14-day average
    true range on daily candles; out when the pair costs 50% of the credit (target) or twice it (stop); else expiry."""
    SETUP = "next-day ATM straddle wider than the daily ATR"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1d", "bars": 60, "ohlc": True}
    BAR_W, KEEP = 86400, 60
    ENTRY, ATR_N, LEFT, STOP_X = 1735, 14, 0.50, 2.0

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch = ctx.ch
        atr = _E_atr(ctx.s.get("h") or [], self.ATR_N)
        if atr is None:
            ctx.eng.note("average true range warming up")
            return None
        k = ch.atm_strike(exp)
        if k is None:
            return None
        sc, sp = ch.sym(exp, "C", k), ch.sym(exp, "P", k)
        mc, mp = ch.mid(sc), ch.mid(sp)
        if mc is None or mp is None:
            return None
        if 2.0 * (mc + mp) <= atr:
            ctx.eng.note("break-evens not wider than the daily ATR")
            return None
        return [(sc, -1, 1), (sp, -1, 1)]

    def on_open(self, p, ch):
        c = credit_of(p.legs)
        p.target, p.stop = self.LEFT * c, self.STOP_X * c

    def exit_why(self, ctx, p):
        return _credit_checks(ctx, p, self.LEFT, self.STOP_X)


class C86(Sized, _E_Bars):
    """VVdHkJbddxo (taught on NIFTY): every day at 17:35 IST on the next day's expiry sell the call at the strike above
    BTC nearest BTC plus its 14-day average true range (daily candles) and the put below BTC nearest BTC minus it (his
    'ATR range around the price', about 200 NIFTY points either way); both bought back when BTC reaches either strike
    (his stop when the range is hit); else held to expiry (his target: the most it can make, if the price stays)."""
    SETUP = "next-day ATR-range strangle, stop at the strikes"
    SEED = {"symbol": ".DEXBTUSD", "resolution": "1d", "bars": 60, "ohlc": True}
    BAR_W, KEEP = 86400, 60
    ENTRY, ATR_N = 1735, 14

    def expiry(self, ctx):
        return expiry_on(ctx.ch, ctx.ist.date() + timedelta(days=1))

    def legs(self, ctx, exp):
        ch, s = ctx.ch, ctx.spot
        atr = _E_atr(ctx.s.get("h") or [], self.ATR_N)
        if atr is None:
            ctx.eng.note("average true range warming up")
            return None
        return [(_E_nearest_otm(ch, exp, "C", s + atr), -1, 1), (_E_nearest_otm(ch, exp, "P", s - atr), -1, 1)]

    def on_open(self, p, ch):
        ks = {typ_of(x.sym): parse(x.sym)[2] for x in p.legs}
        p.info["stop_above"], p.info["stop_below"] = ks["C"], ks["P"]

    def exit_why(self, ctx, p):
        s, hi, lo = ctx.spot, p.info.get("stop_above"), p.info.get("stop_below")
        if s is not None and hi is not None and (s >= hi or s <= lo):
            return "stop: BTC at a strike"
        return None


# Bitcoin, taught on SPX: Sheridan Risk Management (row 44)

class C87(Sized, _Calendar):
    """PUirX0zWsjI (taught on SPX): whenever flat, at 17:35 IST, sell the call at the strike nearest BTC (quoted on both
    expiries) on the expiry nearest 30 days and buy the same strike's call on the later expiry nearest 51 days (his May 28
    and June 18, three weeks apart); out at 50% of its best possible result when the sold call settles (the bought call
    valued by Black-Scholes at its entry mark IV with BTC at the strike, less the debit), or when its loss reaches the
    debit; else when the sold call settles, the bought one sold then."""
    SETUP = "30-day ATM call calendar, C7 exits"
    ENTRY, DAYS, SHORT_D, LONG_D, HOLD_D, TP = 1735, None, 30, 51, 0, 0.50

    def can_enter(self, ctx):
        return bool(ctx.ch.expiries(60)) and super().can_enter(ctx)

    def end_time(self, ctx, exp):
        return None

    def on_open(self, p, ch):
        short = next(x for x in p.legs if x.side < 0)
        long_ = next(x for x in p.legs if x.side > 0)
        k, t1, t2 = parse(short.sym)[2], parse(short.sym)[3], parse(long_.sym)[3]
        c = credit_of(p.legs)
        best = bs_call(k, k, (t2 - t1) / (365 * 86400), ch.iv(long_.sym)) + c
        p.info["max_profit"] = round(best, 4)
        p.target = level(c, self.TP * best) if best > 0 else None
        p.stop = 0.0                                                     # a loss of the whole debit

    def exit_why(self, ctx, p):
        pnl, mp = ctx.pnl_points(), p.info.get("max_profit") or 0.0
        if pnl is not None and mp > 0 and pnl >= self.TP * mp:
            return "target"
        if _E_one_r(ctx, p, self.und):
            return "stop"
        return None

    def manage(self, ctx, p):
        if not any(x.open and x.side < 0 for x in p.legs):
            ctx.close("sold call settled")
            return
        super().manage(ctx, p)


# Bitcoin, taught on SPX: Karl Domm - REAL P&L Trading (row 50)

class _E_PL5(ProfitShare, _E_Combo):
    """Karl Domm's PL5 (taught on SPX): buy 1 put nearest 30 delta, sell 2 nearest 18 delta, buy 2 nearest 3 delta, all
    on one expiry (his 2 / 4 / 4); whenever flat, at 17:35 IST; out at 50% of its best possible result at expiry (C7);
    when STOP_R is set, also when its loss reaches the risk the desk sized it on (C7's 1 R); else held to expiry."""
    ENTRY, TP = 1735, 0.50
    STOP_R: float | None = 1.0

    def legs(self, ctx, exp):
        ch = ctx.ch
        a, b, c = (ch.pick_delta(exp, "P", d) for d in (0.30, 0.18, 0.03))
        if None in (a, b, c) or not parse(a)[2] > parse(b)[2] > parse(c)[2]:
            ctx.eng.note("the three deltas are not three strikes")
            return None
        return [(a, 1, 1), (b, -1, 2), (c, 1, 2)]

    def on_open(self, p, ch):
        super().on_open(p, ch)
        if self.STOP_R is not None:
            p.stop = level(credit_of(p.legs), -self.STOP_R * (max_loss(p.legs, ch.spot) or 0.0))

    def exit_why(self, ctx, p):
        why = super().exit_why(ctx, p)
        if why is None and self.STOP_R is not None and _E_one_r(ctx, p, self.und):
            return "stop"
        return why


class C88(_E_PL5):
    """iQrIP5inOZo: the PL5 on the farthest listed expiry within 65 days (his 'close to 100 days to expiration' is beyond
    what the desk records); no stop (he uses none)."""
    SETUP = "PL5 30/18/3-delta puts, farthest expiry"
    STOP_R = None

    def expiry(self, ctx):
        es = [e for e in ctx.ch.expiries(86400) if e - ctx.t <= 65 * 86400]
        return es[-1] if es else None


class C89(_E_PL5):
    """nlp7ScpiMyU: the PL5 on the listed expiry nearest 30 days (no expiry in the video); no stop (he says the
    structure's protection replaces stop losses)."""
    SETUP = "PL5 30/18/3-delta puts, 30 days"
    STOP_R = None

    def expiry(self, ctx):
        e = expiries_by_days(ctx.ch, 30, 1)
        return e[0] if e else None


class C90(C89):
    """v0F83deGjtU: the same PL5 structure as C89 (nlp7ScpiMyU), built as its own book as asked: the listed expiry
    nearest 30 days (none in the video); this video states no stop either way, so C7's 1 R stop applies."""
    SETUP = "PL5 30/18/3-delta puts, 30 days, 1R stop"
    STOP_R = 1.0


R3_E = [
    Rec("DXB-80", "tdJ33MXstfw#0", "OptionsPlay", "BTC", "BTC_OPT", C80,
        "BTC Monday 8-day put butterfly: every Monday at 11:00 IST on the expiry nearest 8 days buy the out-of-the-money put nearest 0.17% under BTC, sell 2 puts at the strike below it nearest 0.67% under BTC and buy 1 put as far below those; out when it is worth twice the debit or when BTC falls to the lowest strike; no stop; else held to expiry; one at a time",
        ("A: taught on Booking Holdings (a $4,000 US stock): his 'Monday, after the market opens' = Monday 11:00 IST, the US 9:30 a.m. open kept 6.5 hours before the 4 p.m. close (Delta's 17:30 IST expiry)",
         "A: his 8 calendar days (the September 28 expiry, 8 days out) = the listed expiry nearest 8 days (from Monday the Friday 11 days out: Delta lists no daily that far)",
         "C: of his three strike rules (the worked 4040 / 4020 / 4000 with the stock at 4047; a 20-point width he calls 5% of the price; a 30-35 delta short strike) the first that is complete: the worked trade, its distances kept as shares of the price, 0.17%, 0.67% and 1.16% under BTC (C3, in C4's spirit); the other two each place only one part of the fly",
         "A: the top put is the out-of-the-money one nearest its level (his 'the first leg is out of the money'), the sold strike the one below it nearest its level, the lowest exactly as far below the sold one (his even 20-point wings)",
         "C: 'when bearish' is a view: no filter, every Monday he names (C2)",
         "A: his exits are kept whole: out when it doubles, out when BTC reaches the lowest strike, no stop (he has never used one), so C6 adds nothing",
         "C: no partial sales (his 'sell half each day' with several lots): the fly is held whole under its exits (C8)",
         "C: one at a time; sized at the debit, the most it can lose (C14)")),
    Rec("DXB-81", "MxdZH1XbZBw#0", "Trading & Investing 1M+", "BTC", "BTC_OPT", C81,
        "BTC weekly CPR + Supertrend credit spread: every Tuesday at 12:15 IST, on the last closed hourly candle, a close above the weekly CPR with the hourly Supertrend (10, 3) below the CPR and the close above the hourly SMA 21 sells the put at the strike nearest the Supertrend and buys the put 0.8% of BTC under it, the reverse sells the call there and buys the call 0.8% above it; on that Friday's expiry; out when the sold option's price is 70% above its sale, on the day before the expiry once it has lost 80%, or on the expiry day once it is under 10% of its sale; else held to expiry",
        ("A: taught on NIFTY and Bank Nifty weekly options: his Monday 10:15 entry, 3 days 5 h 15 min before NIFTY's Thursday 15:30 weekly expiry, = Tuesday 12:15 IST before Delta's Friday 17:30 IST weekly",
         "A: BTC's hourly candles (Delta's, ending at :30 IST), seeded at the start: the checklist reads the last one closed before 12:15 IST (11:30 IST), as his reads the 9:15 candle's close at 10:15",
         "A: the weekly CPR from the last full week (Monday 00:00 UTC, Delta's weekly candles): his pivot (high + low + close) / 3, the range between (high + low) / 2 and its mirror about the pivot (the standard CPR)",
         "A: 'price above the CPR, Supertrend below the CPR' (his words) = the close above the CPR's top and the Supertrend line below its bottom; bearish the reverse (close below the bottom, the line above the top, the close below the SMA 21)",
         "A: the Supertrend is TradingView's (Wilder's ATR of 10 hourly candles, factor 3); the SMA 21 of the hourly closes",
         "C: of his two sold strikes (the Supertrend level, or the strike just beyond the weekly CPR) the first: the out-of-the-money strike nearest the Supertrend line (C4)",
         "C: the hedge: the first value of his 200-250 NIFTY points (500-600 on Bank Nifty), 200 points with NIFTY near 25,000 when his back-test ended (August 2024) = 0.8% of BTC beyond the sold strike (C4, C9)",
         "A: the +70% stop is on the sold option's own price (his 'selling premium', Rs 100 -> 170); the spread is closed whole",
         "C: no half booking at 50% and no trail of the rest: partial exits are not traded, the spread is held under its other exits (C8)",
         "C: 'a day before expiry, close it at 80-90% decay' = on Thursday (IST) once the sold option has lost 80%, the first value (C4)",
         "A: 'square off on the expiry day when the premium goes to single digits' = on Friday (IST) once it is under 10% of its sale (his examples sell at Rs 100)",
         "A: no event-day filter (the desk has no event calendar), no 'narrow range' filter (the range and its 2% are garbled in the captions), no 'overstretched beyond R1' filter (no number)",
         "C: sized at the spread's most it can lose (C14)")),
    Rec("DXB-82", "GoD7WcCEeXQ#0", "Barchart", "BTC", "BTC_OPT", C82,
        "BTC 15-day deep in-the-money call: whenever flat, at 17:35 IST, when BTC's 14-day average true range is at least 1.5% of its price, buy the call on the expiry nearest 15 days that is at least 5% in the money with a time value under 2% of BTC and a delta from 0.5 to 0.9, the one nearest 0.5 delta; out when it has gained the expected move to its expiry (BTC x the ATM implied volatility x the square root of the years left) times its delta, or lost half that gain; else held to expiry",
        ("A: taught on US stocks (AAPL, UPS, Rio Tinto): his option screen on BTC's own chain: at least 5% in the money, time value (the mid less the intrinsic value) under 2% of BTC, delta from Delta's quotes",
         "C: his delta 0.5-0.9 and 15-60 days at their first values: of the calls that pass his screen the one nearest 0.5 delta (in practice the least deep), on the listed expiry nearest 15 days (C4)",
         "C: his up-trending stock lists and Barchart's Trend Seeker are a view: no filter; whenever flat, at 17:35 IST (C1, C2)",
         "A: his ATR screen (at least 1.5% of the price) on BTC's 14-day average true range (Wilder's, the standard 14) of Delta's daily candles, seeded at the start",
         "A: the expected move = BTC x the expiry's ATM mark IV x the square root of the years to expiry (one standard deviation, his IV-based expected move), taken when the order fills, with the call's delta then",
         "A: his stop is computable, so C6 is not used: a loss of half the target profit (his 'make $10, maybe I'll risk $5' and 'lose 50% of your potential profit'); placing it at a support or swing low is a judgement, not used",
         "A: no open-interest screen (his 'prefer' has no number); no time exit (none given): held to expiry if neither is hit",
         "C: one at a time; sized at the price paid, the most it can lose (C14)")),
    Rec("DXB-83", "SB8fO13T8dY#0", "Prosper Trading Academy", "BTC", "BTC_OPT", C83,
        "BTC weekly call butterfly at the expected move: every Friday at 17:35 IST on the expiry nearest 7 days sell 2 calls at the strike above BTC nearest BTC plus that expiry's ATM straddle price, buy 1 call at the strike nearest 1.76% of BTC below it and 1 as far above it; out when it is worth twice the debit (target) or half of it (stop); else held to expiry",
        ("A: taught on TSLA (US stock options): his expected move is the ATM straddle's price, read from the mids of the call and put at the strike nearest BTC",
         "C: 'next week' (his April 14 weekly) makes it a weekly book: Friday 17:35 IST on the expiry nearest 7 days (C1)",
         "C: 'when bullish' is a view: no filter (C2)",
         "C: his wings only in the worked trade ($20 with TSLA at 1,135: 1,200 / 1,220 / 1,240) = 1.76% of BTC: the lower wing the listed strike nearest that far below the sold one, the upper exactly as far above (his even 1:2:1) (C3)",
         "C: no exit in the video: out when it is worth twice the debit (target) or half of it (stop), checked every minute on the mid; else expiry (C6)",
         "C: one at a time; sized at the debit, the most it can lose (C14)")),
    Rec("DXB-84", "3PMvsNrjBoU#0", "Quantsapp", "BTC", "BTC_OPT", C84,
        "BTC 0DTE ATM straddle at 11:45 IST: sell today's ATM call and put; out when the pair costs 20% of the credit (target), at twice the credit (stop) until it has fallen to 50% of the credit and at 70% of the credit after that; whatever is open bought back at 16:30 IST",
        ("A: taught on NIFTY weekly options: his 9:45 a.m. start and 2:30 p.m. exit, 5 h 45 min and 1 h before the 15:30 expiry, = 11:45 and 16:30 IST before Delta's 17:30 expiry; his 'closest expiry' = today's daily",
         "C: his 9:45-10:00 window and his exit at 20-30: the first values, 11:45 IST and the pair at 20% of the credit (his 20 on Rs 100 sold) (C4)",
         "A: his worked trade (Rs 100 sold, fallen to 50, stop then at 70) kept as shares of the credit",
         "C: no stop before that in the video: twice the credit (C5's stop; his own target kept)",
         "A: always ATM (his 'low IV' has no number and his away-from-ATM alternative is garbled); every day (Delta's BTC options expire daily); no re-entry",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-85", "7_UMsYTp4TU#0", "Quantsapp", "BTC", "BTC_OPT", C85,
        "BTC next-day ATM straddle wider than the daily range: every day at 17:35 IST sell the next day's ATM call and put when its break-evens (the strike plus and minus the two prices) are further apart than BTC's 14-day average true range; out when the pair costs 50% of the credit (target) or twice it (stop); else held to expiry",
        ("A: taught on NIFTY: his '14-period ATR on the daily chart' on Delta's daily BTC candles (Wilder's), seeded at the start",
         "A: 'the profit range should cover the ATR' = the break-evens more than one ATR apart (his 'its profit range beats the average NIFTY range'); otherwise no trade that day (his widening into a strangle belongs to his far-from-expiry method, not this book)",
         "C: 'close to the expiry' with no day or time: a daily book, every day at 17:35 IST on the next day's expiry (C1)",
         "C: no exit in the video: out when the pair costs 50% of the credit (target) or twice it (stop), checked every minute on the mid; else expiry (C5)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-86", "VVdHkJbddxo#0", "Quantsapp", "BTC", "BTC_OPT", C86,
        "BTC next-day ATR strangle: every day at 17:35 IST on the next day's expiry sell the call at the strike above BTC nearest BTC plus its 14-day average true range and the put below BTC nearest BTC minus it; both bought back when BTC reaches either strike; else held to expiry",
        ("A: taught on NIFTY: his 14-day ATR of the daily chart (about 200 points up and down from the price) on Delta's daily BTC candles (Wilder's), seeded at the start",
         "C: no entry time (he tested none): a daily book, every day at 17:35 IST on the next day's expiry, his 'next day' (C1)",
         "C: his shift of the range toward the trend is a view with no amount: not used (C2)",
         "A: his stop 'when the range is hit' = BTC at or beyond either sold strike, checked every minute on the index; his target is the most it can make, so otherwise held to expiry (C5 adds nothing)",
         "A: no 1:1 reward-to-risk filter: the loss 'at the range ends' is read off his tool's curve before expiry (a model he does not give), and his own example falls short of 1:1",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)")),
    Rec("DXB-87", "PUirX0zWsjI#0", "Sheridan Risk Management", "BTC", "BTC_OPT", C87,
        "BTC 30-day ATM call calendar: whenever flat, at 17:35 IST, sell the call at the strike nearest BTC on the expiry nearest 30 days and buy the same strike's call on the later expiry nearest 51 days; out at 50% of its best possible result when the sold call settles, or when its loss reaches the debit; else when the sold call settles, the bought one sold then",
        ("A: taught on SPX: his 30-day at-the-money calendar (sell May 28, buy June 18, three weeks later) = the listed expiry nearest 30 days and the later one nearest 51 days, at the strike nearest BTC quoted on both; calls, as his",
         "C: no entry rule in the video: whenever flat, at 17:35 IST (C1)",
         "C: no exit in the video (his '7 to 9 days or so' is what he expects, not a rule): out at 50% of its best possible result at the sold call's expiry (the bought call by Black-Scholes at its entry mark IV with BTC at the strike, less the debit), or when its loss reaches the debit the desk sized it on (1 R); else when the sold call settles, the bought one sold then (C7)",
         "A: only the calendar: the double diagonal in the same video is not built (its bought legs and their expiries are never given)",
         "C: sized at 1% of the account on its loss under a 20% move of BTC (40% for an expiry beyond 8 days), as `Sized` sizes an uncovered structure (C14)",
         "A: two expiries make it 'uncovered' to the desk's worst-loss rule; with both calls at their intrinsic value a same-strike calendar loses its debit at any price, so that is the loss it is sized on; one at a time")),
    Rec("DXB-88", "iQrIP5inOZo#0", "Karl Domm - REAL P&L Trading", "BTC", "BTC_OPT", C88,
        "BTC PL5 put structure on the farthest expiry: whenever flat, at 17:35 IST, on the farthest listed expiry within 65 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry; no stop; else held to expiry",
        ("A: taught on SPX: his deltas and his 2 / 4 / 4 puts (1 / 2 / 2 per unit, his live size), one expiry; the deltas read from Delta's quotes at entry",
         "C: his 'close to 100 days to expiration' is beyond the 65 days the desk records: the farthest listed expiry within 65 days (C13)",
         "C: 'I enter on a schedule' (the schedule is never given): whenever flat, at 17:35 IST (C1)",
         "C: his targets are dollar sums for his size ($3,000 on 10 / 20 / 20, $500-1,000 on 1 / 2 / 2) with no share of anything: out at 50% of its best possible result at expiry (C7's target); no stop (he says he uses none); his 'time stop when the hedges become too weak' has no test, so it is not used",
         "C: no adjustments (he adjusts 'about every 10 days' by no stated rule) (C8)",
         "C: one at a time; sized at the most it can lose at expiry (C14)")),
    Rec("DXB-89", "nlp7ScpiMyU#0", "Karl Domm - REAL P&L Trading", "BTC", "BTC_OPT", C89,
        "BTC PL5 put structure, 30 days: whenever flat, at 17:35 IST, on the listed expiry nearest 30 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry; no stop; else held to expiry",
        ("A: taught on SPX: his deltas and his 2 / 4 / 4 puts (1 / 2 / 2 per unit), one expiry; the deltas read from Delta's quotes at entry",
         "C: no expiry in the video: the listed expiry nearest 30 days (C10)",
         "C: no entry rule: whenever flat, at 17:35 IST (C1)",
         "C: no target or time exit (his four management variables have no thresholds): out at 50% of its best possible result at expiry (C7's target); no stop (he says the structure's protection replaces stop losses)",
         "C: no adjustments (C8)",
         "C: one at a time; sized at the most it can lose at expiry (C14)")),
    Rec("DXB-90", "v0F83deGjtU#0", "Karl Domm - REAL P&L Trading", "BTC", "BTC_OPT", C90,
        "BTC PL5 put structure, 30 days, 1R stop: whenever flat, at 17:35 IST, on the listed expiry nearest 30 days buy 1 put nearest 30 delta, sell 2 nearest 18 delta and buy 2 nearest 3 delta; out at 50% of its best possible result at expiry, or when its loss reaches the most it can lose at expiry; else held to expiry",
        ("A: the same structure as DXB-89 (nlp7ScpiMyU), built as its own book: this video adds only that it opens for a debit about 95% of the time (not a filter) and an example closed after a month (not a rule)",
         "A: taught on SPX: his deltas and his 2 / 4 / 4 puts (1 / 2 / 2 per unit), one expiry; the deltas read from Delta's quotes at entry",
         "C: no expiry in the video: the listed expiry nearest 30 days (C10)",
         "C: no entry rule: whenever flat, at 17:35 IST (C1)",
         "C: no exit in the video: out at 50% of its best possible result at expiry, or when its loss reaches the risk the desk sized it on (1 R: the most it can lose at expiry) (C7)",
         "C: no adjustments (C8)",
         "C: one at a time; sized at the most it can lose at expiry (C14)")),
]


LIST4 = {r.sid for r in R3_A + R3_B + R3_C + R3_D + R3_E}
COMPLETED = set(globals().get("COMPLETED", set())) | LIST4
STRATEGIES.update({r.sid: r for r in R3_A + R3_B + R3_C + R3_D + R3_E})
