"""Rows 0-44 of the testable list (V1 .. V58-2). Read from rows/all_rows.json; choices where the video is silent are in notes."""
import numpy as np
from yt592 import eng as E
from yt592.kit import (strat, untestable, T, I, hl, candle, green, red, body, rng, first_break, scan, sig_from, swing_low, swing_high, pivots,
                 vwap_bars, vwap_arr, opt_bars, buy_stop_intent, opt_intent, legs_intent, touch_after, close_beyond, range_rank, opt_hist_bars, ha_bars, by_delta)

NAN = float("nan")


def _ddn(D, Q, side):
    """DD Nifty family: Supertrend + pivot level + Bollinger + RSI (+ Williams %R / ADX), exit on a close back through Supertrend"""
    tf = Q["tf"]; B = D.bars(tf); line, dr = D.ind("st", tf, Q["st_n"], Q["st_k"]); lo, mid, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"])
    rs = D.ind("rsi", tf, Q["rsi_n"]); pv = pivots(D)
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (B.c > line) & (rs > Q["rsi_hi"]) & (B.c > hi)
        dn = (dr < 0) & (B.c < line) & (rs < 100 - Q["rsi_hi"]) & (B.c < lo)
        if Q.get("piv", True): up &= B.c > pv["R1"]; dn &= B.c < pv["S1"]
        if Q.get("wr_n"):
            wr = D.ind("willr", tf, Q["wr_n"]); up &= wr > Q["wr_hi"]; dn &= wr < -100 - Q["wr_hi"]
        if Q.get("adx_max"):
            ax = D.ind("adx", tf, 14)[0]; up &= ax < Q["adx_max"]; dn &= ax < Q["adx_max"]
    if side > 0: dn[:] = False
    if side < 0: up[:] = False
    early = B.e < T(Q["t_from"]); up[early] = False; dn[early] = False         # the first candle in the window counts as fresh
    exc = sig_from(D, tf, (B.c < line)); exp_ = sig_from(D, tf, (B.c > line)); out = []
    for s, j, m in scan(D, tf, up, dn, Q["t_from"], "15:14"):
        it = {"s": s, "m": m, "sig": exc if s > 0 else exp_}
        if Q["st_touch"]: it["istop"] = float(line[j])
        out.append(it)
    return out


def _reached(D, s, m, lvl):
    """bool [375]: True from the first minute after m in which NIFTY trades at lvl or beyond (s 1 up / -1 down)"""
    x = np.nan_to_num(s * (D.H if s > 0 else D.L), nan=-np.inf); x[: m + 1] = -np.inf; return np.maximum.accumulate(x) >= s * lvl


@strat("V1", "Supertrend, RSI 70, R1 and upper Bollinger Band together (DD Nifty)", "buy",
       P=dict(strike="p250", maxn=3, tf=3, st_n=10, st_k=3.0, bb_n=22, bb_k=2.0, rsi_n=14, rsi_hi=70, piv=True, t_from="09:15", st_touch=False),
       GRID=dict(tf=[5, 15], st_k=[2.0, 4.0], bb_n=[20], bb_k=[1.5, 2.5], rsi_hi=[60, 65, 75], piv=[False], t_from=["09:20", "09:30"], st_touch=[True]),
       notes="Settings from video 39 (Supertrend 10,3; RSI 14; Bollinger 22,2); put side = RSI under 30 and a close below S1 (video 39). "
             "Signal on the candle where all conditions first hold. The Supertrend line is the stop and the exit, and it counts only when a "
             "3-minute candle closes through it (st_touch: a version that also leaves when NIFTY touches the signal candle's line).")
def _(D, Q): return _ddn(D, Q, 0)


@strat("V2", "9:30 break of Rs 180 premium", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tx="09:45", pick="09:25", prem=180.0, until="09:35", sl=20.0, tp=40.0),
       GRID=dict(prem=[150.0, 220.0, 250.0], until=["09:30", "09:45"], sl=[15.0, 30.0], tp=[30.0, 60.0], pick=["09:20", "09:30"]),
       fixed=("strike", "expiry"),
       notes="At 9:25 the in-the-money call and put priced nearest Rs 180; a buy-stop at Rs 180 on each, whichever fills first "
             "(if already above 180, the next trade fills). Stop 180-20, target 180+40, out at 9:45.")
def _(D, Q):
    m = T(Q["pick"]); atm = D.atm(m); out = []
    for s in (1, -1):
        best = None
        for K in D.strikes():
            if s * (K - atm) > 0: continue                                  # in the money (or at the money)
            o = D.opt(s, K, 0)
            if o is None or not np.isfinite(o["cf"][m]): continue
            d = abs(o["cf"][m] - Q["prem"])
            if best is None or d < best[0]: best = (d, K)
        if best: out.append(buy_stop_intent(s, m, best[1], 0, Q["prem"], Q["until"], Q["prem"] - Q["sl"], Q["prem"] + Q["tp"], oco="a"))
    return out


def _v04(D, Q):
    B = D.bars(15); out = []
    for j in range(1, B.n):
        if B.a[j] >= T("14:45") or not np.isfinite(B.c[j]): continue
        c = B.c[j]
        for s in (1, -1):
            lvl = D.PH if s > 0 else D.PL
            if s * (c - lvl) <= 0: continue
            cnt = (lambda x: B.c[x] < B.o[x]) if s > 0 else (lambda x: B.c[x] > B.o[x])
            r = next((x for x in (j - 1, j - 2) if x >= 0 and cnt(x)), None)
            if r is None or any(cnt(x) for x in range(r + 1, j)): continue
            run, x = 0, r
            while x >= 0 and cnt(x): run, x = run + 1, x - 1
            if run > Q["max_red"] or any(s * (B.c[x] - B.o[r]) > 0 for x in range(r + 1, j)) or s * (c - B.o[r]) <= 0: continue
            stop = B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"]; R = abs(c - stop)
            out.append(I(D, s, B.e[j], stop, rr=Q["r1"], itgt2=c + s * Q["r2"] * R, end_on_tgt=True))
    return out


@strat("V4-1", "Previous-day high/low side, two-candle pullback", "buy",
       P=dict(maxn=3, max_red=2, buf=2.0, r1=1.0, r2=2.0),
       GRID=dict(max_red=[1, 3], buf=[0.0, 5.0, 10.0], r1=[0.5, 1.5], r2=[1.5, 3.0]),
       notes="Half the lot at 1:1, half at 1:2. Stop beyond the entry candle by 2 points (buffer not stated). After a stop a new setup may be "
             "traded (3 trades a day at most); once a trade has reached 1:1 there is no new trade that day, whatever becomes of its second half.")
def _(D, Q):
    """the setups up to the first trade that reaches 1:1 before its stop: from then on the day is over (both are NIFTY levels, so NIFTY tells)"""
    out = []; free = -1
    for it in _v04(D, Q):
        out.append(it); s, m = it["s"], it["m"]
        if m < free: continue                                                # an earlier trade is still open: the book skips this one
        free = 999
        for q in range(m + 1, 375):
            if s * ((D.L[q] if s > 0 else D.H[q]) - it["istop"]) <= 0: free = q; break
            if s * ((D.H[q] if s > 0 else D.L[q]) - it["itgt"]) >= 0: return out
    return out


@strat("V6", "Break of the last two days' highs and lows", "buy",
       P=dict(maxn=3, tf=5, which="both", buf=6.0, tp=45.0, last="15:00"),
       GRID=dict(tf=[3, 15], which=["either"], buf=[3.0, 10.0], tp=[30.0, 60.0, 80.0], last=["12:00", "13:30"]),
       notes="Signal: a 5-minute close above the higher of the last two days' highs (mirror: below the lower low); entry when that candle's "
             "high (low) trades again; stop 6 points beyond the signal candle (captions say 5-7.5); target 45 points. First candle skipped. "
             "At most 3 trades a day; two losing trades end the day.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); h1, l1 = D.PH, D.PL; h2, l2 = D.daily(2)[1], D.daily(2)[2]
    hi = max(h1, h2) if Q["which"] == "both" else min(h1, h2); lo = min(l1, l2) if Q["which"] == "both" else max(l1, l2); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        for s, lv in ((1, hi), (-1, lo)):
            if s * (B.c[j] - lv) > 0 and s * (B.c[j - 1] - lv) <= 0:
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, Q["last"])
                if m is None: continue
                stop = B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"]
                out.append(I(D, s, m, stop, pts=Q["tp"], ref=trig, max_losses=2))
    return sorted(out, key=lambda x: x["m"])


