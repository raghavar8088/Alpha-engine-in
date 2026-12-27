"""Coder 84: R2-293-1 (yesterday's range as a ruler, pullback for the level still open), R2-293-2 (two swing lows swept where that ruler is completed), R2-294 (call and put of Rs 50 at
9:50 on three weekdays), R2-295 (breakout candle with strong buyers on the option's own chart), R2-296-1 (trapped breakout traders, the box breaks back), R2-296-2 (lower high, the red candle's low)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, legs_intent, opt_intent, sig_from, NAN


def _order(out): return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-293-1, R2-293-2
def _ruler(D, Q):
    """today's measuring length: yesterday's range divided by 0.74 less the range itself, doubled (146.80 points give 103.15)"""
    r = D.PH - D.PL; return Q["times"] * (r / Q["div"] - r) if r > 0 else NAN


def _broken(c, far, base, u, s):
    """a candle has closed beyond the ruler's 50% level and the price has gone beyond the 75% level, at that candle or later"""
    f = np.flatnonzero(s * (c - base) > .5 * u); return len(f) > 0 and bool((s * (far[f[0]:] - base) > .75 * u).any())


@strat("R2-293-1", "Ruler from yesterday's range: pullback bought for the open 100% level", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", div=.74, times=2.0, near=.05),
       notes="Today's ruler is yesterday's range divided by 0.74 less the range itself, doubled (146.80 points give 103.15, about 70% of the range). It is laid upwards on the 5-minute NIFTY chart from "
             "the day's first candle, from the end of its lower wick if it is green, from its body if it is red; when a ruler is finished, the next one starts at the candle body of the next turning low. "
             "When a candle has closed above the ruler's 50% level and the 75% level is broken too, the 100% level should follow; if NIFTY falls back before it gets there, a green candle that touches the "
             "point 50% or 75% of the ruler below the highest candle body, and closes above that point, buys the ATM call. Stop just under that candle, target the 100% level left open. The mirror, laid "
             "downwards, buys the ATM put.",
       filled="Only buying is shown; the put is our mirror. No chart time is named: 5-minute candles. The number spoken after dividing, 98.37, is misheard: the next step, 51.57, only fits 198.37. The "
              "ruler may also be used without doubling; the trader doubles it. A level counts as touched from 5% of the ruler away (about 5 points). A ruler is finished when its 100% level is reached, "
              "when a candle closes through the 75% point of the pullback (the trader then expects the next full level) or when one closes beyond its start. Where the next ruler begins is only pointed at "
              "on the chart: here at the next low that is lower than the two candles on each side. A turn at 25% is no entry, as taught. The stop is at least 5 NIFTY points. Strike (ATM of this week), "
              "hours and two trades a day are ours.")
def _(D, Q):
    u = _ruler(D, Q); H = P.hist(D, 5); a = H.off; out = []
    if not u > 0 or not H.n or not np.isfinite(H.c[a]): return out
    tol = Q["near"] * u; top_, bot = np.maximum(H.o, H.c), np.minimum(H.o, H.c)
    for s in (1, -1):
        body, wick, tb, far, low = (bot, H.l, top_, H.h, H.l) if s > 0 else (top_, H.h, bot, H.l, H.h)
        base = float((wick if P.color(H, a) == s else body)[a]); top, armed, used, q = float(tb[a]), False, None, a      # used: the candle that finished the ruler; q: where the ruler starts
        for i in H.today("09:15", "14:45"):
            if used is not None:                                              # the next ruler starts at the next turning point
                L = P.last_swings(H, i, -s, 1, 2)
                if not L or L[0][0] <= used: continue
                q = L[0][0]; base = s * float(np.nanmin(s * body[q - 1:q + 2]))
                if np.nanmax(s * far[q:i + 1]) >= s * base + u: used = i; continue
                top, used = s * float(np.nanmax(s * tb[q:i])), None; armed = _broken(H.c[q:i], far[q:i], base, u, s)
            goal = base + s * u
            if s * (far[i] - goal) >= 0 or s * (H.c[i] - base) < 0: used = i; continue
            top = s * max(s * top, s * float(tb[i]))
            if not armed: armed = _broken(H.c[q:i + 1], far[q:i + 1], base, u, s); continue
            half, deep = top - s * .5 * u, top - s * .75 * u
            if s * (H.c[i] - deep) < -tol: used = i; continue                 # through the 75% point: the pullback goes on to its own 100%
            lv = next((x for x in (deep, half) if P.color(H, i) == s and P.rejection(H, i, x, s, tol)), None)
            if lv is None: continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, float(low[i]), least=5, most=500)
            if s * (goal - D.Cf[m]) >= 3: out.append(I(D, s, m, st, tgt=goal, tag=f"back {'75' if lv == deep else '50'}% of the ruler, {goal:.0f} still open"))
    return _order(out)


