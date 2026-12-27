"""The account against the app's records, over time and with evidence (5 Dec 2026).

The owner: "do not assume the reason for a mismatch solely from the net quantity difference; examine the exchange
order history, execution fills and application records; if the exact cause cannot be established, display
Unresolved - insufficient evidence".

HOW. Delta nets each product into one position, so the account (the sum of every fill) and the app (the sum of every
desk's open live trades) can only be compared as nets. Every change of their difference (the gap = Delta - app) has a
cause that the data shows:
- a fill of an order this app did not send (no "p5" client id): its source and address are on Delta's order record;
- a fill of this app's safety stop or of a page fix (close unmanaged / match), which no trade owns;
- a trade's own fills that differ from its record (a size, a second exit: a duplicate or a missing fill);
- a trade the app opened or closed with no fill on Delta (booked closed here, closed outside, or a record without a
  fill: a database sync failure);
- an option's fill or expiry that its desk's record and Delta do not both have (options.py; an expiry both have is no
  cause: Delta settles the contract and the desk books it).
A trade's own entry and exit fills (matched by its client order ids) move the account and the app together, so they
never change the gap. The gap now is known exactly (Delta's positions against the open trades); walking the causes
back from now gives the gap at every moment of the available history, when each mismatch started and ended, and
which orders explain it. A gap with no cause in the data is reported as unresolved.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from decimal import Decimal

from app.services.delta_tracker import core, options
from app.services.delta_tracker.core import (CIDS, EXIT_ROLES, ZERO, dec, dz, fl, ist_text, now, sgn)

logger = logging.getLogger("delta_tracker")

SETTLE_S = 60.0                 # a gap that lasts less than this is timing (fills against records), not a mismatch
PRICE_TOL = Decimal("0.0000001")
FEE_TOL = Decimal("0.000005")
PNL_TOL = Decimal("0.0001")
OUTSIDE_DAYS = 30               # outside orders listed this far back
UNCONFIRMED_S = 120.0

FILL_FIELDS = {"_id": 1, "us": 1, "at": 1, "product": 1, "side": 1, "size": 1, "signed": 1, "price": 1, "fee": 1,
               "fee_ex_gst": 1, "order_id": 1, "cid": 1, "cid24": 1, "app": 1, "linked": 1, "order_missing": 1,
               "pos_after": 1, "o_src": 1, "o_ip": 1, "o_osrc": 1, "o_type": 1, "o_stype": 1, "o_reduce": 1, "role": 1,
               "src": 1, "mark": 1, "otype": 1, "cv": 1, "liq_after": 1, "osize": 1, "ounfilled": 1, "fill_type": 1}
TRADE_FIELDS = {"_id": 1, "acct": 1, "mkt": 1, "name": 1, "product": 1, "side": 1, "contracts": 1, "status": 1, "fill": 1,
                "opened_at": 1, "created_at": 1, "updated_at": 1, "closed_at": 1, "close_reason": 1, "exit_price": 1,
                "exit_fee": 1, "entry_fee": 1, "fees": 1, "pnl_usd": 1, "r": 1, "exit_basis": 1, "plan": 1, "legs": 1,
                "reason": 1, "entry_order": 1, "orders": 1, "paper_entry": 1, "paper_entry_t": 1, "stop": 1,
                "target": 1, "day_closed": 1, "late_s": 1, "extra_pnl": 1, "booked_here": 1, "unrealised_usd": 1,
                "setup": 1, "mode": 1}
LOT_FIX_COLL = "live_lot1_fix"  # 9 Dec 2026: what each trade rewritten at one lot really held (as_traded)


async def load(database, since: float | None = None) -> dict:
    """Copied fills (oldest first) and every desk's live trades (records only: mode live), each as it was traded; the
    options desks' legs after them."""
    q = {"at": {"$gte": since}} if since else {}
    fills = [f async for f in database.dtk_fills.find(q, FILL_FIELDS).sort("us", 1)]
    trades = []
    for k, d in core.desks().items():
        mine = set()
        async for t in getattr(database, d.trades_coll).find({"mode": "live"}, TRADE_FIELDS):
            t["desk"] = k
            trades.append(t)
            mine.add(t["_id"])
        for t in await core.deleted_trades(database, k):      # 25 Dec 2026: Delta's fills of them are still there
            if t["_id"] not in mine:                          # (marked `deleted`: joined like any other, shown nowhere)
                t["desk"] = k
                trades.append(t)
    await as_traded(database, trades)
    trades += options.rows(await options.copies(database))
    return {"fills": fills, "trades": trades}


