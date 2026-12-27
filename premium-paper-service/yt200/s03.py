"""Coder 3: R1-242 R1-243 R1-244 R1-248 R1-250 R1-253 R1-255 R1-265 R2-002 (indicator and level rules on NIFTY's own chart, all option buying)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, sig_from, touch_after, vwap_arr


def _day_mean(x):
    """the average of today's candle values up to each candle (a VWAP without volume: every candle counts the same)"""
    ok = np.isfinite(x); n = np.cumsum(ok); s = np.cumsum(np.where(ok, x, 0.0))
    return np.where(ok, s / np.maximum(n, 1), np.nan)


@strat("R1-242", "Green candle up through VWAP while the MACD bar is light red", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:30", rr_t=3.0),
       notes="5-minute NIFTY with VWAP (built on the candles' lows) and MACD 7/12. A green candle that opens under the VWAP line and closes above it, while the "
             "MACD bar below it is light red (under zero but shrinking), buys the ATM call at its close. The mirror buys the put: a red candle down through "
             "the line while the MACD bar is light green. Stop just beyond that candle, target 1:3, and the stop trails. No new trade after 2:30.",
       filled="NIFTY has no volume, so VWAP is the plain average of the day's 5-minute lows (highs for the put). The put side is taught in another video that we "
              "do not have: it is the exact mirror here. The target is left to the viewer, 1:3 or 1:4: 1:3 is used. How to trail is not said: once the trade has "
              "made its risk, the stop follows one risk behind the best price. MACD signal length: the usual 9. ATM option of this week. Trades a day are not "
              "limited in the video, up to three are shown on one day: three. The charts shown are Bank Nifty's; the rule has no points to convert.")
def _(D, Q):
    H = P.hist(D, 5); h = H.ind("macd", 7, 12, 9)[2]; a = H.off; vw = {1: _day_mean(H.l[a:]), -1: _day_mean(H.h[a:])}; out = []
    for i in H.today("09:20", "14:30"):
        s = P.color(H, i)
        if not s: continue
        v = vw[s][i - a]
        if s * (H.o[i] - v) < 0 < s * (H.c[i] - v) and s * h[i] < 0 < s * (h[i] - h[i - 1]):
            m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); r = abs(D.Cf[m] - st)
            out.append(I(D, s, m, st, rr=Q["rr_t"], itrail=(r, r), tag="VWAP cross, MACD bar turning"))
    return out


@strat("R1-243", "5 EMA alert candle broken, calls and puts on one 5-minute chart, 1:3", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=3.0),
       notes="5-minute NIFTY with a 5 EMA. A candle that stays wholly clear of the average is the alert candle; a newer one replaces it. Under the average: when "
             "NIFTY breaks the alert candle's high, the ATM call is bought. Above the average: when NIFTY breaks its low, the ATM put is bought. Stop at the "
             "candle's other end, target 1:3, both watched on NIFTY. Up to three trades a day, as the software took on the day shown.",
       filled="The video shows the channel's software at work and states little: the chart (5 minutes), the strike (ATM, this week), and the hours (9:20 to 14:45, "
              "out at 15:15) are ours. The alert candle for puts is only shown, as the day's second candle after a gap up: it is taken as the mirror, a candle "
              "wholly above the average. An alert candle counts until it is broken or replaced. Unlike the older 5 EMA strategy V307, calls are read on "
              "the same chart as puts, not on 15 minutes.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 5); end = T("14:45"); out = []; day = H.today("09:15", "14:45")
    for s in (1, -1):
        al = [i for i in day if (H.h[i] < e[i] if s > 0 else H.l[i] > e[i])]
        for i, nx in zip(al, al[1:] + [None]):
            trig, far = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
            m = touch_after(D, trig, s, int(H.m[i]), end if nx is None else int(H.m[nx]))
            if m is not None: out.append(I(D, s, m, P.stop_by(D, s, m, far, least=5, most=300), rr=Q["rr_t"], ref=float(trig), tag="alert candle broken"))
    return sorted(out, key=lambda x: x["m"])


