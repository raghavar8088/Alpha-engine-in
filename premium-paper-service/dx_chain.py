"""Delta Exchange India option chains (BTC and XAUT), recorded every minute for the Delta-options paper books.

Delta's public REST API (no key) gives every live option's best bid and ask (with sizes), mark price, mark implied
volatility, delta, open interest and the spot index in one call per underlying. This thread asks once a minute, a few
seconds into the minute, and appends one line per underlying:

    /data/premium/optchain_delta/<UND>/<UTC date>.jsonl
    {"t": <minute start, unix s>, "at": <fetch time>, "s": <spot index>, "q": [[symbol, bid, ask, bid size, ask size,
     mark, mark iv, delta, oi contracts], ...]}

A missing bid or ask is null (an empty side of the book). The previous UTC day's file is gzipped once the day is over.
Bitcoin keeps strikes within NEAR_BAND of spot for expiries inside NEAR_DAYS, within BAND beyond, and expiries within
MAX_DAYS (the far wings and quarterlies of the full chain are 830 contracts, 1.1 MB a call); gold keeps the whole chain.
Any contract a book holds or watches is kept whatever the band (held_symbols). Files older than KEEP_DAYS are deleted
(a book resumes from its saved state, never from old quotes). A minute the thread could not fetch is simply absent:
the books treat a gap as no quote, never as an old one. Started by main.py; paper only, reads public data.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import shutil
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from settings import DATA

log = logging.getLogger("premium.optchain")
API = "https://api.india.delta.exchange"
OUT = DATA / "optchain_delta"
UNDERLYINGS = ("BTC", "XAUT")
BAND = {"BTC": 0.50, "XAUT": 1.0}           # strikes kept: within this fraction of spot ...
NEAR_BAND = {"BTC": 0.25, "XAUT": 1.0}      # ... and within this one for expiries settling inside NEAR_DAYS
NEAR_DAYS = 8
MAX_DAYS = {"BTC": 65, "XAUT": 30}          # expiries kept: settling within this many days (next month's monthly
                                            # is never further out)
KEEP_DAYS = 45                              # recorded days kept on disk
OFFSET_S = 4                                # ask this many seconds into each minute
STATUS = OUT / "status.json"
STATE_DIR = DATA / "dxo_state"              # the books' engine states (dx_desk.py)
SYM_RE = re.compile(r"[CP]-(?:BTC|XAUT)-[0-9.]+-[0-9]{6}")


def _get(path: str, timeout: float = 20.0) -> dict:
    req = urllib.request.Request(API + path, headers={"Accept-Encoding": "gzip", "User-Agent": "premium-paper-desk"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    return json.loads(raw)


def _f(x, nd: int | None = None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if v != v:                                   # NaN
        return None
    return round(v, nd) if nd is not None else v


def expiry_of(symbol: str) -> datetime | None:
    """C-BTC-47600-111226 -> 11 Dec 2026 (date only; the hour comes from the product's settlement time)."""
    try:
        d = symbol.rsplit("-", 1)[1]
        return datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2]), tzinfo=timezone.utc)
    except (IndexError, ValueError):
        return None


