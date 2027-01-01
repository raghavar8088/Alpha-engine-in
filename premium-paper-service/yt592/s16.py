"""Batch D: 58 rows about the first candles of the day, the opening range and yesterday's levels, completed and coded."""
import math
import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, opt_intent, legs_intent, buy_stop_intent, opt_bars, sig_from, pivots, vwap_arr, candle, close_beyond


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _next(D, s, m, st, levels=None, k=1.0):
    """the next level in the trade's direction, at least k x the risk away from NIFTY's price at minute m; None if there is none"""
    c = float(D.Cf[m]); x = P.around(P.sr(D, m) if levels is None else levels, c, k * abs(c - st))[0 if s > 0 else 1]; return x if x == x else None


def _swept(H, i, lv, s, n=3):
    """the level was taken within the last n candles and candle i closes back on side s of it, in that direction (or with a long wick there):
    the farthest price of the sweep, else None"""
    if not (s * (H.c[i] - lv) > 0 and (P.color(H, i) == s or P.pin(H, i) == s)): return None
    j = i
    while j > i - n + 1 and s * (H.c[j - 1] - lv) <= 0: j -= 1                 # the candles that had closed beyond it
    if not s * (H.c[j - 1] - lv) > 0: return None                              # it had been beyond for longer: no sweep
    x = float(H.l[j:i + 1].min() if s > 0 else H.h[j:i + 1].max()); return x if s * (x - lv) < 0 else None


def _retest(H, lv, s, b, last=24, tol=.0005, ok=None):
    """after the close through the level at candle b: the first candle that comes back to it (within tol) and closes in direction s on its right
    side; None once a candle has closed back through it, or after `last` candles"""
    for i in range(b + 1, min(b + 1 + last, len(H.c))):
        if not np.isfinite(H.c[i]) or s * (H.c[i] - lv) < -tol * lv: return None
        if s * ((H.l[i] if s > 0 else H.h[i]) - lv) <= tol * lv and s * (H.c[i] - lv) > 0 and P.color(H, i) == s and (ok is None or ok(i)): return i
    return None


def _breaks(H, lv, s, a, b=None):
    """the candles from index a on that close beyond the level while the one before had not"""
    c = H.c[a - 1:b]
    with np.errstate(invalid="ignore"): return [int(x) + a for x in np.flatnonzero((s * (c[1:] - lv) > 0) & (s * (c[:-1] - lv) <= 0))]


def _held(D, lv, s, a, b, n=3):
    """the first minute in a .. b at which NIFTY has closed beyond the level n minutes in a row; None if it never did"""
    k = 0
    for m in range(a, min(b, 374) + 1):
        if not np.isfinite(D.C[m]): continue
        k = k + 1 if s * (D.C[m] - lv) > 0 else 0
        if k >= n: return m
    return None


def _dip(D, s, a, b, floor):
    """1-minute chart: after at least one candle against the trade, the first one in its direction that closes beyond the candle before it; None
    once a minute has closed beyond `floor`"""
    seen = False
    for m in range(a, min(b, 374) + 1):
        if not (np.isfinite(D.C[m]) and np.isfinite(D.C[m - 1])): continue
        if s * (D.C[m] - floor) < 0: return None
        if s * (D.C[m] - D.O[m]) < 0: seen = True
        elif seen and s * (D.C[m] - D.O[m]) > 0 and s * (D.C[m] - (D.H[m - 1] if s > 0 else D.L[m - 1])) > 0: return m
    return None


def _order(L): return sorted(L, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ part 1
@strat("V18-4", "Retest of yesterday's high or low (Booming Bulls)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", sl=27.0, rr_t=2.0, good=.5),
       notes="5-minute NIFTY. After a candle has closed above yesterday's high, the price comes back to that line and a good green candle holds "
             "there: the ATM call is bought at the close of that candle, without waiting for another one. The mirror at yesterday's low buys the put. "
             "Stop 27 NIFTY points, target twice that; halfway to the target the stop goes to the entry. One trade a day.",
       filled="The put side was not spoken: the mirror is played. The stop was named as 26 to 27 points without saying from where: here 27 points from "
              "the entry. A 'good' candle is one whose body is at least half of it. ATM strike (it was only on the screen), 9:20 to 14:45, and a retest "
              "within two hours of the break are ours. The move to the entry price is the trader's general rule in the same video.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s, lv in ((1, D.PH), (-1, D.PL)):
        for b in _breaks(H, lv, s, H.off):
            i = _retest(H, lv, s, b, ok=lambda x: P.body(H, x) >= Q["good"] * P.rng(H, x))
            if i is not None: m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], rr=Q["rr_t"], ibe=Q["rr_t"] / 2, tag="retest of yesterday's " + ("high" if s > 0 else "low")))
    return _order(out)


def _liq(D, H):
    """the levels of video 23: (price, first candle it may be used on, kind 1 a high / -1 a low / 0 works both ways): yesterday's high, low and
    close, equal highs and equal lows of the 5-minute chart (two turning points within 8 points, not closed through), turning points of the hourly chart"""
    if "liq" not in H._c:
        L = [(float(v), H.off, 0) for v in (D.PH, D.PL, D.PC)]; G = P.hist(D, 60, 5)
        for q in (1, -1):
            sw = [(a, p, k) for a, p, z, k in P.swings(H, 2) if z == q and a >= H.off - 150]
            for (a, p, _), (b, r, k) in zip(sw, sw[1:]):
                lv = max(p, r) if q > 0 else min(p, r)
                if abs(p - r) <= 8 and (q * (H.c[a:k + 1] - lv)).max() <= 0 and (k >= H.off or (q * (H.c[k:H.off] - lv)).max() <= 0): L.append((lv, max(k + 1, H.off), q))
        for a, p, q, k in P.swings(G, 2):
            if k < G.off and (q * (G.c[k:G.off] - p)).max() <= 0: L.append((p, H.off, q))
            elif k >= G.off: L.append((p, P.at(H, int(G.m[k])) + 1, q))
        H._c["liq"] = L
    return H._c["liq"]


@strat("V23-1", "Liquidity sweep at yesterday's levels, equal highs and lows (Booming Bulls)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="5-minute NIFTY, only at these lines: yesterday's high, low and close, equal highs or equal lows (touched twice) and the turning points of the "
             "hourly chart. The price goes below such a line and a rejection candle closes back above it: buy the ATM call. The mirror above a line buys "
             "the put. Stop just beyond the sweep, target the next line or round hundred. Never on the first candle, at most two trades a day.",
       filled="No stop, strike or entry candle was spoken: the stop is 1 point beyond the sweep (10 to 40 NIFTY points), the strike ATM, the entry the close "
              "of the first candle back inside, at most 15 minutes after the line was taken. The target must be at least as far away as the stop. 'Equal' "
              "means within 8 points. The 200 average is only an extra for the trader and is not required.")
def _(D, Q):
    H = P.hist(D, 5); L = _liq(D, H); out = []
    for i in H.today("09:20", "14:45"):
        c = float(H.c[i]); lo, hi = float(H.l[i - 2:i + 1].min()), float(H.h[i - 2:i + 1].max())
        for s in (1, -1):
            x = [_swept(H, i, lv, s) for lv, k, q in L if q != s and i >= k and (lo < lv < c if s > 0 else c < lv < hi) and (not q or i - 2 <= k or (q * (H.c[k:i - 2] - lv)).max() <= 0)]
            x = [v for v in x if v is not None]
            if not x: continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, min(x) if s > 0 else max(x)); r = round(c / 100) * 100.0
            out.append(I(D, s, m, st, tgt=_next(D, s, m, st, [lv for lv, k, q in L if i >= k] + [r + 100 * j for j in range(-3, 4)]), tag="liquidity sweep"))
    return out


@strat("V23-2", "Break and retest of the same levels (Booming Bulls)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY, at yesterday's high, low and close, equal highs or lows and the turning points of the hourly chart. A candle closes above "
             "such a line, the price comes back to test it and a green candle closes above it: buy the ATM call. The mirror below a line buys the put. The "
             "first break itself is never bought. Stop just beyond the retest, target twice the risk, at most two trades a day.",
       filled="Stop, target, strike and the confirming candle were not spoken: the stop is 1 point beyond the retest candle or the line (10 to 40 NIFTY "
              "points), the target 1:2, the strike ATM, the confirmation a candle that touches the line (within 12 points) and closes in the direction of the "
              "break, within two hours. The 200 average is only an extra for the trader and is not required.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for lv, k, q in _liq(D, H):
        for s in ((q,) if q else (1, -1)):
            for b in _breaks(H, lv, s, k):
                i = _retest(H, lv, s, b)
                if i is not None: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i], lv) if s > 0 else max(H.h[i], lv)), rr=Q["rr_t"], tag=f"retest of {lv:.0f}"))
    return _order(out)


@strat("V28", "NIFTY holds an old low while the option breaks its own low (Gautam Jha)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="12:00", near=10.0, deep=25.0, rr_t=2.0),
       notes="In the morning NIFTY falls to the low of one of the last five days. The first touch is not bought. The call whose strike is that level is "
             "watched, minute by minute: when it drops below its own lowest price since the touch while NIFTY stays above its own low, that call is bought. "
             "The mirror at an old high buys the put. Stop just beyond NIFTY's low, target twice the risk.",
       filled="A three-minute teaser: the level is only called an 'important' low of an earlier day, here the lows of the last five days (reached within 10 "
              "points and not left by more than 25). Which chart breaks its low can be heard both ways; the option's own low is used, as the title says. Stop, "
              "target, the put side and the end at 12:00 ('in the morning') are ours, and so is the pause of at least three minutes between the two lows.")
def _(D, Q):
    out = []; dd = D.daily_series(5); end = T("12:00")
    for s in (1, -1):
        X = D.L if s > 0 else D.H; ext = np.nanmin if s > 0 else np.nanmax
        for lv in (dd[:, 2] if s > 0 else dd[:, 1]):
            if not s * (D.open - lv) > Q["near"]: continue
            with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (X[:end] - lv) <= Q["near"])
            o = D.opt(s, int(round(lv / 50)) * 50, 0) if len(f) else None
            if o is None: continue
            a = int(f[0]); cf = o["cf"]
            for m in range(a + 5, end + 1):
                if not np.isfinite(D.C[m]) or not np.isfinite(cf[a:m - 2]).any(): continue
                n0 = float(ext(X[a:m - 2]))
                if s * (n0 - lv) < -Q["deep"]: break
                if cf[m] < np.nanmin(cf[a:m - 2]) - .05 and s * (ext(X[m - 2:m + 1]) - n0) > 0:
                    out.append(I(D, s, m, P.stop_by(D, s, m, n0), rr=Q["rr_t"], K=o["K"], e=0, tag=f"option low at {lv:.0f}")); break
    return _order(out)


@strat("V30-2", "First 15-minute range after the fake-outs (HOLD with Priyank)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", rr_t=2.0),
       notes="The high and low of the first 15 minutes are marked. When NIFTY goes beyond one end and a 5-minute candle closes back inside (a fake-out), the "
             "trade is towards the other end: stop just beyond the fake-out, target the other end. Once one side has faked out, a 5-minute close "
             "beyond the other side is bought too, in the direction of that break, with the stop behind the line and a target of twice the risk. Calls for "
             "up, puts for down; at most two trades a day.",
       filled="Taught on Bank Nifty; played on NIFTY. The entry candle, stop and target were not described: a 5-minute close, 10 to 40 NIFTY points beyond "
              "the fake-out or the line, and the other end of the range, which stands in for 'the first low' the trader pointed at as the target. A break that "
              "comes without any fake-out before it is not traded. ATM option of this week.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); H = P.hist(D, 5); out = []; fake = {1: False, -1: False}
    if not hi > lo: return []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        for s, lv, far in ((1, lo, hi), (-1, hi, lo)):
            x = _swept(H, i, lv, s)
            if x is None: continue
            fake[-s] = True; st = P.stop_by(D, s, m, x)
            if s * (far - D.Cf[m]) >= abs(D.Cf[m] - st): out.append(I(D, s, m, st, tgt=far, tag="fake-out, back inside"))
        for s, lv in ((1, hi), (-1, lo)):
            if fake[-s] and s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0: out.append(I(D, s, m, P.stop_by(D, s, m, lv), rr=Q["rr_t"], tag="break after the fake-out"))
    return out


@strat("V30-3", "Last week's low tested twice, then the high breaks (HOLD with Priyank)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", near=.0012, rr_t=2.0),
       notes="5-minute NIFTY at last week's low. The price comes to that line twice and fails both times to break below it; when a candle then closes above "
             "the high between the two tests, the ATM call is bought. The mirror at last week's high buys the put. Stop just beyond the two tests, target "
             "twice the risk. NIFTY is near last week's low or high only on some days, so this trades a few times a month at most.",
       filled="No entry candle, stop or target was given: a 5-minute close through the high between the tests, 10 to 40 NIFTY points, and 1:2 are ours. A test "
              "is a turning point within 0.12% of the line. The put side is not stated; the mirror is played. The sweep and the break of the day's high that came "
              "first on the trader's chart are not asked for, because the whole sequence would hardly ever come together.")
def _(D, Q):
    w = P.week_ohlc(D); H = P.hist(D, 5); out = []
    if not np.isfinite(w[1]): return []
    for i in H.today("09:20", "14:45"):
        for s, lv in ((1, w[2]), (-1, w[1])):
            L = P.last_swings(H, i, -s, 2, 2)
            if len(L) < 2 or i - L[1][0] > 75 or max(abs(p - lv) for _, p in L) > Q["near"] * lv: continue
            b, a = L[0][0], L[1][0]; neck = float(H.h[a:b + 1].max() if s > 0 else H.l[a:b + 1].min())
            if not s * (H.c[i] - neck) > 0 or (s * (H.c[b:i] - neck)).max() > 0 or (s * (H.c[a:i] - lv)).min() < -Q["near"] * lv: continue
            m = int(H.m[i]); ext = min(p for _, p in L) if s > 0 else max(p for _, p in L); out.append(I(D, s, m, P.stop_by(D, s, m, ext), rr=Q["rr_t"], tag="second test held"))
    return out


def _four(D, H):
    """yesterday's high, low and close and the turning point nearest its close; of levels that nearly touch only one is kept"""
    far = .0008 * D.PC; L = [D.PH, D.PL]
    if min(abs(D.PC - x) for x in L) >= far: L.append(D.PC)
    sw = sorted((abs(p - D.PC), p) for a, p, q, k in P.swings(H, 2) if k < H.off and H.day[a] == 1)
    x = next((p for _, p in sw if min(abs(p - v) for v in L + [D.PC]) >= far), None); return L + ([x] if x is not None else [])


