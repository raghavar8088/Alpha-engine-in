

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
