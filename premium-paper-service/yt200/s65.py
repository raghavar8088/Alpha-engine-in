"""R1-126 R1-127 R1-130 R1-133 R1-137 R1-141-1: the 9/15 EMA with VWAP on NIFTY and on the option's own chart, Bollinger %B extremes, a squeeze bought with a call
and a put, NIFTY and the call breaking out together, the sweep of the first 5-minute candle. Rules that mirror are written once, for the call, and run on negated prices for the put."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, vwap_arr, opt_bars, opt_hist_bars, opt_intent, opt_vwap, legs_intent, NAN


def _swings(L, k):
    """bool array: candle i is a swing low (below the k candles before it, not above the k after it); known k candles later"""
    out = np.zeros(len(L), bool)
    for i in range(k, len(L) - k):
        out[i] = L[i] < L[i - k: i].min() and L[i] <= L[i + 1: i + k + 1].min()
    return out


# -------------------------------------------------------------------------------------------------------------------------------- 126: 9/15 EMA cross and VWAP on NIFTY
def _r126(D, Q):
    """NIFTY tf candles, yesterday's running on into today. A strong candle crosses the EMAs on the right side of VWAP: alert. A
    pullback candle (the other colour, or a rejection at VWAP) is marked; its break in the trade's direction is the entry."""
    tf, k = Q["tf"], int(Q["sw"]); B = D.bars(tf); A = E._bars_all(tf); y = D.ix - 1; ok = np.isfinite(B.c); okp = np.isfinite(A["c"][y])
    cat = lambda p, t: np.concatenate([p[okp], t[ok]])
    o, h, l, c = (cat(A[x][y], getattr(B, x)) for x in "ohlc")
    f, w, at = (cat(D.ind_prev(nm, tf, n), D.ind(nm, tf, n)) for nm, n in (("ema", Q["fast"]), ("ema", Q["slow"]), ("atr", 14)))
    n0 = int(okp.sum()); js = np.flatnonzero(ok); vw = vwap_arr(D); last = T(Q["last"]); out = []
    ends = np.concatenate([np.full(n0, -1), B.e[js]]).astype(int)
    above = [c[n0 + i] > vw[ends[n0 + i]] for i in range(len(js))]; cnt = np.cumsum([0] + [a != b for a, b in zip(above[1:], above[:-1])])
    for s in (1, -1):
        O, C, F, S, W = s * o, s * c, s * f, s * w, s * vw
        H, L, XH, XL = (h, l, D.H, D.L) if s > 0 else (-l, -h, -D.L, -D.H)
        strong = lambda i, g: g * (C[i] - O[i]) > 0 and g * (C[i] - O[i]) >= Q["body"] * (H[i] - L[i])
        d = F - S; piv = _swings(L, k); al = None

        def limits(m):
            v = E.last_val(D.vix, m); v = 14.0 if not np.isfinite(v) else v; z = [Q["v_lo"], Q["v_hi"]]
            return float(np.interp(v, z, [Q["pts_lo"], Q["pts_hi"]])), float(np.interp(v, z, [Q["pts_lo"], Q["much"] * Q["pts_hi"]]))

        def mark(i):
            """the pullback candle i -> (entry level, stop) or None when its stop would be too big"""
            size, cap = limits(ends[i]); p = H[i]; st = L[i] - Q["buf"]
            if p - st > cap: return None
            if p - st < size / Q["much"]:                                   # much too small: the previous swing, within the cap
                g = [L[x] for x in range(i - k + 1) if piv[x] and L[x] < L[i]]
                if g: st = max(g[-1] - Q["buf"], p - cap)
            return p, st

        def leave(m, p, st):
            """exit signals: a strong close through the slow EMA; after 1:1, a trade beyond the last new swing low"""
            ex = np.zeros(375, bool); lv = -np.inf; up = False; new = []
            for i in range(n0, len(C)):
                if ends[i] <= m: continue
                if strong(i, -1) and C[i] < S[i]: ex[ends[i]] = True
                x = i - k
                if x >= n0 and piv[x] and ends[x] > m: new.append((ends[i], L[x] - Q["buf"]))
            for q in range(m + 1, 375):
                while new and new[0][0] < q: lv = max(lv, new.pop(0)[1])
                if up and XL[q] < lv: ex[q] = True; break
                if XH[q] >= 2 * p - st: up = True
            return ex

        i = n0 - 1                                                          # yesterday's last crossover, if still in force
        while i > 0 and d[i] > 0:
            if d[i - 1] <= 0: al = {"n": 99, "got": False, "p": None} if strong(i, 1) else None; break
            i -= 1
        for i in range(n0, len(C) + 1):                                     # the last pass: a candle that has not closed yet
            j = js[i - n0] if i < len(C) else (js[-1] + 1 if len(js) else B.n)
            if j >= B.n: break
            a, e = int(B.a[j]), int(B.e[j])
            if al and al["p"] is not None:
                p, st = al["p"]
                for q in range(a, min(e, last - 1) + 1):
                    if XH[q] > p:
                        if 0 < p - W[q] <= Q["far"]:
                            out.append(I(D, s, q, s * st, ref=s * p, ibe=1.0, sig=leave(q, p, st))); al = None
                        else: al["p"] = None                                # broken on the wrong side of VWAP, or too far from it
                        break
            if i == len(C) or e >= last or cnt[i - n0] > Q["max_x"]: break
            if not d[i] > 0: al = None; continue
            if d[i - 1] <= 0:                                               # the crossover: only an alert
                al = {"n": 0, "got": False, "p": None} if strong(i, 1) and C[i] > W[e] else None; continue
            if al is None: continue
            al["n"] += 1
            if L[i] <= W[e] < C[i]:                                         # touched VWAP and closed back: the better pullback candle
                z = mark(i)
                if z: al["p"], al["got"] = z, True
            elif not al["got"] and C[i] < O[i]:
                if al["n"] <= Q["n_pb"]:
                    z = mark(i)
                    if z: al["p"], al["got"] = z, True
                else:
                    al["got"] = True
                    if H[i] - L[i] <= Q["small"] * at[i]: al["p"] = mark(i)
    return sorted(out, key=lambda x: x["m"])


