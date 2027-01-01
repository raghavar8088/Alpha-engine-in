"""Six Bitcoin option-buying versions (catalog.BOV, source btc_option_versions) on Delta Exchange India's real option quotes.

The owner's ask of 24 Dec 2026, on the backtest table of these versions: "add these strategies to the paper trading in the
Premium Strategies module". They come from a study of 451 option-buying strategies found on the web, each with 500 versions
of its rules, on Delta's 1-minute BTC option prices of 19 Dec 2024 - 21 Dec 2026. These are the six of its eight steadiest
versions that also made money in the last six months of it. None passed a luck test, so only their trades from
settings.BOV_START_T on are a real test. Never re-tune them.

Every one buys a single option, a call on an up signal and a put on a down signal, one trade at a time:

- the signal is read on a bar of Delta's BTC index (.DEXBTUSD, what the options settle on) at its close, T. The index's
  1-minute candles come from Delta's public API and are kept in DATA/btc_index_1m, one file a UTC day, with the BTCUSD
  perpetual's volume (the index has none). A finished minute is stored once and never changed, so no later pass can move a
  signal that was already read;
- the option: the first expiry with at least `min_hours` left at T; the strike nearest the index at T, or `steps` strikes
  out of the money from it. A strike listed for less than half an hour is not bought (LISTED_S), as in the backtest;
- fills are dx_engine's: the order placed on the snapshot of T is bought at the next minute's best ask, a sale is made at
  the best bid of the minute after its trigger. Delta's fees;
- stop and target are judged each minute on the option's mark price against the price paid, the bitcoin stop on the index;
  a trade also ends after its longest hold and half an hour before its expiry;
- size: the desk's rule, 1% of the account's equity in premium a trade (the backtest's own: $100 on $10,000), and never more
  contracts than Delta's order book usually shows (vol_cap: 2,000 when the option costs under $10, else 7,500).

Since 25 Dec 2026 each rule has a second account (<id>-10X, the owner's table of these six at Rs 50,000 and 10x): Rs 50,000, every trade
controls Rs 5,00,000 of bitcoin, nothing reinvested (catalog.Money.controls_inr, sized in the ledger). It runs the rule by itself, flat at
settings.BOV10_START_T, so it is a fresh account and not a copy of the other one's trades.

`run` is called by dx_cycle.py after the YouTube option books (dx_desk.run), every two minutes, as its own step: a fault here
cannot reach them. Each book's engine state is kept beside theirs (DATA/dxo_state), so the recorder keeps the quotes of
every contract these books hold. Paper only: nothing here can reach a broker.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import catalog as C
import dx_chain as X
import dx_desk as D          # its state files, ledger documents and status notes (and the engine's folder on sys.path)
import ledger as L
import settings as S
import dx_engine as E        # noqa: E402  (found through dx_desk)

log = logging.getLogger("premium.bov")
MKT = "BTC_OPT"
INDEX, PERP = ".DEXBTUSD", "BTCUSD"
STORE = S.DATA / "btc_index_1m"
KEEP_DAYS = 26               # finished UTC days kept: the 20-day average of daily closes needs 20 of them
FINAL_S = 10                 # a minute is read once it has been over for this long (24 Dec 2026: 1 finished candle in 18 still
                             # changed a few seconds after its close)
STALE_S = 900                # an index older than this is reported on the books' rows
PERP_WAIT_S = 180            # the perpetual's candle may lag the index's by this much; after that its volume counts as 0
LISTED_S = 1800              # a strike must have been quoted this long before it may be bought
SIGNAL_WAIT_S = 180          # a signal with no quotes on its own minute is used on the next snapshot within this time
CHEAP, CAP_CHEAP, CAP = 10.0, 2000, 7500
TEN = "-10X"                 # the end of a 10x account's id


# ── the rules ────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Rule:
    tf: int                          # signal bars, minutes
    kind: str                        # keltner | bollinger | pivot | cpr | dual_thrust
    p: tuple                         # its settings, see raw_signals
    what: tuple                      # (up, down) in words, for the trade list
    hours: tuple | None = None       # signals only from / before these UTC hours
    trend20d: bool = False           # only with the side of the 20-day average of daily closes
    volume: bool = False             # only when the last 15 minutes' volume is at least its 20-bar average
    steps: int = 0                   # strikes out of the money
    min_hours: int = 6               # least time left to expiry at the signal
    stop: float | None = None        # % of the price paid
    target: float | None = None
    btc_stop: float | None = None    # % of bitcoin's price against the trade
    btc_target: float | None = None
    hold: int = 480                  # longest hold, minutes
    opposite: bool = False           # out on the next opposite signal
    before: int = 30                 # out this many minutes before expiry


RULES = {
    # Dual Thrust: the day (from 21:00 UTC) opens at O; the trigger is 0.25 x the range of the last four days from it
    "S306-V058": Rule(15, "dual_thrust", (21 * 60, 0.25, 4), ("Dual Thrust: 15m close above the upper trigger", "Dual Thrust: 15m close below the lower trigger"),
                      steps=0, min_hours=12, hold=1440, opposite=True),
    "S029-V185": Rule(15, "keltner", (9, 19, 1.0), ("Keltner: 15m close above the upper band", "Keltner: 15m close below the lower band"),
                      hours=(7, 16), steps=1, btc_stop=20.0, btc_target=20.0),
    "S303-V493": Rule(30, "cpr", (0,), ("CPR: 30m close above yesterday's central pivot range", "CPR: 30m close below yesterday's central pivot range"),
                      volume=True, stop=50.0),
    "S288-V478": Rule(15, "bollinger", (20, 2.0), ("Bollinger: 15m close above the upper band", "Bollinger: 15m close below the lower band"),
                      hours=(2, 10), trend20d=True, stop=50.0, target=100.0),
    "S189-V285": Rule(5, "keltner", (11, 11, 3.2), ("Keltner: 5m close above the upper band", "Keltner: 5m close below the lower band"),
                      steps=5, target=100.0, btc_stop=0.8, hold=45),
    "S376-V448": Rule(30, "pivot", (0,), ("Pivot: 30m close above yesterday's pivot point", "Pivot: 30m close below yesterday's pivot point"),
                      steps=2, stop=50.0),
}


# ── the index's minutes ──────────────────────────────────────────────────────────────

class Candles:
    """Consecutive index minutes from t0: open, high, low, close, and the perpetual's volume. A minute the index did not
    print is flat at the last close (volume 0), as in the backtest. `upto`: the close of the last finished minute."""

    def __init__(self, t0: int, o, h, l, c, v):
        self.t0, self.n = int(t0), len(c)
        self.o, self.h, self.l, self.c = (np.asarray(x, np.float32).astype(np.float64) for x in (o, h, l, c))   # the study's precision
        self.v = np.asarray(v, np.float32).astype(np.float64)
        self.t = self.t0 + 60 * np.arange(self.n, dtype=np.int64)
        self.upto = self.t0 + 60 * self.n
        self._bars: dict = {}

    def close_at(self, t: int) -> float:
        """Close of the minute that starts at t."""
        return float(self.c[(int(t) - self.t0) // 60])

    def bars(self, tf: int) -> dict:
        """Bars of tf minutes on the UTC clock; t = their closes. Only finished ones."""
        if tf not in self._bars:
            step = tf * 60
            first = -(-self.t0 // step) * step
            i0 = (first - self.t0) // 60
            m = max((self.n - i0) // tf, 0)

            def rs(a):
                return a[i0:i0 + m * tf].reshape(m, tf)
            self._bars[tf] = {"t": first + (np.arange(m, dtype=np.int64) + 1) * step, "h": rs(self.h).max(1), "l": rs(self.l).min(1),
                              "c": rs(self.c)[:, -1].copy(), "v": rs(self.v).sum(1)}
        return self._bars[tf]

    def sessions(self, start_min: int) -> tuple:
        """Days that begin start_min minutes after 00:00 UTC: (day of each minute, first day), open, high, low, close."""
        sid = (self.t - start_min * 60) // 86400
        chg = np.r_[True, np.diff(sid) != 0]
        a = np.where(chg)[0]
        z = np.r_[a[1:], self.n] - 1
        return sid[a], self.o[a], np.maximum.reduceat(self.h, a), np.minimum.reduceat(self.l, a), self.c[z]


def _fetch(symbol: str, a: int, b: int) -> dict:
    """{minute: (open, high, low, close, volume)} of Delta's finished 1-minute candles from a to b (both starts)."""
    out: dict = {}
    while a <= b:
        z = min(a + 1900 * 60, b)
        q = urllib.parse.urlencode({"resolution": "1m", "symbol": symbol, "start": a, "end": z})
        for k in range(2):                         # short: the desk's other groups wait for this cycle to end
            asked = time.time()
            try:
                req = urllib.request.Request(f"{X.API}/v2/history/candles?{q}", headers={"User-Agent": "premium-paper-desk"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    rows = json.load(r).get("result") or []
                break
            except Exception:  # noqa: BLE001 - tried once more, then this cycle does without
                if k:
                    raise
                time.sleep(1.0)
        for x in rows:
            t = int(x["time"])
            if x.get("close") is not None and a <= t <= z and t + 60 + FINAL_S <= asked:
                out[t] = (float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]), float(x.get("volume") or 0.0))
        a = z + 60
    return out


