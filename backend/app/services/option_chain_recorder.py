"""Option-chain recorder (U2 of the 2026-10-02 Pre-Live plan) — real NIFTY option prices,
every minute, kept forever on the data volume.

WHY. Every NIFTY option backtest here has had to INVENT premiums: Dhan purges expired
contracts and no other source we can reach keeps them. The invented ones were wrong in a
way that flattered option buying — Black-Scholes at India VIX priced expiry-day options 52%
too cheap — and even a model calibrated on the desk's 5,800 real trades is only good to about
+-5-8% of an option's price month to month, which is more than the edges being looked for. The
only cure is to keep the real prices ourselves, from now on.

WHAT. Each minute of the session: NIFTY's current and next weekly expiry, the ATM strike +-10
strikes, calls and puts (84 contracts), from Angel One's FULL quote — best bid and ask with
their quantities, last traded price, open interest and day volume — plus NIFTY spot and India
VIX from the same request. One JSON line per minute in DATA_DIR/optchain/YYYY-MM-DD.jsonl,
gzipped after the close (~0.2 MB a day). Atlas is near its quota, so none of this goes there.

  {"t": epoch, "spot": 22450.1, "vix": 14.4, "exp": ["2026-10-06", "2026-10-13"],
   "rows": [[expiry_index, strike, "C"|"P", ltp, bid, bid_qty, ask, ask_qty, oi, volume], ...]}

After ~3 months the Buying Lab can test on these instead of a model.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import os
import shutil
import time
from datetime import date, datetime, timedelta, timezone

from app.core.db import instruments_collection
from app.services import market_calendar

logger = logging.getLogger("option_chain_recorder")

IST = timezone(timedelta(hours=5, minutes=30))
ENABLED = os.getenv("OPTION_CHAIN_RECORDER_ENABLED", "1").lower() not in ("0", "false", "no")
DATA_DIR = os.path.join(os.getenv("INTRADAY_DATA_DIR", "/data/intraday"), "optchain")
UNDERLYING = "NIFTY"
STEP = 50
STRIKES_EACH_SIDE = int(os.getenv("OPTION_CHAIN_STRIKES_EACH_SIDE", "10"))
EXPIRIES = 2
INDEX_TOKENS = {"NIFTY": "99926000", "INDIAVIX": "99926017"}
status: dict = {"enabled": ENABLED, "today_rows": 0, "last_t": None, "contracts": 0, "errors": 0,
                "last_error": None, "files": 0, "last_gzip": None}
_contracts: dict = {"key": None, "rows": [], "expiries": []}
_spot: dict = {"v": None}


def path(day: date, gz: bool = False) -> str:
    return os.path.join(DATA_DIR, f"{day.isoformat()}.jsonl" + (".gz" if gz else ""))


async def _expiries(today: date) -> list[str]:
    exps = sorted(e for e in await instruments_collection.distinct(
        "expiry", {"asset_class": "INDEX_OPTION", "underlying_symbol": UNDERLYING}) if e and e >= today.isoformat())
    weekly = [e for e in exps if (date.fromisoformat(e) - today).days <= 13]
    return weekly[:EXPIRIES] or exps[:EXPIRIES]


async def _contract_set(spot: float, today: date) -> tuple[list[dict], list[str]]:
    atm = round(spot / STEP) * STEP
    exps = await _expiries(today)
    key = (atm, tuple(exps))
    if _contracts["key"] == key:
        return _contracts["rows"], _contracts["expiries"]
    lo, hi = atm - STRIKES_EACH_SIDE * STEP, atm + STRIKES_EACH_SIDE * STEP
    rows = []
    async for d in instruments_collection.find(
            {"asset_class": "INDEX_OPTION", "underlying_symbol": UNDERLYING, "expiry": {"$in": exps},
             "strike": {"$gte": lo, "$lte": hi}, "angel_token": {"$ne": None}},
            {"expiry": 1, "strike": 1, "option_type": 1, "angel_token": 1, "angel_exchange": 1}):
        rows.append({"e": exps.index(d["expiry"]), "k": float(d["strike"]), "c": "C" if d["option_type"] == "CE" else "P",
                     "tok": str(d["angel_token"]), "ex": d.get("angel_exchange") or "NFO"})
    rows.sort(key=lambda r: (r["e"], r["k"], r["c"]))
    _contracts.update({"key": key, "rows": rows, "expiries": exps})
    return rows, exps


async def snapshot(now: datetime | None = None) -> dict | None:
    """Quote the chain once and return the record (not written)."""
    from app.services.angel_client import angel_client
    now = now or datetime.now(IST)
    idx = await angel_client.full_quote({"NSE": list(INDEX_TOKENS.values())})
    spot = (idx.get(INDEX_TOKENS["NIFTY"]) or {}).get("ltp") or _spot["v"]
    vix = (idx.get(INDEX_TOKENS["INDIAVIX"]) or {}).get("ltp")
    if not spot:
        return None
    _spot["v"] = spot
    rows, exps = await _contract_set(spot, now.date())
    by_ex: dict[str, list[str]] = {}
    for r in rows:
        by_ex.setdefault(r["ex"], []).append(r["tok"])
    q = await angel_client.full_quote(by_ex) if by_ex else {}
    out = []
    for r in rows:
        x = q.get(r["tok"])
        if not x:
            continue
        out.append([r["e"], r["k"], r["c"], x.get("ltp"), x.get("bid"), x.get("bid_qty"), x.get("ask"),
                    x.get("ask_qty"), x.get("oi"), x.get("volume")])
    return {"t": int(now.timestamp()), "spot": spot, "vix": vix, "exp": exps, "rows": out}


# Bank Nifty's chain (27 Dec 2026, the owner: "change the 267 index strategies to option data"): the paper desk prices its Bank
# Nifty strategies on it (premium-paper-service ix_options). The nearest expiry, and on its last day the next one too; ATM +-10
# strikes of 100. One quote request a minute (two on expiry day), after NIFTY's own record is written, in files of its own:
# whatever goes wrong here, NIFTY's recording is untouched.
BN_ENABLED = os.getenv("OPTION_CHAIN_BANKNIFTY_ENABLED", "1").lower() not in ("0", "false", "no")
BN_DIR = os.path.join(os.path.dirname(DATA_DIR), "optchain_bn")
BN_TOKEN, BN_STEP = "99926009", 100
_bn: dict = {"key": None, "rows": [], "expiries": [], "spot": None}
bn_status: dict = {"enabled": BN_ENABLED, "last_t": None, "contracts": 0, "errors": 0, "last_error": None}


async def _bn_contracts(spot: float, today: date) -> tuple[list[dict], list[str]]:
    atm = round(spot / BN_STEP) * BN_STEP
    key = (atm, today)
    if _bn["key"] == key:
        return _bn["rows"], _bn["expiries"]
    q = {"asset_class": "INDEX_OPTION", "underlying_symbol": "BANKNIFTY"}
    exps = sorted(e for e in await instruments_collection.distinct("expiry", q) if e and e >= today.isoformat())
    exps = exps[:2] if exps and exps[0] == today.isoformat() else exps[:1]
    rows = []
    async for d in instruments_collection.find(
            {**q, "expiry": {"$in": exps}, "angel_token": {"$ne": None},
             "strike": {"$gte": atm - STRIKES_EACH_SIDE * BN_STEP, "$lte": atm + STRIKES_EACH_SIDE * BN_STEP}},
            {"expiry": 1, "strike": 1, "option_type": 1, "angel_token": 1, "angel_exchange": 1}):
        if float(d["strike"]) % BN_STEP == 0:
            rows.append({"e": exps.index(d["expiry"]), "k": float(d["strike"]), "c": "C" if d["option_type"] == "CE" else "P",
                         "tok": str(d["angel_token"]), "ex": d.get("angel_exchange") or "NFO"})
    rows.sort(key=lambda r: (r["e"], r["k"], r["c"]))
    _bn.update({"key": key, "rows": rows, "expiries": exps})
    return rows, exps


async def bn_snapshot(now: datetime) -> dict | None:
    """Bank Nifty's chain, quoted once: the same record as NIFTY's (not written)."""
    from app.services.angel_client import angel_client
    if not _bn["spot"]:
        x = await angel_client.full_quote({"NSE": [BN_TOKEN]})
        _bn["spot"] = (x.get(BN_TOKEN) or {}).get("ltp")
        if not _bn["spot"]:
            return None
    rows, exps = await _bn_contracts(_bn["spot"], now.date())
    if not rows:
        return None
    by_ex: dict[str, list[str]] = {"NSE": [BN_TOKEN]}
    for r in rows:
        by_ex.setdefault(r["ex"], []).append(r["tok"])
    q = await angel_client.full_quote(by_ex)
    _bn["spot"] = (q.get(BN_TOKEN) or {}).get("ltp") or _bn["spot"]
    out = [[r["e"], r["k"], r["c"], x.get("ltp"), x.get("bid"), x.get("bid_qty"), x.get("ask"), x.get("ask_qty"), x.get("oi"), x.get("volume")]
           for r in rows if (x := q.get(r["tok"]))]
    return {"t": int(now.timestamp()), "spot": _bn["spot"], "vix": None, "exp": exps, "rows": out}


async def _record_bn(now: datetime) -> None:
    """One minute of Bank Nifty. Never raises: a missed minute is counted, and NIFTY's recorder goes on."""
    try:
        rec = await asyncio.wait_for(bn_snapshot(now), 25)
        if rec and rec["rows"]:
            await asyncio.to_thread(_append, now.date(), rec, BN_DIR)
            bn_status.update({"last_t": now.isoformat(), "contracts": len(rec["rows"])})
    except Exception as exc:  # noqa: BLE001
        bn_status["errors"] += 1
        bn_status["last_error"] = f"{type(exc).__name__}: {exc}"[:200]
        logger.warning("Bank Nifty option-chain snapshot failed: %s", exc)


