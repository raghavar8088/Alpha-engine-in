"""YouTube 50 (gold), 5 Dec 2026 - scalping strategies XS-18..XS-19. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, T, XExits, _cached, sig
from g50_m12 import _uk_minutes
from yt_engine import Limits

RECORDS = []


def _next_ok(b, j) -> bool:
    """An order after bar j needs a next bar on the same gold day."""
    return j + 1 < len(b.c) and b.day[j + 1] == b.day[j]


# === XS-18  ForexMindsHub: 2-minute EMA 21/50 pullback, close back beyond EMA 21 with RSI 14 beyond 50, stop a few
#     points past the candle, 1.5R, London and New York opening hours (video SbfkkAzO-i4, strategy 0) ===============

def xs18(m, B, p, cache):
    b = B[2]
    o, h, l, c = b.o, b.h, b.l, b.c
    N = len(c)
    e1 = _cached(cache, ("g50_xs18_ema", p["ema_f"]), lambda: I.ema(c, p["ema_f"]))
    e2 = _cached(cache, ("g50_xs18_ema", p["ema_s"]), lambda: I.ema(c, p["ema_s"]))
    rs = _cached(cache, ("g50_xs18_rsi", p["rsi_n"]), lambda: I.rsi(c, p["rsi_n"]))
    uk = _cached(cache, ("g50_xs18_uk",), lambda: _uk_minutes(b.t0))
    ny = np.asarray(b.ny0, np.int64)
    lon = (uk >= p["lon_from"]) & (uk < p["lon_from"] + p["lon_len"])
    nyw = (ny >= p["ny_from"] + p["ny_wait"]) & (ny < p["ny_from"] + p["ny_len"])
    inwin = lon | nyw
    buf = p["buf_ticks"] * TICK
    out = []
    pb = 0                                   # +1 / -1: a pullback between the EMAs happened and has not triggered yet
    for j in range(N):
        if j and b.day[j] != b.day[j - 1]:
            pb = 0
        f, s = e1[j], e2[j]
        if not (f == f and s == s):
            pb = 0
            continue
        if f > s:
            if pb < 0:
                pb = 0
            if s < c[j] < f:
                pb = 1                       # closed between the EMAs
            elif c[j] <= s:
                pb = 0                       # went through EMA 50: not a pullback between the two
            elif pb == 1 and c[j] > f and rs[j] > p["rsi_mid"]:
                pb = 0
                if inwin[j] and _next_ok(b, j):
                    stop = float(l[j]) - buf
                    out.append(sig(b, j, 1, stop, "XS18_LONG", info={"stop_dist": float(c[j]) - stop}))
        elif f < s:
            if pb > 0:
                pb = 0
            if f < c[j] < s:
                pb = -1
            elif c[j] >= s:
                pb = 0
            elif pb == -1 and c[j] < f and rs[j] < p["rsi_mid"]:
                pb = 0
                if inwin[j] and _next_ok(b, j):
                    stop = float(h[j]) + buf
                    out.append(sig(b, j, -1, stop, "XS18_SHORT", info={"stop_dist": stop - float(c[j])}))
        else:
            pb = 0
    return sorted(out, key=lambda s_: (s_.k, s_.side))


def xs18_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-18", name="Gold 2-minute EMA 21/50 pullback: close back beyond the EMA 21 with RSI (14) beyond 50, stop one "
    "tick past the candle, 1.5R, first 2.5 hours of London and 3 hours of New York (10 minutes after its open)",
    fn=xs18, ex=xs18_x, tfs=(2,), limits=Limits(99, False, False), chan="ForexMindsHub", video="SbfkkAzO-i4",
    strategy=0, category="scalping",
    params={"ema_f": 21, "ema_s": 50, "rsi_n": 14, "rsi_mid": 50, "rr": 1.5, "buf_ticks": 1,
            "lon_from": T(8, 0), "lon_len": 150, "ny_from": T(8, 0), "ny_wait": 10, "ny_len": 180},
    assume=[
        "'A few points' beyond the candle is never given as a distance in the examples, so the buffer is one tick (0.01) past the signal candle's low (high for sells); the buffer is unstated in the video.",
        "The speaker's Central-time examples are converted by his own words: London opens about 2:00 Central = 08:00 UK, read on the UK clock with UK daylight saving (as XS-17), and New York 7:00 Central = 08:00 on the New York clock (b.ny0); a signal bar counts when it starts inside a window.",
        "For the ranges the examples are used: London 'two and a half hours' is 08:00-10:30 UK, New York 'two and a half to three hours' is 08:00-11:00 (his example ends at 10:00 Central, three hours in), and the '10-15 minutes' wait takes the first stated value, 10 minutes, so New York signals start at 08:10.",
        "'Pulled back between the EMAs' is coded as a bar closing between EMA 50 and EMA 21 while EMA 21 is on the trend side of EMA 50; the trigger is the first later close beyond EMA 21 with RSI 14 beyond 50, and a close through EMA 50 (or a flip of the EMA order) cancels the pending pullback, so each pullback gives at most one signal.",
        "The entry is the next minute's open after the signal candle closes; the target is 1.5 times the distance from the fill to the stop (the video's 'at least 1:1.5'), and the day's pullbacks are not carried across the gold day's roll.",
        "The video's preferences are judgement and not coded: no trading when the EMAs are flat or lack an angle, a first pullback after the EMA cross is preferred, a momentum candle (not wicks at both ends) is preferred, and checking support / resistance and round numbers; break-even at 1R, partials and adding to winners are optional and not coded; with no daily cap or stop rule given the book takes any number of trades a day, one position at a time.",
    ]))


# === XS-19  SimplySafeFx: 5-minute New York-open candle: first close outside its range, stop at the far end, 7R, one
#     trade a session (video 8vKkuh83Ar8, strategy 0) ===========================================================

def xs19(m, B, p, cache):
    b = B[5]
    h, l, c = b.h, b.l, b.c
    N = len(c)
    ny = np.asarray(b.ny0, np.int64)
    out = []
    for d in range(len(b.b0)):
        b0, b1 = int(b.b0[d]), int(b.b1[d])
        if b1 <= b0:
            continue
        w = np.flatnonzero(ny[b0:b1] == p["open_min"])
        if len(w) == 0:
            continue
        k0 = b0 + int(w[0])                   # the opening candle
        hi, lo = float(h[k0]), float(l[k0])
        for j in range(k0 + 1, b1):
            side = 1 if c[j] > hi else (-1 if c[j] < lo else 0)
            if side == 0:
                continue
            if _next_ok(b, j):
                stop = lo if side > 0 else hi
                dist = side * (float(c[j]) - stop)
                if dist > 0:
                    out.append(sig(b, j, side, stop, "XS19_" + ("LONG" if side > 0 else "SHORT"),
                                   info={"stop_dist": dist}))
            break                              # the first close outside is the one trade of the session
    return sorted(out, key=lambda s: (s.k, s.side))


def xs19_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XS-19", name="Gold 5-minute New York-open candle: first close outside its range, stop at the far end, 7R, one "
    "trade a session", fn=xs19, ex=xs19_x, tfs=(5,), limits=Limits(1), chan="SimplySafeFx", video="8vKkuh83Ar8",
    strategy=0, category="scalping", params={"rr": 7.0, "open_min": T(9, 30)},
    assume=[
        "The clock time of the New York open is never said (nor any hint in the chart talk), so the opening candle is the 5-minute bar starting 09:30 New York (the US cash open, as the similar books JR-04 and SCF-01), on the New York clock that follows US daylight saving.",
        "The entry window's length is not stated, so any 5-minute close outside the opening candle's range counts from the bar after it until the gold day's end (the book is flat by 16:55 New York); a wick outside with a close back inside does not count, and the first close outside is the one trade of the session.",
        "The 'preset exit rule' of the top version is never described and is not coded: a position that is neither stopped nor at 7R is closed at the gold day's end, like every book.",
        "The video says the entry is the signal candle's close; the engine fills at the next minute's open, which is that close, and 1R and the 7R target are measured from the signal candle's close to the stop at the opposite end of the opening candle.",
        "The first-close-in-window version is coded (the video's default), not the 'only the very next candle may break' variant; the 2% account risk is sizing, not a rule of the book.",
    ]))
