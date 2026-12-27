"""Group 17: R1-066-1 and R1-066-2 (the day's first 5-minute candle; a big gap and the pause after it), R1-087 (order block at a key level),
R1-103 (5-minute break checked by the 15-minute close), R1-110 (9 / 21 EMA on the option's own chart)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, hl, sig_from, opt_vwap, buy_stop_intent

NAN = float("nan")


# ------------------------------------------------------------------------------------------------ R1-066-1, R1-066-2: the day's first 5-minute candle
def _first(D, n):
    """high, low and close of the day's first n minutes"""
    hi, lo = hl(D, 0, n); c = D.C[:n]; c = c[np.isfinite(c)]
    return hi, lo, (float(c[-1]) if len(c) else NAN)


def _r066a(D, Q):
    """The first candle forms on a zone of yesterday's levels. Support: the levels and the day's low lie within `near` points of each
    other and the candle closes above the levels -> call when NIFTY takes out the candle's high; stop at the day's low. Resistance:
    the levels and the day's high lie within `near` points and the candle closes below them -> put when NIFTY takes out its low.
    A level of yesterday within `near` points beyond the candle (support just under a low, resistance just over a high) must break too."""
    n = Q["first"]; hi, lo, c0 = _first(D, n)
    if not (np.isfinite(hi) and np.isfinite(c0) and np.isfinite(D.PC)) or hi - lo >= Q["big"]: return []
    pairs = {"hc": [(D.PH, D.PC)], "lc": [(D.PL, D.PC)], "both": [(D.PH, D.PC), (D.PL, D.PC)]}[Q["zone"]]
    s = 0; edge = NAN
    for lv in pairs:
        top, bot = max(lv), min(lv)
        if c0 > top and max(top, lo) - min(bot, lo) <= Q["near"]: s, edge = 1, min(bot, lo); break
        if c0 < bot and max(top, hi) - min(bot, hi) <= Q["near"]: s, edge = -1, max(top, hi); break
    if not s: return []
    trig = hi if s > 0 else lo; t1 = min(T(Q["t_to"]), 373); H, L, C = D.H, D.L, D.C; hit = None
    wall = [x for x in (D.PH, D.PL, D.PC) if 0 < s * (x - trig) <= Q["near"]]                       # a level just beyond the candle
    if wall: trig = max(wall) if s > 0 else min(wall)                                               # has to give way as well
    ends = set(int(e) for e in D.bars(5).e)
    for m in range(n, t1 + 1):
        if not np.isfinite(C[m]): continue
        if s * ((L[m] if s > 0 else H[m]) - edge) < 0: return []        # the zone itself gave way first: no longer a support / resistance
        if Q["mode"] == "touch": go = s * ((H[m] if s > 0 else L[m]) - trig) > 0
        else: go = m in ends and s * (C[m] - trig) > 0
        if go: hit = m; break
    if hit is None or hit < T(Q["t_from"]): return []
    day = float(np.nanmin(L[: hit + 1])) if s > 0 else float(np.nanmax(H[: hit + 1]))
    stop = day if Q["stop_at"] == "day" else (min(day, edge) if s > 0 else max(day, edge))
    return [I(D, s, hit, stop - s * Q["buf"], rr=Q["rr_t"], ref=trig if Q["mode"] == "touch" else None)]        # in at the break level / at the close


