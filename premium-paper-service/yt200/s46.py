"""R1-022 R1-024 R1-029: NIFTY charts of 1 and 5 minutes (a break around the 10 EMA; the RSI at yesterday's levels with a 15 EMA; the MACD with a 20 EMA)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, sig_from, NAN


def _prev_cross(a, b):
    """bool arrays (up, dn): a crosses above / below b at i (i-1 known)"""
    with np.errstate(invalid="ignore"):
        up = np.zeros(len(a), bool); dn = np.zeros(len(a), bool)
        up[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1]); dn[1:] = (a[1:] < b[1:]) & (a[:-1] >= b[:-1])
    return up, dn


def _room(D, it):
    """at the close of the signal's minute NIFTY is still 2 points away from the stop and 1 from the target"""
    s, c = it["s"], float(D.Cf[it["m"]]); return s * (c - it["istop"]) >= 2 and s * (it["itgt"] - c) >= 1


# ------------------------------------------------------------------------------------------------ 10 EMA, 1 minute
@strat("R1-022", "1-minute 10 EMA scalp on the break of an opposite-colour candle", "buy",
       P=dict(maxn=1, ema_n=10, t_from="09:15", last="14:30", above="close", rr_t=3.0, big=None),
       notes="1-minute NIFTY candles from 9:15 with the 10 EMA. When a red candle closes above the EMA and the very next candle trades above its high, the ATM "
             "call is bought at that next candle's close; when a green candle closes below the EMA and the very next candle trades below its low, the ATM put. "
             "The stop is the lower low of the two candles (for a put the higher high), the target three times the distance from the broken high or low to the "
             "stop. One trade a day, the first signal between 9:15 and 14:30, sold by 15:15 at the latest.",
       filled="The trader buys the moment the level breaks; prices come once a minute here, so the option is bought when the breaking candle has closed. No "
              "trade when NIFTY is then already back within 2 points of the stop, or at the target: the next signal counts. The strike is not stated: ATM, this "
              "week's expiry. One trade a day because the trader reckons one result a day; entering again on the other side after a stop is left to experience "
              "in the video and is left out. The end of the hours is not stated, only that most trades are over by 9:45: signals until 14:30. 'Ignore a very "
              "big candle' is left out, because no size is named.")
def _(D, Q):
    e = D.ind("ema", 1, Q["ema_n"]); O, H, L, C = D.O, D.H, D.L, D.C; t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    rg = H - L
    for j in range(t0, min(t1, 373)):
        m = j + 1; it = None
        if not (np.isfinite(C[j]) and np.isfinite(e[j]) and np.isfinite(H[m]) and np.isfinite(L[m])): continue
        if Q["big"] is not None:
            past = rg[max(0, j - 20): j]; past = past[np.isfinite(past)]
            if len(past) < 5 or rg[j] > Q["big"] * past.mean(): continue
        ref_up = C[j] if Q["above"] == "close" else L[j]; ref_dn = C[j] if Q["above"] == "close" else H[j]
        if C[j] < O[j] and ref_up > e[j] and H[m] > H[j]: it = I(D, 1, m, min(L[j], L[m]), rr=Q["rr_t"], ref=H[j])
        elif C[j] > O[j] and ref_dn < e[j] and L[m] < L[j]: it = I(D, -1, m, max(H[j], H[m]), rr=Q["rr_t"], ref=L[j])
        if it is not None and _room(D, it): out.append(it)
    return out


# ------------------------------------------------------------------------------------------------ RSI and its average at yesterday's levels, 15 EMA
def _rsi_ma(D, tf, n, mn):
    """today's RSI and its simple average (TradingView's RSI-based MA), warmed up with yesterday's candles"""
    r = D.ind("rsi", tf, n); rp = D.ind_prev("rsi", tf, n); x = np.concatenate([rp, r]); ma = E.sma(x, mn)[len(rp):]
    return r, ma


