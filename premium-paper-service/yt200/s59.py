"""Group 17: R1-070 (coloured 21 EMA with a retest), R1-072 (the first 15-minute candle as a box), R1-101 (9 / 21 EMA on 15 and 5 minutes with VWAP),
R1-113 (Alligator with the Awesome Oscillator, 1-minute)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, hl, sig_from, swing_low, swing_high, vwap_bars

NAN = float("nan")


def _lag(now, prev, k=1):
    """today's line as it stood k candles earlier, counting back into yesterday (the chart runs on overnight)"""
    p = prev[np.isfinite(prev)]; ok = np.isfinite(now); v = np.concatenate([p, now[ok]]); q = np.arange(len(p), len(v)) - k
    out = np.full(len(now), np.nan); out[ok] = np.where(q >= 0, v[np.maximum(q, 0)], np.nan); return out


def _line(D, name, tf, *args):
    """an indicator's values today and yesterday"""
    return D.ind(name, tf, *args), D.ind_prev(name, tf, *args)


# --------------------------------------------------------------------------------------------------------------- R1-070: coloured 21 EMA, retest, SMI
_SMI = {}
E._ON_SETUP.append(_SMI.clear)


def _smi(tf, k, d, g):
    """Stochastic Momentum Index as TradingView draws it, on the continuous NIFTY tf-minute candles -> (SMI, its EMA), each
    [index days, candles]: 200 x EMA(EMA(close - middle of the last k candles' range, d), d) / EMA(EMA(that range, d), d)"""
    key = (tf, k, d, g)
    if key not in _SMI:
        A = E._bars_all(tf); n, nb = A["c"].shape; w = min(n, E.NIFTY.CAP.get(tf, 110)) if E.NIFTY.live else n      # the live desk: only the last weeks, as Index.series
        h, l, c = (A[x][n - w:].reshape(-1) for x in "hlc"); hh, ll = E.rollmax(h, k), E.rollmin(l, k)
        with np.errstate(divide="ignore", invalid="ignore"):
            v = 200 * E.ema(E.ema(c - (hh + ll) / 2, d), d) / E.ema(E.ema(hh - ll, d), d)
        _SMI[key] = tuple(np.concatenate([np.full((n - w, nb), np.nan), z.reshape(w, nb)]) for z in (v, E.ema(v, g)))
    return _SMI[key]


