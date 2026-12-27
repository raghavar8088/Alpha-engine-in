"""Coder 5: R2-075 R2-078 R2-104 R2-106 R2-124 R2-138 R2-176 R2-214 R2-239 (MACD on its zero-line side, breakout with retest, the Rs 20 pair on expiry day,
two opening ranges, Supertrend on the option's own chart, overnight on news days, a Bollinger squeeze, open interest lines that cross)."""
import math
from datetime import date, timedelta
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, legs_intent, sig_from


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _order(out): return sorted(out, key=lambda x: x["m"])


def _passes(D, s, level, dead, m0, m1):
    """a buy order above a candle: the first minute after m0, up to m1, in which NIFTY trades beyond `level` on side s; None if it first trades beyond `dead`
    on the other side, or never gets there"""
    X, F = (D.L, D.H) if s > 0 else (D.H, D.L)
    for m in range(m0 + 1, min(m1, 374) + 1):
        if not np.isfinite(D.C[m]) or s * (X[m] - dead) < 0: return None
        if s * (F[m] - level) > 0: return m
    return None


def _breaks(H, lv, s, a):
    """the candles from index a on that close beyond the level while the one before had not"""
    c = H.c[a - 1:]
    with np.errstate(invalid="ignore"): return [int(x) + a for x in np.flatnonzero((s * (c[1:] - lv) > 0) & (s * (c[:-1] - lv) <= 0))]


def _more(v, j, n):
    """candle j has more volume than the average of the n candles of today before it (fewer in the morning, at least 3)"""
    return j >= 3 and v[j] > v[max(j - n, 0):j].mean()


