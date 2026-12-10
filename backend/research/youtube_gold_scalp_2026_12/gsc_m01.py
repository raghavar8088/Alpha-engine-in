"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 1 - strategies GS07-1, GS08-1, GS46-1. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, TICK, XExits, _cached, _swings, sig
from yt_engine import Limits

RECORDS = []


# === GS07-1  CoinSwitch: 1-minute liquidity sweep reversal - a candle takes the previous candle's high (low) and closes
#     back inside it, then a close through that candle's other end; stop past its extreme, 1:1.5
#     (list row 7, video K4ND17DFhAY, strategy 0) =====================================================================

def gs07_1(m, B, p, cache):
    b = B[1]
    h, l, c = b.h.tolist(), b.l.tolist(), b.c.tolist()
    day = np.asarray(b.day).tolist()
    N = len(c)
    out = []
    for side in (1, -1):
        ext = lvl = None                  # the waiting sweep candle: its extreme (the stop side), its other end (the trigger)
        for j in range(1, N):
            if day[j] != day[j - 1]:      # a new gold day: nothing waits over the roll; its first candle has no previous one
                ext = None
                continue
            if ext is not None:
                if (l[j] < ext) if side > 0 else (h[j] > ext):
                    ext = None                                    # the sweep candle's own extreme taken out: void
                elif (c[j] > lvl) if side > 0 else (c[j] < lvl):
                    if j + 1 < N and day[j + 1] == day[j]:        # the order needs a next minute on the same gold day
                        stop = ext - TICK if side > 0 else ext + TICK
                        out.append(sig(b, j, side, float(stop), "GS07_" + ("LONG" if side > 0 else "SHORT"),
                                       info={"sweep_ext": float(ext), "trigger": float(lvl)}))
                    ext = None
            # bar j sweeps the previous candle's low (high) and closes back above (below) it: mark its other end
            if side > 0:
                if l[j] < l[j - 1] and c[j] > l[j - 1]:
                    ext, lvl = l[j], h[j]
            elif h[j] > h[j - 1] and c[j] < h[j - 1]:
                ext, lvl = h[j], l[j]
    return sorted(out, key=lambda s: (s.k, s.side))


def gs07_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS07-1", name="Gold 1-minute liquidity sweep reversal: a candle takes the previous candle's high (low) and closes "
    "back below (above) it, then a close through that candle's low (high); stop past the sweep candle's extreme, 1:1.5",
    fn=gs07_1, ex=gs07_1_x, tfs=(1,), limits=Limits(99, False, False), chan="CoinSwitch", video="K4ND17DFhAY",
    strategy=0, category="scalping",
    params={"rr": 1.5},
    assume=[
        "Option rule: the video always says '1:1.5 1:2' with no default; the first stated is used, so the target is 1.5R "
        "from the actual fill.",
        "Timeframe: the 1-minute chart, as in the video's examples and its 'a trade or so every hour on the 1-minute "
        "chart'; the video also allows the 5-minute chart (mainly for BTC), which is not coded.",
        "The high (low) that is swept is the previous candle's high (low), as in most of the examples: the sweep candle "
        "trades above the previous candle's high and closes back below it (for buys below the previous candle's low and "
        "closes back above it); it may be green or red, as stated.",
        "Sells, like the stated buys, need a 1-minute close beyond the sweep candle's other end (a close below its low); "
        "the video also says 'starts going below', but its sell example waits for the close. Entry at the next minute's "
        "open.",
        "The trigger waits until the sweep candle's own extreme is traded beyond (the setup is then void) or the gold day "
        "ends; the video gives no candle count, so none is set. A newer sweep candle on the same side replaces a waiting "
        "one (the trader marks the latest candle that swept and closed back).",
        "The stop sits one tick beyond the sweep candle's high (low); the video gives no buffer.",
        "No trailing, partial booking or break-even: the video mentions booking part and trailing the stop but gives no "
        "size or rule, so the whole position exits at the 1.5R target or the stop.",
        "The optional higher-timeframe trend filter is not coded: the video calls it optional and states neither its "
        "timeframe nor its trend definition.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a signal "
        "while a trade is open is skipped; any time of the gold day.",
    ]))


# === GS08-1  JSXPRO ID: 5-minute fresh close above EMA 8 and 14 (8 over 14) on the EMA 100 side, next open; stop 2 x
#     ATR (14), TP 1/2/3 ATR with the stop stepped to break-even and TP1, entries 08:00-18:00 WIB
#     (list row 8, video 3xfoErhcSzg, strategy 0) =====================================================================

def _gs08_ind(b, p, cache):
    return _cached(cache, ("gsc_gs08_1_ind", 5, p["ema_fast"], p["ema_mid"], p["ema_trend"], p["atr_n"]),
                   lambda: (I.ema(b.c, p["ema_fast"]), I.ema(b.c, p["ema_mid"]), I.ema(b.c, p["ema_trend"]),
                            I.atr(b, p["atr_n"])))