@strat("V35", "FTS Open: retest or trap at four levels of yesterday (Fearless Trader Shivam)", "buy",
       P=dict(maxn=2, t0="09:20", t1="12:00", tol=.0004, rr_t=2.0),
       notes="Four lines of yesterday: close, high, low and the turning point nearest the close. On 5 minutes, until 12:00, each line is used once. Trap: the "
             "price goes through a line and a candle closes back: buy in the direction of the way back when that candle's end is broken, stop beyond the "
             "far end of the trap. Continuation: after a break the price comes back to the line and a candle closes beyond half of that pullback: buy with "
             "the break, stop beyond the pullback. A direct break is never bought. Target twice the risk; after a win no more trades, after a loss one more.",
       filled="No target was given (1:2 here), no stop for the continuation (10 to 40 NIFTY points beyond the pullback) and no word on options: the ATM call or "
              "put of this week. 'Until about 11:30 to 12:30' is 12:00. Of the two entries after a retest the close beyond half of the pullback is used, as it comes "
              "first. Lines closer than 0.08% count as one. Left out: the second trade in a much smaller size after a win, and the simple reversal, "
              "which the trader takes only on very strong candles.")
def _(D, Q):
    H = P.hist(D, 5); out = []; idx = H.today("09:15", "12:00"); end = T("12:00")

    def trap(lv, s, j, i):
        """candles j .. i went through the line and i closed back: bought when i's end is broken, unless the trap's far end goes first"""
        ext = float(H.l[j:i + 1].min() if s > 0 else H.h[j:i + 1].max()); trig = float(H.h[i] if s > 0 else H.l[i])
        for m in range(int(H.m[i]) + 1, end + 1):
            if not np.isfinite(D.C[m]): continue
            if s * ((D.L[m] if s > 0 else D.H[m]) - ext) <= 0: return
            if s * ((D.H[m] if s > 0 else D.L[m]) - trig) > 0:
                st = P.stop_by(D, s, m, ext, 5, 90); out.append(I(D, s, m, st, rr=Q["rr_t"], ref=trig, max_wins=1, tag=f"trap at {lv:.0f}")); return
    for lv in _four(D, H):
        a = 1 if D.open > lv else -1; b = None; s = -a                         # a: the side the price comes from
        for i in idx:
            if b is None:
                if a * ((H.l[i] if a > 0 else H.h[i]) - lv) >= 0: continue
                if a * (H.c[i] - lv) > 0: trap(lv, a, i, i); break
                b = i; continue
            if a * (H.c[i] - lv) > 0: trap(lv, a, b, i); break
            x = H.h[b:i] if s > 0 else -H.l[b:i]; t = b + int(np.argmax(x)); top = float(H.h[t] if s > 0 else H.l[t]); pb = float(H.l[t + 1:i + 1].min() if s > 0 else H.h[t + 1:i + 1].max())
            if s * (pb - lv) <= Q["tol"] * lv and s * (H.c[i] - (top + pb) / 2) > 0:
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, pb), rr=Q["rr_t"], max_wins=1, tag=f"retest of {lv:.0f}")); break
    return _order(out)


@strat("V40", "NIFTY and Bank Nifty break the day's low or high together (Booming Bulls)", "buy",
       P=dict(maxn=2, t0="09:59", t1="14:45", rr_t=2.0),
       notes="From 10:00 on, 5-minute candles of NIFTY and Bank Nifty side by side. When the same red candle closes below the day's low in both, the ATM put is "
             "bought; when the same green candle closes above the day's high in both, the call. If only one of them breaks there is no trade. Stop just "
             "beyond that candle, target twice the risk, at most two trades a day.",
       filled="The trader shorts the weaker of the two; only NIFTY options are recorded, so NIFTY's put or call is bought even when Bank Nifty is the weaker one. "
              "Candle size, stop, target and strike were not given: 5 minutes, 10 to 40 NIFTY points beyond the candle, 1:2, ATM. A break is a close beyond the "
              "earlier low or high of the day; yesterday's low, broken too on one of the trader's days, is not required.")
def _(D, Q):
    if D.bn is None: return []
    H, N = D.bars(5), D.bn.bars(5); out = []
    for j in range(1, H.n):
        if not (np.isfinite(H.c[j]) and np.isfinite(N.c[j])) or H.e[j] < T("09:59"): continue
        for s in (1, -1):
            if all(s * (B.c[j] - (np.nanmax(B.h[:j]) if s > 0 else np.nanmin(B.l[:j]))) > 0 and s * (B.c[j] - B.o[j]) > 0 for B in (H, N)):
                m = int(H.e[j]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[j] if s > 0 else H.h[j]), rr=Q["rr_t"], tag="both indices break"))
    return out


@strat("V53", "Gap filled, then back to the day's open (HOLD with Priyank Live)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", hold=120, flat=.15),
       notes="The day opens with a gap and NIFTY then trades back to yesterday's close, so the gap is filled. From there the price is expected to return to the "
             "day's open. After a gap down: the first 5-minute candle that closes back below yesterday's close and below the 21 EMA buys the ATM put; "
             "after a gap up the mirror buys the call. Half leaves at 1.5 times the risk and the stop goes to the entry, the rest at the day's open; out "
             "after two hours at the latest.",
       filled="The rule only picks the side; the entry is the trader's own 21 EMA on 5 minutes (the other one, RSI divergence on 1 minute, is not used). The stop "
              "was only on the screen: just beyond yesterday's close, 10 to 40 NIFTY points. A gap is 0.15% or more. If the open is nearer than the risk there is "
              "no trade. 'Up to about two hours' is used as the time limit. ATM strike.")
def _(D, Q):
    s = P.gap_kind(D, Q["flat"]); out = []
    if not s: return []
    with np.errstate(invalid="ignore"): f = np.flatnonzero(D.H >= D.PC if s < 0 else D.L <= D.PC)
    if not len(f): return []
    H = P.hist(D, 5); e = H.ind("ema", 21); on = False
    for i in H.today("09:20", "14:45"):
        ok = H.m[i] >= f[0] and s * (H.c[i] - e[i]) > 0 and s * (H.c[i] - D.PC) > 0 and P.color(H, i) == s
        if ok and not on:
            m = int(H.m[i]); st = P.stop_by(D, s, m, D.PC); c = float(D.Cf[m]); r, d = abs(c - st), s * (D.open - c)
            if d > 1.5 * r: out.append(I(D, s, m, st, rr=1.5, itgt2=D.open, ibe=1.5, tag="gap filled, back to the open"))
            elif d >= r: out.append(I(D, s, m, st, tgt=D.open, tag="gap filled, back to the open"))
        on = ok if H.m[i] >= f[0] else False
    return out


@strat("V56-1", "Reading the first 5-minute candle after a gap (Fearless Trader Shivam)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", flat=.15, wick=.4, at=5.0, rr_t=2.0),
       notes="Only on gap days; the first 5-minute candle is read. Strong green: buy the ATM call on a small 1-minute pullback; the put only if the price falls "
             "below that candle and stays there for three minutes. Strong red: the put after a gap up when its low breaks and holds; the call only once its high "
             "has broken and held. Small or doji: after a gap up the put when the low breaks or when a poke above the high falls back; after a gap down the call when "
             "the high breaks. Puts after a gap up aim at the gap fill, all others at twice the risk.",
       filled="No stop was given: the other end of the first candle, 10 to 40 NIFTY points. 'Strong' is a body bigger than yesterday's average candle with a wick "
              "against the move of at most two fifths of it; everything else counts as small. The day is skipped when the candle's high or low sits within 5 "
              "points of a day's high or low of the last five days or yesterday's close, except for a bounce from such a support in an uptrend after a gap down. "
              "One lot always, so the half and quarter sizes are left out, and so is the glance at the 9:30 candle, whose use is not explained.")
def _(D, Q):
    g = P.gap_kind(D, Q["flat"]); H = P.hist(D, 5); i0 = H.off
    if not g or not np.isfinite(H.c[i0]): return []
    o, h, l, c = (float(x[i0]) for x in (H.o, H.h, H.l, H.c)); y = H.day == 1; body = abs(c - o); end = T("14:45"); ev = []
    kind = (1 if c > o else -1) if body > np.mean(np.abs(H.c[y] - H.o[y])) and (o - l if c > o else h - o) <= Q["wick"] * body else 0
    L = list(D.daily_series(5)[:, 1:3].ravel()) + [D.PC]; at = lambda x: min(abs(x - v) for v in L) <= Q["at"]
    if g < 0 and (at(o) or at(l)) and P.day_view(D) > 0:                       # support in an uptrend: the bounce
        i = next((i for i in H.today("09:15", "14:45") if P.color(H, i) > 0 and H.c[i] > l), None)
        if i is not None: ev.append((1, int(H.m[i]), "bounce from support"))
    elif at(h) or at(l): return []
    else:
        low, high = _held(D, l, -1, 5, end), _held(D, h, 1, 5, end)
        if kind > 0: ev += [(1, _dip(D, 1, 5, end, (h + l) / 2), "pullback after a strong candle"), (-1, low, "first candle's low broken")]
        elif kind < 0: ev += [(1, high, "first candle's high broken")] + ([(-1, low, "first candle's low broken")] if g > 0 else [])
        elif g > 0:
            t = next((i for i in H.today("09:20", "14:45") if H.h[i] > h > H.c[i]), None); ev += [(-1, low, "doji low broken"), (-1, int(H.m[t]) if t is not None else None, "trap above the doji")]
        else: ev.append((1, high, "doji high broken"))
    out = []
    for s, m, why in ev:
        if m is None: continue
        st = P.stop_by(D, s, m, l if s > 0 else h); fill = g > 0 and s < 0 and D.Cf[m] - D.PC >= abs(D.Cf[m] - st)
        out.append(I(D, s, m, st, tgt=D.PC, tag=why) if fill else I(D, s, m, st, rr=Q["rr_t"], tag=why))
    return _order(out)


@strat("V56-2", "Flat open: wait for a new range, trade its break (Fearless Trader Shivam)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", flat=.15, n=3, rr_t=2.0),
       notes="When NIFTY opens flat (within 0.15% of yesterday's close) and inside yesterday's range, the first 5-minute candle is not read and nothing is done "
             "at the open. The candles after it build a new range, at least three of them. The first 5-minute close above that range buys the ATM call, the "
             "first close below it the put. Stop at the other end of the range, target twice the risk, at most two trades a day.",
       filled="How flat 'flat' is, how the new range is measured and all exits were left open: 0.15%, the high and low of all candles since 9:20 (after a break the "
              "count starts again), a stop of 10 to 40 NIFTY points and 1:2. ATM option of this week, 9:20 to 14:45.")
def _(D, Q):
    if not np.isfinite(D.gap) or P.gap_kind(D, Q["flat"]) or P.open_where(D) != "inside": return []
    H = P.hist(D, 5); out = []; a = H.off + 1
    for i in H.today("09:20", "14:45"):
        if i - a < Q["n"]: continue
        hi, lo = float(H.h[a:i].max()), float(H.l[a:i].min()); s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if s: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi), rr=Q["rr_t"], tag="break of the new range")); a = i
    return out


def _steps(D, Q, pos, m):
    """the trader's rupee steps: the stop is tightened once the option is a little up, and goes to the buying price after a larger gain"""
    p, x, e = pos.price(0, m), pos.x, pos.legs[0]["in"]
    if not p == p: return None
    x["top"] = max(x.get("top", e), p); g = x["top"] - e; st = e if g >= Q["up2"] else e - Q["sl2"] if g >= Q["up1"] else None
    return "stop moved up" if st is not None and p <= st else None


@strat("V110", "Rejection at a round level in the first candle (Daily Help Trading 2.0)", "buy",
       P=dict(maxn=1, sl=26.7, sl2=16.7, up1=10.0, up2=31.7, tp=43.3, near=3.0), manage=_steps,
       notes="NIFTY gaps up over a round hundred and in the first five minutes comes down to it and turns back up: the ATM call is bought in that same minute, "
             "still inside the first candle. Stop 27 points of premium, 17 once the option is up 10 points and the buying price once it is up 32; target 43 "
             "points. If a 5-minute candle closes back under the round level the trade is closed. One trade a day; it needs a gap over a round level, so it is "
             "rare.",
       filled="Taught at 26,000: every round hundred between yesterday's close and today's open counts here. The rupee amounts (stop 8,000, then 5,000; trail from "
              "9,000 to 10,000; target 13,000) are divided by the trader's 4 lots of 75. When 'in profit' begins is not said: 10 points. The first candle is "
              "taken as 5 minutes, the strike as ATM. Only the call side is taught.")
def _(D, Q):
    lv = math.floor(D.open / 100) * 100.0 if np.isfinite(D.open) else math.nan
    if not D.PC < lv <= D.open: return []
    ex = sig_from(D, 5, D.bars(5).c < lv)
    for m in range(5):
        if np.isfinite(D.C[m]) and np.nanmin(D.L[:m + 1]) <= lv + Q["near"] and D.C[m] > lv and D.C[m] > D.O[m]:
            return [{"s": 1, "m": m, "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "sig": ex, "tag": f"rejection at {lv:.0f}"}]
    return []


# ------------------------------------------------------------------------------------------------------ part 2
@strat("V111-2", "Sweep of the first red 1-minute candle, then reversal (Upsurge Club)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", prem=40.0, wait=15, w=10),
       notes="The first red 1-minute candle after 9:16 is marked. NIFTY goes below its low, but within 15 minutes a green candle closes back above the middle of the "
             "red one: the call that costs about Rs 40 is bought as soon as it trades above the middle top of the W on its own chart. The mirror above the "
             "red candle's high buys the put. Out when a 1-minute candle closes beyond the end of the sweep (a wick does not count); the trader then turns to the "
             "other side once. Target: double the price paid.",
       filled="The put side is only hinted at: the mirror is played. How long a sweep may last is not said: 15 minutes, a longer stay counts as a real break. "
              "The W is read as two dips of the option with a top between them, which must be passed within 10 minutes. After turning round, the exit is a close "
              "back through the middle of the red candle. The red candle comes from a paid indicator: here the first red one from 9:16 to 9:25.")
def _(D, Q):
    r = next((k for k in range(1, 11) if np.isfinite(D.C[k]) and D.C[k] < D.O[k]), None); out = []
    if r is None: return []
    hi, lo = float(D.H[r]), float(D.L[r]); mid = (hi + lo) / 2; end = T("14:45")

    def buy(s, m, K, lv, **kw): return {"s": s, "m": m, "K": K, "e": 0, "ptgt_x": 1.0, "sig": close_beyond(D, lv, s), **kw}
    for s, lv in ((1, lo), (-1, hi)):
        X, ext = (D.L, np.nanmin) if s > 0 else (D.H, np.nanmax)
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (X[r + 1:end] - lv) < 0)
        if not len(f): continue
        b = r + 1 + int(f[0]); m = next((q for q in range(b, min(b + Q["wait"], end) + 1) if s * (D.C[q] - mid) > 0 and s * (D.C[q] - D.O[q]) > 0), None)
        K = D.by_premium(s, m, Q["prem"], 0) if m is not None else None
        if K is None: continue
        far = float(ext(X[b:m + 1])); cf = D.opt(s, K, 0)["cf"]
        if not np.isfinite(cf[r:m + 1]).all(): continue
        t = r + int(np.argmin(cf[r:m + 1])); top = float(cf[r:t + 1].max()); q = None
        for x in range(m, min(m + Q["w"], end) + 1):
            if not np.isfinite(D.C[x]) or s * (D.C[x] - far) < 0: break
            if cf[x] > top: q = x; break
        if q is None: continue
        out.append(buy(s, q, K, far, tag="sweep failed"))
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (D.C[q + 1:end] - far) < 0)
        if len(f):
            z = q + 1 + int(f[0]); K = D.by_premium(-s, z, Q["prem"], 0)
            if K is not None: out.append(buy(-s, z, K, mid, after="signal", tag="turned to the other side"))
    return _order(out)


