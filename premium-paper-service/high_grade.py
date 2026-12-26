"""High Grade Strategies on the paper desk (26 Dec 2026, the owner: "add these 10 strategies for the paper trading in the Premium Strategies module, name
this set of strategies as the High Grade Strategies").

Each account is one sum of Rs 10 lakh that 40 rule settings of 36 kinds of NSE share strategies use in order of priority: a rule met at a day's close buys at
the next session, delivery only, 0.25% costs a side, at most 63 trading days, up to the whole account in one share. The work is not done here: an evening job
of its own (/data/premium/high_grade, svc/job.py) reads NSE's official day files, moves the ten accounts on by the new day and writes result.json. This module
only turns that file into the ledger's trades, the rows' status and the next session's orders for the page. It reads one small file: nothing heavy, no order.

The ten were the best of about 70 lakh versions tried on January 2021 - 24 December 2026. The same way of choosing lost money in 2024, 2025 and 2026 on years
it had not seen, and ten earlier winners made +0.4% in 2018. NOT proven: only the trades from the start on test them. Never re-tune them on paper results.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
MARKET = "NSED"
# in the order of the owner's table: the last round (735) of the search
VERSIONS = {"HG-01": "MX30B-R735-116", "HG-02": "MX54B-R735-102", "HG-03": "MX24B-R733-001", "HG-04": "MX35B-R735-084", "HG-05": "MX47B-R735-117",
            "HG-06": "MX61B-R735-012", "HG-07": "MX42B-R735-082", "HG-08": "MX61-R735-076", "HG-09": "MX17B-R732-326", "HG-10": "MX29B-R735-488"}
NAMES = {
    "SW03": "Short pullback", "SW15": "Volume thrust", "SW17": "High tight flag", "SW24": "Upper circuit", "SW29": "Month turn", "SW30": "Many-factor ranking",
    "SW35": "Market turn", "SW37": "Breakout retest", "SW38": "Strong finish", "SW39": "First up day", "SW42": "Strong share opens far down",
    "SW44": "Up while NIFTY is down", "SW46": "Narrow or inside day breakout", "SW47": "5-day fall in a strong share", "SW53": "Rising while NIFTY falls",
    "SW54": "Two-day reversal", "SW55": "Fast riser", "SW56": "Delivery surge on an up day", "SW59": "Weak close in a strong share",
    "SW60": "Heavy-volume fall in a strong share", "SW61": "Strong share far under its average", "SW64": "Strong share opens far up", "SW66": "Long lower wick in a strong share",
    "SW69": "Waiting order above the high", "SW70": "RSI crosses up", "SW76": "Huge volume, small move in a strong share", "SW77": "New listing after a dip",
    "SW84": "Strong day right after a new high", "SW85": "Gap over the old high", "SW86": "All-time high after a long wait", "SW89": "Three days of heavy volume",
    "SW90": "Two strong days in a row", "SW91": "Rides the upper band", "SW93": "Leader of a weak group", "SW94": "New high in a weak market", "SW99": "Inside week broken",
    "SW100": "Gap up after a falling week in a strong share", "SW101": "Gap over yesterday's high that holds", "SW102": "Heaviest day of months, up"}


def folder(data) -> Path:
    return Path(data) / "high_grade"


def signature(data) -> str | None:
    """Changes when the evening job has written a new result, or could not finish."""
    out = []
    for n in ("result.json", "error.json"):
        p = folder(data) / n
        out.append(f"{p.stat().st_mtime_ns}|{p.stat().st_size}" if p.exists() else "-")
    return None if out[0] == "-" else "|".join(out)


def read(data) -> dict:
    res = json.loads((folder(data) / "result.json").read_text(encoding="utf-8"))
    missing = [v for v in VERSIONS.values() if v not in res["accounts"]]
    if missing:
        raise ValueError(f"accounts missing in the evening job's result: {missing[:3]}")
    err = folder(data) / "error.json"
    res["error"] = json.loads(err.read_text(encoding="utf-8")) if err.exists() else None
    return res


def _t(day: str, hhmm: str) -> int:
    return int(datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=IST).timestamp())


def _doc(acct: str, x: dict, is_open: bool, last_day: str) -> dict:
    """One trade in the ledger's shape: the ledger's P&L, quantity x r_net x unit, is the account's own rupees."""
    entry, q0, unit, half = x["buy_price"], x["shares0"] if is_open else x["shares"], x["risk"], x["half"]
    out = x["close"] if is_open else x["sell_price"]
    got = out if half is None else (half + out) / 2                           # half was sold at the first target
    bought, sold = (x["bought"], None) if is_open else (x["buy"], x["sell"])
    why = "open" if is_open else x["why"] or "exit rule"
    if half is not None:
        why = f"half sold at Rs {half:,.2f}" + ("" if is_open else f", the rest: {why}")
    # what daily prices do not tell is the time inside the day: an order that waited for its price counts as filled at the close
    in_t = _t(bought, "09:15" if x["at_open"] else "15:30")
    out_t = None if is_open else max(in_t, _t(sold, "09:15" if "at the next open" in x["why"] or "sold at the open" in x["why"] else "15:30"))
    gross, net = (got - entry) / unit, x["rs"] / (q0 * unit)
    return {"_id": f"{acct}|{MARKET}|{int(x['lot'])}", "acct": acct, "book": f"{acct}|{MARKET}", "mkt": MARKET, "sym": x["stock"], "variant": "swing",
            "setup": f"{NAMES.get(x['strategy'], x['strategy'])} ({x['strategy']})", "side": 1, "date": bought, "entry_t": in_t, "exit_t": out_t,
            "exit_date": last_day if is_open else sold, "entry": entry, "stop": x["stop"] or None, "target": x.get("target") if is_open else None,
            "exit": got, "reason": why, "unit": unit, "r_net": net, "r_gross": gross, "cost_r": gross - net, "open": is_open, "last": out, "rank": int(x["lot"]),
            "fixed_qty": q0}