@strat("R1-066-1", "First 5-minute candle break at a previous-day support or resistance zone", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", first=5, zone="hc", near=50.0, big=100.0, mode="touch", stop_at="day",
              buf=0.0, rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="The first 5-minute NIFTY candle of the day is traded only when it forms at a zone where yesterday's high and yesterday's close lie close together. If it closes above both, they are a "
             "support: the ATM call is bought when NIFTY passes the candle's high, stop at the day's low. If it closes under both, they are a resistance: the ATM put is bought when NIFTY falls below the "
             "candle's low, stop at the day's high. The target is twice the risk. No trade when that candle spans 100 points or more, when NIFTY stays inside it or when the zone gives way first; so it "
             "trades only on a few mornings a month.",
       filled="How near is near is not said: yesterday's high, yesterday's close and the day's low (for a put the day's high) must lie within 50 points of one another. The 100 points are the trader's own "
              "figure for a big NIFTY candle, which they avoid, or trade later with half the quantity: here it is no trade. The trader leaves a broken low alone while a support right under it holds: if yesterday's low "
              "lies within 50 points below the candle, it has to break too before the put is bought. No target is given: 1:2, counted from the broken level. Left out, as they come without a measure: half the "
              "quantity against the trend, and selling when the market goes sideways and the premium melts away, with the new entry after that. Ours: ATM of this week, breaks from 9:20 to 14:30, one trade a day, out at 15:15.")
def _(D, Q): return _r066a(D, Q)


def _r066b(D, Q):
    """One first move (a big gap with a small first candle), then a pause: no new day high or low for `pause` full minutes. The break of
    the day's low or high after such a pause is the trade: against the gap -> target yesterday's close (gap fill), with it -> rr."""
    hi, lo, c0 = _first(D, 5); g = D.open - D.PC
    if not (np.isfinite(hi) and np.isfinite(g)): return []
    gap, big = abs(g) >= Q["gap_pts"], hi - lo >= Q["small"]
    if not {"gap": gap and not big, "candle": big and not gap, "either": gap != big}[Q["move"]]: return []
    gs = (1 if g > 0 else -1) if gap else 0                              # the gap's direction (0: the first move was the candle)
    H, L, C = D.H, D.L, D.C; t0, t1 = T(Q["t_from"]), min(T(Q["t_to"]), 373)
    if gs and gs * ((lo if gs > 0 else hi) - D.PC) <= 0: return []       # filled inside the first candle already
    last = max(int(np.nanargmax(H[:5])), int(np.nanargmin(L[:5])))       # the minute of the latest new day high / low
    for m in range(5, t1 + 1):
        if not np.isfinite(C[m]): continue
        up, dn = H[m] > hi, L[m] < lo
        if up or dn:
            if m - last > Q["pause"] and m >= t0 and up != dn:
                s = 1 if up else -1; fill = gs != 0 and s == -gs; x = hi if up else lo; px = float(D.Cf[m])      # x: the level broken
                held = any(0 < s * (v - x) <= Q["clear"] and s * (px - v) <= 0 for v in (D.PH, D.PL))       # a level just beyond still holds
                if not held and (gs == 0 or Q["dirs"] == "both" or (Q["dirs"] == "fill") == fill):
                    a = {"pause": last + 1, "recent": max(last + 1, m - Q["pause"]), "day": 0}[Q["stop_at"]]
                    stop = float(np.nanmin(L[a: m + 1])) if s > 0 else float(np.nanmax(H[a: m + 1]))
                    if s * (px - stop) > 0:
                        if not fill: return [I(D, s, m, stop, rr=Q["rr_t"], ref=x)]
                        if s * (D.PC - px) > 0: return [I(D, s, m, stop, tgt=D.PC, ref=x)]
            hi, lo = max(hi, H[m]), min(lo, L[m]); last = m
        if gs and -gs * (D.PC - (L[m] if gs > 0 else H[m])) <= 0: return []   # the gap is filled: the set-up is over
    return []


@strat("R1-066-2", "Big gap, small first candle: trade the break of the pause that follows", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", move="gap", gap_pts=100.0, small=100.0, pause=15, dirs="both",
              stop_at="pause", clear=0.0, rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY on a day that opens 100 points or more away from yesterday's close, while the first candle spans less than 100 points. The market must then spend some time: at least 15 minutes "
             "without a new high or low of the day. The first break after such a pause is traded, above the day's high with the ATM call, below the day's low with the ATM put. A break against the gap aims at "
             "yesterday's close, where the gap is filled; a break in the gap's direction aims at twice the risk. The stop is the other end of the pause; once the gap has been filled nothing is bought, and "
             "there is one trade a day.",
       filled="The trader gives no number for a big gap or a small candle: both limits are 100 points, the size they call a big NIFTY candle. 'Spends some time' has no length either: 15 minutes is the shortest "
              "wait the trader names for a market to settle. The stop is only hinted at (the place where the time was spent): here the lowest price of the pause for a call, the highest for a put. The break in "
              "the gap's direction has no target in the video: 1:2. Left out: half the quantity, or the full one when news and volume help, since one lot is always bought; and staying away from days of big "
              "news, for want of a calendar. Ours: ATM of this week, breaks from 9:20 to 14:30, out at 15:15.")
