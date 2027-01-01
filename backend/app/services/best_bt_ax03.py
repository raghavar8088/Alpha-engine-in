"""AX-03's versions, the ten range breakouts and the swapped 9:15-9:30 one on Best Backtested Strategies (PAPER MONEY ONLY):
their rules, on NIFTY's closed 1-minute candles.

The owner, 22 Dec 2026: "yes, add the top 15 as paper trades only" - the 15 versions of AX-03 (the break of NIFTY's
9:30-10:00 range, AbhishekXTrades) that made the most on 23 Nov - 21 Dec 2026, out of 500 tested. They were picked after
seeing that month, and none of them is proven.

The owner, 24 Dec 2026: "yes add these 10 as paper trading books" - RANGES: the break of ten other morning ranges, each
with its own target, stop and day rule: the ten picks of a test of 3.78 crore strategies on 1,953 ranges, 3 Aug 2020 -
23 Dec 2026. They were picked after seeing all of those days; strategies picked the same way at the start of each year lost
money in 2022-2026, so none of them is proven either. Their rules are AX-03's and two more: a stop that moves, and
yesterday's direction.

The owner, 24 Dec 2026: "do this opposite, SL is TP and TP is SL ... create more optimised strategies", then "yes" to one
paper book of the 9:15-9:30 range - SWAPPED: the stop is the near level (half the range's height from the entry) and the far
one, the old stop, is no longer a target: the trade runs until 15:12. It is the most profitable of 51,840 such versions of
this range on 3 Aug 2020 - 19 Jun 2026; in the six months after that it made money, without its five best days it lost. Not
proven. Two more rules: a stop measured from the entry, and no target.

Pure rules: no database, no broker and no clock here. best_bt_engine.py hands over today's closed candles and the day's
facts, and trades what comes back. Minute by minute the rules are the backtest's own:
  range   the high and low of the minutes [win) ; a half-empty range is not traded
  gates   known when the range ends: its width in % of NIFTY, the day's side (yesterday's close, the 20-day average, the
          opening gap's direction), the size of the gap, India VIX, the weekday, the days to the option's expiry
  entry   the first minute that touches the high (call) or the low (put); or the first N-minute candle, counted from the
          range's end, that closes outside it. One trade a day. The option is bought when that minute has closed
  exits   from the next minute on: NIFTY at the stop (checked first) or at the target, if any; or the option's own price; or the
          time limit; or the square-off time. A stop that moves stands, in each minute, where the minutes before it put it
"""

from __future__ import annotations

BASE: dict = {
    "win": (570, 600),          # the range's minutes of the day, start included, end not: 9:30-10:00
    "kind": ("touch",),         # ("touch",) or ("confirm", N): a closed N-minute candle outside the range
    "tgt": ("pts", 25.0),       # ("pts", points) | ("w", x the range) | ("r", x the stop distance) | ("prem", % on the option) | None
    "stop": ("edge",),          # ("edge",) the range's other side | ("frac", part of the range back into it) | ("prem", %) |
                                # ("w", x the range) that far from the entry
    "prot": None,               # the stop moves once NIFTY was x risks in profit (1 risk = the first stop's distance):
                                # ("be", x) to the entry | ("trail", x, y) to y risks behind NIFTY's best level since the entry
    "until": 870,               # no new trade from 14:30
    "off": 912,                 # sold at 15:12
    "hold": None,               # the most minutes in a trade
    "width": None,              # ("min", % of NIFTY) | ("max", %)
    "trend": None,              # "vsprev" yesterday's close | "sma20" 20-day average | "gapdir" the opening gap | "prevday"
                                # yesterday's own direction (its close against the close before)
    "gap": None,                # ("max", %) | ("min", %)
    "vix": None,                # ("min", level) | ("max", level), at the range's end
    "day": None,                # ("skip", weekday 0-4) | ("tmax", weekdays left to the option's expiry)
    "side": None,               # 1 calls only, -1 puts only
    "strike": 0,                # +1: one strike in the money, +2 two
}
SLIP = 1.0                      # the study's entry level: 1 NIFTY point worse than the level that was touched
WAIT, SKIP, NONE, SIGNAL = "wait", "skip", "none", "signal"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

