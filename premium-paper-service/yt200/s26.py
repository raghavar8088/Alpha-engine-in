"""Coder 26: R1-175 R1-213 R1-220 R1-251-1 R1-251-2 R1-251-3 R1-257 (NIFTY direction rules whose videos name no option: the ATM option is bought)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, vwap_arr


@strat("R1-175", "First 5-minute candle break with a full-body candle", "buy",
       P=dict(maxn=2, t0="09:20", t1="11:00", hold=20, full=.7),
       notes="5-minute NIFTY. The first candle of the day (9:15 to 9:20) is marked. When a later candle breaks out and closes above it, green and with a full "
             "body, the ATM call is bought at its close; a full red candle that closes below it buys the ATM put. The trader expects three to four more candles "
             "of the same colour, so the trade is closed after four candles (20 minutes). Stop: the other end of the first candle.",
       filled="The video names no option: the ATM option of this week is bought. How full the body must be is not said, only that hardly any wick is seen: here "
              "at least 70% of the candle's height. Where the stop goes is not said either, only that it stays at the same place for an early and a late entry: "
              "the other end of the first candle, at least 10 and at most 40 NIFTY points away. There is no price target, only the three to four candles. No "
              "entry after 11:00, because the trader says that someone who comes at 11 or later needs another setup. At most two trades a day. The early 'ambush' "
              "entry inside the first candle is left out: it has no exact rule, and they warn against it without practice. Their advice not to settle on a "
              "direction from the world markets beforehand is met by itself: only the candles count.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    if not np.isfinite(H.c[a]): return out
    for i in H.today("09:20", "11:00"):
        s = P.color(H, i)
        if not s or P.body(H, i) < Q["full"] * P.rng(H, i): continue
        lv, far = (H.h[a], H.l[a]) if s > 0 else (H.l[a], H.h[a])
        if s * (H.c[i] - lv) > 0 >= s * (H.c[i - 1] - lv):
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, far), tag="full candle out of the first one"))
    return out


# ------------------------------------------------------------------------------------------------------ opening range, three ways (one video)
def _side(H, i, hi, lo):
    """where candle i closed: 1 above the opening range, -1 below it, 0 inside"""
    return 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0


def _orb(D, H, i, s, tag):
    """the trade at the close of break candle i: stop beyond that candle, target 2 x the risk"""
    m = int(H.m[i]); return [I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2.0, tag=tag)]


@strat("R1-251-1", "60-minute opening range breakout, range over 0.5%, before 12", "buy",
       P=dict(maxn=1, t0="10:15", t1="11:55", wide=.005),
       notes="NIFTY's high and low of the first 60 minutes (9:15 to 10:15) make the range. Only days on which it is wider than 0.5% of the opening price count. "
             "The day's first breakout is traded if it comes before 12:00: a 5-minute candle that closes above the range buys the ATM call, one that closes below it the "
             "ATM put.",
       filled="The video names no option: the ATM option of this week is bought. It does not say whether a candle must close outside, only that the trade starts "
              "when the border breaks: here a 5-minute candle closes beyond it. Stop (beyond that candle, 10 to 40 NIFTY points), target (2 x the risk) and the "
              "exit at 15:15 at the latest are ours: the video gives none. One trade a day, the first breakout: a second one and the break of the other side are the "
              "video's two other methods (R1-251-2 and R1-251-3).")
def _(D, Q):
    hi, lo = P.first_range(D, 60)
    if not hi - lo > Q["wide"] * D.open: return []
    H = P.hist(D, 5)
    for i in H.today("10:15", "11:55"):
        s = _side(H, i, hi, lo)
        if s: return _orb(D, H, i, s, "60-minute range broken")
    return []


@strat("R1-251-2", "30-minute opening range second breakout after a return inside", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:45", narrow=.005, within=60),
       notes="NIFTY's high and low of the first 30 minutes (9:15 to 9:45) make the range; it may be at most 0.5% of the opening price. The first breakout is not "
             "traded. When the price then comes back into the range and breaks out a second time on the same side, within 60 minutes of the first breakout, the "
             "ATM call (above) or put (below) is bought.",
       filled="The video names no option: the ATM option of this week is bought. Whether candles must close is not said: breakout, return and second breakout are "
              "each read from the close of a 5-minute candle. If the price leaves the range on the other side in between, there is no trade (the video treats "
              "that as its reversal method). Stop (beyond the second breakout candle, 10 to 40 NIFTY points), target (2 x the risk) and the exit at 15:15 at the "
              "latest are ours: the video gives none. One trade a day, as there is only one first breakout.")
def _(D, Q):
    hi, lo = P.first_range(D, 30)
    if not hi - lo <= Q["narrow"] * D.open: return []
    H = P.hist(D, 5); first = None; back = False
    for i in H.today("09:45", "14:45"):
        s, m = _side(H, i, hi, lo), int(H.m[i])
        if first is None:
            if s: first = (s, m)
        elif m - first[1] > Q["within"] or s == -first[0]: return []
        elif not s: back = True
        elif back: return _orb(D, H, i, s, "second break of the 30-minute range")
    return []


@strat("R1-251-3", "5-minute opening range reversal: trade the break of the opposite side", "buy",
       P=dict(maxn=1, t0="09:20", t1="11:55"),
       notes="NIFTY's first 5 minutes (9:15 to 9:20) make the range. The first breakout is not traded. When it fails, the price crosses the whole range and a "
             "5-minute candle closes beyond the opposite side, that opposite break is taken: the ATM call above the range, the ATM put below it, only before 12:00.",
       filled="The video names no option: the ATM option of this week is bought. Whether candles must close is not said: both breaks are read from the close of a "
              "5-minute candle. Stop (beyond the candle of the opposite break, 10 to 40 NIFTY points), target (2 x the risk) and the exit at 15:15 at the latest are "
              "ours: the video gives none. One trade a day: the first failure of the first breakout.")
def _(D, Q):
    hi, lo = P.first_range(D, 5); H = P.hist(D, 5); first = 0
    for i in H.today("09:20", "11:55"):
        s = _side(H, i, hi, lo)
        if s and not first: first = s
        elif s == -first and s: return _orb(D, H, i, s, "first breakout failed, other side broken")
    return []


# ------------------------------------------------------------------------------------------------------ Bollinger and RSI, held for days
def _rsi_back(D, Q, pos, m):
    """out at the end of the 30-minute candle on which the RSI has come back through 60 (a call) or 40 (a put)"""
    if (m + 1) % 30: return None
    r = D.ind("rsi", 30, 14)[m // 30]
    return "RSI back through its line" if pos.s * (r - (60 if pos.s > 0 else 40)) < 0 else None


@strat("R1-213", "Bollinger band break with RSI 60/40 after a sideways pause", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="14:45", pause=3, flat=2.5), manage=_rsi_back,
       notes="30-minute NIFTY with Bollinger Bands (20, 2) and RSI. After a candle has closed above the upper band the price has to go sideways. If it is then still "
             "on the upper band's side with the RSI above 60, the ATM call is bought. The mirror buys the put: a close below the lower band, a sideways stretch, then "
             "the price on the lower band's side with the RSI below 40. It is a swing trade: held overnight until a 30-minute candle ends with the RSI back below 60 "
             "(above 40 for a put), at the latest until five sessions later. Stop: just beyond the sideways stretch.",
       filled="The video names no option: the ATM option is bought, of next week's expiry because the trade is held for days. The lengths are not stated: Bollinger "
              "20, RSI 14. 'Sideways' is ours: at least three candles since the last close beyond the band (two days back at most), together no higher than 2.5 average "
              "candles; so is 'on the band's side': a close nearer to that band than to the middle line. The stop is only said to be tight: at least 10 and at most "
              "40 NIFTY points away. No target is given: the exit follows the trader's chart, where the rise is counted up to the point at which the RSI fell below "
              "60. The limit of five sessions, the entry hours (9:20 to 14:45) and at most two entries a day are ours. The method is allowed on 15 and 5 minutes "
              "too; the 30-minute chart they show is used. Their remark that NIFTY was already oversold at a support on that day is a view of the day, not a rule, "
              "and is left out.")
def _(D, Q):
    H = P.hist(D, 30, 6); lo, mid, up = H.ind("bb", 20, 2.0); r = H.ind("rsi", 14); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        for s, band, line in ((1, up, 60), (-1, lo, 40)):
            if not (s * (r[i] - line) > 0 and s * (H.c[i] - (band[i] + mid[i]) / 2) > 0): continue
            b = next((j for j in range(i - 1, max(i - 27, 20), -1) if s * (H.c[j] - band[j]) > 0), None)          # the last close beyond the band before it
            if b is None or i - b <= Q["pause"] or (s, b) in used: continue
            hi, lw = float(H.h[b + 1:i].max()), float(H.l[b + 1:i].min())
            if not hi - lw <= Q["flat"] * H.atr(b): continue
            used.add((s, b)); m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, lw if s > 0 else hi), carry=5, tag="sideways after the band break, RSI holds"))
    return out


# ------------------------------------------------------------------------------------------------------ anchored VWAP
def _unit(D):
    """each minute's option volume (it stands in for NIFTY's) in units of that day's first five minutes, so that two days can be averaged together"""
    v = P.volume(D); b = float(v[:5].mean()); return v / b if b > 0 else np.ones(375)


