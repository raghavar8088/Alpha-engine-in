"""Telegram Live Trading Indian Option (REAL MONEY): the option contracts and Angel's charges.

CONTRACTS. Angel One's own public list (36 MB, renewed at 8:00 AM IST) gives every contract with the code an order needs.
Once each trading morning a short process of its own reads it, so the backend's loop is never held up. It keeps the options
of NSE (indices and shares) and of the two BSE indices and hands them over packed: one document per underlying and one
`_status` in Mongo `telegram_live_contracts`, and the same in memory, where an underlying is unpacked when a call first asks
for it. A half or a strange list never replaces a good one. Angel gives the codes of old contracts to new ones, and lot sizes
change: `status()["ok"]` is True only for the list of today.

CHARGES. Angel's rates for every executed order, the same ones the whole app uses; SENSEX and BANKEX at BSE's exchange rate.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import zlib

URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
BSE_INDICES = ("SENSEX", "BANKEX")
_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


# ── the process of its own: only the standard library up to here, because this file is also run as a program ─────────


def _row(d: dict) -> tuple[str, str, list] | None:
    """(underlying, expiry, [strike, type, code, symbol, lot, price step, largest order]); None for an unusable row.
    Strikes and price steps are in paise in the list. NSE's "1801" is the first quantity that is refused, BSE's "1000" the
    largest that is allowed."""
    try:
        name, symbol, token = d["name"].strip().upper(), d["symbol"].strip(), str(d["token"]).strip()
        m = re.fullmatch(r"(\d{2})([A-Z]{3})(\d{4})", d["expiry"])
        expiry = f"{m[3]}-{_MONTHS.index(m[2]) + 1:02d}-{m[1]}"
        strike, lot, kind = round(float(d["strike"]) / 100, 2), int(float(d["lotsize"])), symbol[-2:]
        step = round(float(d["tick_size"]) / 100, 4)
        largest = int(float(d.get("freeze_qty") or 0)) - (1 if d["exch_seg"] == "NFO" else 0)
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    if not (name and token and symbol.startswith(name) and kind in ("CE", "PE") and strike > 0 and lot > 0
            and 0 < step <= 1 and largest >= lot):
        return None
    return name, expiry, [strike, kind, token, symbol, lot, step, largest]


def _read_list(url: str, today: str) -> int:
    """Reads the list as a stream and prints one line per underlying, then a last line that says it was complete."""
    import ssl
    import urllib.request
    try:
        os.nice(10)                              # the real-money desks on this computer come first
    except (AttributeError, OSError):
        pass
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    kept: dict[str, dict] = {}                   # underlying -> {"x": exchange, (expiry, strike, type): row}
    codes: dict[str, tuple] = {}                 # code -> its contract: Angel answers a price question by the code alone
    seen = size = bad = twice = 0
    buf = b""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30,
                                context=ctx) as r:
        want, modified = int(r.headers.get("Content-Length") or 0), r.headers.get("Last-Modified")
        while chunk := r.read(1 << 20):
            size += len(chunk)
            buf += chunk
            end = 0
            for m in re.finditer(rb"\{[^{}]*\}", buf):
                end, s = m.end(), m[0]
                seen += 1
                if b'"OPT' not in s or not (b'"NFO"' in s or b'"BFO"' in s):
                    continue
                d = json.loads(s)
                nse = d.get("exch_seg") == "NFO" and d.get("instrumenttype") in ("OPTIDX", "OPTSTK")
                bse = (d.get("exch_seg") == "BFO" and d.get("instrumenttype") == "OPTIDX"
                       and d.get("name") in BSE_INDICES)
                if not (nse or bse):
                    continue
                got = _row(d)
                if got is None:
                    bad += 1
                    continue
                name, expiry, row = got
                if expiry < today:
                    continue
                book = kept.setdefault(name, {"x": d["exch_seg"]})
                key = (expiry, row[0], row[1])
                other = codes.setdefault(row[2], (name, key))
                if book["x"] != d["exch_seg"] or key in book or other != (name, key):
                    twice += 1                   # two contracts with one name or one code: neither is ever traded
                    book[key] = kept[other[0]][other[1]] = None
                else:
                    book[key] = row
            buf = buf[end:]
    if buf.strip() != b"]" or (want and size != want):
        print(f"the list is cut off after {size:,} of {want or size:,} bytes", file=sys.stderr)
        return 2
    lines, total = [], 0
    for name, book in sorted(kept.items()):
        days: dict[str, list] = {}
        for key, row in book.items():
            if key != "x" and row:
                days.setdefault(key[0], []).append(row)
        n = sum(len(v) for v in days.values())
        if n:
            total += n
            packed = zlib.compress(json.dumps(days, separators=(",", ":")).encode(), 9)
            lines.append({"u": name, "x": book["x"], "n": n, "z": base64.b64encode(packed).decode()})
    lines.append({"end": True, "seen": seen, "count": total, "unders": len(lines), "bad": bad, "twice": twice,
                  "modified": modified})
    sys.stdout.write("\n".join(json.dumps(x, separators=(",", ":")) for x in lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(_read_list(sys.argv[1], sys.argv[2]))


# ── the app's side ───────────────────────────────────────────────────────────────────────────────────────────────────

import asyncio  # noqa: E402
import logging  # noqa: E402
import time  # noqa: E402
from datetime import date, datetime, timedelta, timezone  # noqa: E402
from email.utils import parsedate_to_datetime  # noqa: E402

from app.core.db import db  # noqa: E402

logger = logging.getLogger("telegram_live")
IST = timezone(timedelta(hours=5, minutes=30))
contracts_coll = db["telegram_live_contracts"]

READY = "08:05"                     # Angel renews the list at 8:00 AM: one read before this is the list of the day before
LATE = "09:10"                      # from here the last list is taken even when Angel has not renewed it this morning
OLD_DAYS = 5                        # but never an older one than this (a long weekend)
LOAD_TIMEOUT_S = 90.0
RETRY_S = 600.0
MIN_ROWS, MIN_UNDERS = 15_000, 100  # 40,421 rows of 232 underlyings on 1 Jan 2027; about 22,000 right after a month's expiry
MUST_HAVE = ("NIFTY", "BANKNIFTY", "SENSEX")
NEAR_DAYS = 70                      # a call that names no expiry means one of the next two, never one of next year

_packed: dict[str, dict] = {}       # underlying -> {"exchange", "rows", "packed"}; 232 of them are about 0.6 MB
_books: dict[str, dict] = {}        # underlying -> {expiry: {(strike, "CE"): (code, symbol, lot, step, largest order)}}
_meta: dict = {}                    # "batch", "day", "loaded_at", "file_at", "count", "unders", "note"
_error: str | None = None
_next_try = 0.0
_lock = asyncio.Lock()


def _ist() -> datetime:
    return datetime.now(IST)


def _mono() -> float:
    return time.monotonic()


def _name(underlying) -> str:
    return str(underlying or "").strip().upper()


def _unpack(blob: bytes) -> dict:
    return {day: {(float(k), kind): (token, symbol, lot, step, largest)
                  for k, kind, token, symbol, lot, step, largest in rows}
            for day, rows in json.loads(zlib.decompress(blob)).items()}


def _book(underlying) -> dict:
    u = _name(underlying)
    if u not in _books:
        p = _packed.get(u)
        if p is None:
            return {}
        try:
            _books[u] = dict(sorted(_unpack(p["packed"]).items()))
        except Exception:  # noqa: BLE001 - an unreadable underlying has no contracts; the others are fine
            logger.exception("[telegram_live] the contracts of %s cannot be read", u)
            _books[u] = {}
    return _books[u]


def _use(packed: dict[str, dict], meta: dict) -> None:
    global _packed, _books, _meta
    _packed, _books, _meta = packed, {}, meta


def status() -> dict:
    """What the page and the engine need to know of the list. `note`: something to know although it is in use."""
    at, file_at = _meta.get("loaded_at"), _meta.get("file_at")
    return {"ok": bool(_packed) and _meta.get("day") == _ist().date().isoformat(), "day": _meta.get("day"),
            "loaded_at": at.isoformat() if at else None, "count": int(_meta.get("count") or 0), "error": _error,
            "file_at": file_at.isoformat() if file_at else None, "note": _meta.get("note")}


# ── loading ──────────────────────────────────────────────────────────────────────────────────────────────────────────


async def _load(today: str) -> tuple[dict[str, dict], dict]:
    """The list through the process of its own, checked; raises with a plain reason when it is not good enough."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-I", os.path.abspath(__file__), URL, today, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), LOAD_TIMEOUT_S)
    except asyncio.TimeoutError:
        raise RuntimeError(f"Angel's list did not arrive within {LOAD_TIMEOUT_S:.0f} seconds") from None
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode != 0:
        last = (err.decode("utf-8", "replace").strip().splitlines() or ["no reason given"])[-1]
        raise RuntimeError(f"Angel's list could not be read: {last[:160]}")
    rows = [json.loads(x) for x in out.splitlines() if x.strip()]
    end = rows.pop() if rows else {}
    packed = {r["u"]: {"exchange": r["x"], "rows": int(r["n"]), "packed": base64.b64decode(r["z"])} for r in rows}
    if not end.get("end") or end["unders"] != len(packed) or end["count"] != sum(p["rows"] for p in packed.values()):
        raise RuntimeError("Angel's list came over incomplete")
    missing = [u for u in MUST_HAVE if u not in packed]
    if missing or end["count"] < MIN_ROWS or len(packed) < MIN_UNDERS or end["bad"] > end["count"] * 0.02:
        raise RuntimeError(f"Angel's list looks wrong: {end['count']:,} contracts of {len(packed)} underlyings, "
                           f"{end['bad']:,} unreadable" + (f", none of {', '.join(missing)}" if missing else ""))
    for u in MUST_HAVE:
        book = _unpack(packed[u]["packed"])
        first = min(book)
        if (date.fromisoformat(first) - date.fromisoformat(today)).days > 40 or len(book[first]) < 20:
            raise RuntimeError(f"Angel's list looks wrong: {u} has no near expiry with its strikes")
    return packed, end