def documents(res: dict, acct: str) -> list[dict]:
    """Every trade of one account since its start: those that ended, and what it holds, valued at the last close."""
    a = res["accounts"][VERSIONS[acct]]
    return [_doc(acct, x, False, res["last"]) for x in a["trades"]] + [_doc(acct, x, True, res["last"]) for x in a["holdings"]]


def _day(d: str) -> str:
    return datetime.fromisoformat(d).strftime("%a %d %b").replace(" 0", " ")


def _orders(a: dict) -> list[dict]:
    """The next session's orders the account has a place and the money for, in the order they are tried. The account's own rules (engine.run) leave out an
    order below 2% of the money, and the others only show what was met while everything is invested."""
    return [x for x in a["buys"] if a["places"] > 0 and x["shares"] >= 1 and x["rupees"] >= .02 * a["value"]]


def _hold(x: dict) -> dict:
    return {"stock": x["stock"], "strategy": x["strategy"], "name": NAMES.get(x["strategy"], x["strategy"]), "bought": x["bought"], "price": round(x["buy_price"], 2),
            "shares": round(x["shares"], 2), "close": round(x["close"], 2), "value": round(x["value"]), "rs": round(x["rs"]), "days": x["days"], "longest": x["longest"], "todo": x["todo"]}


def page(res: dict) -> dict:
    """What the page shows beside the ledger: the money, the shares held and the orders of the next session, per account. The accounts share most of their
    orders, so each one is written once ("orders") and an account names them by number, with the shares it would buy."""
    acc, lines, at = {}, [], {}
    for i, v in VERSIONS.items():
        a, mine = res["accounts"][v], []
        for x in _orders(a):
            row = [x["stock"], x["strategy"], x["how"], round(x["price"], 2), round(x["close"], 2), round(x["stop"], 2) or None, int(bool(x["stop_close"])), x["longest"], x.get("split")]
            k = json.dumps(row)
            if k not in at:
                at[k] = len(lines)
                lines.append(row)
            mine.append([at[k], int(x["shares"])])
        acc[i] = {"value": round(a["value"]), "cash": round(a["cash"]), "orders": mine, "holds": [_hold(x) for x in a["holdings"]]}
    names = {k: NAMES.get(k, k) for k in sorted({x[1] for x in lines} | {h["strategy"] for a in acc.values() for h in a["holds"]})}
    return {"last": res["last"], "next": res["next"], "shares": res["stocks"], "eligible": res["eligible"], "error": (res.get("error") or {}).get("error"),
            "order_fields": ["share", "strategy", "how", "price", "last_close", "stop", "stop_at_close", "longest", "split"], "orders": lines, "names": names, "accounts": acc}


def signal(res: dict, acct: str) -> dict:
    """The account's status row, [state, words], from its own evening job. until: when the next result should be here (the noon after the next session)."""
    a, e = res["accounts"][VERSIONS[acct]], res.get("error")
    out, mine, held = {"last": _day(res["last"]), "until": _t(res["next"], "12:00") + 86_400}, _orders(a), a["holdings"]
    late = f"The evening job could not finish on {_day(e['at'][:10])}: {e['error'][:160]}. It tries again by itself; nothing is traded on old prices." if e else ""
    if held:
        x = held[0]
        more = f" and {len(held) - 1} more" if len(held) > 1 else ""
        words = f"Holds {x['stock']}{more}, bought on {_day(x['bought'])} at Rs {x['buy_price']:.2f}; Rs {x['close']:.2f} at the close of {_day(res['last'])}."
        if mine:
            words += f" {len(mine)} order{'s' if len(mine) > 1 else ''} ready for {_day(res['next'])} with the free money."
        return {**out, "hg": ["in trade", f"{words} {late}".strip()]}
    if e:
        return {**out, "hg": ["stale", late]}
    if not mine:
        return {**out, "hg": ["running", f"No order for {_day(res['next'])}: none of its rules was met at the close of {_day(res['last'])}."]}
    x = mine[0]
    return {**out, "hg": ["armed", f"{len(mine)} order{'s' if len(mine) > 1 else ''} ready for {_day(res['next'])}, tried in turn until the money is used. The first: {x['stock']}, {x['how']}."]}
