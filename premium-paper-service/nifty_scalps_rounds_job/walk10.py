"""One session of one version of the +10% search, minute by minute, in plain Python: the live twin of its trade engine (ten_pct/engine10.py). It is walk.py of NIFTY Scalps, round 50 and 100, with the
things that are new in that search, and nothing else:
1  SIZE    a trade uses a share of the day's money (50, 75 or 100%): as many lots as that buys, at least one, at most 27 in one order; a trade with two targets is two equal halves. The day's money is what the
           caller gives (at most Rs 1,00,000) less what the day has lost so far. Charges by order: one buy and one sell order for each part.
2  AGAIN   with `until_goal` the second try is also allowed while the day is in profit but not yet at its goal.
3  MINUTE  no limit order (target, day's goal) is filled in the minute of the purchase; a stop is.
The same lines run on the search's candles (where they must give the engine's trades again, test_walk10.py) and on the paper desk's recorded quotes (live.py). It looks at nothing after minute `upto`.
Buying only, one position at a time, everything sold the same day. Nothing here can reach a broker.

A feed answers: pick(s, K, nextweek, m) a contract or None | tradable(r, m) can it be bought at the start of minute m | buy(r, m) for how much | candle(r, m) open high low close of minute m |
dealt(r, m) was it dealt in during minute m | sale(r, m) what a sale at the end of minute m brings | slip(r, level, m) what a stop at `level` loses | in_time(m) was minute m's end seen in time"""
import math

NAN = math.nan; TICK, LOT, MOST, CAP = .05, 65, 27, 100000.0; BR = 1 + 1.18 * .0003513 + 3e-5          # what a rupee of premium costs with the charges of its purchase
WHY = {"stop": "option stop", "goal": "day's goal reached", "target": "option target", "nifty stop": "NIFTY stop", "nifty target": "NIFTY target", "signal": "exit signal", "no profit": "not in profit in time",
       "line": "second half's line", "time": "end of its time"}
KIND = ("its own signal", "second try", "fixed-time entry"); NO_MONEY = "the money left does not buy one lot"


def charges(bought, sold):
    """Angel One's option charges on one buy and one sell order"""
    ex, sebi = (bought + sold) * .0003503, (bought + sold) * 1e-6; return 40 + sold * .0015 + ex + sebi + bought * 3e-5 + .18 * (40 + ex + sebi)


def result(b, p, w): return LOT * w * (p - b) - charges(LOT * w * b, LOT * w * p)


def size(b, parts, share, money):
    """-> (parts, lots of each part)"""
    w = int(share * money / (parts * LOT * b * BR) + 1e-9)
    if w < 1:
        w = 1
        if parts == 2 and 2 * LOT * b * BR > money: parts = 1
        if parts * LOT * b * BR > money: return 0, 0
    return parts, min(w, MOST)


def limit_for(want, parts, b, w):
    """the lowest price in steps of 0.05 at which `parts` parts of w lots bring `want` rupees"""
    lo, hi = 0, 2 * 65535
    if parts * result(b, hi * TICK, w) < want: return math.inf
    while lo < hi:
        mid = (lo + hi) // 2
        if parts * result(b, mid * TICK, w) >= want - 1e-6: hi = mid
        else: lo = mid + 1
    return lo * TICK


def loss_level(want, parts, b, w):
    """the price at which `parts` parts of w lots bring exactly `want` rupees (below zero too: then no price does)"""
    n = LOT * w; lo, hi = -5000.0, 5000.0; f = lambda p: parts * (n * (p - b) - (40 + n * p * .0015 + n * (p + b) * .0003513 + n * b * 3e-5 + .18 * (40 + n * (p + b) * .0003513)))
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) < want: lo = mid
        else: hi = mid
    return hi


def up(p): return math.ceil(p / TICK - 1e-6) * TICK


def atm(c): return int(math.floor(c / 50 + .5)) * 50


class Session:
    """what the walk reads of NIFTY's day: O H L C, CF (carried forward), VW (average price so far) [375], open, pc (yesterday's close)"""
    def __init__(self, O, H, L, C, CF, VW, open_, pc): self.O, self.H, self.L, self.C, self.CF, self.VW, self.open, self.pc = O, H, L, C, CF, VW, float(open_), float(pc)


