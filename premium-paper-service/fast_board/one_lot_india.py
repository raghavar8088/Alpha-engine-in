"""The Options & F&O trades of the Indian Market tab at ONE LOT, without leverage (1 Jan 2027, the owner's ask: the tab "Indian Market 1 Lot").

`records` turns the desk's records into ones one_lot.py can add up: one a trade, as the page shows it, its money already in rupees for one lot
(65 of NIFTY, 30 of BANKNIFTY). Two things differ from Delta:

    brokerage   Rs 20 an order whatever its size, so a trade of 100 lots pays about the same as one of 1 lot, and its costs divided by 100 would be far too
                small. A trade taken at one lot keeps its own recorded costs; a bigger one pays its share of them where that is
                one lot's brokerage and taxes (the studies that booked them on every lot), and one lot's own brokerage and taxes where it is less.
    legs        the legs of one combination opened together keep their proportion: 2 and 4 lots become 1 and 2, 10 and 10 become 1 and 1

An index strategy is shown on the real option its signal bought: that record ("_IXO"), not the index one (asOption.ts)."""
import re
from math import gcd

import pack

MKT = "IN_OPT"                                       # one lot = 1 of it: the money is worked out here
FLAT = 2 * 20 * 1.18                                 # in and out, Rs 20 each, with 18% GST
BUY, SELL = 0.000445, 0.001915                       # exchange and SEBI charges with GST on both; stamp duty on the buy, STT on the sale
SOLD = 20.0                                          # a sold option without a margin of its own: the desk's rule, 20 times its premium (catalog.NIFTY_OPTS)
FIELDS = {"qty": 1, "paper_qty": 1, "margin_inr": 1, "setup": 1}
LEG = re.compile(r"\bleg \d+ of \d+$")


def lot_size(mkt):
    return 30 if mkt.startswith("BANKNIFTY") else 65


def lots_of(t, size):
    return max(1, round((t.get("qty") or t.get("paper_qty") or size) / size))


def priced(t, mkt, lots, mine, blocked):
    """The record with its money for `mine` lots instead of its `lots`. `blocked`: what it states it blocks, None when it states nothing."""
    q, unit, side = mine * lot_size(mkt), t.get("unit") or 0.0, t["side"]
    gross = (t.get("r_gross") or 0.0) * unit * q
    cost = gross - (t.get("r_net") or 0.0) * unit * q
    if lots != mine:
        first, last = t["entry"] * q, max(t["entry"] * q + side * gross, 0.0)
        bought, sold = (first, last) if side > 0 else (last, first)
        own = FLAT + BUY * bought + SELL * sold
        cost = own if cost < 0.95 * own else cost
    margin = blocked * mine / lots if blocked is not None else t["entry"] * q * (1.0 if side > 0 else SOLD)
    return {**t, "shown": mkt, "mkt": MKT, "unit": 1.0, "r_gross": gross, "r_net": gross - cost, "margin_unit": margin, "lots": mine}


def records(trades, as_option):
    out, together, day = [], {}, {}
    for t in trades:
        mkt = pack.shown_mkt(t["mkt"], as_option)
        if mkt is None or t.get("skip"):
            continue
        lots = lots_of(t, lot_size(mkt))
        out.append((t, mkt, lots))
        d = (t["acct"], mkt, t["date"])
        day[d] = day.get(d, 0.0) + (t.get("margin_inr") or 0.0)
        if LEG.search(t.get("setup") or ""):
            k = (t["acct"], mkt, t["entry_t"])
            together[k] = gcd(together.get(k, 0), lots)
    for t, mkt, lots in out:
        k = (t["acct"], mkt, t["entry_t"])
        # a leg that blocks nothing stands on another leg of its day; when none of them states anything, nothing was recorded
        blocked = t.get("margin_inr") if day[t["acct"], mkt, t["date"]] else None
        yield priced(t, mkt, lots, lots // together[k] if k in together and LEG.search(t.get("setup") or "") else 1, blocked)