def _append(day: date, rec: dict, folder: str | None = None) -> None:
    folder = folder or DATA_DIR
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{day.isoformat()}.jsonl"), "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")


def _gzip(day: date, folder: str | None = None) -> bool:
    src = os.path.join(folder or DATA_DIR, f"{day.isoformat()}.jsonl")
    if not os.path.exists(src):
        return False
    with open(src, "rb") as a, gzip.open(src + ".gz", "wb", compresslevel=6) as b:
        shutil.copyfileobj(a, b)
    os.remove(src)
    return True


def load_day(day: date):
    """Yield the day's minute records (gzipped or still raw)."""
    for p, opener in ((path(day, gz=True), gzip.open), (path(day), open)):
        if os.path.exists(p):
            with opener(p, "rt") as f:
                for line in f:
                    if line.strip():
                        yield json.loads(line)
            return


def coverage() -> dict:
    if not os.path.isdir(DATA_DIR):
        return {"days": 0}
    files = sorted(f for f in os.listdir(DATA_DIR) if f.endswith((".jsonl", ".jsonl.gz")))
    return {"days": len(files), "first": files[0][:10] if files else None, "last": files[-1][:10] if files else None,
            "bytes": sum(os.path.getsize(os.path.join(DATA_DIR, f)) for f in files)}


