"""Twelve more Bitcoin option buyers (catalog.BOW, source btc_option_web) on Delta Exchange India's real option quotes.

The owner's ask of 24 Dec 2026, on two backtest tables of the study of 451 option-buying strategies found on the web: "add the
BTC strategies for paper trading in the Premium Strategies module". btc_opt_versions.py holds six of the first table's eight; these
are its other two (S202-V273, S042-V093) and the ten strategies of the second table with the rules exactly as published (V000).
All were picked after the study's months (19 Dec 2024 - 21 Dec 2026) and none passed a luck test, so only their trades from
settings.BOW_START_T on are a real test. Never re-tune them.

They run as the first six do, on the same code: one call on an up signal or one put on a down signal at a time, bought at the ask
of the minute after the signal bar closes and sold at the bid of the minute after the exit is decided, Delta's fees, 1% of the
account's equity in premium a trade, never more contracts than Delta's book usually shows. What differs:

- bars up to a day. Signals and stops need long averages (200 days, 200 four-hour bars), so the index's finished hours are kept
  from 1 Mar 2024 in DATA/btc_index_1h.npz: Delta's own hourly candles up to the minutes that btc_opt_versions.py keeps, then
  those minutes hour by hour. A stored hour never changes. Bars under an hour come from the minutes themselves;
- the contract is the at-the-money strike of the first expiry at least 6 hours away (daily), of the first Friday at least 2 days
  away (weekly), or of the first last-Friday-of-the-month at least 20 days away (monthly);
- the bitcoin stop is a number of ATR(14) of the signal's bars, or the other end of the signal bar, from the index at the fill;
  the bitcoin target a multiple of that distance.

`run` is called by dx_cycle.py after the first six, as its own step: a fault here cannot reach the other option books. Paper only:
nothing here can reach a broker.
"""

from __future__ import annotations

import json
import logging
import os
import time
import types
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import btc_opt_versions as B     # the index's minutes, the choice among quoted strikes, the engine and the ledger documents
import catalog as C
import dx_chain as X
import dx_desk as D
import ledger as L
import settings as S
import dx_engine as E            # noqa: E402  (found through dx_desk)

log = logging.getLogger("premium.bow")
MKT = B.MKT
HOURS = S.DATA / "btc_index_1h.npz"
FIRST_H = int(datetime(2024, 3, 1, tzinfo=timezone.utc).timestamp())            # where the study's averages begin
INDEX_FROM = int(datetime(2024, 12, 16, tzinfo=timezone.utc).timestamp())       # before it the study read the perpetual's prices


# ── the rules ────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Rule:
    tf: int                          # signal bars, minutes
    kind: str                        # see raw_signals
    p: tuple                         # its settings
    what: tuple                      # (up, down) in words, for the trade list
    hold: int                        # longest hold, minutes
    expiry: str = "daily"            # daily | weekly | monthly
    filters: tuple = ()              # ("trend", tf, "ema" | "sma", n) | ("adx", tf, n, least) | ("volume", tf, n, times)
    stop: float | None = None        # % of the price paid
    target: float | None = None
    atr_stop: float | None = None    # bitcoin stop, this many ATR(14) of the signal's bars from the index at the fill ...
    bar_stop: bool = False           # ... or at the other end of the signal bar
    rr: float | None = None          # bitcoin target, this many times the stop's distance
    opposite: bool = False           # out on the next opposite signal
    one_a_day: bool = False          # one trade a UTC day
    before: int = 30                 # out this many minutes before expiry