def gs08_1(m, B, p, cache):
    b = B[5]
    c = b.c
    ef, em, et, atr = _gs08_ind(b, p, cache)
    N = len(c)
    if N < 3:
        return []
    above = (c > ef) & (c > em)
    below = (c < ef) & (c < em)
    prev_above = np.r_[True, above[:-1]]                 # the first candle has no previous close: never a fresh cross
    prev_below = np.r_[True, below[:-1]]
    day = np.asarray(b.day)
    nxt = np.r_[day[1:] == day[:-1], False]             # an order after bar j needs a next bar on the same gold day
    end_utc = ((np.asarray(b.t0, np.int64) // 60) + int(b.tf)) % 1440     # the signal candle's close = the entry minute
    win = (end_utc >= p["from_utc"]) & (end_utc < p["to_utc"])
    a_pip = np.floor(atr / PIP + 0.5) * PIP              # ATR read in whole pips (half up), as the worked example does
    with np.errstate(invalid="ignore"):
        ok = win & nxt & np.isfinite(a_pip) & (a_pip > 0)
        longs = ok & above & ~prev_above & (c > et) & (ef > em)
        shorts = ok & below & ~prev_below & (c < et) & (ef < em)
    out = []
    for side, flags in ((1, longs), (-1, shorts)):
        for j in np.flatnonzero(flags):
            j = int(j)
            dist = float(p["stop_atr"] * a_pip[j])
            out.append(sig(b, j, side, float(c[j]) - side * dist, "GS08_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": dist, "atr": float(a_pip[j])}))
    return sorted(out, key=lambda s: (s.k, s.side))


def gs08_1_x(m, B, p, cache):
    s = float(p["stop_atr"])                             # R = the 2-ATR stop: TP1 0.5R, TP2 1R, TP3 1.5R
    return XExits(target_r=p["tp3_atr"] / s, be_at_r=p["tp1_atr"] / s, lock_at_r=p["tp2_atr"] / s,
                  lock_to_r=p["tp1_atr"] / s)


RECORDS.append(dict(
    sid="GS08-1", name="Gold 5-minute fresh close above EMA 8 and 14 (EMA 8 over 14) on the EMA 100 side, in at the next "
    "open; stop 2 x ATR (14), targets 1/2/3 ATR with the stop stepped to break-even and TP1, entries 08:00-18:00 WIB",
    fn=gs08_1, ex=gs08_1_x, tfs=(5,), limits=Limits(99, False, False), chan="JSXPRO ID", video="3xfoErhcSzg",
    strategy=0, category="scalping",
    params={"ema_fast": 8, "ema_mid": 14, "ema_trend": 100, "atr_n": 14, "stop_atr": 2.0, "tp1_atr": 1.0,
            "tp2_atr": 2.0, "tp3_atr": 3.0, "from_utc": T(1, 0), "to_utc": T(11, 0)},
    assume=[
        "The cross: the signal candle closes above both EMA 8 and EMA 14 after the previous candle's close was not above "
        "both (a fresh cross: 'come down fully, then cross up'), with EMA 8 above EMA 14 at that close; mirrored for "
        "sells. Candles that keep closing above both without a new cross are no entry ('no chase').",
        "Side filter: the plan's stated rule is used - the close above (below) the EMA 100 for buys (sells); the chart "
        "talk about the EMA 100's slope is not a separate rule.",
        "The EMAs are of 5-minute closes (the source is not stated). The ATR is Wilder's ATR (14) of the 5-minute candles, "
        "read on the signal candle and rounded to a whole pip ($0.10, half up), as the worked example reads 0.75 as 8 pips.",
        "Stop 2 x ATR from the actual fill; TP1/TP2/TP3 = 1/2/3 x ATR are 0.5R/1R/1.5R: the stop moves to break-even "
        "once 0.5R is reached and to TP1 (0.5R) once 1R is reached; everything closes at TP3 (1.5R), as in the examples "
        "(the slide's 'at TP3 raise the stop to TP2' never applies, since the trade is closed there).",
        "Stops (the first one and the stepped ones) act on a touch: the examples show the stepped stop acting on a candle "
        "close, but the plan does not say so.",
        "The alternative 'or' stop on a cross back below (above) EMA 8 and 14 is not used: it is never used in the examples.",
        "Session: new entries only when the entry (the signal candle's close, the next candle's open) falls between 08:00 "
        "and 18:00 WIB = 01:00-11:00 UTC (WIB is UTC+7 with no daylight saving, so the UTC clock is used); trades still "
        "open at 11:00 UTC keep their stops and targets (the book is flat by 16:55 New York).",
        "The 'avoid high-impact USD news (NFP, CPI, Fed)' rule cannot be coded (no news calendar); the US session is "
        "left out by the hours.",
        "No maximum number of trades is stated (the examples show three a day): one position at a time, any number a day "
        "(Limits(99)); a signal while a trade is open is skipped. The 0.01 lot per $100 sizing is the desk's, not coded.",
    ]))


# === GS46-1  RSI Pro: 5-minute QQE MOD (RSI 8, smoothing 5) red-to-blue (blue-to-red) on the EMA 50's side, a strong
#     candle closing near its high (low), next open; stop past the last swing, 1:2 (list row 46, video KIzoAvjwTGY,
#     strategy 0) =======================================================================================================

def _pine_cross(pa, pb, a, b) -> bool:
    """Pine ta.cross: a crossed b in either direction between the previous bar (pa, pb) and this one (a, b)."""
    return (a > b and pa <= pb) or (a < b and pa >= pb)


def _qqe(c, rsi_n, sf, factor):
    """Glaz's QQE as kept in Mihkel00's QQE MOD (Pine semantics): (RsiMa, the trailing line TL)."""
    wil = rsi_n * 2 - 1
    rs = I.ema(I.rsi(c, rsi_n), sf)                      # RsiMa = ema(rsi(close, rsiLen), sf)
    atr_rsi = np.r_[0.0, np.abs(np.diff(rs))]            # abs(RsiMa[1] - RsiMa); the first bar has no previous value
    dar = I.ema(I.ema(atr_rsi, wil), wil) * factor       # ema(ema(AtrRsi, wilders), wilders) * factor
    rl, dl = rs.tolist(), dar.tolist()
    n = len(rl)
    lb, sb = [0.0] * n, [0.0] * n
    tl = np.empty(n)
    trend = 1
    for i in range(n):
        nl, ns = rl[i] - dl[i], rl[i] + dl[i]
        if i == 0:
            lb[i], sb[i] = nl, ns
        else:
            lb[i] = max(lb[i - 1], nl) if (rl[i - 1] > lb[i - 1] and rl[i] > lb[i - 1]) else nl
            sb[i] = min(sb[i - 1], ns) if (rl[i - 1] < sb[i - 1] and rl[i] < sb[i - 1]) else ns
            if i >= 2:                                    # shortband[1] / longband[1] have a previous value from bar 2
                if _pine_cross(rl[i - 1], sb[i - 2], rl[i], sb[i - 1]):
                    trend = 1
                elif _pine_cross(lb[i - 2], rl[i - 1], lb[i - 1], rl[i]):
                    trend = -1
        tl[i] = lb[i] if trend == 1 else sb[i]
    return rs, tl


def _gs46_ind(b, p, cache):
    def calc():
        c = b.c
        rs1, tl1 = _qqe(c, p["rsi_n"], p["rsi_sf"], p["qqe_factor"])
        rs2, _ = _qqe(c, p["rsi_n2"], p["rsi_sf2"], p["qqe_factor2"])
        x = tl1 - 50.0
        n = int(p["bb_n"])
        basis = I.sma(x, n)
        sd = np.full(len(x), np.nan)
        if len(x) >= n:
            sd[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).std(axis=1)     # population stdev (Pine)
        upper, lower = basis + p["bb_mult"] * sd, basis - p["bb_mult"] * sd
        with np.errstate(invalid="ignore"):
            blue = (rs2 - 50.0 > p["thresh2"]) & (rs1 - 50.0 > upper)
            red = (rs2 - 50.0 < -p["thresh2"]) & (rs1 - 50.0 < lower)
        col = np.where(blue, 1, np.where(red, -1, 0)).astype(np.int8)
        return col, I.ema(c, p["ema"])
    key = ("gsc_gs46_1_ind", 5, p["rsi_n"], p["rsi_sf"], p["qqe_factor"], p["rsi_n2"], p["rsi_sf2"], p["qqe_factor2"],
           p["thresh2"], p["bb_n"], p["bb_mult"], p["ema"])
    return _cached(cache, key, calc)


def gs46_1(m, B, p, cache):
    b = B[5]
    col, ema = _gs46_ind(b, p, cache)
    sw = _swings(b, cache, "gsc_gs46_1_m5", p["swing_n"])
    hi_v, lo_v = sw[0].tolist(), sw[2].tolist()
    o, h, l, c = b.o.tolist(), b.h.tolist(), b.l.tolist(), b.c.tolist()
    el, cl = ema.tolist(), col.tolist()
    day = np.asarray(b.day).tolist()
    N = len(c)
    body_min, zone = p["body_min"], p["close_zone"]
    out = []
    last = 0                              # the last non-grey colour (+1 blue, -1 red), carried over the whole chart
    armed = 0                             # +1 waiting for the strong bullish candle, -1 the bearish one, 0 none
    for j in range(N):
        if j and day[j] != day[j - 1]:
            armed = 0                     # a setup still waiting at the gold day's end is dropped
        cj = cl[j]
        if cj != 0:
            if last == -cj:
                armed = cj                # the first blue (red) bar since the last red (blue) one
            last = cj
        if armed == 0:
            continue
        side = armed
        if cj != side or not ((c[j] > el[j]) if side > 0 else (c[j] < el[j])):
            armed = 0                     # the bars must stay blue (red) and the close above (below) the EMA 50
            continue
        rg = h[j] - l[j]
        if not rg > 0:
            continue
        bd = (c[j] - o[j]) * side
        near = (h[j] - c[j]) if side > 0 else (c[j] - l[j])
        if bd < body_min * rg or near > zone * rg:
            continue                      # not a strong candle of the trade's colour closing near its high (low)
        sv = lo_v[j] if side > 0 else hi_v[j]
        if not np.isfinite(sv) or ((sv >= c[j]) if side > 0 else (sv <= c[j])):
            continue                      # no confirmed swing beyond the close to put the stop behind
        if not (j + 1 < N and day[j + 1] == day[j]):
            continue
        stop = sv - TICK if side > 0 else sv + TICK
        out.append(sig(b, j, side, float(stop), "GS46_" + ("LONG" if side > 0 else "SHORT")))
        armed = 0                         # one entry per colour change
    return sorted(out, key=lambda s: (s.k, s.side))


def gs46_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="GS46-1", name="Gold 5-minute QQE MOD (RSI 8, smoothing 5) red to blue (blue to red) on the EMA 50's side, then "
    "a strong candle closing near its high (low), in at the next open; stop past the most recent swing, 1:2",
    fn=gs46_1, ex=gs46_1_x, tfs=(5,), limits=Limits(99, False, False), chan="RSI Pro", video="KIzoAvjwTGY",
    strategy=0, category="scalping",
    params={"rsi_n": 8, "rsi_sf": 5, "qqe_factor": 3.0, "rsi_n2": 6, "rsi_sf2": 5, "qqe_factor2": 1.61, "thresh2": 3.0,
            "bb_n": 50, "bb_mult": 0.35, "ema": 50, "rr": 2.0, "swing_n": 2, "body_min": 0.5, "close_zone": 1 / 3},
    assume=[
        "QQE MOD is computed as Mihkel00's TradingView script, which keeps Glaz's QQE: RsiMa = EMA (smoothing) of the "
        "Wilder RSI of closes; the band width is the EMA (2 x RSI length - 1) of the EMA (same length) of the bar-to-bar "
        "change of RsiMa, times the factor (a double EMA of the RSI change; one published port smooths once); the "
        "trailing line follows the long / short band flip; Bollinger (50, 0.35, population deviation) on that line - 50. "
        "Blue = the second QQE's RsiMa - 50 above 3 and the first's RsiMa - 50 above the upper band; red mirrored; else grey.",
        "The video's 'RSI length 8, RSI smoothing 5' is applied to the first (primary) QQE's inputs (factor 3); the "
        "second QQE keeps its defaults (RSI 6, smoothing 5, factor 1.61, threshold 3): the script has two RSI Length "
        "inputs and the video does not say which one it changed.",
        "'Changes from red to blue' = the first blue bar since the last red bar (grey bars between them allowed); the "
        "indicator runs on the continuous 5-minute chart; one entry per colour change. Sells mirror it (blue to red).",
        "'Price above the EMA 50' = the 5-minute close above the EMA 50 of closes (below for sells).",
        "The strong candle may be the colour-change bar itself or a later bar while every bar since the change stays "
        "blue (red) and closes above (below) the EMA 50; a grey or opposite bar or a close on the wrong side ends the "
        "setup, and a setup still waiting at the gold day's end is dropped. Entry at the next candle's open.",
        "A strong bullish candle ('long body, closes near its high') is a green candle whose body is at least half of its "
        "range (the 50% body rule of g50_m03's XS-05) and whose close lies in the top third of its range; mirrored for "
        "sells (a red candle closing in the bottom third).",
        "The stop is one tick beyond the most recent confirmed swing low (high), a 2-bar fractal known two bars after it; "
        "a strong candle with no confirmed swing low below its close (high above it) is no entry and the setup waits for "
        "the next strong candle.",
        "Not coded, as the video does not quantify them: a major support / resistance too close to the entry (not enough "
        "room to the target), a stop too wide for the risk limit, price repeatedly crossing the EMA 50 or moving "
        "sideways, QQE MOD flipping between blue and red, and a very large candle far from the EMA 50.",
        "No session, trade cap or loss limit is stated: one position at a time, any number a day (Limits(99)); a signal "
        "while a trade is open is skipped.",
    ]))
