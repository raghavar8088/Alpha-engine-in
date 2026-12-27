"""R1-144 R1-152-1 R1-152-2: the option that breaks through a premium of 180 after 9:30, and two entries with the 9 and 15 EMA on NIFTY."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, sig_from, buy_stop_intent, fresh


# ------------------------------------------------------------------------------------------------------ R1-144
@strat("R1-144", "Break of a Rs 180 premium after 9:30, stop 155, target 240", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tx="10:15", pick="09:25", start="09:30", last="10:15", prem=180.0, sl=25.0, tp=60.0, under=False),
       notes="At 9:25 the NIFTY call and the NIFTY put priced nearest to Rs 180 are picked (this week's expiry); only these two are traded that day. From 9:30 a buy order waits at "
             "180 on each: the one that rises to 180 first is bought and the other order is cancelled. The stop is at a premium of 155, the target at 240. If neither gets there by "
             "10:15 there is no trade, and an open trade is sold at 10:15. One trade a day, no second one after a loss.",
       filled="The target is said as 240, 241, 245 and 250, the stop once as 150 and the time limit first as 10:30: used are 240 (named most often, with '60 points'), 155 and "
              "10:15, to which the trader corrects it. Not stated: the expiry (this week's, also on expiry day), whether the price may stand above 180 when it is picked (the "
              "nearest counts, above or below), and what to do when an option already costs more than 180 at 9:30: it is bought only after it has been under 180 and comes back up. "
              "If both reach 180 in the same minute only one is bought. An option's price is recorded once a minute on this desk, so a touch of 180, 155 or 240 between two records "
              "is estimated from NIFTY's own move. Left out: leaving early at 1:2 and moving the stop up, both left to the viewer without a number.")
def _(D, Q):
    pk = T(Q["pick"]); m0 = max(T(Q["start"]) - 1, pk); u = T(Q["last"]); lv = Q["prem"]; out = []
    for s in (1, -1):
        K = D.by_premium(s, pk, lv, 0, hi=lv if Q["under"] else None)
        if K is None: continue
        o = D.opt(s, K, 0); c = o["cf"]
        m = next((q for q in range(m0, u - 1) if c[q] < lv and (q > m0 or fresh(o, q))), None)      # the first minute from which 180 is a break upward
        if m is None: continue
        out.append(buy_stop_intent(s, m, K, 0, lv, E.hm(u), lv - Q["sl"], lv + Q["tp"], oco="a"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-152
def _two(D, Q):
    """yesterday's and today's candles in one row as the chart shows them (candles without prints left out) -> o h l c, 9 EMA, 15 EMA, the
    ATR of the candle before, each EMA's move over the last sl_n candles in ATRs, last minute, today?"""
    tf = Q["tf"]; A = E._bars_all(tf); B = D.bars(tf); i = D.ix - 1; n = Q["sl_n"]
    X = [np.concatenate([A[x][i], getattr(B, x)]) for x in "ohlc"]
    X += [np.concatenate([D.ind_prev(*a), D.ind(*a)]) for a in (("ema", tf, Q["fast"]), ("ema", tf, Q["slow"]), ("atr", tf, 14))]
    ok = np.isfinite(X[3]); o, h, l, c, f, w, at = (x[ok] for x in X)
    pa = np.concatenate([[np.nan], at[:-1]]); mv = []
    for x in (f, w):
        d = np.full(len(x), np.nan); d[n:] = (x[n:] - x[:-n]) / at[n:]; mv.append(d)
    return o, h, l, c, f, w, pa, mv[0], mv[1], np.concatenate([B.e, B.e])[ok], np.repeat([False, True], B.n)[ok]


def _under_both(D, Q, s):
    """exit signal: a candle closes beyond both EMAs against the trade"""
    B = D.bars(Q["tf"]); f, w = D.ind("ema", Q["tf"], Q["fast"]), D.ind("ema", Q["tf"], Q["slow"])
    with np.errstate(invalid="ignore"): return sig_from(D, Q["tf"], (s * (B.c - f) < 0) & (s * (B.c - w) < 0))


def _out(D, Q, s, m, stop):
    kw = dict(sig=_under_both(D, Q, s)) if Q["leave"] == "emas" else dict(rr=Q["rr_t"])
    return I(D, s, m, stop, **kw)


