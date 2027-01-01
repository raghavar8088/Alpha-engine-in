"""The last 14 NIFTY option strategies of the 75 from YouTube videos on the paper desk (catalog.NVR; the owner, 30 Dec 2026: "if any strategies are not added add
those also to the premium strategies module for the paper trading").

The rules are the videos' own, as the study on the owner's PC coded them (version V000), one lot an order as there. On real 1-minute NIFTY option prices of 23 Dec
2024 - 17 Dec 2026 ALL 14 LOST MONEY, so none is proven and nothing good is expected of them: they are here so that every strategy of that study is on paper.
Only the trades from their start on test them. Never re-tune them on paper results.

The work is not done here: a job of its own (premium-paper-service/nifty_rest_job, started by cron) works them out every five minutes of a session on the app's
recorded NIFTY option quotes and writes result.json. This module only turns that file into the ledger's trades, the rows' status and what the page shows. It
reads one small file: nothing heavy, no order.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nifty_rest_rows import ROWS

IST = timezone(timedelta(hours=5, minutes=30))
GROUP = "nifty_rest"                                     # a cycle group of their own (catalog.MONEY): no pass of the desk runs them
MARKETS = {"buys": "NIFTY_NVR", "sells": "NIFTY_NVRS"}   # NIFTY options on the recorded quotes: bought (the premium is paid), sold (money is blocked)
MARKET = {f"NV-{r[0]}": MARKETS[r[1]] for r in ROWS}
IDS = tuple(MARKET)
FIELDS = ("_id", "acct", "book", "mkt", "sym", "variant", "side", "date", "entry_t", "setup", "exit_t", "exit_date", "entry", "stop", "target", "exit", "reason",
          "unit", "fixed_qty", "r_net", "r_gross", "cost_r", "open", "last", "rank")


def folder(data) -> Path:
    return Path(data) / GROUP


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


def documents(res: dict, acct: str) -> list[dict]:
    """The account's trades in the result: everything held, and what was finished since res["since"]. fixed_qty x r_net x unit is a trade's rupees after Angel
    One's charges."""
    out, mkt = {}, MARKET[acct]
    for x in res["accounts"][acct]["docs"]:
        if x["acct"] != acct or x["mkt"] != mkt or not x["_id"].startswith(f"{acct}|{mkt}|"):
            raise ValueError(f"a trade of another account in the job's result: {x['_id']}")
        if x["_id"] in out:
            raise ValueError(f"a trade that is there twice in the job's result: {x['_id']}")
        out[x["_id"]] = {**{k: x[k] for k in FIELDS}, "margin_inr": x.get("margin_inr")}              # sold options state what they block; else the premium paid
    return list(out.values())


def _day(d: str) -> str:
    return datetime.fromisoformat(d).strftime("%a %d %b").replace(" 0", " ")


def signal(res: dict, acct: str) -> dict:
    """The account's status row, [state, words]. at: when the job wrote it; the row says "stale" when a session goes on without news."""
    a, e = res["accounts"][acct], res.get("error")
    state, words = a["say"]
    if res["over"] and res["day"] and state != "error":
        words = f"{_day(res['day'])}: {words}"
    if e:
        words += f" The job's last run could not finish: {e['error'][:140]}. It tries again by itself every five minutes."
    return {"at": res["at"], "day": res["day"], "clock": res["clock"], "over": res["over"], "sit": [state, words]}


def state(sig: dict, now: datetime, live: bool) -> tuple[str, str]:
    """The row's state now: the job's own words, unless a session goes on without news from it. live: the recorded option chain has quotes of today; it only
    tells a job that stays away from a holiday of the exchange."""
    if not sig.get("sit"):
        return "armed", "Ready: its job writes the first result during the first session."
    n = now.astimezone(IST)
    clock, today = n.strftime("%H:%M"), sig["day"] == n.date().isoformat()
    session = n.weekday() < 5 and "09:15" <= clock < "15:30"
    held = f" {sig['sit'][1]}" if sig["sit"][0] == "in trade" else ""                    # a position is carried from day to day: say so whatever the job does
    if session and clock >= "09:35" and not today:
        if live:
            return "stale", "Its job has brought nothing from today's session yet, so nothing is traded." + held
        return "no data", "No recorded NIFTY option quotes of today yet (on an NSE holiday this is expected)." + held
    if not sig["over"]:
        if session and today and now.timestamp() - sig["at"] > 1500:
            return "stale", f"No new quote since {sig['clock']} IST: nothing is decided on old prices." + held
        if not session or not today:
            return "in trade" if held else "running", f"The recorded quotes stopped at {sig['clock']} IST; {_day(sig['day'])} is closed at the job's next run." + held
    return sig["sit"][0], sig["sit"][1]


def page(res: dict) -> dict:
    """What the page shows beside the ledger: how far the day is, and which accounts could not be worked out."""
    return {"made": res["made"], "day": res["day"], "clock": res["clock"], "over": res["over"], "error": (res.get("error") or {}).get("error"),
            "failed": [i for i in IDS if res["accounts"][i]["error"]]}
