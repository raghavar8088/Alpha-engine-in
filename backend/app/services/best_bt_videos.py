"""The owner's YouTube strategies on Best Backtested Strategies (PAPER MONEY ONLY): their rules, minute by minute.

The owner, 22 Dec 2026: "add these strategies also" - the 12 option-buying strategies read from ten YouTube videos (numbers
04, 16, 19, 25, 46, 106, 109, 111, 127 and 151 of the owner's list), as backtested on 22 Jun - 21 Dec 2026. 10 of the 12 lost
money in those six months and none is proven.

Pure rules: no database, no broker and no clock here. best_bt_engine.py fills a View with what is known of the day so far and
trades the plans that come back. A rule is run again from the day's start on every new minute, so a restart changes nothing.
Minutes count from 09:15 (0). A plan:
  k, s, K, near   its key in the day, 1 call / -1 put, the strike, today's nearest expiry (True) or the one after it
  m, at           the entry's minute; the first minute in which the desk can act on it (that minute's candle has closed)
  fill            None = bought at the market when the desk sees it; a price = a resting buy-stop filled at its level
  x, xfill, why   the exit's minute once it has happened (else None); None = sold at the market; a price = its stop or target
  part            a minute: half was booked at the market when it closed (video 04; a real lot cannot be split)
"""

from __future__ import annotations

import numpy as np

SLIP = 0.12                         # the study: a stop order fills Rs 0.12 worse than its level
END = 360                           # 15:15: every trade but video 19's and 109's is out by then
nan = float("nan")


def M(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:]) - 555


def hm(m: int) -> str:
    return f"{(m + 555) // 60:02d}:{(m + 555) % 60:02d}"


def blank() -> np.ndarray:
    return np.full(375, nan)


def r100(x: float) -> int:
    return int(np.floor(x / 100 + 0.5)) * 100


class View:
    """What is known of the day so far. n = how many minutes have closed."""

    def __init__(self, day: str = ""):
        self.d, self.n = day, 0
        self.O, self.H, self.L, self.C = blank(), blank(), blank(), blank()       # NIFTY's 1-minute candles
        self.PH = self.PL = None                                                 # yesterday's high and low
        self.last15: tuple | None = None                                         # yesterday's last 15-minute candle: high, low
        self.trend30: bool | None = None                                         # video 106: is the 30-minute chart in a downtrend
        self.isexp = self.before = False                                         # today / the next trading day is an expiry
        self.close: dict[tuple[int, int], np.ndarray] = {}                       # (side, strike) -> price at each minute's end
        self.oi: dict[tuple[int, int], np.ndarray] = {}                          # (side, strike) -> open interest at each minute's end
        self.candle: dict[tuple[bool, int, int], tuple] = {}                     # (near, side, strike) -> open, high, low, close
        self.picks: dict | None = None                                           # videos 111 / 16: {"r": minute, 1: strike, -1: strike}
        self.marks: dict | None = None                                           # video 109: {1: (strike, price), -1: ...}, {} = none in range
        self.need: set = set()                                                   # option candles a rule still waits for
        self.watch: dict = {}                                                    # resting buy-stops: option -> its level
        self.guard: dict = {}                                                    # open trades: option -> its stop
        self.bare: set = set()                                                   # options a rule reads for more than a level or a stop
        self.want_pick: int | None = None

    def cf(self, m: int) -> float:
        """NIFTY's last close at or before minute m."""
        x = self.C[:m + 1]
        k = np.flatnonzero(np.isfinite(x))
        return float(x[k[-1]]) if len(k) else nan

    def atm(self, m: int) -> int:
        return int(np.floor(self.cf(m) / 50 + 0.5)) * 50

    def opt(self, s: int, K: int, near: bool = True) -> tuple | None:
        k = (near, s, int(K))
        if k not in self.candle:
            self.need.add(k)
            self.bare.add(k)
        return self.candle.get(k)

    def wait(self, s: int, K: int, near: bool = True, *, level: float | None = None, stop: float | None = None) -> None:
        """This option's next candles matter: a buy-stop rests at `level`, or an open trade has its `stop`."""
        k = (near, s, int(K))
        self.need.add(k)
        if level is None and stop is None:
            self.bare.add(k)
        if level is not None:
            self.watch[k] = min(level, self.watch.get(k, level))
        if stop is not None:
            self.guard[k] = max(stop, self.guard.get(k, stop))

    def lean(self, K: int, m: int, big: float = 1.25, even: float = 1.10) -> int | None:
        """1 support (more puts written at K), -1 resistance (more calls), 0 balanced, None unclear or not known."""
        v = []
        for s in (1, -1):
            a = self.oi.get((s, K))
            k = np.flatnonzero(np.isfinite(a[:m + 1])) if a is not None else ()
            if not len(k) or not a[k[-1]] > 0:
                return None
            v.append(float(a[k[-1]]))
        r = v[1] / v[0]
        return 1 if r >= big else (-1 if r <= 1 / big else (0 if 1 / even <= r <= even else None))