async def as_traded(database, trades: list[dict]) -> int:
    """9 Dec 2026, the owner: every real trade recorded at ONE lot. The trades that held more contracts were rewritten
    in the desks' records as one-contract trades (contracts, fees, P&L and plan divided by their size), and what each
    really held was kept in live_lot1_fix ({coll, trade_id, orig}). This tracker compares the records with Delta's own
    fills, so it reads each of those trades as it was traded, while the desks' pages show the one-lot record. Returns
    how many trades were read back; never raises (a failed read leaves the records as they are)."""
    try:
        fixes = {(f.get("coll"), str(f.get("trade_id"))): f.get("orig") or {}
                 async for f in getattr(database, LOT_FIX_COLL).find({}, {"coll": 1, "trade_id": 1, "orig": 1})}
    except Exception as exc:                          # noqa: BLE001 - a view of the records as they are, never a failure
        logger.warning("delta tracker: the one-lot originals (%s) could not be read: %s", LOT_FIX_COLL, exc)
        return 0
    if not fixes:
        return 0
    colls = {k: d.trades_coll for k, d in core.desks().items()}
    n = 0
    for t in trades:
        o = fixes.get((colls.get(t.get("desk")), str(t.get("_id"))))
        if o:
            t.update({k: v for k, v in o.items() if k in TRADE_FIELDS})
            n += 1
    return n


def fill_kind(f: dict) -> dict:
    """Who a fill belongs to: this app's trade (desk, trade, role), its safety stop, a page fix, an outside order,
    Delta itself (an option settled at its expiry: no order), or not known yet (its order not read) / not known at all
    (Delta no longer serves its order)."""
    if f.get("fill_type") == "settlement":
        return dict(options.SETTLE_ROLE)
    if f.get("order_missing"):
        return {"kind": "unattributed", "role": None, "desk": None, "trade_id": None}
    if not f.get("linked"):
        return {"kind": "unlinked", "role": None, "desk": None, "trade_id": None}
    return CIDS.who(f.get("cid"), f.get("side"))


def _vwap(fs: list[dict]) -> Decimal | None:
    n = sum((abs(Decimal(f["signed"])) for f in fs), ZERO)
    if not n:
        return None
    return sum((abs(Decimal(f["signed"])) * dz(f["price"]) for f in fs), ZERO) / n


def _gst(fs: list[dict]) -> Decimal | None:
    if not fs or any(f.get("fee_ex_gst") is None for f in fs):
        return None
    return sum((dz(f["fee"]) - dz(f["fee_ex_gst"]) for f in fs), ZERO)


OUTSIDE_CLOSE_WORDS = ("outside this app", "closed on delta")


def join(fills: list[dict], trades: list[dict], cv: dict) -> dict:
    """Every live trade with its own fills (by client order id), and every fill classified. Pure."""
    by24: dict[str, list] = defaultdict(list)
    legs, ended = defaultdict(list), defaultdict(list)       # an option leg's fills; each expired contract's settlement
    kinds = []
    for f in fills:
        k = fill_kind(f)
        kinds.append(k)
        if k.get("opt"):
            legs[(k["desk"], k["trade_id"])].append((f, k))
        elif k["kind"] == "settlement":
            ended[f["product"]].append((f, k))
        elif k["kind"] == "app" and f.get("cid24"):
            by24[f["cid24"]].append((f, k))
    first_fill_at = fills[0]["at"] if fills else None
    per = {}
    for t in trades:
        d = core.desks().get(t["desk"])
        if d is None:
            continue
        base = core.cid_base(d.cid_salt, t["_id"])
        own = [(f, k) for f, k in by24.get(base[:24], []) if k.get("trade_id") == str(t["_id"]) and k.get("desk") == t["desk"]]
        entry = [f for f, k in own if k["role"] == "entry"]
        exits = [f for f, k in own if k["role"] in EXIT_ROLES]
        offsets = [f for f, k in own if k["role"] == "offset"]
        q = int(t["side"]) * int(t.get("contracts") or 0)
        E = sum(f["signed"] for f in entry)
        X = sum(f["signed"] for f in exits) + sum(f["signed"] for f in offsets)
        closed = t.get("status") == "closed"
        entered = t.get("fill") is not None and bool(t.get("opened_at") or entry)
        reason = str(t.get("close_reason") or "")
        how = "open" if not closed else "own order" if exits else (
            "booked here" if t.get("booked_here") or "booked" in reason.lower() else
            "outside" if any(w in reason.lower() for w in OUTSIDE_CLOSE_WORDS) else
            "safety stop" if "safety stop" in reason.lower() else "no fill read")
        cvv = cv.get(t.get("product"))
        e_px, x_px = _vwap(entry), _vwap(exits)
        own_fills = [f for f, _k in own]
        own_fee = sum((dz(f["fee"]) for f in own_fills), ZERO)
        flat = closed and bool(entry) and bool(exits) and E + X == 0
        gross = None
        if flat and cvv is not None:              # its own fills open and close it: their cash is its gross P&L
            gross = -sum((Decimal(f["signed"]) * dz(f["price"]) for f in own_fills), ZERO) * cvv
        per[(t["desk"], str(t["_id"]))] = {
            "t": t, "q": q, "own": own, "entry": entry, "exits": exits, "offsets": offsets, "E": E, "X": X,
            "entered": entered, "closed": closed, "how": how,
            "t_open": entry[0]["at"] if entry else (float(t.get("opened_at") or 0) or None),
            "t_close": (max(f["at"] for f in exits) if exits else (float(t.get("closed_at") or 0) or None)) if closed else None,
            "entry_px": e_px, "exit_px": x_px, "fees": own_fee, "gst": _gst(own_fills),
            "entry_fee": sum((dz(f["fee"]) for f in entry), ZERO),
            "exit_fee": sum((dz(f["fee"]) for f in exits + offsets), ZERO),
            "gross": gross, "net": None if gross is None else gross - own_fee,
            "confirmed": bool(flat and E == q), "first_fill_at": first_fill_at}
    opt, left = options.join_legs([t for t in trades if t.get("opt")], legs, ended, cv, first_fill_at,
                                  fills[-1]["at"] if fills else None)
    per.update(opt)
    return {"per": per, "kinds": kinds, "fills": fills, "settle_left": left}


