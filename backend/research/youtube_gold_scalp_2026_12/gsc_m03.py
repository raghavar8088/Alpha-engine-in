"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set 1 - strategy GS01-1 (The Forex Guide's two-part 1-minute
volume spread analysis scalp: the buy side from Part 1, read/2mKEfO85D04.json, the sell side from Part 2,
read/JWmETwP7sx0.json). Each block codes one method's rules; the numbers the videos state are the record's params (the
defaults the app shows), the A rules are in its `assume` list. Version v1: a changed rule or number is a new version,
never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import I, TICK, XExits, _cached, sig
from yt_engine import Limits

RECORDS = []


# === GS01-1  The Forex Guide (Ahmed Umair): 1-minute VSA scalp on the structure's side - a close beyond the last
#     opposite-colour candle starts the pullback, a low-volume momentum close beyond the pullback's biggest-volume candle
#     (sells also under the EMA 5); stop past the pullback extreme, 1:2, break-even at 1:1
#     (list row 1, videos 2mKEfO85D04 + JWmETwP7sx0, strategy 0) =================================================

def _gs01_vol(m, b):
    """Each bar's volume: the sum of its minute rows' volume (the data's own volume, whatever its source)."""
    v = np.asarray(m.vol, float)
    v = np.where(np.isfinite(v), v, 0.0)
    return np.add.reduceat(v, np.asarray(b.i0, np.int64))


def _gs01_fractals(h, l, day, n):
    """Williams fractals of n bars each side inside one gold day: bar i is a swing high when its high is above each of
    the n highs before it and at least each of the n after it (yt_ind.fractals' definition), mirrored for swing lows;
    known at bar i + n. Vectorised, and never across the day roll."""
    N = len(h)
    up = np.ones(N, bool)
    dn = np.ones(N, bool)
    for k in range(1, n + 1):
        same_l = np.r_[np.zeros(k, bool), day[k:] == day[:-k]]
        same_r = np.r_[day[:-k] == day[k:], np.zeros(k, bool)]
        up &= same_l & (h > np.r_[np.full(k, np.inf), h[:-k]]) & same_r & (h >= np.r_[h[k:], np.full(k, np.inf)])
        dn &= same_l & (l < np.r_[np.full(k, -np.inf), l[:-k]]) & same_r & (l <= np.r_[l[k:], np.full(k, -np.inf)])
    return up, dn


