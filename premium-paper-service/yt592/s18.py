"""Batch F, 40 rows completed: indicator combinations, fixed-time entries, overnight trades and positions held for days."""
from datetime import date

import numpy as np

from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, legs_intent, buy_stop_intent, sig_from, pivots, vwap_arr, daily_ind, implied_vol, years_left, NAN

BTST = T("15:15") - 1                                    # the minute that ends at 3:15 pm
_C = {}
E._ON_SETUP.append(_C.clear)


def _past(D, s, m, level, least=5.0, most=590.0):
    """a stop the video states: 1 point beyond that level, however far it is (never nearer than `least`)"""
    return P.stop_by(D, s, m, level, least, most)


def _trade_through(D, s, level, m0, m1):
    """the first minute after m0, up to m1, in which NIFTY trades beyond the level on side s, or None"""
    x = D.H[m0 + 1:m1 + 1] if s > 0 else -D.L[m0 + 1:m1 + 1]
    with np.errstate(invalid="ignore"): f = np.flatnonzero(x > s * level)
    return m0 + 1 + int(f[0]) if len(f) else None


def _event(D, m, k=1.05, n=10):
    """a big event is awaited: India VIX stands 5% above its average close of the last ten days"""
    if D.vx is None: return False
    a = np.nanmean(D.vx.daily_series(n)[:, 3]); return bool(D.vix[m] >= k * a)


def _new_cal_week(D):
    return D.ix > 0 and date.fromisoformat(D.IX.dates[D.ix - 1]).isocalendar()[:2] != date.fromisoformat(D.d).isocalendar()[:2]


# ------------------------------------------------------------------------------------------------------ part 1
def _willr(H, i, n=280):
    """Williams %R of the last n candles there are"""
    a = max(i - n + 1, 0); hh, ll = np.nanmax(H.h[a:i + 1]), np.nanmin(H.l[a:i + 1]); return -100 * (hh - H.c[i]) / (hh - ll) if hh > ll else NAN


@strat("V15", "Williams %R (280) on three timeframes (Dhan)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", ptgt=.10, hold=120, zone=20.0),
       notes="Williams %R with length 280 is overbought (above -20) on the hourly and the 20-minute chart, now and already at yesterday's close. When it moves freshly into that zone "
             "on the 5-minute chart, and the at-the-money call's own 5-minute chart is overbought too, the call is bought. The mirror (oversold, below -80, with the put's own chart overbought) buys the put. "
             "It is sold at a profit of 10% of the premium or after two hours; a stop just beyond the signal candle, 10 to 40 NIFTY points away, limits the loss. All charts seldom agree: about once a month.",
       filled="No stop is given: ours is just beyond the signal candle. The overbought and oversold lines are not named: the usual -20 and -80. 'For a stretch of days' became 'now and at yesterday's close'. The "
              "trader books 10 to 12%, here at 10%. The option's own chart is read over today's candles only: a weekly option loses value every day and would hardly ever stand high in a range of 280 candles. Taught on Bank Nifty, Sensex and shares; played on NIFTY.")
def _(D, Q):
    H, A, B = P.hist(D, 5), P.hist(D, 60), P.hist(D, 20); w, wa, wb = H.ind("willr", 280), A.ind("willr", 280), B.ind("willr", 280); out = []
    in_ = lambda v, s: v >= -Q["zone"] if s > 0 else v <= -100 + Q["zone"]
    ok = [s for s in (1, -1) if A.off and B.off and in_(wa[A.off - 1], s) and in_(wb[B.off - 1], s)]
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i])
        for s in ok:
            if not (in_(w[i], s) and np.isfinite(w[i - 1]) and not in_(w[i - 1], s) and in_(wa[P.at(A, m)], s) and in_(wb[P.at(B, m)], s)): continue
            K = D.atm(m); O = P.opt_chart(D, s, K, 0, 5, 0)
            if O is None or not _willr(O, P.at(O, m)) >= -Q["zone"]: continue
            out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), K=K, e=0, tag="%R on all charts"))
    return out


def _ha_alert(D, back=5):
    """the last Heikin Ashi alert of the daily chart -> (s, high, low of that day's normal candle, opposite band now, days ago) or None"""
    if "ha" not in _C: _C["ha"] = {}
    if D.ix in _C["ha"]: return _C["ha"][D.ix]
    r = None; d = E.daily_all()[max(D.ix - 260, 0):D.ix]
    if len(d) > 40:
        ho, hh, hl, hc = E.heikin(d[:, 0], d[:, 1], d[:, 2], d[:, 3]); lo, _, up = E.bollinger(hc, 20, 2.0)
        with np.errstate(invalid="ignore"): tl, th = hl <= lo, hh >= up
        n = len(d)
        for q in range(n - 1, n - 1 - back, -1):
            if tl[q] or th[q] or tl[q - 1] == th[q - 1]: continue
            s = 1 if tl[q - 1] else -1; later = d[q + 1:]
            if not len(later) or (later[:, 1].max() <= d[q, 1] and later[:, 2].min() >= d[q, 2]): r = (s, float(d[q, 1]), float(d[q, 2]), float(up[-1] if s > 0 else lo[-1]), n - 1 - q)
            break
    _C["ha"][D.ix] = r; return r


def _ha_flip(D, Q, pos, m):
    if pos.days and m == 0:
        a = _ha_alert(D)
        if a and a[0] == -pos.s and a[4] == 0: return "alert the other way"
    return None


@strat("V33", "Daily Bollinger Band with a Heikin Ashi alert candle (Sagar Sinha)", "buy",
       P=dict(expiry="next", maxn=1, tx="15:15"), manage=_ha_flip,
       notes="Daily NIFTY as Heikin Ashi candles with Bollinger Bands (20, 2): after a candle that touched the lower band, the next one that stays inside without touching it is the alert. When NIFTY then trades above "
             "the high of that day's normal candle, next week's at-the-money call is bought; after a touch of the upper band and a break of the low, the put. The stop is the other end of the alert day; if that breaks first the alert is "
             "void. Half is sold at twice the risk and half at the opposite band; everything goes on an alert the other way or on the option's expiry day. A rare trade: about 20 a year.",
       filled="The trader sells or buys the future with an at-the-money option as a hedge; a bought option is the same position and stands in, next week's because the trade is held for days. A touch is counted by "
              "the wick. Both spoken targets are played, half each. How long an alert stays good is not stated: here five sessions.")
def _(D, Q):
    a = _ha_alert(D)
    if a is None: return []
    s, h, l, band, _ = a; m1, m2 = _trade_through(D, s, h if s > 0 else l, -1, T("15:00")), _trade_through(D, -s, l if s > 0 else h, -1, T("15:00"))
    if m1 is None or (m2 is not None and m2 <= m1): return []
    st = _past(D, s, m1, l if s > 0 else h); c = float(D.Cf[m1]); g = [c + 2 * s * abs(c - st)] * 2
    if s * (band - c) > 10: g[1] = band
    g.sort(key=lambda x: s * x); return [I(D, s, m1, st, tgt=g[0], itgt2=g[1], carry="expiry", tag="alert day broken")]


@strat("V90", "Rollover window, 2:30 to 3:10 pm on expiry (Gautam Jha)", "buy",
       P=dict(days="exp_only", side="call", maxn=2, t0="14:30", t1="15:10", small=4),
       notes="Expiry day, 2:30 to 3:10 pm, 1-minute NIFTY: after four small candles a good green one appears (a big body, at least the usual size). The trader reads it as the start of the rollover and buys the at-the-money call. "
             "The stop is just below that green candle; the call is sold when a red candle closes under the low of the candle before it, or at 3:15 pm.",
       filled="The chart is not stated: 1 minute, as it is a scalp of 5 to 10 minutes. It is played on every weekly expiry, not only the monthly one. 'Small' means under the average candle, 'good' at least the average with a body of "
              "60%. Strike and two trades a day are ours. No target is given and none is used. Only the call side is taught.")
def _(D, Q):
    H = P.hist(D, 1, 2); n = Q["small"]; out = []; B = D.bars(1); ex = np.zeros(375, bool)
    with np.errstate(invalid="ignore"): ex[1:] = (B.c[1:] < B.o[1:]) & (B.c[1:] < B.l[:-1])
    for i in H.today("14:30", "15:10"):
        a = H.atr(i - n - 1)
        if P.strong(H, i) == 1 and all(P.rng(H, k) < a for k in range(i - n, i)): m = int(H.m[i]); out.append(I(D, 1, m, _past(D, 1, m, H.l[i]), sig=ex, tag="green candle in the window"))
    return out


def _share_days(D, name, n=56):
    """a share's last n daily candles before today -> [days, 5] open high low close volume, oldest first"""
    out = []
    for k in range(min(n, D.ix), 0, -1):
        r = E.STOCKS.day(D.IX.dates[D.ix - k], name)
        if r is None: continue
        c = r["c"][np.isfinite(r["c"])]
        if len(c): out.append((r["o"][np.isfinite(r["o"])][0], np.nanmax(r["h"]), np.nanmin(r["l"]), c[-1], np.nansum(r["v"])))
    return np.array(out, float).reshape(-1, 5)


def _screen(D, x):
    """share x passes the eight conditions at 3:15 pm (today's 5-minute candles 0 .. 71)"""
    k = D.stk(x)
    if k is None or not np.isfinite(k["c"][71]) or not np.isfinite(k["o"][0]): return False
    o, h, l, c = k["o"][0], np.nanmax(k["h"][:72]), np.nanmin(k["l"][:72]), k["c"][71]
    if not c > o or c - o <= .1 * (h - l): return False
    v = np.nansum(k["v"][:72])
    if not v > 1.5 * _share_days(D, x, 20)[:, 4].sum() / 20: return False      # the quick question first
    d = _share_days(D, x)
    if len(d) < 52: return False
    z = np.append(d[:, 3], c); e20, e50, r = E.ema(z, 20)[-1], E.ema(z, 50)[-1], E.rsi(z, 14)
    if not (c > e20 > e50 and 50 <= r[-1] <= 65 and E.macd(z)[2][-1] > 0): return False
    q = E.stoch(r, r, r, 14, 3, 3)[0]; return bool(q[-1] > q[-2] and E.supertrend(np.append(d[:, 1], h), np.append(d[:, 2], l), z, 10, 3.0)[1][-1] == 1)