def _good_for(file_at: datetime | None, now: datetime) -> tuple[str, str | None]:
    """(the day a list read at `now` counts for, a note). Only the list of today makes status() ok."""
    hhmm, today = now.strftime("%H:%M"), now.date()
    if hhmm < READY:
        return (today - timedelta(days=1)).isoformat(), None
    if file_at is None or file_at.astimezone(IST).date() >= today:
        return today.isoformat(), None
    last = file_at.astimezone(IST)
    note = f"Angel has not renewed its list today; the one of {last:%d %b %Y} is in use"
    if hhmm >= LATE and (today - last.date()).days <= OLD_DAYS:
        return today.isoformat(), note
    return last.date().isoformat(), note


async def _save(packed: dict[str, dict], meta: dict) -> None:
    from pymongo import ReplaceOne
    batch = meta["batch"]
    await contracts_coll.bulk_write([ReplaceOne({"_id": u}, {"_id": u, "batch": batch, **p}, upsert=True)
                                     for u, p in packed.items()], ordered=False)
    await contracts_coll.replace_one({"_id": "_status"}, {"_id": "_status", **meta}, upsert=True)
    await contracts_coll.delete_many({"batch": {"$ne": batch}})


def _done() -> bool:
    return status()["ok"] or (bool(_packed) and _ist().strftime("%H:%M") < READY)


