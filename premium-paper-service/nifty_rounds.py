"""Rounds 1000 and 1900 of the 2,000-round NIFTY option search on the paper desk (the owner, 29 Dec 2026: "at 1000 rounds top 20 strategies and 1900 rounds top
20 strategies into paper trading in the premium strategies module").

R1000-01 .. R1000-20 are the search's twenty highest-return strategies after round 1,000 (3 crore versions tried), R1900-01 .. R1900-20 after round 1,900
(5.7 crore), on real 1-minute NIFTY option prices of 24 Dec 2024 - 24 Dec 2026. Ten strategies are in both lists, and round 1,900's first ten are also in "Top
10 NIFTY Strategies" (R2K-01 .. R2K-10, Rs 50,000 each, untouched). NOT proven: of the 25 that were tried on the years the search had not seen, August 2020 -
December 2024, 24 lost nearly the whole account. Only the trades from their start on test them. Never re-tune them on paper results.

The work is not done here: a job of its own (premium-paper-service/nifty_rounds_job, started by cron) works them out every five minutes of a session on the app's
recorded NIFTY option quotes and writes result.json. This module only turns that file into the ledger's trades, the rows' status and what the page shows. It
reads one small file: nothing heavy, no order.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nifty_rounds_rows import ROWS

IST = timezone(timedelta(hours=5, minutes=30))
MARKET = "NIFTY_RND"                   # NIFTY options on the recorded quotes, in a cycle group of their own (catalog.MONEY): no pass of the desk runs them
GROUP = "nifty_rounds"
SOURCES = {"nifty_round1000": "R1000-", "nifty_round1900": "R1900-"}      # the two lists and their accounts
IDS = tuple(r[0] for r in ROWS)
FIELDS = ("_id", "acct", "sym", "side", "date", "entry_t", "exit_t", "exit_date", "entry", "stop", "target", "exit", "reason", "setup", "unit", "fixed_qty",
          "r_net", "r_gross", "cost_r", "open", "last", "margin_inr")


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
    """The account's trades on the days the result covers: fixed_qty x r_net x unit is the trade's rupees after Angel One's charges."""
    out = []
    for x in res["accounts"][acct]["docs"]:
        if x["acct"] != acct or not x["_id"].startswith(f"{acct}|{MARKET}|"):
            raise ValueError(f"a trade of another account in the job's result: {x['_id']}")
        out.append({**{k: x.get(k) for k in FIELDS}, "mkt": MARKET, "book": f"{acct}|{MARKET}", "variant": acct.split("-")[0]})
    return out


def _day(d: str) -> str:
    return datetime.fromisoformat(d).strftime("%a %d %b").replace(" 0", " ")


def signal(res: dict, acct: str) -> dict:
    """The account's status row, [state, words]. at: when the job wrote it; the row says "stale" when a session goes on without news."""
    a, e, over = res["accounts"][acct], res.get("error"), res["day"] is None or res["final"] == res["day"]
    state, words = a["say"]
    if over and res["day"] and state != "error":
        words = f"{_day(res['day'])}: {words}"
    if e:
        words += f" The job's last run could not finish: {e['error'][:140]}. It tries again by itself every five minutes."
    return {"at": int(datetime.fromisoformat(res["made"]).timestamp()), "day": res["day"], "clock": res["clock"], "over": over, "sit": [state, words]}


def state(sig: dict, now: datetime, live: bool) -> tuple[str, str]:
    """The row's state now: the job's own words, unless a session goes on without news from it. live: the recorded option chain has quotes of today; it only
    tells a job that stays away from a holiday of the exchange."""
    if not sig.get("sit"):
        return "armed", "Ready: its job writes the first result during the first session."
    n = now.astimezone(IST)
    clock, today = n.strftime("%H:%M"), sig["day"] == n.date().isoformat()
    session = n.weekday() < 5 and "09:15" <= clock < "15:30"
    if session and clock >= "09:35" and not today:
        if live:
            return "stale", "Its job has brought nothing from today's session yet, so nothing is traded."
        return "no data", "No recorded NIFTY option quotes of today yet (on an NSE holiday this is expected)."
    if not sig["over"]:
        if session and today and now.timestamp() - sig["at"] > 1500:
            return "stale", f"No new quote since {sig['clock']} IST: nothing is decided on old prices."
        if not session or not today:
            return "running", f"The recorded quotes stopped at {sig['clock']} IST; {_day(sig['day'])} is closed at the job's next run."
    return sig["sit"][0], sig["sit"][1]


def page(res: dict) -> dict:
    """What the page shows beside the ledger: how far the day is, and which accounts could not be worked out."""
    return {"made": res["made"], "day": res["day"], "clock": res["clock"], "final": res["final"], "over": res["day"] is None or res["final"] == res["day"],
            "error": (res.get("error") or {}).get("error"), "failed": [i for i in IDS if res["accounts"][i]["error"]]}
