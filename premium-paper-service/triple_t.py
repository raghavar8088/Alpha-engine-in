"""Five slow versions of the "Triple T" (trend, touch, turn) strategy on Delta's BTCUSD and ETHUSD perpetuals, once at the account's own size
and once at 10x: twenty accounts, paper traded forward (25 Dec 2026).

The owner's ask (25 Dec 2026), on a table of their backtest: "add for paper trading". The video (youtu.be/xyOQNX6oXt0, AbhishekXTrades)
scalps on 5 minutes and lost after charges; these are slower versions of its three steps, No. 4, 1, 10, 5 and 6 of the ten that the study
picked on June 2017 - June 2026 (backend/research/delta_bt/ttt_both.py). The five were chosen after their last six months (24 Jun - 24 Dec
2026), and without its best trade seven of those ten results turn negative: not proven, so only the trades from settings.TTT_START_T on test
them. At 10x every one of them lost almost everything between 2017 and June 2026. Never tune them.

The rules (the study's engine, ttt_engine.py, trade for trade):
  trend    the close is beyond the average of a higher chart and beyond the VWAP since the month (week) began, the fast EMA beyond that VWAP
  touch    a candle comes back to the fast EMA
  turn     within 12 candles a candle of the trend's colour closes beyond an opposite candle one or two before it
  not      after a candle of twice the usual size, when the close crossed the VWAP 3 times in 15 candles, or while the last 14 hours moved
           more than the 30-day median
  in       at the next minute's open, or (limit) at the candle's close within the next three candles
  stop     a tenth of the usual candle under the turn's low, or under the pullback's; at least `room` usual candles away
  out      a close beyond the higher average; after `hold` candles; at the entry once the trade was two stops ahead (`even`)

The money: Rs 10 lakh each, the whole account behind every trade (ten times it at 10x), results reinvested. Delta's fees with GST (0.05%, a
limit entry 0.02%), half the spread, the slippage of the desk's own real stops, and the funding Delta paid. At 10x the account is gone when
what is left of its margin falls to 0.5% of the position.

Nothing here can reach an exchange."""

from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

TAKER, MAKER = 0.0005 * 1.18, 0.0002 * 1.18
COINS = {"BTCUSD": (0.5, 0.00024), "ETHUSD": (0.05, 0.00031)}       # half the spread in dollars, a stop's slippage
SEED = Path(__file__).resolve().parent / "triple_t_seed.npz"        # both coins' hours, 1 May 2026 - 24 Dec 2026 00:00 UTC
LEV, MAINTENANCE = 10, 0.005
EIGHT = 480                                                         # minutes between Delta's funding exchanges (00, 08, 16 UTC)
FUND_RATE = 0.01                                                    # percent per 8 hours, where no rate is stored
WARM = 45 * 1440                                                    # the signals are followed from so many minutes before the start
NAN = math.nan


@dataclass(frozen=True)
class Rule:
    no: int                     # its place among the study's ten
    step: int                   # the chart, minutes
    high: int                   # the higher chart, minutes
    n: int                      # and its average
    fast: int
    vwap: str                   # M: since the month began, W: since Monday
    room: float
    even: bool
    hold: int                   # candles, 0 = no limit
    limit: bool
    pullback: bool              # the stop under the pullback's low; else under the turn's own when that candle is a full one
    weekends: bool
    sells: bool


RULES = {r.no: r for r in (
    Rule(4, 120, 1440, 20, 21, "M", 0, False, 24, False, True, True, False),
    Rule(1, 60, 240, 100, 9, "M", 0, True, 0, True, False, False, False),
    Rule(10, 120, 720, 20, 21, "M", 2, True, 0, True, True, True, False),
    Rule(5, 60, 240, 100, 21, "W", 4, True, 0, False, True, True, True),
    Rule(6, 60, 1440, 20, 21, "M", 0, False, 72, False, False, True, False),
)}


def rule_of(acct: str) -> tuple[Rule, str, int]:
    """(rule, coin, leverage) of an account: TTT-4-BTC, TTT-4-BTC-10X."""
    _, no, coin, *ten = acct.split("-")
    return RULES[int(no)], f"{coin}USD", LEV if ten else 1


# -- one coin's candles and lines ------------------------------------------------------------------------------------------------------

def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        k, e = 2.0 / (n + 1), float(sum(x[:n].tolist())) / n
        out[n - 1] = e
        for i, v in enumerate(x[n:].tolist(), n):
            e += k * (v - e)
            out[i] = e
    return out