def unowned(j: dict, f: dict) -> int:
    """What a settlement fill closed that no option leg here held (0: every contract of it was this app's)."""
    return int((j.get("settle_left") or {}).get(f["_id"], f["signed"]))


# ── the gap over time ────────────────────────────────────────────────────────────────────────────────────────────


def steps(j: dict) -> dict[str, list[dict]]:
    """Every change of the gap (Delta - app), per product, oldest first, each with its cause."""
    out: dict[str, list[dict]] = defaultdict(list)
    fills, kinds = j["fills"], j["kinds"]
    first = fills[0]["at"] if fills else None
    for f, k in zip(fills, kinds):
        if k["kind"] == "app":
            continue                                  # a trade's own fill: accounted for with its trade below
        n = unowned(j, f) if k["kind"] == "settlement" else f["signed"]
        if n:                                         # an expiry: only what no option leg here held
            out[f["product"]].append({"at": f["at"], "delta": n, "cause": k["kind"], "fill": f, "who": k})
    for (desk, tid), x in j["per"].items():
        t, q = x["t"], x["q"]
        sym = t.get("product")
        if x.get("opt"):
            for g in x["gaps"]:
                out[sym].append({"at": g["at"], "delta": g["delta"], "cause": g["cause"], "trade": t, "desk": desk})
            continue
        if not x["entered"] or not q:
            if x["entry"]:                            # fills on a trade recorded as never entered (skipped / error)
                out[sym].append({"at": x["entry"][0]["at"], "delta": x["E"], "cause": "fill_on_unentered_trade",
                                 "trade": t, "desk": desk})
            continue
        if x["entry"]:
            if x["E"] != q:
                out[sym].append({"at": x["entry"][0]["at"], "delta": x["E"] - q, "cause": "entry_size_differs",
                                 "trade": t, "desk": desk})
        elif first is not None and x["t_open"] and x["t_open"] >= first:
            out[sym].append({"at": x["t_open"], "delta": -q, "cause": "open_without_fill", "trade": t, "desk": desk})
        if x["closed"]:
            if x["exits"]:
                if x["X"] != -q:
                    out[sym].append({"at": x["t_close"], "delta": x["X"] + q, "cause": "exit_size_differs",
                                     "trade": t, "desk": desk})
            elif x["t_close"] and (first is None or x["t_close"] >= first):
                cause = {"booked here": "booked_no_order", "outside": "closed_outside_record",
                         "safety stop": "closed_by_safety"}.get(x["how"], "closed_without_fill")
                out[sym].append({"at": x["t_close"], "delta": q, "cause": cause, "trade": t, "desk": desk})
            elif x["offsets"]:
                pass
        elif x["exits"] or x["offsets"]:              # a leg filled; the record has not caught up (or never will)
            out[sym].append({"at": min(f["at"] for f in x["exits"] + x["offsets"]), "delta": x["X"],
                             "cause": "exit_fill_open_record", "trade": t, "desk": desk})
    for sym in out:
        out[sym].sort(key=lambda s: s["at"])
    return out


