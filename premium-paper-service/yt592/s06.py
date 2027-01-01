"""Rows 239-282 of the testable list (V526-2 .. V589)."""
import math
import numpy as np
from yt592 import eng as E
from yt592.eng import M
from yt592.kit import (strat, untestable, T, I, green, red, body, scan, sig_from, pivots, vwap_bars, opt_bars, opt_intent,
                 legs_intent, touch_after, by_delta, fresh, NAN)


def _crosses(D, tf, fa, fb, t0="09:15", t1="15:10"):
    """candles where line a crosses line b, the first candle of the day compared with yesterday's last -> ([(s, j, e)], a, b)"""
    a, b = D.ind(fa[0], tf, *fa[1:]), D.ind(fb[0], tf, *fb[1:])
    pa, pb = D.ind_prev(fa[0], tf, *fa[1:]), D.ind_prev(fb[0], tf, *fb[1:]); ok = np.isfinite(pa) & np.isfinite(pb)
    prev = float(np.sign(pa[ok][-1] - pb[ok][-1])) if ok.any() else 0.0
    B = D.bars(tf); out = []; lo, hi = M(t0), M(t1)
    for j in range(B.n):
        if not (np.isfinite(a[j]) and np.isfinite(b[j]) and np.isfinite(B.c[j])): continue
        cur = float(np.sign(a[j] - b[j])); e = int(B.e[j])
        if cur != 0 and prev != 0 and cur != prev and lo <= e <= hi: out.append((int(cur), j, e))
        if cur != 0: prev = cur
    return out, a, b


def _ovol(D, tf=5, width=2):
    """NIFTY has no volume. Stand-in: the combined tf-minute volume of this week's calls and puts at the 9:15 ATM strike
    +- width strikes (0 where none traded) -> array over today's candles, or None"""
    K0 = D.atm(0); v = None
    for K in range(K0 - 50 * width, K0 + 50 * width + 1, 50):
        for cp in (1, -1):
            o = D.opt(cp, K, 0)
            if o is None: continue
            b = np.asarray(opt_bars(o, tf)["v"], float); v = b if v is None else v + b
    return v


def _hedge(D, cp, K, dist, m, e=0):
    """the strike `dist` points out from K on the cp side, or the farthest one short of it that traded in the last 3 minutes"""
    for d in range(int(dist), 0, -50):
        o = D.opt(cp, K + cp * d, e)
        if o is not None and fresh(o, m): return K + cp * d
    return None


@strat("V526-2", "Expiry-day call butterfly between the max put OI and max call OI strikes, 11:00 to 3:00 pm", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:00", at="11:00"),
       GRID=dict(at=["10:00", "12:00", "13:00"]),
       notes="Expiry day at 11:00: the strike with the most put open interest (support) and the one with the most call open interest "
             "(resistance) in this week's chain (ATM +-10 strikes in the data). Buy the call at the support strike, sell two calls at the "
             "strike midway (nearest 50), buy the call at the resistance strike; out at 3:00 pm. Skipped when the two strikes are less "
             "than 100 points apart or the support is not below the resistance. No stop: the debit is the most it can lose.")
def _(D, Q):
    m = T(Q["at"]) - 1; ch = D.chain(m, 0)
    cs = [(r[3], r[0]) for r in ch if np.isfinite(r[3])]; ps = [(r[4], r[0]) for r in ch if np.isfinite(r[4])]
    if not cs or not ps: return []
    Kc, Kp = max(cs)[1], max(ps)[1]
    if Kc - Kp < 100: return []
    mid = int(math.floor((Kp + Kc) / 100 + .5)) * 50
    if not Kp < mid < Kc: return []
    return [legs_intent(m, [(1, Kp, 1), (1, mid, -1), (1, mid, -1), (1, Kc, 1)])]


untestable("V530-1", "The breakout zone on the premium chart is marked by hand; no rule marks it.")
untestable("V531", "A weekly double plateau plus an iron fly held from entry to the Thursday expiry; multi-day legs are not in the engine.")
untestable("V534", "A call ratio across this week's and next week's expiries, held until the day before the next expiry; multi-day.")