DAY, H4 = 1440, 240
_TURTLE = ("Turtle: daily close above the last 55 days", "Turtle: daily close below the last 55 days")
RULES = {
    "S291-V000": Rule(15, "bollinger", (18, 3.4), ("Bollinger: 15m close above the upper band", "Bollinger: 15m close below the lower band"),
                      480, target=100.0, atr_stop=5.2),
    "S425-V000": Rule(H4, "donchian", (20,), ("Donchian: 4h close above the last 20 bars", "Donchian: 4h close below the last 20 bars"),
                      4320, "weekly", (("trend", H4, "ema", 200),), atr_stop=2.0, rr=3.0),
    "S013-V000": Rule(H4, "range", (24, 1.5), ("Volume breakout: big green 4h bar", "Volume breakout: big red 4h bar"),
                      4320, "weekly", (("volume", H4, 24, 2.0), ("trend", DAY, "ema", 200)), target=100.0, atr_stop=2.0),
    "S272-V000": Rule(DAY, "keltner", (20, 20, 2.0), ("Keltner: daily close above the upper band", "Keltner: daily close below the lower band"),
                      14400, "monthly", bar_stop=True, rr=2.0),
    "S018-V000": Rule(H4, "williams", (42, -80.0, -20.0), ("Williams %R: 4h turn up from below -80", "Williams %R: 4h turn down from above -20"),
                      4320, "weekly", (("trend", H4, "sma", 200),), target=100.0, atr_stop=3.0),
    "S257-V000": Rule(DAY, "donchian", (55,), _TURTLE, 14400, "monthly", atr_stop=2.0),
    "S237-V000": Rule(H4, "in_line", (10, 25, 50), ("Averages in line: 4h SMA 10 over 25 over 50", "Averages in line: 4h SMA 10 under 25 under 50"),
                      4320, "weekly", (("adx", H4, 14, 20.0),), stop=50.0, target=100.0, opposite=True),
    "S204-V000": Rule(H4, "ema_cross", (50, 200), ("EMA cross: 4h EMA 50 over 200", "EMA cross: 4h EMA 50 under 200"),
                      4320, "weekly", atr_stop=3.0, rr=3.0),
    "S334-V000": Rule(DAY, "donchian", (55,), _TURTLE, 14400, "monthly", stop=50.0, target=100.0, atr_stop=2.0),
    "S308-V000": Rule(DAY, "donchian", (55,), _TURTLE, 14400, "monthly", stop=50.0, target=100.0, opposite=True),
    "S202-V273": Rule(30, "macd", (18, 26, 7), ("MACD: 30m line over its signal", "MACD: 30m line under its signal"),
                      480, filters=(("trend", 60, "ema", 200), ("adx", 60, 14, 20.0)), atr_stop=2.0, rr=2.0),
    # the range of 10:30 - 11:00 UTC (16:00 - 16:30 IST), then the first close beyond it within four hours
    "S042-V093": Rule(5, "opening_range", (10 * 60 + 30, 30, 240), ("Opening range: 5m close above it", "Opening range: 5m close below it"),
                      480, stop=80.0, target=100.0, one_a_day=True),
}


# ── the index's hours ────────────────────────────────────────────────────────────────

def _fetch_hours(symbol: str, a: int, b: int) -> dict:
    """{hour: (open, high, low, close, volume)} of Delta's finished hourly candles from a to b (both starts)."""
    out: dict = {}
    while a <= b:
        z = min(a + 1900 * 3600, b)
        q = urllib.parse.urlencode({"resolution": "1h", "symbol": symbol, "start": a, "end": z})
        for k in range(3):
            try:
                req = urllib.request.Request(f"{X.API}/v2/history/candles?{q}", headers={"User-Agent": "premium-paper-desk"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    rows = json.load(r).get("result") or []
                break
            except Exception:  # noqa: BLE001 - tried again, then the books wait for the next cycle
                if k == 2:
                    raise
                time.sleep(1.0)
        for x in rows:
            t = int(x["time"])
            if x.get("close") is not None and a <= t <= z:
                out[t] = (float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]), float(x.get("volume") or 0.0))
        a = z + 3600
    return out


def _older(a: int, b: int, fetch) -> np.ndarray:
    """Delta's own hours a to b: prices of the perpetual before INDEX_FROM and of the index from then on, the perpetual's volume."""
    perp = fetch(B.PERP, a, b)
    idx = fetch(B.INDEX, max(a, INDEX_FROM), b) if b >= INDEX_FROM else {}
    px = {t: v for t, v in perp.items() if t < INDEX_FROM} | idx
    lost = (b - a) // 3600 + 1 - len(px)
    if lost > 24:                                             # a poor answer must not become the history: asked again next cycle
        raise RuntimeError(f"Delta's hourly candles miss {lost} hours")
    rows, last = [], px[min(px)][0]
    for t in range(a, b + 3600, 3600):
        o, h, l, c = px[t][:4] if t in px else (last, last, last, last)
        last = c
        rows.append((t, o, h, l, c, perp[t][4] if t in perp else 0.0))
    return np.array(rows, dtype=np.float64)