def walk(ev, g, nx, N, F, upto=374, money=CAP):
    """ev: the day's signals [(i, f)] in the order of their minutes; g: the 31 settings by name; money: the rupees the day starts with; nx: the second lot's line [2, 375] or None -> dict: total, trades (dicts; the last one may still be open), over
    (no more trades today), pending (an order waits for its first quote), note"""
    O, H, L, C, CF = N.O, N.H, N.L, N.C, N.CF; out = []; total = 0.0; losers = winners = 0; pos = again = last = None; fb = int(g["fallback"]); free = 0; tx = int(g["time"]); over = False; pending = None; note = None; side0 = 0
    allowed = lambda s: g["side"] == 0 or s == g["side"]

    def trend_ok(m, s): return not g["trend"] or s * (CF[m] - (N.open if g["trend"] == 1 else N.pc if g["trend"] == 2 else N.VW[m])) > 0

    def view(m, how, s):
        if how == 1: return s
        if how == 2: return -s
        x = CF[m] - (N.VW[m] if how == 3 else CF[max(m - 5, 0)] if how == 4 else CF[max(m - 15, 0)] if how == 5 else N.open); x = -x if how == 7 else x; return 1 if x > 0 else -1

    def plan(m, s, src, i=None, f=None):
        """an order at the end of minute m"""
        nonlocal last
        c = float(CF[m]); own = src == 0
        if c != c: return None
        if own: last = dict(ds=abs(c - f[0]), dt=abs(f[1] - c), dt2=abs(f[2] - c), fs=1 - f[3] / f[7], ft=f[4] / f[7] - 1, ps=f[8], pt=f[9], two=i[5] == 1)
        elif src == 2: last = dict(ds=20.0, dt=40.0, dt2=80.0, fs=NAN, ft=NAN, ps=NAN, pt=NAN, two=False)
        a, t, q = g["stop"], g["target"], last; x = dict(m=m, s=s, c=c, src=src, xs=int(i[4]) if own else 999)
        x["ns"] = c - s * q["ds"] * a if a > 0 else c + s * a if a < 0 else NAN; x["nt"] = c + s * q["dt"] * t if t > 0 else c - s * t if t < 0 else NAN
        x["lots"] = int(g["lots"]) or (2 if q["two"] else 1); x["nt2"] = NAN
        if x["lots"] == 2: x["nt2"] = (c + s * t * (q["dt2"] if q["two"] or q["dt2"] == q["dt2"] else 2 * q["dt"])) if t > 0 else c - 2 * s * t if t < 0 else NAN
        x["os"], x["ot"], x["osp"], x["otp"], x["osf"], x["otf"] = (NAN,) * 6
        if a > 0:
            x["osp"] = q["ps"] * a
            if own: x["os"] = f[7] - (f[7] - f[3]) * a
            else: x["osf"] = q["fs"] * a
        if t > 0:
            x["otp"] = q["pt"] * t
            if own: x["ot"] = f[7] + (f[4] - f[7]) * t
            else: x["otf"] = q["ft"] * t
        x["R"] = (0 if not own or f[5] != f[5] else f[5]) if g["cost_R"] == 0 else max(g["cost_R"], 0)
        if own and i[3] > 0 and g["strike"] == 0: x["K"], x["nw"] = int(i[3]), False
        else: x["K"], x["nw"] = atm(c) + int(s * 50 * g["strike"]), g["next_exp"] > 0
        x["r"] = F.pick(s, x["K"], x["nw"], m); return None if x["r"] is None else x

    def bought(x, u, b, whole):
        """the new position, or None when the money does not buy one lot"""
        lots, w = size(b, x["lots"], g["money"], money + min(total, 0.0))
        if not lots: return None
        x["lots"] = lots; A = [v for v in (x["os"], b * (1 - x["osf"]), b - x["osp"], b * (1 - g["opt_stop"]) if g["opt_stop"] else NAN, loss_level(-g["max_loss"] - total, lots, b, w) if g["max_loss"] else NAN) if v == v]
        T = [v for v in (x["ot"], b * (1 + x["otf"]), b + x["otp"], b * (1 + g["opt_target"]) if g["opt_target"] else NAN) if v == v]; t = min(T) if T else math.inf
        return dict(x, w=w, u=u, b=b, stop=max(A) if A else -1.0, open=[True] * lots, tg=[up(t), up(b + 2 * (t - b))][:lots] if T else [math.inf] * lots, best=b, nb=x["c"], sold=[None] * lots, end=min(tx, u + int(g["hold"])) if g["hold"] else tx, got=0.0, pts=0.0, start=u if whole else u + 1)

    def sell(p, z, q, price, why): p["open"][z] = False; p["sold"][z] = (q, price, why); p["got"] += result(p["b"], price, p["w"]); p["pts"] += price - p["b"]

    def shut(p, m, resting):
        """a position whose lots are all sold -> True if it was the day's last"""
        nonlocal total, pos, free, winners, losers, again, side0, note
        out.append(p); total += p["got"]; pos = None; free = m; winners += p["got"] > 0; losers += p["got"] <= 0; why = p["sold"][-1][2]
        if p["lots"] == 2 and p["sold"][1][0] < p["sold"][0][0]: why = p["sold"][0][2]
        hit = why in ("goal", "target", "nifty target") and not resting
        for no, words in ((len(out) >= g["trades"], f"its {int(g['trades'])} trade{'s' if g['trades'] > 1 else ''} of the day are done"), (g["goal"] and total >= g["goal"] - .001, "the day's goal is reached"), (g["max_loss"] and total <= -g["max_loss"] + .001, "the day's largest loss is reached"),
                          (g["losers"] and losers >= g["losers"], "too many losing trades today"), (g["winners"] and winners >= g["winners"], "enough winning trades today"), (g["one_target"] and hit, "a target was reached")):
            if no: note = words; return True
        again = max(m + int(g["again_wait"]), p["m"] + 1) if g["again"] and (total <= 0 or g["until_goal"]) else None; side0 = p["s"]; return False

    for m in range(upto + 1):
        # --- the running position in minute m
        if pos and m >= pos["start"]:
            p = pos; o, h, l, c = F.candle(p["r"], m); s = p["s"]; first_out = p["lots"] == 2 and not p["open"][0]; level = p["stop"]; dealt = m > p["u"] and F.dealt(p["r"], m)
            if g["trail_from"] and p["best"] >= p["b"] * (1 + g["trail_from"]): level = max(level, p["best"] * (1 - g["trail_by"]))
            if g["cost_from"] and p["best"] >= p["b"] * (1 + g["cost_from"]): level = max(level, p["b"])
            p["level"] = level
            if level > 0 and l <= level:
                x = max(min(o, level) - F.slip(p["r"], level, m), 0)
                for z in range(p["lots"]):
                    if p["open"][z]: sell(p, z, m, x, "stop")
            else:
                due = [None] * p["lots"]; ns = p["ns"]
                if ns == ns and p["R"] > 0 and s * (p["nb"] - p["c"]) >= p["R"] * abs(p["c"] - ns): ns = p["c"]
                if ns == ns and (L[m] <= ns if s > 0 else H[m] >= ns): due = ["nifty stop"] * p["lots"]
                else:
                    for z in range(p["lots"]):                               # limit orders, the lowest price first
                        if not p["open"][z]: continue
                        n = sum(p["open"]); goal = limit_for(g["goal"] - total - p["got"], n, p["b"], p["w"]) if g["goal"] else math.inf
                        if goal <= p["tg"][z]:
                            if dealt and h >= goal + .05 - 1e-9:
                                for y in range(p["lots"]):
                                    if p["open"][y]: sell(p, y, m, goal, "goal")
                            break
                        if dealt and h >= p["tg"][z] + .05 - 1e-9: sell(p, z, m, p["tg"][z], "target")
                        else: break
                    for z in range(p["lots"]):
                        nt = p["nt"] if z == 0 else p["nt2"]
                        if p["open"][z] and nt == nt and (H[m] >= nt if s > 0 else L[m] <= nt): due[z] = "nifty target"
                    rule = None
                    if g["signal"] and m >= p["xs"]: rule = "signal"
                    elif g["no_profit"] and m >= p["m"] + g["no_profit"] and p["pts"] + sum(p["open"]) * (c - p["b"]) <= 1e-6: rule = "no profit"
                    elif first_out and nx is not None and nx[0 if s > 0 else 1][m]: rule = "line"
                    elif m + 1 >= p["end"]: rule = "time"
                    due = [a or rule for a in due]
                if any(p["open"][z] and due[z] for z in range(p["lots"])):
                    y = F.sale(p["r"], m)
                    for z in range(p["lots"]):
                        if p["open"][z] and due[z]: sell(p, z, m, y, due[z])
            p["best"] = max(p["best"], c) if c == c else p["best"]; p["nb"] = p["nb"] if H[m] != H[m] else max(p["nb"], H[m]) if s > 0 else min(p["nb"], L[m]); p["mark"] = c if c == c else p.get("mark", p["b"])
            if not any(p["open"]):
                over = shut(p, m, False)
                if over: break
        # --- a resting buy order reached in this minute
        if pos is None:
            for i, f in ev:
                if i[6] == 0 or not free <= i[1] < m or m >= min(i[6], tx) or i[1] < g["first"] or i[1] > g["last"] or not allowed(i[2]) or not trend_ok(int(i[1]), i[2]): continue
                r = F.pick(int(i[2]), int(i[3]), False, m - 1)
                if r is None or not F.tradable(r, m): continue
                o, h, l, c = F.candle(r, m)
                if h >= f[6] and F.in_time(m - 1):
                    x = plan(m, int(i[2]), 0, i, f)
                    if x is None: continue
                    x["xs"] = max(x["xs"], m + 1); b = max(o, f[6]) + F.slip(r, f[6], m); pos = bought(x, m, b, False)
                    if pos is None: free = m + 1; note = NO_MONEY; break
                    again = None
                    if pos["stop"] > 0 and c <= pos["stop"]:
                        v = max(pos["stop"] - F.slip(r, pos["stop"], m), 0); p = pos
                        for z in range(p["lots"]): sell(p, z, m, v, "stop")
                        over = shut(p, m, True)
                        if again is not None: again = max(m + int(g["again_wait"]), m + 1)
                    else: pos["best"] = max(b, c) if c == c else b; pos["nb"] = max(pos["nb"], H[m]) if pos["s"] > 0 else min(pos["nb"], L[m]); pos["mark"] = c if c == c else b
                    break
            if over: break
        # --- new orders at the end of minute m, bought at the first quote of the next five minutes
        if pos is None and m >= free and m <= min(g["last"], 373):
            x = None; tried = False
            for i, f in ev:
                if i[1] != m or i[6] > 0 or i[1] < g["first"] or not allowed(i[2]) or not trend_ok(m, i[2]): continue
                if i[2] * (CF[m] - f[0]) <= 0 or i[2] * (f[1] - CF[m]) <= 0: continue
                x = plan(m, int(i[2]), 0, i, f); tried = True; break
            if not tried and again == m:
                again = None; s = view(m, int(g["again"]), side0); tried = True; x = plan(m, s, 1) if allowed(s) else None
            elif not tried and fb and fb == m and not out:
                fb = 0; s = view(m, int(g["fb_side"]), 0); tried = True; x = plan(m, s, 2) if allowed(s) else None
            if x is not None:
                end = min(m + 5, 374); u = next((q for q in range(m + 1, min(end, upto + 1) + 1) if F.tradable(x["r"], q)), None)
                if u is None and upto + 1 < end: pending = x; break            # the next quotes are not recorded yet
                if u is None or u >= tx: free = max(end, m + 1)
                elif not F.in_time(m): free = m + 1; note = "the job saw the signal too late"
                else:
                    pos = bought(x, u, F.buy(x["r"], u), True); again = None
                    if pos is None: free = max(u, m + 1); note = NO_MONEY
                    else: pos["mark"] = pos["b"]
            elif tried: free = m + 1
    if pos is not None: out.append(pos)
    return dict(total=total, trades=out, over=over, pending=pending, note=note)
