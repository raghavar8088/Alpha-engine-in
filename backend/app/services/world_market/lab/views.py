"""Read models for /api/wmi/lab/... (Motor, async). The engine computes the heavy numbers (leaderboard, analytics)
every minute; these functions only read documents and attach live marks to open positions."""

from __future__ import annotations

import time

from . import config as C
from . import strategies as S

L = C.COLL


def _clip(n, lo, hi, default):
    try:
        return max(lo, min(hi, int(n)))
    except (TypeError, ValueError):
        return default


async def _one(db, coll, _id, proj=None):
    return await db[L[coll]].find_one({"_id": _id}, proj) or {}


async def engine(db) -> dict:
    e = await _one(db, "engine", "engine")
    if e:
        e["age_s"] = round(time.time() - float(e.get("t") or 0), 1)
        e["running"] = e["age_s"] < 30
    return e


def _mark(p: dict, price: float | None, fx: float) -> dict:
    p = dict(p)
    pnl = p.get("realised_usd", 0.0) - p.get("fees_usd", 0.0) - p.get("gst_usd", 0.0) + p.get("funding_usd", 0.0)
    if p.get("status") == "open" and price:
        pnl += (price - p["entry_px"]) * p["side"] * p["qty"] * C.CONTRACT_BTC
        p["r_now"] = round((price - p["entry_px"]) * p["side"] / p["r_dist"], 3) if p.get("r_dist") else None
    p["pnl_usd"] = round(pnl, 4)
    p["pnl_inr"] = round(pnl * fx, 2)
    p.pop("feats", None)
    return p


async def positions(db, book: str | None = None) -> dict:
    e = await engine(db)
    price = (e.get("feed") or {}).get("price")
    fx = float((e.get("fx") or {}).get("usd_inr") or C.USD_INR_FALLBACK)
    q = {} if not book else ({"book": C.DESK} if book == "desk" else {"book": {"$ne": C.DESK}} if book == "records" else {"book": book})
    rows = [_mark(p, price, fx) async for p in db[L["positions"]].find(q).sort("created_t", -1).limit(500)]
    return {"price": price, "fx": fx, "positions": rows, "t": time.time()}


async def overview(db) -> dict:
    e = await engine(db)
    board = await _one(db, "board", "records", {"rows": 1, "totals": 1, "t": 1, "capital_each": 1})
    desk = await _one(db, "board", "desk", {"summary": 1, "equity": 1, "capital": 1, "t": 1, "daily": {"$slice": -14}})
    mkt = await _one(db, "market", "now")
    st = await _one(db, "engine", "selftest")
    an = await db[C.COLL["research"]].find_one({"_id": "analysis"}, {"counts": 1, "total_records": 1, "t": 1}) or {}
    rows = board.get("rows") or []
    traded = [r for r in rows if r.get("trades")]
    sig = [s async for s in db[L["signals"]].find({}, {"feats": 0}).sort("t", -1).limit(12)]
    npos = await db[L["positions"]].count_documents({})
    return {
        "engine": e, "selftest": {"broker_ok": (st.get("broker") or {}).get("ok"), "t": st.get("t"),
                                  "strategies_ok": sum(1 for v in (st.get("strategies") or {}).values() if v.get("ok")),
                                  "strategies": len(st.get("strategies") or {})},
        "records": {"totals": board.get("totals"), "t": board.get("t"), "capital_each": board.get("capital_each"),
                    "top": sorted(traded, key=lambda r: -(r.get("net_inr") or 0))[:5],
                    "bottom": sorted(traded, key=lambda r: (r.get("net_inr") or 0))[:5],
                    "by_status": {s: sum(1 for r in rows if r.get("status") == s) for s in ("active", "off", "flagged", "unverified", "error")}},
        "desk": desk, "market": {k: mkt.get(k) for k in ("t", "price", "regime", "trend", "volatility", "momentum", "funding",
                                                          "open_interest", "pressure", "squeeze", "news", "conditions", "breakout")},
        "signals": sig, "open_positions": npos, "research": an,
    }