@strat("R1-024", "Previous-day levels with RSI crossover and 15 EMA", "buy",
       P=dict(maxn=1, tf=5, rsi_n=14, ma_n=14, ema_n=15, os=35.0, ob=65.0, lb=3, near=15.0, lv915=True, buf=3.0, rr_t=2.0,
              t_from="09:20", last="14:30"),
       notes="5-minute NIFTY candles; the levels are yesterday's open, high, low and close and the high and low of today's first candle. Call: the RSI (14) "
             "crosses above its own average, and within the last three candles it was at 35 or lower and NIFTY's lowest price came within 15 points of a level; "
             "the stop is 3 points under that lowest price, the target twice the risk. Put: the RSI falls below its average after 65 or higher within the last "
             "three candles, and the first candle that then closes below the 15 EMA is the entry; the stop is 3 points above the nearest level NIFTY has fallen "
             "through since the crossing, the target the day's lowest price before the crossing. The ATM option is bought, one trade a day, signals from 9:20 "
             "to 14:30, sold by 15:15 at the latest.",
       filled="The video names no option: the ATM option of this week is bought. It is explained loosely, so these are ours: 'near 30' means an RSI of 35 or "
              "lower and 'overbought, from 70' one of 65 or higher, within three candles; 'near the level' means 15 NIFTY points; the call has no stated "
              "target, so twice the risk. The RSI's average is the chart's usual one, a plain average of 14 candles. If NIFTY fell through no level, the put's "
              "stop goes 3 points above the highest price since the crossing; if there is no lower low to aim at, its target is twice the risk as well. The "
              "hours and one trade a day are ours. Left out, because the trader only mentions them without a rule: waiting for a break and retest of a level, "
              "and selling with NIFTY under the 15 EMA and the RSI below 50.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); r, ma = _rsi_ma(D, tf, Q["rsi_n"], Q["ma_n"]); em = D.ind("ema", tf, Q["ema_n"])
    up, dn = _prev_cross(r, ma); t0, t1 = T(Q["t_from"]), T(Q["last"]); lb = int(Q["lb"]); out = []
    lv0 = [x for x in (D.PO, D.PH, D.PL, D.PC) if np.isfinite(x)]
    h915 = float(np.nanmax(D.H[0:5])) if np.isfinite(D.H[0:5]).any() else NAN
    l915 = float(np.nanmin(D.L[0:5])) if np.isfinite(D.L[0:5]).any() else NAN

    def levels(m):
        lv = list(lv0)
        if Q["lv915"] and m >= 4 and np.isfinite(h915): lv += [h915, l915]
        return lv

    for j in range(1, B.n):
        e = int(B.e[j])
        if e > t1 or not np.isfinite(B.c[j]): continue
        a = max(0, j - lb + 1)
        if up[j] and e >= t0 and np.nanmin(r[a: j + 1]) <= Q["os"]:              # call
            lo = float(np.nanmin(B.l[a: j + 1]))
            if any(abs(lo - x) <= Q["near"] for x in levels(e)):
                out.append(I(D, 1, e, lo - Q["buf"], rr=Q["rr_t"]))
        if dn[j] and np.nanmax(r[a: j + 1]) >= Q["ob"]:                          # put: armed at the cross, entry on a close under the EMA
            for k in range(j, B.n):
                ek = int(B.e[k])
                if ek > t1 or not np.isfinite(B.c[k]) or not (r[k] < ma[k]): break
                if B.c[k] < em[k]:
                    if ek < t0: break
                    c = float(B.c[k]); hh = float(np.nanmax(B.h[j: k + 1]))
                    above = [x for x in levels(ek) if c < x <= hh]
                    stop = (min(above) if above else hh) + Q["buf"]
                    prior = D.L[: int(B.a[j])]; low0 = float(np.nanmin(prior)) if np.isfinite(prior).any() else NAN
                    if np.isfinite(low0) and low0 < c: out.append(I(D, -1, ek, stop, tgt=low0))
                    else: out.append(I(D, -1, ek, stop, rr=Q["rr_t"]))
                    break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------ MACD and 20 EMA, 5 minutes
@strat("R1-029", "5-minute MACD crossover with a 20 EMA filter", "buy",
       P=dict(maxn=1, tf=5, f=12, sl=26, sg=9, ema_n=20, zero=True, buf=5.0, r1=1.5, r2=2.5, trail_c=True,
              t_from="09:20", last="14:30"),
       notes="On 5-minute NIFTY candles the MACD (12, 26, 9) crosses above its signal line while above zero. From that candle on, as long as it stays above "
             "that line, the first candle that closes above the 20 EMA and above the previous candle's high buys the ATM call, with the stop 5 points under "
             "that candle's low. Half is sold at 1.5 times the risk and the stop goes to the entry, then up with the low of every finished candle; the rest is "
             "sold at 2.5 times the risk. Everything is sold when a candle closes back under the 20 EMA or the MACD falls back under its signal line. Puts are "
             "the mirror image below zero; one trade a day, signals from 9:20 to 14:30, sold by 15:15 at the latest.",
       filled="The video names no option: the ATM option of this week is bought. The hours and one trade a day are ours. A crossing on the day's first candle "
              "is not played: its entry would mostly be due at 9:20, before the first signal that counts. 'Trail candle by candle' is read as: once NIFTY has "
              "touched the first target, it must not trade below the low of the last finished candle (above the high for a put), and the stop never moves back. "
              "'Only a trending market, never a sideways one' is left out: the trader gives no measure for it. Left out as well: sizing the position by 2% risk "
              "of the capital.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); mc, sg, _h = D.ind("macd", tf, Q["f"], Q["sl"], Q["sg"]); em = D.ind("ema", tf, Q["ema_n"])
    up, dn = _prev_cross(mc, sg); t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    with np.errstate(invalid="ignore"):
        ex_call = sig_from(D, tf, (B.c < em) | (mc < sg)); ex_put = sig_from(D, tf, (B.c > em) | (mc > sg))
    for j in range(1, B.n):
        if int(B.e[j]) > t1: break
        for s, crs in ((1, up), (-1, dn)):
            if not crs[j] or (Q["zero"] and not (s * mc[j] > 0)): continue
            for k in range(j, B.n):
                ek = int(B.e[k])
                if ek > t1 or not np.isfinite(B.c[k]) or not (s * (mc[k] - sg[k]) > 0): break
                if k < 1 or not np.isfinite(B.h[k - 1]): continue
                brk = (B.c[k] > B.h[k - 1]) if s > 0 else (B.c[k] < B.l[k - 1])
                if s * (B.c[k] - em[k]) > 0 and brk:
                    if ek < t0: break
                    c = float(B.c[k]); stop = float(B.l[k] - Q["buf"]) if s > 0 else float(B.h[k] + Q["buf"]); R = abs(c - stop)
                    sig = (ex_call if s > 0 else ex_put).copy()
                    if Q["trail_c"]: sig |= _trail_after(D, B, s, ek, c + s * Q["r1"] * R, c)
                    out.append(I(D, s, ek, stop, tgt=c + s * Q["r1"] * R, itgt2=c + s * Q["r2"] * R, ibe=Q["r1"], sig=sig))
                    break
    return sorted(out, key=lambda x: x["m"])


def _trail_after(D, B, s, m, t1lvl, cost):
    """exit array [375]: after NIFTY reaches the first target (from minute m+1), the stop sits beyond each newly completed candle's
    low (high for puts), never back past cost; True at the minute NIFTY trades beyond it. Causal: uses candles closed before q."""
    out = np.zeros(375, bool); fav = D.H if s > 0 else D.L; adv = D.L if s > 0 else D.H
    with np.errstate(invalid="ignore"):
        hit = np.flatnonzero(s * (fav[m + 1:] - t1lvl) >= 0)
    if not len(hit): return out
    qt = m + 1 + int(hit[0]); lv = cost; jn = 0
    ends = B.e
    for q in range(qt + 1, 375):
        while jn < B.n and ends[jn] < q:                                     # candles completed before minute q
            if ends[jn] >= qt and np.isfinite(B.c[jn]):
                x = B.l[jn] if s > 0 else B.h[jn]
                lv = max(lv, x) if s > 0 else min(lv, x)
            jn += 1
        a = adv[q]
        if np.isfinite(a) and s * (a - lv) < 0: out[q] = True; break
    return out
