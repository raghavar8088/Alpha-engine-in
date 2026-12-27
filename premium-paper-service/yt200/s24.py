"""Coder 24: R2-039 R2-071 R2-080 R2-088-1 R2-098 R2-103 R2-107 (rules read from the chart by eye, made mechanical: trend lines, the option's own
chart beside NIFTY's, last night's open interest, a support bounce, Fibonacci and marked levels)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent


# ------------------------------------------------------------------------------------------------------ trend lines on long charts
def _points(H, k=3):
    """P.swings for a whole chart at once (1-minute charts are long): {1: turning highs, -1: turning lows} as (indices, prices); known k candles later"""
    if ("s24p", k) not in H._c:
        out = {}
        for s, x in ((1, H.h), (-1, -H.l)):
            W = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); ok = np.isfinite(W).all(1); q = np.flatnonzero(ok)
            W = W[ok]; q = q[(W[:, k] > W[:, :k].max(1)) & (W[:, k] >= W[:, k + 1:].max(1))] + k; out[s] = (q, s * x[q])
        H._c["s24p", k] = out
    return H._c["s24p", k]


def _line(H, i, s, k=3):
    """P.trendline(H, i, s, k, rise=s < 0): the falling line of the last two turning highs (s 1) or the rising one of the lows (s -1) at candle i; NaN without one"""
    x, y = _points(H, k)[s]; j = int(np.searchsorted(x, i - k, side="right"))
    if j < 2: return np.nan
    g = (y[j - 1] - y[j - 2]) / (x[j - 1] - x[j - 2]); return float(y[j - 1] + g * (i - x[j - 1])) if (g > 0) == (s < 0) else np.nan


def _broken(H, i, s):
    """P.line_break: candle i closes through that line, the one before had not"""
    return s * (H.c[i] - _line(H, i, s)) > 0 and s * (H.c[i - 1] - _line(H, i - 1, s)) <= 0


# ------------------------------------------------------------------------------------------------------ R2-039
@strat("R2-039", "MACD 36/78/27 and a trend-line break agree, 1-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="1-minute NIFTY with MACD 36, 78, 27 and a trend line: the falling line over the last two turning highs while the MACD line is above its signal line, the "
             "rising line under the last two turning lows while it is below. The first candle at which both agree is the trade: MACD above its signal and a candle whose "
             "open and close are both above the falling line buys the ATM call; the mirror under the rising line buys the ATM put. A MACD turn without the line break, or a "
             "line break against the MACD, is ignored. One trade for each turn of the MACD.",
       filled="The line was drawn by hand: here it joins the last two turning points, each the highest (lowest) of the three candles on both sides. No stop is given: just beyond "
              "the signal candle, 10 to 40 NIFTY points. No target is given (the example ran 25 to 30 NIFTY points): 2 x the risk. The strike (ATM, this week), the hours (9:20 to "
              "14:45, out at 15:15) and up to three trades a day are ours. If both already agreed before 9:20, the next turn is waited for.")
def _(D, Q):
    H = P.hist(D, 1, 1); a, g = H.ind("macd", 36, 78, 27)[:2]; out = []; side = 0; was = used = False
    for i in H.today("09:15", "14:45"):
        s = 1 if a[i] > g[i] else -1 if a[i] < g[i] else 0
        if s != side: side, was, used = s, False, False                       # the MACD has turned
        ln = _line(H, i, s) if s and not used else np.nan
        now = s * (H.o[i] - ln) > 0 and s * (H.c[i] - ln) > 0
        if now and not was:
            used, m = True, int(H.m[i])
            if m >= T("09:20"): out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="MACD and trend line agree"))
        was = now
    return out


# ------------------------------------------------------------------------------------------------------ R2-071
@strat("R2-071", "Trend-line breakout, then a hammer: Rs 50 option, stop 5 and target 17 points", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", px=50.0, sl=5.0, tp=17.0, room=3),
       notes="3-minute NIFTY in an up trend. The last trend line broken today was a falling one, broken upwards; then a hammer forms (long lower wick, small body) and the call that "
             "costs about Rs 50 is bought at its close. The stop is 5 points under the price, or just under the lowest price of the option's last three candles if that is lower: the trader "
             "leaves two or three candles of room and never puts it right under the signal candle. The target is 17 points, as in the trade shown; they expect 10 to 20. The mirror, a "
             "rising line broken in a down trend and then a shooting star, buys the put.",
       filled="The lines were drawn by hand: here they join the last two turning points. Up trend: NIFTY against its 15-minute 20 EMA and yesterday's close. The chart (3 minutes), the put side "
              "and the hours (9:20 to 14:45, out at 15:15) are ours, and so is the limit of three trades a day. The trader bought an out-of-the-money call at 50 for want of capital: the option "
              "of this week nearest to Rs 50 is bought, late on expiry day it can be in the money. They also point at a hammer on the call's own chart: its price is recorded once a minute, too "
              "coarse to show a wick, so NIFTY's candle decides alone. The '30 to 40%' of room they mention has no clear meaning and is left out.")
def _(D, Q):
    H = P.hist(D, 3, 2); out = []; last = 0
    for i in H.today("09:15", "14:45"):
        last = 1 if _broken(H, i, 1) else -1 if _broken(H, i, -1) else last   # the side of the last trend line broken today
        s, m = P.pin(H, i), int(H.m[i])
        if not s or s != last or m < T("09:20") or P.view(D, m) != s: continue
        K = D.by_premium(s, m, Q["px"]); C = None if K is None else P.opt_chart(D, s, K, 0, 3, 0)
        if C is None: continue
        j = C.off + i - H.off; low = C.l[max(j - Q["room"] + 1, C.off):j + 1]; low = low[np.isfinite(low)]; p = float(D.opt(s, K, 0)["cf"][m])
        st = min([p - Q["sl"]] + [float(low.min()) - .05] * (len(low) > 0))
        out.append(opt_intent(s, m, K, 0, stop=st, ptgt_pts=Q["tp"], tag="hammer after the breakout" if s > 0 else "shooting star after the breakdown"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-080
def _up_turns(C, n=10, k=3.0):
    """the minutes of today at which Supertrend (n, k) turns up on an option's 1-minute chart (E.supertrend's arithmetic on plain numbers, for speed)"""
    ok = np.flatnonzero(np.isfinite(C.c)); h, l, c = C.h[ok], C.l[ok], C.c[ok]; out = []; up = dn = None; d = 1
    if len(c) <= n: return out
    tr, mid, x = E.true_range(h, l, c).tolist(), ((h + l) / 2).tolist(), c.tolist(); a = sum(tr[:n]) / n
    for i in range(n - 1, len(x)):
        if i >= n: a += (tr[i] - a) / n
        u, w = mid[i] - k * a, mid[i] + k * a
        if up is not None:
            if x[i - 1] > up: u = max(u, up)
            if x[i - 1] < dn: w = min(w, dn)
            if d < 0 and x[i] > dn: d = 1; out.append(int(ok[i]) - C.off)
            elif d > 0 and x[i] < up: d = -1
        up, dn = u, w
    return [m for m in out if m >= 0]


@strat("R2-080", "Buy arrow on the 1-minute chart of the in-the-money call or put", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", pairs=((18.0, 40.0), (20.0, 50.0), (22.0, 60.0)), calm=13.0, wild=18.0, exp_sl=15.0),
       notes="The 1-minute charts of the call and the put that are in the money at that time are watched; NIFTY's own chart is not needed. When the buy arrow appears on one of them, and never "
             "before, that option is bought at the candle's close. Stop 20 points under the price and target 50; in a calm market 18 and 40, in a volatile one 22 and 60. On the expiry day the "
             "stop is 15 points.",
       filled="The indicator is paid and its signal is not explained. Its BUY arrow is replaced by the open Supertrend (10, 3) turning up on the option's own chart; its 'buying zone', which only "
              "announces a trade, has no part of its own here. The trader gives a stop of 18 to 22 points and a target of 40, 50 or 60, both growing with the market's volatility: here India VIX under "
              "13 is calm and above 18 volatile. How far in the money is not said: one strike. This week's expiry, hours 9:20 to 14:45, out at 15:15 and up to three trades a day are ours; Supertrend turns up more often than "
              "the arrows shown, so the three are mostly bought early in the day. "
              "The figures for Bank Nifty (45 points) and the other markets are not used.")
def _(D, Q):
    q = np.arange(T("09:20"), min(D.upto, T("14:45")) + 1); q = q[np.isfinite(D.Cf[q])]; out = []
    if not len(q): return out
    atm = dict(zip(q.tolist(), (np.floor(D.Cf[q] / 50 + .5) * 50).astype(int).tolist()))
    for s in (1, -1):
        for K in sorted({a - 50 * s for a in atm.values()}):                  # one strike in the money
            C = P.opt_chart(D, s, K, 0, 1)
            if C is None: continue
            for m in _up_turns(C):
                if atm.get(m) != K + 50 * s: continue
                v = D.vix[m]; sl, tp = Q["pairs"][0 if v < Q["calm"] else 2 if v > Q["wild"] else 1]
                out.append(opt_intent(s, m, K, 0, pstop_pts=Q["exp_sl"] if D.is_exp else sl, ptgt_pts=tp, tag="buy arrow on the call" if s > 0 else "buy arrow on the put"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-088-1
def _night(D, s):
    """{strike: contracts open at yesterday's close} of this week's calls (s 1) or puts (s -1)"""
    if ("s24n", s) not in D._oc:
        Y = D.prev(1); out = {}
        for K in sorted({int(x[1]) for x in Y.tape.q if x[0] == D.near}) if Y is not None else ():
            o = D.opt_prev(s, K, 0); v = E.last_val(o["oi"], 374) if o is not None else np.nan
            if v == v: out[K] = v
        D._oc["s24n", s] = out
    return D._oc["s24n", s]


def _wall(D, s, near, flat):
    """the strike above the open with the most calls (s 1), or below it with the most puts (s -1), open last night; after an opening gap of at most `flat` % only
    strikes within `near` points of the open count"""
    far = near if abs(D.gap) <= flat else 1000; L = [(v, -abs(K - D.open), K) for K, v in _night(D, s).items() if 0 < s * (K - D.open) <= far]
    return max(L)[2] if L else None


def _ends(D, m, s, stop, tgt):
    """the minute after m at which NIFTY first reaches the stop or the target; 999 while it has not"""
    with np.errstate(invalid="ignore"): f = np.flatnonzero((s * (D.L if s > 0 else D.H)[m + 1:] <= s * stop) | (s * (D.H if s > 0 else D.L)[m + 1:] >= s * tgt))
    return m + 1 + int(f[0]) if len(f) else 999


@strat("R2-088-1", "Reversal at last night's highest open-interest strikes, strike by India VIX", "buy",
       P=dict(strike="sig", days="exp_and_before", wd_skip=4, maxn=3, t0="09:20", t1="14:45", near=150.0, flat=.5, zone=15.0, back=15, thin=.5, rr_t=2.0),
       notes="Expiry day and the day before, never a Friday. The evening before, the strikes with the most open calls (sellers above) and the most open puts (sellers below) are marked; after a flat "
             "opening the strongest ones near the open are used. When a 5-minute candle turns back down at the upper strike while calls are being written faster than puts, the put sellers are "
             "trapped and the put is bought; the mirror at the lower strike buys the call, and nothing is done in between. India VIX picks the strike: below 15 one in the money, 15 to 20 at the "
             "money, above 20 one out of the money. At most two trades before 11, none from 11 to 12, one after 12.",
       filled="The black candle and the day's zones come from a paid indicator that is not explained. Here the open-interest strikes are the zones, and the turning candle comes within 15 points of the "
              "strike and closes back while more calls than puts were added near the money in the last 15 minutes (puts for the call side). Volume profile (no buying where volume is missing): "
              "no trade on a candle with less than half the option volume of the ten before. The daily ATR only explains how large a day can be. The trader names 15 and 20 as limits for buying out of the money; 20 is given when they are asked for exact figures. "
              "They trade only on expiry day and advise the day before as well. Reversals are recommended while VIX is low; no other entry is taught, so they are played at every VIX. Flat opening: a "
              "gap up to 0.5%, as the day shown had a small one; near: 150 points. No stop or target is given: just beyond the candle and the level (10 to 40 points) and 2 x the risk. Chart (5 "
              "minutes), last entry (14:45) and exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); v = P.vol_bars(D, 5); W = {s: _wall(D, -s, Q["near"], Q["flat"]) for s in (1, -1)}; out = []; free = -1
    for a, b, most in (("09:20", "10:55", 2), ("11:59", "14:45", 1)):
        n = 0
        for i in H.today(a, b):
            m, j = int(H.m[i]), i - H.off; s = next((s for s in (1, -1) if W[s] is not None and P.rejection(H, i, W[s], s, Q["zone"])), 0)
            if not s or n >= most or m <= free or v[j] < Q["thin"] * np.mean(v[max(j - 10, 0):j]): continue
            dc, dp = P.oi_flow(D, m, Q["back"])                               # who has stepped in: call sellers at the top, put sellers at the bottom
            if not s * (dp - dc) > 0: continue
            st = P.stop_by(D, s, m, min(W[s], H.l[i]) if s > 0 else max(W[s], H.h[i])); x = D.vix[m]; K = D.atm(m) + s * (-50 if x < 15 else 50 if x > 20 else 0)
            it = I(D, s, m, st, rr=Q["rr_t"], K=K, e=0, tag=f"{'put' if s > 0 else 'call'} sellers' strike {W[s]}"); out.append(it); n += 1; free = _ends(D, m, s, st, it["itgt"])
    return out


# ------------------------------------------------------------------------------------------------------ R2-098
@strat("R2-098", "Index breakout taken when the option's own chart breaks its matching resistance", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", wait=15, room=3.0, ahead=3.0, rr_t=2.0),
       notes="5-minute NIFTY beside the chart of the ATM option. In an up trend a green candle closes just under the day's last turning high, and the call's own chart has its resistance at the same "
             "place in time; in the next 15 minutes the call is bought as soon as both lines are crossed. There is no trade if the premium goes first and stands more than 3 rupees above its line "
             "while NIFTY is still behind its own, or if it jumps while NIFTY has moved only 2 or 3 points. The stop is on the option, 3 rupees under the low of its candle that matches NIFTY's signal "
             "candle; the trade also ends if NIFTY falls under that candle. The mirror at the last turning low buys the put.",
       filled="How the view is formed is left to the viewer: here NIFTY against its 15-minute 20 EMA and yesterday's close, with the close at most one average candle away from the turning point. The "
              "option's resistance is its highest price around that same turning point. The trader leaves an order at the option's level in advance; as the purchase also depends on NIFTY, it is made at "
              "the next recorded price instead. No target is given: twice the risk on the option. Timeframe (5 minutes), strike (ATM, this week), hours (9:20 to 14:45, out at 15:15) and two "
              "trades a day are ours. A premium 'jump' is read as 4 rupees or more within the running candle.")
def _(D, Q):
    H = P.hist(D, 5, 3); end = min(D.upto, T("14:45")); got = {}
    for i in H.today("09:20", "14:40"):
        m = int(H.m[i]); s = P.color(H, i); w = P.last_swings(H, i, s, 1, today=True) if s else []
        if not w or not 0 <= s * (w[0][1] - H.c[i]) <= H.atr(i) or P.view(D, m) != s: continue
        a, lv = w[0]; K = D.atm(m); C = P.opt_chart(D, s, K, 0, 5, 0)
        if C is None: continue
        j, x = C.off + i - H.off, C.off + a - H.off; o = D.opt(s, K, 0); h = C.h[max(x - 1, C.off):x + 2]; h = h[np.isfinite(h)]
        if not len(h) or not np.isfinite(C.l[j]) or o["cf"][m] > h.max(): continue                   # no matching line, or the premium has gone first
        line, low = float(h.max()), max(float(C.l[j]) - Q["room"], .05)
        for q in range(m + 1, min(m + Q["wait"], end) + 1):
            c, p, b = D.C[q], o["c"][q], q - q % 5
            if not (np.isfinite(c) and np.isfinite(p)): continue
            if (s * (c - lv) <= 0 and p > line + Q["ahead"]) or (s * (c - D.O[b]) <= 3 and p - o["o"][b] >= 4): break       # the premium runs ahead of NIFTY
            if s * (c - lv) > 0 and p > line:
                st = min(H.l[i] - 1, c - 5) if s > 0 else max(H.h[i] + 1, c + 5)
                got.setdefault(a, []).append((q, -i, opt_intent(s, q, K, 0, stop=low, tgt=p + Q["rr_t"] * (p - low), istop=float(st), ref=float(c), tag="both charts through their line")))
                break
    return sorted((min(x, key=lambda z: z[:2])[2] for x in got.values()), key=lambda x: x["m"])      # one trade for a turning point: the first; of its signal candles the latest


# ------------------------------------------------------------------------------------------------------ R2-103
@strat("R2-103", "Bounce from support in a falling market, Rs 5 option for a budget of Rs 500", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", px=5.0, least=3.0, budget=500.0, rr_t=3.0),
       notes="NIFTY has been falling (5-minute closes under a falling 20 EMA) and comes down to a support. The first 1-minute candle that opens above the level, touches it and closes green above "
             "it is read as buyers taking over: a call of this week that costs about Rs 5 is bought, one lot for less than Rs 500. The stop is small, just beyond the support, and the target "
             "much bigger, three times as far. The mirror, a rising market turned back at a resistance, buys a put. Such cheap options are on the list mostly on the expiry day and the one or two "
             "days before it; on other days there is no trade.",
       filled="The trader decides by eye and names no trigger, level, stop or target. Levels here: yesterday's high, low and close, recent 15-minute turning points, the day's open and first range, round "
              "hundreds. The stop cost them Rs 39 on one lot, 0.6 rupees, about 10 NIFTY points for such an option: here it is 10 to 40 NIFTY points. The target is only called much bigger than the "
              "stop: 3 x the risk; they lowered it during the trade, for which there is no rule. 'Not too low either' is read as at least Rs 3. Their limit order a little under the price is "
              "a purchase at the next price. The put side is named without a trigger: it is the mirror. Hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); out = []; levels = {}
    for i in H.today("09:20", "14:45"):
        s, m = P.color(H, i), int(H.m[i]); k = (m + 1) // 15
        if not s: continue
        if k not in levels: levels[k] = P.sr(D, 15 * k - 1 if k else 4)          # they change with each finished 15-minute candle
        o, z = float(H.o[i]), float(H.l[i] if s > 0 else H.h[i]); L = [x for x in levels[k] if s * z <= s * x < s * o]        # touched, opened and closed on its right side
        if not L or P.trend(D, m, 5, 20) != -s: continue
        K = D.by_premium(s, m, Q["px"], 0, Q["least"], Q["budget"] / E.LOT); lv = min(L) if s > 0 else max(L)
        if K is not None: out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])), rr=Q["rr_t"], K=K, e=0, tag=f"{'bounce from' if s > 0 else 'turned back at'} {lv:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-107
def _back(H, lv, s, i0, last=24, tol=.0005):
    """after the break of a level at candle i0: the first candle that comes back to it, once the price had left it by an average candle, and closes again on the side of the break;
    None if a candle closes back through it before, or after `last` candles"""
    far, gone = H.atr(i0), False
    for i in range(i0, min(i0 + 1 + last, len(H.c))):
        if not np.isfinite(H.c[i]) or s * (H.c[i] - lv) < -tol * lv: return None
        if gone and P.rejection(H, i, lv, s, tol * lv): return i
        gone = gone or s * ((H.h[i] if s > 0 else H.l[i]) - lv) >= far
    return None


def _fails(H, i, s, levels):
    """exit signals: the minutes at which a candle after i has reached one of the levels ahead but closed back before it"""
    ex = np.zeros(375, bool); x, c, m = (H.h if s > 0 else H.l)[i + 1:], H.c[i + 1:], H.m[i + 1:]
    with np.errstate(invalid="ignore"):
        for v in levels: ex[m[(s * (x - v) >= 0) & (s * (c - v) < 0)]] = True
    return ex


@strat("R2-107", "Fibonacci 0.5 and marked levels: bounce, or break and return, on closed candles", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", big=3.0),
       notes="5-minute NIFTY, decided only when a candle has closed. Calls are bought when a pullback holds the 0.5 Fibonacci level of the last move up, when the price comes back to the place where the "
             "morning's sharp rally started and turns up there, when a level marked in the morning is broken upwards and then held on the way back, or when a W pattern closes above its neckline. Puts "
             "are bought on the mirror: the M pattern with a broken neckline, a level broken downwards and touched again from below. The stop is just beyond the level. At the next high or level ahead the "
             "trade is booked if a candle reaches it and closes back before it, and kept if the candle closes beyond.",
       filled="The levels were drawn by hand: here they are those known at 9:30 (yesterday's high, low and close, recent 15-minute turning points, the open and first range, round hundreds). A move for the "
              "Fibonacci tool is the last swing between turning points, three average candles or more; a sharp rally starts from small candles left by a strong one before 11:00. A break alone is not "
              "bought: the trader calls the return to the broken level the chance to enter. The return counts within two hours and once the price had left the level by an average candle. Stop: 10 to 40 NIFTY points. Levels closer "
              "than the risk are passed over for booking. 'No trade when confused': none when the same candle asks for a call and a put. Instrument and chart are not named: "
              "NIFTY, 5 minutes, ATM option of this week; the W pattern, hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); out = []; day = H.today("09:20", "14:45"); after = H.today("09:30", "14:45")
    def add(i, s, lv, tag, ahead=()):
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, lv); far = [x for x in [*ahead, *P.sr(D, m)] if s * (x - c) >= abs(c - st)]
        out.append(I(D, s, m, st, sig=_fails(H, i, s, far), tag=tag))
    for i in day:
        g = P.leg(H, i)
        if g is not None and g[3] >= H.off and abs(g[1] - g[0]) >= Q["big"] * H.atr(g[3]):
            a, b, s, x = g; lv = P.fib(a, b, .5)
            if P.rejection(H, i, lv, s) and (s * (H.c[x + 1:i] - lv) > 0).all(): add(i, s, lv, "0.5 Fibonacci level held", (b,))
        for s in (1, -1):
            for lo, hi, q in P.zones(H, i, s):
                edge, end = (hi, lo) if s > 0 else (lo, hi)
                if H.off <= q < i and H.m[q] <= T("11:00") and s * (H.c[i - 1] - edge) > 0 and P.rejection(H, i, edge, s): add(i, s, end, "start of the morning's sharp move held"); break
            n = P.double(H, i, s)
            if n is not None: add(i, s, n[0], "W pattern, neckline broken" if s > 0 else "M pattern, neckline broken")
    for lv in P.sr(D, 14) if after else ():
        for s in (1, -1):
            b = P.break_at(H, lv, s, after); i = _back(H, lv, s, b) if b is not None else None
            if i is not None and i <= after[-1]: add(i, s, lv, "marked level broken and held")
    side = {}
    for x in out: side.setdefault(x["m"], set()).add(x["s"])
    return sorted((x for x in out if len(side[x["m"]]) == 1), key=lambda x: x["m"])                # a candle that asks for a call and a put is confusion: no trade
