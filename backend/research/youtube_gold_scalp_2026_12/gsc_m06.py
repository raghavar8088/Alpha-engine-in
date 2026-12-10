"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 2 - strategy GS19-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import T, TICK, XExits, _cached, sig
from yt_engine import Limits

RECORDS = []


# === GS19-1  PRODEL: 1-hour candle-continuation POI (the previous hour's broken high / low) retested on 1 minute - a
#     close through and back, an inverse fair value gap and a close beyond the last candle range; stop past the dip,
#     target the pullback's origin, break-even at 50%, skip under 1:1 (list row 19, video pEQgFvK5Yko, strategy 0) ====

def _gs19_bias(H, cache):
    """Per 1-hour bar: the 1-hour side after its close (+1 buys only, -1 sells only, 0 none yet). A bullish candle range
    (a green candle closing above the previous candle's high) holds the market long until a red candle closes below the
    low of the latest such candle; then a bearish candle range holds it short (mirror). Reads bars <= q only."""
    def calc():
        o, h, l, c = (np.asarray(x, float).tolist() for x in (H.o, H.h, H.l, H.c))
        n = len(c)
        out = np.zeros(n, np.int64)
        bias, lo_line, hi_line = 0, 0.0, 0.0
        for q in range(1, n):
            g, r = c[q] > o[q], c[q] < o[q]
            bull = g and c[q] > h[q - 1]
            bear = r and c[q] < l[q - 1]
            if bias > 0:
                if r and c[q] < lo_line:                  # a bearish candle broke the bullish candle range: sells
                    bias, hi_line = -1, h[q]
                elif bull:                                # a newer bullish candle range holds the market
                    lo_line = l[q]
            elif bias < 0:
                if g and c[q] > hi_line:
                    bias, lo_line = 1, l[q]
                elif bear:
                    hi_line = h[q]
            elif bull:
                bias, lo_line = 1, l[q]
            elif bear:
                bias, hi_line = -1, h[q]
            out[q] = bias
        return out
    return _cached(cache, ("gsc_gs19_1_bias", 60), calc)


def _gs19_m1(b, cache):
    """1-minute arrays as plain lists, per side in the long frame (sells use negated prices, so one scan serves both):
    (high, low, close, last gap index, gap edge, last candle-range index, candle-range edge). A gap at k is the
    three-candle fair value gap against the trade (bearish for longs: the third candle's high below the first one's low),
    its edge the side a close must pass to invert it; a candle range at r is the last candle that closed through the
    previous candle's far end against the trade (a red candle below the previous low for longs), its edge its high."""
    def calc():
        o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
        day = np.asarray(b.day, np.int64)
        n = len(c)
        idx = np.arange(n, dtype=np.int64)
        same1 = np.r_[False, day[1:] == day[:-1]]
        same2 = np.r_[False, False, day[2:] == day[:-2]]
        h1, l1 = np.r_[np.nan, h[:-1]], np.r_[np.nan, l[:-1]]
        h2, l2 = np.r_[np.nan, np.nan, h[:-2]], np.r_[np.nan, np.nan, l[:-2]]
        with np.errstate(invalid="ignore"):
            gap_dn = same2 & (h < l2)                     # bearish gap (inverted by a close above l[k-2])
            gap_up = same2 & (l > h2)                     # bullish gap (inverted by a close below h[k-2])
            rng_dn = same1 & (c < o) & (c < l1)           # red candle closing below the previous candle's low
            rng_up = same1 & (c > o) & (c > h1)           # green candle closing above the previous candle's high

        def last(f):
            return np.maximum.accumulate(np.where(f, idx, -1)).tolist()

        hh, nl = h.tolist(), (-l).tolist()
        lng = (hh, l.tolist(), c.tolist(), last(gap_dn), np.nan_to_num(l2).tolist(), last(rng_dn), hh)
        sht = (nl, (-h).tolist(), (-c).tolist(), last(gap_up), (-np.nan_to_num(h2)).tolist(), last(rng_up), nl)
        return lng, sht, day.tolist()
    return _cached(cache, ("gsc_gs19_1_m1", 1), calc)