def _anchors(o, h, l, c, a, gap, k=5):
    """tops (1) and bottoms (-1) to anchor at: turning points with k lower (higher) candles on each side, after two big candles in that direction among
    the ten up to them, or today's first one after a gap -> [(side, anchor candle, index it is known at)] in time order; today starts at index a"""
    g = h - l; S = np.concatenate([[0.0], np.cumsum(np.nan_to_num(g))]); avg = np.full(len(g), np.nan); avg[14:] = (S[14:-1] - S[:-15]) / 14; out = []
    for s, x in ((1, h), (-1, -l)):
        W = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); tops = np.flatnonzero((W[:, k] > W[:, :k].max(1)) & (W[:, k] >= W[:, k + 1:].max(1))) + k
        big = np.concatenate([[0], np.cumsum((g > 0) & (s * (c - o) >= .6 * g) & (g >= 1.5 * avg))]); first = next((q for q in tops if q >= a), None)
        for q in tops.tolist():
            if big[q + 1] - big[max(q - 9, 0)] >= 2 or (gap == s and q == first):
                js = [j for j in range(q - 2, q + 3) if s * (c[j] - o[j]) > 0]                 # a green candle at a top, a red one at a bottom
                out.append((s, max(js, key=lambda j: s * c[j]) if js else q, q + k))
    return sorted(out, key=lambda z: z[2])