@strat("V155", "Overnight momentum screen at 3:15 pm (Dhan; shares on NIFTY)", "buy",
       P=dict(expiry="next_exp", side="call", maxn=1, down=.7, need=1),
       notes="At 3:15 pm, on a day NIFTY is not down more than 0.7%, the trader's screen is run over NIFTY's 50 shares: a green day that is not a doji, price above the 20 EMA, the 20 above the 50 EMA, daily RSI between 50 and 65, MACD bars "
             "above zero, price above Supertrend, unusual volume and Stochastic RSI higher than yesterday. If a share passes all eight, NIFTY's at-the-money call is bought and sold the next morning at 9:30.",
       filled="The trader buys the 19 or so shares that pass out of 3,000 and holds them overnight; shares are not traded here, so they are the condition and NIFTY's call is the trade. Unusual volume is ours: 1.5 times the average of the last 20 "
              "days. Supertrend is 10, 3. The exit time (9:30, from the remark about the first 15 minutes) is ours. No stop is given and none is used: the most that can be lost is the premium.")
def _(D, Q):
    m = BTST
    if D.upto < m or 100 * (D.Cf[m] / D.PC - 1) < -Q["down"]: return []
    L = [x for x in E.NIFTY50 if _screen(D, x)]; return [I(D, 1, m, carry=1, x_next="09:30", tag="screen: " + ", ".join(L[:4]))] if len(L) >= Q["need"] else []


@strat("V164-2", "12:45 candle on the 30-minute chart (Trade With Dr Devendra)", "buy",
       P=dict(maxn=2, t0="13:15", t1="14:45"),
       notes="The 30-minute NIFTY candle of 12:45 to 1:15 pm is marked. If it is red, a 1-minute candle that closes above its top buys the at-the-money call. If it is green, a 1-minute close below its bottom buys the put, and a "
             "1-minute candle that dips to its middle (50%) and closes back above it buys the call. The stop is beyond the signal candle or the level, 10 to 40 points away; the target is twice the risk; out at 3:15 pm.",
       filled="The trader shows it on an option's or the index's chart; here it is NIFTY's. Stop, target, strike and the last entry (2:45 pm) are not stated and are ours. The 30-period average was only a remark about one day and is not a condition.")
def _(D, Q):
    H = P.hist(D, 30); j = H.off + T("12:45") // 30
    if not np.isfinite(H.c[j]) or not P.color(H, j): return []
    hi, lo = float(H.h[j]), float(H.l[j]); red = P.color(H, j) < 0; s, lv = (1, hi) if red else (-1, lo); A = P.hist(D, 1, 2); out = []; idx = A.today("13:16", "14:45")
    i = P.break_at(A, lv, s, idx)
    if i is not None: m = int(A.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(A.l[i], lv) if s > 0 else max(A.h[i], lv)), rr=2, tag="12:45 candle broken"))
    if not red:
        mid = (hi + lo) / 2; k = next((k for k in idx if P.rejection(A, k, mid, 1)), None)
        if k is not None: m = int(A.m[k]); out.append(I(D, 1, m, P.stop_by(D, 1, m, min(A.l[k], mid)), rr=2, tag="middle of the 12:45 candle held"))
    return sorted(out, key=lambda x: x["m"])


@strat("V174-2", "Range-market Stochastic 7,3,2 reversal (Market Maharathi, Sujeet Singh)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", flat=.7, ob=80.0, os=20.0),
       notes="Only when the daily 10 and 20 EMAs are both flat (each moved less than 0.7% in five days), so that the market is a range. On 15-minute candles: Stochastic (7, 3, 2) is overbought (80) and a red candle turns back from a "
             "resistance: buy the at-the-money put. Stochastic oversold (20) and a candle that turns up from a support: buy the call. The stop is just beyond the level, the target is twice the risk, at most two trades a day.",
       filled="What counts as flat, the 80 and 20 lines, the stop, the target and the strike are not stated and are ours. Support and resistance are yesterday's high, low and close, 15-minute turning points and round hundreds. "
              "The Stochastic may have been in its zone on the signal candle or the one before.")
def _(D, Q):
    if any(not abs(daily_ind(D, "ema", n) / daily_ind(D, "ema", n, 6) - 1) * 100 < Q["flat"] for n in (10, 20)): return []
    H = P.hist(D, 15); k = H.ind("stoch", 7, 3, 2)[0]; out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            if not (min(k[i], k[i - 1]) <= Q["os"] if s > 0 else max(k[i], k[i - 1]) >= Q["ob"]) or P.color(H, i) != s: continue
            lv = [x for x in P.sr(D, m) if P.rejection(H, i, x, s)]
            if lv: x = min(lv) if s > 0 else max(lv); out.append(I(D, s, m, P.stop_by(D, s, m, x), rr=2, tag=f"range, level {x:.0f}"))
    return out


def _calm(D, Q, pos, m):
    v = float(D.vix[m]); x = pos.x
    if v != v: return None
    x["top"] = max(x.get("top", v), v); return "premiums falling again" if v <= (1 - Q["drop"]) * x["top"] else None


@strat("V178", "Call plus put bought before a big event (Neeraj Joshi)", "buy",
       P=dict(expiry="next_exp", maxn=1, drop=.05), manage=_calm,
       notes="When the market is waiting for a big event, one at-the-money call and one at-the-money put are bought together at 3:00 pm. Both are sold as soon as the uncertainty is gone and premiums fall: when India VIX is 5% under "
             "its highest since the purchase. After three sessions they are sold in any case.",
       filled="There is no calendar of events (elections, RBI, government) in the data. Before such days India VIX climbs, so 'an event is due' is read as: India VIX stands at least 5% above its average of the last ten days. Strike, expiry, "
              "the hour, the sign for leaving and the limit of three sessions are ours. No stop or target is given: the most that can be lost is the premium.")
def _(D, Q):
    m = T("15:00") - 1
    if D.upto < m or not _event(D, m): return []
    K = D.atm(m); return [legs_intent(m, [(1, K, 1), (-1, K, 1)], carry=3, tag="event straddle")]


@strat("V180", "Hourly MACD plus average stack, 5-minute entry (Himanshu Arora; stock rule on NIFTY)", "buy",
       P=dict(strike="otm1", maxn=2, t0="10:00", t1="14:30", ptgt=.25),
       notes="Hourly NIFTY gives the direction: the slow MACD (48, 104, 36) shows green bars and the 10 average is above the 30 and the 30 above the 100. On the 5-minute chart the same two things must turn bullish; "
             "when the high of that candle is broken, between 10:00 and 2:30, the call one strike out is bought. The stop is the last swing low, the target 25% of the premium. It is also sold when the "
             "10 average falls under the 30, when the MACD turns red, or at 3:15 pm. Puts are the mirror.",
       filled="Taught on NIFTY 100 shares, whose options are not recorded: it runs on NIFTY. Only 'three settings times four' was said, so the MACD signal is 36; the averages are simple ones. The target is the middle of the "
              "stated 20 to 30%; the partial booking the trader sometimes does is left out. The candle's high must break within 15 minutes; two trades a day.")
def _(D, Q):
    A, H = P.hist(D, 60), P.hist(D, 5); st = lambda G: (G.ind("sma", 10), G.ind("sma", 30), G.ind("sma", 100), G.ind("macd", 48, 104, 36)[2])
    def side(z, i):
        a, b, c, h = (x[i] for x in z); return 1 if h > 0 and a > b > c else -1 if h < 0 and a < b < c else 0
    za, z = st(A), st(H); out = []; a, b, _, h = (x[H.off:] for x in z)
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, (s * (a - b) < 0) | (s * h < 0)) for s in (1, -1)}
    for i in H.today("09:55", "14:29"):
        s = side(z, i)
        if not s or side(z, i - 1) == s: continue
        lv = H.h[i] if s > 0 else H.l[i]; m = _trade_through(D, s, lv, int(H.m[i]), min(int(H.m[i]) + 15, T("14:30")))
        if m is None or side(za, P.at(A, m)) != s: continue
        sw = P.last_swings(H, i, -s, 1)
        out.append(I(D, s, m, _past(D, s, m, sw[0][1] if sw else NAN, 10), sig=ex[s], tag="hourly and 5-minute agree"))
    return out


@strat("V188-1", "Overnight call plus put for equal money (Neeraj Joshi)", "buy",
       P=dict(expiry="next_exp", maxn=1, rupees=5000.0),
       notes="Every day at 3:15 pm one call and one put are bought for about the same money, Rs 5,000 each. Both are sold the next morning at 9:20. The trade lives on a big gap up or down; "
             "after a flat open both lose time value, as the trader says.",
       filled="The strikes are not stated: Rs 5,000 for one lot of 65 is a premium of about Rs 77, so the call and the put nearest to that price are taken, this week's (next week's on the expiry day). 3:15 is the middle of the "
              "stated 3:00 to 3:30, and 9:20 lies in the stated 9:15 to 9:30. No stop is given; the loss is limited to the premium. No day is skipped.")
def _(D, Q):
    m = BTST; e = 1 if D.is_exp else 0
    if D.upto < m: return []
    c, p = (D.by_premium(s, m, Q["rupees"] / 65, e) for s in (1, -1)); return [legs_intent(m, [(1, c, 1, e), (-1, p, 1, e)], carry=1, x_next="09:20", tag="overnight pair")] if c and p else []


