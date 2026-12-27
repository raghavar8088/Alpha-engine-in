"""R1-037-1 (a call and a put bought together at a fixed time) and R1-053 (rejections at the 15 EMA beyond yesterday's range)."""
import numpy as np

from yt200.kit import strat, T, I, touch_after, swing_low, swing_high, NAN


# ------------------------------------------------------------------------------------------------------ R1-037-1
@strat("R1-037-1", "9:20 buy both call and put, Rs 20 stop, double target", "buy",
       P=dict(maxn=2, at="09:20", late_day="before_exp", late_at="13:30", sl=20.0, tgt_x=1.0),
       notes="No chart is read. At 9:20 the ATM call and the ATM put of this week's expiry are bought together; on the day before the weekly expiry this is done at 13:30 "
             "instead. Each of the two is a trade of its own: it is sold when it has lost 20 rupees or when its price has doubled, and the other one runs on. Whatever is still "
             "held is sold at 15:15. One pair a day.",
       filled="The video's captions are badly garbled; the 20 rupees and the doubling also stand in the channel's written description. The options are picked by price and by "
              "weekday, but the prices for NIFTY are only on the screen (the 72.50 and the 100 to 120 rupees that are spoken belong to Bank Nifty): ATM is used. The later time, "
              "1:30, is said for Wednesday, then the day before the Thursday expiry: here it is the day before the weekly expiry, whatever its weekday. When to sell what is left "
              "is not said: 15:15. Left out, because they cannot be made out: the days to stay away (a flat open and a move of 200 to 300 points are mentioned) and the special "
              "figures for Thursday. The 140 rupees that the description names as a target for the put are left out too.")
def _(D, Q):
    late = (Q["late_day"] == "before_exp" and D.before_exp) or (Q["late_day"] == "wed" and D.wd == 2)
    m = T(Q["late_at"] if late else Q["at"]) - 1
    if not np.isfinite(D.Cf[m]): return []
    return [{"s": s, "m": m, "pstop_pts": float(Q["sl"]), "ptgt_x": float(Q["tgt_x"]), "overlap": True} for s in (1, -1)]


# ------------------------------------------------------------------------------------------------------ R1-053
@strat("R1-053", "Previous-day high/low side, 15 EMA rejection scalp on 5 minutes", "buy",
       P=dict(maxn=3, tf=5, ema_n=15, near=0.0, from_side=False, wait=2, swing_n=1, last="14:30"),
       notes="On 5-minute NIFTY candles with the 15 EMA. Above yesterday's high only calls are bought, below yesterday's low only puts, in between nothing. For the call a green "
             "candle touches the EMA and closes above it; when NIFTY passes that candle's high within the next two candles, the ATM call is bought, with the stop at that "
             "candle's low. The put is the mirror: a red candle touches the EMA and closes below it, and its low breaks; stop at its high. The trade ends when NIFTY touches the "
             "EMA again, at the latest at 15:15; at most three trades a day, entries from 9:20 to 14:30.",
       filled="The video names no option: the ATM option is bought, this week's expiry. The sell side is only described as the opposite, without an example: it is the mirror. How long the break of "
              "the candle's high may take is not said: two candles. There is no fixed target: the trader holds while the price runs clear of the EMA, books when it comes back to "
              "it, and leaves near cost when it hugs the line, so here the next touch of the EMA ends the trade in every case. As the stop lies at the EMA or beyond it, it is "
              "seldom reached first. Of the two stops named, the candle and the last swing low, the candle is used. The hours and three trades a day (the video shows three on one "
              "day) are ours. The trader uses the method mostly on Bank Nifty.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["ema_n"]); PH, PL = D.PH, D.PL
    if not (np.isfinite(PH) and np.isfinite(PL)): return []
    ep = D.ind_prev("ema", tf, Q["ema_n"]); ep = ep[np.isfinite(ep)]
    pc = np.concatenate([[D.PC], B.c[:-1]]); pe = np.concatenate([[ep[-1] if len(ep) else NAN], em[:-1]])   # the candle before
    nr = float(Q["near"])
    with np.errstate(invalid="ignore"):
        up = (B.c > B.o) & (B.l <= em + nr) & (B.c > em) & (B.c > PH)
        dn = (B.c < B.o) & (B.h >= em - nr) & (B.c < em) & (B.c < PL)
        if Q["from_side"]: up &= pc > pe; dn &= pc < pe
    # the EMA of the last candle closed before each minute: touching it again ends the trade
    j_of = np.searchsorted(B.e, np.arange(375) - 1, side="right") - 1
    emq = np.where(j_of >= 0, em[np.maximum(j_of, 0)], np.nan)
    with np.errstate(invalid="ignore"):
        ex_c = D.L <= emq; ex_p = D.H >= emq
    last = T(Q["last"]); t_from = T("09:20"); out = []
    for j in range(B.n):
        e = int(B.e[j])
        if e >= last: break
        for s, ok in ((1, up[j]), (-1, dn[j])):
            if not ok: continue
            trig = float(B.h[j] if s > 0 else B.l[j])
            m = touch_after(D, trig, s, max(e, t_from - 1), min(last, e + Q["wait"] * tf))
            if m is None: continue
            n = int(Q["swing_n"]); stop = swing_low(B, j, n) if s > 0 else swing_high(B, j, n)
            sg = (ex_c if s > 0 else ex_p).copy(); sg[: m + 1] = False
            out.append(I(D, s, m, stop, ref=trig, sig=sg))
    return sorted(out, key=lambda x: x["m"])
