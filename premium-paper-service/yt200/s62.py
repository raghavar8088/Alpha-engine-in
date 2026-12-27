"""R1-080 (puts) and R1-111 (calls): on 1 minute, the sweep of the level where a sudden move began, then a strong candle back."""
import math

from yt200.kit import strat, I


_fin = math.isfinite


def _exp_sweep(D, Q, own):
    """The sweep of a point of expansion, written for the buy side (s = 1); the sell side mirrors it.
    Expansion: candles in a row with no red one among them that together cover exp_x times the average high-low of the `base`
    candles before them (one big candle is enough). The level is the low they started from.
    Sweep: the first candle that trades below the level closes back above it; or it closes below, and the very next candle closes
    back above and wins `rec` of its body back. If neither happens the level is run and dropped.
    Entry: within `wait` candles of the sweep, and before any close below the sweep's low, a strong green candle (body, closing
    wick) that closes above the level; buy when NIFTY trades above its high, dead once the stop level trades first, or when that
    minute ends less than 2 points from the stop.
    own: the candle that completes the sweep may itself be the strong one.
    -> list of (side, minute of the trigger, trigger, stop, far end of the leg)"""
    B = D.bars(Q["tf"]); O, H, L, C, Ee = B.o.tolist(), B.h.tolist(), B.l.tolist(), B.c.tolist(), B.e.tolist()
    MH, ML, MC = D.H.tolist(), D.L.tolist(), D.Cf.tolist(); rg = [h - l for h, l in zip(H, L)]; nb = Q["base"]; out = []
    for s in (1, -1):
        X, Y = (L, H) if s > 0 else (H, L); mx, my = (ML, MH) if s > 0 else (MH, ML)        # X: the level's side, Y: the far side
        near, far = (min, max) if s > 0 else (max, min)
        run = None; act = []; pend = []; arm = []                             # arm: (candle, sweep's extreme, its range, leg start, level)
        for j in range(B.n):
            if not _fin(C[j]): continue
            for lv, a, i in pend:                                             # 1. the last candle closed beyond a level
                if s * (C[j] - lv) > 0 and s * (C[j] - (C[i] + Q["rec"] * (O[i] - C[i]))) >= 0:
                    arm.append((j, near(X[i], X[j]), max(H[i], H[j]) - min(L[i], L[j]), a, lv))
            pend = []; keep = []
            for lv, a in act:                                                 # 2. the first trade beyond a level
                if s * (X[j] - lv) >= 0: keep.append((lv, a))
                elif s * (C[j] - lv) > 0: arm.append((j, X[j], rg[j], a, lv))
                else: pend.append((lv, a, j))
            act = keep
            d = s * (C[j] - O[j]); hit = []
            if arm:                                                           # 3. the strong candle after a sweep
                arm = [u for u in arm if s * (C[j] - u[1]) >= 0 and j - u[0] <= Q["wait"]]
                if rg[j] > 0 and d >= Q["body"] * rg[j] and s * (Y[j] - C[j]) <= Q["wick"] * rg[j]:
                    hit = [u for u in arm if (own or j > u[0]) and s * (C[j] - u[4]) > 0]; arm = [u for u in arm if u not in hit]
            if hit:
                q, ext, swr, a, _ = max(hit, key=lambda u: u[3]); trig = Y[j]; small = rg[j] < Q.get("small", 0.0) * swr
                kill = (near(ext, X[j]) if small else X[j]) - s * Q["buf"]; leg = far(y for y in Y[a: q + 1] if _fin(y))
                for m in range(Ee[j] + 1, 375):
                    if not _fin(mx[m]): continue
                    if s * (mx[m] - kill) <= 0: break                         # the stop level traded first: no trade
                    if s * (my[m] - trig) > 0:
                        if s * (MC[m] - kill) >= 2: out.append((s, m, trig, kill, leg))       # else: back at the stop before it could be bought
                        break
            if d < 0: run = None                                              # 4. expansions: the other colour ends the run
            elif run is None:
                if d > 0: run = [j, X[j], Y[j], False]
            else: run[1], run[2] = near(run[1], X[j]), far(run[2], Y[j])
            if run is not None and not run[3]:
                pre = [r for r in rg[max(0, run[0] - nb): run[0]] if _fin(r)]
                if len(pre) >= min(nb, 10) and s * (run[2] - run[1]) >= Q["exp_x"] * sum(pre) / len(pre):
                    act.append((run[1], run[0])); run[3] = True
    return sorted(out, key=lambda x: x[1])


