"""YouTube 50 (gold), 4-5 Dec 2026 - smart-money / ICT strategies. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules are in
its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import TICK, XExits, _daily, sig
from yt_engine import Limits

RECORDS = []


# === XM-01  Bankswithsam: the previous day's high (low) broken, the second 1-minute fair value gap beyond it closed
#     back through; stop at the extreme since the break, 1:2 (video LldTbDYg9JI, strategy 0) ===========================

def xm01(m, B, p, cache):
    b = B[1]
    D = _daily(m, cache)
    o, h, l, c = b.o, b.h, b.l, b.c
    out = []
    for d in range(1, len(D.c)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 5:
            continue
        hi_lvl, lo_lvl = float(D.h[d - 1]), float(D.l[d - 1])
        for side in (-1, 1):
            lvl = hi_lvl if side < 0 else lo_lvl
            broke, ext, gaps = -1, np.nan, []
            for j in range(a, z - 1):                       # z - 1: an order needs a next row in the same day
                if broke < 0:
                    if (side < 0 and h[j] > lvl) or (side > 0 and l[j] < lvl):
                        broke, ext = j, (h[j] if side < 0 else l[j])
                    continue
                ext = max(ext, h[j]) if side < 0 else min(ext, l[j])
                # the gaps already known before this bar's close (a gap is known once its third candle closes)
                hit = None
                for k, (edge, at) in enumerate(gaps):
                    if k >= p["skip_gaps"] and at < j and ((side < 0 and c[j] < edge) or (side > 0 and c[j] > edge)):
                        hit = k
                        break
                if hit is not None:
                    stop = float(ext) + TICK if side < 0 else float(ext) - TICK
                    out.append(sig(b, j, side, stop, "XM01_" + ("SHORT" if side < 0 else "LONG"),
                                   info={"gap": hit + 1, "level": lvl}))
                    break
                if j - 2 >= broke:                          # a three-candle gap formed after the break, wholly beyond the level
                    if side < 0 and l[j] > h[j - 2] and h[j - 2] > lvl:
                        gaps.append((float(h[j - 2]), j))   # a bullish gap above the high; its lower edge
                    elif side > 0 and h[j] < l[j - 2] and l[j - 2] < lvl:
                        gaps.append((float(l[j - 2]), j))   # a bearish gap below the low; its upper edge
    return sorted(out, key=lambda s: (s.k, s.side))


def xm01_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="XM-01", name="Gold previous day's high (low) broken, a 1-minute close back through the second fair value gap "
    "formed beyond it; stop past the high (low) since the break, 1:2",
    fn=xm01, ex=xm01_x, tfs=(1,), limits=Limits(1), chan="Bankswithsam", video="LldTbDYg9JI", strategy=0, category="smc",
    params={"rr": 2.0, "skip_gaps": 1},
    assume=[
        "The daily high and low are the previous gold day's (17:00 to 17:00 New York), as the examples use the last day's candle.",
        "A fair value gap is the standard three-candle gap on the 1-minute chart (the third candle's low above the first "
        "candle's high for a gap up; mirrored); any size counts, since the video gives no minimum.",
        "Gaps are counted in the order they form after the break, only those lying wholly beyond the level; the first is "
        "skipped and the trade is the first close back through any later one ('the next gap it closes below is taken').",
        "'Closes below the fair value gap' means a 1-minute close below the gap's lower edge (above its upper edge for a long).",
        "The stop sits one tick beyond the highest high (lowest low) made since the level broke.",
        "Any time of the gold day; one trade a day, as in every example (the video sets no session and no daily limit).",
    ]))