def _r070(D, Q):
    """The 21 EMA has one colour (green rising, red falling). After a candle clear of the line on the trade's side, price comes
    back to touch it (the retest) and a candle of the trade's colour turns away from it, with the SMI across its average the same
    way: enter on the next candle. Stop beyond the retest; out when the EMA changes colour."""
    tf = Q["tf"]; B = D.bars(tf); A = E._bars_all(tf); i = D.ix; nb = B.n; t0, t1 = T(Q["t_from"]), T(Q["t_to"])
    em, ep = _line(D, "ema", tf, Q["ema_n"]); at, ap = _line(D, "atr", tf, 14); sm, sg = _smi(tf, *(int(x) for x in Q["smi"].split(",")))
    cols = [np.concatenate(z) for z in ((A["o"][i - 1], B.o), (A["h"][i - 1], B.h), (A["l"][i - 1], B.l), (A["c"][i - 1], B.c), (ep, em),
                                        (ap, at), (sm[i - 1], sm[i]), (sg[i - 1], sg[i]), (np.full(nb, -1), B.e))]
    ok = np.isfinite(cols[3]) & np.isfinite(cols[4]) & np.isfinite(cols[5])     # yesterday's candles, then today's
    o, h, l, c, em2, atr, smi, sma_, mm = (z[ok] for z in cols)
    if Q["htf"]:                                                                # the higher time frame's EMA direction
        B2 = D.bars(Q["htf"]); f, fp = _line(D, "ema", Q["htf"], Q["ema_n"]); d2 = f - _lag(f, fp); y = fp[np.isfinite(fp)]
        y2 = float(y[-1] - y[-2]) if len(y) > 1 else NAN
    with np.errstate(invalid="ignore"):
        dc = em - _lag(em, ep); ex = {1: sig_from(D, tf, dc < 0), -1: sig_from(D, tf, dc > 0)}   # the colour turns against the trade
    n = Q["slope_n"]; out = []
    for s in (1, -1):
        away = False; k = None; ext = NAN
        for j in range(1, len(c)):
            if s * (em2[j] - em2[j - 1]) <= 0: away = False; k = None; continue        # the other colour: start again
            x = l[j] if s > 0 else h[j]; clear = s * (x - em2[j]) > Q["tol"]
            if not clear:                                                             # the candle reaches the line
                if k is not None: ext = min(ext, x) if s > 0 else max(ext, x); k = j
                elif away: ext = x; k = j                                             # it had left the line before: a retest
                else: away = Q["leave"] == "close"                                    # (such a candle closes beyond the line anyway)
            else:
                away = True
                if k is not None:
                    if j - k > Q["wait"]: k = None
                    else: ext = min(ext, x) if s > 0 else max(ext, x)
            if k is None or not t0 <= mm[j] <= t1 or j < n: continue
            if s * (c[j] - o[j]) <= 0 or s * (c[j] - em2[j]) <= 0: continue            # a candle of the trade's colour, closed off the line
            if s * (em2[j] - em2[j - n]) < Q["flat"] * n: continue                     # a flat EMA: no trade
            if s * (c[j] - em2[j]) > Q["far"] * atr[j]: continue                       # already far from the line
            if Q["smi_mode"] != "off":
                if not s * (smi[j] - sma_[j]) > 0: continue
                if Q["smi_mode"] == "zone" and not np.nanmin(s * smi[max(0, j - 9): j + 1]) <= -40: continue
            if Q["htf"]:
                q = B2.at(int(mm[j]))
                if not s * (d2[q] if q >= 0 else y2) > 0: continue
            out.append(I(D, s, int(mm[j]), ext - s * Q["buf"], sig=ex[s])); k = None; away = bool(clear)
    return sorted(out, key=lambda x: x["m"])


