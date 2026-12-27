"""The account now: positions, resting orders, wallet and prices, read from Delta (GET only) and put beside every desk's
open real trades (5 Dec 2026).

One shared read per kind, whoever asks (the page's polls, the alert pass): positions at most every POS_TTL_S, resting
orders every ORD_TTL_S, the wallet every WAL_TTL_S, prices every TICK_TTL_S; a failed read keeps the last good one,
marked stale, and is not tried again before its TTL. `build` is a pure function of those reads and the records, so the
tests drive it directly.
"""

from __future__ import annotations

import asyncio
import logging
import re
from decimal import Decimal

from app.services.delta_tracker import core, options
from app.services.delta_tracker.core import (C, CIDS, ZERO, TrackerError, dec, dz, fl, now, num, sgn, side_word,
                                             us_of)
from app.services.delta_tracker.sync import norm_order

logger = logging.getLogger("delta_tracker")

POS_TTL_S, ORD_TTL_S, WAL_TTL_S, TICK_TTL_S, SPEC_TTL_S = 2.0, 3.0, 5.0, 2.0, 6 * 3600.0
SNAP_TTL_S = 1.5                # the whole view, shared by viewers polling at once
SETTLE_S = 120.0                # a trade entering or closing for less than this: its product is settling, not a mismatch
STALE_S = 30.0                  # a read older than this is stale on the page
LIQ_WARN, LIQ_CRIT = Decimal("0.07"), Decimal("0.03")   # the mark this close to liquidation (share of the mark)
OPEN = ("entering", "open", "closing")


class _Slot:
    def __init__(self):
        self.data, self.at, self.ok_at, self.err, self.err_at = None, 0.0, None, None, None
        self.lock = asyncio.Lock()


_SLOTS = {k: _Slot() for k in ("positions", "orders", "wallet", "tickers", "specs", "snapshot")}


async def _cached(name: str, ttl: float, fetch):
    s = _SLOTS[name]
    if s.at and now() - s.at < ttl:
        return s
    async with s.lock:
        if s.at and now() - s.at < ttl:
            return s
        try:
            s.data = await fetch()
            s.ok_at, s.err = now(), None
        except TrackerError as exc:
            s.err, s.err_at = str(exc)[:240], now()
        except Exception as exc:                     # noqa: BLE001 - a bad answer is a failed read, never a crash
            logger.warning("delta tracker: %s read failed", name, exc_info=True)
            s.err, s.err_at = f"{exc.__class__.__name__}: {str(exc)[:200]}", now()
        s.at = now()
    return s


def slot_view(name: str) -> dict:
    s = _SLOTS[name]
    return {"ok_at": s.ok_at, "error": s.err, "error_at": s.err_at,
            "stale": s.ok_at is None or now() - s.ok_at > STALE_S}


# ── reads ────────────────────────────────────────────────────────────────────────────────────────────────────────


def norm_position(p: dict) -> dict:
    prod = p.get("product") or {}
    created, updated = us_of(p.get("created_at")), us_of(p.get("updated_at"))
    return {"product": p.get("product_symbol") or prod.get("symbol"), "pid": int(num(p.get("product_id"))),
            "size": int(round(num(p.get("size")))), "entry": dec(p.get("entry_price")), "mark": dec(p.get("mark_price")),
            "liq": dec(p.get("liquidation_price")), "bankrupt": dec(p.get("bankruptcy_price")),
            "margin": dec(p.get("margin")), "upnl": dec(p.get("unrealized_pnl")), "rpnl": dec(p.get("realized_pnl")),
            "rfunding": dec(p.get("realized_funding")), "commission": dec(p.get("commission")),
            "created": None if created is None else created / 1e6, "updated": None if updated is None else updated / 1e6,
            "mode": p.get("margin_mode"), "adl": p.get("adl_level"), "cv": dec(prod.get("contract_value"))}


async def _positions() -> list[dict]:
    res, _m = await C.get("/v2/positions/margined")
    return [norm_position(p) for p in res or [] if isinstance(p, dict) and int(round(num(p.get("size"))))]