def gs01_1(m, B, p, cache):
    b = B[1]
    H, L = np.asarray(b.h, float), np.asarray(b.l, float)
    C, O = np.asarray(b.c, float), np.asarray(b.o, float)
    dayv = np.asarray(b.day, np.int64)
    n = int(p["swing_n"])
    vol_a = _cached(cache, ("gsc_gs01_1_vol", 1), lambda: _gs01_vol(m, b))
    ema_a = _cached(cache, ("gsc_gs01_1_ema", p["ema"]), lambda: I.ema(C, p["ema"]))
    up_a, dn_a = _cached(cache, ("gsc_gs01_1_frac", n), lambda: _gs01_fractals(H, L, dayv, n))
    h, l, c, o = H.tolist(), L.tolist(), C.tolist(), O.tolist()
    vol, ema, up, dn = vol_a.tolist(), ema_a.tolist(), up_a.tolist(), dn_a.tolist()
    body_min, buf = float(p["body_min"]), float(p["stop_buf_usd"])
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        # the 1-minute structure, read inside the gold day
        trend, prot, prot_i, bos = 0, 0.0, -1, -1
        sh_v = sl_v = 0.0
        sh_i = sl_i = -1
        sh_used = sl_used = True
        # the setup of the trend's side: phase 0 = waiting for a pullback, 1 = in a pullback (marked candle not yet
        # broken), 2 = the marked candle's level broken without a trade (waiting for one more candle or a new pullback)
        phase, mk_lvl, mk_vol, rs = 0, 0.0, 0.0, -1
        last_g_low = last_r_high = None      # the last green candle's low, the last red candle's high
        for j in range(a, z):
            q = j - n
            if q >= a:
                if up[q]:
                    sh_v, sh_i, sh_used = h[q], q, False
                if dn[q]:
                    sl_v, sl_i, sl_used = l[q], q, False
            cj = c[j]
            upb = not sh_used and cj > sh_v
            dnb = not sl_used and cj < sl_v
            if upb:
                sh_used = True
            if dnb:
                sl_used = True
            was = trend
            if trend == 1:
                if upb:                                   # a higher high: the deepest point before it is the higher low
                    k = sh_i + int(np.argmin(L[sh_i:j + 1]))
                    prot, prot_i, bos = l[k], k, j
                if cj < prot:                             # the confirmed higher low broken: bearish
                    k = prot_i + int(np.argmax(H[prot_i:j + 1]))
                    trend, prot, prot_i, bos = -1, h[k], k, j
            elif trend == -1:
                if dnb:                                   # a lower low: the highest point before it is the lower high
                    k = sl_i + int(np.argmax(H[sl_i:j + 1]))
                    prot, prot_i, bos = h[k], k, j
                if cj > prot:                             # the confirmed lower high broken: bullish
                    k = prot_i + int(np.argmin(L[prot_i:j + 1]))
                    trend, prot, prot_i, bos = 1, l[k], k, j
            elif upb:
                k = sh_i + int(np.argmin(L[sh_i:j + 1]))
                trend, prot, prot_i, bos = 1, l[k], k, j
            elif dnb:
                k = sl_i + int(np.argmax(H[sl_i:j + 1]))
                trend, prot, prot_i, bos = -1, h[k], k, j
            if trend != was:
                phase = 0                                 # a setup never survives a change of side
            s = trend
            if s != 0:
                newret = (last_g_low is not None and cj < last_g_low) if s > 0 else \
                         (last_r_high is not None and cj > last_r_high)
                cross = phase > 0 and ((cj > mk_lvl) if s > 0 else (cj < mk_lvl))
                fire = False
                if cross:
                    rg = h[j] - l[j]
                    fire = (rg > 0 and (cj - o[j]) * s >= body_min * rg      # a momentum candle of the trade's colour
                            and vol[j] < mk_vol                             # on lower volume than the marked candle
                            and (s > 0 or cj < ema[j]))                     # sells: the EMA 5 broken as well
                if fire:
                    if j + 1 < z:                         # the order needs a next minute on the same gold day
                        a0 = min(bos, rs)
                        if s < 0:
                            e = a0 + int(np.argmin(L[a0:rs + 1]))
                            stop = float(np.max(H[e:j + 1])) + buf
                        else:
                            e = a0 + int(np.argmax(H[a0:rs + 1]))
                            stop = float(np.min(L[e:j + 1])) - buf
                        if (cj - stop) * s > 0:
                            out.append(sig(b, j, s, stop, "GS01_" + ("LONG" if s > 0 else "SHORT"),
                                           info={"mark": mk_lvl, "pullback_start": int(rs)}))
                    phase = 0
                elif phase == 1 and cross:
                    phase = 2                             # broken without a momentum candle or on high volume: no trade
                elif phase == 1:
                    if vol[j] > mk_vol:                   # a bigger volume later in the pullback: watch that candle
                        mk_lvl, mk_vol = (h[j] if s > 0 else l[j]), vol[j]
                elif newret:                              # phase 0 or 2: a new pullback starts with this candle
                    phase, rs = 1, j
                    mk_lvl, mk_vol = (h[j] if s > 0 else l[j]), vol[j]
            if cj > o[j]:
                last_g_low = l[j]
            elif cj < o[j]:
                last_r_high = h[j]
    return sorted(out, key=lambda s: (s.k, s.side))


