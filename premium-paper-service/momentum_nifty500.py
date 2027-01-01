"""Momentum in the NIFTY 500 on the paper desk: the five strategies of one YouTube video (1 Jan 2027, the owner: "extract the strategies properly and backtest it",
then "yes, put all four strategies on paper").

Five accounts of Rs 10 lakh. After the close of the last session of every month a list out of NSE's official NIFTY 500, traded on the next session at NSE's average
price of that day; every share on a list gets the same part of the account:
    M500-01  RSI only             every share with a monthly RSI above 70, kept while it is 60 or more
    M500-02  strongest 10         the ten with the biggest average gain over 2 weeks, 1, 3 and 6 months
    M500-03  strongest 10 + RSI   the ten strongest among the shares that pass the RSI rule
    M500-04  full system          the same, and the close at most 10% under the 52-week high
    M500-05  held longer          bought as in M500-04, kept until the RSI is under 60
Delivery only, nothing borrowed, no stop-loss; 0.25% costs a side and Rs 16 a company sold.

The work is not done here. An evening job of its own (/data/premium/momentum5, momentum5_job/) reads NSE's official end-of-day files, makes the lists, books the
accounts and writes result.json. This module only turns that file into the ledger's trades, the rows' status and the page's part: one small file, no network, no order.

In the test on 2017 to 2026 (real NIFTY 500 of every month, costs taken off) the five made +17.7% to +21.3% a year and NIFTY 500 with dividends +14.2%; the deepest
falls were 34% to 64%. The rules were made with these years in view, so NONE is proven. They were written down and sealed before the first purchase (RULES.md beside the
job): never change them because of paper results. First judgement: 31 December 2027.
"""

from __future__ import annotations

import json
from pathlib import Path

from strongest_shares import _day, _rs, _t, signature, state  # noqa: F401 - the same words, clock and fingerprint as the 20 strongest shares

SOURCE, MARKET = "momentum_nifty500", "N500M"


def folder(data) -> Path:
    return Path(data) / "momentum5"


def read(data) -> dict | None:
    """The evening job's last result; None before its first run."""
    p = folder(data) / "result.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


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
    """Every holding period of this account since its start: those that ended, and what it holds, valued at the last close."""
    a = res["accounts"][acct]
    lists = {e["trade"]: e for e in a["listed"]}
    return ([_doc(acct, k, x, False, res["day"], lists) for k, x in enumerate(a["done"])]
            + [_doc(acct, len(a["done"]) + k, x, True, res["day"], lists) for k, x in enumerate(a["hold"])])


# ---------------------------------------------------------------- the row's status
def signal(res: dict, acct: str) -> dict:
    """The status row, [state, words]. until: when a newer result should be here at the latest (the noon after the next session)."""
    a, out = res["accounts"][acct], {"last": _day(res["day"]), "until": _t(res["follow"], "12:00") + 86_400}
    due, held = a["due"], a["hold"]
    say = lambda st, words: {**out, "strong": [st, words]}              # the key strongest_shares.state reads
    if res.get("problem"):
        return say("stale", f"The evening job could not finish: {str(res['problem'])[:200]}. It tries again by itself; nothing is booked on old prices.")
    n = {s: sum(o["side"] == s for o in a["orders"]) for s in ("BUY", "SELL")}
    many = lambda k, w: f"{k} {w}{'' if k == 1 else 's'}"
    if not a["running"]:
        return say("armed" if n["BUY"] else "waiting", f"The first list, of {_day(res['list0'])}, is ready: {many(n['BUY'], 'share')} {'is' if n['BUY'] == 1 else 'are'} bought at the average prices of {_day(res['first'])}. "
                                                       "Nothing before that is traded or filled in later.")
    ready = f"New list: {many(n['BUY'], 'purchase')} and {many(n['SELL'], 'sale')} are booked at the average prices of {_day(due['trade'])}." if due and (n["BUY"] or n["SELL"]) else \
            f"The new list changes nothing. Next list after the close of {_day(res['next']['list'])}." if due else f"Next list after the close of {_day(res['next']['list'])}."
    if not held:
        return say("armed", ready) if due and n["BUY"] else say("running", f"No share is held: the money waits in cash. {ready}")
    return say("in trade", f"Holds {many(len(held), 'share')}; the account is worth {_rs(a['value'][-1][1])} at the close of {_day(res['day'])}. {ready}")


