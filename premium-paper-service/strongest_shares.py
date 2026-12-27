"""20 strongest shares on the paper desk (27 Dec 2026, the owner: "start the 20 strongest shares on paper from 1 January", then "move this paper account to your
server and show it in your app under Premium Strategies", in a tab of its own).

One account of Rs 10 lakh. After the close of the last session of every month: the 200 most traded companies of NSE, only those above the average of their last 200
closes, and of these the 20 with the biggest gain from 189 to 21 sessions ago. On the next session, at NSE's average price of that day, shares that left the list are
sold and every share on it is brought to 1/20 of the account. Delivery only, nothing borrowed, no stop-loss; 0.25% costs a side and Rs 16 a company sold.

The work is not done here. An evening job of its own (/data/premium/top20, strongest_shares_job/) reads NSE's official end-of-day files, makes the list, books the
account and writes result.json. This module only turns that file into the ledger's trades, the row's status and the page's part: one small file, no network, no order.

In the test on 2014 to 2024 the rule made +26.5% a year after costs and NIFTY 500 with dividends +16.0%; 3 of 11 years lost money, the deepest fall was 45.6%. It was
chosen after looking at old years, so it is NOT proven. The rules were written down and sealed before the start (RULES.md beside the job): never change them because of
paper results. First judgement: 31 December 2027.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SOURCE, MARKET = "strongest_shares", "NSE20"
PLACES = 20


def folder(data) -> Path:
    return Path(data) / "top20"


def read(data) -> dict | None:
    """The evening job's last result; None before its first run."""
    p = folder(data) / "result.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def signature(res: dict) -> str:
    """Changes with everything the job found, but not with the time of its last look at NSE."""
    return hashlib.md5(json.dumps({k: v for k, v in res.items() if k != "checked"}, sort_keys=True).encode()).hexdigest()


def _t(day: str, hhmm: str) -> int:
    return int(datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=IST).timestamp())


def _day(d: str) -> str:
    return datetime.fromisoformat(d).strftime("%a %d %b %Y").replace(" 0", " ")


def _rs(x: float) -> str:
    """Rs 10,00,000"""
    s, sign = str(abs(round(x))), "-" if round(x) < 0 else ""
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return f"{sign}Rs {head + ',' if head else ''}{tail}"


# ---------------------------------------------------------------- the ledger's trades
def _doc(acct: str, k: int, x: dict, is_open: bool, last_day: str, lists: dict) -> dict:
    """One holding period, from the first purchase of a share until none is left. The ledger's P&L, quantity x r_net x unit, is the account's own rupees: value + received
    - paid, with costs, part sales and dividends. The entry is the average purchase price, counted in shares of today."""
    qty = max(int(round(x["n"] if is_open else x["sold"])), 1)
    out = x["price"] if is_open else x["out"]
    entry = x["avg"] or out
    net, cost = x["profit"] / (qty * entry), x["costs"] / (qty * entry)
    made = lists.get(x["since"])                                       # the list that brought it in
    first = x["id"].split("|", 1)[1]
    place = f", No. {made['names'].index(first) + 1}" if made and first in made["names"] else ""
    in_t = _t(x["since"], "15:30")                                     # a day's average price is known when the session is over
    return {"_id": f"{acct}|{MARKET}|{x['id']}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": x["name"], "variant": "v1",
            "setup": f"List of {_day(made['day'])}{place}" if made else "List of the month", "side": 1, "date": x["since"], "entry_t": in_t,
            "exit_t": None if is_open else max(in_t, _t(x["day"], "15:30")), "exit_date": last_day if is_open else x["day"], "entry": entry, "stop": None, "target": None,
            "exit": out, "reason": "open" if is_open else (x.get("why") or "no longer on the list"), "unit": entry, "r_net": net, "r_gross": net + cost, "cost_r": cost,
            "open": is_open, "last": out, "rank": k, "fixed_qty": qty}


def documents(res: dict, acct: str) -> list[dict]:
    """Every holding period since the start: those that ended, and what the account holds, valued at the last close."""
    lists = {e["trade"]: e for e in res["listed"]}
    return ([_doc(acct, k, x, False, res["day"], lists) for k, x in enumerate(res["done"])]
            + [_doc(acct, len(res["done"]) + k, x, True, res["day"], lists) for k, x in enumerate(res["hold"])])