def plan(k, s, K, m, at, *, near=True, fill=None, out=None, part=None) -> dict:
    x, xfill, why = out or (None, None, None)
    return {"k": str(k), "s": int(s), "K": int(K), "near": near, "m": int(m), "at": int(at), "fill": fill, "x": x, "xfill": xfill,
            "why": why, "part": part}


def bars(V: View, n: int) -> list[tuple]:
    """NIFTY's CLOSED n-minute candles: (first minute, last minute, open, high, low, close)."""
    out = []
    for a in range(0, V.n - n + 1, n):
        w = np.flatnonzero(np.isfinite(V.C[a:a + n]))
        if len(w):
            i, j = a + w[0], a + w[-1]
            out.append((a, a + n - 1, V.O[i], np.nanmax(V.H[a:a + n]), np.nanmin(V.L[a:a + n]), V.C[j]))
    return out


def index_exit(V: View, s: int, m: int, stop, tgt, end: int = END):
    """NIFTY's stop (checked first) or target from the minute after m; at the market once that minute has closed."""
    for q in range(m + 1, min(end, V.n)):
        if not np.isfinite(V.C[q]):
            continue
        adv, fav = (V.L[q], V.H[q]) if s > 0 else (V.H[q], V.L[q])
        if stop is not None and s * (adv - stop) <= 0:
            return q, None, "index_stop"
        if tgt is not None and s * (fav - tgt) >= 0:
            return q, None, "index_target"
    return (max(end - 1, m), None, "time_exit") if V.n >= end else None


def buy_stop(V: View, o: tuple, level: float, m0: int, m1: int):
    """The first minute in [m0, m1) that traded at the level or above: (minute, fill)."""
    for m in range(m0, min(m1, V.n, 375)):
        if np.isfinite(o[1][m]) and o[1][m] >= level:
            return m, float(max(level, o[0][m]))
    return None


def option_exit(V: View, o: tuple, m: int, stop, tgt, end: int):
    """The option's own stop (checked first) or target, filled at the level (the open when it gapped through)."""
    for q in range(m + 1, min(end, V.n)):
        if not np.isfinite(o[1][q]):
            continue
        if stop is not None and o[2][q] <= stop:
            return q, float(min(stop, o[0][q])) - SLIP, "option_stop"
        if tgt is not None and o[1][q] >= tgt:
            return q, float(max(tgt, o[0][q])), "option_target"
    return (max(end - 1, m), None, "time_exit") if V.n >= end else None


# ── the rules ─────────────────────────────────────────────────────────────────────────────────────────────────────


