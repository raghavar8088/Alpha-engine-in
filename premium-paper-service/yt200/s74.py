"""Coder 74: R1-237 (3-minute Heikin Ashi, RSI 50, Parabolic SAR), R2-261 (1-minute RSI through 60 in the first hour), R2-169 (Bollinger reversal), R2-213
(DEMA 100, 10 and 20 EMA, MACD), R1-264 (put-call ratio at a retracement), R2-194 (two anchored VWAPs, 1 hour), R2-243 (slow pullback of a fast move), R2-266
(option above its VWAP band, 1-minute Heikin Ashi), R2-149 (one premium price on two options)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, touch_after, opt_intent, opt_bars, NAN


# ------------------------------------------------------------------------------------------------------ R1-237
def _dots(h, l, start=.02, inc=.02, mx=.2):
    """Parabolic SAR -> (side +1 dots below / -1 above at each candle, the dot that stands while the NEXT candle runs: known at this one's close)"""
    ok = np.isfinite(h) & np.isfinite(l); H, L = h[ok].tolist(), l[ok].tolist(); n = len(H); d, x = np.full(n, np.nan), np.full(n, np.nan)
    if n < 3: return np.full(len(h), np.nan), np.full(len(h), np.nan)
    up, af, ep, sar = True, start, H[0], L[0]
    for i in range(1, n):
        nxt = sar + af * (ep - sar)
        if up:
            nxt = min(nxt, L[i - 1], L[i - 2] if i >= 2 else L[i - 1])
            if L[i] < nxt: up, nxt, ep, af = False, ep, L[i], start
            elif H[i] > ep: ep, af = H[i], min(af + inc, mx)
        else:
            nxt = max(nxt, H[i - 1], H[i - 2] if i >= 2 else H[i - 1])
            if H[i] > nxt: up, nxt, ep, af = True, ep, H[i], start
            elif L[i] < ep: ep, af = L[i], min(af + inc, mx)
        sar = nxt; d[i] = 1 if up else -1; y = sar + af * (ep - sar); x[i] = min(y, L[i], L[i - 1]) if up else max(y, H[i], H[i - 1])
    a, b = np.full(len(h), np.nan), np.full(len(h), np.nan); a[ok], b[ok] = d, x; return a, b


@strat("R1-237", "3-minute Heikin Ashi with RSI 50 and Parabolic SAR", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", least=5.0, flat=3, look=10),
       notes="3-minute NIFTY drawn as Heikin Ashi candles. The set-up is the first candle at which all three agree: the candle is green, RSI is above 50 and the Parabolic SAR dots "
             "are below the candles; the ATM call is bought as soon as NIFTY trades above that candle's high, as long as the three still agree. The stop is at the SAR dot; half "
             "leaves at 1:1, and from then on the stop of the other half follows the dots until it is hit. The exact opposite (red candle, RSI under 50, dots above, the candle's low "
             "broken) buys the ATM put. At most three trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY, with no numbers to scale. It names no option: the ATM option of this week is bought. The settings are not stated: RSI 14 "
              "and SAR 0.02 / 0.02 / 0.2, both worked out on the Heikin Ashi candles, which is what a chart drawn that way shows. The target is given as 1:2, but the second half is "
              "only trailed, and the trader's own example ran to 1:3 that way: so it has no fixed target. 'No trade in a flat market' is told by what they describe, RSI swinging "
              "around 50: if it has crossed 50 three times or more within the last ten candles, the set-up is passed over. The stop is at least 5 NIFTY points away. Hours (9:20 to "
              "14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 3); o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); r = E.rsi(c, 14); d, dot = _dots(h, l); a = H.off; out = []; q = np.arange(375)
    with np.errstate(invalid="ignore"):
        side = np.sign(r - 50); turn = np.concatenate([[0], (side[1:] * side[:-1] < 0).astype(int)]); good = {s: (side == s) & (s * (c - o) > 0) & (d == s) for s in (1, -1)}
        last = a + q // 3 - 1; end = q % 3 == 2; now = np.minimum(last + 1, len(c) - 1)                      # the candle before the running one, and that one at its end
        hit = {s: (s * ((D.L if s > 0 else D.H) - dot[last]) <= 0) & (d[last] == s) | end & (d[now] == -s) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        for s in (1, -1):
            if not good[s][i] or (i > a and good[s][i - 1]) or turn[max(i - Q["look"] + 1, 0):i + 1].sum() >= Q["flat"]: continue
            lv = float(h[i] if s > 0 else l[i]); k = i; m = None                                               # the order waits while the three agree
            while k < len(c) and good[s][k] and m is None: m = touch_after(D, lv, s, int(H.m[k]), min(int(H.m[k]) + 3, T("14:45"))); k += 1
            if m is None or m < T("09:20"): continue
            st = float(dot[k - 1]); st = lv - s * max(s * (lv - st), Q["least"])
            if s * (D.Cf[m] - st) < 2 or s * (lv + s * abs(lv - st) - D.Cf[m]) < 1: continue                  # the minute ended at the stop or at the first target
            x = np.flatnonzero((s * ((D.H if s > 0 else D.L) - (2 * lv - st)) >= 0) & (q > m)); ex = hit[s] & (q > x[0]) if len(x) else np.zeros(375, bool)
            out.append(I(D, s, m, st, rr=1.0, ref=lv, itgt2=None, sig=ex, tag="three agree, candle broken"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-261
@strat("R2-261", "1-minute RSI falls through 60 in the first hour, exit at RSI 40", "buy",
       P=dict(maxn=10, t0="09:16", t1="10:14", hi=60.0, lo=40.0, least=15.0, most=45.0),
       notes="Only in the first hour: on the 1-minute NIFTY chart RSI is watched from the second candle on (the 9:15 one is ignored). When a candle closes with RSI down through 60, "
             "the ATM put is bought on the next candle and sold when RSI reaches 40. The stop is above the high of that candle, but at least 15 NIFTY points away; a candle that "
             "would need 45 points or more is skipped. The mirror, RSI up through 40, buys the ATM call and sells it at RSI 60. No new trade after 10:15, and none after two losing "
             "trades.",
       filled="The video trades Bank Nifty: played on NIFTY, with its points divided by 2.2: the smallest stop of 30 to 35 points becomes 15, the stop of about 100 that is too wide "
              "becomes 45. Only the put side is taught; the call side is our mirror. The trader also draws a line at 30 but never uses it. RSI has the usual length of 14, and "
              "'touches 40' is read at the end of each minute. A trade still open at 10:15 is kept until RSI 40, the stop or 15:15. The strike is not stated: ATM of this week. "
              "The number of trades is not limited in the video except by the two losses, which are counted here over calls and puts together.")
def _(D, Q):
    H = P.hist(D, 1, 2); r = H.ind("rsi", 14); a = H.off; out = []; t = r[a:a + 375]
    with np.errstate(invalid="ignore"): ex = {-1: t <= Q["lo"], 1: t >= Q["hi"]}
    for i in H.today("09:16", "10:14"):
        s = -1 if r[i - 1] >= Q["hi"] > r[i] else 1 if r[i - 1] <= Q["lo"] < r[i] else 0
        if not s: continue
        m = int(H.m[i]); w = max(s * (H.c[i] - (H.l[i] if s > 0 else H.h[i])) + 1.0, Q["least"])
        if w < Q["most"]: out.append(I(D, s, m, float(D.Cf[m] - s * w), sig=ex[s], max_losses=2, tag=f"RSI {'down through 60' if s < 0 else 'up through 40'}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-169
@strat("R2-169", "Bollinger band reversal with Supertrend or MACD agreeing, 5 minutes", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=12, least=5.0, most=100.0),
       notes="5-minute NIFTY with Bollinger Bands (20, 2); the break of a band alone is not traded. After a candle has gone under the lower band, a green candle must follow, and the "
             "ATM call is bought when the very next candle goes above that green candle's high, but only if a second indicator agrees: Supertrend shows buy, or MACD has crossed "
             "above its signal line since the band was broken. If the high is not broken, the next green candle is waited for. The stop is just under the low made at the band, and "
             "the call is sold as soon as NIFTY crosses the upper band. The mirror at the upper band buys the ATM put.",
       filled="The video trades Bank Nifty and shares: played on NIFTY, with no numbers to scale. It names no option: the ATM option of this week is bought. The settings are not "
              "clear in the captions: the usual ones are used (Bollinger 20 / 2, Supertrend 10 / 3, MACD 12 / 26 / 9). The trader asks for a second or third indicator to confirm and shows "
              "Supertrend and MACD; one of the two is enough here. The stop is taught for the sell side only (the high just made); the call side has the mirror, and the put is sold at "
              "the lower band like the call at the upper one. A broken band counts for 12 candles (one hour) or until the other band is reached. The upper band is the one of the last "
              "finished candle. That narrow bands mean little movement is only a remark: left out, and so are the 3- and 15-minute charts and the double top and bottom at the end. Ours: "
              "9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); lo, _m, up = H.ind("bb", 20, 2.0); dr = H.ind("st", 10, 3.0)[1]; g = H.ind("macd", 12, 26, 9)[2]; a = H.off; out = []; q = np.arange(375); last = a + q // 5 - 1
    for s in (1, -1):
        near, far = (lo, up) if s > 0 else (up, lo); x, y = (H.l, H.h) if s > 0 else (H.h, H.l); b = e = None; ext = NAN    # b: the first candle beyond the band, e: the latest one
        with np.errstate(invalid="ignore"): ex = s * ((D.H if s > 0 else D.L) - far[last]) > 0
        for i in range(a, a + H.n):
            if not (np.isfinite(H.c[i]) and np.isfinite(near[i])): continue
            if s * (y[i] - far[i]) >= 0: b = None                                                           # the other band has been reached: over
            out_ = s * (x[i] - near[i]) < 0
            if b is not None:
                ext = s * min(s * ext, s * x[i]); m0 = int(H.m[i])
                if P.color(H, i) == s and T("09:20") <= m0 <= T("14:45") and (dr[i] == s or (s * g[i] > 0 and (s * g[b - 1:i] <= 0).any())):
                    m = touch_after(D, float(y[i]), s, m0, min(m0 + 5, T("14:45")))
                    if m is not None and not ex[m]:
                        st = P.stop_by(D, s, m, s * min(s * ext, float(np.nanmin(s * (D.L if s > 0 else D.H)[m0:m + 1]))), Q["least"], Q["most"])
                        out.append(I(D, s, m, st, ref=float(y[i]), sig=ex, tag="back from the lower band" if s > 0 else "back from the upper band")); b = None; continue
            if out_:
                e = i
                if b is None: b, ext = i, float(x[i])
            elif b is not None and i - e >= Q["wait"]: b = None
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-213
@strat("R2-213", "DEMA 100 with 10 and 20 EMA, MACD and ATR on 1 minute, first two hours", "buy",
       P=dict(maxn=3, t0="09:20", t1="11:00", tx="11:15", low=18.0, rr_t=2.0),
       notes="A 1-minute scalp against the last move, only in the morning: signals from 9:20 to 11:00, all out at 11:15. When the 10 EMA and the 20 EMA both stand above the 100 DEMA "
             "(the double EMA) and MACD, after a rise above zero, falls under its signal line, the price is taken to be too high and the ATM put is bought. When MACD has fallen to "
             "-18, the ATM call is bought. The stop of the put is above the top of the rise, that of the call under the candle, 10 to 40 NIFTY points away; the target is twice that. "
             "At most three trades, and the day is over after the first winning one.",
       filled="The video trades Bank Nifty: played on NIFTY; its MACD level of -40 for the call becomes -18 (divided by 2.2). It speaks of a short sale: here the ATM put of this week is bought. "
              "The rules are loose and partly contradict each other. 'MACD negative while all three indicators are at their highest point' is read as MACD under its signal line after a rise; "
              "'ATR positive' is always true and adds nothing. For the call only the MACD level is named. A stop is asked for, but no level is given; the target, twice the stop, "
              "is ours. The day's goal of 1 to 2% is read as one winning trade, 'one to two hours in the golden morning period' as 9:15 to 11:15. MACD is the usual 12 / 26 / 9. Left "
              "out: the M shape, which is only circled on the chart, and the 5-minute chart for beginners.")
def _(D, Q):
    H = P.hist(D, 1, 3); d, f, g = H.ind("dema", 100), H.ind("ema", 10), H.ind("ema", 20); ln, _s, z = H.ind("macd", 12, 26, 9); out = []; k = {"max_wins": 1}
    for i in H.today("09:20", "11:00"):
        m = int(H.m[i])
        if ln[i] <= -Q["low"] < ln[i - 1]: out.append(I(D, 1, m, P.stop_by(D, 1, m, H.l[i]), rr=Q["rr_t"], tag="MACD very low", **k))
        elif z[i] < 0 <= z[i - 1] and ln[i] > 0 and min(f[i], g[i]) > d[i]:
            j = i - 1
            while j > max(i - 60, 0) and z[j] >= 0: j -= 1                                                 # where this rise began: MACD crossed above its signal line
            out.append(I(D, -1, m, P.stop_by(D, -1, m, float(np.nanmax(H.h[j:i + 1]))), rr=Q["rr_t"], tag="averages above the DEMA, MACD turns down", **k))
    return out


# ------------------------------------------------------------------------------------------------------ R1-264
@strat("R1-264", "Put-call ratio taken only with the trend at a Fibonacci retracement", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", fibs=(.382, .5), mid=1.0, rr_t=2.0),
       notes="The put-call ratio is never traded alone, only with the trend and at a retracement. In an uptrend NIFTY gives back 38.2% or 50% of its last upward move on the "
             "15-minute chart; if the ratio of open puts to open calls is then below 1, a 5-minute candle that touches that level and closes back up from it buys the ATM call. In a "
             "downtrend a bounce to the same levels of the last downward move, with the ratio above 1 and a candle that turns down there, buys the ATM put. The stop is just beyond "
             "the level and the candle, 10 to 40 NIFTY points away; the target is twice that. At most two trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY. It names no option: the ATM option of this week is bought. The trader calls a ratio of 0.5 to 0.6 oversold and 1.75 "
              "overbought, but at a retracement accepts below 1 in an uptrend and above 1 in a downtrend as well: these wider limits are used, because the ratio here counts this week's open "
              "contracts over ten strikes each side of the money, not the whole chain, and hardly ever gets as far as 0.6 or 1.75. The trend is NIFTY against its 15-minute EMA 20 and yesterday's "
              "close, and the last move is the one between the last two turning points. 'Find the entry with patterns' is read as the candle that turns at the level. The 5-minute "
              "chart, the stop, the target, the hours (9:20 to 14:45, out at 15:15) and two trades a day are ours: none is given.")
def _(D, Q):
    H, Z = P.hist(D, 5), P.hist(D, 15, 6); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); w = P.leg(Z, P.at(Z, m), 2)
        if w is None: continue
        a, b, s, e = w; x = next((x for x in Q["fibs"] if (e, x) not in used and P.rejection(H, i, P.fib(a, b, x), s)), None)
        if x is None or not s * (H.c[i] - a) > 0 or P.view(D, m) != s: continue
        r = P.pcr(D, m); lv = P.fib(a, b, x)
        if not (r < Q["mid"] if s > 0 else r > Q["mid"]): continue
        used.add((e, x)); far = min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])
        out.append(I(D, s, m, P.stop_by(D, s, m, float(far)), rr=Q["rr_t"], tag=f"{100 * x:.0f}% retracement, ratio {r:.2f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-194
def _anchored(D, nd=3):
    """hourly candles of NIFTY with two anchored averages: of the highs since the highest hourly candle of the last nd sessions, of the lows since the lowest one (each
    candle weighs its minutes) -> (candles, average of the highs, average of the lows)"""
    if "s74anchor" not in D._oc:
        H = P.hist(D, 60, 6); B = D.IX.bars_all(60); n = B["e"] - B["a"] + 1; k = len(H.c)
        w = np.concatenate([n[np.isfinite(B["c"][i])] for i in range(max(D.ix - 6, 0), D.ix)] + [n]).astype(float); ix = np.flatnonzero((H.day >= 1) & (H.day <= nd)); L = []
        for x, j in ((H.h, ix[np.argmax(H.h[ix])]), (H.l, ix[np.argmin(H.l[ix])])):
            ok = np.isfinite(x) & (np.arange(k) >= j); s, c = np.cumsum(np.where(ok, x, 0.0) * w), np.cumsum(w * ok); L.append(np.where(ok, s / np.maximum(c, 1.0), np.nan))
        D._oc["s74anchor"] = (H, *L)
    return D._oc["s74anchor"]


@strat("R2-194", "Anchored VWAP from recent swing high and low, second hourly close beyond both", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", days_=3, jump=1.2, rr_t=2.0),
       notes="1-hour NIFTY. On the highest and on the lowest hourly candle of the last three days an anchored VWAP is started, one made of the highs, one of the lows; the two lines "
             "are support and resistance. When one hourly candle closes below both lines and the next one closes below them too, the ATM put is bought; two closes above both lines "
             "buy the ATM call. Later in such a move an hourly candle that comes back to the nearer line and closes away from it again is an entry too. The stop is just behind that "
             "line, 10 to 40 NIFTY points away; the target is twice that; at most two trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY. Its captions are very garbled. NIFTY has no volume: every minute counts the same in the two averages, and the condition that the "
              "swing candles have good volume is left out. Of 'two to four days' back, three are used, without today. The trader makes no trade on the first candle after a jump at "
              "the open (435 Bank Nifty points in the example, about 1.2%): the first hourly candle is passed over when NIFTY has gone 1.2% or more from yesterday's close. A bear "
              "spread is offered as the other way to trade it: only the put is bought. No stop, target or strike is given ('book when a fair move has come'): the stop behind the "
              "line, 1:2 and the ATM option of this week are ours, like the hours (hourly closes from 10:15 to 14:15, out at 15:15) and two trades a day.")
def _(D, Q):
    H, up, dn = _anchored(D, Q["days_"]); out = []; hi, lo = np.maximum(up, dn), np.minimum(up, dn)
    with np.errstate(invalid="ignore"): st = np.where(H.c > hi, 1, np.where(H.c < lo, -1, 0))
    big = max(abs(H.h[H.off] - D.PC), abs(H.l[H.off] - D.PC)) >= Q["jump"] / 100 * D.PC                     # the jump at the open: False while the first candle runs
    for i in H.today("09:20", "14:45"):
        s = int(st[i])
        if not s or st[i - 1] != s or (big and i == H.off): continue
        lv = float(hi[i] if s > 0 else lo[i]); m = int(H.m[i]); first = st[i - 2] != s or (big and i == H.off + 1)
        if first or P.rejection(H, i, lv, s): out.append(I(D, s, m, P.stop_by(D, s, m, lv), rr=Q["rr_t"], tag="second close beyond both lines" if first else "back at the line and away again"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-243
def _slow(H, i, s, big=2.5, most=4, look=24):
    """5-minute candles read in direction s (s -1: upside down): a fast wave of at most `most` candles, then a slow way back with small candles that has not covered it by candle
    i -> (index of the wave's end, its start price, its end price, the far point of the way back) as real prices, or None"""
    y, x = (H.h, H.l) if s > 0 else (-H.l, -H.h); a = max(H.off, i - look); t = a + int(np.argmax(y[a:i + 1])); b = max(H.off, t - most + 1); j = b + int(np.argmin(x[b:t + 1])); n = t - j + 1
    w = float(y[t] - x[j])
    if i - t < max(5, 2 * n) or not w >= big * H.atr(j - 1): return None
    p = float(np.min(x[t + 1:i + 1])); r = H.h - H.l
    return (t, s * float(x[j]), s * float(y[t]), s * p) if .3 <= (y[t] - p) / w <= .9 and np.mean(r[t + 1:i + 1]) <= .75 * np.mean(r[j:t + 1]) else None


@strat("R2-243", "1-minute break after a slow pullback of a fast move, target 1:1", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", near=20.0),
       notes="Read on the 5-minute chart, traded on the 1-minute chart. A fast first wave (up to four 5-minute candles, at least 2.5 times as high as an average candle) is given "
             "back only slowly: smaller candles, at least twice as many as the wave had, that take back between 30% and 90% of it, with a support close by. When a 1-minute candle "
             "then closes above the last small high of this pullback, the ATM call is bought, with the stop below the pullback and the target at 1:1; only when the trend is up and "
             "the day did not open with a gap down, half goes on to 1:2 with the stop at cost. The mirror after a fast fall buys the ATM put. Each wave is traded once, at most three "
             "trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY; its stop of about 70 points is about 32 on NIFTY, here 10 to 40 as the pullback gives it. It names no option: the ATM option of this "
              "week is bought. The trader marks everything by hand on one example (three candles up, eight to ten small ones back, about 70% given back): the limits above, with candles at most three "
              "quarters as high as the wave's, five of them at least and two hours at most, are the general rule we read in it. The level to break is not described: the last 1-minute high with "
              "three lower candles on each side. Supports: yesterday's high, low and close, 15-minute "
              "turning points and round hundreds, at most 20 points from the pullback's end; the trader reads one on the 1-hour chart. The put side is our mirror: they only mention a "
              "5-minute M pattern for it. The trend is NIFTY against its 15-minute EMA 20 and yesterday's close. 'In an uptrend up to 1:4 with a trailing stop' is played as 1:2 for half. "
              "Hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H, F = P.hist(D, 5), P.hist(D, 1, 1); out = []; used = set(); end = T("14:45"); gap = P.gap_kind(D)
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            w = _slow(H, i, s)
            if w is None or (s, w[0]) in used: continue
            t, base, top, p = w; m0 = int(H.m[i])
            if not any(abs(v - p) <= Q["near"] for v in P.sr(D, m0)): continue
            for q in range(m0 + 1, min(m0 + 5, end) + 1):
                j = F.off + q; z = (D.L if s > 0 else D.H)[q]
                if not np.isfinite(F.c[j]): continue
                p = s * min(s * p, s * float(z))
                if s * (p - base) <= 0: break                                                                # the whole wave has been given back
                L = P.last_swings(F, j, s, 1, 3)
                if not L or L[0][0] - F.off <= H.m[t] or not s * (top - L[0][1]) > 0: continue
                if s * (F.c[j] - L[0][1]) > 0 >= s * (F.c[j - 1] - L[0][1]):
                    used.add((s, t)); st = P.stop_by(D, s, q, p); more = {"itgt2": float(D.Cf[q] + 2 * s * abs(D.Cf[q] - st)), "ibe": 1.0} if gap != -s and P.view(D, q) == s else {}
                    out.append(I(D, s, q, st, rr=1.0, tag="slow pullback broken" + (", with the trend" if more else ""), **more)); break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-266
def _band(H):
    """today's VWAP of an option chart and its line one standard deviation above, minute by minute -> two arrays [375]"""
    a = H.off; tp = (H.h[a:] + H.l[a:] + H.c[a:]) / 3; w = np.where(np.isfinite(tp), np.nan_to_num(H.v[a:]), 0.0); x = np.nan_to_num(tp); n = np.maximum(np.cumsum(w), 1e-9)
    vw = np.cumsum(x * w) / n; sd = np.sqrt(np.maximum(np.cumsum(x * x * w) / n - vw * vw, 0.0)); ok = np.cumsum(w) > 0; return np.where(ok, vw, np.nan), np.where(ok, vw + sd, np.nan)


@strat("R2-266", "Option breaks its VWAP deviation band with RSI 60/40 on 1-minute Heikin Ashi", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", high=60.0, low=40.0, rr_t=2.0),
       notes="NIFTY and the call and put of one strike, the one nearest yesterday's close, are read side by side on 1-minute Heikin Ashi candles. NIFTY's RSI above 60, with the price above "
             "its 50 EMA and its 10 EMA, allows the call; RSI below 40, with the price below both, allows the put. That option is bought at the first candle at which its own chart agrees "
             "too: a close above the VWAP line plus one standard deviation, RSI above 60 and above its own 50 EMA. A breakout that stays below the band is not traded, and each rise above the "
             "band is bought once. The stop is at the option's VWAP, the target twice as far away; at most three trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY; its points are not used, as stop and target come from the option's own chart. Speech and captions are poor: the rules are those of the "
              "written description. 'Stop = your VWAP price swing' is read as the VWAP line itself, as in the replay (stops of 48 to 60 points on premiums of 360 to 690). RSI has the "
              "usual length of 14; RSI and averages use the Heikin Ashi closes, VWAP the traded prices. An option candle on this desk is made of one recorded price a minute. The note 'STOPLOSS = 1 "
              "TRADES' is unclear and left out: in the replay two more trades follow a stopped one, and three a day is the limit here. The breakouts looked at come after 9:30: "
              "signals from 9:30 to 14:45, out at 15:15. This week's expiry.")
def _(D, Q):
    H = P.hist(D, 1, 2); c = H.ind("ha")[3]; r, e1, e2 = E.rsi(c, 14), E.ema(c, 10), E.ema(c, 50); a = H.off; K = D.atm(0, D.PC); out = []
    for s in (1, -1):
        X = P.opt_chart(D, s, K, 0, 1); o = D.opt(s, K, 0)
        if X is None or o is None: continue
        x = E.heikin(X.o, X.h, X.l, X.c)[3]; vw, top = _band(X); b = X.off
        with np.errstate(invalid="ignore"):
            idx = ((r > Q["high"]) if s > 0 else (r < Q["low"])) & (s * (c - e1) > 0) & (s * (c - e2) > 0); ok = idx[a:a + 375] & (x > E.ema(x, 50))[b:b + 375] & (E.rsi(x, 14) > 60)[b:b + 375] & (x[b:b + 375] > top)
        fresh = True                                                                                        # one entry for each time the price comes above the band
        for m in np.flatnonzero(np.isfinite(x[b:b + 375])).tolist():
            if not x[b + m] > top[m]: fresh = True
            elif ok[m] and fresh:
                fresh = False; p = float(o["cf"][m])
                if T("09:30") <= m <= T("14:45") and p - vw[m] >= .5: out.append(opt_intent(s, m, K, 0, stop=float(vw[m]), tgt=p + Q["rr_t"] * (p - float(vw[m])), tag="close above the VWAP band"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-149
def _one_price(D):
    """after the first 5-minute candle: the call one strike under and the put one strike over the strike nearest its close, and the average of what the two cost at yesterday's
    close -> ({1: call strike, -1: put strike}, {1: call, -1: put}, that price) or None"""
    if not np.isfinite(D.bars(5).c[0]): return None
    a = D.atm(4); K = {1: a - 50, -1: a + 50}; o = {s: D.opt(s, K[s], 0) for s in K}; y = {s: D.opt_prev(s, K[s], 0) for s in K}
    if any(v is None for v in (*o.values(), *y.values())): return None
    x = float(y[1]["cf"][374] + y[-1]["cf"][374]) / 2; return (K, o, x) if np.isfinite(x) and x > 0 else None


@strat("R2-149", "One premium price on the ITM call and put, buy the side that closes above it", "buy",
       P=dict(strike="sig", maxn=2, t0="09:19", t1="14:45", l1=.1306, l2=.2611, l3=.50, tol=.01, wait=30),
       notes="One premium price is fixed for the day and drawn on the 5-minute charts of a call and a put, both one strike in the money at the close of NIFTY's first 5-minute "
             "candle. When one of them closes above the price while the other is below it, it is bought at that price (or when it comes back to it while the picture lasts), with the "
             "stop 13.06% under the price. Half is sold 26.11% above the price, the rest 50% above it; everything is sold when the other option has fallen to its deep level, 26.11% "
             "below the price (50% if it is there already). When both are below the price, an option that turns up with a green candle at the 26.11% level is bought once it passes "
             "that candle's high and the other one breaks lower: stop at that candle's low, half sold at the price itself, the rest 26.11% above it. At most two trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY, with strikes 50 points on each side instead of 100. How the price is worked out is the trader's secret (open interest "
              "goes into it, and it is known after the previous close): here it is the average of yesterday's closing prices of the same two options, also one price for both. No stop "
              "is given: the first line below the price, 13.06% under it, is used, and for the second kind of trade the low of the green candle. Above the price that 13.06% line is "
              "only a mark. Left out: the last level on the index's own chart, which comes from the same secret method, booking when a level is 'not convincingly' crossed, for which "
              "no measure is given, and holding on after two whole candles below the deep level. A price within 1% counts as 'at the price'; the green candle's high must be passed "
              "within 30 minutes. This week's expiry, signals from 9:20 to 14:45, two trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    z = _one_price(D)
    if z is None: return []
    K, o, X = z; end = min(374 if D.cut is None else D.cut, T("14:45")); cf = {s: o[s]["cf"] for s in K}; lo = {s: np.where(np.isfinite(o[s]["l"]), o[s]["l"], cf[s]) for s in K}
    hi = {s: np.where(np.isfinite(o[s]["h"]), o[s]["h"], cf[s]) for s in K}; b5 = {s: opt_bars(o[s], 5) for s in K}; deep = X * (1 - Q["l2"]); out = []; q_ = np.arange(375); held = 0; since = {1: None, -1: None}; turn = {}
    for e in range(4, end + 1, 5):                                                                          # e: the last minute of a finished 5-minute candle
        c = {s: float(cf[s][e]) for s in K}; j = e // 5; side = next((s for s in (1, -1) if c[s] > X > c[-s]), 0)
        if side != held: held, taken = side, False
        for s in (1, -1): since[s] = None if not c[s] < X else j if since[s] is None else since[s]           # the candle with which it closed below the price
        if side and not taken:
            for m in range(e, min(e + 4, end) + 1):
                p = float(cf[side][m])
                if (p if m == e else lo[side][m]) <= X * (1 + Q["tol"]) and p > X * (1 - Q["l1"]):
                    r = float(cf[-side][m]); lv = deep if r > deep else X * (1 - Q["l3"]); ex = (lo[-side] <= lv) & (q_ > m) if r > lv else np.zeros(375, bool); taken = True
                    out.append(opt_intent(side, m, K[side], 0, stop=X * (1 - Q["l1"]), tgt=X * (1 + Q["l2"]), ptgt2=X * (1 + Q["l3"]), sig=ex, tag=f"closed above the price of {X:.1f}")); break
        if side or not (c[1] < X and c[-1] < X): turn = {}; continue
        for s in (1, -1):                                                                                   # both below the price
            b = b5[s]
            if b["l"][j] <= deep * (1 + Q["tol"]) and b["c"][j] > max(b["o"][j], deep): turn[s] = (e, float(b["h"][j]), float(b["l"][j]))
            if s not in turn or e - turn[s][0] >= Q["wait"]: continue
            _e, top, low = turn[s]; f = since[-s]; w = 5 * f + 5; g = float(np.nanmin(lo[-s][5 * f:w]))      # w: the minute after the other one's first candle below the price
            for m in range(e + 1, min(e + 5, end) + 1):
                p = float(cf[s][m])
                if hi[s][m] > top and m >= w and float(np.nanmin(lo[-s][w:m + 1])) < g and low < p < X * (1 - Q["tol"]):
                    out.append(opt_intent(s, m, K[s], 0, stop=max(low - .05, .05), tgt=X, ptgt2=X * (1 + Q["l2"]), tag=f"turned at {deep:.1f}, back to {X:.1f}")); turn.pop(s); break
    return sorted(out, key=lambda y: y["m"])