@strat("V122-2", "Trap on a big first 15-minute candle (Upsurge Club; stock rule on NIFTY)", "buy",
       P=dict(strike="otm1", maxn=1, big=1.1, trail_=.17),
       notes="NIFTY's first 15-minute candle is red and bigger than usual, but the second one is green and does not touch its low: a trap for the sellers. If "
             "the second candle closes above the day's average price, the call one strike out is bought at 9:45; if not, at the moment the third candle passes "
             "the second one's high. Out on a 15-minute close below the second candle's low; target the first candle's high. Once the option is up 17% its "
             "stop goes to cost and follows. The mirror after a big green candle buys the put. This comes about once a month.",
       filled="Taught on the day's top-loser share with a first candle of 7 to 9% and its options; those are not recorded and NIFTY never moves that much, so "
              "it runs on NIFTY when the first candle is at least 1.1 times its average of the last 10 days. The nearer of the two stops is used. The Rs 10 "
              "gain for the trailing stop is 17% of the trader's Rs 58 option. The put side was only mentioned. The half hour was how long the example took.")
def _(D, Q):
    B = D.bars(15); A = D.IX.bars_all(15)
    if not np.isfinite(B.c[1]): return []
    x = (A["h"] - A["l"])[max(D.ix - 10, 0):D.ix, 0]; r = B.h[0] - B.l[0]; s = 1 if B.c[0] < B.o[0] else -1
    if not r >= Q["big"] * np.nanmean(x) or abs(B.c[0] - B.o[0]) < .5 * r or not s * (B.c[1] - B.o[1]) > 0: return []
    near, front, tgt = (B.l, B.h[1], B.h[0]) if s > 0 else (B.h, B.l[1], B.l[0])
    if not s * (near[1] - near[0]) > 0: return []
    m = 29
    if not s * (B.c[1] - vwap_arr(D)[29]) > 0:
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * ((D.H if s > 0 else D.L)[30:45] - front) > 0)
        if not len(f): return []
        m = 30 + int(f[0])
    if s * (tgt - D.Cf[m]) < 5: return []
    with np.errstate(invalid="ignore"): ex = sig_from(D, 15, s * (B.c - near[1]) < 0)
    return [I(D, s, m, tgt=float(tgt), sig=ex, trail_x=(Q["trail_"], Q["trail_"]), tag="trap of the first candle")]


def _join(D, Q, pos, m):
    """V158: a lot more on a pullback into the opening range (twice at most), all but one sold at the marked level, the last one trailed"""
    s, x, L = pos.s, pos.x, pos.legs; n = pos.m0 + 1
    if n < 1 or not np.isfinite(D.C[m]): return None
    hi, lo = float(np.nanmax(D.H[:n])), float(np.nanmin(D.L[:n])); front = hi if s > 0 else lo; held = [i for i, g in enumerate(L) if g["open"]]
    if "lv" not in x: v = P.around(P.sr(D, pos.m0), front, 10)[0 if s > 0 else 1]; x["lv"] = float(v if v == v else front + s * 50)
    if not x.get("part"):
        if len(held) > 1 and s * ((D.H[m] if s > 0 else D.L[m]) - x["lv"]) >= 0:
            x["part"] = 1; return [("close", i, "marked level reached") for i in held[:-1]]
        if (m + 1) % 3 == 0 and m >= n + 2 and x.get("adds", 0) < 2 and s * (D.C[m] - D.O[m - 2]) < 0 and lo < D.C[m] < hi:
            x["adds"] = x.get("adds", 0) + 1; return [("open", s, L[0]["K"], 1, 0, 1)]
        return None
    p = pos.price(held[-1], m) if held else math.nan
    if not p == p: return None
    x["top"] = max(x.get("top", p), p); return "trailing stop" if p <= x["top"] - Q["dist"] else None


@strat("V158", "Join the first strong move after a flat open (Options Scalping)", "buy",
       P=dict(maxn=1, flat=.15, move=.2, dist=12.0), manage=_join,
       notes="NIFTY opens flat and nothing is done until one side shows strength in the first 15 minutes: a full-bodied 3-minute candle at least 0.2% away from "
             "the open. Two lots of the ATM call (or put) are bought with it. On each pullback candle that closes inside the opening range one more lot is "
             "added, four in all. When NIFTY reaches the next level beyond that range all lots but one are sold; the last one is sold when it falls 12 "
             "points from its best price. Stop for everything: the far end of the opening range.",
       filled="How strong is strong enough was judged by eye (the example moved about 100 points in three minutes): 0.2% is ours. The 'marked level' is the next "
              "support or resistance beyond the opening range. The trailing distance is read off the example (stop at 100, sales at 111 and 114). The put "
              "side has no details: the mirror. The open-interest tool with its 'open highs' is not recorded. Flat is within 0.15%. ATM of this week.")
def _(D, Q):
    if not np.isfinite(D.gap) or P.gap_kind(D, Q["flat"]): return []
    for m in (2, 5, 8, 11, 14):
        w = slice(m - 2, m + 1)
        if not np.isfinite(D.C[w]).all(): continue
        o, c, r = D.O[m - 2], D.C[m], D.H[w].max() - D.L[w].min(); s = 1 if c > o else -1
        if s * (c - D.open) < Q["move"] / 100 * D.open or abs(c - o) < .6 * r: continue
        K = D.atm(m); st = float(np.nanmin(D.L[:m + 1]) - 1 if s > 0 else np.nanmax(D.H[:m + 1]) + 1)
        return [legs_intent(m, [(s, K, 1), (s, K, 1)], dir=s, istop=st, tag="first strong move")] if D.opt(s, K, 0) is not None else []
    return []


@strat("V164-1", "Second 5-minute candle red: no trade inside it (Trade With Dr Devendra)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:25", t1="14:45", rr_t=2.0),
       notes="The first 5-minute candle is skipped. If the second one is red, its high and low are marked; between them there is no trade. Below it, with NIFTY also under its "
             "30-candle average, the ATM put is bought when it closes above the top of its own 9:20 candle. Above it, the ATM call is bought when it closes "
             "above the high of its own red 9:20 candle. Stop just under that candle on the option's own chart, target twice the risk.",
       filled="No stop or target was given. The captions name 'the support under the green candle' as the put's level: here the put must pass the top of that candle, as "
              "the call must, and the support under it is the stop. Days with a green second candle have no trade, as only the red one is taught. The gap measured "
              "with the Fibonacci tool is left out: how it changes the trade is not said. Strike: ATM at 9:25.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off + 1; out = []
    if not np.isfinite(H.c[a]) or not H.c[a] < H.o[a]: return []
    av = H.ind("sma", 30); K = D.atm(9)
    for s in (1, -1):
        o = D.opt(s, K, 0)
        if o is None: continue
        b = opt_bars(o, 5); hi, lo = float(b["h"][1]), float(b["l"][1]); on = False
        if not hi > lo: continue
        for i in H.today("09:25", "14:45"):
            c = float(b["c"][i - H.off]); ok = c > hi and (H.c[i] > H.h[a] if s > 0 else H.c[i] < H.l[a] and H.c[i] < av[i])
            if ok and not on: st = max(lo - .5, .05); out.append(opt_intent(s, int(H.m[i]), K, 0, stop=st, tgt=c + Q["rr_t"] * (c - st), tag="red bar left " + ("upwards" if s > 0 else "downwards")))
            on = ok
    return _order(out)


@strat("V177-2", "Gap day: break of the first three 9-minute candles (Sankalp, Vijay Thakkar)", "buy",
       P=dict(maxn=2, t0="09:42", t1="14:45", gap_pts=65.0, r1=1.0, r2=3.0),
       notes="Only when NIFTY opens at least 65 points away from yesterday's close. Nothing is bought at the open: the high and low of the first three 9-minute candles (27 "
             "minutes) are marked. A close above them buys the ATM call if the candle also stands above the 33 EMA band, RSI is over 55 and the price is above the "
             "day's average; the mirror with RSI under 45 buys the put. Stop at the other end of the signal candle; half leaves at 1:1 and the stop "
             "goes to cost, half runs to 1:3.",
       filled="The gap was named loosely as 50 to 80 points: 65 is the middle. If RSI or the band confirms later than the break, the trade is taken then, as "
              "the trader waited for RSI. Stop and targets were not given for this version: those of the trader's main setup are used. The small scalps between "
              "the range and the band are left out. NIFTY's own average of the day stands in for VWAP.")
def _(D, Q):
    if not abs(D.open - D.PC) >= Q["gap_pts"]: return []
    H = P.hist(D, 9); a = H.off
    if not np.isfinite(H.c[a:a + 3]).all(): return []
    hi, lo = float(H.h[a:a + 3].max()), float(H.l[a:a + 3].min()); eh, el, rs = H.ind("ema", 33, "h"), H.ind("ema", 33, "l"), H.ind("rsi", 14); vw = vwap_arr(D); out = []; on = {1: False, -1: False}
    for i in H.today("09:42", "14:45"):
        m = int(H.m[i]); c = float(H.c[i]); ok = {1: c > hi and min(H.o[i], c) > eh[i] and rs[i] > 55 and c > vw[m], -1: c < lo and max(H.o[i], c) < el[i] and rs[i] < 45 and c < vw[m]}
        for s in (1, -1):
            st = float(H.l[i] if s > 0 else H.h[i])
            if ok[s] and not on[s] and abs(c - st) >= 3: out.append(I(D, s, m, st, rr=Q["r1"], itgt2=c + s * Q["r2"] * abs(c - st), ibe=Q["r1"], tag="27-minute range broken"))
        on = ok
    return out


def _hedge(D, Q, pos, m):
    """V203: once the call has lost half of the way to its stop, the put as far out is bought beside it"""
    a = pos.legs[0]; p = pos.price(0, m)
    if pos.x.get("h") or not a["open"] or a["stop"] is None or not p <= a["in"] - .5 * (a["in"] - a["stop"]): return None
    K = P.strike(D, -1, m, Q["out_"]); pos.x["h"] = 1; return [("open", -1, K, 1, 0, 1)] if K is not None else None


@strat("V203", "Top gainers at 9:25, bullish 10-minute candle, far call (A&A Trading Blog; stock rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=1, tx="12:00", out_=250, huge=1.8, rr_t=3.0), manage=_hedge,
       notes="At 9:25 the two strongest NIFTY 50 shares are looked at. If one of them has a bullish green first 10-minute candle and NIFTY's own first 10-minute candle is "
             "green too, a NIFTY call 250 points out of the money is bought as the next candle opens. Stop at the low of the call's own first candle, or 60% of that "
             "candle when it is very big; target three times the risk; out at 12:00. If the call loses half of the way to its stop, a put 250 points out is bought "
             "as a hedge and kept to 12:00.",
       filled="Taught on share options, which are not recorded: the shares only give the condition and NIFTY is traded. The trader's strikes 5 to 10% out on monthly share "
              "options become about 1% on this week's NIFTY. Exits were chosen by eye near 1:3. Bullish means a body of at least half the candle. No trade when NIFTY's "
              "candle is over 1.8 times its usual size. A 'very big' option candle is over 40% of the price. The hedge's trigger and exit are ours.")
def _(D, Q):
    c = candle(D, "09:15", 10); mv = D.moves(9)
    if c is None or not mv or not c["c"] - c["o"] >= .5 * (c["h"] - c["l"]) > 0: return []
    A = D.IX.bars_all(10)
    if c["h"] - c["l"] > Q["huge"] * np.nanmean((A["h"] - A["l"])[max(D.ix - 10, 0):D.ix, 0]): return []
    def good(n):
        x = D.stk(n); return x is not None and np.isfinite(x["c"][:2]).all() and x["c"][1] - x["o"][0] >= .5 * (np.max(x["h"][:2]) - np.min(x["l"][:2])) > 0
    K = P.strike(D, 1, 9, Q["out_"])
    if K is None or not any(good(n) for n in sorted(mv, key=lambda k: -mv[k])[:2]): return []
    o = D.opt(1, K, 0); w = np.append(o["cf"][:10], o["o"][0]); w = w[np.isfinite(w)]; p = float(o["cf"][9])
    if not p == p: return []
    hi, lo = float(w.max()), float(w.min()); st = hi - .6 * (hi - lo) if hi - lo > .4 * p else lo; st = max(min(st, p * .95), .05)
    return [opt_intent(1, 9, K, 0, stop=st, tgt=p + Q["rr_t"] * (p - st), tag="top gainers bullish")] if p > st else []


@strat("V205", "9:25 range breakout with both indices (Neha Gupta, Upsurge Club; stock rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:26", t1="10:30", tx="11:30", gap_max=.5, tp=.25, near=15.0),
       notes="From 9:15 to 9:25 NIFTY and Bank Nifty must both stand above (or both below) yesterday's close. The high and low of NIFTY's 1-minute candle bodies in "
             "those ten minutes are marked, wicks ignored. When a 3-minute candle closes beyond them in that direction, the ATM option is bought. Stop at the option's own "
             "lowest price of the ten minutes. Half leaves after 0.25% of NIFTY (about 60 points), the rest when a 3-minute candle closes back through the 9 EMA. "
             "No new trade after 10:30, out at 11:30.",
       filled="Taught on a share from the top gainers or losers; their options are not recorded, so NIFTY itself is traded. The trader's 10 to 12 points on a "
              "2,170-rupee share are 0.5%, halved because an index moves about half as much. No trade after a gap over 0.5%, or when yesterday's high (low) lies "
              "within 15 points ahead. The early move of 4 to 5% that rules out a share does not happen on NIFTY. Rising volume is only 'ideal' and is not required. The "
              "option's stop is at least 5 points away.")