@strat("R1-126", "9/15 EMA cross with VWAP, pullback candle break", "buy",
       P=dict(maxn=2, tx="15:15", tf=5, fast=9, slow=15, body=0.6, n_pb=3, small=1.0, far=55.0, max_x=3, v_lo=13.0, v_hi=15.0, pts_lo=20.0,
              pts_hi=25.0, much=2.0, sw=2, buf=1.0, last="12:00"),
       notes="5-minute NIFTY with the 9 and 15 EMA and VWAP, entries until noon. A strong green candle that takes the 9 EMA above the 15 and closes above VWAP is only "
             "an alert: the first red candle among the next three is the pullback (later only a small one; a candle that touches VWAP and closes back above it serves as "
             "well), and the ATM call is bought when NIFTY trades above its high, if that is not far above VWAP. The stop is just under that candle and is sized with "
             "India VIX: at most 20 points below a VIX of 13, about 25 or more above 15. When the trade is up by its risk the stop goes to the entry price, then under "
             "each new swing low; a strong red candle that closes below the 15 EMA ends it too, and there is no target. Puts are the mirror; one trade per crossover, at "
             "most two a day, and none once NIFTY has crossed VWAP more than three times.",
       filled="Numbers the video leaves open: a strong candle has a body of at least 60% of its height, a small one is no taller than the average candle (ATR 14), 'not "
              "far from VWAP' is within 55 NIFTY points, a swing low is lower than the two candles on each side. A stop of less than half the VIX size is moved to the "
              "last swing low; the most is 20 points at a VIX of 13 or less and 50 at 15 or more (in proportion in between), and a candle that needs more means no "
              "trade. VWAP is the average price of the day, as NIFTY has no volume. Yesterday's last crossover still counts in the morning, as in the trader's example "
              "of 18 November. The strike is not said: ATM of this week, out at 3:15 pm at the latest. Left out: the supply and demand zones (marked by eye), candles "
              "that keep sticking to the 9 EMA (no number is given) and adding to a running trade.")
