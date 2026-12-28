"""Coder 103: R2-313 (call and put of Rs 50 at 9:50 on three weekdays, stop 20 points, target by weekday), R2-315 (3 pm break of the 2:45 to 3:00 range, cheap option on the expiry
day), R2-316 (3 pm scalp out of the 2:55 to 3:00 range on 1-minute candles). R2-314 is left out: the first-hour false break of V14 again."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, skip, T, I, hl, first_break, opt_intent, legs_intent, buy_stop_intent


# ------------------------------------------------------------------------------------------------------ R2-313
@strat("R2-313", "Rs 50 call and put at 9:50 on three weekdays, 20-point stop, target by weekday", "buy",
       P=dict(maxn=1, prem=50.0, lo=35.0, hi=65.0, sl=20.0, tgt=85.0, tgt_thu=145.0),
       notes="Only on Mondays, Tuesdays and Thursdays, and only by the clock: at 9:50 the NIFTY call and the NIFTY put of this week whose premiums are closest to Rs 50 are bought together, one lot each. "
             "Each option has its own stop 20 points under the price paid and its own target: 85 points above it on Monday and Tuesday, 145 points on Thursday. When one side is stopped the other one "
             "stays. What is left is sold at 15:15. One purchase a day.",
       filled="The video retells and tests another channel's plan. 'Rs 50 call and Rs 50 put at 9:50 on Monday, Tuesday and Thursday' makes the same purchase with a stop at the price of Rs 20 and three target "
              "prices in steps: only the exits differ. For Thursday 'up to 185' is said and 145 points are tested: 145 is played. No target of its own is named for Tuesday: the 85 points that the test first sets for every day. 'With VIX on the higher side "
              "the put may be doubled, on the lower side the call' is left out: no level is named, it is optional and the test runs without it. The option nearest to Rs 50 is taken between Rs 35 and "
              "Rs 65; on very nervous days no recorded strike is that cheap and there is no trade. When the video was made the weekly options expired on a Thursday, now on a Tuesday; no reason is given for "
              "the weekdays or for the larger Thursday target, so both are kept as named. The video's own test over about three years ended with a loss overall.")
def _(D, Q):
    m = T("09:50") - 1
    if D.wd not in (0, 1, 3) or D.upto < m: return []
    c, p = (D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"]) for s in (1, -1)); g = Q["tgt_thu"] if D.wd == 3 else Q["tgt"]
    return [legs_intent(m, [(1, c, 1), (-1, p, 1)], lstop_pts=[Q["sl"]] * 2, ltgt_pts=[g] * 2, tag=f"Rs 50 call and put at 9:50, target {g:.0f} points")] if c and p else []


# ------------------------------------------------------------------------------------------------------ R2-315
def _own_range(o, a, b):
    """high and low of an option's own price over minutes a .. b - 1, or None"""
    h, l = o["h"][a:b], o["l"][a:b]
    if not np.isfinite(h).any(): return None
    hi, lo = float(np.nanmax(h)), float(np.nanmin(l)); return (hi, lo) if hi > lo else None


@strat("R2-315", "3 pm break of NIFTY's 2:45 to 3:00 range, Rs 20 to 25 option on expiry day", "buy",
       P=dict(strike="sig", maxn=2, t0="15:01", t1="15:14", tx="15:25", cheap=22.5, least=8.0, most=45.0, back=5, rr_t=2.0),
       notes="NIFTY's high and low from 2:45 to 3:00 pm are marked and the first minute after 3 pm is waited out. The first 1-minute candle after it that closes above the high is the sign for a call, below the "
             "low for a put. On the expiry day the option that costs about Rs 20 to 25 is bought at once; there is no stop and no target, the premium is the risk. On other days the option at the broken level "
             "is bought when its own price is above its high of 2:45 to 3:00 pm (at once, or as soon as it passes it); the stop is its own low of that quarter of an hour, the target twice that risk. If NIFTY "
             "closes back inside the range within five minutes of the break, the option is sold and the other side is bought, once; what is left is sold at 15:25.",
       filled="It is taught for the expiry day, but as no chart of one was at hand the video shows ordinary days, with a 24400 put (bought above 224, stop 212, target 12 to 24 points): on such days it is played "
              "like that example. Whether a touch or a close is a break is not said: a 1-minute close. With strikes 50 points apart the option nearest to Rs 22.50 is taken, between Rs 8 and Rs 45. Of the two "
              "targets named, 1 and 2 times the risk, the larger one is played. 'If it turns within five minutes, change your direction at once' is read as a 1-minute close back inside the range; on "
              "ordinary days this second trade buys the option at the money with a NIFTY stop just beyond the failed break (10 to 40 points) and a target of twice that, both ours. The last entry (15:14) "
              "and the selling time (15:25) are not told. The quicker range of the last five minutes, which the trader finds choppy, is left out, and so is the advice to risk 1 to 2% of the capital: one lot is bought.")
