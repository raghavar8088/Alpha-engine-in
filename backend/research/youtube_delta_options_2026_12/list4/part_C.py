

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