async def _orders() -> list[dict]:
    out, after = [], None
    for _ in range(6):
        res, meta = await C.get("/v2/orders?states=open,pending&page_size=500" + (f"&after={after}" if after else ""))
        for r in res or []:                            # this server's address first (see core.learn_server_ip)
            if isinstance(r, dict):
                core.learn_server_ip(r.get("client_order_id"), (r.get("meta_data") or {}).get("ip"))
        for r in res or []:
            d = norm_order(r) if isinstance(r, dict) else None
            if d:
                out.append(d)
        after = meta.get("after")
        if not after or len(res or []) < 500:
            break
    return out


async def _wallet() -> dict:
    res, meta = await C.get("/v2/wallet/balances")
    rows = [r for r in res or [] if isinstance(r, dict)]
    usd = next((r for r in rows if str(r.get("asset_symbol") or "").upper() == "USD"), None) or \
        next((r for r in rows if str(r.get("asset_symbol") or "").upper() == "USDT"), None) or {}
    others = [{"asset": r.get("asset_symbol"), "balance": r.get("balance")} for r in rows
              if r is not usd and dz(r.get("balance")) != 0]
    keys = ("balance", "available_balance", "position_margin", "order_margin", "blocked_margin", "commission",
            "balance_inr", "available_balance_inr", "portfolio_margin", "interest_credit", "trading_fee_credit")
    return {"asset": usd.get("asset_symbol"), **{k: dec(usd.get(k)) for k in keys},
            "net_equity": dec(meta.get("net_equity")), "others": others}


async def _tickers(symbols: list[str]) -> dict:
    out = {}
    for sym in symbols:
        try:
            t, _m = await C.get(f"/v2/tickers/{sym}", signed=False)
        except TrackerError:
            continue
        if not isinstance(t, dict):
            continue
        q = t.get("quotes") or {}
        ts = t.get("timestamp")
        out[sym] = {"mark": dec(t.get("mark_price")), "last": dec(t.get("close")), "spot": dec(t.get("spot_price")),
                    "bid": dec(q.get("best_bid")), "ask": dec(q.get("best_ask")), "funding_rate": dec(t.get("funding_rate")),
                    "cv": dec(t.get("contract_value")), "at": (float(ts) / 1e6) if ts else now(),
                    "pid": t.get("product_id")}
    return out


_SPECS: dict[str, tuple[float, dict | None]] = {}     # symbol -> (read at, spec or None: Delta did not serve it)
SPEC_MISS_S = 900.0


async def specs(symbols) -> dict:
    """Each product's contract value and settling asset (public), kept per symbol for SPEC_TTL_S (a symbol Delta does
    not serve, an expired contract, is asked again only after SPEC_MISS_S)."""
    def due(sym):
        x = _SPECS.get(sym)
        return x is None or now() - x[0] > (SPEC_TTL_S if x[1] is not None else SPEC_MISS_S)
    want = sorted({s for s in symbols if s})
    if any(due(s) for s in want):
        slot = _SLOTS["specs"]
        async with slot.lock:
            for sym in [s for s in want if due(s)]:
                try:
                    p, _m = await C.get(f"/v2/products/{sym}", signed=False)
                except TrackerError as exc:
                    slot.err, slot.err_at = str(exc)[:240], now()
                    _SPECS[sym] = (now(), None)
                    continue
                if not isinstance(p, dict):
                    _SPECS[sym] = (now(), None)
                    continue
                _SPECS[sym] = (now(), {
                    "cv": dec(p.get("contract_value")), "tick": p.get("tick_size"), "id": p.get("id"),
                    "unit": p.get("contract_unit_currency"), "type": p.get("contract_type"),
                    "settle": ((p.get("settling_asset") or {}).get("symbol") if isinstance(p.get("settling_asset"), dict)
                               else None),
                    "taker": dec(p.get("taker_commission_rate")), "maker": dec(p.get("maker_commission_rate"))})
                slot.ok_at = now()
            slot.at = now()
    return {s: _SPECS[s][1] for s in want if s in _SPECS and _SPECS[s][1] is not None}


TRADE_FIELDS = {"_id": 1, "acct": 1, "mkt": 1, "name": 1, "product": 1, "side": 1, "contracts": 1, "status": 1,
                "fill": 1, "opened_at": 1, "created_at": 1, "updated_at": 1, "legs": 1, "stop": 1, "target": 1,
                "plan": 1, "entry_fee": 1, "unrealised_usd": 1, "protect": 1, "reason": 1, "close_reason": 1,
                "entry_order": 1, "mode": 1}