def _(D, Q): return _r126(D, Q)


# ---------------------------------------------------------------------------------------------------------------- 127: the same EMAs and VWAP on the option's own chart
def _r127(D, Q):
    tf = Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []; near = Q["near"]
    for s in (1, -1):
        byK = {}
        for j in range(B.n):
            e = int(B.e[j])
            if t0 <= e <= t1 and np.isfinite(D.C[e]): byK.setdefault(D.atm(e) - s * 50 * int(Q["itm"]), set()).add(j)
        for K, js in byK.items():                                           # the strike is chosen at the signal candle's close
            key = ("r127", s, K, tf)                                        # kept with the day: reading is slow
            if key not in D._oc:
                z = opt_hist_bars(D, s, K, 0, tf, ndays=1); D._oc[key] = None if z is None else z + (opt_vwap(D.opt(s, K, 0))[B.e],)
            if D._oc[key] is None: continue
            c, h, l, o, n, vw = D._oc[key]; off = len(c) - n; f, w = E.ema(c, Q["fast"]), E.ema(c, Q["slow"])
            idx = [i for i in np.flatnonzero(np.isfinite(c)).tolist()]; st = None; side = None; nx = 0; ups = []; sigs = []; exm = None; pi = None
            for i in idx:
                j = i - off; d = f[i] - w[i]
                if j < 0: pi = i; continue
                dp = NAN if pi is None else f[pi] - w[pi]; pi = i; up = bool(c[i] > vw[j]); before = nx
                if side is not None and up != side: nx += 1
                side = up
                if not d > 0: st = None                                     # never before the crossover
                elif dp <= 0: st = "wait" if j == 0 else "fresh"            # on the first candle the gap did the work
                elif st is None and dp > 0: st = "wait"                     # a crossover from yesterday
                was = any(ups[-2:]); ups.append(up); entry = None
                if st == "fresh" and up:
                    if c[i] - vw[j] <= near and Q["mode"] != "retest":
                        entry = min(vw[j], np.nanmin(l[max(off, i - Q["low_c"] + 1): i + 1]))
                    else: st = "wait"
                elif st == "wait" and Q["mode"] != "cross":
                    if c[i] > o[i] and (l[i] <= f[i] or l[i] <= vw[j]) and up and c[i] > max(f[i], w[i]) and was:
                        entry = np.nanmin(l[max(off, i - Q["low_r"] + 1): i + 1])
                if entry is None: continue
                if before > Q["max_x"]: break
                stop = float(entry) - Q["buf"]
                if j in js and c[i] > stop > 0: sigs.append((j, float(c[i]), stop)); st = "done"
                elif st == "fresh": st = "wait"
            if not sigs: continue
            t = c[off:]
            with np.errstate(invalid="ignore"): dead = (t < vw) & (t < f[off:]) & (t < w[off:])
            ex = np.zeros(375, bool); ex[B.e[dead]] = True
            for j, px, stop in sigs:
                m = int(B.e[j]); sg = _under_swings(D.opt(s, K, 0), l[off:], B, m, Q["buf"]) | ex if Q["trail_sw"] else ex
                out.append(opt_intent(s, m, K, 0, stop=stop, tgt=px + Q["rr_t"] * (px - stop), sig=sg))
    return sorted(out, key=lambda x: x["m"])


def _under_swings(o, lo, B, m, buf):
    """exit when the option trades below the last swing low (2 candles each side) made after minute m"""
    ex = np.zeros(375, bool); v = np.where(np.isfinite(lo), lo, np.inf); piv = _swings(v, 2); lv = -np.inf; x = np.asarray(o["l"], float)
    new = [(int(B.e[i + 2]), float(lo[i]) - buf) for i in np.flatnonzero(piv) if B.e[i] > m and np.isfinite(lo[i + 1: i + 3]).all()]
    for q in range(m + 1, 375):
        while new and new[0][0] < q: lv = max(lv, new.pop(0)[1])
        if x[q] < lv: ex[q] = True; break
    return ex


