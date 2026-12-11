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
