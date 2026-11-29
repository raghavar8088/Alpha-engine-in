"""Delta Exchange India market data for World Market Info (public REST only: no key, no account).

Reuses the paced, retrying client of the Crypto Trading module (app.services.crypto_trading.delta), which imports
nothing but its own config. Every row keeps its dataset id (venue + instrument + series + resolution); times are UTC
epoch seconds of a bar's OPEN; only CLOSED bars are stored (a bar whose period has not ended is never written), so
no stored candle is incomplete. A bar the venue later reports differently is kept with `rev` + 1 and its earlier
values (`prev`)."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime

from app.services.crypto_trading import delta as D

from . import config as C
from . import quality as Q
from .store import col


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _ts(iso: str | None) -> float | None:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def normalize_product(p: dict) -> dict:
    """The instrument facts this module shows, from Delta's /v2/products/<symbol>, as numbers where they are numbers."""
    spec = p.get("product_specs") or {}
    si = p.get("spot_index") or {}
    return {
        "product_id": p.get("id"), "symbol": p.get("symbol"), "description": p.get("description"),
        "contract_type": p.get("contract_type"), "state": p.get("state"), "trading_status": p.get("trading_status"),
        "contract_value": _f(p.get("contract_value")), "contract_unit_currency": p.get("contract_unit_currency"),
        "underlying_asset": (p.get("underlying_asset") or {}).get("symbol"),
        "quoting_asset": (p.get("quoting_asset") or {}).get("symbol"),
        "settling_asset": (p.get("settling_asset") or {}).get("symbol"),
        "tick_size": _f(p.get("tick_size")), "launch_time": p.get("launch_time"),
        "default_leverage": _f(p.get("default_leverage")),
        "initial_margin_pct": _f(p.get("initial_margin")), "maintenance_margin_pct": _f(p.get("maintenance_margin")),
        "maker_commission_rate": _f(p.get("maker_commission_rate")),
        "taker_commission_rate": _f(p.get("taker_commission_rate")),
        "funding_method": p.get("funding_method"), "funding_interval_s": spec.get("rate_exchange_interval"),
        "funding_clamp_pct": _f(spec.get("funding_clamp_value")), "annualized_funding_pct": _f(p.get("annualized_funding")),
        "price_band_pct": _f(p.get("price_band")), "impact_size_contracts": p.get("impact_size"),
        "position_size_limit_contracts": p.get("position_size_limit"),
        "max_leverage_notional_usd": _f(p.get("max_leverage_notional")), "is_quanto": p.get("is_quanto"),
        "settlement_time": p.get("settlement_time"), "spot_index": si.get("symbol"),
        "spot_index_description": si.get("description"),
        "spot_index_constituents": [c.get("exchange") or c.get("name") for c in (si.get("constituent_exchanges") or [])
                                    if isinstance(c, dict)],
    }


def instrument_meta(db, asset: str, beat=lambda **k: {}) -> dict:
    out = {}
    for inst_id, ref in C.ASSETS[asset]["instruments"].items():
        p = D._get(f"/v2/products/{ref['symbol']}").get("result") or {}
        if not p:
            out[inst_id] = "no answer"
            continue
        spec = normalize_product(p)
        h = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        t = time.time()
        cur = col(db, "instruments").find_one({"_id": inst_id}, {"hash": 1}) or {}
        col(db, "instrument_versions").update_one(
            {"instrument": inst_id, "hash": h},
            {"$setOnInsert": {"instrument": inst_id, "asset": asset, "hash": h, "spec": spec, "first_seen_at": t},
             "$set": {"last_seen_at": t}}, upsert=True)
        col(db, "instruments").update_one(
            {"_id": inst_id},
            {"$set": {"asset": asset, "venue": ref["venue"], "symbol": ref["symbol"], "spec": spec, "hash": h,
                      "observed_at": t, "source": f"GET {C.DELTA_BASE_URL}/v2/products/{ref['symbol']} (public)"},
             "$setOnInsert": {"first_seen_at": t}}, upsert=True)
        if cur.get("hash") and cur["hash"] != h:
            col(db, "audit").insert_one({"t": t, "actor": "worker", "action": "instrument_changed", "target": inst_id,
                                         "detail": {"from": cur["hash"], "to": h}})
            out[inst_id] = "changed"
        else:
            out[inst_id] = "same" if cur.get("hash") else "new"
        beat(http=1)
    return out


