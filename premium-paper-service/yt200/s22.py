"""Coder 22: R1-170 R2-030-2 R2-100 R2-165 R2-166 R2-189-1 R2-189-2 (RSI, averages, a percentage band and price structure on NIFTY's own chart)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, sig_from


# --------------------------------------------------------------------------------------- R1-170: the hourly view, the 5-minute entry
def _views(G, r, s, k=2):
    """hour by hour: the candle at which the RSI came back over its 50 line in direction s, for as long as that view stands, else -1. It ends when the RSI goes
    back through 50 or reaches 70 (30 for the put), or when the price tests the standing channel's line on that side"""
    out, on = np.full(len(G.c), -1), -1
    for i in range(1, len(G.c)):
        if not (np.isfinite(r[i]) and np.isfinite(r[i - 1])): continue
        if s * (r[i] - 50) <= 0: on = -1
        elif s * (r[i - 1] - 50) <= 0: on = i
        ln = P.trendline(G, i, s, k) if on >= 0 and P.structure(G, i, k) == s else None
        if on >= 0 and (s * (r[i] - 50) >= 20 or (ln is not None and (G.h[i] >= ln[0] if s > 0 else G.l[i] <= ln[0]))): on = -1
        out[i] = on
    return out


def _same_time(G, j, H):
    """the index in the finer chart H of the candle that ends together with candle j of G (-1: before H begins)"""
    f = np.flatnonzero(H.day == G.day[j]); n = j - int(np.argmax(G.day == G.day[j])) + 1
    return int(f[min(n * G.tf // H.tf, len(f)) - 1]) if len(f) else -1


@strat("R1-170", "RSI 50 line plus channel trend, enter after a retracement", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=1.0),
       notes="On the hourly chart NIFTY is in a rising channel and the RSI (14) drops under its 50 line and comes back over it. Then, on 5 minutes, the price "
             "must first pull back; the candle that closes above the last turning high buys the ATM call, with the stop under the pullback's low and a target "
             "of 1:1. The buying view is over when the hourly RSI reaches 70 or the price tests the top of the channel, until the next dip under 50. The mirror "
             "in a falling channel (RSI back under 50; over at 30 or at the lower line) buys the put. No trade in a sideways range or before a pullback.",
       filled="The video never says call or put, only 'buy in an uptrend, sell in a downtrend': calls and puts are bought, and the put rules are the exact mirror. The "
              "channel is drawn by hand: here it is the lines through the last two turning highs and the last two turning lows of the hourly chart, both rising "
              "or both falling, anything else is sideways. The stop is only shown on the screen, at the retracement: 1 point beyond it, 10 to 40 NIFTY points. "
              "The target is the small 1:1 of the 5-minute example ('no need to do more'); a trade also ends at the channel's line or RSI 70. 'Or some "
              "pattern' as the 5-minute entry is not explained and left out. ATM option of this week, 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    G, H = P.hist(D, 60, 20), P.hist(D, 5); r = G.ind("rsi", 14); view = {s: _views(G, r, s) for s in (1, -1)}; out, used = [], set()
    with np.errstate(invalid="ignore"): over = {s: sig_from(D, 60, s * (D.ind("rsi", 60, 14) - 50) >= 20) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); j = P.at(G, m)
        for s in (1, -1):
            if view[s][j] < 0 or P.structure(G, j) != s or P.bos(H, i, s) is None: continue
            a = P.last_swings(H, i - 1, s, 1)[0][0]                                             # the turning high that is broken now
            if (s, a) in used or a + 2 <= _same_time(G, int(view[s][j]), H): continue           # that pullback came before the RSI was back over 50
            c = float(D.Cf[m]); st = P.stop_by(D, s, m, float(np.nanmin(H.l[a + 1:i + 1]) if s > 0 else np.nanmax(H.h[a + 1:i + 1])))
            v, g = P.trendline(G, j, s, 2); far = v + g                                         # the channel's line in the running hour
            if s * (far - c) < 5: continue                                                      # the price is at the channel's line already
            used.add((s, a)); one = c + s * Q["rr_t"] * abs(c - st); out.append(I(D, s, m, st, tgt=min(one, far) if s > 0 else max(one, far), sig=over[s], tag="RSI back over 50, pullback broken" if s > 0 else "RSI back under 50, pullback broken"))
    return out


# --------------------------------------------------------------------------------------- R2-030-2: the daily averages
def _two_days(D, Q, pos, m):
    """the trader's stop: NIFTY has held above the retested average at two daily closes in a row since the entry (read at 15:14)"""
    if m < T("15:14") or pos.m0 >= 0: return None
    c = D.daily_series(50 if "50" in pos.tag else 20)[:, 3]
    return "NIFTY above the average for two days" if c[-1] > c.mean() and D.Cf[m] > c[1:].mean() else None


@strat("R2-030-2", "Short retests of the daily 20/50 SMA while price is below both", "buy",
       P=dict(expiry="next", maxn=1, t0="09:20", t1="14:45", near=.0015), manage=_two_days,
       notes="Only while NIFTY's last daily close is under both its 20-day and its 50-day average (SMA). When the price comes back up to one of the two (within 0.15%) and a "
             "15-minute candle closes red under it, the ATM put of next week is bought and held for days. Out when NIFTY has closed above that average on two "
             "days in a row, at the target, or after five sessions at 15:15. No calls: the trader buys nothing until the price closes back above both averages. "
             "A rare trade: it needs NIFTY under both averages and then a return to one of them.",
       filled="The video only says 'short' and names no instrument: the ATM put is bought, next week's because it is held for days. Only the short side is taught and "
              "played. The trader likes the 50-day average best, both are used. How near is near, the red 15-minute candle for the moment to buy, the hours (9:20 to "
              "14:45) and one position at a time are ours. No target is given: 2 x the risk, and as the stop is two days and not a distance, the average "
              "day's range of the last ten days stands for the risk. Five sessions at most are ours too, since the option does not live much longer. Left out: the "
              "side remark that an aggressive trader may buy at a support below the averages with a strict stop.")
def _(D, Q):
    y = D.daily_series(50)[:, 3]
    if len(y) < 50 or not (y[-1] < y[-20:].mean() and y[-1] < y.mean()): return []
    H = P.hist(D, 15); L = ((50, float(y[1:].mean())), (20, float(y[-19:].mean())))              # where the price meets the running day's average
    for i in H.today("09:20", "14:45"):
        for n, lv in L:
            if P.rejection(H, i, lv, -1, Q["near"] * lv):
                m = int(H.m[i]); return [I(D, -1, m, tgt=float(D.Cf[m] - 2 * P.adr(D)), carry=5, tag=f"retest of the {n}-day average")]
    return []


# --------------------------------------------------------------------------------------- R2-100: the 9:20 close and its band
@strat("R2-100", "Break of the 9:20 close plus or minus 0.4011%", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", pct=.4011, rr_t=3.0),
       notes="The close of NIFTY's first 5-minute candle (9:20) plus and minus 0.4011% gives two levels: 24,000 makes 24,096 and 23,903. A 5-minute candle that closes above "
             "the upper one buys the ATM call, one that closes below the lower one buys the ATM put; in between there is no trade. Stop beyond the broken "
             "level and the break candle, target 1:3. A second break on the same day is taken too, as in the trader's example, where the first try failed.",
       filled="The video names no option: the ATM option of this week is bought. It names no index either, but the prices on its charts (24,000 to 25,853) are NIFTY's. The "
              "stop is said loosely, 'below the level' or 'the candle's level': the farther of the two is used, 10 to 40 NIFTY points. '1:3 or 1:4' is said "
              "of the stop but can only mean the reward: 1:3 is used. A break is a 5-minute close beyond the level. Last entry at 14:45, out at 15:15 "
              "and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 1); x = float(H.c[H.off]) if H.n else np.nan; out = []
    if not np.isfinite(x): return out
    for i in H.today("09:20", "14:45"):                                                         # from the second candle on
        for s in (1, -1):
            lv = x * (1 + s * Q["pct"] / 100)
            if s * (H.c[i] - lv) > 0 >= s * (H.c[i - 1] - lv):
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])), rr=Q["rr_t"], tag="above the upper level" if s > 0 else "below the lower level"))
    return out