@strat("V188-2", "Overnight momentum basket from different sectors (Neeraj Joshi; shares on NIFTY)", "buy",
       P=dict(expiry="next_exp", side="call", maxn=1, up=1.0, need=5),
       notes="At 3:15 pm the trader looks for five shares, each from another sector, that are up at least 1% on the day, still rising in the last half hour and traded more than usual then. If NIFTY's 50 shares "
             "offer such a basket, NIFTY's at-the-money call is bought and sold right after the next open, at 9:16.",
       filled="The trader buys the five or six shares themselves; shares are not traded here, so they are the condition and NIFTY's call is the trade. What 'high momentum' and 'high volume' mean is ours: up 1%, and more volume a candle since "
              "2:45 than on average that day. A share that has turned down never counts, which replaces the swapping of weak shares. No stop is given and none is used: the premium is the limit.")
def _(D, Q):
    m = BTST
    if D.upto < m: return []
    mv = D.moves(m); n = 0
    for sec, names in E.SECTORS.items():
        if sec == "other": continue
        for x in names:
            if not mv.get(x, 0) >= Q["up"]: continue
            k = D.stk(x)
            if k is None: continue
            c, v = k["c"], np.nan_to_num(k["v"])
            if c[71] > c[65] and v[66:72].mean() > v[:66].mean(): n += 1; break
    return [I(D, 1, m, carry=1, x_next="09:16", tag=f"{n} strong sectors")] if n >= Q["need"] else []
# ------------------------------------------------------------------------------------------------------ part 2
def _gap_exit(D, Q, pos, m):
    if not pos.days: return None
    if abs(D.gap) >= Q["flat"]: return "opened with a gap"
    return "one side up 50%" if any(pos.price(i, m) >= 1.5 * x["in"] for i, x in enumerate(pos.legs)) else None


@strat("V189", "Pre-event overnight call plus put at 3:15 pm (Pushkar Raj Thakur)", "buy",
       P=dict(expiry="next_exp", maxn=1, flat=.3), manage=_gap_exit,
       notes="On a Monday, Tuesday or Wednesday at 3:15 pm, when a big event is awaited, the call and the put of the strike where both cost about the same are bought together. If NIFTY opens the next day with a gap "
             "of 0.3% or more, both are sold at once. After a flat open they are kept until one of them is up 50%, at the latest until 10:15. Never on a Friday.",
       filled="No calendar of events is in the data: 'an event is awaited' is read as India VIX standing at least 5% above its average of the last ten days, as it climbs before such days. The gap size and the last exit at 10:15 "
              "are ours; the wait for 50% after a flat open follows an unclear passage. The open interest was only a warning and is not used. No stop is given; the premium is the limit. One lot.")
def _(D, Q):
    m = BTST; e = 1 if D.is_exp else 0
    if D.wd > 2 or D.upto < m or not _event(D, m): return []
    a = D.atm(m); L = [(abs(P.prem(D, 1, K, m, e) - P.prem(D, -1, K, m, e)), K) for K in range(a - 100, a + 101, 50) if D.quoted(1, K, m, e) and D.quoted(-1, K, m, e)]
    L = [x for x in L if x[0] == x[0]]
    if not L: return []
    K = min(L)[1]; return [legs_intent(m, [(1, K, 1, e), (-1, K, 1, e)], carry=1, x_next="10:15", tag="pair before the event")]


@strat("V194-5", "Overnight gap view from the big players' bias and the 3 pm candle (THE INDIAN MARKET)", "buy",
       P=dict(expiry="next_exp", maxn=1, edge=.25),
       notes="At 3:15 pm: if the bias of the day is bearish, NIFTY closes near the day's low and the 15-minute candle of 3:00 pm closes below the last marked low, a gap down is expected and the at-the-money put is bought. The mirror (bullish, "
             "near the day's high, above the last marked high) buys the call. If the candle has not closed beyond the zone there is no trade. The option is sold the next morning at 9:30, without a stop, as taught.",
       filled="'FII-Pro' is the trader's own reading and is not explained: here more calls than puts opened since the morning (this week, three strikes each side of the money) is bearish, more puts is bullish. The marked zone is the last "
              "15-minute turning point; 'near' is the outer quarter of the day's range. The exit time and the at-the-money strike are ours. The trader risks only profit money: here one lot.")
def _(D, Q):
    m = BTST
    if D.upto < m: return []
    H = P.hist(D, 15); i = P.at(H, m); dc, dp = P.oi_flow(D, m); h, l = P.so_far(D, m); c = float(H.c[i]); s = 1 if dp > dc else -1 if dc > dp else 0
    if not s or not h > l or (h - c if s > 0 else c - l) > Q["edge"] * (h - l): return []
    z = P.last_swings(H, i - 1, s, 1); return [I(D, s, m, carry=1, x_next="09:30", tag="3 pm candle beyond the zone")] if z and s * (c - z[0][1]) > 0 else []


@strat("V202", "Event-day Supertrend 20/2 with PCR (Pushkar Raj Thakur)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", lean=.1),
       notes="Only on days when a big event is in the air. On 5-minute NIFTY, when Supertrend (20, 2) turns to buy and the put-call ratio agrees (above 1, or up by 0.1 in the last hour), the at-the-money call is bought; when it turns to sell and "
             "the ratio is below 1, or down by 0.1, the put. There is no target: the option is kept until a candle closes beyond the Supertrend line and it turns back, or until 3:15 pm.",
       filled="There is no calendar of events: such a day is one on which India VIX stands at least 5% above its average of the last ten days. The PCR of the trader's software is replaced by open puts per open call of this week, ten strikes each "
              "side; 0.1 as 'strongly improving' is ours. The turn of Supertrend also stands for the range that breaks. Strike and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); d = H.ind("st", 20, 2.0)[1]; out = []; t = d[H.off:]
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, t == -s) for s in (1, -1)}
    for i in H.today("09:30", "14:45"):
        s = int(d[i]) if np.isfinite(d[i]) else 0; m = int(H.m[i])
        if not s or d[i - 1] != -s or not _event(D, m): continue
        a, b = P.pcr(D, m), P.pcr(D, max(m - 60, 4))
        if s * (a - 1) > 0 or s * (a - b) >= Q["lean"]: out.append(I(D, s, m, sig=ex[s], tag=f"Supertrend turned, PCR {a:.2f}"))
    return out


@strat("V234", "Reversal candle with volume above its average (Neeraj Joshi)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", n=20),
       notes="5-minute NIFTY with a moving average on the volume. A bullish candle pattern (hammer, bullish engulfing, morning star) that closes up on rising volume above the average buys the at-the-money call; a bearish pattern "
             "that closes down on such volume buys the put. Moves on average or low volume are not traded. The stop is just beyond the pattern, 10 to 40 points away, the target twice the risk.",
       filled="NIFTY has no volume: the contracts traded in this week's options near the money stand in. The length of the volume average (20 candles of today, at least 6), the chart, stop, target and strike are not stated and are "
              "ours. The put side was only described as a strong downtrend; it is played as the mirror.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); out = []
    for i in H.today("09:45", "14:45"):
        j = i - H.off; s = P.reversal(H, i)
        if s and P.color(H, i) == s and v[j] > v[max(j - Q["n"], 0):j].mean() and v[j] > v[j - 1]:
            m = int(H.m[i]); w = H.l[i - 1:i + 1].min() if s > 0 else H.h[i - 1:i + 1].max(); out.append(I(D, s, m, P.stop_by(D, s, m, w), rr=2, tag="pattern on high volume"))
    return out


def _channel(H, n=13):
    """stands in for the Structure Adaptive Trend: the side of the last close beyond the high or low of the n candles before, and the middle of the last n candles"""
    k = ("chan", n)
    if k not in H._c:
        hh, ll = E.rollmax(H.h, n), E.rollmin(H.l, n); d = np.zeros(len(H.c), int)
        for i in range(n, len(H.c)): d[i] = 1 if H.c[i] > hh[i - 1] else -1 if H.c[i] < ll[i - 1] else d[i - 1]
        H._c[k] = (d, (hh + ll) / 2)
    return H._c[k]


@strat("V240", "Structure trend with Supertrend pullback entry (Trading Edge by PhonePe Invest)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", most=55.0),
       notes="5-minute NIFTY. The trend line is green for calls only and red for puts only. In a green trend the trader waits until the price dips to the line while Supertrend (10, 1) is red; when Supertrend turns green again "
             "on a green candle, the at-the-money call is bought at the next price. The stop is under the low of the dip, the target the same distance (1:1), at most 55 NIFTY points. The mirror in a red trend buys the put. At most three trades a day.",
       filled="The formula of the Structure Adaptive Trend is not published. With its length of 13 the trend turns green on a close above the highest high of the last 13 candles and red below their lowest low; the "
              "line is the middle of that range. The 55 points are the middle of the stated 50 to 60. Strike, hours and the limit of three trades are ours. The version on the option's chart is not played.")
def _(D, Q):
    H = P.hist(D, 5); d, line = _channel(H); st = H.ind("st", 10, 1.0)[1]; out = []
    for i in H.today("09:20", "14:45"):
        s = int(d[i])
        if not s or st[i] != s or st[i - 1] != -s or P.color(H, i) != s: continue
        j = i - 1
        while j > 1 and st[j - 1] == -s: j -= 1
        w = slice(j, i + 1); x = H.l[w] if s > 0 else H.h[w]
        if not (s * (x - line[w]) <= 0).any(): continue
        m = int(H.m[i]); t = _past(D, s, m, float(x.min() if s > 0 else x.max())); out.append(I(D, s, m, t, pts=min(abs(D.Cf[m] - t), Q["most"]), tag="dip to the trend line"))
    return out


@strat("V243", "5-point momentum buy, three legs from 9:35 (TradeMaster Edutech; Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=3, tx="15:15", mom=5.0, sl=15.0, sl3=22.0),
       notes="The prices at 9:35 are the starting point for three weekly options: a call one strike in the money, a put one strike in the money and an at-the-money call. Each one is bought on its own when it trades 5 points higher. The stop is 15 "
             "points for the first two and 22 for the third; once an option is 30 points up, its stop follows 15 points under its best price. No target, no second entry; all is closed at 3:15 pm.",
       filled="Taught on Bank Nifty; the points are kept as spoken. The third leg was the at-the-money call at about Rs 850: on NIFTY simply the at-the-money call. The captions are unclear about '30 points up, 15 points': it is read as "
              "the trailing rule above, for all three. The put's strike was garbled; it copies the first leg. Of 9:16 and 9:35 the later start is used.")
