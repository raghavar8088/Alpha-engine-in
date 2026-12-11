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
