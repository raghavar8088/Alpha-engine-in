"""The Bull-Run module's price history: ten years of NSE's daily file for every listed stock, on the data volume.

WHAT IS STORED (DATA_DIR, on the intraday data volume, never in Atlas)
  days/YYYY-MM-DD.json.gz   {symbol: [open, high, low, close, qty, traded value Rs Cr, delivery %]} as NSE printed it
                            (not adjusted). Seeded once from the research archive (2015-2026), then one file a day.
  ca/YYYY.json              NSE's corporate-actions feed for that calendar year, as returned (raw).
  ca/renames.json           NSE's symbol-change list, refreshed weekly.
  cache/matrix.npz          the files above as (sessions x stocks) float32 arrays, rebuilt only for new days.
The Fundamental Rating module keeps closes, delivery and index closes for its last 340 sessions (nse_market); this
store adds the open, high and low the indicators need, and the 10-year depth the long returns need. The daily file
is the same NSE file nse_market reads, asked for once a day after 19:30.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import os
from datetime import date, datetime, timedelta

import numpy as np

from app.services import market_calendar
from app.services.nse_client import nse

logger = logging.getLogger("bull_run.store")

DATA_DIR = os.getenv("BULL_RUN_DATA_DIR") or os.path.join(os.getenv("INTRADAY_DATA_DIR") or "/data/intraday", "bull_run")
BHAV = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d}.csv"
CA_API = "/api/corporates-corporateActions?index=equities&from_date={a}&to_date={b}"
CA_REFERER = "/companies-listing/corporate-filings-actions"
SERIES = ("EQ", "BE", "BZ")
KEEP_YEARS = 10.6          # sessions older than this are not read into the matrix
FETCH_BACK_DAYS = 40       # a gap older than this is left to the seed


def _p(*parts) -> str:
    return os.path.join(DATA_DIR, *parts)


def _read_gz(path: str):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _write_gz(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(tmp, path)


def stored_days() -> list[date]:
    try:
        names = os.listdir(_p("days"))
    except OSError:
        return []
    out = []
    for n in names:
        if n.endswith(".json.gz"):
            try:
                out.append(date.fromisoformat(n[:10]))
            except ValueError:
                pass
    return sorted(out)


def _num(v):
    try:
        s = str(v).strip().replace(",", "")
        return None if s in ("", "-", "nan") else float(s)
    except ValueError:
        return None


def parse_bhav(text: str, day: date) -> dict | None:
    """{symbol: [o, h, l, c, qty, value Rs Cr, deliv %]}, or None for a holiday copy (DATE1 is checked) or a bad file."""
    if text[:2] == "PK":
        return None
    from app.services.nse_ratings_logic import parse_nse_date
    rec, seen = {}, None
    try:
        for raw in csv.DictReader(io.StringIO(text, newline="")):
            x = {(k or "").strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items() if isinstance(k, str)}
            if seen is None and x.get("DATE1"):
                seen = parse_nse_date(x["DATE1"])
            if x.get("SERIES") in SERIES and x.get("SYMBOL"):
                tl = _num(x.get("TURNOVER_LACS"))
                rec[x["SYMBOL"].upper()] = [_num(x.get("OPEN_PRICE")), _num(x.get("HIGH_PRICE")), _num(x.get("LOW_PRICE")),
                                            _num(x.get("CLOSE_PRICE")), _num(x.get("TTL_TRD_QNTY")),
                                            round(tl / 100.0, 4) if tl is not None else None, _num(x.get("DELIV_PER"))]
    except csv.Error:
        return None
    if seen is not None and seen != day:
        return None
    return rec if len(rec) > 500 else None


async def sync_days(latest: date, max_fetches: int = 30) -> dict:
    """Fetch the trading days missing in the last FETCH_BACK_DAYS, newest first."""
    have = set(stored_days())
    fetched = added = 0
    d = latest
    floor = latest - timedelta(days=FETCH_BACK_DAYS)
    while d >= floor and fetched < max_fetches:
        if d.weekday() < 5 and d not in have and market_calendar.is_listed_trading_day(d):
            fetched += 1
            r = await nse.get(BHAV.format(d=d.strftime("%d%m%Y")), tries=2)
            rec = parse_bhav(r.text, d) if r is not None else None
            if rec:
                _write_gz(_p("days", f"{d.isoformat()}.json.gz"), rec)
                added += 1
        d -= timedelta(days=1)
    return {"fetched": fetched, "added": added, "days": len(have) + added}


def merge_delivery(nse_market_dir: str) -> int:
    """One-off after seeding: copy delivery % from the Fundamental Rating module's store into seeded days that lack
    it (its files are {symbol: [close, prev, qty, turnover, trades, deliv]})."""
    n = 0
    for d in stored_days():
        src = _read_gz(os.path.join(nse_market_dir, "prices", f"{d.isoformat()}.json.gz"))
        if not src:
            continue
        path = _p("days", f"{d.isoformat()}.json.gz")
        rec = _read_gz(path) or {}
        changed = False
        for sym, v in rec.items():
            s = src.get(sym)
            if s and len(v) >= 7 and v[6] is None and len(s) >= 6 and s[5] is not None:
                v[6] = s[5]
                changed = True
        if changed:
            _write_gz(path, rec)
            n += 1
    return n


# ── corporate actions and renames ────────────────────────────────────────────────


async def refresh_actions(today: date) -> dict:
    """Fetch this year's (and in January last year's) actions; earlier years are fetched once if missing."""
    os.makedirs(_p("ca"), exist_ok=True)
    got = {}
    for y in range(today.year - 11, today.year + 1):
        path = _p("ca", f"{y}.json")
        fresh = y == today.year or (y == today.year - 1 and today.month == 1)
        if os.path.exists(path) and not fresh:
            continue
        if os.path.exists(path) and fresh:
            age = datetime.now().timestamp() - os.path.getmtime(path)
            if age < 20 * 3600:
                continue
        a, b = date(y, 1, 1), min(date(y, 12, 31), today + timedelta(days=60))
        body = await nse.api(CA_API.format(a=a.strftime("%d-%m-%Y"), b=b.strftime("%d-%m-%Y")), CA_REFERER)
        items = body if isinstance(body, list) else (body.get("data") if isinstance(body, dict) else None)
        if isinstance(items, list):
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(items, fh)
            os.replace(tmp, path)
            got[y] = len(items)
    return got


def load_actions(since: date) -> dict[str, list[dict]]:
    from app.services.nse_ratings_logic import parse_action, parse_nse_date
    out: dict[str, list[dict]] = {}
    for y in range(since.year, date.today().year + 1):
        try:
            items = json.load(open(_p("ca", f"{y}.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for it in items:
            if not isinstance(it, dict) or (it.get("series") or "EQ") not in SERIES:
                continue
            a = parse_action(it.get("subject") or "")
            ex = parse_nse_date(it.get("exDate"))
            sym = (it.get("symbol") or "").strip().upper()
            if a and ex and sym and ex >= since:
                out.setdefault(sym, []).append({**a, "ex": ex, "subject": (it.get("subject") or "").strip()})
    return out


async def refresh_renames() -> dict:
    path = _p("ca", "renames.json")
    if os.path.exists(path) and datetime.now().timestamp() - os.path.getmtime(path) < 6 * 86400:
        return load_renames()
    from app.services import nse_market
    ren = await nse_market.symbol_changes()
    if ren:
        os.makedirs(_p("ca"), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({k: [v[0], v[1].isoformat()] for k, v in ren.items()}, fh)
    return ren or load_renames()


def load_renames() -> dict:
    try:
        raw = json.load(open(_p("ca", "renames.json"), encoding="utf-8"))
        return {k: (v[0], date.fromisoformat(v[1])) for k, v in raw.items()}
    except (OSError, ValueError, KeyError, IndexError):
        return {}


def canon(sym: str, d: date, renames: dict) -> str:
    for _ in range(5):
        hit = renames.get(sym)
        if not hit or d >= hit[1]:
            return sym
        sym = hit[0]
    return sym


# ── the matrix ───────────────────────────────────────────────────────────────────

FIELDS = ("O", "H", "L", "C", "V", "TV", "DL")


def _rkey(renames: dict) -> str:
    import hashlib
    return hashlib.md5(json.dumps(sorted((k, v[0], v[1].isoformat()) for k, v in renames.items())).encode()).hexdigest()


def load_matrix(renames: dict) -> dict:
    """{"dates", "syms", "O".."DL"}: raw prices as (sessions x stocks) float32, symbols as they trade today.

    Cached as one .npy per field (memory-mapped, so a caller slicing the last sessions reads only those) plus a JSON
    index. Reused when the day list and renames are unchanged; extended when only new days arrived; else rebuilt."""
    days = stored_days()
    cutoff = date.today() - timedelta(days=int(KEEP_YEARS * 365.25))
    days = [d for d in days if d >= cutoff]
    rkey = _rkey(renames)
    idx = _read_index()
    if idx and idx.get("rkey") == rkey:
        cdays = [date.fromisoformat(s) for s in idx["dates"]]
        if cdays == days:
            return _open(idx)
        if days[:len(cdays)] == cdays and len(days) > len(cdays):
            return _open(_extend(idx, days[len(cdays):], renames))
    return _open(_build(days, renames, rkey))


def _read_index() -> dict | None:
    try:
        return json.load(open(_p("cache", "index.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _open(idx: dict) -> dict:
    out = {"dates": [date.fromisoformat(s) for s in idx["dates"]], "syms": list(idx["syms"])}
    for k in FIELDS:
        out[k] = np.load(_p("cache", f"{k}.npy"), mmap_mode="r")
    return out


def _collect(days: list[date], renames: dict, symidx: dict) -> list[tuple]:
    """Per day: (column indices int32, values float32 [k x 7]). Compact numpy per day, so a full rebuild of ten years
    never holds millions of Python objects at once."""
    out = []
    for d in days:
        rec = _read_gz(_p("days", f"{d.isoformat()}.json.gz")) or {}
        m = {}
        for s_, v in rec.items():
            cs = canon(s_, d, renames)
            if cs in m and (m[cs][3] or 0) and not (v[3] or 0):
                continue                      # a renamed duplicate that did not trade
            m[cs] = v
        idx = np.empty(len(m), dtype=np.int32)
        vals = np.full((len(m), len(FIELDS)), np.nan, dtype=np.float32)
        for i, (cs, v) in enumerate(m.items()):
            j = symidx.get(cs)
            if j is None:
                j = symidx[cs] = len(symidx)
            idx[i] = j
            for k in range(min(len(v), len(FIELDS))):
                if v[k] is not None:
                    vals[i, k] = v[k]
        out.append((idx, vals))
        del rec, m
    return out


def _fill(parts: list[tuple], n_cols: int) -> dict:
    T = len(parts)
    arr = {k: np.full((T, n_cols), np.nan, dtype=np.float32) for k in FIELDS}
    for t, (idx, vals) in enumerate(parts):
        for i, k in enumerate(FIELDS):
            arr[k][t, idx] = vals[:, i]
    return arr


def _save(arrs: dict, idx: dict) -> dict:
    os.makedirs(_p("cache"), exist_ok=True)
    for k, a in arrs.items():
        tmp = _p("cache", f"{k}.tmp.npy")
        np.save(tmp, a)
        os.replace(tmp, _p("cache", f"{k}.npy"))
    tmp = _p("cache", "index.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(idx, fh)
    os.replace(tmp, _p("cache", "index.json"))
    return idx


def _build(days, renames, rkey) -> dict:
    symidx: dict[str, int] = {}
    parts = _collect(days, renames, symidx)
    arr = _fill(parts, len(symidx))
    del parts
    return _save(arr, {"dates": [d.isoformat() for d in days], "syms": list(symidx), "rkey": rkey})


def _extend(idx, new_days, renames) -> dict:
    symidx = {s: i for i, s in enumerate(idx["syms"])}
    add = _fill(_collect(new_days, renames, symidx), len(symidx))
    N = len(symidx)
    arrs = {}
    for k in FIELDS:
        old = np.load(_p("cache", f"{k}.npy"))
        if old.shape[1] < N:
            old = np.concatenate([old, np.full((old.shape[0], N - old.shape[1]), np.nan, dtype=np.float32)], axis=1)
        arrs[k] = np.concatenate([old, add[k]], axis=0)
        del old
    return _save(arrs, {"dates": idx["dates"] + [d.isoformat() for d in new_days], "syms": list(symidx),
                        "rkey": idx["rkey"]})


def status() -> dict:
    days = stored_days()
    ca = sorted(n for n in (os.listdir(_p("ca")) if os.path.isdir(_p("ca")) else []) if n.endswith(".json"))
    return {"days": len(days), "first": days[0].isoformat() if days else None,
            "last": days[-1].isoformat() if days else None, "ca_files": ca, "dir": DATA_DIR}