CAUSE_TEXT = {
    "outside": "an order not sent by this app",
    "safety": "this app's safety stop (it covers the whole position, no single trade)",
    "fix": "an order sent from the page's caution (close unmanaged or match)",
    "unknown_app": "an order with this app's id prefix that matches no trade",
    "unlinked": "a fill whose order Delta has not been read for yet",
    "unattributed": "a fill whose order Delta no longer serves",
    "fill_on_unentered_trade": "fills of a trade the app recorded as never entered (skipped or refused)",
    "entry_size_differs": "a trade's entry filled a different size than its record",
    "open_without_fill": "a trade recorded open with no entry fill on Delta",
    "exit_size_differs": "a trade's own exit fills differ from its size (a duplicate or missing exit)",
    "booked_no_order": "a trade booked closed here with no order (from the page)",
    "closed_outside_record": "a trade recorded as closed outside this app",
    "closed_by_safety": "a trade booked closed at the safety stop's fill",
    "closed_without_fill": "a trade recorded closed with no exit fill on Delta",
    "exit_fill_open_record": "a trade's own stop or target filled while its record is still open",
    **options.CAUSE_TEXT,
}


def episodes(prod_steps: list[dict], gap_now: int, at: float) -> tuple[list[dict], int]:
    """The mismatches of one product (gap != 0 for SETTLE_S or more), oldest first, anchored at the gap now; and the
    gap at the start of the available history (non-zero: it already existed, or a cause is missing from the data)."""
    g0 = gap_now - sum(s["delta"] for s in prod_steps)
    eps, cur, g = [], None, g0
    if g0:
        cur = {"start": None, "steps": [], "max": abs(g0), "from_before": True, "start_gap": g0}
    i = 0
    while i < len(prod_steps):
        t = prod_steps[i]["at"]
        group = []
        while i < len(prod_steps) and prod_steps[i]["at"] == t:
            group.append(prod_steps[i])
            i += 1
        before, g = g, g + sum(s["delta"] for s in group)
        if before == 0 and g != 0:
            cur = {"start": t, "steps": list(group), "max": abs(g), "from_before": False, "start_gap": 0}
        elif cur is not None:
            cur["steps"].extend(group)
            cur["max"] = max(cur["max"], abs(g))
            if g == 0:
                cur["end"] = t
                eps.append(cur)
                cur = None
    if cur is not None:
        cur["end"] = None
        eps.append(cur)
    keep = []
    for e in eps:
        dur = (e["end"] if e["end"] is not None else at) - (e["start"] if e["start"] is not None else at)
        if e["end"] is not None and e["start"] is not None and dur < SETTLE_S:
            continue
        e["duration_s"] = None if e["start"] is None else dur
        keep.append(e)
    return keep, g0


def _step_out(s: dict) -> dict:
    f, t = s.get("fill"), s.get("trade")
    who = s.get("who") or {}
    out = {"at": s["at"], "when": ist_text(s["at"]), "delta": s["delta"], "cause": s["cause"],
           "cause_text": CAUSE_TEXT.get(s["cause"], s["cause"])}
    if f is not None:
        out.update(fill_id=f["_id"], order_id=f.get("order_id"), side=f.get("side"), size=f.get("size"),
                   price=f.get("price"), cid=f.get("cid"),
                   source=core.source_text(f.get("o_src") or f.get("src"), f.get("o_ip"), f.get("o_osrc")),
                   role=who.get("role"))
    if t is not None and not t.get("deleted"):
        out.update(desk=s.get("desk"), trade_id=str(t["_id"]), strategy=t.get("acct"), side_trade=t.get("side"),
                   contracts=t.get("contracts"), close_reason=t.get("close_reason"))
    return out


AMBIGUOUS = frozenset({"unlinked", "unattributed", "unknown_app", "open_without_fill", "closed_without_fill"}) | \
    options.AMBIGUOUS