@strat("V535-1", "Sunshine: ATM straddle sold with Rs 5 hedges, 9:22 to 10:16 and 1:35 to 3:15, 50% stop on each leg", "hedged",
       P=dict(maxn=2, days="exp_and_before", at1="09:22", out1="10:16", at2="13:35", out2="15:15", ls=0.5, hp=5.0),
       GRID=dict(ls=[0.3, 0.7, 1.0], hp=[2.0, 10.0], out1=["10:45", "11:30"], at2=["12:30", "14:00"]),
       notes="NIFTY on Monday and Tuesday = the day before expiry and expiry day (Wednesday and Thursday while the expiry was on "
             "Thursday); never Friday. Morning: buy the call and the put priced nearest Rs 5 (the hedges; the data's chain reaches only "
             "10 strikes out, not 20) and sell the ATM call and put, all at 9:22; each sold leg has its own 50% stop (only that leg "
             "closes); everything left goes at 10:16. Afternoon: the same again from 1:35, out at 3:15 pm.")
def _(D, Q):
    if D.wd == 4: return []                  # never Friday (the day before a Monday expiry can be one)
    out = []
    for a, b in ((Q["at1"], Q["out1"]), (Q["at2"], Q["out2"])):
        m = T(a) - 1; K = D.atm(m); hc, hq = D.by_premium(1, m, Q["hp"], 0), D.by_premium(-1, m, Q["hp"], 0)
        if hc is None or hq is None or hc <= K or hq >= K or T(b) <= m + 2: continue
        out.append(legs_intent(m, [(1, hc, 1), (-1, hq, 1), (1, K, -1), (-1, K, -1)], leg_stop=Q["ls"], tx=T(b)))
    return out


untestable("V535-2", "Crude oil options on the 4:30 pm 15-minute candle, out by 11:20 pm; MCX crude oil is not in the data.")
untestable("V538", "Needs NSE advances vs declines and sector moves to pick an F&O stock, then that stock's volume; stocks and breadth are not in the data.")


@strat("V539", "Expiry-day short strangle at equal Rs 10 premiums, stop at 3x the premium", "sell",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="10:30", prem=10.0, ls=2.0),
       GRID=dict(at=["09:45", "12:00", "13:30"], prem=[5.0, 20.0], ls=[1.0, 3.0]),
       notes="Expiry day. The marked support and resistance are not coded: the call and the put priced nearest Rs 10 at 10:30 (no time "
             "is given) are sold, one lot each. Each leg's stop is its sold price plus double (Rs 10 -> Rs 30, the 1:2 version; plus "
             "triple is a version); otherwise held to the 3:28 pm close (expiry).")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); kc, kp = D.by_premium(1, m, Q["prem"], 0), D.by_premium(-1, m, Q["prem"], 0)
    if kc is None or kp is None or kc <= K or kp >= K: return []
    return [legs_intent(m, [(1, kc, -1), (-1, kp, -1)], leg_stop=Q["ls"])]


untestable("V542-1", "A weekly 1-3-2 call ratio spread held from Monday 9:45 to Friday 3:00 pm; multi-day.")
untestable("V543-1", "Sensex put premium support zones named on one day (83600 put at 390-405 and so on); the levels are one day's.")
untestable("V543-2", "A Sensex call bought at one day's fair value gap (370-395) after that day's moves; the levels are one day's.")
untestable("V543-3", "Sensex premium levels named in advance on one day (82700 call above 415 and so on); the levels are one day's.")
untestable("V544", "Entered Friday about 3:30 pm and held to Tuesday about 3 pm; multi-day legs are not in the engine.")
untestable("V546", "The checklist needs the advance/decline ratio, the sector heat map and sentiment as well as PCR ('most items agree'); breadth and sector data are not in the data.")
untestable("V547", "An hourly synthetic future held until a close below the Supertrend or the monthly expiry; multi-day, monthly chain not in the data.")
untestable("V549-1", "Bank Nifty monthly futures plus two monthly puts held for weeks; futures, monthly chain and multi-day.")


@strat("V550", "Strong one-sided open, then a small low-volume pause candle: trade its break, 1:2", "buy",
       P=dict(maxn=1, n0=2, strong=30.0, small=0.5, rr_t=2.0, until="10:00", width=2),
       GRID=dict(n0=[3], strong=[20.0, 50.0], small=[0.35, 0.75], rr_t=[1.5, 3.0], until=["09:45", "10:30"]),
       notes="NIFTY has no volume: the stand-in is the combined 5-minute volume of this week's calls and puts at the 9:15 ATM strike +-2 "
             "strikes. 5 minutes: the first 2 candles the same colour with bodies adding up to at least 30 points (a strong one-sided "
             "open). Then, until 10:00, the first opposite-colour candle with a body at most half their average body and less volume "
             "than every candle before it today = the pause. Buy the call when NIFTY trades above its high within 2 candles (bullish "
             "open; the put below its low on a bearish one); stop beyond the pause candle; target 1:2.")
