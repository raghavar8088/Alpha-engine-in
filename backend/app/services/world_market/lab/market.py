"""Market state for the lab: closed bars per timeframe, the live order book, aggressor flow, open interest, funding,
cross-market references, on-chain context, the macro calendar - and the market-intelligence read built from them.

Bars hold CLOSED periods only. The engine (or a test) feeds this object; strategies read it through a `Ctx`."""

from __future__ import annotations

import bisect
import math
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import config as C
from . import indicators as I

UTC = timezone.utc
NAN = float("nan")

try:
    from zoneinfo import ZoneInfo
    _NY = ZoneInfo("America/New_York")
    _LDN = ZoneInfo("Europe/London")
except Exception:  # noqa: BLE001 - no tz database: fixed-rule fallback below
    _NY = _LDN = None


# ------------------------------------------------------------------------------------------------ clocks & sessions
def _nth_sunday(y: int, m: int, n: int) -> date:
    d = date(y, m, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_sunday(y: int, m: int) -> date:
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def ny_offset_h(day: date) -> int:
    """US Eastern offset from UTC on a day (-4 summer, -5 winter)."""
    if _NY is not None:
        return int(datetime(day.year, day.month, day.day, 12, tzinfo=_NY).utcoffset().total_seconds() // 3600)
    return -4 if _nth_sunday(day.year, 3, 2) <= day < _nth_sunday(day.year, 11, 1) else -5


def london_offset_h(day: date) -> int:
    if _LDN is not None:
        return int(datetime(day.year, day.month, day.day, 12, tzinfo=_LDN).utcoffset().total_seconds() // 3600)
    return 1 if _last_sunday(day.year, 3) <= day < _last_sunday(day.year, 10) else 0


def utc_day(t: float) -> date:
    return datetime.fromtimestamp(t, UTC).date()


def day_start(t: float) -> int:
    return int(t) // 86400 * 86400


def local_to_utc(day: date, hhmm: str, offset_h: int) -> int:
    h, m = (int(x) for x in hhmm.split(":"))
    return int(datetime(day.year, day.month, day.day, h, m, tzinfo=UTC).timestamp()) - offset_h * 3600


def london_open(t: float) -> int:
    """08:00 Europe/London on t's UTC day, as UTC epoch seconds (card.golden-hours-orb-london)."""
    d = utc_day(t)
    return local_to_utc(d, "08:00", london_offset_h(d))


def ny_open(t: float) -> int:
    """09:30 America/New_York (the US equity open) on t's UTC day."""
    d = utc_day(t)
    return local_to_utc(d, "09:30", ny_offset_h(d))


def ist_day(t: float) -> str:
    """The IST calendar day of a UTC epoch (the lab's trading day for daily P&L)."""
    return datetime.fromtimestamp(t + 19800, UTC).strftime("%Y-%m-%d")


def next_funding(t: float) -> int:
    base = day_start(t)
    for h in C.FUNDING_HOURS_UTC + (24,):
        x = base + h * 3600
        if x > t:
            return x
    return base + 86400


def macro_events(extra: list[dict] | None = None) -> list[dict]:
    """Scheduled releases as [{kind, t, label}] sorted by time: the verified list in config plus curated knowledge-base
    events (kinds fomc/cpi, status scheduled) whose day is not already listed."""
    seen = {(k, d) for k, d, _ in C.MACRO_EVENTS}
    rows = list(C.MACRO_EVENTS)
    for e in extra or []:
        k, d = e.get("kind"), str(e.get("at") or "")[:10]
        if k in C.EVENT_TIME_ET and len(d) == 10 and (k, d) not in seen:
            rows.append((k, d, C.EVENT_TIME_ET[k]))
            seen.add((k, d))
    out = []
    for k, d, hm in rows:
        try:
            dd = date.fromisoformat(d)
        except ValueError:
            continue
        out.append({"kind": k, "t": local_to_utc(dd, hm, ny_offset_h(dd)), "label": f"{k.upper()} {d} {hm} ET"})
    return sorted(out, key=lambda e: e["t"])


# ------------------------------------------------------------------------------------------------------- bars
class Bars:
    """Closed bars of one timeframe (oldest first) with taker buy/sell volume per bar (NaN = not seen)."""

    FIELDS = ("t", "o", "h", "l", "c", "v", "buy", "sell")

    def __init__(self, tf: str, keep: int | None = None):
        self.tf = tf
        self.sec = C.TF[tf] if tf in C.TF else 300
        self.keep = keep or C.KEEP_BARS.get(tf, 1000)
        self.rows: list[list[float]] = []
        self.version = 0
        self._arr: dict | None = None
        self._ind: dict = {}

    def __len__(self):
        return len(self.rows)

    @property
    def last_t(self) -> int | None:
        return int(self.rows[-1][0]) if self.rows else None

    def put(self, t, o, h, l, c, v, buy=NAN, sell=NAN) -> bool:
        """Add or correct a closed bar; returns True when it is a NEW bar."""
        row = [float(t), float(o), float(h), float(l), float(c), float(v or 0.0),
               NAN if buy is None else float(buy), NAN if sell is None else float(sell)]
        if self.rows and row[0] <= self.rows[-1][0]:
            j = bisect.bisect_left([r[0] for r in self.rows[-50:]], row[0])
            j += len(self.rows) - min(50, len(self.rows))
            if j < len(self.rows) and self.rows[j][0] == row[0]:
                old = self.rows[j]
                if math.isnan(row[6]) and not math.isnan(old[6]):
                    row[6], row[7] = old[6], old[7]
                if old[1:6] != row[1:6] or old[6:] != row[6:]:
                    self.rows[j] = row
                    self._touch()
            return False
        self.rows.append(row)
        if len(self.rows) > self.keep:
            del self.rows[: len(self.rows) - self.keep]
        self._touch()
        return True

    def _touch(self):
        self.version += 1
        self._arr = None
        self._ind = {}

    def arr(self) -> dict:
        if self._arr is None:
            a = np.array(self.rows, dtype=float) if self.rows else np.zeros((0, 8))
            self._arr = {k: a[:, i] for i, k in enumerate(self.FIELDS)}
            self._arr["t"] = self._arr["t"].astype(np.int64)
        return self._arr

    def __getattr__(self, k):
        if k in Bars.FIELDS:
            return self.arr()[k]
        raise AttributeError(k)

    def cached(self, key, fn):
        if key not in self._ind:
            self._ind[key] = fn()
        return self._ind[key]

    # indicator shortcuts (cached per bar version)
    def ema(self, n):
        return self.cached(("ema", n), lambda: I.ema(self.c, n))

    def sma(self, n):
        return self.cached(("sma", n), lambda: I.sma(self.c, n))

    def vsma(self, n):
        return self.cached(("vsma", n), lambda: I.sma(self.v, n))

    def atr(self, n=14):
        return self.cached(("atr", n), lambda: I.atr(self.h, self.l, self.c, n))

    def rsi(self, n=14):
        return self.cached(("rsi", n), lambda: I.rsi(self.c, n))

    def adx(self, n=14):
        return self.cached(("adx", n), lambda: I.adx(self.h, self.l, self.c, n))

    def bb(self, n=20, k=2.0):
        return self.cached(("bb", n, k), lambda: I.bollinger(self.c, n, k))

    def kc(self, n=20, k=1.5):
        return self.cached(("kc", n, k), lambda: I.keltner(self.h, self.l, self.c, n, k))

    def macd(self, f=12, s=26, g=9):
        return self.cached(("macd", f, s, g), lambda: I.macd(self.c, f, s, g))

    def hh(self, n):    # prior n-bar high (excludes the current bar)
        return self.cached(("hh", n), lambda: I.prior_highest(self.h, n))

    def ll(self, n):
        return self.cached(("ll", n), lambda: I.prior_lowest(self.l, n))

    def roc(self, n):
        return self.cached(("roc", n), lambda: I.roc(self.c, n))

    def supertrend(self, n=10, k=3.0):
        return self.cached(("st", n, k), lambda: I.supertrend(self.h, self.l, self.c, n, k))

    def swings(self, left=3, right=3):
        return self.cached(("sw", left, right), lambda: I.swings(self.h, self.l, left, right))

    def vwap(self):
        return self.cached(("vwap",), lambda: I.session_vwap(self.t, self.h, self.l, self.c, self.v))

    def delta(self):
        """Taker buy minus sell per bar (contracts); NaN where the flow was not seen."""
        return self.cached(("delta",), lambda: self.buy - self.sell)

    def pct_rank(self, key, arrfn, n):
        return self.cached(("pr", key, n), lambda: I.pct_rank(arrfn(), n))

    def candles(self, n=None):
        """The last n bars as simple objects (for the reused commodity_patterns detectors)."""
        a = self.arr()
        k = len(a["t"]) if n is None else min(n, len(a["t"]))
        return [_Bar(a["t"][i], a["o"][i], a["h"][i], a["l"][i], a["c"][i], a["v"][i]) for i in range(len(a["t"]) - k, len(a["t"]))]


class _Bar:
    __slots__ = ("ts", "open", "high", "low", "close", "volume")

    def __init__(self, ts, o, h, l, c, v):
        self.ts, self.open, self.high, self.low, self.close, self.volume = int(ts), float(o), float(h), float(l), float(c), float(v)


def aggregate(rows: list[list[float]], sec: int) -> list[list[float]]:
    """Closed 1-minute rows -> rows of a longer timeframe (epoch-aligned buckets; only COMPLETE buckets)."""
    out, cur, k = [], None, None
    need = sec // 60
    for r in rows:
        b = int(r[0]) // sec * sec
        if b != k:
            if cur is not None and cur[-1] == need:
                out.append(cur[:-1])
            k = b
            cur = [b, r[1], r[2], r[3], r[4], r[5], r[6], r[7], 1]
        else:
            cur[2] = max(cur[2], r[2])
            cur[3] = min(cur[3], r[3])
            cur[4] = r[4]
            cur[5] += r[5]
            cur[6] += r[6]
            cur[7] += r[7]
            cur[8] += 1
    if cur is not None and cur[-1] == need:
        out.append(cur[:-1])
    return out


# --------------------------------------------------------------------------------------------- book & flow
class Book:
    def __init__(self):
        self.bids: list[tuple[float, float]] = []    # (price, contracts), best first
        self.asks: list[tuple[float, float]] = []
        self.t = 0.0                                  # exchange timestamp (s)
        self.recv = 0.0                               # when we received it (s)

    def set(self, bids, asks, t, recv=None):
        self.bids, self.asks = bids[: C.BOOK_LEVELS], asks[: C.BOOK_LEVELS]
        self.t = t
        self.recv = recv if recv is not None else time.time()

    @property
    def ok(self) -> bool:
        return bool(self.bids and self.asks and self.bids[0][0] < self.asks[0][0])

    @property
    def mid(self) -> float | None:
        return (self.bids[0][0] + self.asks[0][0]) / 2 if self.ok else None

    @property
    def spread_bp(self) -> float | None:
        m = self.mid
        return (self.asks[0][0] - self.bids[0][0]) / m * 1e4 if m else None

    def age(self, now: float) -> float:
        return now - self.recv if self.recv else 1e9

    def imbalance(self, levels: int = 10) -> float | None:
        if not self.ok:
            return None
        b = sum(s for _, s in self.bids[:levels])
        a = sum(s for _, s in self.asks[:levels])
        return (b - a) / (b + a) if (a + b) > 0 else None

    def walk(self, side: int, qty: float) -> tuple[float | None, float]:
        """Fill `qty` contracts against the book: side +1 buys the asks, -1 sells the bids. Returns (vwap, filled).
        Beyond the kept levels the remainder is priced at the last level plus one tick per 10% of the order."""
        levels = self.asks if side > 0 else self.bids
        if not levels or qty <= 0:
            return None, 0.0
        left, cost = qty, 0.0
        for px, sz in levels:
            take = min(left, sz)
            cost += take * px
            left -= take
            if left <= 0:
                break
        if left > 0:      # deeper than the kept book: a conservative penalty
            px = levels[-1][0] + side * C.TICK * max(1, int(10 * left / qty))
            cost += left * px
        return cost / qty, qty


class Flow:
    """Aggressor (taker) volume per minute from the public trade feed. A minute counts only if the feed was connected
    for the whole of it; others stay unknown (NaN), never zero (as the premium desk's recorder does)."""

    def __init__(self):
        self.min: dict[int, list[float]] = {}         # minute -> [buy, sell, trades]
        self.covered_from: int | None = None
        self.last_px: float | None = None
        self.last_t = 0.0
        self.recent: deque = deque(maxlen=4000)       # (t, px, size, side) for the last few minutes

    def connected(self, now: float):
        self.covered_from = (int(now) // 60 + 1) * 60

    def lost(self):
        self.covered_from = None

    def trade(self, t: float, px: float, size: float, side: int):
        self.last_px, self.last_t = px, t
        self.recent.append((t, px, size, side))
        if self.covered_from is None or t < self.covered_from:
            return
        m = int(t) // 60 * 60
        x = self.min.setdefault(m, [0.0, 0.0, 0])
        x[0 if side > 0 else 1] += size
        x[2] += 1

    def minute(self, m: int) -> tuple[float, float]:
        if self.covered_from is None or m < self.covered_from:
            return NAN, NAN
        x = self.min.get(m)
        return (x[0], x[1]) if x else (0.0, 0.0)

    def prune(self, keep_from: int):
        for k in [k for k in self.min if k < keep_from]:
            del self.min[k]

    def window(self, now: float, secs: float) -> tuple[float, float, int]:
        """Taker buy/sell contracts and trade count over the last `secs` seconds (from the live tape)."""
        b = s = 0.0
        n = 0
        for t, _px, sz, side in reversed(self.recent):
            if t < now - secs:
                break
            if side > 0:
                b += sz
            else:
                s += sz
            n += 1
        return b, s, n


# ------------------------------------------------------------------------------------------------ market data
class MarketData:
    def __init__(self):
        self.bars = {tf: Bars(tf) for tf in C.TF}
        self.book = Book()
        self.flow = Flow()
        self.ticker: dict = {}                        # latest v2/ticker fields for BTCUSD
        self.ticker_t = 0.0
        self.mark: float | None = None
        self.funding_rate: float | None = None        # percent per 8 hours
        self.next_funding_t: int | None = None
        self.predicted_funding: float | None = None   # the venue's predicted next rate (funding_rate channel)
        self.oi_min: dict[int, float] = {}            # minute -> open interest (BTC), live samples
        self.oi_hist: list[tuple[int, float]] = []    # (t, oi) from REST (5m then 1h), oldest first
        self.funding_hist: list[tuple[int, float]] = []   # (t, percent per 8h) hourly
        self.refs: dict[str, dict] = {s: {"bars": Bars("5m", 2000), "ticker": {}, "t": 0.0} for s in C.REFERENCE_SYMBOLS}
        self.nq = {"bars": Bars("5m", 2000), "t": 0.0, "open": False}
        self.usd_inr = {"rate": None, "t": 0.0, "source": None}
        self.onchain: dict = {}
        self.mempool: dict = {}
        self.events: list[dict] = macro_events()
        self.ws = {"connected": False, "since": None, "last_msg": 0.0, "reconnects": 0, "error": None}
        self.rest = {"last_ok": 0.0, "errors": 0, "error": None}

    # ---- 1-minute bars in, higher timeframes derived ------------------------------------------------------------
    def put_minute(self, t, o, h, l, c, v) -> list[str]:
        """A closed 1-minute bar. Returns the timeframes whose bar closed with it (always '1m' first)."""
        buy, sell = self.flow.minute(int(t))
        new = self.bars["1m"].put(t, o, h, l, c, v, buy, sell)
        oi = self.ticker.get("oi")
        if oi is not None and new:
            self.oi_min[int(t)] = float(oi)
        if not new:
            return []
        closed = ["1m"]
        end = int(t) + 60
        rows1 = self.bars["1m"].rows
        for tf, sec in C.TF.items():
            if tf == "1m" or end % sec:
                continue
            start = end - sec
            seg = [r for r in rows1[-(sec // 60 + 2):] if start <= r[0] < end]
            if len(seg) == sec // 60:
                agg = aggregate(seg, sec)
                if agg:
                    r = agg[0]
                    if self.bars[tf].put(*r):
                        closed.append(tf)
        cut = int(t) - 3 * 86400
        if len(self.oi_min) > 5000:
            for k in [k for k in self.oi_min if k < cut]:
                del self.oi_min[k]
        self.flow.prune(int(t) - 600)
        return closed

    # ---- derived series ------------------------------------------------------------------------------------------
    def price(self) -> float | None:
        if self.flow.last_px:
            return self.flow.last_px
        return self.book.mid or (self.bars["1m"].rows[-1][4] if self.bars["1m"].rows else None)

    def oi_at(self, t: float) -> float | None:
        m = int(t) // 60 * 60
        for k in range(m, m - 600, -60):
            if k in self.oi_min:
                return self.oi_min[k]
        if self.oi_hist:
            ts = [x[0] for x in self.oi_hist]
            j = bisect.bisect_right(ts, t) - 1
            if j >= 0 and t - self.oi_hist[j][0] <= 4 * 3600:
                return self.oi_hist[j][1]
        return None

    def oi_now(self) -> float | None:
        v = self.ticker.get("oi")
        return float(v) if v is not None else None

    def oi_change(self, now: float, secs: float) -> float | None:
        a, b = self.oi_at(now - secs), self.oi_now()
        if a is None:
            a = self.oi_at(now - secs - 300)
        return (b / a - 1.0) if (a and b) else None

    def oi_pct_rank(self, days: int = 30) -> float | None:
        cur = self.oi_now()
        if cur is None or not self.oi_hist:
            return None
        cut = self.oi_hist[-1][0] - days * 86400
        vals = [v for t, v in self.oi_hist if t >= cut]
        return (sum(1 for v in vals if v <= cur) / len(vals)) if len(vals) >= 48 else None

    def funding_pct_rank(self, days: int = 90) -> float | None:
        if self.funding_rate is None or not self.funding_hist:
            return None
        cut = self.funding_hist[-1][0] - days * 86400
        vals = [v for t, v in self.funding_hist if t >= cut]
        return (sum(1 for v in vals if v <= self.funding_rate) / len(vals)) if len(vals) >= 48 else None

    def funding_quantile(self, q: float, days: int = 90) -> float | None:
        if not self.funding_hist:
            return None
        cut = self.funding_hist[-1][0] - days * 86400
        vals = sorted(v for t, v in self.funding_hist if t >= cut)
        return vals[min(len(vals) - 1, int(q * len(vals)))] if len(vals) >= 48 else None

    def nq_fresh(self, now: float, max_age: float = 1500) -> bool:
        b = self.nq["bars"]
        return bool(b.rows) and now - (b.last_t + b.sec) <= max_age

    def ref_fresh(self, sym: str, now: float, max_age: float = 900) -> bool:
        b = self.refs[sym]["bars"]
        return bool(b.rows) and now - (b.last_t + b.sec) <= max_age

    def health(self, now: float) -> dict:
        """What is fresh: entries are allowed only when the venue data is live."""
        why = []
        if not self.ws["connected"]:
            why.append("websocket disconnected")
        if self.book.age(now) > C.STALE_BOOK_S:
            why.append(f"order book {int(self.book.age(now))} s old")
        if now - self.flow.last_t > C.STALE_TRADE_S:
            why.append("no trade print for over a minute")
        b1 = self.bars["1m"]
        if not b1.rows or now - (b1.last_t + 60) > 180:
            why.append("1-minute bars more than 3 minutes behind")
        return {"live": not why, "why": why}


# ------------------------------------------------------------------------------------------- market intelligence
def _trend_state(b: Bars) -> dict:
    if len(b) < 210:
        return {"state": "unknown"}
    c = b.c
    e20, e50, e200 = b.ema(20)[-1], b.ema(50)[-1], b.ema(200)[-1]
    adx, pdi, ndi = (x[-1] for x in b.adx(14))
    slope50 = (b.ema(50)[-1] / b.ema(50)[-6] - 1.0) if len(b) > 60 else 0.0
    up = c[-1] > e20 > e50 > e200
    dn = c[-1] < e20 < e50 < e200
    if up and I.fin(adx) and adx >= 25:
        st = "strong_bull"
    elif dn and I.fin(adx) and adx >= 25:
        st = "strong_bear"
    elif I.fin(adx) and adx < 20:
        st = "sideways"
    elif c[-1] > e50 and slope50 > 0:
        st = "bull"
    elif c[-1] < e50 and slope50 < 0:
        st = "bear"
    else:
        st = "mixed"
    return {"state": st, "adx": _r(adx, 1), "pdi": _r(pdi, 1), "ndi": _r(ndi, 1), "ema20": _r(e20), "ema50": _r(e50),
            "ema200": _r(e200), "slope50_pct": _r(slope50 * 100, 3), "close": _r(c[-1])}


def _r(x, d=2):
    try:
        x = float(x)
        return round(x, d) if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def intelligence(md: MarketData, now: float) -> dict:
    """The continuous market read (section 4 of the owner's brief). Every field says what it is computed from."""
    out: dict = {"t": now}
    px = md.price()
    out["price"] = _r(px)
    b1, b15, b1h, b4h = md.bars["1m"], md.bars["15m"], md.bars["1h"], md.bars["4h"]
    tr = {tf: _trend_state(md.bars[tf]) for tf in ("15m", "1h", "4h")}
    out["trend"] = tr
    s1, s4 = tr["1h"].get("state"), tr["4h"].get("state")
    if s1 in ("strong_bull",) and s4 in ("strong_bull", "bull"):
        regime = "strong_bullish"
    elif s1 in ("strong_bear",) and s4 in ("strong_bear", "bear"):
        regime = "strong_bearish"
    elif s1 == "sideways" or (s1 in ("mixed",) and s4 in ("sideways", "mixed")):
        regime = "sideways"
    elif s1 in ("bull", "strong_bull") or (s4 in ("bull", "strong_bull") and s1 != "bear"):
        regime = "bullish"
    elif s1 in ("bear", "strong_bear") or s4 in ("bear", "strong_bear"):
        regime = "bearish"
    else:
        regime = "unknown" if s1 == "unknown" else "sideways"
    out["regime"] = regime

    # volatility: hourly ATR as % of price against its own last 30 days (exp.vol_clustering: it persists)
    vol = {"state": "unknown"}
    if len(b1h) > 60:
        atrp = b1h.atr(14) / b1h.c
        pr = b1h.pct_rank("atrp", lambda: atrp, 720)[-1]
        rv1 = float(np.nanstd(np.diff(np.log(b1.c[-61:])))) * math.sqrt(60 * 24 * 365) * 100 if len(b1) > 61 else None
        vol = {"atr1h_pct": _r(atrp[-1] * 100, 3), "atr1h_pct_rank": _r(pr, 3),
               "realised_1h_annual_pct": _r(rv1, 1),
               "state": "high" if I.fin(pr) and pr >= 0.8 else "low" if I.fin(pr) and pr <= 0.2 else "normal"}
        if len(b1h) > 40:
            w = b1h.bb(20, 2.0)[3]
            wpr = b1h.pct_rank("bbw", lambda: w, 720)[-1]
            vol["bb_width_pct_rank"] = _r(wpr, 3)
            vol["compression"] = bool(I.fin(wpr) and wpr <= 0.15)
    out["volatility"] = vol

    mom = {"state": "unknown"}
    if len(b1h) > 30 and len(b15) > 30:
        r1h, r15 = b1h.rsi(14)[-1], b15.rsi(14)[-1]
        roc4h = b1h.roc(4)[-1]
        hist = b1h.macd()[2][-1]
        if I.fin(r1h, roc4h):
            if r1h >= 60 and roc4h > 0:
                st = "strong_up"
            elif r1h <= 40 and roc4h < 0:
                st = "strong_down"
            elif 45 <= r1h <= 55:
                st = "flat"
            else:
                st = "weak_up" if r1h > 50 else "weak_down"
            mom = {"state": st, "rsi1h": _r(r1h, 1), "rsi15m": _r(r15, 1), "roc4h_pct": _r(roc4h * 100, 2),
                   "macd_hist_1h": _r(hist, 2)}
    out["momentum"] = mom

    brk = {"state": "unknown"}
    if len(b1h) > 30 and px:
        hi24, lo24 = float(np.max(b1h.h[-24:])), float(np.min(b1h.l[-24:]))
        brk = {"high_24h": _r(hi24), "low_24h": _r(lo24),
               "state": "breaking_up" if px >= hi24 else "breaking_down" if px <= lo24 else "inside",
               "position_in_range": _r((px - lo24) / (hi24 - lo24), 3) if hi24 > lo24 else None}
        r = b1h.rsi(14)
        sh, sl = b1h.swings(3, 3)
        lows = I.last_valid(sl, 2)
        highs = I.last_valid(sh, 2)
        div = None
        if len(lows) == 2 and lows[0][1] < lows[1][1] and I.fin(r[lows[0][0] - 3], r[lows[1][0] - 3]) \
                and r[lows[0][0] - 3] > r[lows[1][0] - 3]:
            div = "bullish_divergence"
        if len(highs) == 2 and highs[0][1] > highs[1][1] and I.fin(r[highs[0][0] - 3], r[highs[1][0] - 3]) \
                and r[highs[0][0] - 3] < r[highs[1][0] - 3]:
            div = "bearish_divergence" if div is None else "both"
        brk["reversal_signal"] = div
    out["breakout"] = brk

    # liquidity accumulation: compression with fading volume
    acc = {"state": "unknown"}
    if len(b1h) > 60:
        vr = b1h.v[-12:].mean() / max(1e-9, np.nanmean(b1h.v[-168:]))
        acc = {"volume_12h_vs_7d": _r(vr, 3),
               "state": "accumulating" if vol.get("compression") and vr < 0.9 else "normal"}
    out["accumulation"] = acc

    pres = {"state": "unknown"}
    bb, ss, n = md.flow.window(now, 900)
    imb = md.book.imbalance(10)
    if bb + ss > 0:
        share = bb / (bb + ss)
        pres = {"taker_buy_share_15m": _r(share, 3), "trades_15m": n, "book_imbalance_10": _r(imb, 3),
                "state": "buying" if share >= 0.56 else "selling" if share <= 0.44 else "balanced"}
    out["pressure"] = pres

    oi = {"now_btc": _r(md.oi_now(), 1)}
    for lab, secs in (("1h", 3600), ("4h", 14400), ("24h", 86400)):
        ch = md.oi_change(now, secs)
        oi[f"change_{lab}_pct"] = _r(ch * 100, 2) if ch is not None else None
    oi["pct_rank_30d"] = _r(md.oi_pct_rank(30), 3)
    out["open_interest"] = oi

    fr = md.funding_rate
    fpr = md.funding_pct_rank(90)
    out["funding"] = {"rate_pct_8h": _r(fr, 5), "pct_rank_90d": _r(fpr, 3), "next_settlement": md.next_funding_t,
                      "annualised_pct": _r(fr * 3 * 365, 2) if fr is not None else None,
                      "state": "extreme_positive" if fpr is not None and fpr >= 0.95 else
                      "extreme_negative" if fpr is not None and fpr <= 0.05 else
                      "negative" if fr is not None and fr < 0 else "normal" if fr is not None else "unknown"}

    sq = "none"
    ch1 = md.oi_change(now, 3600)
    if len(b1h) > 2 and ch1 is not None and px:
        p1 = px / b1h.c[-1] - 1.0 if b1h.rows else 0.0
        if p1 > 0.004 and ch1 < -0.01:
            sq = "short_squeeze (price up, open interest falling)"
        elif p1 < -0.004 and ch1 < -0.01:
            sq = "long_liquidation (price down, open interest falling)"
        elif fpr is not None and fpr >= 0.9 and ch1 > 0.01:
            sq = "crowded_longs (high funding, open interest rising)"
        elif fpr is not None and fpr <= 0.1 and ch1 > 0.01:
            sq = "crowded_shorts (low funding, open interest rising)"
    out["squeeze"] = sq

    g = {}
    for sym in C.REFERENCE_SYMBOLS:
        rb = md.refs[sym]["bars"]
        if len(rb) > 13:
            g[sym] = {"change_1h_pct": _r((rb.c[-1] / rb.c[-13] - 1) * 100, 2), "fresh": md.ref_fresh(sym, now)}
            if len(md.bars["5m"]) > 100 and len(rb) > 100:
                g[sym]["corr_5m_24h"] = _r(_corr_aligned(md.bars["5m"], rb, 288), 3)
    nb = md.nq["bars"]
    if len(nb) > 13:
        g["NASDAQ_100_FUT"] = {"change_1h_pct": _r((nb.c[-1] / nb.c[-13] - 1) * 100, 2), "fresh": md.nq_fresh(now),
                               "corr_5m": _r(_corr_aligned(md.bars["5m"], nb, 288), 3)}
    out["global"] = g

    ev = [e for e in md.events if e["t"] >= now - 6 * 3600][:4]
    shock = None
    if len(b1) > 250:
        r = np.diff(np.log(b1.c[-241:]))
        sd = float(np.std(r[:-15])) if len(r) > 20 else 0
        if sd > 0:
            z = np.abs(r[-15:]) / sd
            if z.max() >= 5:
                shock = {"max_z": _r(z.max(), 1), "minutes_ago": int(15 - int(np.argmax(z)))}
    nxt = next((e for e in md.events if e["t"] >= now), None)
    out["news"] = {"next_event": nxt, "recent_or_next": ev, "price_shock_15m": shock,
                   "event_window": bool(nxt and nxt["t"] - now <= 3600) or any(0 <= now - e["t"] <= 3600 for e in md.events)}
    out["onchain"] = md.onchain.get("latest") or {}
    out["mempool"] = md.mempool or {}

    h = md.health(now)
    why = list(h["why"])
    sp = md.book.spread_bp
    if sp is not None and sp > C.DEFAULT_SETTINGS["max_spread_bp"]:
        why.append(f"spread {sp:.2f} bp")
    if shock:
        why.append("a price shock in the last 15 minutes")
    out["conditions"] = {"tradeable": not why, "why": why, "spread_bp": _r(sp, 3), "health": h}
    return out


def _corr_aligned(a: Bars, b: Bars, n: int) -> float | None:
    ta, tb = a.t, b.t
    common = np.intersect1d(ta[-(n + 50):], tb[-(n + 50):])[-n:]
    if len(common) < 30:
        return None
    ia = np.searchsorted(ta, common)
    ib = np.searchsorted(tb, common)
    ra = np.diff(np.log(a.c[ia]))
    rb = np.diff(np.log(b.c[ib]))
    if np.std(ra) == 0 or np.std(rb) == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])