@strat("R1-220", "Anchored VWAP from a swing high or low, pullback re-entry", "buy",
       P=dict(maxn=3, t0="09:20", t1="13:58", rr_t=2.0, hold_n=5),
       notes="1-minute NIFTY. After a gap at the open or a push of two or three big candles a VWAP is anchored at the top (on a green candle) or at the bottom (on a red "
             "one). While the price holds below such a line, the first rise that touches it and closes back below in a red candle buys the ATM put; while it holds "
             "above a line, a dip that touches it and closes back above in a green candle buys the ATM call. Stop just beyond the line. A new top or bottom gets a "
             "fresh line; yesterday's last ones still count in the morning. Nothing after 2 pm.",
       filled="The video names no option on NIFTY: the ATM option of this week is bought. NIFTY has no volume: the contracts traded in this week's options near the "
              "money weigh the average (each day's against its own first five minutes, so that yesterday's line can run on). Which top or bottom to take is left to the "
              "eye: here a turning point with five lower (higher) candles on each side, after two big candles (1.5 times the average height, mostly body) among the ten "
              "up to it, or the day's first one after a gap of more than 0.15%. 'Holds' means five candles in a row that do not touch the line. A line is used until "
              "the next such top (or bottom) has formed; the trader looks for a new one after every retest. The stop is at least 10 and at most 40 NIFTY points away; "
              "the target is not stated: 2 x the risk. From 9:20, at most three trades a day. The normal VWAP and the 10 / 20 averages are optional in the video and are "
              "left out, and so is the same method on an option's own chart.")
