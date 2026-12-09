"""YouTube 100 (gold), 7 Dec 2026 - scalping strategies YS-35..YS-37. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import CATASTROPHE, TICK, T, XExits, sig, _cached, _last_done, _pivot_lists, _swings
from yt_engine import Limits

RECORDS = []


# ---- shared helpers: every rule is coded for a long in "signed" prices (x side), so a short is the same code mirrored ----

def _S(b, s):
    """(o, h, l, c) in signed prices: for a short the highs and lows swap and every price is negated."""
    if s > 0:
        return b.o, b.h, b.l, b.c
    return -b.o, -b.l, -b.h, -b.c


def _SW(b, cache, tag, n, s):
    """Signed (hi_val, hi_idx, lo_val, lo_idx, prev_hi_val, prev_lo_val): the last n-bar-fractal pivots confirmed per bar."""
    hv, hi, lv, li, phv, plv = _swings(b, cache, ("g100m24", tag), n)
    if s > 0:
        return hv, hi, lv, li, phv, plv
    return -lv, li, -hv, hi, -plv, -phv


# === YS-35  Simplify ICT: gold 8 PM to midnight New York, 15-minute sweep, 1-minute break with a fair value gap, limit at
#     the gap, stop beyond the swept extreme, target the opposite 15-minute liquidity (video tnL8Qn7W1zw, strategy 0) =====

def ys35(m, B, p, cache):
    b1, b15 = B[1], B[15]
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O1, H1, L1, C1 = _S(b1, s)
        O15, H15, L15, C15 = _S(b15, s)
        hv15, hi15, lv15, li15, _, _ = _SW(b15, cache, 15, n, s)
        hv1, hi1, lv1, li1, _, _ = _SW(b1, cache, 1, n, s)
        gap = np.zeros(len(C1), bool)
        gap[2:] = L1[2:] > H1[:-2]                           # a bullish (signed) gap (h[k-2], l[k]) is complete at bar k
        for d in range(len(b1.b0)):
            a15, z15 = int(b15.b0[d]), int(b15.b1[d])
            a1, z1 = int(b1.b0[d]), int(b1.b1[d])
            if z15 - a15 < 2 or z1 - a1 < 10:
                continue
            ny15 = np.asarray(b15.ny0[a15:z15])
            pre = np.flatnonzero((ny15 >= T(17, 0)) & (ny15 + 15 <= p["from_ny"]))
            if not len(pre):
                continue
            q0 = a15 + int(pre[-1])
            sw_lvl, tg_lvl = float(lv15[q0]), float(hv15[q0])
            if not (np.isfinite(sw_lvl) and np.isfinite(tg_lvl) and li15[q0] >= a15 and hi15[q0] >= a15 and tg_lvl > sw_lvl):
                continue
            nyd = np.asarray(b1.ny0[a1:z1])
            win = np.flatnonzero((nyd >= p["from_ny"]) & (nyd < p["to_ny"]))
            if not len(win):
                continue
            expire = int(b1.i1[a1 + int(win[-1])])           # the last minute before midnight: an unfilled limit lapses
            qs = None
            for q in range(a15, z15):
                if p["from_ny"] <= int(b15.ny0[q]) < p["to_ny"] and C15[q] < sw_lvl:
                    qs = q                                    # the first 15-minute candle that closes beyond the level
                    break
            if qs is None:
                continue
            kfirst = int(np.searchsorted(b1.i0, b15.i1[qs], "right"))
            st1 = int(np.searchsorted(b1.i0, b15.i0[qs], "left"))
            for k in a1 + win:
                k = int(k)
                if k < kfirst + 1:
                    continue
                if not gap[k]:
                    continue
                piv = hv1[k - 2]
                if not (np.isfinite(piv) and C1[k - 2] <= piv < C1[k - 1]):
                    continue                                  # the middle candle breaks the last 1-minute swing high
                seg = L1[st1:k + 1]
                jpk = st1 + int(np.argmin(seg))
                pool = [x for x in range(jpk + 2, k + 1) if gap[x] and not np.any(L1[x + 1:k + 1] <= L1[x])]
                if not pool:
                    continue
                x = min(pool, key=lambda t: L1[t])            # the video's higher gap (the lower one for a long)
                top = float(L1[x])
                stop_s = float(seg.min()) - p["stop_buf_ticks"] * TICK
                if not (stop_s < top < tg_lvl):
                    break
                out.append(sig(b1, k, s, s * stop_s, "YS35_" + ("LONG" if s > 0 else "SHORT"),
                               entry_limit=s * top, expire_k=expire, target_px=s * tg_lvl))
                break
    best = {}
    for sg in out:
        if sg.day not in best or sg.k < best[sg.day].k:
            best[sg.day] = sg
    return sorted(best.values(), key=lambda s_: (s_.k, s_.side))


def ys35_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YS-35", name="Gold 8 PM to midnight New York: 15-minute sweep of the pre-8 PM swing, 1-minute break with a fair value gap, "
    "limit at the gap, stop beyond the swept extreme, target the opposite 15-minute swing (smart-money method on 1-minute entries)",
    fn=ys35, ex=ys35_x, tfs=(1, 15), limits=Limits(1, False, False), chan="Simplify ICT", video="tnL8Qn7W1zw", strategy=0,
    category="scalping",
    params={"from_ny": T(20, 0), "to_ny": T(24, 0), "swing_n": 2, "stop_buf_ticks": 1},
    assume=["Liquidity points = the latest 2-bar-fractal 15-minute swing high and low confirmed by the last 15-minute candle that ends at or before 20:00 New York, taken from the same gold day (which starts 17:00); a day without both is skipped (the video marks them by eye).",
            "Sweep = the first 15-minute candle starting inside 20:00-24:00 that closes beyond a marked level (the video: it 'pushes above and closes above'); a swept high is a short, a swept low a long; one 15-minute candle that closes beyond only one level.",
            "Break of structure on the 1-minute chart = after the sweep candle closed, a candle's close beyond the last 2-bar-fractal 1-minute swing (high for a long) while the candle before had not closed beyond it, and that candle together with its neighbours leaves a fair value gap (3-candle gap complete on the next candle); the signal is that gap's candle.",
            "Gap choice: the video recommends the higher gap for its sell example; the mirror (the lower gap for a buy) is used. The candidates are the gaps formed from the sweep's extreme to the break that price has not traded back into; the limit is at the gap edge nearer to price (the bottom for a sell, the top for a buy), as the video says.",
            "Stop = the extreme of the sweep move (highest high for a short, lowest low for a long) from the start of the sweeping 15-minute candle to the signal candle, plus one tick ($0.01) beyond it ('safely beyond' has no number; one tick is the neutral choice).",
            "Target = the opposite marked 15-minute swing (target_px); a setup whose limit price is not below the target (long) / above (short) is dropped; no 'optional first take profit' and no break-even (not stated).",
            "An unfilled limit lapses at the last minute before midnight New York; one setup per window (the first sweep with a break and gap, either side), so Limits(1) (not stated otherwise); trades may be held past midnight (stated), nothing extra is coded, the book is flat at 16:55."]))


# === YS-36  Justin Bennett: 1-hour change of character, pullback into the 62-79% OTE zone, 5-minute close above the
#     5-minute external high, stop below the range low, target the range high, at least 3R (video _t11Nv-L2M4, strategy 0) ==

def ys36(m, B, p, cache):
    b5, b60 = B[5], B[60]
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O5, H5, L5, C5 = _S(b5, s)
        O6, H6, L6, C6 = _S(b60, s)
        hv6, hi6, lv6, li6, phv6, plv6 = _SW(b60, cache, 60, n, s)
        hv5, hi5, lv5, li5, _, _ = _SW(b5, cache, 5, n, s)
        for d in range(len(b5.b0)):
            a, z = int(b5.b0[d]), int(b5.b1[d])
            q_lo, q_hi = int(b60.b0[d]), int(b60.b1[d])
            used = set()
            act = False
            qprev = q_lo - 1
            Lr = Hr = Pm = np.nan
            jH = -1
            for j in range(a, z - 1):
                q = _last_done(b60, b5, j)
                newc = False
                if q > qprev and q >= q_lo and q < q_hi:
                    qprev = q
                    hl = hv6[q]
                    if (np.isfinite(hl) and np.isfinite(lv6[q]) and C6[q] > hl and int(hi6[q]) not in used
                            and phv6[q] > hl and plv6[q] > lv6[q]):
                        used.add(int(hi6[q]))
                        Lr = float(lv6[q])
                        ja = int(np.searchsorted(b5.i0, b60.i0[q], "left"))
                        seg = H5[ja:j + 1]
                        jH = ja + int(np.argmax(seg))
                        Hr = float(H5[jH])
                        Pm = float(L5[jH + 1:j + 1].min()) if jH < j else np.inf
                        act = Hr > Lr
                        newc = True
                elif q > qprev:
                    qprev = q
                if not act or newc:
                    continue
                if L5[j] < Lr:
                    act = False                               # the low is broken: the idea is invalidated
                    continue
                pm = min(Pm, float(L5[j]))
                piv = hv5[j - 1]
                rg = Hr - Lr
                if (np.isfinite(piv) and hi5[j - 1] > jH and C5[j - 1] <= piv < C5[j]
                        and Hr - p["ote_hi"] * rg <= pm <= Hr - p["ote_lo"] * rg
                        and C5[j] <= Lr + p["mid"] * rg
                        and (Hr - C5[j]) >= p["min_rr"] * (C5[j] - pm) and C5[j] > pm):
                    out.append(sig(b5, j, s, s * pm, "YS36_" + ("LONG" if s > 0 else "SHORT"), target_px=s * Hr))
                    act = False
                    continue
                if H5[j] > Hr:
                    Hr, jH, Pm = float(H5[j]), j, np.inf
                else:
                    Pm = pm
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def ys36_x(m, B, p, cache):
    return XExits(target_r=None)


RECORDS.append(dict(
    sid="YS-36", name="Gold 1-hour change of character, pullback into the 62-79% zone of the range, one 5-minute close above the 5-minute "
    "external high, stop at the pullback low, target the range high, at least 3R (smart-money method on 5-minute entries)",
    fn=ys36, ex=ys36_x, tfs=(5, 60), limits=Limits(99, False, False), chan="Justin Bennett", video="_t11Nv-L2M4", strategy=0,
    category="scalping",
    params={"ote_lo": 0.62, "ote_hi": 0.79, "mid": 0.5, "min_rr": 3.0, "swing_n": 2},
    assume=["External highs and lows = the package's 2-bar fractal swings (a pivot confirmed 2 bars later) on the structure chart; internal swings (smaller moves inside) are not used, which is how 'measure from external highs and lows only' is coded; the 1-hour bars are the UTC-grid bars cut at gold's day roll.",
            "Bullish change of character = a 1-hour close above the last confirmed external high after a down structure (that high lower than the one before it and the last external low lower than the one before it, the video's 'against the previous trend'); each external high counts once.",
            "Range = the last confirmed 1-hour external low (where the 62-79% is measured from) to the highest 5-minute high since the start of the change-of-character candle (the range high and the target); it grows while price makes new highs; a 5-minute low under the range low cancels the idea ('if we come below this low, the idea is invalidated').",
            "OTE zone = 62% to 79% of that range measured down from the range high; 'pullback into the zone' = the lowest low since the range high lies inside the zone (not shallower than 62%, not deeper than 79%), and the trigger close is at or below the 50% line (no longs in premium).",
            "5-minute external high = the last 2-bar-fractal 5-minute swing high confirmed after the range high; the trigger is the first 5-minute close above it (the previous close at or below it); the order is a market entry at the next open (not stated).",
            "Stop = the lowest low of the pullback (the low the 5-minute close turns up from), exactly, no buffer (none stated). The reading's 'below the low of the range' is its inference; in the worked example (14:43-15:24) the stop is 'below the low' that would 'prove me wrong ... because we've had that five-minute change of character. We're in the OTE', a 27-pip stop with the range high 5.7R away, which a stop under the range's own low cannot give from an entry inside the 62-79% zone (at most about 3.8R), so the low is the pullback's; target = the range high (target_px); the 3R filter is checked at the entry with the trigger close as the entry price: (range high - close) >= 3 x (close - stop); no break-even or trail (not stated).",
            "Shorts are the implied mirror (premium, bearish change of character, 62-79% above the range low, close under the 5-minute external low); no session filter and no daily cap is stated, so Limits(99) with one trade at a time; the 5-minute fair value gap wait is not coded (no rule given)."]))


# === YS-37  Day Trading & Jesus: 1-minute inversion fair value gap after a liquidity purge, close through the gap is the
#     entry, stop at the gap's far edge (close-based), target the first swing high (video oTIgtFENNZU, strategy 0) =========

def ys37(m, B, p, cache):
    b = B[1]
    n = p["swing_n"]
    out = []
    for s in (1, -1):
        O, H, L, C = _S(b, s)
        hv, hi, lv, li, _, _ = _SW(b, cache, 1, n, s)
        bear = np.zeros(len(C), bool)
        bear[2:] = H[2:] < L[:-2]                             # a bearish (signed) gap (h[k], l[k-2]) is complete at bar k
        purge = np.zeros(len(C), bool)
        purge[1:] = np.isfinite(lv[:-1]) & (L[1:] < lv[:-1])  # the low takes the last confirmed swing low
        def calc(s=s):
            hs, ls = _pivot_lists(b, cache, ("g100m24", 1), n)
            pts = hs if s > 0 else [(k, -v) for k, v in ls]
            return (np.array([k for k, _ in pts], np.int64), np.array([v for _, v in pts], float))
        ck, cv = _cached(cache, ("g100_ys37_pts", s, n), calc)
        Cl, Ol, Hl, Ll = C.tolist(), O.tolist(), H.tolist(), L.tolist()
        bl = bear.tolist()
        for d in range(len(b.b0)):
            a, z = int(b.b0[d]), int(b.b1[d])
            pidx = a + np.flatnonzero(purge[a:z - 1])
            if not len(pidx):
                continue
            j = int(pidx[0])
            pool = None
            pi = 0
            while j < z - 1:
                if pool is None:
                    k = int(np.searchsorted(pidx, j, "left"))
                    if k >= len(pidx):
                        break
                    j = int(pidx[k])
                    pool = None
                    pi = k
                    st = int(hi[j - 1])
                    if not (st >= a and np.isfinite(hv[j - 1])):
                        j += 1
                        continue
                    pool = []
                    for x in range(st + 2, j + 1):             # bearish gaps of the leg from the last swing high to the purge
                        if bl[x] and not any(Cl[t] > Ll[x - 2] for t in range(x + 1, j + 1)):
                            pool.append((Ll[x - 2], Hl[x]))
                    j += 1
                    continue
                if pool:
                    top, bot = max(pool)                      # the highest gap of the leg
                    if Cl[j] > top and Cl[j] > Ol[j]:
                        lo_i = int(np.searchsorted(ck, a + n, "left"))
                        hi_i = int(np.searchsorted(ck, j, "right"))
                        vals = cv[lo_i:hi_i]
                        vals = vals[vals > Cl[j]]
                        if len(vals):
                            tgt = float(vals.min())
                            cr = s * Cl[j]
                            out.append(sig(b, j, s, cr * (1 - s * CATASTROPHE), "YS37_" + ("LONG" if s > 0 else "SHORT"),
                                           target_px=s * tgt, info={"close_stop": s * bot, "risk_unit": float(Cl[j] - bot)}))
                            pool = None
                            j += 1
                            continue
                    pool = [g for g in pool if g[0] >= Cl[j]]   # a gap closed through is spent
                if bl[j] and j - 2 >= st:
                    if pool is not None:
                        pool.append((Ll[j - 2], Hl[j]))
                if purge[j]:
                    pool = None                               # a new purge starts a new leg (re-found on the next pass)
                    continue
                j += 1
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def ys37_x(m, B, p, cache):
    return XExits(target_r=None, close_stop=(B[1],))


RECORDS.append(dict(
    sid="YS-37", name="Gold 1-minute inversion fair value gap after a liquidity purge: a bullish close above the highest gap of the leg is "
    "the entry, out on a close below the gap, target the first swing high (smart-money method on 1-minute entries)",
    fn=ys37, ex=ys37_x, tfs=(1,), limits=Limits(99, False, False), chan="Day Trading & Jesus", video="oTIgtFENNZU", strategy=0,
    category="scalping",
    params={"swing_n": 2},
    assume=["Timeframe: 1 minute, the creator's 'favorite time frame' (06:42) and the one he zooms into 'to laser in on your entry' (12:23); the video allows 1 to 5 minutes for the entry (its first example is on 5 minutes) and never 15 minutes or more.",
            "Purge = a 1-minute low that trades below the last confirmed 2-bar-fractal swing low (a wick counts; the video does not say); the shorts are the stated mirror (a swing high taken, a close below the single gap of the up leg).",
            "Price leg = from the last confirmed swing high at the purge to the purge candle; its fair value gaps (and those forming after the purge) are the candidates; the 'single' gap is the highest unspent one if several (stated); a gap that a close has already passed through is spent; a new purge starts a new leg.",
            "Entry = a bullish candle whose close is above the chosen gap's top; the close is the entry and the order is a market order at the next open (not stated); the entry candle must come after the purge candle.",
            "Target = the nearest 2-bar-fractal swing high of the same gold day above the entry close ('first swing high'); no such swing means no trade ('a clear swing high above' is read as needing one).",
            "Stop: the video exits only on a candle CLOSE below the violated gap, never on a wick, so the exit is a 1-minute close beyond the gap's low (close_stop at the gap low, executed at the next open); the engine needs a hard stop, so a far catastrophe stop 2% of price away is set that this rule normally pre-empts; the trade is sized and its R measured to the gap's low, the video's stop level (risk_unit = the signal close minus the gap's low, as the 11-channel study does for close-based stops), not to the far guard.",
            "Break-even at the higher swing high and the two-position runner cannot apply to the single position the engine holds, so they are not coded; consolidation, equal-highs/lows and 30-60 minutes before news are judgement or need a news calendar the desk lacks, so they are left out, and so is reading 'the direction or the narrative of the market' on the 15-minute chart (12:21; no rule given); no daily cap is stated, so Limits(99), one position at a time."]))