def v46(V: View, known: dict | None = None, buf: float = 5.0) -> list[dict]:
    """46, Dhan Kannada, "10 AM candle": the 10:00-10:15 candle broken by 11:15; stop 5 points beyond its other side; 1:1;
    a stopped trade is reversed at once at 1:1.5; two hours at most."""
    a, b = M("10:00"), M("10:15")
    if V.n < b or not np.isfinite(V.H[a:b]).any():
        return []
    hi, lo = float(np.nanmax(V.H[a:b])), float(np.nanmin(V.L[a:b]))
    for m in range(b, min(M("11:15"), V.n)):
        up, dn = V.H[m] > hi, V.L[m] < lo
        if not (up or dn):
            continue
        s = (1 if V.C[m] >= V.O[m] else -1) if up and dn else (1 if up else -1)
        lvl, stop = (hi, lo - buf) if s > 0 else (lo, hi + buf)
        e = index_exit(V, s, m, stop, lvl + s * abs(lvl - stop), min(END, m + 121))
        out = [plan("1", s, V.atm(m), m, m + 1, out=e)]
        if e and e[2] == "index_stop":
            x, s2 = e[0], -s
            st2 = hi + buf if s > 0 else lo - buf
            out.append(plan("2", s2, V.atm(x), x, x + 1, out=index_exit(
                V, s2, x, st2, stop + s2 * 1.5 * abs(stop - st2), min(END, x + 121))))
        return out
    return []


def v04(V: View, known: dict | None = None) -> list[dict]:
    """04, AbhishekXTrades, "Zero to Hero, 3 steps": calls above yesterday's high, puts below its low; a 15-minute candle that
    closes back through the open of a counter candle one or two before it; half booked at 1:1, half held to 15:15."""
    if V.PH is None:
        return []
    B, out, busy = bars(V, 15), [], -1
    for j in range(1, len(B)):
        a, e, o, h, low, c = B[j]
        if a >= M("14:45") or len(out) == 3:
            break
        for s in (1, -1):
            if s * (c - (V.PH if s > 0 else V.PL)) <= 0 or e <= busy or len(out) == 3:
                continue
            counter = lambda b: s * (b[5] - b[2]) < 0  # noqa: E731, B023
            r = next((x for x in (j - 1, j - 2) if x >= 0 and counter(B[x])), None)
            if r is None or any(counter(B[x]) for x in range(r + 1, j)):
                continue
            run, x = 0, r
            while x >= 0 and counter(B[x]):
                run, x = run + 1, x - 1
            if run >= 3 or any(s * (B[x][5] - B[r][2]) > 0 for x in range(r + 1, j)) or s * (c - B[r][2]) <= 0:
                continue
            stop = low * .9997 if s > 0 else h * 1.0003
            one, two = index_exit(V, s, e, stop, c + s * abs(c - stop)), index_exit(V, s, e, stop, None)
            half = one[0] if one and one[2] == "index_target" and (two is None or two[0] > one[0]) else None
            out.append(plan(f"{hm(e + 1)}{'C' if s > 0 else 'P'}", s, V.atm(e), e, e + 1, out=two, part=half))
            busy = two[0] if two else 10 ** 6
    return out


def red_bar(V: View, limit: int) -> int | None:
    """The first red 1-minute NIFTY candle from 09:16, among the first `limit` - 1; None = not yet, -1 = there is none."""
    for k in range(1, limit):
        if k >= V.n:
            return None
        if V.C[k] < V.O[k]:
            return k
    return -1


def pick40(V: View, r: int, at: int | None = None) -> dict:
    """The call and the put priced nearest Rs 40 (Rs 25-60) when the red candle closed; on the expiry day and the day before it
    the strike nearest the money that costs Rs 60 or less. at = the minute whose prices are read (r, or the next in hand)."""
    atm, out, e = V.atm(r), {"r": r, 1: None, -1: None}, r if at is None else at
    for s in (1, -1):
        c = [(K, float(a[e])) for (q, K), a in V.close.items() if q == s and s * (K - atm) >= 0 and np.isfinite(a[e])]
        c = [(abs(K - atm), K) for K, p in c if p <= 60] if V.isexp or V.before else [(abs(p - 40), K) for K, p in c if 25 <= p <= 60]
        out[s] = min(c)[1] if c else None
    return out