# --------------------------------------------------------------------------------------- R2-165, R2-166: a pullback to the averages, then a break
def _break_after(D, s, m0, m1, trig, far):
    """the first minute after m0, up to m1, in which NIFTY trades beyond trig in direction s; None if it goes beyond far first (or in the same minute)"""
    for q in range(m0 + 1, min(m1, 374) + 1):
        if D.L[q] < far if s > 0 else D.H[q] > far: return None
        if D.H[q] > trig if s > 0 else D.L[q] < trig: return q
    return None


@strat("R2-165", "2-minute 9/21 EMA pullback, red-green pattern break", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wait=3, rr_t=2.0),
       notes="2-minute NIFTY with EMA 9 and EMA 21. After EMA 9 has crossed above EMA 21 the trader does not buy the cross but waits for a small pullback: red candles that come "
             "back to EMA 9 or a little under it, with no close under EMA 21. The last red candle and the first green one after it are the pattern: when NIFTY passes "
             "its high within the next three candles, the ATM call is bought at once. Stop under the pattern's low, target 1:2, held through red candles until "
             "one of them is reached. The mirror after a cross down (green pullback, first red candle, break of the low) buys the put.",
       filled="The video never mentions options: the ATM option of this week is bought. EMA 8 and EMA 9 are used as the same line there: 9 is taken. The pattern is void when its "
              "low goes first. The stop is 1 point beyond the pattern, at least 5 points. Lots from the daily risk limit are left out: every account trades one "
              "lot. 9:20 to 14:45, out at 15:15 and three trades a day are ours. It differs from the older V487 in its chart (2 minutes, not 3), the "
              "touch of EMA 9, the two-candle pattern and one target of 1:2.")
