"""Every event of the real-money desks in one timeline, and one trade traced from its signal to its final P&L
(5 Dec 2026). Read only.

Sources, each event marked with where it comes from:
- the desks' trade records: the strategy's signal, the desk's decision, a skip or refusal, opened, closed;
- Delta's orders (dtk_orders, and the resting ones now): sent / placed, cancelled, by role (entry, stop, target ...);
- Delta's fills (dtk_fills): each execution, partial or full, and the account's position it left (opened, increased,
  reduced, closed, reversed); fills of orders not sent by this app are "external execution";
- Delta's ledger (dtk_tx): funding;
- the tracker's own events (dtk_events): mismatches detected and resolved, Delta's API lost and restored, the tracker
  (and so the backend) started, a desk's engine stalled or back, a desk switched on or off;
- the desks' own switch logs (pick_log): a strategy switched on or off, its contracts changed.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from decimal import Decimal

from app.services.delta_tracker import core, options, pnl
from app.services.delta_tracker.core import C, CIDS, ROLE_WORDS, TrackerError, dec, dz, fl, ist_text, now, sgn

logger = logging.getLogger("delta_tracker")

GROUPS = {"signal": "Signals and decisions", "order": "Orders", "fill": "Fills", "position": "Account position",
          "protection": "Stops and targets", "external": "Outside this app", "funding": "Funding",
          "recon": "App vs Delta", "system": "Connection and engine", "switch": "Switches"}
STOP_ROLES = {"stop", "stop2", "stop_rotated", "safety"}
TARGET_ROLES = {"target", "target2"}
MAX_ORDERS = 4000


def _plan_text(plan: dict) -> str:
    """The desk's plan in words; a figure the record does not hold is left out (never "$None")."""
    parts = [f"planned at {plan.get('price')}" if plan.get("price") is not None else "no planned price recorded"]
    if plan.get("margin_usd") is not None:
        parts.append(f"margin ${plan['margin_usd']}")
    if plan.get("risk_usd") is not None:
        parts.append(f"risk ${plan['risk_usd']}")
    if plan.get("sizing"):
        parts.append(f"sizing {plan['sizing']}")
    return ", ".join(parts)


def _ev(at, kind, group, title, *, severity="info", detail=None, product=None, desk=None, strategy=None,
        trade_key=None, order_id=None, fill_id=None, source=None, data=None, eid=None) -> dict:
    return {"id": eid or f"{kind}|{at}|{order_id or fill_id or trade_key or product or ''}", "at": float(at),
            "when": ist_text(at), "kind": kind, "group": group, "severity": severity, "title": title, "detail": detail,
            "product": product, "desk": desk, "desk_title": core.desk_title(desk) if desk else None,
            "strategy": strategy, "trade_key": trade_key, "order_id": order_id, "fill_id": fill_id, "source": source,
            "data": data or {}}