# ---------------------------------------------------------------- the page's part of the status
def page(res: dict, equity: dict) -> dict:
    """What the tab shows, in whole rupees where that is exact enough, as short rows: the account with the RSI rule alone may hold more than a hundred shares.
    equity: each account's money in the desk's ledger; the page says so if it ever differs (a trade recorded there is never changed, while the job may learn of a
    dividend later)."""
    n = lambda x, d=0: None if x is None else round(x, d) if d else int(round(x))
    pc = lambda x: None if x is None else round(100 * x, 2)
    names, out = {}, {}
    for i, a in res["accounts"].items():
        for e in (*a["list"], *a["orders"], *a["hold"]):
            names[e["name"]] = e["company"]
        last, have = a["value"][-1][1], equity.get(i)
        skipped = [x for x in a["notes"] if x["note"].startswith("not bought: ")]
        newest = max((x["day"] for x in skipped), default=None)
        out[i] = {
            "rule": a["rule"], "places": a["places"], "running": a["running"], "final": a["final"], "due": a["due"], "cash": n(a["cash"]), "costs": n(a["costs"]),
            "off": None if have is None or abs(have - last) <= 1 else n(have - last),
            "value": [n(v) for _d, v, _c in a["value"]], "idle": [n(c) for _d, _v, c in a["value"]],                          # the account and its cash, one number for each of `days`
            "list": [[r["name"], n(r["rsi"], 1), pc(r["strength"]), pc(r["high"]), n(r["close"], 2), int(r["have"])] for r in a["list"]],
            "orders": [[o["side"], o["name"], o["n"], n(o["price"], 2), o["why"]] for o in a["orders"]],
            "hold": [[h["name"], h["n"], h["since"], n(h["avg"], 2), n(h["price"], 2), n(h["paid"]), n(h["got"]), n(h["value"]), n(h["profit"]), pc(h["pct"]), h["place"],
                      n(h["rsi"], 1), int(h["waits"])] for h in a["hold"]],
            "months": [[m["month"], n(m["value"]), n(m["profit"]), pc(m["pct"]), pc(m["index"]), int(m["open"])] for m in a["months"]],
            "done": [[e["name"], e["since"], e["day"], e["days"], n(e["paid"]), n(e["got"]), n(e["profit"]), pc(e["pct"])] for e in a["done"]][-80:],
            "done_all": [len(a["done"]), sum(e["profit"] > 0 for e in a["done"]), n(sum(e["profit"] for e in a["done"]))],              # how many, with a profit, together
            "trades": [[e["day"], e["side"], e["name"], e["n"], n(e["price"], 2), n(e["amount"]), n(e["cost"]), e["why"]] for e in a["trades"]][-120:],
            "trades_all": len(a["trades"]),
            "notes": [[e["day"], e["name"], e["text"], e["before"], e["after"], n(e["cash"])] for e in a["notes"] if e["cash"] or e["before"] != e["after"]][-40:],
            "skipped": [[x["day"], x["name"], x["note"][12:]] for x in skipped if x["day"] == newest],                       # on the list of the last trading day, but not bought
        }
    return {"day": res["day"], "start": res["start"], "first": res["first"], "list0": res["list0"], "sessions": res["sessions"], "money": n(res["money"]), "checked": res["checked"],
            "problem": res.get("problem"), "next": res["next"], "members": res["members"], "warn": res["warn"], "days": [d for d, _v in res["index"]], "index": [n(v) for _d, v in res["index"]],
            "names": names, "accounts": out}
