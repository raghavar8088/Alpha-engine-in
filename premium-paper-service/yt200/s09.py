"""Coder 9: R2-045 R2-049 R2-051 R2-054 R2-055 R2-065 R2-072-1 (closes outside the opening range, MACD at pivots, the 10 EMA alert candle, extremes of
the put-call ratio): direction rules read on NIFTY's own chart, all option buying."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, sig_from, first_break, close_beyond


@strat("R2-045", "15-minute opening range, 5-minute close outside it, 1:2", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", rr_t=2.0, chop=2),
       notes="The high and low of NIFTY's first 15 minutes are marked. A 5-minute candle closes above the high and the next one confirms it by closing above it "
             "too: the ATM call is bought. The mirror below the low buys the put; a mere touch is not enough. Stop just back inside the range, target 1:2. Once "
             "NIFTY has left the range and come back into it twice, the day counts as choppy and nothing more is bought.",
       filled="The video says to enter 'on confirmation' without saying which: here the next candle must close outside too, because it calls a return into the range a "
              "false breakout. The stop is only 'a predefined technical level': here just behind the broken side of the range, 10 to 40 NIFTY points away. 'Again "
              "and again in and out' is taken as two returns. Rising volume is an optional extra in the video and is not asked for; 'manage by market conditions' "
              "comes without a rule. The video names no option: the ATM option of this week is bought. Two trades a day, no entry after 14:45 and the exit at 15:15 "
              "are ours.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 15); out = []; last = back = held = 0
    for i in H.today("09:30", "14:45"):
        s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        back += bool(last and s != last); held = held + 1 if s and s == last else abs(s); last = s
        if back >= Q["chop"]: break
        if held == 2: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, hi if s > 0 else lo), rr=Q["rr_t"], tag="close outside the range, confirmed"))
    return out


def _pivot_lines(D):
    """the lines of TradingView's 'Pivot Points Standard' (traditional) for the day, from yesterday's high, low and close: P, R1 to R5, S1 to S5"""
    h, l, c = D.PH, D.PL, D.PC; p = (h + l + c) / 3
    return [p, 2 * p - l, 2 * p - h, p + h - l, p - h + l, 2 * p + h - 2 * l, 2 * p - 2 * h + l, 3 * p + h - 3 * l, 3 * p - 3 * h + l, 4 * p + h - 4 * l, 4 * p - 4 * h + l]


@strat("R2-049", "MACD crossover at a standard pivot level, target the next pivot", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=.0006, vol=1.5, rr_max=2.5),
       notes="5-minute NIFTY with the day's standard pivot lines and MACD. The MACD line crosses above its signal line while a pivot line holds the price up, or while "
             "the candle closes up through one on heavy volume: the ATM call is bought. The mirror buys the put. No trade between the lines, with a pivot right ahead, "
             "or when the next pivot is nearer than the stop. Stop just beyond the signal candle; target the next pivot, but at most 1:2.5, which the trader calls "
             "enough.",
       filled="The video names no option: the ATM option of this week is bought. Chart and MACD lengths are not said: 5 minutes, 12/26/9. 'Near a pivot' is judged by eye: "
              "here one of the last three candles came within 0.06% (about 15 points) of the line and all three closed on the right side of it. 'Huge volume' is 1.5 "
              "times the average candle, counted in NIFTY options near the money, as NIFTY itself has no volume. In one example the stop lies beyond the pivot instead "
              "of the candle: the candle is used, at least 10 points. Two trades a day, entries 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); ln, sg = H.ind("macd", 12, 26, 9)[:2]; L = _pivot_lines(D); vb = P.vol_bars(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.cross(ln, sg, i)
        if not s: continue
        c, m, j = float(H.c[i]), int(H.m[i]), i - H.off; tol = Q["near"] * c; ahead = [s * (v - c) for v in L if s * (v - c) > 0]; behind = [v for v in L if s * (c - v) > 0]
        if not ahead or not behind: continue
        room, v = min(ahead), min(behind, key=lambda x: abs(x - c)); x = H.l[i - 2:i + 1].min() if s > 0 else H.h[i - 2:i + 1].max()
        held = s * (x - v) <= tol and (s * (H.c[i - 2:i + 1] - v) > 0).all()
        broke = s * (H.c[i - 1] - v) <= 0 and j >= 3 and vb[j] >= Q["vol"] * vb[max(j - 20, 0):j].mean() > 0
        if not (held or broke): continue
        st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], most=300); r = abs(D.Cf[m] - st)
        if room >= max(r, tol): out.append(I(D, s, m, st, pts=min(room, Q["rr_max"] * r), tag="MACD cross, pivot " + ("held" if held else "broken")))
    return out


@strat("R2-051", "Opening range breakout on a 1-minute close, held to 15:29", "buy",
       P=dict(maxn=1, tx="15:29", rng=15),
       notes="The high and low of NIFTY's first 15 minutes are marked. The first 1-minute candle that closes above the high buys the ATM call, the first that closes "
             "below the low the ATM put, whenever it comes. There is no target: the trade ends when a later 1-minute candle closes beyond the other side of the range, "
             "else at 15:29. One trade a day. The video is itself a test of this rule on five years, and its verdict is that it loses once today's futures charges "
             "are paid.",
       filled="The video tests first ranges of 5, 15, 30 and 60 minutes side by side: 15 minutes is played here, the length its costs and its year-by-year table are worked "
              "out on. The video names no option, it trades one lot of the NIFTY future: the ATM option of this week is bought.")
def _(D, Q):
    n = Q["rng"]; hi, lo = P.first_range(D, n); b = first_break(D, hi, lo, n, 372)
    if b is None: return []
    s, m = b; return [I(D, s, m, sig=close_beyond(D, lo if s > 0 else hi, s), tag="first close outside the range")]


def _alerts(H, e, s, n):
    """today's alert candles on side s of the average e: a candle against the trend that stays clear of the line, after at least n candles in a row of the
    trend's colour that closed on that side of it (several alert candles may follow each other)"""
    with np.errstate(invalid="ignore"): clear = H.l > e if s > 0 else H.h < e; col = np.sign(H.c - H.o); run = (col == s) & (s * (H.c - e) > 0)
    out = []
    for i in H.today("09:15", "14:45"):
        if col[i] != -s or not clear[i]: continue
        k = i - 1
        while k > n and col[k] == -s and clear[k]: k -= 1
        if run[k - n + 1:k + 1].all(): out.append(i)
    return out