def trade_events(key, x: dict) -> list[dict]:
    """A trade record's own milestones."""
    desk, tid = key
    t = x["t"]
    tk = f"{desk}|{tid}"
    sym, acct = t.get("product"), t.get("acct")
    side = "long" if int(t.get("side") or 0) > 0 else "short"
    out = []
    if x.get("opt"):
        return leg_events(x, dict(product=sym, desk=desk, strategy=acct, trade_key=tk, source="desk"))
    if t.get("paper_entry_t"):
        out.append(_ev(t["paper_entry_t"], "signal", "signal", f"{acct}: {side} signal",
                       detail=f"strategy price {t.get('paper_entry')}" + (f", setup {t.get('setup')}" if t.get("setup") else ""),
                       product=sym, desk=desk, strategy=acct, trade_key=tk, source="strategy"))
    if t.get("created_at"):
        plan = t.get("plan") or {}
        st = t.get("status")
        if st == "skipped":
            out.append(_ev(t["created_at"], "skipped", "signal", f"{acct}: not entered", severity="warning",
                           detail=str(t.get("reason") or "")[:300], product=sym, desk=desk, strategy=acct, trade_key=tk,
                           source="desk"))
        elif st == "error":
            out.append(_ev(t.get("updated_at") or t["created_at"], "rejected", "order", f"{acct}: entry refused or failed",
                           severity="warning", detail=str(t.get("reason") or "")[:300], product=sym, desk=desk,
                           strategy=acct, trade_key=tk, source="desk"))
        else:
            late = t.get("late_s")
            out.append(_ev(t["created_at"], "accepted", "signal",
                           f"{acct}: {side} {t.get('contracts')} contract(s) accepted",
                           detail=_plan_text(plan)
                                  + (f"; {late:.0f} s after the signal" if isinstance(late, (int, float)) else ""),
                           product=sym, desk=desk, strategy=acct, trade_key=tk, source="desk"))
    if t.get("opened_at") and x["entered"]:
        out.append(_ev(t["opened_at"], "opened", "signal", f"{acct}: trade open ({side} {t.get('contracts')})",
                       detail=f"filled at {t.get('fill')}", product=sym, desk=desk, strategy=acct, trade_key=tk,
                       source="desk"))
    if x["closed"] and (t.get("closed_at") or x["t_close"]):
        out.append(_ev(t.get("closed_at") or x["t_close"], "closed", "signal", f"{acct}: trade closed",
                       detail=f"{t.get('close_reason') or ''}; exit {t.get('exit_price')}, net ${t.get('pnl_usd')}"
                              f" (app's figure; exit {x['how']})",
                       severity="warning" if x["how"] in ("outside", "booked here", "no fill read") else "info",
                       product=sym, desk=desk, strategy=acct, trade_key=tk, source="desk"))
    return out


def _leg_text(t: dict) -> str:
    return f"{'bought' if int(t.get('side') or 0) > 0 else 'sold'} {t.get('contracts')} {t.get('product')}"


def leg_events(x: dict, who: dict) -> list[dict]:
    """An option leg's milestones: open, and closed by its order or by its expiry."""
    t, out = x["t"], []
    if x["entered"] and x["t_open"]:
        out.append(_ev(x["t_open"], "opened", "signal", f"{t.get('acct')}: {_leg_text(t)}, open",
                       detail=f"filled at {t.get('fill')}", **who))
    if x["closed"] and x["t_close"]:
        end = fl(x["exit_px"], 8) if x["exit_px"] is not None else t.get("exit_price")
        net = fl(x["net"], 6) if x["net"] is not None else t.get("pnl_usd")
        out.append(_ev(x["t_close"], "closed", "signal", f"{t.get('acct')}: option closed ({_leg_text(t)})",
                       detail=f"{t.get('close_reason') or ''}; {'worth' if x['how'] == options.SETTLED else 'exit'} {end}, "
                              f"net {core.usd_text(net)} for this leg",
                       severity="warning" if x["how"] == "no fill read" else "info", **who))
    return out


