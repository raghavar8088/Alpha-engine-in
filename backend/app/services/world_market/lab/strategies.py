"""The BTC Strategy Lab catalogue: rule-based strategies built from World Market Info's research.

Every strategy is a Spec: identity, category, timeframe, the rules in words (what the page shows), the research it
rests on (cards, techniques, claims, analyses - including evidence AGAINST it), parameters, and the function that
implements exactly those rules on closed bars and live public data. A changed rule is a new VERSION with its own
record (research.py), never an edit of a running one.

Signals carry absolute stop and target prices; the broker sizes them (0.5% of equity at risk by default), applies
breakeven, trailing, partial exits and the time stop, and the engine applies the common no-trade conditions (stale
data, wide spread, scheduled-release blackout, the cost guard)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import config as C
from . import indicators as I
from .market import MarketData, day_start, london_open, ny_open

NAN = float("nan")
H = 3600
D = 86400

CATEGORIES = [
    ("scalping", "Scalping"), ("intraday", "Intraday"), ("momentum", "Momentum trading"),
    ("trend", "Trend following"), ("breakout", "Breakout and breakdown"), ("reversal", "Trend reversal"),
    ("mean_reversion", "Mean reversion"), ("liquidity_sweep", "Liquidity sweep"), ("smc", "Smart Money Concepts"),
    ("order_block", "Order block trading"), ("fvg", "Fair Value Gap trading"), ("open_interest", "Open interest analysis"),
    ("funding", "Funding rate strategies"), ("order_flow", "Volume and order flow"),
    ("volatility", "Volatility expansion"), ("liquidation", "Liquidation-based strategies"),
    ("squeeze", "Short and long squeeze"), ("global", "Global market correlation"),
    ("news", "News and economic events"), ("sessions", "Asian, London and New York sessions"),
    ("mtf", "Multi-timeframe confirmation"), ("levels", "Support and resistance"), ("price_action", "Price action"),
    ("onchain", "On-chain data strategies"), ("hybrid", "Hybrid and multi-factor"),
]
CAT_LABEL = dict(CATEGORIES)

MIN_STOP_TAKER = 0.0035   # 0.118% taker round trip = 0.34R at a 0.35% stop
MIN_STOP_MAKER = 0.0025   # maker entry + taker stop 0.083% = 0.33R at 0.25%

SIZING = ("Risk 0.5% of the book's current equity (Settings): contracts = risk / (stop distance x 0.001 BTC), "
          "whole contracts; a trade whose minimum size would risk more is skipped. A stop closer than 0.35% "
          "(market entry) or 0.25% (resting entry) is widened to that distance so costs stay near a third of the "
          "risk, unless the strategy states its stop exactly.")
LEVERAGE = ("Configurable (Settings, default 10x): margin = notional / leverage. A stop must sit well inside the "
            "liquidation distance (about 9.75% at 10x, clm.liquidation-distance); leverage never changes the risk.")
AVOID = ("Common to every strategy: no entry while the venue data is stale (book older than 12 s, no trade print for "
         "a minute, websocket down), the spread is wider than the Settings limit, inside the blackout around a "
         "scheduled FOMC/CPI release (card.event-wait-rule), or when round-trip costs exceed the Settings share of "
         "the risk (clm.delta-cost-of-a-round-trip).")


# ------------------------------------------------------------------------------------------------- the contracts
@dataclass
class Signal:
    side: int                         # +1 long, -1 short
    stop: float
    target: float | None
    ref: float                        # reference price at the decision (bar close, or the limit price)
    entry: str = "market"             # market | limit (post-only, maker)
    limit: float | None = None
    ttl_s: int = 0                    # a limit order not filled by then is cancelled
    be_r: float | None = 1.0          # move the stop to breakeven (after costs) once the trade is this many R up
    trail: dict | None = None         # {"kind": "atr"|"st", "tf", "n", "k", "from_r"}
    partial: tuple | None = None      # (fraction, R): take that fraction at that R with a resting limit
    max_hold_s: int = D
    note: str = ""
    feats: dict = field(default_factory=dict)

    @property
    def risk(self) -> float:
        return abs(self.ref - self.stop)

    @property
    def rr(self) -> float | None:
        return abs(self.target - self.ref) / self.risk if (self.target is not None and self.risk > 0) else None


@dataclass
class Spec:
    sid: str
    name: str
    cat: str
    tf: str
    fn: Callable
    desc: str
    rules: dict
    research: list
    params: dict = field(default_factory=dict)
    scan: str = "bar"                 # bar: at each close of tf; tick: every few seconds on live data
    exit_fn: Callable | None = None
    needs: tuple = ()                 # data a strategy cannot run without: book, flow, oi, funding, nasdaq, eth, onchain
    version: int = 1
    origin: str = "catalog"
    parent: str | None = None
    change: str | None = None
    mods: dict = field(default_factory=dict)    # a version's filters on top of its base rule (research.variant)

    @property
    def key(self) -> str:
        return f"{self.sid}@v{self.version}"


class Ctx:
    """What a strategy may read at a decision: closed bars, live book/flow, derivatives data, the market read."""

    def __init__(self, md: MarketData, now: float, intel: dict | None = None, state: dict | None = None):
        self.md = md
        self.now = now
        self.intel = intel or {}
        self.st = state if state is not None else {}

    def bars(self, tf: str):
        return self.md.bars[tf]

    @property
    def regime(self) -> str:
        return self.intel.get("regime") or "unknown"


def E(iid: str, stance: str = "supports", note: str = "") -> dict:
    return {"id": iid, "stance": stance, "note": note}


def rules(long, short, confirm, stop, target, rr, trail, be, exit_, hold, avoid="", sizing=SIZING, leverage=LEVERAGE):
    return {"long_entry": long, "short_entry": short, "confirmation": confirm, "stop": stop, "target": target,
            "rr": rr, "trailing": trail, "breakeven": be, "sizing": sizing, "leverage": leverage, "exit": exit_,
            "max_hold": hold, "avoid": (avoid + " " if avoid else "") + AVOID}


# ------------------------------------------------------------------------------------------------------ helpers
def fin(*v) -> bool:
    return I.fin(*v)


def a14(b, n=14) -> float:
    x = b.atr(n)
    return float(x[-1]) if len(x) else NAN


def enough(b, n) -> bool:
    return len(b) >= n


def make(side: int, stop: float, ref: float, *, rr: float | None = None, target: float | None = None,
         entry: str = "market", limit: float | None = None, ttl: int = 0, be: float | None = 1.0,
         trail: dict | None = None, partial: tuple | None = None, hold: int = D, note: str = "",
         min_pct: float = 0.0, max_pct: float = 0.06, feats: dict | None = None,
         min_rr: float | None = None, exact: bool = False) -> Signal | None:
    """A well-formed signal or None: the stop on the losing side, at least min_pct and at most max_pct of the price
    away (a closer stop is widened to min_pct; a wider one skips the trade), the target on the winning side.

    Cost floor (every strategy unless `exact`): a stop is at least MIN_STOP_TAKER (market entry) or MIN_STOP_MAKER
    (resting entry) from the entry, so the round trip costs about a third of the risk at most
    (clm.delta-cost-of-a-round-trip). `exact` strategies keep their stated stop; the cost guard skips them instead."""
    if entry == "limit":
        if limit is None:
            return None
        ref = limit
    if not fin(ref, stop) or ref <= 0:
        return None
    dist = (ref - stop) * side
    if dist <= 0:
        return None
    if not exact:
        min_pct = max(min_pct, MIN_STOP_MAKER if entry == "limit" else MIN_STOP_TAKER)
    if dist < min_pct * ref:
        dist = min_pct * ref
        stop = ref - side * dist
    if dist > max_pct * ref:
        return None
    if target is None and rr:
        target = ref + side * rr * dist
    if target is not None:
        if not fin(target) or (target - ref) * side <= 0:
            return None
        if min_rr is not None and abs(target - ref) / dist < min_rr - 1e-9:
            return None
    return Signal(side=side, stop=round(stop / C.TICK) * C.TICK, target=None if target is None else round(target / C.TICK) * C.TICK,
                  ref=ref, entry=entry, limit=limit, ttl_s=ttl, be_r=be, trail=trail, partial=partial,
                  max_hold_s=hold, note=note, feats={k: (round(v, 6) if isinstance(v, float) else v) for k, v in (feats or {}).items()})


def chand(tf: str, k: float, from_r: float = 1.0, n: int = 14) -> dict:
    return {"kind": "atr", "tf": tf, "n": n, "k": k, "from_r": from_r}


def once(c: Ctx, key) -> bool:
    """True the first time `key` is seen for this strategy (one signal per setup)."""
    seen = c.st.setdefault("_once", [])
    if key in seen:
        return False
    seen.append(key)
    del seen[:-50]
    return True


def crossed_up(x, level_now, level_prev=None) -> bool:
    lp = level_now if level_prev is None else level_prev
    return len(x) >= 2 and fin(x[-1], x[-2], level_now, lp) and x[-2] <= lp and x[-1] > level_now


def crossed_dn(x, level_now, level_prev=None) -> bool:
    lp = level_now if level_prev is None else level_prev
    return len(x) >= 2 and fin(x[-1], x[-2], level_now, lp) and x[-2] >= lp and x[-1] < level_now


# ================================================================================================= 1. Scalping
def s01(c: Ctx, p):
    """Order-book imbalance, maker scalp (tick scan)."""
    md, now = c.md, c.now
    imb = md.book.imbalance(p["levels"])
    if imb is None or not md.book.ok:
        return None
    hist = c.st.setdefault("imb", [])
    hist.append((now, imb))
    del hist[:-12]
    recent = [v for t, v in hist if now - t <= p["persist_s"]]
    if len(recent) < 3 or now - c.st.get("last", 0) < p["gap_s"]:
        return None
    b1, b15 = c.bars("1m"), c.bars("15m")
    if not enough(b1, 60) or not enough(b15, 60):
        return None
    bb, ss, _n = md.flow.window(now, 60)
    if bb + ss < p["min_flow"]:
        return None
    share = bb / (bb + ss)
    atr1 = a14(b1)
    px = md.book.mid
    if not fin(atr1, px) or atr1 / px < p["min_atr_pct"]:
        return None
    e20 = b1.ema(20)[-1]
    e20_15, e50_15 = b15.ema(20)[-1], b15.ema(50)[-1]
    adx15 = b15.adx(14)[0][-1]
    for side in (1, -1):
        persist = all(v * side >= p["imb"] for v in recent)
        flow_ok = (share if side > 0 else 1 - share) >= p["flow_share"]
        trend_ok = side * (b1.c[-1] - e20) > 0 and (side * (e20_15 - e50_15) >= 0 or (fin(adx15) and adx15 < 20))
        if persist and flow_ok and trend_ok:
            lim = md.book.bids[0][0] if side > 0 else md.book.asks[0][0]
            stop = lim - side * max(p["atr_k"] * atr1, p["min_stop"] * lim)
            sig = make(side, stop, lim, rr=p["rr"], entry="limit", limit=lim, ttl=p["ttl"], be=1.0,
                       hold=p["hold"], min_pct=p["min_stop"], max_pct=0.01,
                       feats={"imbalance": imb, "taker_share": share, "atr1m": atr1},
                       note=f"book imbalance {imb:+.2f} held {p['persist_s']} s, taker share {share:.2f}")
            if sig:
                c.st["last"] = now
            return sig
    return None


def s02(c: Ctx, p):
    """Aggression burst on the 1-minute tape."""
    b = c.bars("1m")
    if not enough(b, 60):
        return None
    buy, sell = b.buy, b.sell
    if np.isnan(buy[-31:]).any() or np.isnan(sell[-31:]).any():
        return None
    atr = a14(b)
    hi15, lo15 = float(np.max(b.h[-16:-1])), float(np.min(b.l[-16:-1]))
    for side, mine, other in ((1, buy, sell), (-1, sell, buy)):
        avg = float(np.mean(mine[-31:-1]))
        tot = mine[-1] + other[-1]
        if avg <= 0 or tot <= 0:
            continue
        share = mine[-1] / tot
        brk = b.c[-1] > hi15 if side > 0 else b.c[-1] < lo15
        if mine[-1] >= p["burst"] * avg and share >= p["share"] and brk:
            ext = b.l[-1] if side > 0 else b.h[-1]
            return make(side, ext - side * p["atr_buf"] * atr, b.c[-1], rr=p["rr"], be=1.0, hold=p["hold"],
                        min_pct=p["min_stop"], max_pct=p["max_stop"],
                        feats={"burst_x": mine[-1] / avg, "share": share},
                        note=f"taker {'buys' if side > 0 else 'sells'} {mine[-1] / avg:.1f}x the 30-minute average, "
                             f"{share:.0%} of the minute, 15-minute {'high' if side > 0 else 'low'} broken")
    return None


# ================================================================================================== 2. Intraday
def _today(b, t_last):
    ds = day_start(t_last)
    return np.nonzero(b.t >= ds)[0]


def s03(c: Ctx, p):
    """VWAP trend-day pullback (UTC-day VWAP)."""
    b = c.bars("15m")
    if not enough(b, 60):
        return None
    idx = _today(b, int(b.t[-1]))
    if len(idx) < p["min_bars"]:
        return None
    vw, _sd = b.vwap()
    atr = a14(b)
    adx = b.adx(14)[0][-1]
    if not fin(atr, adx, vw[-1]) or adx < p["adx"]:
        return None
    above = float(np.mean(b.c[idx] > vw[idx]))
    slope = vw[-1] - vw[idx[0] + max(0, len(idx) - 9)] if len(idx) >= 9 else 0.0
    end = day_start(int(b.t[-1])) + D - 15 * 60
    hold = max(H, int(end - c.now))
    for side in (1, -1):
        share = above if side > 0 else 1 - above
        touch = (b.l[-1] <= vw[-1] + p["touch"] * atr) if side > 0 else (b.h[-1] >= vw[-1] - p["touch"] * atr)
        held = side * (b.c[-1] - vw[-1]) > 0 and side * (b.c[-1] - b.o[-1]) > 0
        if share >= p["trend_share"] and side * slope > 0 and touch and held:
            ext = b.l[-1] if side > 0 else b.h[-1]
            stop = min(ext, vw[-1] - p["stop_k"] * atr) if side > 0 else max(ext, vw[-1] + p["stop_k"] * atr)
            return make(side, stop, b.c[-1], rr=2.0, be=1.0, trail=chand("15m", 2.0, 1.5), hold=hold,
                        min_pct=0.0025, max_pct=0.015, feats={"above_vwap_share": above, "adx15": adx},
                        note=f"trend day: {share:.0%} of today's 15m closes on the {'upper' if side > 0 else 'lower'} side of VWAP, "
                             f"pullback to VWAP held")
    return None


def x03(c: Ctx, p, pos):
    b = c.bars("15m")
    vw, _ = b.vwap()
    atr = a14(b)
    if fin(vw[-1], atr) and pos["side"] * (b.c[-1] - vw[-1]) < -p["exit_k"] * atr:
        return "VWAP lost"
    return None


# ================================================================================================== 3. Momentum
def s04(c: Ctx, p):
    b, h1 = c.bars("15m"), c.bars("1h")
    if not enough(b, 200) or not enough(h1, 60):
        return None
    roc = b.roc(p["roc_n"])
    pr = b.pct_rank("roc", lambda: roc, 960)[-1]
    r = b.rsi(14)[-1]
    rng = b.h[-1] - b.l[-1]
    vs = b.vsma(20)[-1]
    if not fin(pr, r, vs) or rng <= 0:
        return None
    pos_in_bar = (b.c[-1] - b.l[-1]) / rng
    up1h = h1.ema(20)[-1] > h1.ema(50)[-1]
    atr = a14(b)
    vol_ok = b.v[-1] >= p["vol_x"] * vs
    if pr >= p["pct"] and 60 <= r <= 80 and pos_in_bar >= 0.75 and vol_ok and up1h:
        return make(1, b.c[-1] - p["stop_k"] * atr, b.c[-1], target=None, be=1.0, trail=chand("15m", 2.5, 1.0),
                    hold=12 * H, min_pct=0.003, max_pct=0.03, feats={"roc_pct_rank": pr, "rsi": r},
                    note=f"15m rate of change in the top {100 * (1 - p['pct']):.0f}% of 10 days, RSI {r:.0f}")
    if pr <= 1 - p["pct"] and 20 <= r <= 40 and pos_in_bar <= 0.25 and vol_ok and not up1h:
        return make(-1, b.c[-1] + p["stop_k"] * atr, b.c[-1], target=None, be=1.0, trail=chand("15m", 2.5, 1.0),
                    hold=12 * H, min_pct=0.003, max_pct=0.03, feats={"roc_pct_rank": pr, "rsi": r},
                    note=f"15m rate of change in the bottom {100 * (1 - p['pct']):.0f}% of 10 days, RSI {r:.0f}")
    return None


def s05(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    line, _sig, hist = b.macd()
    e50 = b.ema(50)[-1]
    vs = b.vsma(20)[-1]
    atr = a14(b)
    if not fin(hist[-1], hist[-2], line[-1], e50, vs, atr):
        return None
    vol_ok = b.v[-1] >= p["vol_x"] * vs
    if hist[-2] <= 0 < hist[-1] and line[-1] > 0 and b.c[-1] > e50 and vol_ok:
        return make(1, b.c[-1] - 2 * atr, b.c[-1], rr=3.0, be=1.5, trail=chand("1h", 3.0, 2.0), hold=2 * D,
                    min_pct=0.004, max_pct=0.05, feats={"macd": line[-1], "hist": hist[-1]},
                    note="MACD histogram turned positive above the zero line, close above the 50-EMA, volume up")
    if hist[-2] >= 0 > hist[-1] and line[-1] < 0 and b.c[-1] < e50 and vol_ok:
        return make(-1, b.c[-1] + 2 * atr, b.c[-1], rr=3.0, be=1.5, trail=chand("1h", 3.0, 2.0), hold=2 * D,
                    min_pct=0.004, max_pct=0.05, feats={"macd": line[-1], "hist": hist[-1]},
                    note="MACD histogram turned negative below the zero line, close below the 50-EMA, volume up")
    return None


def x05(c: Ctx, p, pos):
    hist = c.bars("1h").macd()[2]
    if len(hist) > 2 and fin(hist[-1], hist[-2]) and pos["side"] * hist[-1] < 0 and pos["side"] * hist[-2] < 0:
        return "MACD histogram against the trade for 2 bars"
    return None


# ============================================================================================ 4. Trend following
def s06(c: Ctx, p):
    b = c.bars("4h")
    if not enough(b, p["ma"] + 5):
        return None
    hh, ll = b.hh(p["entry_n"])[-1], b.ll(p["entry_n"])[-1]
    ma = b.sma(p["ma"])[-1]
    atr = a14(b)
    if not fin(hh, ll, ma, atr):
        return None
    if b.c[-1] > hh and b.c[-1] > ma:
        return make(1, b.c[-1] - 2.5 * atr, b.c[-1], target=None, be=None, trail=chand("4h", 3.0, 1.0),
                    hold=30 * D, min_pct=0.01, max_pct=0.12, feats={"channel_high": hh, "sma": ma},
                    note=f"4h close {b.c[-1]:.0f} above the prior {p['entry_n']}-bar high {hh:.0f} and the {p['ma']}-bar SMA")
    if b.c[-1] < ll and b.c[-1] < ma:
        return make(-1, b.c[-1] + 2.5 * atr, b.c[-1], target=None, be=None, trail=chand("4h", 3.0, 1.0),
                    hold=30 * D, min_pct=0.01, max_pct=0.12, feats={"channel_low": ll, "sma": ma},
                    note=f"4h close {b.c[-1]:.0f} below the prior {p['entry_n']}-bar low {ll:.0f} and the {p['ma']}-bar SMA")
    return None


def x06(c: Ctx, p, pos):
    b = c.bars("4h")
    if pos["side"] > 0 and fin(b.ll(p["exit_n"])[-1]) and b.c[-1] < b.ll(p["exit_n"])[-1]:
        return f"close below the {p['exit_n']}-bar low"
    if pos["side"] < 0 and fin(b.hh(p["exit_n"])[-1]) and b.c[-1] > b.hh(p["exit_n"])[-1]:
        return f"close above the {p['exit_n']}-bar high"
    return None


def s07(c: Ctx, p):
    b = c.bars("4h")
    if not enough(b, 60):
        return None
    line, d = b.supertrend(p["n"], p["k"])
    if d[-1] == 0 or d[-2] == 0 or d[-1] == d[-2] or not fin(line[-1]):
        return None
    side = int(d[-1])
    return make(side, line[-1], b.c[-1], target=None, be=None,
                trail={"kind": "st", "tf": "4h", "n": p["n"], "k": p["k"], "from_r": 0.0}, hold=60 * D,
                min_pct=0.005, max_pct=0.12, feats={"supertrend": line[-1]},
                note=f"Supertrend({p['n']},{p['k']}) turned {'up' if side > 0 else 'down'} at the 4h close")


def x07(c: Ctx, p, pos):
    _line, d = c.bars("4h").supertrend(p["n"], p["k"])
    if len(d) and d[-1] != 0 and d[-1] != pos["side"]:
        return "Supertrend flipped (stop and reverse)"
    return None


def s08(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    e8, e21, e55 = b.ema(8)[-1], b.ema(21)[-1], b.ema(55)[-1]
    e55p = b.ema(55)[-6]
    atr = a14(b)
    if not fin(e8, e21, e55, e55p, atr):
        return None
    if e8 > e21 > e55 and e55 > e55p and b.l[-1] <= e21 and b.c[-1] > e21 and b.c[-1] > b.o[-1]:
        return make(1, min(b.l[-1], e55) - 0.2 * atr, b.c[-1], target=None, be=1.0, trail=chand("1h", 3.0, 2.0),
                    hold=7 * D, min_pct=0.004, max_pct=0.05, feats={"ema21": e21, "ema55": e55},
                    note="8/21/55-EMA ribbon aligned up; pullback to the 21-EMA closed back above it")
    if e8 < e21 < e55 and e55 < e55p and b.h[-1] >= e21 and b.c[-1] < e21 and b.c[-1] < b.o[-1]:
        return make(-1, max(b.h[-1], e55) + 0.2 * atr, b.c[-1], target=None, be=1.0, trail=chand("1h", 3.0, 2.0),
                    hold=7 * D, min_pct=0.004, max_pct=0.05, feats={"ema21": e21, "ema55": e55},
                    note="8/21/55-EMA ribbon aligned down; pullback to the 21-EMA closed back below it")
    return None


def x08(c: Ctx, p, pos):
    b = c.bars("1h")
    e55 = b.ema(55)[-1]
    if fin(e55) and pos["side"] * (b.c[-1] - e55) < 0:
        return "1h close through the 55-EMA"
    return None


# ========================================================================================= 5. Breakout/breakdown
def s09(c: Ctx, p, now_oi=None):
    b = c.bars("15m")
    n = p["range_n"]
    if not enough(b, n + 20):
        return None
    hi, lo = float(np.max(b.h[-n - 1:-1])), float(np.min(b.l[-n - 1:-1]))
    atr = a14(b)
    if not fin(atr) or hi <= lo:
        return None
    touches_hi = int(np.sum(b.h[-n - 1:-1] >= hi * (1 - p["touch"])))
    touches_lo = int(np.sum(b.l[-n - 1:-1] <= lo * (1 + p["touch"])))
    rng = b.h[-1] - b.l[-1]
    body = abs(b.c[-1] - b.o[-1])
    oi_ch = c.md.oi_change(c.now, H)
    if rng <= 0 or oi_ch is None:
        return None
    for side, lvl, touches in ((1, hi, touches_hi), (-1, lo, touches_lo)):
        beyond = side * (b.c[-1] - lvl)
        body_beyond = (b.c[-1] - max(b.o[-1], lvl)) if side > 0 else (min(b.o[-1], lvl) - b.c[-1])
        if (beyond > 0 and touches >= p["touches"] and side * (b.c[-1] - b.o[-1]) > 0 and body >= p["body"] * rng
                and body_beyond >= 0.5 * body and oi_ch > 0):
            return make(side, lvl - side * 0.5 * atr, b.c[-1], target=None, be=None, partial=(0.5, 1.5),
                        trail=chand("15m", 2.0, 1.5), hold=D, min_pct=0.0035, max_pct=0.03,
                        feats={"level": lvl, "touches": touches, "oi_1h": oi_ch},
                        note=f"momentum candle closed {'above' if side > 0 else 'below'} a {n}-bar range level touched "
                             f"{touches}x; open interest +{oi_ch * 100:.2f}% in the hour")
    return None


def s10(c: Ctx, p):
    b4, b = c.bars("4h"), c.bars("1h")
    if not enough(b4, 12) or not enough(b, 30):
        return None
    rngs = b4.h[-7:] - b4.l[-7:]
    nr7 = rngs[-1] == rngs.min() and np.sum(rngs == rngs[-1]) == 1
    inside = b4.h[-1] <= b4.h[-2] and b4.l[-1] >= b4.l[-2]
    t4_end = int(b4.t[-1]) + 4 * H
    if not (nr7 and inside) or c.now - t4_end > p["window_h"] * H:
        return None
    hi, lo = float(b4.h[-1]), float(b4.l[-1])
    for side, lvl, opp in ((1, hi, lo), (-1, lo, hi)):
        if side * (b.c[-1] - lvl) > 0 and once(c, ("nr7", int(b4.t[-1]))):
            return make(side, opp, b.c[-1], rr=2.0, be=1.0, hold=3 * D, min_pct=0.006, max_pct=0.05,
                        feats={"nr7_high": hi, "nr7_low": lo},
                        note=f"1h close beyond the NR7 inside 4h bar ({lo:.0f}-{hi:.0f})")
    return None


# ============================================================================================ 6. Trend reversal
def s11(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    sh, sl = b.swings(3, 3)
    r = b.rsi(14)
    atr = a14(b)
    for side, sw in ((1, sl), (-1, sh)):
        pts = I.last_valid(sw, 2)
        if len(pts) < 2:
            continue
        (i2, v2), (i1, v1) = pts[0], pts[1]
        j2, j1 = i2 - 3, i1 - 3                       # the swing bars themselves
        if not (8 <= j2 - j1 <= 40) or len(b) - 1 - i2 > 10 or not fin(r[j1], r[j2]):
            continue
        div = (v2 < v1 and r[j2] > r[j1] + 3 and r[j2] < 40) if side > 0 else (v2 > v1 and r[j2] < r[j1] - 3 and r[j2] > 60)
        trig = b.c[-1] > b.h[j2] if side > 0 else b.c[-1] < b.l[j2]
        if div and trig and side * (b.c[-1] - b.ema(9)[-1]) > 0 and once(c, ("div", int(b.t[j2]))):
            return make(side, v2 - side * 0.3 * atr, b.c[-1], rr=2.5, be=1.0, hold=3 * D, min_pct=0.004,
                        max_pct=0.05, feats={"rsi_first": r[j1], "rsi_second": r[j2]},
                        note=f"{'bullish' if side > 0 else 'bearish'} RSI divergence: price {v1:.0f}->{v2:.0f}, "
                             f"RSI {r[j1]:.0f}->{r[j2]:.0f}; confirmed by a close beyond the swing bar")
    return None


_PAT = {}


def _patterns():
    if not _PAT:
        from app.services import commodity_patterns as P     # the repo's detectors: never a third copy
        _PAT["P"] = P
    return _PAT["P"]


def s12(c: Ctx, p):
    """Reuses commodity_patterns.double_top_bottom and head_shoulders (with their pivot rules). The detectors report a
    pattern on every bar after its neckline broke, so a signal needs the PREVIOUS close on the other side of the
    neckline (the first close through it) and each pattern (its pivots) trades once."""
    import re
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    P = _patterns()
    bars = b.candles(p["lookback"])
    for fn_name, params in (("double_top_bottom", {"pivot": 3, "min_sep": 8, "level_tol": p["level_tol"],
                                                   "target_atr": 3.0, "stop_atr": 1.5}),
                            ("head_shoulders", {"pivot": 3, "shoulder_tol": 0.01, "target_atr": 3.0, "stop_atr": 1.5})):
        spec = P.PatternSpec(strategy_id="BSL-12", name=fn_name, family="chart", template=fn_name, timeframe="1h",
                             rationale="", params=params)
        ps = getattr(P, fn_name)(spec, bars)
        if not ps:
            continue
        m = re.search(r"neckline ([0-9.]+)", ps.rationale)
        if not m:
            continue
        neck = float(m.group(1))
        side = 1 if ps.side == "BUY" else -1
        first = side * (b.c[-2] - neck) <= 0 < side * (b.c[-1] - neck)
        ident = (ps.pattern, ps.rationale.split(" neckline")[0])
        if first and once(c, ident):
            return make(side, ps.stoploss, b.c[-1], target=ps.target, be=1.0, hold=4 * D, min_pct=0.004,
                        max_pct=0.05, min_rr=1.5, feats={"pattern": ps.pattern, "neckline": neck}, note=ps.rationale[:200])
    return None


# ============================================================================================ 7. Mean reversion
def s13(c: Ctx, p):
    b, h1 = c.bars("15m"), c.bars("1h")
    if not enough(b, 80) or not enough(h1, 40):
        return None
    mid, up, lo, _w = b.bb(p["bb_n"], p["bb_k"])
    r = b.rsi(p["rsi_n"])[-1]
    adx15, adx1h = b.adx(14)[0][-1], h1.adx(14)[0][-1]
    atr = a14(b)
    if not fin(mid[-1], r, adx15, adx1h, atr) or adx15 >= p["adx15"] or adx1h >= p["adx1h"]:
        return None
    if b.c[-1] < lo[-1] and r < p["rsi_lo"]:
        return make(1, b.l[-1] - 1.5 * atr, b.c[-1], target=mid[-1], be=None, hold=8 * 900, min_pct=0.0025,
                    max_pct=0.03, min_rr=0.8, feats={"rsi13": r, "adx15": adx15},
                    note=f"close below the lower Bollinger(30,2) band with RSI(13) {r:.0f}; range (ADX {adx15:.0f})")
    if b.c[-1] > up[-1] and r > p["rsi_hi"]:
        return make(-1, b.h[-1] + 1.5 * atr, b.c[-1], target=mid[-1], be=None, hold=8 * 900, min_pct=0.0025,
                    max_pct=0.03, min_rr=0.8, feats={"rsi13": r, "adx15": adx15},
                    note=f"close above the upper Bollinger(30,2) band with RSI(13) {r:.0f}; range (ADX {adx15:.0f})")
    return None


def x13(c: Ctx, p, pos):
    b = c.bars("15m")
    mid = b.bb(p["bb_n"], p["bb_k"])[0][-1]
    if fin(mid) and pos["side"] * (b.c[-1] - mid) >= 0:
        return "back at the middle band"
    return None


def s14(c: Ctx, p):
    b = c.bars("5m")
    if not enough(b, 60):
        return None
    m, up, lo = b.kc(p["kc_n"], p["kc_k"])
    r = b.rsi(p["rsi_n"])[-1]
    if not fin(m[-1], r):
        return None
    if b.l[-1] <= lo[-1] and r < p["rsi_lo"]:
        lim = round(min(lo[-1], b.c[-1]) / C.TICK) * C.TICK       # at the band, or the close if it closed beyond
        return make(1, lim * (1 - p["stop"]), lim, rr=p["rr"], entry="limit", limit=lim, ttl=3 * 300, be=None,
                    hold=4 * H, max_pct=0.01, exact=True, feats={"rsi": r},
                    note=f"price at the lower Keltner band with RSI {r:.0f}: resting buy at the band")
    if b.h[-1] >= up[-1] and r > p["rsi_hi"]:
        lim = round(max(up[-1], b.c[-1]) / C.TICK) * C.TICK
        return make(-1, lim * (1 + p["stop"]), lim, rr=p["rr"], entry="limit", limit=lim, ttl=3 * 300, be=None,
                    hold=4 * H, max_pct=0.01, exact=True, feats={"rsi": r},
                    note=f"price at the upper Keltner band with RSI {r:.0f}: resting sell at the band")
    return None


def s15(c: Ctx, p):
    b, b15 = c.bars("5m"), c.bars("15m")
    if not enough(b, 60) or not enough(b15, 40):
        return None
    if len(_today(b, int(b.t[-1]))) < 12:
        return None
    vw, sd = b.vwap()
    r = b.rsi(14)[-1]
    adx15 = b15.adx(14)[0][-1]
    atr = a14(b)
    if not fin(vw[-1], sd[-1], r, adx15, atr) or sd[-1] <= 0 or adx15 >= p["adx"]:
        return None
    buy, sell = b.buy[-1], b.sell[-1]
    flow_ok = fin(buy, sell) and buy + sell > 0
    for side in (1, -1):
        band = vw[-1] - side * p["k"] * sd[-1]
        beyond = side * (band - b.c[-1]) > 0
        rsi_ok = r < 25 if side > 0 else r > 75
        if beyond and rsi_ok:
            if flow_ok:
                push = (sell if side > 0 else buy) / (buy + sell)
                if push > p["max_push"]:
                    return None
            ext = b.l[-1] if side > 0 else b.h[-1]
            return make(side, ext - side * 0.5 * atr, b.c[-1], target=vw[-1], be=None, hold=2 * H,
                        min_pct=0.003, max_pct=0.02, min_rr=1.0, feats={"z": (b.c[-1] - vw[-1]) / sd[-1], "rsi": r},
                        note=f"close {abs(b.c[-1] - vw[-1]) / sd[-1]:.1f} standard deviations from today's VWAP, RSI {r:.0f}, range")
    return None


# =========================================================================================== 8. Liquidity sweep
def s16(c: Ctx, p):
    b = c.bars("15m")
    n = p["n"]
    if not enough(b, n + 30):
        return None
    lo = float(np.min(b.l[-n - 3:-3]))
    hi = float(np.max(b.h[-n - 3:-3]))
    atr = a14(b)
    vs = b.vsma(20)[-1]
    rng = b.h[-1] - b.l[-1]
    if not fin(atr, vs) or rng <= 0 or b.v[-1] < p["vol_x"] * vs:
        return None
    lw = (min(b.o[-1], b.c[-1]) - b.l[-1]) / rng
    uw = (b.h[-1] - max(b.o[-1], b.c[-1])) / rng
    if b.l[-1] < lo * (1 - p["pierce"]) and b.c[-1] > lo and lw >= 0.5:
        stop = b.l[-1] - 0.15 * atr
        tgt = min(hi, b.c[-1] + 3 * (b.c[-1] - stop))
        return make(1, stop, b.c[-1], target=tgt, be=1.0, hold=D, min_pct=0.003, max_pct=0.03, min_rr=1.5,
                    feats={"swept": lo}, note=f"swept the {n}-bar low {lo:.0f} and closed back above it on volume")
    if b.h[-1] > hi * (1 + p["pierce"]) and b.c[-1] < hi and uw >= 0.5:
        stop = b.h[-1] + 0.15 * atr
        tgt = max(lo, b.c[-1] - 3 * (stop - b.c[-1]))
        return make(-1, stop, b.c[-1], target=tgt, be=1.0, hold=D, min_pct=0.003, max_pct=0.03, min_rr=1.5,
                    feats={"swept": hi}, note=f"swept the {n}-bar high {hi:.0f} and closed back below it on volume")
    return None


def s17(c: Ctx, p):
    b = c.bars("5m")
    t = int(b.t[-1]) + 300 if len(b) else 0
    if not enough(b, 120):
        return None
    ds = day_start(t)
    lo_t = london_open(t)
    if not (lo_t <= t <= lo_t + 3 * H):
        return None
    asia = (b.t >= ds) & (b.t < ds + 7 * H)
    if asia.sum() < 70:
        return None
    ahi, alo = float(b.h[asia].max()), float(b.l[asia].min())
    mid = (ahi + alo) / 2
    atr = a14(b)
    hold = max(H, int(ds + 16 * H - c.now))
    if b.h[-1] > ahi * (1 + p["pierce"]) and b.c[-1] < ahi:
        return make(-1, b.h[-1] + 0.1 * atr, b.c[-1], target=mid, be=1.0, hold=hold, min_pct=0.002, max_pct=0.02,
                    min_rr=1.2, feats={"asia_high": ahi, "asia_low": alo},
                    note=f"London swept the Asian high {ahi:.0f} and closed back inside")
    if b.l[-1] < alo * (1 - p["pierce"]) and b.c[-1] > alo:
        return make(1, b.l[-1] - 0.1 * atr, b.c[-1], target=mid, be=1.0, hold=hold, min_pct=0.002, max_pct=0.02,
                    min_rr=1.2, feats={"asia_high": ahi, "asia_low": alo},
                    note=f"London swept the Asian low {alo:.0f} and closed back inside")
    return None


# ========================================================================================= 9. Smart Money Concepts
def s18(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 120):
        return None
    sh, sl = b.swings(2, 2)
    highs, lows = I.last_valid(sh, 3), I.last_valid(sl, 3)
    atr = a14(b)
    if len(highs) < 2 or len(lows) < 2 or not fin(atr):
        return None
    # bullish CHoCH: falling swing highs, then a close above the latest one
    (ih, vh), (_ih2, vh2) = highs[0], highs[1]
    if vh < vh2 and crossed_up(b.c, vh):
        k0 = ih - 2
        leg_lo = float(np.min(b.l[k0:]))
        leg_hi = float(b.h[-1])
        lim = leg_hi - p["ote"] * (leg_hi - leg_lo)
        stop = leg_lo - 0.1 * atr
        tgt = leg_hi + 0.27 * (leg_hi - leg_lo)
        if once(c, ("choch", 1, int(b.t[ih]))):
            return make(1, stop, b.c[-1], target=max(tgt, lim + 2 * (lim - stop)), entry="limit", limit=round(lim / C.TICK) * C.TICK,
                        ttl=16 * 900, be=1.0, hold=2 * D, min_pct=0.0025, max_pct=0.03,
                        feats={"leg_low": leg_lo, "leg_high": leg_hi},
                        note=f"change of character: close above the last lower high {vh:.0f}; buy the {p['ote']:.3f} retracement")
    (il, vl), (_il2, vl2) = lows[0], lows[1]
    if vl > vl2 and crossed_dn(b.c, vl):
        k0 = il - 2
        leg_hi = float(np.max(b.h[k0:]))
        leg_lo = float(b.l[-1])
        lim = leg_lo + p["ote"] * (leg_hi - leg_lo)
        stop = leg_hi + 0.1 * atr
        tgt = leg_lo - 0.27 * (leg_hi - leg_lo)
        if once(c, ("choch", -1, int(b.t[il]))):
            return make(-1, stop, b.c[-1], target=min(tgt, lim - 2 * (stop - lim)), entry="limit", limit=round(lim / C.TICK) * C.TICK,
                        ttl=16 * 900, be=1.0, hold=2 * D, min_pct=0.0025, max_pct=0.03,
                        feats={"leg_low": leg_lo, "leg_high": leg_hi},
                        note=f"change of character: close below the last higher low {vl:.0f}; sell the {p['ote']:.3f} retracement")
    return None


def s19(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    sh, sl = b.swings(3, 3)
    highs, lows = I.last_valid(sh, 2), I.last_valid(sl, 2)
    atr = a14(b)
    if len(highs) < 2 or len(lows) < 2 or not fin(atr):
        return None
    st = c.st
    up = highs[0][1] > highs[1][1] and lows[0][1] > lows[1][1]
    dn = highs[0][1] < highs[1][1] and lows[0][1] < lows[1][1]
    if up and crossed_up(b.c, highs[0][1]):
        st["bos"] = (1, highs[0][1], len(b) - 1, int(b.t[-1]))
    elif dn and crossed_dn(b.c, lows[0][1]):
        st["bos"] = (-1, lows[0][1], len(b) - 1, int(b.t[-1]))
    bos = st.get("bos")
    if not bos:
        return None
    side, lvl, _i, tb = bos
    age = (int(b.t[-1]) - tb) // 3600
    if age < 1 or age > p["retest_bars"]:
        return None
    touch = (b.l[-1] <= lvl + 0.2 * atr and b.l[-1] >= lvl - 0.3 * atr) if side > 0 else \
            (b.h[-1] >= lvl - 0.2 * atr and b.h[-1] <= lvl + 0.3 * atr)
    if touch and side * (b.c[-1] - lvl) > 0 and once(c, ("bos", tb)):
        st["bos"] = None
        ext = b.l[-1] if side > 0 else b.h[-1]
        return make(side, ext - side * 0.2 * atr, b.c[-1], rr=2.5, be=1.0, hold=3 * D, min_pct=0.005, max_pct=0.05,
                    feats={"level": lvl}, note=f"break of structure at {lvl:.0f}, retested and held")
    return None


# =============================================================================================== 10. Order block
def s20(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 120):
        return None
    atr = a14(b)
    sh, sl = b.swings(3, 3)
    if not fin(atr):
        return None
    st = c.st
    # find a fresh order block: the last opposite candle before an impulse of >= 2 ATR over <= 3 bars that broke structure
    k = len(b) - 1
    for side in (1, -1):
        move = side * (b.c[k] - b.o[k - 2])
        prev_sw = I.last_valid(sh if side > 0 else sl, 1, upto=k - 3)
        if move >= p["impulse_atr"] * atr and prev_sw and side * (b.c[k] - prev_sw[0][1]) > 0:
            for j in range(k - 2, k - 8, -1):
                if side * (b.c[j] - b.o[j]) < 0:       # the last opposite-coloured candle before the impulse
                    st["ob"] = {"side": side, "hi": float(b.h[j]), "lo": float(b.l[j]), "t": int(b.t[j]),
                                "made": int(b.t[k]), "imp": float(b.h[k] if side > 0 else b.l[k])}
                    break
    ob = st.get("ob")
    if not ob:
        return None
    side = ob["side"]
    if (int(b.t[-1]) - ob["made"]) // 3600 > p["valid_bars"] or side * (b.c[-1] - (ob["lo"] if side > 0 else ob["hi"])) < 0:
        st["ob"] = None
        return None
    if int(b.t[-1]) == ob["made"]:
        return None
    near = (b.l[-1] <= ob["hi"] + 0.5 * atr) if side > 0 else (b.h[-1] >= ob["lo"] - 0.5 * atr)
    if near and once(c, ("ob", ob["t"])):
        lim = ob["hi"] if side > 0 else ob["lo"]
        stop = (ob["lo"] - 0.15 * atr) if side > 0 else (ob["hi"] + 0.15 * atr)
        st["ob"] = None
        return make(side, stop, lim, rr=2.5, entry="limit", limit=lim, ttl=6 * H, be=1.0, hold=3 * D,
                    min_pct=0.003, max_pct=0.04, feats={"ob_high": ob["hi"], "ob_low": ob["lo"]},
                    note=f"price returned toward the {'bullish' if side > 0 else 'bearish'} order block {ob['lo']:.0f}-{ob['hi']:.0f}")
    return None


# ======================================================================================================== 11. FVG
def s21(c: Ctx, p):
    b, h1 = c.bars("15m"), c.bars("1h")
    if not enough(b, 60) or not enough(h1, 60):
        return None
    atr = a14(b)
    if not fin(atr):
        return None
    up1h = h1.ema(20)[-1] > h1.ema(50)[-1]
    st = c.st
    i = len(b) - 1
    bull_gap = b.l[i] - b.h[i - 2]
    bear_gap = b.l[i - 2] - b.h[i]
    if up1h and bull_gap >= p["min_gap"] * b.c[i] and (b.c[i - 1] - b.o[i - 1]) >= p["body_atr"] * atr:
        st["fvg"] = {"side": 1, "top": float(b.l[i]), "bot": float(b.h[i - 2]), "t": int(b.t[i])}
    elif (not up1h) and bear_gap >= p["min_gap"] * b.c[i] and (b.o[i - 1] - b.c[i - 1]) >= p["body_atr"] * atr:
        st["fvg"] = {"side": -1, "top": float(b.l[i - 2]), "bot": float(b.h[i]), "t": int(b.t[i])}
    g = st.get("fvg")
    if not g or g["t"] != int(b.t[-1]):
        return None
    side = g["side"]
    mid = round((g["top"] + g["bot"]) / 2 / C.TICK) * C.TICK
    stop = (g["bot"] - 0.5 * atr) if side > 0 else (g["top"] + 0.5 * atr)
    return make(side, stop, mid, rr=2.0, entry="limit", limit=mid, ttl=12 * 900, be=1.0, hold=12 * H,
                min_pct=0.0025, max_pct=0.03, feats={"gap_top": g["top"], "gap_bottom": g["bot"]},
                note=f"{'bullish' if side > 0 else 'bearish'} fair-value gap {g['bot']:.0f}-{g['top']:.0f} with the 1h trend; resting order at its midpoint")


# ==================================================================================================== 12. OI
def s22(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 60):
        return None
    oi4 = c.md.oi_change(c.now, 4 * H)
    fpr = c.md.funding_pct_rank(90)
    atr = a14(b)
    e20 = b.ema(20)[-1]
    if oi4 is None or not fin(atr, e20):
        return None
    p4 = b.c[-1] / b.c[-5] - 1.0
    fund_ok = fpr is None or 0.2 <= fpr <= 0.8
    for side in (1, -1):
        trend = side * p4 >= p["px"] and oi4 >= p["oi"]
        pull = (b.l[-1] <= e20 and b.c[-1] > e20) if side > 0 else (b.h[-1] >= e20 and b.c[-1] < e20)
        if trend and pull and fund_ok:
            return make(side, b.c[-1] - side * 1.5 * atr, b.c[-1], rr=2.5, be=1.0, hold=2 * D, min_pct=0.004,
                        max_pct=0.04, feats={"price_4h": p4, "oi_4h": oi4, "funding_rank": fpr},
                        note=f"price {p4 * 100:+.2f}% and open interest {oi4 * 100:+.2f}% over 4h (new positions), pullback to the 20-EMA held")
    return None


def s23(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 40):
        return None
    oi12 = c.md.oi_change(c.now, 12 * H)
    atr = a14(b)
    if oi12 is None or not fin(atr):
        return None
    w = slice(-13, -1)
    hi, lo = float(np.max(b.h[w])), float(np.min(b.l[w]))
    flat = abs(b.c[-2] / b.c[-13] - 1.0) <= p["flat"] and (hi - lo) <= p["range_atr"] * atr
    if not (flat and oi12 >= p["oi"]):
        return None
    mid = (hi + lo) / 2
    for side, lvl in ((1, hi), (-1, lo)):
        if side * (b.c[-1] - lvl) > 0:
            return make(side, mid, b.c[-1], rr=2.0, be=1.0, hold=D, min_pct=0.004, max_pct=0.03,
                        feats={"oi_12h": oi12, "range_high": hi, "range_low": lo},
                        note=f"open interest {oi12 * 100:+.1f}% while price sat in a 12h range; broke {'up' if side > 0 else 'down'}")
    return None


# ================================================================================================ 13. Funding
def s24(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 80):
        return None
    fr, fpr = c.md.funding_rate, c.md.funding_pct_rank(90)
    oi7 = c.md.oi_change(c.now, 7 * D)
    atr = a14(b)
    e20 = b.ema(20)[-1]
    if fr is None or fpr is None or oi7 is None or not fin(atr, e20):
        return None
    hi48, lo48 = float(np.max(b.h[-48:])), float(np.min(b.l[-48:]))
    recent_hi = float(np.max(b.h[-12:])) >= hi48
    recent_lo = float(np.min(b.l[-12:])) <= lo48
    if fpr >= p["hi"] and oi7 > 0 and recent_hi and crossed_dn(b.c, e20):
        return make(-1, hi48 + 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.005, max_pct=0.05,
                    feats={"funding": fr, "funding_rank": fpr, "oi_7d": oi7},
                    note=f"crowded longs: funding {fr:.4f}% (90-day rank {fpr:.2f}), open interest up over 7 days; closed below the 20-EMA after a 48h high")
    if fpr <= 1 - p["hi"] and oi7 > 0 and recent_lo and crossed_up(b.c, e20):
        return make(1, lo48 - 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.005, max_pct=0.05,
                    feats={"funding": fr, "funding_rank": fpr, "oi_7d": oi7},
                    note=f"crowded shorts: funding {fr:.4f}% (90-day rank {fpr:.2f}); closed above the 20-EMA after a 48h low")
    return None


def s25(c: Ctx, p):
    b, b4 = c.bars("1h"), c.bars("4h")
    if not enough(b, 60) or not enough(b4, 60):
        return None
    fr, fpr = c.md.funding_rate, c.md.funding_pct_rank(90)
    e50_4, e50_4p = b4.ema(50)[-1], b4.ema(50)[-4]
    r = b.rsi(14)
    e20 = b.ema(20)[-1]
    if fr is None or not fin(e50_4, e50_4p, r[-1], r[-2], e20):
        return None
    uptrend = b4.c[-1] > e50_4 > e50_4p
    low_fund = fr < 0 or (fpr is not None and fpr <= 0.10)
    if uptrend and low_fund and b.c[-1] > e20 and r[-2] <= 50 < r[-1]:
        sw = I.last_valid(b.swings(3, 3)[1], 1)
        stop = sw[0][1] if sw else b.c[-1] - 2 * a14(b)
        return make(1, stop, b.c[-1], rr=2.5, be=1.0, hold=3 * D, min_pct=0.006, max_pct=0.05,
                    feats={"funding": fr, "funding_rank": fpr},
                    note=f"4h uptrend with funding {fr:.4f}% (shorts paying or near the 90-day low); RSI back above 50")
    return None


def s26(c: Ctx, p):
    b = c.bars("5m")
    if not enough(b, 40):
        return None
    fr = c.md.funding_rate
    nf = c.md.next_funding_t
    if fr is None or nf is None or abs(fr) < p["min_rate"]:
        return None
    to_go = nf - c.now
    if not (p["from_min"] * 60 >= to_go >= p["to_min"] * 60):
        return None
    side = -1 if fr > 0 else 1                     # the side that RECEIVES funding; the payers unwind before the snapshot
    e9 = b.ema(9)[-1]
    atr = a14(b)
    if fin(e9, atr) and side * (b.c[-1] - e9) > 0 and once(c, ("fund", nf)):
        return make(side, b.c[-1] - side * 2 * atr, b.c[-1], rr=1.5, be=1.0, hold=int(to_go + 5 * 60),
                    min_pct=0.003, max_pct=0.015, feats={"funding": fr, "minutes_to_settlement": to_go / 60},
                    note=f"funding {fr:.4f}% per 8h; {'longs' if fr > 0 else 'shorts'} pay at the snapshot in {to_go / 60:.0f} min")
    return None


# ================================================================================================ 14. Order flow
def s27(c: Ctx, p):
    b = c.bars("5m")
    n = p["n"]
    if not enough(b, n + 30):
        return None
    d = b.delta()[-(n + 1):]
    if np.isnan(d).any():
        return None
    cvd = np.cumsum(d)
    lo_seg, hi_seg = b.l[-(n + 1):], b.h[-(n + 1):]
    atr = a14(b)
    # bullish: the latest low (last 3 bars) is below the window's earlier low, but CVD there is higher
    j_old = int(np.argmin(lo_seg[:-3]))
    j_new = len(lo_seg) - 3 + int(np.argmin(lo_seg[-3:]))
    if lo_seg[j_new] < lo_seg[j_old] and cvd[j_new] > cvd[j_old] and b.c[-1] > b.h[-2]:
        return make(1, lo_seg[j_new] - 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=6 * H, min_pct=0.0025, max_pct=0.02,
                    feats={"cvd_now": float(cvd[j_new]), "cvd_prev": float(cvd[j_old])},
                    note="lower price low with a higher cumulative taker delta (selling absorbed); close above the prior bar")
    j_old = int(np.argmax(hi_seg[:-3]))
    j_new = len(hi_seg) - 3 + int(np.argmax(hi_seg[-3:]))
    if hi_seg[j_new] > hi_seg[j_old] and cvd[j_new] < cvd[j_old] and b.c[-1] < b.l[-2]:
        return make(-1, hi_seg[j_new] + 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=6 * H, min_pct=0.0025, max_pct=0.02,
                    feats={"cvd_now": float(cvd[j_new]), "cvd_prev": float(cvd[j_old])},
                    note="higher price high with a lower cumulative taker delta (buying absorbed); close below the prior bar")
    return None


def s28(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 150):
        return None
    vs = b.vsma(50)[-1]
    atr = a14(b)
    rng = b.h[-1] - b.l[-1]
    if not fin(vs, atr) or rng <= 0 or b.v[-1] < p["vol_x"] * vs:
        return None
    lo96, hi96 = b.ll(96)[-1], b.hh(96)[-1]
    lw = (min(b.o[-1], b.c[-1]) - b.l[-1]) / rng
    uw = (b.h[-1] - max(b.o[-1], b.c[-1])) / rng
    posn = (b.c[-1] - b.l[-1]) / rng
    if b.l[-1] <= lo96 and lw >= 0.55 and posn >= 0.6:
        return make(1, b.l[-1] - 0.15 * atr, b.c[-1], rr=2.0, be=1.0, hold=12 * H, min_pct=0.003, max_pct=0.03,
                    feats={"vol_x": b.v[-1] / vs}, note=f"selling climax: {b.v[-1] / vs:.1f}x volume at a 24h low, long lower wick")
    if b.h[-1] >= hi96 and uw >= 0.55 and posn <= 0.4:
        return make(-1, b.h[-1] + 0.15 * atr, b.c[-1], rr=2.0, be=1.0, hold=12 * H, min_pct=0.003, max_pct=0.03,
                    feats={"vol_x": b.v[-1] / vs}, note=f"buying climax: {b.v[-1] / vs:.1f}x volume at a 24h high, long upper wick")
    return None


# ========================================================================================= 15. Volatility expansion
def s29(c: Ctx, p):
    """card.atr-expansion-1h-delta exactly: range >= 1.5 x ATR(14), stop 1 ATR, target 2 ATR."""
    b = c.bars("1h")
    if not enough(b, 40):
        return None
    atr_prev = float(b.atr(14)[-2])
    rng = b.h[-1] - b.l[-1]
    if not fin(atr_prev) or rng < p["k"] * atr_prev or b.c[-1] == b.o[-1]:
        return None
    side = 1 if b.c[-1] > b.o[-1] else -1
    return make(side, b.c[-1] - side * p["stop_atr"] * atr_prev, b.c[-1], target=b.c[-1] + side * p["tgt_atr"] * atr_prev,
                be=None, hold=7 * D,
                max_pct=0.06, exact=True, feats={"range_x_atr": rng / atr_prev},
                note=f"1h candle range {rng / atr_prev:.2f}x ATR(14), {'green' if side > 0 else 'red'}")


def s30(c: Ctx, p):
    b = c.bars("30m")
    if not enough(b, 80):
        return None
    m, bu, bl, _w = b.bb(20, 2.0)
    km, ku, kl = b.kc(20, 1.5)
    atr = a14(b)
    if not fin(bu[-1], ku[-1], atr):
        return None
    inside = (bu < ku) & (bl > kl)
    if not (inside[-p["min_squeeze"] - 1:-1].all() and not inside[-1]):
        return None
    mom = I.linreg_slope(b.c - km, 12)[-1]
    if fin(mom) and mom > 0 and b.c[-1] > bu[-1]:
        return make(1, b.c[-1] - 1.5 * atr, b.c[-1], rr=3.0, be=1.0, trail=chand("30m", 2.0, 1.5), hold=2 * D,
                    min_pct=0.003, max_pct=0.04, note=f"squeeze released after {p['min_squeeze']}+ bars, close above the upper band")
    if fin(mom) and mom < 0 and b.c[-1] < bl[-1]:
        return make(-1, b.c[-1] + 1.5 * atr, b.c[-1], rr=3.0, be=1.0, trail=chand("30m", 2.0, 1.5), hold=2 * D,
                    min_pct=0.003, max_pct=0.04, note=f"squeeze released after {p['min_squeeze']}+ bars, close below the lower band")
    return None


# ============================================================================================ 16. Liquidation
def s31(c: Ctx, p):
    b, h1 = c.bars("5m"), c.bars("1h")
    if not enough(b, 60) or not enough(h1, 30):
        return None
    atr1h = a14(h1)
    atr = a14(b)
    w = 6
    oi_ch = c.md.oi_change(c.now, w * 300 + 300)
    vs = b.vsma(48)[-2]
    if oi_ch is None or not fin(atr1h, atr, vs):
        return None
    seg_v = float(np.sum(b.v[-w - 1:-1]))
    buy, sell = float(np.nansum(b.buy[-w - 1:-1])), float(np.nansum(b.sell[-w - 1:-1]))
    for side in (1, -1):                     # side = the rebound direction
        if side > 0:
            move = float(np.max(b.h[-w - 1:-1])) - float(np.min(b.l[-w - 1:]))
            ext = float(np.min(b.l[-w - 1:]))
            aggr = sell / (buy + sell) if buy + sell > 0 else 0.0
        else:
            move = float(np.max(b.h[-w - 1:])) - float(np.min(b.l[-w - 1:-1]))
            ext = float(np.max(b.h[-w - 1:]))
            aggr = buy / (buy + sell) if buy + sell > 0 else 0.0
        flush = move >= p["move_atr"] * atr1h and oi_ch <= -p["oi"] and aggr >= p["aggr"] and seg_v >= p["vol_x"] * w * vs
        turn = b.c[-1] > b.h[-2] if side > 0 else b.c[-1] < b.l[-2]
        if flush and turn and once(c, ("flush", int(b.t[-w]))):
            tgt = ext + side * 0.5 * move
            return make(side, ext - side * 0.2 * atr, b.c[-1], target=tgt, be=1.0, hold=6 * H, min_pct=0.003,
                        max_pct=0.04, min_rr=1.2, feats={"move": move, "oi_change": oi_ch, "aggressor_share": aggr},
                        note=f"{'long' if side > 0 else 'short'} liquidation flush: {move:.0f} USD in 30 min, open interest "
                             f"{oi_ch * 100:+.2f}%, {aggr:.0%} one-sided; first close back the other way")
    return None


def s32(c: Ctx, p):
    b = c.bars("1m")
    if not enough(b, 60):
        return None
    ch5 = b.c[-1] / b.c[-6] - 1.0
    oi5 = c.md.oi_change(c.now, 6 * 60)
    buy, sell = float(np.nansum(b.buy[-5:])), float(np.nansum(b.sell[-5:]))
    if oi5 is None or buy + sell <= 0 or np.isnan(b.buy[-5:]).any():
        return None
    for side in (1, -1):
        share = (buy if side > 0 else sell) / (buy + sell)
        if side * ch5 >= p["move"] and oi5 <= -p["oi"] and share >= p["share"] and once(c, ("casc", int(b.t[-1]) // 900)):
            ext = float(np.min(b.l[-5:])) if side > 0 else float(np.max(b.h[-5:]))
            return make(side, ext, b.c[-1], rr=2.0, be=1.0, hold=20 * 60, min_pct=0.004, max_pct=0.02,
                        feats={"move_5m": ch5, "oi_5m": oi5, "share": share},
                        note=f"cascade under way: {ch5 * 100:+.2f}% in 5 min, open interest {oi5 * 100:+.2f}%, {share:.0%} one-sided")
    return None


# ================================================================================================ 17. Squeezes
def s33(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 120):
        return None
    fr, fpr = c.md.funding_rate, c.md.funding_pct_rank(90)
    oipr = c.md.oi_pct_rank(30)
    oi1 = c.md.oi_change(c.now, H)
    atr = a14(b)
    if fr is None or oipr is None or oi1 is None or not fin(atr):
        return None
    hi96, lo96 = b.hh(96)[-1], b.ll(96)[-1]
    if fr <= 0 and oipr >= p["oi_rank"] and b.c[-1] > hi96 and oi1 < 0:
        return make(1, b.l[-1] - 0.2 * atr, b.c[-1], rr=2.5, be=1.0, trail=chand("15m", 2.0, 1.5), hold=D,
                    min_pct=0.004, max_pct=0.03, feats={"funding": fr, "oi_rank": oipr, "oi_1h": oi1},
                    note=f"short squeeze: funding {fr:.4f}%, open interest high (rank {oipr:.2f}) and now falling, new 24h high")
    if fpr is not None and fpr >= 0.75 and oipr >= p["oi_rank"] and b.c[-1] < lo96 and oi1 < 0:
        return make(-1, b.h[-1] + 0.2 * atr, b.c[-1], rr=2.5, be=1.0, trail=chand("15m", 2.0, 1.5), hold=D,
                    min_pct=0.004, max_pct=0.03, feats={"funding": fr, "oi_rank": oipr, "oi_1h": oi1},
                    note=f"long squeeze: funding {fr:.4f}% (rank {fpr:.2f}), open interest high and falling, new 24h low")
    return None


# ================================================================================================= 18. Global
def s34(c: Ctx, p):
    b, h1 = c.bars("15m"), c.bars("1h")
    nq = c.md.nq["bars"]
    if not enough(b, 40) or not enough(h1, 30) or len(nq) < 80 or not c.md.nq_fresh(c.now, 1200):
        return None
    nqc = nq.c
    r_nq = nqc[-1] / nqc[-4] - 1.0                     # three 5-minute bars = 15 minutes
    r15 = np.diff(np.log(nqc[-80:]))
    sd15 = float(np.std(r15)) * math.sqrt(3)
    r_btc = b.c[-1] / b.c[-2] - 1.0
    e20, e20p = h1.ema(20)[-1], h1.ema(20)[-3]
    atr = a14(b)
    if not fin(sd15, e20, e20p, atr) or sd15 <= 0:
        return None
    for side in (1, -1):
        if side * r_nq >= max(p["nq_move"], 1.5 * sd15) and side * r_btc <= p["lag"] and side * (e20 - e20p) > 0:
            return make(side, b.c[-1] - side * 1.5 * atr, b.c[-1], rr=2.0, be=1.0, hold=3 * H, min_pct=0.003,
                        max_pct=0.03, feats={"nasdaq_15m": r_nq, "btc_15m": r_btc},
                        note=f"Nasdaq-100 futures {r_nq * 100:+.2f}% in 15 min while BTC moved {r_btc * 100:+.2f}%: BTC lagging the equity move")
    return None


def s35(c: Ctx, p):
    b = c.bars("1h")
    eth = c.md.refs["ETHUSD"]["bars"]
    if not enough(b, 30) or len(eth) < 12 * 26 or not c.md.ref_fresh("ETHUSD", c.now, 900):
        return None
    hh, ll = b.hh(24)[-1], b.ll(24)[-1]
    atr = a14(b)
    # ETH's hourly closes from its 5-minute bars (the last COMPLETE hours only)
    et, ec, eh, el = eth.t, eth.c, eth.h, eth.l
    end = int(b.t[-1]) + H
    hours = [(end - k * H) for k in range(1, 27)]
    closes, highs, lows = [], [], []
    for hstart in reversed(hours):
        m = (et >= hstart) & (et < hstart + H)
        if m.sum() < 12:
            return None
        closes.append(ec[m][-1])
        highs.append(eh[m].max())
        lows.append(el[m].min())
    e_hh, e_ll = max(highs[:-2]), min(lows[:-2])
    eth_up = closes[-1] > e_hh or closes[-2] > e_hh
    eth_dn = closes[-1] < e_ll or closes[-2] < e_ll
    if not fin(hh, ll, atr):
        return None
    first_up = b.c[-2] <= b.hh(24)[-2] if fin(b.hh(24)[-2]) else False
    first_dn = b.c[-2] >= b.ll(24)[-2] if fin(b.ll(24)[-2]) else False
    if b.c[-1] > hh and first_up and eth_up:
        return make(1, b.c[-1] - 1.5 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.004, max_pct=0.04,
                    note="BTC closed above its 24h high and ETH broke its own 24h high within two hours")
    if b.c[-1] < ll and first_dn and eth_dn:
        return make(-1, b.c[-1] + 1.5 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.004, max_pct=0.04,
                    note="BTC closed below its 24h low and ETH broke its own 24h low within two hours")
    return None


# ================================================================================================= 19. News/events
def s36(c: Ctx, p):
    b, b1 = c.bars("5m"), c.bars("1m")
    if not enough(b, 30) or not enough(b1, 60):
        return None
    h1 = c.bars("1h")
    atr1h = a14(h1)
    t_close = int(b.t[-1]) + 300
    for e in c.md.events:
        T = e["t"]
        if not (T + p["wait_min"] * 60 <= t_close <= T + 120 * 60):
            continue
        m = (b1.t >= T) & (b1.t < T + p["wait_min"] * 60)
        if m.sum() < p["wait_min"] - 2:
            return None
        hi, lo = float(b1.h[m].max()), float(b1.l[m].min())
        if not fin(atr1h) or hi - lo < p["range_atr"] * atr1h:
            return None
        mid = (hi + lo) / 2
        for side, lvl in ((1, hi), (-1, lo)):
            if side * (b.c[-1] - lvl) > 0 and once(c, ("evt", T)):
                return make(side, mid, b.c[-1], rr=2.0, be=1.0, hold=3 * H, min_pct=0.004, max_pct=0.03,
                            feats={"event": e["label"], "range": hi - lo},
                            note=f"{e['label']}: waited {p['wait_min']} min; 5m close beyond the release range {lo:.0f}-{hi:.0f}")
    return None


def s37(c: Ctx, p):
    b, b1 = c.bars("5m"), c.bars("1m")
    if not enough(b, 40) or not enough(b1, 300):
        return None
    r = np.diff(np.log(b1.c[-260:]))
    sd = float(np.std(r[:-30]))
    if sd <= 0:
        return None
    z = r[-30:] / sd
    k = int(np.argmax(np.abs(z)))
    if abs(z[k]) < p["z"]:
        return None
    i_shock = len(b1) - 30 + k                      # index of the shock bar in b1
    mins_ago = len(b1) - 1 - i_shock
    if not (10 <= mins_ago <= 30):
        return None
    vs = float(np.mean(b1.v[-260:-30]))
    if b1.v[i_shock] < p["vol_x"] * vs:
        return None
    d = 1 if z[k] > 0 else -1                       # shock direction; the fade is -d
    start = b1.c[i_shock - 1]
    ext = float(np.max(b1.h[i_shock:])) if d > 0 else float(np.min(b1.l[i_shock:]))
    after_ext_ok = (ext == b1.h[i_shock] or ext <= b1.h[i_shock] * 1.0005) if d > 0 else (ext == b1.l[i_shock] or ext >= b1.l[i_shock] * 0.9995)
    move = abs(ext - start)
    retr = abs(ext - b.c[-1]) / move if move > 0 else 0
    atr = a14(b)
    if after_ext_ok and retr >= p["retr"] and once(c, ("shock", int(b1.t[i_shock]))):
        tgt = ext - d * 0.618 * move
        return make(-d, ext + d * 0.2 * atr, b.c[-1], target=tgt, be=1.0, hold=2 * H, min_pct=0.003, max_pct=0.03,
                    min_rr=1.2, feats={"z": float(z[k]), "retraced": retr},
                    note=f"unscheduled shock ({z[k]:+.1f} sd minute, {b1.v[i_shock] / vs:.0f}x volume) failed to extend; fading toward the 61.8% retracement")
    return None


# ================================================================================================== 20. Sessions
def s38(c: Ctx, p):
    """card.golden-hours-orb-london: the first 15 minutes from 08:00 London; 5m close beyond; 1:2; out by 16:00 UTC."""
    b, b1 = c.bars("5m"), c.bars("1m")
    if not enough(b, 20) or not enough(b1, 30):
        return None
    t_close = int(b.t[-1]) + 300
    lo_t = london_open(t_close)
    om = int(p["or_min"])
    if not (lo_t + om * 60 < t_close <= day_start(t_close) + 15 * H) or not once(c, ("ldn-check", int(b.t[-1]))):
        return None
    if c.st.get("ldn_day") == lo_t:
        return None
    m = (b1.t >= lo_t) & (b1.t < lo_t + om * 60)
    if m.sum() < om - 1:
        return None
    hi, lo = float(b1.h[m].max()), float(b1.l[m].min())
    if (hi - lo) / lo > 0.015:
        c.st["ldn_day"] = lo_t
        return None
    hold = int(day_start(t_close) + 16 * H - c.now)
    for side, lvl, opp in ((1, hi, lo), (-1, lo, hi)):
        if side * (b.c[-1] - lvl) > 0:
            c.st["ldn_day"] = lo_t
            return make(side, opp - side * C.TICK, b.c[-1], rr=p["rr"], be=None, hold=max(300, hold), max_pct=0.02,
                        exact=True, feats={"range_high": hi, "range_low": lo},
                        note=f"London-open 15-minute range {lo:.0f}-{hi:.0f}: 5m close {'above' if side > 0 else 'below'} it")
    return None


def s39(c: Ctx, p):
    b, b15 = c.bars("5m"), c.bars("15m")
    if not enough(b, 30) or not enough(b15, 40):
        return None
    t_close = int(b.t[-1]) + 300
    o = ny_open(t_close)
    if not (o + 15 * 60 < t_close <= o + 90 * 60):
        return None
    m = (b.t >= o) & (b.t < o + 15 * 60)
    if m.sum() != 3:
        return None
    do, dc = float(b.o[m][0]), float(b.c[m][-1])
    dh, dl = float(b.h[m].max()), float(b.l[m].min())
    vol = float(b.v[m].sum())
    atr15 = float(b15.atr(14)[-1])
    vs15 = float(b15.vsma(20)[-1])
    if not fin(atr15, vs15) or abs(dc - do) < p["body_atr"] * atr15 or vol < p["vol_x"] * vs15:
        return None
    side = 1 if dc > do else -1
    mid = (dh + dl) / 2
    held = (float(b.l[(b.t >= o + 15 * 60)].min()) >= mid) if side > 0 else (float(b.h[(b.t >= o + 15 * 60)].max()) <= mid)
    trig = b.c[-1] > b.h[-2] if side > 0 else b.c[-1] < b.l[-2]
    if held and trig and once(c, ("ny", o)):
        hold = int(o + int(6.5 * H) - c.now)
        return make(side, mid - side * 0.1 * atr15, b.c[-1], rr=2.0, be=1.0, hold=max(H, hold), min_pct=0.0035,
                    max_pct=0.025, feats={"drive_open": do, "drive_close": dc},
                    note=f"US open drive {'up' if side > 0 else 'down'} ({dc - do:+.0f} USD in 15 min, volume {vol / vs15:.1f}x); pullback held the midpoint")
    return None


def s40(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 120):
        return None
    t_close = int(b.t[-1]) + 900
    ds = day_start(t_close)
    if not (ds + 2 * H <= t_close <= ds + int(6.5 * H)):
        return None
    m = (b.t >= ds) & (b.t < ds + 2 * H)
    if m.sum() != 8:
        return None
    ahi, alo = float(b.h[m].max()), float(b.l[m].min())
    mid = (ahi + alo) / 2
    atr = a14(b)
    adx = b.adx(14)[0][-1]
    apr = b.pct_rank("atr", lambda: b.atr(14), 960)[-1]
    r = b.rsi(14)[-1]
    if not fin(atr, adx, apr, r) or adx >= 20 or apr >= 0.5:
        return None
    hold = max(900, int(ds + 7 * H - c.now))
    if b.l[-1] <= alo * 1.001 and b.c[-1] > alo and r < 40:
        return make(1, alo - 0.4 * atr, b.c[-1], target=mid, be=None, hold=hold, min_pct=0.0025, max_pct=0.015,
                    min_rr=1.0, note=f"quiet Asian session: bounced off the 00-02 UTC range low {alo:.0f}")
    if b.h[-1] >= ahi * 0.999 and b.c[-1] < ahi and r > 60:
        return make(-1, ahi + 0.4 * atr, b.c[-1], target=mid, be=None, hold=hold, min_pct=0.0025, max_pct=0.015,
                    min_rr=1.0, note=f"quiet Asian session: rejected at the 00-02 UTC range high {ahi:.0f}")
    return None


# ============================================================================================ 21. Multi-timeframe
def s41(c: Ctx, p):
    b, h1, h4 = c.bars("15m"), c.bars("1h"), c.bars("4h")
    if not enough(b, 60) or not enough(h1, 40) or not enough(h4, 60):
        return None
    e50_4, e50_4p = h4.ema(50)[-1], h4.ema(50)[-4]
    r1 = h1.rsi(14)
    e20 = b.ema(20)[-1]
    atr = a14(b)
    if not fin(e50_4, e50_4p, r1[-1], e20, atr):
        return None
    for side in (1, -1):
        htf = side * (h4.c[-1] - e50_4) > 0 and side * (e50_4 - e50_4p) > 0
        dip = r1[-7:-1]
        pulled = (np.nanmin(dip) <= 52 and np.nanmin(dip) >= 38 and r1[-1] > 50) if side > 0 else \
                 (np.nanmax(dip) >= 48 and np.nanmax(dip) <= 62 and r1[-1] < 50)
        trig = (b.c[-1] > float(np.max(b.h[-4:-1])) and b.c[-1] > e20) if side > 0 else \
               (b.c[-1] < float(np.min(b.l[-4:-1])) and b.c[-1] < e20)
        if htf and pulled and trig:
            ext = float(np.min(b.l[-8:])) if side > 0 else float(np.max(b.h[-8:]))
            return make(side, ext - side * 0.2 * atr, b.c[-1], rr=2.5, be=1.0, trail=chand("15m", 2.0, 1.5),
                        hold=2 * D, min_pct=0.0035, max_pct=0.03, feats={"rsi1h": float(r1[-1])},
                        note="4h trend (above a rising 50-EMA), 1h RSI pullback finished, 15m breakout trigger - all closed bars")
    return None


# ============================================================================================ 22. Support/resistance
def s42(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 200):
        return None
    t_close = int(b.t[-1]) + 900
    ds = day_start(t_close)
    m = (b.t >= ds - D) & (b.t < ds)
    if m.sum() < 90:
        return None
    pdh, pdl = float(b.h[m].max()), float(b.l[m].min())
    today = b.t >= ds
    atr = a14(b)
    st = c.st
    if st.get("day") != ds:
        st.update(day=ds, broke=None)
    if st["broke"] is None:
        if crossed_up(b.c, pdh):
            st["broke"] = (1, len(b))
        elif crossed_dn(b.c, pdl):
            st["broke"] = (-1, len(b))
        return None
    side, _ = st["broke"]
    lvl = pdh if side > 0 else pdl
    if not today.any():
        return None
    touch = (b.l[-1] <= lvl + 0.1 * atr) if side > 0 else (b.h[-1] >= lvl - 0.1 * atr)
    if touch and side * (b.c[-1] - lvl) > 0 and once(c, ("pd", ds)):
        ext = b.l[-1] if side > 0 else b.h[-1]
        return make(side, ext - side * 0.25 * atr, b.c[-1], rr=2.0, be=1.0, hold=18 * H, min_pct=0.003, max_pct=0.025,
                    feats={"pdh": pdh, "pdl": pdl},
                    note=f"broke the prior UTC day's {'high' if side > 0 else 'low'} {lvl:.0f}, retested it and held")
    if side * (b.c[-1] - lvl) < -atr:
        st["broke"] = None
    return None


def s43(c: Ctx, p):
    b = c.bars("5m")
    if not enough(b, 40):
        return None
    step = p["step"]
    atr = a14(b)
    r = b.rsi(14)[-1]
    rng = b.h[-1] - b.l[-1]
    if not fin(atr, r) or rng <= 0:
        return None
    lvl_up = math.ceil(b.c[-1] / step) * step
    lvl_dn = math.floor(b.c[-1] / step) * step
    uw = (b.h[-1] - max(b.o[-1], b.c[-1])) / rng
    lw = (min(b.o[-1], b.c[-1]) - b.l[-1]) / rng
    if lvl_up * (1 - 0.0005) <= b.h[-1] <= lvl_up * 1.0015 and b.c[-1] < lvl_up and uw >= 0.55 and r >= 60:
        return make(-1, max(b.h[-1], lvl_up) * 1.0015, b.c[-1], rr=2.0, be=1.0, hold=4 * H, min_pct=0.0025,
                    max_pct=0.015, feats={"level": lvl_up}, note=f"rejected at the round number {lvl_up:.0f}")
    if lvl_dn * (1 - 0.0015) <= b.l[-1] <= lvl_dn * 1.0005 and b.c[-1] > lvl_dn and lw >= 0.55 and r <= 40:
        return make(1, min(b.l[-1], lvl_dn) * 0.9985, b.c[-1], rr=2.0, be=1.0, hold=4 * H, min_pct=0.0025,
                    max_pct=0.015, feats={"level": lvl_dn}, note=f"held at the round number {lvl_dn:.0f}")
    return None


# ================================================================================================= 23. Price action
def s44(c: Ctx, p):
    b = c.bars("1h")
    if not enough(b, 220):
        return None
    e50, e200, e50p = b.ema(50)[-1], b.ema(200)[-1], b.ema(50)[-6]
    atr = a14(b)
    if not fin(e50, e200, e50p, atr):
        return None
    o, cl, h, l = b.o, b.c, b.h, b.l
    bull_eng = cl[-2] < o[-2] and cl[-1] > o[-1] and cl[-1] >= o[-2] and o[-1] <= cl[-2]
    bear_eng = cl[-2] > o[-2] and cl[-1] < o[-1] and cl[-1] <= o[-2] and o[-1] >= cl[-2]
    if e50 > e200 and e50 > e50p and bull_eng and l[-1] <= e50 + 0.25 * atr and cl[-1] > e50:
        return make(1, l[-1] - 0.1 * atr, cl[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.004, max_pct=0.04,
                    note="bullish engulfing at the rising 50-EMA (50 above 200)")
    if e50 < e200 and e50 < e50p and bear_eng and h[-1] >= e50 - 0.25 * atr and cl[-1] < e50:
        return make(-1, h[-1] + 0.1 * atr, cl[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.004, max_pct=0.04,
                    note="bearish engulfing at the falling 50-EMA (50 below 200)")
    return None


# ===================================================================================================== 24. On-chain
def s45(c: Ctx, p):
    b = c.bars("4h")
    oc = c.md.onchain.get("latest") or {}
    mvrv = oc.get("CapMVRVCur")
    if not enough(b, 60) or mvrv is None:
        return None
    e20 = b.ema(20)[-1]
    r = b.rsi(14)
    atr = a14(b)
    if not fin(e20, r[-1], r[-2], atr):
        return None
    if mvrv < p["low"] and b.c[-1] > e20 and r[-2] <= 50 < r[-1]:
        return make(1, b.c[-1] - 2.5 * atr, b.c[-1], target=None, be=1.5, trail=chand("4h", 3.0, 1.5), hold=21 * D,
                    min_pct=0.02, max_pct=0.15, feats={"mvrv": mvrv},
                    note=f"MVRV {mvrv:.2f} (price below holders' average cost) and the 4h trend turned up")
    if mvrv > p["high"] and b.c[-1] < e20 and r[-2] >= 50 > r[-1]:
        return make(-1, b.c[-1] + 2.5 * atr, b.c[-1], target=None, be=1.5, trail=chand("4h", 3.0, 1.5), hold=21 * D,
                    min_pct=0.02, max_pct=0.15, feats={"mvrv": mvrv},
                    note=f"MVRV {mvrv:.2f} (holders deep in profit) and the 4h trend turned down")
    return None


def s46(c: Ctx, p):
    b = c.bars("1h")
    z = (c.md.onchain.get("netflow") or {}).get("z")
    if not enough(b, 60) or z is None:
        return None
    sh, sl = b.swings(3, 3)
    highs, lows = I.last_valid(sh, 2), I.last_valid(sl, 2)
    e20 = b.ema(20)[-1]
    atr = a14(b)
    if not fin(e20, atr):
        return None
    if z >= p["z"] and len(highs) == 2 and highs[0][1] < highs[1][1] and crossed_dn(b.c, e20):
        return make(-1, highs[0][1] + 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.006, max_pct=0.05,
                    feats={"netflow_z": z}, note=f"exchange net inflow z {z:+.1f} (coins moving to exchanges), lower high, close below the 20-EMA")
    if z <= -p["z"] and len(lows) == 2 and lows[0][1] > lows[1][1] and crossed_up(b.c, e20):
        return make(1, lows[0][1] - 0.2 * atr, b.c[-1], rr=2.0, be=1.0, hold=2 * D, min_pct=0.006, max_pct=0.05,
                    feats={"netflow_z": z}, note=f"exchange net outflow z {z:+.1f} (coins leaving exchanges), higher low, close above the 20-EMA")
    return None


# ====================================================================================================== 25. Hybrid
def factor_score(c: Ctx, side: int) -> tuple[int, dict]:
    md, now = c.md, c.now
    h1, h4 = c.bars("1h"), c.bars("4h")
    f = {}
    if len(h4) > 60:
        f["trend_4h"] = side * (h4.c[-1] - h4.ema(50)[-1]) > 0
    if len(h1) > 40:
        r = h1.rsi(14)[-1]
        hist = h1.macd()[2][-1]
        f["momentum_1h"] = bool(fin(r, hist) and ((50 <= r <= 70 and hist > 0) if side > 0 else (30 <= r <= 50 and hist < 0)))
    bb, ss, _n = md.flow.window(now, 3600)
    imb = md.book.imbalance(10)
    if bb + ss > 0 and imb is not None:
        sh = bb / (bb + ss)
        f["order_flow"] = (sh >= 0.52 and imb >= 0) if side > 0 else (sh <= 0.48 and imb <= 0)
    fpr = md.funding_pct_rank(90)
    oi4 = md.oi_change(now, 4 * H)
    if fpr is not None and oi4 is not None:
        f["positioning"] = (fpr < 0.8 and oi4 >= 0) if side > 0 else (fpr > 0.2 and oi4 >= 0)
    vol = (c.intel.get("volatility") or {}).get("atr1h_pct_rank")
    if vol is not None:
        f["volatility"] = 0.15 < vol < 0.9
    return sum(1 for v in f.values() if v), f


def s47(c: Ctx, p):
    b = c.bars("15m")
    if not enough(b, 60):
        return None
    atr = a14(b)
    if not fin(atr):
        return None
    for side in (1, -1):
        trig = b.c[-1] > float(np.max(b.h[-5:-1])) if side > 0 else b.c[-1] < float(np.min(b.l[-5:-1]))
        if not trig:
            continue
        score, f = factor_score(c, side)
        if score >= p["min_score"] and len(f) == 5:
            return make(side, b.c[-1] - side * 1.8 * atr, b.c[-1], rr=2.5, be=1.0, trail=chand("15m", 2.5, 1.5),
                        hold=D, min_pct=0.004, max_pct=0.03, feats={"score": score, **{k: bool(v) for k, v in f.items()}},
                        note=f"{score}/5 factors agree ({', '.join(k for k, v in f.items() if v)}); 15m breakout trigger")
    return None


def s48(c: Ctx, p):
    b, h4 = c.bars("1h"), c.bars("4h")
    if not enough(b, 80) or not enough(h4, 60):
        return None
    adx = b.adx(14)[0][-1]
    e20 = b.ema(20)[-1]
    atr = a14(b)
    mid, up, lo, _w = b.bb(20, 2.0)
    r = b.rsi(14)[-1]
    if not fin(adx, e20, atr, mid[-1], r):
        return None
    e50_4 = h4.ema(50)[-1]
    if adx > 25:                                    # trend mode: buy pullbacks to the 20-EMA in the 4h direction
        side = 1 if h4.c[-1] > e50_4 else -1
        pull = (b.l[-1] <= e20 and b.c[-1] > e20) if side > 0 else (b.h[-1] >= e20 and b.c[-1] < e20)
        if pull and side * (b.c[-1] - e50_4) > 0:
            return make(side, b.c[-1] - side * 2 * atr, b.c[-1], rr=2.5, be=1.0, hold=2 * D, min_pct=0.004,
                        max_pct=0.05, feats={"mode": "trend", "adx": adx}, note=f"trend mode (ADX {adx:.0f}): pullback to the 20-EMA held")
    elif adx < 18:                                  # range mode: fade the bands back to the middle
        if b.c[-1] < lo[-1] and r < 30:
            return make(1, b.l[-1] - 1.2 * atr, b.c[-1], target=mid[-1], be=None, hold=D, min_pct=0.003, max_pct=0.03,
                        min_rr=1.0, feats={"mode": "range", "adx": adx}, note=f"range mode (ADX {adx:.0f}): below the lower band, RSI {r:.0f}")
        if b.c[-1] > up[-1] and r > 70:
            return make(-1, b.h[-1] + 1.2 * atr, b.c[-1], target=mid[-1], be=None, hold=D, min_pct=0.003, max_pct=0.03,
                        min_rr=1.0, feats={"mode": "range", "adx": adx}, note=f"range mode (ADX {adx:.0f}): above the upper band, RSI {r:.0f}")
    return None


# ============================================================================================== the catalogue
def _catalog() -> list[Spec]:
    S = []

    def add(*a, **k):
        S.append(Spec(*a, **k))

    add("BSL-01", "Order-book imbalance maker scalp", "scalping", "1m", s01,
        "When the visible book leans hard one way for 15 seconds and takers agree, rest a post-only order at the touch "
        "and take a quick 1.5R. Maker entry and exit keep costs to about 0.05% a round trip; the read is of displayed "
        "orders, which can be pulled.",
        rules("Bid volume of the top 10 levels exceeds ask volume by 30%+ of the total at three checks over 15 s, takers "
              "bought 60%+ of the last minute's volume (at least 2 BTC traded), the last 1m close is above its 20-EMA and "
              "the 15m trend is not down (20-EMA >= 50-EMA, or ADX < 20).",
              "Mirror: ask side heavier by 30%+, takers sold 60%+, 1m close below its 20-EMA, 15m trend not up.",
              "A post-only limit at the best bid (long) / best ask (short), valid 60 s; filled only when the tape trades "
              "through it by a tick (queue position is unknown, so touching is not a fill).",
              "max(2 x ATR(14, 1m), 0.25%) from the limit price.", "1.5R with a resting limit (maker).", "1 : 1.5",
              "None.", "At +1R the stop moves to entry plus costs.",
              "Stop, target, or the 15-minute time limit.", "15 minutes",
              "1m ATR below 0.03% of price (a dead tape); one signal per 3 minutes."),
        [E("tec.order-flow-absorption", "supports", "passive size at the touch; educational evidence only"),
         E("clm.delta-cost-of-a-round-trip", "supports", "a maker round trip costs ~0.047% against 0.118% taker"),
         E("clm.visible-book-not-intent", "contradicts", "displayed orders can be cancelled (spoofing)"),
         E("clm.fees-dominate-short-horizon", "contradicts", "0 of 20 intraday crypto rules beat Delta's taker fees"),
         E("exp.spread_liquidity", "context", "median quoted spread 0.08 bp: the touch is one tick wide")],
        params={"levels": 10, "imb": 0.30, "persist_s": 15, "gap_s": 180, "min_flow": 2000, "flow_share": 0.60,
                "min_atr_pct": 0.0003, "atr_k": 2.0, "min_stop": 0.0025, "rr": 1.5, "ttl": 60, "hold": 15 * 60},
        scan="tick", needs=("book", "flow"))

    add("BSL-02", "Aggression-burst scalp", "scalping", "1m", s02,
        "A one-minute burst of aggressive buying (or selling) three times the recent rate that also breaks the "
        "15-minute high (low): ride the follow-through for minutes, not hours.",
        rules("The last 1m bar's taker-buy volume is 3x+ its 30-minute average, 70%+ of the minute's volume, and the "
              "bar closes above the high of the previous 15 minutes.",
              "Mirror with taker sells and the 15-minute low.",
              "Requires the minute's trade tape (taker side from Delta's public trades); a minute the feed missed is never guessed.",
              "Below the burst bar's low minus 0.25 x ATR(1m); at least 0.40%, at most 1.2% (wider = skipped).",
              "1.5R.", "1 : 1.5", "None.", "At +1R.", "Stop, target or 20 minutes.", "20 minutes"),
        [E("clm.cvd-needs-trades", "supports", "aggression is measured trade by trade, not estimated from candles"),
         E("clm.order-flow-common-component", "supports", "signed order flow explained ~80% of BTC returns (2017-18)"),
         E("clm.fees-dominate-short-horizon", "contradicts", "taker entries on short holds rarely beat costs"),
         E("clm.btc-intraday-no-edge-after-costs", "contradicts", "334 1-minute OHLCV rules: no edge after costs")],
        params={"burst": 3.0, "share": 0.70, "atr_buf": 0.25, "min_stop": 0.004, "max_stop": 0.012, "rr": 1.5,
                "hold": 20 * 60}, needs=("flow",))

    add("BSL-03", "VWAP trend-day pullback", "intraday", "15m", s03,
        "On a day that trades mostly on one side of the UTC-day VWAP with the VWAP sloping that way, buy (sell) the "
        "first 15m pullback that touches VWAP and closes back on the trend side. Flat by the end of the UTC day.",
        rules("At least 8 bars into the UTC day; 70%+ of today's 15m closes above VWAP; VWAP higher than 2 hours ago; "
              "ADX(14, 15m) > 20; the bar's low reaches VWAP + 0.25 ATR and it closes above VWAP as a green bar.",
              "Mirror below VWAP.", "The close back on the trend side of VWAP is the confirmation.",
              "min(bar low, VWAP - 0.5 ATR); 0.25%-1.5% of price.", "2R.", "1 : 2",
              "Chandelier 2 x ATR(15m) once +1.5R.", "At +1R.",
              "Stop, target, trail, a 15m close 0.5 ATR beyond VWAP against the trade, or 23:45 UTC.",
              "Until 23:45 UTC (at least 1 hour)"),
        [E("tec.vwap-and-profile-levels", "supports", "VWAP as a level large traders execute against"),
         E("clm.vwap-confluence", "supports", "creator claim: VWAP as a trend filter"),
         E("tec.vwap-and-profile-levels", "contradicts", "a 24/7 perpetual has no natural session: the UTC anchor is a choice"),
         E("exp.hour_of_day", "context", "the largest moves come around 13-15 UTC")],
        params={"min_bars": 8, "adx": 20, "trend_share": 0.70, "touch": 0.25, "stop_k": 0.5, "exit_k": 0.5},
        exit_fn=x03)

    add("BSL-04", "Momentum-burst continuation", "momentum", "15m", s04,
        "Join a 15-minute surge whose 2-hour rate of change is in the top decile of the last 10 days, with RSI strong "
        "but not exhausted and the 1h trend agreeing; let a chandelier stop decide the exit.",
        rules("ROC(8) of 15m closes in the top 10% of its 10-day distribution, RSI(14) 60-80, the close in the top 25% "
              "of its bar, volume 1.3x the 20-bar average, 1h 20-EMA above its 50-EMA.",
              "Mirror: bottom 10%, RSI 20-40, close in the bottom 25%, 1h 20-EMA below the 50-EMA.",
              "Volume and the 1h trend.", "1.5 x ATR(14, 15m); 0.3%-3%.", "None: the trail exits.", "Open (trail)",
              "Chandelier 2.5 x ATR(15m) from +1R.", "At +1R.", "Stop, trail or 12 hours.", "12 hours"),
        [E("clm.time-series-momentum-weekly", "supports", "crypto showed time-series momentum (2011-2018)"),
         E("exp.vol_clustering", "context", "volatility persists; signed returns do not (lag-1h autocorrelation -0.009)"),
         E("exp.trend_persistence", "contradicts", "daily variance ratios near 1: no persistence in daily returns")],
        params={"roc_n": 8, "pct": 0.90, "vol_x": 1.3, "stop_k": 1.5})

    add("BSL-05", "MACD zero-line momentum", "momentum", "1h", s05,
        "A fresh MACD histogram turn on the right side of the zero line, above (below) the 50-EMA, on rising volume.",
        rules("1h MACD(12,26,9) histogram crosses above 0 while the MACD line is above 0, close above the 50-EMA, "
              "volume 1.2x its 20-bar average.", "Mirror below zero and the 50-EMA.", "Volume.",
              "2 x ATR(14, 1h); 0.4%-5%.", "3R.", "1 : 3", "Chandelier 3 x ATR(1h) from +2R.", "At +1.5R.",
              "Stop, target, trail, or the histogram against the trade for 2 bars.", "48 hours"),
        [E("tec.trend-following-channels", "supports", "join persistent moves on slower timeframes"),
         E("tec.multi-timeframe-filter", "context", "closed bars only"),
         E("exp.trend_persistence", "contradicts", "no persistence in daily returns")],
        params={"vol_x": 1.2}, exit_fn=x05)

    add("BSL-06", "Donchian 20/10 channel trend (4h)", "trend", "4h", s06,
        "The research card's Donchian breakout moved from daily to 4h bars: a close beyond the 20-bar channel in the "
        "direction of the 100-bar SMA, out on the opposite 10-bar channel.",
        rules("4h close above the prior 20-bar high and above SMA(100).", "4h close below the prior 20-bar low and below SMA(100).",
              "The SMA(100) regime filter (as the card's 100-day filter).", "2.5 x ATR(14, 4h) initial; 1%-12%.",
              "None (trend following keeps the winners large).", "Open (channel exit)",
              "Chandelier 3 x ATR(4h) from +1R, plus the channel exit.", "None (as the source: no breakeven).",
              "A 4h close beyond the opposite 10-bar channel, the stop or the trail.", "30 days"),
        [E("card.donchian-50-40-btc-daily", "supports", "researcher variant on Delta BTCUSD (daily)"),
         E("tec.trend-following-channels", "supports", "edge, if any, is in the rare large winners"),
         E("clm.losing-streak-arithmetic", "context", "expect long losing streaks; per-trade risk decides survival"),
         E("exp.breakout_followthrough", "contradicts", "20-day breakouts: 48% failed within 3 days"),
         E("exp.trend_persistence", "contradicts", "variance ratios near 1")],
        params={"entry_n": 20, "exit_n": 10, "ma": 100}, exit_fn=x06)

    add("BSL-07", "Supertrend stop-and-reverse (4h)", "trend", "4h", s07,
        "The creator's Delta BTC Supertrend rule on the timeframe where it held up (4h): always in the market's "
        "direction, the Supertrend line is the stop, a flip reverses the position.",
        rules("Supertrend(10, 3) turns up at a 4h close.", "Supertrend turns down at a 4h close.",
              "The flip itself (closed bar).", "The Supertrend line (moves with it, never back).", "None.",
              "Open (reversal)", "The Supertrend line each 4h bar.", "None.",
              "A flip closes the trade and opens the opposite one.", "60 days"),
        [E("card.supertrend-sar-delta", "supports", "stated by the creator on Delta's own BTC data"),
         E("clm.supertrend-timeframe", "supports", "~+5,000 points on 4h bars, -16,000 on 30m (before fees)"),
         E("clm.harness-leak-internal", "context", "closed 4h bars only: forming bars leaked in an internal harness")],
        params={"n": 10, "k": 3.0}, exit_fn=x07)

    add("BSL-08", "EMA-ribbon pullback", "trend", "1h", s08,
        "In an aligned 8/21/55-EMA trend, buy (sell) the pullback that tags the 21-EMA and closes back on the trend side.",
        rules("8 > 21 > 55 EMA, the 55-EMA higher than 5 bars ago; the bar's low reaches the 21-EMA and it closes above "
              "it as a green bar.", "Mirror.", "The close back above (below) the 21-EMA.",
              "Below min(bar low, 55-EMA) - 0.2 ATR; 0.4%-5%.", "None.", "Open (trail)",
              "Chandelier 3 x ATR(1h) from +2R.", "At +1R.", "Stop, trail, or a 1h close through the 55-EMA.", "7 days"),
        [E("tec.trend-following-channels", "supports"), E("tec.trailing-stop-exits", "supports", "keep large winners large"),
         E("exp.trend_persistence", "contradicts")], exit_fn=x08)

    add("BSL-09", "Range breakout with momentum candle and rising OI", "breakout", "15m", s09,
        "A 12-hour range level touched at least twice, broken by a candle whose body mostly closes beyond it, with "
        "open interest rising (new positions behind the move). Half off at 1.5R, the rest trailed.",
        rules("A 15m close above the prior 48-bar high that was touched 2+ times (within 0.15%); a green candle with "
              "a body >= 60% of its range and at least half of the body beyond the level; open interest up over the last hour.",
              "Mirror at the range low.", "The momentum candle (card) and rising open interest (creator claim).",
              "0.5 ATR inside the broken level; 0.35%-3%.", "Half at 1.5R; the rest trails.", "1 : 1.5 (first half)",
              "Chandelier 2 x ATR(15m) after the first target.", "After the partial exit the stop moves to breakeven.",
              "Stop, trail or 24 hours.", "24 hours"),
        [E("card.momentum-candle-breakout", "supports", "most of the body beyond the level; half at 1.5R; chandelier"),
         E("clm.oi-breakout-claim", "supports", "creator claim: real breakouts come with rising open interest"),
         E("tec.range-breakout-confirmation", "supports"),
         E("clm.hindsight-example-picking", "contradicts", "levels drawn after the fact always look respected"),
         E("exp.breakout_followthrough", "contradicts", "48% of daily breakouts failed within 3 days")],
        params={"range_n": 48, "touch": 0.0015, "touches": 2, "body": 0.6}, needs=("oi",))

    add("BSL-10", "NR7 inside-bar breakout", "breakout", "1h", s10,
        "The narrowest 4h bar of seven, sitting inside the previous bar, is stored energy: trade the first 1h close "
        "beyond it within six hours, stop on the other side.",
        rules("The last 4h bar is NR7 and an inside bar; within 6 hours a 1h close above its high.",
              "A 1h close below its low.", "The 1h close beyond the 4h bar.", "The other side of the NR7 bar; 0.6%-5%.",
              "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 3 days.", "3 days"),
        [E("tec.volatility-expansion", "supports", "quiet periods end in expansion"),
         E("clm.volatility-clustering", "supports"),
         E("exp.compression_expansion", "contradicts", "after compression days the next day's range was 0.9x the median, not larger")],
        params={"window_h": 6})

    add("BSL-11", "RSI-divergence reversal", "reversal", "1h", s11,
        "Price makes a lower low but RSI a higher low (or the mirror at highs), and a close beyond the swing bar "
        "confirms the turn.",
        rules("The two latest confirmed 1h swing lows are 8-40 bars apart, the newer one lower in price but with RSI(14) "
              "3+ points higher and below 40; within 10 bars a close above the high of the newer swing bar, above the 9-EMA.",
              "Mirror at swing highs (RSI lower and above 60).", "The close beyond the swing bar.",
              "Beyond the new swing extreme by 0.3 ATR; 0.4%-5%.", "2.5R.", "1 : 2.5", "None.", "At +1R.",
              "Stop, target or 3 days.", "3 days"),
        [E("tec.band-mean-reversion", "context", "overshoots can partly reverse"),
         E("clm.hindsight-example-picking", "contradicts", "divergence examples are picked after the fact")])

    add("BSL-12", "Chart-pattern reversal (double top/bottom, head and shoulders)", "reversal", "1h", s12,
        "The repo's own pattern detectors (commodity_patterns: double top/bottom and head and shoulders on pivots) "
        "on Delta BTCUSD 1h bars; the first close through the neckline is the entry.",
        rules("A double bottom (two pivot lows within 0.5%, 8+ bars apart) or an inverse head and shoulders, and the "
              "first 1h close above its neckline.", "A double top or head and shoulders and the first close below its neckline.",
              "The neckline close.", "1.5 x ATR beyond the close (the detector's rule); 0.4%-5%.",
              "3 x ATR (the detector's rule).", "1 : 2", "None.", "At +1R.", "Stop, target or 4 days.", "4 days"),
        [E("tec.range-breakout-confirmation", "context", "levels many traders watch"),
         E("clm.hindsight-example-picking", "contradicts", "patterns drawn on past charts hide their misses")],
        params={"lookback": 160, "level_tol": 0.005})

    add("BSL-13", "Bollinger(30,2) + RSI(13) range reversion", "mean_reversion", "15m", s13,
        "The research card's band-and-RSI fade, traded only where reversion is expected to work: low ADX on 15m and 1h.",
        rules("A 15m close below the lower Bollinger(30, 2) band with RSI(13) under 25, ADX(15m) < 20 and ADX(1h) < 25.",
              "A close above the upper band with RSI(13) over 75, same ADX filter.", "The ADX range filter (tec.band-mean-reversion).",
              "1.5 x ATR beyond the signal bar's extreme; 0.25%-3%.", "The middle band at entry (card).",
              "At least 1 : 0.8 (else skipped)", "None.", "None.",
              "Target, stop, a close back at the middle band, or 8 bars.", "2 hours"),
        [E("card.bb30-rsi13-reversion", "supports", "the entry thresholds are stated; stop and timeframe are researcher choices"),
         E("tec.band-mean-reversion", "supports", "ranges and low trend strength (ADX)"),
         E("card.bb-rsi-adx-mtf", "context", "a similar rule uses ADX filters"),
         E("clm.bb-rsi-sideways", "contradicts", "disputed: one video says the setup fails in ranges")],
        params={"adx15": 20, "adx1h": 25, "bb_n": 30, "bb_k": 2.0, "rsi_n": 13, "rsi_lo": 25, "rsi_hi": 75}, exit_fn=x13)

    add("BSL-14", "Keltner + RSI fade, 0.4% stop, 3.5R", "mean_reversion", "5m", s14,
        "The card's Keltner-RSI reversion with its stated 0.4% stop and 3.5R target, entered with a resting order at "
        "the band so the entry is a maker fill.",
        rules("A 5m bar reaches the lower Keltner(20, 2 ATR) band with RSI(14) under 25: rest a buy at the band (at the "
              "close if the bar closed below the band).",
              "The upper band with RSI over 75: rest a sell at the band (or the close above it).", "The resting order must be traded through within 15 minutes.",
              "0.4% from entry (stated).", "3.5R (stated).", "1 : 3.5", "None.", "None.", "Stop, target or 4 hours.", "4 hours"),
        [E("card.keltner-rsi-reversion", "supports", "0.4% stop and 3.5R stated; band settings and timeframe are researcher choices"),
         E("tec.band-mean-reversion", "supports"),
         E("clm.atr-expansion-fee-gap", "context", "a 0.4% stop pays ~0.2R of costs even with a maker entry")],
        params={"stop": 0.004, "rr": 3.5, "kc_n": 20, "kc_k": 2.0, "rsi_n": 14, "rsi_lo": 25, "rsi_hi": 75})

    add("BSL-15", "VWAP 2.5-sigma fade", "mean_reversion", "5m", s15,
        "In a range, a close 2.5 volume-weighted standard deviations from the UTC-day VWAP with an extreme RSI and no "
        "fresh one-sided aggression is faded back to VWAP.",
        rules("A 5m close below VWAP - 2.5 sd, RSI(14) under 25, ADX(15m) under 22, and the bar's taker selling not above 65%.",
              "Mirror above VWAP + 2.5 sd.", "The aggression check (a one-sided bar is not faded).",
              "0.5 ATR beyond the bar's extreme; 0.3%-2%.", "VWAP.", "At least 1 : 1", "None.", "None.",
              "Target, stop or 2 hours.", "2 hours"),
        [E("tec.vwap-and-profile-levels", "supports"), E("tec.band-mean-reversion", "supports"),
         E("exp.tails", "contradicts", "fat tails: 203 hours beyond 4 sd against 1.5 expected")],
        params={"k": 2.5, "adx": 22, "max_push": 0.65})

    add("BSL-16", "Swing-extreme sweep and reclaim", "liquidity_sweep", "15m", s16,
        "Stops and liquidations sit beyond obvious highs and lows; a bar that runs them and closes back inside on "
        "volume marks the sweep. Target the other side of the range.",
        rules("A 15m bar trades 0.05%+ below the prior 12-hour low and closes back above it, lower wick >= 50% of the "
              "bar, volume 1.5x average.", "Mirror at the 12-hour high.", "The close back inside the range.",
              "0.15 ATR beyond the sweep wick; 0.3%-3%.", "The opposite range extreme or 3R, whichever is nearer.",
              "At least 1 : 1.5 (else skipped)", "None.", "At +1R.", "Stop, target or 24 hours.", "24 hours"),
        [E("clm.liquidation-cascade-mechanism", "supports", "liquidation levels cluster at obvious prices"),
         E("tec.range-breakout-confirmation", "supports", "false breakouts reverse into the range"),
         E("exp.breakout_followthrough", "supports", "48% of breakouts failed within 3 days")],
        params={"n": 48, "pierce": 0.0005, "vol_x": 1.5})

    add("BSL-17", "Asian-range sweep at the London open", "liquidity_sweep", "5m", s17,
        "The thin Asian session leaves a range whose edges hold resting orders; when London runs one edge and closes "
        "back inside, fade toward the middle.",
        rules("Between the London open and three hours after it, a 5m bar trades 0.05%+ below the 00-07 UTC low and "
              "closes back above it.", "Mirror at the Asian high.", "The close back inside.",
              "0.1 ATR beyond the sweep; 0.2%-2%.", "The Asian range midpoint.", "At least 1 : 1.2 (else skipped)",
              "None.", "At +1R.", "Stop, target or 16:00 UTC.", "Until 16:00 UTC"),
        [E("clm.golden-hours", "supports", "creator claim: the Asian session is thin, London brings volume"),
         E("card.golden-hours-orb-london", "context", "the London anchor"),
         E("clm.calendar-effects-not-persistent", "contradicts", "time-of-day return patterns have not persisted")],
        params={"pierce": 0.0005})

    add("BSL-18", "Change of character + OTE pullback", "smc", "15m", s18,
        "Smart Money Concepts, objectively defined: after falling swing highs, a close above the last one is a change "
        "of character; buy the 70.5% retracement of that impulse with a resting order.",
        rules("The two latest 15m swing highs (2/2 fractals) fall, then a close crosses above the latest; rest a buy at "
              "70.5% of the leg from its low to the breakout high, valid 4 hours.", "Mirror after rising swing lows.",
              "The resting order must be traded through.", "Below the leg's low - 0.1 ATR; 0.25%-3%.",
              "The 0.27 extension of the leg, at least 2R.", "At least 1 : 2", "None.", "At +1R.",
              "Stop, target or 2 days.", "2 days"),
        [E("tec.range-breakout-confirmation", "context", "structure levels"),
         E("clm.profit-claims-not-evidence", "context", "SMC teaching is promotional; the rules here are only geometry"),
         E("clm.hindsight-example-picking", "contradicts")], params={"ote": 0.705})

    add("BSL-19", "Break of structure + retest", "smc", "1h", s19,
        "In a higher-high/higher-low structure, a close above the last swing high is a break of structure; buy the "
        "first retest that holds the broken level.",
        rules("Rising swing highs and lows (3/3 fractals); a close crosses above the latest swing high; within 12 bars a "
              "bar's low comes back to the level (+0.2/-0.3 ATR) and closes above it.", "Mirror.",
              "The retest close.", "0.2 ATR beyond the retest bar; 0.5%-5%.", "2.5R.", "1 : 2.5", "None.", "At +1R.",
              "Stop, target or 3 days.", "3 days"),
        [E("tec.range-breakout-confirmation", "supports", "a level that releases orders when it breaks"),
         E("tec.multi-timeframe-filter", "context")], params={"retest_bars": 12})

    add("BSL-20", "Order-block retest", "order_block", "1h", s20,
        "The last opposite candle before an impulse of 2+ ATR that broke structure is the order block; rest an order "
        "at its edge for the first return.",
        rules("An up-move of 2+ ATR over 3 bars that closes above the previous swing high; the last red candle before it "
              "is the block; when price returns near it, rest a buy at the block's high (6 hours).", "Mirror.",
              "Invalid once a bar closes beyond the far side of the block or after 30 bars.",
              "0.15 ATR beyond the block; 0.3%-4%.", "2.5R.", "1 : 2.5", "None.", "At +1R.", "Stop, target or 3 days.",
              "3 days"),
        [E("tec.order-flow-absorption", "context", "zones where size was absorbed"),
         E("clm.visible-book-not-intent", "contradicts", "intent is inferred, never observed")],
        params={"impulse_atr": 2.0, "valid_bars": 30})

    add("BSL-21", "Fair-value-gap retrace", "fvg", "15m", s21,
        "A three-candle imbalance (gap between candle 1's high and candle 3's low) left by a strong candle in the 1h "
        "trend direction; rest an order at the gap's midpoint.",
        rules("1h 20-EMA above the 50-EMA; candle 3's low is 0.05%+ above candle 1's high and candle 2's body is 1.2+ ATR: "
              "rest a buy at the gap midpoint for 3 hours.", "Mirror in a 1h downtrend.",
              "The resting order must be traded through.", "0.5 ATR beyond the gap; 0.25%-3%.", "2R.", "1 : 2", "None.",
              "At +1R.", "Stop, target or 12 hours.", "12 hours"),
        [E("tec.multi-timeframe-filter", "supports", "trade only with the 1h trend"),
         E("clm.hindsight-example-picking", "contradicts")], params={"min_gap": 0.0005, "body_atr": 1.2})

    add("BSL-22", "OI-confirmed trend continuation", "open_interest", "1h", s22,
        "Price and open interest rising together means new positions are joining the move; buy its pullback to the "
        "20-EMA while funding is not crowded.",
        rules("4h price change +1.0%+ and open interest +1.5%+, funding between its 20th and 80th 90-day percentile, and "
              "a 1h bar that tags the 20-EMA and closes above it.", "Mirror: price -1.0%, open interest +1.5% (new shorts).",
              "The 20-EMA close.", "1.5 x ATR(1h); 0.4%-4%.", "2.5R.", "1 : 2.5", "None.", "At +1R.",
              "Stop, target or 2 days.", "2 days"),
        [E("clm.open-interest-definition", "supports", "rising OI = new positions (not bullish by itself)"),
         E("tec.funding-crowding-filter", "supports", "funding as a filter, never a trigger")],
        params={"px": 0.010, "oi": 0.015}, needs=("oi",))

    add("BSL-23", "OI build-up range break", "open_interest", "1h", s23,
        "Open interest stacking while price goes nowhere means both sides are adding; the break out of the range "
        "traps one side, whose exits fuel the move.",
        rules("Over 12 hours the price is within 0.8% and the range is under 2.5 ATR, while open interest rose 3%+; a 1h "
              "close above the range high.", "A 1h close below the range low.", "The range break.",
              "The range midpoint; 0.4%-3%.", "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 24 hours.", "24 hours"),
        [E("clm.open-interest-definition", "supports"), E("clm.liquidation-cascade-mechanism", "supports"),
         E("tec.range-breakout-confirmation", "context")],
        params={"flat": 0.008, "range_atr": 2.5, "oi": 0.03}, needs=("oi",))

    add("BSL-24", "Crowded-funding fade", "funding", "1h", s24,
        "The research card's crowding flag (funding above its 90-day 95th percentile with open interest up over 7 "
        "days) is only a warning, so the trade needs price to turn: a close back below the 20-EMA after a 48h high.",
        rules("Funding in the bottom 5% of 90 days with open interest up over 7 days, a 48h low within the last 12 bars "
              "and a close crossing above the 20-EMA.",
              "Funding in the top 5% of 90 days, open interest up over 7 days, a 48h high within 12 bars, and a close "
              "crossing below the 20-EMA.", "The 20-EMA cross (crowding is not timing).",
              "0.2 ATR beyond the 48h extreme; 0.5%-5%.", "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 2 days.", "2 days"),
        [E("card.funding-crowding-filter-delta", "supports", "the 95th-percentile + OI flag"),
         E("clm.funding-crowding-not-timing", "supports", "crowding raises squeeze risk but does not say when"),
         E("clm.carry-large-time-varying", "supports", "high carry predicted crashes"),
         E("exp.funding_vs_returns", "contradicts", "next-8h returns by funding tercile: high -0.16 bp, not a clear reversal")],
        params={"hi": 0.95}, needs=("funding", "oi"))

    add("BSL-25", "Negative funding in an uptrend", "funding", "1h", s25,
        "The creators' claim that negative funding in an uptrend marks lows, made a rule: 4h uptrend, funding negative "
        "or near its 90-day low, entry when 1h RSI regains 50. Long only.",
        rules("4h close above a rising 50-EMA; funding below zero or in its bottom 10% of 90 days; a 1h close above the "
              "20-EMA with RSI(14) crossing above 50.", "None (long only, as the source).", "The RSI cross.",
              "The latest 1h swing low; 0.6%-5%.", "2.5R.", "1 : 2.5", "None.", "At +1R.", "Stop, target or 3 days.", "3 days"),
        [E("card.funding-crowding-filter", "supports", "stated: negative funding in an uptrend as added confidence"),
         E("clm.negative-funding-marked-lows", "supports", "creator claim, shown on past charts"),
         E("exp.funding_vs_returns", "contradicts", "the low funding tercile was followed by -2.77 bp over 8h"),
         E("clm.hindsight-example-picking", "contradicts")], needs=("funding",))

    add("BSL-26", "Pre-settlement funding unwind", "funding", "5m", s26,
        "Funding is paid in full by any position open at a snapshot (00, 08, 16 UTC). When it is double the base rate, "
        "the paying side has a reason to close just before; take the receiving side 40 to 10 minutes before and leave "
        "5 minutes after.",
        rules("|funding| >= 0.02% per 8h; between 40 and 10 minutes before the snapshot; if shorts pay (funding < 0), a "
              "5m close above the 9-EMA.", "If longs pay (funding > 0), a 5m close below the 9-EMA.",
              "The 9-EMA close.", "2 x ATR(5m); 0.3%-1.5%.", "1.5R.", "1 : 1.5", "None.", "At +1R.",
              "Stop, target or 5 minutes after the snapshot (the trade receives that funding).", "About 50 minutes"),
        [E("clm.delta-funding-schedule", "supports", "a position open at a snapshot pays the full 8 hours"),
         E("clm.funding-direction", "supports"),
         E("clm.funding-crowding-not-timing", "context", "a researcher hypothesis: no evidence yet")],
        params={"min_rate": 0.02, "from_min": 40, "to_min": 10}, needs=("funding",))

    add("BSL-27", "CVD divergence", "order_flow", "5m", s27,
        "A new price low that the cumulative taker delta does not confirm (sellers hitting bids without progress) "
        "suggests absorption; enter when price takes out the prior bar.",
        rules("Over the last 2 hours of 5m bars, the low of the last 3 bars is below the earlier low but the cumulative "
              "taker delta there is higher; a close above the previous bar's high.", "Mirror at highs.",
              "Requires every minute's trade tape in the window.", "0.2 ATR beyond the new extreme; 0.25%-2%.", "2R.",
              "1 : 2", "None.", "At +1R.", "Stop, target or 6 hours.", "6 hours"),
        [E("clm.cvd-needs-trades", "supports", "CVD from real trades, not candles"),
         E("tec.order-flow-absorption", "supports"), E("clm.absorption-meaning", "context", "an interpretation")],
        params={"n": 24}, needs=("flow",))

    add("BSL-28", "Volume-climax rejection", "order_flow", "15m", s28,
        "A bar with three times normal volume that makes a 24-hour extreme but closes away from it with a long wick: "
        "the last forced sellers (buyers) met size.",
        rules("Volume 3x the 50-bar average at a new 24h low, lower wick >= 55% of the bar, close in its top 40%.",
              "Mirror at a 24h high.", "The wick and close location.", "0.15 ATR beyond the wick; 0.3%-3%.", "2R.",
              "1 : 2", "None.", "At +1R.", "Stop, target or 12 hours.", "12 hours"),
        [E("tec.order-flow-absorption", "supports", "exhaustion at levels"), E("tec.liquidation-cascades", "supports", "forced exits end in a snap-back"),
         E("exp.tails", "context")], params={"vol_x": 3.0})

    add("BSL-29", "ATR-expansion candle (card variant)", "volatility", "1h", s29,
        "Exactly the backtest-ready researcher card: a 1h candle whose range is 1.5x ATR(14) starts a move; enter in "
        "its direction, stop 1 ATR, target 2 ATR.",
        rules("A 1h candle's range >= 1.5 x ATR(14) of the bars before it, green.", "The same candle, red.",
              "None beyond the candle (card).", "1 x ATR from entry (stated).", "2 x ATR (stated).", "1 : 2",
              "None (card).", "None (card).", "Stop or target.", "7 days (the card has none)"),
        [E("card.atr-expansion-1h-delta", "supports", "backtest-ready Delta variant; entry, stop, target stated"),
         E("card.atr-expansion-1h", "supports", "the creator's rule"),
         E("clm.atr-expansion-fee-gap", "contradicts", "+2.9% over 400 trades before Delta's 0.118% round trip"),
         E("clm.volatility-clustering", "context")], params={"k": 1.5, "stop_atr": 1.0, "tgt_atr": 2.0})

    add("BSL-30", "Squeeze release", "volatility", "30m", s30,
        "Bollinger bands inside the Keltner channel for 3 hours or more, then released with momentum: trade the "
        "direction of the release.",
        rules("BB(20, 2) inside KC(20, 1.5 ATR) for 6+ bars, released on this bar, momentum (12-bar slope of close minus "
              "the KC middle) positive, close above the upper band.", "Mirror.", "The momentum slope.",
              "1.5 x ATR(30m); 0.3%-4%.", "3R.", "1 : 3", "Chandelier 2 x ATR(30m) from +1.5R.", "At +1R.",
              "Stop, target, trail or 2 days.", "2 days"),
        [E("tec.volatility-expansion", "supports"), E("clm.volatility-clustering", "supports"),
         E("exp.compression_expansion", "contradicts", "compression did not predict a larger next-day range")],
        params={"min_squeeze": 6})

    add("BSL-31", "Liquidation-flush rebound", "liquidation", "5m", s31,
        "Delta publishes no liquidation feed, so a flush is inferred: a fast 2.5-ATR drop with open interest falling "
        "and one-sided aggression. When a 5m bar closes back above the prior bar's high, the forced selling is likely over.",
        rules("Within 30 minutes price fell 2.5 x ATR(1h), open interest fell 1.5%+, 60%+ of volume was taker selling "
              "and volume ran 2.5x normal; then a 5m close above the previous bar's high.",
              "Mirror after a short-squeeze spike (OI falling, taker buying).", "The first close back.",
              "0.2 ATR beyond the flush extreme; 0.3%-4%.", "50% retracement of the flush.", "At least 1 : 1.2",
              "None.", "At +1R.", "Stop, target or 6 hours.", "6 hours"),
        [E("tec.liquidation-cascades", "supports", "forced exits are price-insensitive; then a snap-back"),
         E("clm.no-liquidation-feed", "context", "inferred from price, OI and aggression - not reported events"),
         E("clm.cascades-per-year", "context", "creator: two or three large cascades a year"),
         E("tec.liquidation-cascades", "contradicts", "the end is visible only afterwards; a second wave")],
        params={"move_atr": 2.5, "oi": 0.015, "aggr": 0.60, "vol_x": 2.5}, needs=("oi", "flow"))

    add("BSL-32", "Cascade continuation", "liquidation", "1m", s32,
        "The early phase of a cascade: price moving fast, open interest dropping (forced closes) and 70% one-sided "
        "aggression. Ride it for minutes with a tight time limit.",
        rules("Price +0.8% in 5 minutes with open interest down 0.5%+ and 70%+ taker buying (shorts forced out).",
              "Price -0.8% in 5 minutes, open interest down 0.5%+, 70%+ taker selling.", "Requires the trade tape.",
              "The 5-minute extreme against the trade; 0.4%-2%.", "2R.", "1 : 2", "None.", "At +1R.",
              "Stop, target or 20 minutes.", "20 minutes"),
        [E("clm.liquidation-cascade-mechanism", "supports", "forced exits push price into more forced exits"),
         E("clm.no-liquidation-feed", "context"), E("tec.liquidation-cascades", "contradicts", "a cascade's end is unknowable in real time")],
        params={"move": 0.008, "oi": 0.005, "share": 0.70}, needs=("oi", "flow"))

    add("BSL-33", "Short/long squeeze ignition", "squeeze", "15m", s33,
        "Crowded shorts (funding at or below zero) with high open interest; a break to a new 24h high while open "
        "interest FALLS is shorts covering - join the squeeze. Mirror for crowded longs.",
        rules("Funding <= 0, open interest in its top 30% of 30 days, a 15m close above the 24h high, open interest down over the hour.",
              "Funding in its top 25% of 90 days, open interest high, a close below the 24h low, open interest falling.",
              "Falling open interest on the break (forced covering, not new buyers).",
              "0.2 ATR beyond the breakout bar; 0.4%-3%.", "2.5R.", "1 : 2.5", "Chandelier 2 x ATR(15m) from +1.5R.",
              "At +1R.", "Stop, target, trail or 24 hours.", "24 hours"),
        [E("tec.funding-crowding-filter", "supports", "a side paying funding is vulnerable to a squeeze"),
         E("clm.funding-crowding-not-timing", "supports"), E("clm.open-interest-definition", "supports")],
        params={"oi_rank": 0.70}, needs=("oi", "funding"))

    add("BSL-34", "Nasdaq lead-lag", "global", "15m", s34,
        "When Nasdaq-100 futures make a large 15-minute move during US trading and BTC has not followed, take the "
        "BTC side of the equity move.",
        rules("NQ futures +0.35% (and 1.5 sd) over 15 minutes, BTC's last 15m return at most +0.15%, BTC's 1h 20-EMA rising.",
              "Mirror.", "Fresh NQ data (Yahoo 5-minute bars, under 20 minutes old).", "1.5 x ATR(15m); 0.3%-3%.",
              "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 3 hours.", "3 hours"),
        [E("clm.btc-equity-correlation-rose", "supports", "daily BTC-S&P correlation rose to 0.36 (2020-21)"),
         E("exp.hour_of_day", "supports", "the largest BTC moves come at 13-15 UTC, the US open"),
         E("clm.aug-2024-deleveraging", "context", "cross-market deleveraging episodes")],
        params={"nq_move": 0.0035, "lag": 0.0015}, needs=("nasdaq",))

    add("BSL-35", "ETH-confirmed breakout", "global", "1h", s35,
        "A BTC breakout counts only when ether breaks out too: a market-wide move rather than one venue's order flow.",
        rules("The first BTC 1h close above its 24h high, with ETH (Delta ETHUSD) closed above its own 24h high within the last 2 hours.",
              "Mirror at the lows.", "ETH's confirmation.", "1.5 x ATR(1h); 0.4%-4%.", "2R.", "1 : 2", "None.",
              "At +1R.", "Stop, target or 2 days.", "2 days"),
        [E("clm.order-flow-common-component", "supports", "a common component drives prices across venues"),
         E("clm.fragmented-price-discovery", "context")], needs=("eth",))

    add("BSL-36", "Post-release breakout (wait rule)", "news", "5m", s36,
        "The card's rule: never trade the FOMC/CPI release itself; wait 15 minutes, then trade a 5m close beyond the "
        "release range if the release moved the market.",
        rules("15+ minutes after a scheduled FOMC or CPI release (verified calendar plus curated events), the release "
              "range (first 15 minutes) is at least 1 x ATR(1h), and a 5m close above it.", "A 5m close below it.",
              "Only within 2 hours of the release.", "The release range's midpoint; 0.4%-3%.", "2R.", "1 : 2", "None.",
              "At +1R.", "Stop, target or 3 hours.", "3 hours"),
        [E("card.event-wait-rule", "supports", "wait 15-30 minutes; the first move may reverse"),
         E("tec.macro-event-handling", "supports"), E("clm.cpi-release-time", "supports"), E("clm.fomc-2026-calendar", "supports"),
         E("clm.wait-after-release", "context", "creator claim")],
        params={"wait_min": 15, "range_atr": 1.0})

    add("BSL-37", "Unscheduled shock fade", "news", "5m", s37,
        "An unscheduled news shock (a minute six standard deviations wide on five times the volume) that fails to "
        "extend in the next 10-30 minutes and has already given back 30% is faded toward its 61.8% retracement.",
        rules("A 1m return of 6+ sd (240-minute sd) on 5x volume 10-30 minutes ago, no new extreme since, a 5m close "
              "that has retraced 30%+ of a down-shock: buy.", "Mirror for an up-shock: sell.",
              "No extension since the shock.", "0.2 ATR beyond the shock extreme; 0.3%-3%.",
              "The 61.8% retracement of the shock.", "At least 1 : 1.2", "None.", "At +1R.", "Stop, target or 2 hours.", "2 hours"),
        [E("exp.tails", "supports", "fat tails: many 4-sd hours"), E("clm.volatility-clustering", "context"),
         E("tec.macro-event-handling", "context", "unscheduled news is the failure mode of calendar rules")],
        params={"z": 6.0, "vol_x": 5.0, "retr": 0.30})

    add("BSL-38", "London-open range breakout (card variant)", "sessions", "5m", s38,
        "The backtest-ready researcher card exactly: the first 15 minutes from 08:00 London, a 5m close beyond it, "
        "stop one tick beyond the other side, 1:2, out by 16:00 UTC.",
        rules("A 5m close above the high of the 15 minutes from 08:00 Europe/London.", "A 5m close below its low.",
              "One trade a session; skipped if the range is wider than 1.5% of price.",
              "One tick (0.5 USD) beyond the opposite side (stated).", "2R (stated).", "1 : 2", "None (card).",
              "None (card).", "Stop, target or 16:00 UTC.", "Until 16:00 UTC"),
        [E("card.golden-hours-orb-london", "supports", "backtest-ready researcher variant"),
         E("card.golden-hours-orb", "supports", "the creator's golden-hours range"),
         E("clm.orb-crypto-disputed", "contradicts", "session ranges were gross-positive but rarely net-positive"),
         E("clm.intraday-edges-decayed", "contradicts")], params={"or_min": 15, "rr": 2.0})

    add("BSL-39", "New York open drive", "sessions", "5m", s39,
        "The US equity open moves BTC most (13-15 UTC). A strong first 15 minutes sets the direction; enter the first "
        "pullback that holds the drive's midpoint.",
        rules("The 15 minutes from 09:30 New York close 0.6 x ATR(15m)+ above their open on 1.3x volume; between 09:45 "
              "and 11:00 the pullback stays above the drive's midpoint and a 5m close takes out the prior bar's high.",
              "Mirror for a down drive.", "The midpoint holds.", "0.1 ATR beyond the midpoint; 0.35%-2.5%.", "2R.",
              "1 : 2", "None.", "At +1R.", "Stop, target or 16:00 New York.", "Until 16:00 New York"),
        [E("exp.hour_of_day", "supports", "moves are largest around 13-15 UTC"),
         E("clm.golden-hours", "supports", "creator: New York hours carry the volume"),
         E("clm.btc-equity-correlation-rose", "context")], params={"body_atr": 0.6, "vol_x": 1.3})

    add("BSL-40", "Asian-range reversion", "sessions", "15m", s40,
        "In a quiet Asian session (low ATR, low ADX) the first two hours set a range that tends to hold until London; "
        "fade its edges toward the middle.",
        rules("02:00-06:30 UTC, ADX(15m) < 20 and ATR in its lower half of 10 days; a 15m bar reaches the 00-02 UTC low "
              "(within 0.1%), closes back above it, RSI(14) under 40.", "Mirror at the range high (RSI over 60).",
              "The close back inside.", "0.4 ATR beyond the range edge; 0.25%-1.5%.", "The range midpoint.",
              "At least 1 : 1", "None.", "None.", "Target, stop or 07:00 UTC.", "Until 07:00 UTC"),
        [E("clm.golden-hours", "supports", "the Asian session is thin"),
         E("exp.weekday_weekend", "context", "quiet periods range less"),
         E("clm.calendar-effects-not-persistent", "contradicts")])

    add("BSL-41", "Triple-timeframe alignment", "mtf", "15m", s41,
        "4h trend, 1h pullback, 15m trigger - each read from closed bars only, the fix for the look-ahead the "
        "research documented.",
        rules("4h close above a rising 50-EMA; 1h RSI dipped into 38-52 within 6 hours and is back above 50; a 15m close "
              "above the last 3 bars' high and the 20-EMA.", "Mirror.", "All three timeframes agree on closed bars.",
              "Below the 8-bar 15m low - 0.2 ATR; 0.35%-3%.", "2.5R.", "1 : 2.5", "Chandelier 2 x ATR(15m) from +1.5R.",
              "At +1R.", "Stop, target, trail or 2 days.", "2 days"),
        [E("tec.multi-timeframe-filter", "supports", "align with the slower trend"),
         E("clm.repainting-lookahead", "supports", "only confirmed higher-timeframe bars"),
         E("clm.harness-leak-internal", "context", "this project's harness once read forming 4h bars")])

    add("BSL-42", "Prior-day high/low break and retest", "levels", "15m", s42,
        "Yesterday's UTC high and low are levels every desk sees. After a break, the first retest that holds is the entry.",
        rules("A 15m close crosses above the prior UTC day's high; later a bar comes back to it (within 0.1 ATR) and closes above.",
              "Mirror at the prior day's low.", "The held retest.", "0.25 ATR beyond the retest bar; 0.3%-2.5%.", "2R.",
              "1 : 2", "None.", "At +1R.", "Stop, target or 18 hours.", "18 hours"),
        [E("tec.range-breakout-confirmation", "supports", "watched levels release orders"),
         E("clm.hindsight-example-picking", "contradicts")])

    add("BSL-43", "Round-number rejection", "levels", "5m", s43,
        "Thousand-dollar levels collect resting orders and stops. A stretched approach that wicks into the level and "
        "closes back is faded.",
        rules("A 5m bar reaches within 0.05% below to 0.15% above a multiple of 1,000 from beneath, closes under it, upper "
              "wick >= 55%, RSI(14) >= 60: sell.", "Mirror at a level below (RSI <= 40): buy.", "The wick rejection.",
              "0.15% beyond the level/wick; 0.25%-1.5%.", "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 4 hours.", "4 hours"),
        [E("clm.liquidation-cascade-mechanism", "supports", "obvious prices gather stops and liquidation levels"),
         E("clm.hindsight-example-picking", "contradicts")], params={"step": 1000.0})

    add("BSL-44", "Engulfing at the 50-EMA", "price_action", "1h", s44,
        "A bullish engulfing candle that springs from the rising 50-EMA in a 50-over-200 trend.",
        rules("50-EMA above the 200-EMA and rising; a bullish engulfing 1h candle whose low reaches the 50-EMA (+0.25 ATR) "
              "and closes above it.", "Mirror in a downtrend.", "The engulfing close.",
              "0.1 ATR below the candle; 0.4%-4%.", "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 2 days.", "2 days"),
        [E("tec.trend-following-channels", "context"), E("clm.hindsight-example-picking", "contradicts")])

    add("BSL-45", "MVRV valuation regime + 4h trend turn", "onchain", "4h", s45,
        "On-chain valuation as context only: below a 1.0 MVRV (price under holders' average cost) take only longs, "
        "and only when the 4h trend turns; above 3.0, only shorts.",
        rules("CoinMetrics MVRV < 1.0 (latest daily value), a 4h close above the 20-EMA with RSI(14) crossing above 50.",
              "MVRV > 3.0, a close below the 20-EMA with RSI crossing below 50.", "The 4h trend turn.",
              "2.5 x ATR(4h); 2%-15%.", "None.", "Open (trail)", "Chandelier 3 x ATR(4h) from +1.5R.", "At +1.5R.",
              "Stop, trail or 21 days.", "21 days"),
        [E("tec.onchain-valuation-context", "supports", "context at cycle scale"),
         E("clm.realized-cap-definition", "supports"),
         E("clm.mvrv-z-thresholds-shift", "contradicts", "thresholds learned from past cycles shift"),
         E("clm.onchain-revisions", "context", "daily values revise after release")],
        params={"low": 1.0, "high": 3.0}, needs=("onchain",))

    add("BSL-46", "Exchange net-flow pressure", "onchain", "1h", s46,
        "Coins moving onto exchanges in unusual size (net inflow 1.5 sd above its 90-day mean) are potential supply: "
        "short only, on a 1h lower high. Unusual outflows: long only.",
        rules("Daily exchange net flow (inflow - outflow, BTC) z <= -1.5; rising 1h swing lows; a close crossing above the 20-EMA.",
              "Net flow z >= +1.5; falling swing highs; a close crossing below the 20-EMA.", "The price structure.",
              "0.2 ATR beyond the last swing; 0.6%-5%.", "2R.", "1 : 2", "None.", "At +1R.", "Stop, target or 2 days.", "2 days"),
        [E("tec.onchain-valuation-context", "context"),
         E("clm.entity-labels-revise", "contradicts", "exchange flows depend on address labels that revise"),
         E("clm.onchain-revisions", "contradicts", "preliminary ('flash') values change")],
        params={"z": 1.5}, needs=("onchain",))

    add("BSL-47", "Multi-factor confluence", "hybrid", "15m", s47,
        "Five independent reads - 4h trend, 1h momentum, order flow, positioning (funding/OI), volatility - must "
        "agree 4 of 5 before a 15m breakout is taken.",
        rules("At least 4 of: 4h close above the 50-EMA; 1h RSI 50-70 with a positive MACD histogram; last hour's taker "
              "buying >= 52% and book imbalance >= 0; funding below its 80th percentile with 4h open interest not falling; "
              "hourly ATR between its 15th and 90th percentile. Trigger: a 15m close above the last 4 bars' high.",
              "The mirror factors and a close below the 4-bar low.", "The factor score is part of the record.",
              "1.8 x ATR(15m); 0.4%-3%.", "2.5R.", "1 : 2.5", "Chandelier 2.5 x ATR(15m) from +1.5R.", "At +1R.",
              "Stop, target, trail or 24 hours.", "24 hours"),
        [E("tec.multi-timeframe-filter", "supports"), E("tec.funding-crowding-filter", "supports"),
         E("clm.cvd-needs-trades", "supports"), E("clm.multiple-testing-hurdle", "context", "more filters are more chances to overfit")],
        params={"min_score": 4}, needs=("book", "flow", "funding", "oi"))

    add("BSL-48", "Regime-switching hybrid", "hybrid", "1h", s48,
        "One strategy, two modes chosen by the market read: buy pullbacks when ADX says trend, fade the bands when it "
        "says range, and stand aside in between.",
        rules("Trend mode (ADX(1h) > 25): a 1h bar tags the 20-EMA and closes back above it, in the 4h 50-EMA's direction. "
              "Range mode (ADX < 18): a close below the lower Bollinger band with RSI under 30.",
              "Mirror in each mode.", "ADX between 18 and 25: no trade.", "Trend 2 x ATR; range 1.2 ATR beyond the bar; 0.3%-5%.",
              "Trend 2.5R; range the middle band.", "1 : 2.5 / at least 1 : 1", "None.", "Trend at +1R.",
              "Stop, target or the time limit.", "48 hours (trend) / 24 hours (range)"),
        [E("tec.trend-following-channels", "supports"), E("tec.band-mean-reversion", "supports"),
         E("exp.vol_clustering", "context", "regimes persist")])
    return S


CATALOG: list[Spec] = _catalog()
BY_ID = {s.sid: s for s in CATALOG}


def spec_doc(s: Spec) -> dict:
    """The page's view of a strategy (rules in words, research, parameters)."""
    return {"_id": s.key, "sid": s.sid, "version": s.version, "name": s.name, "category": s.cat,
            "category_label": CAT_LABEL.get(s.cat, s.cat), "timeframe": s.tf, "scan": s.scan, "description": s.desc,
            "rules": s.rules, "research": s.research, "params": s.params, "needs": list(s.needs), "origin": s.origin,
            "parent": s.parent, "change": s.change, "mods": s.mods, "exit_rule": bool(s.exit_fn)}