def _first_swing(H, k=5):
    """the day's first swing: its first turning high and turning low, read from today's candles alone (k candles on each side, at the open those there are)
    -> (high, low, index it is known at) or None"""
    a = H.off; h, l = H.h[a:], H.l[a:]; ok = np.isfinite(h); n = len(h) if ok.all() else int(np.argmin(ok)); p = None
    for j in range(n - k):
        q = max(j - k, 0); up, dn = h[j] >= h[q:j + k + 1].max(), l[j] <= l[q:j + k + 1].min(); x = float(h[j] if up else l[j]); t = 1 if up else -1
        if up and dn: return float(h[j]), float(l[j]), a + j + k
        if not (up or dn): continue
        if p and p[0] == -t: return max(x, p[1]), min(x, p[1]), a + j + k
        if not p or t * (x - p[1]) > 0: p = (t, x)
    return None


@strat("R1-244", "Fibonacci extension of the first swing, double top or bottom, 1-minute", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", near=5.0, tp=(10.0, 5.0, 3.0)),
       notes="1-minute NIFTY. The day's first swing (first turning high and low after the open) is measured; 0.4, 0.7 and 1.2 times its size are marked above its "
             "high (the 1.4, 1.7 and 2.2 lines) and under its low (-0.4, -0.7, -1.2). A double top at an upper line, once a candle closes below the low "
             "between the two tops, buys the ATM put; a double bottom at a lower line, once a candle closes above the high in between, buys the ATM call. "
             "Target by the option's price: 10 points from Rs 70 up, 5 points from Rs 40 to 70, 3 points below.",
       filled="No stop is given: just beyond the two tops or bottoms, 10 to 40 NIFTY points. The call side is only named: it is the mirror. 'At the line' means within "
              "5 points, as in the example of 24 December 2025. Which swing to draw is only shown: turning points with 5 candles on each side. Of all "
              "reversals only the taught one, the double top, is played. The target for Rs 20 to 40 is unclear in the captions (3 points here), above "
              "Rs 100 none is given (10). Hours 9:20 to 14:45 and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); w = _first_swing(H); out = []
    if w is None: return out
    hi, lo, known = w; line = {s: [(lo if s > 0 else hi) - s * f * (hi - lo) for f in (.4, .7, 1.2)] for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        if i <= known: continue
        for s in (1, -1):
            L = P.last_swings(H, i, -s, 2)
            if len(L) < 2 or min(abs((min if s > 0 else max)(L[0][1], L[1][1]) - v) for v in line[s]) > Q["near"]: continue      # the two tops are not at a line
            x = P.double(H, i, s)
            if x is None: continue
            m = int(H.m[i]); K = D.atm(m); px = P.prem(D, s, K, m)
            if px == px: out.append(I(D, s, m, P.stop_by(D, s, m, x[1]), K=K, e=0, ptgt_pts=Q["tp"][0 if px >= 70 else 1 if px >= 40 else 2], tag="double top or bottom at a Fibonacci line"))
    return out


def _alligator(H):
    """the Williams Alligator with its usual settings as drawn at each candle: jaw (13, moved 8), teeth (8, moved 5), lips (5, moved 3), smoothed averages of (high + low) / 2"""
    f = lambda n, k: np.concatenate([np.full(k, np.nan), H.ind("rma", n, "hl2")[:-k]]); return f(13, 8), f(8, 5), f(5, 3)


@strat("R1-248", "Alligator open, right side of VWAP and RSI 50, level break with volume", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wide=.5, rr_t=2.0),
       notes="5-minute NIFTY. The three Alligator lines are in order, all rising and drawing apart, the close is above VWAP and RSI is above 50: a big green candle that "
             "closes through a resistance with more volume than usual buys the ATM call at its close; a retest of that level that closes green with the "
             "same picture is the second place to buy. The mirror (lines falling, under VWAP, RSI under 50, a support broken) buys the put. No trade while "
             "the lines lie close together. Half leaves at the next level at least 2 x the risk away, half at the level after it.",
       filled="No stop is spoken: just beyond the signal candle, 10 to 40 NIFTY points. Levels: yesterday's high, low and close, recent 15-minute turning points, "
              "today's open and first 15 minutes and round hundreds. NIFTY has no volume: contracts traded in this week's options near the money stand in, above their average of the last ten "
              "candles; VWAP is the day's average price. Big candle: body 60% of its range and at least the average size. Lines close together: under half an "
              "average candle apart. RSI 14, ATM option of this week, hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); jaw, teeth, lips = _alligator(H); r = H.ind("rsi", 14); vw = vwap_arr(D); v = P.vol_bars(D, 5); out = []; day = H.today("09:20", "14:45")
    def picture(i, s):
        g = s * (lips - jaw)[i - 1:i + 1]
        return s * (lips[i] - teeth[i]) > 0 and s * (teeth[i] - jaw[i]) > 0 and all(s * (x[i] - x[i - 1]) > 0 for x in (jaw, teeth, lips)) and g[1] > g[0] \
            and g[1] >= Q["wide"] * H.atr(i) and s * (H.c[i] - vw[H.m[i]]) > 0 and s * (r[i] - 50) > 0
    def buy(i, s, back, tag):
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, back); far = c + s * Q["rr_t"] * abs(c - st)
        L = sorted((x for x in P.sr(D, m) if s * (x - far) >= 0), key=lambda x: s * x)
        more = {"itgt2": L[1]} if len(L) > 1 else {}
        out.append(I(D, s, m, st, tgt=L[0] if L else far, tag=tag, **more))
    for i in day:
        s = P.strong(H, i); j = i - H.off
        if not s or not picture(i, s) or not v[j] > np.mean(v[max(j - 10, 0):j]): continue
        L = [x for x in P.sr(D, int(H.m[i])) if s * (H.c[i] - x) > 0 >= s * (H.c[i - 1] - x)]
        if not L: continue
        buy(i, s, H.l[i] if s > 0 else H.h[i], "level broken"); lv = max(L) if s > 0 else min(L); q = P.retest_at(H, lv, s, i)
        if q is not None and q <= day[-1] and picture(q, s): buy(q, s, min(lv, H.l[q]) if s > 0 else max(lv, H.h[q]), "broken level retested")
    return sorted(out, key=lambda x: x["m"])


def _pcr_turns(D, turn=.10):
    """the ratio of open puts to open calls (this week's options, 10 strikes each side of the opening price), read at the end of every 15-minute candle, and
    its turns: [(minute, +1 up / -1 down, the extreme it turned at, the minute of that extreme)]; a turn: back by the share `turn` from its last extreme"""
    k = ("pcr turns", turn)
    if k not in D._oc:
        K0 = D.atm(0) if np.isfinite(D.Cf[0]) else D.atm(0, D.PC); t = {1: np.zeros(375), -1: np.zeros(375)}
        for K in range(K0 - 500, K0 + 501, 50):
            for s in (1, -1):
                o = D.opt(s, K, 0)
                if o is not None: t[s] += np.nan_to_num(E.ffill(o["oi"]))
        out, d, lo, hi = [], 0, None, None; end = 374 if D.cut is None else D.cut
        for m in range(14, end + 1, 15):
            if not t[1][m] > 0 or not t[-1][m] > 0: continue
            p = float(t[-1][m] / t[1][m]); lo = (p, m) if lo is None or p < lo[0] else lo; hi = (p, m) if hi is None or p > hi[0] else hi
            if d <= 0 and p >= lo[0] * (1 + turn): out.append((m, 1) + lo); d, hi = 1, (p, m)
            elif d >= 0 and p <= hi[0] * (1 - turn): out.append((m, -1) + hi); d, lo = -1, (p, m)
        D._oc[k] = out
    return D._oc[k]


def _pcr_exit(D, Q, pos, m):
    """out when the ratio turns against the trade"""
    if (m + 1) % 15 or m <= pos.m0: return None
    return "the put-call ratio turned back" if any(q == m and w == -pos.s for q, w, _, _ in _pcr_turns(D, Q["turn"])) else None


@strat("R1-250", "Put-call ratio turns up from under 0.8 or down from over 1.6, held for days", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="14:45", low=.8, high=1.6, turn=.10), manage=_pcr_exit,
       notes="The ratio of open puts to open calls is watched together with NIFTY. Between 0.8 and 1.6 nothing is done. Once it has been under 0.8 and turns up by a tenth, "
             "with NIFTY higher too, next week's ATM call is bought; once it has been over 1.6 and turns down, with NIFTY lower too, the ATM put. "
             "The option is held, over night if need be, as long as the ratio keeps its direction, and sold when it turns back by a tenth from its best "
             "reading; after five sessions at the latest. Readings over 1.6 are not common, so puts are the rarer side.",
       filled="The trader reads the exchange's evening figure for all NIFTY options; here the ratio of this week's options, 10 strikes each side of the opening price, is "
              "read every 15 minutes. How big a turn must be is only shown (a low of 0.63 moving towards 0.70): a tenth. 'With NIFTY' means a 15-minute candle in "
              "the trade's direction, beyond NIFTY's price at the ratio's extreme. No stop is given: just beyond the day's low (high for puts) so far, without our "
              "usual 40-point limit, as the trade may last days. Of the expiries named, 7 to 10 days away or the monthly, next week's is used.")
