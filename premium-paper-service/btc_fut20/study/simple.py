"""Ten simple swing strategies (S01-S10), written once for the buy side and mirrored for sells, in the same frame as the 142 studied ones."""
from base import *
DT = [240, 360, 480, 720, 1440]; HS = ("stop %", [nan, .015, .02, .03, .05, .08])
F_ = False
@reg("S01", dict(tf=1440, n=20, band=0.), {"tf": (TF, DT), "n": ("average length", [5, 10, 15, 20, 30, 50, 100]), "band": ("distance to the average", [0., .0025, .005, .01, .02]), "hs": HS},
     "Buy when the daily close crosses above its 20-day average, sell when it crosses below; out when it crosses back.")
def s01(D, p):
    tf = p["tf"]; c = D.b(tf).c; a = D.ema(tf, p["n"]); up, dn = c > a * (1 + p["band"]), c < a * (1 - p["band"])
    def f(V): x = up if V.sg > 0 else dn; return mk(V, x & ~lag(x, 1, F_))
    return dict(od=sides(D, p, f), tf=tf, xl=c < a, xs=c > a)
@reg("S02", dict(tf=240, n1=10, n2=50), {"tf": (TF, [60, 120] + DT), "n1": ("fast average", [5, 8, 10, 15, 20]), "n2": ("slow average", [25, 30, 50, 100, 200]), "hs": HS},
     "4-hour chart: buy when the 10 average crosses above the 50 average, sell when it crosses below; always out on the opposite cross.")
def s02(D, p):
    tf = p["tf"]; a, b = D.ema(tf, p["n1"]), D.ema(tf, p["n2"]); up, dn = a > b, a < b
    return dict(od=sides(D, p, lambda V: mk(V, xup(V.sg * a, V.sg * b))), tf=tf, xl=dn, xs=up)
@reg("S03", dict(tf=240, n=55, m=20, tlm=1), {"tf": (TF, [60, 120] + DT), "n": ("breakout of the last candles", [10, 20, 30, 40, 55, 80, 120]), "m": ("out at the low of the last candles", [5, 10, 15, 20, 30, 50])},
     "4-hour chart: buy at the high of the last 55 candles, sell at their low; out at the low (high) of the last 20 candles.")
def s03(D, p):
    tf = p["tf"]; return dict(od=sides(D, p, lambda V: mk(V, np.arange(V.n) > p["n"], V.lo(p["m"]), typ=1, px=V.hi(p["n"]), bars=1)), tf=tf, tl=D.ll(tf, p["m"]), ts=D.hh(tf, p["m"]))
@reg("S04", dict(tf=1440, n=14, th=0.), {"tf": (TF, DT), "n": ("compare with the close before (candles)", [3, 5, 7, 10, 14, 20, 28, 42, 60, 90]), "th": ("smallest move", [0., .01, .02, .04, .06]), "hs": HS},
     "Once a day: buy when the price is higher than 14 days ago, sell when it is lower; out when that turns.")
def s04(D, p):
    tf = p["tf"]; c = D.b(tf).c; r = c / lag(c, p["n"]) - 1; up, dn = r > p["th"], r < -p["th"]
    def f(V): x = up if V.sg > 0 else dn; return mk(V, x & ~lag(x, 1, F_))
    return dict(od=sides(D, p, f), tf=tf, xl=r < 0, xs=r > 0)
@reg("S05", dict(tf=1440, k=.5, j=1.5, n=14, mh=4320.), {"tf": (TF, DT), "k": ("move from the last close (x average range)", [.2, .3, .4, .5, .7, 1.]), "j": ("stop (x average range)", [.5, .75, 1., 1.5, 2., 3.]), "n": ("average range of", [7, 14, 20])},
     "Every day: buy when the price rises half an average daily range above the last close, sell when it falls as much below; stop 1.5 ranges away, out after 3 days.")
def s05(D, p):
    tf = p["tf"]
    def f(V): a = V.atr(p["n"]); x = V.c + p["k"] * a; return mk(V, a == a, x - p["j"] * a, typ=1, px=x, bars=1)
    return dict(od=sides(D, p, f))