def explain(sym: str, ep: dict, gap: int, cv, mark, open_trades: list[dict], row_now: dict | None) -> dict:
    """What the data shows about one mismatch: its causes, how sure that is, and (while it lasts) what follows."""
    st = ep["steps"]
    by = defaultdict(int)
    for s in st:
        by[s["cause"]] += s["delta"]
    outside = [s for s in st if s["cause"] == "outside"]
    orders = {}
    for s in outside:
        f = s["fill"]
        o = orders.setdefault(f.get("order_id") or f["_id"], {
            "order_id": f.get("order_id"), "side": f.get("side"), "at": s["at"], "when": ist_text(s["at"]),
            "size": 0, "fills": 0, "price": f.get("price"), "order_type": f.get("o_type") or f.get("otype"),
            "source": core.source_text(f.get("o_src") or f.get("src"), f.get("o_ip"), f.get("o_osrc"))})
        o["size"] += f.get("size") or 0
        o["fills"] += 1
    srcs = sorted({o["source"] for o in orders.values()})
    concrete = [c for c, v in by.items() if v and c not in AMBIGUOUS]
    vague = [c for c, v in by.items() if v and c in AMBIGUOUS]
    if not st:
        conf = "unresolved"
        verdict = ("Unresolved — insufficient evidence: the difference already existed when the available fill history "
                   "starts, and nothing since explains it." if ep.get("from_before") else
                   "Unresolved — insufficient evidence.")
    else:
        parts = [f"{v:+d} from {CAUSE_TEXT.get(c, c)}" for c, v in sorted(by.items(), key=lambda kv: -abs(kv[1])) if v]
        verdict = "; ".join(parts) if parts else "the causes cancel out"
        if ep.get("from_before"):
            verdict = f"{ep.get('start_gap'):+d} already when the available history starts (cause not in the data); " + verdict
        conf = "unresolved" if not concrete else "partial" if (vague or ep.get("from_before")) else "confirmed"
        if by.get("outside") and not [c for c in concrete if c != "outside"] and not vague:
            verdict = (f"Orders placed outside this app ({', '.join(srcs)}) changed the account by {by['outside']:+d} "
                       "contract(s) that no trade here records: " + verdict + ".")
    ongoing = ep.get("end") is None
    out = {"verdict": verdict, "confidence": conf, "by_cause": dict(by), "outside_orders": sorted(
        orders.values(), key=lambda o: o["at"]), "sources": srcs}
    if not ongoing:
        return {**out, "exposure_usd": None, "affected": [], "affected_n": 0, "consequence": None, "action": None}
    unheld = int((row_now or {}).get("unheld") or 0)
    unmanaged = int((row_now or {}).get("unmanaged") or 0)
    exposure = abs(gap) * cv * mark if (cv is not None and mark is not None) else None
    side_out = -sgn(gap)                           # the side of the trades the account holds too little of
    affected = [{"desk": t["desk"], "trade_id": str(t["_id"]), "strategy": t.get("acct"), "side": int(t["side"]),
                 "contracts": int(t.get("contracts") or 0), "opened_at": t.get("opened_at")}
                for t in open_trades if t.get("product") == sym and unheld and int(t["side"]) == side_out]
    cons = []
    if unheld:
        cons.append(f"{unheld} contract(s) of the app's open {'short' if side_out < 0 else 'long'} trades are not held "
                    "on Delta. When those trades exit, their closing orders (and any of their resting stops that "
                    "trigger) trade against a position Delta does not hold and open contracts no trade owns.")
    if unmanaged:
        cons.append(f"Delta holds {unmanaged} contract(s) that no trade here owns: no stop, no target and no strategy "
                    "exit manages them, and the safety stop sizes to the trades' net, not to them.")
    action = ("On the desk page's caution (Delta Exchange Live Trading, top of the page): book the trades Delta no "
              "longer holds as closed with no order, or close / match the difference with one order. This tracker "
              "only reports; it never sends an order.")
    return {**out, "exposure_usd": fl(exposure, 4), "affected": affected[:60], "affected_n": len(affected),
            "unheld": unheld, "unmanaged": unmanaged, "consequence": " ".join(cons) or None, "action": action}


# ── checks on each trade ─────────────────────────────────────────────────────────────────────────────────────────