def _ready(V: View, s: int, K: int, o: tuple | None, m: int) -> bool:
    """Is this option's candle of minute m in hand? If not, it is asked for again for four minutes (the candles in hand may be
    older than m, or Angel's may come late); after that the option had no trade in that minute."""
    if o is not None and np.isfinite(o[1][m]):
        return True
    if V.n <= m + 4:
        V.wait(s, K)
    return False


def _picked(V: View, limit: int) -> tuple[int, dict] | None:
    r = red_bar(V, limit)
    if r is None or r < 0:
        return None
    if V.picks is None:
        V.want_pick = r
        return None
    return r, V.picks


def _mantra(V: View, limit: int, last: int, end) -> list[dict]:
    got, out = _picked(V, limit), []
    if got is None:
        return out
    r, pk = got
    for s in (1, -1):
        if pk.get(s) is None:
            continue
        o = V.opt(s, pk[s])
        if not _ready(V, s, pk[s], o, r) or not o[1][r] > o[2][r]:
            continue
        hi, lo = float(o[1][r]), float(o[2][r])
        e = buy_stop(V, o, hi, r + 1, last)
        if not e and V.n < last:
            V.wait(s, pk[s], level=hi)
        if e:
            ex = option_exit(V, o, e[0], lo, e[1] + 2 * (hi - lo), end(e[0]))
            if ex is None:
                V.wait(s, pk[s], stop=lo)
            out.append(plan("C" if s > 0 else "P", s, pk[s], e[0], e[0] + 1, fill=e[1], out=ex))
    return out


def v111(V: View, known: dict | None = None) -> list[dict]:
    """111, Upsurge Club, "Entry 9:16, exit 9:30": the first red 1-minute candle after 9:15; the Rs 40 call and put, each bought
    above its own high of that minute; stop its low; target 1:2; everything out at 9:30."""
    return _mantra(V, 11, M("09:30"), lambda m: max(M("09:30"), m + 2))


def v16(V: View, known: dict | None = None) -> list[dict]:
    """16, Strategy in minutes: the same, but a trigger counts at any time and a trade lasts 15 minutes at most."""
    return _mantra(V, 15, M("15:00"), lambda m: min(m + 15, 375))


def v16b(V: View, known: dict | None = None) -> list[dict]:
    """111 and 16, their second idea: one side broke out; the other option lost the low of that minute and a green candle closes
    back above its middle: bought above that candle's high, stop the low, target 1:2, 15 minutes. Once a day."""
    got = _picked(V, 15)
    if got is None:
        return []
    r, pk = got
    last, c, asked = M("15:00"), [], (set(V.need), dict(V.watch))
    if pk.get(1) is None or pk.get(-1) is None:
        return []
    for s in (1, -1):
        o, q = V.opt(s, pk[s]), V.opt(-s, pk[-s])
        if not all([_ready(V, s, pk[s], o, r), _ready(V, -s, pk[-s], q, r) or q is not None]):
            continue
        if V.n < last:
            V.wait(s, pk[s])
        f = buy_stop(V, q, q[1][r], r + 1, last) if np.isfinite(q[1][r]) else None
        if not f:
            continue
        hi, lo, lost = float(o[1][r]), float(o[2][r]), False
        for m in range(r + 1, min(last, V.n)):
            if not np.isfinite(o[1][m]):
                continue
            lost = lost or o[2][m] < lo
            if lost and m >= f[0] and o[3][m] > o[0][m] and o[3][m] > (hi + lo) / 2:
                e = buy_stop(V, o, o[1][m], m + 1, last)
                if e:
                    c.append((e[0], s, e, o, float(min(lo, o[2][m]))))
                elif V.n < last:
                    V.wait(s, pk[s], level=float(o[1][m]))
                break
    if not c:
        return []
    _, s, e, o, stop = min(c, key=lambda z: z[0])
    V.need, V.watch = asked[0], asked[1]                     # it trades once a day: only this trade matters from here
    ex = option_exit(V, o, e[0], stop, e[1] + 2 * (e[1] - stop), min(e[0] + 15, 375))
    if ex is None:
        V.wait(s, pk[s], stop=stop)
    return [plan("R", s, pk[s], e[0], e[0] + 1, fill=e[1], out=ex)]