@strat("R2-293-2", "Ruler from yesterday's range completed, two swing lows swept, green candle", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", div=.74, times=2.0, near=.05, step=.25, wait=3),
       notes="The same ruler (yesterday's range divided by 0.74 less the range, doubled) is laid downwards from the highest 5-minute NIFTY candle body of the day. A place is valid when the fall has "
             "completed the ruler's 100% level, or a further 50% step (150%, 200%), without passing the next quarter. When NIFTY goes below the last two turning lows at such a place, the stops there have "
             "been taken: the first green candle that closes back above the lower of the two lows buys the ATM call. The stop stands just under that candle, the target is the high where the fall began. "
             "The mirror above the day's lowest candle body buys the ATM put.",
       filled="Only buying is shown; the put is our mirror. No chart time is named: 5-minute candles. A turning low is lower than the two candles on each side; the green candle must come within three "
              "candles of the sweep. The 'next liquidity' is read as the high where the fall began, which fits the 1:4.7 they name; that it was also an open 150% level belongs to that day's example and is "
              "not asked for. A turn between 125% and 150% does not count, because the trader then expects NIFTY to go on to 150%. 'The stop should be very small' sets no figure: it is at least 5 NIFTY "
              "points, and the target must be at least as far away as the stop. Strike (ATM of this week), hours and two trades a day are ours.")
