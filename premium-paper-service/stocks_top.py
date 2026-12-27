"""Stocks Intraday Top 10 on the paper desk (27 Dec 2026, the owner: "1,350  34,198%  take this round top 10 strategies, deploy this top 10 strategies
for the paper trading").

Each account is one sum of Rs 10 lakh that 40 rule settings share in order of priority, on the 200 most traded NSE shares, inside the session: no leverage,
every position closed by 15:10, Angel One's intraday charges and slippage. The work is not done here: a job of its own (/data/premium/stocks_top, svc/job.py)
runs every five minutes of a session on the app's live candles and writes result.json. This module only turns that file into the ledger's trades, the rows'
status and what the page shows. It reads one small file: nothing heavy, no order.

The ten were the best accounts of round 1,350 of a search that tried about 1.4 crore versions on 19 December 2024 - 18 December 2026. NOT proven: only the
trades from the start on test them. Never re-tune them on paper results.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
MARKET = "NSE5S"                       # NSE shares on 5-minute candles, one shared sum of money without leverage (catalog.MONEY)
IDS = tuple(f"SIT-{n:02d}" for n in range(1, 11))
NAMES = {                              # the strategies inside, in words a trade can carry
    "S02": "Half-hour range breakout", "S03": "Against the opening gap", "S04": "With the opening gap", "S05": "With the move after one hour",
    "S06": "Against the first hour's move", "S08": "Back to the day's average price", "S09": "Break of yesterday's high or low", "N01": "With the first five minutes",
    "N07": "5-minute RSI turn", "N10": "Against yesterday's big move", "N11": "Against a five-day move", "N14": "Stronger or weaker than NIFTY at 11:15",
    "TW-01": "15-minute range breakout on volume", "EC-02": "First candle on double volume", "J17-04": "Top mover back after a rest day",
    "J07-02": "One-hour momentum", "QC-03": "Buys a sharp gap down, out at 10:00", "J10-04": "First 15-minute candle broken by the next",
    "J02-10": "First inside candle of the day", "J07-01": "One-hour candle above yesterday's high", "G99-03": "Hourly ADX cross",
    "J31-02": "First candle opens at its low or high", "J08-04": "Volume burst, quick exit"}
FIELDS = ("_id", "acct", "book", "mkt", "sym", "variant", "side", "date", "entry_t", "exit_t", "exit_date", "entry", "stop", "target", "exit", "reason", "unit",
          "r_net", "r_gross", "cost_r", "open", "last", "rank", "fixed_qty")


def folder(data) -> Path:
    return Path(data) / "stocks_top"


def signature(data) -> str | None:
    """Changes when the job has written a new result, or could not finish a run."""
    out = []
    for n in ("result.json", "error.json"):
        p = folder(data) / n
        out.append(f"{p.stat().st_mtime_ns}|{p.stat().st_size}" if p.exists() else "-")
    return None if out[0] == "-" else "|".join(out)


def read(data) -> dict:
    res = json.loads((folder(data) / "result.json").read_text(encoding="utf-8"))
    missing = [i for i in IDS if i not in res["accounts"]]
    if missing:
        raise ValueError(f"accounts missing in the job's result: {missing[:3]}")
    err = folder(data) / "error.json"
    res["error"] = json.loads(err.read_text(encoding="utf-8")) if err.exists() else None
    return res


def _doc(x: dict) -> dict:
    d = {k: x.get(k) for k in FIELDS}
    d["mkt"], d["book"] = MARKET, f"{x['acct']}|{MARKET}"
    d["_id"] = f"{x['acct']}|{MARKET}|{x['sym']}|{x['entry_t']}|{x['side']}"
    d["setup"] = f"{NAMES.get(x['variant'], x['variant'])} ({x['variant']}, {x['version']})"
    return d


def documents(res: dict, acct: str) -> list[dict]:
    """Every trade of one account since its start: the ledger's P&L, quantity x r_net x unit, is the account's own rupees after costs."""
    return [_doc(x) for x in res["accounts"][acct]["docs"]]


def _day(d: str) -> str:
    return datetime.fromisoformat(d).strftime("%a %d %b").replace(" 0", " ")


def signal(res: dict, acct: str) -> dict:
    """The account's status row, [state, words]. at: when the job wrote it; the row says "stale" when a session goes on without news."""
    a, e = res["accounts"][acct], res.get("error")
    today = [x for x in a["docs"] if x["date"] == res["day"]]
    held, done = [x for x in today if x["open"]], [x for x in today if not x["open"]]
    late = f" The job's last run could not finish: {e['error'][:140]}. It tries again by itself every five minutes." if e else ""
    out = {"at": int(datetime.fromisoformat(res["made"]).timestamp()), "day": res["day"], "clock": res["clock"], "over": res["day"] is None or res["final"] == res["day"]}
    many = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"                          # noqa: E731
    if res["day"] is None:
        return {**out, "sit": ["armed", (res.get("note") or "Ready for the next session.") + late]}
    if out["over"]:
        n = len(today)
        return {**out, "sit": ["armed", (f"{many(n, 'trade')} on {_day(res['day'])}, all closed by 15:10." if n else f"No trade on {_day(res['day'])}: no signal passed its filters.") + late]}
    if held:
        w = ", ".join(f"{'long' if x['side'] > 0 else 'short'} {x['sym']}" for x in held[:3]) + (f" and {len(held) - 3} more" if len(held) > 3 else "")
        return {**out, "sit": ["in trade", f"Holds {w} at {res['clock']} IST; {many(len(done), 'trade')} closed today.{late}"]}
    if a["waiting"]:
        x = a["waiting"][0]
        return {**out, "sit": ["running", f"{many(len(a['waiting']), 'order')} waiting for a price, first {x['share']} at Rs {x['price']:,.2f} (candles to {res['clock']} IST).{late}"]}
    return {**out, "sit": ["running", f"Watching {res['shares']} shares, candles to {res['clock']} IST; {many(len(done), 'trade')} closed today.{late}"]}


