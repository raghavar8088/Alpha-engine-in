"""The fifty gold option buyers (gold_options50) without any stored price: their registration, the frozen rules, and the money of a trade on a made-up day.
python test_gold_options50.py, or pytest."""
import hashlib
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np

import catalog as C
import dx_desk
import segments
import settings
from gold_options50 import engine as E
from gold_options50 import names, start
from gold_options50.rows import ACCOUNTS
from gold_options50.rows import P as Part

T0 = 1798498800                                                       # Tue 29 Dec 2026, 04:30 IST: gold's day opens
EXPIRY = 1798560000                                                   # the same day, 16:00 UTC
FROZEN = "ec402426f1b177e9d5d5b849517b759340fcbfbb58d6502a9cd5ccc4f6dd5731"


def test_registered():
    mine = [a for a in C.ACCOUNTS if a.source == C.GOB]
    assert [a.id for a in mine] == [f"GOB-{i:02d}" for i in range(1, 51)] == list(names.IDS)
    assert [line for _, line, _ in names.ROWS] == [a[0] for a in ACCOUNTS]
    assert all(tuple(a.books) == (("XAUT_OPT", "V0"),) for a in mine)
    assert settings.GOB_START_T == start.START_T and segments._start_of("XAUT_OPT", mine[0]).timestamp() == start.START_T
    assert 'getattr(C, "GOB", None)' in Path(dx_desk.__file__).read_text(encoding="utf8")                                    # the desk's own option step leaves them alone


def test_never_tuned():
    assert hashlib.sha256(repr([(a, r, [tuple(p) for p in parts]) for a, r, parts in ACCOUNTS]).encode()).hexdigest() == FROZEN


def market(path, size=100_000):
    """A gold day of 1380 minutes along `path` and Delta's options on it: strikes every 20 dollars, a bid and an ask 1% apart."""
    o = np.array([path(g) for g in range(E.MINUTES)], float)
    G = SimpleNamespace(days=[1], end=[E.MINUTES], known=E.MINUTES, o=o, h=np.maximum(o, np.append(o[1:], o[-1])), l=np.minimum(o, np.append(o[1:], o[-1])),
                        M=SimpleNamespace(atr=np.array([60.0, 60.0])), unix=lambda g: T0 + 60 * int(g), begun=lambda t: min(max((int(t) - T0) // 60 + 1, 0), E.MINUTES))
    snaps = []
    for g in range(E.MINUTES):
        left, q = EXPIRY - T0 - 60 * g, []
        for K in range(3500, 3720, 20):
            for kind, side in (("C", 1), ("P", -1)):
                mid = E.worth(o[g], K, 0.0004 * math.sqrt(max(left, 0) / 60), side) + 0.2
                q.append([f"{kind}-XAUT-{K}-291226", round(mid * 0.995, 2), round(mid * 1.005, 2), size, size])
        snaps.append({"t": T0 + 60 * g, "s": o[g], "q": q})
    return G, E.Quotes(G, snaps)


PART = Part(rule="G30", candle=1, nums=(), side=0, trend=0, moves=0, hours=0, week=0, other=0, order=0, own=0, stop=1, target=0, trail=0, even=0, hold=999, leave=0,
            pause=0, left=0, strike=-1, opt_stop=0, opt_target=0.02)


def test_target_is_filled_at_its_own_price():
    G, Q = market(lambda g: 3600 + (0 if g < 200 else 15))
    x, = E.trades(G, Q, PART, [(100, 1, 0.005, True)], 0, [530.0])
    ask, paid = Q.book[x["o"].sym][100, 1], x["buy"] * x["oz"]
    assert x["a"] == 100 and x["o"].side == 1 and x["o"].strike < 3600 and x["buy"] == ask and paid <= 530
    assert E.WHY[x["why"]] == "target" and x["b"] == 200 and x["sell"] == E.goal(ask, 0.02, 3600, 3600)
    assert math.isclose(x["net"], (x["sell"] - x["buy"] - x["fees"]) * x["oz"]) and 0.02 * paid <= x["net"] < 0.022 * paid


def test_stop_and_a_thin_book():
    G, Q = market(lambda g: 3600 + (0 if g < 200 else 70), size=100)
    x, = E.trades(G, Q, PART, [(100, -1, 0.005, True)], 0, [530.0])
    bid, ask = Q.book[x["o"].sym][100, 1], Q.book[x["o"].sym][x["b"], 0]
    assert x["o"].side == -1 and E.WHY[x["why"]] == "stop on gold" and x["net"] < 0
    assert ask * 1.0 >= x["sell"] and x["sell"] == math.floor(ask * 0.98 * 100 + 1e-6) / 100 and x["buy"] == math.ceil(bid * 1.02 * 100 - 1e-6) / 100


def test_out_before_the_option_expires():
    G, Q = market(lambda g: 3600)
    x, = E.trades(G, Q, PART, [(100, 1, 0.005, True)], 0, [530.0])
    assert E.WHY[x["why"]] == "end of the day" and G.unix(x["b"]) == EXPIRY - 30 * 60


def test_the_account_stops_in_profit():
    made = lambda a, b, s, net: {"a": a, "b": b, "s": s, "net": net}
    took, left = E.account((2, 1, 0, 0, 6), [[made(10, 50, 1, 5.0), made(60, 90, 1, 9.0)], [made(20, 40, -1, 3.0), made(1400, 1500, 1, 2.0)]], [94.0, 94.0])
    assert [(p, x["a"]) for p, x in took] == [(0, 10), (1, 1400)] and [E.LEFT[w] for _, _, w in left] == [E.LEFT[E.AGAINST], E.LEFT[E.WON]]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
