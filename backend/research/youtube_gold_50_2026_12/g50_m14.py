"""YouTube 50 (gold), 5 Dec 2026 - scalping strategy XS-20. Each block codes one video's rules (read/<video>.json); the
numbers the video states are the record's params (the defaults the app shows), the A rules are in its `assume` list.
Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, PIP, T, XExits, _cached, _cci, sig
from yt_engine import Limits

RECORDS = []


# === XS-20  Street Scalper: 1-minute CCI (20) cross of +100 (-100) at market, a 10-pip hard stop, then a 2 x ATR (14)
#     trailing stop; New York open / London overlap only (video H2QLMvoZM5w, strategy 0) ============================

def xs20(m, B, p, cache):
    b = B[1]
    c = b.c
    N = len(c)
    cci = _cached(cache, ("g50_xs20_cci", p["cci_n"]), lambda: _cci(b, p["cci_n"]))
    prev = np.r_[np.nan, cci[:-1]]
    ny = np.asarray(b.ny0, np.int64)
    same_next = np.r_[b.day[1:] == b.day[:-1], False]      # an order after bar j needs a next bar on the same gold day
    win = (ny >= p["from"]) & (ny < p["to"])
    lvl = p["level"]
    with np.errstate(invalid="ignore"):
        up = (prev <= lvl) & (cci > lvl) & win & same_next
        dn = (prev >= -lvl) & (cci < -lvl) & win & same_next
    dist = p["stop_pips"] * PIP
    out = []
    for side, flags in ((1, up), (-1, dn)):
        for j in np.flatnonzero(flags):
            j = int(j)
            out.append(sig(b, j, side, float(c[j]) - side * dist, "XS20_" + ("LONG" if side > 0 else "SHORT"),
                           info={"stop_dist": dist}))
    return sorted(out, key=lambda s: (s.k, s.side))


def xs20_x(m, B, p, cache):
    b = B[1]
    atr = _cached(cache, ("g50_xs20_atr", p["atr_n"]), lambda: I.atr(b, p["atr_n"]))
    return XExits(target_r=None, trail=("chand", b, atr, p["atr_mult"], "high"))


RECORDS.append(dict(
    sid="XS-20", name="Gold 1-minute CCI (20) cross of +100 (-100) at market, 10-pip hard stop, then a 2 x ATR (14) trailing "
    "stop; New York open and London overlap only",
    fn=xs20, ex=xs20_x, tfs=(1,), limits=Limits(99, False, False), chan="Street Scalper", video="H2QLMvoZM5w", strategy=0,
    category="scalping",
    params={"cci_n": 20, "level": 100, "stop_pips": 10, "atr_n": 14, "atr_mult": 2.0, "from": T(8, 0), "to": T(12, 0)},
    assume=[
        "The video enters 'the exact millisecond' the CCI crosses; with 1-minute bars the cross is read on the bar's close (the previous close's CCI at or under +100, this one above; at or over -100 and below for sells) and the market order fills at the next minute's open.",
        "The sell side is the mirror: the speaker says 'a break below 100', read as the -100 line, the mirror of the +100 buy threshold.",
        "CCI (20) is TradingView's: the typical price (high + low + close) / 3 against its 20-bar average and mean deviation (g50_common._cci).",
        "10 pips is $1.00 (PIP = $0.10, this study's gold pip), placed from the actual fill as the hard stop.",
        "The 2 x ATR (14) trail runs from the entry: after each completed minute the stop moves to the best price since entry minus 2 x ATR (14, Wilder's) of that minute, only when that is tighter than the stop it replaces, so the 10-pip stop holds until the trail overtakes it; there is no fixed target.",
        "Hours: the video names the New York open at 08:00 Eastern and the morning US / London overlap, so signals are taken from 08:00 to 12:00 New York time (the overlap ends when London closes, about noon New York); 'high-impact news releases' are not coded (no news calendar), and the Asian session is never traded.",
        "No trade cap, re-entry or daily rule is stated: one position at a time, any number a day (Limits(99)); what is still open is closed at the gold day's end like every book.",
    ]))
