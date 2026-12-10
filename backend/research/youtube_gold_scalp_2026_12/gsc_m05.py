"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 2 - strategies GS18-1, GS24-1, GS26-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, T, TICK, XExits, _cached, sig
from yt_engine import Limits

RECORDS = []


def _next_ok(day, j: int, N: int) -> bool:
    """An order after bar j needs a next bar on the same gold day."""
    return j + 1 < N and day[j + 1] == day[j]


# === GS18-1  TradeGenius: 5-minute CCI (200) beyond -50 (+50), a retracement that closes through the Donchian (100)
#     midline, then a red (green) candle closing back across it with the CCI still beyond the level; stop past the
#     retracement's swing, 1.5R (list row 18, video 39A_nlisR2c, strategy 0) =========================================

def _gs18_cci(b, n: int, chunk: int = 20000):
    """CCI (n) of the typical price, as TradingView: (tp - SMA) / (0.015 x mean absolute deviation); computed in chunks
    of rows so a long 5-minute history never builds one (bars x n) array."""
    tp = (np.asarray(b.h, float) + np.asarray(b.l, float) + np.asarray(b.c, float)) / 3
    N = len(tp)
    out = np.full(N, np.nan)
    if N < n:
        return out
    w = np.lib.stride_tricks.sliding_window_view(tp, n)          # row r = tp[r .. r + n - 1], i.e. ends at bar r + n - 1
    for a in range(0, len(w), chunk):
        ww = w[a:a + chunk]
        mu = ww.mean(axis=1)
        md = np.abs(ww - mu[:, None]).mean(axis=1)
        e = n - 1 + a
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (tp[e:e + len(ww)] - mu) / (0.015 * md)
        out[e:e + len(ww)] = np.where(md > 0, v, 0.0)
    return out


def _gs18_ind(b, p, cache):
    def calc():
        n = int(p["donch_n"])
        H, L = np.asarray(b.h, float), np.asarray(b.l, float)
        mid = np.full(len(H), np.nan)
        if len(H) >= n:                                          # Donchian (n), offset 0: the current bar included
            hh = np.lib.stride_tricks.sliding_window_view(H, n).max(axis=1)
            ll = np.lib.stride_tricks.sliding_window_view(L, n).min(axis=1)
            mid[n - 1:] = (hh + ll) / 2
        return mid, _gs18_cci(b, int(p["cci_n"]))
    return _cached(cache, ("gsc_gs18_1_ind", 5, p["donch_n"], p["cci_n"]), calc)


def gs18_1(m, B, p, cache):
    b = B[5]
    mid_a, cci_a = _gs18_ind(b, p, cache)
    o, h, l, c = b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist()
    mid, cci = mid_a.tolist(), cci_a.tolist()
    day = np.asarray(b.day).tolist()
    N = len(c)
    lvl = float(p["cci_level"])
    out = []
    for s in (1, -1):
        perm = False          # this run of closes on the trade's side of the midline had a close with the CCI beyond the level
        armed = False         # the retracement has closed through the midline after such a run
        run_x = None          # the retracement's extreme: the low (high) of the unbroken run of candles trading into the midline
        for j in range(N):
            if j and day[j] != day[j - 1]:
                perm = armed = False                              # nothing waits over the gold day's roll
                run_x = None
            md = mid[j]
            if md != md:
                perm = armed = False
                run_x = None
                continue
            if s > 0:
                run_x = (l[j] if run_x is None else min(run_x, l[j])) if l[j] <= md else None
            else:
                run_x = (h[j] if run_x is None else max(run_x, h[j])) if h[j] >= md else None
            cc = cci[j]
            beyond = cc == cc and cc * s > lvl                    # CCI above +50 (buys) / below -50 (sells)
            pos = (c[j] - md) * s                                 # > 0: closed on the trade's side of the midline
            if pos > 0:
                if armed:                                         # the first close back across the midline: the trigger
                    armed = False
                    if beyond and (c[j] - o[j]) * s > 0 and run_x is not None and _next_ok(day, j, N):
                        stop = run_x - s * TICK
                        if (c[j] - stop) * s > 0:
                            out.append(sig(b, j, s, float(stop), "GS18_" + ("LONG" if s > 0 else "SHORT"),
                                           info={"midline": float(md), "cci": float(cc)}))
                    perm = beyond                                 # this close starts a new run on the trade's side
                else:
                    perm = perm or beyond
            elif pos < 0:                                         # the retracement closes through the midline
                if perm:
                    armed = True
                perm = False
    return sorted(out, key=lambda x: (x.k, x.side))


