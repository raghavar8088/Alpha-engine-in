"""Coder 104: R2-317-1/2 (an option above Rs 100 bought after a 20% rise, two systems), R2-318-1/2 (expiry-day call and put bought together), R2-319-1..5, 7 (six
short chart methods: daily candle's prices, Fibonacci lines, retest of an old sideways area in two ways, a broken higher low, a flat RSI), R2-320 (highs broken one after
another while the sellers' volume fades)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, skip, T, I, buy_stop_intent, legs_intent


# ------------------------------------------------------------------------------------------------------ R2-317-1 and R2-317-2
def _steps(D, Q, pos, m):
    """the stop goes up by `lift` of the buying price for every `step` of it that the option has gained; sold when a minute ends at or under the raised stop"""
    x, p = pos.legs[0], pos.price(0, m)
    if p != p: return None
    k = int((max(x["hi"], p) / x["in"] - 1) / Q["step"] + 1e-9)
    return "trailing stop" if k > 0 and p <= x["in"] * (1 - Q["sl"] + Q["lift"] * k) else None


def _risen(D, Q, **kw):
    """the call and the put nearest above Rs 100 at the start time, each bought when it trades `rise` above its price then"""
    m = T(Q["at"]) - 1; out = []
    if D.upto < m: return out
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0, lo=Q["prem"])
        if K is None: continue
        lv = round(float(D.opt(s, K, 0)["cf"][m]) * (1 + Q["rise"]), 2)
        out.append(buy_stop_intent(s, m, K, 0, lv, Q["last"], pstop_x=Q["sl"], overlap=True, tag=f"{'call' if s > 0 else 'put'} up 20% from its {Q['at']} price", **kw))
    return out


@strat("R2-317-1", "9:30 option nearest above Rs 100, bought after a 20% rise, out at 2 pm", "buy",
       P=dict(strike="sig", maxn=2, tx="14:00", at="09:30", last="13:30", prem=100.0, rise=.20, sl=.20, step=.10, lift=.05), manage=_steps,
       notes="Only the option's own price counts; NIFTY's chart, supports and open interest are not looked at. At 9:30 the call and the put whose premium is the nearest above Rs 100 are chosen and their prices "
             "noted. An option is bought only when it has risen 20% from there; call and put are two separate trades, at most one of each a day. The stop is 20% under the price paid and goes up by 5% of that "
             "price for every 10% the option gains. There is no target: what is still open is sold at 2 pm, because the trader sees many reversals after that hour. It is played on every weekday.",
       filled="The video trades Bank Nifty: played on NIFTY's weekly options with the same premium of Rs 100; all other numbers are percentages. Of the stops named (20, 25 or 30%) the first is used, as in the "
              "trader's own test. Not said: whether the second option is still bought after the first (each side trades once, as the two legs of such a system run on their own), the expiry (this week's) and "
              "a last entry (1:30 pm, half an hour before the exit). The option's price is recorded once a minute, so the raised stop is looked at at the end of each minute; the first stop works at its price.")
def _(D, Q): return _risen(D, Q)


@strat("R2-317-2", "11:00 option nearest above Rs 100, bought after a 20% rise, 100% target", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", at="11:00", last="14:45", prem=100.0, rise=.20, sl=.20, tp=1.0, step=.20, lift=.20), manage=_steps,
       notes="The second system of the same trader, made to run beside the 9:30 one. At 11:00 the call and the put whose premium is the nearest above Rs 100 are chosen and their prices noted. An option is bought "
             "only when it has risen 20% from there; call and put are two separate trades, at most one of each a day. The stop is 20% under the price paid and goes up by 20% of that price for every 20% the "
             "option gains, so the first step puts it at cost. The target is a gain of 100%; what is still open is sold at 3:15 pm.",
       filled="The video trades Bank Nifty: played on NIFTY's weekly options with the same premium of Rs 100. The 20% rise is said for the first system and not repeated here; the trader calls this one similar and "
              "names only what was changed (hours, target, trailing stop). The target is heard as '100 Target on the premium' and read as 100%, like the stop. Whether the second option is still bought after the "
              "first is not said: each side trades once. This week's expiry and the last entry at 14:45 are ours. The raised stop is looked at at the end of each minute, the first stop and the target "
              "work at their price.")
def _(D, Q): return _risen(D, Q, ptgt_x=Q["tp"])


# ------------------------------------------------------------------------------------------------------ R2-318-1 and R2-318-2
def _pair(D, Q, far):
    """the first time that the last n 5-minute candles of today lie in a narrow range: call and put, `far` points out of the money, bought together"""
    H = P.hist(D, 5); n = int(Q["n"])
    for i in H.today("09:20", "14:45"):
        if i + 1 - n < H.off or P.box(H, i + 1, n, Q["wide"]) is None: continue
        m = int(H.m[i]); K = [P.strike(D, s, m, far, px=D.atm(m)) for s in (1, -1)]
        if None not in K: return [legs_intent(m, [(1, K[0], 1), (-1, K[1], 1)], comb_tgt=Q["win"], tag="sideways on the expiry day: call and put together")]
    return []


@strat("R2-318-1", "Expiry-day long straddle: ATM call and put bought together in a quiet stretch", "buy",
       P=dict(days="exp_only", maxn=1, t0="09:20", t1="14:45", n=6, wide=2.5, win=2 / 3),
       notes="Only on the expiry day, when premiums are small. NIFTY has moved sideways for half an hour: a move is expected, but not to which side. The at-the-money call and the at-the-money put of the same "
             "strike and expiry are then bought together, one lot each. Both are always sold together, never one alone: when the pair is worth two thirds more than was paid, else at 3:15 pm. There is no stop, "
             "as none is taught: the most that can be lost is the money paid. At most one trade a week by nature.",
       filled="The video trades Bank Nifty: played on NIFTY. The trader buys when they feel that a move of about 100 Bank Nifty points (about 45 of NIFTY) is near; on the chart shown that is a sideways stretch "
              "after a big move. Here it is the first time that six 5-minute candles lie within 2.5 average candles, up to 14:45. When to sell is not said, only that both go together: the target is the profit "
              "of the trader's own sum (200 on a cost of 300). The other occasions named are left out: for an event or news there is no calendar in the data, and NIFTY is nearly always near some support or "
              "resistance. So is buying two or three days before the expiry and holding: nothing is kept overnight.")
def _(D, Q): return _pair(D, Q, 0)


@strat("R2-318-2", "Expiry-day long strangle: call and put 250 points away bought together", "buy",
       P=dict(days="exp_only", maxn=1, t0="09:20", t1="14:45", n=6, wide=2.5, win=2 / 3, far=250),
       notes="The same view as for the straddle, but a very big move is hoped for, so both options are bought away from the price: on the expiry day, once NIFTY has moved sideways for half an hour, the call 250 "
             "points above and the put 250 points below it, one lot each. They cost very little and are worth something only if NIFTY runs. Both are sold together when the pair is worth two thirds more than "
             "was paid, else at 3:15 pm. No stop is taught: the most that can be lost is the money paid. At most one trade a week by nature.",
       filled="The video trades Bank Nifty: played on NIFTY. In the example the call lies 400 or 600 points above and the put 600 below; divided by 2.2 that is 180 to 270 NIFTY points: 250 on both sides. The "
              "moment (six 5-minute candles within 2.5 average candles, up to 14:45) stands for the trader's feeling that a big move is near. When to sell is not said, only that both go together: two "
              "thirds of the cost, the profit of the trader's sum for the straddle. Events, news and holding over several days are left out, as there.")
def _(D, Q): return _pair(D, Q, Q["far"])


# ------------------------------------------------------------------------------------------------------ R2-319: what its methods share
def _merge(L, tol=.0006):
    """lines closer together than tol count as one (their middle)"""
    out = []
    for x in sorted(float(v) for v in L if v == v):
        if out and x - out[-1][-1] <= tol * x: out[-1].append(x)
        else: out.append([x])
    return [float(np.mean(g)) for g in out]


def _go(D, s, m, near, lines, rr, tag):
    """buy in direction s: stop beyond `near` (10 to 40 points), target the next line that is at least the risk away, else rr times the risk"""
    st = P.stop_by(D, s, m, near); c = float(D.Cf[m]); r = abs(c - st); x = [v for v in lines if s * (v - c) >= r]
    return I(D, s, m, st, tgt=(min(x) if s > 0 else max(x)) if x else c + s * rr * r, tag=tag)


# ------------------------------------------------------------------------------------------------------ R2-319-1
@strat("R2-319-1", "Open, high, low and close of yesterday's candle as levels, from line to line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Four lines are drawn at the open, high, low and close of yesterday's daily candle; the trade is taken on 5-minute NIFTY. Price comes down to a line and a candle closes back above it in green (or "
             "with a long wick below): the at-the-money call is bought. Price comes up to a line and is turned down: the put. When a line that has already turned the price back today is broken by a closing "
             "candle, the trade goes with the break. NIFTY is expected to travel from one line to the next, so the next line is the target. Two trades a day at most.",
       filled="The trader only shows that price turns at these lines or breaks them and runs on to the next: no entry candle, stop, target or strike is given. The entry is the close of the 5-minute candle; the stop "
              "lies beyond the line and the candle, 10 to 40 NIFTY points away; the next line must be at least the risk away, without one the target is twice the risk. Lines within 0.06% of each other count as "
              "one. Which daily candle to take is not said: the last finished one. ATM of this week, 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); L = _merge(D.daily(1)); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i])
        for lv in L:
            s = 1 if H.c[i - 1] > lv else -1                                  # the side the price comes from
            if P.rejection(H, i, lv, s): d, tag = s, f"turned at yesterday's line {lv:.0f}"
            elif s * (H.c[i] - lv) < 0 and any(P.rejection(H, q, lv, s) for q in range(H.off, i)): d, tag = -s, f"through yesterday's line {lv:.0f}"
            else: continue
            out.append(_go(D, d, m, min(lv, H.l[i]) if d > 0 else max(lv, H.h[i]), L, Q["rr_t"], tag)); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-319-2
FIB = (0, .236, .382, .5, .618, .786, 1)


@strat("R2-319-2", "Fibonacci line that gives way and holds, or turns the price, to the next line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="The Fibonacci tool is drawn along the last finished move on 5-minute NIFTY: from top to bottom after a fall, from bottom to top after a rise. Its lines are the coming supports and resistances. When a "
             "candle closes through a line that has turned the price back before, and the next candle stays beyond it, the at-the-money option is bought in that direction. A line where the price only turns is "
             "traded too: a green candle that closes back above it buys the call, a red one that closes back below it the put. Price is expected to go on to the next line: that is the target.",
       filled="The trader shows the tool and how price breaks a line, stays there and runs to the next one, or turns; chart, entry candle, stop, target and strike are not given. Which lines: the entries use 38.2, "
              "50 and 61.8%, the targets also 0, 23.6, 78.6 and 100%. A move runs between two confirmed turning points (three candles on each side) and is at least three average candles long. The stop lies beyond "
              "the line and the candle, 10 to 40 NIFTY points away; a target is at least the risk away, else twice the risk. ATM of this week, 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        g = P.leg(H, i - 1, 3)
        if g is None or abs(g[1] - g[0]) < 3 * H.atr(i - 1): continue
        m = int(H.m[i]); L = [P.fib(g[0], g[1], x) for x in FIB]
        for lv in L[2:5]:
            s = 1 if H.c[i - 1] > lv else -1
            held = s * (H.c[i - 2] - lv) <= 0 and s * (H.c[i] - lv) > 0 and any(P.rejection(H, q, lv, -s) for q in range(g[3] + 1, i - 1))
            if held or P.rejection(H, i, lv, s):
                out.append(_go(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i]), L, Q["rr_t"], f"Fibonacci line {lv:.0f} " + ("broken and held" if held else "turned the price"))); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-319-3 and R2-319-4
def _areas(H, n, k):
    """old sideways stretches: (high, low, index of the candle that closed out of it, the side it left on): n candles no higher than k average ones"""
    key = ("areas104", n, k)
    if key not in H._c:
        w = np.lib.stride_tricks.sliding_window_view; hi, lo = w(H.h, n).max(1), w(H.l, n).min(1); out = []
        for i in range(n + 6, len(H.c)):                                      # the stretch is the n candles before i
            a, b, c = hi[i - n], lo[i - n], H.c[i]
            if (c > a or c < b) and a - b <= k * H.atr(i - n): out.append((float(a), float(b), i, 1 if c > a else -1))
        H._c[key] = out
    return H._c[key]


def _back(H, lv, s, b, last=24, tol=.0005):
    """after the break at candle b the price first gets away from the line by an average candle; then the first candle that comes back to it (within tol) and closes in
    direction s on its right side -> index; None once a candle has closed back through the line, or after `last` candles"""
    near, far = (H.l, H.h) if s > 0 else (H.h, H.l); away = False
    for i in range(b + 1, min(b + 1 + last, len(H.c))):
        if not np.isfinite(H.c[i]) or s * (H.c[i] - lv) < -tol * lv: return None
        away = away or s * (far[i - 1] - lv) >= H.atr(b)
        if away and s * (near[i] - lv) <= tol * lv and s * (H.c[i] - lv) > 0 and P.color(H, i) == s: return i
    return None


def _retests(D, Q):
    """today's breaks of an old sideways stretch from the side the price had left it on, and the candle that comes back to its edge
    -> [(s, the edge, index of the break, index of the retest)]"""
    H = P.hist(D, 5); out = {}
    for hi, lo, q, side in _areas(H, int(Q["n"]), Q["wide"]):
        s = -side; lv = hi if s > 0 else lo
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (H.c[q + 1:] - lv) > 0)
        if not len(f): continue
        b = q + 1 + int(f[0])                                                 # the first close beyond the whole stretch
        far = float(np.nanmin(H.l[q:b + 1])) if s > 0 else float(np.nanmax(H.h[q:b + 1]))
        if b < H.off or s * ((lo if s > 0 else hi) - far) < hi - lo: continue  # today, and only after a real move away: its own height
        j = _back(H, lv, s, b)
        if j is not None: out.setdefault((s, j), (s, lv, b, j))
    return H, sorted(out.values(), key=lambda x: (x[3], x[0]))


@strat("R2-319-3", "Break of an old sideways area, bought on the retest of its edge", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=8, wide=2.5, rr_t=2.0),
       notes="A line is drawn where NIFTY moved sideways earlier. The market has fallen away from there and comes back up, so the line is the resistance. When a 5-minute candle closes above it, nothing is "
             "bought yet, as many people do; the trader waits until the price has gone up and comes back to the line, and buys the at-the-money call there, on the first candle that touches it and closes green "
             "above it. The stop lies under the line and that candle. The mirror, an area that NIFTY rose from and then loses, buys the put on the retest from below.",
       filled="Only the call side is shown: the put is its mirror. A sideways area is eight 5-minute candles no higher together than 2.5 average ones, in the last five sessions or today; NIFTY must have moved away from "
              "it by at least its own height; the line is the far edge, so that the break clears the whole area. Gone up means one average candle beyond the line; the retest may come up to 24 candles after the break and within 0.05% of the line. The stop (10 to 40 "
              "NIFTY points) and the target are only pointed at on the chart: twice the risk is used. ATM of this week, 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H, R = _retests(D, Q); out = []
    for s, lv, b, j in R:
        m = int(H.m[j]); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[j]) if s > 0 else max(lv, H.h[j])), rr=Q["rr_t"], tag=f"retest of the old area's edge {lv:.0f}"))
    return out


@strat("R2-319-4", "Old area broken and retested, bought when the high before the retest breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=8, wide=2.5, rr_t=2.0, wait=120),
       notes="The same line at an old sideways area, with the entry the trader calls the perfect one. A 5-minute candle has closed above the line, the price has gone up and has come back to test it. Now a little more patience: the "
             "at-the-money call is bought only when NIFTY passes the high it had made between the break and the retest. The stop lies below, at the line that is now support, and under the low of the pullback. "
             "If a candle closes back through the line first, there is no trade. The mirror under an area that is lost buys the put when the low before the retest breaks.",
       filled="Only the call side is shown: the put is its mirror. The area and its line are as in the plain retest: eight 5-minute candles within 2.5 average ones, left by at least their own height, the far edge as the "
              "line. How long to wait is not said: up to two hours after the retest. The stop (10 to 40 NIFTY points) and the target are only pointed at on the chart: twice the risk is used. ATM of this week, "
              "9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H, R = _retests(D, Q); out = {}; near, far = {1: H.l, -1: H.h}, {1: H.h, -1: H.l}; X = {1: D.H, -1: D.L}
    for s, lv, b, j in R:
        top = s * float(np.nanmax(s * far[s][b:j + 1])); low = s * float(np.nanmin(s * near[s][b + 1:j + 1])); a = int(H.m[j])
        for m in range(a + 1, min(a + int(Q["wait"]), T("14:45"), D.upto) + 1):
            low = s * min(s * low, s * X[-s][m])                              # the pullback may still go deeper while the trade waits
            if s * (X[s][m] - top) > 0:
                out.setdefault((s, m), I(D, s, m, P.stop_by(D, s, m, s * min(s * lv, s * low)), rr=Q["rr_t"], tag=f"{'high' if s > 0 else 'low'} {top:.0f} before the retest broken")); break
            if m % 5 == 4 and s * (D.Cf[m] - lv) < 0: break                   # closed back through the line
    return [out[k] for k in sorted(out, key=lambda k: k[1])]


# ------------------------------------------------------------------------------------------------------ R2-319-5
@strat("R2-319-5", "Close through the last of three rising lows (or falling highs), 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="NIFTY makes higher highs and three turning lows, each above the one before. When a red 5-minute candle breaks the last of these lows and closes below it, the rise is taken as over and the "
             "at-the-money put is bought at once, with the stop above that candle. The other way round after lower lows and three falling highs: a green candle that closes above the last of these highs buys "
             "the call, with the stop just below it.",
       filled="The trader says any one of the lows may be the one that breaks: the last one is the nearest, so it comes first. The chart is not named: 5 minutes. A turning point has two lower (higher) candles on each "
              "side; the last two highs must have risen as well (two tops are shown). The stop above and the target below are only pointed at on the chart: beyond the breaking candle, 10 to 40 NIFTY points away, "
              "and twice the risk. ATM of this week, 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); L = P.last_swings(H, i - 1, s, 3, 2) if s else []; Z = P.last_swings(H, i - 1, -s, 2, 2) if len(L) == 3 else []
        if len(Z) < 2 or not (s * L[0][1] < s * L[1][1] < s * L[2][1] and s * Z[0][1] < s * Z[1][1]): continue     # s -1: lows and highs both rise
        if s * (H.c[i] - L[0][1]) > 0 and s * (H.c[i - 1] - L[0][1]) <= 0:
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="third rising low lost" if s < 0 else "third falling high passed"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-319-7
@strat("R2-319-7", "Price falls or rises while RSI stays flat, then the last turning point breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", flat=3.0, look=40, rr_t=2.0),
       notes="Normally RSI falls when the candles fall. When NIFTY makes a lower turning low on the 5-minute chart but RSI stays level or is higher there, the direction may be about to change. The at-the-money call "
             "is bought when a candle then closes above the last turning high, with the stop below that candle. The other way round, higher turning highs with a level or lower RSI: the put is bought when a candle "
             "closes below the last turning low, with the stop above it. No 30 or 70 zone is asked for.",
       filled="Chart and RSI length are not named: 5 minutes and 14. Level means that RSI at the second low is at most 3 points under its value at the first one (the mirror at highs). 'Some high' whose break is "
              "bought is the last turning high; turning points have two candles on each side, and the two compared are not older than 40 candles. The stop (10 to 40 NIFTY points) and the target are only pointed "
              "at on the chart: twice the risk is used. ATM of this week, 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 14); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            L = P.last_swings(H, i - 1, -s, 2, 2)
            if len(L) < 2 or i - L[1][0] > Q["look"] or (s, L[0][0]) in used: continue
            (b, pb), (a, pa) = L
            if s * (pb - pa) < 0 and s * (r[b] - r[a]) >= -Q["flat"] and P.bos(H, i, s, 2) is not None:
                used.add((s, b)); m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="RSI flat while NIFTY fell, high broken" if s > 0 else "RSI flat while NIFTY rose, low broken"))
    return out


skip("R2-319-6", "The same rule as V298-6, which already has its paper account: a close across the 21 EMA, then the break of the opposite-coloured candle among the next three; this video adds no number and no other condition.")


# ------------------------------------------------------------------------------------------------------ R2-320
def _at_cost(D, Q, pos, m):
    """once the option has been `safe` points ahead it is not kept below its cost any more"""
    p = pos.price(0, m)
    if p != p: return None
    g = p - pos.legs[0]["in"]
    if g >= Q["safe"]: pos.x["safe"] = 1
    return "stop at cost" if pos.x.get("safe") and g <= 0 else None


def _stuck(D, H, i, s, m):
    """exit signal: NIFTY has reached the next level but not closed beyond it, and a candle closes behind the last opposite-coloured one"""
    ex = np.zeros(375, bool); c = float(H.c[i]); L = sorted((v for v in P.sr(D, m) if s * (v - c) >= 10), key=lambda v: s * v); near, far = (H.l, H.h) if s > 0 else (H.h, H.l); there = False
    last = next((q for q in range(i, H.off - 1, -1) if P.color(H, q) == -s), None)
    for q in range(i + 1, len(H.c)):
        if not np.isfinite(H.c[q]): break
        if L and s * (H.c[q] - L[0]) > 0: L = [v for v in L if s * (v - H.c[q]) > 0]; there = False         # broken: on to the next one
        elif L and s * (far[q] - L[0]) >= 0: there = True
        if there and last is not None and s * (H.c[q] - near[last]) < 0: ex[int(H.m[q])] = True
        if P.color(H, q) == -s: last = q
    return ex


@strat("R2-320", "Highs broken one after another while the sellers' volume fades, 3-minute", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", big=1.5, back=10, sl=45.0, tp=80.0, safe=20.0), manage=_at_cost,
       notes="3-minute NIFTY with its volume. The market breaks one turning high after another, the highs of the last candles with big volume lie behind it, and the volume of the red candles gets smaller from one "
             "to the next: the sellers are tired. The candle that closes above the last turning high then buys the at-the-money call. At most 45 points of premium are at risk; once the option has been 20 points "
             "ahead it is not kept below its cost. The target is 80 points. If NIFTY reaches its next resistance, cannot close above it and falls under the last red candle, the trade is closed at once, as "
             "the trader did. The mirror, lows broken while the buyers' volume fades, buys the put.",
       filled="The exact signal is kept for paying members; this is built from what is said while the trade is open. The video trades a Bank Nifty call: played on NIFTY, its points divided by 2.2 (100 at risk = 45, "
              "the middle of the target of 150 to 200 = 80, stop to cost after 40 to 50 = 20). NIFTY has no volume: the contracts traded in this week's options near the money stand in. Big volume is over 1.5 times the ten candles "
              "before; 'weaker and weaker' means that each of the last three red candles had less volume than the one before it. The trader's levels come from an indicator that is not named: yesterday's prices, 15-minute turning "
              "points, today's open and round hundreds instead; the trader watched NIFTY's own level while holding Bank Nifty, here both are NIFTY. Only a call is shown, the put is the mirror. The 3-minute chart is named only during the trade. The monthly option is replaced by the ATM of "
              "this week; 9:30 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3); V = P.vol_bars(D, 3); a = H.off; out = []; n = int(Q["back"])
    col = np.sign(np.nan_to_num(H.c[a:] - H.o[a:])); big = [q for q in range(3, len(V)) if V[q] > Q["big"] * V[max(q - n, 0):q].mean() > 0]
    for i in H.today("09:30", "14:45"):
        j = i - a
        for s in (1, -1):
            L = P.last_swings(H, i - 1, s, 2, 2, today=True)
            if len(L) < 2 or not s * (L[0][1] - L[1][1]) > 0 or P.bos(H, i, s, 2) is None: continue       # two highs broken, one after the other
            x = (H.h if s > 0 else H.l)[a:]
            if any(s * (H.c[i] - x[q]) <= 0 for q in [q for q in big if q < j][-3:]): continue             # the highs made on volume lie behind the price
            w = V[:j + 1][col[:j + 1] == -s][-3:]
            if len(w) < 3 or not w[0] > w[1] > w[2]: continue                                              # the other side's volume gets weaker and weaker
            m = int(H.m[i]); out.append(dict(s=s, m=m, ref=float(D.Cf[m]), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], sig=_stuck(D, H, i, s, m), tag="highs broken, sellers fade" if s > 0 else "lows broken, buyers fade"))
    return out