def _(D, Q):
    B = D.bars(15); out = []; T_ = _pcr_turns(D, Q["turn"])
    for x, (m0, s, ext, at) in enumerate(T_):
        if not (ext < Q["low"] if s > 0 else ext > Q["high"]): continue
        end = T_[x + 1][0] if x + 1 < len(T_) else 375                       # until it turns again
        for j in range(B.n):
            m = int(B.e[j])
            if m < m0 or not np.isfinite(B.c[j]): continue
            if m >= end or m > T("14:45"): break
            if s * (B.c[j] - B.o[j]) > 0 and s * (B.c[j] - D.Cf[at]) > 0:
                lv = float(np.nanmin(D.L[:m + 1]) if s > 0 else np.nanmax(D.H[:m + 1]))
                out.append(I(D, s, m, P.stop_by(D, s, m, lv, most=500), carry=5, x_next="15:15", tag=f"ratio turned at {ext:.2f}")); break
    return out


@strat("R1-253", "Swing break on the right side of VWAP and the 11 EMA, out on an EMA close", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", more=50.0),
       notes="5-minute NIFTY with VWAP and an 11 EMA. Above VWAP only calls are bought, below it only puts. When a candle closes above VWAP, above the EMA and above the "
             "last swing high, the ATM call is bought at its close; below all three (last swing low) the ATM put. The trade ends when a 5-minute candle "
             "closes back across the EMA, else at the end of the day; the EMA is the stop too, there is no other stop and no target. A later swing break "
             "is a new entry. Two trades a day; a third only if the first two gave more than 50 NIFTY points together.",
       filled="The 'price action' level is drawn by eye: here it is the last turning point with two candles on each side, and each one is used once. NIFTY has no "
              "volume, so VWAP is the day's average price. The strike is not stated: ATM of this week. Hours are not stated: 9:20 to 14:45, out at 15:15. The "
              "50 points for the third trade are counted on NIFTY from close to close, as in the video. 'Keep it simple in a sideways market' is only the "
              "two-trade limit; no other filter is given.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 11); vw = vwap_arr(D); B = D.bars(5); et = D.ind("ema", 5, 11); out = []; used = {}; free = -1; pts = 0.0; now = None
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * (B.c - et) < 0) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = float(H.c[i])
        if now and ex[now[0]][m]: pts += now[0] * (c - now[1]); now, free = None, m
        for s in (1, -1):
            L = P.last_swings(H, i - 1, s, 1)
            if not L or used.get(s) == L[0][0] or not (s * (c - L[0][1]) > 0 and s * (c - e[i]) > 0 and s * (c - vw[m]) > 0): continue
            used[s] = L[0][0]
            if now is None and m >= free and (len(out) < 2 or (len(out) == 2 and pts > Q["more"])): now = (s, c); out.append(I(D, s, m, sig=ex[s], tag="swing break with VWAP and EMA"))
    return out