def _day_path(root: Path, day: int) -> Path:
    return root / (datetime.fromtimestamp(day * 86400, timezone.utc).strftime("%Y-%m-%d") + ".npz")


def _read_day(root: Path, day: int):
    """One stored UTC day as rows (t, o, h, l, c, v), or None."""
    try:
        with np.load(_day_path(root, day)) as z:
            return z["m"]
    except FileNotFoundError:
        return None


def _write_day(root: Path, day: int, m: np.ndarray) -> None:
    f = _day_path(root, day)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.stem + ".tmp.npz")
    np.savez_compressed(tmp, m=m)
    os.replace(tmp, f)


def candles(now: float, root: Path | None = None, fetch=_fetch) -> Candles:
    """The stored minutes, brought up to now. Only minutes after the last stored one are asked for; what is stored stays."""
    root = root or STORE
    today = int(now) // 86400
    first = today - KEEP_DAYS
    have = [m for m in (_read_day(root, d) for d in range(first, today + 1)) if m is not None and len(m)]
    m = np.concatenate(have) if have else np.zeros((0, 6))
    if len(m) and (m[0, 0] != first * 86400 or np.any(np.diff(m[:, 0]) != 60)):
        m = np.zeros((0, 6))                       # a hole in the store (days without the desk): read it all again
    a = int(m[-1, 0]) + 60 if len(m) else first * 86400
    b = int(now) // 60 * 60 - 60
    if a <= b:
        try:
            idx, prp = fetch(INDEX, a, b), fetch(PERP, a, b)
        except Exception as exc:  # noqa: BLE001 - the books then wait at the last stored minute
            if not len(m):
                raise
            log.warning("index candles: %s", exc)
            idx, prp = {}, {}
        if idx:
            end = max(idx)
            lag = end - max(prp, default=a - 60)
            if 0 < lag <= PERP_WAIT_S:             # the volume of the last minutes is still to come
                end -= lag
            rows, last = [], (m[-1, 4] if len(m) else idx[min(idx)][0])
            for t in range(a, end + 60, 60):
                o, h, l, c = idx[t][:4] if t in idx else (last, last, last, last)
                last = c
                rows.append((t, o, h, l, c, prp[t][4] if t in prp else 0.0))
            if rows:
                new = np.array(rows, dtype=np.float64)
                m = np.concatenate([m, new])
                for d in range(int(new[0, 0]) // 86400, int(new[-1, 0]) // 86400 + 1):
                    _write_day(root, d, m[(m[:, 0] // 86400) == d])
                for f in root.glob("*.npz"):
                    if f.name[:10] < _day_path(root, first - 2).name[:10]:
                        f.unlink(missing_ok=True)
    if not len(m):
        raise RuntimeError("no index candles")
    return Candles(int(m[0, 0]), m[:, 1], m[:, 2], m[:, 3], m[:, 4], m[:, 5])


# ── signals ──────────────────────────────────────────────────────────────────────────

def _ewm(x: np.ndarray, alpha: float, least: int) -> np.ndarray:
    """Exponential average from the first value on; NaN until `least` values."""
    out = np.empty(len(x))
    y = None
    for i, v in enumerate(x.tolist()):
        y = v if y is None else (1.0 - alpha) * y + alpha * v
        out[i] = y
    out[:least - 1] = np.nan
    return out


def _ema(x, n):
    return _ewm(x, 2.0 / (n + 1.0), n)


def _atr(b, n):
    pc = np.r_[np.nan, b["c"][:-1]]
    tr = np.fmax(b["h"] - b["l"], np.fmax(np.abs(b["h"] - pc), np.abs(b["l"] - pc)))
    return _ewm(tr, 1.0 / n, n)


def _win(x, n):
    return np.lib.stride_tricks.sliding_window_view(x, n)


def _sma(x, n):
    return np.r_[np.full(n - 1, np.nan), _win(x, n).mean(1)] if len(x) >= n else np.full(len(x), np.nan)


def _std(x, n):
    return np.r_[np.full(n - 1, np.nan), _win(x, n).std(1)] if len(x) >= n else np.full(len(x), np.nan)


def _crossed(x, level, up: bool) -> np.ndarray:
    """x closes beyond `level` after a bar that did not."""
    px, pl = np.r_[np.nan, x[:-1]], np.r_[np.nan, level[:-1]]
    with np.errstate(invalid="ignore"):
        return (x > level) & (px <= pl) if up else (x < level) & (px >= pl)


def _first_of_day(hit, sid) -> np.ndarray:
    out = np.zeros(len(hit), bool)
    i = np.where(hit)[0]
    if len(i):
        out[i[np.r_[True, sid[i][1:] != sid[i][:-1]]]] = True
    return out


def raw_signals(r: Rule, k: Candles) -> tuple:
    """(bar closes, up, down) before the hours, trend and volume filters."""
    b = k.bars(r.tf)
    c, t = b["c"], b["t"]
    if r.kind in ("keltner", "bollinger"):
        if r.kind == "keltner":
            mid, w = _ema(c, r.p[0]), r.p[2] * _atr(b, r.p[1])
        else:
            mid, w = _sma(c, r.p[0]), r.p[1] * _std(c, r.p[0])
        return t, _crossed(c, mid + w, True), _crossed(c, mid - w, False)
    start = r.p[0]
    day, o, h, l, cl = k.sessions(start)
    sid = (t - 1 - start * 60) // 86400                       # the day each bar belongs to (by its last second)
    at = np.clip(np.searchsorted(day, (t - 60 - start * 60) // 86400), 0, len(day) - 1)      # the day of its last minute
    prev = at - 1
    ok = prev >= 0
    H, Lo, Cl = (np.where(ok, x[np.maximum(prev, 0)], np.nan) for x in (h, l, cl))
    if r.kind == "dual_thrust":
        n = r.p[2]
        rg = np.full(len(day), np.nan)                        # the range known at the start of each day
        for i in range(n, len(day)):
            a, z = i - n, i
            rg[i] = max(h[a:z].max() - cl[a:z].min(), cl[a:z].max() - l[a:z].min())
        up, dn = o[at] + r.p[1] * rg[at], o[at] - r.p[1] * rg[at]
        with np.errstate(invalid="ignore"):
            return t, _first_of_day(c > up, sid), _first_of_day(c < dn, sid)
    piv = (H + Lo + Cl) / 3
    if r.kind == "cpr":
        bc = (H + Lo) / 2
        tc = 2 * piv - bc
        hi, lo = np.fmax(tc, bc), np.fmin(tc, bc)
    else:
        hi = lo = piv
    return t, _first_of_day(_crossed(c, hi, True), sid), _first_of_day(_crossed(c, lo, False), sid)


def signals(r: Rule, k: Candles) -> dict:
    """T: signal bar closes after the filters, d: +1 call / -1 put; up / down: every raw signal's time."""
    t, up, dn = raw_signals(r, k)
    i = np.where(up ^ dn)[0]
    T, d = t[i], np.where(up[i], 1, -1)
    ok = np.ones(len(T), bool)
    if r.hours:
        tod = T % 86400
        ok &= (tod >= r.hours[0] * 3600) & (tod < r.hours[1] * 3600)
    if r.trend20d:
        b = k.bars(1440)
        avg = _sma(b["c"], 20)
        j = np.searchsorted(b["t"], T, side="right") - 1
        jj = np.maximum(j, 0)
        with np.errstate(invalid="ignore"):
            ok &= (j >= 0) & np.where(d > 0, b["c"][jj] > avg[jj], b["c"][jj] < avg[jj])
    if r.volume:
        b = k.bars(15)
        avg = _sma(b["v"], 20)
        j = np.searchsorted(b["t"], T, side="right") - 1
        jj = np.maximum(j, 0)
        with np.errstate(invalid="ignore"):
            ok &= (j >= 0) & (b["v"][jj] >= avg[jj])
    return {"T": T[ok].astype(np.int64), "d": d[ok], "up": t[up].astype(np.int64), "down": t[dn].astype(np.int64)}


# ── one version on the option engine ─────────────────────────────────────────────────

def quoted_before(t: int, root: Path | None = None) -> frozenset | None:
    """The contracts quoted LISTED_S before t (the last snapshot recorded by then, within ten minutes), or None."""
    last = None
    for snap in X.read_snaps("BTC", t - LISTED_S - 600, t - LISTED_S, root):
        if snap.get("q"):
            last = snap
    return frozenset(q[0] for q in last["q"]) if last else None


def pick(ch: E.Chain, t: int, d: int, r: Rule, spot: float, old: frozenset | None) -> str | None:
    """The contract a signal of bar close t buys."""
    side: dict = {}
    for sym in ch.rows:
        typ, _, strike, exp = E.parse(sym)
        if exp >= t + r.min_hours * 3600 and (old is None or sym in old):
            side.setdefault(exp, {}).setdefault(typ, []).append((strike, sym))
    if not side:
        return None
    ks = sorted(side[min(side)].get("C" if d > 0 else "P") or [])
    if not ks:
        return None
    i = min(range(len(ks)), key=lambda j: (abs(ks[j][0] - spot), j))
    return ks[min(max(i + (r.steps if d > 0 else -r.steps), 0), len(ks) - 1)][1]


class Version(E.Strategy):
    """One version. Its memory (ctx.s): `seen`, the last snapshot it has looked at."""

    def __init__(self, r: Rule, k: Candles, start_t: int, root: Path | None = None):
        self.r, self.k, self.start_t, self.root = r, k, start_t, root
        self.sig = signals(r, k)

    def on_snap(self, ctx: E.Ctx) -> None:
        t, s = ctx.t, ctx.s
        seen = s.get("seen", self.start_t - 1)
        s["seen"] = t
        if ctx.pos is not None:
            if not ctx.busy and t > ctx.pos.opened_t:
                why = self.exit_reason(ctx)
                if why:
                    ctx.close(why)
            return
        if ctx.busy:
            return
        T = self.sig["T"]
        i = int(np.searchsorted(T, t, side="right")) - 1
        if i < 0 or T[i] <= seen or T[i] < self.start_t:
            return
        if t - T[i] > SIGNAL_WAIT_S:
            ctx.eng.note("signal dropped: no quotes within 3 minutes of it")
            return
        T, d = int(T[i]), int(self.sig["d"][i])
        sym = pick(ctx.ch, T, d, self.r, self.k.close_at(T - 60), quoted_before(T, self.root))
        if sym is None:
            ctx.eng.note("signal dropped: no contract with enough time left")
            return
        ctx.open([(sym, 1, 1)], self.r.what[0 if d > 0 else 1], {"T": T, "d": d})

    def on_open(self, p: E.Position, ch: E.Chain) -> None:
        paid = p.legs[0].entry_px
        p.info["btc"] = self.k.close_at(ch.t - 60)                       # the index at the fill: the bitcoin stop's start
        p.setup = f"{p.setup} · BTC {p.info['btc']:,.0f}"
        p.stop = round(paid * (1 - self.r.stop / 100), 4) if self.r.stop else None
        p.target = round(paid * (1 + self.r.target / 100), 4) if self.r.target else None

    def exit_reason(self, ctx: E.Ctx) -> str | None:
        r, p, t = self.r, ctx.pos, ctx.t
        leg, T, d = p.legs[0], p.info["T"], p.info["d"]
        btc, b0 = self.k.close_at(t - 60), p.info["btc"]
        if r.btc_stop and d * (btc - b0) <= -b0 * r.btc_stop / 100:
            return "bitcoin moved against it"
        if r.btc_target and d * (btc - b0) >= b0 * r.btc_target / 100:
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
            return f"held {r.hold} minutes" if r.hold < 120 else f"held {r.hold // 60} hours"
        if t >= E.parse(leg.sym)[3] - r.before * 60:
            return f"{r.before} minutes before expiry"
        return None


class BookEngine(E.Engine):
    """dx_engine's engine that stops at the last finished index minute: a snapshot the candles have not reached yet is left
    for the next cycle, so a signal is never read from an unfinished bar."""
    upto = 0

    def step(self, snap: dict, ch: E.Chain | None = None) -> None:
        if int(snap["t"]) <= self.upto:
            super().step(snap, ch)


def to_doc(acct: str, tr: dict, last_t: int) -> dict:
    doc = D.to_doc(acct, MKT, tr, last_t)
    doc["vol_cap"] = CAP_CHEAP if doc["entry"] < CHEAP else CAP          # contracts Delta's book usually shows
    if acct.endswith(TEN):                                               # what the ledger sizes a 10x account's trade by, dollars a contract
        cv, btc = E.CV["BTC"], float(doc["info"]["btc"])
        doc["under_unit"] = round(btc * cv, 6)                           # the bitcoin it controls
        doc["pay_unit"] = round(doc["entry"] * cv + E.fee(doc["entry"], btc, cv), 6)     # the premium and its fee
    return doc


def rule_of(acct: str) -> Rule:
    return RULES[acct.removesuffix(TEN)]


def start_of(acct: str) -> int:
    return S.BOV10_START_T if acct.endswith(TEN) else S.BOV_START_T


# ── the desk's cycle ─────────────────────────────────────────────────────────────────

def run(db, now: float | None = None, fetch=_fetch) -> dict:
    """One cycle of the books (six rules, two accounts each) over the snapshots recorded since their last one."""
    books = [a.id for a in C.ACCOUNTS if a.source == C.BOV]
    info: dict = {"books": len(books), "trades": 0, "errors": {}}
    now = time.time() if now is None else now
    try:
        k = candles(now, fetch=fetch)
    except Exception as exc:  # noqa: BLE001 - said on every book's row; tried again next cycle
        log.exception("index candles")
        info["errors"] = {f"{b}|{MKT}": f"no BTC index candles from Delta: {str(exc)[:150]}" for b in books}
        return info
    info["index_to"] = k.upto
    if now - k.upto > STALE_S:
        info["errors"] = {f"{b}|{MKT}": f"Delta's BTC index candles stop {int(now - k.upto) // 60} minutes ago" for b in books}
    waiting = [b for b in books if now < start_of(b)]                     # flat until then; the accounts already show
    if waiting:
        L.update_accounts(db, waiting)
        info["waiting"] = len(waiting)
        books = [b for b in books if b not in waiting]
    engs: dict = {}
    for acct in books:
        try:
            start = start_of(acct)
            e = BookEngine(Version(rule_of(acct), k, start), "BTC", start)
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
    from_t = min((e.last_t + 1) if e.last_t is not None else start_of(b) - 120 for b, e in engs.items())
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
    for acct, e in engs.items():
        if acct in broken:
            continue
        try:
            docs = [to_doc(acct, tr, last) for tr in e.trades]
            op = e.open_trade(mark_ch or E.Chain({"t": last, "s": None, "q": []}))
            if op is not None:
                docs.append(to_doc(acct, op, last))
            day0 = datetime.fromtimestamp(start_of(acct), timezone.utc).date().isoformat()
            info["trades"] += L.persist(db, acct, MKT, docs, day0, D.SEALED_ALL, True)
            e.trades = []
            D._save(acct, MKT, None, e.dump())
            D._signal(db, acct, MKT, [e], last)
        except Exception as exc:  # noqa: BLE001
            log.exception(acct)
            info["errors"][f"{acct}|{MKT}"] = str(exc)[:200]
    L.update_accounts(db, books)
    return info