def v25(V: View, known: dict | None = None) -> list[dict]:
    """25, Strategy in minutes (a stand-in: the video uses 30-second candles and stock options): the 9:15 candle's colour picks the
    side; the at-the-money option above its own 9:15 high during 9:16; stop its low; +10%; out at 9:30."""
    if V.n < 1 or not np.isfinite(V.C[0]) or V.C[0] == V.O[0]:
        return []
    s = 1 if V.C[0] > V.O[0] else -1
    K = V.atm(0)
    o = V.opt(s, K)
    if not _ready(V, s, K, o, 0) or o[1][0] <= o[2][0]:
        return []
    e = buy_stop(V, o, o[1][0], 1, 2)
    if not e:
        if V.n < 4:
            V.wait(s, K, level=float(o[1][0]))
        return []
    ex = option_exit(V, o, e[0], float(o[2][0]), e[1] * 1.10, M("09:30"))
    if ex is None:
        V.wait(s, K, stop=float(o[2][0]))
    return [plan("1", s, K, e[0], e[0] + 1, fill=e[1], out=ex)]


def side127(V: View) -> int:
    """127: the first minute went one way and closed back through the open; 0 when it did not, or when NIFTY opened inside
    yesterday's last 15-minute candle."""
    O, H, L, C = V.O[0], V.H[0], V.L[0], V.C[0]
    s = -1 if H > O and C < O else (1 if L < O and C > O else 0)
    return 0 if not s or V.last15 is None or V.last15[1] <= O <= V.last15[0] else s


def v127(V: View, known: dict | None = None) -> list[dict]:
    """127, Rajesh Jain at Upsurge Club, "the 9:15 strategy": the at-the-money option at 9:16; +20 points on the option; stop
    the low of its first minute (the video gives no number); out at 9:30."""
    s = side127(V) if V.n >= 1 else 0
    if not s:
        return []
    K = V.atm(0)
    o = V.opt(s, K)
    if not _ready(V, s, K, o, 0):
        return []
    px = float(o[3][0])
    ex = option_exit(V, o, 0, float(o[2][0]) if o[2][0] < px else None, px + 20, M("09:30"))
    if ex is None:
        V.wait(s, K, stop=float(o[2][0]))
    return [plan("1", s, K, 0, 1, out=ex)]


def v106(V: View, known: dict | None = None) -> list[dict]:
    """106, Prajwaltrades01, "Profit in 5 min": with NIFTY's 30-minute chart in a downtrend, the at-the-money put once a minute
    of the first five closes under the day's average price (the video reads the futures' VWAP); sold five minutes later."""
    if not V.trend30:
        return []
    a = n = 0.0
    for t in range(min(5, V.n)):
        if not np.isfinite(V.C[t]):
            continue
        a, n = a + (V.H[t] + V.L[t] + V.C[t]) / 3, n + 1
        if V.C[t] < a / n:
            return [plan("1", -1, V.atm(t), t + 1, t + 1, out=(t + 5, None, "time_exit") if V.n > t + 5 else None)]
    return []


def touch19(V: View) -> int | None:
    """19, CA Sumeet Mongia: on an expiry day between 15:00 and 15:15, the strike NIFTY stood on during the minute that has just closed."""
    t = V.n - 1
    if not V.isexp or not M("15:00") <= t < M("15:15") or not np.isfinite(V.L[t]):
        return None
    K = int(np.ceil(V.L[t] / 50)) * 50
    return K if K <= V.H[t] else None