def _(D, Q):
    B = D.bars(5); n0 = Q["n0"]; v = _ovol(D, 5, Q["width"])
    if v is None or B.n <= n0 or not all(np.isfinite(B.c[k]) for k in range(n0)): return []
    if all(green(B, k) for k in range(n0)): s = 1
    elif all(red(B, k) for k in range(n0)): s = -1
    else: return []
    bods = [body(B, k) for k in range(n0)]
    if sum(bods) < Q["strong"]: return []
    avgb = sum(bods) / n0
    for j in range(n0, B.n):
        e = int(B.e[j])
        if e > T(Q["until"]) - 1 or not np.isfinite(B.c[j]): break
        opp = red(B, j) if s > 0 else green(B, j)
        if opp and body(B, j) <= Q["small"] * avgb and v[j] < np.min(v[:j]):
            trig, st = (B.h[j], B.l[j]) if s > 0 else (B.l[j], B.h[j])
            m = touch_after(D, trig, s, e, e + 10)
            return [I(D, s, m, st, rr=Q["rr_t"], ref=trig)] if m is not None else []
    return []


def _step_trail(D, Q, pos, m):
    """V551: for each option by itself, after every 10 points gained its stop goes up 5 (the first one appears at +10, 5 above the price paid)"""
    acts = []
    for i, g in enumerate(pos.legs):
        p = pos.price(i, m)
        if not g["open"] or not p == p: continue
        k = f"n{i}"; n = pos.x.get(k, 0)
        if n and p <= g["in"] + Q["up"] * n: acts.append(("close", i, "trailing stop"))
        pos.x[k] = max(n, int((p - g["in"]) // Q["step"]))
    return acts or None


@strat("V551", "Expiry hero-zero: buy the one-strike OTM call and put when both cost about the same, 1:30 and 2:30 windows", "hedged",
       P=dict(maxn=2, days="exp_only", tx="15:25", note_t="11:15", w1="13:30", lo1=10.0, hi1=14.0, w2="14:30", lo2=8.0, hi2=12.0,
              eq=2.0, span=30, repick=False, step=10.0, up=5.0), manage=_step_trail,
       GRID=dict(w1=["13:00", "14:00"], eq=[1.0, 4.0], span=[15, 60], lo1=[7.0], hi1=[18.0], repick=[True]),
       notes="Expiry day. At 11:15 note the ATM strike; the call one strike above it and the put one strike below are watched. In "
             "the 1:30 window (30 minutes) the first minute both close between Rs 10 and 14 and within Rs 2 of each other = buy one "
             "lot of each; the 2:30 window repeats it at Rs 8-12 (a second pair, held alongside). No first stop and no target; for "
             "each option by itself, after every 10 points gained the stop goes up 5 (first at +10, 5 above the price paid). Out at "
             "3:25 pm.")
def _(D, Q):
    K0 = D.atm(T(Q["note_t"]) - 1); out = []
    for w, lo, hi in ((Q["w1"], Q["lo1"], Q["hi1"]), (Q["w2"], Q["lo2"], Q["hi2"])):
        a = T(w) - 1
        for m in range(a, min(a + Q["span"], 368)):
            K = D.atm(m) if Q["repick"] else K0; c, p = D.opt(1, K + 50, 0), D.opt(-1, K - 50, 0)
            if c is None or p is None: continue
            x, y = float(c["cf"][m]), float(p["cf"][m])
            if np.isfinite(x) and np.isfinite(y) and lo <= x <= hi and lo <= y <= hi and abs(x - y) <= Q["eq"]:
                out.append(legs_intent(m, [(1, K + 50, 1), (-1, K - 50, 1)], overlap=True)); break
    return out


@strat("V552", "Expiry day after 1:30 pm: a 5-minute close outside the day's range, buy the Rs 4 option, sell at 10x", "buy",
       P=dict(strike="sig", maxn=1, days="exp_only", tx="15:25", start="13:30", prem=4.0, mult=10.0),
       GRID=dict(start=["13:00", "14:00"], prem=[2.0, 8.0], mult=[3.0, 5.0, 20.0]),
       fixed=("strike", "expiry"),
       notes="The two upper and two lower pivots that mark the range are not defined: the day's high and low from 9:15 to 1:30 pm stand "
             "in. Expiry day after 1:30 pm: the first 5-minute close above that high = buy this week's out-of-the-money call priced "
             "nearest Rs 4 (the put on a close below the low). No stop (the premium is the risk); sell at 10x the price paid, else out at "
             "3:25 pm.")
def _(D, Q):
    a = T(Q["start"]); h, l = D.H[:a], D.L[:a]
    if not np.isfinite(h).any(): return []
    hi, lo = float(np.nanmax(h)), float(np.nanmin(l)); B = D.bars(5)
    for j in range(B.n):
        e = int(B.e[j])
        if e < a or not np.isfinite(B.c[j]): continue
        if e > 365: break
        s = 1 if B.c[j] > hi else (-1 if B.c[j] < lo else 0)
        if s:
            K = D.by_premium(s, e, Q["prem"], 0)
            if K is None or s * (K - D.atm(e)) <= 0: return []
            return [opt_intent(s, e, K, 0, ptgt_x=Q["mult"] - 1)]
    return []


@strat("V553-1", "Call: Supertrend up, RSI over 75, above R1 and the upper Bollinger (20, 3.5), Williams %R over -10 (DD Nifty)", "buy",
       P=dict(strike="p250", maxn=10, tx="15:25", pstop=0.15, st_n=10, st_k=3.0, rsi_hi=75, bbk=3.5, wr=-10),
       GRID=dict(st_n=[20], st_k=[2.0, 4.0], rsi_hi=[70, 80], bbk=[2.0, 3.0], wr=[-20, -5]),
       notes="3-minute NIFTY: a candle closing above the Supertrend (settings not stated: 10, 3; the put video's 20, 4 is a version), "
             "RSI (14) over 75, a close above yesterday's pivot R1 and above the upper Bollinger band (20, 3.5) and Williams %R (14) over "
             "-10 = buy the call priced nearest Rs 250; 15% stop on the premium; out when a candle closes below the Supertrend, else "
             "3:25 pm. Trailing stop: once the premium is up 15% the stop follows 13% under its highest price (cost when a Rs 100 buy reaches "
             "115, about 113 at 130), standing in for the taught steps (115 -> 100, 130 -> 115). Up to 10 trades a day. Calls only (V553-2 "
             "is the put side).")
def _(D, Q):
    B = D.bars(3); line, dr = D.ind("st", 3, Q["st_n"], Q["st_k"]); rs = D.ind("rsi", 3, 14); bl, bm, bu = D.ind("bb", 3, 20, Q["bbk"])
    wr = D.ind("willr", 3, 14); pv = pivots(D)
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (B.c > line) & (rs > Q["rsi_hi"]) & (B.c > pv["R1"]) & (B.c > bu) & (wr > Q["wr"])
        exs = sig_from(D, 3, dr < 0)
    return [{"s": 1, "m": m, "sig": exs, "trail_x": (0.15, 0.13)} for s, j, m in scan(D, 3, up, np.zeros(B.n, bool), "09:17", "15:12")]


@strat("V553-2", "Put: below Supertrend (20, 4), below the lower Bollinger (20, 3), RSI under 25, below S1, ADX under 30 (DD Nifty)", "buy",
       P=dict(strike="p250", maxn=10, tx="15:25", pstop=0.20, st_n=20, st_k=4.0, rsi_lo=25, bbk=3.0, adx_max=30),
       GRID=dict(st_n=[10], st_k=[3.0], rsi_lo=[20, 30], bbk=[2.0, 3.5], adx_max=[25, 40]),
       notes="3-minute NIFTY after the first candle: a close below the Supertrend (20, 4) and below the lower Bollinger band (20, 3), "
             "RSI (14) under 25, a close below yesterday's pivot S1 and ADX (14) under 30 = buy the put priced nearest Rs 250; 20% stop "
             "on the premium; out when a candle closes back above the Supertrend, else 3:25 pm. Puts only (V553-1 is the call side).")
def _(D, Q):
    B = D.bars(3); line, dr = D.ind("st", 3, Q["st_n"], Q["st_k"]); rs = D.ind("rsi", 3, 14); bl, bm, bu = D.ind("bb", 3, 20, Q["bbk"])
    ax, pdi, mdi = D.ind("adx", 3, 14); pv = pivots(D)
    with np.errstate(invalid="ignore"):
        dn = (dr < 0) & (B.c < line) & (B.c < bl) & (rs < Q["rsi_lo"]) & (B.c < pv["S1"]) & (ax < Q["adx_max"])
        exs = sig_from(D, 3, B.c > line)
    return [{"s": -1, "m": m, "sig": exs} for s, j, m in scan(D, 3, np.zeros(B.n, bool), dn, "09:20", "15:12")]


untestable("V554", "A monthly call ratio spread entered on the last Friday and held to the 21st of the next month; multi-week, monthly chain not in the data.")


@strat("V557", "First-10-minute bias, then a pullback candle with less volume than the first three: trade its break", "buy",
       P=dict(maxn=3, rr_t=2.0, width=2),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], width=[0, 4]),
       notes="NIFTY has no volume: the stand-in is the combined 5-minute volume of this week's calls and puts at the 9:15 ATM strike +-2 "
             "strikes. The first two 5-minute candles together (9:15 open to the 9:25 close) set the bias: up = calls only. The lowest "
             "volume of the first three candles is the mark (set at 9:30). From 9:30, on an up day a red candle with less volume than the "
             "mark: buy the call when NIFTY trades above its high in the next candle; out when a 5-minute candle closes below its low (the "
             "stop counts only on a close). No target is given: 1:2 is assumed. Re-entry allowed. Down days mirror it with green candles.")
