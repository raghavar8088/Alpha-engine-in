"""BTC Futures Top 20: the ten accounts, replayed (29 Dec 2026).

The owner's ask (29 Dec 2026): "add this strategies for paper trading in the premium strategies module, now only" for the 20 best accounts of a search for
bitcoin futures swing trading (round 2,200; Delta's BTCUSD perpetual, 25 Dec 2024 - 24 Dec 2026, no leverage). The first ten already trade as BTG-01 to
BTG-10, so these are #11 to #20. On January 2017 - December 2024, which the search had not seen, all twenty together made +41% in eight years, far less
than bitcoin itself. Nothing is proven; only the trades from start.START_T on count. Never re-tune them, never add them twice.

  version   one chart rule with its settings (rows.json, "versions"). It runs on its own from the start on, one trade after another, whether an account
            takes its trades or not. The rules, the order simulator and the costs are the search's own code, unchanged (study/).
  account   24 to 36 versions that share one sum of money (rows.json, "accounts"). A version that trades gets its share of what the account is worth at
            that minute, less when its stop is far away, and never more than the account has free: no leverage, results reinvested.

Every pass plays the accounts again from their first minute on the same stored prices (market.py keeps them as they were first used), so what was decided
once is decided the same way each time and no kept position can get out of step. Paper only: nothing here can reach a broker."""

from __future__ import annotations

import inspect
import json
import math
import pickle
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "study"))

import allstr as S  # noqa: E402 - the search's registry of rules, orders and trades
import lib  # noqa: E402
from acct import NS, account  # noqa: E402

from btc_fut20.names import CHANNEL, IDS, LABEL, MARKET, NAMES, SOURCE, VARIANT  # noqa: E402

ROWS = json.loads((HERE / "rows.json").read_text(encoding="utf-8"))
NAN, INF = math.nan, math.inf
VERSIONS = [(sid, {k: NAN if v is None else INF if v == "inf" else v for k, v in p.items()}) for sid, p in ROWS["versions"]]
ACCOUNTS = {a["id"]: a for a in ROWS["accounts"]}
FLOW = {"A348-6", "B037-1", "B171-1"}                                  # rules that read Binance's order flow
DAY = 1440
IDEAS = {"A050-2": "Power candle", "A029-1": "Pullback to the zone", "B019-1": "Gap with the trend", "B062-2": "Turn after a run",
         "A003-1": "Last quarter of the range", "A029-2": "Breakout retest", "B145-1": "Two candles, one direction", "A018-4": "Fibonacci pullback",
         "A007-1": "Big candle follow", "A007-2": "Big candle follow (half early)", "A018-1": "Sweep and gap", "A033-1": "Averages fan out",
         "A020-1": "Sweep at support and gap", "B019-2": "Gap after a turn", "A348-6": "Order-flow divergence", "A004-1": "Average cross at a level",
         "A035-1": "Engulfing candle with the trend", "B037-1": "Value area steps", "B062-1": "Breakout of a tested level",
         "S09": "Big move carries on", "B101-1": "0.618 pullback", "S07": "Short dip in a long trend", "B019-3": "Broken gap", "A041-1": "Bounce at a level",
         "A063-1": "Start of the move", "S02": "Average cross", "A040-2": "MACD with money flow", "S01": "Price crosses its average",
         "B171-1": "Order-flow turn", "A348-4": "Back into the value area", "A375-1": "Busiest price of the first minutes"}
WHY = {1: "stop", 2: "target", 3: "exit signal", 4: "longest hold", 5: "open", 6: "moved stop"}
assert {a["id"] for a in ROWS["accounts"]} == set(IDS) and {s for s, _ in VERSIONS} <= set(IDEAS)


# -- the versions ------------------------------------------------------------------------------------------------------------------------------

def code_stamp() -> str:
    """Another code or other rows, other orders."""
    import hashlib
    m = hashlib.md5(ROWS["sha"].encode())
    for f in sorted((HERE / "study").glob("*.py")):
        m.update(f.read_bytes())
    return m.hexdigest()


def raw_orders(D, sid: str, p: dict, since: int) -> dict:
    """The orders of a version that can still fill after minute `since`, as the search made them (acct5.Run.ords)."""
    r = S.REG[sid]["fn"](D, {**p, "dirn": 0})
    if "od" in r and len(r["od"]):
        r["od"] = r["od"][r["od"][:, 4] >= since - 1].copy()
    return r