def update_dataset(db, ds_id: str, beat=lambda **k: {}, now: float | None = None) -> dict:
    """Bring one dataset up to its last closed bar. Returns {fetched, new, revised, start, end}."""
    ds = C.DATASETS[ds_id]
    res = int(ds["seconds"])
    now = now or time.time()
    last = col(db, "bars").find_one({"ds": ds_id}, {"t": 1}, sort=[("t", -1)])
    if last:
        # overlap the last bars (a venue may finish or correct them); funding windows must be wide (Delta answers a
        # FUNDING: request for only a few hourly bars with none at all - the Crypto Trading module's finding)
        start = int(last["t"]) - (3 * 86400 if ds["series"] == "funding" else 3 * res)
    elif ds.get("backfill_days"):
        start = int(now) - int(ds["backfill_days"]) * 86400
    else:
        inst = col(db, "instruments").find_one({"symbol": ds["symbol"].split(":")[-1]}, {"spec.launch_time": 1}) or {}
        start = int(_ts((inst.get("spec") or {}).get("launch_time")) or _ts(C.LISTING_FALLBACK))
    end = (int(now) // res) * res - res            # the open time of the last bar whose period has ended
    if start > end:
        return {"fetched": 0, "new": 0, "revised": 0}
    rows = D.candles(ds["symbol"], ds["resolution"], start, end)
    beat(http=max(1, len(rows) // 3990 + 1), note=f"{ds_id}: {len(rows)} bars read")
    have = {d["t"]: d for d in col(db, "bars").find({"ds": ds_id, "t": {"$gte": start, "$lte": end}},
                                                       {"t": 1, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "rev": 1})}
    from pymongo import UpdateOne
    ops, n_new, n_rev, t_now = [], 0, 0, time.time()
    for t, o, h, l, c, v in rows:
        if t + res > now:                           # not closed (never expected after `end`, kept as a guard)
            continue
        vol = None if ds["series"] in ("mark", "funding", "open_interest") else v
        old = have.get(t)
        if old is None:
            ops.append(UpdateOne({"_id": f"{ds_id}|{t}"}, {"$setOnInsert": {
                "ds": ds_id, "t": t, "o": o, "h": h, "l": l, "c": c, "v": vol, "rev": 1, "ingested_at": t_now}},
                upsert=True))
            n_new += 1
        elif (old.get("o"), old.get("h"), old.get("l"), old.get("c")) != (o, h, l, c) or (
                vol is not None and old.get("v") != vol):
            ops.append(UpdateOne({"_id": f"{ds_id}|{t}"}, {"$set": {
                "o": o, "h": h, "l": l, "c": c, "v": vol, "rev": int(old.get("rev") or 1) + 1, "revised_at": t_now,
                "prev": {k: old.get(k) for k in ("o", "h", "l", "c", "v")}}}))
            n_rev += 1
        if len(ops) >= 2000:
            col(db, "bars").bulk_write(ops, ordered=False)
            ops = []
    if ops:
        col(db, "bars").bulk_write(ops, ordered=False)
    describe_dataset(db, ds_id)
    return {"fetched": len(rows), "new": n_new, "revised": n_rev, "start": start, "end": end}


def describe_dataset(db, ds_id: str) -> dict:
    """The dataset's coverage and quality, as the page shows it: start, end, rows, missing bars (with the first
    gaps), flat bars, revisions, freshness."""
    ds = C.DATASETS[ds_id]
    res = int(ds["seconds"])
    ts = [d["t"] for d in col(db, "bars").find({"ds": ds_id}, {"t": 1, "_id": 0}).sort("t", 1)]
    doc = {"_id": ds_id, "asset": ds["asset"], "venue": C.VENUE,
           "instrument": ds["symbol"], "series": ds["series"], "resolution": ds["resolution"], "units": ds["units"],
           "reference": bool(ds.get("reference")), "rows": len(ts), "described_at": time.time(),
           "source": f"{C.VENUE_LABEL} public REST /v2/history/candles (symbol {ds['symbol']})",
           "timezone": "UTC (bar open time); shown in IST",
           "licensing": "Delta Exchange public market data; for this app's research, not for redistribution"}
    if ts:
        gaps, missing = [], 0
        for a, b in zip(ts, ts[1:]):
            if b - a > res:
                k = (b - a) // res - 1
                missing += k
                if len(gaps) < 50:
                    gaps.append({"after": a, "before": b, "missing_bars": k})
        doc.update(start=ts[0], end=ts[-1], last_bar_close=ts[-1] + res, missing_bars=missing, gaps=gaps,
                   expected=(ts[-1] - ts[0]) // res + 1)
        if ds["series"] == "trade":
            doc["zero_volume_bars"] = col(db, "bars").count_documents({"ds": ds_id, "v": 0})
            doc["flat_bars"] = col(db, "bars").count_documents({"ds": ds_id, "$expr": {"$eq": ["$h", "$l"]}})
            rows = list(col(db, "bars").find({"ds": ds_id}, {"_id": 0, "t": 1, "h": 1, "l": 1, "v": 1}).sort("t", 1))
            ls = Q.liquid_start([r["t"] for r in rows], [r.get("h") for r in rows], [r.get("l") for r in rows],
                                [r.get("v") for r in rows], res, ds.get("liquid_min_day_contracts"))
            doc["liquid_from"] = ls
            doc["liquidity_rule"] = Q.rule_text(ds.get("liquid_min_day_contracts"))
        doc["revised_bars"] = col(db, "bars").count_documents({"ds": ds_id, "rev": {"$gt": 1}})
        doc["version"] = hashlib.sha256(f"{len(ts)}|{ts[0]}|{ts[-1]}|{doc['revised_bars']}".encode()).hexdigest()[:16]
    col(db, "datasets").replace_one({"_id": ds_id}, doc, upsert=True)
    return doc


def market_snapshot(db, asset: str, beat=lambda **k: {}) -> dict:
    out = {}
    for inst_id, ref in C.ASSETS[asset]["instruments"].items():
        r = D._get(f"/v2/tickers/{ref['symbol']}").get("result") or {}
        beat(http=1)
        if not r:
            out[inst_id] = "no answer"
            continue
        q = r.get("quotes") or {}
        bid, ask = _f(q.get("best_bid")), _f(q.get("best_ask"))
        mid = (bid + ask) / 2 if bid and ask else None
        band = r.get("price_band") or {}
        snap = {
            "instrument": inst_id, "asset": asset, "venue": ref["venue"], "observed_at": time.time(),
            "t": (int(r["timestamp"]) / 1e6) if r.get("timestamp") else time.time(),
            "mark": _f(r.get("mark_price")), "index": _f(r.get("spot_price")), "last": _f(r.get("close")),
            "bid": bid, "ask": ask, "bid_size": _f(q.get("bid_size")), "ask_size": _f(q.get("ask_size")),
            "spread_usd": (ask - bid) if bid and ask else None,
            "spread_bp": ((ask - bid) / mid * 1e4) if mid else None,
            "mark_basis": _f(r.get("mark_basis")), "oi_btc": _f(r.get("oi")), "oi_contracts": _f(r.get("oi_contracts")),
            "oi_usd": _f(r.get("oi_value_usd")), "oi_change_usd_6h": _f(r.get("oi_change_usd_6h")),
            "funding_rate_pct": _f(r.get("funding_rate")), "volume_24h": _f(r.get("volume")),
            "turnover_24h_usd": _f(r.get("turnover_usd")), "high_24h": _f(r.get("high")), "low_24h": _f(r.get("low")),
            "open_24h": _f(r.get("open")), "mark_change_24h_pct": _f(r.get("mark_change_24h")),
            "band_lower": _f(band.get("lower_limit")), "band_upper": _f(band.get("upper_limit")),
            "source": f"GET {C.DELTA_BASE_URL}/v2/tickers/{ref['symbol']} (public)",
        }
        col(db, "snapshots").insert_one(snap)
        out[inst_id] = {k: snap[k] for k in ("mark", "index", "spread_bp", "funding_rate_pct")}
    return out


def retention(db, now: float | None = None) -> dict:
    """Apply the retention tiers: 1-minute bars and ticker snapshots are kept for a window; hourly bars, datasets
    descriptions, experiments and all curated research are kept."""
    now = now or time.time()
    out = {}
    for ds_id, days in C.RETENTION_DAYS.items():
        cut = now - days * 86400
        if ds_id == "snapshots":
            out[ds_id] = col(db, "snapshots").delete_many({"observed_at": {"$lt": cut}}).deleted_count
        else:
            out[ds_id] = col(db, "bars").delete_many({"ds": ds_id, "t": {"$lt": cut}}).deleted_count
            describe_dataset(db, ds_id)
    # experiments: keep the latest 30 runs of each analysis
    for a in col(db, "experiments").distinct("analysis"):
        old = list(col(db, "experiments").find({"analysis": a}, {"_id": 1}).sort("computed_at", -1).skip(30))
        if old:
            out[f"experiments:{a}"] = col(db, "experiments").delete_many({"_id": {"$in": [o["_id"] for o in old]}}).deleted_count
    return out
