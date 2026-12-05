"""YouTube 50 (gold), 4 Dec 2026 - scalping, intraday and breakout strategies XS-01, XS-02, XI-01, XB-01 and XB-02
(batch m02). Each block codes one video's rules (read/<video>.json); the numbers the video states are the record's
params (the defaults the app shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new
version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, TICK, XExits, YI, _cached, _last_done, _rows_ny, _swings, sig
from yt_engine import Limits

RECORDS = []

FREE = Limits(99, False, False)      # one position at a time, no daily cap
WARM = 200                           # bars skipped at the start of the data while the indicators settle
GOLD_END = T(16, 55)                 # the book's forced exit (yc_common.GOLD_X): flat by 16:55 New York


# === XS-01  The Trade Meta: the 1-minute EMA 5 / 12 cross on the EMA 200's side with RSI (21) beyond 50, London and
#     New York only, the first four setups of a trending move; stop a few pips past the EMA 12, 1.5R
#     (video SWjnka0EEW8, strategy 0) ================================================================================

XS01_BUFFER_PIPS = 3                 # A: 'a few points' past the EMA 12 = three gold pips ($0.30)
XS01_SESSION = (T(3, 0), T(17, 0))   # A: London's open (03:00 New York) to New York's close (17:00 New York)


def _xs01_arr(b, cache, p):
    key = ("g50_xs01_arr", 1, p["ema_fast"], p["ema_slow"], p["ema_trend"], p["rsi_len"])

    def calc():
        c = np.asarray(b.c, float)
        return I.ema(c, p["ema_fast"]), I.ema(c, p["ema_slow"]), I.ema(c, p["ema_trend"]), I.rsi(c, p["rsi_len"])
    return _cached(cache, key, calc)


def xs01(m, B, p, cache):
    b = B[1]
    c = np.asarray(b.c, float)
    n = len(c)
    if n <= WARM:
        return []
    ef, es, et, r = _xs01_arr(b, cache, p)
    ny = np.asarray(b.ny0, np.int64)
    sess = (ny >= XS01_SESSION[0]) & (ny < XS01_SESSION[1])
    up = np.zeros(n, bool)
    dn = np.zeros(n, bool)
    up[1:] = (ef[1:] > es[1:]) & (ef[:-1] <= es[:-1])          # the EMA 5 crosses above the EMA 12 on this candle
    dn[1:] = (ef[1:] < es[1:]) & (ef[:-1] >= es[:-1])
    side200 = np.sign(c - et)                                   # the close's side of the EMA 200
    longs = up & (side200 > 0) & (r > p["rsi_mid"]) & sess
    shorts = dn & (side200 < 0) & (r < p["rsi_mid"]) & sess
    longs[:WARM] = False
    shorts[:WARM] = False
    # a trending move lasts while the closes stay on one side of the EMA 200; only its first setups are traded
    move = np.cumsum(np.r_[0, (side200[1:] != side200[:-1]).astype(np.int64)])
    buf = XS01_BUFFER_PIPS * PIP
    out, seen = [], {}
    for j in np.flatnonzero(longs | shorts):
        j = int(j)
        side = 1 if longs[j] else -1
        mv = int(move[j])
        if seen.get(mv, 0) >= p["max_per_trend"]:
            continue
        seen[mv] = seen.get(mv, 0) + 1
        stop = float(es[j]) - side * buf                        # a few pips past the EMA 12 at the signal candle
        out.append(sig(b, j, side, stop, "XS01_EMA_CROSS_" + ("LONG" if side > 0 else "SHORT")))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-01", name="Gold 1-minute EMA 5 / 12 cross on the EMA 200's side with RSI (21) beyond 50, London and New "
    "York only, the first four setups of a trending move; stop a few pips past the EMA 12, 1.5R",
    fn=xs01, ex=xs01_x, tfs=(1,), limits=FREE, chan="The Trade Meta", video="SWjnka0EEW8", strategy=0,
    category="scalping",
    params={"ema_fast": 5, "ema_slow": 12, "ema_trend": 200, "rsi_len": 21, "rsi_mid": 50.0, "rr": 1.5,
            "max_per_trend": 4},
    assume=[
        "The EMAs and the RSI are computed on the 1-minute closes (the video does not name the source).",
        "'Price above (below) the EMA 200' is the signal candle's close above (below) the EMA 200.",
        "'A few points' past the EMA 12 is three gold pips, $0.30 (a pip is PIP = $0.10, the common XAUUSD "
        "convention); the video's 4-6 pip stops are on GBPUSD and it says nothing about gold.",
        "The stop is the EMA 12's value at the signal candle's close less (plus) that buffer, and stays there.",
        "The London and New York sessions are 03:00 to 17:00 New York (London opens at 08:00 London time, 03:00 New "
        "York; New York closes at 17:00); the video gives no clock times.",
        "A trending move lasts while the 1-minute closes stay on one side of the EMA 200 (the video's own trend "
        "filter); only its first four setups are signalled, four being the stated maximum of 'two to four trades'.",
        "One position at a time: a setup that comes while a trade is open is not taken (the book holds one position; "
        "the video allows but does not require a second one), and it still counts toward its move's four.",
        "No daily cap beyond that, and no break-even, trail or time exit: the video states none.",
    ]))


# === XS-02  Modern Scalping: the 1-minute dual RSI - RSI 5 out of a dip under 30 (over 70) crossing RSI 21 with both
#     turning that way, RSI 21 beyond 50, on the EMA 21's side with the EMA 9 agreeing and a bullish (bearish) candle or
#     an EMA 9 / 21 cross; stop past the pullback low (above the candle for sells), out on the RSI cross back
#     (video Tibyfrx2s3A, strategy 0) ===============================================================================

def _xs02_arr(b, cache, p):
    key = ("g50_xs02_arr", 1, p["ema_trigger"], p["ema_dir"], p["rsi_fast"], p["rsi_slow"])

    def calc():
        c = np.asarray(b.c, float)
        return (I.ema(c, p["ema_trigger"]), I.ema(c, p["ema_dir"]), I.rsi(c, p["rsi_fast"]),
                I.rsi(c, p["rsi_slow"]))
    return _cached(cache, key, calc)


def xs02(m, B, p, cache):
    b = B[1]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    n = len(c)
    if n <= WARM:
        return []
    e9, e21, r5, r21 = _xs02_arr(b, cache, p)
    above, below = r5 > r21, r5 < r21
    xu = np.zeros(n, bool)
    xd = np.zeros(n, bool)
    xu[1:] = above[1:] & ~above[:-1]                            # RSI 5 crosses up through RSI 21 on this candle
    xd[1:] = below[1:] & ~below[:-1]
    d5 = np.r_[0.0, np.diff(r5)]
    d21 = np.r_[0.0, np.diff(r21)]
    ecu = np.zeros(n, bool)
    ecd = np.zeros(n, bool)
    ecu[1:] = (e9[1:] > e21[1:]) & (e9[:-1] <= e21[:-1])        # the EMA 9 crosses the EMA 21 on this candle
    ecd[1:] = (e9[1:] < e21[1:]) & (e9[:-1] >= e21[:-1])
    cand_l = xu & (d5 > 0) & (d21 > 0) & (r21 > p["rsi_mid"]) & (c > e21) & (e9 > e21) & ((c > o) | ecu)
    cand_s = xd & (d5 < 0) & (d21 < 0) & (r21 < p["rsi_mid"]) & (c < e21) & (e9 < e21) & ((c < o) | ecd)
    cand_l[:WARM] = False
    cand_s[:WARM] = False
    idx = np.arange(n)
    last_above = np.maximum.accumulate(np.where(above, idx, -1))
    last_below = np.maximum.accumulate(np.where(below, idx, -1))
    out = []
    for j in np.flatnonzero(cand_l):
        j = int(j)
        s = int(last_above[j - 1]) + 1          # the stretch with RSI 5 at or under RSI 21 that this cross ends
        if s >= j or not float(r5[s:j].min()) < p["rsi_low"]:
            continue                            # RSI 5 did not rise from a low under 30
        stop = float(l[s:j + 1].min()) - TICK   # under the last low of the structure (the pullback's low)
        out.append(sig(b, j, 1, stop, "XS02_DUAL_RSI_LONG"))
    for j in np.flatnonzero(cand_s):
        j = int(j)
        s = int(last_below[j - 1]) + 1
        if s >= j or not float(r5[s:j].max()) > p["rsi_high"]:
            continue                            # RSI 5 did not fall from above 70
        out.append(sig(b, j, -1, float(h[j]) + TICK, "XS02_DUAL_RSI_SHORT"))   # above the last candle
    return sorted(out, key=lambda s: (s.k, s.side))


def xs02_x(m, B, p, cache):
    b = B[1]
    _, _, r5, r21 = _xs02_arr(b, cache, p)
    return XExits(target_r=None, xbars=b, xlong=r5 < r21, xshort=r5 > r21)   # out when RSI 5 crosses back


RECORDS.append(dict(
    sid="XS-02", name="Gold 1-minute dual RSI: RSI 5 out of a dip under 30 (over 70) crossing RSI 21 beyond 50, on the "
    "EMA 21's side with the EMA 9 agreeing; stop past the pullback low (above the candle for sells), out on the RSI "
    "cross back",
    fn=xs02, ex=xs02_x, tfs=(1,), limits=FREE, chan="Modern Scalping", video="Tibyfrx2s3A", strategy=0,
    category="scalping",
    params={"ema_trigger": 9, "ema_dir": 21, "rsi_fast": 5, "rsi_slow": 21, "rsi_mid": 50.0, "rsi_low": 30.0,
            "rsi_high": 70.0},
    assume=[
        "The EMAs and both RSIs are computed on the 1-minute closes (the video does not name the source).",
        "'RSI 5 starts to rise from the low below 30': RSI 5 went under 30 during the stretch, ended by the cross, in "
        "which it stayed at or under RSI 21 (sells: over 70 while at or above RSI 21); no other lookback is given.",
        "'Both moving up (down)': each RSI is higher (lower) on the cross candle than on the candle before it.",
        "'EMAs in the opposite direction' is read as the EMA 9 on the wrong side of the EMA 21: buys need the EMA 9 "
        "above the EMA 21, sells below it (price on the EMA 21's side is a separate stated rule).",
        "'With a bullish candle or an EMA cross': the cross candle closes above its open, or the EMA 9 crosses the EMA "
        "21 on that same candle; sells mirror it (a bearish candle or the EMA 9 crossing down), as sells mirror buys.",
        "Entry at the close of the RSI cross candle (a market order at the next minute's open), as the video says for "
        "the EMA cross; never inside the candle.",
        "The long stop is one tick under the lowest low of the pullback the cross ends (the candles since RSI 5 fell to "
        "or under RSI 21, the cross candle included); the short stop is one tick above the cross candle's high.",
        "The RSI 5 / RSI 21 cross back is judged on a closed candle and exits at the next minute's open; no fixed "
        "target and no time stop besides the day's end.",
        "The plain EMA 9 / 21 cross (no exit given) is only the confirmation of the RSI signal, not a second setup.",
        "Any time of the gold day, one position at a time, no daily cap: the video states no session and no limit.",
    ]))


# === XI-01  The Moving Average: the 15-minute Heikin Ashi pullback - the 50 MA sloping one way, price comes to the 50
#     and the first no-wick Heikin Ashi candle closes back past it: in at the next open; stop at the 50, target the
#     previous swing just inside its extreme (video ITi9HRzS__E, strategy 0) =========================================

XI01_DIV = (14, 5, 5, 5, 60)         # A: TradingView's RSI Divergence Indicator defaults (RSI 14, pivots 5 / 5, 5-60 apart)
XI01_SWING = 2                       # A: swings are 2-bar fractals
XI01_EPS = 1e-9                      # float tolerance of 'no wick'


def _xi01_arr(b, cache, p):
    def calc():
        c = np.asarray(b.c, float)
        ema = I.ema(c, p["ma_len"])
        ho, _, _, hc = I.ha_ohlc(b)
        bull, bear = I.rsi_divergences(b, *XI01_DIV)
        ph, pl = YI.fractals(b, XI01_SWING)
        return ema, ho, hc, bull, bear, np.flatnonzero(ph), np.flatnonzero(pl)
    return _cached(cache, ("g50_xi01_arr", 15, p["ma_len"]), calc)


def xi01(m, B, p, cache):
    b = B[15]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    n = len(c)
    if n <= WARM:
        return []
    ema, ho, hc, bull, bear, PH, PL = _xi01_arr(b, cache, p)
    tol = XI01_EPS * np.abs(ho)
    out = []
    for side in (1, -1):
        if side > 0:
            sig_ok = (hc > ho) & (l >= ho - tol) & (c > ema)    # green Heikin Ashi, no lower wick, closed above the 50
            touch = np.r_[False, (l[1:] <= ema[1:]) & (l[:-1] > ema[:-1])]   # price comes down to the 50
            divs, piv, edge = bear, PH, np.maximum(o, c)[PH]   # bearish divergences warn against a long
        else:
            sig_ok = (hc < ho) & (h <= ho + tol) & (c < ema)
            touch = np.r_[False, (h[1:] >= ema[1:]) & (h[:-1] < ema[:-1])]
            divs, piv, edge = bull, PL, np.minimum(o, c)[PL]
        tch = np.flatnonzero(touch)
        dv_i = np.asarray([x[0] for x in divs], np.int64)
        dv_k = np.asarray([x[1] for x in divs], np.int64)
        prev_q = -1
        for q in np.flatnonzero(sig_ok):
            q = int(q)
            a = int(np.searchsorted(tch, prev_q, "right"))     # the first touch since the previous no-wick candle
            prev_q = q
            if a >= len(tch) or tch[a] > q or q < WARM:
                continue                                        # not the first no-wick candle after a touch
            if not (ema[q] - ema[q - 1]) * side > 0:
                continue                                        # the 50 is not sloping the trade's way
            t_prev = int(tch[a - 1]) if a > 0 else -1           # the previous visit to the 50: the leg starts there
            lo = int(np.searchsorted(dv_i, t_prev, "right"))
            hi = int(np.searchsorted(dv_i, q, "right"))
            if hi > lo and bool(np.any(dv_k[lo:hi] <= q)):
                continue                                        # a divergence against the trade beforehand
            cnt = int(np.searchsorted(piv, q - XI01_SWING, "right"))   # swings confirmed by this candle
            beyond = np.flatnonzero((edge[:cnt] - c[q]) * side > 0)
            if not len(beyond):
                continue                                        # no previous swing beyond the price to target
            out.append(sig(b, q, side, float(ema[q]), "XI01_HA_REJECT_" + ("LONG" if side > 0 else "SHORT"),
                           target_px=float(edge[beyond[-1]])))
    return sorted(out, key=lambda s: (s.k, s.side))


def xi01_x(m, B, p, cache):
    return XExits(target_r=None)                                # the target is the swing (target_px)


RECORDS.append(dict(
    sid="XI-01", name="Gold 15-minute Heikin Ashi pullback: the EMA 50 sloping, price comes to the 50 and the first "
    "no-wick candle closes back past it, in at the next open; stop at the 50, target the previous swing",
    fn=xi01, ex=xi01_x, tfs=(15,), limits=FREE, chan="The Moving Average", video="ITi9HRzS__E", strategy=0,
    category="intraday",
    params={"ma_len": 50},
    assume=[
        "The 50 MA is the EMA 50 of the normal 15-minute closes (the video allows exponential or smoothed; the stop is "
        "placed on normal candles).",
        "'The line is going down (up)': the EMA 50 is lower (higher) at the signal candle than one candle earlier.",
        "'Price comes to the 50': a 15-minute high reaching the EMA 50 from below (for longs a low reaching it from "
        "above). The trade is the first Heikin Ashi candle after that touch in the trade's colour, with no wick on the "
        "side against the trade, whose normal close is back on the trend side of the EMA 50 (the rejection); any "
        "later no-wick candle needs a new touch.",
        "Heikin Ashi candles are the standard ones built from the 15-minute candles; 'no wick' means no upper wick on "
        "a red candle (no lower wick on a green one), exactly, with no tolerance beyond float rounding.",
        "'Candles getting smaller' before the no-wick candle is read as a description, not a separate condition.",
        "'No big divergence beforehand': no regular RSI (14) divergence against the trade from TradingView's RSI "
        "Divergence Indicator with its defaults (pivots of 5 bars each side, 5 to 60 bars apart) whose later pivot "
        "lies after the previous touch of the 50 and is confirmed by the signal candle.",
        "The stop is the EMA 50's value at the signal candle's close, fixed for the trade, with no buffer.",
        "The target is the most recent confirmed swing low (high for longs; 2-bar fractals) beyond the signal close, "
        "placed at that candle's body edge ('where the price crossed the most, not the absolute edge'); no such "
        "swing, no trade.",
        "The optional 80-90% partial with a trail ('if you feel really confident') is not used: the whole position "
        "exits at the target, as in 'set your trade and leave it'.",
        "Any time of the gold day, one position at a time, no daily cap: the video states no session and no limit.",
    ]))


# === XB-01  EZ Forex: the 15-minute break of structure (the last Williams fractal swing) either way, in on the next
#     candle; 10-pip stop, 20-pip target (1:2), in again after a stop while the structure holds
#     (video 9-bbMUHqGBs, strategy 0) =================================================================================

XB01_FRACTAL = 2                     # A: Williams fractals, TradingView's default of 2 bars each side


def _xb01_breaks(b, cache):
    """Per 15-minute candle: +1 when it is the first close above the last confirmed swing high, -1 the first close
    below the last confirmed swing low, 0 otherwise (a candle doing both is left out)."""
    def calc():
        hv, hi, lv, li, _, _ = _swings(b, cache, 15, XB01_FRACTAL)
        c = np.asarray(b.c, float).tolist()
        hv, lv, hi, li = hv.tolist(), lv.tolist(), hi.tolist(), li.tolist()
        brk = np.zeros(len(c), np.int8)
        used_h = used_l = -1
        for j in range(len(c)):
            up = hi[j] >= 0 and hi[j] != used_h and c[j] > hv[j]
            dn = li[j] >= 0 and li[j] != used_l and c[j] < lv[j]
            if up:
                used_h = hi[j]
            if dn:
                used_l = li[j]
            if up != dn:
                brk[j] = 1 if up else -1
        return brk
    return _cached(cache, ("g50_xb01_brk", 15, XB01_FRACTAL), calc)


def _k_end_rows(m, cache):
    """Per gold day the row by which the book is flat (yt_engine.forced_exit_rows at 16:55 New York, with
    yc_run.live_k_end: a last day without such a row yet ends at its last row); -1 if none."""
    def calc():
        ok = np.asarray(m.ny, np.int64) <= GOLD_END
        out = np.full(m.n_days, -1, np.int64)
        for d in range(m.n_days):
            a, z = int(m.d0[d]), int(m.d1[d])
            idx = np.flatnonzero(ok[a:z])
            if len(idx):
                out[d] = a + int(idx[-1])
        if m.n_days and out[m.n_days - 1] < 0:
            out[m.n_days - 1] = int(m.d1[m.n_days - 1]) - 1
        return out
    return _cached(cache, ("g50_m02_kend",), calc)


def _xb01_exit(m, k0, ke, side, stop_dist, rr):
    """(exit row, 'stop' / 'target' / 'time') of a market order filled at row k0 with its stop stop_dist from the fill
    and its target rr times the risk, walked as yc_engine.XEngine walks it: the ask (bid) open plus the slippage, the
    stop and target against the bid (ask), the stop first on a row touching both, out at row ke if neither."""
    cost = m.cost
    px = m.o[k0]
    hf = m.half[k0]
    slip = cost.slip * 1.0 + getattr(cost, "pct_slip", 0.0) * 1.0 * px
    entry = (px + hf + slip) if side > 0 else (px - hf - slip)
    stop = float(entry - side * float(stop_dist))
    risk = (entry - stop) * side
    target = entry + side * rr * risk
    a = k0
    while a <= ke:
        z = min(ke, a + 255)
        hfs = m.half[a:z + 1]
        if side > 0:
            s_hit = (m.l[a:z + 1] - hfs) <= stop
            t_hit = (m.h[a:z + 1] - hfs) >= target
        else:
            s_hit = (m.h[a:z + 1] + hfs) >= stop
            t_hit = (m.l[a:z + 1] + hfs) <= target
        hit = s_hit | t_hit
        if hit.any():
            i = int(np.argmax(hit))
            return a + i, ("stop" if s_hit[i] else "target")
        a = z + 1
    return ke, "time"


def xb01(m, B, p, cache):
    b = B[15]
    brk = _xb01_breaks(b, cache)
    ke_day = _k_end_rows(m, cache)
    o, c = np.asarray(b.o, float), np.asarray(b.c, float)
    i1 = np.asarray(b.i1, np.int64)
    stop_dist = p["target_pips"] / p["rr"] * PIP               # 20 pips at 1:2 -> a 10-pip stop
    out = []
    busy = -1             # the book's trade (replayed as the engine books it) is open through this row
    struct = 0            # the side of the last break of structure
    stopped = None        # (side, row) of the book's last trade when a stop closed it, until its candle closes
    for j in range(len(c)):
        if brk[j]:
            struct = int(brk[j])
        side, kind = int(brk[j]), "BOS"
        if stopped is not None and stopped[1] <= i1[j]:         # this candle holds the stop-out
            ts = stopped[0]
            stopped = None
            if side == 0 and struct == ts and (c[j] - o[j]) * ts > 0:
                side, kind = ts, "REENTRY"                      # closed the trade's way, structure not broken back
        if side == 0:
            continue
        k = int(i1[j])
        out.append(sig(b, j, side, float(c[j]) - side * stop_dist,
                       "XB01_" + kind + "_" + ("LONG" if side > 0 else "SHORT"), info={"stop_dist": stop_dist}))
        ke = int(ke_day[int(b.day[j])])
        if k <= busy or ke < 0 or k >= ke:
            continue                                            # in a trade, or the day is over: the book skips it
        busy, why = _xb01_exit(m, k + 1, ke, side, stop_dist, p["rr"])
        if why == "stop":
            stopped = (side, busy)
    return sorted(out, key=lambda s: (s.k, s.side))


def xb01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])                             # 2 x the 10-pip stop = the 20-pip target


RECORDS.append(dict(
    sid="XB-01", name="Gold 15-minute break of structure (the last Williams fractal) either way, in on the next "
    "candle; 10-pip stop, 20-pip target (1:2), in again after a stop while the structure holds",
    fn=xb01, ex=xb01_x, tfs=(15,), limits=FREE, chan="EZ Forex", video="9-bbMUHqGBs", strategy=0,
    category="breakout",
    params={"target_pips": 20, "rr": 2.0},
    assume=[
        "A pip is PIP = $0.10 (the common XAUUSD convention): the 20-pip target is $2.00 and the 1:2 stop, 10 pips, is "
        "$1.00, both measured from the actual fill.",
        "Swings are Williams fractals with TradingView's default of 2 bars each side on the 15-minute chart, used once "
        "confirmed; the video suggests the fractals but gives no period.",
        "A break of structure is the first 15-minute close beyond the last confirmed swing high (low); a wick does not "
        "count, and each swing is broken once.",
        "All three sessions are traded (the whole gold day): the video lets the trader pick one, names no clock times "
        "and its walkthrough trades Asian, London and New York breaks.",
        "One position at a time: a break that comes while a trade is open is not taken; no daily cap (none stated).",
        "The re-entry follows the book's own trade: after a stop, if the 15-minute candle in which the stop was hit "
        "closed the trade's way and the last break of structure is still that way, the same side is entered at the "
        "next candle's open (the code replays the position with the engine's fills to know it was stopped).",
        "A stop-out candle that closes against the trade gives no re-entry (the video does not say what to do then).",
        "The FXN Asian Range indicator plays no part (the video gives it no rule); no break-even, trail or time exit.",
    ]))


# === XB-02  XAUUSD Global: the Asian box (20:00 to midnight New York) broken by a 1-hour close, an hour back within $5
#     of the edge (or a little through) closing outside again: in at that close; stop $3 past the retest inside the
#     box, target the box height (video ph0fkeIKbm4, strategy 0) ===================================================

XB02_SWING = 2                       # A: the 4-hour structure's swings are 2-bar fractals
XB02_MIN_ROWS = 120                  # A: a box needs at least half of its 240 minutes of data


def xb02(m, B, p, cache):
    b, b4 = B[60], B[240]
    hv, _, lv, _, phv, plv = _swings(b4, cache, 240, XB02_SWING)
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    out = []
    for d in range(m.n_days):
        rows = _rows_ny(m, d, p["box_from"], p["box_to"])
        if rows is None or len(rows) < XB02_MIN_ROWS:
            continue
        top, floor = float(np.max(m.h[rows])), float(np.min(m.l[rows]))
        H = top - floor
        if not H > 0:
            continue
        last = int(rows[-1])
        state, used = 0, 0      # state 0: waiting for a breakout; +1 / -1: a breakout up / down; 2: its trade signalled
        for j in range(int(b.b0[d]), int(b.b1[d])):
            if int(b.i0[j]) <= last:
                continue                                        # the box is complete only after its last minute
            cj = float(c[j])
            if state == 2:
                if floor <= cj <= top:
                    state = 0                                   # back inside: a new breakout may come
                elif (cj - top if used < 0 else floor - cj) > 0:
                    state = -used                               # a close beyond the other edge: a breakout that way
                continue
            if state == 0:
                state = 1 if cj > top else -1 if cj < floor else 0
                continue
            s = state
            edge = top if s > 0 else floor
            if (cj - edge) * s <= 0:                            # a close back inside: the idea is wrong, no trade
                state = -s if (cj - (floor if s > 0 else top)) * -s > 0 else 0
                continue
            if ((float(l[j]) - top) if s > 0 else (floor - float(h[j]))) > p["retest_usd"]:
                continue                                        # this hour did not come back within $5 of the edge
            stop = (min(float(l[j]), top) - p["stop_usd"]) if s > 0 else (max(float(h[j]), floor) + p["stop_usd"])
            if (cj - stop) * s > H:
                continue                                        # a stop bigger than the box: no trade on this hour
            q = _last_done(b4, b, j)
            if q < 0:
                continue
            agree = (hv[q] > phv[q] and lv[q] > plv[q]) if s > 0 else (hv[q] < phv[q] and lv[q] < plv[q])
            if not agree:
                continue                                        # the bigger chart does not agree
            out.append(sig(b, j, s, float(stop), "XB02_BOX_RETEST_" + ("LONG" if s > 0 else "SHORT"),
                           target_px=float(edge + s * H), info={"box_hi": top, "box_lo": floor}))
            state, used = 2, s
    return sorted(out, key=lambda s: (s.k, s.side))


def xb02_x(m, B, p, cache):
    return XExits(target_r=None)                                # the target is the box height (target_px)


RECORDS.append(dict(
    sid="XB-02", name="Gold Asian box (20:00 to midnight New York) broken by a 1-hour close, an hour back within $5 of "
    "the edge closing outside again; stop $3 past the retest inside the box, target the box height",
    fn=xb02, ex=xb02_x, tfs=(60, 240), limits=FREE, chan="XAUUSD Global", video="ph0fkeIKbm4", strategy=0,
    category="breakout",
    params={"box_from": T(20, 0), "box_to": T(24, 0), "retest_usd": 5.0, "stop_usd": 3.0},
    assume=[
        "Only the fully defined time box is coded: the Asian box from 20:00 to midnight New York of the video's first "
        "trade, its high and low from the minutes; the hand-drawn two-touch box and the 4-hour box are left out (no "
        "objective rule for the touches or the lookback).",
        "The breakout and the retest are 1-hour candles of the same gold day after the box (from 00:00 New York); the "
        "setup ends with the gold day, as the book is flat by 16:55 New York.",
        "The news filter is left out: the desk has no news calendar.",
        "'The bigger chart agrees' is read on the 4-hour chart: the last two confirmed 4-hour swings (2-bar fractals) "
        "make a higher high and a higher low for a buy, a lower high and a lower low for a sell.",
        "A 1-hour close back inside the box cancels that breakout; a later close outside it is a new breakout.",
        "'A little through it' is bounded only by the stop-versus-box check; the retest has no expiry within the day "
        "and the first hour that qualifies is traded.",
        "The box check uses the retest hour's close as the entry: a stop farther than the box height skips that hour "
        "and the breakout stays armed for a later retest.",
        "After a trade a new breakout needs a close back inside the box (or beyond its other edge) first; one position "
        "at a time and no daily cap (none stated).",
        "A box needs at least 120 of its 240 minutes of data.",
        "The optional targets (the next big level, the previous day's high or low, a swing trail) are not used: the "
        "measured move is the default the video uses on every trade.",
    ]))