def _(D, Q):
    H = P.hist(D, 2, 2); f, g = H.ind("ema", 9), H.ind("ema", 21); end = T("14:45"); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)
        if not s or P.color(H, i - 1) != -s: continue
        a = i - 1
        while a > 1 and P.color(H, a - 1) == -s: a -= 1                                         # the pullback: candles a .. i - 1
        w = slice(a - 1, i + 1); z = slice(a, i + 1)
        if not (s * (f[w] - g[w]) > 0).all() or not s * (H.c[a - 1] - f[a - 1]) > 0: continue   # the cross stands and the price came from beyond EMA 9
        if not ((H.l[z] <= f[z]) if s > 0 else (H.h[z] >= f[z])).any() or (s * (H.c[z] - g[z]) < 0).any(): continue
        hi, lo = max(H.h[i - 1], H.h[i]), min(H.l[i - 1], H.l[i]); trig, far = (hi, lo) if s > 0 else (lo, hi); m = int(H.m[i])
        q = _break_after(D, s, m, min(m + 2 * Q["wait"], end), trig, far)
        if q is not None: out.append(I(D, s, q, P.stop_by(D, s, q, far, least=5, most=100), rr=Q["rr_t"], ref=float(trig), tag="pullback pattern broken"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-166", "Hull Suite colour with EMA pullback and Heikin Ashi break", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", hull=165, near=.0004, pts_t=45.0),
       notes="5-minute NIFTY: the Hull Suite line (165) gives the side, green only calls, red only puts, and EMA 5 must stand on the same side of EMA 15. The "
             "price comes back to touch or nearly touch EMA 15; if it closes through it, there is no trade. Then the first green Heikin Ashi candle is waited "
             "for, and when NIFTY passes its high the ATM call is bought. The put is the mirror: Hull red, a recovery up to EMA 15, the first red Heikin Ashi "
             "candle, its low broken. Stop beyond the recent swing, target 45 NIFTY points.",
       filled="The video names no option: the ATM option of this week is bought. For a sale the trader calls the stop 'the recent swing low'; a short needs the swing high, so the stop "
              "is beyond the end of the pullback on both sides, 10 to 40 NIFTY points. The target of 100 to 150 points is Bank Nifty's (stop about 40 there): 100 / 2.2 = 45 "
              "on NIFTY. The Heikin Ashi candles are drawn without wicks, so the end of the body is their high or low. 'Kissing distance' = within 0.04%. "
              "The Hull colour compares the line with two candles before, as in the open script. Of the choices given, EMA 5/15 and 5 minutes, as on the chart shown, "
              "are used. A pullback that breaks the average is left out, not traded smaller. 9:20 to 14:45 and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); u, f, g = H.ind("hma", Q["hull"]), H.ind("ema", 5), H.ind("ema", 15); ho, _h, _l, hc = H.ind("ha"); col = np.sign(hc - ho); end = T("14:45"); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if u[i] > u[i - 2] else -1 if u[i] < u[i - 2] else 0
        if not s or col[i] != s or col[i - 1] != -s or not s * (f[i] - g[i]) > 0: continue               # the first Heikin Ashi candle back in the trend's colour
        a = i - 1
        while a > 1 and col[a - 1] == -s: a -= 1                                                # the pullback: candles a .. i - 1
        z = slice(a, i + 1); t = Q["near"] * g[i]
        if not ((H.l[z] <= g[z] + t) if s > 0 else (H.h[z] >= g[z] - t)).any() or (s * (H.c[z] - g[z]) < 0).any(): continue
        far = float(H.l[z].min() if s > 0 else H.h[z].max()); nx = next((x for x in range(i + 1, H.off + H.n) if col[x] == -s), None)
        q = _break_after(D, s, int(H.m[i]), end if nx is None else min(end, int(H.m[nx])), float(hc[i]), far)          # until the candles turn back again
        if q is not None: out.append(I(D, s, q, P.stop_by(D, s, q, far), pts=Q["pts_t"], tag="EMA 15 pullback, Heikin Ashi break"))
    return out


# --------------------------------------------------------------------------------------- R2-189: key levels and structure
def _steps(H, i, s, n=3):
    """the last n swing lows known at candle i, each higher than the one before (s 1), or the last n swing highs, each lower (s -1): the newest one, or None"""
    L = P.last_swings(H, i, -s, n); return L[0][1] if len(L) == n and all(s * (L[j][1] - L[j + 1][1]) > 0 for j in range(n - 1)) else None


def _broken_by_big(H, i, lv, s):
    """the level was closed through in direction s by a big candle and no candle has closed back since, up to candle i - 1; the break is at least two candles old"""
    q = i - 1
    while q > 0 and s * (H.c[q] - lv) > 0: q -= 1
    return 0 < q < i - 2 and P.strong(H, q + 1) == s


@strat("R2-189-1", "Trend key-level retest with a pin bar, 1:2 target", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=.0005, rr_t=2.0),
       notes="5-minute NIFTY in an uptrend: each of the last turning lows is higher than the one before. The key level is a resistance that a big green candle "
             "has broken, or the support made by the last higher low. When the price comes back to that level and prints a green pin bar (or an engulfing "
             "candle or morning star) that closes above it, the ATM call is bought; without such a candle there is no trade. Stop below the candle and the "
             "level, target 1:2. The mirror, with lower highs, a broken support or the last lower high and a bearish candle, buys the put.",
       filled="The video names no index, no option and no timeframe: NIFTY on 5 minutes and the ATM option of this week. Key levels were marked by hand: here a broken resistance is "
              "one of yesterday's high, low and close, recent 15-minute turning points, today's open and first 15 minutes, and round hundreds. 'At the level' = within 0.05%. "
              "A big candle: body 60% of its range and at least the average size. Three turning lows are needed for 'consecutive higher lows'. The stop is 10 "
              "to 40 NIFTY points. Only the long side is shown: the put is its mirror. 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.reversal(H, i)
        if not s or P.color(H, i) != s: continue
        low = _steps(H, i - 1, s)
        if low is None: continue
        m = int(H.m[i]); t = Q["near"] * H.c[i]; e = H.l[i] if s > 0 else H.h[i]
        L = [(abs(low - e), low, "support of the last higher low" if s > 0 else "resistance of the last lower high")] if P.rejection(H, i, low, s, t) else []
        L += [(abs(x - e), x, "broken resistance retested" if s > 0 else "broken support retested") for x in P.sr(D, m) if P.rejection(H, i, x, s, t) and _broken_by_big(H, i, x, s)]
        if L: _d, lv, tag = min(L); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, e) if s > 0 else max(lv, e)), rr=Q["rr_t"], tag=tag))
    return out