@strat("V7", "Supertrend, RSI 50 cross and ADX 20", "buy",
       P=dict(maxn=3, tf=5, st_n=10, st_k=3.0, rsi_n=14, adx_min=20, buf=2.0, rr_t=2.0, wait=3),
       GRID=dict(tf=[3, 15], st_k=[2.0, 4.0], rsi_n=[9, 21], adx_min=[15, 25, 30], rr_t=[1.5, 3.0], wait=[1, 6]),
       notes="Entry when the signal candle's high (low) trades within the next 3 candles; stop its other end +-2; target 1:2; "
             "stop to cost at 1:1 (NIFTY level). The day's first candle is compared with yesterday's last RSI.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); line, dr = D.ind("st", tf, Q["st_n"], Q["st_k"]); rs = D.ind("rsi", tf, Q["rsi_n"]); ax = D.ind("adx", tf, 14)[0]
    p0 = D.ind_prev("rsi", tf, Q["rsi_n"]); p0 = p0[np.isfinite(p0)]; pr = np.concatenate([[p0[-1] if len(p0) else np.nan], rs[:-1]])
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (rs > 50) & (pr <= 50) & (ax > Q["adx_min"]); dn = (dr < 0) & (rs < 50) & (pr >= 50) & (ax > Q["adx_min"])
    out = []
    for s, j, e in scan(D, tf, up, dn, "09:15", "15:00", edge=False):
        trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, min(374, e + Q["wait"] * tf))
        if m is None: continue
        stop = B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"]
        out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, ibe=1.0))
    return sorted(out, key=lambda x: x["m"])


@strat("V8", "9:35 and 9:40 candle range", "buy",
       P=dict(maxn=1, a="09:35", b="09:45", rr_t=2.0, last="15:00"),
       GRID=dict(a=["09:30", "09:40"], b=["09:50", "10:00"], rr_t=[1.0, 1.5, 3.0], last=["11:00", "12:30"]),
       notes="Range = the 9:35 and 9:40 five-minute candles; entry when NIFTY trades beyond it; stop the other side; target 1:2.")
def _(D, Q):
    hi, lo = hl(D, Q["a"], Q["b"]); r = first_break(D, hi, lo, T(Q["b"]), Q["last"], mode="touch")
    if not r: return []
    s, m = r; ref = hi if s > 0 else lo; stop = lo if s > 0 else hi
    return [I(D, s, m, stop, rr=Q["rr_t"], ref=ref)]


@strat("V9", "Expiry-day break of the previous day's low", "buy",
       P=dict(strike="itm2", days="exp_only", side="put", maxn=1, tf=5, body_min=0.6, tp=35.0, last="13:00"),
       GRID=dict(tf=[3, 15], body_min=[0.4, 0.75], tp=[25.0, 50.0, 70.0], last=["11:00", "15:00"]),
       notes="Taught for puts on expiry day; strong red = body at least 60% of the candle. No first stop is given: the signal candle's "
             "high is used. Half off at +35 points (half the planned move); from then on the other half's stop is at cost, and it also "
             "leaves once NIFTY trades above the high of the last finished 5-minute candle; otherwise out at 15:15. Calls mirror it only "
             "in versions (side=both).")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = []
    lj = np.searchsorted(B.e, np.arange(375) - 1, side="right") - 1             # last candle finished before each minute (-1 = none)
    with np.errstate(invalid="ignore"):
        brk = {-1: (lj >= 0) & (D.H > B.h[lj]), 1: (lj >= 0) & (D.L < B.l[lj])}
    def half2(s, e, c):                                                         # the trail: only after the first target was reached
        r = _reached(D, s, e, c + s * Q["tp"]); return brk[s] & np.concatenate([[False], r[:-1]])
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]) or rng(B, j) <= 0: continue
        strong = body(B, j) >= Q["body_min"] * rng(B, j)
        if strong and red(B, j) and B.c[j] < D.PL and B.c[j - 1] >= D.PL:
            c = D.Cf[e]; out.append(I(D, -1, e, B.h[j], pts=Q["tp"], itgt2=None, ibe=Q["tp"] / abs(c - B.h[j]), sig=half2(-1, e, c)))
        if strong and green(B, j) and B.c[j] > D.PH and B.c[j - 1] <= D.PH:
            c = D.Cf[e]; out.append(I(D, 1, e, B.l[j], pts=Q["tp"], itgt2=None, ibe=Q["tp"] / abs(c - B.l[j]), sig=half2(1, e, c)))
    return out


untestable("V10", "Needs stock prices and a gap-down stock list (F&O stocks); only NIFTY options are in the data.")


@strat("V11", "9/20 EMA pullback after a range break", "buy",
       P=dict(maxn=2, tf=5, f=9, sl=20, rng_end="09:45", look=5, last="14:30"),
       GRID=dict(tf=[3, 15], f=[5, 13], sl=[13, 34], rng_end=["09:30", "10:15"], look=[3, 8], last=["12:00", "13:30"]),
       notes="Range = 9:15-9:45 (not stated). After a 5-minute close beyond it, a pullback candle that opens on the trend side of the EMAs "
             "and touches the 9 or 20 EMA, then (or on the same candle) a green candle that closes above both (calls) is the entry. A close "
             "below both EMAs cancels the pullback: a fresh one is needed. Stop = the lowest low of the last 5 candles; exit when a candle "
             "closes below both EMAs.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); e9 = D.ind("ema", tf, Q["f"]); e20 = D.ind("ema", tf, Q["sl"]); hi, lo = hl(D, "09:15", Q["rng_end"])
    br = first_break(D, hi, lo, T(Q["rng_end"]), Q["last"], tf=tf)
    if not br: return []
    s, mb = br; out = []; touched = False
    exc = sig_from(D, tf, (B.c < np.fmin(e9, e20)) if s > 0 else (B.c > np.fmax(e9, e20)))
    for j in range(B.n):
        e = int(B.e[j])
        if e <= mb or e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        lo_e, hi_e = np.fmin(e9[j], e20[j]), np.fmax(e9[j], e20[j])
        if (s > 0 and B.c[j] < lo_e) or (s < 0 and B.c[j] > hi_e): touched = False; continue            # the support failed
        if (s > 0 and B.l[j] <= hi_e and B.o[j] >= lo_e) or (s < 0 and B.h[j] >= lo_e and B.o[j] <= hi_e): touched = True
        if touched and ((s > 0 and B.o[j] >= lo_e and B.c[j] > hi_e and green(B, j)) or (s < 0 and B.o[j] <= hi_e and B.c[j] < lo_e and red(B, j))):
            stop = swing_low(B, j, Q["look"]) if s > 0 else swing_high(B, j, Q["look"])
            out.append(I(D, s, e, stop, sig=exc)); touched = False
    return out


@strat("V12", "First 30 minutes: break, pullback, confirm", "buy",
       P=dict(maxn=1, rng_end="09:45", last="11:30", tx="14:00", buf=2.0, tp=20.0),
       GRID=dict(rng_end=["09:30", "10:15"], last=["10:30", "12:30"], buf=[5.0], tp=[15.0, 30.0, 40.0]),
       notes="After a 5-minute close beyond 9:15-9:45, a pullback candle against it and then a candle closing beyond the pullback "
             "candle's extreme confirm. Stop 2 points beyond the confirming candle; half off at +20 points, half held to the stop or 2 pm.")
def _(D, Q):
    B = D.bars(5); hi, lo = hl(D, "09:15", Q["rng_end"]); br = first_break(D, hi, lo, T(Q["rng_end"]), Q["last"], tf=5)
    if not br: return []
    s, mb = br; pb = None
    for j in range(B.n):
        e = int(B.e[j])
        if e <= mb or not np.isfinite(B.c[j]): continue
        if e > T(Q["last"]): break
        if pb is None:
            if (s > 0 and red(B, j)) or (s < 0 and green(B, j)): pb = j
            continue
        if (s > 0 and B.c[j] > B.h[pb] and green(B, j)) or (s < 0 and B.c[j] < B.l[pb] and red(B, j)):
            stop = B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"]
            return [I(D, s, e, stop, pts=Q["tp"], itgt2=None)]
        if (s > 0 and red(B, j)) or (s < 0 and green(B, j)): pb = j
    return []


@strat("V13-2", "DD Nifty, tuned call version", "buy",
       P=dict(strike="p250", side="call", maxn=3, tx="15:25", pstop=0.15, be=0.15, trail=(0.15, 0.15), tf=3, st_n=10, st_k=3.0, bb_n=20, bb_k=3.5,
              rsi_n=14, rsi_hi=75, piv=True, wr_n=14, wr_hi=-10, t_from="09:15", st_touch=False),
       GRID=dict(tf=[5], st_k=[2.0, 4.0], bb_n=[22], bb_k=[2.5, 3.0], rsi_hi=[65, 70, 80], wr_n=[0], piv=[False], t_from=["09:20", "09:30"]),
       notes="Bollinger 20, 3.5 SD as stated; Williams %R length 14 assumed (not spoken). 15% stop on the premium, to cost at +15%, then trailed "
             "15%; out when a 3-minute candle closes below Supertrend (no stop on a touch of the line). Until 15:28 (15:25 used).")
def _(D, Q): return _ddn(D, Q, 1)


@strat("V13-3", "DD Nifty, tuned put version", "buy",
       P=dict(strike="p250", side="put", maxn=3, tx="15:25", pstop=0.20, tf=3, st_n=10, st_k=4.0, bb_n=20, bb_k=3.0, rsi_n=14, rsi_hi=75, piv=True, adx_max=30, t_from="09:20", st_touch=False),
       GRID=dict(tf=[5], st_k=[3.0], bb_n=[22], bb_k=[2.0, 2.5], rsi_hi=[65, 70, 80], adx_max=[0, 40], piv=[False], t_from=["09:15", "09:30"]),
       notes="RSI under 25 = rsi_hi 75 mirrored; Bollinger 20, 3 SD as stated. Only the first candle (9:15-9:18) is skipped: conditions that "
             "already held on it still give a signal on the next one. 20% stop on the premium; out when a 3-minute candle closes above "
             "Supertrend(10,4) (no stop on a touch of the line).")
def _(D, Q): return _ddn(D, Q, -1)


@strat("V14", "First-hour range false break", "buy",
       P=dict(strike="atm", maxn=6, tx="15:15", rng_end="10:15", last="14:30", rr_t=2.0, tf=5),
       GRID=dict(rng_end=["09:45", "10:45"], last=["12:30", "13:30"], rr_t=[1.0, 1.5, 3.0], tf=[3, 15]),
       notes="A 5-minute close outside 9:15-10:15, then a close back inside: trade back into the range; stop beyond the extreme of the "
             "move outside; target 2x the stop. Two losing trades end the day; at most 6 trades a day (ours, the video names no number).")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); hi, lo = hl(D, "09:15", Q["rng_end"]); out = []; state = 0; ext = NAN
    for j in range(B.n):
        e = int(B.e[j]); c = B.c[j]
        if B.a[j] < T(Q["rng_end"]) or not np.isfinite(c): continue
        if e > T(Q["last"]): break
        if state == 0:
            if c > hi: state, ext = 1, B.h[j]
            elif c < lo: state, ext = -1, B.l[j]
            continue
        ext = max(ext, B.h[j]) if state > 0 else min(ext, B.l[j])
        if lo <= c <= hi:
            s = -state; out.append(I(D, s, e, ext, rr=Q["rr_t"], max_losses=2)); state = 0
    return out