async def open_trades(database) -> list[dict]:
    """Every desk's live trades entering, open or closing (mode live only: shadow and paper trades never count), and each
    option leg the options desks hold."""
    out = []
    for k, d in core.desks().items():
        async for t in getattr(database, d.trades_coll).find({"mode": "live", "status": {"$in": list(OPEN)}}, TRADE_FIELDS):
            t["desk"] = k
            out.append(t)
    return out + await options.open_legs(database)


def in_flight(t: dict, at: float) -> bool:
    """A trade whose record may lag Delta for a moment (entering or closing; an option just expired): its product is
    settling, not a mismatch."""
    if t.get("status") not in ("entering", "closing"):
        return False
    if t.get("opt"):
        return not options.booking_late(t, at)
    return at - float(t.get("updated_at") or t.get("created_at") or 0) < SETTLE_S


STATE_FIELDS = ("mode", "since", "errors_in_row", "last_error", "last_error_at", "switched_off", "mismatch",
                "mismatch_checks", "last_cycle_at", "armed_at", "safety", "pick_cfg", "pick_log", "wallet_at")
_HTML = re.compile(r"<[^>]+>")


def clean_error(v) -> str | None:
    """A desk's stored error without the HTML of a proxy's error page."""
    if not v:
        return None
    s = _HTML.sub(" ", str(v))
    return re.sub(r"\s+", " ", s).strip()[:300]


async def desk_states(database, trades: list[dict] | None = None) -> dict[str, dict]:
    """Every desk's switch, strategies and last pass; an options desk's products are the contracts it holds in `trades`."""
    out = {}
    for k, d in core.desks().items():
        st = await getattr(database, d.state_coll).find_one({"_id": "state"}) or {}
        out[k] = {f: st.get(f) for f in STATE_FIELDS}
        out[k]["last_error"] = clean_error(out[k].get("last_error"))
        out[k]["title"] = core.desk_title(k)
        out[k]["products"] = list(d.products)
        out[k]["picks_n"] = len(d.picks)             # a count only: the page polls this every 2 s (names: /strategies)
    for k, st in (await options.states(database, [t for t in trades or [] if t.get("opt")])).items():
        out[k] = {**st, "last_error": clean_error(st.get("last_error"))}
    return out


def pick_on(st: dict, acct: str, mkt: str) -> bool:
    cfg = (st.get("pick_cfg") or {}).get(f"{acct}|{mkt}") or {}
    return cfg.get("on", True) is not False


# ── the view ─────────────────────────────────────────────────────────────────────────────────────────────────────


def _trade_unrealised(t: dict, mark: Decimal | None, cv: Decimal | None) -> Decimal | None:
    if mark is None or cv is None or t.get("fill") is None:
        return None
    return Decimal(int(t["side"])) * (mark - dec(t["fill"])) * Decimal(int(t.get("contracts") or 0)) * cv - dz(t.get("entry_fee"))


def _protection(t: dict, resting_ids: set) -> dict:
    """One trade's protection: its stop resting on Delta, watched by this server (legs.stop_app), or none."""
    legs = t.get("legs") or {}
    stop_on = bool(legs.get("stop_id")) and str(legs.get("stop_id")) in resting_ids
    tgt_on = bool(legs.get("target_id")) and str(legs.get("target_id")) in resting_ids
    watched_stop = bool(legs.get("stop_app"))
    watched_tgt = bool(legs.get("target_app"))
    if stop_on:
        state = "protected"
    elif watched_stop:
        state = "watched"
    elif t.get("status") in ("entering", "closing"):
        state = "settling"
    else:
        state = "unprotected"
    return {"state": state, "stop": legs.get("stop") or legs.get("stop_app") or t.get("stop"),
            "stop_on_delta": stop_on, "stop_watched": watched_stop,
            "target": legs.get("target") or legs.get("target_app") or t.get("target"), "target_on_delta": tgt_on,
            "target_watched": watched_tgt}