def detections(j: dict, at: float, cv: dict) -> list[dict]:
    """Trade-level and fill-level issues found in the data, newest first."""
    out = []
    for (desk, tid), x in j["per"].items():
        t, q = x["t"], x["q"]
        if t.get("deleted"):
            continue
        if x.get("opt"):
            out.extend(options.issues(desk, tid, x, at))
            continue
        base = {"desk": desk, "trade_id": tid, "strategy": t.get("acct"), "product": t.get("product")}
        if not x["entered"]:
            if x["entry"]:
                out.append({**base, "kind": "db_sync", "severity": "critical", "at": x["entry"][0]["at"],
                            "title": "Filled on Delta, recorded as not entered",
                            "detail": f"{x['E']:+d} contracts filled for a trade recorded '{t.get('status')}' "
                                      f"({str(t.get('reason') or '')[:80]})"})
            continue
        if x["entry"] and x["E"] != q:
            out.append({**base, "kind": "quantity", "severity": "warning", "at": x["entry"][0]["at"],
                        "title": "Entry filled a different size than recorded",
                        "detail": f"record {q:+d}, Delta's entry fills {x['E']:+d}"})
        if len({f.get("order_id") for f in x["entry"]}) > 1:
            out.append({**base, "kind": "duplicate", "severity": "critical", "at": x["entry"][-1]["at"],
                        "title": "More than one entry order filled for one trade",
                        "detail": f"orders {sorted({f.get('order_id') for f in x['entry']})}"})
        if x["closed"] and x["exits"] and x["X"] != -q:
            out.append({**base, "kind": "duplicate" if abs(x["X"]) > abs(q) else "missing", "severity": "critical",
                        "at": x["t_close"], "title": "Exit fills differ from the trade's size",
                        "detail": f"record {-q:+d} to close, Delta's own exit fills {x['X']:+d} "
                                  f"(orders {sorted({f.get('order_id') for f in x['exits'] + x['offsets']})})"})
        if not x["closed"] and (x["exits"] or x["offsets"]) and at - min(f["at"] for f in x["exits"] + x["offsets"]) > UNCONFIRMED_S:
            first_exit = min(f["at"] for f in x["exits"] + x["offsets"])
            out.append({**base, "kind": "db_sync", "severity": "critical", "at": first_exit,
                        "title": "Its own stop or target filled on Delta, the record is still open",
                        "detail": f"exit fills {x['X']:+d} since {ist_text(first_exit)}"})
        if x["entry_px"] is not None and t.get("fill") is not None and abs(dz(t["fill"]) - x["entry_px"]) > PRICE_TOL * x["entry_px"]:
            out.append({**base, "kind": "price", "severity": "warning", "at": x["t_open"],
                        "title": "Recorded entry price differs from Delta's fills",
                        "detail": f"record {t['fill']}, Delta {fl(x['entry_px'], 8)}"})
        if x["closed"] and x["exit_px"] is not None and t.get("exit_price") is not None and \
                abs(dz(t["exit_price"]) - x["exit_px"]) > PRICE_TOL * x["exit_px"]:
            out.append({**base, "kind": "price", "severity": "warning", "at": x["t_close"],
                        "title": "Recorded exit price differs from Delta's fills",
                        "detail": f"record {t['exit_price']}, Delta {fl(x['exit_px'], 8)}"})
        if x["confirmed"] and t.get("fees") is not None and abs(dz(t["fees"]) - x["fees"]) > FEE_TOL:
            out.append({**base, "kind": "fees", "severity": "warning", "at": x["t_close"],
                        "title": "Recorded fees differ from Delta's", "impact_usd": fl(x["fees"] - dz(t["fees"]), 6),
                        "detail": f"record ${fl(dz(t['fees']), 6)}, Delta ${fl(x['fees'], 6)}"})
        if x["confirmed"] and x["net"] is not None and t.get("pnl_usd") is not None and \
                abs(dz(t["pnl_usd"]) - x["net"]) > max(PNL_TOL, abs(x["net"]) * Decimal("0.001")):
            out.append({**base, "kind": "pnl", "severity": "warning", "at": x["t_close"],
                        "title": "Recorded P&L differs from Delta's fills", "impact_usd": fl(x["net"] - dz(t["pnl_usd"]), 6),
                        "detail": f"record ${t['pnl_usd']}, from Delta's fills ${fl(x['net'], 6)}"})
        if t.get("status") in ("entering", "closing") and at - float(t.get("updated_at") or t.get("created_at") or at) > UNCONFIRMED_S:
            out.append({**base, "kind": "unconfirmed", "severity": "critical", "at": float(t.get("updated_at") or t.get("created_at")),
                        "title": f"Order sent, answer not confirmed ({t.get('status')})",
                        "detail": str(t.get("reason") or t.get("close_reason") or "")[:160]})
    # the account's position reversed by an order this app did not send (with several strategies netted, a reversal
    # by the app's own orders is ordinary: a long trade's exit on a net-short account adds to the short)
    for f, k in zip(j["fills"], j["kinds"]):
        if f.get("pos_after") is None or k["kind"] == "app":
            continue
        before = f["pos_after"] - f["signed"]
        if before and sgn(f["pos_after"]) == -sgn(before):
            out.append({"kind": "reversal", "severity": "critical" if k["kind"] == "outside" else "warning",
                        "at": f["at"], "product": f["product"],
                        "title": f"Position reversed by {CAUSE_TEXT.get(k['kind'], k['kind'])}",
                        "detail": f"{f['side']} {f['size']} at {f['price']}: {before:+d} to {f['pos_after']:+d} "
                                  f"(order {f.get('order_id')}, "
                                  f"{core.source_text(f.get('o_src') or f.get('src'), f.get('o_ip'), f.get('o_osrc'))})"})
    out.sort(key=lambda d: -(d.get("at") or 0))
    return out