def _pdh_break(D, Q, mode):
    tf = Q["tf"]; B = D.bars(tf); out = []; big = Q["big"]
    ar = D.ind("atr", tf, 10); ap = D.ind_prev("atr", tf, 10); ap = ap[np.isfinite(ap)]
    for j in range(B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        for s, lv in ((1, D.PH), (-1, D.PL)):
            c0, c1 = (B.c[j - 1] if j >= 1 else D.open), B.c[j]                  # before the first candle: the day's open
            if mode == "break":
                # first candle closing beyond the level is j-1 and j confirms in the same colour, or j itself is a very big candle
                r10 = np.nanmean([rng(B, x) for x in range(max(0, j - 10), j)]) if j >= 2 else ar[0] if j == 1 else ap[-1] if len(ap) else NAN
                good = lambda x: (green(B, x) and B.h[x] - B.c[x] <= Q["wick"] * rng(B, x)) if s > 0 else (red(B, x) and B.c[x] - B.l[x] <= Q["wick"] * rng(B, x))
                one = s * (c1 - lv) > 0 and s * (c0 - lv) <= 0 and np.isfinite(r10) and rng(B, j) >= big * r10 and good(j)
                two = j >= 1 and s * (c0 - lv) > 0 and s * ((B.c[j - 2] if j >= 2 else D.open) - lv) <= 0 and good(j - 1) and good(j) and s * (c1 - c0) > 0
                if not (one or two): continue
                if one: stop = (B.h[j] + B.l[j]) / 2
                else: ext = min(B.l[j], B.l[j - 1]) if s > 0 else max(B.h[j], B.h[j - 1]); stop = c1 - s * abs(c1 - ext) * (1 + Q["buf"])
                if s * (c1 - stop) <= 0: continue
                out.append(I(D, s, e, stop, rr=Q["rr_t"], ibe=Q["rr_t"] / 2))
            else:   # trap: candle j-1 closes beyond the level, candle j closes straight back inside -> reverse
                if not (j >= 2 and s * (c0 - lv) > 0 and s * (c1 - lv) < 0 and s * (B.c[j - 2] - lv) <= 0): continue
                wk = (B.c[j] - B.l[j]) if s > 0 else (B.h[j] - B.c[j])          # the wick on the side of the new trade
                if not ((red(B, j) if s > 0 else green(B, j)) and wk <= Q["wick"] * rng(B, j)): continue
                ext = max(B.h[j], B.h[j - 1]) if s > 0 else min(B.l[j], B.l[j - 1])
                stop = c1 + s * abs(ext - c1) * (1 + Q["buf"]); out.append(I(D, -s, e, stop, rr=Q["rr_t"], ibe=Q["rr_t"] / 2))
    return sorted(out, key=lambda x: x["m"])


@strat("V18-1", "Previous-day high/low break with a second candle", "buy",
       P=dict(maxn=2, tf=5, big=2.0, buf=0.15, wick=0.1, rr_t=2.0, last="14:30"),
       GRID=dict(tf=[3, 15], big=[1.5, 3.0], buf=[0.0, 0.3], wick=[0.0, 0.25, 1.0], rr_t=[1.0, 1.5, 3.0], last=["11:30", "13:00"]),
       notes="Break = a 5-minute close beyond yesterday's high; confirmed by a second candle of the same colour closing further, or the "
             "break candle itself very big = at least 2x the average range of the last 10 candles (the day's first two candles: 2x the "
             "10-candle ATR before them). Good candle = no upper wick on a green one (no lower wick on a red one), taken as at most 10% of "
             "its range. Stop beyond the two candles + 15%; for the very big candle its 50% level, no buffer. Target 1:2. Once NIFTY is "
             "halfway to the target the stop goes to the entry level, standing in for the trader's price-action level.")
def _(D, Q): return _pdh_break(D, Q, "break")


@strat("V18-2", "Previous-day high/low trap", "buy",
       P=dict(maxn=1, tf=5, big=2.0, buf=0.12, wick=0.1, rr_t=2.0, last="14:30"),
       GRID=dict(tf=[3, 15], buf=[0.0, 0.3], wick=[0.25, 1.0], rr_t=[1.0, 1.5, 3.0], last=["11:30", "13:00"]),
       notes="One candle closes beyond yesterday's high (low), the next closes back inside: reverse. The candle coming back must be a good "
             "one: red with almost no lower wick for a put, green with almost no upper wick for a call (at most 10% of its range). Stop beyond "
             "the two candles + 12%; target 1:2. Once NIFTY is halfway to the target the stop goes to the entry level, standing in for "
             "the trader's price-action level. One trade a day.")
def _(D, Q): return _pdh_break(D, Q, "trap")


@strat("V18-3", "Gap fill before 11:00", "buy",
       P=dict(maxn=1, tf=5, min_gap=30.0, buf=0.15, wick=0.2, big_sl=70.0, rr_t=2.0, last="11:00"),
       GRID=dict(tf=[3, 15], min_gap=[15.0, 50.0], buf=[0.0, 0.3], wick=[0.4, 1.0], big_sl=[50.0, 100.0], rr_t=[1.0, 1.5, 3.0], last=["10:00", "12:00"]),
       notes="Gap up: a 5-minute close below the first 5-minute candle's low before 11:00, with at least 30 points left to yesterday's "
             "close; only a fresh close through that line counts (the candle before closed on the other side), by a red candle whose lower "
             "wick is at most 20% of its range; no trade once NIFTY has traded back to yesterday's close. Stop beyond the signal candle + 15%; "
             "if that candle's end is over 70 points away, the latest swing high (a candle at least as high as both neighbours) above "
             "the close + 15%. Target the nearer of 1:2 and yesterday's close; stop to the entry level halfway to the target. Gap down "
             "mirrors it.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); c0 = candle(D, "09:15", tf)
    if c0 is None or not np.isfinite(D.gap): return []
    s = -1 if D.open > D.PC else 1
    lvl = c0["l"] if s < 0 else c0["h"]
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        c = B.c[j]
        if s * (c - lvl) <= 0 or s * (B.c[j - 1] - lvl) > 0: continue           # only a fresh close through the line
        if (np.nanmin(D.L[:e + 1]) <= D.PC) if s < 0 else (np.nanmax(D.H[:e + 1]) >= D.PC): return []           # gap already filled
        if not ((red(B, j) and c - B.l[j] <= Q["wick"] * rng(B, j)) if s < 0 else (green(B, j) and B.h[j] - c <= Q["wick"] * rng(B, j))): continue
        if s * (D.PC - c) >= Q["min_gap"]:
            X = B.h if s < 0 else B.l; ext = X[j]
            if abs(c - ext) > Q["big_sl"]:                                      # too far: the latest swing point beyond the close
                sw = [X[x] for x in range(1, j) if s * (X[x] - X[x - 1]) <= 0 and s * (X[x] - X[x + 1]) <= 0 and s * (c - X[x]) > 0]
                if sw and abs(c - sw[-1]) < abs(c - ext): ext = sw[-1]
            stop = c - s * abs(c - ext) * (1 + Q["buf"]); R = abs(c - stop)
            tg = c + s * min(Q["rr_t"] * R, abs(D.PC - c)); return [I(D, s, e, stop, tgt=tg, ibe=abs(tg - c) / 2 / R)]
    return []


@strat("V20", "First-hour range sweep on the 1-hour chart", "buy",
       P=dict(maxn=2, tx="15:29", rr_t=2.0, max_risk=0.5, tf=60),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], max_risk=[0.3, 1.0], tf=[30]),
       notes="1-hour candles from 9:15. A later candle trades beyond the first hour's high (low) but closes back inside: reverse at its "
             "close. Stop = that candle's extreme, counted only on a 1-hour close beyond it (exit signal); target the nearer of 1:2 and "
             "the other end of the first hour. Skip if the stop is over 0.5% of NIFTY. After a candle has closed beyond one side, "
             "that side's sweeps are no longer traded that day; the other side's still are (up to two trades a day). Out at 3:29 pm.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); c0 = candle(D, "09:15", 60)
    if c0 is None: return []
    hi, lo = c0["h"], c0["l"]; out = []; dead = {1: False, -1: False}
    for j in range(B.n):
        if B.a[j] < 60 or not np.isfinite(B.c[j]): continue
        c = B.c[j]; e = int(B.e[j])
        for s, sw, ext in ((-1, B.h[j] > hi and lo <= c <= hi, B.h[j]), (1, B.l[j] < lo and lo <= c <= hi, B.l[j])):
            if not sw or dead[s] or abs(ext - c) > Q["max_risk"] / 100 * c: continue
            R = abs(ext - c); tg = c + s * min(Q["rr_t"] * R, abs((lo if s < 0 else hi) - c))
            sg = sig_from(D, tf, (B.c > ext) if s < 0 else (B.c < ext))
            out.append(I(D, s, e, None, tgt=tg, sig=sg))
        if c > hi: dead[-1] = True
        if c < lo: dead[1] = True
    return sorted(out, key=lambda x: x["m"])


untestable("V22", "Built for the weekly expiry AFTER next (two weeks out) and rolled over several days; the data holds only this week's and next week's expiry.")


@strat("V24", "Brahmastra: Supertrend, MACD and VWAP", "buy",
       P=dict(maxn=3, tf=5, st_n=20, st_k=2.0, near=30.0, back=3, mac_win=2, htf=15),
       GRID=dict(tf=[3, 15], st_n=[10, 14], st_k=[1.5, 3.0], near=[15.0, 60.0], back=[2, 5], mac_win=[0, 4], htf=[0]),
       notes="Supertrend(20,2), as set in the video, changes colour and MACD(12,26,9) crosses the same way within 2 candles before or after it; "
             "entry on the candle that completes the pair, with MACD still on that side, the last finished 15-minute candle's Supertrend and "
             "MACD on that side too, and the close within 30 points of VWAP (equal-weight day average; NIFTY has no volume). The "
             "'India VIX above 20' advice is left out: VIX was there on only 31 of the 490 days and the rule then has no trades. Stop at the extreme 3 candles back (fewer if the day has fewer); exit when Supertrend turns.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); line, dr = D.ind("st", tf, Q["st_n"], Q["st_k"]); m_, g, _h = D.ind("macd", tf, 12, 26, 9); vw = vwap_bars(D, tf)
    fl = np.zeros(B.n, bool); fl[1:] = np.isfinite(dr[1:]) & np.isfinite(dr[:-1]) & (dr[1:] != dr[:-1]); w = Q["mac_win"]; out = []
    if Q["htf"]: B2 = D.bars(Q["htf"]); d2 = D.ind("st", Q["htf"], Q["st_n"], Q["st_k"])[1]; m2, g2, _x = D.ind("macd", Q["htf"], 12, 26, 9)
    with np.errstate(invalid="ignore"):
        xu = (m_ > g) & (np.concatenate([[np.nan], m_[:-1]]) <= np.concatenate([[np.nan], g[:-1]]))
        xd = (m_ < g) & (np.concatenate([[np.nan], m_[:-1]]) >= np.concatenate([[np.nan], g[:-1]]))
    for j in range(2, B.n):
        if not np.isfinite(B.c[j]) or not np.isfinite(dr[j]): continue
        s = int(dr[j]); X = xu if s > 0 else xd; k0 = max(0, j - w)
        if not fl[k0:j + 1].any() or not (X[k0:j + 1].any() if fl[j] else X[j]): continue        # j completes the pair flip + cross
        if s * (m_[j] - g[j]) <= 0 or abs(B.c[j] - vw[j]) > Q["near"]: continue
        if Q["htf"]:
            k = B2.at(int(B.e[j]))
            if k < 0 or d2[k] != s or s * (m2[k] - g2[k]) <= 0: continue
        jb = max(0, j - Q["back"]); stop = B.l[jb] if s > 0 else B.h[jb]
        if s * (B.c[j] - stop) <= 0: continue
        sg = sig_from(D, tf, dr < 0 if s > 0 else dr > 0); out.append(I(D, s, int(B.e[j]), stop, sig=sg))
    return out


untestable("V25", "Stock options only (the video says it does not work on index options), read on 30-second candles; the data holds NIFTY "
           "options in 1-minute candles.", "9:15 stock option in the first 30 seconds (Rajesh Jain)")


@strat("V26", "Two red 15-minute candles, sell the call", "sell",
       P=dict(maxn=1, tx="15:00", mirror=False),
       GRID=dict(mirror=[True]),
       notes="First 15-minute candle red and the second closes below its low: sell the ATM call at 9:45; exit when a 15-minute candle "
             "closes above the first candle's high, or at 3 pm. Calls only as taught (mirror = sell the put after two green candles).")
def _(D, Q):
    c0, c1 = candle(D, "09:15", 15), candle(D, "09:30", 15)
    if c0 is None or c1 is None: return []
    B = D.bars(15); m = c1["e"]
    if c0["c"] < c0["o"] and c1["c"] < c0["l"]:
        return [legs_intent(m, [(1, D.atm(m), -1)], sig=sig_from(D, 15, B.c > c0["h"]), dir=-1)]
    if Q["mirror"] and c0["c"] > c0["o"] and c1["c"] > c0["h"]:
        return [legs_intent(m, [(-1, D.atm(m), -1)], sig=sig_from(D, 15, B.c < c0["l"]), dir=1)]
    return []


@strat("V27", "First 15-minute range, 5-minute close", "buy",
       P=dict(maxn=2, min_stop=20.0, rr_t=2.0, last="14:00", tf=5),
       GRID=dict(min_stop=[10.0, 30.0, 40.0], rr_t=[1.0, 1.5, 3.0], last=["11:00", "12:30"], tf=[3, 15]),
       notes="A 5-minute close outside the 9:15-9:30 range from 9:30: buy that side; stop at the signal candle's other end but at least "
             "20 points away; target 1:2; stop to the entry level once NIFTY is halfway to the target. If the first trade is stopped "
             "(also at the entry level), the next fresh 5-minute close outside the range is traded too; a trade that reached its target ends "
             "the day. Exit time not stated: 15:15.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); hi, lo = hl(D, "09:15", "09:30"); out = []
    with np.errstate(invalid="ignore"): up, dn = B.c > hi, B.c < lo
    for s, j, m in scan(D, tf, up, dn, "09:30", Q["last"]):
        c = B.c[j]; ext = B.l[j] if s > 0 else B.h[j]; d = max(abs(c - ext), Q["min_stop"])
        out.append(I(D, s, m, c - s * d, rr=Q["rr_t"], ibe=Q["rr_t"] / 2, end_on_tgt=True))
    return out


@strat("V31", "2:55 pm candle break", "buy",
       P=dict(maxn=1, tx="15:15", ext=4.5, buf=1.5, max_sl=55.0, at="14:55", rr_t=0.0),
       GRID=dict(ext=[0.0, 2.0, 8.0], buf=[5.0, 10.0], max_sl=[50.0, 60.0, 999.0], at=["14:45", "14:50"], rr_t=[1.0, 2.0]),
       notes="The 2:55-3:00 five-minute candle; entry when the next candle trades 4.5 points beyond its high (low); stop 1.5 points past "
             "the other side; no trade if that stop is over 55 points from the entry (50 to 60 stated); out at 3:15 (target 1:2 only as a version).")
def _(D, Q):
    c = candle(D, Q["at"], 5)
    if c is None or c["h"] - c["l"] + Q["ext"] + Q["buf"] > Q["max_sl"]: return []
    for m in range(c["e"] + 1, min(c["e"] + 6, 360)):
        up, dn = D.H[m] > c["h"] + Q["ext"], D.L[m] < c["l"] - Q["ext"]
        if up or dn:
            s = 1 if up and not dn else (-1 if dn and not up else (1 if D.C[m] >= D.O[m] else -1))
            ref = c["h"] + Q["ext"] if s > 0 else c["l"] - Q["ext"]; stop = c["l"] - Q["buf"] if s > 0 else c["h"] + Q["buf"]
            return [I(D, s, m, stop, rr=Q["rr_t"] or None, ref=ref)]
    return []


@strat("V32", "9:45 call, bought after a 14% rise", "buy",
       P=dict(strike="sig", side="call", maxn=1, tx="15:00", pstop=0.77, ptgt=0.49, at="09:45", rise=0.14),
       GRID=dict(at=["09:30", "10:00", "10:30"], rise=[0.07, 0.10, 0.20]),
       fixed=("strike", "expiry"),
       notes="ATM call's price at 9:45; buy-stop 14% above it; stop 77% and target 49% of the entry (the optimiser values read on "
             "screen); out at 3 pm. Calls only.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); o = D.opt(1, K, 0)                         # the price at 9:45:00
    if o is None or not np.isfinite(o["cf"][m]): return []
    return [buy_stop_intent(1, m, K, 0, o["cf"][m] * (1 + Q["rise"]), "15:00")]


untestable("V33", "A daily-chart swing trade held for days (futures; target the opposite band); the data holds only weekly options a day at a time.")


def _pf(x, box, rev):
    """Point & Figure on closes (boxes not rounded): -> (sell, buy) bool arrays, True where an O column falls below the previous O
    column's bottom (double-bottom break) / an X column rises above the previous X column's top"""
    n = len(x); sell = np.zeros(n, bool); buy = np.zeros(n, bool); col = 0; top = bot = None; px_top = po_bot = None; fired = False
    for i in range(n):
        p = x[i]
        if not np.isfinite(p): continue
        if col == 0:
            if top is None: top = bot = p; continue
            if p >= bot + box: col, top, fired = 1, p, False
            elif p <= top - box: col, bot, fired = -1, p, False
            continue
        if col == 1:
            top = max(top, p)
            if p <= top - rev * box: px_top, col, bot, fired = top, -1, p, False
        else:
            bot = min(bot, p)
            if p >= bot + rev * box: po_bot, col, top, fired = bot, 1, p, False
        if not fired and col == -1 and po_bot is not None and bot < po_bot: sell[i] = True; fired = True
        if not fired and col == 1 and px_top is not None and top > px_top: buy[i] = True; fired = True
    return sell, buy


@strat("V36-1", "Straddle sale on a Point & Figure signal under VWAP", "sell",
       P=dict(maxn=2, tx="15:15", box=2.0, rev=3, sl_pts=10.0, last="14:30", dte_max=2),
       GRID=dict(dte_max=[9], box=[1.0, 3.0, 5.0], rev=[2], sl_pts=[6.0, 15.0, 20.0], last=["12:00", "15:00"]),
       notes="Only on the three sessions up to NIFTY's weekly expiry (0-2 trading days left); the video trades Sensex on the other days. "
             "Combined ATM straddle (strike nearest the open in 100s) on 1-minute closes; its VWAP from both legs' volume. Point & Figure box Rs 2, "
             "3-box reversal (not stated): a double-bottom break while the straddle is under its VWAP = sell both legs. Stop Rs 10 on "
             "the combined price; exit when it closes back above VWAP. On expiry day out at 14:30 (the trader skips the last hour). Partial bookings every 10 points are not modelled (1 lot).")
def _(D, Q):
    if D.dte > Q["dte_max"] or not np.isfinite(D.open): return []
    K = int(np.floor(D.open / 100 + .5)) * 100; c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
    if c is None or p is None: return []
    x = c["cf"] + p["cf"]; vc, vp = np.nan_to_num(c["v"]), np.nan_to_num(p["v"])
    vw = (np.cumsum(np.nan_to_num(c["cf"]) * vc) / np.maximum(np.cumsum(vc), 1)) + (np.cumsum(np.nan_to_num(p["cf"]) * vp) / np.maximum(np.cumsum(vp), 1))
    sell, _b = _pf(x, Q["box"], Q["rev"]); out = []
    with np.errstate(invalid="ignore"):
        above = x > vw
    xp = T("14:30") - 1
    if D.is_exp: above[xp:] = True                                              # expiry day: closed at 14:30, no new sale after it
    for m in np.flatnonzero(sell):
        if m < 5 or m > T(Q["last"]) or (D.is_exp and m >= xp) or not x[m] < vw[m]: continue
        out.append(legs_intent(int(m), [(1, K, -1), (-1, K, -1)], cstop_pts=Q["sl_pts"], sig=above.copy()))
    return out




def _range_v38(D, Q, kind):
    a, b = "09:15", Q["rng_end"]; hi, lo = hl(D, a, b)
    if not np.isfinite(hi): return None
    rk = range_rank(D, a, b, 20)
    if kind == "wide" and not rk >= Q["rk"]: return None
    if kind == "narrow" and not rk <= 1 - Q["rk"]: return None
    return hi, lo


@strat("V38-1", "60-minute range breakout, 3 or 4 days before expiry", "buy",
       P=dict(maxn=1, tx="15:29", rng_end="10:15", last="12:00", rk=0.5, dte_set="3,4"),
       GRID=dict(rng_end=["09:45", "10:45"], last=["11:00", "13:00"], rk=[0.0, 0.7], dte_set=["2,3,4", "3", "4"]),
       notes="'Wide range' = the first hour's range above the median of the last 20 days' first hours (no number given). Days to expiry "
             "counted in trading days. First 1-minute close beyond the range before noon; stop = a 1-minute close beyond the other side; "
             "hold to 3:29 pm.")
def _(D, Q):
    if str(D.dte) not in Q["dte_set"].split(","): return []
    r = _range_v38(D, Q, "wide")
    if not r: return []
    hi, lo = r; br = first_break(D, hi, lo, T(Q["rng_end"]), Q["last"], tf=1)
    if not br: return []
    s, m = br; return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]


@strat("V38-2", "30-minute range retest, expiry day or the day before", "buy",
       P=dict(maxn=1, tx="15:29", rng_end="09:45", within=60, near=5.0, away=10.0, rk=0.5, dte_set="0,1"),
       GRID=dict(rng_end=["09:30", "10:15"], within=[30, 90], near=[0.0, 10.0, 20.0], away=[0.0, 25.0], rk=[0.0, 0.7], dte_set=["0", "1", "0,1,2"]),
       notes="'Narrow' = the first 30 minutes' range below the 20-day median. Breakout = a 1-minute close beyond; retest = NIFTY first trades "
             "at least 15 points beyond the broken edge (the 5-point retest zone + 10; not stated), then comes back within 5 points of it, all "
             "within 60 minutes (entry then); stop = a 1-minute close beyond the other side; 3:29 pm.")
def _(D, Q):
    if str(D.dte) not in Q["dte_set"].split(","): return []
    r = _range_v38(D, Q, "narrow")
    if not r: return []
    hi, lo = r; br = first_break(D, hi, lo, T(Q["rng_end"]), "14:30", tf=1)
    if not br: return []
    s, mb = br; edge = hi if s > 0 else lo; left = False
    for m in range(mb, min(mb + Q["within"], 374) + 1):
        if not left:                                                            # NIFTY must first move away from the edge
            left = bool(s * ((D.H[m] if s > 0 else D.L[m]) - edge) >= Q["near"] + Q["away"]); continue
        if (s > 0 and D.L[m] <= edge + Q["near"]) or (s < 0 and D.H[m] >= edge - Q["near"]):
            return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]
    return []


@strat("V38-3", "5-minute range, failed break", "buy",
       P=dict(maxn=1, tx="15:29", rng_end="09:20", last="12:00", dte_set="1,3"),
       GRID=dict(rng_end=["09:30", "09:45"], last=["11:00", "13:00"], dte_set=["1", "3", "1,2,3"]),
       notes="First 5 minutes' range; a 1-minute close beyond one side, then a 1-minute close beyond the OTHER side before noon = trade "
             "that way; stop = a 1-minute close back beyond the first side; hold to 3:29 pm. Only 1 or 3 trading days before expiry.")
def _(D, Q):
    if str(D.dte) not in Q["dte_set"].split(","): return []
    hi, lo = hl(D, "09:15", Q["rng_end"]); br = first_break(D, hi, lo, T(Q["rng_end"]), Q["last"], tf=1)
    if not br: return []
    s0, mb = br; s = -s0
    for m in range(mb + 1, T(Q["last"]) + 1):
        if np.isfinite(D.C[m]) and ((s > 0 and D.C[m] > hi) or (s < 0 and D.C[m] < lo)):
            return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]
    return []


@strat("V38-4", "The same three range signals as a credit spread", "hedged",
       P=dict(maxn=1, tx="15:29", dl=0.2, rk=0.5),
       GRID=dict(dl=[0.1, 0.15, 0.3], rk=[0.0, 0.7]),
       notes="All three V38 signals, on every day (no day-to-expiry filter for the spread; wide / narrow = 20-day median): bullish = sell the ATM put, buy the "
             "out-of-the-money put nearest 0.2 delta (Black-Scholes from its own price at the signal minute); bearish = the call spread. Both legs closed on the stop signal or at 3:29 pm.")
def _(D, Q):
    out = []
    alld = "0,1,2,3,4,5,6,7,8"                                          # no day-to-expiry filter for the spread
    for f, q in ((REG_V38["V38-1"], dict(rng_end="10:15", last="12:00", rk=Q["rk"], dte_set=alld)), (REG_V38["V38-2"], dict(rng_end="09:45", within=60, near=5.0, away=10.0, rk=Q["rk"], dte_set=alld)),
                 (REG_V38["V38-3"], dict(rng_end="09:20", last="12:00", dte_set=alld))):
        for it in f(D, q):
            s = it["s"]; m = it["m"]; K = D.atm(m); Kw = by_delta(D, -s, m, Q["dl"])
            if Kw is None or Kw == K: continue
            out.append(legs_intent(m, [(-s, K, -1), (-s, Kw, 1)], sig=it["sig"], dir=s))
    out = sorted(out, key=lambda x: x["m"]); keep = []
    for x in out:                                                       # one spread a minute (the first signal)
        if not keep or keep[-1]["m"] != x["m"]: keep.append(x)
    return keep


from yt592.kit import REG  # noqa: E402
REG_V38 = {k: REG[k].signals for k in ("V38-1", "V38-2", "V38-3")}


@strat("V41", "20 EMA pullback on 15 minutes", "buy",
       P=dict(maxn=2, n=20, sl=45.0, tp=125.0, tf=15),
       GRID=dict(n=[9, 50], sl=[30.0, 60.0], tp=[80.0, 175.0], tf=[5]),
       notes="Above the 20 EMA a red candle touches it; the first green candle closing above that red candle's high = call. Stop 45 points "
             "(stated 40-50), target 125 points (100-150), or out when a red candle closes below the previous candle's low. Calls only while the "
             "5 SMA is above the 20 EMA. Puts mirror it (5 SMA below).")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["n"]); ma5 = D.ind("sma", tf, 5); out = []; pb = {1: None, -1: None}
    with np.errstate(invalid="ignore"):
        exc = sig_from(D, tf, np.concatenate([[False], (B.c[1:] < B.l[:-1]) & (B.c[1:] < B.o[1:])]))
        exp_ = sig_from(D, tf, np.concatenate([[False], (B.c[1:] > B.h[:-1]) & (B.c[1:] > B.o[1:])]))
    for j in range(B.n):
        if not np.isfinite(B.c[j]) or not np.isfinite(em[j]): continue
        if red(B, j) and B.l[j] <= em[j] and B.c[j] >= em[j]: pb[1] = j
        if green(B, j) and B.h[j] >= em[j] and B.c[j] <= em[j]: pb[-1] = j
        for s in (1, -1):
            r = pb[s]
            if r is None or r == j: continue
            if s > 0 and green(B, j) and B.c[j] > B.h[r] and B.c[j] > em[j] and ma5[j] > em[j]:
                out.append(I(D, 1, int(B.e[j]), B.c[j] - Q["sl"], pts=Q["tp"], sig=exc)); pb[1] = None
            if s < 0 and red(B, j) and B.c[j] < B.l[r] and B.c[j] < em[j] and ma5[j] < em[j]:
                out.append(I(D, -1, int(B.e[j]), B.c[j] + Q["sl"], pts=Q["tp"], sig=exp_)); pb[-1] = None
    return out