def hours(k: B.Candles, fetch=_fetch_hours, path: Path | None = None) -> np.ndarray:
    """Every finished hour from FIRST_H to the last one in the minutes `k`, as rows (start, o, h, l, c, v)."""
    path = path or HOURS
    m = np.zeros((0, 6))
    try:
        with np.load(path) as z:
            m = z["m"]
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        pass                                                  # none yet, or unreadable: read it all again
    if len(m) and (m[0, 0] != FIRST_H or np.any(np.diff(m[:, 0]) != 3600)):
        m = np.zeros((0, 6))
    n0 = len(m)
    first = -(-k.t0 // 3600) * 3600                           # the first whole hour of the minutes
    a = int(m[-1, 0]) + 3600 if n0 else FIRST_H
    if a < first:
        m = np.concatenate([m, _older(a, first - 3600, fetch)])
        a = first
    i, n = (a - k.t0) // 60, max((k.upto - a) // 3600, 0)
    if n:
        o, h, l, c, v = (x[i:i + n * 60].reshape(n, 60) for x in (k.o, k.h, k.l, k.c, k.v))
        m = np.concatenate([m, np.column_stack([a + 3600 * np.arange(n), o[:, 0], h.max(1), l.min(1), c[:, -1], v.sum(1)])])
    if len(m) > n0:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(tmp, m=m)
        os.replace(tmp, path)
    return m


class Bars:
    """Bars of every size on the UTC clock (t = their closes), from the minutes under an hour and from the hours above, with the
    averages that several rules share."""

    def __init__(self, k: B.Candles, h: np.ndarray):
        self.k, self._memo = k, {}
        self.ht = h[:, 0].astype(np.int64)
        self.h = [np.asarray(h[:, i], np.float32).astype(np.float64) for i in range(1, 6)]      # the study's precision

    def _once(self, key, make):
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]

    def get(self, tf: int) -> dict:
        if tf < 60:
            return self.k.bars(tf)
        return self._once(("bars", tf), lambda: self._long(tf))

    def _long(self, tf: int) -> dict:
        w = tf // 60
        i = int(-self.ht[0] // 3600 % w)                      # hours before the first whole bar
        n = (len(self.ht) - i) // w
        o, h, l, c, v = (x[i:i + n * w].reshape(n, w) for x in self.h)
        return {"t": self.ht[i:i + n * w:w] + tf * 60, "o": o[:, 0].copy(), "h": h.max(1), "l": l.min(1), "c": c[:, -1].copy(), "v": v.sum(1)}

    def ma(self, tf: int, kind: str, n: int) -> np.ndarray:
        return self._once((tf, kind, n), lambda: (B._ema if kind == "ema" else B._sma)(self.get(tf)["c"], n))

    def atr(self, tf: int, n: int) -> np.ndarray:
        return self._once((tf, "atr", n), lambda: B._atr(self.get(tf), n))

    def adx(self, tf: int, n: int) -> np.ndarray:
        return self._once((tf, "adx", n), lambda: _adx(self.get(tf), self.atr(tf, n), n))


# ── signals ──────────────────────────────────────────────────────────────────────────

def _adx(b: dict, atr: np.ndarray, n: int) -> np.ndarray:
    up, dn = np.diff(b["h"], prepend=np.nan), -np.diff(b["l"], prepend=np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        plus = 100 * B._ewm(np.where((up > dn) & (up > 0), up, 0.0), 1.0 / n, n) / atr
        minus = 100 * B._ewm(np.where((dn > up) & (dn > 0), dn, 0.0), 1.0 / n, n) / atr
        dx = 100 * np.abs(plus - minus) / (plus + minus)
    out = np.full(len(dx), np.nan)
    out[n - 1:] = B._ewm(np.where(np.isfinite(dx), dx, 0.0)[n - 1:], 1.0 / n, n)
    return out


def _starts(x: np.ndarray) -> np.ndarray:
    """The first bar of every run of True."""
    return x & ~np.r_[False, x[:-1]]


def _opening_range(k: B.Candles, b: dict, start: int, minutes: int, valid: int) -> tuple:
    """The first close above and the first close below each day's range, within `valid` minutes of the range's end."""
    since = k.t - start * 60
    inside = since % 86400 < minutes * 60
    day = since[inside] // 86400
    at = np.flatnonzero(np.r_[True, np.diff(day) != 0])
    days, hi, lo = day[at], np.maximum.reduceat(k.h[inside], at), np.minimum.reduceat(k.l[inside], at)
    sid = (b["t"] - 1 - start * 60) // 86400                  # the day each bar belongs to
    j = np.clip(np.searchsorted(days, sid), 0, len(days) - 1)
    end = sid * 86400 + (start + minutes) * 60
    ok = (days[j] == sid) & (b["t"] > end) & (b["t"] <= end + valid * 60)
    return B._first_of_day(ok & (b["c"] > hi[j]), sid), B._first_of_day(ok & (b["c"] < lo[j]), sid)


def raw_signals(r: Rule, x: Bars) -> tuple:
    """(bar closes, up, down) before the filters."""
    b, p, tf = x.get(r.tf), r.p, r.tf
    c, n = b["c"], len(b["c"])
    with np.errstate(invalid="ignore", divide="ignore"):
        if r.kind == "bollinger":                             # length, widths
            mid, w = B._sma(c, p[0]), p[1] * B._std(c, p[0])
            up, dn = B._crossed(c, mid + w, True), B._crossed(c, mid - w, False)
        elif r.kind == "keltner":                             # EMA, ATR, widths
            mid, w = x.ma(tf, "ema", p[0]), p[2] * x.atr(tf, p[1])
            up, dn = B._crossed(c, mid + w, True), B._crossed(c, mid - w, False)
        elif r.kind == "donchian":                            # bars before this one
            hi, lo = np.full(n, np.nan), np.full(n, np.nan)
            if n > p[0]:
                hi[p[0]:], lo[p[0]:] = B._win(b["h"], p[0]).max(1)[:-1], B._win(b["l"], p[0]).min(1)[:-1]
            up, dn = _starts(c > hi), _starts(c < lo)
        elif r.kind == "range":                               # ATR of the bars before this one, times
            big = b["h"] - b["l"] > p[1] * np.r_[np.nan, x.atr(tf, p[0])[:-1]]
            up, dn = big & (c > b["o"]), big & (c < b["o"])
        elif r.kind == "in_line":                             # three averages
            f, m, s = (x.ma(tf, "sma", q) for q in p)
            up, dn = _starts((f > m) & (m > s)), _starts((f < m) & (m < s))
        elif r.kind == "williams":                            # length, low and high level
            hi, lo = np.full(n, np.nan), np.full(n, np.nan)
            hi[p[0] - 1:], lo[p[0] - 1:] = B._win(b["h"], p[0]).max(1), B._win(b["l"], p[0]).min(1)
            wr = -100 * (hi - c) / (hi - lo)
            wr = np.where(np.isnan(hi) | np.isfinite(wr), wr, -50.0)
            up, dn = B._crossed(wr, np.full(n, p[1]), True), B._crossed(wr, np.full(n, p[2]), False)
        elif r.kind == "ema_cross":
            f, s = x.ma(tf, "ema", p[0]), x.ma(tf, "ema", p[1])
            up, dn = B._crossed(f, s, True), B._crossed(f, s, False)
        elif r.kind == "macd":                                # fast, slow, signal
            line, sig = x.ma(tf, "ema", p[0]) - x.ma(tf, "ema", p[1]), np.full(n, np.nan)
            sig[p[1] - 1:] = B._ema(line[p[1] - 1:], p[2])
            up, dn = B._crossed(line, sig, True), B._crossed(line, sig, False)
        else:                                                 # opening_range: start (minutes after 00:00 UTC), length, valid for
            up, dn = _opening_range(x.k, b, *p)
    return b["t"], up, dn


def signals(r: Rule, x: Bars) -> dict:
    """T: signal bar closes after the filters, d: +1 call / -1 put, the bar's atr, lo and hi; up / down: every raw signal's time."""
    t, up, dn = raw_signals(r, x)
    b = x.get(r.tf)
    i = np.flatnonzero(up ^ dn)
    T, d = t[i], np.where(up[i], 1, -1)
    ok = np.ones(len(T), bool)
    for what, tf, *q in r.filters:
        f = x.get(tf)
        j = np.searchsorted(f["t"], T, side="right") - 1      # the last bar closed by then (the signal bar itself on its own size)
        jj = np.maximum(j, 0)
        with np.errstate(invalid="ignore"):
            if what == "trend":
                diff = (f["c"] - x.ma(tf, *q))[jj]
                good = np.where(d > 0, diff > 0, diff < 0)
            elif what == "adx":
                good = x.adx(tf, q[0])[jj] >= q[1]
            else:
                good = f["v"][jj] >= q[1] * B._sma(f["v"], q[0])[jj]
        ok &= (j >= 0) & good
    i = i[ok]
    return {"T": T[ok].astype(np.int64), "d": d[ok], "atr": x.atr(r.tf, 14)[i], "lo": b["l"][i], "hi": b["h"][i],
            "up": t[up].astype(np.int64), "down": t[dn].astype(np.int64)}


# ── one strategy on the option engine ────────────────────────────────────────────────

ATM = types.SimpleNamespace(min_hours=0, steps=0)


def in_reach(r: Rule, exp: int, t: int) -> bool:
    """Whether a signal of time t may buy this expiry; of those in reach the first is bought."""
    if r.expiry == "daily":
        return exp - t >= 6 * 3600
    day = datetime.fromtimestamp(exp, timezone.utc)
    if day.weekday() != 4:
        return False
    if r.expiry == "weekly":
        return exp - t >= 2 * 86400
    return exp - t >= 20 * 86400 and (day + timedelta(days=7)).month != day.month


def _span(minutes: int) -> str:
    return f"{minutes // 1440} days" if minutes > 1440 else f"{minutes // 60} hours"


class Strategy(E.Strategy):
    """One of the twelve. Its memory (ctx.s): `seen`, the last snapshot it has looked at, and `day`, the UTC day of its last trade."""

    def __init__(self, r: Rule, x: Bars, start_t: int, root: Path | None = None):
        self.r, self.k, self.start_t, self.root = r, x.k, start_t, root
        self.sig = signals(r, x)

    def on_snap(self, ctx: E.Ctx) -> None:
        t, s, r = ctx.t, ctx.s, self.r
        seen = s.get("seen", self.start_t - 1)
        s["seen"] = t
        if ctx.pos is not None:
            s["day"] = ctx.pos.info["T"] // 86400
            if not ctx.busy and t > ctx.pos.opened_t:
                why = self.exit_reason(ctx)
                if why:
                    ctx.close(why)
            return
        if ctx.busy:
            return
        i = int(np.searchsorted(self.sig["T"], t, side="right")) - 1
        T = int(self.sig["T"][i]) if i >= 0 else -1
        if T <= seen or T < self.start_t or (r.one_a_day and s.get("day") == T // 86400):
            return
        if t - T > B.SIGNAL_WAIT_S:
            ctx.eng.note("signal dropped: no quotes within 3 minutes of it")
            return
        d, old = int(self.sig["d"][i]), B.quoted_before(T, self.root)
        may = frozenset(q for q in ctx.ch.rows if (old is None or q in old) and in_reach(r, E.parse(q)[3], T))
        sym = B.pick(ctx.ch, T, d, ATM, self.k.close_at(T - 60), may)
        if sym is None:
            ctx.eng.note("signal dropped: no contract with enough time left")
            return
        ctx.open([(sym, 1, 1)], r.what[0 if d > 0 else 1], {"T": T, "d": d, **{q: float(self.sig[q][i]) for q in ("atr", "lo", "hi")}})

    def on_open(self, p: E.Position, ch: E.Chain) -> None:
        r, q, paid = self.r, p.info, p.legs[0].entry_px
        btc, d = self.k.close_at(ch.t - 60), q["d"]                      # the index at the fill: the bitcoin levels' start
        q["btc"] = btc
        away = None
        if r.atr_stop:
            away = r.atr_stop * q["atr"]
        elif r.bar_stop:
            away = max(btc - q["lo"] if d > 0 else q["hi"] - btc, btc * 0.0005)
        text = p.setup
        if away is not None:
            q["btc_stop"] = btc - d * away
            text += f" · bitcoin stop {q['btc_stop']:,.0f}"
            if r.rr:
                q["btc_target"] = btc + d * r.rr * away
                text += f", target {q['btc_target']:,.0f}"
        p.setup = f"{text} · BTC {btc:,.0f}"                             # last: the page's Rs 50,000 column reads it from the end
        p.stop = round(paid * (1 - r.stop / 100), 4) if r.stop else None
        p.target = round(paid * (1 + r.target / 100), 4) if r.target else None

    def exit_reason(self, ctx: E.Ctx) -> str | None:
        r, p, t = self.r, ctx.pos, ctx.t
        leg, q = p.legs[0], p.info
        T, d, btc = q["T"], q["d"], self.k.close_at(t - 60)
        if "btc_stop" in q and d * (btc - q["btc_stop"]) <= 0:
            return "bitcoin stop"
        if "btc_target" in q and d * (btc - q["btc_target"]) >= 0:
            return "bitcoin target"
        mark = ctx.ch.mark(leg.sym)
        if mark is not None and r.stop and mark <= leg.entry_px * (1 - r.stop / 100):
            return "stop"
        if mark is not None and r.target and mark >= leg.entry_px * (1 + r.target / 100):
            return "target"
        if r.opposite:
            raw = self.sig["down" if d > 0 else "up"]
            j = int(np.searchsorted(raw, T, side="right"))
            if j < len(raw) and raw[j] <= t:
                return "opposite signal"
        if t >= T + r.hold * 60:
            return f"held {_span(r.hold)}"
        if t >= E.parse(leg.sym)[3] - r.before * 60:
            return f"{r.before} minutes before expiry"
        return None


# ── the desk's cycle ─────────────────────────────────────────────────────────────────

def run(db, now: float | None = None, fetch=B._fetch, fetch_hours=_fetch_hours) -> dict:
    """One cycle of the twelve books over the snapshots recorded since their last one."""
    books = [a.id for a in C.ACCOUNTS if a.source == C.BOW]
    info: dict = {"books": len(books), "trades": 0, "errors": {}}
    now, start = time.time() if now is None else now, S.BOW_START_T
    try:
        k = B.candles(now, fetch=fetch)
        x = Bars(k, hours(k, fetch_hours))
    except Exception as exc:  # noqa: BLE001 - said on every book's row; tried again next cycle
        log.exception("index candles")
        info["errors"] = {f"{b}|{MKT}": f"no BTC index candles from Delta: {str(exc)[:150]}" for b in books}
        return info
    info["index_to"] = k.upto
    if now - k.upto > B.STALE_S:
        info["errors"] = {f"{b}|{MKT}": f"Delta's BTC index candles stop {int(now - k.upto) // 60} minutes ago" for b in books}
    if now < start:                                                       # flat until then; the accounts already show
        L.update_accounts(db, books)
        info["waiting"] = len(books)
        return info
    engs: dict = {}
    for acct in books:
        try:
            e = B.BookEngine(Strategy(RULES[acct], x, start), "BTC", start)
            st = D._load(acct, MKT)
            if st:
                e.load(st)
            e.upto, e.live_cut = k.upto, int(now - D.LATE_S)
            engs[acct] = e
        except Exception as exc:  # noqa: BLE001 - one broken book must not stop the others
            log.exception(acct)
            info["errors"][f"{acct}|{MKT}"] = str(exc)[:200]
    if not engs:
        return info
    from_t = min((e.last_t + 1) if e.last_t is not None else start - 120 for e in engs.values())
    broken: set = set()
    last = mark_ch = None
    for snap in X.read_snaps("BTC", from_t, k.upto):
        ch = E.Chain(snap)
        last = ch.t
        if ch.spot is not None and ch.rows:
            mark_ch = ch                                                  # open trades are marked at the last quotes
        for acct, e in engs.items():
            if acct in broken:
                continue
            try:
                e.step(snap, ch)
            except Exception as exc:  # noqa: BLE001 - the book stops here; its state is not saved
                log.exception(acct)
                info["errors"][f"{acct}|{MKT}"] = str(exc)[:200]
                broken.add(acct)
    if last is None:
        return info
    info["last_t"] = last
    day0 = datetime.fromtimestamp(start, timezone.utc).date().isoformat()
    for acct, e in engs.items():
        if acct in broken:
            continue
        try:
            docs = [B.to_doc(acct, tr, last) for tr in e.trades]
            op = e.open_trade(mark_ch or E.Chain({"t": last, "s": None, "q": []}))
            if op is not None:
                docs.append(B.to_doc(acct, op, last))
            info["trades"] += L.persist(db, acct, MKT, docs, day0, D.SEALED_ALL, True)
            e.trades = []
            D._save(acct, MKT, None, e.dump())
            D._signal(db, acct, MKT, [e], last)
        except Exception as exc:  # noqa: BLE001
            log.exception(acct)
            info["errors"][f"{acct}|{MKT}"] = str(exc)[:200]
    L.update_accounts(db, books)
    return info