def _(D, Q):
    Y = D.prev_minutes(1); ok = np.isfinite(Y[:, 3]); a = int(ok.sum()); V = D.prev(1); k = Q["hold_n"]; out = []
    o, h, l, c = (np.concatenate([Y[ok, j], x]) for j, x in enumerate((D.O, D.H, D.L, D.C))); w = np.concatenate([_unit(V)[ok] if V is not None else np.ones(a), _unit(D)])
    tp = (h + l + c) / 3; f = np.isfinite(tp); A, W = (np.concatenate([[0.0], np.cumsum(np.where(f, z, 0.0))]) for z in (tp * w, w)); i0, i1 = a + T("09:20"), a + T("13:58")
    an = _anchors(o, h, l, c, a, P.gap_kind(D))
    for side in (1, -1):
        L = [z for z in an if z[0] == side]
        for (_s, j, known), nx in zip(L, [z[2] for z in L[1:]] + [len(c)]):
            b0, b1 = max(known + 1, i0), min(nx, i1)                          # this line is in use until the next top (bottom) is known
            if b0 > b1: continue
            ix = np.arange(max(b0 - k, j + 1), b1 + 1)
            with np.errstate(invalid="ignore", divide="ignore"): line = (A[ix + 1] - A[j]) / (W[ix + 1] - W[j])
            for s in (1, -1):
                near, clear = (l[ix], l[ix] > line) if s > 0 else (h[ix], h[ix] < line)
                hit = (s * (near - line) <= 0) & (s * (c[ix] - line) > 0) & (s * (c[ix] - o[ix]) > 0)
                for t in np.flatnonzero(hit):
                    if ix[t] < b0 or t < k or not clear[t - k:t].all(): continue
                    m = int(ix[t]) - a; lv = min(line[t], near[t]) if s > 0 else max(line[t], near[t])
                    out.append(I(D, s, m, P.stop_by(D, s, m, float(lv)), rr=Q["rr_t"], tag="dip to the anchored VWAP" if s > 0 else "rise to the anchored VWAP"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ put / call ratio
def _pcr(D, m):
    """contracts added since the open, puts against calls, at the money and three strikes on each side: 1 above 1, -1 below 1, 0 if both sides shrank"""
    dc, dp = P.oi_flow(D, m, None, 3)
    return 0 if max(dc, dp) <= 0 or dc == dp else 1 if dp > dc else -1


@strat("R1-257", "Intraday PCR above or below 1 with price action confirmation", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Every 15 minutes from 9:30: the contracts added since the open in puts are divided by those added in calls, at the strikes near the money. Above 1 "
             "is a buy signal, below 1 a sell signal. Only when NIFTY stands on the same side of its VWAP and a 15-minute candle closes in that direction too, the "
             "ATM call (above 1) or the ATM put (below 1) is bought. Closed the same day: the trader says the data says nothing about the next one.",
       filled="The video names no option: the ATM option of this week is bought. The ratio comes from a paid data page; it is rebuilt here from the recorded open "
              "interest, the change since the day's first reading at the money and three strikes on each side. NIFTY has no volume: the day's average price stands in "
              "for VWAP. The trader's own 'price action' is not defined: a 15-minute candle that closes green (red for the put). Stop (beyond that candle, 10 to 40 "
              "NIFTY points), target (2 x the risk), hours (9:30 to 14:45, out at 15:15) and at most two trades a day are ours: the video gives none. A second trade "
              "needs the ratio and VWAP to part first and then agree again.")
def _(D, Q):
    H = P.hist(D, 15, 1); vw = vwap_arr(D); out = []; done = 0
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); s = _pcr(D, m); s = s if s * (H.c[i] - vw[m]) > 0 else 0          # 0: the two readings do not agree
        if s != done: done = 0
        if not s or done or P.color(H, i) != s: continue
        done = s; out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="PCR, VWAP and the candle agree"))
    return out