def fill_event(f: dict, k: dict, trade: dict | None) -> list[dict]:
    """One fill, and the account's position change it made."""
    out = []
    role = k.get("role")
    kind = k["kind"]
    full = f.get("ounfilled") == 0 if f.get("ounfilled") is not None else None
    src = core.source_text(f.get("o_src") or f.get("src"), f.get("o_ip"), f.get("o_osrc"))
    who = (trade or {}).get("acct")
    tk = f"{k['desk']}|{k['trade_id']}" if kind == "app" else None
    if kind == "outside":
        title = f"External execution: {f['side']} {f['size']} {f['product']} at {f['price']}"
        ev_kind, group, sev = "external_fill", "external", "critical"
    elif kind == "settlement":
        title = f"Settled by Delta at expiry: {f['size']} {f['product']} at {f['price']}"
        ev_kind, group, sev, src = "settled", "fill", "info", "Delta"
    elif kind in ("safety", "fix"):
        title = f"{ROLE_WORDS.get(role or '', kind)} filled: {f['side']} {f['size']} at {f['price']}"
        ev_kind, group, sev = f"{kind}_fill", "fill", "warning"
    elif kind == "app":
        what = "Stop triggered" if role in STOP_ROLES else "Target triggered" if role in TARGET_ROLES else \
            "Entry filled" if role == "entry" else "Exit filled" if role == "close" else ROLE_WORDS.get(role or "", "Fill")
        title = f"{who or 'trade'}: {what}: {f['side']} {f['size']} at {f['price']}"
        ev_kind, group, sev = (("stop_triggered" if role in STOP_ROLES else "target_triggered")
                               if role in STOP_ROLES | TARGET_ROLES else "fill"), "fill", "info"
    else:
        title = f"Fill ({kind}): {f['side']} {f['size']} {f['product']} at {f['price']}"
        ev_kind, group, sev = "fill", "fill", "warning"
    out.append(_ev(f["at"], ev_kind, group, title, severity=sev, product=f["product"], desk=k.get("desk"),
                   strategy=who, trade_key=tk, order_id=f.get("order_id"), fill_id=f["_id"], source=src,
                   detail=f"fee ${f.get('fee')}" + (f", {f.get('role')}" if f.get("role") else "")
                          + (", partial" if full is False else ""),
                   data={"role": role, "kind": kind, "pos_after": f.get("pos_after"), "price": f.get("price"),
                         "size": f.get("size"), "side": f.get("side")}, eid=f"fill|{f['_id']}"))
    if f.get("pos_after") is not None:
        a = int(f["pos_after"])
        b = a - int(f["signed"])
        if b == 0 and a != 0:
            what = "opened"
        elif a == 0:
            what = "closed"
        elif sgn(a) != sgn(b):
            what = "reversed"
        elif abs(a) > abs(b):
            what = "increased"
        else:
            what = "reduced"
        out.append(_ev(f["at"], f"position_{what}", "position", f"{f['product']} position {what}: {b:+d} to {a:+d}",
                       severity="warning" if (what == "reversed" and kind != "app") else "info", product=f["product"],
                       order_id=f.get("order_id"), fill_id=f["_id"], source=src, eid=f"pos|{f['_id']}",
                       data={"before": b, "after": a, "liq_after": f.get("liq_after")}))
    return out


def order_events(o: dict, at_from: float, at_to: float) -> list[dict]:
    """An order on Delta: sent or placed (its creation), and cancelled (its last update), by role."""
    w = options.sender(o)
    if w.get("deleted") or w["kind"] == "settlement":      # an expiry is told by its fill
        return []
    role, kind = w.get("role"), w["kind"]
    out = []
    tk = f"{w['desk']}|{w['trade_id']}" if kind == "app" else None
    src = core.source_text(o.get("src"), o.get("ip"), o.get("osrc"))
    rw = ROLE_WORDS.get(role or "", "Order")
    prot = role in STOP_ROLES | TARGET_ROLES
    replaced = role in ("stop2", "target2", "stop_rotated")
    if kind == "outside":
        rw = "Order (outside this app)"
    trig = f" trigger {o.get('stop_px')}" if o.get("stop_px") else ""
    lim = f" limit {o.get('limit_px')}" if o.get("limit_px") else ""
    if at_from <= o["at"] < at_to:
        if prot:
            title = f"{'Stop' if role in STOP_ROLES else 'Target'} {'modified (replaced)' if replaced else 'placed'}: " \
                    f"{o.get('side')} {o.get('size')} {o.get('product')}{trig}"
            k_ = "stop_modified" if replaced and role in STOP_ROLES else "target_modified" if replaced else \
                ("stop_placed" if role in STOP_ROLES else "target_placed")
            out.append(_ev(o["at"], k_, "protection", title, product=o.get("product"), desk=w.get("desk"),
                           trade_key=tk, order_id=o["_id"], source=src, eid=f"oc|{o['_id']}",
                           data={"role": role, "cid": o.get("cid"), "otype": o.get("otype"), "stype": o.get("stype")}))
        else:
            out.append(_ev(o["at"], "order_sent" if kind != "outside" else "external_order",
                           "order" if kind != "outside" else "external",
                           f"{rw} sent: {o.get('side')} {o.get('size')} {o.get('product')} ({o.get('otype')}){lim}{trig}",
                           severity="critical" if kind == "outside" else "info", product=o.get("product"),
                           desk=w.get("desk"), trade_key=tk, order_id=o["_id"], source=src, eid=f"oc|{o['_id']}",
                           data={"role": role, "cid": o.get("cid"), "state": o.get("state"), "tif": o.get("tif")}))
    upd = o.get("upd")
    if o.get("state") == "cancelled" and upd and at_from <= upd < at_to:
        filled = int(o.get("filled") or 0)
        k_ = "stop_cancelled" if role in STOP_ROLES else "target_cancelled" if role in TARGET_ROLES else "order_cancelled"
        out.append(_ev(upd, k_, "protection" if prot else "order",
                       f"{rw} cancelled: {o.get('side')} {o.get('size')} {o.get('product')}"
                       + (f" ({filled} filled first)" if filled else ""),
                       detail=o.get("cancel"), product=o.get("product"), desk=w.get("desk"), trade_key=tk,
                       order_id=o["_id"], source=src, eid=f"ox|{o['_id']}",
                       data={"role": role, "reason": o.get("cancel"), "filled": filled}))
    return out