@strat("R1-127", "9/15 EMA and VWAP on the option chart, crossover or retest", "buy",
       P=dict(strike="sig", expiry="near", maxn=2, tx="15:15", tf=5, fast=9, slow=15, near=30.0, max_x=3, low_c=1, low_r=2, buf=1.0, rr_t=2.0,
              itm=0, mode="both", trail_sw=False, t_from="09:20", t_to="14:30"),
       notes="The 5-minute chart of the option itself is read, for this week's ATM call and ATM put alike, with its 9 and 15 EMA and its own VWAP; nothing is bought "
             "while the 9 EMA is under the 15. After a crossover the first candle that closes above VWAP is bought if it is within 30 rupees of VWAP, with the stop 1 "
             "rupee under VWAP or the candle's low, whichever is lower. If it is farther away, or the crossover is from yesterday or was made by the day's first candle, "
             "the retest is awaited: a green candle that dips to the 9 EMA or VWAP and closes above VWAP and both EMAs, with the stop 1 rupee under the lower low of it "
             "and the candle before. The target is twice the risk, and the option is also sold when a candle closes under VWAP and both EMAs. One trade per crossover "
             "and two a day, none after the price has crossed VWAP more than three times.",
       filled="No strike is named (the examples are round strikes near the market): the ATM strike at the close of the signal candle is bought, on expiry days the "
              "expiring one, as in the video. 'Close to VWAP' is 30 rupees here, because the trader's own crossover entries stood 11 to 28 rupees above it and 37 is "
              "called stretched. At a retest one of the two candles before must also have closed above VWAP. The hours (9:20 to 2:30 pm, out at 3:15 pm) and the 1 rupee "
              "under the level are ours. Moving the stop up under each swing low is what the trader wants to do in future, not what was done in these trades: left out. "
              "An option's candle is made of one recorded price a minute here, so its highs and lows are a little narrower than on the trader's chart.")
def _(D, Q): return _r127(D, Q)