async def refresh(force: bool = False) -> dict:
    """Loads Angel's list when today's is not in memory yet; cheap to call again and again. A try that failed, or that
    found yesterday's list, waits 10 minutes. Never raises; `force` loads at once."""
    global _error, _next_try
    try:
        if not _packed:
            await ensure()
        if not force and (_done() or _mono() < _next_try or _lock.locked()):
            return status()
        async with _lock:
            _next_try = _mono() + RETRY_S
            now = _ist()
            packed, end = await _load(now.date().isoformat())
            try:
                file_at = parsedate_to_datetime(end["modified"]) if end.get("modified") else None
            except (TypeError, ValueError):
                file_at = None
            day, note = _good_for(file_at, now)
            meta = {"batch": now.isoformat(), "day": day, "loaded_at": now.astimezone(timezone.utc), "file_at": file_at,
                    "count": end["count"], "unders": len(packed), "note": note}
            _use(packed, meta)
            _error = None
            logger.info("[telegram_live] Angel's contract list: %s contracts of %s underlyings for %s%s", end["count"],
                        len(packed), day, f" ({note})" if note else "")
            try:
                await _save(packed, meta)
            except Exception:  # noqa: BLE001 - only a restart needs the copy in Mongo
                logger.exception("[telegram_live] the contract list could not be saved")
    except Exception as exc:  # noqa: BLE001 - the last good list stays; the page shows the reason
        _error = (str(exc) or type(exc).__name__)[:200]
        logger.error("[telegram_live] Angel's contract list: %s", _error)
    return status()


async def ensure() -> bool:
    """Memory filled from Mongo after a restart. A list that was only half written is not used."""
    if _packed:
        return True
    try:
        st = await contracts_coll.find_one({"_id": "_status"})
        if not st:
            return False
        packed = {d["_id"]: {"exchange": d["exchange"], "rows": int(d["rows"]), "packed": bytes(d["packed"])}
                  async for d in contracts_coll.find({"batch": st["batch"]}) if d["_id"] != "_status"}
        if len(packed) != st["unders"] or sum(p["rows"] for p in packed.values()) != st["count"]:
            logger.error("[telegram_live] the saved contract list is incomplete: not used")
            return False
        for k in ("loaded_at", "file_at"):
            if isinstance(st.get(k), datetime) and st[k].tzinfo is None:
                st[k] = st[k].replace(tzinfo=timezone.utc)
        if not _packed:                          # a load may have finished while this was reading
            _use(packed, {k: st.get(k) for k in ("batch", "day", "loaded_at", "file_at", "count", "unders", "note")})
        return True
    except Exception:  # noqa: BLE001 - the morning's load fills it
        logger.exception("[telegram_live] the saved contract list could not be read")
        return False