def _gs19_scan(P, jB, jC0, jC1, X, day, N, min_rr):
    """One POI in the long frame (prices negated for sells): [(signal bar, stop, target)] of the hour jC0..jC1-1."""
    h, l, c, gk, gedge, rk, redge = X
    t = next((j for j in range(jC0, jC1) if l[j] <= P), None)     # price reaches the POI
    if t is None:
        return []
    Ho, origin = h[jB], jB                                         # the high the pullback came from, and its bar
    for j in range(jB + 1, t + 1):
        if h[j] >= Ho:
            Ho, origin = h[j], j
    res = []
    s1, i2, i3, ck, cr, was = 0, False, False, -2, -2, False
    lo = float("inf")
    for j in range(t, jC1):
        if j > t and h[j] >= Ho:                                   # the target liquidity taken first: no more entries
            break
        cj = c[j]
        if cj < P:                                                 # (1) a close below the POI ...
            s1 = 1
        elif cj > P and s1:                                        # ... then a close above it
            s1 = 2
        k = gk[j]
        if k != ck:                                                # a newer gap replaces the one being watched
            ck, i2 = k, False
        if not i2 and k >= 0 and k - 2 >= origin and j > k and cj > gedge[k]:
            i2 = True                                              # (2) the gap of the leg closed through: inverse FVG
        r = rk[j]
        if r != cr:
            cr, i3 = r, False
        if not i3 and r >= 0 and r >= origin and j > r and cj > redge[r]:
            i3 = True                                              # (3) a close beyond the latest candle range
        if l[j] < lo:
            lo = l[j]
        ok = s1 == 2 and i2 and i3
        if ok and not was and j + 1 < N and day[j + 1] == day[j]:
            stop = lo - TICK
            risk, reward = cj - stop, Ho - cj
            if risk > 0 and reward >= min_rr * risk:
                res.append((j, stop, Ho))
                s1, i2, i3, was, lo = 0, False, False, False, float("inf")   # a new full set for any re-entry
                continue
        was = ok
    return res


def gs19_1(m, B, p, cache):
    b, H = B[1], B[60]
    nH = len(H.c)
    if nH < 3:
        return []
    bias = _gs19_bias(H, cache)
    lng, sht, day = _gs19_m1(b, cache)
    N = len(day)
    Hh, Hl = np.asarray(H.h, float).tolist(), np.asarray(H.l, float).tolist()
    Hday = np.asarray(H.day, np.int64)
    ny0 = np.asarray(H.ny0, np.int64)
    win = (((ny0 >= p["london_from_ny"]) & (ny0 < p["london_to_ny"]))
           | ((ny0 >= p["newyork_from_ny"]) & (ny0 < p["newyork_to_ny"])))
    i1 = np.asarray(b.i1, np.int64)
    out = {}
    for q in np.flatnonzero(win).tolist():
        d = int(Hday[q])
        q0, qb = int(H.b0[d]), q - 1                               # qb: the candle that broke; the POI is for candle q
        if qb - 1 < q0 or int(Hday[qb]) != d:
            continue
        side = int(bias[qb])
        if side == 0:
            continue
        # fresh levels of this gold day that candle qb broke: the previous candle's high (low), and any older one that no
        # wick reached before qb took it out (newest first)
        pois, run = [], -np.inf
        lvl_b = Hh[qb] if side > 0 else -Hl[qb]
        for i in range(qb - 1, q0 - 1, -1):
            v = Hh[i] if side > 0 else -Hl[i]
            if v > run and v < lvl_b:
                pois.append(v)
            run = max(run, v)
            if run >= lvl_b:
                break
        if not pois:
            continue
        jB = int(np.searchsorted(i1, int(H.i0[qb]), "left"))
        jC0 = int(np.searchsorted(i1, int(H.i0[q]), "left"))
        jC1 = int(np.searchsorted(i1, int(H.i1[q]), "right"))
        if jC1 <= jC0 or jC0 <= jB:
            continue
        X = lng if side > 0 else sht
        for P in pois:
            for j, stop, tgt in _gs19_scan(P, jB, jC0, jC1, X, day, N, p["min_rr"]):
                if (j, side) in out:                               # two POIs on one minute: the newer candle's level
                    continue
                out[(j, side)] = sig(b, j, side, float(side * stop), "GS19_" + ("LONG" if side > 0 else "SHORT"),
                                     target_px=float(side * tgt), info={"poi": float(side * P)})
    return sorted(out.values(), key=lambda s: (s.k, s.side))


def gs19_1_x(m, B, p, cache):
    return XExits(target_r=None, be_at_frac=p["be_frac"])          # the target is the pullback's origin (target_px)