def build(positions: list[dict], orders: list[dict], wallet: dict | None, tickers: dict, trades: list[dict],
          states: dict, specs_: dict, at: float | None = None) -> dict:
    """The account now beside every desk's open real trades. Pure: the tests call it with fixtures."""
    at = at if at is not None else now()
    pos_by = {p["product"]: p for p in positions if p.get("product")}
    resting_ids = {o["_id"] for o in orders}
    products = sorted(set(pos_by) | {t["product"] for t in trades if t.get("product")} | set(core.all_products()))

    def cv_of(sym):
        return (pos_by.get(sym) or {}).get("cv") or (specs_.get(sym) or {}).get("cv") or (tickers.get(sym) or {}).get("cv")

    def mark_of(sym):
        t = tickers.get(sym) or {}
        return t.get("mark") or (pos_by.get(sym) or {}).get("mark")

    # orders, attributed
    def protect(t):
        return options.protection(t, states.get(t["desk"]), at) if t.get("opt") else _protection(t, resting_ids)

    order_rows = []
    trade_by_id = {(t["desk"], str(t["_id"])): t for t in trades}
    for o in orders:
        w = CIDS.who(o.get("cid"), o.get("side"))
        t = trade_by_id.get((w.get("desk"), w.get("trade_id"))) if w["kind"] == "app" else None
        orphan = w["kind"] == "app" and t is None
        order_rows.append({**_order_out(o), "kind": w["kind"], "desk": w.get("desk"), "trade_id": w.get("trade_id"),
                           "orphan": orphan,
                           "role": w.get("role"), "role_text": core.ROLE_WORDS.get(w.get("role") or "", None),
                           "strategy": (t or {}).get("acct"), "strategy_name": (t or {}).get("name"),
                           "trade_status": (t or {}).get("status")})
    # the records against the account, per product
    recon, pos_rows = [], []
    for sym in products:
        p = pos_by.get(sym)
        have = int((p or {}).get("size") or 0)
        mine = [t for t in trades if t.get("product") == sym]
        counted = [t for t in mine if t.get("status") in ("open", "closing")]
        want = sum(int(t["side"]) * int(t.get("contracts") or 0) for t in counted)
        settling = any(in_flight(t, at) for t in mine)
        diff = have - want
        held = min(abs(have), abs(want)) if have * want > 0 else 0      # premium_live._split, exactly
        unheld, unmanaged = abs(want) - held, abs(have) - held
        orphans = [o for o in order_rows if o.get("product") == sym and o.get("orphan")]
        bare = [t for t in counted if protect(t)["state"] == "unprotected"]
        if diff:
            status = "pending" if settling else "mismatch"
        elif orphans or bare:
            status = "partial"
        else:
            status = "matched"
        by_desk = {}
        for t in counted:
            x = by_desk.setdefault(t["desk"], {"desk": t["desk"], "title": core.desk_title(t["desk"]), "net": 0,
                                               "trades": 0})
            x["net"] += int(t["side"]) * int(t.get("contracts") or 0)
            x["trades"] += 1
        if have or want or mine:
            recon.append({"product": sym, "app": want, "delta": have, "diff": diff, "status": status,
                          "settling": settling, "held": held, "unheld": unheld, "unmanaged": unmanaged,
                          "orphan_orders": len(orphans), "unprotected_trades": len(bare),
                          "desks": sorted(by_desk.values(), key=lambda x: x["desk"]),
                          "app_trades": len(counted), "in_flight": sum(1 for t in mine if t.get("status") in
                                                                       ("entering", "closing"))})
        if not p and not mine:
            continue
        mark, cv = mark_of(sym), cv_of(sym)
        last = (tickers.get(sym) or {}).get("last")
        breakdown = []
        for t in sorted(mine, key=lambda t: float(t.get("opened_at") or t.get("created_at") or 0)):
            u = _trade_unrealised(t, mark, cv)
            breakdown.append({"desk": t["desk"], "desk_title": core.desk_title(t["desk"]), "trade_id": str(t["_id"]),
                              "strategy": t.get("acct"), "strategy_name": t.get("name"), "side": int(t["side"]),
                              "contracts": int(t.get("contracts") or 0), "status": t.get("status"),
                              "fill": t.get("fill"), "opened_at": t.get("opened_at") or t.get("created_at"),
                              "unrealised_usd": fl(u, 6), "protection": protect(t),
                              "entry_order_id": (t.get("entry_order") or {}).get("id")})
        stops = [o for o in order_rows if o.get("product") == sym and o.get("stype") == "stop_loss_order"]
        targets = [o for o in order_rows if o.get("product") == sym and o.get("stype") == "take_profit_order"]
        close_side = "sell" if have > 0 else "buy"
        cover = sum(int(o.get("unfilled") or 0) for o in stops if o.get("side") == close_side) if have else 0
        safety = next((o for o in stops if o.get("kind") == "safety"), None)
        watched = sum(int(b["contracts"]) for b in breakdown if b["protection"]["state"] == "watched"
                      and b["side"] == sgn(have))
        if not have:
            prot = "flat"
        elif cover >= abs(have):
            prot = "protected"
        elif watched >= abs(have) and options.is_option(sym):    # an option never has a stop on Delta: its desk closes it
            prot = "watched"
        elif cover > 0 or watched:
            prot = "partial"
        else:
            prot = "unprotected"
        notional = abs(have) * cv * mark if (cv is not None and mark is not None) else None
        liq = (p or {}).get("liq")
        liq_dist = (abs(mark - liq) / mark) if (liq and mark) else None
        src = "none" if not have else "app" if want == have else "app + outside" if want else "outside"
        pos_rows.append({
            "product": sym, "size": have, "direction": side_word(have), "entry": fl((p or {}).get("entry"), 8),
            "mark": fl(mark, 8), "last": fl(last, 8), "value_usd": fl(notional, 6), "margin_usd": fl((p or {}).get("margin"), 8),
            "leverage": fl(notional / (p or {}).get("margin"), 3) if notional is not None and (p or {}).get("margin") else None,
            "liq": fl(liq, 8), "liq_distance_pct": fl(liq_dist * 100, 3) if liq_dist is not None else None,
            "liq_risk": None if liq_dist is None else "critical" if liq_dist < LIQ_CRIT else "warning" if liq_dist < LIQ_WARN else "ok",
            "unrealised_usd": fl((p or {}).get("upnl"), 8),
            "pnl_pct_margin": fl((p or {}).get("upnl") / (p or {}).get("margin") * 100, 4)
            if (p or {}).get("upnl") is not None and (p or {}).get("margin") else None,
            "realised_usd": fl((p or {}).get("rpnl"), 8), "funding_usd": fl((p or {}).get("rfunding"), 8),
            "opened_at": (p or {}).get("created"), "updated_at": (p or {}).get("updated"),
            "held_s": (at - (p or {}).get("created")) if (p or {}).get("created") else None,
            "opt": options.is_option(sym), "source": src, "sync": next((r["status"] for r in recon if r["product"] == sym), "matched"),
            "app_net": want, "protection": prot, "stop_cover": cover, "watched": watched,
            "safety": None if safety is None else {"size": safety.get("unfilled"), "trigger": safety.get("stop_px"),
                                                    "id": safety.get("id")},
            "stops_resting": len(stops), "targets_resting": len(targets), "cv": fl(cv, 8),
            "desks": sorted({b["desk"] for b in breakdown}), "strategies": sorted({b["strategy"] for b in breakdown if b["strategy"]}),
            "trades": breakdown})
    acct = _account(wallet, positions, mark_of, cv_of)
    return {"at": at, "account": acct, "positions": pos_rows, "orders": order_rows, "recon": recon,
            "desks": {k: {kk: v for kk, v in st.items() if kk not in ("pick_cfg", "pick_log", "picks")} for k, st in states.items()},
            "tickers": {s: {k: fl(v, 8) if isinstance(v, Decimal) else v for k, v in x.items()} for s, x in tickers.items()}}