@strat("R1-080", "1-minute sweep of the high where a sudden fall began, then a strong red candle", "buy",
       P=dict(strike="atm", expiry="near", side="put", maxn=1, t0="09:20", t1="14:30", tx="15:15", tf=1, exp_x=4.0, base=20, rec=1.0,
              body=0.70, wick=0.15, wait=10, buf=2.0, rr_t=None),
       notes="On 1-minute NIFTY a sudden fall, one big red candle or several in a row without a green one, leaves a level at the high it started from. Later NIFTY "
             "must trade above that level and fall back: the first candle to go above it closes below it again, or the very next one does and takes back that "
             "candle's whole body. Then the ATM put of this week is bought when NIFTY trades below the low of a strong red candle (body at least 70% of the "
             "candle). The stop lies 2 NIFTY points above that candle's high, the target is the low of the first fall. One trade a day, bought from 9:20 to "
             "14:30 and out by 15:15.",
       filled="The video names no option: the ATM put is bought. It names no market either (the charts look like gold): NIFTY is used. Only the selling rules are "
              "spelt out, so no call is bought. 'Big compared with the candles before' has no number: the fall must cover at least 4 times the average height of the "
              "20 candles before it. The strong candle must come within 10 candles of the sweep, close below the level and near its own low (lower wick at most "
              "15%); it may be the very candle that fell back. The buffer above it is not given: 2 points. The trader aims at the next liquidity and in the end at "
              "the low of the fall: the low is used. No trade when NIFTY is back within 2 points of the stop at the end of the entry minute. Left out: the safer "
              "entry at an order block and its moved stop, a second way in that the trader adds. The hours and one trade a day are ours.")
def _(D, Q):
    out = []
    for s, m, trig, stop, leg in _exp_sweep(D, Q, True):
        tag = "sweep, then a strong " + ("green" if s > 0 else "red") + " candle"
        if Q["rr_t"] is not None: out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, tag=tag))
        elif s * (leg - trig) > 0: out.append(I(D, s, m, stop, tgt=leg, ref=trig, tag=tag))
    return out


@strat("R1-111", "1-minute sweep of the low where a sudden rise began, then a strong green candle", "buy",
       P=dict(strike="atm", expiry="near", side="call", maxn=1, t0="09:20", t1="14:30", tx="15:15", tf=1, exp_x=4.0, base=20, rec=1.0,
              body=0.70, wick=0.15, wait=10, small=0.5, buf=0.0, r1=1.0, r2=None),
       notes="On 1-minute NIFTY a sudden rise, one big green candle or several in a row without a red one, leaves a level at the low it started from. Later NIFTY must "
             "trade below that level and recover: the first candle to go below it closes above it again, or the very next one does and wins back that candle's "
             "whole body. Then the ATM call of this week is bought when NIFTY trades above the high of the next strong green candle (body at least 70% of the candle, "
             "close near its top). The stop is that candle's low, or the low of the sweep if the green candle is very small; half is sold when the gain equals "
             "the risk, the rest is held to the stop or to 15:15. One trade a day, bought from 9:20 to 14:30.",
       filled="The video names no option: the ATM call is bought. It names no market either (the charts look like gold and Bitcoin): NIFTY is used. Only the buying side "
              "is taught, so no put is bought. Of 1 and 3 minutes the trader calls 1 minute the better one. How big the rise must be is not said: at least 4 times "
              "the average height of the 20 candles before it. The green candle must come within 10 candles of the sweep, with an upper wick of at most 15%; 'very "
              "small' means under half the height of the sweep. No final target is given (the examples ran to 4, 5 and 7 times the risk), so the rest runs on. "
              "For the first gain the trader's advice changes from selling 30% to selling half and leaving the stop in place: the last advice is played. No "
              "trade when NIFTY is back within 2 points of the stop at the end of the entry minute. Left out: the second entry at the order block. The hours "
              "and one trade a day are ours.")
def _(D, Q):
    out = []
    for s, m, trig, stop, _leg in _exp_sweep(D, Q, False):
        R = abs(trig - stop)
        out.append(I(D, s, m, stop, rr=Q["r1"], ref=trig, itgt2=None if Q["r2"] is None else float(trig + s * Q["r2"] * R),
                     tag="sweep, then a strong " + ("green" if s > 0 else "red") + " candle"))
    return out