# ------------------------------------------------------------------------------------------------------ the strategies
@strat("R2-075", "5-minute MACD signal cross, only on the zero-line side", "buy",
       P=dict(maxn=4, t0="09:20", t1="14:45", big=1.8),
       notes="5-minute NIFTY with MACD (12, 26, 9). Only calls are bought while both MACD lines are above zero, only puts while both are below. The call is bought on the "
             "candle that takes the MACD line above its signal line up there; if the lines crossed while still under zero, on the first candle that has both of them above it. "
             "The put is the mirror. The stop is the last swing low (high). At 1:2, the least the trader wants, the stop moves up to 1:1 and then follows the price. The "
             "option is sold at once when the MACD line crosses back, target or not. At most four trades a day, as many as the trader expects.",
       filled="The strike is not stated: ATM of this week. 'Trail as the trend moves' comes without a distance: one time the risk behind the best price, from 1:2 on, and no fixed "
              "target. The swing is the last turning point with two candles on each side, or a newer extreme beyond it; the stop stays 10 to 40 NIFTY points away. When the signal "
              "candle is very big the trader skips the trade or puts the stop at half of it: here the second, and 'very big' is 1.8 times the average candle. Entries from 9:20 "
              "to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("macd", 12, 26, 9)[:2]; out = []
    with np.errstate(invalid="ignore"):
        st = np.where((a > b) & (b > 0), 1, np.where((a < b) & (b < 0), -1, 0)); ex = {s: sig_from(D, 5, (s * (a - b) < 0)[H.off:]) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = int(st[i])
        if not s or st[i - 1] == s: continue
        z = P.last_swings(H, i, -s, 1); q = min(z[0][0] if z else i, i - 2); m = int(H.m[i])
        lv = (H.h[i] + H.l[i]) / 2 if P.rng(H, i) > Q["big"] * H.atr(i - 1) else np.nanmin(H.l[q:i + 1]) if s > 0 else np.nanmax(H.h[q:i + 1])
        x = P.stop_by(D, s, m, float(lv)); r = abs(float(D.Cf[m]) - x); crossed = s * (a[i - 1] - b[i - 1]) <= 0
        out.append(I(D, s, m, x, itrail=(2 * r, r), sig=ex[s], tag="MACD cross on its side of zero" if crossed else "both MACD lines past zero"))
    return out


@strat("R2-078", "Resistance breakout, retest, buy above the confirmation candle", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", share=.7, most=40.0, last=24, wait=15, rr_far=3.5),
       notes="5-minute NIFTY with its supports and resistances. A green candle on good volume closes through a resistance with at least 70% of its body above it. The trader does not buy "
             "yet: first a red candle must come back to the level (the retest), then a green candle on more volume than the ones before must close above the high of the candle before "
             "it. The ATM call is bought when NIFTY passes the high of that candle; the stop is under its low, the target is the next level. If this stop would be too large the trade "
             "is left out and the next red candle and confirmation are awaited, as in the video. The mirror under a support buys the put.",
       filled="The levels were drawn by hand: here yesterday's high, low and close, today's open and first 15 minutes, the 15-minute turning points of four days and round hundreds. "
              "'Too large' is over 40 NIFTY points (the example's Rs 16.80 are about 34). Good volume is more than the average of the five candles before, counted in this week's options "
              "near the money, as NIFTY has none. The next level must be one time the risk away; without one the trader's ratio of that day, 1:3.5, is used. The order waits 15 minutes, the "
              "retest two hours. The second strong candle after the breakout was only observed. Only the call side is taught. Strike, hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); out = []; seen = set()
    for b in H.today("09:20", "14:30"):
        s = P.color(H, b)
        if not s or not _more(v, b - H.off, 5): continue
        c, body, p = float(H.c[b]), P.body(H, b), float(H.c[b - 1]); far = c - s * Q["share"] * body
        L = [x for x in P.sr(D, int(H.m[b - 1]) if b > H.off else 0) if s * (x - p) >= 0 and s * (far - x) >= 0]     # broken now, with 70% of the body beyond
        if not L: continue
        lv = max(L) if s > 0 else min(L); back = first = False
        for i in range(b + 1, min(b + 1 + Q["last"], len(H.c))):
            if not np.isfinite(H.c[i]) or s * (H.c[i] - lv) < -.0005 * lv: break                                     # closed back through the level: it has failed
            if P.color(H, i) == -s and (first or s * ((H.l[i] if s > 0 else H.h[i]) - lv) <= .0005 * lv): back = first = True; continue
            if not back or P.color(H, i) != s or not s * (H.c[i] - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0 or not _more(v, i - H.off, 5): continue
            top, st = (float(H.h[i]) + 1, float(H.l[i]) - 1) if s > 0 else (float(H.l[i]) - 1, float(H.h[i]) + 1); r = abs(top - st); back = False
            if r > Q["most"]: continue                                                                               # the stop would be too large: wait for a new retest
            m = _passes(D, s, top, st, int(H.m[i]), int(H.m[i]) + Q["wait"])
            if m is None: continue
            if (s, i) in seen: break
            seen.add((s, i)); x = P.around(P.sr(D, m), top, r)[0 if s > 0 else 1]
            if s * (D.Cf[m] - st) >= 3 and (x != x or s * (x - D.Cf[m]) >= 3):
                out.append(I(D, s, m, st, ref=top, tgt=x if x == x else top + s * Q["rr_far"] * r, tag=f"retest of {lv:.0f} confirmed"))
            break
    return _order(out)


@strat("R2-104", "Expiry-day hero-zero: buy both a Rs 20 call and a Rs 20 put after 2 pm", "buy",
       P=dict(days="exp_only", maxn=1, px=20.0, lo=15.0, hi=25.0, book=100.0),
       notes="Only on NIFTY's weekly expiry day and only after 2 pm, when the premiums have become cheap: a call and a put of about Rs 20 each (Rs 15 is fine too) are bought together. When "
             "one of them reaches Rs 100 it is sold and the other one is held, because the market may still turn; that one is sold at Rs 100 too, else at 3:15 pm. There is no stop: as the "
             "trader says, both can go to zero, and a few big days have to pay for the others.",
       filled="The trader sells the winner at Rs 100 to 150: here at Rs 100, the price used in their own sums. The purchase is made in the first minute from 2:00 pm in which both sides have a "
              "strike at Rs 15 to 25, the one nearest to Rs 20, and at the latest at 2:45 pm. No time is given for leaving: 3:15 pm. One lot of each. The same trade on Sensex expiry days is left "
              "out: Sensex options are not recorded.")
def _(D, Q):
    for m in range(T("14:00") - 1, min(T("14:45"), D.upto) + 1):
        c, p = (D.by_premium(s, m, Q["px"], 0, Q["lo"], Q["hi"]) for s in (1, -1))
        if c and p: return [legs_intent(m, [(1, c, 1), (-1, p, 1)], ltgt_pts=[Q["book"] - P.prem(D, 1, c, m), Q["book"] - P.prem(D, -1, p, m)], tag="Rs 20 call and put")]
    return []


def _failed_retest(D, H, lv, s, i, tol):
    """True at the end of the candle after i that comes back to the line from inside the range and is turned away there, once a candle has closed inside"""
    ex = np.zeros(375, bool); inside = False
    for j in range(i + 1, len(H.c)):
        if not np.isfinite(H.c[j]): break
        if inside and P.rejection(H, j, lv, -s, tol): ex[int(H.m[j])] = True
        inside = s * (H.c[j] - lv) < 0
    return ex


@strat("R2-106", "15-minute opening range breakout with retest, buy the option at the range edge", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", tol=.0005),
       notes="15-minute NIFTY; the first candle's high and low are the opening range. After a candle has closed above the high the trader waits for the price to come back to it. When a green candle "
             "then closes above the line, the retest is done and the call just under it is bought (the 25,850 for a high of 25,880). The only exit against the trade: a candle has "
             "closed back inside the range and a later one tests the old high from below and is turned away. The target is the day's expected range: yesterday's close plus the "
             "one-day move that India VIX stands for. The mirror under the range's low buys the put.",
       filled="How the target is calculated is not explained: the number named, 26,074 on 26 November 2026, is yesterday's close plus India VIX / 15.87 (the root of 252) to within three points, so "
              "that is used; no trade when NIFTY is already there. The retest may stop 0.05% (12 points) short of the line. If NIFTY falls through the range without testing the line again, the "
              "call is kept until 3:15 pm, because the trader closes 'only and only' on that test. Only the call is taught, the put is the mirror. The marked zone at 25,937 to 25,992 and the "
              "warning to option sellers near 26,000 belong to that day. Hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15); hi, lo = P.first_range(D, 15); out = []; seen = set()
    if not np.isfinite(hi + lo): return out
    for s, lv in ((1, hi), (-1, lo)):
        K = int(math.floor(lv / 50) if s > 0 else math.ceil(lv / 50)) * 50
        for b in _breaks(H, lv, s, H.off + 1):
            i = P.retest_at(H, lv, s, b, tol=Q["tol"])
            if i is None or (s, i) in seen: continue
            seen.add((s, i)); m = int(H.m[i]); tgt = D.PC * (1 + s * D.vix[m] / 100 / math.sqrt(252))
            if s * (tgt - D.Cf[m]) >= 10: out.append(I(D, s, m, tgt=float(tgt), K=K, e=0, sig=_failed_retest(D, H, lv, s, i, Q["tol"] * lv), tag="opening range retested"))
    return _order(out)


def _supertrend(C, n, mult):
    """eng.supertrend of an option chart, the same values from a loop over plain numbers (many charts a day are needed) -> (line, direction)"""
    ok = np.isfinite(C.c); h, l, c = C.h[ok], C.l[ok], C.c[ok]; a = mult * E.atr(h, l, c, n); mid = (h + l) / 2; line = np.full(len(c), np.nan); dr = line.copy()
    up = dn = np.nan; d = 1; last = np.nan
    for i, (u, w, x) in enumerate(zip((mid - a).tolist(), (mid + a).tolist(), c.tolist())):
        if u == u:
            if last > up: u = max(u, up)
            if last < dn: w = min(w, dn)
            if d < 0 and x > dn: d = 1
            elif d > 0 and x < up: d = -1
            up, dn = u, w; line[i] = u if d > 0 else w; dr[i] = d
        last = x
    r = np.full((2, len(ok)), np.nan); r[0, ok] = line; r[1, ok] = dr; return r


def _vwap_today(C):
    """an option chart's volume-weighted average price since this morning, at each of today's candles"""
    a = C.off; v = np.nan_to_num(C.v[a:]); return np.cumsum(np.nan_to_num((C.h[a:] + C.l[a:] + C.c[a:]) / 3) * v) / np.maximum(np.cumsum(v), 1e-9)


@strat("R2-124", "Supertrend turns green above VWAP on the option's own chart", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="The 5-minute charts of the at-the-money call and put are watched, each with its own Supertrend (10, 3) and VWAP. When the Supertrend of one of them turns green and the candle has "
             "closed above the VWAP, that option is bought at the close; a touch during the candle does not count. The stop is the Supertrend line, where the signal would change. Half is "
             "sold at 1:2, the other half is kept until the Supertrend turns red on a closed candle, and is then sold at once, whatever the price does later. The red signals are for sellers "
             "and are not traded.",
       filled="The trader shows a chart with prices around Rs 120 and does not say which option it is, nor the candle time or the Supertrend's settings: 5 minutes, 10 and 3, and the option that is at "
              "the money when its chart gives the signal. Two ways out are offered, 1:2 or holding until the signal changes: half of the position takes each. This week's expiry, two trades a "
              "day, entries from 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); at = {}; out = []
    for j in H.today("09:19", "14:45"): at.setdefault(D.atm(int(H.m[j])), []).append(j - H.off)                     # the strike at the money at the end of each candle
    for K, J in at.items():
        for s in (1, -1):
            C = P.opt_chart(D, s, K, 0, 5)
            if C is None: continue
            vw = _vwap_today(C); J1 = [C.off + j for j in J if C.off + j >= 1 and C.c[C.off + j] > vw[j]]            # closed above the VWAP
            if not J1: continue
            ln, dr = _supertrend(C, 10, 3.0); ex = np.zeros(375, bool); ex[C.m[C.off:]] = dr[C.off:] < 0
            for i in J1:
                if not dr[i] > 0 > dr[i - 1]: continue
                m = int(C.m[i]); px = float(C.c[i]); st = max(float(ln[i]), .05)
                out.append(opt_intent(s, m, K, 0, stop=st, tgt=px + Q["rr_t"] * (px - st), ptgt2=None, sig=ex, tag=f"{'call' if s > 0 else 'put'} chart: Supertrend green"))
    return _order(out)


def _jobs_report(y, q):
    """the day of the US jobs report in month q: its first Friday; in January the second one if the first falls on the 1st to 3rd"""
    d = date(y, q, 1); d += timedelta(days=(4 - d.weekday()) % 7); return d + timedelta(days=7) if q == 1 and d.day <= 3 else d


def _report_tonight(D):
    """the US jobs report comes out after today's session and before the next one"""
    a = date.fromisoformat(D.d); b = a + timedelta(days=1)
    while not E.trading_day(b): b += timedelta(days=1)
    return any(a <= _jobs_report(x.year, x.month) < b for x in (a, b))


@strat("R2-138", "Overnight only on big news or before the US jobs report", "buy",
       P=dict(expiry="next_exp", maxn=1, big=2.5, week=5),
       notes="An overnight trade for special days, once or twice a month; on all other days nothing is done. First case: the US jobs report comes out before the next session and the signs agree: NIFTY is "
             "higher than five sessions ago and India VIX lower (a call), or the other way round (a put). Second case: a day of big news, seen in a NIFTY move of at least 2.5 times the usual "
             "day's move: the option in that direction. The ATM option is bought at 3:15 pm and sold the next morning at 9:30. No stop is given; the premium is the limit.",
       filled="The trader decides by reading: earlier job figures, forecasts, the Dow Jones' week, US industrial data and the news. None of that is recorded. The report's date is calculated (first "
              "Friday of the month), NIFTY's week stands in for the Dow's, India VIX for 'no war or bad news', and an unusually big day for big news; 2.5 was chosen only because it gives the "
              "trader's one or two trades a month. Times, strike and expiry (this week's, next week's on an expiry day) are ours. That the premium jumps most when the next day is an expiry is said "
              "without a rule.")
def _(D, Q):
    m = T("15:15") - 1
    if D.upto < m: return []
    d = D.daily_series(21)[:, 3]; c = float(D.Cf[m]); mv = c / D.PC - 1; out = []
    if len(d) == 21 and abs(mv) >= Q["big"] * np.mean(np.abs(d[1:] / d[:-1] - 1)): out.append(I(D, 1 if mv > 0 else -1, m, carry=1, x_next="09:30", tag="big news day"))
    elif _report_tonight(D) and D.vx is not None and len(d) == 21:
        s = 1 if c > d[-Q["week"]] else -1; fear = D.vix[m] - D.vx.daily(Q["week"])[3]
        if s * fear < 0: out.append(I(D, s, m, carry=1, x_next="09:30", tag="US jobs report tonight"))
    return out


@strat("R2-176", "Bollinger 1.2 squeeze breakout with rising volume", "buy",
       P=dict(maxn=3, tight=.75, wait=15, rr_t=2.0),
       notes="5-minute NIFTY with Bollinger Bands (20, 1.2). The bands must have come close together. The first candle that closes outside them while they open, on more volume than its average and than the "
             "candle before, shows the side: above the upper band the ATM call is bought when that candle's high breaks, below the lower band the ATM put when its low breaks. Stop beyond "
             "the other end of the candle, target 1:2. Entries only from 9:30 to 11:30 and from 1:30 to 3:00 pm; none if a very long wick shows that the price was thrown back. At most three "
             "trades a day, and no more after two losses.",
       filled="How close the bands must be is not said: under 75% of their average width over the last 50 candles, which also keeps out bands that are already wide. NIFTY has no volume: the contracts "
              "traded in this week's options near the money stand in, their average runs over up to 20 candles of the day. The trader reads the side from the colour of the growing volume bars: the "
              "signal candle must have that colour. A wick is very long when it is longer than the body. The order waits 15 minutes. A 3-minute chart is allowed too. Strike (ATM) and the exit at "
              "15:15 are ours; 1% risk of the capital becomes one lot.")
def _(D, Q):
    H = P.hist(D, 5); lo, _m, up = H.ind("bb", 20, 1.2); w = up - lo; v = P.vol_bars(D, 5); out = []
    for a, b in (("09:29", "11:30"), ("13:29", "15:00")):
        for i in H.today(a, b):
            j = i - H.off; s = 1 if H.c[i] > up[i] else -1 if H.c[i] < lo[i] else 0
            if not s or P.color(H, i) != s or not lo[i - 1] <= H.c[i - 1] <= up[i - 1]: continue                      # the first close outside
            if not (w[i - 1] <= Q["tight"] * np.nanmean(w[max(i - 51, 0):i - 1]) and w[i] > w[i - 1]) or not (_more(v, j, 20) and v[j] > v[j - 1]): continue
            if (H.h[i] - H.c[i] if s > 0 else H.c[i] - H.l[i]) > P.body(H, i): continue
            top, st = (float(H.h[i]), float(H.l[i]) - 1) if s > 0 else (float(H.l[i]), float(H.h[i]) + 1); k = int(H.m[i])
            m = _passes(D, s, top, st, k, min(k + Q["wait"], T(b) - 1))
            if m is None: continue
            st = top - s * max(abs(top - st), 5.0)
            if s * (D.Cf[m] - st) >= 3 and s * (top + s * Q["rr_t"] * abs(top - st) - D.Cf[m]) >= 3: out.append(I(D, s, m, st, ref=top, rr=Q["rr_t"], max_losses=2, tag="squeeze blast"))
    return _order(out)


def _lines(D):
    """total open interest and the day's traded contracts of all calls and all puts, minute by minute -> (call OI, put OI, call volume, put volume), over the
    strikes that were quoted at 9:20; None before"""
    if "s05oi" not in D._oc:
        q = 4; r = np.zeros((4, 375)); n = 0
        for K in D.strikes(q) if D.upto >= q else []:
            c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
            if c is None or p is None: continue
            x, y = E.ffill(c["oi"]), E.ffill(p["oi"])
            if not np.isfinite(x[q] + y[q]): continue
            n += 1; r[0] += np.nan_to_num(x); r[1] += np.nan_to_num(y); r[2] += np.cumsum(np.nan_to_num(c["v"])); r[3] += np.cumsum(np.nan_to_num(p["v"]))
        D._oc["s05oi"] = tuple(r) if n else None
    return D._oc["s05oi"]


@strat("R2-214", "Open interest lines cross while one side has 60% of the volume", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", full=.60, more=.55),
       notes="The open interest of all recorded calls and puts of the week is added up into two lines. Open interest is read as the sellers' side, volume as the buyers'. When the put line crosses above "
             "the call line and the calls have at least 60% of the day's option volume, the ATM call is bought, also when the volume gets there later while the lines stay crossed. With 55% "
             "the trader already prefers calls, but buys them on a dip: a red 5-minute candle, then a green one that closes above its high, with the put line on top and new open puts since the "
             "morning. The mirror buys the put. The option is sold at once when the lines cross back.",
       filled="The bullish crossover is not spelled out: puts above calls, because the trader paints the puts' open interest green. The dashboard's total stands for all strikes; here about ten on each side of "
              "NIFTY, read every five minutes. What a dip is, is ours. No target is given: twice the distance to the far end of the signal candle (10 to 40 NIFTY points). The crossing is the only "
              "stop, as taught. Futures build-up, big funds and the levels on the dashboard come without an entry rule and are left out. Strike, hours and two trades a day are ours.")
def _(D, Q):
    Z = _lines(D); out = []
    if Z is None: return out
    H = P.hist(D, 5); co, po, cv, pv = Z; g = np.sign(po - co); e = H.m[H.off:]; ex = {}; crossed = done = False; last = 0
    for s in (1, -1): ex[s] = np.zeros(375, bool); ex[s][e] = s * g[e] <= 0
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i]); s = int(g[m]); tot = cv[m] + pv[m]
        if not s or not tot > 0: continue
        if s != last: crossed, done, last = last != 0, False, s                 # the lines have changed places today
        share = (cv[m] if s > 0 else pv[m]) / tot; op = po if s > 0 else co; tag = None
        if crossed and not done and share >= Q["full"]: tag, done = "lines crossed, 60% of the volume", True
        elif share >= Q["more"] and op[m] > op[4] and P.color(H, i) == s and P.color(H, i - 1) == -s and s * (H.c[i] - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0: tag = "dip bought, 55% of the volume"
        if tag: r = abs(float(D.Cf[m]) - P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i]))); out.append(I(D, s, m, pts=2 * r, sig=ex[s], tag=tag))
    return out


@strat("R2-239", "15-minute opening range broken on NIFTY and on the option's chart, 1:1.5", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", rr1=1.5, least=5.0),
       notes="The high and low of the first 15 minutes are marked on NIFTY and on the charts of the call and the put that are at the money at 9:30. A 5-minute candle must close outside NIFTY's range (a "
             "wick is no breakout) and the next one must go the same way. If the option of that side, the call above and the put below, has then also closed above its own 15-minute high "
             "with a green candle, it is bought. The stop is a little under that high, the target 1:1.5. Half is sold there; for the rest the stop goes to cost and follows the price "
             "point by point. Days without a clean breakout are left alone.",
       filled="For options the trader plans the trade on the option's chart 'as on a share's' and shows no stop there: the stop of their long trade is used, 1 point under the range high and at least 5 points "
              "from the price. The stop above the breakdown candle belongs to selling shares short, not to a bought put. The candle time (5 minutes), the strike, the half that is booked, the hours "
              "and two trades a day are ours. Ranges of 5 or 30 minutes are allowed too; the video uses 15.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 15); out = []
    if D.upto < 14 or not np.isfinite(hi + lo): return out
    K = D.atm(14)
    for s, lv in ((1, hi), (-1, lo)):
        C = P.opt_chart(D, s, K, 0, 5, 0); o = D.opt(s, K, 0)
        if C is None or not np.isfinite(o["h"][:15]).any(): continue
        top = float(np.nanmax(o["h"][:15]))
        for b in _breaks(H, lv, s, H.off + 3):
            i = b + 1; j = i - H.off
            if i >= len(H.c) or not np.isfinite(H.c[i]) or P.color(H, i) != s or not (C.c[j] > top and C.c[j] > C.o[j]): continue
            px = float(C.c[j]); st = max(min(top - 1, px - Q["least"]), .05); r = px - st
            out.append(opt_intent(s, int(H.m[i]), K, 0, stop=st, tgt=px + Q["rr1"] * r, ptgt2=None, trail_pts=(Q["rr1"] * r, Q["rr1"] * r), tag=f"{'call' if s > 0 else 'put'}: both ranges broken"))
    return _order(out)