def gs18_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS18-1", name="Gold 5-minute CCI (200) beyond -50 (+50), a retracement closing through the Donchian (100) midline, "
    "then a red (green) candle closing back across it with the CCI still beyond the level; stop past the most recent "
    "swing (the retracement's high / low), 1.5R",
    fn=gs18_1, ex=gs18_1_x, tfs=(5,), limits=Limits(99, False, False), chan="TradeGenius", video="39A_nlisR2c",
    strategy=0, category="scalping",
    params={"donch_n": 100, "cci_n": 200, "cci_level": 50.0, "rr": 1.5},
    assume=[
        "Option rule: the stop is 'the most recent swing high or just above the midline, whichever makes more structural "
        "sense' (mirrored for buys); that choice is a judgement, so the first stated option, the swing (named first on "
        "both sides), is always used and the midline stop is not coded.",
        "The most recent swing high (low for buys) is the top (bottom) of the retracement: the highest high (lowest low) "
        "of the unbroken run of 5-minute candles that traded at or above (at or below) the midline, through the trigger "
        "candle; the stop sits one tick ($0.01) beyond it. The video marks the swing by eye; a fractal pivot needs candles "
        "after it that the trigger, often one candle after the top, does not leave, and no swing size or buffer is stated.",
        "The CCI is the raw CCI (200) line of the typical price (TradingView's default source, hlc3) tested against +50 / "
        "-50: the 'SMA' smoothing setting adds a separate smoothed line whose length the video never gives, so it is not used.",
        "The CCI is tested where the video tests it and nowhere else: the 'first condition' is at least one close with the "
        "CCI below -50 (above +50 for buys) in the run of closes below (above) the midline from which the retracement "
        "starts, and 'still' is the CCI below -50 (above +50) at the trigger candle's close; during the retracement it may "
        "leave the zone, since the video does not say it must stay beyond the level.",
        "'Pushes above the midline' is a 5-minute close above it (below it for buys), which makes the trigger a real close "
        "'back' across; the trigger is the first later close back below (above) the midline, which must be a red (green) "
        "candle with the CCI beyond the level. If that first close back does not qualify the setup ends and a new push is "
        "needed; there is no candle limit between the push and the trigger (none is stated).",
        "'A full candle body closing below the midline, not a touch or a wick' is read as the candle's close (the end of "
        "its body) below the midline; its open may be above it, as a candle closing back below after a close above opens there.",
        "The Donchian midline is the average of the highest high and the lowest low of the last 100 5-minute candles, the "
        "current one included (TradingView's Donchian Channels, offset 0). The indicators run on the continuous 5-minute "
        "chart; a waiting setup is dropped at the gold day's roll and an order needs a next minute on the same gold day.",
        "Entry at the next minute's open after the trigger candle closes ('that close is your entry'); the target is 1.5 "
        "times the distance from the actual fill to the stop.",
        "No session, trade cap, loss limit, break-even or trailing is stated: one position at a time, any number a day "
        "(Limits(99)); a signal while a trade is open is skipped. The 1% risk per trade is the desk's sizing, not coded.",
    ]))


# === GS24-1  Modern Scalping: 1-minute EMA 9 crossing back over EMA 21 after a correction, on the EMA 200's side, in at
#     the candle close; stop past the correction's low (high), 1:2 (list row 24, video S7iNbORSGOc, strategy 0) ========

def gs24_1(m, B, p, cache):
    b = B[1]
    ef, es, et = _cached(cache, ("gsc_gs24_1_ema", 1, p["ema_fast"], p["ema_slow"], p["ema_trend"]),
                         lambda: (I.ema(b.c, p["ema_fast"]), I.ema(b.c, p["ema_slow"]), I.ema(b.c, p["ema_trend"])))
    c, h, l = np.asarray(b.c, float), np.asarray(b.h, float), np.asarray(b.l, float)
    N = len(c)
    if N < 3:
        return []
    day = np.asarray(b.day, np.int64)
    above, below = ef > es, ef < es
    out = []
    for s in (1, -1):
        on, off = (above, below) if s > 0 else (below, above)
        x = np.flatnonzero(on[1:] & ~on[:-1]) + 1                 # EMA 9 crosses (back) to the trade's side of EMA 21
        if not len(x):
            continue
        offi = np.flatnonzero(off)                                # candles with EMA 9 on the other side (the correction)
        if not len(offi):
            continue
        prev = np.r_[-1, x[:-1]]                                  # the previous cross to the trade's side
        q = np.searchsorted(offi, prev + 1, "left")
        k = np.where(q < len(offi), offi[np.minimum(q, len(offi) - 1)], -1)
        ok = (k >= 0) & (k < x)                                   # the correction's first candle, after the previous cross
        kk = np.maximum(k, 0)
        ok &= day[kk] == day[x]                                   # the correction starts on the same gold day
        nx = np.minimum(x + 1, N - 1)
        ok &= (x + 1 < N) & (day[nx] == day[x])                   # the order needs a next minute on the same day
        with np.errstate(invalid="ignore"):
            ok &= ((c[x] - et[x]) * s > 0) & ((c[kk] - et[kk]) * s > 0)
        for j, k0 in zip(x[ok].tolist(), k[ok].tolist()):
            ext = float(l[k0:j + 1].min()) if s > 0 else float(h[k0:j + 1].max())
            stop = ext - s * TICK
            if (c[j] - stop) * s > 0:
                out.append(sig(b, j, s, stop, "GS24_" + ("LONG" if s > 0 else "SHORT"), info={"corr_start": int(k0)}))
    return sorted(out, key=lambda x_: (x_.k, x_.side))