@strat("R1-255", "Close beyond the 10 and 20 averages with a MACD cross, out on the 10 average", "buy",
       P=dict(maxn=2, t0="09:20", t1="13:00", big=1.8, gap=5.0),
       notes="5-minute NIFTY with the 10 and 20 moving averages and MACD. When a green candle closes above both averages and the MACD line has crossed above its signal "
             "line, the ATM call is bought at the close; a red candle under both with MACD crossed down buys the ATM put. A very big candle is let go and "
             "the next one of the right colour taken. One trade for each new setup, at most two a day, before 1 pm. Stop a little beyond the "
             "signal candle; no target: the trade ends when a candle closes back across the 10 average.",
       filled="The captions are garbled: the periods are heard as 20 and 10 (simple averages used), the hours as 'in the morning, before one, most moves come before "
              "twelve'. 'A little distance' at the stop is 5 NIFTY points under the candle's low (over its high), 10 to 40 points in all. 'Very big': over 1.8 "
              "times the average candle. MACD 12/26/9. A second exit, heard as two or three red candles in a row, is too unclear and left out. Strike: ATM of "
              "this week, near the spot price as in the video. The charts shown are Bank Nifty's; no points need converting.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("sma", 10), H.ind("sma", 20); md, sg, _ = H.ind("macd", 12, 26, 9); B = D.bars(5); at = D.ind("sma", 5, 10); out = []; fresh = {1: False, -1: False}
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * (B.c - at) < 0) for s in (1, -1)}
    ok = lambda i, s: s * (H.c[i] - a[i]) > 0 and s * (H.c[i] - b[i]) > 0 and s * (md[i] - sg[i]) > 0
    for i in H.today("09:15", "13:00"):
        for s in (1, -1):
            if not ok(i, s): fresh[s] = False; continue
            if not ok(i - 1, s): fresh[s] = True
            m = int(H.m[i])
            if not fresh[s] or m < T("09:20") or P.color(H, i) != s or P.rng(H, i) > Q["big"] * H.atr(i - 1): continue
            fresh[s] = False; out.append(I(D, s, m, P.stop_by(D, s, m, (H.l[i] if s > 0 else H.h[i]) - s * (Q["gap"] - 1)), sig=ex[s], tag="beyond both averages, MACD crossed"))
    return out


