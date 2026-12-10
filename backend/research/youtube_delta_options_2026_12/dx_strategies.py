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