def _oi_exit(V: View, s: int, K: int, m: int):
    """151: out when NIFTY is 30 points past the strike, or within 20 points of a next round strike whose open interest leans
    against the trade."""
    for q in range(m, min(END, V.n)):
        if not np.isfinite(V.C[q]):
            continue
        adv, fav = (V.L[q], V.H[q]) if s > 0 else (V.H[q], V.L[q])
        if s * (adv - (K - s * 30)) <= 0:
            return q, None, "index_stop"
        k = 1
        while s * (fav - (K + s * 100 * k)) >= -20:
            if V.lean(K + s * 100 * k, q) == -s:
                return q, None, "oi_target"
            k += 1
    return (END - 1, None, "time_exit") if V.n >= END else None


def _break_exit(V: View, s: int, L: float, m: int):
    for q in range(m, min(END, V.n)):
        if not np.isfinite(V.C[q]):
            continue
        adv, fav = (V.L[q], V.H[q]) if s > 0 else (V.H[q], V.L[q])
        if s * (adv - (L - s * 30)) <= 0:
            return q, None, "index_stop"
        K = (int(np.floor(L / 100)) + 1) * 100 if s > 0 else (int(np.ceil(L / 100)) - 1) * 100
        while s * (fav - K) >= -20:
            if V.lean(K, q) == -s and s * (K - L) > 25:
                return q, None, "oi_target"
            K += s * 100
    return (END - 1, None, "time_exit") if V.n >= END else None


def v151(V: View, known: dict | None = None, side: int | None = None, first: bool = False, brk: bool = False) -> list[dict]:
    """151, Bullish Bharat, the option chain: NIFTY back at a round 100-point strike where more puts are written buys the call,
    where more calls are written (after a red 5-minute candle) the put; balanced strikes are not traded, and after one the next
    two strikes must agree. known = the exits the desk has booked (a restart loses the open interest between two marks)."""
    out, free, since, stood, before, lab_there = [], M("09:20"), 0, None, None, None
    B = bars(V, 5)
    for i, (a, e, o, h, low, c) in enumerate(B):
        t = e + 1
        if t < M("09:20") or t >= M("15:00"):
            continue
        K = r100(c)
        lab = V.lean(K, e)
        if abs(c - K) <= 20:
            if K != stood:
                before, stood = lab_there, K
            lab_there = lab
        if t < free:
            continue
        s, lv = 0, K
        two = lab in (1, -1) and before == 0 and V.lean(K + 100 * (1 if c > K else -1), e) == lab
        near = 30 if two else 20
        if lab in (1, -1) and abs(c - K) <= near and side in (None, lab):
            was = np.nanmax(V.H[since:t]) >= K + 30 if lab == 1 else np.nanmin(V.L[since:t]) <= K - 30
            turned = lab == 1 or (c < o and h >= K - near and c < K)
            if was and turned and (before != 0 or two):
                s = lab
        if not s and brk and V.PH is not None:
            pc = B[i - 1][5] if i else o
            for q, L in ((1, V.PH), (-1, V.PL)):
                if side in (None, q) and q * (c - L) > 0 and q * (pc - L) <= 0 and lab != -q:
                    s, lv = q, L
        if not s:
            continue
        k = hm(t)
        if known and k in known:
            ex = (int(known[k]), None, "booked")
        else:
            ex = _oi_exit(V, s, lv, t) if lv == K else _break_exit(V, s, lv, t)
        out.append(plan(k, s, K if lv == K else V.atm(e), t, t, out=ex))
        if first or ex is None:
            break
        free, since = ex[0] + 1, ex[0]
    return out


def side151(V: View, ratio: float = 1.25) -> int | None:
    """151, the opening side: which side of the at-the-money round strike added 1.25 times the other's open interest from 9:15
    to 9:20 (1 calls only, -1 puts only, 0 neither); None = not known."""
    if not np.isfinite(V.O[0]):
        return None
    K = r100(V.O[0])
    c, p = V.oi.get((1, K)), V.oi.get((-1, K))
    if c is None or p is None or not all(np.isfinite(x) for x in (c[0], c[4], p[0], p[4])):
        return None
    dc, dp = c[4] - c[0], p[4] - p[0]
    return 1 if dp > 0 and dp >= ratio * max(dc, 0) else (-1 if dc > 0 and dc >= ratio * max(dp, 0) else 0)