def _(D, Q):
    m = T("09:35") - 1; a = D.atm(m); out = []
    for s, K, sl, t in ((1, a - 50, Q["sl"], "call in the money"), (-1, a + 50, Q["sl"], "put in the money"), (1, a, Q["sl3"], "call at the money")):
        p = P.prem(D, s, K, m)
        if p == p: out.append(buy_stop_intent(s, m, K, 0, p + Q["mom"], "15:14", pstop_pts=sl, trail_pts=(30.0, 15.0), overlap=True, tag=t))
    return out


def _st3(H): return [H.ind("st", n, float(k))[1] for n, k in ((7, 2), (10, 3), (14, 4))]


def _fast_flip(D, Q, pos, m):
    H = P.hist(D, 60); i = P.at(H, m); return "fast Supertrend turned" if _st3(H)[0][i] == -pos.s else None


@strat("V252", "Three Supertrends agree on the hourly chart (Bharat Jhunjhunwala; stock options on NIFTY)", "buy",
       P=dict(expiry="next", maxn=1), manage=_fast_flip,
       notes="Hourly NIFTY with a fast, a normal and a slow Supertrend. When a candle closes with all three green, for the first time, and RSI has not been under 40 lately, next week's at-the-money call is bought; all three red and RSI not over 60 buys "
             "the put. There is no stop price and no target: the option is sold when the fast Supertrend changes colour, or on its expiry day at 3:15 pm. The trade can last for days.",
       filled="Taught on stock options with 30 to 40 days to run; only NIFTY's weekly options are recorded, so next week's is used. The settings are garbled in the captions: read as (7, 2), (10, 3) and (14, 4). RSI is 14 on the same chart, "
              "looked at over the last five candles. Part bookings and additions were mentioned without a rule and are left out.")
def _(D, Q):
    H = P.hist(D, 60, 10); S = _st3(H); r = H.ind("rsi", 14); out = []
    for i in H.today("09:15", "15:14"):
        s = next((s for s in (1, -1) if all(x[i] == s for x in S)), 0)
        if not s or all(x[i - 1] == s for x in S): continue
        w = r[i - 4:i + 1]
        if (w.min() >= 40) if s > 0 else (w.max() <= 60): out.append(I(D, s, int(H.m[i]), carry="expiry", tag="three Supertrends agree"))
    return out


def _cvd(D):
    """buying minus selling pressure [375], added up over the day: calls bought (their price rose in that minute) and puts sold count up, the opposite down"""
    if "cvd" not in D._oc:
        t = np.zeros(375); K0 = D.atm(0) if np.isfinite(D.Cf[0]) else D.atm(0, D.PC)
        for K in range(K0 - 100, K0 + 101, 50):
            for s in (1, -1):
                o = D.opt(s, K, 0)
                if o is not None: t += s * np.sign(np.nan_to_num(o["c"] - o["o"])) * np.nan_to_num(o["v"])
        D._oc["cvd"] = np.cumsum(t)
    return D._oc["cvd"]


@strat("V291-5", "Volume delta against the price (Neeraj Joshi)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45"),
       notes="5-minute NIFTY with the day's running sum of buying minus selling volume under it. When the price makes a lower low while that sum makes a higher low, the at-the-money call is bought as soon as the second low is confirmed; "
             "a higher high in price with a lower high in the sum buys the put. The stop is just beyond that turning point, 10 to 40 points away; the target is twice the risk.",
       filled="Buying and selling volume (CVD) is not recorded for NIFTY: here the minute's volume of this week's options near the money counts as buying when a call rises or a put falls, else as selling. The video shows only the idea: the chart, the "
              "entry (the turning point is known two candles later), stop, target and strike are ours.")
def _(D, Q):
    H = P.hist(D, 5); q = np.full(len(H.c), np.nan); q[H.off:] = _cvd(D)[H.m[H.off:]]; out = []
    for i in H.today("09:45", "14:45"):
        for s in (1, -1):
            L = P.last_swings(H, i, -s, 1, 2, True)
            if L and L[0][0] == i - 2 and P.divergence(H, i, q, s): m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, L[0][1]), rr=2, tag="volume delta disagrees"))
    return out


def _vix_way(D, m):
    """+1: India VIX's 9, 30 and 100 averages on 15 minutes all fall (good for NIFTY), -1: all rise, else 0"""
    if D.vx is None: return 0
    H = P.hist(D.vx, 15); i = P.at(H, m); d = [H.ind("sma", n)[i] - H.ind("sma", n)[i - 1] for n in (9, 30, 100)]; return 1 if max(d) < 0 else -1 if min(d) > 0 else 0


def _vix_flip(D, Q, pos, m): return "India VIX turned" if m % 15 == 14 and _vix_way(D, m) == -pos.s else None


@strat("V294", "India VIX averages as the NIFTY bias, for one or two days (Dhan)", "buy",
       P=dict(expiry="next", maxn=1, t0="09:30", t1="15:00"), manage=_vix_flip,
       notes="15-minute charts of India VIX and NIFTY. When the 9, 30 and 100 averages of VIX all fall, every dip of NIFTY is bought: a candle that dips to NIFTY's 20 EMA and closes green above it buys next week's at-the-money call. "
             "When all three rise, a bounce to the 20 EMA that fails buys the put, except near an all-time high. Held at most two more sessions; out earlier when all three averages have turned the other way, at the stop or at twice the risk.",
       filled="What a dip is, the stop (beyond the last turning point, 40 to 100 points), the target and the option are not stated and are ours. 'Near an all-time high' is within 1% of the highest price of the recorded history. The averages are simple ones.")
def _(D, Q):
    H = P.hist(D, 15); e = H.ind("ema", 20); out = []
    for i in H.today("09:30", "15:00"):
        for s in (1, -1):
            if not P.pullback(H, i, e, s): continue
            m = int(H.m[i])
            if _vix_way(D, m) != s or (s < 0 and H.c[i] >= .99 * np.nanmax(D.daily_series(500)[:, 1])): continue
            w = P.last_swings(H, i, -s, 1); w = w[0][1] if w else NAN; w = (min if s > 0 else max)(w, H.l[i] if s > 0 else H.h[i]); out.append(I(D, s, m, P.stop_by(D, s, m, w, 40, 100), rr=2, carry=2, tag="dip" if s > 0 else "bounce"))
    return out


@strat("V301-1", "Strike by India VIX: out, at or in the money (Saransh, Paisa Bolta Hai)", "buy",
       P=dict(strike="sig", maxn=4, t0="09:20", t1="10:45", tx="11:00"),
       notes="India VIX picks the strike: above 20 one strike out of the money, 15 to 20 at the money, below 15 one strike in the money. Traded only in the morning, out by 11:00. The entry: a 5-minute "
             "candle closes beyond the last turning point in the direction of the market view. The stop is behind the signal candle, 10 to 40 points away, the target twice the risk. Up to four trades when VIX is above 20, else only the first two signals.",
       filled="The video gives only the choice of the strike, the hours and the number of trades (three to five at a high VIX, fewer at a low one). The entry, stop and target are ours. The view: NIFTY against its 15-minute 20 EMA. "
              "The trader trades two days a week but does not say which, so every day is played.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "10:45"):
        m = int(H.m[i]); v = float(D.vix[m]); s = P.view(D, m)
        if v != v or not s or P.bos(H, i, s) is None: continue
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2, K=D.atm(m) + s * (50 if v > 20 else 0 if v >= 15 else -50), e=0, tag=f"VIX {v:.1f}"))
        if len(out) >= (4 if v > 20 else 2): break
    return out


def _hour_lines(D, m, tol=.0015):
    """levels of the hourly line chart (closes) at which the price has turned at least twice"""
    H = P.hist(D, 60, 20); i = P.at(H, m); k = ("hl", i)
    if k not in H._c:
        c = H.c[:i + 1]; c = c[np.isfinite(c)]; t = sorted(float(c[j]) for j in range(1, len(c) - 1) if (c[j] - c[j - 1]) * (c[j] - c[j + 1]) > 0); G = []
        for x in t:
            if G and x - G[-1][0] <= tol * x: G[-1].append(x)
            else: G.append([x])
        H._c[k] = [float(np.mean(g)) for g in G if len(g) > 1]
    return H._c[k]