# the 15, in the order of their last month (id, name, what changes from BASE)
VERSIONS: tuple[tuple[str, str, dict], ...] = (
    ("ax03-v218", "AX-03 V218", {"win": (570, 615), "tgt": ("pts", 80.0), "until": 750, "vix": ("min", 14.0)}),
    ("ax03-v328", "AX-03 V328", {"kind": ("confirm", 10), "tgt": ("pts", 80.0), "strike": 1}),
    ("ax03-v043", "AX-03 V043", {"tgt": ("r", 0.75)}),
    ("ax03-v038", "AX-03 V038", {"tgt": ("w", 0.75)}),
    ("ax03-v295", "AX-03 V295", {"tgt": ("pts", 100.0), "until": 780}),
    ("ax03-v035", "AX-03 V035", {"tgt": ("pts", 100.0)}),
    ("ax03-v148", "AX-03 V148", {"tgt": ("w", 1.5), "hold": 45, "width": ("min", 0.25), "trend": "gapdir"}),
    ("ax03-v401", "AX-03 V401", {"tgt": ("r", 0.5), "trend": "vsprev"}),
    ("ax03-v367", "AX-03 V367", {"stop": ("prem", 30.0), "hold": 45, "day": ("skip", 4), "strike": 1}),
    ("ax03-v228", "AX-03 V228", {"kind": ("confirm", 5), "tgt": ("prem", 50.0), "trend": "sma20"}),
    ("ax03-v438", "AX-03 V438", {"tgt": ("w", 0.75), "gap": ("max", 0.5), "side": -1}),
    ("ax03-v394", "AX-03 V394", {"tgt": ("w", 1.0), "width": ("min", 0.2), "gap": ("max", 0.3)}),
    ("ax03-v209", "AX-03 V209", {"kind": ("confirm", 10), "tgt": ("r", 0.75), "off": 780, "trend": "vsprev", "day": ("tmax", 2)}),
    ("ax03-v372", "AX-03 V372", {"tgt": ("pts", 30.0), "stop": ("frac", 0.75), "side": 1}),
    ("ax03-v199", "AX-03 V199", {"tgt": ("pts", 100.0), "off": 870, "width": ("min", 0.15), "day": ("skip", 3)}),
)

# the ten ranges of 24 Dec 2026, in the order of their profit on 3 Aug 2020 - 23 Dec 2026
RANGES: tuple[tuple[str, str, dict], ...] = (
    ("rb-1045-1150", "Range 10:45-11:50", {"win": (645, 710), "tgt": ("r", 3.0), "prot": ("be", 1.0), "trend": "sma20", "strike": 2}),
    ("rb-1100-1145", "Range 11:00-11:45", {"win": (660, 705), "tgt": ("r", 5.0), "prot": ("be", 1.0), "trend": "gapdir", "strike": 2}),
    ("rb-1030-1130", "Range 10:30-11:30", {"win": (630, 690), "tgt": ("r", 3.0), "prot": ("trail", 1.0, 1.0), "until": 720, "strike": 2}),
    ("rb-0925-1100", "Range 9:25-11:00", {"win": (565, 660), "tgt": ("r", 5.0), "prot": ("trail", 1.0, 1.0), "hold": 120,
                                         "trend": "prevday", "strike": 2}),
    ("rb-1055-1140", "Range 10:55-11:40", {"win": (655, 700), "tgt": ("r", 1.0), "width": ("min", 0.25), "strike": 2}),
    ("rb-1015-1115", "Range 10:15-11:15", {"win": (615, 675), "kind": ("confirm", 5), "tgt": ("r", 3.0), "prot": ("be", 1.0),
                                          "width": ("max", 0.25), "strike": 2}),
    ("rb-1005-1125", "Range 10:05-11:25", {"win": (605, 685), "tgt": ("r", 3.0), "prot": ("trail", 1.0, 1.0), "width": ("max", 0.35),
                                          "strike": 2}),
    ("rb-1045-1135", "Range 10:45-11:35", {"win": (645, 695), "tgt": ("r", 2.0), "stop": ("frac", 0.5), "width": ("min", 0.35),
                                          "strike": 2}),
    ("rb-1050-1140", "Range 10:50-11:40", {"win": (650, 700), "tgt": ("r", 1.0), "hold": 120, "gap": ("min", 0.3), "strike": 2}),
    ("rb-1010-1125", "Range 10:10-11:25", {"win": (610, 685), "tgt": ("r", 3.0), "prot": ("trail", 1.0, 1.0), "width": ("max", 0.25),
                                          "strike": 2}),
)

# the 9:15-9:30 range with the stop and the target in each other's place (24 Dec 2026)
SWAPPED: tuple[tuple[str, str, dict], ...] = (
    ("sw-0915-0930", "Range 9:15-9:30", {"win": (555, 570), "kind": ("confirm", 5), "tgt": None, "stop": ("w", 0.5), "prot": ("be", 1.0),
                                         "trend": "gapdir", "strike": 2}),
)