def _(D, Q):
    if D.bn is None or not np.isfinite(D.C[:10]).all(): return []
    a, b = D.Cf[9] - D.PC, D.bn.Cf[9] - D.bn.PC; s = 1 if a > 0 and b > 0 else -1 if a < 0 and b < 0 else 0
    if not s: return []
    lv = float(np.maximum(D.O[:10], D.C[:10]).max() if s > 0 else np.minimum(D.O[:10], D.C[:10]).min()); B = D.bars(3); e9 = D.ind("ema", 3, 9); out = []; edge = D.PH if s > 0 else D.PL
    with np.errstate(invalid="ignore"): back = s * (B.c - e9) < 0
    for j in range(3, B.n):
        m = int(B.e[j]); c = float(B.c[j])
        if m > T("10:30") or not np.isfinite(c): break
        if not s * (c - lv) > 0 or s * (B.c[j - 1] - lv) > 0 or 0 < s * (edge - c) <= Q["near"]: continue
        K = D.atm(m); o = D.opt(s, K, 0)
        if o is None or not np.isfinite(o["cf"][:10]).any(): continue
        p = float(o["cf"][m]); tg = c + s * Q["tp"] / 100 * c
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * ((D.H if s > 0 else D.L)[m + 1:] - tg) >= 0)
        hit = m + 1 + int(f[0]) if len(f) else 999
        out.append(I(D, s, m, tgt=tg, itgt2=None, K=K, e=0, pstop=max(min(float(np.nanmin(o["cf"][:10])), p - 5), .05), sig=sig_from(D, 3, back & (B.e > hit)), tag="9:25 range broken"))
    return out


def _month_end(D, n=2):
    """within n sessions before, on or after a monthly expiry (the last weekly one of a month)"""
    from datetime import date, timedelta
    e = date.fromisoformat(D.near); p = e - timedelta(days=7)
    return (D.next[:7] != D.near[:7] and D.dte <= n) or (p.month != e.month and E.sessions_to(p.isoformat(), D.d) <= n)


def _oi_growth(D, m, width=3):
    """% change of this week's open contracts near the money since yesterday's close; NaN if yesterday was not recorded"""
    a = D.atm(m); x = y = 0.0
    for K in range(a - 50 * width, a + 50 * width + 1, 50):
        for s in (1, -1):
            p = D.opt_prev(s, K, 0); u = P.oi_at(D, s, K, m); v = E.last_val(p["oi"], 374) if p is not None else math.nan
            if u == u and v == v: x += u; y += v
    return 100 * (x / y - 1) if y > 0 else math.nan


@strat("V211", "9:25 movers with rising open interest, 9:25 high break (Harsh Bhagat; stock rule on NIFTY)", "buy",
       P=dict(strike="otm2", maxn=2, t0="09:26", t1="10:30", mv=2.0, oi=7.0),
       notes="At 9:25 at least one NIFTY 50 share must be up 2% (for calls) or down 2% (for puts), and open contracts must have grown by more than 7% since yesterday. If "
             "NIFTY's first 10-minute candle is green both sides may be traded, if it is red only puts. A 5-minute close beyond that candle's high (low) before "
             "10:30 buys the option 100 points out, unless NIFTY has already given back half of its first move. No price stop and no target, as taught: "
             "out when two 5-minute candles in a row close beyond the 8-candle average, else at 3:15 pm.",
       filled="Taught on single shares and their options; those are not recorded, so the shares give the condition and NIFTY's chart the entry. A share's open interest is "
              "not recorded either: this week's NIFTY options near the money stand in (skipped if yesterday is unknown). 2% out on a monthly share option becomes 100 "
              "points for a week. Puts trigger at the low. No trade from two sessions before to two after a monthly expiry. The 8 average runs on 5 minutes.")
def _(D, Q):
    c = candle(D, "09:15", 10); mv = D.moves(9)
    if c is None or not mv or _month_end(D): return []
    side = ([1] if max(mv.values()) >= Q["mv"] and c["c"] > c["o"] else []) + ([-1] if min(mv.values()) <= -Q["mv"] else [])
    if not side or _oi_growth(D, 9) <= Q["oi"]: return []
    H = P.hist(D, 5); av = H.ind("sma", 8); a = H.off; out = []
    for s in side:
        lv = c["h"] if s > 0 else c["l"]; half = (D.open + lv) / 2; X = D.L if s > 0 else D.H; ex = np.zeros(375, bool)
        for i in H.today("09:15", "15:14"): ex[int(H.m[i])] = s * (H.c[i] - av[i]) < 0 and s * (H.c[i - 1] - av[i - 1]) < 0
        for i in _breaks(H, lv, s, a + 2):
            m = int(H.m[i])
            if m > T("10:30"): break
            t = H.t0[i]                                                       # the minutes between 9:25 and the breaking candle
            if t > 10 and (s * (X[10:t] - half)).min() <= 0: break
            out.append({"s": s, "m": m, "ref": float(D.Cf[m]), "sig": ex, "tag": "9:25 " + ("high" if s > 0 else "low") + " broken"})
    return _order(out)


@strat("V212", "9:21 entry with the day's strongest sector (Amarlal Bhatia, Upsurge Club; stock rule on NIFTY)", "buy",
       P=dict(maxn=1, tx="10:00", full=.5, small=.25),
       notes="At 9:20 the sectors of the NIFTY 50 are ranked by their average move. If the strongest one is up more than the weakest is down and most of its shares are green, "
             "the ATM call is bought at 9:21, with no other signal; if the weakest one moves more and most of its shares are red, the put. Target and stop are "
             "equally far: 0.5% of NIFTY when NIFTY stands on the trade's side of yesterday's close, 0.25% when it does not. A target at a round hundred is "
             "set 5 points before it. Out by 10:00.",
       filled="Taught on the top share of the top sector and its options, which are not recorded: the sector ranking picks the side and NIFTY is traded. The share's 1% "
              "(half a percent against NIFTY) is halved, as an index moves about half as much. The heatmap is replaced by the average moves of the NIFTY 50 shares in eight "
              "sectors. When neither target nor stop is hit the trade ends at 10:00, the trader's outer limit.")
def _(D, Q):
    sec = {k: v for k, v in D.sectors(4).items() if k != "other"}; mv = D.moves(4); m = 5
    if not sec or not np.isfinite(D.C[m]): return []
    top, low = max(sec, key=sec.get), min(sec, key=sec.get); s, k = (1, top) if sec[top] >= -sec[low] else (-1, low); v = [mv[n] for n in E.SECTORS[k] if n in mv]
    if not s * sec[k] > 0 or sum(s * x > 0 for x in v) <= len(v) / 2: return []
    c = float(D.Cf[m]); d = c * (Q["full"] if s * (c - D.PC) > 0 else Q["small"]) / 100; tg = c + s * d; n = round(tg / 100) * 100
    return [I(D, s, m, c - s * d, tgt=n - s * 5 if abs(tg - n) <= 5 else tg, tag=f"{k} leads")]


@strat("V221-2", "Trap after a break of yesterday's range that RSI does not confirm (Bharat Jhunjhunwala)", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", rr_t=2.0),
       notes="15-minute NIFTY. A candle closes above yesterday's high, but RSI (14) stays under 60 and is lower than it was at yesterday's highest close, although the price is "
             "higher. When the price then falls back into yesterday's range and below that breakout candle, the ATM put is bought. Stop above the top of the "
             "trap, target twice the risk. The mirror below yesterday's low (RSI not under 40) buys the call. It needs a weak breakout first, so it "
             "trades only a few times a month.",
       filled="Taught as a short on Bank Nifty; here a NIFTY option is bought. RSI length (14), the exact stop (1 point beyond the highest price since the break), the target and "
              "the mirror are ours. RSI falling under 40 on the way back is only further proof for the trader and is not required.")
def _(D, Q):
    H = P.hist(D, 15); r = H.ind("rsi", 14); y = np.flatnonzero(H.day == 1); out = []; end = T("14:45")
    if not len(y): return []
    for q, lv in ((1, D.PH), (-1, D.PL)):                                       # q: the side of the false break
        z = y[int(np.argmax(q * H.c[y]))]
        for b in _breaks(H, lv, q, H.off):
            trig = float(min(H.l[b], lv) if q > 0 else max(H.h[b], lv)); X = D.L if q > 0 else D.H
            for m in range(int(H.m[b]) + 1, end + 1):
                i = P.at(H, m - 1)
                if not np.isfinite(D.C[m]): continue
                if q * (r[i] - 50) >= 10: break                                 # RSI has confirmed the break after all
                if q * (X[m] - trig) >= 0: continue
                k = b + int(np.argmax(q * H.c[b:i + 1]))
                if q * (r[k] - r[z]) < 0:
                    top = float(np.nanmax(D.H[H.t0[b]:m + 1]) + 1 if q > 0 else np.nanmin(D.L[H.t0[b]:m + 1]) - 1); out.append(I(D, -q, m, top, rr=Q["rr_t"], tag="unconfirmed break failed"))
                break
    return _order(out)


@strat("V221-3", "Pullback to the opening gap with RSI holding 40 (Bharat Jhunjhunwala)", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", flat=.15, rr_t=2.0),
       notes="15-minute NIFTY after a gap up. The price closes above yesterday's high, comes back to the edge of the opening gap (today's open) and a green candle closes "
             "above it, while RSI (14) has stayed over 40 all the time: the ATM call is bought. The trade ends when the gap is filled, that is at yesterday's close; "
             "target twice that risk. After a gap down the mirror with RSI under 60 buys the put. It needs a gap, a break and a pullback on one day, so it "
             "is not frequent.",
       filled="Taught with futures; here the option is bought. Entry candle and target were not given: the first 15-minute candle that touches the gap and closes away from it, "
              "and 1:2. The stop is the trader's own rule 'if the gap fills, get out'. RSI length is taken as 14; a gap is 0.15% or more.")
def _(D, Q):
    s = P.gap_kind(D, Q["flat"])
    if not s: return []
    H = P.hist(D, 15); r = H.ind("rsi", 14); idx = H.today("09:15", "14:45"); b = P.break_at(H, D.PH if s > 0 else D.PL, s, idx)
    if b is None: return []
    for i in range(b + 1, idx[-1] + 1):
        if not s * (r[i] - 50) > -10 or s * ((H.l[i] if s > 0 else H.h[i]) - D.PC) <= 0: return []
        if s * ((H.l[i] if s > 0 else H.h[i]) - D.open) <= .0004 * D.open and s * (H.c[i] - D.open) > 0 and P.color(H, i) == s:
            return [I(D, s, int(H.m[i]), D.PC, rr=Q["rr_t"], tag="gap held")]
    return []


@strat("V227-1", "Balance point of the first 5-minute candle, bought on the retest (Dr. Devendra, Upsurge Club)", "buy",
       P=dict(maxn=3, t0="09:20", t1="12:00", rr_t=2.0),
       notes="The first 5-minute candle is not traded; its balance zone (0.44 to 0.56 of the candle) is marked. If the candle was red and NIFTY's 5-minute closes stay below the "
             "middle, the put is bought when a 1-minute candle comes back up to the zone and closes red below it. If a 5-minute candle closes above the middle, the call is "
             "bought on the way back down to the zone in the same manner. Stop just beyond the zone, target twice the risk. Mornings only, at most three trades.",
       filled="Stop and target were not given in numbers: 10 to 40 NIFTY points beyond the zone, and 1:2, the middle of the 1:1 to 1:3 seen in the example. Before every retest a "
              "whole 1-minute candle must have been outside the zone. A missed retest is followed by the next one, as the trader says. 'Morning' ends at 12:00. "
              "ATM option of this week.")
def _(D, Q):
    B = D.bars(5); out = []
    if not np.isfinite(B.c[0]) or not B.h[0] > B.l[0]: return []
    r = B.h[0] - B.l[0]; lo, mid, hi = (float(B.l[0] + f * r) for f in (.44, .5, .56)); away = False; was = 0
    for m in range(5, T("12:00") + 1):
        if not np.isfinite(D.C[m]): continue
        c = B.c[B.at(m)]; s = 1 if c > mid else -1 if c < mid and B.c[0] < B.o[0] else 0
        if s != was: away, was = False, s
        if not s: continue
        near, edge = (D.L[m], hi) if s > 0 else (D.H[m], lo)
        if s * (near - edge) > 0: away = True
        elif away and s * (D.C[m] - edge) > 0 and s * (D.C[m] - D.O[m]) > 0: out.append(I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi), rr=Q["rr_t"], tag="retest of the balance zone")); away = False
    return out


# ------------------------------------------------------------------------------------------------------ part 3
@strat("V236-2", "Break of a narrow morning range with the daily trend (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, t0="09:30", t1="11:00", big=50.0, w=27.0, n=3, sl=20.0, tp=40.0),
       notes="Only when yesterday's close lies at least 50 NIFTY points from yesterday's high or low. In the morning NIFTY must stay inside a range of at most 27 points for "
             "three 5-minute candles. A candle that closes out of it in the direction of the daily trend buys the ATM option: call in an up trend, put in a down trend. "
             "Stop 20 NIFTY points, target 40. One trade, until 11:00.",
       filled="Taught on Bank Nifty with a 50 to 60 point range and a stop of 40 to 50 points; the points are divided by about 2.2 for NIFTY. How large the distance of "
              "yesterday must be was not said: 50 points. The daily trend is yesterday's close against its 20-day average. The target (twice the stop), the 5-minute "
              "chart, ATM and the end at 11:00 are ours.")
def _(D, Q):
    s = P.day_view(D)
    if not s or not max(D.PH - D.PC, D.PC - D.PL) >= Q["big"]: return []
    H = P.hist(D, 5); n = Q["n"]; out = []
    for i in H.today("09:30", "11:00"):
        if i - n < H.off: continue
        hi, lo = float(H.h[i - n:i].max()), float(H.l[i - n:i].min())
        if hi - lo <= Q["w"] and s * (H.c[i] - (hi if s > 0 else lo)) > 0: m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], pts=Q["tp"], tag="narrow morning range broken"))
    return out


@strat("V250-1", "Open between yesterday's close and its low or high, first break (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, t0="09:17", t1="09:45", dmin=33.0, dmax=55.0, wait=3),
       notes="Traded only when NIFTY opens between yesterday's close and yesterday's low (or between the close and the high) and those two are 33 to 55 points apart. The first "
             "three minutes are watched; then the first 1-minute close above the upper level buys the ATM call, below the lower level the ATM put. Target the next "
             "level. If NIFTY has not moved in the trade's favour after three minutes the trade is closed. Two lots with the daily trend, one against it. Such an open comes "
             "about once or twice a month.",
       filled="Taught on Bank Nifty with levels 'under or around 100 points' apart and not 60 to 70; divided by about 2.2 for NIFTY. No stop was given: 10 to 40 points, just "
              "back beyond the broken level. The next level is yesterday's other level or the next support or resistance at least as far as the stop. The trend is "
              "yesterday's close against its 20-day average. The break must come by 9:45. ATM of this week.")