# ---------------------------------------------------------------- the row's status
def signal(res: dict) -> dict:
    """The status row, [state, words]. until: when a newer result should be here at the latest (the noon after the next session)."""
    out = {"last": _day(res["day"]), "until": _t(res["follow"], "12:00") + 86_400}
    nxt, held, orders = res["next"], res["hold"], res["orders"]
    if res.get("problem"):
        return {**out, "strong": ["stale", f"The evening job could not finish: {str(res['problem'])[:200]}. It tries again by itself; nothing is booked on old prices."]}
    if not res["running"]:
        return {**out, "strong": ["waiting", f"The first list is made after the close of {_day(nxt['list'])}; the first purchases are booked at the average prices of {_day(nxt['trade'])}. "
                                             "Nothing before that is traded or filled in later."]}
    buys, sells = sum(o["side"] == "BUY" for o in orders), sum(o["side"] == "SELL" for o in orders)
    ready = f"New list: {buys} purchase{'' if buys == 1 else 's'} and {sells} sale{'' if sells == 1 else 's'} are booked at the average prices of {_day(nxt['trade'])}." if orders else ""
    if not held:
        return {**out, "strong": ["armed", ready] if orders else ["running", f"No share is held: the money waits in cash. Next list after the close of {_day(nxt['list'])}."]}
    v = res["value"][-1][1]
    words = f"Holds {len(held)} share{'' if len(held) == 1 else 's'}; the account is worth {_rs(v)} at the close of {_day(res['day'])}."
    return {**out, "strong": ["in trade", f"{words} {ready or 'Next list after the close of ' + _day(nxt['list']) + '.'}"]}


def state(sig: dict, now: datetime) -> tuple[str, str]:
    if not sig.get("strong"):
        return "waiting", "The evening job's first result is not here yet."
    if now.timestamp() > sig["until"]:
        return "stale", f"The evening job has brought nothing new since {sig['last']}: no later day of this account is known here yet."
    return sig["strong"][0], sig["strong"][1]


# ---------------------------------------------------------------- the page's part of the status
def page(res: dict, equity: float | None = None) -> dict:
    """What the tab shows, in whole rupees where that is exact enough. equity: the account's money in the desk's ledger; the page says so if the two ever differ (a trade
    recorded there is never changed, while the job may learn of a dividend later)."""
    n = lambda x, d=0: None if x is None else round(x, d) if d else int(round(x))
    pc = lambda x: None if x is None else round(100 * x, 2)
    L, last = res["list"], res["value"][-1][1]
    off = None if equity is None or abs(equity - last) <= 1 else n(equity - last)
    return {
        "day": res["day"], "start": res["start"], "first": res["first"], "running": res["running"], "sessions": res["sessions"], "money": n(res["money"]),
        "checked": res["checked"], "problem": res.get("problem"), "next": res["next"], "cash": n(res["cash"]), "costs": n(res["costs"]), "board_off": off,
        "value": [[v[0], n(v[1]), n(v[3]), n(v[4]), n(v[2])] for v in res["value"]],                                       # day, account, NIFTY 500, NIFTY 50, cash
        "final": L["final"],
        "list": [{"name": r["name"], "company": r["company"], "close": n(r["close"], 2), "score": pc(r["score"]), "above": pc(r["above"]), "month": pc(r["last"]),
                  "traded": n(r["traded"]), "cap": n(r["cap"]), "flag": r["flag"], "have": r["have"]} for r in L["rows"]],
        "orders": [{"name": o["name"], "company": o["company"], "side": o["side"], "n": o["n"], "price": n(o["price"], 2), "why": o["why"]} for o in res["orders"]],
        "hold": [{"name": h["name"], "company": h["company"], "n": h["n"], "since": h["since"], "avg": n(h["avg"], 2), "price": n(h["price"], 2), "paid": n(h["paid"]),
                  "got": n(h["got"]), "value": n(h["value"]), "profit": n(h["profit"]), "pct": pc(h["pct"]), "place": h["place"], "waits": h["waits"]} for h in res["hold"]],
        "done": [{"name": e["name"], "since": e["since"], "day": e["day"], "days": e["days"], "paid": n(e["paid"]), "got": n(e["got"]), "profit": n(e["profit"]),
                  "pct": pc(e["pct"])} for e in res["done"]][-200:],
        "done_all": [len(res["done"]), sum(e["profit"] > 0 for e in res["done"]), n(sum(e["profit"] for e in res["done"]))],                    # how many, with a profit, together
        "months": [{"month": m["month"], "value": n(m["value"]), "profit": n(m["profit"]), "pct": pc(m["pct"]), "index": pc(m["index"]), "open": m["open"]} for m in res["months"]],
        "trades": [[e["day"], e["side"], e["name"], e["n"], n(e["price"], 2), n(e["amount"]), n(e["cost"]), e["why"]] for e in res["trades"]][-200:],
        "trades_all": len(res["trades"]),
        "notes": [[e["day"], e["name"], e["text"], e["before"], e["after"], n(e["cash"])] for e in res["notes"] if e["cash"] or e["before"] != e["after"]][-100:],
        "warn": res["warn"],
    }