RECORDS.append(dict(
    sid="GS19-1", name="Gold 1-hour candle continuation: the previous hour's broken high (low) is the POI for the next "
    "hour; on 1 minute a close through it and back, an inverse fair value gap and a close beyond the last candle range; "
    "stop past the dip, target the high (low) the pullback came from, break-even at 50%, skip under 1:1; London 2-5 and "
    "New York 9-12",
    fn=gs19_1, ex=gs19_1_x, tfs=(1, 60), limits=Limits(99, False, False), chan="PRODEL", video="pEQgFvK5Yko", strategy=0,
    category="scalping",
    params={"london_from_ny": T(2, 0), "london_to_ny": T(5, 0), "newyork_from_ny": T(9, 0), "newyork_to_ny": T(12, 0),
            "be_frac": 0.5, "min_rr": 1.0},
    assume=[
        "The session times are New York time (the video names no time zone; the ICT killzone indicator he shows and the "
        "usual reading of gold's 'London 2-5 AM, New York 9 AM-12 PM' use it), so the POI hours traded are the 1-hour "
        "candles opening at 02:00, 03:00 and 04:00 (London) and 09:00, 10:00 and 11:00 (New York).",
        "A 1-hour candle breaks the previous candle's high (low) when it trades above (below) it by any amount: the video "
        "says 'broken' without a close, and a wick also counts as touching a level in his freshness rule.",
        "A POI is valid only during the one 1-hour candle after the candle that broke it ('the POI for the third "
        "candle'); every 1-minute step must complete inside that hour, so an hour that breaks nothing leaves the next "
        "hour with no POI and a POI that its hour closes through is never traded later (the inferred 1-hour close rule).",
        "When the breaking candle also takes out older 1-hour highs (lows) of the same gold day (from 17:00 New York; he "
        "'looks left' with no limit), each one that no wick had reached between its candle and the breaking candle is a "
        "fresh POI too (his 'unfresh' level is one an earlier wick already touched); each fresh POI is its own setup, the "
        "most recent candle's level kept when two give a signal on the same minute (he names no order).",
        "The 1-hour side: long once a green candle closes above the previous candle's high (a bullish candle range) and "
        "long until a red candle closes below the low of the latest such candle, then short until a green candle closes "
        "above the high of the latest red candle that closed below its previous candle's low; only POIs on that side are "
        "traded ('a bullish candle range holding the market: only buys'), and none before the first such candle.",
        "Price reaches the POI at the first 1-minute candle of the hour whose low (high, for sells) trades at or through "
        "it; the target is the highest high (lowest low) from the start of the breaking 1-hour candle to that minute, the "
        "point the pullback came from, since the breaking candle's extreme is made after the break.",
        "The three criteria count only from that touch on, in any order, each as its latest state: a 1-minute close below "
        "the POI then a close above it (a later close below resets it); a close above the upper edge of the latest "
        "bearish three-candle fair value gap (third candle's high below the first candle's low, any size) of the leg "
        "from the target high, a newer gap replacing it; a close above the high of the latest red candle of that leg "
        "that closed below the previous candle's low, a newer one replacing it.",
        "Entry is a market order at the next 1-minute open after the candle that completes the last of the three; if "
        "price trades at the target before that close, the POI gives no more entries.",
        "The stop is one tick beyond the lowest low (highest high) since price reached the POI or since the previous "
        "entry, i.e. the swing of the dip through the POI; the video gives no swing size or buffer.",
        "The 1:1 minimum is checked at the signal candle's close (the fill is the next open): reward to the target at "
        "least the risk to the stop, else the setup waits until a criterion breaks and forms again.",
        "After an entry the three criteria start again from the next candle, so a new full set at the same POI gives "
        "another entry while the hour lasts and the target is untaken (he re-enters after a break-even and after "
        "losses); one position at a time and no daily cap (Limits(99)), as the video states no maximum.",
        "Break-even moves the stop to the entry once price has covered 50% of the distance from the actual fill to the "
        "target; an open trade is not closed when the session window ends (the video does not say), only by its stop, "
        "break-even, target or gold's day end.",
        "Sells are the reading's inferred mirror (he explains buys and says a bearish candle breaking the bullish range "
        "makes him look for sells): the broken low is the POI, a close above it and back below, a bullish gap closed "
        "below, a close below the low of the latest green candle that closed above the previous high; stop above the "
        "spike, target the low the pullback came from.",
    ]))