def _(D, Q):
    o = D.open; pair = next(((lo, hi) for lo, hi in ((D.PL, D.PC), (D.PC, D.PH)) if lo < o < hi and Q["dmin"] <= hi - lo <= Q["dmax"]), None)
    if pair is None: return []
    lo, hi = pair; w = Q["wait"]
    for m in range(2, T("09:45") + 1):
        c = D.C[m]; s = 1 if c > hi else -1 if c < lo else 0
        if not s: continue
        st = P.stop_by(D, s, m, hi if s > 0 else lo); ex = np.zeros(375, bool); q = m + w
        ex[q] = bool(np.isfinite(D.C[q]) and s * (D.C[q] - c) <= 0)
        lv = _next(D, s, m, st, [D.PH, D.PL, D.PC]) or _next(D, s, m, st); return [I(D, s, m, st, tgt=lv, sig=ex, lots=2 if s == P.day_view(D) else 1, tag="first break of the pair of levels")]
    return []


@strat("V250-2", "Stall at yesterday's level, then the break (Art of Option Learning)", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", near=10.0, w=30.0, fast=1.5),
       notes="5-minute NIFTY. The price runs fast to yesterday's high, low or close and then stays there for two to five candles (10 to 25 minutes) in a narrow range. A candle "
             "that closes out of that range buys the ATM option in its direction. Nothing is bought while the price is still running into the level. Stop at the other end of the "
             "small range, target the next of yesterday's levels. Two lots with the daily trend, one against it.",
       filled="A fast move is taken as at least 1.5 average candles within the three candles before the stall; the stall may be at most 30 points high and must lie on the level or "
              "within 10 points of it. The stop (10 to 40 points) was not given. When none of yesterday's levels lies ahead, the next support or "
              "resistance is the target. The trend is yesterday's close against its 20-day average. ATM of this week, two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; L = [x for x in (D.PH, D.PL, D.PC) if np.isfinite(x)]; tr = P.day_view(D)
    for i in H.today("09:25", "14:45"):
        for n in (5, 4, 3, 2):
            a = i - n
            if a < H.off or a < 4: continue
            hi, lo = float(H.h[a:i].max()), float(H.l[a:i].min()); s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0; at = H.atr(a - 1)
            if not s or hi - lo > Q["w"] or not at == at or not any(lo - Q["near"] <= x <= hi + Q["near"] for x in L): continue
            if abs(H.c[a:i].mean() - H.c[a - 3]) < Q["fast"] * at: continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, lo if s > 0 else hi); out.append(I(D, s, m, st, tgt=_next(D, s, m, st, L) or _next(D, s, m, st), lots=2 if s == tr else 1, tag="stall at yesterday's level broken")); break
    return out


@strat("V253-2", "Yesterday's close with the 200 EMA beside it (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", near=.2, off_=12.0, rr_t=2.0),
       notes="15-minute NIFTY with its 200 EMA. Only on days when that average lies within 0.2% (about 50 points) of yesterday's close. If it lies below yesterday's close and today's "
             "open, the ATM call is bought when the price comes down and touches it. If it lies above both, the ATM put is bought when the price rises and touches "
             "it. Stop 12 NIFTY points beyond the average, target twice the risk. Both conditions meet on few days: about one trade a month.",
       filled="How close the average must be, the stop, the target and the end of the day's entries (2:45 pm) are ours; the video gives none. A touch means that NIFTY trades at the line within "
              "a minute; no candle has to close first. ATM option of this week, one trade a day.")
def _(D, Q):
    H = P.hist(D, 15); av = H.ind("ema", 200); v = float(av[H.off - 1]) if H.off else math.nan
    if not v == v or abs(v - D.PC) > Q["near"] / 100 * D.PC: return []
    s = 1 if v < min(D.PC, D.open) else -1 if v > max(D.PC, D.open) else 0
    if not s: return []
    for m in range(5, T("14:45") + 1):
        x = float(av[P.at(H, m)])
        if not s * ((D.L[m] if s > 0 else D.H[m]) - x) <= 0 or not s * (D.C[m - 1] - x) > 0 or s * (D.C[m] - x) < -Q["off_"] + 5: continue
        return [I(D, s, m, P.stop_by(D, s, m, x - s * Q["off_"]), rr=Q["rr_t"], tag="touch of the 200 EMA")]
    return []


@strat("V274", "Big gap, first candle with it, banks agree (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, t0="09:20", t1="09:45", gap=.3, cap=60.0, r1=2.0),
       notes="NIFTY opens at least 0.3% up and its first 5-minute candle is green: the ATM call is bought when that candle's high breaks, until 9:45, but only if HDFC Bank and ICICI "
             "Bank and at least three of the five big banks stand above their own open. No trade if the first candle is red. The mirror after a gap down buys the "
             "put. The stop is wide: the first candle's other end, up to 60 points. Half leaves at twice the risk, the rest runs to 3:15 pm with its stop at cost. Double "
             "quantity when the gap goes with yesterday's direction.",
       filled="Taught on Bank Nifty with poor captions. The size of a big gap, the stop in points and the targets were not readable: they are ours. Yesterday counts as positive when it closed above its "
              "open and in the upper third of its range. The put side was only implied. The trader's separate inside-candle method for a red first candle is not part of "
              "this one.")
def _(D, Q):
    s = P.gap_kind(D, Q["gap"]); c = candle(D, "09:15", 5)
    if not s or c is None or not s * (c["c"] - c["o"]) > 0: return []
    lv, st = (c["h"], c["l"]) if s > 0 else (c["l"], c["h"]); o, h, l, y = D.daily(1); full = h > l and s * (y - o) > 0 and (y - l if s > 0 else h - y) >= 2 / 3 * (h - l); hit = False

    def banks(m):
        j = (m + 1) // 5 - 1; ok = {}
        for n in ("HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK"):
            x = D.stk(n); ok[n] = x is not None and bool(s * (x["c"][j] - x["o"][0]) > 0)
        return ok["HDFCBANK"] and ok["ICICIBANK"] and sum(ok.values()) >= 3
    for m in range(5, T("09:45") + 1):
        if s * ((D.H[m] if s > 0 else D.L[m]) - lv) > 0: hit = True
        if hit and s * (D.C[m] - lv) > -5 and banks(m):
            x = P.stop_by(D, s, m, st, most=Q["cap"]); r = abs(D.Cf[m] - x); return [I(D, s, m, x, rr=Q["r1"], itgt2=None, ibe=Q["r1"], lots=2 if full else 1, tag="big gap, first candle broken")]
    return []


@strat("V282", "9:30 bias of the first 15-minute candle, open = low share as proof (Prabhat Sir; share rule on NIFTY)", "buy",
       P=dict(maxn=1, tol=.02, top=10, huge=1.5),
       notes="At 9:30 the colour of NIFTY's first 15-minute candle gives the side. Green: one of the ten strongest NIFTY 50 shares must have opened at its low and be green; then the ATM call is bought "
             "at once. Red: one of the ten weakest must have opened at its high; then the ATM put. Stop at the other end of the candle, or its middle if the candle is very large. Half leaves "
             "at 1:1 and the stop goes to cost; the rest stays until a 15-minute candle of the opposite colour closes.",
       filled="Taught as a trade in that share itself; here the share is the condition and the option is on NIFTY. The scan covers the NIFTY 50 shares, not all shares with futures. Open and low "
              "count as equal within 0.02%. The volume condition is left out: the first candle of the day is nearly always above the average. Very large means "
              "over 1.5 times the usual first candle. The opposite candle closes the whole trade.")
def _(D, Q):
    c = candle(D, "09:15", 15); mv = D.moves(14)
    if c is None or not mv or c["c"] == c["o"]: return []
    s = 1 if c["c"] > c["o"] else -1; names = [n for n in sorted(mv, key=lambda k: -s * mv[k])[:Q["top"]] if s * mv[n] > 0]

    def pure(n):
        x = D.stk(n)
        if x is None or not np.isfinite(x["c"][:3]).all(): return False
        o = x["o"][0]; e = np.min(x["l"][:3]) if s > 0 else np.max(x["h"][:3]); return s * (x["c"][2] - o) > 0 and abs(o - e) <= Q["tol"] / 100 * o
    who = next((n for n in names if pure(n)), None)
    if who is None: return []
    A = D.IX.bars_all(15); big = c["h"] - c["l"] > Q["huge"] * np.nanmean((A["h"] - A["l"])[max(D.ix - 10, 0):D.ix, 0]); st = (c["h"] + c["l"]) / 2 if big else c["l"] if s > 0 else c["h"]
    if s * (c["c"] - st) < 5: st = c["l"] if s > 0 else c["h"]
    B = D.bars(15)
    with np.errstate(invalid="ignore"): opp = s * (B.c - B.o) < 0
    return [I(D, s, 14, st if s * (c["c"] - st) >= 5 else c["c"] - s * 10, rr=1.0, itgt2=None, ibe=1.0, sig=sig_from(D, 15, opp), tag=f"{who} opened at its {'low' if s > 0 else 'high'}")]


@strat("V287", "Break of the highs, lows and closes of the last five days (How to invest)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", days_=5, look=12, rr_t=2.0),
       notes="The high, low and close of each of the last five days are marked; marks close together count as one. When NIFTY comes up to such a level from below and is held there, the level is a "
             "resistance: the first 5-minute candle that then closes above it buys the ATM call. The mirror below a support buys the put. The broken level has changed its role, "
             "so the stop lies just behind it. Target the next marked level.",
       filled="Stop (10 to 40 NIFTY points), target, chart and strike were not given. 'Held' means that within the last hour a candle came to the level and closed back on its old side. The "
              "next marked level must be at least as far as the stop; if there is none, the target is twice the risk. ATM of this week, two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); raw = sorted(x for k in range(1, Q["days_"] + 1) for x in D.daily(k)[1:4] if x == x); L = []; out = []
    for x in raw:
        if L and x - L[-1][-1] <= .0006 * x: L[-1].append(x)
        else: L.append([x])
    L = [float(np.mean(g)) for g in L]
    for lv in L:
        for s in (1, -1):
            for i in _breaks(H, lv, s, H.off + 1):
                a = max(i - Q["look"], 1); edge = H.h[a:i] if s > 0 else H.l[a:i]
                if not ((s * (edge - lv) >= -.0003 * lv) & (s * (H.c[a:i] - lv) <= 0)).any(): continue
                m = int(H.m[i]); st = P.stop_by(D, s, m, lv); t = _next(D, s, m, st, L); out.append(I(D, s, m, st, tgt=t, rr=None if t else Q["rr_t"], tag="old level broken"))
    return _order(out)


@strat("V295", "Gap open beyond a level, bought on the retest (Zebu)", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", flat=.15, zone=12.0, rr_t=2.0),
       notes="Support and resistance are drawn the evening before. Flat opens and opens inside yesterday's range are ignored, and nothing is done before 9:30. Gap up above yesterday's high: when "
             "NIFTY comes back to the level it has jumped over and a green 5-minute candle closes above it again, the ATM call is bought; if it opened right under a resistance, no call. Gap down below "
             "yesterday's low: the old support is now resistance, and a red candle that falls away from it buys the put. If the gap down opens right on a lower support and "
             "NIFTY rises from there, the call is bought.",
       filled="No entry candle, stop or target was given: the 5-minute close away from the level, a stop of 10 to 40 points behind it, and 1:2. 'Right at' a level is within 12 "
              "points. The levels are the turning points of the last four days and yesterday's high, low and close. A gap is more than 0.15%. The turn from a support after a "
              "gap down has no mirror in the video and none here. One trade a day.")
def _(D, Q):
    g = P.gap_kind(D, Q["flat"]); o = D.open
    if not g or P.open_where(D) != ("above" if g > 0 else "below"): return []
    L = P.sr(D, 0, rounds=False, own=False); H = P.hist(D, 5); ahead, behind = P.around(L, o)[::1 if g > 0 else -1]
    at_level = ahead == ahead and abs(ahead - o) <= Q["zone"]
    if at_level and g > 0: return []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        if at_level:                                                            # a gap down onto a support: only the turn upwards
            if H.c[i] < ahead - Q["zone"]: return []
            if P.color(H, i) > 0 and H.c[i] > max(o, H.h[i - 1]): return [I(D, 1, m, P.stop_by(D, 1, m, min(ahead, float(np.nanmin(D.L[:m + 1])))), rr=Q["rr_t"], tag="turn at the support")]
        elif behind == behind and P.rejection(H, i, behind, g, .0003 * behind): return [I(D, g, m, P.stop_by(D, g, m, min(behind, H.l[i]) if g > 0 else max(behind, H.h[i])), rr=Q["rr_t"], tag="retest after the gap")]
    return []


@strat("V298-1", "Reaction at yesterday's and last week's open, high, low, close (Upsurge Club)", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", rr_t=2.0),
       notes="The open, high, low and close of yesterday and of last week are drawn on the 5-minute NIFTY chart as support and resistance. When the price comes down to one of these lines and a green "
             "candle (or one with a long lower wick) closes back above it, the ATM call is bought. When it comes up to a line and is turned down, the ATM put. Stop just beyond "
             "the candle and the line, target twice the risk.",
       filled="The video only gives the lines and says that the price reacts there. The entry candle, the stop of 10 to 40 NIFTY points, the 1:2 target, ATM of this week and two trades a day are "
              "ours. The candle before must have closed on the side from which the price comes.")
def _(D, Q):
    H = P.hist(D, 5); L = sorted({float(x) for x in tuple(D.daily(1)[:4]) + tuple(P.week_ohlc(D)) if x == x}); out = []
    for i in H.today("09:25", "14:45"):
        for lv in L:
            s = 1 if H.c[i - 1] > lv else -1
            if P.rejection(H, i, lv, s): m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])), rr=Q["rr_t"], tag="turned at a daily or weekly line")); break
    return out


@strat("V304", "Half of the first 5-minute candle, scalp from the 10 average (Trade With Dr Devendra)", "buy",
       P=dict(maxn=3, t0="09:21", t1="14:45", hold=5, brk=3),
       notes="Half of the first 5-minute candle is marked. Above it only calls are scalped: on the 1-minute chart the price comes down to its 10 average, a green candle forms there, and the ATM call is "
             "bought when that candle's high breaks. The call itself must stand above half of its own first 5-minute candle. Below the line the mirror buys the put on the same terms. Stop at "
             "the low of the candle before. The trade is closed after 5 minutes, with profit or loss.",
       filled="No target was given, only 'out within 5 minutes'. The paid indicator with its averages is replaced by a plain 10 EMA. The green candle's high must break within three minutes; "
              "the stop is at least 5 NIFTY points away. ATM of this week, three scalps a day. No evening limit was given: 2:45 pm.")