def state(sig: dict, now: datetime, live: bool) -> tuple[str, str]:
    """The row's state now: the job's own words, unless a session goes on without news from it. The clock and the job's own time decide. live: the desk's share
    feed has candles of today; it only tells a job that stays away from a holiday of the exchange."""
    if not sig.get("sit"):
        return "armed", "Ready: its job writes the first result during the first session."
    n = now.astimezone(IST)
    clock, today = n.strftime("%H:%M"), sig["day"] == n.date().isoformat()
    session = n.weekday() < 5 and "09:15" <= clock < "15:30"
    if session and clock >= "09:45" and not today:
        if live:
            return "stale", "Its job has brought nothing from today's session yet, so nothing is traded; the day is worked out this evening from the exchange's candles."
        return "no data", "No live candles of today yet (on an NSE holiday this is expected)."
    if not sig["over"]:
        if session and today and now.timestamp() - sig["at"] > 1500:
            return "stale", f"No new candle since {sig['clock']} IST: nothing is decided on old prices."
        if not session or not today:
            return "running", f"The live candles stopped at {sig['clock']} IST; the rest of {_day(sig['day'])} is worked out in the evening from the exchange's candles."
    return sig["sit"][0], sig["sit"][1]


def page(res: dict) -> dict:
    """What the page shows beside the ledger: how far the day is, and the orders that wait for their price."""
    acc = {}
    for i in IDS:
        a = res["accounts"][i]
        acc[i] = {"money": round(a["money"]), "waiting": [{"share": x["share"], "side": x["side"], "price": x["price"], "shares": x["shares"],
                                                          "name": NAMES.get(x["strategy"], x["strategy"])} for x in a["waiting"]]}
    return {"made": res["made"], "day": res["day"], "clock": res["clock"], "shares": res["shares"], "final": res["final"], "over": res["day"] is None or res["final"] == res["day"],
            "error": (res.get("error") or {}).get("error"), "accounts": acc}