def _start_seconds() -> None:
    """The same contracts every second, in files of their own (option_second_recorder.py). Whatever happens there, the minute
    recorder below goes on."""
    try:
        from app.services import option_second_recorder as seconds
        status["every_second"] = seconds.status            # shown with this recorder's own state
        _tasks.append(asyncio.create_task(seconds.loop()))
    except Exception:  # noqa: BLE001
        logger.exception("the once-a-second option recorder did not start")


_tasks: list = []                     # kept, or the running task could be thrown away


async def recorder_loop() -> None:
    logger.info("option-chain recorder: NIFTY, %d expiries, ATM +-%d strikes, every minute -> %s",
                EXPIRIES, STRIKES_EACH_SIDE, DATA_DIR)
    _start_seconds()
    last_minute = None
    while True:
        try:
            now = datetime.now(IST)
            hm = now.strftime("%H:%M")
            if market_calendar.is_trading_day(now) and "09:15" <= hm <= "15:30" and now.second >= 2:
                minute = now.replace(second=0, microsecond=0)
                if minute != last_minute:
                    last_minute = minute
                    t0 = time.monotonic()
                    rec = await snapshot(now)
                    if rec:
                        await asyncio.to_thread(_append, now.date(), rec)
                        status.update({"today_rows": status["today_rows"] + 1 if status.get("day") == now.date().isoformat() else 1,
                                       "day": now.date().isoformat(), "last_t": now.isoformat(),
                                       "contracts": len(rec["rows"]), "last_ms": round((time.monotonic() - t0) * 1000)})
                    if BN_ENABLED:
                        await _record_bn(now)
            elif hm >= "15:36" and status.get("last_gzip") != now.date().isoformat():
                if await asyncio.to_thread(_gzip, now.date()):
                    logger.info("option chain %s compressed", now.date())
                if BN_ENABLED:
                    await asyncio.to_thread(_gzip, now.date(), BN_DIR)
                status["last_gzip"] = now.date().isoformat()
                status.update(coverage())
        except Exception as exc:  # noqa: BLE001 - a missed minute is logged, never fatal
            status["errors"] += 1
            status["last_error"] = f"{type(exc).__name__}: {exc}"[:200]
            logger.warning("option-chain snapshot failed: %s", exc)
        await asyncio.sleep(5)