def outside_orders(j: dict, since: float) -> list[dict]:
    """Orders not sent by this app, from their fills (one row per order), newest first."""
    rows: dict[str, dict] = {}
    for f, k in zip(j["fills"], j["kinds"]):
        if k["kind"] != "outside" or f["at"] < since:
            continue
        o = rows.setdefault(f.get("order_id") or f["_id"], {"order_id": f.get("order_id"), "product": f["product"],
                                                            "side": f["side"], "size": 0, "at": f["at"], "fills": 0,
                                                            "notional": ZERO, "fee": ZERO,
                                                            "source": core.source_text(f.get("o_src") or f.get("src"),
                                                                                       f.get("o_ip"), f.get("o_osrc")),
                                                            "order_type": f.get("o_type") or f.get("otype"),
                                                            "reduce_only": f.get("o_reduce")})
        o["size"] += f["size"]
        o["fills"] += 1
        o["notional"] += Decimal(f["size"]) * dz(f["price"])
        o["fee"] += dz(f["fee"])
        o["last_at"] = f["at"]
    out = []
    for o in rows.values():
        o["price"] = fl(o.pop("notional") / o["size"], 8) if o["size"] else None
        o["fee"] = fl(o["fee"], 8)
        out.append(o)
    return sorted(out, key=lambda o: -o["at"])


# ── the report ───────────────────────────────────────────────────────────────────────────────────────────────────


def at_cut(j: dict, live_delta: dict[str, int]) -> tuple[float | None, dict[str, int], dict[str, int]]:
    """The newest copied fill's time, and at that moment the account (its position after the product's last fill) and
    the app (every trade opened and not yet closed then), per product: the anchor of the reconstruction."""
    fills = j["fills"]
    cut = fills[-1]["at"] if fills else None
    acct: dict[str, int] = {}
    for f in fills:
        if f.get("pos_after") is not None:
            acct[f["product"]] = int(f["pos_after"])
    app: dict[str, int] = defaultdict(int)
    for x in j["per"].values():
        if x.get("opt"):                              # an option leg: what its record held then, fill by fill
            app[x["t"]["product"]] += sum(n for t, n in x["moves"] if cut is None or t <= cut)
            continue
        if not x["entered"] or not x["q"] or x["t_open"] is None or (cut is not None and x["t_open"] > cut):
            continue
        if x["closed"] and x["t_close"] is not None and (cut is None or x["t_close"] <= cut):
            continue
        app[x["t"]["product"]] += x["q"]
    for sym, v in live_delta.items():
        acct.setdefault(sym, int(v))
    return cut, acct, dict(app)


def analyse(fills: list[dict], trades: list[dict], cv: dict, live_rows: list[dict], marks: dict, at: float,
            open_trades: list[dict], j: dict | None = None) -> dict:
    """The whole reconciliation from loaded data (and their join, when already made). Pure (the tests drive it)."""
    j = j if j is not None else join(fills, trades, cv)
    live_by = {r["product"]: r for r in live_rows}
    cut, acct, app = at_cut(j, {r["product"]: r["delta"] for r in live_rows})
    st = steps(j)
    products = sorted(set(st) | set(acct) | set(app) | set(live_by))
    history, current, starts = [], [], {}
    for sym in products:
        gap_cut = int(acct.get(sym, 0)) - int(app.get(sym, 0))
        mine = [x for x in st.get(sym, []) if cut is None or x["at"] <= cut]
        eps, g0 = episodes(mine, gap_cut, cut or at)
        starts[sym] = g0
        for e in eps:
            ex = explain(sym, e, gap_cut, cv.get(sym), marks.get(sym), open_trades, live_by.get(sym))
            row = {"product": sym, "start": e["start"], "end": e["end"], "ongoing": e["end"] is None,
                   "duration_s": e.get("duration_s"), "max_gap": e["max"], "gap": gap_cut if e["end"] is None else 0,
                   "from_before_history": e["from_before"], "steps": [_step_out(x) for x in e["steps"][-80:]],
                   "steps_n": len(e["steps"]), **ex}
            history.append(row)
            if e["end"] is None:
                live = live_by.get(sym) or {}
                row["live_diff"] = live.get("diff")
                row["catching_up"] = live.get("diff") is not None and int(live.get("diff")) != gap_cut
                current.append(row)
    history.sort(key=lambda r: -(r["start"] or 0))
    first = fills[0]["at"] if fills else None
    return {"current": current, "history": history[:200], "history_n": len(history),
            "gap_at_history_start": {k: v for k, v in starts.items() if v}, "cut": cut,
            "detections": detections(j, at, cv)[:500], "outside": outside_orders(j, at - OUTSIDE_DAYS * 86400)[:200],
            "fills_from": first, "fills_n": len(fills), "join": j}