def _(D, Q):
    hi, lo = hl(D, "14:45", "15:00"); b = first_break(D, hi, lo, "15:01", "15:14")                   # 15:01: the candle after the first minute
    if b is None: return []
    s, m = b; lv = hi if s > 0 else lo; end = min(D.upto, T("15:14")); sig = np.zeros(375, bool); out = []
    q = next((x for x in range(m + 1, min(m + int(Q["back"]), end) + 1) if s * (D.C[x] - lv) < 0), None)                       # closed back inside the range
    turn = [x for x in (q, q + 1) if x <= end] if q is not None else []       # the minute after it too: an order filled in minute q can only be sold after the next one
    if q is not None: sig[q:] = True
    say, back = "2:45 to 3:00 range broken", "break failed, other side"
    if D.is_exp:
        for w, x, kw in [(s, m, dict(sig=sig, tag=say + ", cheap option"))] + [(-s, x, dict(oco="turn", tag=back)) for x in turn]:
            K = D.by_premium(w, x, Q["cheap"], 0, Q["least"], Q["most"])
            if K: out.append(opt_intent(w, x, K, 0, **kw))
        return out
    K = D.atm(m, lv); o = D.opt(s, K, 0); r = _own_range(o, T("14:45"), T("15:00")) if o is not None else None
    if r is not None and np.isfinite(o["cf"][m]):
        up, px = round(r[0] + .05, 2), float(o["cf"][m]); goal = lambda e: round(e + Q["rr_t"] * (e - r[1]), 2)
        if px >= up: out.append(opt_intent(s, m, K, 0, stop=r[1], tgt=goal(px), sig=sig, tag=say))                             # above its own high already: bought now
        else: out.append(buy_stop_intent(s, m, K, 0, up, "15:15", stop=r[1], tgt=goal(up), sig=sig, tag=say))
    for x in turn:
        a = T("15:00"); ext = float(np.nanmax(D.H[a:x + 1]) if s > 0 else np.nanmin(D.L[a:x + 1]))
        out.append(I(D, -s, x, P.stop_by(D, -s, x, ext), rr=Q["rr_t"], K=D.atm(x), e=0, oco="turn", tag=back))
    return out


# ------------------------------------------------------------------------------------------------------ R2-316
@strat("R2-316", "3 pm scalp: 1-minute close out of the 2:55 to 3:00 range, 10 points", "buy",
       P=dict(strike="itm1", maxn=1, t0="15:00", t1="15:14", tx="15:29", hold=15, sl=10.0, tp=10.0),
       notes="On 1-minute NIFTY candles the high and low of the five minutes from 2:55 to 3:00 pm are marked. From 3 pm the first candle that closes above the range buys the call one strike in the money, the "
             "first that closes below it the put. The stop is 10 points on the option, or a 1-minute close beyond the other end of the range if that comes first; the target is 10 points too. The trade is over "
             "after 15 minutes at the latest. Every weekday, one trade a day; if no candle closes outside the range there is none.",
       filled="Nearly everything is told. Of '8 to 10 points' for the stop and the target 10 is played for both; 1:2 is allowed to those who want more, but the final word is 1:1. The other end of the range is "
              "their stop on the chart, the points on the option their stop in practice: both are used. 'Leave as soon as the momentum breaks' has no measure and is left out. Until when a break is taken is not "
              "said: up to 15:14, the last minute of NIFTY's own prices on many days. They leave out a day that is sideways after 3 pm: here that is a day without a close outside the range. No second trade "
              "after a stop is mentioned. The method is meant for every index; NIFTY is played.")
def _(D, Q):
    hi, lo = hl(D, "14:55", "15:00"); b = first_break(D, hi, lo, "15:00", "15:14")
    if b is None: return []
    s, m = b
    with np.errstate(invalid="ignore"): sig = D.C < lo if s > 0 else D.C > hi
    return [I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], sig=sig, tag=f"1-minute close {'above' if s > 0 else 'below'} the 2:55 to 3:00 range")]


skip("R2-314", "The same rule as V14 of the 592 videos: the script is nearly word for word the same, with the same chart example (R1-034 teaches it too). A 5-minute close outside the first hour's "
               "range, then one back inside, 1:2. V14 is on paper already.")