def _order_out(o: dict) -> dict:
    return {"id": o["_id"], "cid": o.get("cid"), "product": o.get("product"), "side": o.get("side"), "size": o.get("size"),
            "filled": o.get("filled"), "unfilled": o.get("unfilled"), "state": o.get("state"), "otype": o.get("otype"),
            "stype": o.get("stype"), "stop_px": o.get("stop_px"), "limit_px": o.get("limit_px"), "trig": o.get("trig"),
            "tif": o.get("tif"), "reduce_only": o.get("reduce_only"), "avg": o.get("avg"), "fee": o.get("fee"),
            "created": o.get("at"), "updated": o.get("upd"), "cancel": o.get("cancel"),
            "source": core.source_text(o.get("src"), None, o.get("osrc")), "src": o.get("src"), "ip": o.get("ip"),
            "bracket": o.get("bracket")}


def _account(wallet: dict | None, positions: list[dict], mark_of, cv_of) -> dict:
    if not wallet:
        return {"ok": False}
    bal, avail = wallet.get("balance"), wallet.get("available_balance")
    upnl = sum((p.get("upnl") or ZERO for p in positions), ZERO)
    equity = wallet.get("net_equity") if wallet.get("net_equity") is not None else (bal + upnl if bal is not None else None)
    used = dz(wallet.get("position_margin")) + dz(wallet.get("order_margin"))
    exposure = ZERO
    for p in positions:
        m, cv = mark_of(p["product"]), cv_of(p["product"])
        if m is not None and cv is not None:
            exposure += abs(Decimal(p["size"])) * cv * m
    rate = (wallet["balance_inr"] / bal) if (wallet.get("balance_inr") and bal) else None
    liqs = [abs(mark_of(p["product"]) - p["liq"]) / mark_of(p["product"]) for p in positions
            if p.get("liq") and mark_of(p["product"])]
    return {"ok": True, "asset": wallet.get("asset"), "balance": fl(bal), "available": fl(avail), "equity": fl(equity),
            "unrealised": fl(upnl), "position_margin": fl(wallet.get("position_margin")),
            "order_margin": fl(wallet.get("order_margin")), "used_margin": fl(used), "blocked": fl(wallet.get("blocked_margin")),
            "fee_reserved": fl(wallet.get("commission")), "margin_util_pct": fl(used / equity * 100, 4) if equity else None,
            "exposure": fl(exposure, 6), "leverage": fl(exposure / equity, 4) if equity else None,
            "liq_min_distance_pct": fl(min(liqs) * 100, 3) if liqs else None,
            "inr_rate": fl(rate, 6), "inr_rate_src": "Delta's own (balance_inr ÷ balance)" if rate else None,
            "balance_inr": fl(wallet.get("balance_inr"), 4), "others": wallet.get("others") or []}


