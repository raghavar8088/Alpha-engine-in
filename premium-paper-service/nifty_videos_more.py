"""33 more NIFTY weekly-option strategies from YouTube videos on paper (catalog.NV; the owner's asks of 25 Dec 2026): 29 on the pictured table
"top 50 originals" of their backtest ("add these strategies for paper trading"), and ten-lot accounts of the 19 that the owner pictured in
the same table at 10x ("add for paper trading") and of the 20 best of one month at 10x ("add this also"; catalog.NV_TEN), four of which are only
in that last table and trade ten lots only.

The rules are the originals (version V000) of the study in D:/intraday_ai_data/btc484bt on the owner's PC, strats/sNNN_N.py: what each
video teaches, with its gaps filled as the study's "choices" say. Nothing is tuned, never tune it. The first twelve of the same study, the
clock, the prices and the charges are in nifty_videos.py: a decision uses what is known at the end of minute k and trades on the snapshot
right after it. Over 23 Dec 2024 - 17 Dec 2026 none of the 75 originals passed a luck test and 15 of these 29 lost money, so only the days
from settings.NV_START_T on test them.

Ten lots: the same trades with 650 an order from the same run of the rule, on Rs 20 lakh (the account the owner's 10x table is on).

Numpy only. Nothing here can reach a broker."""

from __future__ import annotations

import math

import numpy as np

import nifty_videos as NV
from nifty_videos import Book, Day, Index, Rule, _day_before, _side, bollinger, key_of, leg, mm, rma, sma, supertrend, true_range

NAN = math.nan


# ── indicators (the study's lib.py, value for value) ─────────────────────────────────────────────────────────────────

def ema(x, n):
    x = np.asarray(x, float)
    out, a, s = np.empty_like(x), 2.0 / (n + 1), x[0]
    for i, v in enumerate(x):
        if v == v:
            s = v if s != s else s + a * (v - s)
        out[i] = s
    return out


def heikin(O, H, L, C):
    """Heikin Ashi open, high, low, close."""
    c = (O + H + L + C) / 4.0
    o = np.empty_like(c)
    o[0] = (O[0] + C[0]) / 2.0
    for i in range(1, len(c)):
        o[i] = (o[i - 1] + c[i - 1]) / 2.0
    return o, np.maximum(H, np.maximum(o, c)), np.minimum(L, np.minimum(o, c)), c


def rolling(x, n, f):
    """f (np.max / np.min) of the last n values."""
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(np.asarray(x, float), n), axis=1)
    return out


def swings(h, l, n):
    """Swing highs and lows: beyond the n bars before and not passed by the n bars after (so known n bars later)."""
    m, hi, lo = len(h), np.zeros(len(h), bool), np.zeros(len(h), bool)
    if m >= 2 * n + 1:
        w = np.lib.stride_tricks.sliding_window_view(h, 2 * n + 1)
        hi[n:m - n] = (w[:, n] > w[:, :n].max(1)) & (w[:, n] >= w[:, n + 1:].max(1))
        w = np.lib.stride_tricks.sliding_window_view(l, 2 * n + 1)
        lo[n:m - n] = (w[:, n] < w[:, :n].min(1)) & (w[:, n] <= w[:, n + 1:].min(1))
    return hi, lo


def spread(x, ok, carry=False):
    """Values of the real candles back at their place among all of them; carry: a candle without prints keeps the last value."""
    y = np.full(len(ok), np.nan)
    y[ok] = x
    if carry:
        j = np.maximum.accumulate(np.where(ok, np.arange(len(ok)), -1))
        y = np.where(j >= 0, y[np.maximum(j, 0)], np.nan)
    return y


# ── what the rules share ─────────────────────────────────────────────────────────────────────────────────────────────

def _up(s: int) -> str:
    return "up" if s > 0 else "down"


def _buy(b: Book, D: Day, k: int, s: int, say: str, stop: float | None = None, goal: float | None = None, xmin: int = 360, trail=None, K: int | None = None,
         **out) -> None:
    """The ATM call (s +1) or put (-1) of this week, out when NIFTY touches `stop` or `goal`."""
    if goal is not None:
        say += f" · NIFTY {f'stop {stop:,.0f}, ' if stop is not None else ''}target {goal:,.0f}"
    elif stop is not None:
        say += f" · NIFTY stop {stop:,.0f}"
    b.open(D, k, [leg(_side(s), D.atm(k) if K is None else K, D.exps[0], 1, trail=trail)], say, s, xmin, istop=stop, itgt=goal, **out)


