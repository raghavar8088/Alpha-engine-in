"""A worked example of a list-J stock book (NOT from a video, never on the desk): loaded only when SJ_EXAMPLE=1, to
test the harness and to show the readers the conventions. On each session's five largest gainers at 09:30 (the
sj_morning context), buy the first 5-minute close above the 09:15-09:30 high before 11:00; stop at that range's low;
half at 1R, the rest at 2R; out at 15:10."""

from __future__ import annotations

import sj_lib as L
from sj_lib import T, Limits, XExits, sig, sorted_out


def ex01(m, B, p, cache):
    b = B[5]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        day = cx.get(str(m.date[d]))
        if not day or m.name not in L.ranked(day, "chg0930", 5):   # chg0930 is known at 09:30
            continue
        orr = L.opening_range(b, d, 15)                              # 09:15-09:30 high / low, complete at 09:30
        if orr is None:
            continue
        hi, lo, last = orr
        for j in L.days(b, d):
            if j <= last:
                continue
            if int(b.ist0[j]) + 5 > T(11, 0):
                break
            if b.c[j] > hi:
                if b.c[j] > lo:
                    out.append(sig(b, j, 1, lo, "EX01_TOP5_ORB_LONG"))
                break
    return sorted_out(out)


def ex01_x(m, B, p, cache):
    return XExits(target_r=2.0, partial_at_r=1.0, partial_be=True)


def ex02(m, B, p, cache):
    """A deliberate look-ahead (the harness must flag it): ranks by the 10:30 change, then trades from 09:30."""
    p2 = dict(p)
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    p2["ctx"] = {"sj_morning": {dt: {nm: {**r, "chg0930": r.get("chg1030", float("nan"))} for nm, r in day.items()}
                                for dt, day in cx.items()}}
    return ex01(m, B, p2, cache)


RECORDS = [
    dict(sid="JEX-01", name="Example: top-5 gainers at 09:30, opening-range break, half at 1R, rest 2R", fn=ex01, ex=ex01_x,
         markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="(example)", video="", module="intraday-stocks",
         needs=("sj_morning",)),
    dict(sid="JEX-02", name="Example with a deliberate look-ahead (must fail the check)", fn=ex02, ex=ex01_x,
         markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="(example)", video="", module="intraday-stocks",
         needs=("sj_morning",)),
]