@strat("R1-070", "21 EMA colour change and retest, SMI confirmation", "buy",
       P=dict(maxn=1, tf=5, htf=15, ema_n=21, smi="10,3,3", smi_mode="cross", leave="clear", tol=0.0, wait=3, slope_n=3, flat=1.0,
              far=1.5, buf=2.0, t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY with the 21 EMA, called green while it rises and red while it falls, and the Stochastic Momentum Index (SMI). On a red line, falling on 15 minutes too, the trader waits for the retest: "
             "after a whole candle below the line the price comes back to touch it, and a red candle closes below it again while the SMI is under its average. That buys the ATM put, with the stop just above the "
             "retest; the mirror on a green line buys the call. There is no target: the option is sold when a 5-minute close turns the line to the other colour. One trade a day.",
       filled="The settings of the SMI are not spoken: the usual 10, 3 and 3. The trader offers 5 or 15 minutes for the entry and 15 minutes or an hour for the trend: 5 and 15 are used, the pair on the trader's "
              "own screen. A flat line (no trade), an entry too far from the line and the stop come without numbers: here the line must have moved at least 3 points over three candles, the close may lie at most "
              "1.5 times the average candle from it, the turn must come within three candles of the last touch, and the stop is 2 points beyond the retest. Left out: the entry without a retest, when the price "
              "only leans on the line, because nothing tells it from a line that is just being crossed; and trailing the stop, which has no distance. Ours: ATM of this week, signals from 9:25 to 14:30, out at "
              "15:15.")
def _(D, Q): return _r070(D, Q)


# -------------------------------------------------------------------------------------------------- R1-072: candles inside the first 15-minute candle
def _r072(D, Q):
    """The day's first tf-minute candle is the box. When at least min_in complete candles have stayed inside it, the first trade
    beyond it (by buf points) is the signal. Stop the box's other end; no target, out at 14:30."""
    tf = Q["tf"]; a = T(Q["start"]); b = a + tf; hi, lo = hl(D, a, b); last = min(T(Q["last"]), 373)
    if not (np.isfinite(hi) and np.isfinite(lo) and hi > lo): return []
    up, dn = hi + Q["buf"], lo - Q["buf"]; s = 0; m = -1
    if Q["mode"] == "touch":
        with np.errstate(invalid="ignore"): u, d = D.H[b: last + 1] > up, D.L[b: last + 1] < dn
        r = np.flatnonzero(u | d)
        if not len(r) or (u[r[0]] and d[r[0]]): return []
        m = b + int(r[0]); s = 1 if u[r[0]] else -1; ref = up if s > 0 else dn
    else:
        for e in range(b + tf - 1, last + 1, tf):                               # the close of each later tf candle
            if not np.isfinite(D.C[e]): continue
            if D.C[e] > up or D.C[e] < dn: m = e; s = 1 if D.C[e] > up else -1; ref = float(D.C[e]); break
        if not s: return []
    if (m - b) // tf < Q["min_in"]: return []                                   # broken before enough candles stayed inside
    stop = (hi + lo) / 2 if Q["stop_at"] == "mid" else (lo if s > 0 else hi)
    return [I(D, s, m, stop, ref=ref)]


@strat("R1-072", "15m initial-candle range breakout, out at 2:30", "buy",
       P=dict(expiry="next_exp", maxn=1, tx="14:30", tf=15, start="09:15", min_in=2, buf=3.0, mode="touch", stop_at="end", last="12:29"),
       notes="15-minute NIFTY: the day's first candle, 9:15 to 9:30, is the box. When at least the next two candles have stayed inside it, the first price beyond its high buys the ATM call and the first price beyond "
             "its low the ATM put. The stop is the other end of the box; there is no target, the option is sold at 14:30. A break from 12:30 on comes too late and is left alone. Only the first break of the day "
             "counts; the trader finds about two such trades a month.",
       filled="The box candle is only pointed at on the screen, but the prices read out (a low of 25,003 on 25 September 2025) are those of the 9:15 candle. 'Two or three' candles inside are at least two. The trader's "
              "entries lie inside the breaking candle, so no close beyond the box is asked for. How far beyond it the price must go is not said: 3 points, because on the days shown the trader passes over a dip of "
              "2.4 points (29 August 2025) and takes a break of 3.9 (12 September). On an expiry day next week's option is bought, as in the video; on other days this week's. Left out: the calmer way with a "
              "debit spread of 200 points, as options are only bought here, and the remark that a candle may now and then be skipped, which has no rule.")
def _(D, Q): return _r072(D, Q)


# ------------------------------------------------------------------------------------------------------- R1-101: 9 / 21 EMA on 15 and 5 minutes, VWAP
def _r101(D, Q):
    """15-minute 9/21 EMA gives the side. On 5 minutes: 9 beyond 21 and sloping that way, close beyond both and beyond VWAP. The
    first such candle after a new cross, a new 15-minute trend, a return across VWAP or a pullback to the 21 is the one to trade;
    it is skipped when VWAP slopes against it or the stop is too far. Half at 1:1, half at 1:2 with the stop at cost."""
    tf, tf2 = Q["tf"], Q["tf2"]; B = D.bars(tf); B2 = D.bars(tf2); vw = vwap_bars(D, tf); t1 = T(Q["last"]); n = Q["slope_n"]
    f, fp = _line(D, "ema", tf, Q["fast"]); sl = D.ind("ema", tf, Q["slow"]); fn = _lag(f, fp, n)
    F, Fp = _line(D, "ema", tf2, Q["fast"]); S, Sp = _line(D, "ema", tf2, Q["slow"]); g = F - S; gp = (Fp - Sp)[np.isfinite(Fp - Sp)]
    g0 = float(gp[-1]) if len(gp) else NAN                                      # before today's first 15-minute close: yesterday's last
    with np.errstate(invalid="ignore"): ex = {1: sig_from(D, tf, f < sl), -1: sig_from(D, tf, f > sl)}   # the cross turns against us
    out = []
    for s in (1, -1):
        armed = True; back = touch = False                                     # back: closed across the 9; touch: came near the 21
        for j in range(Q["skip_n"], B.n):
            e = int(B.e[j]); c = B.c[j]
            if e > t1: break
            if not (np.isfinite(c) and np.isfinite(sl[j]) and np.isfinite(fn[j]) and np.isfinite(vw[j])): continue
            q = B2.at(e); tr = g[q] if q >= 0 else g0
            if not s * tr > 0 or s * (f[j] - sl[j]) <= 0 or s * (c - vw[j]) <= 0: armed = True; continue   # the next one is a fresh signal
            touch = touch or s * ((B.l[j] if s > 0 else B.h[j]) - sl[j]) <= Q["near"]
            if s * (c - f[j]) <= 0: back = True; continue                       # a pullback: closed back across the 9
            armed = armed or (back and touch); back = touch = False              # it reached the 21 and closes beyond the 9 again
            if not armed or s * (f[j] - fn[j]) < Q["flat"] * n: continue         # nothing new, or the 9 average is flat
            armed = False                                                       # this is the candle to trade or to skip
            if s * (vw[j] - vw[max(0, j - Q["vw_n"])]) < -Q["vw_tol"]: continue  # VWAP slopes against the trade
            far = min(sl[j], vw[j]) if s > 0 else max(sl[j], vw[j])
            R = max(float(Q["sl_min"]), s * (c - far) + Q["buf"])
            if R > Q["sl_max"]: continue
            out.append(I(D, s, e, c - s * R, rr=Q["r1"], itgt2=float(c + s * Q["r2"] * R), ibe=float(Q["r1"]), sig=ex[s]))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-101", "9/21 EMA and VWAP on 5m, filtered by 15m EMA trend", "buy",
       P=dict(maxn=2, tx="15:00", tf=5, tf2=15, fast=9, slow=21, skip_n=2, slope_n=3, flat=1.0, vw_n=6, vw_tol=2.0, near=5.0, buf=5.0,
              sl_min=30.0, sl_max=50.0, r1=1.0, r2=2.0, last="14:30"),
       notes="5-minute NIFTY with the 9 and 21 EMA and VWAP; the same two averages on 15 minutes give the side. With the 9 above the 21 on both charts, the ATM call is bought when a 5-minute candle closes above both "
             "averages and VWAP; the put is the mirror. It must be the first such candle of the day (the first two candles are skipped), or the first after a new crossover, a return across VWAP or a pullback to "
             "the 21 EMA. The stop is the 21 EMA or VWAP, whichever is farther, plus 5 points: never under 30 points, and no trade over 50. Half is sold at 1:1, the rest at 1:2 with its stop at the entry, "
             "everything when the 5-minute averages cross back or at 15:00; two trades a day at most.",
       filled="NIFTY has no volume: the day's average price stands in for VWAP, which on the trader's chart uses the futures' volume. Two rules come without a number, that the 9 EMA must not be flat and that VWAP must "
              "not slope against the trade: here the 9 EMA must have moved at least 3 points over three candles, and VWAP not more than 2 points the wrong way over six. A pullback counts when a candle closes back "
              "across the 9 EMA and the price comes within 5 points of the 21. With these limits nearly all the entries and refusals the trader shows for 31 October to 7 November 2025 come out. The trader "
              "turns the index stop into half as many points on the option; here NIFTY's own levels are watched. A stop nearer than their minimum of 30 points is widened to 30. The last entry at 14:30 is ours.")