@strat("V302", "RSI against its average, rejection at a 1-hour level (Roshan Mishra)", "buy",
       P=dict(maxn=2, t0="09:20", t1="11:00"),
       notes="Levels are drawn on the hourly line chart where the price has turned at least twice. On 5-minute candles, with RSI 14 above its own 20 average, NIFTY goes through such a level and comes back up from it with momentum: buy the "
             "at-the-money call. RSI below its average and a rejection down from a level buys the put. The stop is a little beyond the level; half is sold at twice the risk, half at three times. Entries only until 11:00.",
       filled="The momentum indicator is not named: the bars of MACD (12, 26, 9) must grow in the trade's direction. RSI is read on the 5-minute chart. The levels come from the last 20 sessions, and turning points within 0.15% are one level. "
              "Strike, two trades a day and the exit at 3:15 pm are ours. NIFTY opens at 9:15, so 9:00 became 9:20.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 14); a = E.sma(r, 20); g = H.ind("macd", 12, 26, 9)[2]; out = []
    for i in H.today("09:20", "11:00"):
        m = int(H.m[i])
        for s in (1, -1):
            if not (s * (r[i] - a[i]) > 0 and s * (g[i] - g[i - 1]) > 0 and P.color(H, i) == s): continue
            lv = [x for x in _hour_lines(D, m) if P.rejection(H, i, x, s)]
            if not lv: continue
            x = min(lv) if s > 0 else max(lv); t = P.stop_by(D, s, m, x); q = abs(D.Cf[m] - t); out.append(I(D, s, m, t, pts=2 * q, itgt2=float(D.Cf[m] + 3 * s * q), tag=f"hourly level {x:.0f}"))
    return out


# Point & Figure, 1% boxes, 3-box reversal, closes of 1-minute candles
def _pf_run(u, st):
    """feeds prices (in boxes) to the chart. st: [column 1 X / -1 O, its top, its bottom, tops of the X columns before, bottoms of the O columns before, cloud side]"""
    side = np.zeros(len(u), int)
    for n, x in enumerate(u):
        d, top, bot, X, O, g = st
        if x != x: side[n] = g; continue
        f, c = int(np.floor(x)), int(np.ceil(x))
        if d == 0: d, top, bot = 1, f, f
        elif d > 0:
            if f > top: top = f
            elif c <= top - 3: X.append(top); d, bot, top = -1, c, top - 1
        else:
            if c < bot: bot = c
            elif f >= bot + 3: O.append(bot); d, top, bot = 1, f, bot + 1
        if d > 0 and X and top > X[-1]: g = 1
        elif d < 0 and O and bot < O[-1]: g = -1
        st[0], st[1], st[2], st[5] = d, top, bot, g; side[n] = g
    return side


def _pf(D):
    """-> (cloud side [375], [375] the price of the cloud's far end: the bottom of the O column before for a green cloud, the top of the X column before for a red one)"""
    if "pf" in D._oc: return D._oc["pf"]
    w = np.log(1.01); k = ("pf", D.ix)
    if k not in _C:
        u = np.log(D.IX.X[:D.ix, :, 3].ravel()) / w; u = u[np.isfinite(u)]; f = np.floor(u); u = u[np.concatenate([[True], f[1:] != f[:-1]])] if len(u) else u
        st = [0, 0, 0, [], [], 0]; _pf_run(u, st); _C[k] = st
    s0 = _C[k]; st = [s0[0], s0[1], s0[2], list(s0[3]), list(s0[4]), s0[5]]; u = np.log(D.Cf) / w; g, far = np.zeros(375, int), np.full(375, np.nan); f = np.floor(u); q = 0
    while q < 375:                                                            # minutes in the same box change nothing
        r = q + 1
        while r < 375 and (f[r] == f[q] or u[r] != u[r]): r += 1
        g[q:r] = _pf_run(u[q:q + 1], st)[0]; z = st[4][-1:] if g[q] > 0 else st[3][-1:]; far[q:r] = np.exp(z[0] * w) if z else np.nan; q = r
    D._oc["pf"] = (g, far); return g, far


def _cloud(D, Q, pos, m):
    g, far = _pf(D); x = pos.x
    if g[m] == -pos.s: return "cloud turned"
    if m in (T("09:30") - 1, T("12:30") - 1) or "stop" not in x: x["stop"] = float(far[m]) if far[m] == far[m] else None
    return "cloud's far end passed" if x["stop"] and pos.s * (D.Cf[m] - x["stop"]) < 0 else None


@strat("V320-1", "Point & Figure cloud, position for days (Shubhangi, Definedge; futures as options)", "buy",
       P=dict(expiry="next", maxn=1), manage=_cloud,
       notes="A Point & Figure chart of NIFTY's 1-minute closes, 1% a box and three boxes for a reversal. While its cloud is green a call is held, while it is red a put: bought when the cloud turns and renewed at the open of each new weekly "
             "cycle. The stop is the far end of the cloud, read again at 9:30 and 12:30. The option is sold when that is passed or the cloud turns; there is no target.",
       filled="The MUST cloud is a private indicator. In its place the cloud turns green when a column of X rises above the one before and red when a column of O falls below the one before; its far end is the last column's low (or high). The future is replaced by "
              "next week's at-the-money option, changed once a week as the trader changes contracts. The look at support before a reversal is the trader's eye and is left out: the paper trade follows the cloud.")
def _(D, Q):
    g, far = _pf(D); out = []; days = max(D.dte, 1)
    if P.new_week(D) and g[0] and g[0] * (D.Cf[0] - far[0]) > 0: out.append(I(D, int(g[0]), 0, carry=days, tag="cloud, new week"))
    p = D.ix and _C.get(("pf", D.ix), [0] * 6)[5]
    for m in np.flatnonzero(g != np.concatenate([[p], g[:-1]])):
        if g[m] and m < 372: out.append(I(D, int(g[m]), int(m), carry=days, tag="cloud turned"))
    return sorted(out, key=lambda x: x["m"])


@strat("V322", "Sector strength against NIFTY, breakout above VWAP (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", heavy=("bank", "oil", "it", "auto")),
       notes="The sectors are ranked by their gain of the day against NIFTY. Calls only when NIFTY is up on the day and above its average price of the day, more shares rise than fall, and one of the four heavy sectors (banks, oil, IT, autos) is among the top three and "
             "beats NIFTY. Then a 5-minute close above the day's high so far buys the at-the-money call. Everything mirrored, with a heavy sector in the bottom two, buys the put on a new low. The stop is behind that candle, the target twice the risk.",
       filled="The trader buys options on shares of the leading sector; only NIFTY's are recorded, so NIFTY is traded and only when a sector that moves it leads. The ranking uses today only, not week and month. RSI, PCR and open interest are named "
              "without a number and are left out. Trigger, stop, target, strike and times are ours; NIFTY's own average stands in for VWAP.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []; a = H.off
    for i in H.today("09:45", "14:45"):
        s = 1 if H.c[i] > np.nanmax(H.h[a:i]) else -1 if H.c[i] < np.nanmin(H.l[a:i]) else 0; m = int(H.m[i]); c = H.c[i]
        if not s or s * (c - D.PC) <= 0 or s * (c - vw[m]) <= 0: continue
        up, dn = D.breadth(m); L = [x for x in D.sectors(m).items() if x[0] != "other"]; n = 100 * (c / D.PC - 1)
        if s * (up - dn) > 0 and any(k in Q["heavy"] and s * (v - n) > 0 for k, v in (L[:3] if s > 0 else L[-2:])):
            out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2, tag="strong sector" if s > 0 else "weak sector"))
    return out


def _weekly_state(D):
    """True while the weekly chart is long: since a week closed above the highest weekly close of the 26 before, until one closes under its average of 10 weeks"""
    k = ("wk", D.ix)
    if k not in _C:
        c = E.daily_all()[:D.ix, 3]; y = [date.fromisoformat(d).isocalendar()[:2] for d in D.IX.dates[:D.ix + 1]]; w = np.array([c[i] for i in range(D.ix) if y[i] != y[i + 1]]); on = False
        for i in range(26, len(w)): on = True if w[i] > w[i - 26:i].max() else False if w[i] < w[i - 9:i + 1].mean() else on
        _C[k] = on
    return _C[k]


def _week_over(D, Q, pos, m): return "new week" if pos.days and m == 0 and _new_cal_week(D) else None


@strat("V334", "Weekly close above the 26-week high (marketfeed; share rule on NIFTY)", "buy",
       P=dict(expiry="next", side="call", maxn=1), manage=_week_over,
       notes="Weekly NIFTY: when a week closes above the highest weekly close of the 26 weeks before, next week's at-the-money call is bought at the open of the following week. There is no target. The position is renewed at the open of every week "
             "until a week closes under its average of the last ten weekly closes. In a falling or sideways market it can stand aside for months.",
       filled="Taught on NIFTY 500 shares, ranked by RSI and held for weeks; NIFTY alone is played here, so ranking, the limit of ten shares and the 1% risk fall away. The averages and the exit indicator were not spoken: the "
              "ten-week average is ours. No stop is stated and none is added. An option cannot be held for months, so it is changed once a week.")
def _(D, Q):
    return [I(D, 1, 0, carry="expiry", tag="26-week high")] if _new_cal_week(D) and _weekly_state(D) else []


# ------------------------------------------------------------------------------------------------------ part 3
def _big_rsi(D):
    """(daily RSI, weekly RSI, daily Supertrend's side) at yesterday's close"""
    k = ("rsi", D.ix)
    if k not in _C:
        d = E.daily_all()[max(D.ix - 400, 0):D.ix]; y = [date.fromisoformat(x).isocalendar()[:2] for x in D.IX.dates[max(D.ix - 400, 0):D.ix]]; w = np.array([d[i, 3] for i in range(len(y)) if i == len(y) - 1 or y[i] != y[i + 1]])
        _C[k] = float(E.rsi(d[:, 3], 14)[-1]), float(E.rsi(w, 14)[-1]) if len(w) > 15 else NAN, float(E.supertrend(d[:, 1], d[:, 2], d[:, 3], 10, 3.0)[1][-1])
    return _C[k]


@strat("V393", "RSI 80/20 zone with a crossover of its average (Konark, Market Pulse)", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", lo=25.0, hi=80.0, back=15),
       notes="1-minute NIFTY. RSI 14 has been in the oversold zone (25 or lower) within the last 15 minutes; when it then crosses above its own 14 average on a candle that engulfs the one before, the at-the-money call is bought. From above 80, with the "
             "cross down on an engulfing candle, the put. The bigger picture comes first: with daily or weekly RSI at 80 or more only puts, at 20 or less only calls, and no puts while daily RSI is 60 to 70 in a rising Supertrend. The stop is under the signal "
             "candle and trails after a gain of one risk; the option is sold at the next resistance (support) or when RSI reaches the opposite zone.",
       filled="The zone is called 20 but the trader's own purchase was at 24, so 25 counts. The bigger charts are the daily and the weekly one (the 4-hour chart is left out). The stop's distance (10 to 40 points), the trailing, 15 minutes, strike and three "
              "trades a day are ours. The sell side on shares in parts of 25% is not played.")
