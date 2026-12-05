"""YouTube 50 (gold), 4 Dec 2026 - smart-money / price-action strategies XM-02, XM-03, XP-01. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the
A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import PIP, TICK, T, XExits, _cached, _daily, _last_done, _swings, sig
from yt_engine import Limits

RECORDS = []


def _frac(b, cache, n=2):
    """Williams fractals of n bars each side (yt_ind.fractals' rule, vectorised): (up, dn) flags at the pivot bar; a pivot
    is known n bars after it."""
    def calc():
        h = np.asarray(b.h, float)
        l = np.asarray(b.l, float)
        N = len(h)
        up = np.zeros(N, bool)
        dn = np.zeros(N, bool)
        if N >= 2 * n + 1:
            hm = np.lib.stride_tricks.sliding_window_view(h, n).max(axis=1)     # hm[s] = max(h[s:s+n])
            lm = np.lib.stride_tricks.sliding_window_view(l, n).min(axis=1)
            i = np.arange(n, N - n)
            up[i] = (h[i] > hm[i - n]) & (h[i] >= hm[i + 1])
            dn[i] = (l[i] < lm[i - n]) & (l[i] <= lm[i + 1])
        return up, dn
    return _cached(cache, ("g50_m01_frac", int(b.tf), n), calc)


def _ok_next(b, j) -> bool:
    """An order placed after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and int(b.day[j + 1]) == int(b.day[j])


# === XM-02  Stock Learners: previous day's high (low) crossed, the first 1-minute red (green) candle at each fresh
#     extreme beyond it, sold (bought) when the next candle breaks its low (high); stop past that candle, half at the
#     swing the run started from, the rest at the next swing (video wI9b968AvW8, strategy 0) ===========================

def _xm02_pivots(b, cache, n):
    """Per side (+1 swing highs, -1 swing lows): (pivot bars, the bar each is known, values, run start, next beyond).
    run start[i]: the last pivot k <= i beyond the one before it (a lower low; for highs a higher high) - where the
    series of higher lows (lower highs) that ends at pivot i began. next beyond[k]: the latest earlier pivot beyond
    pivot k (lower for lows, higher for highs), -1 if none."""
    def calc():
        up, dn = _frac(b, cache, n)
        out = {}
        for s, flags, x in ((1, up, np.asarray(b.h, float)), (-1, dn, np.asarray(b.l, float))):
            idx = np.flatnonzero(flags).astype(np.int64)
            vals = x[idx]
            k = len(vals)
            brk = np.zeros(k, bool)
            if k > 1:
                brk[1:] = s * (vals[1:] - vals[:-1]) > 0
            start = np.maximum.accumulate(np.where(brk, np.arange(k), -1)) if k else np.zeros(0, np.int64)
            nxt = np.full(k, -1, np.int64)
            stack: list = []
            vl = vals.tolist()
            for i in range(k):
                v = vl[i]
                while stack and s * (vl[stack[-1]] - v) <= 0:
                    stack.pop()
                if stack:
                    nxt[i] = stack[-1]
                stack.append(i)
            out[s] = (idx, idx + n, vals, start, nxt)
        return out
    return _cached(cache, ("g50_m01_xm02piv", int(b.tf), n), calc)


def xm02(m, B, p, cache):
    b = B[1]
    D = _daily(m, cache)
    n = int(p["swing_n"])
    P = _xm02_pivots(b, cache, n)
    o, h, l, c = b.o, b.h, b.l, b.c
    max_stop = p["max_stop_pips"] * PIP
    out = []
    for d in range(1, len(D.c)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 5:
            continue
        for side in (-1, 1):
            lvl = float(D.h[d - 1]) if side < 0 else float(D.l[d - 1])
            if side < 0:
                x = h[a:z]
                prev = np.r_[-np.inf, np.maximum.accumulate(x)[:-1]]
                fresh = np.flatnonzero((x > prev) & (x > lvl))           # a new high of the day above the line
                opp = np.flatnonzero(c[a:z] < o[a:z])                     # red candles
            else:
                x = l[a:z]
                prev = np.r_[np.inf, np.minimum.accumulate(x)[:-1]]
                fresh = np.flatnonzero((x < prev) & (x < lvl))
                opp = np.flatnonzero(c[a:z] > o[a:z])                     # green candles
            if not len(fresh) or not len(opp):
                continue
            idx, conf, vals, start, nxt = P[side]                       # targets: swing lows for a short, highs for a long
            for t in range(len(fresh)):
                f = int(fresh[t])
                f2 = int(fresh[t + 1]) if t + 1 < len(fresh) else z - a
                u = int(np.searchsorted(opp, f, "left"))
                if u >= len(opp):
                    break
                jr = int(opp[u])                                         # the first opposite candle at this extreme
                if jr >= f2:
                    continue                                             # a newer extreme came first
                if jr >= z - a - 1:
                    break                                                # the next candle must be in the same day
                j = a + jr
                if not ((h[j] > lvl) if side < 0 else (l[j] < lvl)):
                    continue
                if side < 0:
                    trig, stop = float(l[j]) - TICK, float(h[j]) + TICK
                else:
                    trig, stop = float(h[j]) + TICK, float(l[j]) - TICK
                if abs(stop - trig) >= max_stop:
                    continue                                             # a stop of 70 pips or more is avoided
                e = a + f
                cnt = min(int(np.searchsorted(idx, e, "left")), int(np.searchsorted(conf, j, "right")))
                if cnt <= 0:
                    continue
                s0 = int(start[cnt - 1])
                if s0 < 0:
                    continue
                t1 = float(vals[s0])                                     # the swing the run started from
                if not ((t1 < trig) if side < 0 else (t1 > trig)):
                    continue
                q = int(nxt[s0])
                t2 = float(vals[q]) if q >= 0 else None                  # the next swing beyond it
                out.append(sig(b, j, side, stop, "XM02_" + ("SHORT" if side < 0 else "LONG"), entry_stop=trig,
                               expire_k=int(b.i1[j + 1]), target_px=t2, info={"partial_px": t1, "level": lvl}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xm02_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


RECORDS.append(dict(
    sid="XM-02", name="Gold previous day's high (low) crossed: the first 1-minute red (green) candle at each fresh extreme "
    "beyond it, sold (bought) when the next candle breaks its low (high); stop past that candle, half at the swing the run "
    "started from, the rest at the next swing",
    fn=xm02, ex=xm02_x, tfs=(1,), limits=Limits(3, False, False, 2), chan="Stock Learners", video="wI9b968AvW8",
    strategy=0, category="smc", params={"max_stop_pips": 70, "swing_n": 2},
    assume=[
        "The lines are the previous gold day's high and low (17:00 to 17:00 New York, the broker's daily candle).",
        "Price is beyond a line once it trades through it (a high above the high line, a low below the low line); no "
        "close or distance beyond is required.",
        "A fresh extreme is a new high (low) of the gold day beyond the line; the signal candle is the first red (green) "
        "candle at or after it, before any newer extreme, and must itself trade beyond the line: one signal per extreme, "
        "so a later trade (also after a stop) needs a newer extreme; any red (green) candle counts, as he says.",
        "The next candle 'breaks' the low (high) when it trades one tick ($0.01) past it: a stop order resting during that "
        "one 1-minute candle only.",
        "The stop is one tick beyond the signal candle's high (low), the candle he points at.",
        "'Avoid a 70-90 pip stop' skips a trade whose stop is 70 pips or more from the entry (70 is the first number he "
        "says to avoid), a gold pip being $0.10.",
        "Swing points are 2-bar fractals on the 1-minute chart, used once confirmed. The swing the run started from is the "
        "point before the extreme where its last series of higher swing lows began (the last swing low below the one "
        "before it: the market 'fell and climbed from here'; for a long the last swing high above the one before it); no "
        "trade when it is not beyond the entry.",
        "The majority (80%) closed at the first target is coded as half (the engine books half), the stop then at cost; "
        "the optional 20-30% taken earlier (near 1:1) is not coded.",
        "The rest's 'next swing' is the latest earlier swing low below the first target (swing high above it for a long); "
        "with none it runs until the stop at cost or gold's day end (16:55 New York), his 'or the sky'.",
        "At most three trades a day and none after two full stops (a stop at cost does not count): a third trade is taken "
        "unless both earlier ones were full stops, the reading's summary of 'one more if both made profit'.",
        "Any time of the gold day; the video states no session.",
    ]))


# === XM-03  Satish K Finances (HOLD with Priyank): Asian range (05:30-09:30 IST) fake-out on 15 minutes in the London
#     (11:30-14:30 IST) or New York (16:30-19:30 IST) window, in on a 5-minute close through the last swing; stop past
#     the fake-out, half at 2R with break-even, the rest at the range's far side, out by 21:30 IST
#     (video qB8uKV5qkX4, strategy 0) ===================================================================================

def _xm03_klast(m, cache, lo: int, hi: int):
    """Per gold day: the last minute row whose IST clock is in [lo, hi) (-1 if none)."""
    def calc():
        ist = np.asarray(m.ist, np.int64)
        r = np.where((ist >= lo) & (ist < hi), np.arange(len(ist)), -1)
        d0 = np.asarray(m.d0, np.int64)
        return np.maximum.reduceat(r, d0) if len(d0) else np.zeros(0, np.int64)
    return _cached(cache, ("g50_m01_xm03klast", lo, hi), calc)


def _xm03_entry(bq, b5, sw5, d, q, p0, lvl, side, tgt, w_end, tag, k_last, buf):
    """After a fake-out completed with 15-minute bar q: the first 5-minute close beyond the last confirmed 5-minute
    swing (and back inside the level) within the window, while the last 15-minute close is inside; None if the window
    ends first or two 15-minute closes beyond the level turn the fake-out into a breakout."""
    ext = float(np.max(bq.h[p0:q + 1])) if side < 0 else float(np.min(bq.l[p0:q + 1]))
    k = int(np.searchsorted(b5.i0, int(bq.i1[q]) + 1, "left"))
    seen, st = q, 0
    N5 = len(b5.c)
    while k < N5 - 1:
        if int(b5.day[k]) != d or int(b5.ist0[k]) >= w_end or not _ok_next(b5, k):
            return None
        ext = max(ext, float(b5.h[k])) if side < 0 else min(ext, float(b5.l[k]))
        qq = _last_done(bq, b5, k)
        while seen < qq:                                                 # 15-minute closes known at this close
            seen += 1
            beyond = (bq.c[seen] > lvl) if side < 0 else (bq.c[seen] < lvl)
            if beyond:
                if st == 1:
                    return None                                          # two closes beyond: a breakout
                st = 1
            else:
                st = 0
        sw = sw5[k - 1]
        cl = float(b5.c[k])
        if st == 0 and np.isfinite(sw) and ((cl < sw and cl < lvl) if side < 0 else (cl > sw and cl > lvl)):
            if not (tgt - cl) * side > 0:
                return None                                              # already past the far side of the range
            stop = ext + buf if side < 0 else ext - buf
            return sig(b5, k, side, stop, f"XM03_{tag}_" + ("SHORT" if side < 0 else "LONG"), target_px=float(tgt),
                       info={"k_last": int(k_last), "level": float(lvl)})
        k += 1
    return None


def _xm03_level(bq, b5, sw5, d, q0, q1, lvl, side, tgt, wins, s_ist, tag, k_last, buf):
    """The 15-minute watch of one level from s_ist: the first fake-out (a wick through that closes back inside, or one
    close beyond and the next back inside) inside an allowed window gives the setup; a fake-out outside the windows or a
    breakout (two closes beyond) ends the level for the day."""
    end_ist = max(w[1] for w in wins)
    state, p0 = 0, -1
    for q in range(q0, q1):
        t = int(bq.ist0[q])
        if t < s_ist:
            continue
        if t >= end_ist:
            break
        beyond_c = (bq.c[q] > lvl) if side < 0 else (bq.c[q] < lvl)
        beyond_w = (bq.h[q] > lvl) if side < 0 else (bq.l[q] < lvl)
        if state == 1:
            if beyond_c:
                return None                                              # a breakout, not a fake-out
        elif beyond_c:
            state, p0 = 1, q
            continue
        elif beyond_w:
            p0 = q
        else:
            continue
        w = next((w for w in wins if w[0] <= t < w[1]), None)
        if w is None:
            return None                                                  # faked out outside a window: level used up
        return _xm03_entry(bq, b5, sw5, d, q, p0, lvl, side, tgt, w[1], tag, k_last, buf)
    return None


def xm03(m, B, p, cache):
    bq, b5 = B[15], B[5]
    hv5, _, lv5, _, _, _ = _swings(b5, cache, 5, int(p["swing_n"]))
    kl = _xm03_klast(m, cache, int(p["asia_from"]), int(p["exit_ist"]))
    wd = (np.asarray(m.date).astype("datetime64[D]").astype(np.int64) + 3) % 7      # Monday 0 ... Sunday 6
    buf = p["stop_buf_pips"] * PIP
    WL = (int(p["lon_from"]), int(p["lon_to"]))
    WN = (int(p["ny_from"]), int(p["ny_to"]))
    out = []
    for d in range(len(bq.b0)):
        if wd[d] >= 5 or int(kl[d]) < 0:
            continue                                                     # no Saturday / Sunday gold
        q0, q1 = int(bq.b0[d]), int(bq.b1[d])
        ist = [int(x) for x in bq.ist0[q0:q1]]
        A = [q0 + i for i, t in enumerate(ist) if p["asia_from"] <= t < p["asia_to"]]
        if not A:
            continue
        ah, al = float(np.max(bq.h[A])), float(np.min(bq.l[A]))
        if not ah > al:
            continue
        levels = [(ah, -1, al, (WL, WN), int(p["asia_to"]), "ASIA"), (al, 1, ah, (WL, WN), int(p["asia_to"]), "ASIA")]
        L = [q0 + i for i, t in enumerate(ist) if WL[0] <= t < WL[1]]
        if L:
            lh, ll = float(np.max(bq.h[L])), float(np.min(bq.l[L]))
            if lh <= ah and ll >= al and lh > ll:                        # London stayed inside the Asian range
                if lh < ah:
                    levels.append((lh, -1, ll, (WN,), WL[1], "LONDON"))
                if ll > al:
                    levels.append((ll, 1, lh, (WN,), WL[1], "LONDON"))
        for lvl, side, tgt, wins, s_ist, tag in levels:
            s = _xm03_level(bq, b5, lv5 if side < 0 else hv5, d, q0, q1, lvl, side, tgt, wins, s_ist, tag,
                            int(kl[d]), buf)
            if s is not None and s.k < int(kl[d]):
                out.append(s)
    return sorted(out, key=lambda s: (s.k, s.side))


def xm03_x(m, B, p, cache):
    return XExits(target_r=None, partial_at_r=p["rr1"])


RECORDS.append(dict(
    sid="XM-03", name="Gold Asian range (05:30-09:30 IST) fake-out on 15 minutes in the 11:30-14:30 or 16:30-19:30 IST "
    "window, in on a 5-minute close through the last swing; stop past the fake-out, half at 2R with break-even, the rest "
    "at the range's far side, out by 21:30 IST",
    fn=xm03, ex=xm03_x, tfs=(15, 5), limits=Limits(1), chan="Satish K Finances", video="qB8uKV5qkX4", strategy=0,
    category="smc",
    params={"asia_from": T(5, 30), "asia_to": T(9, 30), "lon_from": T(11, 30), "lon_to": T(14, 30),
            "ny_from": T(16, 30), "ny_to": T(19, 30), "exit_ist": T(21, 30), "rr1": 2.0, "stop_buf_pips": 5,
            "swing_n": 2},
    assume=[
        "Times are read on the IST clock as he states them (IST has no daylight saving, so the windows do not follow "
        "London's or New York's clock changes): the Asian range is the 15-minute candles from 05:30 to 09:15 IST, the "
        "windows 11:30-14:30 and 16:30-19:30 IST; the range ends at 09:30 (he says 9:00 once, 9:30 everywhere else).",
        "The fake-out is read on 15-minute candles (his base chart) and the entry on 5-minute candles; a fake-out counts "
        "when the candle completing it (the wick candle, or the candle closing back inside) starts inside a window.",
        "A fake-out completed outside the windows uses the level up for the day, as does a London fake-out that gave no "
        "entry (for New York); two 15-minute closes in a row beyond a level are a breakout and end it for the day, "
        "cancelling a setup still waiting for its entry.",
        "The entry is his own conservative one: a 5-minute close beyond the last 5-minute swing low (high) confirmed "
        "before that candle (2-bar fractals), back inside the level, while the last 15-minute close is inside, in the "
        "same window; the aggressive close past the breakout candle is not used (the code must pick one).",
        "'A little above' the fake-out's high is 5 pips ($0.50, a pip being $0.10); the fake-out's high (low) is the "
        "extreme from the first candle through the level up to the entry candle.",
        "His 60% at 2R is coded as half (the engine books half), the stop then at entry; the rest targets the far side "
        "of the range; when that is nearer than 2R the whole position is booked there, and there is no trade if price is "
        "already past it.",
        "'London sideways' means every London-window 15-minute candle stayed inside the Asian range; New York then also "
        "watches the London window's high and low with the same setup (target the London range's far side), beside the "
        "Asian levels still unused.",
        "One trade a day (his arithmetic): New York is traded only when London gave no trade.",
        "The time exit is 21:30 IST (22:00-22:30 only 'if still awake'): a trade still open closes at the 21:29 IST "
        "minute's close.",
        "The optional skip after a very big Asian move is not applied (no size is given); 'near the level' is met by the "
        "fake-out itself, with no other distance filter.",
    ]))


# === XP-01  P4 Provider: 5-minute structure scalp - after the second break of structure, an engulfing candle back
#     between the broken level and the low (high) before the break; stop past that low (high), half at 1:1 with
#     break-even, the rest at 1:2 (video hfogYlXlL2A, strategy 0) ======================================================

def _pivot_beyond(bars, x, lo_bar, hi_bar, lvl, sign):
    """Among the pivots at bars (lo_bar, hi_bar], the one furthest beyond lvl (sign +1: highest above it, -1: lowest
    below it); (nan, -1) if none."""
    a = int(np.searchsorted(bars, lo_bar, "right"))
    z = int(np.searchsorted(bars, hi_bar, "right"))
    if z <= a:
        return np.nan, -1
    sel = bars[a:z]
    v = x[sel]
    k = int(np.argmax(v)) if sign > 0 else int(np.argmin(v))
    if (float(v[k]) - lvl) * sign > 0:
        return float(v[k]), int(sel[k])
    return np.nan, -1


def xp01(m, B, p, cache):
    b = B[5]
    n = int(p["swing_n"])
    up, dn = _frac(b, cache, n)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    day = np.asarray(b.day, np.int64)
    t0 = np.asarray(b.t0, np.int64)
    ph_bars, pl_bars = np.flatnonzero(up), np.flatnonzero(dn)
    N = len(c)
    out = []
    trend, nb = 0, 0                    # trend +1 / -1 / 0 and its number of breaks of structure
    lvl, lvl_bar = np.nan, -1           # the latest broken level (swing high / low) and its bar
    prot, prot_bar = np.nan, -1         # the low (high) before that break: the area's far edge and the stop
    bos_bar = -1                        # the bar of the latest break
    cand_v, cand_b = np.nan, -1         # the swing the next break in the trend must close beyond
    last_h = last_l = None              # the latest confirmed swing high / low (to start the structure)
    for j in range(1, N):
        # entry on this close: the state of the previous close (the area of the latest break, still intact)
        if nb >= 2 and j - 1 > bos_bar and day[j - 1] == day[j] and j + 1 < N and day[j + 1] == day[j]:
            if trend > 0 and c[j - 1] < o[j - 1] and c[j] > o[j] and l[j] <= l[j - 1] and c[j] > h[j - 1] and l[j] <= lvl:
                out.append(sig(b, j, 1, prot - TICK, "XP01_LONG", info={"group": f"XP01L{int(t0[bos_bar])}"}))
            elif trend < 0 and c[j - 1] > o[j - 1] and c[j] < o[j] and h[j] >= h[j - 1] and c[j] < l[j - 1] and h[j] >= lvl:
                out.append(sig(b, j, -1, prot + TICK, "XP01_SHORT", info={"group": f"XP01S{int(t0[bos_bar])}"}))
        # structure on this close
        cj = c[j]
        if trend > 0 and cj < prot:                                      # the low before the break closed below
            k = prot_bar + int(np.argmax(h[prot_bar:j + 1]))
            lvl, lvl_bar = prot, prot_bar
            trend, nb, prot, prot_bar, bos_bar = -1, 1, float(h[k]), k, j
            cand_v, cand_b = _pivot_beyond(pl_bars, l, lvl_bar, j - n - 1, lvl, -1)
        elif trend < 0 and cj > prot:
            k = prot_bar + int(np.argmin(l[prot_bar:j + 1]))
            lvl, lvl_bar = prot, prot_bar
            trend, nb, prot, prot_bar, bos_bar = 1, 1, float(l[k]), k, j
            cand_v, cand_b = _pivot_beyond(ph_bars, h, lvl_bar, j - n - 1, lvl, 1)
        elif trend > 0 and cand_b >= 0 and cj > cand_v:                  # a higher high broken
            k = cand_b + int(np.argmin(l[cand_b:j + 1]))
            lvl, lvl_bar = cand_v, cand_b
            nb, prot, prot_bar, bos_bar = nb + 1, float(l[k]), k, j
            cand_v, cand_b = np.nan, -1
        elif trend < 0 and cand_b >= 0 and cj < cand_v:                  # a lower low broken
            k = cand_b + int(np.argmax(h[cand_b:j + 1]))
            lvl, lvl_bar = cand_v, cand_b
            nb, prot, prot_bar, bos_bar = nb + 1, float(h[k]), k, j
            cand_v, cand_b = np.nan, -1
        elif trend == 0:
            if last_h is not None and cj > last_h[0]:
                k = last_h[1] + int(np.argmin(l[last_h[1]:j + 1]))
                trend, nb, lvl, lvl_bar, prot, prot_bar, bos_bar = 1, 1, last_h[0], last_h[1], float(l[k]), k, j
            elif last_l is not None and cj < last_l[0]:
                k = last_l[1] + int(np.argmax(h[last_l[1]:j + 1]))
                trend, nb, lvl, lvl_bar, prot, prot_bar, bos_bar = -1, 1, last_l[0], last_l[1], float(h[k]), k, j
        # the swing confirmed by this bar (its pivot is n bars back)
        q = j - n
        if q >= 0:
            if up[q]:
                last_h = (float(h[q]), q)
                if trend > 0 and q > lvl_bar and h[q] > lvl and (cand_b < 0 or h[q] > cand_v):
                    cand_v, cand_b = float(h[q]), q
            if dn[q]:
                last_l = (float(l[q]), q)
                if trend < 0 and q > lvl_bar and l[q] < lvl and (cand_b < 0 or l[q] < cand_v):
                    cand_v, cand_b = float(l[q]), q
    return sorted(out, key=lambda s: (s.k, s.side))


def xp01_x(m, B, p, cache):
    return XExits(target_r=p["rr"], partial_at_r=p["rr1"])


RECORDS.append(dict(
    sid="XP-01", name="Gold 5-minute structure scalp: after the second break of structure, an engulfing candle back between "
    "the broken level and the low (high) before the break; stop past that low (high), half at 1:1 with break-even, the "
    "rest at 1:2",
    fn=xp01, ex=xp01_x, tfs=(5,), limits=Limits(99, False, False), chan="P4 Provider", video="hfogYlXlL2A", strategy=0,
    category="price_action", params={"rr1": 1.0, "rr": 2.0, "swing_n": 2},
    assume=[
        "Swing highs and lows are 2-bar fractals on the 5-minute chart, known 2 bars later; a break is a 5-minute close "
        "beyond the level, both for a break of structure and for the low (high) before it.",
        "Structure: in an uptrend a break of structure is a close above the highest swing high made since the last break; "
        "a close below the low before the last break turns the trend down and is its first break (mirrored for "
        "downtrends); smaller breaks against the trend are pullbacks. A setup needs at least the trend's second break "
        "(his first and second break of structure).",
        "The area is the latest break's: from the broken swing high down to the lowest low between it and the breaking "
        "candle (mirrored for shorts); it holds until a close below that low.",
        "The return: the engulfing candle's low reaches the broken level or below (its high at or above it for a short); "
        "the engulfing pair is after the breaking candle and in one gold day; one trade per area.",
        "Engulfing is his definition with the wicks: the green candle's low at or below the red candle's low and its close "
        "above the red candle's high (mirrored).",
        "'At once' is a market order at the next candle's open after the engulfing candle closes.",
        "The stop is one tick ($0.01) beyond the low (high) before the break.",
        "The rest's target is 1:2 (his live trade and the title; 1:1.5 and 1:3 are only mentioned as options).",
        "No session, trade cap or time exit is stated: any time of the gold day, one position at a time, no daily cap; "
        "the book is flat at 16:55 New York.",
    ]))