def _money_flow(D, H, n=20):
    """Chaikin Money Flow (n) on candles H, at each of today's candles. Volume: contracts of this week's options near the money, each day's measured against that
    day's own average; yesterday's candles count equally if yesterday was not recorded"""
    r = H.h - H.l; w = np.ones(len(H.c)); a = H.off; y = D.prev(1); out = np.full(len(H.c), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"): f = np.where(r > 0, (2 * H.c - H.h - H.l) / r, 0.0)
    if y is not None:
        k = np.flatnonzero(H.day == 1); v = P.vol_bars(y, H.tf)[np.isfinite(D.IX.bars_all(H.tf)["c"][D.ix - 1])]
        if len(k) == len(v) and v.sum() > 0: w[k] = v / v.mean()
    v = P.vol_bars(D, H.tf)
    for i in H.today():
        t = v[:i - a + 1]; w[a:i + 1] = t / t.mean() if t.sum() > 0 else 1.0; q = slice(max(i - n + 1, 0), i + 1); z = np.sum(w[q])
        out[i] = np.sum(f[q] * w[q]) / z if z > 0 else np.nan
    return out


@strat("R1-265", "15-minute level break on the right side of VWAP with the money flow", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="15-minute NIFTY with VWAP and the Chaikin Money Flow (20). A green candle that closes above VWAP and through a resistance while the money flow is above zero "
             "buys the ATM call at its close; a red candle that closes under VWAP and through a support with the money flow below zero buys the ATM put. "
             "Stop on NIFTY beyond VWAP and beyond the broken level, target the next level at least 2 x the risk away.",
       filled="Levels were drawn by hand: here yesterday's high, low and close, recent 15-minute turning points, today's open and first 15 minutes and round hundreds. "
              "NIFTY has no volume: the money flow uses the contracts traded in this week's options near the money, VWAP is the day's average price. "
              "The stop is never nearer than 10 nor farther than 40 NIFTY points (ours). Volume itself is only looked at in the video, without a rule. Strike: ATM of "
              "this week, as the examples suggest. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15); cm = _money_flow(D, H); vw = vwap_arr(D); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); m = int(H.m[i]); c = float(H.c[i]); v = float(vw[m])
        if not s or not s * cm[i] > 0 or not s * (c - v) > 0: continue
        first = i == H.off; S = P.sr(D, m, own=not first); was = H.o[i] if first else H.c[i - 1]; L = [z for z in S if s * (c - z) > 0 >= s * (was - z)]
        if not L: continue
        st = P.stop_by(D, s, m, min(v, max(L)) if s > 0 else max(v, min(L))); far = c + s * Q["rr_t"] * abs(c - st)
        out.append(I(D, s, m, st, tgt=min((z for z in S if s * (z - far) >= 0), key=lambda z: s * z, default=far), tag="level broken with VWAP and money flow"))
    return out


def _high_before(x, j, k=2):
    """the last turning high of x known at candle j (k candles on each side), at least the high of the candle before j"""
    for q in range(j - k, max(j - 60, k), -1):
        w = x[q - k:q + k + 1]
        if np.isfinite(w).all() and x[q] >= w.max(): return max(float(x[q]), float(x[j - 1]))
    return float(x[j - 1])


@strat("R2-002", "9/20 EMA cross on NIFTY and on the option in the same minute, 1:2", "buy",
       P=dict(strike="sig", maxn=3, t0="09:15", t1="15:10", least=5.0, rr_t=2.0),
       notes="1-minute charts of NIFTY and of the ATM option, 9:15 to 11:30 and 13:00 to 15:15 only. When the 9 EMA crosses the 20 EMA on NIFTY and, in the same candle, crosses "
             "up on the option's own chart (the call when NIFTY crosses up, the put when it crosses down), the option is bought at once if that candle "
             "closes above both averages and beyond the candle before on both charts; if not, only once the previous high breaks on both. Stop on the option: the low of "
             "the signal candle and the one before, for the later break under the averages. Target 1:2, or out when a candle closes under the 9 EMA.",
       filled="The stop is told three ways (candle low, about 11 points; under the averages, about 5; 'minimum 10'): the first is used for the entry at once, the second for "
              "the later break, as in the examples, never nearer than 5 points. The option's price is recorded once a minute, so its highs and lows are the ends of "
              "each minute. A candle 'with momentum' is one that breaks out so. 'Previous high': the last turning point with two candles on each side. Of 1:1 and 1:2 "
              "the closing advice, 1:2, is used. "
              "This week's expiry and three trades a day are ours; the last entry is at 15:10.")
def _(D, Q):
    H = P.hist(D, 1, 1); a, b = H.ind("ema", 9), H.ind("ema", 20); out = []; day = H.today("09:15", "15:10"); inside = lambda m: m <= T("11:30") or T("13:00") <= m <= T("15:10")
    upx, dnx = E.cross_up(a, b), E.cross_dn(a, b)
    for i in day:
        m = int(H.m[i]); s = 1 if upx[i] else -1 if dnx[i] else 0
        if not s or not inside(m): continue
        K = D.atm(m); o = P.opt_chart(D, s, K, 0, 1)
        if o is None: continue
        d = o.off - H.off; j = i + d; w = o.c[max(j - 120, 0):j + 1]                                  # candle i of NIFTY is candle j of the option
        if len(w) > 60:                                                      # a quick look first: clearly no cross in this candle
            g0, g1 = (E.ema(w, 9) - E.ema(w, 20))[-2:]
            if g1 < -.02 or g0 > .02: continue
        f, g = o.ind("ema", 9), o.ind("ema", 20)
        if P.cross(f, g, j) <= 0: continue
        up = lambda q: o.c[q] > f[q] and o.c[q] > g[q]; x = s * H.c; e = np.zeros(375, bool)
        with np.errstate(invalid="ignore"): e[:] = o.c[o.off:] < f[o.off:]
        top = H.h if s > 0 else -H.l
        if up(j) and o.c[j] > o.h[j - 1] and x[i] > top[i - 1]: q, low = i, min(o.l[j], o.l[j - 1])
        else:
            lv, nl = _high_before(o.h, j), _high_before(top, i); q = None
            for z in range(i + 1, day[-1] + 1):
                if not inside(int(H.m[z])) or s * (a[z] - b[z]) <= 0 or f[z + d] <= g[z + d]: break
                if up(z + d) and o.c[z + d] > lv and x[z] > nl: q, low = z, min(f[z + d], g[z + d]); break
            if q is None: continue
        c = float(o.c[q + d]); st = min(float(low), c - Q["least"])
        if st > 0: out.append(opt_intent(s, int(H.m[q]), K, 0, stop=st, tgt=c + Q["rr_t"] * (c - st), sig=e, tag="both charts crossed" if q == i else "previous high broken after the cross"))
    return sorted(out, key=lambda z: z["m"])