def _(D, Q):
    u = _ruler(D, Q); H = P.hist(D, 5); a = H.off; out = []; w = int(Q["wait"]); used = set()      # used: sweeps that have given their signal
    if not u > 0: return out
    top_, bot = np.maximum(H.o, H.c), np.minimum(H.o, H.c)
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); j = max(i - w + 1, a)
        if not s: continue
        tb, far, low = (top_, H.h, H.l) if s > 0 else (bot, H.l, H.h)
        ext = s * float(np.nanmin(s * low[j:i + 1])); start = s * float(np.nanmax(s * tb[a:i + 1])); part = s * (start - ext) / u + Q["near"]
        if part < 1 or part % .5 > Q["step"] + Q["near"]: continue            # 100, 150, 200% ... completed, the next quarter not passed
        L = P.last_swings(H, j - 1, -s, 2, 2)
        if len(L) < 2: continue
        lv = s * min(s * L[0][1], s * L[1][1])
        if not s * (lv - ext) > 0 or not s * (H.c[i] - lv) > 0: continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, float(low[i]), least=5, most=500); tgt = s * float(np.nanmax(s * far[a:i + 1])); x = (s, j + int(np.nanargmin(s * low[j:i + 1])))
        if x not in used and s * (tgt - D.Cf[m]) >= abs(D.Cf[m] - st): used.add(x); out.append(I(D, s, m, st, tgt=tgt, tag=f"two swing {'lows' if s > 0 else 'highs'} swept, ruler completed"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-294
def _three_steps(D, Q, pos, m):
    """of the three lots of each option one leaves at each target price"""
    act = [("close", i, f"target Rs {Q['steps'][i % 3]:.0f}") for i, x in enumerate(pos.legs) if x["open"] and pos.price(i, m) >= Q["steps"][i % 3]]
    return act or None


@strat("R2-294", "Rs 50 call and Rs 50 put at 9:50 on Monday, Tuesday and Thursday", "buy", manage=_three_steps,
       P=dict(maxn=1, prem=50.0, lo=35.0, hi=65.0, low=20.0, steps=(85.0, 110.0, 145.0)),
       notes="Only on Mondays, Tuesdays and Thursdays, and only by the clock: at 9:50 a NIFTY call and a put of this week are bought together, each the strike whose premium is nearest to Rs 50. Each side "
             "has its own stop: when its price comes down to Rs 20 it is sold and the other side stays. The targets are premiums of Rs 85, Rs 110 and Rs 145: three lots of each option are bought and one "
             "leaves at each price. What is left is sold at 15:15. One purchase a day.",
       filled="The rule comes from a clip of another channel and names three targets, so three lots a side are played, one for each; the algo built in the video sells at the first target, Rs 85. 'A Rs 20 "
              "stop loss' is read as the price Rs 20, as the clip says that whichever option comes to 20 is sold. The option should cost Rs 50 give or take 5; on some days no strike is that close, so the "
              "nearest one between Rs 35 and Rs 65 is taken. On very nervous days (India VIX above about 21) no recorded strike, they reach some 500 points each way, is that cheap on both sides: no trade. "
              "If a price is missing at 9:50 the purchase is made up to five minutes later, which they allow. When the video was made the weekly options expired on Thursday, now on Tuesday: no reason is "
              "given for the three weekdays, so they are kept as named. The closing time, 15:15, is ours.")
def _(D, Q):
    if D.wd not in (0, 1, 3): return []
    for m in range(T("09:50") - 1, min(T("09:55") - 1, D.upto) + 1):
        c, p = (D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"]) for s in (1, -1))
        if c and p: return [legs_intent(m, [(1, c, 1)] * 3 + [(-1, p, 1)] * 3, lstops=[Q["low"]] * 6, tag="Rs 50 call and put at 9:50")]
    return []


# ------------------------------------------------------------------------------------------------------ R2-295
def _flow(D, s, K):
    """an option's own 5-minute candles, read from its minutes: contracts traded in rising minutes less those of falling ones -> (delta, highest and lowest running sum within the candle, contracts traded,
    price at which the heaviest selling minute began), [75] each"""
    k = ("s84 flow", s, K)
    if k not in D._oc:
        o = D.opt(s, K, 0); v = np.nan_to_num(o["v"]); x = (np.sign(np.nan_to_num(o["c"] - o["o"])) * v).reshape(-1, 5); run = x.cumsum(1)
        D._oc[k] = run[:, -1], np.maximum(run.max(1), 0), np.minimum(run.min(1), 0), v.reshape(-1, 5).sum(1), o["o"].reshape(-1, 5)[np.arange(75), x.argmin(1)]
    return D._oc[k]


@strat("R2-295", "Option chart: breakout candle in which the buyers clearly rule, 5-minute", "buy",
       P=dict(strike="sig", maxn=2, t0="09:34", t1="14:45", base=3, back=12, power=3.0, own=.5, rr_t=2.0),
       notes="Read on the 5-minute chart of the option itself, the ATM call and the ATM put of this week. The option has fallen to its lowest price of the last hour, and over the last three candles more "
             "contracts were sold than bought (negative delta). Then a breakout candle closes above the highs of these three and the buyers clearly rule in it: delta, contracts bought less contracts "
             "sold, is at least half of all that traded, and its highest point within the candle (maximum delta) is at least three times its lowest one (minimum delta). That option is bought, even below "
             "its open price of the day, on expiry day as well. Stop under the breakout candle; target the next price above at which heavy selling had begun, else 2 x the risk.",
       filled="The setup is announced, but the video ends before it gives figures, a stop or a rule for the target. No order flow is recorded: buying and selling are told apart by the option's own "
              "minutes, contracts traded in a rising minute count as bought, in a falling one as sold. The three candles, the hour, one half and three times are ours for 'a breakout candle' in which the "
              "buyers are 'very very strong'. The imbalance zones used for targets are replaced by the minute with the heaviest selling in earlier candles of the day in which the sellers ruled as clearly, "
              "if it lies at least 1 x the risk away. The stop is 5 to 20 rupees away, at most half the price. Only a call is shown: the put is read the same way on its own chart. The 99% accuracy they "
              "promise is not shown anywhere. Sensex, also in the title, is not recorded. Strike (ATM; theirs was a 23100 call), hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n, w = int(Q["base"]), int(Q["back"])
    for i in H.today("09:29", "14:45"):
        m = int(H.m[i]); K = D.atm(m); q = i - H.off
        if q < n: continue
        for s in (1, -1):
            O = P.opt_chart(D, s, K, 0, 5, 1)
            if O is None: continue
            j = O.off + q; c = float(O.c[j])
            if j < w or not np.isfinite(O.c[j - n:j + 1]).all() or not c > np.max(O.h[j - n:j]) or not np.min(O.l[j - n:j + 1]) <= np.nanmin(O.l[j - w:j + 1]): continue
            d, up, dn, v, sold = _flow(D, s, K)
            if not d[q - n:q].sum() < 0 or not d[q] > 0 or not d[q] >= Q["own"] * v[q] or not up[q] >= Q["power"] * -dn[q]: continue
            r = min(max(c - float(O.l[j]) + .05, 5.0), 20.0, .5 * c)
            L = [float(sold[z]) for z in range(q) if v[z] > 0 and d[z] <= -Q["own"] * v[z] and sold[z] >= c + r]
            out.append(opt_intent(s, m, K, 0, c - r, min(L) if L else c + Q["rr_t"] * r, tag="breakout candle, buyers rule"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-296-1, R2-296-2
def _side(H, k=3):
    """the bigger trend at each candle: down (-1) from a close below the last turning low, until a close above the major high (the turning high from which the latest lower low was made); up (1) the other way round"""
    if "s84 side" not in H._c:
        sw = sorted(P.swings(H, k), key=lambda x: x[3]); n = len(H.c); out = np.zeros(n, int); side = p = 0; last = {1: NAN, -1: NAN}; guard = NAN
        for i in range(n):
            while p < len(sw) and sw[p][3] < i: last[sw[p][2]] = sw[p][1]; p += 1
            c = H.c[i]
            for s in (1, -1):                                                 # NaN compares False: nothing happens before both turning points are known
                if side == -s and s * (c - guard) > 0: side, guard = s, last[-s]; break
                if side != -s and s * (c - last[s]) > 0 and last[-s] == last[-s]: guard = last[-s] if side == 0 or guard != guard else s * max(s * guard, s * last[-s]); side = s; break
            out[i] = side
        H._c["s84 side"] = out
    return H._c["s84 side"]


def _room(D, s, c, r, *more):
    """True when no major support (for a put; resistance for a call) lies closer ahead than the risk: yesterday's high, low and close and the levels given"""
    return all(s * (x - c) >= r for x in (D.PH, D.PL, D.PC) + more if x == x and s * (x - c) > 0)


@strat("R2-296-1", "Breakout traders trapped, the sideways box breaks back, 5-minute", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", n=6, k=2.5, ahead=6),
       notes="5-minute NIFTY. Buyers are trapped when NIFTY has gone above yesterday's high, or in a falling market above its last small turning high or its falling trend line, and then does not go on "
             "but moves sideways in a box of half an hour. The first candle that closes below the box, and back below yesterday's high in the first case, buys the ATM put at once; a market counts as "
             "falling until its last major high is broken. Target the day's low; the put is sold earlier when a candle in profit closes above the high of the one before, as the market then turns back. No "
             "trade when the day's low or another major support is closer than the stop, and none on the break of the day's low itself. The mirror, trapped sellers and a box that breaks upwards, buys the "
             "ATM call.",
       filled="The box and the trap were read by eye. Here a box is six candles no wider than 2.5 times the average candle, and the trap lies in the box or in the six candles before it. A major high is "
              "the turning high from which the latest lower low was made. No stop is given: the far side of the box, 10 to 40 NIFTY points. Major supports are the day's low and yesterday's high, low and "
              "close. Of the call side they only say that a pin bar at a support shows trapped sellers, in a trade they left out: the mirror of the box is played instead. Also left out: the smaller "
              "quantity for the first trade of the day (always one lot), an indicator system of their own that is not explained, and the remark on the angle of trend lines. No chart time is named: 5 "
              "minutes. Strike (ATM of this week), hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; side = _side(H); out = []; n, w = int(Q["n"]), int(Q["ahead"])
    for i in H.today("09:45", "14:45"):
        if i - n < a: continue
        b = P.box(H, i, n, Q["k"])
        if b is None: continue
        s = -1 if H.c[i] < b[1] else 1 if H.c[i] > b[0] else 0; z = max(i - n - w, a)
        if not s: continue
        A, B, lv = (H.h, H.l, D.PH) if s < 0 else (H.l, H.h, D.PL); c = float(H.c[i]); t = z + int(np.nanargmax(-s * A[z:i])); peak = float(A[t]); tag = ""      # the farthest point the trapped side reached
        if -s * (peak - lv) > 0 and s * (c - lv) > 0: tag = f"yesterday's {'high' if s < 0 else 'low'} not held"
        elif side[i - 1] == s:
            L = P.last_swings(H, t - 1, -s, 1, 2)
            if (L and -s * (peak - L[0][1]) > 0) or any(P.line_break(H, q, -s) for q in range(z, i)): tag = f"{'buyers' if s < 0 else 'sellers'} trapped against the trend"
        if not tag: continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, b[0] if s < 0 else b[1]); far = s * float(np.nanmax(s * B[a:i]))
        if not s * (far - c) > 0 or not _room(D, s, c, abs(c - st), far): continue
        with np.errstate(invalid="ignore"): turn = sig_from(D, 5, (s * (H.c[a:] - A[a - 1:-1]) < 0) & (s * (H.c[a:] - c) > 0))
        out.append(I(D, s, m, st, tgt=far, sig=turn, tag=tag))
    return out


@strat("R2-296-2", "Lower high after a bounce, the low of the red candle broken, 5-minute", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", k=3, back=.33, wait=6),
       notes="5-minute NIFTY. After a first fall from a turning high NIFTY bounces but stops below that high: a lower high, so the trend is clear. The red candle at this lower high is the signal: as soon "
             "as NIFTY trades below its low, the ATM put is bought. Stop above the lower high, target the low from which the bounce started; no trade when that low, or yesterday's high, low or close, is "
             "closer ahead than the stop. The mirror, a higher low after a first rise and the high of the green candle broken, buys the ATM call.",
       filled="No stop is given: 1 point beyond the lower high, 10 to 40 NIFTY points away. The first high is higher than the three candles on each side; the bounce must win back at least a third of the "
              "fall. The red candle is the one that makes the lower high or the one after it, and its low has to break within half an hour, before NIFTY passes the lower high. Only the put is taught; the "
              "call is our mirror. Their trend lines pointed the same way and give no rule of their own: left out, like the full quantity they used here (always one lot). No chart time is named: 5 "
              "minutes. Strike (ATM of this week), hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; first = {}; k = int(Q["k"])                   # first: the earliest break of a signal candle's low, one a bounce
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)                                                     # -1: a red candle, the put; 1: a green one, the call
        L = P.last_swings(H, i - 1, -s, 1, k) if s else []
        if not L: continue
        A, B = (D.H, D.L) if s < 0 else (D.L, D.H); far, near = (H.l, H.h) if s < 0 else (H.h, H.l); q, top = L[0]
        b = q + 1 + int(np.nanargmax(s * far[q + 1:i + 1]))                   # where the first fall ended
        if b >= i or not any(P.color(H, x) == -s for x in range(b, i)): continue
        t = b + 1 + int(np.nanargmax(-s * near[b + 1:i + 1])); turn, low = float(near[t]), float(far[b])      # the lower high and the low before it
        if t < i - 1 or not s * (turn - top) > 0 or s * (low - turn) < Q["back"] * s * (low - top): continue
        lv = float(far[i])
        for m in range(int(H.m[i]) + 1, min(int(H.m[i]) + 5 * int(Q["wait"]), T("14:45"), D.upto) + 1):
            if -s * (A[m] - turn) > 0: break
            if not s * (B[m] - lv) > 0: continue
            if (s, q, b) not in first or m < first[s, q, b][0]: first[s, q, b] = m, turn, low
            break
    for (s, q, b), (m, turn, low) in first.items():
        c = float(D.Cf[m]); st = P.stop_by(D, s, m, turn)
        if s * (low - c) > 0 and _room(D, s, c, abs(c - st), low): out.append(I(D, s, m, st, tgt=low, tag=f"{'lower high' if s < 0 else 'higher low'}, signal candle broken"))
    return _order(out)