class Orders:
    """The orders of the last pass, in a file: they are worked out anew only when a version's chart has a new finished candle, or when one of the last minutes
    before that candle's close or an order-flow value has changed since (the desk may correct a minute it has just stored; market.py keeps older ones)."""

    def __init__(self, path: Path | None):
        self.path, self.all, self.last, self.made, self.stamp = path, {}, {}, 0, code_stamp()
        try:
            stamp, have = pickle.loads(path.read_bytes()) if path and path.exists() else ("", {})
            self.all = have if stamp == self.stamp else {}
        except Exception:  # noqa: BLE001 - only a saving
            self.all = {}

    def get(self, D, k: int, since: int, base: int, flow_known) -> dict:
        sid, p = VERSIONS[k]
        if S.REG[sid]["kind"] == "special":                            # its own simulation, no orders
            return raw_orders(D, sid, p, since)
        end = D.n // int(p["tf"]) * int(p["tf"])
        if end not in self.last:
            self.last[end] = zlib.crc32(b"".join(np.ascontiguousarray(getattr(D, q)[max(end - 40, 0):end]).tobytes() for q in "ohlcv"))
        key = (base, since, end, self.last[end], flow_known if sid in FLOW else None)
        have = self.all.get(k)
        if have is None or have[0] != key:
            self.made += 1
            have = self.all[k] = (key, raw_orders(D, sid, p, since))
        return dict(have[1])

    def save(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(pickle.dumps((self.stamp, self.all), protocol=5))
            tmp.replace(self.path)


def all_trades(D, a: int, orders: Orders, flow_known, base: int) -> list:
    """Every version's own trades from minute `a` (index) to the last stored one. Chart by chart, so that what a chart needs is worked out once."""
    out = [None] * len(VERSIONS)
    for k in sorted(range(len(VERSIONS)), key=lambda k: (VERSIONS[k][1]["tf"], VERSIONS[k][0], k)):
        sid, p = VERSIONS[k]
        r = S.prepare(D, orders.get(D, k, a, base, flow_known))
        out[k] = S.trades(D, S.REG[sid], p, a, D.n, r).copy()
    return out


# -- the accounts --------------------------------------------------------------------------------------------------------------------------------

def hours(D) -> tuple:
    """(highest and lowest of every minute, [high, low, first price, funding paid so far] of every hour), as acct5.Run has them."""
    k = np.minimum(np.arange(len(D.BH)) * 60, D.n - 1)
    return (np.ascontiguousarray(np.stack([D.h, D.l], 1).astype(np.float32)),
            np.ascontiguousarray(np.stack([D.BH, D.BL, D.o[k], D.F[k]], 1)))


def play(D, T: list, team: list, a: int, gaps: list, HL, HR) -> dict:
    """One account over its versions' trades. gaps: [first minute, end) during which the job did not run; a trade that began there is not taken."""
    parts, wait = [], []
    for v, _ in team:
        t = T[v]
        for x, y in gaps:
            late = (t[:, 0] >= x) & (t[:, 0] < y)
            if late.any():
                wait += [int(m) for m in t[late, 0]]
                t = t[~late]
        parts.append(t)
    L = np.concatenate(parts)
    off = np.r_[0, np.cumsum([len(t) for t in parts])].astype(np.int64)
    ids = np.r_[np.arange(len(team), dtype=np.int64), np.int64(-1)]
    w = np.r_[[float(x) for _, x in team], 0.0]
    rk = np.array([float(VERSIONS[v][1].get("rk", INF)) for v, _ in team])
    M, st = np.array([a, D.n], np.int64), np.zeros(NS)
    me, rows = np.ones(2), np.empty((len(L) + 1, 4))
    n = account(L, off, ids, w, rk, D.o, HL, HR, D.F, a, D.n, M, st, me, rows, 1.0, np.zeros(2), 0.0)
    return {"L": L, "rows": rows[:n], "end": float(st[2]), "trades": int(st[0]), "wins": int(st[1]), "fall": float(st[3]), "skipped": int(st[5]), "late": wait}


# -- what the desk keeps of them -------------------------------------------------------------------------------------------------------------------

def rupees(rates: dict, day: str) -> float:
    """The dollar's price on a day, or the last one before it, as the desk's ledger takes it."""
    if day in rates:
        return rates[day]
    before = [x for x in rates if x <= day]
    return rates[max(before)] if before else rates[max(rates)] if rates else 94.0


def day_of(minute: int) -> str:
    """The UTC day of a minute, as for all of the desk's bitcoin accounts."""
    return datetime.fromtimestamp(minute * 60, timezone.utc).date().isoformat()


def documents(acct: str, r: dict, D, T0: int, capital: float, rates: dict, final: str) -> list[dict]:
    """The account's trades for the ledger, the oldest first. Rupees: quantity x r_net x unit x the dollar's price is the result of the replay."""
    team, last, out = ACCOUNTS[acct]["team"], float(D.c[-1]), []
    num = lambda q: float(q) if q == q and abs(q) < 1e17 else None                                             # noqa: E731
    for i, k, size, _eq in r["rows"]:
        x, k = r["L"][int(i)], int(k)
        sid, p = VERSIONS[team[k][0]]
        i0, i1, sd, ep, px, net, why, dist = int(x[0]), int(x[1]), int(x[2]), float(x[3]), float(x[4]), float(x[5]), int(x[7]), float(x[8])
        is_open = why == 5 and i1 == D.n - 1
        special, hit = S.REG[sid]["kind"] == "special", x[9] >= 0
        gain = net + lib.FT * (1 + px / ep) if special else sd * (px / ep - 1)                                   # special: two parts at two prices
        unit = ep * (dist if dist == dist and dist > 0 else 1.0)                                                # without a stop the whole price
        scale, day = ep / unit, day_of(T0 + i0)
        rate = rupees(rates, day)
        goal = x[14] if hit or x[13] != x[13] else x[13]
        d = {"_id": f"{acct}|{MARKET}|{MARKET}|{(T0 + i0) * 60}|{sd}|{k + 1}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": MARKET,
             "variant": VARIANT, "setup": f"{IDEAS[sid]}: {'buy' if sd > 0 else 'sell'}", "side": sd, "date": day, "entry_t": (T0 + i0) * 60,
             "exit_t": None if is_open else (T0 + i1) * 60, "exit_date": day_of(T0 + i1), "entry": ep, "stop": num(x[12]), "target": num(goal),
             "exit": last if is_open else px, "reason": f"part at the first target, then {WHY[why]}" if hit and why not in (2, 5) else WHY[why], "unit": unit,
             "r_net": net * scale, "r_gross": gain * scale, "cost_r": (gain - net) * scale, "open": is_open, "last": last, "rank": k,
             "fixed_qty": round(float(size) * capital / (ep * rate), 8), "paper_qty": None, "over_limit": None, "skip": None, "rate": rate}
        d["qty"] = d["fixed_qty"]
        if is_open and hit:                                                                          # its first part is already closed: what is left
            d["held"] = round(d["qty"] * (1 - float(x[10])), 8)
        d["pnl"] = round(d["qty"] * d["r_net"] * unit * rate, 2)
        d["sealed"] = not is_open and d["exit_date"] <= final
        out.append(d)
    out.sort(key=lambda d: (d["entry_t"], d["rank"]))
    return out


def summary(docs: list, capital: float, today: str) -> dict:
    """The account as the desk's ledger shows it after a walk over all of its trades (ledger.walk)."""
    cash, won, lost, wins, closed, by_day, positions, running, used = capital, 0.0, 0.0, 0, 0, {}, [], 0.0, 0.0
    for d in docs:
        if d["open"]:
            held = d.get("held", d["qty"])
            value = held * d["entry"] * d["rate"]
            running, used = running + d["pnl"], used + value
            positions.append({"sym": d["sym"], "mkt": LABEL, **{q: d[q] for q in ("side", "entry", "stop", "target", "last", "pnl", "entry_t", "setup")},
                              "qty": held, "ccy": "USD", "value": round(value, 2), "margin": round(value, 2)})
            continue
        cash, closed, wins = cash + d["pnl"], closed + 1, wins + (d["pnl"] > 0)
        won, lost = won + max(d["pnl"], 0.0), lost + max(-d["pnl"], 0.0)
        by_day[d["exit_date"]] = by_day.get(d["exit_date"], 0.0) + d["pnl"]
    line, top, deep, eq = [], capital, 0.0, capital
    for day in sorted(by_day):
        eq += by_day[day]
        top = max(top, eq)
        deep = max(deep, (top - eq) / top if top > 0 else 0.0)
        line.append([day, round(eq, 2)])
    money, n = cash + running, closed + len(positions)
    return {"capital": capital, "equity": round(money, 2), "realised": round(cash - capital, 2), "unrealised": round(running, 2),
            "return_pct": round(100 * (money / capital - 1), 3), "closed": closed, "open": len(positions), "wins": wins,
            "win_rate": round(100 * wins / closed, 1) if closed else None, "profit_factor": round(won / lost, 2) if lost > 0 else None,
            "max_dd_pct": round(100 * deep, 2), "today_pnl": round(by_day.get(today, 0.0) + running, 2), "skipped": {}, "over_limit": {},
            "by_market": [{"market": LABEL, "trades": n, "pnl": round(money - capital, 2)}] if n else [],
            "last_trade_t": docs[-1]["entry_t"] if docs else None, "margin_used": round(used, 2), "exposure": round(used, 2),
            "available_margin": round(cash - used, 2), "positions": positions, "curve": line}


def signal(acct: str, r: dict, T0: int, now: int) -> dict:
    """The account's last setup and how many trades it opened today, for the page's status."""
    L, today = r["L"], (now - 1) // DAY
    mine = {(int(i)) for i, *_ in r["rows"]}
    n = sum((T0 + int(L[i][0])) // DAY == today for i in mine)
    if not len(L) and not r["late"]:
        return {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    t = max([int(L[:, 0].max())] if len(L) else [-1])
    late = max(r["late"], default=-1)
    if late > t:
        t, taken, why = late, False, "seen too late: the job was not running"
    else:
        taken = any(int(L[i][0]) == t for i in mine)
        why = None if taken else "the account's money was already in other trades"
    return {"n_today": n, "last_t": (T0 + t) * 60, "today": (T0 + t) // DAY == today, "taken": taken, "why": why}


assert "dirn" in inspect.getsource(S.orders)                            # both sides are always worked out; the side a version may take is asked when it trades