@strat("R2-054", "10 EMA alert candle broken in the trend's direction, 5-minute", "buy",
       P=dict(maxn=5, t0="09:20", t1="14:45", run=2, far=40.0),
       notes="5-minute NIFTY with a 10 EMA. The price runs above the line and, after two or more green candles, a red one follows that does not touch the line: the alert "
             "candle. When NIFTY then breaks its high, the ATM call is bought; under the line everything is mirrored for the put. A newer alert candle replaces the older "
             "one, and a touch of the line ends the setup. Stop at the 10 EMA. Half leaves at 1:1, the rest rides until a 5-minute candle closes across the line.",
       filled="The video gives two exits: 1:1 for beginners, and for the practised riding the trade with a trailing stop until a candle closes across the average. Half "
              "the position does each, and the average itself is the trailing stop. 15-minute candles are allowed too, 5 minutes is what the trader recommends. How soon the break must come is not said: the alert candle counts until it is broken "
              "or replaced or the line is touched. A stop that looks too big is to be skipped: here one of more than 40 NIFTY points. The video names no option: the ATM "
              "option of this week is bought. At most five trades a day, the number the trader reckons with; entries 9:20 to 14:45 and the exit at 15:15 are ours. The "
              "same rule on daily candles, taught for swing trades, is not played.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 10); a = H.off; line = e[a - 1 + np.searchsorted(H.m[a:], np.arange(375), side="right")]; end = T("14:45"); out = []
    for s in (1, -1):
        with np.errstate(invalid="ignore"): ex = sig_from(D, 5, s * (H.c[a:] - e[a:]) < 0)
        al = _alerts(H, e, s, Q["run"])
        for i, nx in zip(al, al[1:] + [None]):
            lv = float(H.h[i] if s > 0 else H.l[i]); q = int(H.m[i]) + 1; w = slice(q, (end if nx is None else int(H.m[nx])) + 1)
            with np.errstate(invalid="ignore"): hit, lost = (D.H[w] > lv, D.L[w] <= line[w]) if s > 0 else (D.L[w] < lv, D.H[w] >= line[w])
            f = np.flatnonzero(hit | lost)
            if not len(f) or lost[f[0]]: continue
            m = q + int(f[0])
            if s * (lv - line[m]) <= Q["far"]: out.append(I(D, s, m, P.stop_by(D, s, m, line[m], least=5, most=300), rr=1.0, ref=lv, itgt2=None, sig=ex, tag="alert candle broken"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-055", "First 15-minute candle broken by a close, previous candle stop, one trade", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", rr_t=2.0, big=1.5),
       notes="NIFTY's first 15-minute candle is marked. The first 5-minute candle that closes above it buys the ATM call, the first that closes below it the ATM put. The "
             "stop is behind the candle before the breakout candle and never wider; when the breakout candle is a big one, its own end is used if that is nearer. Target "
             "twice the risk. After one target or one stop there is no further trade that day.",
       filled="The target is left to the viewer (one example shows 77 points): twice the risk is ours. The entry chart is not named; the trader points at a 10:20 candle, "
              "which fits 5 minutes. A big candle is 1.5 times the average one here, and the stop is at least 10 NIFTY points. Half a candle as the stop and yesterday's support are mentioned in passing, in a part "
              "where the captions have gaps, too unclear to follow: left out. The video names no option: the ATM option of this week is bought. No entry after 14:45 and "
              "the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 15)
    for i in H.today("09:30", "14:45"):
        s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if not s: continue
        m = int(H.m[i]); x = H.l if s > 0 else H.h; far = float(x[i - 1])
        if P.rng(H, i) >= Q["big"] * H.atr(i - 1): far = s * max(s * far, s * float(x[i]))
        return [I(D, s, m, P.stop_by(D, s, m, far, most=300), rr=Q["rr_t"], tag="first candle broken")]
    return []


def _pcr(D, width=10):
    """P.pcr at the end of every minute at once [375]: open puts per open call of this week's options, ATM +- width strikes"""
    if "s09pcr" not in D._oc:
        ks = np.array(D.strikes()); z = np.zeros((2, len(ks), 375))
        for a, s in enumerate((1, -1)):
            for b, K in enumerate(ks):
                o = D.opt(s, int(K), 0)
                if o is not None: z[a, b] = np.nan_to_num(E.ffill(o["oi"]))
        with np.errstate(invalid="ignore", divide="ignore"):
            w = abs(ks[:, None] - np.floor(D.Cf / 50 + .5) * 50) <= 50 * width; c, p = (z[0] * w).sum(0), (z[1] * w).sum(0); D._oc["s09pcr"] = np.where(c > 0, p / c, np.nan)
    return D._oc["s09pcr"]


@strat("R2-065", "Put-call ratio at 0.6 or 1.6 near support or resistance, round-level entry", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", low=.6, high=1.6, calm=.1, sl=50.0, rr_t=2.0),
       notes="The put-call ratio of NIFTY's options is read live, every minute. When it reaches 0.6 or lower with NIFTY near a support, the next round 50 level above the price "
             "is marked at the end of that 5-minute candle, and the ATM call is bought when NIFTY goes above it. At 1.6 or higher, near a resistance, the mirror buys the put. "
             "Around 1 the ratio says nothing and there is no trade. Stop 50 NIFTY points, target twice that. The ratio seldom gets that far: expect a trade on "
             "about one day in six.",
       filled="The trader reads the ratio in a broker's app; here it is counted from the open contracts of this week's options, ten strikes each side of the money. The stop "
              "of 50 points is that of the trader's own call of the day; on the chart it is drawn 'around 18,000' for an entry above about 18,150. Support and resistance are "
              "judged by eye: here yesterday's high, low and close, the turning points of the last days and the round hundreds, no farther off than those 50 points. For the "
              "put side no trigger is given: the mirror is ours. The target is 1.5 or 2 times the stop: 2 is used. A marked level counts until the ratio is back near 1 "
              "(0.9 or 1.1), a candle closes beyond the stop or a new level is marked. Holding overnight is only mentioned as a possibility. The video names no option: the "
              "ATM option of this week is bought. Two trades a day, entries 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); pc = _pcr(D); rows = []; out = []; sl = Q["sl"]
    for i in H.today("09:19", "14:45"):
        m, c = int(H.m[i]), float(H.c[i]); g = pc[H.t0[i]:m + 1]; s = 1 if (g <= Q["low"]).any() else -1 if (g >= Q["high"]).any() else 0; lv = None
        if s and any(s * (c - v) >= 0 and s * ((H.l[i] if s > 0 else H.h[i]) - v) <= sl for v in P.sr(D, m)): lv = 50.0 * (np.floor(c / 50) + 1 if s > 0 else np.ceil(c / 50) - 1)
        rows.append((m, s, lv, c, s * np.nanmin(s * g) if s else 0.0))
    for k, (m, s, lv, _c, r) in enumerate(rows):
        if lv is None: continue
        z = next((b for b, _s, x, c, _r in rows[k + 1:] if x is not None or s * (pc[b] - 1) >= -Q["calm"] or s * (c - lv) <= -sl), T("14:45")); w = slice(m + 1, z + 1)
        with np.errstate(invalid="ignore"): f = np.flatnonzero(D.H[w] > lv if s > 0 else D.L[w] < lv)
        if len(f): out.append(I(D, s, m + 1 + int(f[0]), lv - s * sl, rr=Q["rr_t"], ref=float(lv), tag=f"ratio {r:.2f}, through {lv:.0f}"))
    return out


@strat("R2-072-1", "15-minute opening range close breakout, out on a close back inside", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45"),
       notes="NIFTY's high and low from 9:15 to 9:30 are marked. The first 15-minute candle that closes above the high buys the ATM call, the first that closes below the low "
             "the ATM put; a touch or a wick does not count. There is no target and no stop in points: out when a 15-minute candle closes back inside the range, else at the "
             "end of the day. One trade a day.",
       filled="For the exit the video only says the end of the day: 15:15 here, with no entry after 14:45. Trading again after an exit is not spoken of, but the trader's own "
              "test counts one trade for each of the 77 days with a breakout: so one trade a day. The trader trusts a break by the very first candle (closing at 9:45) less, "
              "yet gives no rule to leave it out and counts it in the test: it is taken. A small stop of 20 to 30 points is advised against, so there is none. The video "
              "names no option for this rule: the ATM option of this week is bought.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); b = first_break(D, hi, lo, 15, "14:45", tf=15)
    if b is None: return []
    s, m = b; c = D.bars(15).c
    with np.errstate(invalid="ignore"): back = c <= hi if s > 0 else c >= lo
    return [I(D, s, m, sig=sig_from(D, 15, back), tag="15-minute close outside the range")]
