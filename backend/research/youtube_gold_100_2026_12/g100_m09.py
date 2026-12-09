"""YouTube 100 (gold), 6 Dec 2026 - breakout and smc strategies YB-06, YB-07, YM-07. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import PIP, T, XExits, sig, _cached
from yt_engine import Limits

RECORDS = []


def _bar_at(b, d, ny_min):
    """Index of the bar of gold day d that starts at New York minute ny_min, or -1."""
    a, z = int(b.b0[d]), int(b.b1[d])
    hit = np.flatnonzero(np.asarray(b.ny0[a:z]) == ny_min)
    return a + int(hit[0]) if len(hit) else -1


def _bar_vol(m, b, cache, key):
    def calc():
        v = np.asarray(m.vol, float)
        v = np.where(np.isfinite(v) & (v > 0), v, 0.0)
        return np.add.reduceat(v, np.asarray(b.i0, np.int64))
    return _cached(cache, ("g100_yb06_vol", key), calc)


# === YB-06  BrandonTrades: 30-minute opening range at the 09:30 New York open, a close out on above-average volume,
#     stop just inside the broken edge, 1:1 (video 8P9BHSVD_vI, strategy 0) ======================================

def yb06(m, B, p, cache):
    br = B[p["range_min"]]
    b = B[5]
    vol = _bar_vol(m, b, cache, 5)
    o, h, l, c = b.o, b.h, b.l, b.c
    buf = p["stop_buf_pips"] * PIP
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(br, d, p["open_ny"])
        if q < 0:
            continue
        hi, lo = float(br.h[q]), float(br.l[q])
        a, z = int(b.b0[d]), int(b.b1[d])
        for j in range(a, z - 1):
            if not (b.t0[j] >= br.t0[q] + 60 * p["range_min"]):       # the range candle must be complete
                continue
            ny = int(b.ny0[j])
            if ny >= p["last_ny"]:
                break
            if j - a < p["vol_bars"] + 1:
                continue
            avg = float(np.mean(vol[j - p["vol_bars"]:j]))
            if not (avg > 0 and vol[j] > avg):
                continue
            if c[j] > hi and c[j] > o[j] and c[j] > h[j] - 0.5 * (h[j] - l[j] + 1e-12) * 1.0:
                stop = hi - buf
                if stop < c[j]:
                    out.append(sig(b, j, 1, stop, "YB06_LONG"))
                    break
            if c[j] < lo and c[j] < o[j] and c[j] < l[j] + 0.5 * (h[j] - l[j] + 1e-12) * 1.0:
                stop = lo + buf
                if stop > c[j]:
                    out.append(sig(b, j, -1, stop, "YB06_SHORT"))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def yb06_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-06", name="Gold 5-minute close out of the 30-minute opening range (09:30 New York) on above-average volume; stop just inside the broken edge, 1:1",
    fn=yb06, ex=yb06_x, tfs=(5, 30), limits=Limits(99, False, False), chan="BrandonTrades", video="8P9BHSVD_vI", strategy=0,
    category="breakout",
    params={"open_ny": T(9, 30), "range_min": 30, "vol_bars": 20, "stop_buf_pips": 2, "last_ny": T(12, 0), "rr": 1.0},
    assume=["Range length: the video allows 15 or 30 minutes and prefers 30, so the stated preference (30) is the default (option rule).",
            "Entry: the video offers a breakout with confirmation or a retest with no default; the breakout (first stated) is coded.",
            "The video shows S&P futures; the open is taken as 09:30 New York on gold, the same clock window (open_ny).",
            "Confirmation is judged on the 5-minute chart: a candle that closes outside the range, is in the trade's colour and closes in its outer half (a 'solid close, not just a wick'); price 'holding' is read as that close itself; entry is a market order at the next open.",
            "Above-average volume = the candle's volume (a proxy in backtests) over the mean of the previous 20 five-minute candles of the day (the period is not stated).",
            "Stop buffer 'just inside the broken edge' = 2 pips ($0.20) inside the range edge (no number given).",
            "Target: 'at least 1:1, ideally 1.5 to 3R' with discretionary scaling; the first stated, 1:1, is the single fixed target; no scale-out, no stop move.",
            "The 'extremely narrow range' and 'straight into resistance' skips are judgement, not coded; the first qualifying break of the day is taken, no later than 12:00 New York (none stated), and the setup is evaluated once a day, so Limits(99) (no cap stated)."]))


# === YB-07  IRONCLAD TRADING: basic 09:30 New York opening range breakout, limit at the range edge after a close out,
#     stop on the opposite side, 1:2 (video UFjajYgJBHg, strategy 0) ===========================================

def yb07(m, B, p, cache):
    br = B[p["range_min"]]
    b = B[p["entry_tf"]]
    o, h, l, c = b.o, b.h, b.l, b.c
    b1 = B[1]
    out = []
    for d in range(len(b.b0)):
        q = _bar_at(br, d, p["open_ny"])
        if q < 0:
            continue
        hi, lo = float(br.h[q]), float(br.l[q])
        a, z = int(b.b0[d]), int(b.b1[d])
        a1, z1 = int(b1.b0[d]), int(b1.b1[d])
        nyd = np.asarray(b1.ny0[a1:z1])
        late = np.flatnonzero((nyd >= p["cutoff_ny"]) & (nyd < T(17, 0)))     # the gold day starts at 17:00
        expire = int(b1.i1[a1 + int(late[0]) - 1]) if len(late) else int(b1.i1[z1 - 1])
        for j in range(a, z - 1):
            if not (b.t0[j] >= br.t0[q] + 60 * p["range_min"]):
                continue
            if int(b.ny0[j]) + int(b.tf) > p["cutoff_ny"]:
                break
            if c[j] > hi:
                if lo < hi:
                    out.append(sig(b, j, 1, lo, "YB07_LONG", entry_limit=hi, expire_k=expire))
                break
            if c[j] < lo:
                if lo < hi:
                    out.append(sig(b, j, -1, hi, "YB07_SHORT", entry_limit=lo, expire_k=expire))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def yb07_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YB-07", name="Gold 5-minute close out of the 15-minute opening range (09:30 New York): limit at the range edge, stop on the opposite side, 1:2, entries until 10:00",
    fn=yb07, ex=yb07_x, tfs=(1, 5, 15), limits=Limits(99, False, False), chan="IRONCLAD TRADING", video="UFjajYgJBHg", strategy=0,
    category="breakout",
    params={"open_ny": T(9, 30), "range_min": 15, "entry_tf": 5, "cutoff_ny": T(10, 0), "rr": 2.0},
    assume=["Range length: the video's example is a 15-minute candle (and a 10 or 15-minute best on gold); 15 is used (option rule: the worked example).",
            "Risk-reward: 1:2 or 1:3 with no default; the first stated, 1:2, is used.",
            "'Same or lower timeframe' for the closing candle: the 5-minute chart (the video's other timeframe); the first candle that closes outside the range sets the side (once a day).",
            "The limit order is placed when that candle closes (the next minute on), at the broken edge, so it fills when price comes back to the edge; stop on the opposite side of the range, no buffer.",
            "Entry cutoff: the video tests 10:00, 11:00, 12:00 and 13:00 without naming one; the first, 10:00 New York, is used for both the candle that closes outside and the limit (it expires then).",
            "The range candle starts at 09:30 New York (stated); no spread/min-range filter; one setup a day, so Limits(99) (no cap stated)."]))


# === YM-07  JackTrades: 10:00 New York 4-hour candle open, nearest 15-minute FVG tapped, 1-minute inverse FVG entry,
#     stop at the manipulation extreme, 2R (video LOcaRWcc1xI, strategy 0) ======================================

def ym07(m, B, p, cache):
    b1, b15 = B[1], B[15]
    o1, h1, l1, c1 = b1.o, b1.h, b1.l, b1.c
    bull = np.zeros(len(c1), bool)
    bear = np.zeros(len(c1), bool)
    bull[2:] = l1[2:] > h1[:-2]                         # a 1-minute bullish gap (h[k-2], l[k]) is complete at bar k
    bear[2:] = h1[2:] < l1[:-2]                         # a bearish gap (h[k], l[k-2])
    out = []
    for d in range(len(b1.b0)):
        a1, z1 = int(b1.b0[d]), int(b1.b1[d])
        j10 = _bar_at(b1, d, p["open_ny"])
        if j10 < 0:
            continue
        nyd = np.asarray(b1.ny0[a1:z1])
        end = np.flatnonzero((nyd >= p["end_ny"]) & (nyd < T(17, 0)))
        jend = (a1 + int(end[0])) if len(end) else z1
        # the nearest unfilled 15-minute gap among the bars complete at 10:00
        a15 = int(b15.b0[d])
        r10 = int(b1.i0[j10])
        ql = int(np.searchsorted(b15.i1, r10, "left")) - 1
        if ql < a15 + 2:
            continue
        px = float(o1[j10])
        best = None
        for k in range(max(a15 + 2, ql - p["look15_bars"] + 1), ql + 1):
            if b15.l[k] > b15.h[k - 2]:
                glo, ghi = float(b15.h[k - 2]), float(b15.l[k])
            elif b15.h[k] < b15.l[k - 2]:
                glo, ghi = float(b15.h[k]), float(b15.l[k - 2])
            else:
                continue
            if k < ql and np.any((b15.l[k + 1:ql + 1] <= ghi) & (b15.h[k + 1:ql + 1] >= glo)):
                continue                                # already traded into: not a gap left standing
            if glo <= px <= ghi:
                continue
            dist = (glo - px) if glo > px else (px - ghi)
            if best is None or dist <= best[0]:
                best = (dist, glo, ghi, 1 if glo > px else -1)   # gap above price -> manipulation up -> short
        if best is None:
            continue
        _, glo, ghi, up = best
        side = -1 if up > 0 else 1
        # the tap: the first 1-minute bar from 10:00 reaching the gap
        tap = -1
        for j in range(j10, min(jend, z1 - 1)):
            if (side < 0 and h1[j] >= glo) or (side > 0 and l1[j] <= ghi):
                tap = j
                break
        if tap < 0:
            continue
        ext = float(h1[tap]) if side < 0 else float(l1[tap])
        last = -1
        for j in range(tap, min(jend, z1 - 1)):
            ext = max(ext, float(h1[j])) if side < 0 else min(ext, float(l1[j]))
            if last >= 0:
                if side < 0 and c1[j] < h1[last - 2] and j > last:
                    if ext > c1[j]:
                        out.append(sig(b1, j, -1, ext, "YM07_SHORT"))
                    break
                if side > 0 and c1[j] > l1[last - 2] and j > last:
                    if ext < c1[j]:
                        out.append(sig(b1, j, 1, ext, "YM07_LONG"))
                    break
            k = j
            if k >= max(j10 + 2, tap - p["fvg_look_bars"] + 2) and ((side < 0 and bull[k]) or (side > 0 and bear[k])):
                last = k
    return sorted(out, key=lambda s: (s.k, s.side))


def ym07_x(m, B, p, cache):
    return XExits(target_r=p["rr"])


RECORDS.append(dict(
    sid="YM-07", name="Gold 15-minute gap tapped after the 10:00 New York open: 1-minute candle body closes through the last opposite gap, stop at the manipulation extreme, 1:2",
    fn=ym07, ex=ym07_x, tfs=(1, 15), limits=Limits(99, False, False), chan="JackTrades", video="LOcaRWcc1xI", strategy=0,
    category="smc",
    params={"open_ny": T(10, 0), "end_ny": T(14, 0), "look15_bars": 16, "fvg_look_bars": 20, "rr": 2.0},
    assume=["Direction: the video's own rule is 'manipulation up into the nearest 15-minute gap -> short' and its mirror; so a gap above the 10:00 price gives a short, a gap below a long (the undefined 'bias' is not used).",
            "The 4-hour candle opening at 10:00 New York is taken by the clock: the window is 10:00-14:00 New York (4 hours), not a UTC-grid 4-hour bar; no entry after 14:00.",
            "'Nearest 15-minute gap' = the closest to the 10:00 open price among the gaps (any colour) formed in the 16 completed 15-minute candles before 10:00 and not yet traded into; one setup a day, so Limits(99) (no cap stated).",
            "The tap is the first 1-minute candle from 10:00 whose range reaches the gap; the power of three is read as accumulation = the time before the tap, manipulation = the move into the gap, distribution = the entry (no separate accumulation test).",
            "The 'last' opposite 1-minute gap is the most recent one completed from 10:00 within 20 one-minute candles before the tap, or after it; the entry is a candle whose close is beyond that gap's far edge (a body close through it), market order at the next open.",
            "Stop = the manipulation extreme (highest high for a short, lowest low for a long) from the tap to the entry candle, no buffer.",
            "Target: the video offers the accumulation-range bottom, nearby liquidity, about 2R or sometimes 3R; the stated 'typically about 2R' is used (the range bottom is not mechanical); 0.5% risk is sizing, not coded; the change-in-state-of-delivery alternative is not coded."]))