def _(D, Q):
    B = D.bars(5); v = _ovol(D, 5, Q["width"])
    if v is None or B.n < 4 or not all(np.isfinite(B.c[k]) for k in range(3)): return []
    s = 1 if B.c[1] > B.o[0] else (-1 if B.c[1] < B.o[0] else 0)
    if not s: return []
    mark = float(np.min(v[:3])); out = []
    for j in range(3, B.n):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(B.c[j]): continue
        if (red(B, j) if s > 0 else green(B, j)) and v[j] < mark:
            trig, lv = (float(B.h[j]), float(B.l[j])) if s > 0 else (float(B.l[j]), float(B.h[j]))
            m = touch_after(D, trig, s, e, e + 5)
            if m is None: continue
            with np.errstate(invalid="ignore"):
                ex = sig_from(D, 5, (B.c < lv) if s > 0 else (B.c > lv))
            out.append(I(D, s, m, None, tgt=trig + s * Q["rr_t"] * abs(trig - lv), ref=trig, sig=ex))
    return out


@strat("V559", "1-minute Donchian band touch, then a close back through the 21 EMA within 5 candles: sell the ATM option", "sell",
       P=dict(maxn=2, tx="15:29", expiry="next_exp", dn=20, en=21, within=5, ls=0.5),
       GRID=dict(dn=[10, 50], en=[9, 50], within=[2, 10], ls=[0.3, 1.0]),
       notes="1-minute NIFTY after 9:20: a candle whose high reaches the upper Donchian band (the highest high of the 20 candles before; "
             "length not stated) is the trigger; if one of the next 5 candles closes below the 21 EMA, sell the ATM call at that close "
             "(next week's on an expiry day, as the trader suggests); stop at 1.5x the sold price; held to the 3:28 pm close. Puts mirror "
             "it at the lower band. A call sale and a put sale may be open at the same time; each side sells once a day, on its first setup "
             "(the video does not say whether to sell again after a stop).")