def _(D, Q):
    H = P.hist(D, 1, 2); av = H.ind("ema", 10); c = candle(D, "09:15", 5); out = []
    if c is None: return []
    mid = (c["h"] + c["l"]) / 2; half = {}

    def own(s, K, m):
        if (s, K) not in half: o = D.opt(s, K, 0); half[s, K] = (o["cf"], (np.nanmax(o["h"][:5]) + np.nanmin(o["l"][:5])) / 2 if np.isfinite(o["h"][:5]).any() else math.nan) if o is not None else (None, math.nan)
        cf, x = half[s, K]; return cf is not None and bool(cf[m] > x)
    for i in H.today("09:21", "14:44"):
        g = int(H.m[i]); s = 1 if H.c[i] > mid else -1
        if not P.pullback(H, i, av, s): continue
        lv = H.h[i] if s > 0 else H.l[i]; st = min(H.l[i - 1], H.l[i]) if s > 0 else max(H.h[i - 1], H.h[i])
        for m in range(g + 1, min(g + Q["brk"], T("14:45")) + 1):
            if not np.isfinite(D.C[m]) or s * ((D.L[m] if s > 0 else D.H[m]) - st) < 0: break
            if s * ((D.H[m] if s > 0 else D.L[m]) - lv) > 0:
                if own(s, D.atm(m), m): out.append(I(D, s, m, P.stop_by(D, s, m, st, least=5.0), tag="bounce from the 10 average"))
                break
    return _order(out)


@strat("V310-1", "Return to yesterday's high or low, 1-minute pullback (Wise Stock Research)", "buy",
       P=dict(maxn=2, t0="09:20", t1="12:00", away=20.0, wait=10, rr_t=2.0),
       notes="Yesterday's high and low are marked. NIFTY has been above yesterday's high and comes back to it: on the 1-minute chart the trader waits for the pullback to end, that is for a "
             "green candle that closes above the line and above the candle before it, and buys the ATM call. The mirror at yesterday's low buys the put. Stop just under the "
             "low of the pullback, target twice the risk. Only until 12:00.",
       filled="The put side is the mirror. What counts as a pullback, the stop (10 to 40 NIFTY points) and the target were not given. NIFTY must have been at least 20 points beyond the "
              "line today, and the turn must come within 10 minutes of the touch. ATM of this week, two trades a day.")
def _(D, Q):
    out = []
    for s, lv in ((1, D.PH), (-1, D.PL)):
        away = False; q = None; X, F = (D.L, D.H) if s > 0 else (D.H, D.L)
        for m in range(0, T("12:00") + 1):
            if not np.isfinite(D.C[m]): continue
            if q is None:
                if away and s * (X[m] - lv) <= 5: q = m
                elif s * (X[m] - lv) >= Q["away"]: away = True
            if q is None: continue
            if m - q > Q["wait"]: q = None; away = False; continue
            if m > q and s * (D.C[m] - D.O[m]) > 0 and s * (D.C[m] - lv) > 0 and s * (D.C[m] - F[m - 1]) > 0:
                e = float(np.nanmin(D.L[q:m + 1]) if s > 0 else np.nanmax(D.H[q:m + 1])); out.append(I(D, s, m, P.stop_by(D, s, m, e), rr=Q["rr_t"], tag="pullback to yesterday's " + ("high" if s > 0 else "low"))); q = None; away = False
    return _order(out)


def _shiva(D, Q, pos, m):
    """V315-1, on finished 3-minute candles: a lot more on small quiet green ones, all out on one large green one, lots sold at new lows"""
    x, L = pos.x, pos.legs; held = [i for i, g in enumerate(L) if g["open"]]
    if not held: return None
    if x.get("st") is not None and D.H[m] >= x["st"]: return "tightened stop"
    if (m + 1) % 3 or m < 5: return None
    a = m - 2; w = slice(a, m + 1)
    if not np.isfinite(D.C[w]).all(): return None
    o, c, h, l = D.O[a], D.C[m], D.H[w].max(), D.L[w].min(); r0 = float(np.nanmax(D.H[:3]) - np.nanmin(D.L[:3])); g = D.opt(-1, L[0]["K"], 0); v = np.nan_to_num(g["v"]) if g is not None else np.zeros(375)
    if c > o and c - o >= .6 * r0: return "one large green candle"
    if c > o and h - l <= .6 * r0 and v[w].sum() < v[a - 3:a].sum() and len(L) < Q["most"] and not x.get("sold"): return [("open", -1, L[0]["K"], 1, 0, 1)]
    if c < o and o - c >= .6 * (h - l) and x.get("sold"): x["st"] = float(min(x.get("st") or 1e9, h + 1))
    if l < np.nanmin(D.L[:a]) and pos.price(held[0], m) > np.mean([L[i]["in"] for i in held]):
        n = 1 if x.get("sold") else 2; x["sold"] = x.get("sold", 0) + n; return [("close", i, "sold at a new low") for i in held[:n]]
    return None


@strat("V315-1", "Gap down with a strong red opening candle, put in steps (Shiva, Options Scalping)", "buy",
       P=dict(maxn=1, flat=.15, most=5), manage=_shiva,
       notes="NIFTY opens gap down and the opening 3-minute candle closes strongly red: two lots of the put at the nearest round hundred are bought. One more lot is added on each small green candle with low "
             "volume, five in all. One large green candle closes everything instead. When NIFTY makes a new low of the day and the put is in profit two lots are sold, then one at every further new "
             "low. Stop for all: just above the high of the opening candle; after the first sale it follows above the high of each strong red candle. Puts only.",
       filled="The length of the opening candle was not said: 3 minutes. Strong means that the body is at least 60% of the candle; small is under 60% of the opening candle's height, large is a body above it. "
              "The open-interest tool is not recorded, and the trader does not trust it in the first half hour anyway. Re-entry with that tool is left out. What "
              "remains is closed at 3:15 pm.")
def _(D, Q):
    if P.gap_kind(D, Q["flat"]) != -1: return []
    H = P.hist(D, 3); i = H.off
    if i >= len(H.c) or not np.isfinite(H.c[i]) or P.color(H, i) != -1 or P.body(H, i) < .6 * P.rng(H, i): return []
    K = int(round(float(H.c[i]) / 100) * 100); o = D.opt(-1, K, 0)
    if o is None or not np.isfinite(o["cf"][2]): return []
    return [legs_intent(2, [(-1, K, 1), (-1, K, 1)], dir=-1, istop=max(float(H.h[i]) + 1, float(H.c[i]) + 10), tag="strong red opening candle")]


# ------------------------------------------------------------------------------------------------------ part 4
@strat("V324", "Option breaks its own 9:20 high, profit locked early (CashParency Tv)", "buy",
       P=dict(strike="sig", maxn=3, t1="12:44", trail_=(5.33, .53)),
       notes="At 9:20 the high of the first 5-minute candle is marked on the ATM call and on the ATM put. Whichever option trades above its own high is bought at once with a waiting order. Stop at the "
             "low of that first candle. When the option is 5.33 points up, 4.8 points of it are locked, and from then on the stop follows point for point. No target. "
             "New entries until 12:45, three trades a day at most.",
       filled="The setup itself was only on the screen: the first 5-minute candle is taken as 'the 9:20 high'. The stop was not readable: that candle's low. The trader's money figures (2,000 reached, 1,800 locked, "
              "then 375 for each 375) are for five lots of 75, so they are divided by 375. The locking stop lies only half a point under the best price, so it closes most "
              "winners early. Strike ATM at 9:20. After an exit the option must be back under its high before it is bought again.")
def _(D, Q):
    if not np.isfinite(D.C[4]): return []
    K = D.atm(4); out = []
    for s in (1, -1):
        o = D.opt(s, K, 0)
        if o is None or not np.isfinite(o["h"][:5]).any(): continue
        hi, lo = float(np.nanmax(o["h"][:5])), float(np.nanmin(o["l"][:5]))
        if hi - lo < 1: continue
        for m in range(4, T("12:44") + 1):
            if np.isfinite(D.C[m]) and np.isfinite(o["cf"][m]) and lo < o["cf"][m] < hi: out.append(buy_stop_intent(s, m, K, 0, hi + .05, m + 2, stop=lo, trail_pts=Q["trail_"], tag="own 9:20 high broken"))
    return _order(out)


@strat("V355-1", "Pivot side on a narrow-CPR day, targets R1 and R2 (Neeraj Joshi)", "buy",
       P=dict(maxn=1, t1="11:00", width=.1),
       notes="Only on days when the three CPR lines lie close together (at most 0.1% of NIFTY apart), which points to a trend day. NIFTY opens above the pivot and below R1: the first green 5-minute candle that "
             "closes in that zone buys the ATM call. Opens below the pivot and above S1: the first red one buys the ATM put. Half leaves at R1 (S1), the other half at R2 (S2); "
             "nothing is aimed at beyond that. The stop lies just behind the pivot, at most 40 points away. One trade a day, until 11:00.",
       filled="Taught mostly on shares; played on NIFTY. The entry candle, the stop, the chart and the closing time for entries were not given. How close 'close together' is was shown by eye: 0.1%. "
              "ATM of this week.")
def _(D, Q):
    v = pivots(D); o = D.open
    if v["TC"] - v["BC"] > Q["width"] / 100 * D.PC: return []
    s = 1 if v["P"] < o < v["R1"] else -1 if v["S1"] < o < v["P"] else 0
    if not s: return []
    a, b = (v["R1"], v["R2"]) if s > 0 else (v["S1"], v["S2"]); H = P.hist(D, 5)
    for i in H.today("09:15", "11:00"):
        c = float(H.c[i])
        if P.color(H, i) == s and s * (c - v["P"]) > 0 and s * (a - c) >= 5: m = int(H.m[i]); return [I(D, s, m, P.stop_by(D, s, m, v["P"]), tgt=a, itgt2=float(b), tag="narrow CPR day")]
    return []


@strat("V355-2", "Untouched CPR of yesterday as a wall today (Neeraj Joshi)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", rr_t=2.0),
       notes="If NIFTY never touched yesterday's CPR lines all day, these lines are carried over to today. When NIFTY falls to them from above and a green 5-minute candle closes back above "
             "them, the ATM call is bought. When it rises to them from below and a red candle closes back below, the ATM put. Stop just beyond the lines or the candle, target twice the "
             "risk. It needs an untouched CPR and a return to it the next day, so it trades about once a month.",
       filled="Taught on shares; played on NIFTY. The entry candle, the stop (10 to 40 points), the target and ATM of this week are ours. The CPR is the one that was valid yesterday, made from the day "
              "before it.")
def _(D, Q):
    _, h, l, c = D.daily(2); _, h1, l1, _ = D.daily(1); p = (h + l + c) / 3; b = (h + l) / 2; lo, hi = min(b, 2 * p - b), max(b, 2 * p - b)
    if not (l1 > hi or h1 < lo): return []
    s = 1 if D.open > hi else -1 if D.open < lo else 0; H = P.hist(D, 5)
    if not s: return []
    for i in H.today("09:20", "14:45"):
        if P.rejection(H, i, hi if s > 0 else lo, s, 3.0): m = int(H.m[i]); return [I(D, s, m, P.stop_by(D, s, m, min(lo, H.l[i]) if s > 0 else max(hi, H.h[i])), rr=Q["rr_t"], tag="untouched CPR held")]
    return []


@strat("V363", "Size of the gap and the first candles (Chart Hub; Sensex points on NIFTY)", "buy",
       P=dict(maxn=1, t0="09:20", t1="11:00", flat=38.0, big=90.0, far=260.0, near=120.0, crash=125.0),
       notes="Gap up of more than 90 NIFTY points after an up day: two rejection candles in a row buy the ATM put, target 260 points. Gap up of 38 to 90 points after an up day: small candles, then a close below them, "
             "buy the put, target 120. Gap down: the first green 5-minute candle buys the call, target 120, but not after a fall of 125 points within two candles. Flat open: the trader follows the "
             "first break of the first candle; the put only after a small bounce. Stop beyond the last candles, 10 to 40 points. One trade, until 11:00.",
       filled="Taught mainly on the Sensex; its points are divided by 3.25. The stop was not given. The hidden stop-loss zones are read as 'yesterday closed above its open'. A rejection candle closes in the lower half "
              "of its height with a high no higher than before. The 5-minute chart, small candles (under the average size) and the end at 11:00 are ours. The trader's remark about a further "
              "fall under a marked point is left out: the point has no rule.")
def _(D, Q):
    g = D.open - D.PC; H = P.hist(D, 5); a = H.off; o, h, l, y = D.daily(1); idx = H.today("09:20", "11:00")

    def put(i, k, tp, tag): m = int(H.m[i]); return [I(D, -1, m, P.stop_by(D, -1, m, float(H.h[max(i - k, a):i + 1].max())), pts=tp, tag=tag)]
    if g > Q["flat"]:
        if not y > o: return []
        for i in idx:
            if g > Q["big"]:
                rej = lambda q: H.c[q] < (H.h[q] + H.l[q]) / 2
                if i > a and rej(i) and rej(i - 1) and H.h[i] <= H.h[i - 1]: return put(i, 1, Q["far"], "big gap up rejected")
            elif i >= a + 2 and all(P.rng(H, q) < H.atr(a - 1) for q in (i - 1, i - 2)) and H.c[i] < min(H.l[i - 1], H.l[i - 2]): return put(i, 2, Q["near"], "small gap up pulled down")
        return []
    if g < -Q["flat"]:
        for i in H.today("09:15", "11:00"):
            if i > a and H.o[i - 1] - H.c[i] >= Q["crash"]: return []
            if P.color(H, i) > 0 and int(H.m[i]) >= 5: m = int(H.m[i]); return [I(D, 1, m, P.stop_by(D, 1, m, float(H.l[max(i - 1, a):i + 1].min())), pts=Q["near"], tag="gap down bought")]
        return []
    down = bounce = False
    for i in idx:
        if H.c[i] > H.h[a]: m = int(H.m[i]); return [I(D, 1, m, P.stop_by(D, 1, m, float(H.l[i])), pts=Q["near"], tag="flat open, first move up")]
        if bounce and P.color(H, i) < 0 and H.c[i] < H.l[i - 1]: return put(i, 2, Q["near"], "flat open, sold after a bounce")
        if down and P.color(H, i) > 0: bounce = True
        if H.c[i] < H.l[a]: down = True
    return []


@strat("V365-1", "12-minute first candle with the Fibonacci 0.5 to 0.618 zone (TRADING LEGEND F&O)", "buy",
       P=dict(maxn=2, t0="09:27", t1="10:30"),
       notes="12-minute chart. The Fibonacci tool is laid over the first candle, and over the larger move once the price has gone beyond one side of it. A green candle that comes to the zone between 0.5 and 0.618 and "
             "closes above it, or a close above the top of the move, buys the ATM call; the mirror buys the put. A close inside the zone is no trade. Stop 20 to 30 NIFTY points; also out when a 12-minute "
             "candle closes beyond the zone against the trade. Half leaves at the next Fibonacci line (1, 1.33, 1.618, 2.618), half at the one after. Entries in the first "
             "hour or so.",
       filled="The entry candle, how to choose between the cases, and the strike (ATM) were left open. If neither side of the first candle has been broken the tool is laid both ways, so the zone runs from 0.382 to "
              "0.618. A target line must be at least 10 points away. The later lines up to 4.236 are not used, as the position has two halves.")