# ── finding a contract ───────────────────────────────────────────────────────────────────────────────────────────────


def underlyings() -> list[str]:
    return sorted(_packed)


def expiries(underlying: str) -> list[str]:
    """Every expiry day in the list, sorted."""
    return list(_book(underlying))


def lookup(underlying: str, expiry: str, strike: float, option_type: str) -> dict | None:
    """The contract with everything an order needs, or None."""
    u, kind = _name(underlying), _name(option_type)
    row = (_book(u).get(expiry) or {}).get((float(strike), kind))
    if not row:
        return None
    token, symbol, lot, step, largest = row
    return {"tradingsymbol": symbol, "token": token, "exchange": _packed[u]["exchange"], "underlying": u,
            "expiry": expiry, "strike": float(strike), "option_type": kind, "lot_size": lot, "tick_size": step,
            "freeze_qty": largest}


def _say(day: str) -> str:
    return f"{date.fromisoformat(day):%d %b %Y}".lstrip("0")


def candidates(call: dict, today: str) -> tuple[list[dict], str | None, bool]:
    """(contracts the call can mean, nearest expiry first, at most 2; why there is none; loose). loose: the post names a day
    or month that is over or is no expiry day of this underlying: the nearest one is given and its price has to fit closely."""
    u, strike, kind = _name(call.get("underlying")), float(call["strike"]), _name(call.get("option_type"))
    if not _packed:
        return [], "Angel's contract list is not loaded yet", False
    ahead = [e for e in expiries(u) if e >= today]
    if not ahead:
        return [], f"Angel's list has no options of {u or 'this name'}", False
    what = f"{u} {strike:g} {kind}"
    have = [e for e in ahead if (strike, kind) in _book(u)[e]]
    named = call.get("expiry") or {}
    day, month = named.get("date"), named.get("month")
    if day or month:
        fit = [e for e in ahead if e == day] if day else [e for e in ahead if e[:7] == month]
        if fit:                                  # of a month: its last expiry
            c = lookup(u, fit[-1], strike, kind)
            return ([c], None, False) if c else ([], f"Angel's list has no {what} for {_say(fit[-1])}", False)
        mid = date.fromisoformat(day or f"{month}-28")
        have.sort(key=lambda e: (abs((date.fromisoformat(e) - mid).days), e))
        return ([lookup(u, have[0], strike, kind)], None, True) if have else ([], f"Angel's list has no {what}", True)
    last = (date.fromisoformat(today) + timedelta(days=NEAR_DAYS)).isoformat()
    have = [e for e in have if e <= last][:2]
    if not have:
        return [], f"Angel's list has no {what} for the next expiries", False
    return [lookup(u, e, strike, kind) for e in have], None, False


# ── charges ──────────────────────────────────────────────────────────────────────────────────────────────────────────

BSE_EXCHANGE_RATE = 0.000325        # BSE's charge on the premium of SENSEX and BANKEX options, as in index_auto


def charges(exchange: str, buy_px: float, sells: list[tuple[float, int]], qty: int, buy_orders: int = 1) -> dict:
    """Angel's charges for buying `qty` at `buy_px` (in `buy_orders` executed orders) and selling it in parts, each of
    `sells` = (price, quantity) being one executed order: {"total": rupees, "breakdown": {...}}."""
    from tradingai_shared.option_fees import (BROKERAGE_PER_ORDER, EXCHANGE_SCHEDULE, GST, SEBI, STAMP_BUY,
                                              STT_SELL_SCHEDULE, rate)
    parts = [(max(float(p), 0.0), int(n)) for p, n in sells if int(n) > 0]
    bought, sold = max(float(buy_px), 0.0) * max(int(qty), 0), sum(p * n for p, n in parts)
    orders = (max(int(buy_orders), 1) if bought else 0) + len(parts)
    brokerage = BROKERAGE_PER_ORDER * orders
    exch = (bought + sold) * (BSE_EXCHANGE_RATE if exchange == "BFO" else rate(EXCHANGE_SCHEDULE))
    sebi = (bought + sold) * SEBI
    raw = {"brokerage": brokerage, "stt": sold * rate(STT_SELL_SCHEDULE), "exchange_txn": exch, "sebi": sebi,
           "stamp_duty": bought * STAMP_BUY, "gst": GST * (brokerage + exch + sebi)}
    return {"total": round(sum(raw.values()), 2), "breakdown": {**{k: round(v, 2) for k, v in raw.items()}, "orders": orders}}