# ------------------------------------------------------------------------------------------------------------------------------ 130: Bollinger Bands and %B at extremes
def _pctb(D, B, tf, n, k):
    """today's Bollinger %B, the days before counted in; worked out from the last n candles only: over all
    days it would need much memory at this length"""
    A = E._bars_all(tf)["c"]; past = []; q = D.ix - 1
    while q >= 0 and sum(len(x) for x in past) < n: x = A[q]; past.insert(0, x[np.isfinite(x)]); q -= 1
    js = np.flatnonzero(np.isfinite(B.c)); out = np.full(B.n, NAN); v = np.concatenate(past)[-(n - 1):]
    if len(v) < n - 1 or not len(js): return out
    w = np.lib.stride_tricks.sliding_window_view(np.concatenate([v, B.c[js]]), n); mu, sd = w.mean(axis=1), w.std(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"): out[js] = (B.c[js] - mu + k * sd) / (2 * k * sd)
    return out


@strat("R1-130", "Bollinger %B extreme reversal scalp on 1 minute", "buy",
       P=dict(maxn=3, tx="15:15", tf=1, bb_n=20, bb_k=2.0, pb_n=200, pb_k=1.0, th=1.5, neg="same", exit="band", buf=1.0, t_from="09:20",
              t_to="14:30"),
       notes="1-minute NIFTY with Bollinger Bands (20, 2) and the Bollinger %B indicator (length 200, deviation 1). After candles have closed above the upper band and "
             "%B has reached 1.5 on one of them, the first candle that closes back inside the band while %B falls buys the put. The mirror below the lower band, with %B "
             "at -1.5 or lower, buys the call. The stop is 1 NIFTY point beyond the highest (lowest) price of these candles; the option is sold when NIFTY touches the "
             "opposite band, else at 3:15 pm. At most three trades a day between 9:20 and 2:30 pm.",
       filled="The video names no option: the ATM option of this week is bought, the put for a short and the call for a long. It names no market either and its chart "
              "looks like crypto: here NIFTY is traded. The trader draws lines on %B at 1.5 and 2 and at 'the same negative values': the first, 1.5, is used. As %B "
              "swings around 0.5, -1.5 is much harder to reach than 1.5, so calls come far less often than puts. The stop is only shown on the screen: it is put beyond "
              "the extreme, at least 2 points from the entry. Of the exits shown (middle band, opposite band, opposite %B line) the opposite band is used. A second "
              "touch, divergences and trend lines on %B are read by eye and left out. The hours and three trades a day are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); lo, mid, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"]); pb = _pctb(D, B, tf, int(Q["pb_n"]), Q["pb_k"])
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); th = Q["th"]; low = -th if Q["neg"] == "same" else 1 - th; out = []
    ex = {}
    for s, X, mn in ((-1, lo, D.L), (1, hi, D.H)):                          # exits, seen minute by minute on the last closed candle's lines
        a = np.zeros(375, bool); lv = mid if Q["exit"] == "mid" else X; pr = np.repeat(np.concatenate([[NAN], lv[:-1]]), tf)[:375]
        with np.errstate(invalid="ignore"):
            if Q["exit"] == "pb": a[B.e[(pb <= low) if s < 0 else (pb >= th)]] = True
            else: a = (mn <= pr) if s < 0 else (mn >= pr)
        ex[s] = a
    js = np.flatnonzero(np.isfinite(B.c) & np.isfinite(lo) & np.isfinite(pb)).tolist()
    C, HI, LO, up, dn, PB, En = (x.tolist() for x in (B.c, B.h, B.l, hi, lo, pb, B.e))
    for s in (-1, 1):                                                       # -1: above the upper band, buy the put
        run = False; far = NAN; hit = False; pj = None
        for j in js:
            outside = C[j] > up[j] if s < 0 else C[j] < dn[j]; e = En[j]; x = HI[j] if s < 0 else LO[j]
            if outside:
                far = (max(far, x) if s < 0 else min(far, x)) if run else x
                hit = (hit and run) or bool(PB[j] >= th if s < 0 else PB[j] <= low); run = True
            elif run:
                run = False; far = max(far, x) if s < 0 else min(far, x)
                if hit and t0 <= e <= t1 and -s * (PB[pj] - PB[j]) > 0:
                    st = far - s * Q["buf"]; out.append(I(D, s, e, min(st, C[j] - 2) if s > 0 else max(st, C[j] + 2), sig=ex[s]))         # at least 2 points away
                hit = False
            pj = j
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------------------------- 133: a call and a put on a Bollinger squeeze
@strat("R1-133", "Buy call and put on a 1-minute Bollinger and EMA 50/200 squeeze", "buy",
       P=dict(maxn=1, tx="15:15", comb_stop=0.3, tf=1, bb_n=20, bb_k=2.0, ema_f=50, ema_s=200, sq_n=120, sq_q=0.1, wide=100, net=16.0,
              t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY with Bollinger Bands (20, 2) and the 50 and 200 EMA. When the bands are squeezed and both EMAs lie inside them, a call 100 points above and "
             "a put 100 points below the ATM strike are bought together, both of this week. Both are sold when the pair is up 16 rupees, when it has lost 30% of what "
             "the two cost, or at 3:15 pm. One pair a day, bought between 9:20 and 2:30 pm.",
       filled="The trader explains it on Bank Nifty, with strikes 200 points away and a net gain of 30 to 40 rupees; that index stands about 2.2 times as high as NIFTY, "
              "so 100 points and 16 rupees are used here. In a last sentence 50 points are named too, without it being clear for which index. How narrow a squeeze is, "
              "is not said: the width of the bands must be among the narrowest 10% of the 120 candles before, yesterday's included in the morning. No stop is given, "
              "only that the whole premium is lost if the range holds: 30% is ours, as are the hours and one pair a day. Expiry days are traded too, because the trader "
              "only warns against using it there without the squeeze.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); n = int(Q["sq_n"]); far = 50 * round(Q["wide"] / 50)
    lo, mid, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"]); f, w = D.ind("ema", tf, Q["ema_f"]), D.ind("ema", tf, Q["ema_s"])
    with np.errstate(invalid="ignore"):
        wd = (hi - lo) / mid; past = []
        for k in range(1, 9):                                               # the days before, for the look-back
            a, b, c = D.ind_prev("bb", tf, Q["bb_n"], Q["bb_k"], k=k); past.insert(0, (c - a) / b)
            if sum(np.isfinite(x).sum() for x in past) >= n: break
        inside = np.isfinite(wd) & (np.fmin(f, w) > lo) & (np.fmax(f, w) < hi)
    pv = np.concatenate(past); pv = pv[np.isfinite(pv)]; js = np.flatnonzero(np.isfinite(wd)); z = np.concatenate([pv, wd[js]]); out = []; prev = False
    for i, j in enumerate(js.tolist()):
        e = int(B.e[j]); p = i + len(pv); now = bool(inside[j]) and p >= n and float(np.mean(z[p - n: p] < wd[j])) <= Q["sq_q"]
        if now and not prev and t0 <= e <= t1:
            K = D.atm(e); out.append(legs_intent(e, [(1, K + far, 1), (-1, K - far, 1)], ctgt_pts=float(Q["net"])))
        prev = now and e >= t0
    return out


# --------------------------------------------------------------------------------------------------------------------------- 137: NIFTY and the call break out together
def _r137(D, Q):
    """written for the call; the put (versions only) runs on the negated index with the put's own chart"""
    tf = Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []; cache = {}
    for s in (1, -1):
        O, C = s * B.o, s * B.c; H, L = (B.h, B.l) if s > 0 else (-B.l, -B.h); top = -np.inf; h = r = None; K = None
        for j in range(B.n):
            e = int(B.e[j])
            if not np.isfinite(C[j]): continue
            if r is not None and C[j] > top and t0 <= e <= t1:
                k = (s, K)
                if k not in cache:
                    z = D.opt(s, K, 0); cache[k] = None if z is None else opt_bars(z, tf)
                P = cache[k]
                if P is not None and np.isfinite(P["h"][h: r + 1]).all():
                    line = P["h"][h: r + 1].max(); jo = j - int(Q["lead"])      # the option's own matching high, already broken?
                    with np.errstate(invalid="ignore"): fast = jo > r and bool((P["c"][r + 1: jo + 1] > line).any()) and P["c"][j] > line and P["c"][j] > P["o"][j]
                    if fast:
                        ex = np.zeros(375, bool); b, bo = H[j], P["h"][j]
                        for i in range(j + 1, B.n):                         # the index is back at its high, the premium is not: out
                            if not (np.isfinite(H[i]) and np.isfinite(P["h"][i])): continue
                            if H[i] >= b - Q["tol"] and P["h"][i] < bo * (1 - Q["drop"]): ex[int(B.e[i])] = True
                            if H[i] > b: b, bo = H[i], P["h"][i]
                        out.append(opt_intent(s, e, K, 0, istop=float(s * L[j if Q["stop_at"] == "bar" else r]), sig=ex, ref=float(D.Cf[e])))
            if H[j] > top: top, h, r = H[j], j, None
            if r is None and C[j] < O[j]: r = j; K = D.atm(e)
    return sorted(out, key=lambda x: x["m"])


@strat("R1-137", "Buy the call when its premium breaks out with or before the index", "buy",
       P=dict(strike="sig", expiry="near", side="call", maxn=1, tx="15:15", tf=3, lead=0, tol=5.0, drop=0.05, stop_at="bar", t_from="09:20",
              t_to="14:30"),
       notes="3-minute chart of NIFTY next to the 3-minute chart of the ATM call. Once the first red candle at or after the day's high has closed, a line is drawn at "
             "that high on NIFTY and at the highest price of the same candles on the call. The call is bought when a NIFTY candle closes above its line and the call has "
             "closed above its own line on that candle or earlier and stands above it now with a green candle. The stop is the low of that NIFTY candle; the call is "
             "sold when NIFTY is back within 5 points of its best high since the entry while the call's high is more than 5% lower than it was there, else at 3:15 pm. "
             "One trade a day between 9:20 and 2:30 pm.",
       filled="Only the call side is taught, so only calls are bought: the ATM call of this week at the close of the red candle. No stop is given: the low of the "
              "breakout candle on NIFTY is used. How much lower the call's high must be is shown only on the screen: 5% here. At that sign the trader sells all or half: "
              "here all. There is no target, since they hold for a bigger move while both charts keep breaking out together. Lines or the size of the candles are "
              "offered as two ways to compare the charts: the lines are used, for a 'big' candle no size is given. The hours and one trade a day are ours; an option's "
              "candle is made of one recorded price a minute here.")
def _(D, Q): return _r137(D, Q)


# -------------------------------------------------------------------------------------------------------------------------- 141: the sweep of the first 5-minute candle
@strat("R1-141-1", "Sweep of the first 5-minute candle's high or low, 1-minute entry", "buy",
       P=dict(maxn=2, tx="15:15", first=5, tf=1, stop_at="bar", tgt_at="day", max_out=None, buf=0.0, t_from="09:20", t_to="14:30"),
       notes="The high and low of NIFTY's first 5-minute candle stay marked all day, and 1-minute candles are watched. When the price trades below the low and a candle "
             "(it may be the same one) closes back above it, the ATM call is bought: the stop is that candle's low, the target the highest price of the day so far. The "
             "mirror at the high buys the put, with the stop at the candle's high and the day's lowest price as the target. At most two trades a day between 9:20 and "
             "2:30 pm, out at 3:15 pm at the latest.",
       filled="No strike is named (the examples are the 25,100 call and the 25,200 put): ATM of this week. For the stop the trader offers the same candle or the swing: "
              "the candle is used, and the stop is at least 2 NIFTY points away; many stops are still only a few points wide, much nearer than the 26 points of the "
              "example. How long the price may stay beyond the line is not said: any time. Of the targets only the first, the day's high or low, is used; 1:4, 1:5, the "
              "50% line and selling in parts are named without a rule. The same lines on the option's own chart, a second look at the same signal, are left out. The "
              "hours and two trades a day are ours; the video shows a call and a put on one day.")
def _(D, Q):
    a, tf = int(Q["first"]), Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    if not np.isfinite(D.H[:a]).any(): return []
    for s in (1, -1):
        X, Y = (D.H, D.L) if s > 0 else (-D.L, -D.H); H, L = (B.h, B.l) if s > 0 else (-B.l, -B.h); C = s * B.c
        lv, up = np.nanmin(Y[:a]), np.nanmax(X[:a]); n = 0; ext = np.inf
        for j in range(B.n):
            e = int(B.e[j])
            if B.a[j] < a or not np.isfinite(C[j]): continue
            if e > t1: break
            if n or L[j] < lv: n += 1; ext = min(ext, L[j])
            if not n or C[j] <= lv: continue
            if e >= t0 and (Q["max_out"] is None or n <= Q["max_out"]):
                st = (L[j] if Q["stop_at"] == "bar" else ext) - Q["buf"]; st = min(st, C[j] - 2)                 # at least 2 points away
                day = float(np.nanmax(X[:e + 1])); g = day
                if Q["tgt_at"] == "mid" and (lv + up) / 2 > C[j]: g = (lv + up) / 2
                elif Q["tgt_at"][0] == "r": g = C[j] + int(Q["tgt_at"][1:]) * (C[j] - st)
                if g > C[j] > st: out.append(I(D, s, e, s * st, tgt=s * g))
            n = 0; ext = np.inf
    return sorted(out, key=lambda x: x["m"])
