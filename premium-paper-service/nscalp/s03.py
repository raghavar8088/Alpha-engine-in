"""Ten more NIFTY option-buying scalps, each from a YouTube video (28 Dec 2026), SC-301 to SC-310. What a video leaves open is filled by the house rules and said
in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, opt_intent, NAN

NOOPT = "The video names no option: the ATM option is bought. "


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


# ------------------------------------------------------------------------------------------------------ SC-301   2Mma-G4VUco


# ------------------------------------------------------------------------------------------------------ SC-302   c0smGdTCR-M
@strat("SC-302", "9 and 21 EMA cross on 1 minute, entry only after the pullback to the 21 EMA", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=3.0),
       notes="1-minute NIFTY candles with the 9 and the 21 EMA. When the 9 EMA crosses above the 21 EMA nothing is bought yet. NIFTY must first come back to the 21 EMA with a red candle; when the next candle is green and closes "
             "above both averages, the ATM call is bought. After a cross downwards, a green candle up to the 21 EMA followed by a red one that closes below both buys the ATM put. The target is three times the risk; "
             "the stop goes to the entry price once the trade has moved well.",
       filled="Only the first such pullback after each cross is used. The stop is not placed exactly in the video: beyond the two candles of the pullback, 10 to 40 NIFTY points. 'Moved well' means as far as the risk. The strike "
              "is not stated: ATM. The trader prefers the averages wide apart but gives no number, so this is not a condition. The example is Bank Nifty. The trader expects two or three trades a day: at most 3.")
def _(D, Q):
    H = P.hist(D, 1, 2); a, b = H.ind("ema", 9), H.ind("ema", 21); out = []; side = 0; done = True; away = False
    for i in H.today("09:15", "14:45"):
        x = P.cross(a, b, i)
        if x: side, done, away = x, False, False
        s = side
        if done or not s: continue
        r = i - 1
        if away and P.color(H, i) == s and P.color(H, r) == -s and s * (a[i] - b[i]) > 0 and s * (H.c[i] - max(s * a[i], s * b[i]) * s) > 0:
            near = min(H.l[i], H.l[r]) if s > 0 else max(H.h[i], H.h[r])
            if s * (near - b[i]) <= .0001 * b[i]:
                m = int(H.m[i]); done = True
                out.append(I(D, s, m, P.stop_by(D, s, m, near), rr=Q["rr_t"], ibe=1.0, tag="first pullback to the 21 EMA")); continue
        if (H.l[i] - b[i] if s > 0 else b[i] - H.h[i]) > 0: away = True                 # it has left the averages, so a return is a pullback
    return out


# ------------------------------------------------------------------------------------------------------ SC-303   ZUjb-yjlr4o
@strat("SC-303", "Wide Bollinger Band dip with the 100 EMA trend, timed by a fast Stochastic, 1 minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tight=.5),
       notes="1-minute NIFTY candles. Above the 100 EMA, a candle dips below the lower Bollinger Band (20, 2.5) and NIFTY closes back inside it while the Stochastic (5, 3, 3) crosses up below 20: the ATM call is bought. Below "
             "the 100 EMA, a poke above the upper band, a close back inside and a Stochastic crossing down above 80 buy the ATM put. The stop is just beyond that candle. Two lots: one is sold at the middle band, the other at "
             "the opposite band. Everything is closed when a candle closes on the wrong side of the 100 EMA.",
       filled="The video shows it on Bitcoin and says it works on any liquid market. " + NOOPT + "The three signs may come within two candles of each other, and NIFTY must close on the right side of the 100 EMA all that time. The stop is kept between 10 and 40 NIFTY points. Both targets are the bands "
              "as they stand at the entry. The video avoids very tight bands without a number: narrower than half their average width of the last 100 candles. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 1, 2); e = H.ind("ema", 100); lo, mid, hi = H.ind("bb", 20, 2.5); k, d = H.ind("stoch", 5, 3, 3); out = []; w = hi - lo
    ex = {1: _ends(H, H.c < e), -1: _ends(H, H.c > e)}; last = -9
    for i in H.today("09:20", "14:45"):
        s = 1 if H.c[i] > e[i] else -1 if H.c[i] < e[i] else 0
        if not s or i - last < 3 or not lo[i] < H.c[i] < hi[i]: continue
        band = lo if s > 0 else hi; x = H.l if s > 0 else H.h; L = (i, i - 1, i - 2)
        if not all(s * (H.c[j] - e[j]) > 0 for j in L): continue
        if not any(s * (x[j] - band[j]) < 0 for j in L): continue
        if not any(P.cross(k, d, j) == s and (k[j] < 20 if s > 0 else k[j] > 80) for j in L) or not s * (k[i] - d[i]) > 0: continue
        if w[i] < Q["tight"] * np.nanmean(w[i - 99:i + 1]): continue
        m = int(H.m[i]); far = min(H.l[j] for j in L) if s > 0 else max(H.h[j] for j in L)
        if not s * (mid[i] - H.c[i]) > 0: continue
        last = i; out.append(I(D, s, m, P.stop_by(D, s, m, far), tgt=float(mid[i]), itgt2=float(hi[i] if s > 0 else lo[i]), sig=ex[s], tag="dip through the band, back with the trend"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-304   Mcz55__yy6k


# ------------------------------------------------------------------------------------------------------ SC-305   GR3PiLouVWo


# ------------------------------------------------------------------------------------------------------ SC-306   e5MO-v4LQWQ
def _ut(H, key=1.0, n=10):
    """the UT Bot: a stop that follows the close at key x ATR; +1 / -1 on the candle whose close crosses it"""
    if "s03 ut" not in H._c:
        a = np.nan_to_num(E.atr(H.h, H.l, H.c, n)) * key; c = H.c; t = np.zeros(len(c)); sig = np.zeros(len(c), int)
        for i in range(1, len(c)):
            if not np.isfinite(c[i]): t[i] = t[i - 1]; continue
            p = t[i - 1]; q = c[i - 1]
            t[i] = max(p, c[i] - a[i]) if c[i] > p and q > p else min(p, c[i] + a[i]) if c[i] < p and q < p else c[i] - a[i] if c[i] > p else c[i] + a[i]
            if i > n: sig[i] = 1 if c[i] > t[i] and q <= p else -1 if c[i] < t[i] and q >= p else 0
        H._c["s03 ut"] = sig
    return H._c["s03 ut"]


@strat("SC-306", "UT Bot signal with a close beyond the 10 EMA, 3 minutes, out within half an hour", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, most=20.0),
       notes="3-minute NIFTY candles with the UT Bot indicator and the 10 EMA. A buy signal on a candle that also closes above the 10 EMA buys the ATM call, a sell signal with a close below it buys the ATM put. If the signal candle closes on "
             "the wrong side of the average, the trade waits for the first candle that closes beyond it. The stop is the end of the signal candle, the target twice the risk, and after 30 minutes the trade is closed anyway. Signals count "
             "from the open to 10:00 and from 11:30 to 14:45. If the first trade of the day wins, there is no second one.",
       filled="The indicator's settings are not named: the usual ones, key value 1 and ATR 10. The wait for the average lasts until the opposite signal, at most 5 candles. The trader speaks of stops of 15 to 20 points and shows smaller ones: "
              "10 to 20 NIFTY points. The trader allows two trades a day.")
def _(D, Q):
    H = P.hist(D, 3); u, e = _ut(H), H.ind("ema", 10); out = []; s = q = 0
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i])
        if u[i]: s, q = int(u[i]), i
        if not s: continue
        if i - q > 5: s = 0; continue
        if s * (H.c[i] - e[i]) > 0:
            if m >= T("09:20") and (m < T("10:00") or m >= T("11:30")):
                out.append(I(D, s, m, P.stop_by(D, s, m, H.l[q] if s > 0 else H.h[q], most=Q["most"]), rr=Q["rr_t"], hold_min=30, max_wins=1, tag="UT Bot and the 10 EMA agree"))
            s = 0
    return out


# ------------------------------------------------------------------------------------------------------ SC-307   ci5ClriXjxU
@strat("SC-307", "Strong reversal candle far away from the 9 EMA, ridden back to the average", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", far=.75, body=.5, size=.7),
       notes="5-minute NIFTY candles with the 9 EMA. A strong red candle that stands well above the average is a sign that NIFTY will fall back to it: when the very next candle goes below its low, the ATM put is bought. A strong green candle "
             "well below the average buys the ATM call when the next candle goes above its high. If the next candle does not go there, there is no trade. The stop is at the nearest high (low for a call). Two lots: one is sold when "
             "NIFTY reaches the 9 EMA, the other when a candle of the other colour comes back to the average.",
       filled="'Far away' and 'strong' have no numbers in the video: the candle does not touch the average and closes at least 0.75 of an average candle from it, its body is at least half of its height and it is at least 0.7 of an average candle "
              "tall. The nearest high or low is that of the signal candle and the one before it, 10 to 40 NIFTY points away. The first target is the average as it stands on the signal candle. The trader uses it on Bank Nifty "
              "only and says it works nowhere else; here it is played on NIFTY. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); out = []; up, dn = H.c > H.o, H.c < H.o
    for i in H.today("09:20", "14:40"):
        s = P.color(H, i); w = H.atr(i)
        if not s or P.body(H, i) < Q["body"] * P.rng(H, i) or P.rng(H, i) < Q["size"] * w: continue
        near = e[i] - H.h[i] if s > 0 else H.l[i] - e[i]                                 # a green candle wholly below, a red one wholly above
        if not near > 0 or s * (e[i] - H.c[i]) < Q["far"] * w: continue
        lev = H.h[i] if s > 0 else H.l[i]; m0 = int(H.m[i])
        for m in range(m0 + 1, min(m0 + 5, 374) + 1):
            if not (D.H[m] > lev if s > 0 else D.L[m] < lev): continue
            if s * (e[i] - D.Cf[m]) > 0:
                far = min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])
                back = _ends(H, dn & (H.l <= e)) if s > 0 else _ends(H, up & (H.h >= e)); back[:m0 + 6] = False
                reach = [q for q in range(H.off, H.off + H.n) if int(H.m[q]) > m0 and np.isfinite(H.c[q]) and s * ((H.h[q] if s > 0 else H.l[q]) - e[q]) >= 0]
                back[:int(H.m[reach[0]]) + 1 if reach else 375] = False                   # it must have been at the average first
                out.append(I(D, s, m, P.stop_by(D, s, m, far), tgt=float(e[i]), itgt2=None, sig=back, tag="strong candle far from the 9 EMA"))
            break
    return out


# ------------------------------------------------------------------------------------------------------ SC-308   bwe2olO-Hhs
@strat("SC-308", "10 EMA, 20 EMA and VWAP in order, pullback candle on 1 minute, mornings only", "buy",
       P=dict(maxn=2, t0="09:20", t1="11:30", rr_t=2.0, most=40.0),
       notes="1-minute NIFTY candles. When the 10 EMA is above the 20 EMA and both are above VWAP, a pullback is awaited: a candle dips to the 20 EMA or VWAP and turns up again as a hammer or a bullish engulfing candle, closing above the 20 EMA. The ATM "
             "call is bought. With the lines in the opposite order, a rise to them that turns down again buys the ATM put. The stop is always behind VWAP, the target twice the risk; once the trade is ahead by as much as the risk, the stop goes to the entry "
             "price. New trades only until 11:30, as VWAP goes flat after that.",
       filled="NIFTY itself has no traded volume, so VWAP here is the day's average price with equal weight for every minute. The trader shows it on the Sensex and says that it suits NIFTY too. The stop is at least 10 NIFTY points; when VWAP is more than 40 points "
              "away the trade is skipped, because the trader wants the entry close to VWAP. The trader names 1:2 to 1:4: 1:2 is used. The moment for moving the stop is not stated. The strike is not stated: ATM. The trader "
              "advises two trades a day. Using it again at 14:00 is mentioned but not advised: left out.")
def _(D, Q):
    H = P.hist(D, 1, 2); a, b, v = H.ind("ema", 10), H.ind("ema", 20), H.ind("vwap"); out = []; last = -9
    for i in H.today("09:20", "11:30"):
        s = 1 if a[i] > b[i] > v[i] else -1 if a[i] < b[i] < v[i] else 0
        if not s or i - last < 3 or not s * (H.c[i] - b[i]) > 0: continue
        near = min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])
        if s * (near - b[i]) > .0001 * b[i] or not (P.pin(H, i) == s or P.engulf(H, i) == s): continue
        m = int(H.m[i]); far = min(v[i], near) if s > 0 else max(v[i], near)
        if s * (H.c[i] - far) + 1 > Q["most"]: continue
        last = i; out.append(I(D, s, m, P.stop_by(D, s, m, far, most=Q["most"]), rr=Q["rr_t"], ibe=1.0, tag="pullback in the order 10, 20, VWAP"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-309   ldDvzdX0fmU
@strat("SC-309", "20 EMA scalper signal confirmed by the Supertrend, no trade between its two lines", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="3-minute NIFTY candles. The scalper indicator gives a buy sign when a rising close crosses above the 20 EMA and a sell sign when a falling close crosses below it. The Supertrend must confirm: the ATM call is bought at the first candle "
             "on which the last sign is a buy, NIFTY is above the 20 EMA and the Supertrend is green; the ATM put on the mirror. When NIFTY lies between the Supertrend's present line and its last line of the other colour, the "
             "market is sideways and nothing is traded. The stop is the lowest low of the last 8 candles (highest high for a put), the target twice the risk; a turn of the Supertrend closes the trade at once.",
       filled="The free indicator is rebuilt from its known open rule: crossing of the 20 EMA, with the extremes of the last 8 candles as its levels. The Supertrend's settings are not named: 10 and 3. The video shows it on Bitcoin and names 1, 3 "
              "and 5 minutes: 3 is used. " + NOOPT + "It leaves the ratio open: 1:2. The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); e = H.ind("ema", 20); line, d = H.ind("st", 10, 3.0); out = []; ex = {1: _ends(H, d < 0), -1: _ends(H, d > 0)}
    sign = 0; used = True; other = {1: NAN, -1: NAN}                                    # other[s]: the Supertrend's last line of colour s
    c, e, d, line = H.c.tolist(), e.tolist(), d.tolist(), line.tolist()
    for i in range(max(H.off - 60, 1), H.off + H.n):
        if c[i] != c[i]: continue
        if line[i] == line[i] and d[i]: other[1 if d[i] > 0 else -1] = line[i]
        x = 1 if c[i] > e[i] and c[i - 1] <= e[i - 1] and c[i] > c[i - 1] else -1 if c[i] < e[i] and c[i - 1] >= e[i - 1] and c[i] < c[i - 1] else 0
        if x: sign, used = x, False
        s, m = sign, int(H.m[i])
        if i < H.off or used or not s or not s * (c[i] - e[i]) > 0 or not s * d[i] > 0 or s * (c[i] - other[-s]) <= 0: continue
        used = True
        if T("09:20") <= m <= T("14:45"):
            L = slice(max(i - 7, 0), i + 1); lev = float(np.nanmin(H.l[L]) if s > 0 else np.nanmax(H.h[L]))
            out.append(I(D, s, m, P.stop_by(D, s, m, lev), rr=Q["rr_t"], sig=ex[s], tag="20 EMA sign and Supertrend agree"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-310   mMVMgOlU97A
@strat("SC-310", "Higher low, then the last swing high breaks, 3 minutes; retest entry if the risk is big", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, big=25.0),
       notes="3-minute NIFTY candles without any indicator, only highs and lows. When NIFTY has made a higher low and a candle then closes above the last swing high, the ATM call is bought; after a lower high, a close below the last swing low buys the ATM put. The "
             "stop is the other end of the breakout candle, the target twice the risk. If that stop is too far away, the breakout is not bought: the trade waits until NIFTY comes back to the broken level and turns there.",
       filled="A swing high or low is a candle that stands out from the two before and the two after it. 'Too far' has no number in the video: more than 25 NIFTY points. The retest must come within 10 candles, before a close back through the level, and its stop is "
              "beyond the retest candle. The stop is kept between 10 and 40 NIFTY points. " + NOOPT + "The trader's second idea, turns at support and resistance in a wide sideways market, is left out, as its lines are drawn by hand. The trader says that most trades "
              "are over within 30 minutes, which is not used as a rule. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            lev = P.bos(H, i, s)
            if lev is None: continue
            L = P.last_swings(H, i, -s, 2)
            if len(L) < 2 or not s * (L[0][1] - L[1][1]) > 0: continue
            end = H.l[i] if s > 0 else H.h[i]; j = i; tag = "swing broken in the trend"
            if s * (H.c[i] - end) + 1 > Q["big"]:
                j = P.retest_at(H, lev, s, i, last=10); tag = "back at the broken swing"
                if j is None: continue
                end = H.l[j] if s > 0 else H.h[j]
            m = int(H.m[j])
            if m <= T("14:45"): out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], tag=tag))
    return sorted(out, key=lambda x: x["m"])