async def market(db, hours: int = 48) -> dict:
    now = await _one(db, "market", "now")
    h = _clip(hours, 1, 24 * 30, 48)
    hist = [d async for d in db[L["market"]].find({"_id": {"$regex": "^h\\|"}, "t": {"$gte": time.time() - h * 3600}},
                                                  {"_id": 0, "at": 0}).sort("t", 1)]
    return {"now": now, "history": hist, "hours": h}


async def research(db) -> dict:
    an = await db[L["research"]].find_one({"_id": "analysis"}) or {}
    seen = await db[L["research"]].find_one({"_id": "seen"}, {"t": 1, "first": 1}) or {}
    n_seen = 0
    led = await db[L["research"]].find_one({"_id": "seen"}, {"items": 1}) or {}
    items = led.get("items") or {}
    n_seen = len(items)
    recent = sorted(({"id": k, **v} for k, v in items.items()), key=lambda x: -(x.get("t") or 0))[:60]
    cands = [d async for d in db[L["research"]].find({"_id": {"$regex": "^cand\\|"}}).sort("t", -1).limit(100)]
    watches = [d async for d in db[L["research"]].find({"_id": {"$regex": "^watch\\|"}}).sort("t", -1).limit(30)]
    versions = [d async for d in db[L["strategies"]].find({"origin": {"$ne": "catalog"}},
                                                         {"rules": 0, "research": 0}).sort("created_t", -1)]
    return {"analysis": an, "ledger": {"items": n_seen, "t": seen.get("t"), "first": seen.get("first"), "recent": recent},
            "candidates": cands, "watches": watches, "versions": versions}


async def strategies(db) -> dict:
    docs = [d async for d in db[L["strategies"]].find({}).sort([("sid", 1), ("version", 1)])]
    board = await _one(db, "board", "records", {"rows": 1})
    by = {r["key"]: r for r in board.get("rows") or []}
    st = await db[L["settings"]].find_one({"_id": "settings"}, {"strategies": 1}) or {}
    sw = st.get("strategies") or {}
    for d in docs:
        d["board"] = by.get(d["_id"])
        d["on"] = sw.get(d["_id"], True)
    return {"strategies": docs, "categories": [{"key": k, "label": v} for k, v in S.CATEGORIES]}


async def strategy(db, key: str) -> dict:
    d = await _one(db, "strategies", key)
    if not d:
        return {}
    board = await _one(db, "board", "records", {"rows": 1})
    d["board"] = next((r for r in board.get("rows") or [] if r["key"] == key), None)
    d["detail"] = await _one(db, "board", f"rec|{key}")
    d["trades"] = [t async for t in db[L["trades"]].find({"key": key}, {"feats": 0, "fundings": 0}).sort("exit_t", -1).limit(100)]
    d["signals"] = [s async for s in db[L["signals"]].find({"key": key}, {"feats": 0}).sort("t", -1).limit(60)]
    d["positions"] = (await positions(db))["positions"]
    d["positions"] = [p for p in d["positions"] if p["key"] == key]
    st = await db[L["settings"]].find_one({"_id": "settings"}, {"strategies": 1}) or {}
    d["on"] = (st.get("strategies") or {}).get(key, True)
    return d


async def board(db) -> dict:
    rec = await _one(db, "board", "records")
    desk = await _one(db, "board", "desk", {"summary": 1, "by_key": 1, "equity": 1, "capital": 1, "t": 1})
    return {"records": rec, "desk": desk}


async def signals(db, key: str | None = None, action: str | None = None, limit: int = 200) -> dict:
    q: dict = {}
    if key:
        q["key"] = key
    if action in ("opened", "rested", "skipped"):
        q["$or"] = [{"rec.action": action}, {"desk.action": action}]
    rows = [s async for s in db[L["signals"]].find(q, {"feats": 0}).sort("t", -1).limit(_clip(limit, 1, 1000, 200))]
    return {"signals": rows}