SYSTEM_TITLES = {"tracker_started": "Tracker started (the backend started)", "api_lost": "Delta's API not answering",
                 "api_restored": "Delta's API answering again", "mismatch_detected": "Mismatch detected",
                 "mismatch_resolved": "Mismatch resolved", "engine_stalled": "Desk engine stalled",
                 "engine_resumed": "Desk engine running again", "desk_mode": "Desk switched",
                 "alert_raised": "Alert raised", "alert_resolved": "Alert resolved"}


async def timeline(from_ts: float, to_ts: float, *, groups: set | None = None, product: str | None = None,
                   desk: str | None = None, strategy: str | None = None, q: str | None = None,
                   severity: str | None = None, limit: int = 300, before: float | None = None) -> dict:
    """The events in [from_ts, to_ts), newest first, filtered; `before` pages back."""
    ds = await pnl.dataset()
    database = ds["database"]
    j = ds["join"]
    dead = await core.gone(database)              # nothing of a strategy since deleted (25 Dec 2026)
    trades_by = {}
    events: list[dict] = []
    for key, x in j["per"].items():
        if x["t"].get("deleted"):
            continue
        trades_by[key] = x["t"]
        t = x["t"]
        span = [v for v in (t.get("paper_entry_t"), t.get("created_at"), t.get("closed_at"), x["t_open"], x["t_close"]) if v]
        if span and (max(span) < from_ts or min(span) >= to_ts):
            continue
        events.extend(e for e in trade_events(key, x) if from_ts <= e["at"] < to_ts)
    for f, k in zip(j["fills"], j["kinds"]):
        if not (from_ts <= f["at"] < to_ts) or k.get("deleted"):
            continue
        tr = trades_by.get((k.get("desk"), k.get("trade_id"))) if k["kind"] == "app" else None
        events.extend(fill_event(f, k, tr))
    n_orders = 0
    async for o in database.dtk_orders.find({"at": {"$gte": from_ts - 86400 * 3, "$lt": to_ts}}).sort("at", -1).limit(MAX_ORDERS):
        n_orders += 1
        events.extend(order_events(o, from_ts, to_ts))
    for t in ds["txs"]:
        if t["type"] == "funding" and from_ts <= t["at"] < to_ts:
            a = dz(t["amount"])
            events.append(_ev(t["at"], "funding", "funding", f"Funding {'received' if a > 0 else 'paid'}: ${fl(a, 6)}",
                              product=t.get("product"), source="Delta ledger", eid=f"tx|{t['_id']}",
                              data={"amount": t["amount"], "balance": t.get("balance")}))
    async for e in database.dtk_events.find({"at": {"$gte": from_ts, "$lt": to_ts}}):
        if dead.hides(e.get("desk"), e["at"], e.get("strategy"), e.get("product"), e.get("title")):
            continue
        events.append(_ev(e["at"], e["kind"], e.get("group") or "system",
                          e.get("title") or SYSTEM_TITLES.get(e["kind"], e["kind"]), severity=e.get("severity") or "info",
                          detail=e.get("detail"), product=e.get("product"), desk=e.get("desk"),
                          strategy=e.get("strategy"), source="tracker", data=e.get("data") or {}, eid=str(e["_id"])))
    for dk, st in (ds.get("states") or {}).items():
        for p in st.get("pick_log") or []:
            at = float(p.get("at") or 0)
            if not (from_ts <= at < to_ts):
                continue
            a, b = p.get("from") or {}, p.get("to") or {}
            acct, mkt = (str(p.get("key") or "|").split("|") + [""])[:2]
            if a.get("on", True) != b.get("on", True):
                title = f"{acct}: strategy switched {'on' if b.get('on', True) else 'off'}"
                kind = "strategy_enabled" if b.get("on", True) else "strategy_disabled"
            else:
                title = f"{acct}: contracts {a.get('contracts')} to {b.get('contracts')}"
                kind = "strategy_changed"
            events.append(_ev(at, kind, "switch", title, desk=dk, strategy=acct, product=mkt, source="desk page",
                              eid=f"pick|{dk}|{p.get('key')}|{at}", data={"from": a, "to": b}))
    total = len(events)
    if groups:
        events = [e for e in events if e["group"] in groups]
    if product:
        events = [e for e in events if e.get("product") == product]
    if desk:
        events = [e for e in events if e.get("desk") == desk]
    if strategy:
        events = [e for e in events if e.get("strategy") == strategy]
    if severity:
        events = [e for e in events if e["severity"] == severity]
    if q:
        ql = q.lower()
        events = [e for e in events if ql in " ".join(str(e.get(k) or "") for k in
                                                       ("title", "detail", "product", "strategy", "order_id", "fill_id",
                                                        "trade_key", "source")).lower()]
    events.sort(key=lambda e: (-e["at"], e["id"]))
    if before is not None:
        events = [e for e in events if e["at"] < before]
    counts: dict[str, int] = {}
    for e in events:
        counts[e["group"]] = counts.get(e["group"], 0) + 1
    page = events[: max(1, min(limit, 1000))]
    return {"from": from_ts, "to": to_ts, "events": page, "matched": len(events), "total": total, "counts": counts,
            "groups": GROUPS, "more": len(events) > len(page),
            "next_before": page[-1]["at"] if len(events) > len(page) else None,
            "orders_read": n_orders, "orders_capped": n_orders >= MAX_ORDERS,
            "copied_to": ds["join"]["fills"][-1]["at"] if ds["join"]["fills"] else None}