def _last_done(D: Day, tf: int, m: int) -> int:
    """The number of the last tf-minute candle that was finished before minute m."""
    b = D.ix.bars(tf)
    return min((D.i if D.i is not None else len(D.ix.dates)) * b["n"] + m // tf, len(b["C"])) - 1


def _first(hit) -> int | None:
    j = np.flatnonzero(hit)
    return int(j[0]) if len(j) else None


def _touch(D: Day, a: int, z: int, s: int, at: float) -> int | None:
    """The first minute a..z in which NIFTY came back to `at`: from above for a buy of calls (s +1), from below for puts."""
    j = _first(D.X[a:z + 1, 2] <= at if s > 0 else D.X[a:z + 1, 1] >= at) if z >= a else None
    return None if j is None else a + j


# ── sold options ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _channel(ix: Index):
    """15-minute Heikin Ashi: its close, and the averages of its highs and lows over 20 and 34 candles."""
    def make():
        b = ix.bars(15)
        ok = b["real"]
        _, h, l, c = heikin(*(b[x][ok] for x in "OHLC"))
        return [spread(x, ok, carry=True) for x in (c, sma(h, 20), sma(l, 20), sma(h, 34), sma(l, 34))]
    return ix.memo("ha channel", make)


def ha_channel(b: Book, D: Day, k: int) -> None:
    """330-1: a 15-minute Heikin Ashi close outside the 20 channel sells the option at the channel's other line. The day's last candle is
    sold the next morning at 09:16, unless NIFTY already touched the 34 line."""
    if b.busy or not b.free(k) or not (k == 0 or (k % 15 == 14 and k < D.final)):
        return
    j = D.i * 25 - 1 if k == 0 else b.bar(D, 15, k)
    if j < 0:
        return
    c, u20, l20, u34, l34 = (float(x[j]) for x in _channel(D.ix))
    s = -1 if c < l20 else 1 if c > u20 else 0
    if not s or b.keep.get("need", 0) == -s:
        return
    if k == 0 and (D.X[0, 1] >= u34 if s < 0 else D.X[0, 2] <= l34):
        return b.saw(D, k, "NIFTY opened at or beyond the 34 line")
    line, atm = l20 if s > 0 else u20, D.atm(k)
    K = min(max(int(round(line / 50.0)) * 50, atm - 400), atm + 400)
    if (K < atm) if s < 0 else (K > atm):
        K = atm                                                                          # never in the money
    b.open(D, k, [leg("P" if s > 0 else "C", K, D.exps[0], -1)], f"Heikin Ashi close {'above' if s > 0 else 'below'} the 20 channel", s, until=2)


def ha_line(b: Book, D: Day, g: dict, m: int) -> str | None:
    """330-1's stop: NIFTY touches the 34 line of the last finished candle. After it only the other side may be sold."""
    j, v = _last_done(D, 15, m), g["view"]
    hit = bool(D.X[m, 2] <= _channel(D.ix)[4][j] if v > 0 else D.X[m, 1] >= _channel(D.ix)[3][j])
    b.keep["need"] = -v if hit else 0
    return "NIFTY touched the 34 line" if hit else None


def two_red(b: Book, D: Day, k: int) -> None:
    """289-1: the 09:15 candle is red and the 09:30 candle closes under its low."""
    if k == 29 and D.X[14, 3] < D.X[0, 0] and D.X[29, 3] < D.X[:15, 2].min():
        top = float(D.X[:15, 1].max())
        b.open(D, k, [leg("C", D.atm(k), D.exps[0], -1)], f"Two red 15-minute candles · out on a 15-minute close above {top:,.0f}", -1, mm(1500), bstop=(15, top))


def gap_sale(b: Book, D: Day, k: int) -> None:
    """200-1: NIFTY at 09:30 against yesterday's 15:15: lower sells a call, higher a put, 1.0-1.5% away and priced Rs 30-42."""
    if k != mm(930) - 1 or not D.i:
        return
    was, S, u, atm = float(D.ix.X[D.i - 1, 359, 3]), D.spot(k), D.seen_at(k + 1), D.atm(k)
    if S == was or u is None:
        return
    s = 1 if S > was else -1
    for e in D.exps[:2]:                                                                 # this week, else the next
        best = None
        for j in range(1, 9):
            K = atm - s * 50 * j
            p = D.price((e, float(K), _side(-s)), u)
            if (S - K) * s > 0 and 1.0 <= abs(K - S) / S * 100.0 <= 1.5 and 30 <= p <= 42 and (best is None or abs(p - 36) < best[0]):
                best = (abs(p - 36), K)
        if best:
            return b.open(D, k, [leg(_side(-s), best[1], e, -1, stop=("pts", 19))], f"NIFTY {'above' if s > 0 else 'below'} yesterday's 15:15 at 9:30", s)
    b.saw(D, k, "no option 1.0-1.5% away is priced Rs 30-42")


def strangle_930(b: Book, D: Day, k: int) -> None:
    """051-1: a 0.18-delta call and put sold at 09:30."""
    if k != mm(930) - 1:
        return
    e = D.exps[0]
    c, p = D.by_delta(e, "C", .18, k), D.by_delta(e, "P", .18, k)
    if c is None or p is None:
        return b.saw(D, k, "no price to choose the strikes by")
    b.open(D, k, [leg("C", c, e, -1), leg("P", p, e, -1)], "9:30: 0.18-delta call and put sold", xmin=mm(1500))


def both_legs(b: Book, D: Day, g: dict, m: int) -> str | None:
    """051-1: both closed at 70% of the premium won, or once it is lost."""
    got, now = sum(x["in"] for x in g["legs"]), sum(D.worth(x, m + 1)[0] for x in g["legs"])
    return "stop" if got - now <= -got else "target" if got - now >= .7 * got else None


# ── bought on the option's own price ─────────────────────────────────────────────────────────────────────────────────

def premium_180(b: Book, D: Day, k: int) -> None:
    """073-1: the call and the put just under Rs 180 at 09:25; the first to reach 180 by 09:35 is bought."""
    if k == mm(925) - 1:
        for cp in "CP":
            if got := D.by_premium(D.exps[0], cp, 180.0, k, 30.0 / 180.0, only=-1):
                b.rest(D, k, cp, got[0], D.exps[0], 180.0, mm(935), mm(945), f"Broke Rs 180 from {got[1]:.1f} at 9:25", ("at", 160.0), ("at", 220.0), one=True)


def up_ten(b: Book, D: Day, k: int) -> None:
    """116-1: on the expiry day and the day before, with India VIX under 14, the call and the put nearest Rs 50 at 09:20, bought 10 points up."""
    if k != mm(920) - 1 or D.left not in (0, 1):
        return
    v = D.vix(k)
    if not v < 14.0:
        return b.saw(D, k, f"India VIX {v:.1f} is not under 14" if v == v else "India VIX is not known")
    for cp in "CP":
        if got := D.by_premium(D.exps[0], cp, 50.0, k, steps=12):
            b.rest(D, k, cp, got[0], D.exps[0], got[1] + 10.0, mm(1500), 374, f"Up 10 points from {got[1]:.1f} at 9:20", ("pts", 20.0), 40.0, (0.0, 20.0))


def expiry_230(b: Book, D: Day, k: int) -> None:
    """192-1: on the expiry day at 14:30 the cheapest call and put from Rs 40, bought 19% up, a 10% trailing stop, then picked again up to six times."""
    first = mm(1430) - 1
    if D.left != 0 or not first <= k < mm(1524):
        return
    for cp in "CP":
        if k > first and not (b.stopped(D, k, cp) and b.mem.get(cp, 0) < 6):
            continue
        b.mem[cp] = b.mem.get(cp, -1) + 1
        if got := D.by_premium(D.exps[0], cp, 40.0, k, only=1):
            b.rest(D, k, cp, got[0], D.exps[0], got[1] * 1.19, mm(1524), mm(1525), f"Up 19% from {got[1]:.1f}{' after a stop' if b.mem[cp] else ' at 14:30'}",
                   trail=(0.0, round(got[1] * .119, 4)))


def rise_930(b: Book, D: Day, k: int) -> None:
    """204-1: the call and the put nearest Rs 45 at 09:30, bought on a 1-minute close 10% up, an 8% trailing stop, once more after a stop."""
    if not mm(930) - 1 <= k <= mm(1500):
        return
    for cp in "CP":
        w = b.mem.get(cp)
        if k == mm(930) - 1 or (w and w["n"] < 1 and b.stopped(D, k, cp) and k < mm(1500)):
            got = D.by_premium(D.exps[0], cp, 45.0, k, .33)
            b.mem[cp] = {"K": got[0] if got else None, "from": round(got[1], 2) if got else None, "n": w["n"] + 1 if w else 0, "k": k}
        elif w and w["K"] and k > w["k"] and D.price((D.exps[0], float(w["K"]), cp), k + 1) >= w["from"] * 1.10:
            b.open(D, k, [leg(cp, w["K"], D.exps[0], 1, trail=(0.0, ("pct", 8.0)))], f"Up 10% from {w['from']:.1f}{' after a stop' if w['n'] else ' at 9:30'}",
                   1 if cp == "C" else -1, mm(1510))
            w["K"] = None


def first_minute(b: Book, D: Day, k: int) -> None:
    """185-1: the colour of NIFTY's 09:15 minute picks the ATM option; bought in 09:16 at that option's own 09:15 high."""
    if k != 0 or D.X[0, 3] == D.X[0, 0]:
        return
    s = 1 if D.X[0, 3] > D.X[0, 0] else -1
    x = {"cp": _side(s), "K": float(D.atm(0)), "exp": D.exps[0]}
    if (r := D.reach(x, 0)) is None:
        return b.saw(D, k, "the option had no price in the first minute")
    b.rest(D, k, x["cp"], x["K"], x["exp"], r[2], 1, mm(930), f"First minute {_up(s)}, its high {r[2]:.1f} passed", ("at", r[1]), ("pct", 10.0))


def _own_chart(D: Day, x: dict, k: int):
    """Contract x's own 1-minute Heikin Ashi candles up to minute k, (open, high, low, close), the lower Bollinger band (20, 2) of their closes and each
    one's minute; yesterday's last candles stand in front (minute -1), minutes without a price are left out."""
    seen = D.memo(("chart", key_of(x)), list)
    while len(seen) <= k:                                                                # today's candle: what the option is taken to have traded at
        m = len(seen)
        r, c = D.reach(x, m), D.price(key_of(x), m + 1)
        seen.append(None if r is None else (r[0], r[2], r[1], c if c == c else r[0], m))
    old = (D.before or {}).get("px", {}).get(f"{x['exp']}|{int(x['K'])}|{x['cp']}", [])
    q = np.array([(o, max(o, c), min(o, c), c, -1) for o, c in old] + [y for y in seen[:k + 1] if y], float).reshape(-1, 5)
    if len(q) < 21:
        return None
    ha = heikin(*q[:, :4].T)
    return (*ha, bollinger(ha[3], 20, 2.0)[1], q[:, 4])


def band_bounce(b: Book, D: Day, k: int) -> None:
    """173-1: the call and the put at NIFTY's 09:15 open: on the option's own 1-minute Heikin Ashi chart, the first green candle after a red one, the lower
    Bollinger band touched there or in the two candles before. Bought 1 rupee over its high within 3 minutes, until 10:15; stop 1 rupee under its low,
    at most 20 points away, target twice as far. After a stop once more, on the other side only."""
    mem = b.mem
    for g in b.s["groups"]:
        if g["k"] == k and g["day"] == D.date:
            mem["side"] = g["legs"][0]["cp"]
    for o in mem.get("rest", []):                                                        # the premium went below the stop: no longer wanted
        if not o.get("done") and o["from"] <= k and (r := D.reach(o, k)) and r[1] < o["sl"][1]:
            o["done"] = True
    if not 1 <= k < mm(1015) or not b.free(k) or b.fills >= 2 or (b.fills and mem.get("ended") != "stop"):
        return
    K = float(round(float(D.X[0, 0]) / 50.0) * 50)
    for cp in "CP":
        if b.fills and cp == mem.get("side"):
            continue
        got = _own_chart(D, {"cp": cp, "K": K, "exp": D.exps[0]}, k)
        if got is None:
            continue
        o, h, l, c, low, m = got
        if m[-1] != k or m[-2] < 0 or not (c[-1] > o[-1] and not c[-2] > o[-2]) or not (l[-3:] <= low[-3:])[m[-3:] >= 0].any():
            continue
        trig, stop = round(float(h[-1]) + 1.0, 2), round(float(l[-1]) - 1.0, 2)
        if trig - stop <= 20.0:
            b.rest(D, k, cp, K, D.exps[0], trig, min(k + 3, mm(1015)), 360, f"Lower band touched, first green candle at {float(h[-1]):.1f}", ("at", stop),
                   ("at", trig + 2.0 * (trig - stop)), one=True)


def weekly_straddle(b: Book, D: Day, k: int) -> None:
    """001-1: the ATM call and put bought at 09:20 on the first session after an expiry, a 50% stop on each, held to 15:29 on the expiry day."""
    if k == mm(920) - 1 and not b.busy and D.new_week:
        K, e = D.atm(k), D.exps[0]
        b.open(D, k, [leg("C", K, e, 1, stop=50), leg("P", K, e, 1, stop=50)], "New week: ATM call and put bought", xmin=374, until="expiry")


# ── bought on NIFTY's opening candles ────────────────────────────────────────────────────────────────────────────────

def bald_candle(b: Book, D: Day, k: int) -> None:
    """415-1: the first 15-minute candle closed at its high (low); a fresh 5-minute close beyond it; again once after a stop."""
    if k <= 14 or k % 5 != 4 or k > mm(1500) or not b.free(k) or b.fills >= 2 or (b.fills and b.mem.get("ended") != "stop"):
        return
    X = D.X
    o, h, l, c = float(X[0, 0]), float(X[:15, 1].max()), float(X[:15, 2].min()), float(X[14, 3])
    s = 1 if c > o and h - c <= 2.0 else -1 if c < o and c - l <= 2.0 else 0
    edge, now, was = h if s > 0 else l, float(X[k, 3]), float(X[k - 5, 3])
    if not s or not (s * (now - edge) > 0 and s * (was - edge) <= 0):
        return
    stop = float(X[k - 4:k + 1, 2].min() if s > 0 else X[k - 4:k + 1, 1].max())
    if s * (now - stop) > 40.0:                                                          # a very big entry candle: back through the range instead
        stop = edge
    R = s * (now - stop)
    if R > 0.5:
        _buy(b, D, k, s, f"First candle broken {_up(s)}{' again' if b.fills else ''} · out on a 5-minute close beyond {stop:,.0f}", None, now + s * 3.0 * R,
             bstop=(5, stop))


def trap(b: Book, D: Day, k: int) -> None:
    """227-2: a big first 15-minute candle, the second goes the other way without touching its end."""
    if not 29 <= k <= 44 or b.mem.get("used"):
        return
    X = D.X
    o0, h0, l0, c0 = float(X[0, 0]), float(X[:15, 1].max()), float(X[:15, 2].min()), float(X[14, 3])
    o1, h1, l1, c1 = float(X[15, 0]), float(X[15:30, 1].max()), float(X[15:30, 2].min()), float(X[29, 3])
    s = 1 if c0 < o0 and c1 > o1 and l1 > l0 else -1 if c0 > o0 and c1 < o1 and h1 < h0 else 0
    if not s or (h0 - l0) / o0 * 100.0 < .4:
        return
    v = np.array([D.volume(m) for m in range(30)])
    vwap = float((X[:30, 1:4].mean(1) * v).sum() / v.sum()) if v.sum() > 0 else NAN
    if k == 29:
        if not (c1 - vwap) * s > 0:                                                      # not beyond VWAP: wait for the second candle's end to break
            return
    elif not (X[k, 1] > h1 if s > 0 else X[k, 2] < l1):
        return
    b.mem["used"] = True
    c, stop, goal = D.spot(k), l1 if s > 0 else h1, h0 if s > 0 else l0
    if (c - stop) * s > 0 and (goal - c) * s > 0:
        K = (math.floor(c / 50) + 1) * 50 if s > 0 else (math.ceil(c / 50) - 1) * 50     # the nearest strike out of the money
        _buy(b, D, k, s, f"Big first candle failed · out on a 15-minute close beyond {stop:,.0f}", None, goal, trail=(10.0, 10.0), K=K, bstop=(15, stop))


def small_body(b: Book, D: Day, k: int) -> None:
    """216-1: a green (red) 3-minute candle, the second of the day at the earliest, closes above (below) the smaller body of the first two; out on a
    3-minute close at the body's other end, at twice that distance, or at 09:30."""
    if k not in (5, 8, 11) or b.fills or b.busy:
        return
    X = D.X
    first, second = ((float(X[m, 0]), float(X[m + 2, 3])) for m in (0, 3))
    o, c = first if abs(first[1] - first[0]) <= abs(second[1] - second[0]) else second
    top, low, a, now = max(o, c), min(o, c), float(X[k - 2, 0]), D.spot(k)
    s = 1 if now > a and now > top else -1 if now < a and now < low else 0
    if s:
        stop = low if s > 0 else top
        _buy(b, D, k, s, f"First two 3-minute candles broken {_up(s)} · out on a 3-minute close at {stop:,.0f}", None, now + 2.0 * (now - stop), mm(930),
             bstop=(3, stop + .02 * s))                                                  # "at" counts: NIFTY moves in steps of 0.05


def failed_break(b: Book, D: Day, k: int) -> None:
    """265-3: the first 1-minute close beyond the first 5 minutes' range is only noted; the first later one beyond its other side is bought before
    12:00; out on a close back beyond the first side, or at 15:29."""
    if k < 5 or k + 1 >= mm(1200) or b.mem.get("used"):
        return
    hi, lo = float(D.X[:5, 1].max()), float(D.X[:5, 2].min())
    c = D.X[5:k + 1, 3]
    pos = np.where(c > hi, 1, np.where(c < lo, -1, 0))
    a = _first(pos)
    if a is None or _first(pos == -pos[a]) != len(pos) - 1:
        return
    b.mem["used"] = True
    s = -int(pos[a])
    stop = lo if s > 0 else hi
    if s * (float(c[-1]) - stop) > .5:
        _buy(b, D, k, s, f"First 5 minutes broken {_up(-s)}, then {_up(s)} · out on a close beyond {stop:,.0f}", xmin=374, cstop=stop)


def half_hour_retest(b: Book, D: Day, k: int) -> None:
    """265-2: a 1-minute close beyond the first 30 minutes' range (up to 0.5% of the open), a close back inside, then the next close beyond the same
    side within 60 minutes."""
    if k < 30 or k + 1 >= mm(1500) or b.mem.get("used"):
        return
    hi, lo = float(D.X[:30, 1].max()), float(D.X[:30, 2].min())
    if not hi > lo or (hi - lo) / float(D.X[0, 0]) * 100.0 > .5:
        return
    c = D.X[30:k + 1, 3]
    pos = np.where(c > hi, 1, np.where(c < lo, -1, 0))
    a = _first(pos)
    if a is None or len(pos) - 1 - a > 60:
        return
    s, after = int(pos[a]), pos[a + 1:]
    back = _first(after == 0)
    if (after == -s).any() or back is None or _first(after[back:] == s) != len(after) - 1 - back:
        return
    b.mem["used"] = True
    stop = lo if s > 0 else hi
    if s * (float(c[-1]) - stop) > .5:
        _buy(b, D, k, s, f"First 30 minutes broken {_up(s)} a second time · out on a close beyond {stop:,.0f}", xmin=374, cstop=stop)


def range_935(b: Book, D: Day, k: int) -> None:
    """080-1: the first touch beyond the 09:35-09:45 range, stop at its other end, target twice as far."""
    if not 30 <= k <= mm(1500) or b.busy or b.fills:
        return
    hi, lo = float(D.X[20:30, 1].max()), float(D.X[20:30, 2].min())
    _, h, l, c = (float(x) for x in D.X[k])
    up, dn = h > hi, l < lo
    s = (1 if c > hi else -1 if c < lo else 0) if up and dn else 1 if up else -1 if dn else 0
    if not s or not hi - lo > .5:
        return
    edge, stop = (hi, lo) if s > 0 else (lo, hi)
    if (since := b.mem.get(f"passed{s}")) is not None:                                   # that side needs a close back inside first
        if not (s * (D.X[since:k, 3] - edge) <= 0).any():
            return
        del b.mem[f"passed{s}"]
    goal = edge + 2.0 * (edge - stop)
    if s * (c - goal) >= 0:                                                              # already past the target
        b.mem[f"passed{s}"] = k + 1
        return
    _buy(b, D, k, s, f"9:35-9:45 range broken {_up(s)}", stop, goal)


def five_to_three(b: Book, D: Day, k: int) -> None:
    """086-1: 4 points beyond the 14:55 candle during 15:00-15:04, out at 15:15."""
    a = mm(1500)
    if not a <= k < a + 5 or b.mem.get("used"):
        return
    hi, lo = float(D.X[a - 5:a, 1].max()), float(D.X[a - 5:a, 2].min())
    _, h, l, c = (float(x) for x in D.X[k])
    up, dn = h >= hi + 4.0, l <= lo - 4.0
    s = (1 if c > hi else -1 if c < lo else 0) if up and dn else 1 if up else -1 if dn else 0
    if not s:
        return
    b.mem["used"] = True
    if hi - lo + 6.0 <= 60.0:                                                            # from the entry to the stop
        _buy(b, D, k, s, f"2:55 pm candle broken {_up(s)}", lo - 2.0 if s > 0 else hi + 2.0)


# ── gaps (three candles whose first and third do not overlap) ────────────────────────────────────────────────────────

def _gap(h, l, a: int, up: float, dn: float):
    """(+1 / -1, its near edge, its far edge) of a gap at candles a..a+2 that holds the level `up` (or `dn`), else None."""
    c = a + 2
    if h[a] < up < l[c]:
        return 1, float(l[c]), float(h[a])
    return (-1, float(h[c]), float(l[a])) if l[a] > dn > h[c] else None


def gap_engulf(b: Book, D: Day, k: int) -> None:
    """059-1: the day's first 1-minute gap through the 09:15-09:20 candle's end, a candle back into it, then a close beyond that candle's body."""
    if not 8 <= k <= mm(1045) or b.mem.get("used"):
        return
    X = D.X[:k + 1]
    o, h, l, c = X.T
    a, got = next(((a, g) for a in range(5, k - 1) if (g := _gap(h, l, a, h[:5].max(), l[:5].min()))), (0, None))
    if got is None:
        return
    s, near, far = got
    e = _touch(D, a + 3, k, s, near)
    if e is None:
        return
    body = max(o[e], c[e]) if s > 0 else min(o[e], c[e])
    for f in range(e, k + 1):
        if f > e and (c[f] - body) * s > 0:
            break
        if (c[f] - far) * s < 0:                                                         # closed through the gap: over for the day
            return
    else:
        return
    if f != k:
        return
    b.mem["used"] = True
    stop = float(l[e:k + 1].min()) - .05 if s > 0 else float(h[e:k + 1].max()) + .05
    if (c[k] - stop) * s > 0:
        _buy(b, D, k, s, f"Gap through the 9:15 candle {_up(s)}, then an engulfing candle", stop, float(c[k] + 3.0 * (c[k] - stop)))


def gap_limit(b: Book, D: Day, k: int) -> None:
    """059-2: the day's first 5-minute gap through the 09:15-09:30 candle's end, bought when NIFTY comes back to its near edge."""
    if not 30 <= k <= mm(1500) or b.mem.get("used"):
        return
    n = (k + 1) // 5
    h, l = D.X[:5 * n, 1].reshape(-1, 5).max(1), D.X[:5 * n, 2].reshape(-1, 5).min(1)
    a, got = next(((a, g) for a in range(3, n - 2) if (g := _gap(h, l, a, h[:3].max(), l[:3].min()))), (0, None))
    if got is None or k < 5 * (a + 3) or _touch(D, 5 * (a + 3), k, got[0], got[1]) != k:
        return
    s, near, _ = got
    b.mem["used"] = True
    stop = float(l[a] if s > 0 else h[a])
    if (near - stop) * s > 0:
        _buy(b, D, k, s, f"Back to the 5-minute gap through the 9:15-9:30 candle {_up(s)}", stop, near + 2.0 * (near - stop))


def _limits(b: Book, k: int, orders: list):
    """The newest of the limit orders placed before minute k (a newer one replaces an older one), if it was placed while flat and is not used up."""
    live = [x for x in orders if x[0] < k]
    if not live or b.busy or live[-1][0] < b.mem.get("free", 0) or live[-1][0] == b.mem.get("used") or live[-1][0] >= mm(1500):
        return None
    return live[-1]


def _box_breaks(D: Day) -> list:
    """029-2's orders of the day: (minute it is placed, side, level, stop)."""
    bars = D.ix.bars(5)
    n, ok = bars["n"], bars["real"]
    atr = D.ix.memo("atr5", lambda: spread(rma(true_range(*(bars[x][ok] for x in "HLC")), 14), ok, carry=True))
    z = D.i * n
    o, h, l, c, real, t = (x[z:z + n] for x in (bars["O"], bars["H"], bars["L"], bars["C"], ok, atr))
    out = []
    for j in range(12, len(c) - 1):
        if not real[j + 1]:
            break
        top, low, a, body = h[j - 12:j].max(), l[j - 12:j].min(), t[j - 1], c[j] - o[j]
        if not top - low <= 2.5 * a:
            continue
        if c[j] > top and body >= a and l[j + 1] > h[j - 1]:
            out.append((5 * (j + 2) - 1, 1, float(l[j + 1]), float(l[j]) - 2.0))
        elif c[j] < low and -body >= a and h[j + 1] < l[j - 1]:
            out.append((5 * (j + 2) - 1, -1, float(h[j + 1]), float(h[j]) + 2.0))
    return out


def box_break(b: Book, D: Day, k: int) -> None:
    """029-2: a big 5-minute candle out of an hour's narrow range leaves a gap; bought when NIFTY comes back to its edge. Up to 3 a day."""
    if k <= mm(1500) and b.fills < 3 and (x := _limits(b, k, D.memo("box", lambda: _box_breaks(D)))) and _touch(D, k, k, x[1], x[2]) == k:
        placed, s, at, stop = x
        b.mem["used"] = placed
        if (at - stop) * s > 0:
            _buy(b, D, k, s, f"Range broken {_up(s)} by a big candle, back to its gap", stop, at + 2.0 * (at - stop))


def _zones(D: Day) -> tuple[list, list]:
    """The minutes of this day in which NIFTY first came back to a 15-minute gap of the last 20 sessions (or today) or to yesterday's low / high:
    (from above, from below)."""
    ix, i, a = D.ix, D.i, max(0, D.i - 20)
    bars, n = ix.bars(15), 25
    low, high = ix.X[a:i + 1, :, 2].ravel(), ix.X[a:i + 1, :, 1].ravel()
    seen = (np.arange(375)[None, :] <= ix.last[a:i + 1, None]).ravel()
    today, down, up = (i - a) * 375, [], []
    H, L = bars["H"][a * n:], bars["L"][a * n:]
    for j in np.flatnonzero(bars["real"][a * n:]):
        if j % n < 2:
            continue
        g0 = (j // n) * 375 + 15 * (j % n + 1)
        z = min(g0 + 7500, len(low))
        if H[j - 2] < L[j] and (x := _first(seen[g0:z] & (low[g0:z] <= L[j]))) is not None and g0 + x >= today:
            down.append(g0 + x - today)
        if L[j - 2] > H[j] and (x := _first(seen[g0:z] & (high[g0:z] >= H[j]))) is not None and g0 + x >= today:
            up.append(g0 + x - today)
    if i > a:
        h0, l0, _ = _day_before(D)
        for x, hit in ((down, low[today:] <= l0), (up, high[today:] >= h0)):
            if (m := _first(seen[today:] & hit)) is not None:
                x.append(m)
    return down, up


def _turns(D: Day) -> list:
    """028-1's orders of the day: (minute it is placed, side, level, stop, the move's far end)."""
    n = D.known + 1
    h, l, c = D.X[:n, 1], D.X[:n, 2], D.X[:n, 3]
    hi, lo = swings(h, l, 3)
    top = bot = None
    trend, turns = 0, []
    for j in range(n):                                                                   # a close beyond the last swing, against the trend so far
        q = j - 3
        if q >= 3 and hi[q]:
            top = q
        if q >= 3 and lo[q]:
            bot = q
        if top is not None and c[j] > h[top]:
            if trend == -1:
                turns.append((j, 1, top))
            trend, top = 1, None
        elif bot is not None and c[j] < l[bot]:
            if trend == 1:
                turns.append((j, -1, bot))
            trend, bot = -1, None
    out = []
    for j, s, q in turns:
        if j + 1 >= n or not any(q <= x <= j for x in D.memo("zones", lambda: _zones(D))[0 if s > 0 else 1]):
            continue
        x = q + int(np.argmin(l[q:j + 1]) if s > 0 else np.argmax(h[q:j + 1]))
        end, far = (float(l[x]), float(h[x:j + 2].max())) if s > 0 else (float(h[x]), float(l[x:j + 2].min()))
        mids = [.5 * (h[a] + l[a + 2]) if s > 0 else .5 * (h[a + 2] + l[a]) for a in range(x, j) if (h[a] < l[a + 2] if s > 0 else l[a] > h[a + 2])]
        mids = [v for v in mids if (far - end) * s > 0 and (far - v) / (far - end) >= .5]                 # half the move given back, or more
        if mids:
            out.append((j + 1, s, float(max(mids) if s > 0 else min(mids)), end - 2.0 * s, far))
    return out


def turn_in_zone(b: Book, D: Day, k: int) -> None:
    """028-1: NIFTY comes to an old 15-minute gap or yesterday's high / low, turns on 1-minute candles, and is bought at the gap the turn left."""
    if 5 <= k <= mm(1500) and (x := _limits(b, k, D.memo("turns", lambda: _turns(D)))) and _touch(D, k, k, x[1], x[2]) == k:
        placed, s, at, stop, far = x
        b.mem["used"] = placed
        if (at - stop) * s > 0:
            _buy(b, D, k, s, f"Turned {_up(s)} at a 15-minute zone", stop, at + 4.0 * (at - stop), x=[at, far, False])


def to_entry(b: Book, D: Day, g: dict, m: int) -> str | None:
    """028-1: after a 1-minute close beyond the move's far end, out when NIFTY is back at the entry."""
    (at, far, armed), v = g["x"], g["view"]
    if armed and (D.X[m, 2] <= at if v > 0 else D.X[m, 1] >= at):
        return "stop at the entry"
    g["x"][2] = bool(armed or (D.X[m, 3] - far) * v > 0)
    return None


# ── sweeps on 1-hour candles ─────────────────────────────────────────────────────────────────────────────────────────

def hour_sweep(b: Book, D: Day, k: int) -> None:
    """084-1: a 1-hour candle passes the first hour's high (low) and closes back inside. Each side once, and not after an hourly close beyond it."""
    if k % 60 != 59 or not 60 < k < mm(1500) or b.busy or k <= b.mem.get("free", -1):
        return
    X = D.X
    h1, l1, closes = float(X[:60, 1].max()), float(X[:60, 2].min()), X[119:k:60, 3]
    h, l, c = float(X[k - 59:k + 1, 1].max()), float(X[k - 59:k + 1, 2].min()), float(X[k, 3])
    top = h > h1 and l1 < c < h1 and not (closes > h1).any() and not b.mem.get("P")
    low = l < l1 and l1 < c < h1 and not (closes < l1).any() and not b.mem.get("C")
    if top == low:
        return
    s, end = (-1, h) if top else (1, l)
    R = (c - end) * s
    if not R > 0 or R / c * 100.0 > .5:
        return b.saw(D, k, "the stop is over 0.5% away")
    goal = max(c - 2.0 * R, l1) if s < 0 else min(c + 2.0 * R, h1)
    if (goal - c) * s > 0:
        b.mem[_side(s)] = True
        _buy(b, D, k, s, f"First hour's {'high' if s < 0 else 'low'} swept · out on an hourly close beyond {end:,.0f}", None, goal, mm(1525), bstop=(60, end))


def _series(ix: Index, tf: int):
    """The real tf-minute candles as one chart: open, high, low, close, session, the minute it ends counted over all sessions."""
    def make():
        b = ix.bars(tf)
        j = np.flatnonzero(b["real"])
        day = j // b["n"]
        return *(b[x][j] for x in "OHLC"), day, day * 375 + np.minimum((j % b["n"] + 1) * tf - 1, ix.last[day])
    return ix.memo(("series", tf), make)


def _run_line(O, C, x: int, s: int, first: int) -> float | None:
    """The close before the run of opposite candles into candle x (it ends there or up to two candles earlier)."""
    against = (lambda q: C[q] < O[q]) if s > 0 else (lambda q: C[q] > O[q])
    w = next((q for q in (x, x - 1, x - 2) if q >= first and against(q)), None)
    if w is None:
        return None
    while w > max(0, x - 40) and against(w):
        w -= 1
    return None if against(w) else float(C[w])


def _back_to(D: Day, G, j: int, wait: int, s: int, at: float) -> int | None:
    """The minute of this day in which NIFTY first comes back to `at` within `wait` candles after candle j; None if it was before this day or not yet."""
    ix, a = D.ix, int(G[j]) + 1
    z = int(G[j + wait]) if j + wait < len(G) else D.i * 375 + D.known
    if z < D.i * 375:
        return None
    d0 = a // 375
    P = ix.X[d0:D.i + 1, :, 2 if s > 0 else 1].ravel()[a - d0 * 375:z + 1 - d0 * 375]
    seen = (np.arange(375)[None, :] <= ix.last[d0:D.i + 1, None]).ravel()[a - d0 * 375:z + 1 - d0 * 375]
    x = _first(seen & (P <= at if s > 0 else P >= at))
    return a + x - D.i * 375 if x is not None and a + x >= D.i * 375 else None


def _swept(D: Day) -> list:
    """018-2's entries of the day: (minute, side, line, stop)."""
    O, H, L, C, _, G = _series(D.ix, 60)
    hi, lo = swings(H, L, 2)
    out, top, bot, n = [], None, None, len(C)
    for j in range(n):
        q = j - 2
        if q >= 2 and hi[q]:
            top = q
        if q >= 2 and lo[q]:
            bot = q
        sides = []
        if top is not None and H[j] > H[top]:
            sides += [-1] if C[j] < H[top] else []
            top = None
        if bot is not None and L[j] < L[bot]:
            sides += [1] if C[j] > L[bot] else []
            bot = None
        if len(sides) != 1 or G[min(j + 13, n - 1)] < D.i * 375 - 375:                   # too old to matter today
            continue
        s, end = sides[0], float(L[j] if sides[0] > 0 else H[j])
        at = _run_line(O, C, j, s, 1)
        if at is None or (at - end) * s <= 0:
            continue
        for q in range(j, min(j + 7, n)):                                                # confirmed by a close beyond the line within 6 candles
            if q > j and (L[q] < end if s > 0 else H[q] > end):
                break
            if (C[q] - at) * s > 0:
                if (m := _back_to(D, G, q, 6, s, at)) is not None:
                    out.append((m, s, at, end - 5.0 * s))
                break
    return sorted(out, key=lambda x: x[0])


def _tapped(D: Day) -> list:
    """018-3's entries of the day: (minute, side, line, stop); long only."""
    O, H, L, C, day, G = _series(D.ix, 60)
    o, _, l, c, _, g15 = _series(D.ix, 15)
    body = np.r_[np.nan, sma(np.abs(C - O), 20)[:-1]]                                    # of the 20 candles before
    low = D.ix.X[..., 2].ravel()
    seen = (np.arange(375)[None, :] <= D.ix.last[:, None]).ravel()
    out = []
    for q in range(22, len(C)):
        if day[q] < D.i - 9 or day[q - 2] != day[q] or not H[q - 2] < L[q] or not C[q - 1] - O[q - 1] > 0 or not C[q - 1] - O[q - 1] >= 1.5 * body[q - 1]:
            continue
        a = int(G[q]) + 1
        tap = _first(seen[a:a + 1875] & (low[a:a + 1875] <= L[q]))                       # the gap is reached within 5 sessions
        j0 = int(np.searchsorted(g15, a + tap)) if tap is not None else len(c)
        x = j0
        for j in range(j0, min(j0 + 26, len(c))):
            x = j if l[j] < l[x] else x
            at = _run_line(o, c, x, 1, j0 - 2)
            if at is not None and c[j] > at:
                if (m := _back_to(D, g15, j, 25, 1, at)) is not None:
                    out.append((m, 1, at, float(l[x]) - 5.0))
                break
            if c[j] < H[q - 2]:                                                          # closed through the gap
                break
    return sorted(out, key=lambda x: x[0])


def line_retest(entries, say: str):
    """018-2, 018-3: bought when NIFTY comes back to the line a reversal has broken, target twice the stop."""
    def at(b: Book, D: Day, k: int) -> None:
        if not 5 <= k <= mm(1500) or not b.free(k):
            return
        for m, s, line, stop in D.memo(say, lambda: entries(D)):
            if m == k and (line - stop) * s > 0:
                return _buy(b, D, k, s, say, stop, line + 2.0 * (line - stop))
    return at


# ── bought on indicators ─────────────────────────────────────────────────────────────────────────────────────────────

def strong_call(b: Book, D: Day, k: int) -> None:
    """107-2: a 3-minute close over the Bollinger band (20, 3.5), R1 and the Supertrend, RSI over 75, Williams %R over -10; calls only."""
    if k % 3 != 2 or k >= mm(1500) or not b.free(k) or b.fills >= 10:
        return
    j, bars = b.bar(D, 3, k), D.ix.bars(3)
    C, (h0, l0, c0) = bars["C"], _day_before(D)
    hh, ll = bars["H"][max(j - 13, 0):j + 1].max(), bars["L"][max(j - 13, 0):j + 1].min()
    wr = (hh - C[j]) / (hh - ll) * -100.0 if hh > ll else -50.0
    if not (D.ix.line(3, "st", 10, 3.0)[j] == 1 and D.ix.line(3, "rsi", 14)[j] > 75 and C[j] > D.ix.line(3, "bb", 20, 3.5)[0][j]
            and C[j] > 2 * (h0 + l0 + c0) / 3.0 - l0 and wr > -10):
        return
    if got := D.by_premium(D.exps[0], "C", 250.0, k):
        b.open(D, k, [leg("C", got[0], D.exps[0], 1, stop=15)], "Over the Bollinger band, R1 and the Supertrend, RSI over 75", 1, mm(1528), flip=(3, 10, 3.0))


def steps_of_15(b: Book, D: Day, g: dict, m: int) -> str | None:
    """107-2: every 15% the option's best close has gained lifts the stop by 15% of the price paid; out on the snapshot after it is reached."""
    x = g["legs"][0]
    n = math.floor((x["best"] - x["in"]) / x["in"] * 100.0 / 15.0 + 1e-9)
    r = D.reach(x, m) if n >= 1 else None
    return "trailing stop" if r and r[1] <= x["in"] * (.85 + .15 * n) else None


def _ema_turns(ix: Index):
    """055-1 on the 15-minute chart: the signal of every candle (+1, -1, 0), the EMAs 9 and 20, and the real candles with their swings."""
    def make():
        bars = ix.bars(15)
        ok = bars["real"]
        O, H, L, C = (bars[x][ok] for x in "OHLC")
        e9, e20 = ema(C, 9), ema(C, 20)
        hi, lo, side = np.maximum(e9, e20), np.minimum(e9, e20), np.sign(C - e20)
        crosses = np.convolve(np.r_[0, side[1:] != side[:-1]].astype(int), np.ones(10, int))[:len(C)]          # of the EMA 20, in the last 10 candles
        sig, armed, back = np.zeros(len(C), int), {1: False, -1: False}, {1: False, -1: False}
        for j in range(len(C)):
            for s, beyond, across in ((1, C[j] > hi[j], C[j] < lo[j]), (-1, C[j] < lo[j], C[j] > hi[j])):
                if across:
                    armed[s] = back[s] = False
                    continue
                if armed[s] and (L[j] <= hi[j] if s > 0 else H[j] >= lo[j]):
                    back[s] = True
                if beyond and armed[s] and back[s] and (C[j] - O[j]) * s > 0:
                    sig[j], back[s] = s if crosses[j] < 3 else sig[j], False
                armed[s] = armed[s] or beyond
        return spread(sig, ok), spread(e9, ok), spread(e20, ok), (H, L, *swings(H, L, 2), np.cumsum(ok) - 1)
    return ix.memo("ema turns", make)


def ema_pullback(b: Book, D: Day, k: int) -> None:
    """055-1: a 15-minute close away from the EMAs 9 and 20 after a pullback to them. Up to 3 a day, none after two losses in a row."""
    if k % 15 != 14 or k > mm(1500) or not b.free(k) or b.fills >= 3 or b.mem.get("lost", 0) >= 2:
        return
    j, bars = b.bar(D, 15, k), D.ix.bars(15)
    sig, _, _, (H, L, hi, lo, rank) = _ema_turns(D.ix)
    s = int(sig[j]) if sig[j] == sig[j] else 0
    if not s:
        return
    c, last = float(bars["C"][j]), np.arange(max(0, j - 4), j + 1)
    last = last[bars["real"][last]]
    stop = float(bars["L"][last].min() if s > 0 else bars["H"][last].max())
    R = s * (c - stop)
    if R < 1.0:
        return
    r, (h0, l0, _) = int(rank[j]), _day_before(D)
    js = np.arange(max(0, r - 60), r - 1)                                                # swings that this candle has confirmed
    levels = [x for x in (list(H[js][hi[js]]) + [h0] if s > 0 else list(L[js][lo[js]]) + [l0]) if (x - c) * s > 0]
    goal = float(min(levels) if s > 0 else max(levels)) if levels else None
    if goal is not None and s * (goal - c) < 1.5 * R:
        return b.saw(D, k, "the next level is less than 1.5 times the stop away")
    _buy(b, D, k, s, f"Pullback to the 9 and 20 EMA, {_up(s)} again", stop, goal, x="ride" if goal is None else None)


def past_both(b: Book, D: Day, g: dict, m: int) -> str | None:
    """055-1 without a level ahead: out on a 15-minute close on the other side of both EMAs."""
    if g["x"] != "ride" or m % 15 != 14 or m > D.known:
        return None
    j, (_, e9, e20, _) = b.bar(D, 15, m), _ema_turns(D.ix)
    c = D.ix.bars(15)["C"][j]
    return "closed beyond both EMAs" if (c < min(e9[j], e20[j]) if g["view"] > 0 else c > max(e9[j], e20[j])) else None


def _volumes(D: Day, j: int, tf: int = 15) -> np.ndarray:
    """The options' volume of the last 20 candles of tf minutes up to today's candle j; NaN where it is not known."""
    b = D.before
    old = np.asarray(b["vol"], float) if b and b.get("vol") and D.i and b["date"] == D.ix.dates[D.i - 1] else np.full(375, np.nan)
    if D.i:                                                                              # the study's candles after a day's last print have one minute's volume
        m = np.arange(375)
        old = np.where((m <= D.ix.last[D.i - 1]) | (m % tf == 0), old, 0.0)
    v = np.r_[old, [D.volume(m) for m in range(tf * (j + 1))]].reshape(-1, tf).sum(1)
    return v[-20:]


def beyond_lines(b: Book, D: Day, k: int) -> None:
    """101-1: a finished 3-minute candle lies wholly above (below) the Supertrend (10, 3), the day's VWAP and the VWMA 20, from the 09:24 candle on; stop at
    its other end, counted on a 3-minute close, target twice as far."""
    if k % 3 != 2 or not 11 <= k < mm(1500) or b.fills or not b.free(k):
        return
    bars, j, n = D.ix.bars(3), b.bar(D, 3, k), k // 3 + 1
    line, way = D.ix.memo("st line 3", lambda: supertrend(bars["H"], bars["L"], bars["C"], 10, 3.0))
    H, L, C = (bars[x][j - 19:j + 1] for x in "HLC")
    s = int(way[j])
    if j < 19 or not (L[-1] > line[j] if s > 0 else H[-1] < line[j]):                    # (most candles stop here)
        return
    v = _volumes(D, n - 1, 3)
    if not np.isfinite(v).all() or not v.sum() > 0:
        return b.saw(D, k, "yesterday's option volume is not known")
    h, l, c = (bars[x][j - n + 1:j + 1] for x in "HLC")
    today = np.array([D.volume(m) for m in range(k + 1)]).reshape(-1, 3).sum(1)
    if not today.sum() > 0:
        return
    vwap, vwma = float(((h + l + c) / 3.0 * today).sum() / today.sum()), float((C * v).sum() / v.sum())
    if not (L[-1] > max(vwap, vwma) if s > 0 else H[-1] < min(vwap, vwma)):
        return
    now, stop = float(C[-1]), float(L[-1] if s > 0 else H[-1])
    if s * (now - stop) >= 1.0:
        _buy(b, D, k, s, f"3-minute candle wholly {'above' if s > 0 else 'below'} Supertrend, VWAP and VWMA · out on a 3-minute close beyond {stop:,.0f}", None,
             now + 2.0 * (now - stop), bstop=(3, stop))


def money_flow(b: Book, D: Day, k: int) -> None:
    """040-2: a 15-minute MACD (12, 26, 9) cross on the side of the Chaikin money flow (20); stop at the nearest swing, target 1.5 times that."""
    if k % 15 != 14 or k >= mm(1500) or not b.free(k):
        return
    bars, j = D.ix.bars(15), b.bar(D, 15, k)
    H, L, C = (bars[x] for x in "HLC")
    m, g = D.ix.memo("macd15", lambda: (lambda x: (x, ema(x, 9)))(ema(C, 12) - ema(C, 26)))
    s = 1 if m[j] > g[j] and m[j - 1] <= g[j - 1] else -1 if m[j] < g[j] and m[j - 1] >= g[j - 1] else 0
    if not s or j < 30:
        return
    h, l, c, v = H[j - 19:j + 1], L[j - 19:j + 1], C[j - 19:j + 1], _volumes(D, k // 15)
    if not np.isfinite(v).all() or not v.sum() > 0:
        return b.saw(D, k, "yesterday's option volume is not known")
    flow = float((np.where(h > l, ((c - l) - (h - c)) / np.where(h > l, h - l, 1.0), 0.0) * v).sum() / v.sum())
    if not flow * s > 0:
        return b.saw(D, k, "the money flow points the other way")
    now, stop = float(C[j]), None
    for q in range(j - 2, j - 31, -1):                                                   # the nearest swing beyond the price
        if (L[q] <= L[q - 2:q + 3].min() and L[q] < now) if s > 0 else (H[q] >= H[q - 2:q + 3].max() and H[q] > now):
            stop = float(L[q] if s > 0 else H[q])
            break
    if stop is None:
        stop = float(L[j - 9:j + 1].min() if s > 0 else H[j - 9:j + 1].max())
    if (now - stop) * s >= 2.0:
        _buy(b, D, k, s, f"MACD crossed {_up(s)} with the money flow", stop, now + 1.5 * (now - stop))


def _ha3(ix: Index):
    """3-minute Heikin Ashi open, high, low, close and the EMA 100 of its close."""
    def make():
        b = ix.bars(3)
        ok = b["real"]
        ha = heikin(*(b[x][ok] for x in "OHLC"))
        return [spread(x, ok) for x in (*ha, ema(ha[3], 100))]
    return ix.memo("ha3", make)


def doji_scalp(b: Book, D: Day, k: int) -> None:
    """294-1: on the EMA 100's side, a pullback of 2 or more Heikin Ashi candles, two candles back, then a doji (3rd to 5th): its break in the next
    candle is bought, stop at its other end, target as far. 10:00-12:00."""
    st = b.mem.setdefault("scan", {"side": 0, "run": 0, "after": 0, "wait": None})
    if w := st["wait"]:
        s, at, stop, first, last = w
        if k > last or (k >= first and (D.X[k, 2] < stop if s > 0 else D.X[k, 1] > stop)):
            st["wait"] = None
        elif k >= first and (D.X[k, 1] > at if s > 0 else D.X[k, 2] < at):
            st.update(run=0, after=0, wait=None)
            _buy(b, D, k, s, f"Doji after a pullback broken {_up(s)}", stop, 2.0 * at - stop)
    if k % 3 != 2:
        return
    j = b.bar(D, 3, k)
    o, h, l, c, e = (float(x[j]) for x in _ha3(D.ix))
    if e != e:
        return
    s = 1 if c > e else -1 if c < e else 0
    if s != st["side"]:
        st.update(side=s, run=0, after=0)
    if not s:
        return
    doji = abs(c - o) <= .3 * (h - l) and h > max(o, c) and min(o, c) > l and h > l
    against, onward = (c - o) * s < 0, (c - o) * s > 0
    if not st["after"]:                                                                  # counting the pullback
        if against and not doji:
            st["run"] += 1
        elif st["run"] < 2:
            st["run"] = 0
        elif onward:                                                                     # the first candle back; one of the pullback's colour does not end it
            st["after"] = 1
        return
    if against and not doji:                                                             # the pullback starts again
        st.update(run=1, after=0)
        return
    st["after"] += 1
    if st["after"] == 2 and not onward:
        st["after"] = 0
    elif st["after"] > 5:
        st.update(run=0, after=0)
    elif st["after"] > 2 and doji and b.free(k) and h - l >= 1.0 and max(k + 1, mm(1000)) <= min(k + 3, mm(1200)):
        st["wait"] = [s, h if s > 0 else l, l if s > 0 else h, max(k + 1, mm(1000)), min(k + 3, mm(1200))]


def _cloud(ix: Index):
    """Ichimoku 9, 26, 52 on 1-hour candles: Tenkan, Kijun and the two spans as computed at each candle."""
    def make():
        b = ix.bars(60)
        mid = lambda n: (rolling(b["H"], n, np.max) + rolling(b["L"], n, np.min)) / 2.0                        # noqa: E731
        t, kj = mid(9), mid(26)
        return t, kj, (t + kj) / 2.0, mid(52)
    return ix.memo("cloud", make)


def cloud_cross(b: Book, D: Day, k: int) -> None:
    """057-1: Tenkan crosses Kijun on 1-hour candles, confirmed there or one candle later by a close beyond the candle 26 back and the cloud's colour."""
    if k % 60 != 59 or k >= mm(1500) or not b.free(k):
        return
    j, bars, (t, kj, sa, sb) = b.bar(D, 60, k), D.ix.bars(60), _cloud(D.ix)
    if j < 28:
        return

    def crossed(q):
        return 1 if t[q] > kj[q] and t[q - 1] <= kj[q - 1] else -1 if t[q] < kj[q] and t[q - 1] >= kj[q - 1] else 0

    def agreed(q, s):
        return bool(bars["real"][q]) and (bars["C"][q] > bars["H"][q - 26] and sa[q] > sb[q] if s > 0 else bars["C"][q] < bars["L"][q - 26] and sa[q] < sb[q])
    q, s = j, crossed(j)
    if not s:
        q, s = j - 1, crossed(j - 1)
        if not s or agreed(q, s) or not (t[j] - kj[j]) * s > 0:
            return
    if agreed(j, s):
        stop = float(bars["L"][q] if s > 0 else bars["H"][q])
        if (D.spot(k) - stop) * s > 0:
            _buy(b, D, k, s, f"Ichimoku lines crossed {_up(s)}", stop)


def lines_back(b: Book, D: Day, g: dict, m: int) -> str | None:
    """057-1: out when the lines have crossed back at the end of a candle."""
    if m % 60 != 59 or m > D.known:
        return None
    j, (t, kj, _, _) = b.bar(D, 60, m), _cloud(D.ix)
    return "the lines crossed back" if (t[j] - kj[j]) * g["view"] < 0 else None


# ── the books ────────────────────────────────────────────────────────────────────────────────────────────────────────

BUYS, SELLS = "NIFTY_OPT", "NIFTY_OPTS"
MORE = (                                         # in the order of the owner's table: their profit over the two years, one lot
    ("330-1", SELLS, ha_channel, ha_line),
    ("090-1", BUYS, NV.tomorrow_buy(45.0, .25, None)),
    ("088-1", BUYS, NV.tomorrow_buy(62.5, .20, None)),
    ("289-1", SELLS, two_red),
    ("073-1", BUYS, premium_180),
    ("200-1", SELLS, gap_sale),
    ("107-2", BUYS, strong_call, steps_of_15),
    ("116-1", BUYS, up_ten),
    ("415-1", BUYS, bald_candle),
    ("192-1", BUYS, expiry_230),
    ("051-1", SELLS, strangle_930, both_legs),
    ("028-1", BUYS, turn_in_zone, to_entry),
    ("084-1", BUYS, hour_sweep),
    ("018-2", BUYS, line_retest(_swept, "Back to the line after a 1-hour swing was swept")),
    ("059-1", BUYS, gap_engulf),
    ("059-2", BUYS, gap_limit),
    ("055-1", BUYS, ema_pullback, past_both),
    ("040-2", BUYS, money_flow),
    ("227-2", BUYS, trap),
    ("265-2", BUYS, half_hour_retest),
    ("086-1", BUYS, five_to_three),
    ("294-1", BUYS, doji_scalp),
    ("001-1", BUYS, weekly_straddle),
    ("204-1", BUYS, rise_930),
    ("018-3", BUYS, line_retest(_tapped, "Back to the line after a 1-hour gap was reached")),
    ("185-1", BUYS, first_minute),
    ("029-2", BUYS, box_break),
    ("080-1", BUYS, range_935),
    ("057-1", BUYS, cloud_cross, lines_back),
    ("216-1", BUYS, small_body),                 # these four: only in the owner's table of one month at 10x
    ("173-1", BUYS, band_bounce),
    ("265-3", BUYS, failed_break),
    ("101-1", BUYS, beyond_lines),
)
RULES = NV.RULES + tuple(Rule(f"NV-{x[0]}", x[0], x[1], x[2], x[3] if len(x) > 3 else None) for x in MORE)
BY_ID = {r.id: r for r in RULES}
TEN = "-10X"


def rule_of(acct: str) -> tuple[Rule, int]:
    """(the rule, lots an order) of an account."""
    return BY_ID[acct.removesuffix(TEN)], 10 if acct.endswith(TEN) else 1