def _(D, Q):
    B = D.bars(1); dh, dl = D.ind("donch", 1, Q["dn"]); em = D.ind("ema", 1, Q["en"]); out = []; last = {1: -99, -1: -99}
    for j in range(5, 366):
        if not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if 0 < j - last[s] <= Q["within"] and np.isfinite(em[j]) and s * (B.c[j] - em[j]) > 0:
                out.append(legs_intent(j, [(-s, D.atm(j), -1)], leg_stop=Q["ls"], dir=s, overlap=True, oco=f"side{s}")); last[s] = -99
        if np.isfinite(dh[j]) and B.h[j] >= dh[j]: last[-1] = j        # upper band: a later close under the EMA sells the call
        if np.isfinite(dl[j]) and B.l[j] <= dl[j]: last[1] = j         # lower band: a later close over the EMA sells the put
    return out


@strat("V560", "5-minute Donchian 20 band touch, then a close beyond the previous candle: sell ATM, hedge 500 points out", "hedged",
       P=dict(maxn=1, tx="15:20", dn=20, ls=1.0, hd=500),
       GRID=dict(dn=[10, 30], ls=[0.5, 0.7], hd=[300]),
       notes="5-minute NIFTY from the third candle (9:25): a candle whose low reaches the lower Donchian band (the lowest low of the "
             "20 candles before) sets up a bullish trade; the first later candle closing above the previous candle's high = sell the "
             "ATM put and buy the put 500 points further out as the hedge (the farthest strike that traded in the last 3 minutes "
             "when 500 is missing). Stop on the sold put at 100% (double); one trade a day; out at 3:20 pm. Bearish mirrors it at "
             "the upper band with calls. The hedge is sold together with the stopped main leg.")