class Coin:
    """Hours of the seed, then the desk's own minutes (t in minutes since 1970)."""

    def __init__(self, name: str, minutes: tuple, seed: dict, fund: tuple | None = None):
        self.name, (t, o, h, l, c, v) = name, minutes
        t = np.asarray(t, np.int64)
        old = np.asarray(seed["bt"], np.int64)
        keep = t // 60 * 60 > (old[-1] if len(old) else -1)          # an hour of the seed is never built again
        self.t, self.o, self.h, self.l, self.c = t[keep], *(np.asarray(x, float)[keep] for x in (o, h, l, c))
        first = np.flatnonzero(np.r_[True, self.t[1:] // 60 != self.t[:-1] // 60]) if len(self.t) else np.empty(0, np.int64)
        cut = lambda x, f: f.reduceat(x, first) if len(first) else np.empty(0)                             # noqa: E731
        self.hours = {"t": np.r_[old, self.t[first] // 60 * 60], "O": np.r_[seed["O"], self.o[first]], "H": np.r_[seed["H"], cut(self.h, np.maximum)],
                      "L": np.r_[seed["L"], cut(self.l, np.minimum)], "C": np.r_[seed["C"], self.c[np.r_[first[1:], len(self.t)] - 1] if len(first) else []],
                      "V": np.r_[seed["V"], cut(np.asarray(v, float)[keep], np.add)]}
        self.fund, self.memo = fund, {}

    def kept(self, key, make):
        if key not in self.memo:
            self.memo[key] = make()
        return self.memo[key]

    def bars(self, step: int) -> dict:
        def make():
            h = self.hours
            key = h["t"] // step
            a = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
            z = np.r_[a[1:], len(key)] - 1
            t = key[a] * step
            H, L = np.maximum.reduceat(h["H"], a), np.minimum.reduceat(h["L"], a)
            span = np.r_[0.0, np.cumsum(H - L)]
            usual = np.full(len(t), np.nan)                           # the mean height of the 20 candles before
            usual[20:] = (span[20:-1] - span[:-21]) / 20
            return {"t": t, "O": h["O"][a], "H": H, "L": L, "C": h["C"][z], "V": np.add.reduceat(h["V"], a), "A": usual,
                    "a": np.searchsorted(self.t, t), "b": np.searchsorted(self.t, t + step) - 1}                  # its first and last stored minute
        return self.kept(("bars", step), make)

    def fast(self, step: int, n: int) -> np.ndarray:
        return self.kept(("ema", step, n), lambda: ema(self.bars(step)["C"], n))

    def before(self, step: int, high: int, x: np.ndarray) -> np.ndarray:
        """For each candle x of the higher chart's last candle that was finished before the one it lies in."""
        t, ht = self.bars(step)["t"], self.bars(high)["t"]
        j = np.searchsorted(ht, t // high * high) - 1
        return np.where(j >= 0, x[np.maximum(j, 0)], np.nan)

    def trend(self, step: int, high: int, n: int) -> np.ndarray:
        return self.kept(("trend", step, high, n), lambda: self.before(step, high, self.fast(high, n)))

    def vwap(self, step: int, kind: str) -> np.ndarray:
        def make():
            b = self.bars(step)
            key = (b["t"] // 1440 + 3) // 7 if kind == "W" else b["t"].astype("datetime64[m]").astype("datetime64[M]").astype(np.int64)
            out, last, pv, vv = [], None, 0.0, 0.0
            for k, p, v in zip(key.tolist(), ((b["H"] + b["L"] + b["C"]) / 3.0).tolist(), b["V"].tolist()):
                if k != last:
                    last, pv, vv = k, 0.0, 0.0
                pv, vv = pv + p * v, vv + v
                out.append(pv / vv if vv > 0 else NAN)
            return np.array(out)
        return self.kept(("vwap", step, kind), make)

    def crossed(self, step: int, kind: str) -> np.ndarray:
        """How often the close crossed the VWAP between the last 15 candles."""
        def make():
            over = self.bars(step)["C"] > self.vwap(step, kind)
            x = np.r_[0, np.cumsum(over[1:] != over[:-1])]
            out = np.zeros(len(over), int)
            out[15:] = x[15:] - x[1:-14]
            return out
        return self.kept(("crossed", step, kind), make)

    def calm(self, step: int) -> np.ndarray:
        """The mean height of the last 14 hours against its median over 720 hours, known before the candle."""
        def make():
            h = self.bars(60)
            x = np.r_[0.0, np.cumsum((h["H"] - h["L"]) / h["C"])]
            m = np.full(len(h["t"]), np.nan)
            m[13:] = (x[14:] - x[:-14]) / 14
            usual = pd.Series(m).rolling(720, min_periods=361).median().to_numpy()
            return self.before(step, 60, m / usual)
        return self.kept(("calm", step), make)

    def funding(self, side: int, t_in: int, t_out: int) -> float:
        """The share of the entry price received (+) or paid (-) at the exchanges after minute t_in up to t_out."""
        got = 0.0
        for b in range(t_in // EIGHT + 1, t_out // EIGHT + 1):
            rate = FUND_RATE
            if self.fund is not None and len(self.fund[0]):
                j = int(np.searchsorted(self.fund[0], b * EIGHT * 60, side="right")) - 1
                if j >= 0 and b * EIGHT * 60 - int(self.fund[0][j]) < EIGHT * 60:
                    rate = float(self.fund[1][j])
            got -= side * rate / 100.0
        return got


# -- trend, touch, turn ----------------------------------------------------------------------------------------------------------------

def signals(k: Coin, r: Rule, since: int) -> list:
    """(candle, side, the turn's own low, the pullback's low), both lows mirrored for a sell; from the candles after minute `since` on."""
    b = k.bars(r.step)
    O, H, L, C = (b[x].tolist() for x in "OHLC")
    F, T, W = k.fast(r.step, r.fast).tolist(), k.trend(r.step, r.high, r.n).tolist(), k.vwap(r.step, r.vwap).tolist()
    out = []
    for x in (-1, 1):
        up, dn = (H, L) if x > 0 else (L, H)
        away, against, began, last, armed = 0, 0, -1, -1, False
        for i in range(max(300, int(np.searchsorted(b["t"], since))), len(C)):
            if T[i] != T[i] or W[i] != W[i]:
                continue
            c, f, w = x * C[i], x * F[i], x * W[i]
            trend = c > x * T[i] and c > w
            against = against + 1 if c < x * T[i] and c < f and c < w else 0
            if x * dn[i] <= f:                                        # the touch
                if not armed or away >= 1:
                    armed, began = True, i
                away = 0
            else:
                away += 1
            if armed and (i - began > 12 or against >= 3):
                armed = False
            if not (armed and trend and c > f > w and c > x * O[i]):
                continue
            for j in (i - 1, i - 2):                                  # the turn
                if j > last and x * C[j] < x * O[j] and c > x * up[j] and any(x * dn[q] <= x * F[q] for q in range(j, i + 1)):
                    a = max(began - 6, i - 24)
                    top = max(range(a, i + 1), key=lambda q: (x * up[q], -q))
                    out.append((i, x, x * dn[i], min(x * dn[q] for q in range(min(top, j), i + 1))))
                    last = i
                    break
    return sorted(out, key=lambda s: (s[0], s[1]))


def trades(k: Coin, r: Rule, start: int) -> list[dict]:
    """The rule's trades from minute `start` on, the last one perhaps still open. Prices in dollars, times in minutes."""
    b, half, slip = k.bars(r.step), *COINS[k.name]
    n, H, L, C, A, a, z = len(b["t"]), b["H"], b["L"], b["C"], b["A"], b["a"], b["b"]
    T, crossed, calm = k.trend(r.step, r.high, r.n), k.crossed(r.step, r.vwap), k.calm(r.step)
    out, free = [], 0
    for i, s, low, swing in signals(k, r, start - WARM):
        done = int(b["t"][i]) + r.step
        if done - 1 < start or done < free or (s < 0 and not r.sells) or (not r.weekends and ((done - 1) // 1440 + 3) % 7 >= 5):
            continue
        size = (H[i] - L[i]) / A[i]
        if size > 2.0 or crossed[i] >= 3 or not calm[i] < 1.0:
            continue
        m = int(z[i]) + 1                                             # the first minute after the candle
        if m >= len(k.t):
            break
        j, px, fee = i + 1, NAN, TAKER
        if r.limit:
            px, fee, stop_at = float(C[i]), MAKER, int(z[min(i + 3, n - 1)]) + 1
            hit = k.l[m:stop_at] <= px * (1 - 1e-5) if s > 0 else k.h[m:stop_at] >= px * (1 + 1e-5)
            if not hit.any():
                free = max(free, done + 3 * r.step)
                continue
            m += int(hit.argmax())
            j = int(np.searchsorted(b["t"], k.t[m], side="right")) - 1
        else:
            px = float(k.o[m]) + s * half
        stop = s * ((swing if r.pullback or size < 1.0 else low) - .10 * A[i])
        if s * (px - stop) < r.room * A[i]:
            stop = px - s * r.room * A[i]
        risk = s * (px - stop)
        if risk <= 0:
            continue
        x = {"i": m, "side": s, "in": px, "fee": fee, "stop": stop, "now": stop, "j": None, "out": None, "why": None}
        goal, back, reached, bar = px + s * 2.0 * risk, px + s * min(2 * TAKER * px, risk), None, m
        for q in range(j, n):
            if q > j and r.hold and q - i > r.hold:
                x.update(j=int(a[q]), out=float(k.o[a[q]]) - s * half, why="time")
                break
            if (L[q] <= x["now"] if s > 0 else H[q] >= x["now"]) or (r.even and reached is None and (H[q] >= goal if s > 0 else L[q] <= goal)):
                for y in range(bar, int(z[q]) + 1):
                    if reached is not None and y > reached and s * back > s * x["now"]:
                        x["now"] = back
                    if k.l[y] <= x["now"] if s > 0 else k.h[y] >= x["now"]:
                        at = min(float(k.o[y]), x["now"]) if s > 0 else max(float(k.o[y]), x["now"])
                        x.update(j=y, out=at - s * (half + at * slip), why="stop" if x["now"] == stop else "stop at the entry")
                        break
                    if r.limit and y == m:                            # bought inside this minute: only the stop counts in it
                        continue
                    if r.even and reached is None and (k.h[y] >= goal if s > 0 else k.l[y] <= goal):
                        reached = y
                if x["why"]:
                    break
                if reached is not None and s * back > s * x["now"]:
                    x["now"] = back
            if s * (C[q] - T[q]) < 0 and q + 1 < n:
                x.update(j=int(a[q + 1]), out=float(k.o[a[q + 1]]) - s * half, why="closed beyond the average")
                break
            bar = int(z[q]) + 1
        out.append(x)
        if not x["why"]:
            break
        free = int(k.t[x["j"]]) + (1 if x["why"].startswith("stop") else 0)
    return out


def priced(k: Coin, x: dict, lev: int) -> dict:
    """What the trade was worth, as a share of its entry price; at `lev` times the account it may have been liquidated on the way."""
    s, px, i, is_open = x["side"], x["in"], x["i"], x["why"] is None
    j = len(k.t) - 1 if is_open else x["j"]
    out, why = (float(k.c[-1]), "open") if is_open else (x["out"], x["why"])
    if lev > 1:
        worst = (k.l if s > 0 else k.h)[i:j + (1 if is_open else 0)]
        got = np.zeros(len(worst))
        for b in range(int(k.t[i]) // EIGHT + 1, int(k.t[j]) // EIGHT + 1):
            got[k.t[i:i + len(worst)] >= b * EIGHT] += k.funding(s, b * EIGHT - 1, b * EIGHT)
        gone = 1 + lev * (s * (worst - px) / px + got - x["fee"]) <= lev * MAINTENANCE * worst / px
        left = s * (out - px) / px - x["fee"] - TAKER * out / px + k.funding(s, int(k.t[i]), int(k.t[j]))
        if gone.any() or 1 + lev * left <= 0:
            q = int(gone.argmax()) if gone.any() else j - i
            at = px * (s + x["fee"] - (got[q] if q < len(got) else 0.0) - 1 / lev) / (s - MAINTENANCE)
            return {"t": int(k.t[i + q]), "out": at, "why": "liquidated", "gross": s * (at - px) / px, "net": -1 / lev * (1 + 5e-6), "open": False}   # a hair more
    gross = s * (out - px) / px                                       # than the margin: nothing is left to trade with
    net = gross - x["fee"] - (TAKER if is_open else TAKER * out / px) + k.funding(s, int(k.t[i]), int(k.t[j]))
    return {"t": int(k.t[j]), "out": out, "why": why, "gross": gross, "net": net, "open": is_open}


# -- Delta's funding rates of ether (bitcoin's are hist_versions') ----------------------------------------------------------------------

def funding_path(data_dir: Path, coin: str) -> Path:
    return Path(data_dir) / "funding" / f"FUNDING_{coin}.json"


def read_funding(data_dir: Path, coin: str) -> tuple[np.ndarray, np.ndarray]:
    """(hour starts in seconds, the rate in force from that hour, percent per 8 hours)."""
    p = funding_path(data_dir, coin)
    d = json.loads(p.read_text()) if p.exists() else {}
    return np.asarray(d.get("t") or [], np.int64), np.asarray(d.get("o") or [], float)


def update_funding(data_dir: Path, coin: str, api: str, agent: str, now_ts: int | None = None) -> int:
    """Adds the hours Delta has published since the last stored one (at most 30 days back); a stored hour never changes."""
    now_ts, (t, o) = int(now_ts or time.time()), read_funding(data_dir, coin)
    hour = now_ts // 3600 * 3600
    if len(t) and int(t.max()) >= hour:
        return 0
    start = max(int(t.max()) - 48 * 3600 if len(t) else 0, hour - 30 * 86400)
    url = f"{api}/v2/history/candles?" + urllib.parse.urlencode({"resolution": "1h", "symbol": f"FUNDING:{coin}", "start": start, "end": now_ts})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": agent}), timeout=30) as r:
        rows = json.load(r).get("result") or []
    have = dict(zip(t.tolist(), o.tolist()))
    new = {int(x["time"]): float(x["open"]) for x in rows if int(x["time"]) % 3600 == 0 and x.get("open") is not None and int(x["time"]) not in have}
    if new:
        have.update(new)
        p = funding_path(data_dir, coin)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"t": sorted(have), "o": [have[x] for x in sorted(have)]}))
        tmp.replace(p)
    return len(new)


# -- one pass --------------------------------------------------------------------------------------------------------------------------

def seed_of(coin: str) -> dict:
    with np.load(SEED) as z:
        return {k: z[f"{coin}_{k}"] for k in ("bt", "O", "H", "L", "C", "V")}


class Pass:
    """Both coins once, then one account after another; a rule's normal and 10x accounts share its trades."""

    def __init__(self, coins: dict, start_t: int):
        self.coins, self.start_t, self.memo = coins, start_t, {}

    def run(self, acct: str, have: dict, late: float) -> tuple[list[dict], dict]:
        """(ledger documents, the last trade for the page). `have`: {the account's recorded trades: sealed?}. A sealed trade is left as it is; one the
        desk has not recorded yet is taken only on fresh minutes (entered at `late` or after)."""
        r, coin, lev = rule_of(acct)
        k = self.coins[coin]
        if (r.no, coin) not in self.memo:
            self.memo[r.no, coin] = trades(k, r, self.start_t // 60)
        out, xs = [], self.memo[r.no, coin]
        for x in xs:
            t = int(k.t[x["i"]]) * 60
            _id = f"{acct}|{coin}|{coin}|{t}|{x['side']}"
            if not have.get(_id) and (_id in have or t >= late):
                out.append(self.doc(acct, coin, _id, x, priced(k, x, lev)))
        if not xs:
            return out, {}
        day, today = [int(k.t[x["i"]]) // 1440 for x in xs], int(k.t[-1]) // 1440
        return out, {"last_t": int(k.t[xs[-1]["i"]]) * 60, "taken": True, "why": None, "today": day[-1] == today, "n_today": sum(d == today for d in day)}

    def doc(self, acct: str, coin: str, _id: str, x: dict, p: dict) -> dict:
        k, px = self.coins[coin], x["in"]
        num = lambda q: round(float(q), 6)                                                      # noqa: E731
        day = lambda m: datetime.fromtimestamp(int(m) * 60, timezone.utc).date().isoformat()     # noqa: E731
        t, unit = int(k.t[x["i"]]), abs(px - x["stop"])
        return {"_id": _id, "acct": acct, "book": f"{acct}|{coin}", "mkt": coin, "sym": coin, "variant": "V0", "setup": "buy" if x["side"] > 0 else "sell",
                "side": x["side"], "date": day(t), "entry_t": t * 60, "exit_t": None if p["open"] else p["t"] * 60, "exit_date": day(p["t"]),
                "entry": num(px), "stop": num(x["now"]), "target": None, "exit": num(p["out"]), "reason": p["why"], "unit": num(unit),
                "r_net": num(p["net"] * px / unit), "r_gross": num(p["gross"] * px / unit), "cost_r": num((p["gross"] - p["net"]) * px / unit), "open": p["open"],
                "last": num(k.c[-1]), "rank": None}


def open_pass(feeds, funds: dict, start_t: int) -> Pass:
    """`feeds`: the desk's feeds module; `funds`: {coin: (hours, rates)}."""
    coins = {}
    for coin in COINS:
        seed = seed_of(coin)
        t, *q = feeds._read_cols(feeds.DELTA_STORES[coin], feeds._ym(int(seed["bt"][-1]) * 60 + 3600), ("t", "o", "h", "l", "c", "v"))
        coins[coin] = Coin(coin, (np.asarray(t, np.int64) // 60, *q), seed, funds.get(coin))
    return Pass(coins, start_t)