def _(D, Q): return _r066b(D, Q)


# ----------------------------------------------------------------------------------------------------------------- R1-087: order block at a key level
def _piv(x, k, low):
    """bool [n]: x[j] is the lowest (low=True) / highest of x[j-k .. j+k], the first of equal values. Known only at bar j+k."""
    fill = np.inf if low else -np.inf; pad = np.concatenate([np.full(k, fill), x, np.full(k, fill)])
    W = np.lib.stride_tricks.sliding_window_view(pad, 2 * k + 1); return (np.argmin(W, 1) if low else np.argmax(W, 1)) == k


def _r087(D, Q):
    """Candle 1 trades below a key level that price held above within the last `w` candles, is the lowest candle there and closes back
    above the level (the sweep); candle 3's low stays above candle 1's high (fair value gap). Candle 1's range is the order block:
    call when NIFTY first comes back to its midline, today or (untouched blocks) up to `carry` days later. Bearish blocks are the mirror
    (only the calls are taught: P keeps that side)."""
    tf, k = Q["tf"], Q["pv"]; A = E._bars_all(tf); B = D.bars(tf); nb = B.n; dd = Q["back"] + Q["carry"] + 1; i0 = D.ix - dd
    X = {x: np.concatenate([A[x][i0: D.ix].reshape(-1), getattr(B, x)]) for x in "ohlc"}
    ok = np.isfinite(X["c"]); h, l, c = (X[x][ok] for x in "hlc")
    day = np.concatenate([np.repeat(np.arange(-dd, 0), nb), np.zeros(nb, int)])[ok]; end = np.tile(B.e, dd + 1)[ok]   # day 0 = today
    n = len(c)
    if n < 2 * k + 5: return []
    ph, pl = np.flatnonzero(_piv(h, k, False)), np.flatnonzero(_piv(l, k, True))
    t0, t1 = T(Q["t_from"]), min(T(Q["t_to"]), 373); out = []; now = int(np.searchsorted(day, 0))           # now: today's first candle
    for s in (1, -1):
        lo_, hi_ = (l, h) if s > 0 else (-h, -l); cl = s * c                                     # the mirror, seen from the other side
        j = np.arange(1, n - 2); j = j[(day[j] >= -Q["carry"]) & (day[j] == day[j + 2])]
        j = j[(lo_[j + 2] > hi_[j]) & (lo_[j] < lo_[j - 1]) & (lo_[j] <= lo_[j + 1])]            # the gap; candle 1 has the deepest low
        for i in j.tolist():
            old = day >= day[i] - Q["back"]
            lv = np.concatenate([h[ph[(ph + k < i) & old[ph]]], l[pl[(pl + k < i) & old[pl]]]]) * s    # key levels known before candle 1
            held = cl[max(0, i - Q["w"]): i].max()
            if not ((lo_[i] < lv) & (cl[i] > lv) & (held > lv)).any(): continue
            top, bot = hi_[i], lo_[i]; ln = top - bot
            if not ln > 0: continue
            if day[i] < 0:                                                                       # an earlier day's block: still untouched?
                if now > i + 3 and lo_[i + 3: now].min() < top: continue
                m0 = 0
            else: m0 = int(end[i + 2]) + 1
            line = top - Q["at"] * ln; touched = False; ends = set(int(e) for e in B.e)
            for m in range(m0, t1 + 1):
                x = s * (D.L[m] if s > 0 else D.H[m])
                if not np.isfinite(x): continue
                if x <= line:                                                                    # the first return to the midline
                    if m >= t0:
                        mid = s * line; out.append(I(D, s, m, s * bot - s * Q["sl"], tgt=mid + s * Q["mult"] * ln, ref=mid))
                    break
                touched = touched or x < top
                if touched and m in ends and s * D.C[m] > top: break                             # touched the block and left: mitigated
    return sorted(out, key=lambda z: z["m"])