def v151b(V: View, known: dict | None = None) -> list[dict]:
    """151, its first steps: the opening side, then the first breakout of yesterday's high / low or support / resistance trade on
    that side. One trade a day."""
    s = side151(V) if V.n >= 5 else 0
    return v151(V, known, side=s, first=True, brk=True) if s else []


def level109(p: float) -> float:
    return round(1.5 * p / .05) * .05


def v109(V: View, known: dict | None = None) -> list[dict]:
    """109, Sanket Thakar at Upsurge Club, "no chart, no indicators": the call and the put nearest Rs 62.50 (Rs 50-75) at 9:20,
    each bought when it is up 50%; stop 50% under the price paid; held OVERNIGHT and sold at 9:25 the next trading day. On an
    expiry day next week's options."""
    out = []
    for s in (1, -1):
        mk = (V.marks or {}).get(s)
        if not mk:
            continue
        K, p = mk
        o = V.opt(s, K, near=not V.isexp)
        e = buy_stop(V, o, level109(p), 6, 375) if o is not None else None
        if not e:
            if V.n < 375 and o is not None:
                V.wait(s, K, not V.isexp, level=level109(p))
            continue
        m, px = e
        ex = None
        for q in range(m + 1, V.n):
            if np.isfinite(o[2][q]) and o[2][q] <= px / 2:
                ex = (q, float(min(px / 2, o[0][q])) - SLIP, "option_stop")
                break
        if ex is None and V.n < 375:
            V.wait(s, K, not V.isexp, stop=px / 2)
        out.append(plan("C" if s > 0 else "P", s, K, m, m + 1, near=not V.isexp, fill=px, out=ex))
    return out


def mark109(prices: dict[tuple[int, int], float], spot: float) -> dict:
    """The call and the put nearest Rs 62.50 among those at Rs 50-75; both are needed ({} = no trade today)."""
    out = {}
    for s in (1, -1):
        c = [(abs(p - 62.5), abs(K - spot), K, p) for (q, K), p in prices.items() if q == s and p is not None and 50 <= p <= 75]
        if c:
            _, _, K, p = min(c)
            out[s] = (int(K), float(p))
    return out if len(out) == 2 else {}


def carry109(stop: float, o: tuple | None, n: int):
    """109, the morning after: the stop until 9:25 (a gap below it fills at the open), then sold at the market."""
    for q in range(min(n, 10)):
        if o is not None and np.isfinite(o[2][q]) and o[2][q] <= stop:
            return q, float(min(stop, o[0][q])) - SLIP, "option_stop"
    return (10, None, "next_morning") if n >= 10 else None


def downtrend30(rows: list[tuple[float, float]], n: int = 5) -> bool:
    """106: the last two swing highs and the last two swing lows of the 30-minute candles (high, low) are both falling."""
    hi, lo = [], []
    for i in range(n, len(rows) - n):
        w = rows[i - n:i] + rows[i + 1:i + n + 1]
        if rows[i][0] > max(x[0] for x in w):
            hi.append(rows[i][0])
        if rows[i][1] < min(x[1] for x in w):
            lo.append(rows[i][1])
    return len(hi) > 1 and len(lo) > 1 and hi[-1] < hi[-2] and lo[-1] < lo[-2]