def rules(spec: dict) -> dict:
    return {**BASE, **spec}


def needs(c: dict) -> set[str]:
    """The day's facts a version cannot decide without: pc (yesterday's close), ppc (the close before it), sma20, vix (at the
    range's end)."""
    out = set()
    if c["trend"] in ("vsprev", "sma20", "gapdir", "prevday") or c["gap"]:
        out.add("pc")
    if c["trend"] == "prevday":
        out.add("ppc")
    if c["trend"] == "sma20":
        out.add("sma20")
    if c["vix"]:
        out.add("vix")
    return out


def hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _gates(c: dict, f: dict, width: float, now: float, day_open: float) -> tuple[set[int], str | None]:
    """The sides this version may take today, or why it takes none."""
    if c["day"]:
        how, x = c["day"]
        if how == "skip" and f["weekday"] == x:
            return set(), f"no trades on a {DAYS[x]}"
        if how == "tmax" and f["tte"] > x:
            return set(), f"{f['tte']} trading days to the option's expiry (at most {x})"
    if c["width"]:
        how, x = c["width"]
        if (how == "min" and not width >= x) or (how == "max" and not width < x):
            return set(), f"the range is {width:.3f}% of NIFTY ({'under' if how == 'min' else 'not under'} {x:g}%)"
    if c["gap"]:
        g = abs(100 * (day_open / f["pc"] - 1))
        how, x = c["gap"]
        if (how == "max" and not g <= x) or (how == "min" and not g >= x):
            return set(), f"NIFTY opened with a {g:.2f}% gap ({'over' if how == 'max' else 'under'} {x:g}%)"
    if c["vix"]:
        how, x = c["vix"]
        if (how == "min" and not f["vix"] >= x) or (how == "max" and not f["vix"] < x):
            return set(), f"India VIX {f['vix']:.2f} is {'under' if how == 'min' else 'not under'} {x:g}"
    allow = {1, -1}
    if c["trend"]:
        v = {"vsprev": lambda: now - f["pc"], "sma20": lambda: f["pc"] - f["sma20"], "gapdir": lambda: day_open - f["pc"],
             "prevday": lambda: f["pc"] - f["ppc"]}[c["trend"]]()
        allow &= {1} if v > 0 else ({-1} if v < 0 else set())
    if c["side"]:
        allow &= {c["side"]}
    if not allow:
        return allow, "the day points the other way"
    return allow, None