def cv_map(sp: dict, positions: list[dict], fills: list[dict]) -> dict:
    """Each product's contract value: Delta's product record, else its position, else the newest fill that carries it
    (an expired contract Delta no longer lists)."""
    cv = {s: dec(v["cv"]) for s, v in sp.items() if v.get("cv") is not None}
    for p in positions:
        if p.get("cv") is not None:
            cv.setdefault(p["product"], dec(p["cv"]))
    for f in reversed(fills):
        if f.get("cv") and f.get("product") and f["product"] not in cv:
            cv[f["product"]] = dec(f["cv"])
    return {k: v for k, v in cv.items() if v is not None}


_DATA = {"at": 0.0, "data": None, "stamp": None}
_DATA_LOCK = asyncio.Lock()
DATA_TTL_S = 30.0


async def shared(force: bool = False) -> dict:
    """What every history view reads, loaded once and shared (at most every DATA_TTL_S): the copied fills, every
    desk's live trades, both joined by client order id, contract values and the account now. Never syncs: the
    background pass copies Delta's history (a page view never waits on it)."""
    from app.services.delta_tracker import live
    async with _DATA_LOCK:
        stamp = core.deletes_stamp()
        if not force and _DATA["data"] is not None and now() - _DATA["at"] < DATA_TTL_S and _DATA.get("stamp") == stamp:
            return _DATA["data"]
        database = core.db()
        if database is None:
            raise core.TrackerError("the tracker's database is not configured on this server")
        await CIDS.refresh(database, force=True)
        snap = await live.snapshot()
        data = await load(database)
        syms = sorted(set(core.all_products()) | {p["product"] for p in snap["positions"]}
                      | {f["product"] for f in data["fills"] if f.get("product")})
        sp = await live.specs(syms)
        cv = cv_map(sp, snap["positions"], data["fills"])
        j = await asyncio.to_thread(join, data["fills"], data["trades"], cv)
        out = {"at": now(), "fills": data["fills"], "trades": data["trades"], "cv": cv, "specs": sp, "snap": snap,
               "join": j, "database": database}
        _DATA.update(at=now(), data=out, stamp=stamp)
        return out


def open_rows(snap: dict) -> list[dict]:
    """The open real trades, from the snapshot's position breakdowns."""
    opens = []
    for p in snap["positions"]:
        for b in p["trades"]:
            if b["status"] in ("open", "closing"):
                opens.append({"desk": b["desk"], "_id": b["trade_id"], "acct": b["strategy"], "side": b["side"],
                              "contracts": b["contracts"], "opened_at": b["opened_at"], "product": p["product"]})
    return opens


_CACHE = {"at": 0.0, "out": None, "stamp": None}
_LOCK = asyncio.Lock()
TTL_S = 15.0


async def report(force: bool = False) -> dict:
    """The reconciliation for the page (shared, at most every TTL_S): the account now against the records, every
    mismatch in the available history with its evidence, and the issues found."""
    from app.services.delta_tracker import live, sync
    async with _LOCK:
        stamp = core.deletes_stamp()
        if not force and _CACHE["out"] is not None and now() - _CACHE["at"] < TTL_S and _CACHE.get("stamp") == stamp:
            return _CACHE["out"]
        if core.db() is None:
            return {"configured": False}
        d = await shared()
        snap = await live.snapshot()               # the newest account view (shared for 1.5 s)
        marks = {s: dec(v.get("mark")) for s, v in (snap.get("tickers") or {}).items()}
        out = await asyncio.to_thread(analyse, d["fills"], d["trades"], d["cv"], snap["recon"], marks, now(),
                                      open_rows(snap), d["join"])
        out.pop("join", None)
        out["now"] = snap["recon"]
        out["coverage"] = await sync.coverage(d["database"])
        out["copied_to"] = out["cut"]
        out["at"] = now()
        out["configured"] = True
        _CACHE.update(at=now(), out=out, stamp=stamp)
        return out