def _(D, Q):
    H = P.hist(D, 1, 2); r = H.ind("rsi", 14); a = E.sma(r, 14); dr, wr, st = _big_rsi(D); t = r[H.off:]; out = []
    over, under = max(dr, wr if wr == wr else dr) >= 80, min(dr, wr if wr == wr else dr) <= 20; wait = 60 <= dr <= 70 and st > 0
    with np.errstate(invalid="ignore"): ex = {1: sig_from(D, 1, t >= Q["hi"]), -1: sig_from(D, 1, t <= Q["lo"])}
    for i in H.today("09:30", "14:45"):
        s = P.engulf(H, i)
        if not s or P.cross(r, a, i) != s or (over if s > 0 else under or wait): continue
        w = r[max(i - Q["back"], 0):i + 1]
        if not (np.nanmin(w) <= Q["lo"] if s > 0 else np.nanmax(w) >= Q["hi"]): continue
        m = int(H.m[i]); x = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); q = abs(D.Cf[m] - x); g = P.around(P.sr(D, m), D.Cf[m], q)[0 if s > 0 else 1]
        out.append(I(D, s, m, x, tgt=g, itrail=(q, q), sig=ex[s], tag="RSI back from its zone"))
    return out


@strat("V397-2", "Pullback to Fibonacci 0.5, RSI 20-point move, round level (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="11:30", t1="14:45", run=20.0, near=12.0, least=60.0),
       notes="After 11:30 on 3-minute NIFTY. The market has trended down all morning; now it climbs back to the middle (Fibonacci 0.5) of that fall, close to a round 50 level, and RSI has risen about 20 points from its low. "
             "On that candle the at-the-money put is bought. The stop is 10 points and the target 25 points on the option's own price. The mirror after a rising morning buys the call. One trade a day.",
       filled="The swing was picked by eye: here the day's largest move, from its high to its low (at least 60 points). RSI is 14 on 3-minute candles. The Fibonacci level and the round level must lie within 12 points. Only the put "
              "was shown; the call is the mirror. The trader's level on the option's price comes from an own indicator and is left out. Three lots were used for this setup; here it is one.")
def _(D, Q):
    H = P.hist(D, 3); r = H.ind("rsi", 14); a = H.off; out = []
    for i in H.today("11:30", "14:45"):
        for s in (1, -1):
            x, y = (H.h, H.l) if s > 0 else (-H.l, -H.h); t = a + int(np.nanargmax(x[a:i + 1])); b = float(np.nanmin(y[a:t + 1])); top = float(x[t])
            if i - t < 2 or top - b < Q["least"] or not np.nanmax(s * r[max(t - 1, a):i]) - s * r[i] >= Q["run"]: continue
            f = (top + b) / 2; lv = round(f / 50) * 50.0
            if abs(f - lv) <= Q["near"] and y[i] <= max(f, lv) and s * H.c[i] >= min(f, lv) - Q["near"]: out.append(I(D, s, int(H.m[i]), pstop_pts=10.0, ptgt_pts=25.0, tag=f"half of the move, level {abs(lv):.0f}"))
    return out


def _plain(D, Q, pos, m): return None                     # (the position has no adjustments; its legs differ from trade to trade)


@strat("V409-2", "High-VIX checklist: at VWAP, spreads above VIX 20 (Nitin Murarka)", "hedged",
       P=dict(days="no_exp", maxn=2, t0="09:45", t1="14:45", vix_min=15.0, tol=.0005, goal=20.0), manage=_plain,
       notes="Only while India VIX is above 15. The direction must be clear: put-call ratio above 1, more shares up than down and the banks up (all three the other way for puts). Then a 5-minute candle that comes back to NIFTY's "
             "average price of the day and closes away from it in that direction is the entry. Up to VIX 20 the at-the-money option is bought; above 20, or when the option is far dearer than VIX, a spread: the option one or two hundred points further out is "
             "sold with it. Sold at a gain of 20 points, or when the bought option falls to its low of the day (at most 20 points). Never overnight, not on the expiry day.",
       filled="The checklist has no numbers and no trigger candle: PCR 1, the breadth of NIFTY's 50 shares, the bank shares and the 5-minute bounce are ours. NIFTY's own average stands in for VWAP. 20 points is the middle of the stated 15 to 25. 'Far dearer' is an "
              "implied volatility 1.4 times VIX, about the trader's example (25 against 17). The sold strike is 100 points away, 200 when VIX is above 25.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); L = np.full(len(H.c), np.nan); L[H.off:] = vw[H.m[H.off:]]; out = []
    for i in H.today("09:45", "14:45"):
        s = P.color(H, i); m = int(H.m[i])
        if not s or not P.pullback(H, i, L, s, Q["tol"]): continue
        up, dn = D.breadth(m); b = D.sectors(m).get("bank", 0.0)
        if not (s * (up - dn) > 0 and s * b > 0 and s * (P.pcr(D, m) - 1) > 0): continue
        K = D.atm(m); o = D.opt(s, K, 0); p = P.prem(D, s, K, m)
        if o is None or p != p: continue
        v = float(D.vix[m]); iv = 100 * implied_vol(p, D.Cf[m], K, years_left(D, m), s); low = min(max(float(np.nanmin(o["l"][:m + 1])), p - 20), p - 3); legs = [(s, K, 1)]
        if v > 20 or iv > 1.4 * v:
            k = P.strike(D, s, m, 0, px=K + s * (200 if v > 25 else 100))
            if k is None or s * (k - K) <= 0: continue
            legs.append((s, k, -1))
        out.append(legs_intent(m, legs, dir=s, lstops=[max(low, .05), None], all_out=True, ctgt_pts=Q["goal"], tag=f"VWAP, VIX {v:.0f}" + (", spread" if len(legs) > 1 else "")))
    return out


@strat("V434-2", "India VIX sets strike, stop and side (SKT Podcast Hits)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45"),
       notes="India VIX under 15 is a calm, rising market: a 5-minute candle that turns up from a support buys the at-the-money call, which is sold at the next resistance. From 15 on breakouts are traded instead: a 5-minute close through a support or "
             "resistance buys the option 100 points out of the money in that direction, with a wider stop the higher VIX is and a target of twice the risk. Two trades a day, above VIX 25 only one.",
       filled="The video gives the strike, the bias and what works at which VIX, but no entry, stop or target: these are ours. Levels are yesterday's high, low and close, 15-minute turning points and round hundreds. The stop is 10 to 40 points behind the "
              "level, multiplied by VIX / 15 when VIX is higher. The smaller size at a high VIX cannot be shown with one lot.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); v = float(D.vix[m]); c = float(D.Cf[m])
        if v != v or (v > 25 and out): continue
        L = P.sr(D, m)
        if v < 15:
            lv = [x for x in L if P.rejection(H, i, x, 1)]
            if not lv: continue
            t = P.stop_by(D, 1, m, min(lv)); g = P.around(L, c, c - t)[0]; out.append(I(D, 1, m, t, tgt=g, K=D.atm(m), e=0, tag=f"support {min(lv):.0f}, VIX {v:.0f}")); continue
        for s in (1, -1):
            lv = [x for x in L if s * (H.c[i] - x) > 0 >= s * (H.c[i - 1] - x)]
            if not lv or P.color(H, i) != s: continue
            x = max(lv) if s > 0 else min(lv); t = c - abs(c - P.stop_by(D, s, m, x)) * s * v / 15; out.append(I(D, s, m, t, rr=2, K=D.atm(m) + 100 * s, e=0, tag=f"level {x:.0f} broken, VIX {v:.0f}"))
    return out


@strat("V459-1", "India VIX picks buying, spreads or selling (Ganesh Sharma)", "hedged",
       P=dict(maxn=2, t0="09:20", t1="14:45", wide=100), manage=_plain,
       notes="The signal is a breakout: a 5-minute candle closes through a support or resistance. India VIX decides how it is traded. Under 15 the at-the-money option is bought. From 15 to 20 a vertical spread is bought (the option 100 points further "
             "out is sold); if VIX has climbed for three days in a row the option alone is bought, as a big move is expected. Above 20, or when VIX has jumped 20% since yesterday, options are sold: the at-the-money option of the other side, with one 100 "
             "points further out bought as a hedge. The stop is behind the broken level, the target twice the risk in NIFTY.",
       filled="The video gives only the three VIX zones. The breakout levels (yesterday's high, low and close, 15-minute turning points, round hundreds), the stop of 10 to 40 points, the target, the 100-point spreads and two trades a day are ours. "
              "VIX between 14 and 15, which is not named, counts as low; 20 is the start of high. The sold option is hedged so that its loss is limited.")
def _(D, Q):
    H = P.hist(D, 5); out = []; y = D.vx.daily_series(4)[:, 3] if D.vx is not None else np.array([]); climb = len(y) == 4 and bool((np.diff(y) > 0).all())
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); v = float(D.vix[m]); s = P.color(H, i)
        if v != v or not s: continue
        lv = [x for x in P.sr(D, m) if s * (H.c[i] - x) > 0 >= s * (H.c[i - 1] - x)]
        if not lv: continue
        x = max(lv) if s > 0 else min(lv); K = D.atm(m); jump = len(y) and v >= 1.2 * y[-1]
        if v > 20 or jump: legs, how = [(-s, K, -1), (-s, K - s * Q["wide"], 1)], "options sold"
        elif v < 15 or climb: legs, how = [(s, K, 1)], "option bought"
        else: legs, how = [(s, K, 1), (s, K + s * Q["wide"], -1)], "spread bought"
        if not all(D.quoted(g[0], g[1], m) for g in legs): continue
        t = P.stop_by(D, s, m, x); c = float(D.Cf[m]); out.append(legs_intent(m, legs, dir=s, ref=c, istop=t, itgt=c + 2 * (c - t), tag=f"VIX {v:.0f}: {how}"))
    return out