def signal(c: dict, bars: dict[int, tuple], f: dict) -> dict:
    """What a version does today, from the candles closed so far. bars: {minute of the day: (open, high, low, close)}.
    {"kind": wait | skip | none | signal}, with "why", and for a signal: side, em (the entry's minute), px, stop, tgt."""
    a, b = c["win"]
    last = max(bars, default=0)
    if last < b - 1:
        return {"kind": WAIT}
    ms = [bars[m] for m in range(a, b) if m in bars]
    if len(ms) < max(1, (b - a) // 2):
        return {"kind": SKIP, "why": f"candles are missing in the {hm(a)}-{hm(b)} range"}
    R, S = max(x[1] for x in ms), min(x[2] for x in ms)
    if R <= S:
        return {"kind": SKIP, "why": "the range has no height"}
    if any(f.get(k) is None for k in needs(c)):
        return {"kind": WAIT, "why": "today's facts are not in yet"}
    W, now = R - S, bars[max(m for m in bars if m < b)][3]
    allow, why = _gates(c, f, 100 * W / now, now, bars[min(bars)][0])
    if why:
        return {"kind": SKIP, "why": why}
    end = min(c["until"], c["off"] - 10)
    hit = None
    if c["kind"][0] == "confirm":
        n = c["kind"][1]
        for x in range(b, end, n):
            if x + n > end or x + n - 1 > last:
                break
            mm = [m for m in range(x, x + n) if m in bars]
            if not mm:
                continue
            cl = bars[mm[-1]][3]
            if cl > R and 1 in allow:
                hit = (mm[-1], 1, cl + SLIP)
                break
            if cl < S and -1 in allow:
                hit = (mm[-1], -1, cl - SLIP)
                break
    else:
        for m in range(b, min(end, last + 1)):
            if m not in bars:
                continue
            o, h, low, _c = bars[m]
            up, dn = 1 in allow and h >= R, -1 in allow and low <= S
            if up or dn:
                side = (1 if abs(o - R) <= abs(o - S) else -1) if up and dn else (1 if up else -1)
                hit = (m, side, max(R, o) + SLIP if side > 0 else min(S, o) - SLIP)
                break
    if hit is None:
        if last >= end - 1:
            return {"kind": NONE, "why": f"no break of {S:,.2f}-{R:,.2f} by {hm(end)}"}
        return {"kind": WAIT, "R": R, "S": S}
    em, side, px = hit
    t = c["stop"]
    edge = S if side > 0 else R
    stop = ((R - t[1] * W) if side > 0 else (S + t[1] * W)) if t[0] == "frac" else px - side * t[1] * W if t[0] == "w" else edge
    if side * (px - stop) <= 0:
        return {"kind": SKIP, "why": "NIFTY was already beyond the stop"}
    risk, g = abs(px - stop), c["tgt"]
    tgt = None if not g or g[0] == "prem" else px + side * {"pts": g[1], "w": g[1] * W, "r": g[1] * risk}[g[0]]
    return {"kind": SIGNAL, "side": side, "em": em, "px": round(px, 2), "R": R, "S": S, "spot": bars[em][3],
            "stop": None if t[0] == "prem" else round(stop, 4), "tgt": None if tgt is None else round(tgt, 4)}


def trade_plan(c: dict, s: dict) -> dict:
    """What an open position carries: its levels and limits (saved with it, so a restart changes nothing)."""
    ax = {"em": s["em"], "seen": s["em"], "px": s["px"], "stop": s["stop"], "tgt": s["tgt"], "off": c["off"], "hold": c["hold"],
          "ptgt": c["tgt"][1] if c["tgt"] and c["tgt"][0] == "prem" else None, "pstop": c["stop"][1] if c["stop"][0] == "prem" else None,
          "R": s["R"], "S": s["S"]}
    if c["prot"]:                                           # for a stop that moves: NIFTY's best level since the entry
        ax.update(prot=list(c["prot"]), best=s["px"])
    return ax


def stop_now(ax: dict, side: int) -> tuple[float | None, str]:
    """Where the stop stands for the next minute, and what a sale there is called."""
    p = ax.get("prot")
    if not p or ax["stop"] is None:
        return ax["stop"], "index_stop"
    risk = abs(ax["px"] - ax["stop"])
    if side * (ax["best"] - ax["px"]) < p[1] * risk:
        return ax["stop"], "index_stop"
    if p[0] == "be":
        return ax["px"], "index_entry"
    trail = ax["best"] - side * p[2] * risk
    return (trail, "index_trail") if side * (trail - ax["stop"]) > 0 else (ax["stop"], "index_stop")


def index_exit(ax: dict, side: int, bars: dict[int, tuple]) -> tuple[int, str] | None:
    """The first closed minute after the last one looked at where NIFTY reached the stop (checked first) or the target. For a
    stop that moves, ax["best"] is carried on through every minute looked at."""
    for m in sorted(k for k in bars if k > ax["seen"]):
        _o, h, low, _c = bars[m]
        adv, fav = (low, h) if side > 0 else (h, low)
        stop, name = stop_now(ax, side)
        if stop is not None and side * (adv - stop) <= 0:
            return m, name
        if ax["tgt"] is not None and side * (fav - ax["tgt"]) >= 0:
            return m, "index_target"
        if ax.get("prot"):
            ax["best"] = max(ax["best"], fav) if side > 0 else min(ax["best"], fav)
    return None


def option_exit(ax: dict, entry: float, ltp: float | None) -> str | None:
    """The option's own target or stop, looked at once a minute."""
    if not ltp:
        return None
    if ax.get("ptgt") and ltp >= entry * (1 + ax["ptgt"] / 100):
        return "premium_target"
    if ax.get("pstop") and ltp <= entry * (1 - ax["pstop"] / 100):
        return "premium_stop"
    return None


def clock_exit(ax: dict, minute: int) -> str | None:
    """The square-off time, or the time limit (its last minute has closed)."""
    if minute >= int(ax.get("off") or BASE["off"]):
        return "time_exit"
    if ax.get("hold") and minute > int(ax["em"]) + int(ax["hold"]):
        return "max_hold"
    return None


def over(c: dict, s: dict, bars: dict[int, tuple], minute: int) -> bool:
    """A signal found late: has its trade already ended by now?"""
    ax = trade_plan(c, s)
    return index_exit(ax, s["side"], bars) is not None or clock_exit(ax, minute) is not None
