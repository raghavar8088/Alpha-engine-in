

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
