"""Versioned settings. Every change writes a NEW version; nothing is edited in place.

One document per version: `strategy:<id>:v<n>` holds a strategy's ON/OFF switch, its rule
parameters, its risk limits and its entry gates; `module:_module:v<n>` holds the module-wide
"pause new entries" control. The newest version of each is the live one. A position records the
version it opened under and keeps its own stop and target, so a change applies to entries
decided after it - prospectively - and never moves an open position.
"""
from __future__ import annotations

import copy
import logging
import re
import time
from datetime import datetime, timezone

from app.services.news_intraday import config, store

logger = logging.getLogger("news_intraday.settings")

_cache: dict = {"at": 0.0, "docs": None}
TTL_S = 10.0
MODULE = "_module"


def defaults(sid: str) -> dict:
    meta = config.BY_ID[sid]
    return {"enabled": True, "params": copy.deepcopy(meta["params"]), "risk": copy.deepcopy(config.DEFAULT_RISK),
            "gates": copy.deepcopy(config.DEFAULT_GATES)}


async def ensure_defaults() -> int:
    """Write version 1 of anything that has no version yet. Idempotent."""
    n = 0
    c = store.coll(store.SETTINGS)
    now = datetime.now(timezone.utc)
    for sid in config.STRATEGY_IDS:
        if await c.find_one({"kind": "strategy", "strategy_id": sid}, {"_id": 1}) is None:
            try:
                await c.insert_one({"_id": f"strategy:{sid}:v1", "kind": "strategy", "strategy_id": sid, "version": 1,
                                    **defaults(sid), "rule_version": config.BY_ID[sid]["version"], "created_at": now,
                                    "created_by": "system", "note": "initial defaults"})
                n += 1
            except Exception:  # noqa: BLE001 - another worker wrote it first
                pass
    if await c.find_one({"kind": "module", "strategy_id": MODULE}, {"_id": 1}) is None:
        try:
            await c.insert_one({"_id": f"module:{MODULE}:v1", "kind": "module", "strategy_id": MODULE, "version": 1,
                                "pause_entries": False, "created_at": now, "created_by": "system",
                                "note": "initial defaults"})
            n += 1
        except Exception:  # noqa: BLE001
            pass
    _cache["at"] = 0.0
    return n


async def current_all(fresh: bool = False) -> dict[str, dict]:
    if not fresh and _cache["docs"] is not None and time.monotonic() - _cache["at"] < TTL_S:
        return _cache["docs"]
    c = store.coll(store.SETTINGS)
    out: dict[str, dict] = {}
    async for d in c.find({}).sort("version", -1):
        k = d.get("strategy_id")
        if k and k not in out:
            out[k] = d
    for sid in config.STRATEGY_IDS:
        if sid not in out:
            out[sid] = {"strategy_id": sid, "version": 0, **defaults(sid)}
        else:
            # a key added to the code after a version was saved takes its default
            base = defaults(sid)
            for sec in ("params", "risk", "gates"):
                out[sid][sec] = {**base[sec], **(out[sid].get(sec) or {})}
    out.setdefault(MODULE, {"strategy_id": MODULE, "version": 0, "pause_entries": False})
    _cache.update(at=time.monotonic(), docs=out)
    return out


async def current(sid: str) -> dict:
    return (await current_all())[sid]


def _validate(section: str, key: str, value):
    if key in config.TIME_KEYS:
        lo, hi = config.TIME_KEYS[key]
        s = str(value).strip()
        if not re.fullmatch(r"(0\d|1[0-5]):[0-5]\d", s) or not (lo <= s <= hi):
            raise ValueError(f"{key}: a time between {lo} and {hi} (HH:MM)")
        return s
    if key in config.BOOL_KEYS:
        if not isinstance(value, bool):
            raise ValueError(f"{key}: true or false")
        return value
    if key in config.LIST_KEYS:
        if value is None:
            return None
        from app.services.news_intraday.classify import CATEGORIES
        if not isinstance(value, list) or not value or not all(isinstance(x, str) for x in value):
            raise ValueError(f"{key}: a non-empty list of categories, or null for all")
        bad = [x for x in value if x not in CATEGORIES]
        if bad:
            raise ValueError(f"{key}: unknown categories {bad[:5]}")
        return sorted(set(value))
    rng = config.PARAM_RANGES.get(key)
    if rng is None:
        raise ValueError(f"unknown setting {section}.{key}")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key}: a number") from None
    lo, hi = rng
    if not (lo <= v <= hi):
        raise ValueError(f"{key}: between {lo} and {hi}")
    if key in ("breakeven_r", "trail_r") and 0 < v < 0.5:
        raise ValueError(f"{key}: 0 (off) or at least 0.5")
    if key in ("max_open", "max_trades_day", "loss_streak", "consol_bars", "top_n", "max_bars_after_impulse",
               "max_entries_per_event", "min_news", "min_news_score", "min_tech_score", "cooldown_min", "max_age_min"):
        return int(round(v))
    return v