def _(D, Q):
    B = D.bars(5); dh, dl = D.ind("donch", 5, Q["dn"]); arm = {1: False, -1: False}
    for j in range(2, B.n):
        e = int(B.e[j])
        if e > 360 or not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if arm[s] and np.isfinite(B.c[j - 1]) and s * (B.c[j] - (B.h[j - 1] if s > 0 else B.l[j - 1])) > 0:
                K = D.atm(e); cp = -s; H = _hedge(D, cp, K, Q["hd"], e)
                if H is not None: return [legs_intent(e, [(cp, K, -1), (cp, H, 1)], leg_stop=Q["ls"], dir=s, all_out=True)]
        if np.isfinite(dl[j]) and B.l[j] <= dl[j]: arm[1] = True
        if np.isfinite(dh[j]) and B.h[j] >= dh[j]: arm[-1] = True
    return []


@strat("V561", "3-minute 11/21 smoothed MA cross with the 15-minute 21 MA, 32-point stop (Pawan Sharma)", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:30", f=11, sl=21, tf=3, htf=15, hn=21, stp=32.0, r1=1.5),
       GRID=dict(tf=[5], htf=[30, 60], hn=[50], stp=[20.0, 45.0]),
       notes="3-minute NIFTY: the smoothed MA 11 (Wilder's RMA) crossing the smoothed MA 21, taken only when the close is on the "
             "same side of the 21 SMA of the last complete 15-minute candle (the higher timeframe is not named). Enter at the cross "
             "candle's close (the trader allows 2-3 candles); stop 32 index points (30-35 said). Half leaves at 1:1.5 (our number); "
             "then the stop of the rest goes to cost and it runs to the opposite cross, else 3:15 pm. Nothing before 9:30; no new "
             "trades after 2:30.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); xs, a, b = _crosses(D, tf, ("rma", Q["f"]), ("rma", Q["sl"]))
    H = D.bars(Q["htf"]); hv = D.ind("sma", Q["htf"], Q["hn"]); pv_ = D.ind_prev("sma", Q["htf"], Q["hn"]); okp = np.isfinite(pv_)
    yv = float(pv_[okp][-1]) if okp.any() else NAN
    with np.errstate(invalid="ignore"):
        exu, exd = sig_from(D, tf, a < b), sig_from(D, tf, a > b)
    out = []
    for s, j, e in xs:
        k = H.at(e); ref = float(hv[k]) if k >= 0 and np.isfinite(hv[k]) else yv
        if not np.isfinite(ref) or s * (B.c[j] - ref) <= 0: continue
        out.append(I(D, s, e, float(D.Cf[e]) - s * Q["stp"], rr=Q["r1"], itgt2=None, ibe=Q["r1"], sig=exu if s > 0 else exd))
    return out


untestable("V562-1", "The sideways cluster and its breakout level are read by eye on the premium chart; no rule sets them.")
untestable("V564", "Ichimoku cloud signals with a 48/104 MACD on the daily chart, held until the opposite signal; multi-day.")
untestable("V569", "A NIFTY ETF covered call with a year-long put; multi-month, the ETF and long-dated options are not in the data.")
untestable("V570", "A long ATM straddle about two weeks from expiry, held up to four days; multi-day.")
untestable("V574", "Futures plus a long-dated put and monthly covered calls; multi-month, futures and the monthly chain are not in the data.")
untestable("V576", "A 1-3-2 call ratio in the next-to-next weekly expiry held up to 5 days; multi-day.")
untestable("V578", "Daily NIFTY futures mean reversion with the position carried across days and no stop; multi-day.")


@strat("V580-1", "Gap down over 1%: once the fall steadies, buy (ETF rule; the ATM call here), 1% target, 0.5% stop", "buy",
       P=dict(maxn=1, g=1.0, calm=5, until="09:45", tp=1.0, sl=0.5),
       GRID=dict(g=[0.6, 1.5], calm=[3, 10], until=["10:15"], tp=[0.5, 0.75], sl=[0.3, 0.75]),
       notes="Bought as the ATM call (the video buys a NIFTY ETF). Only when NIFTY opens more than 1% under yesterday's close. From 9:20 "
             "to 9:45: the first minute when the last 5 minutes made no new low of the day (the price is steadying; the climax volume is "
             "not in the data) = buy; target 1% above NIFTY's price then, stop 0.5% below it; else out at 3:15 pm.")
def _(D, Q):
    if not (np.isfinite(D.gap) and D.gap <= -Q["g"]): return []
    k = int(Q["calm"])
    for m in range(max(T("09:20"), k + 1), T(Q["until"])):
        if not np.isfinite(D.C[m]): continue
        before, recent = np.nanmin(D.L[: m - k + 1]), np.nanmin(D.L[m - k + 1: m + 1])
        if recent > before:
            c = float(D.Cf[m]); return [I(D, 1, m, c * (1 - Q["sl"] / 100), tgt=c * (1 + Q["tp"] / 100))]
    return []


@strat("V580-2", "NIFTY crosses its day average (VWAP stand-in): buy that way, 1% target, stop 0.2% past the average", "buy",
       P=dict(maxn=2, t0="09:30", tf=5, tp=1.0, sl=0.2),
       GRID=dict(tf=[3, 15], tp=[0.3, 0.5], sl=[0.1, 0.4]),
       notes="Bought as the ATM option (the video trades a NIFTY ETF; the 'strong volume' check is not in the data). 5 minutes (not "
             "stated) from 9:30: a close above the day's average price (VWAP stand-in: NIFTY has no volume) after a close below it = buy "
             "the call; stop 0.2% under the average at that time; target 1% above the entry; else out at 3:15 pm. A close below it after "
             "a close above = the put.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); vb = vwap_bars(D, tf); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(B.c[j - 1]) and np.isfinite(vb[j]) and np.isfinite(vb[j - 1])): continue
        for s in (1, -1):
            if s * (B.c[j] - vb[j]) > 0 and s * (B.c[j - 1] - vb[j - 1]) <= 0:
                c = float(B.c[j]); out.append(I(D, s, e, float(vb[j]) * (1 - s * Q["sl"] / 100), tgt=c * (1 + s * Q["tp"] / 100)))
    return out


@strat("V580-3", "RSI under 30, then back over it: buy (ETF rule; the ATM call here), out at RSI 70, 1% target, 0.5% stop", "buy",
       P=dict(maxn=2, tf=5, lo=30, hi=70, tp=1.0, sl=0.5),
       GRID=dict(tf=[3, 15], lo=[25, 35], hi=[60, 65], tp=[0.5], sl=[0.3]),
       notes="Bought as the ATM call (the video buys a NIFTY ETF, so long only). 5-minute RSI (14) (timeframe not stated): after it has "
             "been under 30, the first close back above 30 = buy (the bounce); out when RSI goes above 70, at 1% above the entry, 0.5% "
             "below it, or at 3:15 pm.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); r = D.ind("rsi", tf, 14); rp = D.ind_prev("rsi", tf, 14); ok = np.isfinite(rp)
    prev = float(rp[ok][-1]) if ok.any() else NAN
    with np.errstate(invalid="ignore"):
        ex = sig_from(D, tf, r > Q["hi"])
    out = []
    for j in range(B.n):
        if not np.isfinite(r[j]): continue
        e = int(B.e[j])
        if e <= 355 and r[j] > Q["lo"] and np.isfinite(prev) and prev <= Q["lo"]:
            c = float(B.c[j]); out.append(I(D, 1, e, c * (1 - Q["sl"] / 100), tgt=c * (1 + Q["tp"] / 100), sig=ex))
        prev = float(r[j])
    return out


@strat("V581", "Expiry day 9:35: ATM straddle at 100+ = iron fly, at 80 or less = reverse iron fly, 0.2-delta wings, Rs 1,500 stop and target", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:00", at="09:35", hi=100.0, lo=80.0, wd=0.2, cs=23.0, ct=23.0),
       GRID=dict(at=["09:45", "10:15"], hi=[90.0, 120.0], lo=[60.0, 90.0], wd=[0.1, 0.3], cs=[15.0, 35.0], ct=[15.0, 35.0]),
       notes="Expiry day at 9:35: the ATM call plus put. 100 or more = sell both and buy the 0.2-delta call and put (deltas from each "
             "option's own price, Black-Scholes); 80 or less = buy both ATM and sell the 0.2-delta ones (reverse iron fly); in between = "
             "no trade. Stop and target Rs 1,500 on the position (1% of the Rs 1.5 lakh margin in the example) = 23 points a unit on one "
             "lot of 65; else out at 3:00 pm.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
    if c is None or p is None or not (np.isfinite(c["cf"][m]) and np.isfinite(p["cf"][m])): return []
    tot = float(c["cf"][m] + p["cf"][m])
    if tot >= Q["hi"]: sd = -1
    elif tot <= Q["lo"]: sd = 1
    else: return []
    kc, kp = by_delta(D, 1, m, Q["wd"], 0), by_delta(D, -1, m, Q["wd"], 0)
    if kc is None or kp is None or kc <= K or kp >= K: return []
    return [legs_intent(m, [(1, K, sd), (-1, K, sd), (1, kc, -sd), (-1, kp, -sd)], cstop_pts=Q["cs"], ctgt_pts=Q["ct"])]


untestable("V582-1", "Weekly wings plus a short straddle held from Friday to the Thursday expiry; multi-day.")
untestable("V582-2", "Weekly wings plus a short strangle held from Friday to the Thursday expiry; multi-day.")


@strat("V584", "5 EMA open-line: a red candle opening above the 5 EMA marks a line; a 1-minute candle closing back over it, its high broken", "buy",
       P=dict(maxn=2, rr_t=4.0, until="12:00", life=6, wait=3),
       GRID=dict(rr_t=[2.0, 3.0, 7.0], life=[3, 12], wait=[1, 5], until=["11:00", "13:30"]),
       notes="5-minute NIFTY with a 5 EMA: a green candle closing above it followed by a red candle opening above it = a line at the red "
             "candle's open. For the next 6 five-minute candles, a 1-minute candle that opens below the line and closes above it = buy "
             "the call when NIFTY trades above that candle's high within 3 minutes; stop below its low; target 1:4. Morning only: "
             "no new trades after 12:00; an open trade runs to its target, its stop or 3:15 pm (no time exit is given). Never two trades on "
             "the same side in a row, so at most one call and one put a day. Puts mirror it (a red candle closing below the EMA, then a green candle opening below it).")
def _(D, Q):
    B = D.bars(5); em = D.ind("ema", 5, 5); out = []; used = set(); end = T(Q["until"])
    for j in range(1, B.n):
        e = int(B.e[j])
        if e >= end: break
        if not all(np.isfinite(x) for x in (B.c[j], B.c[j - 1], em[j], em[j - 1])): continue
        if green(B, j - 1) and B.c[j - 1] > em[j - 1] and red(B, j) and B.o[j] > em[j]: s = 1
        elif red(B, j - 1) and B.c[j - 1] < em[j - 1] and green(B, j) and B.o[j] < em[j]: s = -1
        else: continue
        line = float(B.o[j])
        for m in range(e + 1, min(e + 1 + 5 * Q["life"], end)):
            if not (np.isfinite(D.O[m]) and np.isfinite(D.C[m])): continue
            if (s > 0 and D.O[m] < line < D.C[m]) or (s < 0 and D.O[m] > line > D.C[m]):
                trig, st = (float(D.H[m]), float(D.L[m])) if s > 0 else (float(D.L[m]), float(D.H[m]))
                q = touch_after(D, trig, s, m, m + Q["wait"])
                if q is not None and q < end:
                    if q not in used: out.append(I(D, s, q, st, rr=Q["rr_t"], ref=trig, oco=f"side{s}")); used.add(q)
                    break
    return sorted(out, key=lambda x: x["m"])


@strat("V585", "9/21 EMA cross stop-and-reverse, selling the opposite ATM option (the only positive version in the video)", "sell",
       P=dict(maxn=10, t0="09:30", tx="15:00", f=9, sl=21, tf=15),
       GRID=dict(tf=[5, 30], f=[5, 13], sl=[15, 34]),
       notes="NIFTY 15 minutes (5, 15 and 30 were compared): EMA 9 crossing above EMA 21 on a closed candle = sell the ATM put; crossing "
             "below = sell the ATM call; each opposite cross buys it back and sells the other side. No entries before 9:30; everything "
             "is closed at 3:00 pm. No price stop. (The video's ATM and deep-ITM buying versions lost after costs.)")
def _(D, Q):
    tf = Q["tf"]; xs, a, b = _crosses(D, tf, ("ema", Q["f"]), ("ema", Q["sl"]), "09:15", "14:55")
    with np.errstate(invalid="ignore"):
        exu, exd = sig_from(D, tf, a < b), sig_from(D, tf, a > b)
    return [legs_intent(e, [(-s, D.atm(e), -1)], sig=exu if s > 0 else exd, overlap=True, dir=s) for s, j, e in xs]


untestable("V587-1", "Sensex put premium levels named on one day (84300 put over 495 and so on); the levels are one day's.")
untestable("V587-2", "Sensex put premium support zones named on one day (83900 put at 380-400 and so on); the levels are one day's.")
untestable("V589", "Reliance monthly credit spreads on daily Camarilla signals; stock options and multi-week.")