def gs24_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS24-1", name="Gold 1-minute EMA 9 crossing back above (below) EMA 21 after a correction, on the EMA 200's side, "
    "in after the cross candle closes; stop past the correction's low (high), 1:2",
    fn=gs24_1, ex=gs24_1_x, tfs=(1,), limits=Limits(99, False, False), chan="Modern Scalping", video="S7iNbORSGOc",
    strategy=0, category="scalping",
    params={"ema_fast": 9, "ema_slow": 21, "ema_trend": 200, "rr": 2.0},
    assume=[
        "Timeframe: the 1-minute chart, which only the title names ('Gold 1Minute Scalping'); the speech never names one.",
        "The EMAs (9, 21, 200) are of 1-minute closes on the continuous chart (the source is not stated).",
        "The correction is the run of candles since EMA 9 first went below EMA 21 after its last cross above (above it "
        "for sells): 'EMA 9 crossed above EMA 21 again' means it had crossed under first. The re-cross candle is the first "
        "candle that closes with EMA 9 back above (below) EMA 21; it is the confirmation candle, and the entry is the next "
        "minute's open after it closes. How deep the correction must be or how close price must come to the EMAs is not "
        "stated, so nothing beyond the EMA 9 dip under EMA 21 is tested.",
        "The EMA 200 side: the re-cross candle closes above the EMA 200 for buys (below for sells), as stated, and so does "
        "the candle on which the correction began, since a correction is a pullback inside a trend already on the 200's "
        "side (otherwise the cross is a reversal, not a re-cross); the candles in between are not tested.",
        "The stop sits one tick ($0.01) beyond the lowest low (highest high) from the correction's first candle through "
        "the re-cross candle ('below the last low formed in the correction'); no buffer is stated. The target is twice "
        "the distance from the actual fill to the stop.",
        "The 'sign of continuation of the movement' filter has no rule or number, so it is left out (no threshold invented).",
        "The 'do not enter in the middle of a range' filter has no rule or number, so it is left out.",
        "The 'powerless area' filter (no clear trend and no support / resistance behind the move) has no rule or number, "
        "so it is left out.",
        "The 'enter where price still has room to move' filter has no rule or number, so it is left out.",
        "The correction and the re-cross must fall on the same gold day (nothing carries over the 17:00 New York roll); "
        "an order needs a next minute on the same day.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a signal "
        "while a trade is open is skipped.",
    ]))


# === GS26-1  Modern Scalping: 1-minute EMA 200 side, a correction sweeping the last swing low (high), a change of
#     character, then a strong candle at the EMA 20 in early London / New York; stop past the sweep, half at the nearest
#     previous high (low) with the stop to entry, the rest at 1:2 (list row 26, video JPacEZO_JgU, strategy 0) =========

def _gs26_fractals(h, l, day, n):
    """Williams fractals of n bars each side inside one gold day (yt_ind.fractals' definition: a swing high is above
    each of the n highs before it and at least each of the n after it; mirrored for lows); known at bar i + n."""
    N = len(h)
    up = np.ones(N, bool)
    dn = np.ones(N, bool)
    for k in range(1, n + 1):
        same_l = np.r_[np.zeros(min(k, N), bool), day[k:] == day[:-k]] if N > k else np.zeros(N, bool)
        same_r = np.r_[day[:-k] == day[k:], np.zeros(min(k, N), bool)] if N > k else np.zeros(N, bool)
        hl = np.r_[np.full(min(k, N), np.inf), h[:-k]] if N > k else np.full(N, np.inf)
        hr = np.r_[h[k:], np.full(min(k, N), np.inf)] if N > k else np.full(N, np.inf)
        ll = np.r_[np.full(min(k, N), -np.inf), l[:-k]] if N > k else np.full(N, -np.inf)
        lr = np.r_[l[k:], np.full(min(k, N), -np.inf)] if N > k else np.full(N, -np.inf)
        up &= same_l & same_r & (h > hl) & (h >= hr)
        dn &= same_l & same_r & (l < ll) & (l <= lr)
    return up, dn