def gs01_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="GS01-1", name="Gold 1-minute VSA scalp on the 1-minute structure's side: a close beyond the last opposite candle "
    "starts the pullback, a low-volume momentum close beyond its biggest-volume candle (sells also under the EMA 5); "
    "stop past the pullback extreme, 1:2, break-even at 1:1",
    fn=gs01_1, ex=gs01_1_x, tfs=(1,), limits=Limits(99, False, False), chan="The Forex Guide", video="2mKEfO85D04",
    videos=("2mKEfO85D04", "JWmETwP7sx0"), strategy=0, category="scalping",
    params={"rr": 2.0, "be_r": 1.0, "ema": 5, "swing_n": 2, "body_min": 0.5, "stop_buf_usd": TICK},
    assume=[
        "Sides: the buys follow Part 1's reading (2mKEfO85D04) and the sells Part 2's (JWmETwP7sx0); where Part 2 restates "
        "nothing (the stop buffer, the break-even) the sell side uses Part 1's rule mirrored.",
        "Volume is the data's own per-minute volume (m.vol: on the desk Delta's traded XAUTUSD volume; in the research data "
        "Dukascopy's hourly tick volume spread evenly over the hour's minutes, so candles inside one hour tie). The creator "
        "reads the volume of one named chart feed for XAUUSD (the name is garbled in both videos) - a spot-gold feed, "
        "i.e. tick volume - so the candle-to-candle comparison is coded on whatever volume the data has.",
        "Swing points are 2-bar Williams fractals on the 1-minute chart, known 2 bars after the pivot (the videos mark "
        "swings by eye and refer to another series); n = 2 is the common neutral default.",
        "Structure: a close above the last unbroken swing high (below the last unbroken swing low) is a break of "
        "structure; in an uptrend each such break sets the confirmed higher low at the lowest low between that swing high "
        "and the break (mirrored for the confirmed lower high); a close below the confirmed higher low turns the trend "
        "bearish with the lower high at the top made since that low (mirrored), and the day's first break sets the trend.",
        "Every break is by the close (the body), as the videos require for the retracement; a wick through a level counts "
        "for nothing. Buys need the bullish trend and sells the bearish one at the signal candle; a change of trend "
        "cancels a waiting setup.",
        "The structure and the setups are read inside each gold day (17:00-17:00 New York): nothing carries over the "
        "daily roll, and an order needs a next minute on the same day.",
        "A pullback (retracement) starts with the first close below the last green candle's low (sells: above the last "
        "red candle's high) once the previous pullback ended in an entry or a failed break; smaller dips inside a pullback "
        "whose marked candle is still unbroken do not restart it.",
        "The marked candle is the pullback's biggest-volume candle of either colour, counted from its first candle; a "
        "later candle replaces it only with strictly bigger volume and only until a candle closes beyond its high "
        "(sells: low); on a tie the earlier candle stays.",
        "A momentum candle is a candle of the trade's colour whose body is at least half its range (the 'strong body, "
        "small wicks' reading used by XS-05; the videos give no number), which rules out the big-wick candle they reject.",
        "'Low volume' is a volume strictly smaller than the marked candle's (Part 1: 'smaller than the sell candle's'). A "
        "close beyond the level that is not a momentum candle or not on lower volume is no trade, and the next candle "
        "closing beyond the same level that qualifies is the entry (Part 2: 'wait for one more candle'), until a new "
        "pullback starts.",
        "Sells also need the close under the EMA 5 of 1-minute closes (Part 2: it 'should also' be broken); Part 1 calls "
        "the EMA 5 an optional extra with the same results, so buys do not need it.",
        "The stop sits past the pullback's extreme since the move's last extreme: for a sell the highest high since the "
        "lowest low made between the last break of structure and the pullback's start (so a new pullback without a new "
        "break keeps the previous high, as Part 2 says; mirrored under the low for buys, where every entry of one "
        "retracement keeps the same low, as Part 1 says).",
        "The stated 5-7 pip buffer is one tick ($0.01): neither video says how many pips make $1 on gold (their stops of "
        "16-35 pips and Part 1's prices suggest $0.10 pips, but that is never stated), so the study's rule for a 'just "
        "beyond' buffer given in pips applies.",
        "Target 2R from the actual fill and the stop to the entry at 1R (Part 1's compulsory break-even at 1:1; Part 2's "
        "restatement is cut off in its transcript); the optional booking at 1:1 and the runner past 1:2 are not coded.",
        "All hours: Part 1 names the New York session (from 18:00 Pakistan time, 13:00 UTC) only as the best time, and "
        "Part 2 names no session.",
        "No daily cap is stated: Limits(99, False, False), one position at a time (the videos sometimes hold two trades "
        "together; the engine refuses a signal while a trade is open).",
        "Judgement and optional advice are not coded: ranges beyond the structure test, Part 2's caution about selling "
        "into a 15-minute or daily level (level marking is another series), the one example trade Part 2 calls not "
        "recommended (its reason is lost), Part 2's closing tip that gold is mostly bullish, and practising on demo first.",
    ]))
