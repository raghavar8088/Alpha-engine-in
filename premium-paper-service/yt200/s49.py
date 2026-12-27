"""R1-140: the 9 EMA pullback after a sharp move, bought on a confirmation candle, sold when a candle's body comes back to the EMA."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, opt_intent, sig_from, touch_after


def _two_days(D, tf, *inds):
    """yesterday's and today's tf-minute candles in one row, as the chart shows them -> dict o h l c, day (0 = today), e (last minute) and
    one array per indicator asked for as (name, args...); candles without prints are left out"""
    A = E._bars_all(tf); B = D.bars(tf); i = D.ix - 1
    R = {x: np.concatenate([A[x][i], getattr(B, x)]) for x in "ohlc"}
    R["day"] = np.repeat([-1, 0], B.n); R["e"] = np.concatenate([B.e, B.e])
    V = [np.concatenate([D.ind_prev(a[0], tf, *a[1:]), D.ind(a[0], tf, *a[1:])]) for a in inds]
    ok = np.isfinite(R["c"])
    for v in V: ok &= np.isfinite(v)
    return {k: v[ok] for k, v in R.items()}, [v[ok] for v in V]


def _with15(D, tf, n, ends):
    """at each minute in ends: +1 if the last closed tf-minute candle closed above its EMA n and that EMA rises, -1 for the mirror, else 0"""
    R, (em,) = _two_days(D, tf, ("ema", n)); d = np.diff(em, prepend=np.nan)
    with np.errstate(invalid="ignore"): st = np.where((R["c"] > em) & (d > 0), 1, np.where((R["c"] < em) & (d < 0), -1, 0))
    when = np.where(R["day"] == 0, R["e"], -1); k = np.searchsorted(when, ends, side="right") - 1
    return np.where(k >= 0, st[np.maximum(k, 0)], 0)


def _r140(D, Q):
    """A sharp move away from the EMA (at most `leg` candles, `sharp` x ATR), a pullback whose wicks touch the EMA while no candle closes
    through it, then a full-body candle in the move's direction with 70% of its body beyond the EMA -> buy at its close. Stop: the
    option's lowest price in the pullback. Half off at that high; the rest until a candle of the other colour touches the EMA with
    its body."""
    tf = Q["tf"]; R, (em, at) = _two_days(D, tf, ("ema", Q["ema_n"]), ("atr", 14)); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); n = len(em)
    today = (R["day"] == 0).tolist(); end = R["e"].tolist(); at = at.tolist(); sl = Q["sl_n"]; B = D.bars(tf); eb = D.ind("ema", tf, Q["ema_n"])
    side = _with15(D, Q["htf"], Q["ema_n"], R["e"]).tolist() if Q["htf"] else None; out = []
    for s in (1, -1):
        o, c, ma = (s * R["o"]).tolist(), (s * R["c"]).tolist(), (s * em).tolist()
        hi, lo = ((R["h"], R["l"]) if s > 0 else (-R["l"], -R["h"])); hi, lo = hi.tolist(), lo.tolist()
        with np.errstate(invalid="ignore"):                                     # exit: the other colour, closing on or through the EMA
            bd = s * (B.o - B.c); exm = (bd > 0) & (s * (B.c - eb) <= 0) & (bd >= Q["ex_body"] * (B.h - B.l))
        ex = sig_from(D, tf, exm); p = None; tch = None; used = None            # p: the candle of the move's high; tch: first touch after it
        for j in range(1, n):
            if p is not None and used != p:
                tt = tch if tch is not None else (j if lo[j] <= ma[j] + Q["tol"] else None)
                body = c[j] - o[j]; r = hi[j] - lo[j]
                if (tt is not None and j - tt <= Q["wait"] and body > 0 and body >= Q["body_min"] * r and r <= Q["big"] * at[j]
                        and c[j] - max(o[j], ma[j]) >= Q["share"] * body
                        and hi[p] - min(lo[max(0, p - Q["leg"] + 1): p + 1]) >= Q["sharp"] * at[p]
                        and j >= sl and ma[j] - ma[j - sl] >= Q["slope"] * at[j] and today[j] and (side is None or side[j] == s)):
                    used = p; z = _entry140(D, Q, s, end[j], end[p] + 1 if today[p] else 0, s * hi[p], s * c[j], ex, t0, t1)
                    if z: out.append(z)
            if c[j] <= ma[j]: p = None; tch = None; continue                     # closed through the line: the trend has changed
            if p is None or hi[j] > hi[p]: p = j; tch = None
            elif tch is None and lo[j] <= ma[j] + Q["tol"]: tch = j
    return sorted(out, key=lambda x: x["m"])


def _entry140(D, Q, s, m, a, top, px, ex, t0, t1):
    """the trade of a confirmation candle that closed at minute m; a: first minute after the candle of the move's high (today), top: that high, px: close"""
    if Q["entry"] == "break" and s * (px - top) <= 0:                           # the second way in: the break of the earlier high
        q = touch_after(D, top, s, m, min(t1, m + 6 * Q["tf"]))
        if q is None or ex[m + 1: q].any(): return None
        m = q; px = top
    if m < t0 or m > t1: return None
    K = D.atm(m); op = D.opt(s, K, 0)
    if op is None or not np.isfinite(op["c"][m]): return None
    seg = np.asarray(op["l"][a: m + 1], float); seg = seg[np.isfinite(seg)]
    if not len(seg) or not op["c"][m] > seg.min(): return None
    kw = dict(itgt=float(top)) if Q["part"] and s * (top - px) > 0 else {}
    if kw and Q["part"] != "all": kw["itgt2"] = None                            # half there, the rest on the signal
    return opt_intent(s, m, K, 0, stop=float(seg.min()), sig=ex, ref=float(px), **kw)


@strat("R1-140", "9 EMA retest after a sharp move, 70-30 candle, exit on a body touch", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tx="15:15", tf=5, htf=15, ema_n=9, leg=5, sharp=2.5, sl_n=5, slope=0.5, tol=0.0, wait=5,
              body_min=0.7, share=0.7, big=2.0, entry="close", part=True, ex_body=0.0, t_from="09:20", t_to="14:30"),
       notes="On the 5-minute NIFTY chart with the 9 EMA. After a sharp move up, a pullback whose wicks touch the EMA while no candle closes through it, then a full green candle that "
             "stands at least 70% beyond the EMA: at its close the ATM call is bought, if the last 15-minute candle also closed above its own rising 9 EMA. The put is the mirror. "
             "The stop is the lowest price the option had in the pullback. Half is sold when NIFTY is back at the high before the pullback (the low for the put), the rest when a "
             "candle of the other colour closes on or through the EMA. One trade a day, entries from 9:20 to 14:30, out at 15:15.",
       filled="The put is only hinted at in the video; it is played as the mirror. The video names no strike: the ATM option of this week. No sizes are given, so these are ours: a "
              "move is sharp when it covers at least 2.5 times the usual height of a candle (the average of 14) within five candles; the EMA counts as sloping when it has moved half "
              "that height in five candles; a candle over twice that height is too big; the confirmation must come within five candles of the first touch; and 70% of a candle's height "
              "must be its body. The part sold at the earlier high is half; when the entry already lies beyond that high, all of it waits for the EMA. The low of the option comes from one "
              "recorded price a minute. Levels of support and resistance marked by eye are left out.")
def _(D, Q): return _r140(D, Q)