@strat("R1-152-1", "9/15 EMA steep slope, pin bar or big candle at the line", "buy",
       P=dict(strike="itm2", expiry="near", maxn=1, tx="15:15", tf=5, fast=9, slow=15, sl_n=5, steep=1.0, tail=2.0, body=0.7, size=1.0,
              big=1.5, cnd="all", touch=False, rr_t=2.0, leave="target", t_from="09:20", t_to="14:30"),
       notes="On the 5-minute NIFTY chart the 9 EMA must lie above the 15 EMA with both rising steeply; a green candle that closes above both averages then buys a call if it is a pin "
             "bar whose lower tail touches an average, a strong candle with small wicks, or a very big candle. The mirror below two falling averages buys a put. The option is 100 "
             "points in the money. The stop is the signal candle's other end, the target twice that distance, both on NIFTY. One trade a day, entries from 9:25 to 14:30, out at 15:15.",
       filled="The chart is not stated: 5 minutes. The trader judges a slope of about 30 degrees by eye, which depends on the screen: here each average must have moved by at least one "
              "average candle (ATR 14) over the last five candles, which also keeps out the flat averages they never trade. The candles are only drawn: a pin bar has a tail of at "
              "least twice its body, a small other wick and at least half an average candle's height; a strong candle has a body of at least 70% and is at least one average candle "
              "tall; a big one is 1.5 times the average candle with a body of at least half. Expiry (this week's), hours and trades a day are ours. Left out: the advice not to trade "
              "into a support or resistance of Bank Nifty, which is drawn by eye without a rule for how near is too near; holding on until the market goes sideways or closes beyond "
              "both averages, the trader's other way out; and an early small profit.")
def _(D, Q):
    o, h, l, c, f, w, pa, mf, mw, e, day = _two(D, Q); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); r = h - l; out = []
    live = day & (e >= t0) & (e <= t1) & (r > 0)
    for s in (1, -1):
        with np.errstate(invalid="ignore"):
            b = s * (c - o); near = np.maximum(s * f, s * w)                 # the EMA the price meets first
            tip = s * (l if s > 0 else h); tail = np.minimum(s * o, s * c) - tip; nose = r - tail - np.abs(b)
            ok = live & (s * (f - w) > 0) & (s * mf >= Q["steep"]) & (s * mw >= Q["steep"]) & (s * c > near) & (b > 0)
            tch = tip <= near
            pin = tch & (tail >= Q["tail"] * b) & (nose <= 0.25 * r) & (r >= 0.5 * pa)
            strong = (b >= Q["body"] * r) & (r >= Q["size"] * pa); large = (r >= Q["big"] * pa) & (b >= 0.5 * r)
            if Q["touch"]: strong &= tch; large &= tch
            hit = ok & {"all": pin | strong | large, "pin": pin, "body": strong, "big": large}[Q["cnd"]]
        for j in np.flatnonzero(hit): out.append(_out(D, Q, s, int(e[j]), float(l[j] if s > 0 else h[j])))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-152-2", "Big candle closes across both 9 and 15 EMA", "buy",
       P=dict(strike="itm2", expiry="near", maxn=1, tx="15:15", tf=5, fast=9, slow=15, sl_n=5, flat=0.3, big=1.5, body=0.5, cross="range",
              rr_t=2.0, leave="target", t_from="09:20", t_to="14:30"),
       notes="On the 5-minute NIFTY chart with the 9 and 15 EMA, a big green candle that reaches across both averages and closes above them, when the candle before had not closed above "
             "both, buys a call at its close; a big red candle that crosses and closes below both buys a put. The option is 100 points in the money. The stop is the other end of that "
             "same candle, the target twice that distance, both on NIFTY. One trade a day, entries from 9:25 to 14:30, out at 15:15.",
       filled="The chart is not stated: 5 minutes. How big a big candle is, is only shown: here its height is at least 1.5 times the average candle (ATR 14) and its body at least half "
              "of it. The trader never trades when the averages are flat: there is no trade when neither has moved by 0.3 of an average candle over the five candles before. The steep "
              "slope of the trader's first method is not asked for here, because in the examples the candle turns against the old slope. Expiry (this week's), hours and one trade a "
              "day are ours. Left out: the advice not to trade into a support or resistance of Bank Nifty, which is drawn by eye without a rule for how near is too near, and leaving "
              "when the market goes sideways, for which no measure is given.")
def _(D, Q):
    o, h, l, c, f, w, pa, mf, mw, e, day = _two(D, Q); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); r = h - l; out = []
    was = lambda x: np.concatenate([[np.nan], x[:-1]])                           # the value at the candle before
    with np.errstate(invalid="ignore"):
        base = (day & (e >= t0) & (e <= t1) & (r >= Q["big"] * pa) & (np.abs(c - o) >= Q["body"] * r)
                & (np.maximum(np.abs(was(mf)), np.abs(was(mw))) >= Q["flat"]))
    for s in (1, -1):
        with np.errstate(invalid="ignore"):
            near = np.maximum(s * f, s * w); far = np.minimum(s * f, s * w); start = s * o if Q["cross"] == "body" else s * (l if s > 0 else h)
            hit = base & (s * (c - o) > 0) & (s * c > near) & (start < far) & (was(s * c) <= was(near))
        for j in np.flatnonzero(hit): out.append(_out(D, Q, s, int(e[j]), float(l[j] if s > 0 else h[j])))
    return sorted(out, key=lambda x: x["m"])
