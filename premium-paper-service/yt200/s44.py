"""R1-019 R1-023: a call and a put bought together on expiry day at 2 pm, and the next strike beyond yesterday's range with an open-interest check."""
import math

import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, NAN, legs_intent


# ------------------------------------------------------------------------------------------------------ R1-019
@strat("R1-019", "Expiry day after 2 pm: buy ITM call and ITM put together", "buy",
       P=dict(days="exp_only", maxn=1, tx="15:20", at="14:00", itm=50, sl_each=10.0, tgt_x=2.0, tv_max=None),
       notes="Only on the day this week's options expire. At 14:00 the call and the put that each lie 50 points in the money are bought together (with NIFTY near 24000: the 23950 "
             "call and the 24050 put). Both are sold when the pair together is 20 rupees down, that is 10 on each side. Each option is sold at twice its price of 14:00, "
             "and once one of them has doubled the other is sold as well. What is left is sold at 15:20; one trade on the day.",
       filled="50 points in the money is the video's own distance for NIFTY; its example is on FinNifty. The time is 'after 2 pm, or 2:30': 14:00 is used. The trader wants the time "
              "value nearly gone by then but names no figure, so it is not checked, and buying earlier when it is already small is left out. 'Exit if each side has lost "
              "10, or 15' is read as 20 rupees for the pair. One side should at least double, perhaps only by 3:20: hence the exit at 15:20. Also left out: selling at "
              "cost on a quiet day, which has no rule, and the extra lots on the side of a chart breakout, which they judge by eye.")
def _(D, Q):
    m = T(Q["at"]) - 1; S = D.Cf[m]
    if not np.isfinite(S): return []
    atm = D.atm(m); kc, kp = atm - int(Q["itm"]), atm + int(Q["itm"])
    c, p = D.opt(1, kc, 0), D.opt(-1, kp, 0)
    if c is None or p is None: return []
    rc, rp = float(c["cf"][m]), float(p["cf"][m])
    if not (np.isfinite(rc) and np.isfinite(rp) and rc > 0 and rp > 0): return []
    if Q["tv_max"] is not None and (rc - max(S - kc, 0.0) > Q["tv_max"] or rp - max(kp - S, 0.0) > Q["tv_max"]): return []
    x = float(Q["tgt_x"])
    sig = (np.nan_to_num(np.asarray(c["c"], float), nan=-1.0) >= x * rc) | (np.nan_to_num(np.asarray(p["c"], float), nan=-1.0) >= x * rp)
    sig[: m + 1] = False
    return [legs_intent(m, [(1, kc, 1, 0), (-1, kp, 1, 0)], cstop_pts=2.0 * Q["sl_each"], ltgt_pts=[(x - 1) * rc, (x - 1) * rp], sig=sig, tag="call and put in the money")]


# ------------------------------------------------------------------------------------------------------ R1-023
def _slot_of(P_, exp):
    """0 (near) or 1 (next): where the options expiring on exp stand on day P_, or None"""
    return 0 if P_.near == exp else (1 if P_.next == exp else None)


def _oi_last(P_, s, K, exp):
    """a contract's last open interest of day P_ (expiry date exp); NaN if it was not recorded"""
    e = _slot_of(P_, exp); o = P_.opt(s, K, e) if e is not None else None
    return E.last_val(o["oi"], 374) if o is not None else NAN


def _oi_first(P_, s, K, exp):
    """its first open interest of that day"""
    e = _slot_of(P_, exp); o = P_.opt(s, K, e) if e is not None else None
    if o is None: return NAN
    v = np.asarray(o["oi"], float); ok = np.flatnonzero(np.isfinite(v)); return float(v[ok[0]]) if len(ok) else NAN


@strat("R1-023", "Close beyond previous day high/low, next strike break with OI check", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tx="15:15", t_from="09:20", last="14:30", sl=50.0, tp=50.0, oi="both"),
       notes="The level is fixed before the day begins. If yesterday closed above the high of the day before, it is the first strike above yesterday's high that NIFTY did not touch "
             "(high 24108: strike 24150), but only if that strike's calls held more open interest than its puts and both grew yesterday, the calls' more. If yesterday "
             "closed below the low of the day before, it is the first untouched strike below yesterday's low, with the puts ahead in the same way. Today the call of "
             "that strike is bought when NIFTY trades up through it, or the put when NIFTY trades down through it; the stop lies 50 NIFTY points back from the strike "
             "and the target 50 points beyond it. One trade a day from 9:20 to 14:30, out at 15:15; on most days there is no such level.",
       filled="The expiry is not named: this week's, and on the day after an expiry the new week's. What to do when NIFTY opens beyond the strike is not said: the trade waits "
              "until it has come back and crosses again, and so does a cross before 9:20. That a put is better after an open above its strike is called a preference "
              "and is not asked for. Yesterday's growth in open interest is its last value against the last one of the day before, or against yesterday's first value "
              "where that is missing. Open interest is recorded here for ten strikes on each side of the money: a level outside them is not traded. The trader also "
              "looks for shares this way: only NIFTY is traded here. Hours, one trade a day and the exit at 15:15 are ours.")
def _(D, Q):
    P1 = D.prev(1)
    if P1 is None: return []
    _, h1, l1, c1 = D.daily(1); _, h2, l2, _ = D.daily(2)
    if not all(np.isfinite(v) for v in (h1, l1, c1, h2, l2)): return []
    if c1 > h2: s, K = 1, (math.floor(h1 / 50) + 1) * 50
    elif c1 < l2: s, K = -1, (math.ceil(l1 / 50) - 1) * 50
    else: return []
    if Q["oi"] != "none":
        exp = D.near; oc, op_ = _oi_last(P1, 1, K, exp), _oi_last(P1, -1, K, exp)
        mine, other = (oc, op_) if s > 0 else (op_, oc)
        if not (mine > other): return []                               # NaN fails too
        if Q["oi"] == "both":
            P2 = D.prev(2)
            bc = _oi_last(P2, 1, K, exp) if P2 is not None else NAN
            bp = _oi_last(P2, -1, K, exp) if P2 is not None else NAN
            if not np.isfinite(bc): bc = _oi_first(P1, 1, K, exp)
            if not np.isfinite(bp): bp = _oi_first(P1, -1, K, exp)
            dc, dp = oc - bc, op_ - bp
            dm, do = (dc, dp) if s > 0 else (dp, dc)
            if not (dm > 0 and do > 0 and dm > do): return []
    t0, t1 = T(Q["t_from"]), T(Q["last"])
    for m in range(t0, t1 + 1):
        h, l = D.H[m], D.L[m]
        if not (np.isfinite(h) and np.isfinite(l)): continue
        ref = D.open if m == 0 else D.Cf[m - 1]
        if not np.isfinite(ref): continue
        if s * (ref - K) <= 0 and ((h > K) if s > 0 else (l < K)):
            return [I(D, s, m, K - s * Q["sl"], tgt=K + s * Q["tp"], ref=K, K=int(K), e=0, tag="through the marked strike")]
    return []