@strat("R1-087", "Liquidity-sweep order block with fair value gap, entry at the midline", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", side="call", tf=5, pv=6, back=5, w=3, carry=5, at=0.5, sl=15.0, mult=2.0,
              t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY with its key levels, the prices at which it has turned before. When a candle dips under such a level and closes back above it, and the low of the second candle after it stays above "
             "its high (a fair value gap), the whole range of that first candle is the order block. The ATM call is bought when NIFTY first comes back to the middle of the block, on the same day or in the next "
             "five sessions. The stop is 15 points under the block, the target twice the block's height above its middle. A block that the price has entered and left again before reaching the middle is spent; "
             "one trade a day, calls only.",
       filled="The trader marks the key levels by eye at 'strong reversals': here they are the swing highs and lows of the block's own day and the five days before it, each the extreme of six candles on both "
              "sides, and NIFTY must have closed above the level in one of the three candles before the dip. These limits were chosen so that the blocks the trader accepts in the examples of November 2025 count and those "
              "refused for want of a level do not. The stop is given as 15 to 20 points and the target as two or three times the height: 15 and two are used. An untouched block has no end in the video: five "
              "sessions are ours. A trade for falling blocks is not taught, so no put is bought. The order goes out when the minute that touches the middle is over. Ours: ATM of this week, 9:20 to 14:30, one "
              "trade a day, out at 15:15.")
def _(D, Q): return _r087(D, Q)


# ------------------------------------------------------------------------------------------------------------ R1-103: 5-minute break, 15-minute close
def _r103(D, Q):
    """A tf candle closes beyond a level it had not closed beyond before (yesterday's high, low or close; the day's own high or low once it
    has stood for `age` candles) -> trade that way; leave when a tf2 candle closes back on the wrong side of the level."""
    tf = Q["tf"]; B = D.bars(tf); V = D.bars(Q["tf2"]); use = Q["lv"].split(","); t0, t1 = T(Q["t_from"]), min(T(Q["t_to"]), 373); out = []
    fix = [x for k, x in (("pdh", D.PH), ("pdl", D.PL), ("pdc", D.PC)) if k in use and np.isfinite(x)]
    dh, dl, jh, jl, p = float(B.h[0]), float(B.l[0]), 0, 0, float(B.c[0])
    for j in range(1, B.n):
        c = float(B.c[j]); e = int(B.e[j])
        if e > t1: break
        if not np.isfinite(c): continue
        if np.isfinite(p):
            up = [x for x in fix if p <= x < c]; dn = [x for x in fix if p >= x > c]
            if "day" in use and j - jh >= Q["age"] and c > dh: up.append(dh)
            if "day" in use and j - jl >= Q["age"] and c < dl: dn.append(dl)
            for s, q in ((1, up), (-1, dn)):
                if not q or e < t0: continue
                lv = max(q) if s > 0 else min(q); stop = float(B.l[j] if s > 0 else B.h[j]); m = e         # the last level it went through
                with np.errstate(invalid="ignore"): bad = s * (V.c - lv) < 0
                k1 = int(np.searchsorted(V.e, e))                                                   # the tf2 candle this break belongs to
                if Q["wait15"]:
                    if k1 >= V.n or not np.isfinite(V.c[k1]) or bad[k1] or V.e[k1] > t1: continue
                    m = int(V.e[k1])
                if Q["check"] == "first": bad = bad & (np.arange(V.n) == k1)
                if s * (float(D.Cf[m]) - stop) > 0: out.append(I(D, s, m, stop, rr=Q["rr_t"], sig=sig_from(D, Q["tf2"], bad), max_losses=2))
        if B.h[j] > dh: dh, jh = float(B.h[j]), j
        if B.l[j] < dl: dl, jl = float(B.l[j]), j
        p = c
    return sorted(out, key=lambda z: z["m"])