@strat("V42", "200 EMA side, pullback and base break", "buy",
       P=dict(strike="itm1", expiry="next_exp", maxn=2, tf=15, n=200, base=3, pull=2, rr_t=2.0),
       GRID=dict(tf=[5], n=[100], base=[2, 4], pull=[1, 3], rr_t=[1.5, 3.0]),
       notes="The hand-drawn trendline is replaced by a rule: above the 200 EMA, at least 2 red candles (the pullback), then a 3-candle "
             "base; a green candle closing above the base's high = call. Stop = the pullback low; half at 2:1; only then the other half's "
             "stop goes to the entry level and it leaves when a candle closes under both the 10 and 20 EMA or the 10 EMA crosses below the 20 "
             "(puts mirrored). Slightly in the money; next week's expiry on an expiry day. Volume is not used (NIFTY has none); the 'price "
             "keeps crossing the 200 EMA = no trade' filter is not coded (no measure given); nor are the optional RSI filter and the "
             "sideways / ADX / RSI time stop.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["n"]); e10 = D.ind("ema", tf, 10); e20 = D.ind("ema", tf, 20); out = []
    with np.errstate(invalid="ignore"):
        exc = sig_from(D, tf, (B.c < np.fmin(e10, e20)) | E.cross_dn(e10, e20)); exp_ = sig_from(D, tf, (B.c > np.fmax(e10, e20)) | E.cross_up(e10, e20))
    def add(s, j, stop):                                                        # the EMA exit works only after 2:1 was reached
        e = int(B.e[j]); c = B.c[j]; far = _reached(D, s, e, c + Q["rr_t"] * (c - stop))
        out.append(I(D, s, e, stop, rr=Q["rr_t"], ref=c, itgt2=None, ibe=Q["rr_t"], sig=(exc if s > 0 else exp_) & far))
    for j in range(Q["base"] + Q["pull"], B.n):
        if not np.isfinite(B.c[j]) or not np.isfinite(em[j]): continue
        bs = range(j - Q["base"], j); ps = range(j - Q["base"] - Q["pull"], j - Q["base"])
        if not all(np.isfinite(B.c[x]) for x in list(bs) + list(ps)): continue
        bh, bl = max(B.h[x] for x in bs), min(B.l[x] for x in bs)
        if B.c[j] > em[j] and all(red(B, x) for x in ps) and green(B, j) and B.c[j] > bh:
            stop = min(min(B.l[x] for x in ps), bl); add(1, j, stop)
        if B.c[j] < em[j] and all(green(B, x) for x in ps) and red(B, j) and B.c[j] < bl:
            stop = max(max(B.h[x] for x in ps), bh); add(-1, j, stop)
    return out


@strat("V43", "9:30 to 10:00 range, first break", "buy",
       P=dict(maxn=1, a="09:30", b="10:00", buf=2.0),
       GRID=dict(a=["09:15", "09:45"], b=["10:15", "10:30"], buf=[0.0, 5.0]),
       notes="Range of the 9:30 and 9:45 fifteen-minute candles; the first side traded through (no close needed); stop the other side "
             "+2 points; no target is taught: held to the stop or 15:15.")
def _(D, Q):
    hi, lo = hl(D, Q["a"], Q["b"]); r = first_break(D, hi, lo, T(Q["b"]), "15:00", mode="touch")
    if not r: return []
    s, m = r; return [I(D, s, m, (lo - Q["buf"]) if s > 0 else (hi + Q["buf"]), ref=hi if s > 0 else lo)]


@strat("V44", "3-minute Heikin Ashi pullback to the 100 EMA (futures rule, options bought)", "buy",
       P=dict(maxn=5, tf=3, n=100, doji=0.25, red_n=2, rev_n=2, t_from="10:00", t_to="12:00", rr_t=1.0),
       GRID=dict(tf=[5], n=[50, 200], doji=[0.15, 0.4], red_n=[1, 3], rev_n=[3], t_from=["09:30"], t_to=["13:00", "14:30"], rr_t=[1.5, 2.0]),
       notes="Taught on NIFTY futures; tested by buying the ATM option. Heikin Ashi candles on 3 minutes, above the 100 EMA (of real "
             "closes), at least 2 red HA candles (the pullback), then 2 or 3 green ones (the reversal, ignored), then a doji (body at most 25% of "
             "its range): buy when the doji's high trades in the next 3 candles; stop the doji's low; target 1:1. Puts mirror it. "
             "10 am to noon.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); ho, hh, hl_, hc = D.ind("ha", tf); em = D.ind("ema", tf, Q["n"]); out = []
    for j in range(Q["red_n"], B.n):
        e = int(B.e[j])
        if e < T(Q["t_from"]) or e > T(Q["t_to"]) or not np.isfinite(hc[j]): continue
        r = hh[j] - hl_[j]
        if r <= 0 or abs(hc[j] - ho[j]) > Q["doji"] * r: continue
        for s in (1, -1):
            if not s * (B.c[j] - em[j]) > 0: continue
            k = 0
            while j - 1 - k >= 0 and s * (hc[j - 1 - k] - ho[j - 1 - k]) > 0: k += 1                    # reversal candles just before the doji
            pull = range(j - k - Q["red_n"], j - k)
            if not Q["rev_n"] <= k <= Q["rev_n"] + 1 or pull.start < 0 or not all(s * (hc[x] - ho[x]) < 0 for x in pull): continue
            trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, min(e + 3 * tf, T(Q["t_to"])))
            if m is None: continue
            out.append(I(D, s, m, B.l[j] if s > 0 else B.h[j], rr=Q["rr_t"], ref=trig))
    return sorted(out, key=lambda x: x["m"])


@strat("V46", "10:00 candle break", "buy",
       P=dict(maxn=2, hold=105, buf=5.0, c0="10:00", last="12:15", rr1=1.0, rr2=1.5, pmax=20.0, hold_m=105),
       GRID=dict(buf=[0.0, 10.0], c0=["09:45", "10:15", "10:30"], last=["10:45", "11:15", "13:15"], pmax=[15.0, 30.0], rr1=[1.5, 2.0], rr2=[1.0, 2.0]),
       notes="The 10:00-10:15 candle: first trade beyond its high (low) until 12:15 (the first 3 hours); stop the other side +5 "
             "points on NIFTY or 20 points on the option (15-20 stated), whichever comes first; target 1:1, cut to the previous day's high (low) "
             "when that lies before it. If NIFTY reaches the first trade's stop, the opposite side at once with 1:1.5. Each trade is closed "
             "after 105 minutes (1.5-2 hours stated), and a reversal counts only if the first stop is hit within that time. Two trades end the "
             "day. 'Previous-day level just ahead = no trade' is not coded (no distance given).")
def _(D, Q):
    c = candle(D, Q["c0"], 15)
    if c is None: return []
    hi, lo = c["h"], c["l"]; r = first_break(D, hi, lo, c["e"] + 1, Q["last"], mode="touch")
    if not r: return []
    s, m = r; lvl = hi if s > 0 else lo; stop = lo - Q["buf"] if s > 0 else hi + Q["buf"]
    def tgt(s, ref, stop, rr):                                                 # rr x the risk, cut to yesterday's high / low on the way
        t = ref + s * rr * abs(ref - stop); pdx = D.PH if s > 0 else D.PL; return pdx if s * (pdx - ref) > 0 and s * (t - pdx) > 0 else t
    tg = tgt(s, lvl, stop, Q["rr1"]); out = [I(D, s, m, stop, tgt=tg, ref=lvl, pstop_pts=Q["pmax"])]
    for q in range(m + 1, min(m + 1 + Q["hold_m"], 360)):                                                # was the first trade stopped (before its target)?
        if not np.isfinite(D.C[q]): continue
        if s * ((D.L[q] if s > 0 else D.H[q]) - stop) <= 0:
            s2 = -s; st2 = hi + Q["buf"] if s > 0 else lo - Q["buf"]
            out.append(I(D, s2, q, st2, tgt=tgt(s2, stop, st2, Q["rr2"]), ref=stop, pstop_pts=Q["pmax"])); break
        if s * ((D.H[q] if s > 0 else D.L[q]) - tg) >= 0: break
    return out


@strat("V48", "EMA 10, EMA 20 and DEMA 100 stack", "buy",
       P=dict(maxn=2, tf=5, sl=12.0, tp=22.0, t_to="14:00"),
       GRID=dict(tf=[3, 15], sl=[8.0, 20.0], tp=[15.0, 30.0, 45.0], t_to=["12:00", "15:00"]),
       notes="5 minutes: close > EMA 10 > EMA 20 > DEMA 100; a pullback candle touching EMA 10 or 20, then a bullish engulfing or a "
             "morning star closes = call (W bottoms not coded); the touch must be on that candle or one of the 2 before it. Stop 12 points "
             "(10-15), target 22 (20-25). Gold and silver zones, 9:15-14:00 (the smaller silver size is not modelled); at most 2 trades a day.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); e1 = D.ind("ema", tf, 10); e2 = D.ind("ema", tf, 20); dm = D.ind("dema", tf, 100); out = []; lt = {1: -99, -1: -99}         # lt: last touch
    for j in range(2, B.n):
        e = int(B.e[j])
        if e > T(Q["t_to"]) or not np.isfinite(B.c[j]) or not np.isfinite(dm[j]): continue
        upst = e1[j] > e2[j] > dm[j]; dnst = e1[j] < e2[j] < dm[j]
        if upst and B.l[j] <= e1[j]: lt[1] = j
        if dnst and B.h[j] >= e1[j]: lt[-1] = j
        eng_u = green(B, j) and red(B, j - 1) and B.c[j] >= B.o[j - 1] and B.o[j] <= B.c[j - 1]
        eng_d = red(B, j) and green(B, j - 1) and B.c[j] <= B.o[j - 1] and B.o[j] >= B.c[j - 1]
        ms_u = red(B, j - 2) and body(B, j - 1) < 0.3 * max(rng(B, j - 1), 1e-9) and green(B, j) and B.c[j] > (B.o[j - 2] + B.c[j - 2]) / 2
        ms_d = green(B, j - 2) and body(B, j - 1) < 0.3 * max(rng(B, j - 1), 1e-9) and red(B, j) and B.c[j] < (B.o[j - 2] + B.c[j - 2]) / 2
        if upst and j - lt[1] <= 2 and B.c[j] > e1[j] and (eng_u or ms_u):
            out.append(I(D, 1, e, B.c[j] - Q["sl"], pts=Q["tp"])); lt[1] = -99
        if dnst and j - lt[-1] <= 2 and B.c[j] < e1[j] and (eng_d or ms_d):
            out.append(I(D, -1, e, B.c[j] + Q["sl"], pts=Q["tp"])); lt[-1] = -99
    return out


@strat("V49", "Expiry-day iron condor outside the VIX range", "hedged",
       P=dict(days="exp_only", maxn=1, tx="15:29", div=19.10, wing=200, vix_cap=25.0),
       GRID=dict(div=[15.87, 25.0], wing=[100, 300], vix_cap=[18.0, 99.0]),
       notes="Expected move = VIX / 19.10 % of the open; at 9:15 sell the call and put just outside (rounded outward to 50), buy wings 200 "
             "points farther (distance not stated; at most 450 points from the 9:15 strike, as the data hold only ATM +-500); hold to 3:29 pm. Only if VIX under 25.")
def _(D, Q):
    v = D.vix[0]
    if not np.isfinite(v) or v >= Q["vix_cap"] or not np.isfinite(D.open): return []
    r = D.open * v / Q["div"] / 100; kc = int(np.ceil((D.open + r) / 50) * 50); kp = int(np.floor((D.open - r) / 50) * 50)
    a0 = D.atm(0); cw, pw = min(kc + Q["wing"], a0 + 450), max(kp - Q["wing"], a0 - 450)
    if cw <= kc or pw >= kp: return []
    return [legs_intent(0, [(1, kc, -1), (-1, kp, -1), (1, cw, 1), (-1, pw, 1)])]


@strat("V50", "1-minute Heikin Ashi bounce off the lower Bollinger Band (option chart)", "buy",
       P=dict(strike="sig", maxn=2, tx="10:15", end="10:15", bb_n=20, bb_k=2.0, max_risk=20.0, rr_t=2.0, start="09:15"),
       GRID=dict(bb_n=[14, 30], bb_k=[1.5, 2.5], max_risk=[10.0, 30.0], rr_t=[1.0, 1.5, 3.0], start=["09:25", "09:35"], end=["09:45", "10:00"]),
       fixed=("strike", "expiry"),
       notes="Call and put of the opening strike (this week). Bollinger(20,2) and Heikin Ashi on each option's 1-minute candles, warmed "
             "up with yesterday's candles of the same contract; the band comes from the HA closes, touch and stop from the HA low. After a "
             "touch of the lower band, the first green HA candle: buy-stop Re 1 above its high (next 3 minutes); stop its low - Re 1 (skip if "
             "risk over 20); target 1:2; from 9:15, done by 10:15.")
def _(D, Q):
    K = D.atm(0, D.open) if np.isfinite(D.open) else D.atm(0); out = []
    for s in (1, -1):
        h = opt_hist_bars(D, s, K, 0, 1)
        if h is None: continue
        c, hh, ll, oo, n = h; ho, hhh, hll, hc = ha_bars(oo, hh, ll, c); lo, mid, hi = E.bollinger(hc, Q["bb_n"], Q["bb_k"])
        off = len(c) - n; touched = False
        for m in range(0, T(Q["end"]) - 1):
            i = off + m
            if not np.isfinite(c[i]): continue
            if hll[i] <= lo[i]: touched = True
            if m < T(Q["start"]): continue
            if touched and hc[i] > ho[i]:
                lv, st = hhh[i] + 1.0, hll[i] - 1.0; risk = lv - st
                if risk <= Q["max_risk"]:
                    out.append(buy_stop_intent(s, m, K, 0, lv, min(m + 4, T(Q["end"])), st, lv + Q["rr_t"] * risk))
                touched = False
    return sorted(out, key=lambda x: x["m"])


@strat("V54-1", "3-minute close beyond Supertrend, VWAP and the 20 VWMA", "buy",
       P=dict(maxn=2, tf=3, st_n=10, st_k=3.0, ma=20, rr_t=2.0, t_from="09:25"),
       GRID=dict(tf=[5], st_k=[2.0, 4.0], ma=[10, 50], rr_t=[1.5, 3.0], t_from=["09:30", "10:00"]),
       notes="NIFTY has no volume: VWAP = the day's equal-weight average, VWMA 20 = SMA 20. A 3-minute close above all three after 9:25 = "
             "call (the first candle where all hold); stop = a close below the signal candle's low; target 1:2 (NIFTY). "
             "The 'lines sloping and spread apart, not tangled' filter is not coded (no measure given).")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); line, dr = D.ind("st", tf, Q["st_n"], Q["st_k"]); vw = vwap_bars(D, tf); ma = D.ind("sma", tf, Q["ma"]); out = []
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (B.c > vw) & (B.c > ma); dn = (dr < 0) & (B.c < vw) & (B.c < ma)
    for s, j, e in scan(D, tf, up, dn, Q["t_from"], "15:00"):
        ext = B.l[j] if s > 0 else B.h[j]; c = B.c[j]
        out.append(I(D, s, e, None, tgt=c + s * Q["rr_t"] * abs(c - ext), sig=sig_from(D, tf, (B.c < ext) if s > 0 else (B.c > ext))))
    return out


@strat("V55-1", "First-candle low break on the option's chart, to sell", "sell",
       P=dict(strike="sig", maxn=2, tx="15:15", ema_n=34, first=5),
       GRID=dict(ema_n=[21, 50], first=[15]),
       fixed=("strike", "expiry"),
       notes="ATM call and put of the open, locked. Sell one when it trades below the low of its own first 5-minute candle; stop = the "
             "high of that first candle (the candle whose low was broken); exit when a 5-minute candle of that option closes above its 34 EMA "
             "(warmed up with yesterday's candles) and the next candle trades above that candle's high. The call and the put are sold "
             "independently, so both can be open together. Day-end exit not stated: 15:15.")
def _(D, Q):
    K = D.atm(0, D.open) if np.isfinite(D.open) else D.atm(0); out = []; f = Q["first"]
    for s in (1, -1):
        o = D.opt(s, K, 0)
        if o is None or not np.isfinite(o["l"][:f]).any(): continue
        lo = np.nanmin(o["l"][:f]); h = opt_hist_bars(D, s, K, 0, 5)
        if h is None: continue
        c, hh, ll, oo, n = h; em = E.ema(c, Q["ema_n"])[len(c) - n:]; ob = opt_bars(o, 5)
        sg = np.zeros(375, bool)
        for j in range(ob["n"] - 1):
            if ob["c"][j] > em[j]:                                              # then the next candle must trade above this one's high
                a1 = int(ob["e"][j]) + 1; hit = np.flatnonzero(np.nan_to_num(o["h"][a1:a1 + 5], nan=-1.0) > ob["h"][j])
                if len(hit): sg[a1 + hit[0]] = True
        for m in range(f, 370):
            if np.isfinite(o["l"][m]) and o["l"][m] < lo:
                out.append(legs_intent(m, [(s, K, -1)], lstops=[float(np.nanmax(o["h"][:f]))], sig=sg, dir=-s, overlap=True)); break
    return sorted(out, key=lambda x: x["m"])


def sig_from_opt(ob, mask):
    s = np.zeros(375, bool)
    with np.errstate(invalid="ignore"):
        for j in range(ob["n"]):
            if mask[j] and np.isfinite(ob["c"][j]): s[int(ob["e"][j])] = True
    return s


@strat("V55-2", "Option climbs back above its 21 and 34 EMA", "buy",
       P=dict(strike="sig", maxn=4, tx="15:15", f=21, sl=34, wait=2),
       GRID=dict(f=[9, 13], sl=[50], wait=[1, 3]),
       fixed=("strike", "expiry"),
       notes="Locked ATM call and put of the open, 5-minute option candles, EMAs warmed up with yesterday's candles. After closing below "
             "both EMAs, a candle closing above both: buy-stop above its high for the next 2 candles; stop its low; exit on a close "
             "below the 21 EMA. Re-entries allowed.")
def _(D, Q):
    K = D.atm(0, D.open) if np.isfinite(D.open) else D.atm(0); out = []
    for s in (1, -1):
        h = opt_hist_bars(D, s, K, 0, 5)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; a = E.ema(c, Q["f"]); b = E.ema(c, Q["sl"]); below = False
        o = D.opt(s, K, 0); ob = opt_bars(o, 5); ex = sig_from_opt(ob, ob["c"] < a[off:])
        for j in range(n):
            i = off + j
            if not np.isfinite(c[i]) or not np.isfinite(b[i]): continue
            if c[i] < min(a[i], b[i]): below = True
            elif below and c[i] > max(a[i], b[i]):
                e = int(ob["e"][j]); out.append(buy_stop_intent(s, e, K, 0, hh[i] + 0.05, min(e + 5 * Q["wait"], 374), ll[i] - 0.05, None, sig=ex)); below = False
    return sorted(out, key=lambda x: x["m"])


untestable("V57-1", "Needs advance/decline, the top-10 stocks and sector data for its checklist; not in the data.")
untestable("V57-2", "Sensex option with the same breadth checklist (advance/decline, top stocks, sectors); not in the data.")


@strat("V58-2", "First 30-minute candle break, sell the option (Bank Nifty rule on NIFTY)", "sell",
       P=dict(maxn=1, tx="15:15", ctgt=0.10, mode="touch"),
       GRID=dict(ctgt=[0.05, 0.15, 0.25], mode=["close"]),
       notes="Taught on Bank Nifty; tested on NIFTY. Below the 9:15-9:45 candle: sell the ATM call; above: sell the ATM put. Target "
             "30 Bank Nifty option points is about 10% of its ATM premium, so 10% of the premium received; stop = NIFTY back at the other "
             "end of the candle. One trade a day.")
def _(D, Q):
    hi, lo = hl(D, "09:15", "09:45"); r = first_break(D, hi, lo, T("09:45"), "15:00", mode=Q["mode"], tf=1)
    if not r: return []
    s, m = r; K = D.atm(m); sg = np.zeros(375, bool)
    with np.errstate(invalid="ignore"):
        sg = (D.H >= hi) if s < 0 else (D.L <= lo)
    leg = (-1, K, -1) if s > 0 else (1, K, -1)
    return [legs_intent(m, [leg], comb_tgt=Q["ctgt"], sig=sg, dir=s)]