def _gs26_ind(b, p, cache):
    def calc():
        c = np.asarray(b.c, float)
        h, l = np.asarray(b.h, float), np.asarray(b.l, float)
        day = np.asarray(b.day, np.int64)
        n = int(p["swing_n"])
        up, dn = _gs26_fractals(h, l, day, n)
        N = len(c)
        ar = np.arange(N, dtype=np.int64)

        def last_conf(fl):                                       # the last pivot bar confirmed by each bar (-1 if none)
            k = np.full(N, -1, np.int64)
            if N > n:
                k[n:] = np.where(fl[:N - n], ar[:N - n], -1)
            return np.maximum.accumulate(k)
        return (I.ema(c, p["ema_fast"]), I.ema(c, p["ema_trend"]), last_conf(up), last_conf(dn),
                np.flatnonzero(up), np.flatnonzero(dn))
    return _cached(cache, ("gsc_gs26_1_ind", 1, p["ema_fast"], p["ema_trend"], p["swing_n"]), calc)


def gs26_1(m, B, p, cache):
    b = B[1]
    e20a, e200a, hk_a, lk_a, piv_hi, piv_lo = _gs26_ind(b, p, cache)
    N = len(b.c)
    if N < 5:
        return []
    H, L = np.asarray(b.h, float), np.asarray(b.l, float)
    o, h, l, c = b.o.tolist(), H.tolist(), L.tolist(), b.c.tolist()
    e20, e200, hk, lk = e20a.tolist(), e200a.tolist(), hk_a.tolist(), lk_a.tolist()
    ny = np.asarray(b.ny0, np.int64)
    win_a = (((ny >= p["lon_from_ny"]) & (ny < p["lon_to_ny"])) | ((ny >= p["nyo_from_ny"]) & (ny < p["nyo_to_ny"])))
    win = win_a.tolist()
    last_end = max(p["lon_to_ny"], p["nyo_to_ny"])
    late = np.flatnonzero((ny >= last_end) & (ny < T(17, 0)))   # candles after the day's last window: no entry possible
    n = int(p["swing_n"])
    body_min = float(p["body_min"])
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 5:
            continue
        q = int(np.searchsorted(late, a, "left"))
        zz = int(late[q]) if q < len(late) and late[q] < z else z
        if zz <= a or not win_a[a:zz].any():
            continue
        for s in (1, -1):
            X, Y = (l, h) if s > 0 else (h, l)                    # X: the stop side's extremes, Y: the target side's
            SK, CK = (lk, hk) if s > 0 else (hk, lk)              # swing to sweep, swing the change of character breaks
            P, YA = (piv_hi, H) if s > 0 else (piv_lo, L)         # target-side pivots (TP1: the nearest previous high / low)
            st, used, ext, setup_j = 0, -1, 0.0, -1
            for j in range(a, zz):
                xj, cj = X[j], c[j]
                if st and (xj - ext) * s < 0:                     # a new extreme beyond the sweep's
                    if st == 1:
                        ext = xj                                  # the sweep runs on before the change of character
                    else:
                        st = 0                                    # after it: the sweep's low (high) broken, setup void
                k = SK[j]
                swept = k >= a and k != used and (xj - X[k]) * s < 0
                if swept:
                    used = k                                      # each swing can be swept once
                if st == 0:
                    if swept and (cj - e200[j]) * s > 0:
                        st, ext, setup_j = 1, xj, j
                    continue
                if st == 1:
                    k2 = CK[j]
                    if k2 >= a and (cj - Y[k2]) * s > 0:          # a close beyond the last swing high (low): CHoCH
                        st = 2
                    continue
                if not win[j]:
                    continue
                e = e20[j]
                if (xj - e) * s <= 0 < (cj - e) * s and (cj - e200[j]) * s > 0:
                    rg = h[j] - l[j]
                    if rg > 0 and (cj - o[j]) * s >= body_min * rg and j + 1 < z:
                        stop = ext - s * TICK
                        if (cj - stop) * s > 0:
                            i0 = int(np.searchsorted(P, a, "left"))
                            i1 = int(np.searchsorted(P, j - n, "right"))
                            info = {"sweep": float(ext), "setup_start": int(setup_j)}
                            if i1 > i0:
                                vals = YA[P[i0:i1]]
                                cand = vals[(vals - cj) * s > 0]
                                if len(cand):
                                    info["partial_px"] = float(cand.min() if s > 0 else cand.max())
                            out.append(sig(b, j, s, float(stop), "GS26_" + ("LONG" if s > 0 else "SHORT"), info=info))
                            st = 0
    return sorted(out, key=lambda x_: (x_.k, x_.side))