GAP_SHOW_S = 30.0               # a difference younger than this is pending (Delta's positions can lag ~10 s)
_GAP_SEEN: dict[str, tuple[int, float]] = {}


def _age_gaps(out: dict) -> None:
    """Each product's difference keeps the time it was first seen while it stays the same; under GAP_SHOW_S old it is
    "pending", not a mismatch. A stale positions read makes every row "stale" (insufficient data)."""
    stale = _SLOTS["positions"].ok_at is None or now() - _SLOTS["positions"].ok_at > STALE_S
    for r in out.get("recon") or []:
        sym, diff = r["product"], r["diff"]
        if diff:
            seen = _GAP_SEEN.get(sym)
            if seen is None or seen[0] != diff:
                _GAP_SEEN[sym] = seen = (diff, now())
            r["gap_seen_at"] = seen[1]
            if r["status"] == "mismatch" and now() - seen[1] < GAP_SHOW_S:
                r["status"] = "pending"
        else:
            _GAP_SEEN.pop(sym, None)
        if stale:
            r["status"] = "stale"


async def snapshot(force: bool = False) -> dict:
    """The account now (shared by every viewer for SNAP_TTL_S)."""
    async def make():
        database = core.db()
        if database is not None:
            await CIDS.refresh(database)
        pos_s, ord_s, wal_s = await asyncio.gather(_cached("positions", POS_TTL_S, _positions),
                                                   _cached("orders", ORD_TTL_S, _orders),
                                                   _cached("wallet", WAL_TTL_S, _wallet))
        held = sorted({p["product"] for p in pos_s.data or []})
        syms = sorted(set(held) | set(core.all_products()))
        tick_s = await _cached("tickers", TICK_TTL_S, lambda: _tickers(syms))
        sp = await specs(syms)
        trades = await open_trades(database) if database is not None else []
        states = await desk_states(database, trades) if database is not None else {}
        out = await asyncio.to_thread(build, pos_s.data or [], ord_s.data or [], wal_s.data, tick_s.data or {}, trades,
                                      states, sp)
        _age_gaps(out)
        out["fresh"] = {"positions": slot_view("positions"), "orders": slot_view("orders"),
                        "wallet": slot_view("wallet"), "tickers": slot_view("tickers")}
        out["configured"] = database is not None
        return out
    s = _SLOTS["snapshot"]
    if force:
        s.at = 0.0
    s = await _cached("snapshot", SNAP_TTL_S, make)
    if s.data is None:
        raise TrackerError(s.err or "the account could not be read")
    return s.data