@strat("R2-189-2", "Short when support breaks the higher-low structure, 1:2", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", room=40.0, rr_t=2.0),
       notes="5-minute NIFTY in an uptrend of higher and higher turning lows; the last one is the marked support. When a candle closes below it, the structure is broken: no more "
             "buying, the trader looks for a short. A big red candle or a bearish engulfing candle that closes under the level confirms it and buys the ATM put; it "
             "may be the breaking candle itself or a later one, as long as no candle closes back above the level. Stop above that candle and the level, target "
             "1:2. The mirror, a close above the last lower high of a downtrend with a big green candle, buys the call.",
       filled="The video names no index, no option and no timeframe: NIFTY on 5 minutes and the ATM option of this week. 'Consecutive higher lows' = three turning lows in a row. A "
              "big candle: body 60% of its range and at least the average size; the engulfing candle shown swallows four candles, here the one before is enough. A later confirming candle must close within 40 points of the level, so that "
              "the stop above both still fits; the stop is 10 to 40 NIFTY points. Only the short is shown: the call is its mirror. 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); day = H.today("09:15", "14:45"); out = []
    for n, i in enumerate(day):
        for s in (1, -1):
            lv = P.bos(H, i, s)
            if lv is None or _steps(H, i - 1, -s) is None: continue                             # s -1: the last rising low of an uptrend is lost
            for q in day[n:]:
                if s * (H.c[q] - lv) <= 0: break                                                # the level was taken back
                if H.m[q] >= T("09:20") and (P.engulf(H, q) == s or P.strong(H, q) == s) and (q == i or abs(H.c[q] - lv) <= Q["room"]):
                    m = int(H.m[q]); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[q]) if s > 0 else max(lv, H.h[q])), rr=Q["rr_t"], tag="structure broken")); break
    return sorted(out, key=lambda x: x["m"])