def held_symbols() -> set[str]:
    """Every option contract a book holds, is ordering or watches (a stopped leg waiting for its re-entry price, a locked
    strike): any option symbol in the books' state files. These are recorded whatever the band, so a position whose
    strike has drifted far from spot keeps its quotes until it is closed or settles."""
    out: set[str] = set()
    try:
        for p in STATE_DIR.glob("*.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                live = json.dumps([d.get("pos"), d.get("orders"), d.get("s")])   # never the recorded quotes
                out.update(SYM_RE.findall(live))
            except (OSError, ValueError, AttributeError):
                continue
    except OSError:
        pass
    return out


def snapshot(und: str, now: float | None = None, keep: set[str] | None = None) -> dict:
    """One line of the chain of `und` now (`keep`: symbols recorded whatever the band)."""
    now = time.time() if now is None else now
    keep = keep or set()
    res = _get(f"/v2/tickers?contract_types=call_options,put_options&underlying_asset_symbols={und}")["result"]
    spot = None
    rows = []
    for x in res:
        sym = x.get("symbol") or ""
        k = _f(x.get("strike_price"))
        s = _f(x.get("spot_price"))
        if s:
            spot = s
        ex = expiry_of(sym)
        if k is None or ex is None or not s:
            continue
        days = (ex.timestamp() - now) / 86400
        far = abs(k / s - 1.0) > (NEAR_BAND if days <= NEAR_DAYS else BAND)[und] or days > MAX_DAYS[und]
        if far and sym not in keep:
            continue
        q = x.get("quotes") or {}
        g = x.get("greeks") or {}
        rows.append([sym, _f(q.get("best_bid")), _f(q.get("best_ask")), _f(q.get("bid_size")), _f(q.get("ask_size")),
                     _f(x.get("mark_price"), 4), _f(q.get("mark_iv"), 4), _f(g.get("delta"), 4), _f(x.get("oi_contracts"))])
    rows.sort(key=lambda r: r[0])
    return {"t": int(now // 60 * 60), "at": round(now, 1), "s": spot, "q": rows}


def _day_file(und: str, t: int) -> Path:
    return OUT / und / (datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d") + ".jsonl")


def _compress_old(und: str, today: str) -> None:
    """Gzip every finished day's plain file (today's stays plain while it is being written); delete days older than
    KEEP_DAYS."""
    for p in (OUT / und).glob("*.jsonl"):
        if p.stem < today:
            gz = p.with_suffix(".jsonl.gz")
            tmp = gz.with_suffix(".gz.tmp")
            with open(p, "rb") as src, gzip.open(tmp, "wb", compresslevel=6) as dst:
                shutil.copyfileobj(src, dst)
            os.replace(tmp, gz)
            p.unlink()
    oldest = datetime.fromtimestamp(datetime.strptime(today, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
                                    - KEEP_DAYS * 86400, timezone.utc).strftime("%Y-%m-%d")
    for p in (OUT / und).glob("*.jsonl.gz"):
        if p.name[:10] < oldest:
            p.unlink(missing_ok=True)


def record_once(now: float | None = None) -> dict:
    out = {}
    keep = held_symbols()
    for und in UNDERLYINGS:
        try:
            snap = snapshot(und, now, keep)
            f = _day_file(und, snap["t"])
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(snap, separators=(",", ":")) + "\n")
            _compress_old(und, f.stem)
            out[und] = {"t": snap["t"], "n": len(snap["q"]), "spot": snap["s"]}
        except Exception as exc:  # noqa: BLE001 - a failed minute is simply absent
            out[und] = {"error": str(exc)[:200]}
            log.warning("option chain %s: %s", und, exc)
    return out


def _write_status(st: dict) -> None:
    try:
        STATUS.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(st))
        os.replace(tmp, STATUS)
    except Exception:  # noqa: BLE001
        pass


def run_forever() -> None:
    log.info("Delta option-chain recorder starting: %s", ", ".join(UNDERLYINGS))
    st: dict = {"started": time.time()}
    while True:
        now = time.time()
        nxt = (now // 60 + 1) * 60 + OFFSET_S
        time.sleep(max(0.5, nxt - now))
        try:
            res = record_once()
            st.update({"at": time.time(), "last": res})
            for und, r in res.items():
                if "t" in r:
                    st[f"last_t_{und}"] = r["t"]
                    st[f"spot_{und}"] = r["spot"]
                else:
                    st[f"error_{und}"] = {"at": time.time(), "error": r.get("error")}
            _write_status(st)
        except Exception:  # noqa: BLE001 - the recorder never dies
            log.exception("option-chain recorder")


# ── reading ──────────────────────────────────────────────────────────────────────────

def day_files(und: str, root: Path | None = None) -> list[Path]:
    d = (root or OUT) / und
    if not d.exists():
        return []
    by_day: dict[str, Path] = {}
    for p in d.iterdir():
        if p.name.endswith(".jsonl.gz"):
            by_day.setdefault(p.name[:-9], p)
        elif p.name.endswith(".jsonl"):
            by_day[p.name[:-6]] = p                # a plain file (today, or not yet gzipped) wins
    return [by_day[k] for k in sorted(by_day)]


def read_snaps(und: str, from_t: int, to_t: int | None = None, root: Path | None = None):
    """Every recorded snapshot of `und` with from_t <= t (<= to_t), in time order (one per minute: a minute written twice
    keeps its first line)."""
    first_day = datetime.fromtimestamp(from_t, timezone.utc).strftime("%Y-%m-%d")
    last_seen = None
    for p in day_files(und, root):
        day = p.name[:10]
        if day < first_day:
            continue
        opener = gzip.open if p.name.endswith(".gz") else open
        try:
            with opener(p, "rt", encoding="utf-8") as fh:
                for line in fh:
                    if not line.endswith("\n"):
                        break                          # a line still being written
                    try:
                        t = int(line[5:line.index(",")])
                    except ValueError:
                        continue
                    if t < from_t or (to_t is not None and t > to_t) or (last_seen is not None and t <= last_seen):
                        continue
                    try:
                        snap = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    last_seen = t
                    yield snap
        except (OSError, EOFError):
            continue


if __name__ == "__main__":       # a local recorder for tests: PREMIUM_DATA_DIR=<dir> python dx_chain.py
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    run_forever()