@strat("R1-103", "5-minute level breakout confirmed or rejected by the 15-minute close", "buy",
       P=dict(strike="atm", expiry="near", maxn=10, tx="15:15", tf=5, tf2=15, lv="day,pdh,pdl,pdc", age=3, wait15=False, check="all",
              rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY with the high and low of the day and yesterday's high, low and close. When a candle closes above one of these levels and the candle before it had not, the ATM call is bought; the first "
             "close below one of them buys the ATM put. The stop is the other end of that candle, the target twice the risk. The 15-minute chart has to confirm: as soon as a 15-minute candle closes back on the "
             "wrong side of the level, the break counts as a false one and the option is sold. After two losing trades nothing more is bought that day.",
       filled="Stop, target and strike are not stated: the breakout candle's low (high for a put), 1:2 and the ATM option of this week are ours. The day's own high or low counts only when it was made at least "
              "three candles before the break, as the trader speaks of a market that has spent time there. If one candle goes through several levels, the last of them is watched. On a false break the trader "
              "sells half or everything: here everything. How many trades a day is not said, only to stop when the stops keep being hit: two losses, as in the trader's example, and ten trades at the very most. "
              "Left out, as they need the eye: selling on a bearish pattern or at a resistance. Signals from 9:25 (the day's first candle gives none) to 14:30 and the exit at 15:15 are ours.")
def _(D, Q): return _r103(D, Q)


# ------------------------------------------------------------------------------------------------------- R1-110: 9 / 21 EMA on the option's own chart
def _tf(o, tf):
    """an option's tf-minute candles of one day -> open, high, close (NaN where it did not trade)"""
    O, H, C = (np.asarray(o[x], float) for x in "ohc"); O = np.where(np.isfinite(O), O, C)
    if tf == 1: return O, H, C
    n = -(-375 // tf); pad = np.full(n * tf - 375, np.nan); O, H, C = (np.concatenate([x, pad]).reshape(n, tf) for x in (O, H, C))
    ok = np.isfinite(C); r = np.arange(n); return O[r, ok.argmax(1)], np.fmax.reduce(H, 1), C[r, tf - 1 - ok[:, ::-1].argmax(1)]


def _chart(D, s, K, tf):
    """the contract's own tf candles of the day before (warm-up) and today, as lists without the candles in which it did not trade:
    today's candle number (-1 the day before), open, high, close; None if it never traded today"""
    o = D.opt(s, K, 0)
    if o is None: return None
    p = D.opt_prev(s, K, 0, 1); O, H, C = _tf(o, tf); num = np.arange(len(C))
    if p is not None: num = np.concatenate([np.full(len(C), -1), num]); O, H, C = (np.concatenate(z) for z in zip(_tf(p, tf), (O, H, C)))
    ok = np.isfinite(C); return [x[ok].tolist() for x in (num, O, H, C)]


def _ema(v, n, a=None):
    """EMA of a list, as eng.ema (started from the mean of the first n values); a = 1 / n: Wilder's average, as eng.rma"""
    if len(v) < n: return [NAN] * len(v)
    a = a or 2.0 / (n + 1); x = sum(v[:n]) / n; return [NAN] * (n - 1) + [x] + [x := x + a * (u - x) for u in v[n:]]


def _rsi(v, n):
    """Wilder's RSI of a list, as eng.rsi"""
    d = [0.0] + [b - a for a, b in zip(v, v[1:])]; up = _ema([x if x > 0 else 0.0 for x in d], n, 1.0 / n); dn = _ema([-x if x < 0 else 0.0 for x in d], n, 1.0 / n)
    return [100.0 * u / (u + w) if u + w else 100.0 for u, w in zip(up, dn)]


def _r110(D, Q):
    """On the premium charts of the calls and puts: today's fast EMA crosses above the slow EMA on the contract that is at the money at that
    candle; that contract is then followed until the averages cross back: a retracement (a red candle) that takes the RSI below rsi_max,
    then buy when the premium trades above the previous candle's high."""
    tf = Q["tf"]; t0, t1 = T(Q["t_from"]), min(T(Q["t_to"]), 373); e = D.bars(tf).e; ends = e.tolist(); out = []
    atm = np.where(e <= t1, np.floor(D.Cf[e] / 50 + .5) * 50, NAN).tolist()                 # the strike at the money at each candle's close
    for K in sorted({int(k) for k in atm if k == k}):
        for s in (1, -1):
            ch = _chart(D, s, K, tf)
            if ch is None: continue
            num, o, h, c = ch; n = len(c); f, w = _ema(c, Q["f"]), _ema(c, Q["slow"])
            cross = [i for i in range(1, n) if num[i] >= 0 and f[i] > w[i] and f[i - 1] <= w[i - 1] and atm[num[i]] == K]
            if not cross: continue                                                           # no crossover today while it was at the money
            r = _rsi(c, Q["rsi_n"]); vw = opt_vwap(D.opt(s, K, 0)) if Q["vwap"] else None
            for x in cross:
                red = dip = False
                for i in range(x + 1, n):
                    m = ends[num[i]]
                    if m > t1 or not f[i] > w[i]: break                                      # the averages crossed back: no trade
                    if c[i] < o[i]: red = True
                    if red and r[i] < Q["rsi_max"]: dip = True
                    if not dip: continue
                    if m >= t0 and (vw is None or c[i] > vw[m]):
                        out.append(buy_stop_intent(s, m, K, 0, h[i] + 0.05, min(m + 1 + tf, 375), pstop_pts=Q["sl"], ptgt_pts=Q["tp"],
                                                   oco=f"c{m}", max_losses=2, max_wins=2))
                    if i + 1 < n and h[i + 1] >= h[i] + 0.05: red = dip = False              # it turned up: the next trade needs a new retracement
    return sorted(out, key=lambda z: (z["m"], -z["s"], z["K"]))


@strat("R1-110", "9/21 EMA crossover retest scalp on the option chart, 5-point stop, 10 target", "buy",
       P=dict(strike="sig", expiry="near", maxn=3, tx="15:15", tf=1, f=9, slow=21, rsi_n=14, rsi_max=45.0, sl=5.0, tp=10.0, vwap=False,
              t_from="09:20", t_to="14:30"),
       notes="The 1-minute charts of the at-the-money call and put are read, each with its own 9 and 21 EMA and RSI (14). When the 9 EMA of one of them has crossed above the 21 EMA, the trader waits for the "
             "price to fall back: at least one red candle, with the RSI under 45. That option is then bought as soon as its price passes the high of the candle before; nothing is bought while the 9 EMA is under "
             "the 21. The stop is Rs 5 under the price paid, the target Rs 10 above it. At most three trades a day, each after a new pullback, the third only after one loss and one win.",
       filled="The candle time is not said: 1 minute, because in the session shown (14 May 2026) only 1-minute candles bring the RSI down to the values the trader speaks of. The RSI rule is a single remark about the "
              "trade that was stopped out ('the RSI was not below 45, that was my mistake'): here the RSI must close under 45 during the pullback; its length of 14 is ours. The contract is the strike at the money when "
              "the averages cross, this week's expiry, and it is followed until they cross back. An option candle on this desk is made of one recorded price a minute, so its high is the higher of its two ends. "
              "Left out: waiting while the market is flat, which has no measure, and VWAP, which is only mentioned. Ours: crossovers of the same day only, buying from 9:20 to 14:30, out at 15:15.")
def _(D, Q): return _r110(D, Q)
