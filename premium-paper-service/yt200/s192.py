"""Coder 192: R2-031, R2-038, R2-044, R2-074, R2-081, R2-116, R2-122, R2-155, R2-158 (nine videos: MACD with RSI, two Supertrends, gap and order block
returns, EMA re-entries, stacked averages, the 12:15 candle, the opening range, the VWAP failure). NIFTY options are only bought, everything is closed
the same day."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, sig_from, candle, first_break, vwap_arr, by_delta


# ------------------------------------------------------------------------------------------------------ helpers
def _order(out): return sorted(out, key=lambda x: x["m"])


def _far(H, i, s): return float(H.l[i] if s > 0 else H.h[i])                  # the end of candle i behind which the stop of a call (1) / put (-1) belongs


def _big(H, i, k): a = H.atr(i - 1); return a == a and P.rng(H, i) > k * a     # a very big candle: over k times the average of the 14 before


# ------------------------------------------------------------------------------------------------------ MACD, Supertrend, averages
@strat("R2-031", "MACD cross with RSI in its 50-80 or 20-50 zone, booked at the next level", "buy", P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="On 15-minute NIFTY candles with MACD (12, 26, 9) and RSI (14): when the MACD line crosses above its signal line while RSI is between 50 and 80 "
             "and the candle is green, the ATM call of this week is bought. When it crosses below the signal line while RSI is between 20 and 50 and the "
             "candle is red, the ATM put is bought. The stop is just beyond that candle, 10 to 40 NIFTY points away; once the trade is ahead by the size of "
             "the stop, the stop follows the price at that distance. The target is the next support or resistance line at least as far away as the stop.",
       filled="The video is titled option buying but shows only shares (SBI, BEL, HAL): played on NIFTY with the ATM option of this week. It allows 5 or 15 "
              "minutes; all its examples are on 15. It calls a stop and a trailing stop compulsory without giving a level: beyond the cross candle, then "
              "following at the distance of the first stop. Its lines are drawn by hand from past prices: here yesterday's high, low and close, today's open "
              "and first range and the 15-minute turning points of the last days; with no such line ahead the target is 2 x the risk. Volume is on its chart "
              "without a rule, so it is left out. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15, 6); a, b, _h = H.ind("macd", 12, 26, 9); r = H.ind("rsi", 14); out = []
    for i in H.today("09:20", "14:45"):
        s = P.cross(a, b, i)
        if not s or P.color(H, i) != s or not (50 < r[i] < 80 if s > 0 else 20 < r[i] < 50): continue
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, _far(H, i, s)); k = abs(c - st)
        L = [x for x in P.sr(D, m, rounds=False) if s * (x - c) >= k]; tg = (min(L) if s > 0 else max(L)) if L else c + 2 * s * k
        out.append(I(D, s, m, st, tgt=tg, itrail=(k, k), tag="MACD cross, RSI in its zone"))
    return out


@strat("R2-038", "Supertrend 10/2 and 10/4 turn together with RSI beyond 60 or 40, 3-minute", "buy", P=dict(maxn=2, t0="09:20", t1="14:45", big=1.8),
       notes="On 3-minute NIFTY candles with two Supertrends (10, 2 and 10, 4) and RSI (14): at the candle that leaves both Supertrends green while RSI is above "
             "60, the ATM call of this week is bought; at the candle that leaves both red while RSI is below 40, the ATM put. The stop is the low (for a put "
             "the high) of the candle before the entry candle; if the entry candle is very big, its own low (high). The target is twice the risk. The day's "
             "first candle and the time after 14:45 are not traded.",
       filled="The video shows a share: played on NIFTY. The captions garble the RSI level of the buy: its band is set at sixty and the sell example reads 32, "
              "'below 40', so 60 and 40 are used; the length of the RSI is not stated: 14. 'Very big' is over 1.8 times the average candle. The stop is kept at "
              "least 10 NIFTY points away. 'Not near 3 pm' is played as no entry after 14:45. The video names no option: the ATM option of this week is "
              "bought. Two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 4); d1, d2 = H.ind("st", 10, 2)[1], H.ind("st", 10, 4)[1]; r = H.ind("rsi", 14); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if d1[i] > 0 and d2[i] > 0 else -1 if d1[i] < 0 and d2[i] < 0 else 0
        if not s or (d1[i - 1] == s and d2[i - 1] == s) or not (r[i] > 60 if s > 0 else r[i] < 40): continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, _far(H, i if _big(H, i, Q["big"]) else i - 1, s), 10, 200)
        out.append(I(D, s, m, st, rr=2, tag="both Supertrends turned"))
    return out


@strat("R2-116", "9 EMA, 21 EMA and VWAP in order with RSI 60, held until the EMAs touch", "buy", P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="On 5-minute NIFTY candles: when the 9 EMA is above the 21 EMA, the 21 EMA above VWAP and RSI (14) at 60 or more, the ATM call of this week is "
             "bought as that candle closes. When VWAP is on top, the 21 EMA below it, the 9 EMA lowest and RSI below 50, the ATM put is bought. There is no "
             "fixed stop or target: the trade ends when the 9 EMA comes back and touches the 21 EMA, at the latest at 15:15.",
       filled="The video trades shares: played on NIFTY with the ATM option of this week. NIFTY has no volume, so its VWAP is the day's average price. The RSI "
              "level of the sell side is garbled in the captions ('550'): 50 is used (its example reads 30.86). Booking early at an RSI extreme is offered as a "
              "choice with garbled levels and is left out. A new entry needs the order of the lines or the RSI to have failed in between. The RSI length, "
              "hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 5); a, b, r = H.ind("ema", 9), H.ind("ema", 21), H.ind("rsi", 14); v = vwap_arr(D); n0, n1 = H.off, H.off + H.n; out = []; was = 0
    with np.errstate(invalid="ignore"): meet = {s: sig_from(D, 5, s * (a[n0:n1] - b[n0:n1]) <= 0) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); s = 1 if a[i] > b[i] > v[m] and r[i] >= 60 else -1 if a[i] < b[i] < v[m] and r[i] < 50 else 0
        if s and s != was: out.append(I(D, s, m, sig=meet[s], tag="lines in order, RSI agrees"))
        was = s
    return out


# ------------------------------------------------------------------------------------------------------ marked ranges
@strat("R2-122", "Break of the 12:15 to 12:45 candle, ATM option, 15 points", "buy", P=dict(maxn=1, t0="12:45", t1="14:45", pts=15.0),
       notes="The high and low of NIFTY's 30-minute candle from 12:15 to 12:45 are marked. The first 5-minute candle after 12:45 that closes above the high buys "
             "the ATM call of this week, the first that closes below the low buys the ATM put. The stop is the low (for a put the high) of the candle before "
             "the entry candle. The target is 15 points on the option. One trade a day: after a stop the next try is the next day.",
       filled="The video trades Bank Nifty options with a target of 30 to 35 points and a stop it expects at 25 to 35: for NIFTY (Bank Nifty stands about 2.2 times "
              "as high) the target is 15 points, and the stop taken from the candle is kept between 10 and 40 NIFTY points. Whether the 5-minute candle has to "
              "close beyond the line is not said: it has to. The put's stop is the mirror. Trailing 'if you know how' and the warnings about sideways "
              "days and news come without a rule and are left out. The last entry at 14:45 is ours.")
def _(D, Q):
    C = candle(D, "12:15", 30)
    if C is None: return []
    x = first_break(D, C["h"], C["l"], "12:45", "14:45", tf=5)
    if x is None: return []
    s, m = x; H = P.hist(D, 5, 5); return [I(D, s, m, P.stop_by(D, s, m, _far(H, P.at(H, m) - 1, s)), ptgt_pts=Q["pts"], tag="12:15 candle broken")]


@strat("R2-155", "First 15-minute range broken, 1:2, out when the Supertrend turns", "buy", P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="NIFTY's high and low from 9:15 to 9:30 are marked. The moment NIFTY trades above the high, the ATM call of this week is bought; the moment it trades "
             "below the low, the ATM put. The stop is the other end of that range, the target is twice the size of the range beyond the broken line. The trade "
             "also ends when a 15-minute candle turns the Supertrend (10, 3) against it. Each side is taken at most once a day.",
       filled="The video trades shares chosen with a scanner or by a move of 2% to 3% the day before: here only NIFTY is traded, so that choice is left out. It "
              "offers 1:1.5 as the safer target and 1:2 as the full one: 1:2 is used. The Supertrend trail is offered as a choice and is used. The video names no "
              "option, no last entry and no closing time: the ATM option of this week, entries until 14:45, out at 15:15.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); H = P.hist(D, 15, 5); d = H.ind("st", 10, 3)[1]; k = np.arange(H.off, H.off + H.n); out = []
    for s in (1, -1):
        x = first_break(D, hi, lo, "09:30", "14:45", mode="touch", side=s)
        if x is None: continue
        out.append(I(D, s, x[1], lo if s > 0 else hi, rr=2, ref=hi if s > 0 else lo, sig=sig_from(D, 15, (d[k] == -s) & (d[k - 1] == s)),
                     tag="first range broken upward" if s > 0 else "first range broken downward"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ returns into a running trend, failures at VWAP
@strat("R2-074", "9/21 EMA re-entry in a running trend, pullback candle broken in time", "buy", P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="On 3-minute NIFTY candles while the 9 EMA is above the 21 EMA: a red candle that reaches the 9 EMA is the pullback candle, a newer one replaces it. "
             "If one of the next two candles is green and closes above that candle's high and above the 9 EMA, the ATM call of this week is bought. In a falling "
             "trend a green candle broken by a red one buys the ATM put. The first such signal after a cross is the original entry and is not taken: only the "
             "later ones, the re-entries, are. The stop is the previous swing point, 40 to 80 NIFTY points away, the target twice the stop.",
       filled="The video draws on Bitcoin and names no chart time, no option and no NIFTY points. The same trader's lesson of this series for the Indian market "
              "works on 3-minute NIFTY with the ATM option and a stop of 40 to 80 points: that is used here. 'Two or three candles at most' is read as the "
              "pullback candle and the two after it. The pullback candle may also lie wholly beyond the averages, as in the video's sell example. A break that "
              "closes on the wrong side of the 9 EMA cancels its pullback candle. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 3); e = H.ind("ema", 9).tolist(); f = H.ind("ema", 21).tolist(); o, h, l, c = (getattr(H, z).tolist() for z in "ohlc")
    out = []; s = n = 0; p = None; t0, t1 = T("09:20"), T("14:45")
    for i in range(1, len(c)):
        if not (c[i] == c[i] and e[i] == e[i] and f[i] == f[i]): continue
        d = 1 if e[i] > f[i] else -1 if e[i] < f[i] else s
        if d != s: s, n, p = d, 0, None; continue                                                                   # the averages crossed: a new trend
        k = 1 if c[i] > o[i] else -1 if c[i] < o[i] else 0
        if k == -s and (l[i] <= e[i] if s > 0 else h[i] >= e[i]): p = i
        elif k == s and p is not None and i - p <= 2 and s * (c[i] - (h[p] if s > 0 else l[p])) > 0:
            if s * (c[i] - e[i]) > 0:
                n += 1; m = int(H.m[i])
                if n > 1 and i >= H.off and t0 <= m <= t1:
                    lv = [l[p] if s > 0 else h[p]] + [x[1] for x in P.last_swings(H, i, -s, 1)]
                    out.append(I(D, s, m, P.stop_by(D, s, m, min(lv) if s > 0 else max(lv), 40, 80), rr=2, tag="re-entry after a pullback candle"))
            p = None
    return out


@strat("R2-158", "VWAP failure after a run-up, confirmed by a 10 EMA close, 5-minute", "buy", P=dict(maxn=3, t0="09:20", t1="14:00", near=1.0, big=1.8, most=.005),
       notes="On 5-minute NIFTY candles, while VWAP and the 10 EMA lie close together: after a day that rose, or a gap up, the ATM put of this week is bought when a "
             "candle closes below both, or when the 10 EMA crosses below VWAP with the price under both. The ATM call is bought the other way round, when a candle "
             "closes above both or the 10 EMA crosses above VWAP; neither is taken against the majority of the NIFTY 50 shares. The put's stop is just above the "
             "candle that broke VWAP, the call's just below the candle that broke the 10 EMA. The target is yesterday's VWAP or yesterday's or today's low (high) "
             "if it lies 1 to 3 x the risk away, else 2 x the risk. Once the trade is ahead by the risk, a close back across the 10 EMA ends it.",
       filled="The video trades shares from a watch list or a screener, mostly short: played on NIFTY with the ATM option of this week, and NIFTY's VWAP is the "
              "day's average price. 'Close together' is within one average candle; very large candles (over 1.8 times the average) and dojis are skipped; after a "
              "run-up an open below the middle of yesterday's range is skipped, as taught. The call needs no earlier fall, as in the video's buy example. "
              "The stop gets a tenth more room ('20, put 22'), at least 10 points; the 2% of a share that is too much is 0.5% on NIFTY. Up to three trades, "
              "9:20 to 14:00 (its golden and silver periods). A rejection at yesterday's high makes it better but is not needed: left out.")
def _(D, Q):
    H = P.hist(D, 5, 5); e = H.ind("ema", 10); v = np.full(len(H.c), np.nan); w = vwap_arr(D); v[H.off:] = np.where(np.isfinite(H.c[H.off:]), w[H.m[H.off:]], np.nan); out = []
    X = D.prev_minutes(1); y = (X[:, 1] + X[:, 2] + X[:, 3]) / 3; yv = float(np.nanmean(y)) if np.isfinite(y).any() else np.nan
    rose = D.PC > D.PO; fail = (rose or D.open > D.PC) and not (rose and D.open < (D.PH + D.PL) / 2)
    beyond = lambda j, s: j >= H.off and s * (H.c[j] - v[j]) > 0 and s * (H.c[j] - e[j]) > 0
    for i in H.today("09:20", "14:00"):
        s = 1 if beyond(i, 1) else -1 if beyond(i, -1) else 0
        if not s or (s < 0 and not fail): continue
        crossed = s * (e[i] - v[i]) > 0 and s * (e[i - 1] - v[i - 1]) <= 0
        if (beyond(i - 1, s) and not crossed) or abs(e[i] - v[i]) > Q["near"] * H.atr(i - 1) or P.doji(H, i) or _big(H, i, Q["big"]): continue
        m = int(H.m[i]); up, dn = D.breadth(m)
        if s * (up - dn) < 0: continue
        z = v if s < 0 else e; j = i
        while j > H.off and s * (H.c[j - 1] - z[j - 1]) > 0: j -= 1                                                   # the candle that broke VWAP (put) / the 10 EMA (call)
        c = float(D.Cf[m]); k = max(1.1 * s * (c - _far(H, j, s)), 10.0)
        if k > Q["most"] * c: continue
        L = [yv, D.PH, float(np.nanmax(D.H[:m + 1]))] if s > 0 else [yv, D.PL, float(np.nanmin(D.L[:m + 1]))]; L = [x for x in L if k <= s * (x - c) <= 3 * k]
        tg = (min(L) if s > 0 else max(L)) if L else c + 2 * s * k
        run = np.fmax.accumulate(D.H[m + 1:] - c if s > 0 else c - D.L[m + 1:]); back = np.zeros(375, bool)
        for q in range(i + 1, H.off + H.n):
            if s * (H.c[q] - e[q]) < 0 and run[H.m[q] - m - 1] >= k: back[H.m[q]] = True
        out.append(I(D, s, m, c - s * k, tgt=tg, sig=back, tag="below VWAP and the 10 EMA" if s < 0 else "above VWAP and the 10 EMA"))
    return out


# ------------------------------------------------------------------------------------------------------ order blocks and gaps: the first return
def _breaks(H):
    """for every candle: 1 / -1 when it is the first to close beyond the last confirmed swing high / low, else 0; and the direction of the last such break"""
    if "s192 breaks" not in H._c:
        n = len(H.c); b, d, x = [0] * n, [0] * n, 0
        for i in range(3, n):
            if H.c[i] == H.c[i]: b[i] = 1 if P.bos(H, i, 1) is not None else -1 if P.bos(H, i, -1) is not None else 0; x = b[i] or x
            d[i] = x
        H._c["s192 breaks"] = (b, d)
    return H._c["s192 breaks"]


def _return(D, H, s, near, line, q):
    """the first return to a zone that is known since candle q: the minute at which NIFTY reaches `line` in the same visit in which it first touches the zone's
    edge `near` (from above for s 1). None if the zone was touched on an earlier day, or left again before the line was reached"""
    e, L = (H.l, D.L) if s > 0 else (H.h, D.H); old = e[q + 1:H.off]
    if len(old) and ((old <= near) if s > 0 else (old >= near)).any(): return None
    a = int(H.m[q]) + 1 if q >= H.off else 0; hit = np.flatnonzero((L[a:] <= near) if s > 0 else (L[a:] >= near))
    if not len(hit): return None
    for m in range(a + int(hit[0]), 375):
        if s * (L[m] - line) <= 0: return m
        j = m // H.tf
        if (m + 1) % H.tf == 0 and j * H.tf > a + hit[0] and s * (e[H.off + j] - near) > 0: return None                # a whole candle clear of the zone: gone
    return None


def _waited(D, s, m, line, stop, **kw):
    """an order that waited at `line`: the risk runs from the line to the stop, the target is twice as far; [] if NIFTY has shot to the target already"""
    x = I(D, s, m, stop, rr=2, ref=line, **kw); return [x] if s * (x["itgt"] - D.Cf[m]) >= 2 else []


def _blocks(H, s):
    """order blocks to buy from (s 1) or sell from (-1): [(far end, near edge, index of the candle that makes it valid, index of the block candle)]"""
    o, h, l, c = (getattr(H, z).tolist() for z in "ohlc"); br = _breaks(H)[0]; n = len(c); out = []
    for b in range(15, n - 2):
        if not (l[b] < l[b - 1] if s > 0 else h[b] > h[b - 1]): continue                                                # it takes the end of the candle before it
        x = b + 1
        while x < min(b + 4, n - 1) and h[x] <= h[b] and l[x] >= l[b]: x += 1                                           # inside candles belong to it
        if x + 1 >= n or not s * (c[x] - o[x]) > 0 or not (l[x + 1] > h[b] if s > 0 else h[x + 1] < l[b]): continue     # the move away leaves a gap
        q = next((y for y in range(x, min(b + 13, n)) if br[y] == s), None)
        if q is None: continue
        q = max(q, x + 1); near, far = (h[b], l[b]) if s > 0 else (l[b], h[b])
        if any(l[y] <= near if s > 0 else h[y] >= near for y in range(x + 2, q + 1)): continue
        out.append((far, near, q, b))
    return out


@strat("R2-081", "First retest of an order block with sweep, gap and structure break", "buy", P=dict(maxn=2, t0="09:20", t1="14:45", big=1.8),
       notes="On 5-minute NIFTY candles, for a call: the order block is the last candle before a move up; it traded below the low of the candle before it, the move "
             "away left a gap (the third candle's low stays above the block's high) and a candle closed above the last swing high. While the last break of "
             "structure still points up and no candle has touched the block since, the first touch of its top buys the ATM call of this week; with a very big "
             "block the touch of its middle. The stop is just below the block, the target 2 x the risk. A block is used once. In a falling structure a block "
             "above the price buys the ATM put in the same way.",
       filled="The video shows FinNifty and names no target, no option and no hours: played on NIFTY with the ATM option of this week, 2 x the risk, 9:20 to 14:45, "
              "two trades a day. Blocks of the last five sessions count. The structure has to break within an hour of the block; up to three inside candles "
              "belong to it, its colour does not matter. 'Very big' is over 1.8 times the average candle. Of the three entries named (top, middle, bottom) the "
              "top is used, the bottom is often missed. The stop is at least 10 NIFTY points away. The false break it likes to see before the return is not "
              "needed there and is left out.")
def _(D, Q):
    H = P.hist(D, 5, 5); d = _breaks(H)[1]; out = []
    for s in (1, -1):
        for far, near, q, b in _blocks(H, s):
            line = (near + far) / 2 if abs(near - far) > Q["big"] * H.atr(b - 1) else near; m = _return(D, H, s, near, line, q)
            if m is None or d[P.at(H, m)] != s or not s * (D.Cf[m] - far) > 0: continue
            out += _waited(D, s, m, line, P.stop_by(D, s, m, far, 10, 200), tag="order block retest")
    return _order(out)


def _hour_trend(D):
    """the trend on the 1-hour chart up to yesterday's close: 1 / -1 / 0 (sideways). A swing counts once half of the move before it was given back; a close
    beyond the last swing high of a rising market confirms it, a close below the low it came from ends it"""
    H = P.hist(D, 60, 30); n = H.off
    if n < 20: return 0
    h, l, c = H.h[:n].tolist(), H.l[:n].tolist(), H.c[:n].tolist(); d, b, x, y, t, hold = 1, l[0], h[0], None, 0, None
    for i in range(1, n):
        far, near, z = (h[i], l[i], c[i]) if d > 0 else (l[i], h[i], c[i])
        if y is not None and d * (z - x) > 0: t, hold, b, x, y = (d if t != -d else 0), x, y, far, None               # break of structure
        elif d * (z - b) < 0: t, hold, d, b, x, y = (-d if t != d else 0), b, -d, x, near, None                       # change of character
        elif y is not None: y = min(y, near) if d > 0 else max(y, near)
        else:
            x = max(x, far) if d > 0 else min(x, far)
            if d * (near - (x + b) / 2) <= 0: y = near
        if t and hold is not None and t * (z - hold) < 0: t = 0
    return t


def _sweeps(H, s):
    """per candle: 2 if it took yesterday's or the day's low (s 1; high for -1) and closed back, 1 if it did so with one of the last three swing lows, else 0.
    Only levels nobody has traded beyond since they formed count: stops are taken once"""
    e, w = (H.l, np.fmin) if s > 0 else (H.h, np.fmax); n = len(e); out = [0] * n; run = np.nan
    ends = {int(q): float(w.reduce(e[H.day == q])) for q in np.unique(H.day[:H.off])}; back = lambda i, p: s * (e[i] - p) < 0 < s * (H.c[i] - p)
    for i in range(1, n):
        run = float(w(run, e[i - 1])) if H.day[i] == H.day[i - 1] else np.nan
        last = ends.get(int(H.day[i]) + 1, np.nan)
        if back(i, run) or (back(i, last) and not s * (run - last) < 0): out[i] = 2
        elif any(back(i, p) and s * (w.reduce(e[j + 1:i]) - p) >= 0 for j, p in P.last_swings(H, i - 1, -s, 3)): out[i] = 1
    return out


@strat("R2-044", "Fair value gap midline after a sweep and a structure break with a half pullback", "buy", P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", delta=.75),
       notes="The trend is read on NIFTY's 1-hour chart up to yesterday's close: rising favours calls, falling favours puts, a sideways market leaves both open. For a "
             "call, on 5-minute candles: NIFTY trades below an earlier low and closes back above it, then closes above the last swing high after a pullback of at "
             "least half the move before it, and that break leaves a fair value gap. On the first return into the gap a deep in-the-money call of this week is "
             "bought at the gap's middle line. The stop is a little below the gap, the target twice the stop; the put is the mirror. Against the 1-hour trend a "
             "trade is taken only after the sweep of yesterday's or the day's own low (high).",
       filled="The lows and highs where stops lie are marked by hand there: here the last three turning points, yesterday's and the day's low and high, as long as "
              "nobody has traded beyond them yet; the sweep comes at most two hours before the break. The gap is the one with the breaking candle as its second "
              "or third candle; gaps of the last five sessions count, one already entered is not used. Deep in the money is an option that moves about 0.75 for "
              "each NIFTY point (50 points give 35 to 40, as taught). 'A little' is 5 points, the stop at least 10. In a sideways market small targets and stops "
              "are asked for: the small gap gives both. In the first example the target is the gap's own size with an unclear multiple: 2 x the stop, as in the "
              "second, is used. The second example is a put in a rising week after the day's high was swept, hence the last sentence of the rule. The order "
              "block at the sweep is played by other strategies of this channel. Hours and two trades a day are ours.")
def _(D, Q):
    t = _hour_trend(D); H = P.hist(D, 5, 5); br = _breaks(H)[0]; n = len(H.c); out = []
    for s in (1, -1):
        e = H.l if s > 0 else H.h; w = _sweeps(H, s); ext = np.nanmin if s > 0 else np.nanmax
        for q in range(20, n):
            if br[q] != s: continue
            j = next((x for x in range(q, max(q - 25, 0), -1) if w[x] >= (2 if s == -t else 1)), None)
            if j is None or (j < q and s * (ext(e[j + 1:q + 1]) - e[j]) < 0): continue                                # no sweep, or its low did not hold
            a, top = P.last_swings(H, q - 1, s, 1)[0]; low = next((p for x, p in P.last_swings(H, q - 1, -s, 6) if x < a), None)
            if low is None or s * (top - ext(e[a + 1:q + 1])) < .5 * s * (top - low): continue                       # less than half given back: no valid break
            for z in (q, q + 1):
                if z >= n or not H.c[z] == H.c[z]: continue
                far, near = (float(H.h[z - 2]), float(H.l[z])) if s > 0 else (float(H.l[z - 2]), float(H.h[z]))
                if not s * (near - far) > 0: continue
                mid = (near + far) / 2; m = _return(D, H, s, near, mid, z)
                if m is None or not T("09:20") <= m <= T("14:45") or not s * (D.Cf[m] - far) > -5: continue
                K = by_delta(D, s, m, Q["delta"], 0, otm_only=False)
                if K is not None: out += _waited(D, s, m, mid, P.stop_by(D, s, m, far - 4 * s, 10, 200), K=K, e=0, oco=f"{s} {q - H.off}", tag="gap midline after a sweep")
    return _order(out)