# (id, name, rule, spec) in the order of their last six months; video 19 is run by the desk itself (it needs the live price)
BOOKS: tuple[tuple[str, str, object, dict], ...] = (
    ("yt46-10am", "Video 46: 10 AM candle", v46, {"video": "46"}),
    ("yt19-3pm", "Video 19: 3 PM hero-zero", None, {"video": "19"}),
    ("yt106-vwap", "Video 106: VWAP breakdown put", v106, {"video": "106"}),
    ("yt16-mantra", "Video 16: 9:16 Mantra, any time", v16, {"video": "16"}),
    ("yt25-first", "Video 25: first candle, +10%", v25, {"video": "25"}),
    ("yt127-915", "Video 127: Rajesh Jain's 9:15", v127, {"video": "127"}),
    ("yt151-open", "Video 151: opening side by open interest", v151b, {"video": "151"}),
    ("yt111-mantra", "Video 111: 9:16 Mantra, out by 9:30", v111, {"video": "111"}),
    ("yt111-reversal", "Videos 111 + 16: the reversal", v16b, {"video": "111 + 16"}),
    ("yt109-btst", "Video 109: 9:20 mark, +50%, overnight", v109, {"video": "109", "overnight": True}),
    ("yt04-zerohero", "Video 04: Zero to Hero, 3 steps", v04, {"video": "04"}),
    ("yt151-strikes", "Video 151: round strikes by open interest", v151, {"video": "151"}),
)
RULES = {i: f for i, _n, f, _s in BOOKS}
SIDES = ("yt111-mantra", "yt16-mantra", "yt109-btst", "yt19-3pm")     # these may hold a call and a put at once; the rest one trade


def clock_end(book: str, m: int) -> int:
    """The minute by which a trade entered in minute m is out even if the candles stopped coming (two past its own limit)."""
    if book in ("yt111-mantra", "yt25-first", "yt127-915"):
        return max(M("09:30"), m + 2) + 2
    if book in ("yt16-mantra", "yt111-reversal"):
        return min(m + 15, 374) + 2
    if book == "yt106-vwap":
        return m + 7
    if book == "yt46-10am":
        return min(END, m + 121) + 2
    return END + 2


def quiet(book: str, V: View) -> str | None:
    """Why a book that has not traded will not trade any more today (None while it still may)."""
    n = V.n
    if not np.isfinite(V.O[0]):                              # the 9:15 candle is not in hand: nothing can be said yet
        return None
    if book == "yt106-vwap":
        if V.trend30 is False and n >= 1:
            return "no trade: NIFTY's 30-minute chart is not in a downtrend"
        return "no trade: no close under the average price in the first five minutes" if n >= 7 and V.trend30 is not None else None
    if book == "yt127-915" and n >= 1 and V.last15 is not None and not side127(V):
        O = V.O[0]
        return ("no trade: NIFTY opened inside yesterday's last 15-minute candle" if V.last15[1] <= O <= V.last15[0]
                else "no trade: the first minute did not cross back through the open")
    if book == "yt25-first" and n >= 4:
        return ("no trade: the option did not break its first high at 9:16" if V.C[0] != V.O[0]
                else "no trade: the 9:15 candle closed where it opened")
    if book in ("yt111-mantra", "yt16-mantra", "yt111-reversal"):
        r = red_bar(V, 11 if book == "yt111-mantra" else 15)
        if r == -1:
            return "no trade: no red candle after 9:15"
        if n >= M("09:32") and book == "yt111-mantra" or n >= M("15:02"):
            return "no trade: neither option broke its level" if book != "yt111-reversal" else "no trade: no reversal"
    if book == "yt46-10am" and n >= M("11:16"):
        return "no trade: the 10:00-10:15 candle was not broken by 11:15"
    if book == "yt19-3pm":
        if not V.isexp and n >= 1:
            return "no trade: today is not an expiry day"
        return "no trade: no strike touched with an option at Rs 5-10 by 15:15" if n >= M("15:16") else None
    if book == "yt109-btst" and V.marks == {}:
        return "no trade: no call and put at Rs 50-75 at 9:20"
    if book == "yt151-open" and n >= 6:
        s = side151(V)
        if s in (0, None):
            return "no trade: " + ("neither side added clearly more open interest" if s == 0 else "the first minutes' open interest is missing")
    if book == "yt04-zerohero" and n >= M("15:00") or book.startswith("yt151") and n >= M("15:01"):
        return "no trade: no signal today"
    if book == "yt109-btst" and n >= 375:
        return "no trade: neither option rose 50%"
    return None
