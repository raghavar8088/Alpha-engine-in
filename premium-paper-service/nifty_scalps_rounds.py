"""NIFTY Scalps, the rounds after 270, on the paper desk (31 Dec 2026, the owner: "add these top 20 strategies of round 290 to paper trading in the premium
strategies module"): NS290-01 .. NS290-20 from 31 Dec 2026, 09:15 IST, Rs 1,00,000 each. A later round joins them as one more list in
nifty_scalps_rounds_rows.py: this module, its market key and its cycle function stay as they are.

A round's accounts are the best versions, one a strategy, of twenty of the 60 NIFTY scalps from YouTube (NSC-01 .. NSC-60, untouched) after that round of the
search with the owner's goal of +10% on every trading day (rounds 246 on; real 1-minute NIFTY option prices, 18 Dec 2024 - 17 Dec 2026). A trade uses 50 to
100% of the money (up to 27 lots, no borrowed money), the day stops at +10% and at the version's own loss limit. NOT proven: on the 329 days they were chosen
by, the twenty of round 290 made +1.1 to +1.7% a day; on the 164 days kept apart (every third week) ALL TWENTY LOST money. Only the trades from their start on
test them. Never re-tune them on paper results.

The work is not done here: one job of its own for all of these rounds (premium-paper-service/nifty_scalps_rounds_job, started by cron) works them out every
five minutes of a session on the app's recorded NIFTY option quotes and writes result.json. This module only turns that file into the ledger's trades, the
rows' status and what the page shows. It reads one small file: nothing heavy, no order.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nifty_scalps_rounds_rows import SETS

IST = timezone(timedelta(hours=5, minutes=30))
NAME = "nifty_scalps_rounds"            # the job's folder, the mark of the last result in the ledger, the cycle group
MARKET = "NIFTY_SR"                     # NIFTY options on the recorded quotes, in that cycle group (catalog.MONEY): no pass of the desk runs them
START = {f"nifty_scalps{n}": int(datetime.fromisoformat(os.getenv("PREMIUM_NSR_START", s)).timestamp()) for n, s, _r in SETS}          # source of a round -> its start
ROUND = {r[0]: n for n, _s, rows in SETS for r in rows}          # account -> its round
FIELDS = ("_id", "acct", "sym", "side", "date", "entry_t", "exit_t", "exit_date", "entry", "stop", "target", "exit", "reason", "setup", "unit", "fixed_qty",
          "r_net", "r_gross", "cost_r", "open", "last", "margin_inr")


def folder(data) -> Path:
    return Path(data) / NAME


def signature(data) -> str | None:
    """Changes when the job has written a new result, or could not finish a run."""
    out = []
    for n in ("result.json", "error.json"):
        p = folder(data) / n
        out.append(f"{p.stat().st_mtime_ns}|{p.stat().st_size}" if p.exists() else "-")
    return None if out[0] == "-" else "|".join(out)


def read(data) -> dict:
    res = json.loads((folder(data) / "result.json").read_text(encoding="utf-8"))
    err = folder(data) / "error.json"
    res["error"] = json.loads(err.read_text(encoding="utf-8")) if err.exists() else None
    return res


def documents(res: dict, acct: str) -> list[dict]:
    """The account's trades on the days the result covers, one line for each part of a trade (two when it is sold in two halves): fixed_qty x r_net x unit is
    the part's rupees after Angel One's charges."""
    if acct not in res["accounts"]:
        raise ValueError(f"{acct} is missing in the job's result")
    out = []
    for x in res["accounts"][acct]["docs"]:
        if x["acct"] != acct or not x["_id"].startswith(f"{acct}|{MARKET}|"):
            raise ValueError(f"a trade of another account in the job's result: {x['_id']}")
        out.append({**{k: x.get(k) for k in FIELDS}, "mkt": MARKET, "book": f"{acct}|{MARKET}", "variant": f"R{ROUND[acct]}"})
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
            "error": (res.get("error") or {}).get("error"), "failed": [i for i in ROUND if (res["accounts"].get(i) or {}).get("error")]}