def _(D, Q):
    B = D.bars(12); out = []
    if not np.isfinite(B.c[0]): return []
    h0, l0 = float(B.h[0]), float(B.l[0])
    for j in range(1, B.n):
        m = int(B.e[j])
        if m > T("10:30") or not np.isfinite(B.c[j]): break
        hi, lo = float(np.max(B.h[:j])), float(np.min(B.l[:j])); r = hi - lo; up, dn = hi > h0, lo < l0; c = float(B.c[j])
        if r < 15: continue
        if up and not dn: z = (P.fib(lo, hi, .618), P.fib(lo, hi, .5))
        elif dn and not up: z = (P.fib(hi, lo, .5), P.fib(hi, lo, .618))
        else: z = (lo + .382 * r, lo + .618 * r)
        s = 1 if c > hi or (B.l[j] <= z[1] < c and c > B.o[j]) else -1 if c < lo or (B.h[j] >= z[0] > c and c < B.o[j]) else 0
        if not s: continue
        L = [lo + k * r if s > 0 else hi - k * r for k in (1, 1.33, 1.618, 2.618, 3.618)]; L = [x for x in L if s * (x - c) >= 10]
        with np.errstate(invalid="ignore"): back = s * (B.c - (z[0] if s > 0 else z[1])) < 0
        out.append(I(D, s, m, P.stop_by(D, s, m, z[0] if s > 0 else z[1], 20.0, 30.0), tgt=L[0], itgt2=float(L[1]), sig=sig_from(D, 12, back), tag="0.5 to 0.618 zone"))
    return out


@strat("V368-2", "Gap up, first candle turns up, 0.5 pullback bought (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="09:25", t1="11:00", gap=.2, dip=5.0, swing=20.0, rr_t=2.0),
       notes="NIFTY opens at least 0.2% up. The first 5-minute candle first goes below the open and then closes green above it. After the price has broken that candle's high, the trader waits for the pullback to half of "
             "the move from the candle's low to the new high; when a 1-minute candle that reached this line closes green, the ATM call is bought. Stop just below the low of the move (10 to 40 "
             "points), target twice the risk. Calls only, until 11:00. Such an opening is rare.",
       filled="Stop and target were not stated. How big the gap must be (0.2%), the dip below the open (5 points), the size of the move (20 points) and the end at 11:00 are ours. A mirror after a gap down was not "
              "taught and is not played.")
def _(D, Q):
    c = candle(D, "09:15", 5)
    if c is None or not D.gap >= Q["gap"] or not c["c"] > c["o"] or c["o"] - c["l"] < Q["dip"]: return []
    top = c["h"]; broke = False
    for m in range(5, T("11:00") + 1):
        if not np.isfinite(D.C[m]): continue
        if D.L[m] <= c["l"]: return []
        x = P.fib(c["l"], top, .5)
        if broke and top - c["l"] >= Q["swing"] and np.nanmin(D.L[max(m - 1, 5):m + 1]) <= x and D.C[m] > D.O[m] and D.C[m] < top: return [I(D, 1, m, P.stop_by(D, 1, m, c["l"]), rr=Q["rr_t"], tag="half of the move bought")]
        if D.H[m] > top: top = float(D.H[m]); broke = True
    return []


@strat("V376-2", "Flat open between two levels, first break (Dev Invisible Trading)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", flat=.15, away=50.0, t_1=80.0, t_2=140.0),
       notes="NIFTY opens flat between a support and a resistance, each at least 50 points from the open. A 5-minute close above the resistance buys the ATM call, below the support the ATM put. Half leaves after 80 NIFTY "
             "points, half after 140, the move the trader expected. The stop lies just behind the broken level.",
       filled="The video named the levels of one day only (24,880 and 25,065): in their place come the nearest support and resistance at 9:15, from the turning points of the last four days, yesterday's high, low and close "
              "and the round hundreds. Flat means within 0.15%. The stop (10 to 40 points), the closing candle as the break, and the 5-minute chart are ours.")
def _(D, Q):
    if P.gap_kind(D, Q["flat"]) or not np.isfinite(D.gap): return []
    up, dn = P.around(P.sr(D, 0, own=False), D.open, Q["away"]); H = P.hist(D, 5); out = []
    for s, lv in ((1, up), (-1, dn)):
        if lv == lv:
            for i in _breaks(H, lv, s, H.off + 1): m = int(H.m[i]); c = float(H.c[i]); out.append(I(D, s, m, P.stop_by(D, s, m, lv), pts=Q["t_1"], itgt2=c + s * Q["t_2"], tag="flat-open range broken"))
    return _order(out)


def _cost30(D, Q, pos, m):
    """V382-1: once 30 points up, the stop is at the price paid"""
    p, x = pos.price(0, m), pos.legs[0]["in"]
    if p >= x + Q["be_pts"]: pos.x["on"] = 1
    return "back at cost" if pos.x.get("on") and p <= x else None


@strat("V382-1", "Gap down, round level rejected and retested, 50 points (Learn With Mishan)", "buy",
       P=dict(maxn=2, t0="09:20", t1="11:00", flat=.15, be_pts=30.0), manage=_cost30,
       notes="NIFTY opens gap down. The trader marks every round 50 (such as 550, 600, 650). When NIFTY is turned back up at one of them, rises, and then comes back to it once more and a green 3-minute candle holds it, the ATM call is "
             "bought. Stop 12 points of the option, target 50 points. Once the option is 30 points up, the stop goes to cost. After a gap up the same is played with the put. Mornings "
             "only; after one loss the day is over.",
       filled="The trader's own indicator for the option levels is hidden, so the entry uses NIFTY's round levels alone. The strike (ATM), the 3-minute chart, a gap of 0.15% and the end at 11:00 are ours. NIFTY must have "
              "risen at least 10 points from the level before the retest. Of the two named stops (10 and 12 points) the wider one is used.")
def _(D, Q):
    s = -P.gap_kind(D, Q["flat"])
    if not s: return []
    H = P.hist(D, 3); out = []; held = {}
    for i in H.today("09:15", "11:00"):
        m = int(H.m[i]); near, far = (H.l[i], H.h[i]) if s > 0 else (H.h[i], H.l[i])
        for lv in list(held):
            if s * (H.c[i] - lv) < 0: del held[lv]; continue
            if held[lv] and s * (near - lv) <= 5 and P.color(H, i) == s: out.append({"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": 12.0, "ptgt_pts": 50.0, "max_losses": 1, "tag": "round level retested"}); del held[lv]; continue
            if s * (far - lv) >= 10 and s * (H.c[i] - lv) > 5: held[lv] = True
        lv = round(near / 50) * 50
        if lv not in held and P.rejection(H, i, lv, s, 3.0): held[lv] = False
    return out


def _cloud(D, Q):
    """V389 / V404: side by half of the first 30-minute candle, entry on the 10 EMA with the 30 average behind it, stop under the last candle"""
    H = P.hist(D, Q["tf"]); e, a = H.ind("ema", 10), H.ind("sma", 30); hi, lo = P.first_range(D, 30); mid = (hi + lo) / 2; out = []; tr = {}
    low = lambda i, s: float((H.l[i] if s > 0 else H.h[i]) + Q["part"] * s * (H.h[i] - H.l[i]))
    for s in (1, -1):
        ex = np.zeros(375, bool); X = D.L if s > 0 else D.H
        for m in range(30, 375):
            if np.isfinite(D.C[m]): i = P.at(H, m - 1) - Q["back"]; ex[m] = bool(i >= H.off and s * (X[m] - low(i, s)) < 0)
        tr[s] = ex
    for i in H.today("09:45", "14:45"):
        s = 1 if H.c[i] > mid else -1; ok = lambda q: s * (H.c[q] - e[q]) > 0 and s * (e[q] - a[q]) > 0
        if ok(i) and not ok(i - 1): m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, low(i - Q["back"], s), least=5.0), sig=tr[s], tag="10 EMA with the morning's half"))
    return out


strat("V389", "Half of the first 30 minutes, then the 10 EMA on 5 minutes (Trade With Dr Devendra)", "buy",
      P=dict(maxn=2, t0="09:49", t1="14:45", tf=5, part=0.0, back=0),
      notes="Nothing before 9:45. Half of the 9:15 to 9:45 candle is the border: above it only calls, below it only puts. On the 5-minute chart the ATM option is bought when a candle closes above the 10 EMA while that "
            "average lies above the 30-candle average (the green cloud); the mirror for puts. The stop is the low of the last finished candle and moves with every new candle. No target: "
            "the trade ends when that low breaks, else at 3:15 pm.",
      filled="The paid Renko indicator with its box of 157 points is not available and is left out; its cloud is replaced by the 10 EMA against the 30 average. The put entry was only implied. No target was given. The first stop is at least 5 "
             "NIFTY points away. ATM of this week, two trades a day.")(_cloud)

strat("V404", "Half of the first 30 minutes, then the 10 EMA on 2 minutes (Upsurge Club)", "buy",
      P=dict(maxn=2, t0="09:46", t1="14:45", tf=2, part=.5, back=1),
      notes="Nothing before 9:45. Above half of the 9:15 to 9:45 candle only calls are bought, below it only puts. On the 2-minute chart the ATM option is bought when a candle closes above the 10 EMA and that average is above "
            "the 30-candle average (green cloud); the mirror for puts. The stop is the middle of the candle before the last finished one and moves on with every new candle, so most trades last only a "
            "few minutes. No target; what is left goes at 3:15 pm.",
      filled="The same method as V389 from another channel, which also allows 1, 2 or 5 minutes: here the 2-minute chart with the stop at half of a candle, so that both versions are seen. Measured on the very last candle that stop would lie right at the entry, so the one before it is used. The paid cloud and Renko boxes "
             "are replaced by the two averages. The put entry was only implied. ATM of this week, two trades a day.")(_cloud)


@strat("V416", "Open equals low, option breaks its 15-minute high (Rajesh Jain; share rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=1, t1="13:59", tx="14:00", expiry="next_exp", tol=.02),
       notes="At 9:30 the NIFTY 50 gainers whose open is also their low are counted against the losers whose open is their high. More of the first: calls, more of the second: puts. Among the strikes near the price the option whose own "
             "open is its low is chosen, and it is bought when it trades above the high of its first 15 minutes. Stop at its low, target as far as the stop. Out at 2:00 pm. On expiry day next "
             "week's option is used.",
       filled="Taught on the single shares and their options, which are not recorded: the shares only give the side and the option is on NIFTY. Open and low count as equal within 0.02% for a share and 1% for the option. Strikes up to 100 points from "
              "the price are looked at, the nearest first. The trader leaves the profit open; the suggested 'as much as the stop' is used. The order waits until 2:00 pm.")
def _(D, Q):
    mv = D.moves(14); n = {1: 0, -1: 0}
    for k, v in mv.items():
        x = D.stk(k); s = 1 if v > 0 else -1
        if x is None or not v or not np.isfinite(x["c"][:3]).all(): continue
        o = x["o"][0]; n[s] += abs(o - (np.min(x["l"][:3]) if s > 0 else np.max(x["h"][:3]))) <= Q["tol"] / 100 * o
    if n[1] == n[-1] or not np.isfinite(D.C[14]): return []
    s = 1 if n[1] > n[-1] else -1; e = 1 if D.is_exp else 0; a = D.atm(14)
    for K in (a, a - s * 50, a + s * 50, a - s * 100, a + s * 100):
        o = D.opt(s, K, e)
        if o is None or not np.isfinite(o["c"][:15]).any() or not np.isfinite(o["cf"][14]): continue
        b = opt_bars(o, 15); op, hi, lo = float(b["o"][0]), float(b["h"][0]), float(b["l"][0])
        if op - lo <= max(.01 * op, .1) and hi - lo >= 2 and o["cf"][14] < hi: return [buy_stop_intent(s, 14, K, e, hi + .05, "14:00", stop=lo - .05, tgt=hi + (hi - lo), tag=f"open equals low ({n[1]} up, {n[-1]} down)")]
    return []


@strat("V426", "Gap measured with India VIX, then the first full 15-minute candle (Tushar Ghone)", "buy",
       P=dict(maxn=1, t0="09:35", t1="14:45", body=.6),
       notes="The first 15-minute candle must have a full body or be a pin bar; if not, the next one is awaited. When a 5-minute candle closes beyond its end in its direction, the ATM option is bought. After a gap up a green candle must "
             "have stayed above yesterday's close, and a red one counts only if it closed below it (the gap is filling); the mirror after a gap down. Stop at the candle's other end, target the next support or "
             "resistance. If the gap is larger than yesterday's close x India VIX / 19 / 100, it is very big and half of the position waits for the level after that.",
       filled="The trigger (a close beyond the candle), the 5-minute chart for it, a full body of at least 60% and the search for the candle until 10:15 are ours. The formula also names a 'big' gap (half the size), but the video gives no separate "
              "rule for it. The level must be at least as far as the stop; without one the target is twice the risk. ATM of this week, one trade a day.")
def _(D, Q):
    H = P.hist(D, 15); J = None; g = D.open - D.PC; vx = D.vx.PC if D.vx is not None else math.nan; size = D.PC * vx / 19 / 100
    for i in range(H.off, min(H.off + 4, len(H.c))):
        if not np.isfinite(H.c[i]): break
        s = P.color(H, i) if P.body(H, i) >= Q["body"] * P.rng(H, i) else P.pin(H, i)
        if not s: continue
        gs = 1 if g > 0 else -1; lim = (H.l[i] if s > 0 else H.h[i]) if s == gs else H.c[i]
        if s * (lim - D.PC) > 0: J = (i, s); break
    if J is None: return []
    i, s = J; lv, st = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); F = P.hist(D, 5)
    for q in F.today("09:35", "14:45"):
        m = int(F.m[q])
        if m <= H.m[i]: continue
        if s * (F.c[q] - st) < 0: return []
        if s * (F.c[q] - lv) > 0:
            t = _next(D, s, m, st); kw = {}
            if t and abs(g) >= size:
                u = P.around(P.sr(D, m), t, 10)[0 if s > 0 else 1]
                if u == u: kw = {"itgt2": float(u)}
            return [I(D, s, m, st, tgt=t, rr=None if t else 2.0, tag="first full candle broken", **kw)]
    return []