def gs26_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"], partial_px=True)


RECORDS.append(dict(
    sid="GS26-1", name="Gold 1-minute EMA 200 side: a correction sweeping the last swing low (high), a change of character, "
    "then a strong candle bouncing off the EMA 20 in early London / New York; stop past the sweep, half at the nearest "
    "previous high (low) with the stop to entry, the rest at 1:2",
    fn=gs26_1, ex=gs26_1_x, tfs=(1,), limits=Limits(99, False, False), chan="Modern Scalping", video="JPacEZO_JgU",
    strategy=0, category="scalping",
    params={"ema_fast": 20, "ema_trend": 200, "rr": 2.0, "swing_n": 2, "body_min": 0.5,
            "lon_from_ny": T(3, 0), "lon_to_ny": T(5, 0), "nyo_from_ny": T(8, 0), "nyo_to_ny": T(10, 0)},
    assume=[
        "Option rule: the scenarios offer a pullback to 'the breakdown (breakout) area or EMA 20'; the final checklist "
        "says only 'enter on EMA 20', so the EMA 20 is the entry and the break-area entry is not coded.",
        "Swing points are 2-bar Williams fractals on the 1-minute chart, read inside each gold day and known two bars "
        "after the pivot: the video gives no size for the 'short-term low' or for the swing the change of character "
        "breaks, and 2 is the common neutral default.",
        "The sweep: a 1-minute candle trades below the most recent confirmed swing low of the day (above the swing high for "
        "sells) by any amount; each swing can be swept once. The setup starts only if that candle closes above (below) the "
        "EMA 200, so the trend is on the 200's side when the correction runs. The 'corrective move toward EMA 20' is the dip "
        "that makes the sweep; how near it must come to the EMA 20 is not stated, so only the entry's pullback to the EMA "
        "20 is tested.",
        "The change of character: after the sweep, the first 1-minute close above the most recent confirmed swing high "
        "(below the swing low for sells), whichever swing that is (the video accepts a CHoCH or a BOS); a lower low "
        "(higher high) before it extends the sweep.",
        "The entry: after the change-of-character candle, the first strong candle of the trade's colour whose low reaches "
        "the EMA 20 (at or below it; for sells the high at or above it) and which closes beyond the EMA 20 and on the EMA "
        "200's side ('enter on EMA 20' with a strong candle); entry at the next minute's open. A low below the sweep's low "
        "(high above its high) after the change of character voids the setup; otherwise it waits, through any number of "
        "EMA 20 touches, until the day's last window ends (the video sets no expiry).",
        "A strong candle ('large body, small shadow', not weak or a doji) is a candle of the trade's colour whose body is "
        "at least half of its range (the study's 50% body rule); the video gives no number.",
        "The stop sits one tick ($0.01) beyond the sweep's extreme ('just behind the last major low, for buys the low made "
        "by the sweep'); no buffer is stated.",
        "TP1, 'the closest liquidity, previous high (low)', is the nearest confirmed swing high of the gold day above the "
        "entry candle's close (swing low below it for sells): half is booked there and the stop moves to the entry, as "
        "stated; with no such swing the whole trade runs to TP2. TP2 'at least 1:2' is 2R from the actual fill.",
        "Session: 'early London or early New York' has no hours, so entry candles must start 03:00-05:00 or 08:00-10:00 "
        "New York time (the first two hours after London's open at 08:00 London = 03:00 New York and New York's 08:00 "
        "open); the sweep and the change of character may form earlier in the gold day. 'Avoid low-volume times' is taken "
        "as met by these windows.",
        "Sells mirror the buys in the buy scenario's order (sweep, change of character, pullback, strong candle): the sell "
        "captions are garbled ('approach the EMA 20, but break through').",
        "No trade cap or loss limit is stated ('take only the best setups' has no rule): one position at a time, any "
        "number a day (Limits(99)); a signal while a trade is open is skipped. The 1-2% risk is the desk's sizing, not coded.",
    ]))