def _(D, Q): return _r101(D, Q)


# ------------------------------------------------------------------------------------------------------ R1-113: Alligator with the Awesome Oscillator
def _r113(D, Q):
    """The green Alligator line (lips) crosses to the outside of the red (teeth) and blue (jaw) ones while they spread apart, and on
    the same candle the Awesome Oscillator bar is beyond zero and growing: enter on the next candle. Stop beyond the blue line."""
    tf = Q["tf"]; B = D.bars(tf); jn, jk, tn, tk, ln, lk = (int(x) for x in Q["lines"].split(",")); af, as_ = (int(x) for x in Q["ao"].split(","))
    raw = [(_line(D, "rma", tf, n, "hl2"), k) for n, k in ((ln, lk), (tn, tk), (jn, jk))]
    G, R, J = (_lag(*z, k) for z, k in raw); G1, R1, J1 = (_lag(*z, k + 1) for z, k in raw)      # as drawn on this candle / the one before
    (x, xp), (y, yp) = _line(D, "sma", tf, af, "hl2"), _line(D, "sma", tf, as_, "hl2"); ao = x - y; ap = xp - yp
    a1, a2 = _lag(ao, ap, 1), _lag(ao, ap, 2); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    with np.errstate(invalid="ignore"):
        wide = np.fmax(np.fmax(G, R), J) - np.fmin(np.fmin(G, R), J) > np.fmax(np.fmax(G1, R1), J1) - np.fmin(np.fmin(G1, R1), J1)
        for s in (1, -1):
            sig = (s * (G - R) > 0) & (s * (G - J) > 0) & ~((s * (G1 - R1) > 0) & (s * (G1 - J1) > 0)) & np.isfinite(G1) & np.isfinite(J1)
            sig &= (s * ao > 0) & (s * (ao - a1) > 0)
            if Q["ao_bar"] == "first": sig &= ~((s * a1 > 0) & (s * (a1 - a2) > 0))
            if Q["mouth"] != "any": sig &= wide
            if Q["mouth"] == "order": sig &= s * (R - J) > 0
            for j in np.flatnonzero(sig & np.isfinite(B.c) & (B.e >= t0) & (B.e <= t1)):
                j = int(j); c = float(B.c[j]); stop = float(J[j]) - s * Q["buf"]
                n = 10 if Q["stop_at"] == "blue" else int(Q["stop_at"][5:])
                if Q["stop_at"] != "blue" or s * (c - J[j]) <= 0:                     # the other stop taught: the recent swing
                    stop = (swing_low(B, j, n) if s > 0 else swing_high(B, j, n)) - s * Q["buf"]
                if s * (c - stop) > 0: out.append(I(D, s, int(B.e[j]), stop, rr=Q["rr_t"]))
    return sorted(out, key=lambda z: z["m"])