@strat("V471", "12:45 candle break with Renko and 5-minute entry (Trade With Dr Devendra)", "buy",
       P=dict(maxn=1, t0="13:15", t1="14:45", goal=157.0, brick=10),
       notes="The 30-minute NIFTY candle of 12:45 is marked. If it is red and the Renko chart was already pointing up before 12:45, the first 5-minute close above its high buys the at-the-money call. If it is green and Renko was pointing down, the "
             "first 5-minute close below its low (so also below its middle) buys the put. The close must also be on the right side of the 5-minute 20 EMA. The stop is the low (high) of the 5-minute candle before; the target is large, 157 NIFTY points, else out at 3:15 pm.",
       filled="The Smart Renko Engine is a paid tool: plain Renko bricks of 10 points stand in. The target was only 'large'; 157 points is the move shown on NIFTY. The length of the average, the strike (the trader says even out-of-the-money ones) and the "
              "last entry at 2:45 pm are ours. The trader says the candle completes at 1:55; on the exchange's clock it ends at 1:15.")
def _(D, Q):
    A = P.hist(D, 30); j = A.off + T("12:45") // 30; s = -P.color(A, j)
    if not np.isfinite(A.c[j]) or not s or P.renko(D, Q["brick"])[0][T("12:45") - 1] != s: return []
    lv = float(A.h[j] if s > 0 else A.l[j]); H = P.hist(D, 5); e = H.ind("ema", 20); i = P.break_at(H, lv, s, H.today("13:16", "14:45"))
    if i is None or s * (H.c[i] - e[i]) <= 0: return []
    m = int(H.m[i]); return [I(D, s, m, _past(D, s, m, H.l[i - 1] if s > 0 else H.h[i - 1]), pts=Q["goal"], tag="12:45 candle broken")]


def _two_averages(D, tf, wait, turn):
    """a close beyond the 9 and 21 EMA with a MACD cross in the right zone, then the break of that candle -> [(s, minute, broken level, far average, 1 x risk)]"""
    H = P.hist(D, tf); a, b = H.ind("ema", 9), H.ind("ema", 21); mc, sg, _ = H.ind("macd", 12, 26, 9); out = []
    for i in H.today("09:20", "14:44"):
        for s in (1, -1):
            hi, lo = max(a[i], b[i]), min(a[i], b[i]); near, far = (hi, lo) if s > 0 else (lo, hi)
            if not (s * (H.c[i] - near) > 0 and P.color(H, i) == s) or s * (mc[i] - sg[i]) <= 0: continue
            x = next((q for q in range(i, i - turn, -1) if P.cross(mc, sg, q) == s), None)
            if x is None or s * mc[x] <= 0 or (s * (H.c[i - 1] - (max if s > 0 else min)(a[i - 1], b[i - 1])) > 0 and x != i): continue
            lv = float(H.h[i] if s > 0 else H.l[i]); m = _trade_through(D, s, lv, int(H.m[i]), min(int(H.m[i]) + wait * tf, T("14:45")))
            if m is not None: out.append((s, m, lv, _past(D, s, m, far)))
    t = lambda z: z[H.off:]
    with np.errstate(invalid="ignore"): return out, {s: (s * (t(mc) - t(sg)) < 0, s * (t(H.c) - (np.minimum if s > 0 else np.maximum)(t(a), t(b))) < 0) for s in (1, -1)}


@strat("V499", "Two averages plus MACD, signal-candle break, 15 minutes (Rajesh Jain, Upsurge Club)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="15-minute NIFTY. A green candle closes above both moving averages while MACD has just crossed up above its zero line; when that candle's high is broken, the at-the-money call is bought. The mirror below both averages, with MACD crossing down "
             "under zero, buys the put when the low breaks. The stop is the far average. Half is sold at 1:1 and half at 1:3, or all when the opposite signal comes: a close beyond both averages with MACD against the trade.",
       filled="The averages and the MACD settings are not stated: 9 and 21 EMA and MACD 12, 26, 9. The 'divergence' zone was shown, not explained: read as above zero for a buy and below zero for a sell. The cross may be up to three candles old and the "
              "break must come within three candles. A signal candle must close in the trade's direction, which also removes the gap-down candle the trader skips. V522 is the same method on 1 minute.")
def _(D, Q):
    L, x = _two_averages(D, 15, 3, 3); out = []
    for s, m, lv, st in L: q = abs(lv - st); out.append(I(D, s, m, st, ref=lv, tgt=max(s * lv + q, s * D.Cf[m] + 1) * s, itgt2=lv + 3 * s * q, sig=sig_from(D, 15, x[s][0] & x[s][1]), tag="averages and MACD agree"))
    return sorted(out, key=lambda z: z["m"])


@strat("V522", "Two averages plus MACD, signal-candle break, 1 minute (Rajesh Jain, Strategy in minutes)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", gap=.5),
       notes="1-minute NIFTY. A candle closes above both moving averages and MACD has just crossed up above its zero line: the at-the-money call is bought when that candle's high breaks; the mirror buys the put. Candles that open with a gap and run "
             "away are skipped. The stop is the far average. Half is sold at 1:1 and half at 1:3; all is sold as soon as MACD or the averages turn against the trade.",
       filled="The same method as V499, which plays the 15-minute chart; both charts were shown. Not stated and ours: 9 and 21 EMA, MACD 12, 26, 9, the zero line as the 'divergence zone', a cross at most three candles old, a break within three candles. The gap rule is "
              "read as: no signal in the first five minutes, and none on a candle that opens more than half an average candle away from the last close.")
def _(D, Q):
    L, x = _two_averages(D, 1, 3, 3); out = []; H = P.hist(D, 1)
    for s, m, lv, st in L:
        i = next(i for i in range(H.off + m - 1, H.off + m - 4, -1) if (H.h[i] if s > 0 else H.l[i]) == lv)
        if s * (H.o[i] - H.c[i - 1]) > Q["gap"] * H.atr(i - 1): continue
        q = abs(lv - st); out.append(I(D, s, m, st, ref=lv, tgt=max(s * lv + q, s * D.Cf[m] + 1) * s, itgt2=lv + 3 * s * max(q, 2), sig=sig_from(D, 1, x[s][0] | x[s][1]), tag="averages and MACD agree"))
    return sorted(out, key=lambda z: z["m"])


@strat("V510-2", "Bollinger squeeze that opens, with the data (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", tight=.75, grow=1.1),
       notes="10-minute NIFTY with Bollinger Bands (15, 2). After a sideways spell in which the bands were narrow, they widen by at least 10% on one candle. If that candle closes in the upper half above the day's average price and the 12 SMA, and "
             "more puts than calls were opened today, the at-the-money call is bought; everything mirrored buys the put. The profit is taken quickly: at once the risk, or as soon as the bands stop widening. The stop is behind the candle, 10 to 40 points away.",
       filled="How narrow and how wide is not stated: narrow is under 75% of the average width of the last 50 candles. The 'data' (PCR, sentiment) is the change of open puts and calls since the open, three strikes each side. NIFTY's own average "
              "stands in for VWAP. Stop, target, strike and hours are ours. The larger quantity the trader suggests is not used.")
def _(D, Q):
    H = P.hist(D, 10); lo, mid, up = H.ind("bb", 15, 2.0); w = up - lo; sm = H.ind("sma", 12); vw = vwap_arr(D); out = []; t = w[H.off:]; ex = np.zeros(len(t), bool)
    with np.errstate(invalid="ignore"): ex[1:] = t[1:] < t[:-1]
    for i in H.today("10:15", "14:45"):
        if not (w[i - 1] <= Q["tight"] * np.nanmean(w[max(i - 51, 0):i - 1]) and w[i] >= Q["grow"] * w[i - 1]): continue
        m = int(H.m[i]); s = 1 if H.c[i] > mid[i] else -1; dc, dp = P.oi_flow(D, m)
        if s * (H.c[i] - vw[m]) > 0 and s * (H.c[i] - sm[i]) > 0 and s * (dp - dc) > 0: out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=1, sig=sig_from(D, 10, ex), tag="bands open"))
    return out


@strat("V516", "9:15 opening put scalp (Fin Tricks)", "buy",
       P=dict(side="put", maxn=1, hold=1, goal=25.0),
       notes="Every morning the at-the-money put is bought with the first quote after the first minute, at 9:16, hoping for a quick drop of about 25 NIFTY points. It is sold one minute later, or at the 25 points. If NIFTY stands above its opening "
             "price after that first minute, the trade is already wrong and is not made; if it goes back above it later, the put is sold at once. One trade a day.",
       filled="The trader buys at 9:15 sharp and is out within 10 to 15 seconds. The quotes here come once a minute, so the whole trade is a minute late and a minute long: this account cannot really show the taught scalp. The strike is not stated (at "
              "the money) and the stop is read on NIFTY. A falling market or an opening at a resistance is only 'best', so no day is skipped.")
def _(D, Q):
    c = float(D.Cf[0]); return [I(D, -1, 0, max(D.open, c + 2), pts=Q["goal"], tag="opening drop")] if c < D.open else []


def _roc(D, k):
    """the change in % over the 18 months that ended k months ago"""
    a, b = P.month_ohlc(D, k)[3], P.month_ohlc(D, k + 18)[3]; return 100 * (a / b - 1)


@strat("V518-2", "Monthly ROC cycle gauge: buy near zero (Financially Free; investment rule on NIFTY)", "buy",
       P=dict(expiry="next", side="call", maxn=1, near=5.0),
       notes="Once a month the change of NIFTY over the last 18 months (ROC 18) is read. While it is near zero (between -5% and +5%), or has just climbed back above zero, the trader is aggressive: next week's at-the-money call is bought on the first morning of "
             "each weekly cycle at 9:30 and exchanged for a new one a week later. When ROC nears 45, or lies anywhere else, nothing is bought. There can be many months without a trade.",
       filled="The rule moves money between shares and gold or bonds over years; here the 'aggressive' phase is a bought NIFTY call, renewed every week. What 'near zero' means is ours. Selling near 45 is only a reduction of shares, so no put is bought. The "
              "trader's 10% stop belongs to single shares and is left out. The version on the Smallcap 100 (length 20) has no data.")