async def trades(db, book: str | None = None, key: str | None = None, day: str | None = None, limit: int = 200,
                 skip: int = 0) -> dict:
    q: dict = {}
    if book == "desk":
        q["book"] = C.DESK
    elif book == "records":
        q["book"] = {"$ne": C.DESK}
    if key:
        q["key"] = key
    if day:
        q["day"] = day
    n = await db[L["trades"]].count_documents(q)
    rows = [t async for t in db[L["trades"]].find(q, {"feats": 0}).sort("exit_t", -1).skip(max(0, int(skip)))
            .limit(_clip(limit, 1, 1000, 200))]
    return {"total": n, "trades": rows}


async def daily(db) -> dict:
    desk = await _one(db, "board", "desk", {"daily": 1, "monthly": 1, "summary": 1, "capital": 1})
    an = await _one(db, "board", "analytics", {"records_daily": 1, "matrix": 1})
    return {"desk": desk, "records_daily": an.get("records_daily") or [], "matrix": an.get("matrix") or {}}


async def performance(db) -> dict:
    desk = await _one(db, "board", "desk")
    an = await _one(db, "board", "analytics")
    eq = [d async for d in db[L["equity"]].find({"book": C.DESK, "t": {"$gte": time.time() - 90 * 86400}},
                                                {"_id": 0, "at": 0}).sort("t", 1)]
    if len(eq) > 2000:
        step = len(eq) // 2000 + 1
        eq = eq[::step] + [eq[-1]]
    return {"desk": desk, "analytics": an, "equity": eq}


async def risk(db) -> dict:
    e = await engine(db)
    pos = await positions(db, "desk")
    st = await _one(db, "engine", "selftest")
    return {"desk": e.get("desk"), "settings": e.get("settings") or (await settings(db))["values"],
            "health": e.get("health"), "positions": pos["positions"], "fx": e.get("fx"),
            "broker_checks": (st.get("broker") or {}).get("checks"), "broker_ok": (st.get("broker") or {}).get("ok"),
            "commands": [c async for c in db[L["commands"]].find({}).sort("t", -1).limit(20)]}


async def logs(db, level: str | None = None, q: str | None = None, limit: int = 300) -> dict:
    f: dict = {}
    if level in ("info", "warn", "error"):
        f["level"] = level
    if q:
        import re
        f["msg"] = {"$regex": re.escape(q[:60]), "$options": "i"}
    rows = [x async for x in db[L["logs"]].find(f, {"_id": 0, "at": 0, "trace": 0}).sort("t", -1).limit(_clip(limit, 1, 2000, 300))]
    return {"logs": rows}


async def orders(db, limit: int = 300) -> dict:
    return {"orders": [o async for o in db[L["orders"]].find({}, {"at": 0}).sort("t", -1).limit(_clip(limit, 1, 2000, 300))]}


async def settings(db) -> dict:
    doc = await db[L["settings"]].find_one({"_id": "settings"}) or {}
    vals = {**C.DEFAULT_SETTINGS, **{k: v for k, v in (doc.get("values") or {}).items() if k in C.DEFAULT_SETTINGS}}
    return {"values": vals, "defaults": C.DEFAULT_SETTINGS, "limits": C.SETTING_LIMITS, "strategies": doc.get("strategies") or {},
            "changed_t": doc.get("changed_t"), "history": (doc.get("history") or [])[-30:],
            "facts": {"symbol": C.SYMBOL, "contract_btc": C.CONTRACT_BTC, "tick": C.TICK, "taker_fee": C.TAKER_FEE,
                      "maker_fee": C.MAKER_FEE, "gst": C.GST, "funding_hours_utc": C.FUNDING_HOURS_UTC,
                      "maint_margin": C.MAINT_MARGIN, "flag_min_trades": C.FLAG_MIN_TRADES, "flag_max_pf": C.FLAG_MAX_PF}}