@strat("R1-113", "1m Alligator cross with Awesome Oscillator, 1:2 scalp", "buy",
       P=dict(maxn=1, tf=1, lines="8,5,5,3,3,2", ao="4,25", ao_bar="green", mouth="widen", stop_at="blue", buf=2.0, rr_t=2.0,
              t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY with the Alligator (blue line 8, shifted 5 candles; red 5, shifted 3; green 3, shifted 2) and the Awesome Oscillator (4, 25). The ATM call is bought after the candle on which the green line "
             "comes out above both the red and the blue one while the three lines spread apart, provided that the oscillator's bar on that same candle is above zero and higher than the one before. The mirror, the "
             "green line under both and a bar below zero and falling, buys the ATM put. The stop is 2 points beyond the blue line, the target twice the risk. One trade a day.",
       filled="The video names no option: the ATM option is bought, on NIFTY's own signal, as no market is named either. 'A little' beyond the blue line is 2 points here. The trader offers two stops, the blue line or the "
              "last swing: the blue line is used and, when the price is not beyond it, the lowest low (for puts the highest high) of the last ten candles. 'Spreading apart, not twisted' means here that the two outer "
              "lines are farther apart than on the candle before. The target of 'at least 1:2' is 1:2. Ours: this week's expiry, signals from 9:20 to 14:30, one trade a day, out at 15:15.")
def _(D, Q): return _r113(D, Q)