def _(D, Q):
    if not P.new_week(D): return []
    r, r0 = _roc(D, 1), _roc(D, 2); return [I(D, 1, T("09:30") - 1, carry=max(D.dte, 1), x_next="15:15", tag=f"ROC {r:.0f}%")] if abs(r) <= Q["near"] or r > 0 >= r0 else []


@strat("V527", "Pivot R1/S1 breakout with Supertrend, out at 3 pm (Theta Gainers)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tx="15:00"),
       notes="Only two lines count: R1 and S1 of the classic daily pivots. When a 5-minute candle closes above R1 with Supertrend (7, 3) green, the at-the-money call is bought; below S1 with Supertrend red, the put. Between the lines there is no trade. The "
             "trailing stop is Supertrend: the option is sold when it changes colour, else at 3:00 pm.",
       filled="The captions do not say what Supertrend does: here it confirms the entry and is the trailing stop. The chart (5 minutes), the strike and two trades a day are ours. Whether the trader buys or sells options is not said: they are bought.")
def _(D, Q):
    H = P.hist(D, 5); d = H.ind("st", 7, 3.0)[1]; V = pivots(D); t = d[H.off:]; out = []; was = 0
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, t == -s) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        now = 1 if H.c[i] > V["R1"] and d[i] > 0 else -1 if H.c[i] < V["S1"] and d[i] < 0 else 0
        if now and now != was: out.append(I(D, now, int(H.m[i]), sig=ex[now], tag="above R1" if now > 0 else "below S1"))
        was = now
    return out


def _brahm(D, Q, pos, m):
    H = P.hist(D, 60); i = P.at(H, m); x, L = pos.x, pos.legs
    if H.ind("st", 20, 10.0)[1][i] < 0: return "hourly close below Supertrend"
    p, c = pos.price(0, m), L[0]
    if not x.get("add") and p <= .5 * c["in"]: x["add"] = 1; return [("open", 1, c["K"], 1, c["e"], 1)]
    if not x.get("cut") and p >= 1.7 * c["in"]:
        x["cut"] = 1; K = P.strike(D, 1, m, 0, c["e"])
        if K is not None: return [("open", 1, K, -1, c["e"], 1)]
    return None


@strat("V547", "Nifty Brahmastra: Supertrend, Bollinger, RSI 65, synthetic future (Options for U)", "hedged",
       P=dict(expiry="next", maxn=1), manage=_brahm,
       notes="Hourly NIFTY. When a candle closes above the upper Bollinger Band (20, 2) with Supertrend (20, 10) green and RSI above 65, next week's at-the-money call is bought and the put of the same strike sold: together they move like a future. One more call "
             "is bought if the call loses half its price; one at-the-money call is sold if it gains 70%. No stop and no target: all is closed when an hourly candle closes below Supertrend, or at 3:25 pm on the expiry day.",
       filled="Taught with the current month's options on the futures chart; only weekly ones are recorded, so next week's and NIFTY's own chart are used. Several variants were shown (RSI 67, strikes deep in the money, two calls sold): the first form with its two "
              "adjustments is played, each once. The conditions for the short side are never given, so only the long side is traded. It needs a strong rise and stands aside otherwise.")
def _(D, Q):
    H = P.hist(D, 60); d = H.ind("st", 20, 10.0)[1]; up = H.ind("bb", 20, 2.0)[2]; r = H.ind("rsi", 14); ok = lambda i: d[i] > 0 and H.c[i] > up[i] and r[i] > 65; out = []
    for i in H.today("09:15", "15:14"):
        if not ok(i) or ok(i - 1): continue
        m = int(H.m[i]); K = D.atm(m)
        if D.quoted(1, K, m, 1) and D.quoted(-1, K, m, 1): out.append(legs_intent(m, [(1, K, 1), (-1, K, -1)], dir=1, carry="expiry", x_next="15:25", tag="synthetic future"))
    return out


@strat("V562-4", "Overnight call after a close above the level (Trading Cafe India)", "buy",
       P=dict(expiry="next_exp", days="no_before_exp", side="call", maxn=1, edge=.25),
       notes="At 3:15 pm: if NIFTY has risen through a resistance today, stands above it and is still near the day's high, the at-the-money call is bought and kept overnight. Never on the day before an expiry, as the trader does not carry a trade into it. "
             "It is sold the next morning at 9:30.",
       filled="Taught on one day's level (a close above 23,350). It became the general rule: the level is the nearest of yesterday's high, low and close, 15-minute turning points and round hundreds that lies between the day's opening price and the close; 'near the "
              "high' is the upper quarter of the day's range. The exit at 9:30 and the strike are ours. No stop is given and none is used: the premium is the limit. Only the call is taught.")
def _(D, Q):
    m = BTST
    if D.upto < m: return []
    c = float(D.Cf[m]); h, l = P.so_far(D, m); L = [x for x in P.sr(D, m, own=False) if D.open < x < c]
    return [I(D, 1, m, carry=1, x_next="09:30", tag=f"closed above {max(L):.0f}")] if L and h - c <= Q["edge"] * (h - l) else []


def _ichi(D):
    """hourly Ichimoku -> (candles, side of the last close out of the cloud at each candle, MACD 48/104/36 side)"""
    H = P.hist(D, 60, 40)
    if "ichi" not in H._c:
        ok = np.isfinite(H.c); h, l, c = H.h, H.l, H.c; f = lambda n: (E.rollmax(h, n) + E.rollmin(l, n)) / 2; a, b = (f(9) + f(26)) / 2, f(52); k = 25; A, B = np.full(len(c), np.nan), np.full(len(c), np.nan)
        A[k:], B[k:] = a[:-k], b[:-k]; hi, lo = np.fmax(A, B), np.fmin(A, B); g = np.zeros(len(c), int); s = 0
        for i in range(len(c)):
            if ok[i] and np.isfinite(A[i] + B[i]): s = 1 if c[i] > hi[i] else -1 if c[i] < lo[i] else s
            g[i] = s
        H._c["ichi"] = (g, H.ind("macd", 48, 104, 36)[2])
    return (H,) + H._c["ichi"]


def _ichi_flip(D, Q, pos, m):
    H, g, _ = _ichi(D); return "Ichimoku turned" if g[P.at(H, m)] == -pos.s else None


@strat("V564", "Ichimoku cloud with a slowed MACD, position for days (Dhan)", "buy",
       P=dict(expiry="next", maxn=1), manage=_ichi_flip,
       notes="Hourly NIFTY with the Ichimoku cloud and a MACD of 48 and 104. When a candle closes out of the cloud on the upper side while MACD is already on buy, next week's at-the-money call is bought; out of the lower side with MACD on sell, the put. "
             "It is held until the price closes out of the other side of the cloud; the last swing low (high) is the final stop. While the signal lasts the option is exchanged for a new one on the first morning of each weekly cycle.",
       filled="The time frame is unclear in the captions: hourly, as the trades last days to weeks. The cloud's settings are the usual 9, 26, 52; MACD's signal is 36 (four times 9). What counts as the buy signal was not spoken: a close out of the cloud. The "
              "trader speaks of index points: a bought option stands in and is renewed weekly. No target is taught.")
def _(D, Q):
    H, g, h = _ichi(D); out = []; days = max(D.dte, 1)
    def go(i, m, tag):
        s = int(g[i]); w = P.last_swings(H, i, -s, 1)
        if s * h[i] > 0:
            w = w[0][1] if w and s * (D.Cf[m] - w[0][1]) > 10 else (H.l[i - 9:i + 1].min() if s > 0 else H.h[i - 9:i + 1].max())
            out.append(I(D, s, m, _past(D, s, m, w, 20), carry=days, tag=tag))
    if P.new_week(D) and g[H.off - 1]: go(H.off - 1, T("09:20") - 1, "signal still stands, new week")
    for i in H.today("09:15", "15:14"):
        if g[i] and g[i] != g[i - 1]: go(i, int(H.m[i]), "out of the cloud")
    return sorted(out, key=lambda x: x["m"])


def _bands(D, m):
    """the side of the 1.5 / 2.5 deviation rule at 3:15 pm (0: no reading yet)"""
    if "sdr" not in D._oc:
        c = E.daily_all()[max(D.ix - 750, 0):D.ix, 3]; c = np.append(c[np.isfinite(c)], D.Cf[m]); s = 0
        if len(c) > 60:
            z = (c - E.sma(c, 8)) / np.std(np.diff(c[:-1]))
            for a, b in zip(z[-121:-1], z[-120:]):
                if a == a: s = -1 if a >= 1.5 > b or a > 2.5 >= b else 1 if a <= -1.5 < b or a < -2.5 <= b else -1 if a >= 0 > b else 1 if a <= 0 < b else s
        D._oc["sdr"] = s
    return D._oc["sdr"]


def _sd_flip(D, Q, pos, m): return "opposite signal" if m == BTST and _bands(D, m) == -pos.s else None


@strat("V578", "Deviation bands around the 8-day average, always in the market (IBBM Academy; futures as options)", "buy",
       P=dict(expiry="next", maxn=1), manage=_sd_flip,
       notes="Looked at once a day at 3:15 pm. The mean is NIFTY's 8-day average; the bands lie 1.5 and 2.5 times the usual daily move above and below it. Falling back under the upper 1.5 or 2.5 band is a sell (next week's at-the-money put), climbing back above a lower band "
             "a buy (the call). Between the bands the mean decides: a close above it is a buy, a close below it a sell. The position is held until the opposite signal and renewed on its expiry day.",
       filled="The trader holds the future; an at-the-money option of next week stands in. The daily move is the deviation of NIFTY's daily point changes over the recorded history (up to three years), as the trader worked it out. The mean is called a target, but the trade is "
              "kept when the price runs through it, so only the opposite signal closes it. No stop is stated and none is added. The entry is at 3:15 pm, not at the next open.")
def _(D, Q):
    m = BTST
    if D.upto < m: return []
    s = _bands(D, m); return [I(D, s, m, carry="expiry", tag="deviation bands")] if s else []