# ------------------------------------------------------------------------------------------------------ part 5
@strat("V446-2", "Close beyond the first 15-minute candle (Tanisha Garg)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", buf=1.5, rr_t=2.0),
       notes="The high and low of the first 15-minute candle are marked. The first 5-minute candle that closes above the high buys the ATM call at its close, below the low the ATM put. Stop 1.5 NIFTY points beyond the "
             "other end of that breakout candle. Target twice the risk.",
       filled="No target was stated: 1:2 is ours, as are the 5-minute chart for the break, ATM of this week, two trades a day and no entries after 2:45 pm. Of the three lengths named for the first candle (15, 30, 60 minutes) the first is used, and of the "
              "two stops the one the trader prefers.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 15); out = []
    for s, lv in ((1, hi), (-1, lo)):
        for i in _breaks(H, lv, s, H.off + 3): m = int(H.m[i]); st = float(H.l[i] - Q["buf"] if s > 0 else H.h[i] + Q["buf"]); out.append(I(D, s, m, P.stop_by(D, s, m, st + s, least=3.0, most=200.0), rr=Q["rr_t"], tag="first 15-minute candle broken"))
    return _order(out)


@strat("V457-3", "Gap down: buy at a support, no breakouts (Samriti Grover)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", flat=.15, rr_t=2.0),
       notes="Only when NIFTY opens gap down. No breakout is bought; the trader waits until NIFTY comes down to a support and a green 5-minute candle (or one with a long lower wick) closes back above it. Then the ATM call "
             "is bought. Stop just under the support or the candle, target twice the risk. Calls only, one trade a day.",
       filled="The video gives only the idea. The supports are the turning points of the last four days, yesterday's low and the round hundreds; the entry candle, the stop (10 to 40 NIFTY points), the target and ATM of this week are ours. The put-call "
              "ratio, the average price of the day and yesterday's auction data are named without saying how they are used, so they are left out.")
def _(D, Q):
    if P.gap_kind(D, Q["flat"]) != -1: return []
    H = P.hist(D, 5)
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i])
        for lv in P.sr(D, m, own=False):
            if P.rejection(H, i, lv, 1) and H.o[i] > lv: return [I(D, 1, m, P.stop_by(D, 1, m, min(lv, H.l[i])), rr=Q["rr_t"], tag="support held after a gap down")]
    return []


@strat("V462-1", "Above R1 with RSI over 70, Rs 250 option (Dhan Tamil)", "buy",
       P=dict(strike="p250", maxn=1, t0="09:20", t1="14:45", pstop=.175, trail=(.15, .15), hold=180, gap=.5),
       notes="5-minute NIFTY. When a candle closes above the pivot level R1 and RSI (14) is over 70, which the trader reads as strength, a call costing about Rs 250 (in the money) is bought. Below S1 with RSI under 30 the put. "
             "Stop 17.5% of the price paid. Once the option is 15% up the stop follows 15% under its best price. No target; out after three hours at the latest. On days with a big gap "
             "nothing is bought before 9:45. One trade a day.",
       filled="The exact trigger candle was not stated: the first 5-minute close at which both conditions hold. The put side was only hinted at. The stop is the middle of the named 15 to 20%. A big gap is 0.5%. The other systems and "
              "tools mentioned (Supertrend, CCI, ADX, narrow CPR days) have no rule and are left out.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 14); v = pivots(D); out = []; a = "09:45" if abs(D.gap) >= Q["gap"] else "09:20"
    ok = lambda i, s: s * (H.c[i] - (v["R1"] if s > 0 else v["S1"])) > 0 and s * (r[i] - 50) > 20
    for k, i in enumerate(H.today(a, "14:45")):
        for s in (1, -1):
            if ok(i, s) and (k == 0 or not ok(i - 1, s)): m = int(H.m[i]); out.append({"s": s, "m": m, "ref": float(D.Cf[m]), "tag": "beyond " + ("R1" if s > 0 else "S1") + " with RSI"})
    return out


@strat("V470", "Buy a flat or lower open, sell a higher one (Nifty Decode)", "buy",
       P=dict(maxn=1, t0="09:29", t1="14:45", flat=.15),
       notes="15-minute NIFTY. After a flat open or a gap down the trader plans calls: the first green 15-minute candle buys the ATM call. After a gap up puts are planned: once NIFTY has made a higher high (above yesterday's high), the first "
             "red 15-minute candle buys the ATM put, as a fall back is expected. Stop at the candle's other end, target the next level. One trade a day.",
       filled="The video gives only the direction. Entry candle, stop (10 to 40 NIFTY points), target and strike are ours. The stop-losses of the new buyers, which the trader aims at after a gap up, are read as the next support below. The next level must be at "
              "least as far away as the stop, otherwise the target is twice the risk. Flat means within 0.15%. The story about retail buyers and holidays cannot be measured.")
def _(D, Q):
    s = -1 if P.gap_kind(D, Q["flat"]) > 0 else 1; H = P.hist(D, 15)
    for i in H.today("09:15", "14:45"):
        if P.color(H, i) != s or (s < 0 and not H.h[H.off:i + 1].max() > D.PH): continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); t = _next(D, s, m, st); return [I(D, s, m, st, tgt=t, rr=None if t else 2.0, tag="gap up sold" if s < 0 else "flat or lower open bought")]
    return []


@strat("V486", "First 15-minute range divided by 2.35, reaction at the outer lines (TradeMaster Edutech)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:31", t1="14:45", div=2.35, buf=4.0, wait=15),
       notes="The height of the first 15-minute candle is divided by 2.35; that many points above its high and below its low a line is drawn. When NIFTY falls to the lower line and a reversal candle (such as a hammer) or a green candle "
             "closing above the line forms on the 5-minute chart, the call is bought when that candle's high breaks. The mirror at the upper line buys the put. Stop 4 NIFTY points beyond the "
             "signal candle. Half leaves at twice the risk; the rest is trailed by one risk. The option is one strike in the money, ATM within two days of the expiry.",
       filled="How the rest is trailed was not said: at the distance of the first stop. The signal candle must be broken within three candles, else it is dropped. The stop of 25 to 30 points on the option is replaced by the trader's own stop on "
              "the index. The put rules were only named as the mirror. Two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 15); d = (hi - lo) / Q["div"]; out = []
    for s, lv in ((1, lo - d), (-1, hi + d)):
        for i in H.today("09:31", "14:44"):
            near = H.l[i] if s > 0 else H.h[i]
            if s * (near - lv) > 0 or not (P.reversal(H, i) == s or (P.color(H, i) == s and s * (H.c[i] - lv) > 0)): continue
            brk = H.h[i] if s > 0 else H.l[i]
            for m in range(int(H.m[i]) + 1, min(int(H.m[i]) + Q["wait"], T("14:45")) + 1):
                if not np.isfinite(D.C[m]) or s * ((D.L[m] if s > 0 else D.H[m]) - near) < 0: break
                if s * ((D.H[m] if s > 0 else D.L[m]) - brk) > 0:
                    st = P.stop_by(D, s, m, near - s * (Q["buf"] - 1), least=5.0, most=200.0); r = abs(float(D.Cf[m]) - st)
                    out.append(I(D, s, m, st, rr=2.0, itgt2=None, itrail=(2 * r, r), K=D.atm(m) - (0 if D.dte <= 2 else s * 50), e=0, tag="reaction at the outer line")); break
    return _order(out)


@strat("V514", "Vande Bharat: break of yesterday's high, quiet inside candle (Sagar Sinha; share rule on NIFTY)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", wait=30),
       notes="5-minute NIFTY after 9:30. A green candle closes above yesterday's high and the next candle is red, lies completely inside it and has less volume: the ATM call is bought when the red candle's high breaks. Stop at the low of the "
             "red candle. The mirror below yesterday's low buys the put. No fixed target: out when a 5-minute candle has closed below the 10 EMA and the price then breaks that candle's low, else at "
             "3:15 pm. More NIFTY 50 shares must be rising than falling (falling for the put).",
       filled="Taught on shares with a big change in open interest; those are not recorded, so it runs on NIFTY and the shares only give the advance-decline check. NIFTY has no volume of its own: the traded volume of its options is used. The order is "
              "kept for six candles. The stop has a buffer of 0.01% and is at least 5 points. ATM of this week.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 10); v = P.vol_bars(D, 5); out = []
    for s, lv in ((1, D.PH), (-1, D.PL)):
        X, F = (D.L, D.H) if s > 0 else (D.H, D.L)
        for b in range(H.off + 3, len(H.c) - 1):
            i = b + 1; j = b - H.off
            if not np.isfinite(H.c[i]) or P.color(H, b) != s or not s * (H.c[b] - lv) > 0 or P.color(H, i) != -s or not P.inside(H, i) or not v[j + 1] < v[j]: continue
            top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
            for m in range(int(H.m[i]) + 1, min(int(H.m[i]) + Q["wait"], T("14:45")) + 1):
                if not np.isfinite(D.C[m]) or s * (X[m] - end) < 0: break
                if s * (F[m] - top) > 0:
                    up, dn = D.breadth(m)
                    if s * (up - dn) > 0:
                        ex = np.zeros(375, bool); lim = None
                        for q in range(m + 1, 375):
                            k = P.at(H, q - 1)
                            if H.m[k] > m and s * (H.c[k] - e[k]) < 0: lim = H.l[k] if s > 0 else H.h[k]
                            ex[q] = lim is not None and bool(s * (X[q] - lim) < 0)
                        out.append(I(D, s, m, P.stop_by(D, s, m, end - s * (.0001 * end - 1), least=5.0, most=200.0), sig=ex, tag="quiet inside candle broken"))
                    break
    return _order(out)


@strat("V535-2", "First 15-minute candle broken, option on that side sold (Lemonn; crude oil rule on NIFTY)", "sell",
       P=dict(maxn=1, t0="09:30", t1="14:45", tx="15:20", leg_stop=.3, comb_tgt=.3),
       notes="The high and low of NIFTY's first 15-minute candle are marked. When a 15-minute candle closes below the low, the ATM put is sold, as shown in the video; when one closes above the high, the ATM call is sold. Stop when the option has "
             "risen 30%, target when it has lost 30%. What is left is bought back at 3:20 pm. One trade a day.",
       filled="Taught on crude oil with the candle from 4:30 to 4:45 pm; crude oil is not recorded, so NIFTY's first 15-minute candle stands in, and the trader's exit ten minutes before the close becomes 3:20 pm. The video sells the option on the side of the "
              "break, although such a put gains when the fall goes on; this is played as taught. The call side was not spoken. Strike and expiry were not stated: ATM of this week.")
def _(D, Q):
    H = P.hist(D, 15); hi, lo = P.first_range(D, 15); out = []
    for s, lv in ((1, hi), (-1, lo)):
        for i in _breaks(H, lv, s, H.off + 1):
            m = int(H.m[i]); K = D.atm(m)
            if D.opt(s, K, 0) is not None: out.append(legs_intent(m, [(s, K, -1)], tag="first candle broken " + ("upwards" if s > 0 else "downwards")))
    return _order(out)


@strat("V565-2", "First 5-minute range broken, then the pull-back (Dil Se Traders)", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", rr_t=2.0),
       notes="The high and low of the first 5-minute candle are marked. After a 5-minute close above the high the trader does not run after the price but waits for it to come back to the line; when a green candle holds there, the ATM call is bought. Below the "
             "low the mirror buys the put. If a candle closes back through the line, the break has failed and there is no trade. Stop just beyond the retest candle, target twice the risk.",
       filled="Entry trigger, stop (10 to 40 NIFTY points), target, strike and hours were not given. The retest must come within two hours of the break. ATM of this week, two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 5); out = []
    for s, lv in ((1, hi), (-1, lo)):
        for b in _breaks(H, lv, s, H.off + 1):
            i = _retest(H, lv, s, b)
            if i is not None: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])), rr=Q["rr_t"], tag="pull-back to the first candle"))
    return _order(out)


@strat("V577", "Four levels with VIX, volume and EMA (AKTV)", "buy",
       P=dict(maxn=2, t0="09:49", t1="14:45", vix_max=19.0, rr_t=2.0),
       notes="No trade when India VIX is above 19. Yesterday's high and low and the high and low of 9:15 to 9:45 are marked. A 5-minute candle must touch one of these four lines and close away from it, through it or turned back, with more volume than "
             "average and on the right side of the 20 EMA: a green one above the average buys the ATM call, a red one below it the ATM put. Stop beyond the candle and the line, target twice the risk.",
       filled="The length of the EMA (20), the chart (5 minutes), the stop (10 to 40 NIFTY points), the target and the strike were not given. NIFTY has no volume: the traded volume of its options is compared with the day's average so far. The buying and "
              "selling of the big funds is only background for the trader and is not used. Two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 20); v = P.vol_bars(D, 5); L = [x for x in (D.PH, D.PL) + tuple(P.first_range(D, 30)) if x == x]; out = []
    for i in H.today("09:49", "14:45"):
        s = P.color(H, i); j = i - H.off; c = float(H.c[i])
        if not s or not v[j] > v[max(j - 20, 0):j].mean() or not s * (c - e[i]) > 0: continue
        near = [x for x in L if H.l[i] <= x <= H.h[i] and s * (c - x) > 0]
        if near: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(near + [H.l[i]]) if s > 0 else max(near + [H.h[i]])), rr=Q["rr_t"], tag="left one of the four levels"))
    return out


@strat("V592", "Yesterday's open broken at the start by a strong red candle (Nifty Live with Vivek)", "buy",
       P=dict(maxn=1, t0="09:16", t1="09:30", tp=72.0),
       notes="Yesterday's opening price is taken as support when NIFTY closed above it yesterday. Today NIFTY opens above it, but in the first 15 minutes a strong red 1-minute candle closes below it: the ATM put is bought. Stop just above that "
             "candle, target 72 NIFTY points. Later the stop follows above the high of each finished 5-minute candle. Puts only, and only on the few days when this break comes right after the "
             "open.",
       filled="The stop was set but its level was not spoken: 10 to 40 points above the candle. Strong means a body of at least 60% and a size of at least the average 1-minute candle. The trader trails behind the wicks of the option; here behind those of NIFTY. The "
              "call at the level was only a plan, which the trader dropped, and is not played. The strike is ATM of this week.")
def _(D, Q):
    o, h, l, c = D.daily(1); H = P.hist(D, 1, 2); F = P.hist(D, 5)
    if not c > o or not D.open > o: return []
    for m in range(1, T("09:30") + 1):
        i = P.at(H, m)
        if H.m[i] != m or not H.c[i] < o: continue
        if P.strong(H, i) == -1:
            ex = np.zeros(375, bool)
            for q in range(m + 1, 375):
                k = P.at(F, q - 1)
                if F.t0[k] > m and np.isfinite(D.C[q]): ex[q] = bool(D.H[q] > F.h[k])
            return [I(D, -1, m, P.stop_by(D, -1, m, float(H.h[i])), pts=Q["tp"], sig=ex, tag="yesterday's open broken")]
    return []