async def update(sid: str, changes: dict, user: str | None, note: str | None = None) -> dict:
    """A new version of a strategy's settings (or of the module's, sid == "_module")."""
    if sid != MODULE and sid not in config.BY_ID:
        raise ValueError("unknown strategy")
    cur = copy.deepcopy((await current_all(fresh=True))[sid])
    if sid == MODULE:
        if set(changes) - {"pause_entries"}:
            raise ValueError("the module takes only pause_entries")
        new = {"kind": "module", "strategy_id": MODULE, "pause_entries": bool(changes.get("pause_entries"))}
    else:
        new = {"kind": "strategy", "strategy_id": sid, "enabled": bool(cur.get("enabled", True)),
               "params": dict(cur.get("params") or {}), "risk": dict(cur.get("risk") or {}),
               "gates": dict(cur.get("gates") or {}), "rule_version": config.BY_ID[sid]["version"]}
        for sec, vals in changes.items():
            if sec == "enabled":
                new["enabled"] = bool(vals)
                continue
            if sec not in ("params", "risk", "gates") or not isinstance(vals, dict):
                raise ValueError(f"unknown section {sec}")
            for k, v in vals.items():
                if sec == "params" and k not in config.BY_ID[sid]["params"]:
                    raise ValueError(f"{k} is not a parameter of {sid}")
                if sec == "risk" and k not in config.DEFAULT_RISK:
                    raise ValueError(f"unknown risk setting {k}")
                if sec == "gates" and k not in config.DEFAULT_GATES:
                    raise ValueError(f"unknown gate {k}")
                new[sec][k] = _validate(sec, k, v)
        if new["risk"].get("leverage", 1.0) > config.LEVERAGE_MAX:
            raise ValueError("leverage above 5x")
        gm = new["params"]
        if "gap_min_pct" in gm and "gap_max_pct" in gm and gm["gap_min_pct"] >= gm["gap_max_pct"]:
            raise ValueError("gap_min_pct must be below gap_max_pct")
        g = new["gates"]
        if str(g.get("entry_start", "09:15")) >= str(g.get("entry_end", "14:30")):
            raise ValueError("entry_start must be before entry_end")
        sides = config.BY_ID[sid]["sides"]
        if not (("LONG" in sides and g.get("allow_long", True)) or ("SHORT" in sides and g.get("allow_short", True))):
            raise ValueError(f"{sid} would have no side left to trade: it trades {'/'.join(sides)}")
    c = store.coll(store.SETTINGS)
    version = int(cur.get("version") or 0)
    for _ in range(3):
        version += 1
        doc = {"_id": f"{new['kind']}:{sid}:v{version}", **new, "version": version,
               "created_at": datetime.now(timezone.utc), "created_by": user or "unknown",
               "note": (note or "")[:300], "previous_version": int(cur.get("version") or 0)}
        try:
            await c.insert_one(doc)
            _cache["at"] = 0.0
            return doc
        except Exception as exc:  # noqa: BLE001 - a concurrent change took this number; take the next
            if "duplicate" not in str(exc).lower() and "E11000" not in str(exc):
                raise
    raise RuntimeError("could not write a new settings version")


async def history(sid: str, limit: int = 30) -> list[dict]:
    c = store.coll(store.SETTINGS)
    return [d async for d in c.find({"strategy_id": sid}).sort("version", -1).limit(limit)]