@reg("S06", dict(tf=240, n=20, k=2., look=100, tol=.25, w=6), {"tf": (TF, [60, 120] + DT), "n": ("average length", [14, 20, 30]), "k": ("band width", [1.5, 2., 2.5]), "look": ("narrowest of the last candles", [50, 100, 150]),
     "tol": ("how close to the narrowest", [.1, .25, .5, 1.]), "w": ("breakout within (candles)", [3, 6, 12])}, "4-hour chart: after the narrowest Bollinger band of 100 candles, follow the close outside the band; out on a close beyond the middle line.")
def s06(D, p):
    tf = p["tf"]; c = D.b(tf).c; a = D.sma(tf, p["n"]); s = D.sd(tf, p["n"]); wd = np.nan_to_num(s / a, nan=9.); q = wd <= llv(wd, p["look"]) * (1 + p["tol"]); was = rsum(lag(q, 1, F_), p["w"]) > 0
    def f(V): up = V.sg * a + p["k"] * s; x = (V.c > up) & (lag(V.c) <= lag(up)) & was; return mk(V, x, V.sg * a)
    return dict(od=sides(D, p, f), tf=tf, xl=c < a, xs=c > a)
@reg("S07", dict(tf=1440, n=100, rn=2, lo=10, hi=60, hs=.08), {"tf": (TF, DT), "n": ("trend average", [30, 50, 100, 200]), "rn": ("RSI length", [2, 3, 4, 5]), "lo": ("buy below RSI", [5, 10, 15, 20, 30]), "hi": ("out above RSI", [50, 60, 70, 80]), "hs": ("stop %", [.03, .05, .08, .12])},
     "Daily chart: above the 100-day average buy when the 2-day RSI falls below 10, below it sell when it rises above 90; out when the RSI is back past 60 (40); stop 8%.")
def s07(D, p):
    tf = p["tf"]; r = D.rsi(tf, p["rn"]); a = D.ema(tf, p["n"])
    def f(V): z = r if V.sg > 0 else 100 - r; x = (z < p["lo"]) & (V.c > V.sg * a); return mk(V, x & ~lag(x, 1, F_))
    return dict(od=sides(D, p, f), tf=tf, xl=r > p["hi"], xs=100 - r > p["hi"])
@reg("S08", dict(tf=240, n1=20, n2=100, sw=5, rr1=3.), {"tf": (TF, [60, 120] + DT), "n1": ("average touched", [10, 20, 30, 50]), "n2": ("trend average", [50, 100, 200]), "sw": ("stop behind last candles", [2, 3, 5, 10])},
     "4-hour chart: in an uptrend (20 average above the 100) buy when a candle dips to the 20 average and closes above it; stop below the last 5 candles, target 3 times the stop; the reverse for sells.")
def s08(D, p):
    def f(V): a, b = V.ema(p["n1"]), V.ema(p["n2"]); x = (a > b) & (V.l <= a) & (V.c > a) & (V.c > V.o); return mk(V, x & ~lag(x, 1, F_), V.lo(p["sw"]) - .0005 * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("S09", dict(tf=1440, k=1., n=14, cl=.7, mh=7200.), {"tf": (TF, DT), "k": ("size of the move (x average range)", [.6, .8, 1., 1.25, 1.5]), "n": ("average range of", [7, 14, 20]), "cl": ("close in the top part", [.5, .6, .7, .8]), "sl_": ("stop at (share of the candle)", [0., .5])},
     "Daily chart: after a day that moved more than its average range and closed near its end, follow it for 5 days; stop at the other end of that day.")
def s09(D, p):
    def f(V):
        a = lag(V.atr(p["n"])); r = V.h - V.l; x = (V.c - V.o > p["k"] * a) & (V.c - V.l >= p["cl"] * r); return mk(V, x, V.l + p.get("sl_", 0.) * r - .0005 * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("S10", dict(day=0, bars=6, far=1), {"day": ("range of the weekday (0 = Monday)", [0, 1, 4, 5, 6]), "bars": ("order good for (days)", [2, 4, 6]), "far": ("stop at the other end (1) or the middle (0)", [0, 1]), "hold": ("out after (days)", [3, 5, 6, 10])},
     "Monday's high and low: buy above the high, sell below the low during the rest of the week; stop at the other end, out at the end of the week.")
def s10(D, p):
    def f(V): x = (V.e // 1440 - 1 + 2) % 7 == p["day"]; return mk(V, x, V.l if p["far"] else (V.h + V.l) / 2, typ=1, px=V.h, bars=p["bars"], tx=V.e + p.get("hold", 6) * 1440.)
    return dict(od=sides(D, p, f, 1440))