# ── one trade, from its signal to its final P&L ──────────────────────────────────────────────────────────────────

_EXTREMES: OrderedDict = OrderedDict()            # trade key -> (at, result): price extremes read once a trade
EXTREMES_KEEP = 400
RESOLUTIONS = (("1m", 60), ("5m", 300), ("15m", 900), ("1h", 3600), ("4h", 14400), ("1d", 86400))


async def extremes(sym: str, t0: float, t1: float, side: int, entry: Decimal, contracts: int, cv: Decimal | None,
                   key: str) -> dict | None:
    """The trade's maximum favourable and adverse excursion, from Delta's price candles over its life (one public read,
    kept). None when they cannot be read."""
    hit = _EXTREMES.get(key)
    if hit is not None and (hit[1].get("final") or now() - hit[0] < 60):
        return hit[1]
    span = max(60.0, t1 - t0)
    res, step = next(((r, s) for r, s in RESOLUTIONS if span / s <= 1900), RESOLUTIONS[-1])
    start, end = int(t0 // step * step), int(t1) + step
    try:
        rows, _m = await C.get(f"/v2/history/candles?resolution={res}&symbol={sym}&start={start}&end={end}",
                               signed=False, paced=True)
    except TrackerError as exc:
        return {"error": str(exc)[:160]}
    cs = [c for c in rows or [] if isinstance(c, dict) and c.get("high") is not None and c.get("low") is not None]
    if not cs:
        return None
    hi = max(dec(c["high"]) for c in cs)
    lo = min(dec(c["low"]) for c in cs)
    best, worst = (hi, lo) if side > 0 else (lo, hi)
    m = (cv or Decimal(0)) * Decimal(contracts)
    out = {"resolution": res, "candles": len(cs), "best_px": fl(best, 8), "worst_px": fl(worst, 8),
           "mfe_usd": fl(Decimal(side) * (best - entry) * m, 6) if cv else None,
           "mae_usd": fl(Decimal(side) * (worst - entry) * m, 6) if cv else None,
           "mfe_pct": fl(Decimal(side) * (best - entry) / entry * 100, 4) if entry else None,
           "mae_pct": fl(Decimal(side) * (worst - entry) / entry * 100, 4) if entry else None,
           "note": f"from Delta's {res} trade-price candles (the candles' extremes can include moments the trade "
                   "was not yet open or already closed, within one candle)", "final": t1 < now() - 120}
    _EXTREMES[key] = (now(), out)
    while len(_EXTREMES) > EXTREMES_KEEP:
        _EXTREMES.popitem(last=False)
    return out


async def trace(desk: str, trade_id: str, with_extremes: bool = True) -> dict | None:
    """One trade from its signal to its final P&L: every step with its time and evidence."""
    ds = await pnl.dataset()
    database = ds["database"]
    x = ds["join"]["per"].get((desk, str(trade_id)))
    d = core.desks().get(desk)
    opt = bool((x or {}).get("opt"))
    if x is None or d is None and not opt or x["t"].get("deleted"):
        return None
    t = x["t"]
    if opt:                                       # an option leg: every order has an id of its own
        base = options.cids(t["copy"], t["leg"], 1)[0]
        mine = sorted({c[:24] for c in options.cids(t["copy"], t["leg"], t["tries"])})
    else:
        base = core.cid_base(d.cid_salt, t["_id"])
        mine = [base[:24]]

    def role(o):
        return CIDS.who(o.get("cid"), o.get("side")).get("role") if opt else core.role_of(o.get("cid") or "", base)
    orders = [o async for o in database.dtk_orders.find({"cid24": {"$in": mine}}).sort("at", 1)]
    seen = {o["_id"] for o in orders}
    for o in ds["snap"].get("orders") or []:
        if (o.get("cid") or "")[:24] in mine and o["id"] not in seen:
            orders.append({"_id": o["id"], "at": o.get("created"), "upd": o.get("updated"), "cid": o.get("cid"),
                           "product": o.get("product"), "side": o.get("side"), "size": o.get("size"),
                           "filled": o.get("filled"), "unfilled": o.get("unfilled"), "state": o.get("state"),
                           "otype": o.get("otype"), "stype": o.get("stype"), "stop_px": o.get("stop_px"),
                           "limit_px": o.get("limit_px"), "src": o.get("src"), "resting": True})
    own = [f for f, _k in x["own"]]
    fill_ids = [f["_id"] for f in own]
    txs = [tx async for tx in database.dtk_tx.find({"fill": {"$in": fill_ids}})] if fill_ids else []
    row = next((r for r in ds["rows"] if r["key"] == f"{desk}|{trade_id}"), None)
    steps = []

    def step(at, what, detail=None, evidence=None, kind="info"):
        if at:
            steps.append({"at": float(at), "when": ist_text(at), "what": what, "detail": detail, "evidence": evidence,
                          "kind": kind})
    plan = t.get("plan") or {}
    if opt:
        step(t.get("paper_entry_t"), "Signal", "the strategy opened its option position on paper", {"setup": t.get("setup")})
        step(t.get("created_at"), "Copied by the options desk", f"at {t.get('lots')} lot(s); this leg: {_leg_text(t)}",
             {"copy": t["copy"], "leg": t["leg"] + 1})
    else:
        step(t.get("paper_entry_t"), "Signal", f"the strategy's {'long' if int(t['side']) > 0 else 'short'} signal at "
             f"{t.get('paper_entry')}", {"setup": t.get("setup")})
        step(t.get("created_at"), "Received and checked by the desk",
             f"{t.get('contracts')} contract(s) {_plan_text(plan)}", {"plan": plan, "late_s": t.get("late_s")})
    if t.get("status") in ("skipped", "error"):
        step(t.get("updated_at") or t.get("created_at"), "Not entered", str(t.get("reason") or ""), None, "warning")
    for o in orders:
        w = role(o)
        step(o.get("at"), f"{ROLE_WORDS.get(w, 'Order')} sent to Delta",
             f"{o.get('side')} {o.get('size')} ({o.get('otype')}{', ' + str(o.get('stype')) if o.get('stype') else ''})"
             + (f" trigger {o.get('stop_px')}" if o.get("stop_px") else "")
             + (f" limit {o.get('limit_px')}" if o.get("limit_px") else ""),
             {"order_id": o["_id"], "client_order_id": o.get("cid"), "state": o.get("state"),
              "resting_now": bool(o.get("resting"))}, "order")
        if o.get("state") == "cancelled" and o.get("upd"):
            step(o["upd"], f"{ROLE_WORDS.get(w, 'Order')} cancelled", o.get("cancel"),
                 {"order_id": o["_id"], "filled_first": o.get("filled")}, "order")
    for f, k in x["own"]:
        r = k["role"] if opt else core.role_of(f.get("cid") or "", base)
        step(f["at"], f"{ROLE_WORDS.get(r, 'Fill')} filled", f"{f['side']} {f['size']} at {f['price']}, fee ${f.get('fee')}",
             {"fill_id": f["_id"], "order_id": f.get("order_id"), "account_position_after": f.get("pos_after"),
              "liquidation_after": f.get("liq_after"), "role": f.get("role")}, "fill")
    if t.get("opened_at") and x["entered"]:
        step(t["opened_at"], "Recorded open", f"at {t.get('fill')}", {"entry_order": t.get("entry_order")})
    if x["closed"]:
        step(t.get("closed_at") or x["t_close"], "Recorded closed",
             f"{t.get('close_reason')}; exit {t.get('exit_price')} ({t.get('exit_basis') or x['how']})",
             {"app_net": t.get("pnl_usd"), "orders": t.get("orders")},
             "info" if x["how"] in ("own order", options.SETTLED) else "warning")
    for tx in txs:
        step(tx["at"], f"Delta ledger: {pnl.TX_WORDS.get(pnl.tx_kind(tx['type']), tx['type'])}", core.usd_text(tx.get("amount")),
             {"transaction": tx["_id"], "fill": tx.get("fill"), "gst": tx.get("gst")}, "ledger")
    steps.sort(key=lambda s: s["at"])
    lat = {}
    if t.get("paper_entry_t") and t.get("created_at"):
        lat["signal_to_decision_s"] = round(float(t["created_at"]) - float(t["paper_entry_t"]), 3)
    entry_orders = [o for o in orders if role(o) == "entry"]
    if entry_orders and t.get("created_at") and entry_orders[0].get("at"):
        lat["decision_to_order_s"] = round(float(entry_orders[0]["at"]) - float(t["created_at"]), 3)
    if entry_orders and x["entry"] and entry_orders[0].get("at"):
        lat["order_to_fill_s"] = round(x["entry"][0]["at"] - float(entry_orders[0]["at"]), 3)
    ext = None
    if with_extremes and x["entered"] and x["t_open"] and (row or {}).get("entry_px"):
        c = ds["cv"].get(t.get("product"))
        ext = await extremes(t["product"], x["t_open"], x["t_close"] or now(), int(t["side"]),
                             dec(row["entry_px"]), abs(x["q"]), c, f"{desk}|{trade_id}")
    return {"desk": desk, "desk_title": core.desk_title(desk), "trade_id": str(trade_id), "record": {
        k: t.get(k) for k in ("acct", "name", "mkt", "product", "side", "contracts", "status", "fill", "exit_price",
                              "pnl_usd", "fees", "entry_fee", "exit_fee", "close_reason", "exit_basis", "stop", "target",
                              "legs", "plan", "reason", "r", "opened_at", "closed_at", "created_at", "paper_entry",
                              "paper_entry_t", "setup", "late_s", *(("copy", "leg", "lots", "settle_t", "rec") if opt else ()))},
        "row": row, "steps": steps, "orders": [{k: v for k, v in o.items() if k not in ("ip",)} for o in orders],
        "fills": own, "ledger": [pnl.tx_out(tx) for tx in txs], "latency": lat, "extremes": ext,
        "client_order_id_base": base if opt else base[:core.CID_LEN], "how_closed": x["how"]}
